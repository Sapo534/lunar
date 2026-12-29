# Lunar

Arch Linux dotfiles for **Hyprland**, with a desktop shell and a settings
editor built in **Quickshell**. Rearrange the panel, try a palette, or
switch between English and Russian. Preview changes on every screen and
press `Esc` to discard the appearance preview.

This guide covers **main (0.6.1)**. As of 2026-12-28, GitHub's `main` and
latest release still show 0.6.0. Check the version in Lunar Settings before
following the Wofi upgrade steps.

[Latest release](https://github.com/Sapo534/lunar/releases/latest) ·
[Installation](#installation) ·
[Settings guide](docs/lunar-settings.md) ·
[Roadmap](docs/TODO.md) ·
[MIT license](LICENSE)

![Lunar Settings previewing a bottom panel alongside Kitty on Hyprland](assets/Lunar_Settings.png)

*Lunar v0.5.0 with the Custom palette, workspace dots and a compact Fastfetch
layout. [View the original screenshot and release notes](https://github.com/Sapo534/lunar/releases/tag/v0.5.0).*

## Lunar Settings

Open **Control Center → Settings → Open Lunar Settings** or run `lunar-settings`.
The editor runs separately from the panel. **Apply** (`Ctrl+S`) saves the
appearance draft. **Cancel** (`Esc`) or closing the window discards pending
appearance edits. Displays, clipboard rules and VPN actions have separate controls.

| Page | What you can change |
| --- | --- |
| [Panel](docs/lunar-settings.md#shell-controls) | Move the bar to the top or bottom, drag nine widgets into order, and choose workspace indicators and title text. |
| [Appearance and Palette](docs/lunar-settings.md#appearance-and-palette) | Pick Light, Dark or Custom. Edit colors with hex values or RGB sliders. |
| [Appearance profiles](docs/lunar-settings.md#appearance-profiles-v060) | Save a named draft, try Nightfall or Daybreak, or [export and preview a portable JSON profile](docs/lunar-settings.md#profile-import-and-export). |
| [Windows and Animations](docs/lunar-settings.md#animations) | Adjust gaps, borders, blur, opacity and Bézier curves. Choose Dwindle or Master and set pointer focus. |
| [Applications and Desktop styles](docs/lunar-settings.md#desktop-integrations) | Sync colors with Kitty, Wofi, Dunst, GTK and Qt. Set fonts, icons, cursors and notification geometry. |
| [Wallpapers](docs/lunar-settings.md#wallpapers) | Choose an image and fit per display, or [generate an editable palette](docs/lunar-settings.md#generate-a-palette-from-a-wallpaper) from the preview. |
| [Displays](docs/lunar-settings.md#displays) | Drag monitors into place and select a mode, refresh rate, rotation, scale, HDR or VRR where supported. |
| [Clipboard history](docs/lunar-settings.md#clipboard-history-v060) | Set retention and exclusions, mask sensitive previews and choose a separate Images tab. Browse dated cards with `Super+Shift+V`. Requires the `hypr` capture helper. |
| [VPN](docs/lunar-vpn.md) | Manage subscriptions, exceptions, favorites and security with the optional `vpn` package. VPN actions apply immediately. |

**Moving an appearance to another machine?** Choose **Appearance → Export profile**.
The JSON includes unsaved visual edits. On the other machine, choose
**Import profile**, check the palette and missing resources, then
**Preview profile → Apply**. Wallpapers and display assignments stay local.

**Display changes have a separate confirmation step.** Choose **Test layout**
and select **Keep** within 15 seconds. A watchdog attempts to restore the
previous layout on timeout or editor exit. HDR and VRR were verified together
on one display. Rollback, hotplug and resume were verified with a 60 Hz
laptop panel and a 120 Hz HDMI monitor. HDR over HDMI and VRR-only changes still need
[hardware verification](docs/TODO.md#hardware-verification).

Desktop integrations start disabled unless a maintainer ships overrides in
the default profile. Lunar automatically reloads Hyprland
when window rules or animations change, leaving monitor modes alone.
Cursor changes apply immediately in Hyprland. Some applications need a restart.
Reload Dunst (`dunstctl reload`), reopen Kitty or launch Wofi with the Lunar
shortcuts as appropriate. Start a new session for toolkit changes.
See [activation and reset](docs/lunar-settings.md#desktop-integrations).

**Wofi in 0.6.1:** The launcher highlights the selected row and keeps rounded
corners transparent. If Wofi or GTK palette sync is enabled, [regenerate the
stylesheets](docs/lunar-settings.md#wofi-v061) after upgrading.

## Installation

Use an up-to-date Arch Linux system with Git and sudo. Run the installer
as your desktop user. The desktop uses Lua-based Hyprland configuration;
the settings editor uses Qt 6, Quickshell and Python 3.

**Review the dry run first.** On `main`, `./install.sh` runs the CLI directly.
Without package names it links every package in [`.packages`](.packages),
including Hyprland keybindings, startup programs and the VPN user tools.
The [Hyprland startup configuration](hypr/.config/hypr/config/autostart.lua)
starts two clipboard watchers. **Upgrading from before 0.6.0?**
Relink `hypr` and `quickshell` and start a new Hyprland session. Old watchers
ignore the new rules. If the existing history exceeds the default 50 entries,
new captures pause. Raise the limit or confirm removal of the excess in
[Clipboard history](docs/lunar-settings.md#clipboard-history-v060).
Image previews use `python-pillow`. Masking protects only the popup preview.
Activate a masked entry once to reveal it and again to copy it.

For a new installation, use a free checkout path. Stop if cloning fails.

```sh
git clone --branch main https://github.com/Sapo534/lunar.git ~/Lunar
cd ~/Lunar
./install.sh --dry-run
```

Check the proposed backups and dependencies, then run `./install.sh` for
all packages or [select just the shell](#keeping-an-existing-hyprland-setup).
`--yes` skips pacman's confirmation. `--no-deps` skips the dependency check
and installation; GNU Stow and runtime dependencies must already be installed.
Selecting only `hypr` installs Quickshell but does not link the Lunar shell.

The installer checks providers with `pacman -T`, installs missing dependencies
with `sudo pacman -S --needed`, then links the selected packages with GNU
Stow. Keep the checkout in place. Start a new Hyprland session after a full
install and ensure `~/.local/bin` is on your `PATH`. The installer leaves
system service activation to you. The `quickshell` package pulls in NetworkManager,
BlueZ, UPower and PipeWire audio with WirePlumber for the corresponding controls.
Check your existing network and audio setup before installing.

**Maintainers:** To [set a default appearance for new installations](docs/lunar-settings.md#default-profile-for-new-installations),
place a reviewed Lunar profile export at `defaults/appearance.json`. This file
is optional. Updates keep existing settings and profiles.

### Keeping an existing Hyprland setup

Select just the shell and editor to keep your current Hyprland configuration.
The editor also works on its own. Some integrations require the corresponding
Lunar package. Without `hypr`, the clipboard rules page is hidden and there
are no Lunar watchers or shortcuts. An existing `cliphist` database can
appear as an **unmasked** text list.

```sh
./install.sh --dry-run quickshell
./install.sh quickshell
lunar-settings
```

To start the bar manually, run `qs -p ~/.config/quickshell/lunar` once.

**Terminal:** `kitty` installs and starts Fish, using your own Fish settings.
Kitty defaults to 95% opacity and zero window padding. Wofi specifies `foot`
for terminal applications; install it separately if needed.

**Optional integrations:** `hypremoji` (Super+Period) is available from the
AUR. The `vpn` package links user tools only. Xray and its privileged service
setup via `sudo ./vpn-system/install-system.sh` are separate.

## Lunar VPN

Use **Control Center → VPN** to connect, search, pin or test
servers. Select the gear or run `lunar-settings vpn` to manage profiles,
bypass rules and security. Open `lunar-settings vpn statistics` for the
live traffic graph and optional 30-day totals, or `lunar-settings vpn diagnostics`
to check the tunnel and inspect the service and TUN interface.

Profile encryption and the host-wide kill switch both start off.
**Enabling the kill switch can
disconnect remote sessions and blocks direct traffic even when Xray stops.**
Use `xray-servers lock off` locally to restore normal routing.

Diagnostics remain available when profiles are locked. Lunar reports
unreadable bypass lists and shows subscription refresh errors in
**Details**. From 0.5.3 or 0.5.4, save any open drafts, update the checkout
and relink `hypr` and `quickshell` as described under [Installation](#installation).
From 0.5.2, also relink `vpn` for the VPN UI and commands. From earlier
versions, update the system helpers and reapply a trusted server. Read the
[VPN setup and recovery guide](docs/lunar-vpn.md) first, including the new
device IDs, DNS policy and limitations.

## Shortcuts

These are the defaults from the [Hyprland package](hypr/.config/hypr/config/keybindings.lua).

| Keys | Action |
| --- | --- |
| Tap left `Super` | Open Control Center |
| `Super` + `Q` / `E` | Open Kitty / Thunar |
| `Super` + `R` or `Super` + `Space` | Open Wofi |
| `Super` + `Shift` + `V` | Show clipboard history |
| `Super` + `I` | Select a screenshot region and open Satty |
| `Super` + `1`…`0` | Switch workspace; hold `Shift` to move the window |
| `Super` + `C` / `M` | Close the focused window / exit Hyprland |
| `Alt` + `Shift` | Switch between the default US and Russian keyboard layouts |

## Updating and removing Lunar

Save any open draft before updating: Quickshell can reload source files
as they change. In the original checkout, run `git status -sb`. Preserve local
edits and verify the upstream before `git pull --ff-only`. Stop if it fails.
Repeat the dry run and install with your original package list, for example:

```sh
./install.sh --dry-run hypr quickshell wofi
./install.sh hypr quickshell wofi
```

For a full install, omit the names in both commands. Review the
[Wofi upgrade steps](docs/lunar-settings.md#wofi-v061) and start a new
Hyprland session after startup changes.

- **Backups:** the installer moves conflicts into a unique directory under
  `~/.dotfiles-backup/` and prints its path. Relative paths are preserved.
- **Personal settings:** Lunar stores preferences in `$XDG_CONFIG_HOME/lunar`
  (normally `~/.config/lunar`). Keep machine-specific rules in `hardware.lua`
  there. Hyprland loads them last.
- **Removal:** if enabled, [disable the VPN kill switch locally](docs/lunar-vpn.md#kill-switch)
  before unlinking `vpn`. Disable unwanted integrations and apply to remove
  their generated files. Run `./uninstall.sh --dry-run`, then `./uninstall.sh`.
  Pass package names to unlink only those packages. Installed dependencies,
  system services, backups and personal data remain. After unlinking, restore
  the desired backup files to their original paths, preserving any newer edits.
- **Failed install:** check the log and retry the same dry run. If Stow fails,
  the installer tries to restore conflicts to vacant paths. Dependencies and
  partial links can remain. A [default profile failure](docs/lunar-settings.md#default-profile-for-new-installations)
  after linking leaves the links in place.

See [saving and recovery](docs/lunar-settings.md#saving-and-recovery) for
conflicting edits, linked directories and interrupted saves.

## More screenshots

![Hyprland desktop with the Lunar bar and bundled wallpaper](assets/Desktop_Overview.png)

![Kitty running Fastfetch alongside the Wofi launcher](assets/Terminal_and_Wofi_and_Fastfetch.png)

[Wallpaper](wallpapers/images.steamusercontent.jpg) ·
[Shell source](quickshell/.config/quickshell/lunar/) ·
[Hyprland modules](hypr/.config/hypr/config/) ·
[Testing](docs/lunar-settings.md#automated-checks)
