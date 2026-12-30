"""Look and feel: colours, stylesheet, icons and the small set of widgets every page uses."""
import functools
from collections import deque

from PyQt6.QtCore import (QByteArray, QEasingCurve, QPointF, QProcess, QPropertyAnimation, QRectF, QSize, Qt,
                          QTimer, pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (QAbstractButton, QComboBox, QDialog, QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel,
                             QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider,
                             QVBoxLayout, QWidget)

from . import core

BG, SIDE, CARD, CARD2, LINE = "#0D1017", "#10141D", "#161B26", "#1E2533", "#262E3E"
TEXT, MUTED = "#E8ECF4", "#8D98AD"
BLUE, GREEN, AMBER, RED, VIOLET = "#4C8DFF", "#3ECF8E", "#F5B041", "#F0616D", "#A78BFA"

QSS = f"""
* {{ color: {TEXT}; font-size: 13px; outline: none; }}
QMainWindow, QDialog, #page {{ background: {BG}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
#sidebar {{ background: {SIDE}; border-right: 1px solid {LINE}; }}
#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}
#h1 {{ font-size: 25px; font-weight: 700; }}
#h2 {{ font-size: 15px; font-weight: 600; }}
#big {{ font-size: 24px; font-weight: 700; }}
#muted, #sub {{ color: {MUTED}; }}
#small {{ color: {MUTED}; font-size: 12px; }}
#rowtitle {{ font-weight: 600; }}
#line {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
#notice {{ background: #2A2313; border: 1px solid #57461B; border-radius: 12px; }}
#toast {{ background: {CARD2}; border: 1px solid {LINE}; border-radius: 12px; padding: 11px 18px; font-weight: 600; }}
QPushButton {{ background: {CARD2}; border: 1px solid {LINE}; border-radius: 9px; padding: 7px 15px; font-weight: 600; }}
QPushButton:hover {{ background: #283145; }}
QPushButton:focus {{ border-color: {BLUE}; }}
QPushButton:pressed {{ background: {LINE}; }}
QPushButton:disabled {{ color: #59637A; background: {CARD}; }}
QPushButton#primary {{ background: #2F6FE4; border-color: #2F6FE4; color: white; }}
QPushButton#primary:hover {{ background: #3F7DF0; }}
QPushButton#primary:disabled {{ background: {CARD}; border-color: {LINE}; color: #59637A; }}
QPushButton#danger {{ color: {RED}; }}
QPushButton#nav {{ background: transparent; border: 1px solid transparent; border-radius: 10px; text-align: left;
  padding: 10px 12px; color: {MUTED}; }}
QPushButton#nav:hover {{ background: {CARD}; color: {TEXT}; }}
QPushButton#nav:checked {{ background: #1B2944; color: white; }}
QPushButton#nav:focus {{ border-color: #35528A; }}
QPushButton#chip {{ border-radius: 15px; padding: 6px 14px; color: {MUTED}; }}
QPushButton#chip:checked {{ background: #1B2944; border-color: {BLUE}; color: white; }}
QLineEdit, QComboBox {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 9px; padding: 8px 12px;
  selection-background-color: #2F6FE4; }}
QLineEdit:focus, QComboBox:focus {{ border-color: {BLUE}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {CARD2}; border: 1px solid {LINE}; selection-background-color: #2F6FE4; }}
QTableWidget {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 12px; gridline-color: transparent;
  selection-background-color: #1B2944; alternate-background-color: #181E2A; }}
QTableWidget::item {{ padding: 4px 10px; border: none; }}
QHeaderView, QHeaderView::section {{ background: {CARD}; color: {MUTED}; border: none; font-weight: 600; }}
QHeaderView::section {{ padding: 9px 10px; border-bottom: 1px solid {LINE}; }}
QPlainTextEdit {{ background: #0A0D13; border: 1px solid {LINE}; border-radius: 10px; padding: 8px;
  font-family: "Fira Code", monospace; font-size: 12px; color: #C6D0E2; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #323C50; border-radius: 3px; min-height: 36px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QSlider::groove:horizontal {{ height: 6px; background: {LINE}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {BLUE}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: white; width: 16px; margin: -5px 0; border-radius: 8px; }}
QSlider::handle:horizontal:focus {{ background: #BFD5FF; }}
QToolTip {{ background: {CARD2}; color: {TEXT}; border: 1px solid {LINE}; padding: 5px; }}
"""

# 24x24 stroke icons
ICONS = {
    "home": "M3 11l9-8 9 8v9a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z",
    "bolt": "M13 2L4 14h7l-1 8 9-12h-7z",
    "battery": "M3 7h14a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H3a1 1 0 0 1-1-1V8a1 1 0 0 1 1-1zM22 10v4M6 10v4M10 10v4",
    "wifi": "M2 9a15 15 0 0 1 20 0M5 13a10 10 0 0 1 14 0M8.5 16.5a5 5 0 0 1 7 0M12 20h.01",
    "shield": "M12 2l8 3v6c0 5-3.5 9-8 11-4.500-2-8-6-8-11V5zM9 12l2 2 4-4",
    "gear": "M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4M16 4v4M8 10v4M14 16v4",
    "list": "M3 5h18v14H3zM3 10h18M9 10v9",
    "tools": "M4 17l6-5-6-5M12 19h8",
    "box": "M21 8l-9-5-9 5v8l9 5 9-5zM3 8l9 5 9-5M12 13v8",
    "info": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 8h.01",
    "leaf": "M5 19C4 10 10 4 20 4c0 10-5 16-13 14M5 21c1-5 4-8 8-10",
    "scale": "M12 4v16M7 20h10M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z",
    "moon": "M20 14A8.500 8.500 0 1 1 10 4a7 7 0 0 0 10 10z",
}


@functools.lru_cache(maxsize=None)
def icon(name, color=MUTED, size=20):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size * 2}" height="{size * 2}" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
           f'<path d="{ICONS[name]}"/></svg>')
    pm = QPixmap.fromImage(QImage.fromData(QByteArray(svg.encode()), "SVG"))
    pm.setDevicePixelRatio(2)
    return pm


def nav_icon(name):
    i = QIcon(icon(name))
    i.addPixmap(icon(name, BLUE), QIcon.Mode.Normal, QIcon.State.On)
    return i


# ---------------------------------------------------------------- basics
def label(text="", name=None, wrap=False):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    if name:
        w.setObjectName(name)
    w.setWordWrap(wrap)
    return w


def button(text, slot=None, kind=None):
    b = QPushButton(text.replace("&", "&&"))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind:
        b.setObjectName(kind)
    if slot:
        b.clicked.connect(lambda: slot())
    return b


def clear(layout):
    while layout.count():
        item = layout.takeAt(0)
        if item.widget():
            item.widget().hide()
            item.widget().deleteLater()
        elif item.layout():
            clear(item.layout())


def confirm(parent, title, text, action="Continue"):
    box = QMessageBox(parent)
    box.setWindowTitle(title)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setText(f"<b>{title}</b>")
    box.setInformativeText(text)
    yes = box.addButton(action, QMessageBox.ButtonRole.AcceptRole)
    box.setDefaultButton(box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole))
    box.exec()
    return box.clickedButton() is yes


class Card(QFrame):
    def __init__(self, title=None, sub=None):
        super().__init__()
        self.setObjectName("card")
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(20, 17, 20, 17)
        self.box.setSpacing(11)
        if title:
            self.box.addWidget(label(title, "h2"))
        if sub:
            self.box.addWidget(label(sub, "small", True))

    def row(self, title, desc="", control=None):
        """A setting: title and plain-language description left, control right."""
        if self.box.count() and getattr(self, "_rows", 0):
            line = QFrame()
            line.setObjectName("line")
            self.box.addWidget(line)
        self._rows = getattr(self, "_rows", 0) + 1
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(0, 3, 0, 3)
        h.setSpacing(18)
        v = QVBoxLayout()
        v.setSpacing(2)
        v.addWidget(label(title, "rowtitle"))
        w.desc = label(desc, "small", True)
        w.desc.setVisible(bool(desc))
        v.addWidget(w.desc)
        h.addLayout(v, 1)
        if control is not None:
            control.setAccessibleName(title)
            h.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
        self.box.addWidget(w)
        return w


class Toggle(QAbstractButton):
    """Animated on/off switch. `changed` only fires for user clicks, never for set()."""
    changed = pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(46, 26)
        self._pos = 0.0
        self.anim = QPropertyAnimation(self, b"pos_", self)
        self.anim.setDuration(140)
        self.anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.toggled.connect(self._slide)
        self.clicked.connect(self.changed.emit)

    def _slide(self, on):
        self.anim.stop()
        self.anim.setEndValue(1.0 if on else 0.0)
        self.anim.start()

    def set(self, on):
        """None means the feature is unavailable."""
        self.setEnabled(on is not None)
        self.setChecked(bool(on))

    def _get(self):
        return self._pos

    def _set(self, v):
        self._pos = v
        self.update()

    pos_ = pyqtProperty(float, _get, _set)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        a, b = QColor("#39445A"), QColor("#2F6FE4")
        mix = QColor(*(round(x + (y - x) * self._pos) for x, y in zip(a.getRgb(), b.getRgb())))
        p.setPen(QPen(QColor("#BFD5FF"), 1.5) if self.hasFocus() else Qt.PenStyle.NoPen)
        p.setBrush(mix)
        p.drawRoundedRect(QRectF(1, 1, 44, 24), 12, 12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("white"))
        p.drawEllipse(QRectF(4 + 20 * self._pos, 4, 18, 18))


class Slider(QSlider):
    """Emits `chosen` once the user settles, not for every pixel."""
    chosen = pyqtSignal(int)

    def __init__(self, lo, hi, step=5):
        super().__init__(Qt.Orientation.Horizontal)
        self.setRange(lo, hi)
        self.setSingleStep(step)
        self.setPageStep(step)
        self.setFixedWidth(220)
        self.setMinimumHeight(24)
        self.timer = QTimer(self, singleShot=True, interval=300)
        self.timer.timeout.connect(lambda: self.chosen.emit(self.value()))
        self.valueChanged.connect(lambda _: self.timer.start())

    def set(self, v):
        self.setEnabled(v is not None)
        if v is not None and not self.isSliderDown() and not self.timer.isActive():
            self.blockSignals(True)
            self.setValue(v)
            self.blockSignals(False)
            self.update()

    def wheelEvent(self, e):
        e.ignore()  # scrolling the page must not change hardware settings


class Combo(QComboBox):
    def __init__(self):
        super().__init__()
        self.setMinimumWidth(130)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(MUTED), 1.8))
        x, y = self.width() - 18, self.height() / 2 - 2
        p.drawPolyline([QPointF(x - 4, y), QPointF(x, y + 4), QPointF(x + 4, y)])

    def wheelEvent(self, e):
        e.ignore()


class Gauge(QWidget):
    def __init__(self, title, color=BLUE, warn=True):
        super().__init__()
        self.warn = warn  # turn amber / red when nearly full
        self.title, self.color, self.value, self.text, self.sub = title, color, 0.0, "–", ""
        self.setMinimumSize(150, 178)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, pct, text, sub=""):
        self.value, self.text, self.sub = max(0.0, min(100.0, pct or 0)), text, sub
        self.setAccessibleName(f"{self.title} {text} {sub}")
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        d = 118
        r = QRectF((self.width() - d) / 2, 8, d, d)
        color = self.color
        if self.warn and self.value >= 75:
            color = RED if self.value >= 90 else AMBER
        p.setPen(QPen(QColor(LINE), 9, cap=Qt.PenCapStyle.RoundCap))
        p.drawArc(r, 225 * 16, -270 * 16)
        if self.value > 0.5:
            p.setPen(QPen(QColor(color), 9, cap=Qt.PenCapStyle.RoundCap))
            p.drawArc(r, 225 * 16, round(-270 * 16 * self.value / 100))
        f = QFont(self.font())
        f.setPixelSize(25)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, self.text)
        f.setPixelSize(13)
        p.setFont(f)
        p.drawText(QRectF(0, 130, self.width(), 20), Qt.AlignmentFlag.AlignCenter, self.title)
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(0, 150, self.width(), 18), Qt.AlignmentFlag.AlignCenter, self.sub)


class Graph(QWidget):
    """Rolling line graph; several series share one scale."""

    def __init__(self, colors, floor=1.0, points=60):
        super().__init__()
        self.colors, self.floor = colors, floor
        self.data = [deque([0.0] * points, maxlen=points) for _ in colors]
        self.setMinimumHeight(110)

    def push(self, *values):
        for d, v in zip(self.data, values):
            d.append(v)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height() - 4
        p.setPen(QPen(QColor(LINE), 1))
        for i in range(4):
            y = 2 + h * i / 3
            p.drawLine(QPointF(0, y), QPointF(w, y))
        top = max(self.floor, *(max(d) for d in self.data)) * 1.1
        for d, c in zip(self.data, self.colors):
            line = QPainterPath()
            for i, v in enumerate(d):
                pt = QPointF(w * i / (len(d) - 1), 2 + h * (1 - v / top))
                line.lineTo(pt) if i else line.moveTo(pt)
            fill = QPainterPath(line)
            fill.lineTo(w, h + 2)
            fill.lineTo(0, h + 2)
            g = QLinearGradient(0, 0, 0, h)
            a, b = QColor(c), QColor(c)
            a.setAlpha(70)
            b.setAlpha(0)
            g.setColorAt(0, a)
            g.setColorAt(1, b)
            p.fillPath(fill, g)
            p.setPen(QPen(QColor(c), 2))
            p.drawPath(line)


class ModeCard(QAbstractButton):
    """Big selectable tile, used for the power modes."""

    def __init__(self, ic, title, desc, color):
        super().__init__()
        self.ic, self.title, self.desc, self.color = ic, title, desc, color
        self.setCheckable(True)
        self.setAccessibleName(f"{title}. {desc}")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(170, 132)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(220, 132)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self.isEnabled():
            p.setOpacity(0.4)
        on, c = self.isChecked(), QColor(self.color)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setBrush(QColor(CARD2 if self.underMouse() and not on else CARD))
        p.setPen(QPen(c if on or self.hasFocus() else QColor(LINE), 2 if on else 1))
        p.drawRoundedRect(r, 14, 14)
        if on:
            c.setAlpha(28)
            p.setBrush(c)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(r, 14, 14)
        p.drawPixmap(18, 18, icon(self.ic, self.color if on else MUTED, 26))
        f = QFont(self.font())
        f.setPixelSize(15)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(18, 54, r.width() - 30, 22), Qt.AlignmentFlag.AlignVCenter, self.title)
        f.setBold(False)
        f.setPixelSize(12)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(18, 78, r.width() - 32, 44), Qt.TextFlag.TextWordWrap, self.desc)
        if on:
            f.setBold(True)
            f.setPixelSize(11)
            p.setFont(f)
            p.setPen(QColor(self.color))
            p.drawText(QRectF(0, 18, r.width() - 16, 20), Qt.AlignmentFlag.AlignRight, "ACTIVE")


class Toast(QLabel):
    def __init__(self, parent):
        super().__init__(parent)
        self.setObjectName("toast")
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.fx = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.fx)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.hide)
        self.hide()

    def show_message(self, text, ok=True):
        self.setStyleSheet(f"border-color: {GREEN if ok else RED};")
        self.setText(text[:240])
        self.setFixedWidth(min(520, self.fontMetrics().horizontalAdvance(self.text()) + 60))
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self.timer.start(3200 if ok else 6500)

    def place(self):
        p = self.parentWidget()
        self.move(p.width() - self.width() - 26, p.height() - self.height() - 24)


class Console(QDialog):
    """Runs one long command and streams its output."""

    def __init__(self, parent, title, argv, done=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(760, 460)
        self.done_cb = done
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(12)
        v.addWidget(label(title, "h2"))
        self.state = label("Working…", "muted")
        v.addWidget(self.state)
        self.out = QPlainTextEdit(readOnly=True)
        self.out.setMaximumBlockCount(5000)
        v.addWidget(self.out, 1)
        self.close_btn = button("Close", self.accept)
        self.close_btn.setEnabled(False)
        v.addWidget(self.close_btn, 0, Qt.AlignmentFlag.AlignRight)
        self.proc = QProcess(self)
        self.proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self.proc.readyReadStandardOutput.connect(self._read)
        self.proc.finished.connect(lambda code, _: self._end(code == 0))
        self.proc.errorOccurred.connect(
            lambda e: self._end(False) if e == QProcess.ProcessError.FailedToStart else None)
        self.proc.start(argv[0], argv[1:])

    def _read(self):
        text = bytes(self.proc.readAllStandardOutput()).decode(errors="replace")
        self.out.appendPlainText(text.replace("\r", "\n").rstrip("\n"))

    def _end(self, ok):
        self.state.setText("Finished successfully" if ok else "Did not finish. The output below says why.")
        self.state.setStyleSheet(f"color: {GREEN if ok else RED};")
        self.close_btn.setEnabled(True)
        if self.done_cb:
            self.done_cb(ok)

    def reject(self):
        # Interrupting apt half way can break packages, so the window stays until it ends.
        if self.close_btn.isEnabled():
            super().reject()


# ---------------------------------------------------------------- page base
class Page(QWidget):
    title = subtitle = icon = ""
    interval = 0  # ms between refresh() calls while the page is visible
    scroll = True

    def __init__(self, window):
        super().__init__()
        self.win = window
        self.setObjectName("page")
        self.busy = self.stale = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        body = QWidget()
        self.box = QVBoxLayout(body)
        self.box.setContentsMargins(32, 26, 32, 28)
        self.box.setSpacing(16)
        head = QHBoxLayout()
        t = QVBoxLayout()
        t.setSpacing(3)
        t.addWidget(label(self.title, "h1"))
        t.addWidget(label(self.subtitle, "sub", True))
        head.addLayout(t, 1)
        self.head = head
        self.box.addLayout(head)
        if self.scroll:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            area.setWidget(body)
            outer.addWidget(area)
        else:
            outer.addWidget(body)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.build()
        if self.scroll:
            self.box.addStretch()

    def build(self):
        pass

    def refresh(self):
        pass

    def showEvent(self, e):
        super().showEvent(e)
        if not self.window().isMinimized():
            self.resume()

    def hideEvent(self, e):
        self.timer.stop()
        super().hideEvent(e)

    def resume(self):
        self.refresh()
        if self.interval:
            self.timer.start(self.interval)

    def load(self, fn, show):
        """Read data in the background, at most one read at a time."""
        if self.busy:
            return
        self.busy = True

        def done(result):
            self.busy = False
            if self.stale:  # read before the last change was made: showing it would flip the switch back
                self.stale = False
                self.refresh()
            elif result is not None:
                show(result)
        core.background(fn, done)

    def act(self, fn, success, after=None):
        """Do something in the background, report the result, then re-read the real state."""
        def done(r):
            ok, msg = r or (False, "Something went wrong")
            self.win.toast.show_message(success if ok else msg, ok)
            self.stale = self.busy
            (after or self.refresh)()
        core.background(fn, done)

    def root(self, *args, success="Done", after=None):
        self.act(lambda: core.helper(*args), success, after)

    def notice(self, text):
        f = QFrame()
        f.setObjectName("notice")
        h = QHBoxLayout(f)
        h.setContentsMargins(16, 12, 16, 12)
        lab = label(text, wrap=True)
        lab.setStyleSheet("color: #F2D08A;")
        h.addWidget(lab)
        self.box.addWidget(f)
        f.text = lab
        return f
