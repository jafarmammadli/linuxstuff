import sys

from PyQt6.QtCore import QEvent, QSettings, Qt, QThreadPool
from PyQt6.QtGui import QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import QApplication, QHBoxLayout, QMainWindow, QPushButton, QStackedWidget, QVBoxLayout, QWidget

from . import __version__, ui
from .pages import ALL


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("kaliControl")
        self.setMinimumSize(1020, 660)
        self.resize(1180, 780)
        root = QWidget()
        self.setCentralWidget(root)
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setObjectName("sidebar")
        side.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        side.setFixedWidth(222)
        v = QVBoxLayout(side)
        v.setContentsMargins(14, 22, 14, 16)
        v.setSpacing(4)
        brand = QHBoxLayout()
        logo = ui.label()
        logo.setPixmap(ui.icon("shield", ui.BLUE, 28))
        brand.addWidget(logo)
        name = ui.label("kaliControl")
        name.setStyleSheet("font-size: 18px; font-weight: 700;")
        brand.addWidget(name, 1)
        brand.setContentsMargins(8, 0, 0, 16)
        v.addLayout(brand)
        h.addWidget(side)
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        self.toast = ui.Toast(root)
        self.nav, self.pages = [], [None] * len(ALL)  # pages are built when first opened
        for i, cls in enumerate(ALL):
            b = QPushButton(ui.nav_icon(cls.icon), "  " + cls.title.replace("&", "&&"))
            b.setObjectName("nav")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setIconSize(ui.QSize(20, 20))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _, i=i: self.go(i))
            v.addWidget(b)
            self.nav.append(b)
            QShortcut(QKeySequence(f"Ctrl+{(i + 1) % 10}"), self, activated=lambda i=i: self.go(i))
        QShortcut(QKeySequence("Ctrl+Q"), self, activated=self.close)
        v.addStretch()
        v.addWidget(ui.label(f"Version {__version__}", "small"))
        self.settings = QSettings("kaliControl", "kaliControl")
        if geo := self.settings.value("geometry"):
            self.restoreGeometry(geo)
        self.go(0)

    def go(self, i):
        self.nav[i].setChecked(True)
        if self.pages[i] is None:
            self.pages[i] = ALL[i](self)
            self.stack.addWidget(self.pages[i])
        self.stack.setCurrentWidget(self.pages[i])

    def console(self, title, argv, done=None):
        d = ui.Console(self, title, argv, done)
        d.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        d.open()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.toast.place()

    def changeEvent(self, e):
        """Stop reading the system while minimized."""
        super().changeEvent(e)
        if e.type() != QEvent.Type.WindowStateChange or not (page := self.stack.currentWidget()):
            return
        if self.isMinimized():
            page.timer.stop()
        elif page.isVisible() and page.interval and not page.timer.isActive():
            page.resume()

    def closeEvent(self, e):
        self.settings.setValue("geometry", self.saveGeometry())
        super().closeEvent(e)


def make_app(argv):
    app = QApplication(argv)
    app.setApplicationName("kaliControl")
    app.setDesktopFileName("kalicontrol")
    app.setStyle("Fusion")
    app.setStyleSheet(ui.QSS)
    app.setWindowIcon(QIcon(ui.icon("shield", ui.BLUE, 64)))
    return app


def main():
    app = make_app(sys.argv)
    w = Window()
    w.show()
    code = app.exec()
    QThreadPool.globalInstance().waitForDone(5000)  # let running reads finish before Qt goes away
    return code
