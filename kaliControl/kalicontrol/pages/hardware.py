from PyQt6.QtWidgets import QHBoxLayout

from .. import core, ui

MODES = {
    "power-saver": ("moon", "Quiet", "Coolest and longest battery life", ui.GREEN),
    "balanced": ("scale", "Balanced", "Fast when needed, calm otherwise", ui.BLUE),
    "performance": ("bolt", "Performance", "Full power, more heat and fan noise", ui.RED),
}


class Performance(ui.Page):
    title, icon, interval = "Performance", "bolt", 4000
    subtitle = "Choose between speed, silence and battery life"

    def build(self):
        row = QHBoxLayout()
        row.setSpacing(16)
        self.modes = {}
        for k, m in MODES.items():
            b = ui.ModeCard(*m)
            b.clicked.connect(lambda _, k=k: self.set_mode(k))
            self.modes[k] = b
            row.addWidget(b)
        self.box.addLayout(row)
        self.missing = self.notice("Power modes need the power-profiles-daemon service. "
                                   "Install or start it to use them.")
        self.missing.hide()

        c = ui.Card("Processor", core.cpu_name())
        self.turbo = ui.Toggle()
        self.turbo.changed.connect(lambda on: self.root(
            "turbo", "on" if on else "off", success=f"Turbo boost {'on' if on else 'off'}"))
        c.row("Turbo boost", "Short bursts of extra speed. Turn off for a cooler, quieter laptop.", self.turbo)
        self.limit = ui.Slider(20, 100)
        self.limit.chosen.connect(lambda v: self.root("max-perf", str(v), success=f"Speed limit set to {v}%"))
        self.limit_row = c.row("Speed limit", " ", self.limit)
        self.limit.valueChanged.connect(self.show_limit)
        c.box.addWidget(ui.label("These two reset when you reboot.", "small"))
        self.box.addWidget(c)

        self.gpu = ui.Card("Graphics")
        self.gpu_box = ui.QVBoxLayout()
        self.gpu.box.addLayout(self.gpu_box)
        self.box.addWidget(self.gpu)
        self.gpu_seen = None

    def show_limit(self, v):
        self.limit_row.desc.setText(f"Processor may use up to {v}% of its top speed")

    def set_mode(self, k):
        for n, b in self.modes.items():
            b.setChecked(n == k)
        self.act(lambda: core.run("powerprofilesctl", "set", k), f"{MODES[k][1]} mode is on")

    def refresh(self):
        self.load(lambda: (core.power_profiles(), core.turbo(), core.cpu_limit(), core.gpus()), self.show_state)

    def show_state(self, r):
        (names, active), turbo, limit, gpus = r
        self.missing.setVisible(not names)
        for n, b in self.modes.items():
            b.setEnabled(n in names)
            b.setChecked(n == active)
        self.turbo.set(turbo)
        self.limit.set(limit)
        if limit is not None:
            self.show_limit(self.limit.value())
        if gpus != self.gpu_seen:
            self.gpu_seen = gpus
            ui.clear(self.gpu_box)
            for g in gpus:
                v = ui.label("Sleeping" if g["asleep"] else "Awake", "rowtitle")
                v.setStyleSheet(f"color: {ui.GREEN if g['asleep'] else ui.AMBER};")
                sub = f"Driver: {g['driver']}" + (" · drives the built-in screen" if g["panel"] else "")
                c = ui.Card()
                c.setStyleSheet("#card { border: none; background: transparent; }")
                c.box.setContentsMargins(0, 0, 0, 0)
                c.row(g["name"], sub, v)
                self.gpu_box.addWidget(c)
            if len(gpus) > 1 and any(g["panel"] and "NVIDIA" in g["name"] for g in gpus):
                self.gpu_box.addWidget(ui.label(
                    "Your screen is wired to the NVIDIA card, so it can never sleep and drains the battery. "
                    "Switch the BIOS graphics setting to Hybrid to fix that.", "small", True))


class BatteryDisplay(ui.Page):
    title, icon, interval = "Battery & Display", "battery", 4000
    subtitle = "Battery care, screen and keyboard"

    def build(self):
        self.bat = ui.Card("Battery")
        row = QHBoxLayout()
        self.g_charge, self.g_health = ui.Gauge("Charge", ui.GREEN, False), ui.Gauge("Health", ui.BLUE, False)
        for g in (self.g_charge, self.g_health):
            row.addWidget(g)
        v = ui.QVBoxLayout()
        v.setSpacing(9)
        self.facts = {}
        for k in ("Status", "Time", "Power", "Charge cycles"):
            h = QHBoxLayout()
            h.addWidget(ui.label(k, "muted"))
            h.addStretch()
            self.facts[k] = ui.label("–", "rowtitle")
            h.addWidget(self.facts[k])
            v.addLayout(h)
        row.addLayout(v, 1)
        self.bat.box.addLayout(row)
        self.cons = ui.Toggle()
        self.cons.changed.connect(lambda on: self.root(
            "conservation", "on" if on else "off", success=f"Battery conservation {'on' if on else 'off'}"))
        self.cons_row = self.bat.row("Battery conservation", "Stops charging early so the battery ages slower. "
                                     "Best if you are usually plugged in.", self.cons)
        self.box.addWidget(self.bat)

        c = ui.Card("Screen")
        self.bright = ui.Slider(5, 100)
        self.bright.chosen.connect(lambda v: self.act(lambda: core.set_brightness(v), f"Brightness {v}%"))
        c.row("Brightness", "", self.bright)
        self.rate = ui.Combo()
        self.rate.activated.connect(self.set_rate)
        self.rate_row = c.row("Refresh rate", "Higher is smoother, lower saves battery.", self.rate)
        self.box.addWidget(c)
        self.disp = None

        self.kb = ui.Card("Keyboard")
        self.kb_combo = ui.Combo()
        self.kb_combo.activated.connect(self.set_kb)
        self.kb_row = self.kb.row("Backlight", "", self.kb_combo)
        self.fn = ui.Toggle()
        self.fn.changed.connect(lambda on: self.root(
            "fn-lock", "on" if on else "off", success=f"Fn lock {'on' if on else 'off'}"))
        self.fn_row = self.kb.row("Fn lock", "Swaps what the top row does without holding Fn.", self.fn)
        self.box.addWidget(self.kb)
        self.kb_path = None

    def set_rate(self, i):
        rate, d = self.rate.itemData(i), self.disp
        self.act(lambda: core.set_refresh(d, rate), f"Screen now runs at {round(float(rate))} Hz")

    def set_kb(self, i):
        path = self.kb_path
        self.act(lambda: core.set_keyboard_light(path, i), "Keyboard light changed")

    def refresh(self):
        self.load(lambda: (core.battery(), core.brightness(), core.display(), core.keyboard_light(),
                           core.ideapad("conservation_mode"), core.ideapad("fn_lock")), self.show_state)

    def show_state(self, r):
        b, bright, disp, kb, cons, fn = r
        self.bat.setVisible(b is not None)
        if b:
            self.g_charge.color = ui.RED if b["percent"] <= 15 else ui.GREEN
            self.g_charge.set(b["percent"], f"{b['percent']}%")
            if b["health"]:
                self.g_health.color = ui.BLUE if b["health"] >= 80 else ui.AMBER
                self.g_health.set(b["health"], f"{b['health']}%", "of original capacity")
            self.facts["Status"].setText(b["status"])
            h = b["hours"]
            word = "left" if b["status"] == "Discharging" else "until full"
            self.facts["Time"].setText(f"{int(h)}h {int(h % 1 * 60)}m {word}" if h and h < 48 else "–")
            self.facts["Power"].setText(f"{b['watts']:.1f} W" if b["watts"] is not None else "–")
            self.facts["Charge cycles"].setText(str(b["cycles"] or "–"))
        self.cons_row.setVisible(cons is not None)
        self.cons.set(cons)
        self.bright.set(bright)
        self.disp = disp
        self.rate_row.setVisible(bool(disp))
        if disp and not self.rate.view().isVisible():
            self.rate.clear()
            for x in disp["rates"]:
                self.rate.addItem(f"{round(float(x))} Hz", x)
            self.rate.setCurrentIndex(disp["rates"].index(disp["current"]) if disp["current"] in disp["rates"] else -1)
        self.kb.setVisible(bool(kb) or fn is not None)
        self.kb_row.setVisible(bool(kb))
        if kb and not self.kb_combo.view().isVisible():
            self.kb_path, level, top = kb
            names = ["Off", "On"] if top == 1 else ["Off", "Low", "High"] if top == 2 else \
                ["Off", *(f"Level {i}" for i in range(1, top + 1))]
            self.kb_combo.clear()
            self.kb_combo.addItems(names)
            self.kb_combo.setCurrentIndex(level)
        self.fn_row.setVisible(fn is not None)
        self.fn.set(fn)
