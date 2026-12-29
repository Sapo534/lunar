# Lunar Settings

## Product

Lunar Settings is a visual configurator for Lunar on Hyprland. It runs on
demand in a separate Quickshell process with a normal resizable window.
Closing it must leave the bar running. The main shell keeps quick theme and
language controls and opens the full editor from Control Center.

The design uses Lunar's monospace type, semantic colors and restrained borders
with more space than a popup. Use a sidebar on wide screens and compact
navigation on small screens. Content must scroll at high scale and support
English and Russian. Only expose working pages. See the [roadmap](TODO.md)
for planned features.

## Running unstable

The editor displays `0.6.1 (unstable)`. This guide covers the
[0.6.1 development milestone](TODO.md#v061--installation-and-documentation),
including Wofi, screen sharing and Discord backup code detection. See
[installation](installation.md) for the wizard and Fish defaults.

### VPN

[Lunar VPN](lunar-vpn.md) has quick controls in Control Center and a page in
Lunar Settings when `~/.local/bin/xray-servers` is executable. Open it with
`lunar-settings vpn` or append `general`, `subscriptions`, `bypass`, `security`,
`statistics` or `diagnostics`. The launcher routes to the existing editor via IPC, or passes
the initial section to a new instance via `LUNAR_SETTINGS_VPN`. Display trials
must finish before navigating. VPN actions apply immediately via the VPN CLI.
The appearance draft stays intact; its footer and shortcuts are inactive on
the VPN page. Closing the editor still discards unapplied appearance changes.
The editor waits for a running VPN change to finish before accepting a close.
The bypass picker reads Quickshell's `DesktopEntries` only while open. Selecting
an application fills the command field for review. Saving and running it are
separate actions. See [VPN controls and storage](lunar-vpn.md#quick-controls-and-settings).

The [panel widget and automatic recovery](lunar-vpn.md#design-for-future-vpn-controls)
are proposals for later versions. Switching servers and checking
the tunnel require a user action.

**Statistics** shows the current session from the panel's shared TUN sampler.
The panel keeps sampling when the tab closes. The system monitor and VPN use
the same animated one-minute chart; only visible charts animate. Optional
[daily VPN totals](lunar-vpn.md#traffic-statistics) are stored separately from
appearance settings and can be cleared or disabled in Statistics.

**Diagnostics** shows the last HTTPS check completed in this editor.
If a check cannot start, the previous result stays visible. Expand **Details**
to read the error. Tunnel diagnostics work with locked profiles. An unavailable
interface status or an unreadable bypass list can be retried with **Refresh**.
The bypass list shows saved entries; it does not verify which rules are in effect.

### Launching the editor

Use Quickshell with Qt 6 (tested with Quickshell 0.3.2) and Python 3
(standard library only). The installer includes `qt6-imageformats` for
gallery previews and `qt6ct` for Qt 6 integration. Deploy the
`quickshell` Stow package, including `.local/bin` and `.local/share/applications`.
Ensure `~/.local/bin` is in the desktop session's `PATH`. Launch with
`lunar-settings`, the desktop entry or **Control Center → Settings**.
The launcher calls the existing window via IPC or starts a single instance
with `qs -n -p .../lunar/settings.qml`. Both QML entry points must be in
the same directory because Quickshell scopes imports to the configuration root.

### Appearance and palette

Choose a theme under **Appearance**. In **Palette**, select a role, then
enter a six-digit hexadecimal color or use the RGB sliders. Editing a color
or resetting the palette selects Custom. **Language** includes a system
default. **Apply** (`Ctrl+S`) saves the appearance and language draft. **Cancel**
(`Esc`) or closing the window discards unapplied changes. [Displays](#displays)
uses a separate draft and confirmation step. The appearance shortcuts are
inactive on VPN and Clipboard history. Use **Save rules** for clipboard edits.

## Appearance profiles (v0.6.0)

In **Appearance**, choose a profile below the theme tiles. **Nightfall** sets
the dark theme and a top panel with workspace dots. **Daybreak** sets the
light theme and a bottom panel with workspace names. Both presets keep the
widget order, title format and custom palette. They cannot be overwritten.

Enter a unique name under **Personal profiles** and choose **Save as new
profile** to capture the current draft. A snapshot includes the theme, the
active Custom palette (including legacy colors), full panel layout, window
appearance, animations, notification style, fonts, icons and cursor settings.
Language, window behavior, application palette sync, GTK and Qt sync switches,
wallpapers, displays, cursor recovery data and private settings stay local.
Selecting a profile replaces its visual fields in the draft. Save any edits
you want to keep as a separate profile before switching.

Editing after selection marks the profile as modified. Choose what to keep:

| Action | Result |
| --- | --- |
| **Apply** | Save the current appearance and any staged profile changes. The selected snapshot stays unchanged unless you updated it. |
| **Update profile → Apply** | Replace the selected personal snapshot with the current draft. |
| **Save as new profile → Apply** | Keep the original snapshot and save the draft under a new name. |
| Select the same profile again | Restore its visual settings in the draft. |
| **Cancel** or close the editor | Discard all unapplied changes, including profile additions and removals. |

**Remove profile** requires confirmation within eight seconds and keeps the
current appearance. Apply to finish removal. Removing the last personal
profile leaves the built-in presets available.

This step adds no dependencies or migration. The optional `appearanceProfiles`
object in `settings.json` has `version: 1`, `selected` (empty, `preset:nightfall`,
`preset:daybreak` or `user:` followed by the name), and ordered `items` with
`name` and `settings`. Names are trimmed, unique ignoring case, and limited to
48 printable characters without angle brackets. The editor sends only the
draft settings to the panel during preview. The writer checks changed
collections, including inactive snapshots, before replacing any files. An
unsupported version disables profile controls while other edits preserve the
collection. If a manually edited snapshot fails validation, cancel and repair
`appearanceProfiles` in `settings.json` before retrying.

### Profile import and export

Under **Appearance → Export profile**, choose a local `.json` file outside
the checkout. Export writes the current appearance immediately, including
unsaved visual edits. It uses the selected profile or preset name, or `Lunar`
if none is selected. It leaves the draft and saved settings unchanged. Cancel
does not delete exported files. Choose a new filename or confirm replacement
of an existing valid Lunar profile. Other files are protected.

To try a profile on a second machine:

1. Save any local edits you want to keep. For an easy way back, save the
   current appearance as a personal profile and click **Apply**.
2. Choose **Appearance → Import profile** and open the exported file. Check
   the proposed name, palette and missing resources. When names collide,
   Lunar adds a suffix such as ` (2)`. **Dismiss** leaves the draft untouched.
3. Choose **Preview profile** to add the new personal profile to the draft
   and switch to it. Review the panel, window effects and desktop styles.
   The running shell previews the theme and panel. Native files stay unchanged.
4. Choose **Apply** to save the profile and active appearance together.
   **Cancel** or closing the window discards the entire draft.

To undo an applied import, switch back to another profile or restore your
previous settings, and remove the imported profile if desired.

Profile import and application were verified on a second physical machine on
2026-12-26. Automated tests cover resource fallbacks and simulated display
assignments.

Files contain the visual settings listed above, including the names of
desktop resources. Install resources separately. If a font is unavailable,
the preview and new profile keep the local font and size. Missing icon themes
keep local icons. A missing Xcursor or Hyprcursor theme keeps the local
cursor settings together. Language, application sync switches, wallpaper
paths, monitor identifiers, hardware rules, commands, shortcuts, clipboard
data, VPN settings and other profiles are excluded.

The file is one UTF-8 JSON object with `format: "lunar-appearance"`, integer
`version: 1`, `name` and `settings` (the same visual snapshot as a personal
profile). Portable names cannot contain `/` or `\`. Only regular files up to
64 KiB are accepted. Unknown or duplicate keys, invalid values, unsupported
versions and symbolic links are rejected. Export stages the file on the same
filesystem with mode 0600 and replaces the destination atomically. If a
transfer fails, check the file, permissions and format and retry. No new
dependency, persistent key or migration is required.

#### Example profile

This complete file uses the dark theme and workspace dots. Empty objects
restore the defaults for those sections, so applying this example clears
managed window effects, animation overrides, notification styling and desktop
style choices. The existing GTK and Qt sync switches remain in effect.

```json
{
  "format": "lunar-appearance",
  "version": 1,
  "name": "Evening",
  "settings": {
    "theme": "dark",
    "panel": { "edge": "top", "indicator": "dots" },
    "hyprland": {},
    "animations": {},
    "notifications": {},
    "toolkits": {}
  }
}
```

All six fields under `settings` are required. For `"theme": "user"`, add
`palette` with all ten [color roles](#boundaries-and-data-flow). Omit
`palette` for `light` and `dark`. The file version is independent of the
Lunar release number. To share the original snapshot of a modified profile,
select it again before exporting. Review the profile and resource names
before sharing the file.

### Default profile for new installations

Maintainers can copy one reviewed [export](#profile-import-and-export) to
`defaults/appearance.json` at the repository root. The [example](#example-profile)
works as is. Keep private exports elsewhere. Without this optional file,
installation keeps the built-in defaults and creates no preferences.

The [interactive installer](installation.md) uses the same profile checks as
the CLI. Choose the shell preset to install just `quickshell`. The installer
does not store a separate language or appearance preference. The website's
language and theme switches apply only in the browser.

Run `./install.sh --dry-run quickshell` to see whether initialization would
run. With Python available, the dry run validates the profile and checks for
destination conflicts. A real install checks again before linking. The
installer skips initialization if the Lunar shell directory, launcher or
`$XDG_CONFIG_HOME/lunar` (default `~/.config/lunar`) already exists, including
an empty directory or dangling link. This preserves legacy `theme.json`,
`hardware.lua`, selected profiles and edits even on upgrades that have never
saved preferences. Direct Stow commands and other packages skip this step.

After Stow succeeds, the installer creates a private settings directory and
saves a selected, editable copy under `appearanceProfiles` along with the
active appearance. It uses the normal writer without requesting a live
Hyprland reload or cursor change. Review any enabled window effects, animation,
cursor or Dunst overrides before shipping. Lua overrides require Hyprland for
validation. Start a new session to use them. Application and toolkit sync
remain off. Missing icon and cursor themes use local defaults. Font detection
uses `fc-list` from Fontconfig; if unavailable or unsuccessful, named fonts
and their sizes fall back to local defaults. No new required dependency,
preference key or migration is needed.

Invalid profiles, linked configuration roots, destinations inside the
checkout and conflicting Dunst overrides stop initialization. If writing fails
after linking, the packages stay linked. Resolve the cause and use **Import
profile** in Lunar Settings to retry. Updating or deleting the repository file
does not change installed copies. To reset, switch to another appearance,
disable any unwanted overrides, remove the personal profile and apply.
Uninstalling keeps the user's settings.

## Desktop integrations

Without a [default profile](#default-profile-for-new-installations), all
integrations start disabled. Upgrading from v0.1 or v0.2 requires no conversion:
rerun the installer with the same package selection to link the new files.
The **Windows** page previews geometry and opacity locally. Enable management
to edit the controls. Active and inactive borders follow the accent and border
colors. **Reset window settings** stages the shipped geometry and effects with
management still enabled. Turn management off and apply to remove all overrides.
Personal `hardware.lua` overrides still load last.

The Lunar Hyprland configuration enables optimized blur (`new_optimizations`).
The defaults are blur size 11, three passes, 100% active opacity and 90% inactive
opacity. Existing window settings and profiles keep their saved values. Use
**Reset window settings → Apply** to adopt the new values in a managed setup.
The optimization switch belongs to the base configuration and stays outside
appearance profiles. No migration or new dependency is required.

Since v0.5.1, a successful save that changes or removes `appearance.lua` or
`animations.lua` requests one `hyprctl reload config-only`. This includes
quick theme changes that update managed border colors. The command skips
monitor reloads. Display trials still require confirmation. No migration or
new dependency is required.

Outside a Hyprland session the files take effect at the next login. If `hyprctl`
is missing, times out after two seconds or fails to acknowledge the reload,
Lunar keeps the saved files and shows a warning. Run `hyprctl reload config-only`
to retry. Check `hyprctl configerrors` if a setting still has no effect.

In **Applications**, enable each client separately. Apply and quick theme changes
in Control Center update the selected files. Draft previews never write native
files or reload clients. The paths below are relative to `$XDG_CONFIG_HOME`.

| Integration | Owned file | Activation |
| --- | --- | --- |
| Hyprland | `lunar/appearance.lua` | Lunar `hypr` package and Lua-capable Hyprland; automatic reload on save |
| Displays | `lunar/displays.lua` | Immediate trial via `hyprctl eval`; Lunar `hypr` package for persistence |
| Kitty | `kitty/lunar-colors.conf` | Lunar `kitty` package; open a new terminal or reload its config |
| Wofi | `lunar/wofi.css` | Next Super+R or Super+Space via Lunar `hypr` bindings; direct `wofi` keeps its default stylesheet |
| Dunst | `dunst/dunstrc.d/90-lunar.conf` | User `dunst/dunstrc` and `dunstctl reload` or restart |
| Wallpapers | `lunar/hyprpaper.conf` | Lunar `hypr` autostart; Apply updates a running Hyprpaper via IPC |
| Animations | `lunar/animations.lua` | Lunar `hypr` package; automatic reload on save |
| Desktop environment | `lunar/toolkits.lua` | Cursor via `hyprctl setcursor` on Apply; Lunar `hypr` package for the next session |
| GTK 3/4 | `lunar/gtk/gtk-{3,4}.0/settings.ini`, `gtk-{3,4}.0/gtk.css` | Next session; GTK reads the palette on application startup |
| Qt 6 | `qt6ct/qt6ct.conf`, `lunar/qt-colors.conf` | Next session with the qt6ct platform theme |

Turning a switch off and applying removes its overrides. Shared files such
as `appearance.lua` and the Dunst drop-in remain while another option uses them.
Use the same activation steps to restore a client's original appearance.
Unstowing the packages leaves these user files in place; disable sync before
uninstalling if you want to remove them.

### Wofi

The Wofi package uses a 500-pixel content width and eight result rows. An
accent stripe marks the selected row. Both styles draw the rounded panel
inside a transparent window. GTK 3 palette sync leaves the background of
windows named `#window` to the application so the corners stay transparent.
The GTK 3 and 4 background rule also skips popup and tooltip windows.

After upgrading, apply an appearance change in Lunar Settings to regenerate
enabled stylesheets, then reopen Wofi. With both Wofi and GTK sync disabled,
just reopen Wofi. No new dependencies or settings migration are required.

## Shell controls

Version 0.5 requires no new dependencies or data migration. As on any upgrade,
relink the `quickshell` package to include new QML files. Save open drafts
before updating a running shell: Quickshell can reload changed sources.

**Panel** applies one layout to all screens. Choose the top or bottom edge,
numbers, dots or names for workspaces, and the application, title or both for
the active window. Drag a widget by its label or use the up/down buttons.
The first entry is leftmost. The active window occupies spare width. The
player stays centered when it follows the window and there is room. Each
screen skips unavailable widgets without changing the saved order. Drag
the panel horizontally if the fixed widgets exceed the screen width.

The running shell previews these changes on every screen. Cancel or closing
the editor restores the saved panel. **Reset panel** stages the shipped
layout. Without a running shell the editor can still save the arrangement.

Panel menus stay closed over a fullscreen application on the focused display,
including when invoked by a shortcut. Entering fullscreen closes an open menu.
Maximized windows still allow menus. Opening a menu leaves keyboard input with
the application until you select a text field. Clipboard history focuses search
on opening. Click outside a menu to dismiss it.

**Super+I** keeps the menu on its original display beneath the selection overlay.
The selection shading and border cover the menu until capture. Cancelling
the selection also restores input. If the capture command is interrupted,
the shell releases the hold after 30 seconds. The existing
[screen sharing rules](#screen-sharing) still apply to protected menus.
No new dependency, preference or migration is required.

The system monitor keeps its own widget preferences in `~/.config/lunar/monitor.json`.
GPU readings depend on `nvidia-smi` or AMD driver counters. Calendar events
and alarms live in `~/.local/share/lunar/planner.json`. Neither file is part
of an appearance profile.

### Screen sharing

With the Lunar `hypr` and `quickshell` packages, the `lunar-clipboard` layer
always uses Hyprland's `no_screen_share` rule. This covers the entire history
window, including revealed entries and images. To also hide Control Center,
volume, system monitor, player, clock and tray menus, enable **Panel → Hide
other panel menus during screen sharing** and **Apply**. The panel itself,
including button highlights and window titles, stays visible. Separate app
windows, notifications and text pasted into a shared app are outside these rules.

In the Hyprland share picker, choose **Workspaces** and select the workspace
to broadcast. The stream stays on that workspace when you switch. Hyprland
0.57.2 omits protected layers when rendering a workspace. Monitor and region
captures can show black rectangles. The capture source is chosen by the user
or recording application; Lunar does not change it.

The local `hidePanelPopups` boolean in `settings.json` defaults to `false`
and stays outside appearance profiles. Apply adds or removes the `lunar-popup`
rule in `appearance.lua` and requests a configuration reload. **Reset panel →
Apply** turns the optional rule off. Clipboard protection is independent.
No new dependency or migration is required. After upgrading, restart the
shell for native tray menu support and reload the Hyprland configuration,
or start a new session. Without the matching Hyprland rules, capture is
unprotected. If reload fails, retry it before sharing. Check a test recording
with synthetic content in your capture client before relying on this feature.
End-to-end checks through the portal and PipeWire in Discord and OBS, including
nested tray menus and multiple outputs, are [still open](TODO.md#v061--installation-and-documentation).

### Window and notification controls

- **Windows → Manage window behavior** independently controls Dwindle or
  Master tiling and pointer focus. Turning it off removes those overrides.
  Apply to reload the configuration. Appearance settings share `appearance.lua`
  and remain active until disabled separately.
- **Applications → Style Dunst notifications** controls corner, width, radius
  and border. The local sample uses the bundled normal urgency colors unless
  palette sync is on. Apply and run `dunstctl reload`. Disable styling to
  restore the base geometry. The Dunst palette switch works independently;
  disabling both removes the generated drop-in.

## Displays

Use a Lua-capable Hyprland with `hyprctl` (tested with 0.57.2). The page
reads `hyprctl -j monitors all` on entry and every three seconds while visible.
Choose an active output by connector or click its rectangle. Drag rectangles
to place them in logical pixels. Edges snap together. **Arrange in a row**
puts outputs in connector order starting at the origin. Resolve overlaps
before testing. A change to the active outputs discards a stale display draft.

- Select an advertised resolution and refresh rate. Rotation and scaling
  change the size of the rectangle. Hyprland may reject a fractional scale
  or choose a different mode; Lunar checks the resulting layout before saving.
- HDR requests 10-bit output. The HDR and VRR controls require the corresponding
  hardware capabilities reported by Hyprland. VRR uses the Hyprland default,
  Off, On or Fullscreen only. Hyprland reports current VRR activity, so Lunar
  reads its saved policy from the `-- VRR` comment in `displays.lua`. Avoid
  configuring the same outputs in `hardware.lua`: personal rules load last and
  a separate per-output VRR override cannot be inferred from live activity.
- Identical models have separate connector names. During a trial Lunar also
  checks the reported manufacturer, model and serial. Saved rules follow the
  connector if panels are swapped. Saving replaces the complete set of Lunar
  rules with the current active outputs. Disabled outputs are skipped. Mirrored
  layouts and unadvertised custom modes cannot be edited here.

**Test layout** (`Ctrl+S`) starts a separate Python watchdog. It locks
`lunar/.displays.lock`, snapshots the current layout, checks the generated Lua
and tries it in the running session. **Keep** within 15 seconds to replace
`$XDG_CONFIG_HOME/lunar/displays.lua` atomically. No change to `settings.json`
or migration is required. **Revert**, editor exit, timeout, a changed display
set or a failed save triggers rollback. **Cancel** before a test discards
only the display draft. To remove the saved rules, cancel pending edits,
select **Test automatic layout** and confirm the preferred modes, automatic
placement and scale, normal rotation and SDR.

The watchdog needs a responsive compositor. If restoring the snapshot fails,
it requests a Hyprland reload. If the watchdog itself is killed during a trial,
run `hyprctl reload` to restore the saved configuration. To recover from a
confirmed unusable layout, move `lunar/displays.lua` out of the config directory
from a text console and restart the session. Check personal `hardware.lua`
rules if the problem persists.

HDR and variable refresh were verified together on a single display. If VRR
is unavailable, check the monitor's Adaptive-Sync setting. On Hyprland 0.57.2,
changing only VRR can leave the previous policy active. Check for conflicting
`hardware.lua` rules and use the monitor's live refresh counter to confirm
that the refresh rate follows the frame rate.

Resolution changes and rollback were checked on one display. A 180 Hz external
monitor and a 60 Hz laptop were tested separately. For outstanding mixed-rate,
hotplug and resume checks, see [hardware verification](TODO.md#hardware-verification).

## Personalization

### Wallpapers

The gallery lists the bundled `hypr/wallpaper.jpg`, `~/Pictures/Wallpapers`,
`$XDG_DATA_HOME/lunar/wallpapers` (default `~/.local/share/lunar/wallpapers`)
and assigned images. **Refresh** rescans these directories. **Open image…**
accepts local JPEG, PNG, BMP and WebP files. The original image must stay
available. Lunar checks extensions and file signatures, and rejects control
characters, `#`, `$`, commas, braces and backslashes in Hyprpaper paths.
Move or rename an incompatible file before assigning it.

Select **All displays** to set the fallback, or a connector for an override.
Choose cover, contain or tile. Saved connectors remain selectable when
disconnected. **Clear assignment** removes only the selected entry. If only
individual overrides remain, unassigned outputs use the bundled image when
available. Clearing the last entry removes `lunar/hyprpaper.conf` and restores
the normal Hyprpaper configuration on the next login. The gallery previews
locally until Apply.

On Apply, Lunar writes `lunar/hyprpaper.conf` and updates a running Hyprpaper
immediately through `hyprctl hyprpaper wallpaper`. It first updates affected
active outputs, including those returning to the fallback after an override
is cleared. If the fallback changed, Lunar sends the wildcard rule last so
newly connected outputs use it too. It never launches Hyprpaper. If IPC is unavailable or
fails, the files are still saved and apply on the next session. Clearing all
assignments immediately applies the bundled fallback when available. A
runtime explicit rule for an output disconnected while its assignment was
removed cannot be cleared through IPC; reconnecting that output may restore
its previous runtime image until you apply a wallpaper change again or start
a new session. Unavailable images block changes to assignments until replaced
or cleared. Unrelated edits remain available.

### Generate a palette from a wallpaper

Open **Wallpapers**, choose a display and select an image. Once the preview
loads, click **Generate palette**. Lunar
uses the full image, including areas cropped by the selected fit. The chosen
display determines the source image; the palette applies to all screens.

The current background determines whether the result is light or dark.
Quickshell's `ColorQuantizer` samples the image locally on demand. A vivid
sample supplies the accent hue and tints the backgrounds. Near-gray images
produce a neutral accent. Success, warning and error keep their familiar
green, amber and red hues. Lunar adjusts foreground lightness for contrast.

Generation replaces all ten Custom colors in the draft and opens **Palette**.
Edit individual colors or use **Reset palette** for the built-in Custom colors.
**Apply** saves the entire draft, including any wallpaper assignments.
**Cancel** discards all pending edits. An existing profile snapshot stays
unchanged unless you update it. Changing the wallpaper later does not
regenerate the palette.

If the image is unreadable, the button stays disabled. If no colors are
available or sampling takes over five seconds, the draft stays intact.
Retry or choose another image. Leaving the page or changing the selection
while sampling discards the result. No new dependency, preference key or
migration is required.

### Desktop styles

Qt supplies installed font families. Lunar discovers icon themes, Xcursor
directories and Hyprcursor manifests in `~/.icons`, `$XDG_DATA_HOME/icons`
and the `icons` directories under `$XDG_DATA_DIRS`. Theme names used in
generated files accept letters, digits, spaces, underscores, dots, hyphens,
parentheses and plus signs.

GTK and Qt switches independently sync the palette, interface font and icons.
GTK defaults use a private `XDG_CONFIG_DIRS` entry; personal `settings.ini`,
desktop settings services and app-specific styles may take precedence. Qt 6
uses `QT_QPA_PLATFORMTHEME=qt6ct` and Fusion. Lunar refuses to replace existing
unmanaged GTK CSS and qt6ct files. Keep the corresponding integration off to
retain personal files. Xcursor uses `XCURSOR_THEME` and `XCURSOR_SIZE`.
Choosing a Hyprcursor theme sets `HYPRCURSOR_THEME` and `HYPRCURSOR_SIZE`;
choose **System default** to remove that override. Both use the cursor size
slider. **Reset desktop styles** clears the selections and disables integration.
Start a new session for toolkit environment changes.

On Apply, Lunar sends a changed cursor theme or size to Hyprland with
`hyprctl setcursor`. Hyprcursor takes priority over an enabled Xcursor theme.
Selecting **System default** for Hyprcursor returns to the selected Xcursor
if enabled. Disable both and apply to restore the previous cursor. Some
applications draw their own cursors and need a restart or a new session.
If the command fails, Lunar keeps the files and shows a warning. A successful
response does not guarantee that Hyprland found the theme.

The page checks `lunar/hardware.lua` for direct `hl.env` calls setting cursor
variables on entry and **Refresh**. These rules load last and may override
Lunar at login. The check looks for literal variable names at the start of a
statement; it does not evaluate Lua, conditions or computed names. Review
personal rules before removing any conflicting assignments.

### Animations

Choose windows, workspaces, layers, fades or borders. Each override applies to
the group's corresponding Hyprland leaves. Adjust the duration, drag the two
Bézier handles, use the four coordinate sliders or choose a curve preset.
Editing activates an override. **Replay** animates a sample locally.
Turning off the group and applying restores its original timings and curves.
No other groups change.

## Boundaries and data flow

```text
desktop entry / lunar-settings / Control Center
    -> lunar/settings.qml -> settings/ window, pages and editing session
    -> shared lunar/services/{Preferences,Theme,I18n}.qml
    -> temporary preview in the running Lunar shell
    -> Apply -> scripts/lunar_apply.py -> selected native files
        -> XDG_CONFIG_HOME/lunar/settings.json -> watched by both processes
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
- Optional `sync` stores the `kitty`, `wofi` and `dunst` booleans. Optional
  `hyprland` stores `enabled`, `shadow` and `blur` booleans, integer `border`,
  `gapsIn`, `gapsOut`, `rounding`, `shadowRange`, `blurSize`, `blurPasses` and
  integer percentages `activeOpacity` and `inactiveOpacity`. Disabled window
  settings can be re-enabled later. Ranges are enforced in `lunar_apply.py`.
- Optional `wallpapers` maps connector names (empty string for the fallback)
  to `{path, fit}`. Optional `animations` maps `windows`, `workspaces`,
  `layers`, `fade` and `border` to `duration` (50–2000 ms) and integer
  `x1`, `y1`, `x2`, `y2` percentages (0–100). The renderer converts milliseconds
  to Hyprland's deciseconds. Empty maps disable these integrations.
- Optional `panel` contains `edge` (`top` or `bottom`), `indicator` (`numbers`,
  `dots` or `names`), `title` (`both`, `app` or `title`) and `order`. The first
  value of each list is the default. The default order is `center`, `workspaces`,
  `window`, `player`, `tray`, `stats`, `clipboard`, `volume`, `clock`. A custom
  order must include each exactly once. Invalid orders display the default;
  reset the panel before saving to repair a malformed layout.
- Optional `behavior` contains `layout` (`dwindle` or `master`) and integer
  `followMouse` (0 or 1). Optional `notifications` contains `origin`
  (`top-left`, `top-right`, `bottom-left`, `bottom-right`) and integer pixels
  for `width` (240–600), `radius` (0–32) and `frame` (0–8). Empty objects
  disable each override. These share the existing managed-file checks and
  rollback with appearance and palette sync.
- Optional `toolkits` stores `gtk`, `qt`, `cursorEnabled` switches, `font`,
  `fontSize` (8–24 pt), `icons`, `cursor`, `hyprcursor` and `cursorSize`
  (16–64 px). `scripts/discover.py` lists local resources on demand;
  `scripts/personalization.py` validates options and renders owned files.
- Since v0.5.1, the writer saves `cursorRestore` (`theme`, `size`) on first
  activation and removes it when both cursor overrides are disabled. The
  source is the editor's inherited Hyprcursor or Xcursor environment. Changes
  made only through earlier `hyprctl setcursor` calls cannot be queried.
  Older installations without a snapshot use the environment on the next
  cursor change, skipping previously managed themes. The fallback is `default`
  with the inherited size or 24 px. No manual migration is required.
- Palette roles: `background`, `surface`, `control`, `border`, `text`, `muted`,
  `accent`, `success`, `warning`, `error`. Use `#RRGGBB`; derive contrast,
  hover and secondary colors. Defaults belong in `Theme.qml`.
- Hyprland uses preferred modes and automatic placement. It loads optional
  `$XDG_CONFIG_HOME/lunar/hardware.lua` last. Put trusted, machine-specific
  `hl.monitor`, `hl.device` and cursor `hl.env` calls there. On upgrades,
  copy personalized rules there before replacing a previous config. The
  default `hypr/wallpaper.jpg` is a relative link to the repository artwork.
  Never export hardware settings in a visual profile by default.

## Saving and recovery

The editor and shell send the original file text, draft and active palette over
stdin to a short-lived Python process. The writer locks `lunar/.apply.lock`,
checks the baseline, validates types, ranges and six-digit colors, and renders
fixed templates. It verifies changed Lua fragments with `Hyprland --verify-config`
in isolation. Existing native files must carry Lunar's generated header.
Keep `$XDG_CONFIG_HOME`, `lunar` and output directories free of directory
symlinks, including folded Stow links. Individual managed files must be regular
files. For an older installation where `~/.config/kitty` and `~/.config/dunst`
link to this checkout as whole directories, run `./install.sh --no-deps kitty dunst`
from the checkout to relink just their files. A missing dependency, conflicting file, failed check or write error
leaves the draft available. Resolve the cause and retry. A concurrent change
requires Cancel and a fresh edit.

Each replacement is staged on the destination filesystem. Hard links retain the
previous versions during the operation. The writer checks for external edits
again before publishing, replaces `settings.json` last and rolls back earlier
replacements on an exception. Atomicity is per file. Power loss or killing the
writer mid-transaction can leave mixed versions; check the saved settings and
reapply the affected integrations. Direct edits to `settings.json` refresh the
UI; native generation runs only when saving through Lunar.

## Clipboard History (v0.6.0)

Open the panel button or press `Super+Shift+V` to browse the existing
`cliphist` database. With the Lunar capture helper installed, the popup
shows a responsive grid of text and image previews. Exclusions affect
future captures only. They never remove previously stored entries.

### Installation and upgrades

The `hypr` package now requires Python 3 and `python-pillow` for thumbnails. Relink
`hypr` and `quickshell` with the installer and start a new Hyprland session.
The [startup commands](../hypr/.config/hypr/config/autostart.lua) run
`wl-paste --watch` for text and images with the same
[`lunar-clipboard` helper](../hypr/.local/bin/lunar-clipboard). A config reload
does not replace existing watchers. Do not run another clipboard manager or
an independent `cliphist store` watcher alongside Lunar: those writers bypass
both the exclusions and the retention lock. Without the helper and page files
the editor hides this section. Missing helpers cannot capture new entries.
Standalone `quickshell` installations without the helper or a clipboard
rules file retain the original **unmasked** text list. A failed read in the
managed popup never falls back to the original list.

Older versions placed `--max-items 50` after `store`, which `cliphist` 0.7.0
ignores. The actual history may contain up to the default 750 entries or a
custom limit. Lunar checks the number of IDs before writing. If the count is
above the saved limit, **new captures are skipped** until the count is back
within the limit. Skipped captures cannot be recovered. At or below the limit,
`cliphist --max-items N store` handles deduplication and normal eviction. The
explicit Lunar limit takes precedence over `cliphist`'s configured maximum.

### Lunar Settings → Clipboard history

1. Choose a maximum from 1 to 10,000 (default 50). To keep an oversized
   history, choose at least the displayed count. **Save rules** applies
   independently of the appearance draft. It never deletes entries.
2. To discard excess entries, save the desired limit and choose **Review
   removal**. Check the number of oldest entries to remove. **Cancel** keeps
   everything. **Confirm deletion** is irreversible. Lunar rechecks the
   saved rules and ordered IDs under the same lock as both watchers. If
   they changed, refresh and review again. Deletions use `cliphist delete`
   one ID at a time; an interruption may leave a partially pruned history.
   Refresh to check the remaining count before retrying.
3. **Reset rules → Save rules** restores defaults without clearing history.
   Refresh or leave the page to discard unsaved clipboard edits. The count
   is a snapshot; refresh after external changes.

Text and images are enabled by default. `wl-paste` events marked sensitive,
empty selections and unknown states are always skipped. The optional
sensitive-text detector is on by default and checks for common password,
token and key assignments, authorization headers, private key headers,
some proxy URLs and Discord-style backup codes. It recognizes English and
Russian backup code labels, code lists and standalone codes made of two groups
of four ASCII letters or digits, optionally separated by a space or hyphen.
A standalone match requires a digit or the hyphen. An unlabeled word of eight
letters can pass through, and an eight-digit ID can be excluded. Reopening the popup
rechecks existing previews without deleting stored entries.
Images are not scanned for text. Additional phrases are literal, case
insensitive substrings of the complete UTF-8 text, one per line (up to 32
phrases of 128 printable characters). There are no regular expressions or
shell expansions. Invalid UTF-8 text, text over 8 MiB and images over 64 MiB
are skipped. Filtering happens before invoking `cliphist` or writing metadata.

**Mask sensitive previews** is independent of capture exclusions and starts
on. **Use static dots for reduced motion** and **Show images in a separate
tab** start off. Save rules and reopen the popup to apply display changes.
These options never change the stored entries.

The private `$XDG_CONFIG_HOME/lunar/clipboard.json` (default
`~/.config/lunar/clipboard.json`, mode 0600) stores `version: 1`, `limit`,
`excludeText`, `excludeImages`, `excludeSensitive`, `patterns`, `maskSensitive`,
`separateImages` and `reducedMotion`. Older files use defaults for the three
display options until the next save. The rules are plain text; use identifying phrases
instead of actual secrets. They stay out of appearance profiles, the preview
socket and `settings.json`. Missing settings use defaults. Invalid or linked
settings, failed history reads and missing `cliphist` block captures. Repair
the file or move it aside to restore defaults, check dependencies and refresh.

### Clipboard previews and navigation (v0.6.0)

Search visible text previews, sort by newest or oldest and narrow results by
type, local date or sensitivity. In separate mode, **Text** and **Images**
tabs replace the type filter. Today's groups show local hours. The popup
regroups at midnight and on reopen. Undated entries appear last under
**Unknown date** in database order or its reverse.

Use Up and Down in search to move through the results. Click or press Enter
to copy the original entry via `wl-copy`. Escape closes the popup. A field
of drifting, blinking dots covers sensitive entries. The first activation
reveals just that preview; activate the same visible tile again to copy.
Moving away, scrolling it out of view, filtering, sorting, switching tabs or
closing hides it again. Masked values are omitted from the list response,
search matches and accessibility labels. Older truncated text without a
recorded sensitivity flag is masked conservatively. **Masking only protects
the preview**. The original remains readable in `cliphist`. Detection can
miss secrets. If history or rules change while browsing, refresh the popup
before copying. The helper rechecks the snapshot before decoding an ID.

Visible images load one thumbnail at a time in memory, up to 360 × 360 px.
Pillow decodes the first frame of PNG, JPEG, GIF, BMP or WebP images. Missing
Pillow, unsupported or damaged files and images over 32 million pixels can
leave a placeholder. Copying still uses the original bytes. Lunar never
saves thumbnail files or clipboard contents to its settings or logs.

`$XDG_CACHE_HOME/lunar/clipboard-index.json` (default
`~/.cache/lunar/clipboard-index.json`, mode 0600) stores database identity
and capture time in Unix milliseconds, type and sensitivity by `cliphist`
ID. The helper reconciles IDs on capture, history reads and confirmed
trimming. External deletion and clearing are reflected on the next read.
Deleting this cache loses the dates; there is no timestamp inference from
IDs. Resetting rules keeps the dates. Use a private database and synthetic
content for testing. Never test retention changes on live history.

## Planned features

The [roadmap](TODO.md) tracks remaining work. Keep navigation and drafts in
QML. Render only owned files and give each integration an opt-out.

### Shortcuts and system settings (v0.7–v0.8)

Check shortcut conflicts before Apply. Keep startup programs and their
arguments separate and never pass user input to a shell interpreter. Preserve
personal Lua rules. Show device and power options only when supported, and
handle devices disappearing while the editor is open.

### Quality and release (v0.9–v1.0)

Measure the long-running shell separately from the on-demand editor. Check
that diagnostics identify the failing integration without exposing personal
data. Before release, test migration and recovery with older settings and
profiles, including an interrupted upgrade. Verify that users can restore the
last working configuration.

## Automated checks

Run `pytest -q` as a regular user with GNU Stow, Quickshell and Hyprland
installed. `tests/test_settings.py` copies the QML tree to a disposable home,
inserts a test-only IPC probe, and runs the editor offscreen with a minimal
preview receiver. No bar or desktop services are started. The tests cover
both languages, narrow and wide layouts, staged changes, disconnects, invalid
input, concurrent edits, retries, integration switches, profile selection,
updates, removal and two simulated displays. Profile transfers run between
disposable homes with different resource catalogs and display assignments.
The installer tests use a private checkout with an optional default profile.
See [installer and website checks](installation.md#checks) for wizard, Fish
and bootstrap coverage. The offscreen panel capture test checks cancellation,
rule generation, persistence and reset. It does not record a screen.
The editor tests check the default profile selection and compare the offline writer's
light and dark palettes in `defaults/install.py` with `Theme.qml`. Keep those
values in sync when changing a built-in palette.
Synthetic PNGs exercise palette generation, contrast, preview, cancellation,
manual edits, saving and transparent input in the offscreen editor.
`tests/test_clipboard.py` runs real `cliphist` with disposable configuration
and cache directories, synthetic text and a PNG. It checks Discord backup
code filtering and masking of existing previews, other exclusions, exact
image recovery, deduplication, concurrent captures, legacy retention, stale
confirmation and invalid rules. The offscreen editor test checks rule edits,
reset and deletion confirmation in isolation from appearance drafts.
`tests/qml/clipboard.qml` exercises the popup content offscreen with
Qt key and pointer events and a stub `wl-copy`. Tests cover masked search,
reveal and copy, dates across midnight, scrolling, sorting, filtering, tabs
and copying original bytes. They skip without `cliphist`; thumbnail tests
also need Pillow. No live clipboard or watchers are used.
`tests/test_appearance.py` checks profile validation, file replacement and
rollback on failure.
`tests/test_personalization.py` checks resource discovery, native output,
input validation, offline images, personal files and reset. `tests/test_displays.py`
checks discovery, validation, hotplug, rollback and persistence. The drag tests
use Qt 6 `qmltestrunner` offscreen. Two panel rows with different widths and
player visibility check ordering, cancellation, saving and editor exit. The
editor tests use a mock `hyprctl` to exercise automatic reload, cursor changes
and reset, IPC failure, display confirmation and crash recovery. Tests requiring Quickshell,
Hyprland or Qt Quick Test skip when the corresponding executable is missing.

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
