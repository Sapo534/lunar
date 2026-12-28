# Working on Lunar

These are live Arch Linux / Hyprland dotfiles, deployed with GNU Stow. Read
[the Lunar Settings design](docs/lunar-settings.md) and
[the roadmap](docs/TODO.md) before changing Lunar. A planned feature is not
necessarily implemented. Check the actual files and installed APIs first.

## Repository map

- `quickshell/.config/quickshell/lunar/`: the long-running shell, bar, popups,
  Control Center, shared components, services, icons and translations.
- `quickshell/.config/quickshell/lunar/settings.qml` and `lunar/settings/`:
  the independent settings app. Use a separate `qs -p` entry in the same QML
  root so shared imports resolve. Do not start a second bar or background services.
- `quickshell/.local/`: launcher and desktop entry in the same Stow package.
- `hypr/.config/hypr/`: `hyprland.lua` loads the `config/` modules;
  `hyprpaper.conf` controls wallpapers. `hypr/.local/bin/lunar-clipboard`
  handles capture, previews and retention. Use only synthetic data in tests.
- `kitty/`, `wofi/`, `dunst/`: application configurations. `wallpapers/`
  contains source artwork. `vpn/` and `vpn-system/` have separate ownership
  and privileges; they are not part of the appearance editor.
- `.packages` lists the allowed Stow packages. `install.sh` maps them to Arch
  dependencies and handles backups and deployment. `uninstall.sh` shares its
  unlink logic. On `main`, installation is CLI-only and defaults to all
  packages. `adopt.sh` moves existing files into the checkout.
- Check the version label in `settings/SettingsWindow.qml` against the
  [roadmap](docs/TODO.md) and published releases separately.

## Rules

1. Check `git status --short` and inspect relevant diffs. Preserve unrelated
   edits, including individual hunks in shared files. Do not commit, publish,
   install packages or change the running session without a request.
2. A write under a Stow symlink can change the checkout or reload a live shell.
   Never deploy the entire repository as a test. Use isolated XDG directories.
   Do not inspect credentials, VPN state or clipboard history.
3. Keep code, identifiers, documentation and commit subjects in English.
   Use English source strings with `I18n.t` and add Russian translations in
   `lunar/i18n/ru.js`. Keep dynamic user data separate from translation keys.
4. Keep changes small. Reuse the Lunar palette and accessible Qt controls.
   Use relative QML imports, explicit delegate properties and typed Python
   when a backend is needed. Verify Quickshell APIs against installed qmltypes.
5. Do not hardcode a user, connector, display mode, device ID, theme version
   or absolute home directory in portable defaults. Keep user data outside
   the repository. Never pass user-entered strings to a shell interpreter.
6. Update the design and checklist as features ship. Document any new
   dependency, persistence key, migration, failure mode and reset behavior.

## Checks

Run relevant checks from the repository root; report what was actually tested.
For documentation, check local links, heading anchors and command examples
against `./install.sh --help` and `.packages`. Use a disposable home and
isolated XDG directories for Hyprland validation: the config loads personal Lua.

```sh
git diff --check
luac -p hypr/.config/hypr/hyprland.lua hypr/.config/hypr/config/*.lua
Hyprland --verify-config -c "$PWD/hypr/.config/hypr/hyprland.lua"
desktop-file-validate quickshell/.local/share/applications/lunar-settings.desktop
```

For installer changes run `bash -n install.sh`, `bash -n uninstall.sh` and
`pytest -q tests/test_installer.py` as a regular user with GNU Stow installed.
The tests isolate `HOME` and replace sudo. Use `./install.sh --dry-run` for
an actual dependency check without deploying anything.

Use Qt **6** `qmllint` (on Arch, `/usr/lib/qt6/bin/qmllint`) on edited QML.
Test both processes with temporary `HOME`, `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`
and a private mode-0700 `XDG_RUNTIME_DIR`. Avoid launching the full bar against
real services in tests. Exercise preview, cancellation, closing, persistence,
external changes and a missing shell. See the acceptance checks in the design.
