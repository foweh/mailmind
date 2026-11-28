"""桌面浮窗：常驻右上角，报昨天/今天收到了什么，点开看详情。

设计上只读 SQLite，不依赖 Web 服务，所以服务器没开也能显示。
配色统一从 palette.py 取，和网页四套主题同名同色。
"""
import json
import os
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QRadialGradient)
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel,
                               QScrollArea, QVBoxLayout, QWidget)

from .palette import DEFAULT_THEME, THEMES

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "mailmind.db"

W, MIN_W, MAX_W = 330, 250, 470
H_MIN = 92
ALPHA = 0.80            # 底色透明度，越接近 1 越实
ICON_FILE = {"通知": "bell", "账单": "card", "课程": "book", "工作": "brief",
             "订阅": "mail", "垃圾": "trash", "私人": "user", "": "mail"}
ICON_DIR = ROOT / "web" / "icons"


def icon_pixmap(cat: str, color: str, size: int = 18) -> QPixmap:
    """把同一份手绘 SVG 染成分类色再画成 pixmap，网页和浮窗共用一套图标。"""
    pm = QPixmap(QSize(size, size) * 2)
    pm.fill(Qt.transparent)
    f = ICON_DIR / f"{ICON_FILE.get(cat, 'mail')}.svg"
    try:
        svg = f.read_text().replace("currentColor", color)
        r = QSvgRenderer(QByteArray(svg.encode()))
        pa = QPainter(pm)
        pa.setRenderHint(QPainter.Antialiasing)
        r.render(pa)
        pa.end()
        pm.setDevicePixelRatio(2)
    except Exception:
        pass
    return pm


def resolve_theme() -> str:
    t = os.environ.get("MAILMIND_THEME")
    if t in THEMES:
        return t
    try:
        from .config import load_config
        t = (load_config().app or {}).get("theme")
    except Exception:
        t = None
    return t if t in THEMES else DEFAULT_THEME


# ---------------------------------------------------------------- 数据
def fetch_rows() -> list[dict]:
    if not DB.exists():
        return []
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute(
            "SELECT * FROM messages WHERE status='ok' ORDER BY date DESC"
        ).fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        conn.close()
    out = [dict(r) for r in rows]
    # 有真实数据时不要把演示数据混进来
    if any(r.get("account") != "demo" for r in out):
        out = [r for r in out if r.get("account") != "demo"]
    return out


def clean_name(r: dict) -> str:
    raw = str(r.get("from_name") or r.get("from_addr") or "")
    name = raw.split("<")[0].strip().strip('"').strip()
    return name or raw


def group(items: list[dict]) -> list[tuple[dict, int]]:
    """同一类同一摘要的合并成一组，避免 131 封告警把列表铺满。"""
    seen = {}
    for r in items:
        k = (r.get("category"), r.get("summary") or r.get("subject"))
        if k in seen:
            seen[k][1] += 1
        else:
            seen[k] = [r, 1]
    return [(v[0], v[1]) for v in seen.values()]


def kind_of(r: dict) -> str:
    """有效信息 / 推广垃圾。"""
    if (r.get("category") in ("垃圾", "订阅")) or r.get("action") == "skip":
        return "noise"
    return "valid"


def summarise() -> dict:
    rows = fetch_rows()
    today = date.today().isoformat()
    yday = (date.today() - timedelta(days=1)).isoformat()
    t_rows = [r for r in rows if (r.get("date") or "")[:10] == today]
    y_rows = [r for r in rows if (r.get("date") or "")[:10] == yday]

    def split(rs):
        v = [r for r in rs if kind_of(r) == "valid"]
        n = [r for r in rs if kind_of(r) == "noise"]
        v.sort(key=lambda r: (r.get("deadline") or "9999-99-99", -(r.get("importance") or 0)))
        return v, n

    v_t, n_t = split(t_rows)
    v_y, n_y = split(y_rows)
    return {"today": (t_rows, v_t, n_t), "yday": (y_rows, v_y, n_y), "all": rows}


# ---------------------------------------------------------------- 组件
class Item(QFrame):
    def __init__(self, row: dict, parent=None, count: int = 1, pal: dict | None = None):
        super().__init__(parent)
        self.row = row
        p = pal or THEMES[DEFAULT_THEME]
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet(
            f"QFrame{{background:{p['item_bg']};border:1px solid {p['item_line']};"
            f"border-radius:12px;}} QFrame:hover{{background:{p['item_hover']};}}"
        )
        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 8, 10, 8)
        lay.setSpacing(3)

        cat = row.get("category") or "通知"
        s = row.get("summary") or row.get("subject") or "(无主题)"

        tail = f"　×{count}" if count > 1 else ""
        ico = QLabel()
        ico.setFixedSize(18, 18)
        ico.setPixmap(icon_pixmap(cat, p.get("cats", {}).get(cat, p["accent"]), 18))
        ico.setStyleSheet("background:transparent;")
        top = QLabel(f"{s}{tail}")
        top.setWordWrap(True)
        top.setStyleSheet(f"color:{p['ink']};font-size:12.5px;font-weight:600;background:transparent;")
        hb = QHBoxLayout()
        hb.setContentsMargins(0, 0, 0, 0)
        hb.setSpacing(8)
        hb.addWidget(ico, 0, Qt.AlignTop)
        hb.addWidget(top, 1)
        lay.addLayout(hb)

        meta_bits = [cat]
        nm = clean_name(row)
        if nm:
            meta_bits.append(nm[:16])
        if row.get("deadline"):
            meta_bits.append(f"截止 {row['deadline']}")
        if row.get("amount"):
            meta_bits.append(f"¥{row['amount']}")
        m = QLabel(" · ".join(meta_bits))
        m.setStyleSheet(f"color:{p['ink3']};font-size:10.5px;background:transparent;")
        lay.addWidget(m)

    def mousePressEvent(self, e):
        Detail(self.row, self.window()).exec()


class Detail(QDialog):
    def __init__(self, row: dict, parent=None):
        super().__init__(parent)
        win = parent
        p = getattr(win, "p", None) or THEMES[DEFAULT_THEME]
        self.setWindowTitle("邮件详情")
        self.setWindowFlags(self.windowFlags() | Qt.WindowStaysOnTopHint)
        self.resize(430, 380)
        bg = QColor(*p["bg1"]).name()
        self.setStyleSheet(f"QDialog{{background:{bg};}}")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(22, 20, 22, 18)
        lay.setSpacing(10)

        def lab(text, size=12, color=None, bold=False):
            l = QLabel(text)
            l.setWordWrap(True)
            l.setStyleSheet(f"color:{color or p['ink2']};font-size:{size}px;"
                            f"font-weight:{600 if bold else 400};background:transparent;")
            lay.addWidget(l)
            return l

        lab(row.get("subject") or "(无主题)", 14, p["ink"], True)
        meta = "  ·  ".join(x for x in [
            clean_name(row),
            (row.get("date") or "")[:16],
            row.get("category"),
        ] if x)
        lab(meta, 11, p["ink3"])
        lay.addSpacing(4)
        lab(row.get("summary") or "—", 12.5, p["ink"])
        if row.get("deadline"):
            lab(f"截止时间：{row['deadline']}", 12, p["hot"])
        if row.get("amount"):
            lab(f"金额：¥{row['amount']}", 12, p["warn"])
        todos = row.get("todos") or []
        if isinstance(todos, str):
            todos = []
        if todos:
            lab("待办", 11, p["ink3"])
            for t in todos:
                lab(f"○  {t}", 12, p["ink2"])
        tags = row.get("tags") or []
        if isinstance(tags, str):
            tags = []
        if tags:
            lab("　".join(f"#{t}" for t in tags), 11, p["accent"])

        lay.addStretch(1)
        btn = QLabel("按 Esc 关闭")
        btn.setAlignment(Qt.AlignCenter)
        btn.setStyleSheet(f"color:{p['ink3']};font-size:10.5px;")
        lay.addWidget(btn)


class MailWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.p = THEMES[resolve_theme()]
        p = self.p
        self.expanded = False
        self.drag_from = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(self._saved_width())

        self.root = QVBoxLayout(self)
        self.root.setContentsMargins(18, 12, 18, 10)
        self.root.setSpacing(5)

        head_row = QHBoxLayout()
        self.title = QLabel("MailMind")
        self.title.setStyleSheet(f"color:{p['ink']};font-size:13px;font-weight:700;background:transparent;")
        self.updated = QLabel("")
        self.updated.setAlignment(Qt.AlignRight)
        self.updated.setStyleSheet(f"color:{p['ink3']};font-size:10px;background:transparent;")
        head_row.addWidget(self.title)
        head_row.addStretch(1)
        head_row.addWidget(self.updated)
        self.root.addLayout(head_row)

        self.big = QLabel()
        self.big.setStyleSheet(f"color:{p['ink']};background:transparent;")
        self.root.addWidget(self.big)

        self.mix = QLabel()
        self.mix.setStyleSheet(f"color:{p['ink2']};font-size:11.5px;background:transparent;")
        self.root.addWidget(self.mix)

        self.previewBox = QWidget()
        self.previewBox.setStyleSheet("background:transparent;")
        self.preview = QVBoxLayout(self.previewBox)
        self.preview.setContentsMargins(0, 0, 0, 0)
        self.preview.setSpacing(5)
        self.root.addWidget(self.previewBox)

        self.listwrap = QScrollArea()
        self.listwrap.setWidgetResizable(True)
        self.listwrap.setFrameShape(QFrame.NoFrame)
        self.listwrap.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.listwrap.setStyleSheet("QScrollArea{background:transparent;border:0;}"
                                    "QScrollBar:vertical{width:4px;background:transparent;}"
                                    "QScrollBar::handle:vertical{background:rgba(255,255,255,.22);"
                                    "border-radius:2px;}")
        self.inner = QWidget()
        self.inner.setStyleSheet("background:transparent;")
        self.inlay = QVBoxLayout(self.inner)
        self.inlay.setContentsMargins(0, 0, 4, 0)
        self.inlay.setSpacing(5)
        self.listwrap.setWidget(self.inner)
        self.listwrap.hide()
        self.root.addWidget(self.listwrap, 1)

        self.hint = QLabel("点击标题展开")
        self.hint.setAlignment(Qt.AlignCenter)
        self.hint.setStyleSheet(f"color:{p['ink3']};font-size:10px;background:transparent;")
        self.hint.hide()
        self.root.addWidget(self.hint)

        self.refresh()
        self._fit()
        self.place()
        self.schedule()

    # ---- 玻璃底
    def paintEvent(self, ev):
        p = self.p
        pa = QPainter(self)
        pa.setRenderHint(QPainter.Antialiasing)
        r = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        path = QPainterPath()
        path.addRoundedRect(r, 20, 20)
        pa.setClipPath(path)

        g = QLinearGradient(0, 0, 0, self.height())
        g.setColorAt(0, QColor(p["bg1"][0], p["bg1"][1], p["bg1"][2], int(p["bg1"][3] * ALPHA)))
        g.setColorAt(1, QColor(p["bg2"][0], p["bg2"][1], p["bg2"][2], int(p["bg2"][3] * ALPHA)))
        pa.fillPath(path, g)

        # 顶部弧面高光
        rg = QRadialGradient(self.width() * 0.34, -self.height() * 0.18, self.width() * 0.95)
        rg.setColorAt(0, QColor(*p["shine"]))
        rg.setColorAt(0.42, QColor(p["shine"][0], p["shine"][1], p["shine"][2],
                                   int(p["shine"][3] * 0.28)))
        rg.setColorAt(1, QColor(255, 255, 255, 0))
        pa.fillPath(path, rg)

        # 镜面光斑
        sp = QRadialGradient(self.width() * 0.24, 5, 22)
        sp.setColorAt(0, QColor(*p["spec"]))
        sp.setColorAt(1, QColor(255, 255, 255, 0))
        pa.fillPath(path, sp)

        pa.setClipping(False)
        pa.setPen(QPen(QColor(*p["border"]), 1))
        pa.drawRoundedRect(r, 20, 20)

        # 右下角缩放把手
        pa.setPen(QPen(QColor(255, 255, 255, 58), 1.4))
        for i in range(3):
            d = 4 + i * 4
            pa.drawLine(self.width() - 9 - d, self.height() - 9,
                        self.width() - 9, self.height() - 9 - d)

    # ---- 位置：右上角，避开任务栏
    def place(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        self.move(scr.right() - self.width() - 22, scr.top() + 22)

    # ---- 刷新
    def refresh(self):
        p = self.p
        d = summarise()
        t_all, t_v, t_n = d["today"]
        y_all, y_v, y_n = d["yday"]
        self.big.setText(
            f"<span style='font-size:26px;font-weight:700;color:{p['ink']}'>{len(t_all)}</span>"
            f"<span style='font-size:11px;color:{p['ink2']}'> 封 · 今天</span>"
            f"<span style='color:{p['ink3']}'>　　</span>"
            f"<span style='font-size:26px;font-weight:700;color:{p['ink2']}'>{len(y_all)}</span>"
            f"<span style='font-size:11px;color:{p['ink2']}'> 封 · 昨天</span>"
        )
        self.mix.setText(
            f"有效 {len(t_v) + len(y_v)} 封　·　推广/垃圾 {len(t_n) + len(y_n)} 封"
            if (len(t_v) + len(y_v) + len(t_n) + len(y_n))
            else "这两天没有新邮件"
        )
        self.updated.setText(datetime.now().strftime("%H:%M 已同步"))

        # 折叠态：只露出最该看的一条
        while self.preview.count():
            w = self.preview.takeAt(0).widget()
            if w:
                w.deleteLater()
        for r, n in group(t_v + y_v)[:1]:
            self.preview.addWidget(Item(r, self, n, p))
        if not (t_v + y_v):
            tip = QLabel("没有需要处理的邮件，安静。")
            tip.setStyleSheet(f"color:{p['ink3']};font-size:11px;background:transparent;")
            self.preview.addWidget(tip)

        if self.expanded:
            self.build_list(d)
        self._fit()

    def build_list(self, d):
        p = self.p
        while self.inlay.count():
            w = self.inlay.takeAt(0).widget()
            if w:
                w.deleteLater()

        def section(text, color=None):
            l = QLabel(text)
            l.setStyleSheet(f"color:{color or p['ink3']};font-size:10px;"
                            f"letter-spacing:1px;background:transparent;")
            self.inlay.addWidget(l)

        if not d["today"][0] and not d["yday"][0]:
            section("还没扫到邮件，先跑一次 mailmind scan", p["ink3"])
            self._fit_safe()
            return

        for label, key in (("今天", "today"), ("昨天", "yday")):
            all_r, v, n = d[key]
            if not all_r:
                continue
            section(f"{label} · 有效 {len(v)}　推广 {len(n)}", p["ink2"])
            for r, cnt in group(v):
                self.inlay.addWidget(Item(r, self, cnt, p))
            if n:
                section(f"{label} · 推广与垃圾（{len(n)}）")
                for r, cnt in group(n):
                    self.inlay.addWidget(Item(r, self, cnt, p))
        self.inlay.activate()
        self.inner.adjustSize()
        self.inlay.addStretch(1)
        self._fit()

    def _saved_width(self) -> int:
        try:
            v = int(json.loads((ROOT / "data" / "widget.json").read_text()).get("width", W))
        except Exception:
            v = W
        return max(MIN_W, min(MAX_W, v))

    def _save_width(self):
        try:
            (ROOT / "data" / "widget.json").write_text(json.dumps({"width": self.width()}))
        except Exception:
            pass

    def _fit_safe(self):
        self.inlay.activate()
        self.inner.adjustSize()
        self._fit()

    def _fit(self):
        """按内容算高度，不留死白。展开态封顶在屏幕 62%。"""
        m = self.root.contentsMargins()
        fixed = sum(w.sizeHint().height() for w in (self.title, self.big, self.mix))
        fixed += self.root.spacing() * 3
        if self.expanded:
            fixed += self.hint.sizeHint().height()
        if self.expanded:
            avail = int(QGuiApplication.primaryScreen().availableGeometry().height() * 0.62)
            inner_h = sum(
                self.inlay.itemAt(i).widget().sizeHint().height()
                for i in range(self.inlay.count())
                if self.inlay.itemAt(i).widget()) + 5 * max(0, self.inlay.count() - 1)
            body = min(inner_h + 6, max(H_MIN, avail - fixed))
        else:
            body = self.previewBox.sizeHint().height()
        self.setFixedHeight(max(H_MIN, int(m.top() + m.bottom() + fixed + body + 4)))

    def toggle(self):
        self.expanded = not self.expanded
        self.listwrap.setVisible(self.expanded)
        self.previewBox.setVisible(not self.expanded)
        self.hint.setText("点标题收起" if self.expanded else "点标题展开")
        self.hint.setVisible(self.expanded)
        if self.expanded:
            self.build_list(summarise())
        self._fit()
        self.place()

    # ---- 定时：随机 4~6 分钟，不显得像打点
    def schedule(self):
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self._tick)
        self.timer.start(int(random.uniform(240, 360) * 1000))

    def _tick(self):
        self.refresh()
        self.schedule()

    # ---- 交互
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            pos = e.position()
            if pos.x() > self.width() - 20 and pos.y() > self.height() - 20:
                self._resizing = True
                self._resize_x0 = e.globalPosition().x()
                self._resize_w0 = self.width()
                return
            self.drag_from = e.globalPosition().toPoint() - self.frameGeometry().topLeft()
            self._maybe_toggle = e.position().y() < 62

    def mouseMoveEvent(self, e):
        if getattr(self, "_resizing", False) and e.buttons() & Qt.LeftButton:
            w = self._resize_w0 + (e.globalPosition().x() - self._resize_x0)
            self.setFixedWidth(int(max(MIN_W, min(MAX_W, w))))
            self._fit()
            return
        pos = e.position()
        if pos.x() > self.width() - 20 and pos.y() > self.height() - 20:
            self.setCursor(Qt.SizeFDiagCursor)
        else:
            self.setCursor(Qt.ArrowCursor)
        if self.drag_from and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self.drag_from)
            self._maybe_toggle = False

    def mouseReleaseEvent(self, e):
        if getattr(self, "_resizing", False):
            self._resizing = False
            self._save_width()
            self.place()
            return
        if getattr(self, "_maybe_toggle", False) and self.drag_from is not None:
            self.toggle()
        self._maybe_toggle = False
        self.drag_from = None

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.expanded:
            self.toggle()


def main() -> int:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)
    f = QFont("Noto Sans CJK SC")
    f.setPointSize(10)
    app.setFont(f)
    w = MailWidget()
    w.show()

    shot = os.environ.get("MAILMIND_SHOT")
    if shot:
        collapsed = os.environ.get("MAILMIND_SHOT_COLLAPSED") == "1"

        def snap():
            if not collapsed:
                w.toggle()
            QTimer.singleShot(600, lambda: (w.grab().save(shot), app.quit()))

        QTimer.singleShot(900, snap)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
