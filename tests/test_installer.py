"""Exercise real Stow operations in a disposable home, without package installs."""

import os
from pathlib import Path
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "desktop user"
    directory.mkdir()
    monkeypatch.setenv("HOME", str(directory))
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
    settings = home / ".config/lunar/settings.json"
    settings.parent.mkdir()
    settings.write_text('{"theme":"user"}')
    run("--no-deps")
    assert not (home / ".dotfiles-backup").exists()
    run("--dry-run", remove=True)
    assert launcher.exists()
    run(remove=True)
    assert not launcher.is_symlink()
    assert settings.read_text() == '{"theme":"user"}'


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
