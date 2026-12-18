# 🌌 Lunar

My personal Hyprland dotfiles for Arch Linux (not Void, there is no Hyprland xD).

## Installation

On an up-to-date Arch Linux system with Git and sudo, run as your desktop
user. Keep the checkout in place: GNU Stow links to it.

```sh
git clone https://github.com/Sapo534/lunar.git ~/Lunar
cd ~/Lunar
./install.sh --dry-run
./install.sh --yes
```

The installer checks installed packages and providers with `pacman -T`, installs
only missing dependencies with `sudo pacman -S --needed`, then links the packages
in [`.packages`](.packages). Omit `--yes` to confirm the pacman transaction.
Start a new Hyprland session after installation. The installer does not switch
network managers or enable system services.

```sh
./install.sh quickshell         # Install just the Lunar shell and settings
./install.sh --no-deps          # Stow only, with dependencies already installed
./uninstall.sh --dry-run        # Preview removal
./uninstall.sh                  # Unlink all packages, or pass package names
```

After pulling updates, rerun `./install.sh` with the same selections. Conflicts
are moved to a unique directory under `~/.dotfiles-backup/`, preserving their
relative paths. The installer prints the directory if a backup was needed.
Uninstall leaves packages, backups and personal data in place. To restore a
previous configuration, unlink the corresponding package and move its files
back from that backup. Store personal hardware rules in
`~/.config/lunar/hardware.lua`, outside the checkout.

**Optional integrations:** `hypremoji` (Super+Period) is available from the
AUR. The `vpn` package links user tools only. Xray and its privileged service
setup via `sudo ./vpn-system/install-system.sh` are separate.

## 📸 Screenshots

![Hyprland desktop with the Lunar bar and bundled wallpaper](assets/Desktop_Overview.png)

![Kitty running Fastfetch alongside the Wofi launcher](assets/Terminal_and_Wofi_and_Fastfetch.png)

## 🛠️ Details
- OS: Arch Linux
- WM: Hyprland (Wayland)
- Terminal: Kitty
- Shell: Fish
- Launcher: Wofi
- Bar, shell: Quickshell (Lunar)
- System Info: Fastfetch

## Lunar Settings

Open **Control Center → Settings → Open Lunar Settings** or run
`lunar-settings` after deploying the `quickshell` Stow package. Preview
themes, edit the palette and change the interface language. **Windows**
controls Hyprland decoration, gaps and opacity. **Applications** can sync
the palette with Kitty, the Lunar Wofi shortcuts and Dunst. These integrations
start disabled. Use **Apply** to save or **Cancel** to revert.

**Wallpapers** supports per-display images and scaling, and Apply updates a
running Hyprpaper immediately. Put images in `~/Pictures/Wallpapers` or use
**Open image…**. **Desktop styles** selects
fonts, icons, Xcursor and Hyprcursor themes, with optional GTK 3/4 and Qt 6
integration. Start a new Hyprland session to pick up these cursor and toolkit settings.
**Animations** previews and edits Bézier curves for five animation groups.

After applying, reload Hyprland (`hyprctl reload`), open a new Kitty window
or reload Dunst (`dunstctl reload`) as appropriate. The Wofi shortcuts pick
up changes on the next launch. See [integration details](docs/lunar-settings.md#desktop-integrations)
for file ownership, reset and recovery.

**Displays** has its own confirmation step. Drag active monitors into place
and choose a mode, scale, rotation, HDR or VRR where supported. Select
**Test layout**, then **Keep** within 15 seconds. An independent process
restores the previous layout on timeout or editor exit. See the
[display guide](docs/lunar-settings.md#displays) for limitations and reset.

**Panel** moves the bar to the top or bottom of every screen. Drag widgets or
use the arrows to reorder them, choose workspace indicators and select what
to show for the active window. Changes preview live until Apply or Cancel.
**Windows** can also set the tiling layout and pointer focus policy.
**Applications** can style Dunst notifications independently of palette sync.
See [shell controls](docs/lunar-settings.md#shell-controls) for activation and reset.

![Lunar Settings showing a preview of the custom theme](assets/Lunar_Settings.png)

See the [configuration guide](docs/lunar-settings.md) and [roadmap](docs/TODO.md).

## 🎨 Theme & Wallpaper

Wallpaper is included in the wallpapers/ directory.

*Hey people, who wants to play Mindustry?*
