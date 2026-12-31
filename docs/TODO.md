# Lunar Settings roadmap

Use `[x]` for completed work in this checkout. Implementation, physical testing
and publication are separate tasks. Keep incomplete features out of the visible UI.
See [architecture and acceptance checks](lunar-settings.md) and
[design constraints for planned features](lunar-settings.md#planned-features).

## v0.1 — Foundation

- [x] Split Hyprland into focused Lua modules.
- [x] Document repository conventions, ownership and acceptance checks.
- [x] Replace machine-specific defaults with portable fallbacks and local overrides.
- [x] Add a standalone, single-instance Quickshell window, launcher and desktop entry.
- [x] Build responsive navigation, shared controls, English and Russian UI.
- [x] Ship the first complete appearance page: theme tiles, custom palette,
      live preview, reset, cancel, apply and persistence.
- [x] Keep quick controls in Control Center and link to the full editor.
- [x] Exercise the two-process workflow and compatibility with existing preferences.
- [x] Automate offscreen editor, preview, crash recovery and failed-write retry tests.

## Automatic installation

- [x] Implement an idempotent installer around the existing Stow packages.
      Detect dependencies, back up conflicts, preserve personal settings and
      support a dry run. Test clean installs, upgrades and removal separately.

## v0.2 — Appearance

- [x] Hyprland borders, opacity, gaps, rounding, shadows and blur.
- [x] Validated generation and rollback for application-specific settings.
- [x] Per-application palette synchronization: Kitty, Wofi, Dunst.

## v0.3 — Personalization

- [x] Wallpaper gallery, per-output selection and scaling.
- [x] Discover fonts, icons and cursor themes. Integrate GTK and Qt.
- [x] Animation preview, timing and Bézier editor.

## v0.4 — Displays

- [x] Discover active displays and their supported resolutions and refresh rates.
- [x] Arrange displays by dragging them. Handle hotplug and identical models.
- [x] Configure resolution, refresh rate, rotation, scale, HDR and VRR per output.
- [x] Restore the last working layout after 15 seconds without confirmation,
      even if the editor exits.

### Hardware verification

- [x] Verify HDR on a physical monitor.
- [x] Verify 180 Hz on an external monitor and 60 Hz on a laptop separately.
- [x] Verify resolution changes and rollback on a single display.
- [x] Confirm that the monitor's refresh rate follows the frame rate with HDR enabled.
- [ ] Verify that changing only VRR in Lunar Settings takes effect and rolls
      back on Hyprland 0.57.2 without a manual workaround.
- [x] Run the laptop panel and an external HDMI display together. Select
      1920×1080 at 120 Hz on the external display.
- [x] Check scaling and move windows between the laptop and external display.
- [x] Verify that the 15-second rollback restores the external monitor to
      120 Hz while the laptop panel stays at 60 Hz.
- [ ] Investigate [washed-out HDMI output](lunar-settings.md#displays) when
      HDR is enabled in Lunar but the monitor stays in SDR.
- [x] Test monitor power cycling and physical cable removal separately. Check
      that Settings refreshes and windows remain accessible on the active screen.
- [x] Reconnect to the same port and check layout, modes, HDR where supported,
      per-display wallpapers and exactly one panel per screen.
- [x] Unplug the external display during a layout trial and verify that the
      laptop screen keeps showing the desktop.
- [x] Unplug HDMI during a 60 Hz trial and verify that reconnecting restores
      the previously confirmed 120 Hz mode.
- [x] Check display and panel recovery after suspend and resume.

## v0.5 — Shell

- [x] Configure panel placement and reorder widgets by dragging them.
- [x] Customize workspace indicators, window behavior and notification styling.
- [x] Keep panel menus out of fullscreen applications, limit keyboard focus to
      text entry and preserve menus during [screenshots](lunar-settings.md#shell-controls).

## v0.5.1 — Hyprland

- [x] Automatically reload saved window and animation changes without reloading
      monitors. Keep saved settings and show recovery instructions if reload fails.
- [x] Apply cursor themes and size immediately, warn about personal cursor
      overrides and restore the previous cursor when management is disabled.

## v0.5.2 — Lunar VPN

- [x] Add an opt-in, host-wide kill switch blocking direct IPv4, IPv6 and DNS.
- [x] Rebuild provider nodes using a local template, require TLS or REALITY and
      limit subscription redirects and device IDs to one HTTPS origin.
- [x] Route TUN DNS through the proxy, disable DNS logging by default and
      discard stale dynamic bypass entries on reload.
- [x] Encrypt profiles with a key in Secret Service on request.
- [x] Restore the previous configuration after a failed restart or tunnel check.
- [x] Exercise the firewall in a private Linux network namespace and test the VPN
      page with command stubs. Document [upgrade and recovery](lunar-vpn.md).
- [x] Verify a live provider connection after fixing unprivileged TUN
      capabilities and removing `autoSystemDnsToGateway` from generated configs.
- [x] Group servers with the same display name inside each subscription. Clicking
      a group applies its first server; expanding it allows direct selection.
- [ ] Verify the kill switch, recovery and profile encryption with a real provider
      and keyring on a disposable desktop session.
- [x] Publish [v0.5.2](https://github.com/Sapo534/lunar/releases/tag/v0.5.2). See the
      [handoff notes](lunar-vpn.md#development-handoff).

## v0.5.3 — VPN experience

Development closed on 2026-12-23. See the [VPN guide](lunar-vpn.md) for
upgrade steps and the [handoff](lunar-vpn.md#development-handoff) for
verification and remaining manual checks.

- [x] Share VPN command handling between the compact client and Lunar Settings.
- [x] Open a specific VPN section in a new or existing editor without saving
      pending appearance changes. Hide VPN when the user CLI is absent.
- [x] Move imports, profile removal, per-subscription refresh, bypass rules,
      app launchers, encryption and the kill switch into Settings.
- [x] Keep emergency unlock in Control Center. Show the configured server,
      tunnel rates, latency check progress and speed test results.
- [x] Search servers, pin individual nodes and sort by name or measured latency.
- [x] Offer an explicit HTTPS tunnel check in Diagnostics.
- [x] Align server names and replace Unicode controls with themed SVG icons.
- [x] Show explicit tunnel check results, blocked network status and retry
      after failed switches. Link directly to bypass and subscriptions.
- [x] Filter individual servers by favorites, availability and transport.
      Color latency and show the number of available servers in a group.
- [x] Name and rename subscriptions, collapse import and subscription actions,
      choose compatible desktop applications and remove commented bypass rules.
- [x] Animate the system monitor and VPN graphs from left to right, then scroll
      smoothly. Keep sampling TUN traffic when the VPN page closes.
- [x] Add session rates, peaks, duration and optional 30-day local totals with
      reset in Lunar Settings → VPN → Statistics.
- [x] Cancel all-server checks without leaving probes running, keep partial
      results, and show localized errors with expandable CLI details.
- [x] Show Xray version, TUN presence, last check and saved bypass rules in
      Diagnostics.
- [x] Keep the configured server visible until a switch commits, distinguish
      HTTPS results from command errors and expose failed probe details in both clients.
- [x] Design the [optional panel widget, quick actions and notifications](lunar-vpn.md#panel-widget-and-quick-actions).
- [x] Design [opt-in checks, reconnection and failover](lunar-vpn.md#automatic-checks-and-recovery).

## v0.5.4 — VPN diagnostics and refresh errors

- [x] Read the TUN name and presence together, independently of profile access.
      Distinguish unavailable diagnostics from an absent interface.
- [x] Report failed bypass reads and discard partial output. Show an empty
      list only after a successful read.
- [x] Show batch subscription refresh failures in Control Center → VPN → Details.

### VPN follow-up

- [x] Separate provider quota, expiration and optional reset dates from local
      session totals in Statistics. Support local Xray StatsService with TUN
      fallback and preserve unknown values on incomplete provider responses.
- [x] Serialize service commands with server switches, reject kill switch
      activation during a switch and keep emergency unlock available. Test
      missing TUN settings, concurrent disconnects and failed rollback.
- [ ] Verify the 0.5.3 layout, graph, check cancellation, error details and
      diagnostics with a real provider in a disposable desktop session.
- [x] Publish [v0.5.3](https://github.com/Sapo534/lunar/releases/tag/v0.5.3).

Future implementation, with no target version assigned:

- [ ] Implement the optional widget, hover menu, quick actions and notifications.
- [ ] Implement automatic checks, reconnection and failover with separate opt-ins.
- [ ] Evaluate privacy mode, a DNS editor and further app bypass improvements.

## v0.6.0 — Personalization+

Development closed on 2026-12-26. See the [settings guide](lunar-settings.md) for
usage and upgrade details.

- [x] Save and switch between [named appearance profiles and built-in presets](lunar-settings.md#appearance-profiles-v060).
- [x] [Export a portable profile](lunar-settings.md#profile-import-and-export) to one file. Validate and preview it on import.
- [x] Verify profile transfer on a second physical machine with different
      displays, fonts and cursor themes. Automated tests use isolated homes.
- [x] Let maintainers ship an exported profile as the [default for new installs](lunar-settings.md#default-profile-for-new-installations).
- [x] [Generate a palette from a wallpaper](lunar-settings.md#generate-a-palette-from-a-wallpaper) and let users edit it before applying.
- [x] Tune optimized Hyprland blur and inactive window opacity, and match the
      [window reset defaults](lunar-settings.md#desktop-integrations).

### Clipboard History

See the [interaction and storage design](lunar-settings.md#clipboard-history-v060).

- [x] Configure history capacity and exclusions in Lunar Settings. Apply
      exclusions before saving text, images or metadata.
- [x] Handle existing histories larger than 50 entries. Show the number of
      entries at risk and require confirmation before enforcing a smaller limit.
- [x] Mask potentially sensitive entries with slowly drifting, blinking dots
      in theme colors. First activation reveals the tile; the next copies it.
- [x] Show text and image previews in a responsive Pinterest-style masonry
      layout. Offer a separate Images tab as a display preference.
- [x] Record capture times. Group history by local day and subdivide today by hour.
- [x] Add sorting and filters alongside search in the history popup.
- [x] Test capture exclusions, retention, concurrent writers, image storage
      and removal confirmation with a private database and synthetic input.
- [x] Test masked previews, image copying, date boundaries and keyboard
      navigation with synthetic history and an isolated clipboard.

## v0.6.1 — Wofi appearance

- [x] Keep [Wofi's rounded corners](lunar-settings.md#wofi-v061) transparent
      with and without GTK 3 palette sync.
- [x] Highlight the selected row in both styles and fit eight full rows.

## v0.7 — Keybindings

- [ ] Browse, record, edit and reset keyboard shortcuts.
- [ ] Identify conflicting shortcuts and show the affected actions before saving.
- [ ] Manage applications that start with the Hyprland session.

## v0.8 — System

- [ ] Configure mouse and touchpad behavior per device.
- [ ] Manage keyboard layouts and layout switching.
- [ ] Expose power-saving options supported by the current system.

## v0.9 — Polish

- [ ] Measure startup time and idle resource use, then address bottlenecks.
- [ ] Check keyboard navigation, focus visibility, contrast and high-DPI layouts
      in English and Russian.
- [ ] Add diagnostics for missing dependencies and configuration failures.
- [ ] Fix regressions and cover each fix with a test.

## v1.0 — Release

- [ ] Migrate saved settings and profiles across versions and verify recovery
      from interrupted upgrades.
- [ ] Test fresh installs, upgrades and removal on multiple machines.
- [ ] Document supported configurations, known limitations and recovery steps.
