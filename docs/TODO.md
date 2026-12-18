# Lunar Settings roadmap

Track shipped work with `[x]`. Keep incomplete features out of the visible UI.
See [architecture and acceptance checks](lunar-settings.md).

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

- [ ] Discover capabilities, arrange outputs, handle hotplug and identical displays.
- [ ] Mode, rotation, scale, HDR and VRR with independent 15-second rollback.

## v0.5 — Shell

- [ ] Panel layout, drag-and-drop widgets and workspace indicators.
- [ ] Window behavior and notification styling.

## v1.0 — Release

- [ ] Portable profile import/export, built-in presets, migration and recovery.
- [ ] Test on multiple machines and document supported configurations.
