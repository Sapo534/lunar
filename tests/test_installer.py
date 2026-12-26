"""Exercise real Stow operations in a disposable home, without package installs."""

import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "desktop user"
    directory.mkdir()
    monkeypatch.setenv("HOME", str(directory))
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(directory / ".local/share"))
    monkeypatch.setenv("XDG_DATA_DIRS", str(directory / "data"))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    # Keep even a regression in --no-deps from reaching real sudo.
    executable(tmp_path / "sudo", 'echo "$@" >> "$HOME/sudo.log"\nexit 1')
    return directory


def executable(path: Path, body: str) -> None:
    path.write_text(f"#!/bin/sh\n{body}\n")
    path.chmod(0o755)


def run(*args: str, remove: bool = False, fail: bool = False) -> str:
    script = ROOT / ("uninstall.sh" if remove else "install.sh")
    result = subprocess.run([script, *args], capture_output=True, text=True)
    assert (result.returncode != 0) == fail, result.stdout + result.stderr
    return result.stdout


def test_clean_install_upgrade_and_uninstall(home: Path) -> None:
    run("--no-deps")
    assert not (home / ".config").is_symlink()
    assert not (home / ".local").is_symlink()
    assert (home / ".config/hypr/wallpaper.jpg").samefile(ROOT / "hypr/.config/hypr/wallpaper.jpg")
    launcher = home / ".local/bin/lunar-settings"
    assert launcher.is_symlink() and os.access(launcher, os.X_OK)
    clipboard = home / ".local/bin/lunar-clipboard"
    assert clipboard.is_symlink() and os.access(clipboard, os.X_OK)
    assert (home / ".config/quickshell/lunar/settings/ClipboardPage.qml").is_symlink()
    settings = home / ".config/lunar/settings.json"
    settings.parent.mkdir(exist_ok=True)
    settings.write_text('{"theme":"user"}')
    run("--no-deps")
    assert not (home / ".dotfiles-backup").exists()
    run("--dry-run", remove=True)
    assert launcher.exists()
    run(remove=True)
    assert not launcher.is_symlink()
    assert not clipboard.is_symlink()
    assert settings.read_text() == '{"theme":"user"}'


@pytest.fixture
def default_profile(home: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    # Never create a default in the actual checkout.
    checkout = home.parent / "test checkout"
    checkout.mkdir()
    for name in (".packages", "install.sh", "uninstall.sh"):
        shutil.copy(ROOT / name, checkout)
    for package in ("quickshell", "kitty"):
        shutil.copytree(ROOT / package, checkout / package, symlinks=True)
    path = checkout / "defaults/appearance.json"
    path.parent.mkdir()
    shutil.copy(ROOT / "defaults/install.py", path.parent)
    path.write_text(json.dumps({
        "format": "lunar-appearance", "version": 1, "name": "Вечер",
        "settings": {
            "theme": "light", "panel": {"edge": "bottom"}, "animations": {}, "hyprland": {},
            "toolkits": {}, "notifications": {},
        },
    }))
    monkeypatch.setitem(globals(), "ROOT", checkout)
    return path


def test_install_default_once(home: Path, default_profile: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = home / "custom config"
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    settings = config / "lunar/settings.json"
    assert str(default_profile) in run("--dry-run", "--no-deps", "quickshell")
    assert not list(home.iterdir())
    run("--no-deps", "kitty")
    assert not config.exists()
    run("--no-deps", "quickshell")
    assert not settings.is_symlink() and settings.stat().st_mode & 0o777 == 0o600
    data = json.loads(settings.read_text())
    library = data.pop("appearanceProfiles")
    assert data == json.loads(default_profile.read_text())["settings"]
    assert library == {"version": 1, "selected": "user:Вечер", "items": [{"name": "Вечер", "settings": data}]}
    data["language"] = "ru_RU"
    data["appearanceProfiles"] = library
    saved = json.dumps(data)
    settings.write_text(saved)
    default_profile.write_text("invalid")
    assert "skipping default" in run("--no-deps", "quickshell")
    run("quickshell", remove=True)
    assert settings.read_text() == saved


@pytest.mark.parametrize("existing", ["theme.json", "hardware.lua", "settings.json", "link", "shell"])
def test_skip_default_on_upgrade(home: Path, default_profile: Path, existing: str) -> None:
    directory = home / ".config/lunar"
    directory.parent.mkdir()
    if existing == "link":
        directory.symlink_to(home.parent / "missing")
    elif existing == "shell":
        subprocess.run(["stow", "--no-folding", "-d", ROOT, "-t", home, "quickshell"], check=True)
    else:
        directory.mkdir()
        (directory / existing).write_text("personal")
    assert "skipping default" in run("--no-deps", "quickshell")
    if existing == "link":
        assert directory.is_symlink() and not directory.exists()
    elif existing == "shell":
        assert not directory.exists()
    else:
        assert list(directory.iterdir()) == [directory / existing]
        assert (directory / existing).read_text() == "personal"


@pytest.mark.parametrize("invalid", ["unknown-field", "symlink"])
def test_invalid_default_rejected_before_stow(home: Path, default_profile: Path, invalid: str) -> None:
    if invalid == "symlink":
        default_profile.symlink_to(default_profile.rename(default_profile.with_suffix(".original")))
    else:
        data = json.loads(default_profile.read_text())
        data["settings"]["language"] = "en_US"
        default_profile.write_text(json.dumps(data))
    run("--dry-run", "--no-deps", "quickshell", fail=True)
    run("--no-deps", "quickshell", fail=True)
    assert not list(home.iterdir())


def test_default_native_files_and_missing_resources(
    home: Path, default_profile: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = json.loads(default_profile.read_text())
    profile["settings"]["animations"] = {"fade": {"duration": 250, "x1": 10, "x2": 30, "y1": 90, "y2": 100}}
    profile["settings"]["toolkits"] = {
        "icons": "Test", "font": "Missing", "fontSize": 20, "cursorEnabled": True, "cursor": "Missing",
    }
    default_profile.write_text(json.dumps(profile))
    icons = home / ".local/share/icons/Test"
    icons.mkdir(parents=True)
    (icons / "index.theme").write_text("[Icon Theme]\nDirectories=apps\n")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "test")
    executable(home.parent / "hyprctl", "touch \"$HOME/live\"")
    executable(home.parent / "Hyprland", 'test "$1" = --verify-config')
    executable(home.parent / "fc-list", "echo Available")
    assert "resources skipped" in run("--no-deps", "quickshell")
    lunar = home / ".config/lunar"
    saved = json.loads((lunar / "settings.json").read_text())
    assert saved["toolkits"] == saved["appearanceProfiles"]["items"][0]["settings"]["toolkits"] == {"icons": "Test"}
    assert "lunar_fade" in (lunar / "animations.lua").read_text()
    assert not (home / "live").exists()


def test_default_after_stow_failure(home: Path, default_profile: Path) -> None:
    executable(home.parent / "stow", "exit 2")
    run("--no-deps", "quickshell", fail=True)
    assert not (home / ".config/lunar").exists()


def test_default_protects_existing_dunst_file(home: Path, default_profile: Path) -> None:
    profile = json.loads(default_profile.read_text())
    profile["settings"]["notifications"] = {"origin": "top-right", "width": 300, "radius": 4, "frame": 1}
    default_profile.write_text(json.dumps(profile))
    target = home / ".config/dunst/dunstrc.d/90-lunar.conf"
    target.parent.mkdir(parents=True)
    target.write_text("# Generated by Lunar Settings\n# local changes\n")
    run("--no-deps", "quickshell", fail=True)
    assert target.read_text().endswith("# local changes\n")
    assert not (home / ".config/quickshell").exists()


def test_default_rejects_checkout_destination(
    home: Path, default_profile: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XDG_CONFIG_HOME", str(ROOT / "config"))
    run("--no-deps", "quickshell", fail=True)
    assert not (ROOT / "config").exists()
    assert not list(home.iterdir())


def test_update_from_folded_stow_tree(home: Path) -> None:
    subprocess.run(["stow", "-d", ROOT, "-t", home, "quickshell"], check=True)
    assert (home / ".config").is_symlink()
    run("--no-deps")
    assert not (home / ".config").is_symlink()
    assert (home / ".config/quickshell/lunar/settings.qml").is_file()
    assert (home / ".config/hypr/hyprland.lua").is_file()
    assert not (home / ".dotfiles-backup").exists()


def test_unfold_client_directories_for_generated_palettes(home: Path) -> None:
    config = home / ".config"
    config.mkdir()
    subprocess.run(["stow", "-d", ROOT, "-t", home, "kitty", "dunst"], check=True)
    assert (config / "kitty").is_symlink() and (config / "dunst").is_symlink()
    run("--no-deps", "kitty", "dunst")
    for package, filename in (("kitty", "kitty.conf"), ("dunst", "dunstrc")):
        assert not (config / package).is_symlink()
        assert (config / package / filename).samefile(ROOT / package / ".config" / package / filename)


def test_install_only_missing_dependencies_and_convert_absolute_link(home: Path) -> None:
    config = home / ".config/kitty/kitty.conf"
    config.parent.mkdir(parents=True)
    config.symlink_to(ROOT / "kitty/.config/kitty/kitty.conf")
    executable(home.parent / "pacman", 'echo "$@" > "$HOME/deps"\necho fish\nexit 127')
    executable(home.parent / "sudo", 'echo "$@" > "$HOME/sudo.log"')
    run("kitty")
    assert (home / "deps").read_text().split() == ["-T", "fish", "kitty", "stow", "ttf-jetbrains-mono-nerd"]
    assert (home / "sudo.log").read_text().strip() == "pacman -S --needed fish"
    assert config.is_symlink() and not config.readlink().is_absolute()
    assert config.samefile(ROOT / "kitty/.config/kitty/kitty.conf")


def test_plan_and_backup_only_conflicts(home: Path) -> None:
    config = home / ".config/kitty/kitty.conf"
    config.parent.mkdir(parents=True)
    config.write_text("personal")
    other = home.parent / "elsewhere"
    other.mkdir()
    (other / "config").write_text("external")
    (home / ".config/wofi").symlink_to(other)
    executable(home.parent / "pacman", 'test "$1" = -T || exit 2\necho fish\nexit 127')
    plan = run("--dry-run", "kitty", "wofi")
    assert "fish" in plan and str(config) in plan
    assert not (home / "sudo.log").exists()
    assert not (home / ".dotfiles-backup").exists()
    run("--yes", "kitty", fail=True)
    assert (home / "sudo.log").read_text().strip() == "pacman -S --needed --noconfirm fish"
    assert config.read_text() == "personal"
    run("--no-deps", "kitty", "wofi")
    backup, = (home / ".dotfiles-backup").iterdir()
    assert (backup / ".config/kitty/kitty.conf").read_text() == "personal"
    assert (backup / ".config/wofi").is_symlink()
    assert (other / "config").read_text() == "external"
    assert not (home / ".config/hypr").exists()


def test_restore_conflict_after_stow_failure(home: Path) -> None:
    config = home / ".config/kitty/kitty.conf"
    config.parent.mkdir(parents=True)
    config.write_text("personal")
    executable(home.parent / "stow", "exit 2")
    run("--no-deps", "kitty", fail=True)
    assert config.read_text() == "personal"


@pytest.mark.parametrize("name", ["../hypr", "vpn-system", "--unknown"])
def test_reject_invalid_selection_before_installing(home: Path, name: str) -> None:
    run("kitty", name, fail=True)
    assert not list(home.iterdir())
