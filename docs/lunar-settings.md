# Lunar Settings

## Product

Lunar Settings is a visual configurator for Lunar on Hyprland. It runs on
demand in a separate Quickshell process with a normal resizable window.
Closing it must leave the bar running. The main shell keeps quick theme and
language controls and opens the full editor from Control Center.

The design uses Lunar's monospace type, semantic colors and restrained borders
with more space than a popup. Use a sidebar on wide screens and compact
navigation on small screens. Content must scroll at high scale and support
English and Russian. Only expose working pages. Further presets come later.

## Running v0.1

Use Quickshell with Qt 6 (tested with Quickshell 0.3.2). Deploy the
`quickshell` Stow package, including `.local/bin` and `.local/share/applications`.
Ensure `~/.local/bin` is in the desktop session's `PATH`. Launch with
`lunar-settings`, the desktop entry or **Control Center → Settings**.
The launcher calls the existing window via IPC or starts a single instance
with `qs -n -p .../lunar/settings.qml`. Both QML entry points must be in
the same directory because Quickshell scopes imports to the configuration root.

Choose a theme under **Appearance**. In **Palette**, select a role, then
enter a six-digit hexadecimal color or use the RGB sliders. Editing a color
or resetting the palette selects Custom. **Language** includes a system
default. **Apply** (`Ctrl+S`) saves changes across all pages. **Cancel**
(`Esc`) or closing the window discards unapplied changes.

## Boundaries and data flow

```text
desktop entry / lunar-settings / Control Center
    -> lunar/settings.qml -> settings/ window, pages and editing session
    -> shared lunar/services/{Preferences,Theme,I18n}.qml
    -> temporary preview in the running Lunar shell
    -> Apply -> XDG_CONFIG_HOME/lunar/settings.json -> watched by both processes
```

- `lunar/shell.qml` owns panels and shell IPC.
  The settings application imports shared QML, not the shell entry point.
  QML singletons are per process; never rely on shared in-memory state.
- The committed preferences are the baseline. A draft overlays them while
  editing. `PreviewClient` sends newline-delimited JSON deltas to the shell's
  `PreviewServer` over a display-specific socket in `$XDG_RUNTIME_DIR`.
  `null` clears the preview. Disconnecting also drops it, including on crash.
  If the shell is absent, the editor still previews and saves locally.
- Apply saves a validated snapshot atomically. Cancel and closing discard the
  draft. Reset changes the draft only. Quick changes in Control Center persist
  immediately when no preview is active. External edits during a draft block
  Apply until Cancel. Invalid JSON blocks writes; repair the file externally.
  A failed write keeps the editor draft available for retry.
- Use `$XDG_CONFIG_HOME/lunar` (default `~/.config/lunar`) for user data.
  `settings.json` contains `theme` (`light`, `dark`, `user`), `language`
  (`en_US`, `ru_RU`, or empty for system) and optionally `palette`. Preserve
  unrelated keys. The existing flat `theme.json` supplies legacy custom colors
  until a palette is saved. Do not delete or rewrite it on startup.
- Palette roles: `background`, `surface`, `control`, `border`, `text`, `muted`,
  `accent`, `success`, `warning`, `error`. Use `#RRGGBB`; derive contrast,
  hover and secondary colors. Defaults belong in `Theme.qml`.
- Hyprland uses preferred modes and automatic placement. It loads optional
  `$XDG_CONFIG_HOME/lunar/hardware.lua` last. Put trusted, machine-specific
  `hl.monitor`, `hl.device` and cursor `hl.env` calls there. On upgrades,
  copy personalized rules there before replacing a previous config. Hyprpaper
  uses `hypr/wallpaper.jpg`, a relative link to the repository artwork.
  Never export hardware settings in a visual profile by default.

## Future integrations

The QML frontend owns navigation and drafts. Introduce a small Python standard
library backend when native configuration generation is needed. Render only
owned files, validate before replacement and keep the last working state.
Do not parse and rewrite arbitrary user Lua. Give each integration an opt-out.
Kitty, Wofi, Dunst, GTK and Qt synchronization is required; some clients need
a restart. Monitor changes need a separate watchdog and timed rollback, not
a timer in a window that may disappear.

## Acceptance checks for the foundation

1. Open from a launcher, the command line and Control Center. Reopening should
   activate the existing window. No duplicate panels or extra startup tasks.
2. Test empty preferences, existing theme files, missing keys and malformed
   data with a disposable home. Opening the app must not rewrite preferences.
3. Change theme, edit a custom color and switch language. Verify the other
   process previews the changes and disk contents remain unchanged.
4. Cancel, close and terminate the editor during preview. The shell should
   return to the saved state. Apply and restart both processes to check persistence.
5. Check narrow layouts, high DPI, keyboard input and both languages. Verify
   failure feedback for unwritable configuration and concurrent changes.
6. Check Hyprland with and without machine-specific overrides. Avoid changing
   the active display mode or starting real services during verification.
