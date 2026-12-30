import os
import signal
import time

import psutil
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QAbstractItemView, QHBoxLayout, QHeaderView, QLineEdit, QTableWidget, QTableWidgetItem

from .. import core, ui


def make_table(headers, stretch=0):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().hide()
    t.verticalHeader().setDefaultSectionSize(38)
    t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    t.setAlternatingRowColors(True)
    t.setShowGrid(False)
    t.horizontalHeader().setHighlightSections(False)
    t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    # Not ResizeToContents: Qt would measure every row again for each cell that changes.
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
    t.horizontalHeader().setSectionResizeMode(stretch, QHeaderView.ResizeMode.Stretch)
    t.stretch, t.shown = stretch, []
    return t


def fill(table, rows, key_col=0):
    """Show new rows, touching only what changed. Keeps the user's selection and scroll position."""
    sel = table.currentRow()
    key = table.item(sel, key_col).data(Qt.ItemDataRole.UserRole) if sel >= 0 else None
    pos = table.verticalScrollBar().value()
    table.setUpdatesEnabled(False)
    table.setRowCount(len(rows))
    pick = -1
    for r, row in enumerate(rows):
        rkey, cells = row
        if key is not None and rkey == key:
            pick = r
        if r < len(table.shown) and table.shown[r] == row:
            continue
        for c, cell in enumerate(cells):
            text, color = cell if isinstance(cell, tuple) else (cell, None)
            item = table.item(r, c)
            if item is None:
                item = QTableWidgetItem()
                table.setItem(r, c, item)
            item.setText(str(text))
            item.setData(Qt.ItemDataRole.UserRole, rkey)
            item.setData(Qt.ItemDataRole.ForegroundRole, ui.QColor(color) if color else None)
    if table.shown != rows:
        table.shown = rows
        for c in range(table.columnCount()):
            if c != table.stretch:
                table.resizeColumnToContents(c)
    if pick >= 0:
        table.selectRow(pick)
    else:
        table.setCurrentItem(None)
        table.clearSelection()
    table.verticalScrollBar().setValue(pos)
    table.setUpdatesEnabled(True)


def selected(table):
    r = table.currentRow()
    return table.item(r, 0).data(Qt.ItemDataRole.UserRole) if r >= 0 and table.item(r, 0) else None


class Dashboard(ui.Page):
    title, icon, interval = "Dashboard", "home", 1500
    subtitle = "How your machine is doing right now"

    def build(self):
        c = ui.Card()
        row = QHBoxLayout()
        self.cpu, self.temp = ui.Gauge("Processor"), ui.Gauge("Temperature", ui.GREEN)
        self.ram, self.disk = ui.Gauge("Memory", ui.VIOLET), ui.Gauge("Storage", "#38BDF8")
        for g in (self.cpu, self.temp, self.ram, self.disk):
            row.addWidget(g)
        c.box.addLayout(row)
        self.box.addWidget(c)

        row = QHBoxLayout()
        row.setSpacing(16)
        c = ui.Card("Processor history", "Last minute and a half")
        self.cpu_graph = ui.Graph([ui.BLUE], floor=100 / 1.1)
        c.box.addWidget(self.cpu_graph)
        row.addWidget(c, 1)
        c = ui.Card("Network")
        self.net_text = ui.label("", "small")
        c.box.addWidget(self.net_text)
        self.net_graph = ui.Graph([ui.GREEN, ui.VIOLET], floor=50 * 1024)
        c.box.addWidget(self.net_graph)
        row.addWidget(c, 1)
        self.box.addLayout(row)

        row = QHBoxLayout()
        row.setSpacing(16)
        self.stats = {}
        for key, name in (("power", "Power"), ("mode", "Power mode"), ("ip", "IP address"), ("up", "Uptime")):
            c = ui.Card()
            c.box.setSpacing(3)
            c.box.addWidget(ui.label(name, "small"))
            v, s = ui.label("–", "h2"), ui.label("", "small")
            c.box.addWidget(v)
            c.box.addWidget(s)
            self.stats[key] = (v, s)
            row.addWidget(c, 1)
        self.box.addLayout(row)
        self.last, self.tick = None, 0
        psutil.cpu_percent()

    def stat(self, key, value, sub=""):
        self.stats[key][0].setText(value)
        self.stats[key][1].setText(sub)

    def refresh(self):
        cpu = psutil.cpu_percent()
        f = psutil.cpu_freq()
        self.cpu.set(cpu, f"{cpu:.0f}%", f"{f.current / 1000:.1f} GHz" if f else "")
        self.cpu_graph.push(cpu)
        t = core.cpu_temp()
        self.temp.set(t, f"{t:.0f}°" if t else "–", "Cool" if (t or 0) < 65 else "Warm" if t < 85 else "Hot")
        m = psutil.virtual_memory()
        self.ram.set(m.percent, f"{m.percent:.0f}%", f"{core.human(m.used)} of {core.human(m.total)}")
        d = psutil.disk_usage("/")
        self.disk.set(d.percent, f"{d.percent:.0f}%", f"{core.human(d.free)} free")

        now = time.monotonic()
        io = [v for k, v in psutil.net_io_counters(pernic=True).items() if k != "lo"]
        rx, tx = sum(v.bytes_recv for v in io), sum(v.bytes_sent for v in io)
        if self.last:
            dt = max(0.1, now - self.last[0])
            down, up = max(0, rx - self.last[1]) / dt, max(0, tx - self.last[2]) / dt
            self.net_graph.push(down, up)
            self.net_text.setText(f"↓ {core.human(down)}/s     ↑ {core.human(up)}/s")
        self.last = (now, rx, tx)

        b = core.battery()
        if b:
            watts = f" · {b['watts']:.0f} W" if b["watts"] else ""
            self.stat("power", f"{b['percent']}%", b["status"] + watts)
        else:
            self.stat("power", "Plugged in", "No battery")
        s = int(time.time() - psutil.boot_time())
        self.stat("up", f"{s // 86400}d {s % 86400 // 3600}h" if s >= 86400 else f"{s // 3600}h {s % 3600 // 60}m",
                  f"{len(psutil.pids())} processes")
        if self.tick % 4 == 0:
            self.load(lambda: (core.power_profiles()[1], core.interfaces()), self.show_slow)
        self.tick += 1

    def show_slow(self, r):
        mode, nets = r
        self.stat("mode", (mode or "Unknown").replace("-", " ").capitalize(), "Change it in Performance")
        n = next((n for n in nets if n["ip"]), None)
        self.stat("ip", n["ip"] if n else "Offline", n["name"] if n else "")


class Processes(ui.Page):
    title, icon, interval, scroll = "Processes", "list", 3000, False
    subtitle = "What is running, and what is using your machine"

    def build(self):
        self.find = QLineEdit(placeholderText="Search processes…")
        self.find.setClearButtonEnabled(True)
        self.find.textChanged.connect(lambda _: self.show_rows())
        self.sort = "cpu"
        row = QHBoxLayout()
        row.addWidget(self.find, 1)
        self.chips = {}
        for k, name in (("cpu", "Most CPU"), ("mem", "Most memory")):
            b = ui.button(name, lambda k=k: self.set_sort(k), "chip")
            b.setCheckable(True)
            self.chips[k] = b
            row.addWidget(b)
        self.chips["cpu"].setChecked(True)
        row.addWidget(ui.button("End process", self.end, "danger"))
        self.box.addLayout(row)
        self.table = make_table(["Name", "User", "CPU", "Memory", "PID"])
        self.box.addWidget(self.table, 1)
        self.rows = []

    def set_sort(self, k):
        self.sort = k
        for n, b in self.chips.items():
            b.setChecked(n == k)
        self.show_rows()

    def read(self):
        rows, cores = [], psutil.cpu_count() or 1
        for p in psutil.process_iter():  # psutil reuses its Process objects, which cpu_percent() relies on
            try:
                with p.oneshot():
                    rows.append({"pid": p.pid, "name": p.name(), "user": p.username(), "created": p.create_time(),
                                 "cpu": p.cpu_percent() / cores, "mem": p.memory_info().rss})
            except psutil.Error:
                continue
        return rows

    def refresh(self):
        def show(rows):
            self.rows = rows
            self.show_rows()
        self.load(self.read, show)

    def show_rows(self):
        q = self.find.text().lower()
        rows = [r for r in self.rows if q in r["name"].lower() or q == str(r["pid"]) or q in r["user"].lower()]
        rows.sort(key=lambda r: -r[self.sort])
        fill(self.table, [((r["pid"], r["name"], r["user"], r["created"]),
                           [r["name"], (r["user"], ui.MUTED), f"{r['cpu']:.1f}%", core.human(r["mem"]),
                            (r["pid"], ui.MUTED)]) for r in rows[:300]])

    def end(self):
        sel = selected(self.table)
        if not sel:
            return self.win.toast.show_message("Select a process first", False)
        pid, name, user, created = sel
        mine = user == psutil.Process().username()
        extra = "" if mine else f"\n\nIt belongs to {user}. Ending system processes can make Kali unstable."
        if not ui.confirm(self, f"End {name}?", f"Unsaved work in it will be lost.{extra}", "End process"):
            return

        def work():
            try:
                if psutil.Process(pid).create_time() != created:
                    raise psutil.NoSuchProcess(pid)
                if not mine:
                    return core.helper("kill", str(pid))
                os.kill(pid, signal.SIGTERM)
                return True, ""
            except (psutil.NoSuchProcess, ProcessLookupError):
                return False, "That process has already ended"
        self.act(work, f"Asked {name} to close")
