"""Exercise the portable Fish defaults in an isolated home."""

import os
from pathlib import Path
import shutil
import subprocess

import pytest


ROOT = Path(__file__).resolve().parents[1]
FISH_DIR = ROOT / "fish/.config/fish"
FISH_BIN = shutil.which("fish")
STOW_BIN = shutil.which("stow")


def isolated_home(tmp_path: Path) -> tuple[Path, dict[str, str]]:
    home = tmp_path / "home"
    for relative in (".config", ".local/share", ".cache"):
        (home / relative).mkdir(parents=True)
    runtime = tmp_path / "runtime"
    runtime.mkdir(mode=0o700)
    config_dirs = tmp_path / "config-dirs"
    config_dirs.mkdir()
    env = {
        "HOME": str(home),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_CONFIG_DIRS": str(config_dirs),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_RUNTIME_DIR": str(runtime),
        "TERM": "xterm-256color",
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
    }
    return home, env


def run_fish(env: dict[str, str], cwd: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [FISH_BIN, *arguments], cwd=cwd, env=env, stdin=subprocess.DEVNULL,
        capture_output=True, text=True, timeout=10,
    )


@pytest.mark.skipif(not FISH_BIN, reason="fish is not installed")
@pytest.mark.parametrize("relative", ["config.fish", "functions/fish_prompt.fish"])
def test_fish_files_have_valid_syntax(relative: str) -> None:
    result = subprocess.run(
        [FISH_BIN, "--no-config", "--no-execute", str(FISH_DIR / relative)],
        capture_output=True, text=True, timeout=10,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(not FISH_BIN, reason="fish is not installed")
def test_noninteractive_shell_is_not_changed(tmp_path: Path) -> None:
    home, env = isolated_home(tmp_path)
    shutil.copytree(FISH_DIR, home / ".config/fish")
    result = run_fish(env, home, "--command", "set -q fish_greeting; echo $status; echo ok")
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["1", "ok"]


@pytest.mark.skipif(not FISH_BIN, reason="fish is not installed")
def test_prompt_is_monochrome_and_reports_failure(tmp_path: Path) -> None:
    home, env = isolated_home(tmp_path)
    shutil.copytree(FISH_DIR, home / ".config/fish")
    result = run_fish(env, home, "--interactive", "--command", "fish_prompt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "~\n> "
    failed = run_fish(env, home, "--interactive", "--command", "false; fish_prompt")
    assert failed.returncode == 0, failed.stderr
    assert failed.stdout == "~\n[1] > "


@pytest.mark.skipif(not FISH_BIN, reason="fish is not installed")
def test_prompt_uses_only_fish_builtins(tmp_path: Path) -> None:
    home, env = isolated_home(tmp_path)
    shutil.copytree(FISH_DIR, home / ".config/fish")
    env["PATH"] = ""
    result = run_fish(env, home, "--interactive", "--command", "fish_prompt")
    assert result.returncode == 0, result.stderr
    assert result.stdout == "~\n> "


@pytest.mark.skipif(not STOW_BIN, reason="GNU Stow is not installed")
def test_kitty_only_preserves_personal_fish_config(tmp_path: Path) -> None:
    home, env = isolated_home(tmp_path)
    config = home / ".config/fish/config.fish"
    config.parent.mkdir()
    config.write_text("# Personal shell\n")

    result = subprocess.run(
        [ROOT / "install.sh", "--no-deps", "kitty"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (home / ".config/kitty/kitty.conf").samefile(ROOT / "kitty/.config/kitty/kitty.conf")
    assert not config.is_symlink() and config.read_text() == "# Personal shell\n"
    assert not (home / ".dotfiles-backup").exists()


@pytest.mark.skipif(not STOW_BIN, reason="GNU Stow is not installed")
def test_standalone_fish_maps_dependency_and_preserves_personal_files(tmp_path: Path) -> None:
    home, env = isolated_home(tmp_path)
    tools = tmp_path / "tools"
    tools.mkdir()
    pacman = tools / "pacman"
    pacman.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$HOME/deps"\necho fish\nexit 127\n')
    pacman.chmod(0o755)
    sudo = tools / "sudo"
    sudo.write_text('#!/bin/sh\necho "$@" > "$HOME/sudo.log"\n')
    sudo.chmod(0o755)
    env["PATH"] = f"{tools}:{env['PATH']}"

    fish_dir = home / ".config/fish"
    (fish_dir / "conf.d").mkdir(parents=True)
    (fish_dir / "config.fish").write_text("set -g personal yes\n")
    (fish_dir / "conf.d/personal.fish").write_text("set -g personal_conf yes\n")

    result = subprocess.run(
        [ROOT / "install.sh", "fish"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert (home / "deps").read_text().split() == ["-T", "fish", "stow"]
    assert (home / "sudo.log").read_text().strip() == "pacman -S --needed fish"
    assert not fish_dir.is_symlink()
    assert not (fish_dir / "conf.d").is_symlink()
    assert (fish_dir / "conf.d/personal.fish").read_text() == "set -g personal_conf yes\n"
    assert (fish_dir / "config.fish").is_symlink()
    assert (fish_dir / "config.fish").samefile(FISH_DIR / "config.fish")
    (backup,) = (home / ".dotfiles-backup").iterdir()
    assert (backup / ".config/fish/config.fish").read_text() == "set -g personal yes\n"

    unlink = subprocess.run(
        [ROOT / "uninstall.sh", "fish"], cwd=tmp_path, env=env,
        capture_output=True, text=True, timeout=30,
    )
    assert unlink.returncode == 0, unlink.stdout + unlink.stderr
    assert not (fish_dir / "config.fish").is_symlink()
    assert not (fish_dir / "functions/fish_prompt.fish").is_symlink()
    assert (fish_dir / "conf.d/personal.fish").read_text() == "set -g personal_conf yes\n"
