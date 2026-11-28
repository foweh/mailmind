"""IMAP 读取层：只读优先，写操作（移动/建文件夹）单独可控。

国内邮箱两个通病都在这里处理了：
- 163/126 登录后不发 ID 命令会报 "Unsafe Login"，所以连接后主动发一次 ID；
- 附件太大的邮件先看 RFC822.SIZE，超阈值直接跳过，不把整个 MIME 拉下来。
"""
import email
import email.message  # noqa: F401  确保 email.message 子模块就位
import html as htmllib
import imaplib
import time
import re
from email.header import decode_header, make_header
from email.utils import parsedate_to_datetime

imaplib._MAXLINE = 10_000_000


class ImapError(Exception):
    pass


def _hdr(value) -> str:
    if not value:
        return ""
    try:
        return str(make_header(decode_header(value))).strip()
    except Exception:
        return str(value).strip()


def _imap_date(days_back: int) -> str:
    """IMAP 的 SINCE 只认 28-Nov-2026 这种格式，且月份必须是英文缩写。"""
    t = time.localtime(time.time() - days_back * 86400)
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{t.tm_mday:02d}-{months[t.tm_mon - 1]}-{t.tm_year}"


def _q(folder: str) -> str:
    return '"' + folder.replace("\\", "\\\\").replace('"', '\\"') + '"'


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>", "\n", raw)
    raw = re.sub(r"(?i)</(p|div|tr|li|h\d)>", "\n", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    raw = htmllib.unescape(raw)
    raw = raw.replace("\u00a0", " ").replace("\u200b", "")
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    return raw.strip()


def extract_text(msg: email.message.Message) -> str:
    """优先 text/plain，没有就退到 text/html 去标签。"""
    plain, rich = [], []
    for part in msg.walk():
        if part.is_multipart():
            continue
        ctype = part.get_content_type()
        disp = (part.get("Content-Disposition") or "").lower()
        if "attachment" in disp:
            continue
        if ctype not in ("text/plain", "text/html"):
            continue
        try:
            payload = part.get_payload(decode=True) or b""
        except Exception:
            continue
        charset = part.get_content_charset() or "utf-8"
        try:
            text = payload.decode(charset, errors="replace")
        except Exception:
            text = payload.decode("utf-8", errors="replace")
        (plain if ctype == "text/plain" else rich).append(text)
    body = "\n".join(plain).strip()
    # text/plain 经常只是一句"请在浏览器中查看"，这种情况改用 HTML 版
    stub = ("在浏览器", "浏览器中查看", "view this", "网页版", "html格式", "html 格式")
    usable_plain = len(body) >= 20 and not any(k in body[:90].lower() for k in stub)
    if rich and not usable_plain:
        body = html_to_text("\n".join(rich))
    return body


class ImapAccount:
    def __init__(self, acc, skip_large_kb: int = 1500):
        self.acc = acc
        self.skip_large_kb = skip_large_kb
        self.conn: imaplib.IMAP4 | None = None

    # ---- 连接 -----------------------------------------------------------
    def connect(self) -> "ImapAccount":
        if not self.acc.user or not self.acc.password:
            raise ImapError(f"{self.acc.name}: 没配账号或授权码（检查 {self.acc.password_env}）")
        try:
            cls = imaplib.IMAP4_SSL if self.acc.ssl else imaplib.IMAP4
            self.conn = cls(self.acc.host, self.acc.port)
        except Exception as e:
            raise ImapError(f"{self.acc.name}: 连不上 {self.acc.host}:{self.acc.port} · {e}")
        try:
            self.conn.login(self.acc.user, self.acc.password)
        except imaplib.IMAP4.error as e:
            raise ImapError(
                f"{self.acc.name}: 登录被拒 · {e}。国内邮箱必须在网页版开启 IMAP 服务并生成授权码，"
                f"直接填登录密码会被拒。"
            )
        self._send_id()
        return self

    def _send_id(self) -> None:
        """163/126 要求客户端先声明身份，否则后续 SELECT 返回 Unsafe Login。"""
        args = '("name" "MailMind" "version" "1.0.0" "vendor" "mailmind")'
        for attempt in (
            lambda: self.conn.xatom("ID", args),
            lambda: (self.conn._simple_command("ID", args),
                     self.conn._untagged_response("OK", [None], "ID")),
        ):
            try:
                attempt()
                return
            except Exception:
                continue

    def close(self) -> None:
        if not self.conn:
            return
        try:
            self.conn.logout()
        except Exception:
            pass
        self.conn = None

    def __enter__(self):
        return self.connect()

    def __exit__(self, *exc):
        self.close()

    # ---- 文件夹 ---------------------------------------------------------
    def list_folders(self) -> list[str]:
        typ, data = self.conn.list()
        out = []
        for line in data or []:
            if not line:
                continue
            text = line.decode("utf-8", "replace") if isinstance(line, bytes) else str(line)
            m = re.search(r'"/" (.*)$', text) or re.search(r'(\S+)$', text)
            if m:
                out.append(m.group(1).strip('"'))
        return out

    def select(self, folder: str) -> int:
        typ, data = self.conn.select(_q(folder), readonly=True)
        if typ != "OK":
            raise ImapError(f"打不开文件夹 {folder}: {data}")
        try:
            return int(data[0] or 0)
        except Exception:
            return 0

    # ---- 搜索与读取 -----------------------------------------------------
    def search_uids(self, folder: str, since_uid: int = 0, since_days: int = 30,
                    limit: int = 0) -> list[int]:
        self.select(folder)
        if since_uid > 0:
            typ, data = self.conn.uid("SEARCH", None, "UID", f"{since_uid + 1}:*")
        else:
            date = _imap_date(since_days)
            typ, data = self.conn.uid("SEARCH", None, "SINCE", date)
        if typ != "OK":
            raise ImapError(f"搜索 {folder} 失败: {data}")
        raw = data[0] or b""
        uids = [int(x) for x in raw.split() if x.isdigit()]
        uids.sort()
        if since_uid > 0:
            uids = [u for u in uids if u > since_uid]
        if limit:
            uids = uids[-limit:]
        return uids

    def fetch_meta(self, folder: str, uid: int) -> dict:
        typ, data = self.conn.uid(
            "FETCH", str(uid),
            "(RFC822.SIZE BODY.PEEK[HEADER.FIELDS (FROM TO CC SUBJECT DATE MESSAGE-ID)] FLAGS)",
        )
        if typ != "OK":
            raise ImapError(f"取头部失败 uid={uid}: {data}")
        size, flags, head = 0, [], b""
        for item in data or []:
            if isinstance(item, tuple):
                name = item[0].decode("utf-8", "replace") if isinstance(item[0], bytes) else str(item[0])
                if "HEADER" in name.upper():
                    head = item[1]
                mm = re.search(r"RFC822\.SIZE (\d+)", name)
                if mm:
                    size = int(mm.group(1))
                fl = re.search(r"FLAGS \(([^)]*)\)", name)
                if fl:
                    flags = fl.group(1).split()
        msg = email.message_from_bytes(head)
        raw_date = msg.get("Date") or ""
        try:
            dt = parsedate_to_datetime(raw_date)
            date = dt.strftime("%Y-%m-%d %H:%M")
        except Exception:
            try:
                t = email.utils.parsedate(raw_date)
                date = f"{t[0]:04d}-{t[1]:02d}-{t[2]:02d} {t[3]:02d}:{t[4]:02d}"
            except Exception:
                date = ""
        raw_from = _hdr(msg.get("From"))
        disp = raw_from.split("<")[0].strip().strip('"').strip()
        return {
            "uid": uid,
            "size": size,
            "flags": flags,
            "from_name": disp or _addr(raw_from),
            "from_addr": _addr(raw_from),
            "to": _hdr(msg.get("To")),
            "subject": _hdr(msg.get("Subject")),
            "date": date,
            "msg_id": (msg.get("Message-ID") or "").strip(),
        }

    def fetch_body(self, folder: str, uid: int) -> str:
        typ, data = self.conn.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if typ != "OK":
            return ""
        raw = b""
        for item in data or []:
            if isinstance(item, tuple):
                raw = item[1]
                break
            if isinstance(item, bytes):
                raw = item
        if not raw:
            return ""
        try:
            msg = email.message_from_bytes(raw)
        except Exception:
            return ""
        return extract_text(msg)

    def move(self, folder: str, uid: int, target: str) -> bool:
        """UID MOVE 优先，不支持就 COPY + 标删除。"""
        try:
            typ, _ = self.conn.uid("MOVE", str(uid), _q(target))
            if typ == "OK":
                return True
        except Exception:
            pass
        typ, _ = self.conn.uid("COPY", str(uid), _q(target))
        if typ != "OK":
            return False
        self.select(folder)  # 重新选中，写操作需要非只读
        self.conn.select(_q(folder), readonly=False)
        self.conn.uid("STORE", str(uid), "+FLAGS", "(\\Deleted)")
        return True

    def ensure_folder(self, name: str) -> bool:
        self.conn.create(_q(name))
        return True


def _addr(raw: str) -> str:
    if not raw:
        return ""
    m = re.search(r"<([^>]+)>", raw)
    if m:
        return m.group(1).strip()
    m = re.search(r"[\w.+\-]+@[\w\-]+\.[\w.\-]+", raw)
    return m.group(0) if m else raw.strip()
