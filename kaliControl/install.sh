#!/bin/sh
# Install:   sudo ./install.sh
# Uninstall: sudo ./install.sh --uninstall
set -eu
[ "$(id -u)" = 0 ] || { echo "Run this with sudo."; exit 1; }
here=$(dirname "$(readlink -f "$0")")
dest=/opt/kalicontrol
desktop=/usr/share/applications/kalicontrol.desktop
icon=/usr/share/icons/hicolor/scalable/apps/kalicontrol.svg
policy=/usr/share/polkit-1/actions/org.kalicontrol.helper.policy

rm -rf "$dest"
rm -f /usr/local/bin/kalicontrol "$desktop" "$icon" "$policy"
if [ "${1:-}" = "--uninstall" ]; then
    echo "kaliControl was removed. Settings it changed stay as they are."
    exit 0
fi

missing=""
for p in python3-pyqt6 python3-psutil qt6-svg-plugins iproute2 iw macchanger nftables pkexec; do
    dpkg -s "$p" >/dev/null 2>&1 || missing="$missing $p"
done
# shellcheck disable=SC2086
[ -z "$missing" ] || apt-get install -y $missing

# Owned by root on purpose: the helper runs as root, so users must not be able to edit it.
install -d "$dest/kalicontrol/pages"
install -m 644 "$here"/kalicontrol/*.py "$dest/kalicontrol/"
install -m 644 "$here"/kalicontrol/pages/*.py "$dest/kalicontrol/pages/"
install -m 755 "$here/kalicontrol-helper" "$here/kalicontrol.sh" "$dest/"
install -Dm 644 "$here/data/kalicontrol.desktop" "$desktop"
install -Dm 644 "$here/data/kalicontrol.svg" "$icon"
install -Dm 644 "$here/data/org.kalicontrol.helper.policy" "$policy"
ln -s "$dest/kalicontrol.sh" /usr/local/bin/kalicontrol
echo "Installed. Open kaliControl from your menu, or run: kalicontrol"
