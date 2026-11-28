"""SQLite 存储 + 断点状态。每处理一封就落盘，进程被杀也不丢进度。"""
import json
import os
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS messages (
    account     TEXT NOT NULL,
    folder      TEXT NOT NULL,
    uid         INTEGER NOT NULL,
    msg_id      TEXT,
    from_name   TEXT,
    from_addr   TEXT,
    to_addr     TEXT,
    subject     TEXT,
    date        TEXT,
    size        INTEGER DEFAULT 0,
    body_len    INTEGER DEFAULT 0,
    category    TEXT,
    importance  INTEGER DEFAULT 50,
    action      TEXT,
    deadline    TEXT,
    amount      TEXT,
    summary     TEXT,
    todos       TEXT,
    tags        TEXT,
    status      TEXT DEFAULT 'pending',   -- ok / skipped / failed
    note        TEXT,
    model       TEXT,
    fetched_at  TEXT,
    analyzed_at TEXT,
    PRIMARY KEY (account, folder, uid)
);
CREATE INDEX IF NOT EXISTS idx_date ON messages(date);
CREATE INDEX IF NOT EXISTS idx_cat  ON messages(category);

CREATE TABLE IF NOT EXISTS scan_state (
    account     TEXT NOT NULL,
    folder      TEXT NOT NULL,
    last_uid    INTEGER DEFAULT 0,
    uidvalidity TEXT,
    updated_at  TEXT,
    PRIMARY KEY (account, folder)
);
"""


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        self._lock = threading.Lock()

    @property
    def conn(self) -> sqlite3.Connection:
        c = getattr(self._local, "conn", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=15)
            c.row_factory = sqlite3.Row
            c.execute("PRAGMA journal_mode=WAL")
            self._local.conn = c
        return c

    def init(self) -> "Store":
        self.conn.executescript(SCHEMA)
        self.conn.commit()
        return self

    # ---- 进度 ----------------------------------------------------------
    def get_state(self, account: str, folder: str) -> int:
        row = self.conn.execute(
            "SELECT last_uid FROM scan_state WHERE account=? AND folder=?", (account, folder)
        ).fetchone()
        return int(row["last_uid"]) if row else 0

    def save_state(self, account: str, folder: str, last_uid: int, ts: str) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO scan_state(account, folder, last_uid, updated_at) VALUES(?,?,?,?) "
                "ON CONFLICT(account, folder) DO UPDATE SET last_uid=excluded.last_uid, updated_at=excluded.updated_at",
                (account, folder, last_uid, ts),
            )
            self.conn.commit()

    def known_status(self, account: str, folder: str, uid: int) -> str | None:
        row = self.conn.execute(
            "SELECT status FROM messages WHERE account=? AND folder=? AND uid=?",
            (account, folder, uid),
        ).fetchone()
        return row["status"] if row else None

    def seen_subject(self, account: str, from_addr: str, subject: str) -> int:
        """同发件人同主题已分析过几次。用于折叠刷屏类通知（SSH 登录、备份失败…）。"""
        if not subject:
            return 0
        row = self.conn.execute(
            "SELECT COUNT(*) n FROM messages WHERE account=? AND from_addr=? AND subject=? "
            "AND status='ok'",
            (account, from_addr or "", subject),
        ).fetchone()
        return int(row["n"] or 0)

    # ---- 写入 ----------------------------------------------------------
    def upsert(self, m: dict) -> None:
        cols = [
            "account", "folder", "uid", "msg_id", "from_name", "from_addr", "to_addr",
            "subject", "date", "size", "body_len", "category", "importance", "action",
            "deadline", "amount", "summary", "todos", "tags", "status", "note",
            "model", "fetched_at", "analyzed_at",
        ]
        row = {c: m.get(c) for c in cols}
        row["todos"] = json.dumps(row.get("todos") or [], ensure_ascii=False)
        row["tags"] = json.dumps(row.get("tags") or [], ensure_ascii=False)
        with self._lock:
            self.conn.execute(
                f"INSERT INTO messages({','.join(cols)}) VALUES({','.join('?' * len(cols))}) "
                f"ON CONFLICT(account, folder, uid) DO UPDATE SET "
                + ",".join(f"{c}=excluded.{c}" for c in cols if c not in ("account", "folder", "uid")),
                [row[c] for c in cols],
            )
            self.conn.commit()

    def failed_rows(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE status='failed' ORDER BY uid ASC LIMIT ?", (int(limit),)
        ).fetchall()
        return [self._row(r) for r in rows]

    # ---- 读取 ----------------------------------------------------------
    def query(self, days: int | None = None, category: str | None = None,
              action: str | None = None, q: str | None = None, limit: int = 200,
              min_importance: int | None = None) -> list[dict]:
        where, args = ["status='ok'"], []
        if days:
            where.append("substr(date,1,10) >= date('now', ?)")
            args.append(f"-{int(days)} day")
        if category and category != "全部":
            where.append("category=?")
            args.append(category)
        if action:
            where.append("action=?")
            args.append(action)
        if min_importance:
            where.append("importance>=?")
            args.append(int(min_importance))
        if q:
            where.append("(subject LIKE ? OR \"from_addr\" LIKE ? OR \"from_name\" LIKE ? OR summary LIKE ?)")
            args += [f"%{q}%"] * 4
        sql = (
            "SELECT * FROM messages WHERE " + " AND ".join(where) +
            # 先按「要不要动手」排，再按截止紧迫度，最后看重要度
            " ORDER BY CASE action WHEN 'do' THEN 0 WHEN 'pay' THEN 0 WHEN 'reply' THEN 0 "
            "          WHEN 'read' THEN 1 ELSE 2 END, "
            "     CASE WHEN deadline IS NULL THEN 2 "
            "          WHEN deadline >= date('now') THEN 0 ELSE 3 END, "
            "     deadline ASC, importance DESC, date DESC LIMIT ?"
        )
        args.append(int(limit))
        return [self._row(r) for r in self.conn.execute(sql, args).fetchall()]

    def stats(self) -> dict:
        c = self.conn
        total = c.execute("SELECT COUNT(*) FROM messages WHERE status='ok'").fetchone()[0]
        todo = c.execute(
            "SELECT COUNT(*) FROM messages WHERE status='ok' AND action IN ('reply','do','pay')"
        ).fetchone()[0]
        urgent = c.execute(
            "SELECT COUNT(*) FROM messages WHERE status='ok' AND importance>=80"
        ).fetchone()[0]
        skipped = c.execute("SELECT COUNT(*) FROM messages WHERE status!='ok'").fetchone()[0]
        cats = [
            {"category": r["category"], "n": r["n"]}
            for r in c.execute(
                "SELECT category, COUNT(*) n FROM messages WHERE status='ok' "
                "GROUP BY category ORDER BY n DESC"
            ).fetchall()
        ]
        last = c.execute("SELECT MAX(analyzed_at) FROM messages").fetchone()[0]
        return {"total": total, "todo": todo, "urgent": urgent,
                "skipped": skipped, "categories": cats, "last_run": last}

    def digest_rows(self, days: int = 1) -> list[dict]:
        rows = self.conn.execute(
            "SELECT * FROM messages WHERE status='ok' AND substr(date,1,10) >= date('now', ?) "
            "ORDER BY importance DESC, date DESC",
            (f"-{int(days) - 1} day",),
        ).fetchall()
        return [self._row(r) for r in rows]

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in ("todos", "tags"):
            try:
                d[k] = json.loads(d.get(k) or "[]")
            except Exception:
                d[k] = []
        return d
