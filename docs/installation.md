# Lunar installation and documentation site

## Local checkout

Save any open drafts. From the repository root, run `./install.sh --tui`
as your desktop user. The terminal UI uses the Python 3.10+ standard library
including curses. If it is unavailable on Arch, install `python` or use
the [command line](../README.md#installation).

Use an interactive terminal at least 48 columns wide and 17 lines high.
The installer follows your locale; `L` switches between English and Russian.
Use `M` to switch between installing and unlinking. Choose a preset with
the arrow keys and Enter, then change individual components with Space.
Full desktop excludes `vpn`. Minimal includes `hypr`, `quickshell`, `kitty`,
`fish`, `wofi` and `dunst`. Shell only selects `quickshell`. Custom keeps your
current selection. The VPN package installs user tools only.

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

The CLI still supports `--no-deps`, `--yes`, `--dry-run` and explicit package
names. `--yes` skips pacman's confirmation. `./uninstall.sh` keeps its CLI.
For automated full installs use `./install.sh --cli` explicitly.

## Fish

The `kitty` package installs the Fish executable. The separate `fish` Stow
package links `~/.config/fish/config.fish` and `functions/fish_prompt.fish`
inside the same configuration directory. Interactive shells start without
a greeting. The prompt shows the abbreviated working directory on one line
and the last nonzero command status, if any, before `> ` on the next line.
It uses only Fish built-ins. The login shell stays unchanged.

To add the defaults to an existing installation, run `./install.sh --dry-run fish`
and review any conflicts before `./install.sh fish`. Existing files at those
paths move to the printed backup directory. Other files, including personal
`conf.d` snippets, stay in place. Start a new terminal to use the prompt.
To revert, run `./uninstall.sh fish`, restore the previous files from the
backup and start a new shell.

## Bootstrap

The [bootstrap script](../site/install.sh) is intended for GitHub Pages.
After deployment, the command for a new installation is:

```sh
curl -fsSL https://sapo534.github.io/lunar/install.sh | bash
```

This executes downloaded code from the current `main` branch. Review both
the bootstrap and the [installer](../install.sh) before running them. For
a specific revision, clone it manually and review it locally instead.
Use a terminal on Arch with Git, curl and sudo. The script reopens `/dev/tty`
for prompts, offers to install missing Python with explicit consent and
clones the repository into `~/Lunar`. It stops if the path already exists,
including an incomplete clone or a broken link. Inspect that path manually.
After cancelling the wizard, the checkout and any installed Python remain.
To reopen the wizard use `cd ~/Lunar` followed by `./install.sh --tui`.

## Recovery

If dependency installation fails, resolve the reported pacman error before
retrying. A failed operation may have installed dependencies or linked some
packages. Inspect the terminal log and run `./install.sh --dry-run` with the
same package list to review the current state. If a link operation fails,
the installer tries to put backed-up conflicts back into vacant paths.
Keep the backup until you have verified the installation.

To restore a previous file, preview and unlink the affected package with
`./uninstall.sh --dry-run PACKAGE` and `./uninstall.sh PACKAGE`. Review
the timestamped directory under `~/.dotfiles-backup/`, preserve newer edits
and move the desired files back to their original relative paths manually.
For failures applying the optional appearance profile after linking, see
[default profile recovery](lunar-settings.md#default-profile-for-new-installations).

## Website

Open `site/index.html` locally or serve the repository on loopback with
`python -m http.server 8000 --bind 127.0.0.1` and visit
`http://127.0.0.1:8000/site/`. No frontend dependencies or build step are
required. The site uses the existing screenshots in `assets/`.
The HTML contains all guides. Vanilla JavaScript adds navigation, local
search (`Ctrl+K`), translation, theme switching, image zoom and command copying.
The browser stores only `lunar.lang` (`en` or `ru`) and `lunar.light`
(`true` or `false`). Clear the site's local storage to restore English and dark
mode. If clipboard access is unavailable, the copy button selects the command
for manual copying. No desktop settings are read or written.

For publication, enable **Settings → Pages → GitHub Actions** on GitHub and
manually run **Publish Lunar documentation** from `main`. The workflow stages
only the web files, the bootstrap and three screenshots. It adjusts the image
paths for `/lunar/`. The public command requires both the published site and
a `main` branch containing the interactive installer. Re-run the workflow
after updating the site. No push triggers deployment.
