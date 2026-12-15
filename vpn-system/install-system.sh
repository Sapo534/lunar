#!/usr/bin/env bash
# Installs the root-owned split-tunnel helpers and wires xray.service to the
# Lunar VPN config. Run with sudo: sudo ~/y2k77-dots/vpn-system/install-system.sh
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

TARGET_USER="${SUDO_USER:-}"
if [[ $EUID -ne 0 || -z "$TARGET_USER" ]]; then
    echo "run with sudo: sudo $0" >&2
    exit 1
fi

# Use the same account for Xray, both system services and sudoers.
if [[ ! "$TARGET_USER" =~ ^[a-zA-Z_][a-zA-Z0-9_.-]*$ || "$TARGET_USER" == ALL ]] ||
    [[ "$(id -u "$TARGET_USER")" == 0 ]]; then
    echo "Expected a non-root desktop user, got: $TARGET_USER" >&2
    exit 1
fi
TARGET_HOME="$(getent passwd "$TARGET_USER" | cut -d: -f6)"
[[ "$TARGET_HOME" == /* ]] || { echo "No home for $TARGET_USER" >&2; exit 1; }
XRAY_DIR="$TARGET_HOME/.config/xray"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
sed "s/^@USER@ /$TARGET_USER /" "$DIR/sudoers-lunar-vpn" > "$tmp/sudoers"
chmod 440 "$tmp/sudoers"
visudo -cf "$tmp/sudoers" >/dev/null
printf 'BYPASS_USER=%s\n' "$TARGET_USER" > "$tmp/bypass.env"

# Only apply creates the runtime config. An existing config can also serve
# as the user's own template (see xray_core.ensure_template).
runuser -u "$TARGET_USER" -- install -d -m 700 "$XRAY_DIR"
if [[ ! -e "$XRAY_DIR/config.json" && ! -e "$XRAY_DIR/template.json" ]]; then
    runuser -u "$TARGET_USER" -- install -m 600 \
        "$DIR/xray-base-config.json" "$XRAY_DIR/template.json"
    echo "Created Xray template. Apply a server in Lunar VPN to connect."
fi

install -Dm755 "$DIR/vpn-bypass-apply" /usr/local/bin/vpn-bypass-apply
install -Dm755 "$DIR/vpn-bypass-dns-watch" /usr/local/bin/vpn-bypass-dns-watch
install -Dm644 "$tmp/bypass.env" /etc/lunar-vpn/bypass.env
install -Dm644 "$DIR/vpn-bypass.service" /etc/systemd/system/vpn-bypass.service
install -Dm644 "$DIR/vpn-bypass-dns-watch.service" /etc/systemd/system/vpn-bypass-dns-watch.service
install -Dm440 "$tmp/sudoers" /etc/sudoers.d/lunar-vpn

# --- Xray core wiring (package: xray-bin or xray from the AUR) ---
if [[ -f /usr/lib/systemd/system/xray.service ]]; then
    # Keep override.conf for local settings. The package supplies CAP_NET_ADMIN.
    cat > "$tmp/50-lunar-vpn.conf" <<EOF
[Unit]
ConditionPathExists=$XRAY_DIR/config.json

[Service]
User=$TARGET_USER
ExecStart=
ExecStart=/usr/bin/xray run -config "$XRAY_DIR/config.json"
Restart=always
EOF
    install -Dm644 "$tmp/50-lunar-vpn.conf" /etc/systemd/system/xray.service.d/50-lunar-vpn.conf
    systemctl enable xray.service
    echo "Installed Lunar VPN settings for xray.service."
else
    echo "xray.service not found: install xray-bin (AUR), then rerun." >&2
fi

systemctl daemon-reload
systemctl enable vpn-bypass.service >/dev/null 2>&1 || true
systemctl enable vpn-bypass-dns-watch.service >/dev/null 2>&1 || true
systemctl restart vpn-bypass.service
systemctl restart vpn-bypass-dns-watch.service

if [[ -f "$XRAY_DIR/config.json" ]] && systemctl is-active --quiet xray.service; then
    systemctl restart xray.service
    echo "xray.service restarted to apply the current config."
fi

echo
systemctl --no-pager --lines=5 status vpn-bypass.service || true
echo
echo "vpn-bypass now starts and stops with xray.service."
echo "Wildcard entries (*.example.com) are learned from Xray DNS and expire after 6h."
echo
echo "Verify after applying a server (as your user):"
echo "  novpn curl -s https://api.ipify.org; echo"
echo "  curl -s https://api.ipify.org; echo"
echo "The two addresses should differ. Restart Steam to move existing connections."
