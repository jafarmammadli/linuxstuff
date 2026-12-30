import importlib.machinery
import importlib.util
import os
import sys
import time
from pathlib import Path

import pytest
from PyQt6.QtCore import Qt

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from kalicontrol import core  # noqa: E402

loader = importlib.machinery.SourceFileLoader("helper", str(ROOT / "kalicontrol-helper"))
helper = importlib.util.module_from_spec(importlib.util.spec_from_loader("helper", loader))
loader.exec_module(helper)


@pytest.fixture(autouse=True)
def no_side_effects(monkeypatch):
    """Any test that gets past validation must fail loudly, not touch the system."""
    def stop(*a, **k):
        raise AssertionError(f"reached the system: {a}")
    monkeypatch.setattr(helper, "sh", stop)
    monkeypatch.setattr(helper, "write", stop)
    monkeypatch.setattr(helper.os, "kill", stop)


@pytest.mark.parametrize("action,args", [
    ("service", ("start", "ssh.service; reboot")), ("service", ("start", "--force.service")),
    ("service", ("mask", "ssh.service")), ("service", ("stop", "ssh.socket")),
    ("sysctl", ("kernel.core_pattern", "|/tmp/x")), ("sysctl", ("net.ipv4.ip_forward", "2")),
    ("apt", ("install", "-oAPT::x=y")), ("apt", ("install", "./evil.deb")), ("apt", ("install",)),
    ("apt", ("purge",)), ("apt", ("update", "x")),
    ("mac", ("../../etc", "random")), ("mac", ("lo", "random")), ("mac", ("..", "random")),
    ("monitor", ("nope0", "on")), ("channel", ("nope0", "6")), ("hostname", ("a b",)), ("hostname", ("-x",)), ("hostname", ("a\nb",)),
    ("hostname", ("ab\n",)), ("max-perf", ("0",)), ("max-perf", ("101",)), ("turbo", ("yes",)),
    ("kill", ("1",)), ("kill", ("-1",)), ("firewall", ("on", "22;drop")), ("firewall", ("on", "70000")),
])
def test_helper_rejects_bad_input(action, args):
    with pytest.raises(helper.Bad):
        helper.ACTIONS[action](*args)


def test_helper_unknown_action_and_non_root():
    assert helper.main(["sh"]) == 1
    assert helper.main([]) == 1


def test_firewall_rules():
    assert helper.parse_ports("8000,4444,4444") == [4444, 8000]
    rules = helper.firewall_rules([4444, 8000])
    assert "policy drop" in rules and "tcp dport { 4444, 8000 } accept" in rules
    assert "tcp dport" not in helper.firewall_rules([])


def test_profiles():
    text = "performance:\n    CpuDriver:\tintel_pstate\n    Degraded:   no\n\n  balanced:\n\n* power-saver:\n"
    assert core.parse_profiles(text) == (["performance", "balanced", "power-saver"], "power-saver")


def test_profiles_json():
    text = ('{"type":"aa{sv}","data":[{"Profile":{"type":"s","data":"power-saver"}},'
            '{"Profile":{"type":"s","data":"balanced"}}]}\n{"type":"s","data":"balanced"}')
    assert core.parse_profiles_json(text) == (["power-saver", "balanced"], "balanced")


def test_unit_files_only_asked_again_after_a_change(monkeypatch):
    calls, mtime = [], [1]
    monkeypatch.setattr(core, "_unit_files", (None, ""))
    monkeypatch.setattr(core, "run", lambda *a, **k: (calls.append(a), (True, "ssh.service enabled"))[1])
    monkeypatch.setattr(core.os, "stat", lambda *a, **k: type("S", (), {"st_mtime_ns": mtime[0]}))
    monkeypatch.setattr(core.glob, "glob", lambda *a, **k: [])
    assert core.unit_files() == core.unit_files() == (True, "ssh.service enabled")
    assert len(calls) == 1
    mtime[0] = 2
    core.unit_files()
    assert len(calls) == 2


@pytest.fixture(scope="module")
def app():
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from kalicontrol.app import make_app
    return make_app(["test"])


def test_table_refill_is_fast_and_keeps_selection(app):
    from kalicontrol.pages.monitor import fill, make_table, selected
    t = make_table(["Name", "User", "PID"])
    t.show()
    fill(t, [(i, [f"p{i}", ("kali", "#ffffff"), i]) for i in range(300)])
    t.selectRow(5)
    start = time.perf_counter()
    fill(t, [(i, [f"q{i}", "kali", i]) for i in reversed(range(300))])
    assert time.perf_counter() - start < 1  # took about 9 seconds when columns sized themselves
    assert selected(t) == 5 and t.currentRow() == 294
    assert t.item(0, 0).text() == "q299" and t.item(0, 1).data(Qt.ItemDataRole.ForegroundRole) is None
    fill(t, [(1, ["p1", "kali", 1])])
    assert t.rowCount() == 1 and selected(t) is None


def test_a_read_that_started_before_a_change_is_not_shown(app, monkeypatch):
    from kalicontrol import ui
    jobs, shown = [], []
    monkeypatch.setattr(core, "background", lambda fn, cb: jobs.append((fn, cb)))

    class P(ui.Page):
        def refresh(self):
            self.load(lambda: None, shown.append)
    page = P(type("W", (), {"toast": type("T", (), {"show_message": lambda *a: None})()})())
    page.refresh()
    page.act(lambda: None, "ok")
    jobs[1][1]((True, ""))   # the change finishes first
    jobs[0][1]("old state")  # then the older read arrives
    assert shown == [] and len(jobs) == 3
    jobs[2][1]("new state")
    assert shown == ["new state"]


def test_pages_are_built_on_demand_and_rest_while_minimized(app, monkeypatch):
    from kalicontrol.app import Window
    monkeypatch.setattr(core, "background", lambda fn, cb: None)
    w = Window()
    w.show()
    assert [p is not None for p in w.pages] == [True] + [False] * 9
    app.processEvents()
    assert w.pages[0].timer.isActive()
    w.showMinimized()
    app.processEvents()
    assert not w.pages[0].timer.isActive()
    w.showNormal()
    app.processEvents()
    assert w.pages[0].timer.isActive()
    w.hide()


def test_xrandr():
    d = core.parse_xrandr("Screen 0: minimum 320 x 200\nHDMI-3 disconnected\n"
                          "eDP-1 connected primary 1920x1080+0+0\n   1920x1080    144.00*+  60.00 +  59.97  \n"
                          "   1280x720      60.00  \n")
    assert (d["output"], d["mode"], d["current"]) == ("eDP-1", "1920x1080", "144.00")
    assert d["rates"] == ["144.00", "60.00", "59.97"]


def test_channels():
    text = ("\t* 2412 MHz [1] \n\t  Maximum TX power: 20.0 dBm\n\t* 2484 MHz [14] (disabled)\n"
            "\t* 5180 MHz [36] \n\t* 5955 MHz [1] \n")
    assert core.parse_channels(text) == [1, 36]


def test_ss_marks_ports_reachable_if_any_address_is():
    ports = core.parse_ss('tcp LISTEN 0 128 127.0.0.1:5432 0.0.0.0:* users:(("postgres",pid=1,fd=3))\n'
                          "tcp LISTEN 0 128 127.0.0.1:80 0.0.0.0:*\ntcp LISTEN 0 128 0.0.0.0:80 0.0.0.0:*\n"
                          "tcp LISTEN 0 128 [::1]:631 [::]:*\n")
    by = {p["port"]: p for p in ports}
    assert by["5432"]["local"] and by["5432"]["proc"] == "postgres"
    assert not by["80"]["local"] and by["631"]["local"]


def test_human():
    assert (core.human(512), core.human(1536), core.human(5 * 1024 ** 3)) == ("512 B", "2 KB", "5.0 GB")
