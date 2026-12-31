# Lunar VPN

Lunar VPN manages a system Xray service from **Control Center → VPN**.
The selected server and firewall affect the host. Use a local session for
installation, upgrades and firewall changes. Keep a local terminal available.

## Quick controls and settings

Use **Control Center → VPN** to select a server, start or stop Xray, refresh
subscriptions or test servers. The card shows the configured server even when
Xray is stopped. During a switch the card keeps the previous server and
endpoint until the new selection is saved. **Service running** describes
systemd state. Selecting a server tests HTTPS; starting the existing
configuration does not. Use the globe to check the running tunnel
explicitly. Each client shows its last result for
up to 60 seconds, clearing it on page exit, a detected service stop or a change
of node. A past success cannot guarantee connectivity. **Network blocked**
means the kill switch is on and Xray is inactive or failed. Check the service
and use the local recovery steps below if needed.

Click the gear for **Lunar Settings → VPN**. The bottom row also opens
**Bypass** and **Subscriptions** directly. A new installation offers
**Add a connection**.

Search by profile, server, transport or visible address. Address and transport
matches show individual endpoints. The default order follows the provider.
Sorting by name or measured latency affects groups within each profile. The
latency shown for a group is for the first endpoint, which a click selects.
The server line shows the real transport and security of the selected node.
Expand a group to pin a specific server with the star. Pinned servers also
appear under Favorites. **Filters** can combine favorites, available servers
and a transport. Filters show individual nodes. **Available only** uses
successful results from the latest **Check all**. It never starts a test.
After a complete check, each group shows how many members passed. Latency
colors change above 80, 150 and 250 ms. **Cancel** stops a running check and
keeps results already received. Search, filters, sorting, expansion and latency
results are temporary. The traffic graph draws from left to right, then scrolls
through the last minute. Closing the page pauses drawing. The panel continues
to count traffic, so reopening the page shows the current session.

CLI failures, including failed tunnel checks, show a localized summary.
**Details** expands a sanitized, length-limited copy of the command's
error output when present. After **Refresh subscriptions**, expand **Details**
to see which profile IDs failed and why. Their cached servers remain available.
Details are plain text and are not translated or persisted. The **Check all**
command and its temporary probe processes stop on cancellation.

Open `lunar-settings vpn [section]`. Each action takes effect independently of
the editor's appearance draft. The sections are:

- `general`: show tunnel rates, show addresses or group same-name servers.
  All three default to on. Hiding rates affects the compact card only.
  Hiding addresses affects endpoint labels and
  search; provider-supplied names may still contain addresses.
- `subscriptions`: select **Add a connection** and enter a VLESS link or
  HTTPS URL. **Paste** reads the clipboard only when pressed. HTTPS imports
  accept an optional local name (up to 80 printable characters). Expand
  **Subscription actions** to rename, refresh or remove a subscription.
  Renaming changes the existing `name` field only. To restore the original
  default name, enter the provider hostname. Expand the server count to
  remove individual entries. Confirm removal in
  the dialog. Refreshing can restore provider entries. Removal does not
  stop Xray or erase the active runtime configuration.
- `bypass`: edit IPv4 and domain lists. Use **Installed applications** to
  search the desktop menu by name or command. Review the selected command
  and click **Add application** to save a snapshot. Re-add the launcher if
  its command changes. The picker skips hidden and terminal apps, launchers
  requiring a working directory and commands it cannot represent safely.
  You can also enter a trusted `Name|executable arguments` manually.
  Commands use whitespace-separated arguments;
  shell syntax, quoting and paths with spaces are unsupported. `#` starts a
  comment in existing lists. Removal matches the value before the comment.
  Apps are saved to `~/.config/vpn-bypass/apps.txt`.
  **Run** launches through `novpn`; quit existing instances first. Removing
  an entry does not change already running processes. Rules are blocked
  while the kill switch is active.
- `security`: confirm changes to encryption and the kill switch separately.
- `statistics`: view or refresh a subscription's usage, limit and dates.
  The local session shows the last minute of traffic, elapsed observation time,
  combined and directional totals, current, average and peak rates. Optionally
  save [daily totals](#traffic-statistics) and compare today, the last seven
  days or the last 30 days.
- `diagnostics`: view the service state, installed Xray version, configured TUN
  name and whether its interface exists, the last explicit tunnel check time
  and result in this client, the server count, and saved bypass rules.
  The TUN name and presence come from `xray-servers diagnostics` even if
  profiles are locked. **Status unavailable** means the interface check
  could not be completed. **Interface absent** requires a successful check.
  If `vpn-bypass list` fails, Bypass and Diagnostics show a read error and
  hide partial results. Check file permissions under `~/.config/vpn-bypass`
  and click **Refresh** in Diagnostics. The list does not verify installed
  firewall rules or running applications. The kill switch blocks bypass
  traffic even when entries are saved. Click **Check tunnel** to run
  `xray-servers probe` and check HTTPS through the active TUN without changing
  it. Errors before the HTTPS check leave its previous result intact. The
  last-check label is historical and does not prove current connectivity.

The existing profile store now accepts an optional `interface` object
(`showTraffic`, `showEndpoints`, `groupServers`) and an optional `favorites`
array of node IDs per profile. No migration is needed. Restore the defaults by
turning on each display option and unpinning servers. A missing provider node
can regain its star on refresh if its ID returns; explicit removal clears it.
These settings share the profile store's locking and encryption. They stay
out of `lunar/settings.json` and appearance exports.

## Traffic statistics

### Subscription usage

Open `lunar-settings vpn statistics`. The selector initially follows the
configured server's subscription, falling back to the first saved subscription.
Selecting another subscription here only changes the report. **Refresh**
updates that subscription's server list and usage together. Opening the page
makes no provider request. Refresh existing subscriptions once to get a
first reading. The last update time is local. Usage may include other devices.

On HTTPS import and refresh, Lunar reads `Subscription-Userinfo` from the
same response as the servers. The optional profile field `userInfo` stores
only `upload`, `download`, `total` (bytes), `expire` and `reset` (Unix
seconds) under the existing profile encryption policy. No migration is needed.
**Traffic used** sums both directions when both are available. **Traffic
remaining** stops at zero. Subscription units are decimal (GB); local counters
use binary units (GiB). Explicit `total=0` means **Unlimited** and `expire=0`
means **Never expires**. **Active until** comes from `expire`. **Quota reset**
appears only for an explicit `reset` timestamp, a provider extension. Lunar
does not infer a monthly cycle from expiration or interpret day counts as dates.

Missing, invalid or duplicate fields are unknown (—). Some providers send
`upload=0` as a placeholder while tracking only downloads; when `download` is
positive, Lunar shows that upload as unknown (—). A successful response
without usable statistics clears the old snapshot and shows **Statistics
unavailable**. A failed refresh keeps the last snapshot with a warning.
Removing a subscription removes its snapshot. Clearing local daily totals
has no effect on provider data.

### Current session

The Lunar panel starts one `xray-servers traffic watch` child for all screens
when the VPN CLI is installed. By default it reads Linux RX and TX counters from
the configured Xray TUN once a second. This includes all traffic through
that device and excludes bypass traffic. Sampling needs no subscription,
keyring access, network request or system helper change. It does not check
tunnel health. The graph interpolates between measurements; peaks are based
on measured intervals.

For a local template that already enables `api.services: ["StatsService"]`
with `api.listen` on `127.0.0.1` or `[::1]`, the sampler prefers the Xray
Stats API. This requires `stats: {}`, a tagged TUN inbound and both
`statsInboundUplink` and `statsInboundDownlink` in `policy.system`.
Lunar never enables a listener itself. The installed `xray api statsquery`
reads both counters without resetting them. Xray payload totals can differ
from interface byte counts. A timeout, missing direction or invalid reply
starts a fresh TUN baseline for the rest of the session. Reconnecting retries
the API. The session total identifies the source.

The private `$XDG_RUNTIME_DIR/lunar-vpn-traffic.json` snapshot contains only
recent rates, counters, source (`tun` or `xray`), elapsed time, sample time
and save status. The session
starts with the first observed counters. It restarts on a panel process restart,
runtime configuration replacement, TUN replacement, counter reset or loss of
the interface. A missing panel or unavailable counters leave the live graph
unavailable. Settings can still show saved days.

**Save daily totals for 30 days** is off by default. Enable it under
**Lunar Settings → VPN → Statistics** (`lunar-settings vpn statistics`).
Only subsequent daily totals are saved to
`$XDG_STATE_HOME/lunar-vpn/traffic.json` (default `~/.local/state/lunar-vpn/traffic.json`,
mode 0600). Its `days` map uses local dates, received bytes (`rx`), sent bytes
(`tx`) and observed milliseconds (`ms`). These aggregates are separate from
encrypted profiles. They contain no server identifiers, addresses or browsing
history. No migration is required.

Intervals count toward the date of the later reading. Totals update about
every 15 seconds and on observed disconnect. An abrupt exit can lose the last
batch. Check file permissions if saving fails. Only time observed by the
running panel counts. **Clear daily totals** resets the archive and continues
recording. Turning saving off deletes the archive after confirmation. Neither
action interrupts the session. CLI equivalents are `xray-servers traffic on`,
`traffic reset` and `traffic off`, without confirmation.

## Install or upgrade

**Existing installations:** the 0.6.1 Wofi changes require no VPN migration,
system helper update or Xray restart. Follow the [desktop update steps](../README.md#updating-and-removing-lunar).
Skip the privileged setup below if the current helpers are already installed.

From **0.5.3 or 0.5.4**, relink `hypr` and `quickshell` on a full desktop
for the clipboard helper and its settings page, then start
a new Hyprland session. Install `python-pillow` if the installer did not
provide it; it supplies image previews. No system helper update, Xray restart
or VPN setting migration is required. See [Clipboard history](lunar-settings.md#clipboard-history-v060)
before upgrading a history larger than 50 entries.

The **0.5.4** patch changed existing files in `quickshell` and `vpn`; no
relink, migration, new dependency, system helper update or service restart was
required for that patch alone. No settings are reset.

From **0.5.2** (`07b0cf5`), also relink the `vpn` package as in step 2 to
include all new VPN QML files; follow the 0.6.0 `hypr` and `quickshell` steps
above. No system helper update or Xray restart is required for the UI upgrades.

### First installation

Run the commands from the Lunar checkout. Include `~/.local/bin` in your
session `PATH` for the launchers and recovery commands.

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
5. Add a VLESS link or an HTTPS subscription in **Lunar Settings → VPN →
   Subscriptions**. Click a server in **Control Center → VPN** to apply it.
   Servers with the same display name in a subscription are grouped; clicking
   the group applies its first server, and the arrow shows the individual
   endpoints. Installing the patch alone does not rewrite `config.json` or
   change the current tunnel.

**Upgrading from 0.5.1:** repeat steps 2–4, then run `sudo systemctl restart xray.service`
if the unit does not come up. Reapply the selected server in Control Center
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
expansion is in-memory UI state only (`VpnServers.qml`), not persisted in
`settings.json` or profile files. Do not deduplicate by display name or endpoint alone: entries can differ
by credentials, transport or server role. Use `xray-servers remove` or the
Subscriptions section to remove a node.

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

Apply checks for a named TUN and validates the configuration before restarting
Xray. It then checks HTTPS at
`https://1.1.1.1/` using curl bound to the named TUN device. An unreachable
probe can reject a working server. Lunar service commands wait for the profile
writer lock, so a disconnect requested during a switch takes effect after the
switch or its rollback finishes. This can also mean waiting for a keyring prompt.

On failure Lunar tries to restore the previous file and service state.
If Xray was stopped before the switch, Lunar requests a stop even if restoring
the file fails and checks that Xray is no longer active. If rollback fails,
check `xray.service` locally and reapply a known working server before relying
on the tunnel. A failed file restore can leave the trial configuration on disk.
Lunar holds the old file in memory;
power loss or killing the writer during a switch can leave the file and
selection out of sync. **Service running** only reports systemd state.
The check and speed buttons contact Cloudflare using temporary proxy processes.

## Kill switch

**Off by default.** Apply an IPv4 literal server on a port other than 53 or
853 with the default `xray0` interface. In **Security**, choose **Enable kill
switch** and confirm. To unlock quickly in Control Center choose **Disable**
and **Confirm** within eight seconds. `xray-servers lock on`, `lock status` and `lock off` provide
the same actions without a confirmation step.

If another operation holds the profile lock, enabling the kill switch fails
immediately. Wait for the operation to finish, check the selected server and
try again. Status and emergency unlock remain available without that lock.
These changes require no system helper update, service restart or migration.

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

In **Security**, click **Encrypt profiles** and confirm, or run `xray-servers protect on`. Lunar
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

## Design for future VPN controls

The 0.5.3 design work covers the following proposals. Implementation is
deferred. Lunar has no dedicated panel widget, VPN notifications,
background HTTPS checks or automatic server changes.

### Panel widget and quick actions

- Offer the widget under **VPN → General**, off by default. Hide it when
  the CLI is missing. Place it next to the existing Control Center button
  without rewriting saved nine-widget layouts. Keep one status observer in
  the shell for all screens. Reuse the traffic snapshot for optional rates.
- Show a labeled icon for unknown, stopped, starting, running, failed or
  network blocked. Give blocked status priority. A recent HTTPS result has
  its own timestamp and expires after 60 seconds or a service or node change.
  Traffic counters and systemd state alone cannot establish tunnel health.
- Hover or keyboard focus shows a compact summary. Click or Enter opens a
  menu on the focused screen; Escape closes it. Offer Connect/Disconnect,
  Check tunnel, server selection in Control Center and a link to Diagnostics.
  Opening or hovering must never start a connection, fetch a subscription,
  prompt for a key or probe the network. Disable conflicting actions while
  a command runs. Keep emergency unlock behind its existing confirmation.
- Make desktop notifications independently optional and off by default.
  Send one localized notice per transition to blocked, persistent failure,
  recovery or successful failover. Suppress startup and duplicate events
  across screens. Link to Diagnostics and omit addresses, profile names,
  command output and credentials. A missing notification service must not
  affect connectivity.

### Automatic checks and recovery

1. Require separate opt-ins for checks, reconnection and failover. Explain
   the Cloudflare request and host-wide effect before enabling them.
   Recovery requires checks; failover also requires reconnection and an
   explicit ordered list of trusted profile and node IDs. Favorites alone
   never authorize a switch. Keep that list in the protected profile store
   when encryption is enabled and out of appearance exports.
2. Use a single scheduler in the shell. Arm it only for a user-started
   connection. While Xray is active, run at most one TUN-bound HTTPS check
   per minute. Count only completed negative results for the same node.
   Clear the count on success, a node change or resume from sleep. Pause on
   an unavailable network, unknown service state or a conflicting operation.
3. After three consecutive failures, report degraded connectivity. With
   recovery enabled, retry the same node once through the existing validated
   apply, probe and rollback path. If that fails with a successful rollback,
   try at most one approved alternative per minute, in order, once each.
   Recheck manual intent and the current node under the writer lock before
   acting. Skip missing or incompatible nodes. Never relax the kill switch,
   refresh subscriptions or fall back to a direct network request.
4. Stop on manual disconnect or selection, disabled checks, shell exit,
   locked profiles, failed rollback or exhausted candidates. Cancel pending
   work without interrupting an apply transaction. Require an explicit user
   action to resume after a failed recovery. Reset clears consent and the
   candidate list without changing the running tunnel.

Before enabling these features, use a fake clock and command stubs to test
multiple displays, hover and keyboard access, duplicate events, interrupted
checks, manual disconnect during backoff, rollback and exhaustion. Verify
that default settings produce no new network requests or service changes.

## Development handoff

This section is for the next agent working in the checkout. Keep it in English
and keep personal provider data outside the repository.

### 0.5.3 closeout (2026-12-23)

- Development is closed locally on top of 0.5.2 (`07b0cf5`). The patch
  includes the compact VPN client, six Settings sections, monitoring,
  diagnostics, CLI changes, tests, seven new QML files and eight new SVGs.
  Packaging, tagging and publication are separate actions requiring explicit
  approval. Do not push.
- Read `AGENTS.md`, `docs/lunar-settings.md` and the [roadmap](TODO.md#v053--vpn-experience).
  Check `git status --short`, `git diff` and `git diff --cached` before editing.
- This checkout is live via individual Stow symlinks. An unlinked
  `VpnNotice.qml` once caused a `VpnNotice is not a type` startup error.
  The component is now inline in `controlcenter/VpnPage.qml` and
  `settings/VpnSettingsPage.qml`.
  **Do not add new QML files without either arranging a relink or keeping the
  component in an already-linked file.** Tests copy the whole `quickshell`
  tree, so they cannot detect a missing live symlink. No system helper changes
  are needed for 0.5.3. Editing linked files can reload the shell and discard
  open drafts. Test a disposable copy before updating linked files. Do not
  restow, restart services or alter the session as a test.
- `docs/TODO.md` tracks the remaining live verification items. The user has
  installed the system helpers and confirmed that a real provider connection
  works after the two runtime fixes below. Do not inspect the user's live
  `~/.config/xray/config.json`, `servers.json`, subscription URL, links, UUIDs
  or keyring contents. Tests use synthetic nodes under temporary homes and
  isolated network namespaces.

### 0.5.3 implementation and UI decisions

Paths below are relative to `quickshell/.config/quickshell/lunar/` unless
otherwise noted. See [Quick controls and settings](#quick-controls-and-settings)
for user-facing behavior, storage and defaults.

- Keep Control Center compact. `controlcenter/VpnPage.qml` owns connection
  actions, emergency unlock and tests. `VpnServers.qml` owns the searchable
  list, sorting and favorites. `VpnTraffic.qml` shows current rates, session
  totals, connection time, a 60-second graph and speed test results. The
  graph is volatile; daily aggregates are opt-in.
- Server rows have 12 px horizontal padding, a 16 px flag or
  icon column and a 10 px gap. Nested rows add 16 px. Use `IconButton` and
  `Impl.IconImage` with Lunar colors. Flags and emoji in provider names
  remain data. New files under `icons/`: `alert`, `arrow-down`, `check`,
  `chevron-right`, `close`, `refresh`, `star`, `star-filled` (all `.svg`).
- `quickshell/.local/bin/lunar-settings` (repository root), `settings.qml`
  and `settings/SettingsWindow.qml` route deep links. `settings/VpnSettingsPage.qml`
  owns six sections, with `VpnProfiles.qml`, `VpnBypass.qml` and
  `VpnConfirmation.qml` alongside it. Keep VPN changes independent of
  appearance Apply/Cancel, including when opening an existing draft via IPC.
- `services/VpnService.qml` is registered in `services/qmldir`. Each client
  has its own instance. It uses `xray-servers list --json` and file metadata
  for updates. Keep secret input on stdin and provider data out of translation
  keys. Opening a page must never fetch subscriptions or start a tunnel.
  `detail` and `listDetail` hold sanitized CLI stderr for expandable notice
  details. `lastCheck` records the last completed probe or restart-and-check
  in memory. A failed `probe` or `apply --restart` with a known HTTPS outcome
  returns `{"check":"passed"}` or `{"check":"failed"}` on stdout in addition
  to the error on stderr. A failure before the check has no outcome. Keep
  historical results separate from the current node's status after rollback.
  `diagnostic` is refreshed only when `manageDiagnostics` is active.
  The `VpnNotice` component is inline in both clients, not a separate QML file,
  because the live tree links files individually.
- Tunnel check results are transient client state, keyed to the active node and
  valid for 60 seconds. They clear on page exit, a service stop or a node
  change. `VpnPage.qml` keeps failed switch details for a retry and never
  changes the displayed node until the backend commits it. Latency keys include
  the profile ID. Server filters produce individual rows; only the unfiltered
  list retains display-name groups. `VpnBypass.qml` reads
  `DesktopEntries.applications` on demand and filters out launchers that
  `Name|command` cannot represent safely.
- `shell.qml` owns one `xray-servers traffic watch` process. Both clients
  display its private runtime snapshot via `controlcenter/VpnTraffic.qml`.
  `components/Spark.qml` draws both VPN and monitor histories. Keep one
  outgoing sample for interpolation and stop animation on hidden pages.
  See [traffic statistics](#traffic-statistics) for optional storage and reset.
  Both clients render localized notices,
  retry and expandable details from `VpnService.detail` and `listDetail`.
- Backend paths from the repository root: `vpn/.local/lib/lunar-vpn/xray_core.py`
  and `vpn/.local/bin/{xray-servers,vpn-bypass}`. Commands include
  `favorite`, `interface`, `probe`, `diagnostics`, `rename`, `add-app` and
  `rm-app`. `xray-servers diagnostics` returns the Xray version, configured TUN
  name and whether `/sys/class/net/<name>` exists. `xray-servers check` installs
  SIGTERM/SIGINT handlers, passes a cancellation event to `core.check_nodes`
  and stops temporary Xray/curl process groups. `rename PROFILE` reads the new
  label from stdin. `import-sub --stdin-name` reads a URL and label on separate
  lines. The privileged helpers in `vpn-system/` are unchanged since 0.5.2.
- The UI groups nodes only inside each profile by exact trimmed display name.
  A group click calls `VpnPage.activateRow` with the first node; the arrow calls
  `toggleGroup`; a child click applies that exact node. Keep this interaction
  covered when editing the page. Do not group across subscriptions or remove
  provider nodes implicitly. Match latency results by profile and node. If the
  same node exists in multiple profiles, prefer the saved profile only when
  the node matches the runtime configuration. `vpn-bypass` edits existing
  list lines through a temporary file, preserving comments on no-op additions
  and stripping inline comments when matching removals.

### What was found during 0.5.2 live testing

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

### Verification and follow-up

- At the 0.5.3 closeout, all 139 tests passed in a disposable checkout. Qt 6
  `qmllint` reported six existing warnings in `shell.qml` and no new ones.
  `bash -n`, `git diff --check`, desktop entry validation and `visudo -cf`
  on a temporary rendered file passed. Earlier offscreen snapshots at 360
  and 520 logical pixels used synthetic data in Russian.
- **Still open:** in a disposable desktop session with a real provider,
  confirm the final layout, watch the graph through a close and reopen,
  cancel **Check all** and verify partial results and probe cleanup. Check
  failure details in both clients and compare Diagnostics with the service,
  TUN and saved rules. Do not use the maintainer's live session for these tests.
- Track [future implementation](TODO.md#vpn-follow-up) separately. The
  [widget and automation proposals](#design-for-future-vpn-controls) are
  design work only. App bypass still requires `novpn`; DNS policy is
  configured outside the UI.
- For a focused rerun use `TMPDIR=/tmp/opencode PYTHONDONTWRITEBYTECODE=1 pytest -q tests/test_vpn.py tests/test_settings.py -k vpn`.
  The editor tests use `tests/qml/Probe.qml` and command stubs. Preserve
  coverage of group expansion, connection rollback, favorite and speed
  controls, masked imports, confirmations, missing CLI and IPC navigation.
- Keep profile encryption opt-in and off by default; live keyring unlock and
  kill-switch toggling still need a maintainer test on a disposable session.
- Preserve the documented Kill Switch recovery commands before testing. Never
  enable it or change firewall/routing rules on the live machine as a test.
- Run `TMPDIR=/tmp/opencode PYTHONDONTWRITEBYTECODE=1 pytest -q`,
  `git diff --check`, `qmllint` on edited QML, `bash -n` on edited shell
  scripts, and `visudo -cf` on a temporary rendered sudoers file.
