import re

from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

from .. import core, ui


def buttons(*items):
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(8)
    for b in items:
        h.addWidget(b)
    return w


class Network(ui.Page):
    title, icon, interval = "Network", "wifi", 4000
    subtitle = "Connections, adapters and wireless modes"

    def build(self):
        c = ui.Card("Connection")
        self.facts = {}
        for k in ("Network", "Router", "DNS servers"):
            self.facts[k] = ui.label("–", "rowtitle")
            c.row(k, "", self.facts[k])
        self.public = ui.button("Check", self.check_public)
        self.public_row = c.row("Public IP", "Asks api.ipify.org, only when you press Check.", self.public)
        self.box.addWidget(c)

        c = ui.Card("Radios")
        self.wifi, self.bt = ui.Toggle(), ui.Toggle()
        self.wifi.changed.connect(lambda on: self.act(
            lambda: core.run("nmcli", "radio", "wifi", "on" if on else "off"), f"Wi-Fi {'on' if on else 'off'}"))
        self.bt.changed.connect(lambda on: self.act(
            lambda: core.run("rfkill", "unblock" if on else "block", "bluetooth"),
            f"Bluetooth {'on' if on else 'off'}"))
        c.row("Wi-Fi", "", self.wifi)
        c.row("Bluetooth", "Turning it off when unused saves power.", self.bt)
        self.box.addWidget(c)

        c = ui.Card("Adapters", "Random MAC hides your hardware address. Monitor mode captures all nearby Wi-Fi "
                    "traffic for auditing, and disconnects you while it is on.")
        self.nics = ui.QVBoxLayout()
        self.nics.setSpacing(6)
        c.box.addLayout(self.nics)
        self.box.addWidget(c)
        self.seen = None

    def check_public(self):
        self.public.setText("Checking…")

        def show(r):
            ok, out = r or (False, "")
            self.public.setText("Check again")
            self.public_row.desc.setText(out if ok and re.fullmatch(r"[0-9a-fA-F.:]{3,45}", out)
                                         else "Could not reach the internet.")
        core.background(lambda: core.run("curl", "-fsS", "-m", "8", "https://api.ipify.org"), show)

    def refresh(self):
        self.load(lambda: (core.network_info(), core.wifi_enabled(), core.bluetooth_enabled(), core.interfaces()),
                  self.show_state)

    def show_state(self, r):
        info, wifi, bt, nics = r
        name = f"{info['ssid']} ({info['signal']}%)" if info["ssid"] else info["dev"] or "Not connected"
        self.facts["Network"].setText(name)
        self.facts["Router"].setText(info["gateway"] or "–")
        self.facts["DNS servers"].setText(", ".join(info["dns"][:3]) or "–")
        self.wifi.set(wifi)
        self.bt.set(bt)
        if nics == self.seen:
            return
        self.seen = nics
        ui.clear(self.nics)
        c = ui.Card()
        c.setStyleSheet("#card { border: none; background: transparent; }")
        c.box.setContentsMargins(0, 0, 0, 0)
        for n in nics:
            kind = "Wi-Fi" if n["wifi"] else "Ethernet" if n["physical"] else "Virtual"
            state = "monitor mode" if n["monitor"] else n["ip"] or ("up" if n["up"] else "not connected")
            desc = f"{kind} · {state} · {n['mac']}" + (" (random)" if n["spoofed"] else "")
            items = []
            if n["monitor"] and n["channels"]:
                pick = ui.Combo()
                pick.setAccessibleName("Channel")
                for ch in n["channels"]:
                    pick.addItem(f"Channel {ch}", ch)
                pick.setCurrentIndex(pick.findData(n["channel"]))
                pick.activated.connect(lambda i, n=n, p=pick: self.root(
                    "channel", n["name"], str(p.itemData(i)), success=f"Listening on channel {p.itemData(i)}"))
                items.append(pick)
            if n["physical"]:
                items.append(ui.button("Restore MAC" if n["spoofed"] else "Random MAC", lambda n=n: self.mac(n)))
            if n["wifi"]:
                items.append(ui.button("Stop monitor" if n["monitor"] else "Monitor mode",
                                       lambda n=n: self.monitor(n)))
            c.row(n["name"], desc, buttons(*items) if items else None)
        self.nics.addWidget(c)

    def mac(self, n):
        if n["ip"] and not ui.confirm(self, "Change MAC address?",
                                      f"{n['name']} will disconnect for a few seconds.", "Change"):
            return
        self.root("mac", n["name"], "reset" if n["spoofed"] else "random", success="MAC address changed")

    def monitor(self, n):
        on = not n["monitor"]
        if on and not ui.confirm(
                self, "Turn on monitor mode?",
                f"{n['name']} will drop its Wi-Fi connection until you stop monitor mode. "
                "Only capture traffic on networks you own or are allowed to test.", "Turn on"):
            return
        self.root("monitor", n["name"], "on" if on else "off", success=f"Monitor mode {'on' if on else 'off'}")


class Security(ui.Page):
    title, icon, interval = "Security", "shield", 5000
    subtitle = "Protect this machine, or open it up for lab work"

    TOGGLES = [  # key, title, description, value when the switch is on, value when off
        ("net.ipv4.icmp_echo_ignore_all", "Ignore pings", "Other machines get no reply when they ping you.", "1", "0"),
        ("kernel.kptr_restrict", "Hide kernel addresses", "Makes kernel exploits harder to write.", "1", "0"),
        ("kernel.dmesg_restrict", "Restrict kernel log", "Only root can read dmesg.", "1", "0"),
        ("kernel.yama.ptrace_scope", "Restrict debugging",
         "Programs cannot inspect each other. Turn off to attach gdb to running processes.", "1", "0"),
    ]
    LAB = [
        ("net.ipv4.ip_forward", "IP forwarding", "Routes traffic between networks. Needed for pivoting and MITM labs.",
         "1", "0"),
        ("kernel.randomize_va_space", "Memory randomization (ASLR)",
         "Turn off only while practising buffer overflows. Comes back on after a reboot.", "2", "0"),
    ]

    def build(self):
        c = ui.Card("Firewall")
        self.fw = ui.Toggle()
        self.fw.changed.connect(self.set_fw)
        c.row("Block incoming connections", "Everything you start yourself still works. Lasts until you reboot.",
              self.fw)
        self.ports = QLineEdit(placeholderText="e.g. 4444, 8000")
        self.ports.setFixedWidth(200)
        self.ports.returnPressed.connect(self.apply_ports)
        c.row("Allowed ports", "Add your listener's port here so reverse shells and web servers can be reached.",
              buttons(self.ports, ui.button("Apply", self.apply_ports)))
        self.box.addWidget(c)

        self.sw = {}
        for title, items in (("Hardening", self.TOGGLES), ("Lab settings", self.LAB)):
            c = ui.Card(title)
            for key, name, desc, on, off in items:
                t = ui.Toggle()
                t.changed.connect(lambda v, k=key, n=name, a=on, b=off: self.root(
                    "sysctl", k, a if v else b, success=f"{n}: {'on' if v else 'off'}"))
                c.row(name, desc, t)
                self.sw[key] = t
            self.box.addWidget(c)

        c = ui.Card("Open ports", "Programs on this machine that are waiting for connections.")
        self.list = ui.QVBoxLayout()
        self.list.setSpacing(6)
        c.box.addLayout(self.list)
        self.box.addWidget(c)
        self.seen = None

    def port_text(self):
        text = self.ports.text().replace(" ", "").strip(",")
        if text and not all(p.isdigit() and 1 <= int(p) <= 65535 for p in text.split(",")):
            self.win.toast.show_message("Ports must be numbers from 1 to 65535, separated by commas", False)
            return None
        return text

    def set_fw(self, on):
        if not on:
            return self.root("firewall", "off", success="Firewall off")
        ports = self.port_text()
        if ports is None:
            return self.fw.set(False)
        self.root("firewall", "on", ports, success="Incoming connections are blocked")

    def apply_ports(self):
        ports = self.port_text()
        if ports is None:
            return
        if not self.fw.isChecked():
            return self.win.toast.show_message("Turn the firewall on first. Without it, every port is open.", False)
        self.root("firewall", "on", ports, success="Allowed ports updated")

    def refresh(self):
        self.load(lambda: (core.firewall_state(), {k: core.sysctl(k) for k in self.sw}, core.listening()),
                  self.show_state)

    def show_state(self, r):
        fw, values, ports = r
        self.fw.set(fw is not None)
        if fw and not self.ports.text() and not self.ports.hasFocus():
            self.ports.setText(fw.replace(",", ", "))
        for k, t in self.sw.items():
            t.set(None if values[k] is None else values[k] != "0")
        if ports == self.seen:
            return
        self.seen = ports
        ui.clear(self.list)
        if not ports:
            self.list.addWidget(ui.label("Nothing is listening. That is as closed as it gets.", "muted"))
        for p in ports:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 2, 0, 2)
            a = ui.label(f"{p['port']}/{p['proto']}", "rowtitle")
            a.setFixedWidth(110)
            h.addWidget(a)
            h.addWidget(ui.label(p["proc"] or "system service", "muted"), 1)
            s = ui.label("This machine only" if p["local"] else "Reachable from network")
            s.setStyleSheet(f"color: {ui.MUTED if p['local'] else ui.AMBER};")
            h.addWidget(s)
            self.list.addWidget(row)
