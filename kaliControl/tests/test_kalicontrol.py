import importlib.machinery
import importlib.util
import sys
from pathlib import Path

import pytest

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
