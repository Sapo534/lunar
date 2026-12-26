"""Exercise the real interactive installer with a private terminal and HOME."""

import fcntl
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import sys
import termios
import time
from collections.abc import Iterator
from contextlib import contextmanager

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "installer"))
import tui  # noqa: E402
sys.path.pop(0)


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "desktop user"
    directory.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(directory))
    monkeypatch.setenv("TERM", "xterm-256color")
    for key in ("LINES", "COLUMNS"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    for key in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.setenv(key, str(directory / key))
    for name, body in {
        "pacman": 'test "$1" = -T || exit 1\necho fish\nexit 127',
        "sudo": 'echo "$@" >> "$HOME/sudo.log"\ntest "$*" = "pacman -S --needed fish"',
    }.items():
        path = tmp_path / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o755)
    return directory


@contextmanager
def terminal(*arguments: str, rows: int = 24, cols: int = 80) -> Iterator[tuple[int, subprocess.Popen[bytes]]]:
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (rows, cols))

    def control_terminal() -> None:
        os.setsid()
        fcntl.ioctl(0, termios.TIOCSCTTY, 0)

    process = subprocess.Popen(
        [ROOT / "install.sh", *arguments], stdin=slave, stdout=slave, stderr=slave,
        preexec_fn=control_terminal,
    )
    os.close(slave)
    try:
        yield master, process
    finally:
        os.close(master)
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)


def expect(fd: int, marker: str) -> None:
    deadline = time.monotonic() + 6
    output = b""
    while marker.encode() not in output:
        ready, _, _ = select.select([fd], [], [], max(0, deadline - time.monotonic()))
        assert ready, (marker, output)
        try:
            chunk = os.read(fd, 8192)
        except OSError:
            pytest.fail(f"Terminal closed before {marker!r}: {output!r}")
        assert chunk, (marker, output)
        output += chunk


def test_presets_and_manifest(home: Path) -> None:
    packages = tui.load_packages(ROOT)
    wizard = tui.Wizard(packages)
    assert wizard.selected == set(packages) - {"vpn"}
    wizard.focus = 1
    wizard.choose()
    assert wizard.selected == {"hypr", "quickshell", "kitty", "fish", "wofi", "dunst"}
    wizard.focus = 2
    wizard.choose()
    assert wizard.selected == {"quickshell"}
    wizard.focus = len(tui.PRESETS) + packages.index("vpn")
    wizard.choose()
    assert wizard.selected == {"quickshell", "vpn"} and wizard.preset == "custom"
    (home / ".packages").write_text("--uninstall\n")
    with pytest.raises(ValueError):
        tui.load_packages(home)
    with pytest.raises(ValueError):
        tui.preview([], False)


@pytest.mark.parametrize("args", [("--tui",), ("--tui", "--cli"), ("--tui", "--dry-run"), ("--tui", "kitty")])
def test_tui_does_not_fall_back_to_install(home: Path, args: tuple[str, ...]) -> None:
    result = subprocess.run([ROOT / "install.sh", *args], capture_output=True)
    assert result.returncode and not list(home.iterdir())


def test_small_terminal_blocks_hidden_input(home: Path) -> None:
    with terminal("--tui", rows=8, cols=38) as (fd, process):
        expect(fd, "Resize")
        os.write(fd, b"\r\r\r\t\rl")
        expect(fd, "Увеличьте")
        termios.tcsetwinsize(fd, (24, 80))
        assert termios.tcgetwinsize(fd) == (24, 80)
        os.write(fd, b"l")
        expect(fd, tui.LABELS["full"][0])
        os.write(fd, b"q")
        assert process.wait(timeout=5) == 0
    assert not list(home.iterdir())


def test_cancel_is_default_and_changed_plan_needs_review(home: Path) -> None:
    with terminal() as (fd, process):
        expect(fd, "Full desktop")
        os.write(fd, b"\r\r\r")
        expect(fd, "Apply these changes?")
        os.write(fd, b"\r")
        expect(fd, "Missing Arch packages")
        os.write(fd, b"\r")
        expect(fd, "Apply these changes?")
        conflict = home / ".config/kitty/kitty.conf"
        conflict.parent.mkdir(parents=True)
        conflict.write_text("changed")
        os.write(fd, b"\t\r")
        expect(fd, "Plan changed")
        os.write(fd, b"q")
        assert process.wait(timeout=5) == 0
    assert conflict.read_text() == "changed"
    assert not (home / "sudo.log").exists()
    assert not (home / ".dotfiles-backup").exists()


def test_blocked_plan_cannot_be_applied(home: Path) -> None:
    (home / ".config").symlink_to(home.parent)
    with terminal() as (fd, process):
        expect(fd, "Full desktop")
        os.write(fd, b"\r\r")
        expect(fd, "Cannot replace shared directory")
        os.write(fd, b"\r\t\rq")
        assert process.wait(timeout=5) == 0
    assert not (home / "sudo.log").exists()


def test_install_and_unlink_selected(home: Path) -> None:
    conflict = home / ".config/kitty/kitty.conf"
    conflict.parent.mkdir(parents=True)
    conflict.write_text("original")
    with terminal() as (fd, process):
        expect(fd, "Full desktop")
        os.write(fd, b"\r\r")
        expect(fd, "Back up:")
        assert not (home / "sudo.log").exists()
        os.write(fd, b"\r\t\r")
        expect(fd, "Completed:")
        assert process.wait(timeout=5) == 0
    assert (home / "sudo.log").read_text().strip() == "pacman -S --needed fish"
    assert conflict.is_symlink()
    assert (home / ".config/fish/config.fish").is_symlink()
    backup, = (home / ".dotfiles-backup").iterdir()
    assert (backup / ".config/kitty/kitty.conf").read_text() == "original"
    assert not (home / ".local/bin/xray-servers").is_symlink()
    launcher = home / ".local/bin/lunar-settings"
    assert launcher.is_symlink()
    with terminal("--tui") as (fd, process):
        expect(fd, "Full desktop")
        os.write(fd, b"mjj\r\r")
        expect(fd, "Unlink: quickshell")
        os.write(fd, b"\r\t\r")
        expect(fd, "Completed:")
        assert process.wait(timeout=5) == 0
    assert not launcher.is_symlink() and conflict.is_symlink()


def test_cli_error_reaches_terminal(home: Path) -> None:
    stow = home.parent / "stow"
    stow.write_text('#!/bin/sh\ncase "$*" in *--simulate*) exit 0;; *) exit 2;; esac\n')
    stow.chmod(0o755)
    with terminal() as (fd, process):
        expect(fd, "Full desktop")
        os.write(fd, b"jj\r\r\r\t\r")
        expect(fd, "Installer failed. Exit status: 2")
        assert process.wait(timeout=5) == 2


def test_missing_python(home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("env", "bash", "dirname"):
        (home.parent / name).symlink_to(shutil.which(name))
    monkeypatch.setenv("PATH", str(home.parent))
    with terminal("--tui") as (fd, process):
        expect(fd, "Python 3 with the curses module is required")
        assert process.wait(timeout=5) != 0
