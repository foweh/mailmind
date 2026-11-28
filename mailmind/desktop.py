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
from PySide6.QtGui import (QColor, QFont, QGuiApplication, QImage, QLinearGradient,
                           QPainter, QPainterPath, QPen, QPixmap, QRadialGradient)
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


GLASS_R = 20


def frost_under(x: int, y: int, w: int, h: int) -> QImage | None:
    """把窗口背后那块桌面抓下来做模糊，充当真正的水磨底（X11 有效，Wayland 拿不到就返回 None）。"""
    w, h = int(w), int(h)
    if w <= 4 or h <= 4:
        return None
    scr = QGuiApplication.primaryScreen()
    if scr is None:
        return None
    shot = scr.grabWindow(0, int(x), int(y), w, h)
    if shot.isNull() or shot.width() < 4:
        return None
    img = shot.toImage().convertToFormat(QImage.Format_ARGB32_Premultiplied)
    # 三次降采样/升采样，比高斯便宜，肉眼看是同一回事
    a = img.scaled(max(2, w // 18), max(2, h // 18), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    b = a.scaled(max(4, w // 7), max(4, h // 7), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    return b.scaled(w, h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)


def paint_glass(w, pa: QPainter, p: dict, radius: int = GLASS_R, handle: bool = False,
                frost: QImage | None = None):
    """把浮窗那层玻璃画到任意 widget 上：模糊桌面 + 底色渐变 + 顶部弧面高光 + 镜面光斑。"""
    pa.setRenderHint(QPainter.Antialiasing)
    r = QRectF(0.5, 0.5, w.width() - 1, w.height() - 1)
    path = QPainterPath()
    path.addRoundedRect(r, radius, radius)
    pa.setClipPath(path)

    if frost is not None and not frost.isNull():
        pa.drawImage(r, frost)
        pa.fillPath(path, QColor(0, 0, 0, 24))      # 轻压暗，白字才有对比

    ka = 0.54 if (frost is not None and not frost.isNull()) else ALPHA
    g = QLinearGradient(0, 0, 0, w.height())
    g.setColorAt(0, QColor(p["bg1"][0], p["bg1"][1], p["bg1"][2], int(p["bg1"][3] * ka)))
    g.setColorAt(1, QColor(p["bg2"][0], p["bg2"][1], p["bg2"][2], int(p["bg2"][3] * ka)))
    pa.fillPath(path, g)

    rg = QRadialGradient(w.width() * 0.34, -w.height() * 0.28, w.width() * 1.05)
    rg.setColorAt(0, QColor(*p["shine"]))
    rg.setColorAt(0.40, QColor(p["shine"][0], p["shine"][1], p["shine"][2], int(p["shine"][3] * 0.24)))
    rg.setColorAt(1, QColor(255, 255, 255, 0))
    pa.fillPath(path, rg)

    sp = QRadialGradient(w.width() * 0.26, 5, 26)
    sp.setColorAt(0, QColor(*p["spec"]))
    sp.setColorAt(1, QColor(255, 255, 255, 0))
    pa.fillPath(path, sp)

    pa.setClipping(False)
    pa.setPen(QPen(QColor(*p["border"]), 1))
    pa.drawRoundedRect(r, radius, radius)

    if handle:
        pa.setPen(QPen(QColor(255, 255, 255, 58), 1.4))
        for i in range(3):
            d = 4 + i * 4
            pa.drawLine(w.width() - 9 - d, w.height() - 9, w.width() - 9, w.height() - 9 - d)


class CollapseBtn(QWidget):
    """左侧的收起图标：一个向下的细箭头，点一下弹窗收回去。"""

    def __init__(self, p: dict, parent=None):
        super().__init__(parent)
        self.p = p
        self.setFixedSize(26, 26)
        self.setCursor(Qt.PointingHandCursor)
        self.hover = False
        self.clicked = None

    def enterEvent(self, e):
        self.hover = True
        self.update()

    def leaveEvent(self, e):
        self.hover = False
        self.update()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.clicked:
            self.clicked()

    def paintEvent(self, e):
        p = self.p
        pa = QPainter(self)
        pa.setRenderHint(QPainter.Antialiasing)
        if self.hover:
            pa.setPen(Qt.NoPen)
            pa.setBrush(QColor(255, 255, 255, 26))
            pa.drawEllipse(QRectF(1, 1, 24, 24))
        pa.setPen(QPen(QColor(p["ink"] if self.hover else p["ink2"]), 1.7))
        pa.setBrush(Qt.NoBrush)
        # 向下 chevron：点一下收起
        pa.drawLine(8.5, 9.5, 13, 14)
        pa.drawLine(17.5, 9.5, 13, 14)


class Detail(QDialog):
    """点邮件弹出来的详情窗：和浮窗同一套玻璃，贴在浮窗现在的位置，没有关闭 X。"""

    def __init__(self, row: dict, parent=None):
        super().__init__(parent)
        win = parent
        p = getattr(win, "p", None) or THEMES[DEFAULT_THEME]
        self.p = p
        self._drag = None
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Dialog | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setModal(True)
        self.setFixedWidth(424)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 16, 20, 16)
        outer.setSpacing(10)

        head = QHBoxLayout()
        head.setSpacing(8)
        self.btn = CollapseBtn(p, self)
        self.btn.clicked = self.reject
        head.addWidget(self.btn)
        subj = QLabel(row.get("subject") or "(无主题)")
        subj.setWordWrap(True)
        subj.setStyleSheet(f"color:{p['ink']};font-size:15px;font-weight:600;"
                           f"line-height:150%;background:transparent;")
        head.addWidget(subj, 1)
        outer.addLayout(head)

        meta = "  ·  ".join(x for x in [
            clean_name(row),
            (row.get("date") or "")[:16],
            row.get("category"),
        ] if x)
        m = QLabel(meta)
        m.setWordWrap(True)
        m.setStyleSheet(f"color:{p['ink3']};font-size:11px;background:transparent;")
        outer.addWidget(m)

        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:rgba(255,255,255,.10);border:0;")
        outer.addWidget(line)

        # 正文放进可滚动区，长邮件不会把窗口撑到屏幕外
        box = QWidget()
        box.setStyleSheet("background:transparent;")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(0, 0, 4, 0)
        bl.setSpacing(7)

        body = QLabel()
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setText(self._rich(row, p))
        body.setStyleSheet(f"color:{p['ink2']};font-size:12.5px;background:transparent;")
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setFixedWidth(376)          # 先定宽，富文本才知道怎么换行、多高
        bl.addWidget(body)

        todos = row.get("todos") or []
        if isinstance(todos, str):
            todos = []
        if todos:
            t = QLabel("　".join(f"○ {x}" for x in todos))
            t.setWordWrap(True)
            t.setStyleSheet(f"color:{p['ink']};font-size:12px;background:transparent;")
            bl.addWidget(t)

        tags = row.get("tags") or []
        if isinstance(tags, str):
            tags = []
        if tags:
            g = QLabel("　".join(f"#{x}" for x in tags))
            g.setWordWrap(True)
            g.setStyleSheet(f"color:{p['accent']};font-size:11px;background:transparent;")
            bl.addWidget(g)
        bl.addStretch(1)

        self.body = QScrollArea()
        self.body.setWidgetResizable(True)
        self.body.setFrameShape(QFrame.NoFrame)
        self.body.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.body.setWidget(box)
        self.body.setStyleSheet("QScrollArea{background:transparent;border:0;}"
                                "QScrollBar:vertical{width:4px;background:transparent;}"
                                "QScrollBar::handle:vertical{background:rgba(255,255,255,.22);"
                                "border-radius:2px;}")
        self.body.setMinimumHeight(16)
        outer.addWidget(self.body, 1)

        tip = QLabel("点左上角箭头收起 · Esc 也行")
        tip.setAlignment(Qt.AlignRight)
        tip.setStyleSheet(f"color:{p['ink3']};font-size:10px;background:transparent;")
        outer.addWidget(tip)

        # 高度按内容算：短邮件就短窗口，别留一大片空
        bl.activate()
        box.adjustSize()
        self.adjustSize()
        cap = int(QGuiApplication.primaryScreen().availableGeometry().height() * 0.62)
        head_h = self.height() - self.body.height()
        body_h = min(max(18, box.sizeHint().height()), max(80, cap - head_h))
        self.body.setFixedHeight(int(body_h))
        self.adjustSize()

        self._anchor()
        self._frost = frost_under(self.x(), self.y(), self.width(), self.height())

    @staticmethod
    def _rich(row: dict, p: dict) -> str:
        bits = []
        s = (row.get("summary") or "").strip()
        if s:
            bits.append(s.replace("\n", "<br>"))
        if row.get("deadline"):
            bits.append(f"<span style='color:{p['hot']}'>截止 {row['deadline']}</span>")
        if row.get("amount"):
            bits.append(f"<span style='color:{p['warn']}'>¥{row['amount']}</span>")
        return "<br>".join(bits) or "—"

    def _anchor(self):
        """先认你上次把它拖到哪；没有记录才跟着浮窗走（优先贴左边，放不下换右边）。"""
        win = self.parent()
        scr = QGuiApplication.primaryScreen().availableGeometry()

        saved = self._saved_pos()
        if saved:
            sx, sy = saved
            if (scr.left() - 20 <= sx <= scr.right() - self.width() + 20
                    and scr.top() - 20 <= sy <= scr.bottom() - self.height() + 20):
                self.move(min(max(scr.left() + 8, sx), scr.right() - self.width() - 8),
                          min(max(scr.top() + 8, sy), scr.bottom() - self.height() - 8))
                return

        gap = 10
        if win is not None:
            geo = win.frameGeometry()
            left = geo.left() - self.width() - gap
            right = geo.right() + gap
            if left >= scr.left() + 8:
                x = left
            elif right + self.width() <= scr.right() - 8:
                x = right
            else:
                x = geo.left() + 14
            y = geo.top()
        else:
            x = scr.right() - self.width() - 22
            y = scr.top() + 22
        x = min(max(scr.left() + 8, x), scr.right() - self.width() - 8)
        y = min(max(scr.top() + 8, y), scr.bottom() - self.height() - 8)
        self.move(int(x), int(y))

    # 位置记忆
    @staticmethod
    def _json() -> Path:
        return ROOT / "data" / "widget.json"

    def _saved_pos(self):
        try:
            d = json.loads(self._json().read_text())
            if "detail_x" in d and "detail_y" in d:
                return int(d["detail_x"]), int(d["detail_y"])
        except Exception:
            pass
        return None

    def _save_pos(self):
        try:
            f = self._json()
            d = json.loads(f.read_text()) if f.exists() else {}
            d.update(detail_x=self.x(), detail_y=self.y())
            f.write_text(json.dumps(d))
        except Exception:
            pass

    # 玻璃背景 + 可拖动
    def paintEvent(self, e):
        pa = QPainter(self)
        paint_glass(self, pa, self.p, 22, frost=getattr(self, "_frost", None))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            self._save_pos()
        self._drag = None

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_Escape, Qt.Key_Return, Qt.Key_Enter):
            self.reject()
            return
        super().keyPressEvent(e)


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
        pa = QPainter(self)
        paint_glass(self, pa, self.p, GLASS_R, handle=True,
                    frost=getattr(self, "_frost", None))

    def refresh_frost(self):
        # 只在还没显示时抓：显示后再抓会把自己拍进去，糊成一团
        if self.isVisible():
            return
        self._frost = frost_under(self.x(), self.y(), self.width(), self.height())
        self.update()

    # ---- 位置：右上角，避开任务栏
    def place(self):
        scr = QGuiApplication.primaryScreen().availableGeometry()
        pos = self._saved_pos()
        if pos:
            x = min(max(scr.left() + 8, pos[0]), scr.right() - self.width() - 8)
            y = min(max(scr.top() + 8, pos[1]), scr.bottom() - self.height() - 8)
            self.move(int(x), int(y))
        else:
            self.move(scr.right() - self.width() - 22, scr.top() + 22)
        self.refresh_frost()

    def _saved_pos(self):
        """记住你把它拖到哪，重启后还回那儿。"""
        try:
            d = json.loads((ROOT / "data" / "widget.json").read_text())
            if "x" in d and "y" in d:
                return int(d["x"]), int(d["y"])
        except Exception:
            pass
        return None

    def _save_pos(self):
        try:
            f = ROOT / "data" / "widget.json"
            d = json.loads(f.read_text()) if f.exists() else {}
            d.update(x=self.x(), y=self.y(), width=self.width())
            f.write_text(json.dumps(d))
        except Exception:
            pass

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
            f = ROOT / "data" / "widget.json"
            d = json.loads(f.read_text()) if f.exists() else {}
            d.update(width=self.width())
            f.write_text(json.dumps(d))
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
            self.refresh_frost()
            return
        if getattr(self, "_maybe_toggle", False) and self.drag_from is not None:
            self.toggle()
        elif self.drag_from is not None:
            self._save_pos()
            self.refresh_frost()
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
    w.refresh_frost()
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
