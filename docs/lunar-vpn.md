# Lunar VPN 0.5.2

Lunar VPN manages a system Xray service from **Control Center → VPN**.
The selected server and firewall affect the host. Use a local session for
installation, upgrades and firewall changes. Keep a local terminal available.

## Install or upgrade

1. Install a recent Xray with TUN support, `/usr/bin/xray` and `xray.service`
   with `CAP_NET_ADMIN` (e.g. `xray-bin` on Arch). Lunar uses systemd, sudo,
   nftables with `destroy` support, iproute2, Python, curl and wl-clipboard.
2. Run `./install.sh --dry-run vpn quickshell`, then `./install.sh vpn quickshell`.
   Profile encryption uses `python-cryptography`, `secret-tool` from `libsecret`
   and a running, unlocked Secret Service provider such as GNOME Keyring.
   The installer does not configure or unlock a keyring.
3. Review and run `sudo ./vpn-system/install-system.sh`. This installs root-owned
   helpers, sudoers rules and systemd configuration for the invoking user. It
   can restart Xray and the bypass services. It does not enable the kill switch.
   Only use this on a machine where that account may control host networking.
4. Review `~/.config/xray/template.json`. The installer supplies a template if
   missing and preserves an existing one. Older templates may contain an old
   provider's settings. Only use a trusted template. Review local routing,
   inbound listeners and logging before applying a server.
5. Add a VLESS link or an HTTPS subscription. Click a server to apply it.
   Servers with the same display name in a subscription are grouped; clicking
   the group applies its first server, and the arrow shows the individual
   endpoints. Installing the patch alone does not rewrite `config.json` or
   change the current tunnel.
6. On an upgrade from 0.5.1, rerun `./install.sh vpn quickshell`, then
   `sudo ./vpn-system/install-system.sh`, then `sudo systemctl restart xray.service`
   if the unit does not come up. Reapply the selected server in VPN settings
   so the regenerated `config.json` uses the current runtime template logic
   and drops duplicate DNS rules.

## Connection and DNS

Imports use stdin. **Refresh** fetches subscriptions explicitly; opening the
shell no longer downloads them in the background. HTTPS redirects must keep
the original hostname and port. Each origin gets a random device ID under
`~/.local/share/lunar-vpn/hwids/`. The old shared `hwid` file is left alone.
Providers enforcing device limits may require a device reset on first refresh.

Only supported VLESS transports with TLS or REALITY can be applied or tested.
For full JSON subscriptions Lunar extracts VLESS connection parameters and
rebuilds the proxy from the local template. Remote listeners, DNS, routing,
logging and arbitrary XHTTP options are excluded. Multi-hop configurations
and unsupported options may need a different subscription. Cached profiles
are checked again at use time. Trust the server operator with your traffic.

A provider may publish several distinct configurations under the same display
name. Lunar keeps them as separate nodes (their IDs differ) and groups identical
names within one subscription in the UI. A group shows its server count; after
expanding, each child shows its endpoint and short ID. Clicking the group applies
the first node in provider order and clicking a child applies that node. Group
expansion is in-memory UI state only (`VpnPage.qml`), not persisted in
`settings.json` or profile files. Do not deduplicate by display name or endpoint alone: entries can differ
by credentials, transport or server role. `xray-servers remove` and right-click
remain the explicit ways to remove a node.

Unprivileged Xray service setup requires the installed drop-in to provide
`AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE` and a matching
`CapabilityBoundingSet`. A base unit without those settings can otherwise fail
with `operation not permitted` while creating TUN. The unit also limits repeated
start attempts (`StartLimitIntervalSec=60`, `StartLimitBurst=5`) to avoid an
endless crash loop. The drop-in is installed by `vpn-system/install-system.sh`.

The generated TUN configuration sends port 53 queries through Xray DNS using
Cloudflare DNS over HTTPS via the proxy. This replaces the template resolver
list and removes `autoSystemDnsToGateway`: Lunar does not call `resolvectl` to
change per-link DNS, which can fail for an unprivileged system service. The
system resolver still reaches the TUN routing rules. Direct DNS can still
occur outside the TUN with the kill switch off,
including bootstrap lookups for server hostnames. Logs default to warnings.
For dynamic wildcard bypass, explicitly set `log.dnsLog` to `true` in the
local template and reapply. This enables info logging and can record visited
domains in the system journal. IP bypass is IPv4-only. Sites can share an IP.
Reloading bypass rules discards learned addresses until fresh DNS answers arrive.

Apply validates the configuration, restarts Xray and checks HTTPS at
`https://1.1.1.1/` using curl bound to the named TUN device. An unreachable
probe can reject a working server. On failure Lunar restores the previous
file and requests the previous service state. It holds the old file in memory;
power loss or killing the writer during a switch can leave the file and
selection out of sync. If rollback fails, check `xray.service` locally and
reapply a known working server. **Service running** only reports systemd state.
The check and speed buttons contact Cloudflare using temporary proxy processes.

## Kill switch

**Off by default.** Apply an IPv4 literal server on a port other than 53 or
853 with the default `xray0` interface. Click **Kill switch** twice within
eight seconds. `xray-servers lock on`, `lock status` and `lock off` provide
the same actions without a confirmation step.

The dedicated `inet lunar_vpn_lock` nftables output chain drops direct
host IPv4 and IPv6, including normal bypass apps and existing remote sessions.
It allows loopback, IPv4 through `xray0`, DHCPv4 and proxy packets with the
reserved socket mark `0x4c550001`. Direct TCP/UDP ports 53 and 853 are blocked
even with that mark. IPv6 is blocked, not tunneled. The rules remain across
Xray stops and restarts, until disabled, removed by another firewall manager
or rebooted. There is no boot-time protection. The status checks the chain
and drop policy; it cannot certify every path or other firewall rules.
Forwarded traffic, other network namespaces and privileged processes able to
set marks or change networking are outside this protection.

**Recovery:** run `xray-servers lock off` locally. If user tools are gone,
use `sudo /usr/local/bin/lunar-vpn-lock off` or
`sudo nft destroy table inet lunar_vpn_lock`. Do this before removing the
VPN helpers. Unstowing the user package leaves system services and rules in place.

## Profile encryption

Click **Encrypt profiles** twice or run `xray-servers protect on`. Lunar
atomically replaces `~/.config/xray/servers.json` with a version 2 envelope
containing `keyId` and a Fernet token (`encrypted`). The random key is stored
in Secret Service and verified before replacement. If the keyring is locked,
unlock it and reopen the VPN page. There is no plaintext fallback. Losing the
key requires reimporting profiles. Keep a secure backup before migration.

`xray-servers protect off` or the same control decrypts the profile store.
The key remains in Secret Service for existing backups. Do this before
downgrading. Protection covers saved links and subscription URLs in the
profile store only. The boot-time `config.json` still needs the active
credentials and is written with mode 0600. Existing templates, old backups,
legacy subscription files, clipboard history and journal entries are outside
the migration. Review those separately. The legacy subscription downloader
still writes a plaintext cache when explicitly invoked.

## Development handoff

This section is for the next agent working in the checkout. Keep it in English
and keep personal provider data outside the repository.

### Current state

- v0.5.2 builds on v0.5.1 (`a7dd0df`) with the VPN security and grouping
  changes. Packaging and publication require separate approval.
- `docs/TODO.md` tracks the remaining live verification items. The user has
  installed the system helpers and confirmed that a real provider connection
  works after the two runtime fixes below. Do not inspect the user's live
  `~/.config/xray/config.json`, `servers.json`, subscription URL, links, UUIDs
  or keyring contents. Tests use synthetic nodes under temporary homes and
  isolated network namespaces.
- Main implementation paths: `vpn/.local/lib/lunar-vpn/xray_core.py`,
  `vpn/.local/bin/{xray-servers,vpn-bypass,lunar-vpn-subscription,xray-generate.py}`,
  `vpn-system/{install-system.sh,sudoers-lunar-vpn,vpn-bypass-apply,vpn-bypass-dns-watch,lunar-vpn-lock,lunar-vpn-lock.nft}`,
  `quickshell/.config/quickshell/lunar/controlcenter/VpnPage.qml`,
  `tests/test_vpn.py` and `tests/test_settings.py::test_vpn_controls_offscreen`.
- The UI groups nodes only inside each profile by exact trimmed display name.
  A group click calls `VpnPage.activateRow` with the first node; the arrow calls
  `toggleGroup`; a child click applies that exact node. Keep this interaction
  covered when editing the page. Do not group across subscriptions or remove
  provider nodes implicitly.

### What was found during live testing

1. The base unit was overridden to run as the desktop user without ambient
   `CAP_NET_ADMIN`; Xray could not create `xray0`. The installer drop-in now
   grants the capabilities and the agent must tell the user to rerun
   `sudo ./vpn-system/install-system.sh` after changing it. Verify unit changes
   with `systemd-analyze verify` on a temporary unit; do not restart the live
   service as a test.
2. An older local template had `autoSystemDnsToGateway: true`. As an
   unprivileged service, Xray failed with `resolvectl dns failed`. `_runtime_config`
   now removes that key from the generated runtime config (without modifying
   `template.json`) and deduplicates/generates DNS routing rules. Reapplying a
   server is required for an existing runtime config to pick up this fix.
3. Repeated provider labels are expected. The host profile has many unique node
   IDs with repeated display names; grouping is presentation only. The old
   parser kept only one VLESS outbound per provider config, while 0.5.2 extracts
   all individual nodes using the local template for security.

### Remaining work and checks

- Keep profile encryption opt-in and off by default; live keyring unlock and
  kill-switch toggling still need a maintainer test on a disposable session.
- Preserve the documented Kill Switch recovery commands before testing. Never
  enable it or change firewall/routing rules on the live machine as a test.
- Run `TMPDIR=/tmp/opencode PYTHONDONTWRITEBYTECODE=1 pytest -q`,
  `git diff --check`, `qmllint` on edited QML, `bash -n` on edited shell
  scripts, and `visudo -cf` on a temporary rendered sudoers file. The last
  verified run was 125 passing tests. There is no `ruff` executable installed.
- Preserve unrelated uncommitted changes if the maintainer asks for a focused
  follow-up; inspect `git status --short` and `git diff` first. No push is allowed.
