import os
import platform
import re
import shutil

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QWidget)

from .. import __version__, core, ui
from .monitor import fill, make_table, selected
from .net import buttons

COMMON = {  # shown first, with plain names
    "ssh.service": "Remote login (SSH)", "apache2.service": "Web server (Apache)",
    "nginx.service": "Web server (nginx)", "postgresql.service": "Database for Metasploit (PostgreSQL)",
    "mariadb.service": "Database (MariaDB)", "docker.service": "Containers (Docker)",
    "bluetooth.service": "Bluetooth", "cups.service": "Printing", "tor.service": "Tor",
    "smbd.service": "Windows file sharing (Samba)", "NetworkManager.service": "Network connections",
}
CRITICAL = ("NetworkManager", "dbus", "systemd-", "display-manager", "sddm", "lightdm", "gdm", "polkit", "user@")


class Services(ui.Page):
    title, icon, interval, scroll = "Services", "gear", 6000, False
    subtitle = "Background programs: start them now, or let them start with Kali"

    def build(self):
        self.find = QLineEdit(placeholderText="Search services…")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(lambda _: self.show_rows())
        row = QHBoxLayout()
        row.addWidget(self.find, 1)
        self.chips = {}
        for k in ("Common", "Running", "All"):
            b = ui.button(k, lambda k=k: self.pick(k), "chip")
            b.setCheckable(True)
            self.chips[k] = b
            row.addWidget(b)
        self.box.addLayout(row)
        self.table = make_table(["Service", "Status", "At startup"])
        self.box.addWidget(self.table, 1)
        row = QHBoxLayout()
        row.addStretch()
        self.start = ui.button("Start", self.toggle, "primary")
        self.restart = ui.button("Restart", lambda: self.do("restart"))
        self.boot = ui.button("Run at startup", self.toggle_boot)
        self.boot.setMinimumWidth(180)
        for b in (self.boot, self.restart, self.start):
            row.addWidget(b)
        self.box.addLayout(row)
        self.table.itemSelectionChanged.connect(self.sync)
        self.rows, self.view = [], "Common"
        self.pick("Common")

    def pick(self, k):
        self.view = k
        for n, b in self.chips.items():
            b.setChecked(n == k)
        self.show_rows()

    def refresh(self):
        def show(rows):
            self.rows = rows
            self.show_rows()
        self.load(core.services, show)

    def show_rows(self):
        q = self.find.text().lower()
        rows = [s for s in self.rows if q in (s["name"] + s["desc"] + COMMON.get(s["name"], "")).lower()]
        if self.view == "Running":
            rows = [s for s in rows if s["active"] == "active"]
        elif self.view == "Common" and not q:
            rows = sorted((s for s in rows if s["name"] in COMMON), key=lambda s: list(COMMON).index(s["name"]))
        state = {"active": ("Running", ui.GREEN), "failed": ("Failed", ui.RED)}
        boot = {"enabled": ("Yes", ui.GREEN), "disabled": ("No", ui.MUTED)}
        fill(self.table, [(s["name"], [
            COMMON.get(s["name"]) or s["name"].removesuffix(".service") + (f"  –  {s['desc']}" if s["desc"] else ""),
            state.get(s["active"], ("Stopped", ui.MUTED)), boot.get(s["boot"], ("Automatic", ui.MUTED))])
            for s in rows])
        self.sync()

    def current(self):
        name = selected(self.table) if self.table.selectedItems() else None
        return next((s for s in self.rows if s["name"] == name), None)

    def sync(self):
        s = self.current()
        on = bool(s) and s["active"] == "active"
        self.start.setText("Stop" if on else "Start")
        self.start.setEnabled(bool(s))
        self.restart.setEnabled(on)
        self.boot.setEnabled(bool(s) and s["boot"] in ("enabled", "disabled"))
        self.boot.setText("Don't run at startup" if s and s["boot"] == "enabled" else "Run at startup")

    def toggle(self):
        s = self.current()
        if s:
            self.do("stop" if s["active"] == "active" else "start")

    def toggle_boot(self):
        s = self.current()
        if s:
            self.do("disable" if s["boot"] == "enabled" else "enable")

    def do(self, action):
        s = self.current()
        if not s:
            return
        if action in ("stop", "restart", "disable") and s["name"].startswith(CRITICAL) and not ui.confirm(
                self, f"{action.capitalize()} {s['name']}?",
                "Kali depends on this service. You could lose your network, desktop session or login.",
                action.capitalize()):
            return
        past = {"start": "started", "stop": "stopped", "restart": "restarted",
                "enable": "will run at startup", "disable": "won't run at startup"}[action]
        self.root("service", action, s["name"], success=f"{s['name'].removesuffix('.service')} {past}")


class Tools(ui.Page):
    title, icon, scroll = "Kali Tools", "tools", False
    subtitle = "Every tool in Kali. Open the ones you have, install the ones you don't"

    def build(self):
        self.find = QLineEdit(placeholderText="Search by name or by what it does…")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(lambda _: self.show_items())
        self.box.addWidget(self.find)
        row = QHBoxLayout()
        row.setSpacing(7)
        self.cat, self.chips = "All", {}
        for k in ("All", *(c for c in core.CATEGORIES)):
            b = ui.button(k, lambda k=k: self.pick(k), "chip")
            b.setCheckable(True)
            b.setStyleSheet("padding: 6px 10px;")
            self.chips[k] = b
            row.addWidget(b)
        row.addStretch()
        self.chips["All"].setChecked(True)
        self.box.addLayout(row)
        self.list = QListWidget()
        self.list.setStyleSheet(
            f"QListWidget {{ background: {ui.CARD}; border: 1px solid {ui.LINE}; border-radius: 12px; padding: 6px; }}"
            f"QListWidget::item {{ padding: 7px; border-radius: 8px; }}"
            f"QListWidget::item:selected {{ background: #1B2944; }}")
        self.list.setIconSize(QSize(30, 30))
        self.list.currentItemChanged.connect(lambda *_: self.sync())
        self.list.itemActivated.connect(lambda _: self.go())
        self.box.addWidget(self.list, 1)
        row = QHBoxLayout()
        self.count = ui.label("", "small")
        row.addWidget(self.count, 1)
        self.btn = ui.button("Open", self.go, "primary")
        row.addWidget(self.btn)
        self.box.addLayout(row)
        self.items = None

    def pick(self, k):
        self.cat = k
        for n, b in self.chips.items():
            b.setChecked(n == k)
        self.show_items()

    def refresh(self):
        def show(items):
            self.items = items
            self.show_items()
        if self.items is None:
            self.count.setText("Loading tools…")
            self.load(core.tools, show)

    def show_items(self):
        if self.items is None:
            return
        q = self.find.text().lower()
        hits = [t for t in self.items if (self.cat == "All" or self.cat in t["cats"])
                and q in f"{t['name']} {t['desc']} {t['pkg']}".lower()]
        hits.sort(key=lambda t: (not t["installed"], q not in t["name"].lower()))
        self.list.clear()
        fallback = QIcon(ui.icon("tools"))
        for t in hits:
            it = QListWidgetItem(QIcon.fromTheme(t["icon"], fallback),
                                 t["name"] + ("" if t["installed"] else "   (not installed)") + "\n" + t["desc"])
            it.setData(Qt.ItemDataRole.UserRole, t)
            if not t["installed"]:
                it.setForeground(ui.QColor(ui.MUTED))
            self.list.addItem(it)
        have = sum(t["installed"] for t in hits)
        self.count.setText(f"{have} installed, {len(hits) - have} available to install" if hits
                           else "No tool matches that search")
        self.list.setCurrentRow(0 if hits else -1)
        self.sync()

    def current(self):
        it = self.list.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def sync(self):
        t = self.current()
        self.btn.setEnabled(bool(t))
        self.btn.setText("Install" if t and not t["installed"] else "Open")

    def go(self):
        t = self.current()
        if not t:
            return
        if t["installed"]:
            ok, msg = core.launch(t["exec"], t["terminal"])
            return self.win.toast.show_message(f"Opening {t['name']}…" if ok else msg, ok)

        def done(_):
            self.items = None
            self.refresh()
        self.win.console(f"Installing {t['pkg']}", core.root_cmd("apt", "install", t["pkg"]), done)


class Maintenance(ui.Page):
    title, icon = "Updates & Cleanup", "box"
    subtitle = "Keep Kali current and free up space"

    def build(self):
        self.live = core.live_mode()
        if self.live:
            self.notice("You are running Kali from a live USB. " + (
                "Updates are saved to the stick, but take up extra space on it, and kernel updates won't take effect."
                if self.live == "persistent" else "Without persistence, all updates disappear when you shut down."))
        c = ui.Card("Updates")
        c.row("Check for updates", "Downloads the newest package lists.",
              ui.button("Check", lambda: self.apt("update", "Checking for updates")))
        self.up_btn = ui.button("Update all", self.upgrade, "primary")
        self.up_row = c.row("Install updates", "Counting…", self.up_btn)
        self.box.addWidget(c)
        c = ui.Card("Cleanup")
        self.cache_row = c.row("Downloaded packages", "Counting…",
                               ui.button("Clear", lambda: self.apt("clean", "Clearing downloaded packages")))
        c.row("Unused packages", "Removes packages that nothing needs any more.",
              ui.button("Remove", self.autoremove))
        self.log_row = c.row("System logs", "Counting…", ui.button("Trim to 50 MB", lambda: self.win.console(
            "Trimming system logs", core.root_cmd("journal-vacuum"), lambda _: self.refresh())))
        self.trash_row = c.row("Trash", "Counting…", ui.button("Empty", self.trash))
        self.box.addWidget(c)
        c = ui.Card("More")
        c.row("Kali Tweaks", "Kali's own tool for shell prompts, mirrors and tool bundles.",
              ui.button("Open", lambda: core.launch("kali-tweaks", True)))
        self.box.addWidget(c)

    def refresh(self):
        def show(r):
            n, cache, logs, trash = r
            self.up_row.desc.setText("Could not check" if n is None else "Everything is up to date" if n == 0
                                     else f"{n} packages can be updated")
            self.up_btn.setEnabled(n != 0)
            self.cache_row.desc.setText(f"{core.human(cache)} of installers you no longer need")
            self.log_row.desc.setText(f"{core.human(logs)} of history")
            self.trash_row.desc.setText(core.human(trash) if trash > 20000 else "Empty")
        self.load(lambda: (core.upgradable(), core.dir_size("/var/cache/apt"), core.dir_size("/var/log/journal")
                           or core.dir_size("/run/log/journal"),
                           core.dir_size(os.path.expanduser("~/.local/share/Trash"))), show)

    def apt(self, action, title):
        self.win.console(title, core.root_cmd("apt", action), lambda _: self.refresh())

    def upgrade(self):
        extra = "\n\nOn a live USB this can use many gigabytes of the stick." if self.live else ""
        if ui.confirm(self, "Update everything?", "This runs a full Kali upgrade and can take a while. Keep the "
                      f"laptop plugged in.{extra}", "Update all"):
            self.apt("upgrade", "Updating Kali")

    def autoremove(self):
        if ui.confirm(self, "Remove unused packages?", "Anything you still want but that was only installed as a "
                      "dependency will be removed too.", "Remove"):
            self.apt("autoremove", "Removing unused packages")

    def trash(self):
        if ui.confirm(self, "Empty the trash?", "The files are deleted for good.", "Empty"):
            self.act(lambda: core.run("gio", "trash", "--empty"), "Trash emptied")


class About(ui.Page):
    title, icon = "System", "info"
    subtitle = "About this machine"

    def build(self):
        c = ui.Card("This machine")
        rel = platform.freedesktop_os_release()
        live = core.live_mode()
        model = " ".join(dict.fromkeys(core.read(f"/sys/class/dmi/id/{f}") for f in
                                       ("sys_vendor", "product_version"))).strip()
        for k, v in (("Model", model or "Unknown"), ("Processor", core.cpu_name()),
                     ("Kali version", rel.get("VERSION", rel.get("PRETTY_NAME", "")) +
                      (f" (live USB, {live})" if live else "")),
                     ("Kernel", platform.release()),
                     ("Desktop", f"{os.environ.get('XDG_CURRENT_DESKTOP', 'Unknown')} on "
                      f"{os.environ.get('XDG_SESSION_TYPE', 'unknown')}"),
                     ("kaliControl", __version__)):
            c.row(k, "", ui.label(v, "muted"))
        self.host = QLineEdit(platform.node())
        self.host.setFixedWidth(200)
        c.row("Computer name", "Other devices on the network see this name.",
              buttons(self.host, ui.button("Rename", self.rename)))
        self.box.addWidget(c)
        c = ui.Card("Recent errors", "Problems logged since startup. A few harmless ones are normal.")
        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMinimumHeight(220)
        self.log.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        c.box.addWidget(self.log)
        self.box.addWidget(c)

    def rename(self):
        name = self.host.text().strip().lower()
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?", name):
            return self.win.toast.show_message("Use only letters, digits and dashes", False)
        self.root("hostname", name, success=f"This computer is now called {name}")

    def refresh(self):
        self.load(core.recent_errors, lambda t: self.log.setPlainText(t or "No errors. Nice."))
