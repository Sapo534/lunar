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
install -Dm644 "$DIR/vpn-bypass.service" /etc/systemd/system/vpn-bypass.service

systemctl daemon-reload
systemctl enable vpn-bypass.service >/dev/null 2>&1 || true
systemctl restart vpn-bypass.service

echo
systemctl --no-pager --lines=5 status vpn-bypass.service || true
echo
echo "Verify (as your user):"
echo "  novpn curl -s https://api.ipify.org; echo"
echo "  curl -s https://api.ipify.org; echo"
echo "The two addresses should differ. Restart Steam to move existing connections."
