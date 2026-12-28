# Lunar installation and documentation site

## Local checkout

Use an up-to-date Arch Linux system with Git and sudo. For a new installation,
clone `unstable` explicitly. The current `main` installer is CLI-only.
Use an unused destination and stop if cloning fails.

```sh
git clone --branch unstable https://github.com/Sapo534/lunar.git ~/Lunar
cd ~/Lunar
./install.sh --tui
```

In an existing checkout, save open drafts first and check `git status -sb`.
Run the installer as your desktop user, without sudo. The terminal UI uses
the Python 3.10+ standard library including curses. If it is unavailable
on Arch, install `python` or use
the [command line](../README.md#installation).

Use an interactive terminal at least 48 columns wide and 17 lines high.
The installer follows your locale; `L` switches between English and Russian.
On the component screen, `M` switches between installing and unlinking
without changing the selection. `Q` exits before applying. Choose a preset with
the arrow keys and Enter, then change individual components with Space.
Full desktop excludes `vpn`. Minimal includes `hypr`, `quickshell`, `kitty`,
`fish`, `wofi` and `dunst`. Shell only selects `quickshell`. Custom keeps your
current selection. Each run starts with Full desktop selected. The VPN
package installs [user tools only](lunar-vpn.md#install-or-upgrade).

Press Enter on the component list to open a dry run. Press Esc to return.
Review the selected packages, dependency check and conflicting paths before
continuing with Enter. Confirmation defaults to No. Use Tab to select Yes
and press Enter to apply. If the dry-run output changes, review the new plan.
The installer returns control to the terminal for pacman and sudo prompts.
The log and backup location stay in the terminal after it exits. A dry run
is a preview; it does not lock files against changes during installation.

Leave the repository in place: GNU Stow links point into it.
The installer can relink an updated checkout. Review your working tree and
update the source separately. Unlinking leaves installed dependencies, backups,
system services, generated files and personal data in place.

### CLI and dependencies

`./install.sh` opens the wizard only when both stdin and stdout are terminals.
With either redirected, no arguments means **install all packages**, including
`vpn`. Use `--tui` alone to require the wizard. `--cli`, `--dry-run` or any
package list selects the CLI. `./uninstall.sh` always uses the CLI and defaults
to unlinking every package. Omitted components are left alone when installing.

The [installer](../install.sh) maps [Stow packages](../.packages) to Arch
dependencies, checks providers with `pacman -T` and installs missing packages
with `sudo pacman -S --needed`. `--yes` skips pacman's confirmation.
`--no-deps` skips dependency checks and package installation; provide GNU Stow
and runtime dependencies yourself. An installation dry run lists conflicts
but only simulates Stow when it is available and there are no conflicts.

- `hypr` installs Lua-based Hyprland, autostart, shortcuts and the clipboard
  helper (`wl-clipboard`, `cliphist`, Python and `python-pillow`). Installing
  `hypr` alone pulls in Quickshell but does not link the Lunar shell.
- `quickshell` adds the panel, editor and launcher. Dependencies include Qt 6
  integration, NetworkManager, BlueZ, UPower and PipeWire audio with WirePlumber.
  Check existing services and package conflicts; the installer does not enable
  system services. Portal-based screen sharing needs a working desktop portal
  and PipeWire session. The installer does not explicitly request a portal backend.
- `kitty` uses Fish. The `wofi` configuration specifies `foot` for terminal
  apps. Install Foot separately if needed. `hypremoji` is optional (AUR).

Keep `~/.local/bin` on the session `PATH`. Start a new Hyprland session after
a desktop install. For a standalone shell see [Keeping an existing Hyprland
setup](../README.md#keeping-an-existing-hyprland-setup).

## Fish

The `kitty` package installs the Fish executable. The separate `fish` Stow
package links `~/.config/fish/config.fish` and `functions/fish_prompt.fish`
inside the same configuration directory. Interactive shells start without
a greeting. The prompt shows the abbreviated working directory on one line
and, if the previous command failed, its exit status before `> ` on the next
line. It uses only Fish built-ins. The login shell stays unchanged.

To add the defaults to an existing installation, run `./install.sh --dry-run fish`
and review any conflicts before `./install.sh fish`. Existing files at those
paths move to the printed backup directory. In a regular Fish config directory,
other files, including personal `conf.d` snippets, stay in place. If the
directory itself is a foreign symlink, the installer backs up the link.
Start a new terminal to use the prompt.
To revert, run `./uninstall.sh fish`, restore the previous files from the
backup and start a new shell.

## Bootstrap

The [published script](https://sapo534.github.io/lunar/install.sh) currently
clones **unstable** and runs `./install.sh --tui`. For a new installation:

```sh
curl -fsSL https://sapo534.github.io/lunar/install.sh | bash
```

This executes downloaded code. Review both the published script and the
[remote installer](https://github.com/Sapo534/lunar/blob/unstable/install.sh)
before running them. The [local bootstrap](../site/install.sh) targets `main`
and cannot launch the wizard there yet. For a specific revision, clone it
manually and review it locally instead.
Use a terminal on Arch with Git, curl and sudo. The script reopens `/dev/tty`
for prompts, offers to install missing Python with explicit consent and
clones the repository into `~/Lunar`. It stops if the path already exists,
including an incomplete clone or a broken link. Inspect that path manually.
After cancelling the wizard, the checkout and any installed Python remain.
To reopen the wizard use `cd ~/Lunar` followed by `./install.sh --tui`.

## Updating

Use the original checkout. Save drafts before changing files: Quickshell may
reload immediately. Review `git status -sb`, preserve local changes and verify
the upstream. Run `git pull --ff-only` only when ready. Stop if it fails.
Reselect the installed packages in the wizard or pass them explicitly to the
[CLI](../README.md#updating-and-removing-lunar). A new default selection can
add `fish` to an older installation. Uncheck it to keep personal Fish files.

On a full desktop, relink `hypr` and `quickshell` together, then start a new
session for the clipboard watchers, tray menus and [capture rules](lunar-settings.md#screen-sharing).
Check [retention](lunar-settings.md#installation-and-upgrades) when upgrading
from before 0.6.0. Refresh [Wofi and GTK styles](lunar-settings.md#wofi)
if sync is enabled. Existing Lunar settings skip default profile initialization.

## Recovery

If dependency installation fails, resolve the reported pacman error before
retrying. A failed operation may have installed dependencies or linked some
packages. Inspect the terminal log and run `./install.sh --dry-run` with the
same package list to review the current state. If a link operation fails,
the installer tries to put backed-up conflicts back into vacant paths.
Keep the backup until you have verified the installation.

Before unlinking, turn off unwanted generated integrations and apply. If the
VPN kill switch is active, [disable it locally](lunar-vpn.md#kill-switch)
before removing the user tools. To restore a previous file, preview and
unlink the affected package with
`./uninstall.sh --dry-run PACKAGE` and `./uninstall.sh PACKAGE`. Review
the timestamped directory under `~/.dotfiles-backup/`, preserve newer edits
and move the desired files back to their original relative paths manually.
For failures applying the optional appearance profile after linking, see
[default profile recovery](lunar-settings.md#default-profile-for-new-installations).

## Website

Open `site/index.html` locally. No frontend dependencies or build step are
required. The site uses the existing screenshots in `assets/`.
The HTML contains all guides. Vanilla JavaScript adds navigation, local
search (`Ctrl+K`), translation, theme switching, image zoom and command copying.
The browser stores only `lunar.lang` (`en` or `ru`) and `lunar.light`
(`true` or `false`). Clear the site's local storage to restore English and dark
mode. If clipboard access is unavailable, the copy button selects the command
for manual copying. No desktop settings are read or written.

As checked on 2026-12-28, the [live HTML](https://sapo534.github.io/lunar/)
and bootstrap match the [gh-pages files](https://github.com/Sapo534/lunar/tree/gh-pages).
The public script follows the remote `unstable` branch at install time. Local
commits, including the Wofi and privacy changes, are absent from that checkout
until published. The website itself is a separate snapshot.

The [Pages workflow](../.github/workflows/pages.yml) is manual and permits
deployment only from `main`. It stages the local script unchanged with the
web files and three screenshots, rewriting image paths for `/lunar/`. It
cannot publish from `unstable`. Before switching the public installer to
`main`, verify that the wizard, presets and site exist there, then review
the branch labels, clone example and GitHub links together.

## Checks

From the repository root, as a regular user with Python, pytest, GNU Stow,
Fish and Node.js:

```sh
bash -n install.sh
bash -n uninstall.sh
bash -n site/install.sh
node --check site/main.js
pytest -q tests/test_installer.py tests/test_installer_tui.py tests/test_fish.py tests/test_bootstrap.py tests/test_site.py
git diff --check
```

The bootstrap tests simulate cloning `main` and use a test installer. They
cannot establish that the public branch contains the wizard. Check the live
script separately and verify both languages, navigation and examples.
Clean Arch TTY and first-login checks remain on the [roadmap](TODO.md#v061--installation-and-documentation).
