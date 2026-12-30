# kaliControl

A control center for Kali Linux, in the spirit of Armoury Crate and Legion Control.

![Performance page](docs/performance.png)

## Install

```sh
sudo ./install.sh
```

Then open **kaliControl** from the menu, or run `kalicontrol`. To try it without installing, run `./kalicontrol.sh`.
To remove it, run `sudo ./install.sh --uninstall`.

## What it controls

| Page | Controls |
|---|---|
| Dashboard | Live CPU, temperature, memory, storage, network and power |
| Performance | Quiet / Balanced / Performance, turbo boost, CPU speed limit, GPU state |
| Battery & Display | Battery health, conservation mode, brightness, refresh rate, keyboard light, Fn lock |
| Network | Wi-Fi, Bluetooth, random MAC, monitor mode with channel picker, public IP |
| Security | Firewall with allowed ports, kernel hardening, IP forwarding, ASLR, open ports |
| Services | Start, stop and enable services |
| Processes | Search, sort and end processes |
| Kali Tools | Search all the tools in Kali's menu, open or install them |
| Updates & Cleanup | Updates, package cache, logs, trash |
| System | Machine details, computer name, recent errors |

`Ctrl+1` to `Ctrl+0` switch pages. Controls your hardware does not have are hidden or greyed out.

Battery conservation and Fn lock need a Lenovo laptop. Refresh rate needs an X11 session.

### What survives a reboot

- **Kept:** hardening switches, IP forwarding (`/etc/sysctl.d/95-kalicontrol.conf`), startup services, computer name.
- **Reset:** firewall, turbo boost, CPU speed limit, ASLR, monitor mode, random MAC.

## How it works

The app runs as your normal user. Changes that need root go through `kalicontrol-helper`, which accepts only a fixed
list of actions and checks every argument. It uses passwordless `sudo` if you have it, and asks for your password
otherwise.

```
kalicontrol-helper      the only code that runs as root
kalicontrol/core.py     reads hardware and system state
kalicontrol/ui.py       theme and widgets
kalicontrol/pages/      one class per page
tests/                  python3 -m pytest tests
```

Written in Python with PyQt6. Everything it needs is in Kali's own repositories.
