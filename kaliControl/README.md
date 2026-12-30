<div align="center">

<img src="data/kalicontrol.svg" width="88" alt="">

# kaliControl

**A control center for Kali Linux.**
Power modes, Wi-Fi monitor mode, firewall, services and every Kali tool, in one window.

[Install](#install) · [Features](#features) · [Security](#security-model) · [Troubleshooting](#troubleshooting)

![The dashboard: CPU, temperature, memory, storage, network and power](docs/dashboard.png)

</div>

Laptops ship with apps like Armoury Crate or Legion Control. On Kali, the same jobs are spread over `cpupower`, `iw`,
`nft`, `sysctl`, `systemctl` and `apt`. kaliControl puts them behind switches with plain descriptions, and keeps
showing the real state of the machine, including changes you make in a terminal.

## Install

```sh
git clone https://github.com/jafarmammadli/linuxstuff.git
cd linuxstuff/kaliControl
sudo ./install.sh
```

Open **kaliControl** from the menu, or run `kalicontrol`.

| To | Run |
|---|---|
| Try it without installing | `./kalicontrol.sh` (needs `python3-pyqt6`, `python3-psutil` and `qt6-svg-plugins`) |
| Update | `git pull && sudo ./install.sh` |
| Uninstall | `sudo ./install.sh --uninstall` |

The installer copies the app to `/opt/kalicontrol` and installs any missing dependencies from Kali's own repositories.
Uninstalling leaves the settings you changed as they are.

## Features

| Page | What you can do |
|---|---|
| **Dashboard** | Watch CPU, temperature, memory, storage, network and power live |
| **Performance** | Switch between Quiet, Balanced and Performance, toggle turbo boost, cap CPU speed, see whether each GPU is asleep |
| **Battery & Display** | Check battery health, limit charging, set brightness, refresh rate, keyboard light and Fn lock |
| **Network** | Toggle Wi-Fi and Bluetooth, randomize a MAC address, enter monitor mode and pick a channel |
| **Security** | Block incoming connections except chosen ports, harden the kernel, toggle IP forwarding and ASLR, list open ports |
| **Services** | Start, stop and restart services, and choose what runs at startup |
| **Processes** | Search, sort and end processes |
| **Kali Tools** | Search the tools in Kali's menu, open the installed ones and install the rest |
| **Updates & Cleanup** | Update Kali, clear the package cache, trim logs, empty the trash |
| **System** | See machine details and recent errors, rename the computer |

<kbd>Ctrl</kbd>+<kbd>1</kbd> to <kbd>Ctrl</kbd>+<kbd>0</kbd> switch pages, <kbd>Ctrl</kbd>+<kbd>Q</kbd> quits.

<details>
<summary><b>More screenshots</b></summary>

![Performance page](docs/performance.png)
![Kali Tools page](docs/tools.png)

</details>

### Hardware support

Controls your machine does not support are hidden or greyed out.

| Feature | Needs |
|---|---|
| Power modes | `power-profiles-daemon` |
| Battery conservation, Fn lock | A Lenovo laptop using the `ideapad_acpi` driver |
| Refresh rate | An X11 session |
| Monitor mode | A Wi-Fi adapter and driver that support it |

### What survives a reboot

| Kept | Reset |
|---|---|
| Kernel hardening and IP forwarding (`/etc/sysctl.d/95-kalicontrol.conf`) | Firewall |
| Startup services | Turbo boost and CPU speed limit |
| Computer name | ASLR, which always comes back on |
| | Monitor mode and random MAC |

## Security model

The window runs as your normal user, never as root. Changes that need root go through one small script,
[`kalicontrol-helper`](kalicontrol-helper), which:

- accepts only a fixed list of actions and validates their arguments
- runs commands as argument lists, never through a shell
- is owned by root once installed, so other users cannot edit it

If you have passwordless `sudo`, the helper uses it. Otherwise the system asks for your password through polkit.

kaliControl has no telemetry. Its only web request of its own is the public IP check, which asks `api.ipify.org` when
you press **Check**. Installs and updates go through `apt`.

> [!WARNING]
> Use monitor mode only on networks you own or have permission to test.

## Troubleshooting

<details>
<summary><b>The power modes are greyed out</b></summary>

Install and start the service that provides them:

```sh
sudo apt install power-profiles-daemon
sudo systemctl enable --now power-profiles-daemon
```

</details>

<details>
<summary><b>My reverse shell or web server cannot be reached</b></summary>

If the firewall is on, add the listener's port under **Security → Allowed ports** and press **Apply**.

</details>

<details>
<summary><b>Wi-Fi is gone after using monitor mode</b></summary>

An adapter cannot stay connected in monitor mode. Press **Stop monitor** on the Network page, and NetworkManager takes
the adapter back.

</details>

## Development

Written in Python with PyQt6.

```
kalicontrol-helper      the only code that runs as root
kalicontrol/core.py     reads hardware and system state, no UI
kalicontrol/ui.py       theme, widgets and the page base class
kalicontrol/pages/      one class per page
data/                   menu entry, icon and polkit policy
tests/                  input validation, parsers and UI behaviour
```

Run the tests with `python3 -m pytest tests` (package `python3-pytest`). They do not change your system.

To keep the app light, pages are built when first opened, only the visible page refreshes, and refreshing stops while the
window is minimized. Slow reads run in the background.
