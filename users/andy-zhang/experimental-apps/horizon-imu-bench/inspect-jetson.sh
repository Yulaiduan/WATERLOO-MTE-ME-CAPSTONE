#!/usr/bin/env bash
# Read-only Horizon inventory. Run bash inspect-jetson.sh on the Jetson.
# No input. Prints hardware, package versions, root mount, service states and
# serial access. No sudo, peer list, network changes, firmware access or GPU test.
# Missing utilities or restricted fields can leave individual probes incomplete.
set -u
printf 'Board: '
if test -r /proc/device-tree/model; then tr -d '\000' </proc/device-tree/model; else printf 'unknown'; fi
printf '\n'
uname -rm
grep '^PRETTY_NAME=' /etc/os-release
if test -r /etc/nv_tegra_release; then head -1 /etc/nv_tegra_release; fi
dpkg-query -W -f='${Package} ${Version} ${Status}\n' nvidia-jetpack nvidia-l4t-core nvidia-l4t-bootloader 'cuda-toolkit-*' tailscale openssh-server 2>/dev/null | grep 'install ok installed'
if test -r /sys/class/dmi/id/bios_version; then cat /sys/class/dmi/id/bios_version; fi
findmnt -no SOURCE,FSTYPE,TARGET /
lsblk -o NAME,SIZE,TYPE,TRAN,MOUNTPOINT | grep -E 'disk| /$'
if command -v nvcc >/dev/null; then nvcc --version | tail -2; else echo 'nvcc unavailable on PATH'; fi
systemctl get-default
systemctl show tailscaled.service ssh.service ssh.socket -p Id -p ActiveState -p SubState -p UnitFileState
python3 --version
if command -v tailscale >/dev/null; then
    tailscale status --json | python3 -c 'import sys,json; d=json.load(sys.stdin); print("Tailnet",d.get("BackendState"),"Online",d["Self"].get("Online"),"Health alerts",len(d.get("Health") or []))'
    tailscale debug prefs 2>/dev/null | grep -E '"(RunSSH|WantRunning)"'
fi
if command -v lsusb >/dev/null; then lsusb -d 0483:3754 || echo 'No matching ST-LINK'; fi
for dev in /dev/ttyACM*; do
    test -c "$dev" || continue
    stat -c '%n %G %a' "$dev"
    if test -r "$dev" && test -w "$dev"; then echo 'Serial read/write allowed'; else echo 'Check serial permissions'; fi
done
