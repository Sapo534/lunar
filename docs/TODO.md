# Lunar Settings roadmap

Track shipped work with `[x]`. Keep incomplete features out of the visible UI.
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
- [ ] Verify HDR, VRR and recovery on physical displays with different refresh rates.

## v0.5 — Shell

- [x] Configure panel placement and reorder widgets by dragging them.
- [x] Customize workspace indicators, window behavior and notification styling.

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
- [ ] Package v0.5.2 only on explicit request. See the
      [handoff notes](lunar-vpn.md#development-handoff).

## v0.6 — Personalization+

- [ ] Save and switch between named appearance profiles and built-in presets.
- [ ] Export a portable profile to one file. Validate and preview it on import.
- [ ] Let maintainers ship an exported profile as the default for new installs.
- [ ] Generate a palette from a wallpaper and let users edit it before applying.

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
