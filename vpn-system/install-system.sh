#!/usr/bin/env bash
# Installs the root-owned split-tunnel helpers from this dotfiles package.
# Run with sudo: sudo ~/y2k77-dots/vpn/install-system.sh
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ $EUID -ne 0 ]]; then
    echo "run with sudo: sudo $0" >&2
    exit 1
fi

install -Dm755 "$DIR/vpn-bypass-apply" /usr/local/bin/vpn-bypass-apply
install -Dm755 "$DIR/vpn-bypass-dns-watch" /usr/local/bin/vpn-bypass-dns-watch
install -Dm644 "$DIR/vpn-bypass.service" /etc/systemd/system/vpn-bypass.service
install -Dm644 "$DIR/vpn-bypass-dns-watch.service" /etc/systemd/system/vpn-bypass-dns-watch.service

# Passwordless xray/vpn-bypass control for this user. Validate before install.
tmp="$(mktemp)"
install -m440 "$DIR/sudoers-lunar-vpn" "$tmp"
visudo -cf "$tmp" >/dev/null
install -Dm440 "$tmp" /etc/sudoers.d/lunar-vpn
rm -f "$tmp"

systemctl daemon-reload
systemctl enable vpn-bypass.service >/dev/null 2>&1 || true
systemctl enable vpn-bypass-dns-watch.service >/dev/null 2>&1 || true
systemctl restart vpn-bypass.service
systemctl restart vpn-bypass-dns-watch.service

if systemctl is-active --quiet xray.service; then
    systemctl restart xray.service
    echo "xray.service restarted to apply the current config."
fi

echo
systemctl --no-pager --lines=5 status vpn-bypass.service || true
echo
echo "vpn-bypass now starts and stops with xray.service."
echo "Wildcard entries (*.example.com) are learned from Xray DNS and expire after 6h."
echo
echo "Verify (as your user):"
echo "  novpn curl -s https://api.ipify.org; echo"
echo "  curl -s https://api.ipify.org; echo"
echo "The two addresses should differ. Restart Steam to move existing connections."
