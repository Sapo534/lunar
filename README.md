# Lunar

Arch Linux dotfiles for **Hyprland**, with a desktop shell and a settings
editor built in **Quickshell**. Rearrange the panel, try a palette, or
switch between English and Russian. Preview changes on every screen and
press `Esc` to go back.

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
draft. **Cancel** (`Esc`) or closing the window discards pending edits.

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
and select **Keep** within 15 seconds. A separate process restores the previous
layout on timeout or editor exit. HDR and VRR on physical monitors with
different refresh rates still need testing.

Desktop integrations start disabled unless a maintainer ships overrides in
the default profile. Lunar automatically reloads Hyprland
when window rules or animations change, leaving monitor modes alone.
Cursor changes apply immediately in Hyprland. Some applications need a restart.
Reload Dunst (`dunstctl reload`), reopen Kitty or launch Wofi with the Lunar
shortcuts as appropriate. Start a new session for toolkit changes.
See [activation and reset](docs/lunar-settings.md#desktop-integrations).

## Installation

Use an up-to-date Arch Linux system with Git and sudo. Run the installer
as your desktop user. The desktop uses Lua-based Hyprland configuration;
the settings editor uses Qt 6, Quickshell and Python 3.

Run `./install.sh` in a terminal to open the interactive installer (Python 3
with curses). Choose a preset, toggle individual packages with Space and
press Enter to review the dry run. The desktop presets leave the VPN tools
optional. Choose just `quickshell` to keep your current Hyprland setup.

**Review the dry run first.** A full CLI install (`./install.sh --cli`) links
every package in [`.packages`](.packages), including Hyprland keybindings and startup programs.
The [Hyprland startup configuration](hypr/.config/hypr/config/autostart.lua)
starts two clipboard watchers. **Upgrading to 0.6.0?**
Relink `hypr` and `quickshell` and start a new Hyprland session. Old watchers
ignore the new rules. If the existing history exceeds the default 50 entries,
new captures pause. Raise the limit or confirm removal of the excess in
[Clipboard history](docs/lunar-settings.md#clipboard-history-v060).
Image previews use `python-pillow`. Masking protects only the popup preview.
Activate a masked entry once to reveal it and again to copy it.

```sh
git clone https://github.com/Sapo534/lunar.git ~/Lunar
cd ~/Lunar
./install.sh
```

For scripts use `--cli`, a package list or `--dry-run`. Calls with no arguments
and no interactive terminal retain the full CLI install behavior. Use `--tui`
to require an interactive terminal. See [installer and website details](docs/installation.md).

The installer checks providers with `pacman -T`, installs missing dependencies
with `sudo pacman -S --needed`, then links the selected packages with GNU
Stow. Keep the checkout in place. Start a new Hyprland session after a full
install and ensure `~/.local/bin` is on your `PATH`. The installer leaves
network manager selection and system service activation to you.

**Maintainers:** To [set a default appearance for new installations](docs/lunar-settings.md#default-profile-for-new-installations),
place a reviewed Lunar profile export at `defaults/appearance.json`. This file
is optional. Updates keep existing settings and profiles.

### Keeping an existing Hyprland setup

Select just the shell and editor to keep your current Hyprland configuration.
The editor also works on its own. Some integrations require the corresponding
Lunar package.

```sh
./install.sh --dry-run quickshell
./install.sh quickshell
lunar-settings
```

To start the bar manually, run `qs -p ~/.config/quickshell/lunar` once.
Use `--no-deps` only if you already have the dependencies and Stow.

**Fish:** Kitty starts Fish. The desktop presets include the `fish` Stow
package with a two-line prompt and a quiet startup. To keep your own Fish
configuration, deselect `fish` or install `kitty` alone. See the
[Fish setup](docs/installation.md#fish).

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

Version 0.6.0 keeps tunnel diagnostics available when profiles are locked,
reports unreadable bypass lists and shows subscription refresh errors in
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
as they change. After pulling updates, rerun `./install.sh --dry-run` and
`./install.sh` with the same package selection to link new files.

- **Backups:** the installer moves conflicts into a unique directory under
  `~/.dotfiles-backup/` and prints its path. Relative paths are preserved.
- **Personal settings:** Lunar stores preferences in `$XDG_CONFIG_HOME/lunar`
  (normally `~/.config/lunar`). Keep machine-specific rules in `hardware.lua`
  there. Hyprland loads them last.
- **Removal:** disable any integrations whose generated files you want removed
  and apply first. Run `./uninstall.sh --dry-run`, then `./uninstall.sh`.
  Pass package names to unlink only those packages. Installed dependencies,
  backups and personal data remain. Restore previous files from the backup
  after unlinking.

See [saving and recovery](docs/lunar-settings.md#saving-and-recovery) for
conflicting edits, linked directories and interrupted saves.

## More screenshots

![Hyprland desktop with the Lunar bar and bundled wallpaper](assets/Desktop_Overview.png)

![Kitty running Fastfetch alongside the Wofi launcher](assets/Terminal_and_Wofi_and_Fastfetch.png)

[Wallpaper](wallpapers/images.steamusercontent.jpg) ·
[Shell source](quickshell/.config/quickshell/lunar/) ·
[Hyprland modules](hypr/.config/hypr/config/) ·
[Testing](docs/lunar-settings.md#automated-checks)
