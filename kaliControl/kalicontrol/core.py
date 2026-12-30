"""System access: commands, background jobs and hardware readers. No UI here."""
import configparser
import functools
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, QRunnable, QThreadPool, pyqtSignal

HELPER = str(Path(__file__).resolve().parent.parent / "kalicontrol-helper")
CPU = "/sys/devices/system/cpu"


# ---------------------------------------------------------------- commands
def run(*cmd, timeout=20):
    """Run a command. Returns (ok, output); never raises."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout,
                           env={**os.environ, "LC_ALL": "C.UTF-8"})
    except FileNotFoundError:
        return False, f"{cmd[0]} is not installed"
    except subprocess.TimeoutExpired:
        return False, f"{cmd[0]} took too long"
    out = r.stdout.strip()
    return r.returncode == 0, out if r.returncode == 0 else (r.stderr.strip() or out or "failed")


def root_cmd(*args):
    """Command line that runs the helper as root: passwordless sudo if there is any, else pkexec."""
    if run("sudo", "-n", "true", timeout=5)[0]:
        return ["sudo", "-n", HELPER, *args]
    return ["pkexec", HELPER, *args]


def helper(*args):
    ok, out = run(*root_cmd(*args), timeout=180)
    if not ok:
        errors = [l[7:] for l in out.splitlines() if l.startswith("error: ")]
        out = errors[-1] if errors else ("Permission was not given" if "authoriz" in out.lower() else out)
    return ok, out


class _Signals(QObject):
    done = pyqtSignal(object)


class _Job(QRunnable):
    def __init__(self, fn):
        super().__init__()
        self.fn, self.sig = fn, _Signals()
        self.setAutoDelete(False)

    def run(self):
        try:
            result = self.fn()
        except Exception as e:  # a failed reader must not take the app down
            print(f"kaliControl: background job failed: {e!r}", file=sys.stderr)
            result = None
        try:
            self.sig.done.emit(result)
        except RuntimeError:  # the app is shutting down
            pass


class _Receiver(QObject):
    """Lives on the UI thread, so Qt delivers the result there."""

    def __init__(self, job, callback):
        super().__init__()
        self.job, self.callback = job, callback

    def handle(self, result):
        _jobs.discard(self)
        try:
            self.callback(result)
        except RuntimeError:  # the widget was closed meanwhile
            pass


_jobs = set()


def background(fn, callback):
    """Run fn off the UI thread, then callback(result) on it. The result is None if fn crashed."""
    job = _Job(fn)
    receiver = _Receiver(job, callback)
    _jobs.add(receiver)
    job.sig.done.connect(receiver.handle)
    QThreadPool.globalInstance().start(job)


# ---------------------------------------------------------------- files
def read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except (OSError, UnicodeDecodeError):
        return default


def read_int(path, default=None):
    try:
        return int(read(path))
    except ValueError:
        return default


def human(n, suffix="B"):
    for unit in ("", "K", "M", "G", "T"):
        if abs(n) < 1024 or unit == "T":
            return f"{n:.0f} {unit}{suffix}" if unit in ("", "K") else f"{n:.1f} {unit}{suffix}"
        n /= 1024


# ---------------------------------------------------------------- CPU / GPU
@functools.lru_cache(maxsize=None)
def cpu_name():
    m = re.search(r"model name\s*:\s*(.+)", read("/proc/cpuinfo"))
    return re.sub(r"\((R|TM)\)|CPU|\s+@.*", "", m[1]).strip() if m else "Unknown CPU"


def cpu_temp():
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        if read(h + "/name") in ("coretemp", "k10temp", "zenpower"):
            v = read_int(h + "/temp1_input")
            return v / 1000 if v is not None else None
    v = read_int("/sys/class/thermal/thermal_zone0/temp")
    return v / 1000 if v is not None else None


def turbo():
    v = read_int(f"{CPU}/intel_pstate/no_turbo")
    if v is not None:
        return v == 0
    v = read_int(f"{CPU}/cpufreq/boost")
    return None if v is None else v == 1


def cpu_limit():
    v = read_int(f"{CPU}/intel_pstate/max_perf_pct")
    if v is not None:
        return v
    cur = read_int(f"{CPU}/cpu0/cpufreq/scaling_max_freq")
    top = read_int(f"{CPU}/cpu0/cpufreq/cpuinfo_max_freq")
    return round(cur * 100 / top) if cur and top else None


def power_profiles():
    """Returns (available profile names, active name)."""
    # Ask the service directly: powerprofilesctl is a Python script that takes 20 times longer.
    for name in ("org.freedesktop.UPower.PowerProfiles", "net.hadess.PowerProfiles"):
        ok, out = run("busctl", "--json=short", "get-property", name, "/" + name.replace(".", "/"), name,
                      "Profiles", "ActiveProfile")
        if ok:
            try:
                return parse_profiles_json(out)
            except (ValueError, KeyError, TypeError):
                break
    ok, out = run("powerprofilesctl", "list")
    if not ok:
        return [], None
    return parse_profiles(out)


def parse_profiles_json(text):
    profiles, active = (json.loads(line)["data"] for line in text.splitlines())
    return [p["Profile"]["data"] for p in profiles], active


def parse_profiles(text):
    found = re.findall(r"^\s*(\*?)\s*([a-z-]+):\s*$", text, re.M)
    return [n for _, n in found], next((n for star, n in found if star), None)


@functools.lru_cache(maxsize=None)
def _gpu_name(addr, vendor):
    """Cached because it never changes, and because lspci can wake a sleeping GPU."""
    ok, desc = run("lspci", "-s", addr)
    name = desc.split(": ", 1)[-1] if ok and desc else addr
    nice = re.search(r"\[([^\]]+)\]", name)
    brand = {"0x10de": "NVIDIA ", "0x1002": "AMD "}.get(vendor, "")
    return brand + nice[1] if nice else re.sub(r"Corporation |\(rev.*\)", "", name).strip()


def gpus():
    out = []
    for d in sorted(glob.glob("/sys/bus/pci/devices/*")):
        if not read(d + "/class").startswith("0x03"):
            continue
        name = _gpu_name(os.path.basename(d), read(d + "/vendor"))
        driver = os.path.basename(os.path.realpath(d + "/driver")) if os.path.exists(d + "/driver") else "none"
        panel = any(read(s) == "connected" for s in glob.glob(d + "/drm/card*/card*-eDP-*/status"))
        out.append({"name": name, "driver": driver, "panel": panel,
                    "asleep": read(d + "/power/runtime_status") == "suspended"})
    return out


# ---------------------------------------------------------------- battery
def battery():
    for d in sorted(glob.glob("/sys/class/power_supply/*")):
        if read(d + "/type") != "Battery" or read(d + "/scope") == "Device":
            continue
        kind = "energy" if os.path.exists(d + "/energy_full") else "charge"
        full, design, now = (read_int(f"{d}/{kind}_{k}") for k in ("full", "full_design", "now"))
        if kind == "energy":
            rate = read_int(d + "/power_now")
            watts = rate / 1e6 if rate is not None else None
        else:
            rate = read_int(d + "/current_now")
            volts = read_int(d + "/voltage_now")
            watts = rate * volts / 1e12 if rate is not None and volts is not None else None
        status = read(d + "/status", "Unknown")
        hours = None
        if rate and now is not None and full:
            if status == "Discharging":
                hours = now / abs(rate)
            elif status == "Charging":
                hours = max(0, full - now) / abs(rate)
        return {"percent": read_int(d + "/capacity", 0), "status": status,
                "health": min(100, round(full * 100 / design)) if full and design else None,
                "cycles": read_int(d + "/cycle_count"), "watts": abs(watts) if watts is not None else None,
                "hours": hours}
    return None


def ideapad(name):
    f = glob.glob(f"/sys/bus/platform/drivers/ideapad_acpi/*/{name}")
    v = read_int(f[0]) if f else None
    return None if v is None else v == 1


# ---------------------------------------------------------------- display
def _logind_brightness(subsystem, name, value):
    return run("busctl", "call", "org.freedesktop.login1", "/org/freedesktop/login1/session/auto",
               "org.freedesktop.login1.Session", "SetBrightness", "ssu", subsystem, name, str(value))


_KDE = ("org.kde.ScreenBrightness", "/org/kde/ScreenBrightness/display0", "org.kde.ScreenBrightness.Display")


def _kde_prop(prop):
    ok, out = run("busctl", "--user", "get-property", *_KDE, prop, timeout=3)
    return int(out.split()[-1]) if ok and out.split()[-1].isdigit() else None


def _backlight():
    found = sorted(glob.glob("/sys/class/backlight/*"),
                   key=lambda d: ("raw", "platform", "firmware").index(read(d + "/type", "firmware")))
    return found[0] if found else None


def brightness():
    """Screen brightness in percent. KDE is asked first: it copes with odd firmware."""
    cur, top = _kde_prop("Brightness"), _kde_prop("MaxBrightness")
    if cur is None or not top:
        d = _backlight()
        if not d:
            return None
        cur, top = read_int(d + "/brightness"), read_int(d + "/max_brightness")
    return round(cur * 100 / top) if cur is not None and top else None


def set_brightness(pct):
    pct = max(5, pct)
    top = _kde_prop("MaxBrightness")
    if top:
        return run("busctl", "--user", "call", *_KDE, "SetBrightness", "iu", str(round(top * pct / 100)), "0")
    d = _backlight()
    if not d:
        return False, "No adjustable screen found"
    top = read_int(d + "/max_brightness", 100)
    return _logind_brightness("backlight", os.path.basename(d), max(1, round(top * pct / 100)))


def keyboard_light():
    f = glob.glob("/sys/class/leds/*kbd_backlight*")
    return (f[0], read_int(f[0] + "/brightness", 0), read_int(f[0] + "/max_brightness", 1)) if f else None


def set_keyboard_light(path, level):
    return _logind_brightness("leds", os.path.basename(path), level)


def parse_xrandr(text):
    """Returns {output, mode, rates, current} for the primary (or first active) screen."""
    screens, cur = [], None
    for line in text.splitlines():
        m = re.match(r"(\S+) connected( primary)?", line)
        if m:
            cur = {"output": m[1], "primary": bool(m[2]), "mode": None, "rates": [], "current": None}
            screens.append(cur)
        elif re.match(r"\S", line):
            cur = None
        elif cur and "*" in line:
            mode, *rates = line.replace("+", " ").split()
            cur["mode"] = mode
            for r in rates:
                if r.rstrip("*").replace(".", "").isdigit():
                    if r.endswith("*"):
                        cur["current"] = r[:-1]
                    cur["rates"].append(r.rstrip("*"))
    active = [s for s in screens if s["mode"]]
    return next((s for s in active if s["primary"]), active[0] if active else None)


def display():
    if os.environ.get("XDG_SESSION_TYPE") == "wayland":
        return None
    ok, out = run("xrandr", "--current")  # without --current it probes every video port again
    d = parse_xrandr(out) if ok else None
    if d:  # hide near-duplicates such as 59.93 / 59.96 / 60.00
        best = {}
        for r in d["rates"]:
            k = round(float(r))
            if k not in best or r == d["current"] or (abs(float(r) - k) < abs(float(best[k]) - k)
                                                      and best[k] != d["current"]):
                best[k] = r
        d["rates"] = [best[k] for k in sorted(best, reverse=True)]
    return d


def set_refresh(d, rate):
    return run("xrandr", "--output", d["output"], "--mode", d["mode"], "--rate", rate)


# ---------------------------------------------------------------- network
def parse_channels(text):
    """Usable 2.4 and 5 GHz channels from `iw phy <phy> channels`."""
    found = re.findall(r"\* (\d+) MHz \[(\d+)\](.*)", text)
    return [int(ch) for mhz, ch, rest in found if int(mhz) < 5950 and "disabled" not in rest]


def monitor_channels(name):
    """Returns (current channel, usable channels)."""
    phy = read(f"/sys/class/net/{name}/phy80211/name")
    m = re.search(r"channel (\d+) ", run("/usr/sbin/iw", "dev", name, "info")[1])
    return int(m[1]) if m else None, parse_channels(run("/usr/sbin/iw", "phy", phy, "channels")[1])


def interfaces():
    ok, out = run("ip", "-j", "addr")
    try:
        data = json.loads(out) if ok else []
    except ValueError:
        data = []
    res = []
    for i in data:
        name = i["ifname"]
        if name == "lo":
            continue
        base = f"/sys/class/net/{name}"
        wifi = os.path.exists(base + "/phy80211")
        res.append({
            "name": name, "wifi": wifi, "physical": os.path.exists(base + "/device"),
            "up": i.get("operstate") == "UP", "mac": i.get("address", ""),
            "spoofed": bool(i.get("permaddr")),
            "monitor": wifi and read(base + "/type") == "803", "channel": None, "channels": [],
            "ip": next((a["local"] for a in i.get("addr_info", []) if a["family"] == "inet"), None)})
        if res[-1]["monitor"]:
            res[-1]["channel"], res[-1]["channels"] = monitor_channels(name)
    return res


def network_info():
    ok, route = run("ip", "-4", "route", "show", "default")
    m = re.search(r"via (\S+) dev (\S+)", route) if ok else None
    dns = re.findall(r"^nameserver\s+(\S+)", read("/etc/resolv.conf"), re.M)
    ok, ssid = run("nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL", "device", "wifi", "list", "--rescan", "no")
    active = next((l for l in ssid.splitlines() if l.startswith("yes:")), None) if ok else None
    name, signal = active[4:].rsplit(":", 1) if active else (None, None)
    return {"gateway": m[1] if m else None, "dev": m[2] if m else None, "dns": dns,
            "ssid": name.replace("\\:", ":") if name else None, "signal": signal}


def wifi_enabled():
    ok, out = run("nmcli", "radio", "wifi")
    return out == "enabled" if ok else None


def bluetooth_enabled():
    ok, out = run("rfkill", "-J")
    try:
        items = next(iter(json.loads(out).values())) if ok else []
    except (ValueError, StopIteration):
        return None
    bt = [i for i in items if i.get("type") == "bluetooth"]
    return all(i["soft"] == "unblocked" for i in bt) if bt else None


def parse_ss(text):
    ports = {}
    for line in text.splitlines():
        p = line.split()
        if len(p) < 5:
            continue
        addr, _, port = p[4].rpartition(":")
        proc = re.search(r'"([^"]+)"', line)
        local = addr.split("%")[0].strip("[]") == "::1" or addr.startswith("127.")
        key = (p[0], port)
        old = ports.get(key)
        ports[key] = {"proto": p[0], "port": port, "local": local and (old is None or old["local"]),
                      "proc": proc[1] if proc else (old or {}).get("proc")}
    return sorted(ports.values(), key=lambda x: (x["local"], int(x["port"]) if x["port"].isdigit() else 0))


def listening():
    ok, out = run("ss", "-H", "-tulnp")
    return parse_ss(out) if ok else []


def firewall_state():
    """None when off, otherwise the comma separated list of allowed ports."""
    p = "/run/kalicontrol/firewall"
    return read(p) if os.path.exists(p) else None


def sysctl(key):
    return read("/proc/sys/" + key.replace(".", "/"), None)


# ---------------------------------------------------------------- services
_unit_files = (None, "")  # (fingerprint, output) of the last list-unit-files


def unit_files():
    """Startup state of every service. Slow to ask for, so only asked again after a unit folder changed."""
    global _unit_files
    stamp = []
    for base in ("/etc/systemd/system", "/run/systemd/system", "/usr/lib/systemd/system"):
        for d in (base, *sorted(glob.glob(base + "/*.wants")), *sorted(glob.glob(base + "/*.requires"))):
            try:
                stamp.append((d, os.stat(d).st_mtime_ns))
            except OSError:
                pass
    if _unit_files[0] != stamp:
        ok, out = run("systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager")
        if not ok:
            return False, out
        _unit_files = (stamp, out)
    return True, _unit_files[1]


def services():
    ok, units = run("systemctl", "list-units", "--type=service", "--all", "--no-legend", "--plain", "--no-pager")
    ok2, files = unit_files()
    if not (ok and ok2):
        return []
    res = {}
    for l in files.splitlines():
        p = l.split()
        if len(p) >= 2 and "@." not in p[0] and p[1] not in ("alias", "masked"):
            res[p[0]] = {"name": p[0], "boot": p[1], "active": "inactive", "desc": ""}
    for l in units.splitlines():
        p = l.split(None, 4)
        if len(p) >= 4 and p[1] == "loaded":
            s = res.setdefault(p[0], {"name": p[0], "boot": "static", "active": "", "desc": ""})
            s["active"], s["desc"] = p[2], p[4] if len(p) > 4 else ""
    return sorted(res.values(), key=lambda s: s["name"])


# ---------------------------------------------------------------- Kali tools
CATEGORIES = {
    "Recon & Scanning": "reconnaissance network-information network-information-dns network-service-discovery "
                        "discovery remote-system-discovery host-information identity-information "
                        "network-share-discovery snmp ssl-tls account-discovery vulnerability-scanning",
    "Web": "web-scanning web-vulnerability-scanning",
    "Passwords": "brute-force password-cracking password-profiling-wordlists credential-access hash-identification "
                 "os-credential-dumping pass-the-hash",
    "Wireless": "wifi wifi-credential-access bluetooth nfc radio-frequency",
    "Exploitation": "initial-access execution resource-development privilege-escalation active-directory "
                    "cisco-tools voip",
    "Sniffing & Pivoting": "network-sniffing collection lateral-movement protocol-tunneling exfiltration "
                           "command-and-control",
    "Forensics": "digital-forensics forensics forensic-carving-tools forensic-imaging-tools sleuth-kit-suite "
                 "recover respond detect",
}
_CAT = {"kali-" + c: name for name, cats in CATEGORIES.items() for c in cats.split()}


def tools():
    """Every tool in Kali's menu, installed or not, from the metadata Kali ships."""
    installed = set(run("dpkg-query", "-W", "-f", "${db:Status-Abbrev}${Package}\n")[1].splitlines())
    res = {}
    for f in glob.glob("/usr/share/kali-menu/applications/*.desktop"):
        cp = configparser.RawConfigParser(strict=False)
        try:
            cp.read(f, encoding="utf-8")
            d = cp["Desktop Entry"]
        except (configparser.Error, KeyError, UnicodeDecodeError):
            continue
        cats = d.get("Categories", "").split(";")
        pkg = d.get("X-Kali-Package", "").strip()
        if not pkg or not d.get("Exec") or "kali-kali-offsec-links" in cats:
            continue
        name = d.get("Name", pkg)
        res[name.lower()] = {
            "name": name, "desc": d.get("Comment", ""), "exec": d["Exec"], "icon": d.get("Icon", ""),
            "terminal": d.get("Terminal", "").lower() == "true", "pkg": pkg,
            "installed": "ii " + pkg in installed,
            "cats": {_CAT[c] for c in cats if c in _CAT} or {"Other"}}
    return [res[k] for k in sorted(res)]


def launch(command, terminal=False):
    try:
        argv = shlex.split(re.sub(r"%[a-zA-Z]", "", command))
        if terminal:
            if shutil.which("konsole"):
                argv = ["konsole", "-e", *argv]
            elif shutil.which("xfce4-terminal"):
                argv = ["xfce4-terminal", "-x", *argv]
            elif shutil.which("gnome-terminal"):
                argv = ["gnome-terminal", "--", *argv]
            elif shutil.which("qterminal"):
                argv = ["qterminal", "-e", shlex.join(argv)]
            else:
                argv = ["x-terminal-emulator", "-e", *argv]
        subprocess.Popen(argv, start_new_session=True, cwd=Path.home(), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return True, ""
    except (OSError, ValueError) as e:
        return False, str(e)


# ---------------------------------------------------------------- system
def live_mode():
    """None on an installed system, otherwise 'persistent' or 'temporary'."""
    if "boot=live" not in read("/proc/cmdline"):
        return None
    return "persistent" if glob.glob("/run/live/persistence/*") else "temporary"


def upgradable():
    ok, out = run("apt", "list", "--upgradable", timeout=60)
    return sum("upgradable from" in l for l in out.splitlines()) if ok else None


def dir_size(path):
    ok, out = run("du", "-sb", path, timeout=30)
    m = re.match(r"\d+", out.splitlines()[-1]) if out else None
    return int(m[0]) if m else 0


def recent_errors():
    ok, out = run("journalctl", "-b", "-p", "err", "-n", "60", "--no-pager", "-o", "short")
    return out if ok else ""
