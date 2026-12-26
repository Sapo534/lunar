"""Run the piped bootstrap with a private controlling terminal and fake commands."""

import fcntl
import os
from pathlib import Path
import pty
import select
import shutil
import subprocess
import termios
import time

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "site/install.sh").read_bytes()


def executable(path: Path, body: str) -> None:
    path.write_text("#!/bin/sh\nset -eu\n" + body)
    path.chmod(0o755)


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    home = tmp_path / "desktop user; touch PWNED"
    home.mkdir()
    tools = tmp_path / "bin"
    tools.mkdir()
    for name in ("bash", "mkdir", "cp", "dirname", "python3"):
        (tools / name).symlink_to(shutil.which(name))
    executable(tools / "git", """
test "$1 $2 $3 $4 $5" = "clone --branch main --single-branch https://github.com/Sapo534/lunar.git"
test "$6" = "$HOME/Lunar"
echo clone > "$HOME/git.log"
test "${FAIL:-}" != git
mkdir "$6"
if [ "${FAIL:-}" != incomplete ]; then cp -R "$TEMPLATE/." "$6"; fi
""")
    executable(tools / "sudo", """
echo "$@" > "$HOME/sudo.log"
test "$*" = "pacman -S --needed python"
test "${FAIL:-}" != sudo
if [ "${FAIL:-}" != missing ]; then cp "$PYTHON" "$PATH/python3"; fi
""")
    executable(tools / "pacman", 'echo unexpected > "$HOME/pacman.log"\nexit 1')
    template = tmp_path / "checkout"
    template.mkdir()
    executable(template / "install.sh", """
test "$PWD" = "$HOME/Lunar"
test "$*" = --tui
test -t 0
echo started > "$HOME/installer.log"
exit "${STATUS:-0}"
""")
    return {
        "PATH": str(tools), "HOME": str(home), "TEMPLATE": str(template),
        "PYTHON": str(shutil.which("python3")), "TERM": "xterm-256color", "LC_ALL": "C.UTF-8",
    }


def bootstrap(env: dict[str, str], answer: bytes = b"", script: bytes = SCRIPT) -> tuple[int, bytes]:
    """Pipe the script to Bash and send user input only to /dev/tty."""
    master, slave = pty.openpty()
    termios.tcsetwinsize(slave, (24, 80))

    def control_terminal() -> None:
        os.setsid()
        fcntl.ioctl(1, termios.TIOCSCTTY, 0)

    process = subprocess.Popen(
        ["/bin/bash"], stdin=subprocess.PIPE, stdout=slave, stderr=slave, env=env,
        cwd=Path(env["TEMPLATE"]).parent, preexec_fn=control_terminal,
    )
    try:
        assert process.stdin
        process.stdin.write(script)
        process.stdin.close()
        output = b""
        deadline = time.monotonic() + 6
        while process.poll() is None:
            assert time.monotonic() < deadline, output
            if select.select([master], [], [], 0.1)[0]:
                output += os.read(master, 8192)
                if answer and (b"[y/N]" in output or b"Full desktop" in output):
                    os.write(master, answer)
                    answer = b""
        os.set_blocking(master, False)
        while select.select([master], [], [], 0)[0]:
            output += os.read(master, 8192)
        return process.returncode, output
    finally:
        os.close(slave)
        os.close(master)
        if process.poll() is None:
            process.kill()
        process.wait(timeout=5)


def test_piped_script_starts_real_wizard(env: dict[str, str]) -> None:
    checkout = Path(env["TEMPLATE"])
    for name in ("install.sh", ".packages"):
        shutil.copy(ROOT / name, checkout)
    shutil.copytree(ROOT / "installer", checkout / "installer")
    status, log = bootstrap(env, b"q")
    assert status == 0 and b"Full desktop" in log
    assert not (checkout.parent / "PWNED").exists()
    assert not (Path(env["HOME"]) / "sudo.log").exists()


@pytest.mark.parametrize("name", ["python", "python3"])
def test_existing_python_and_child_status(env: dict[str, str], name: str) -> None:
    tools = Path(env["PATH"])
    (tools / "python3").rename(tools / name)
    status, log = bootstrap({**env, "STATUS": "42"})
    assert status == 42 and b"[y/N]" not in log
    assert (Path(env["HOME"]) / "installer.log").exists()


@pytest.mark.parametrize("kind", ["file", "directory", "symlink"])
def test_existing_path_untouched(env: dict[str, str], kind: str) -> None:
    path = Path(env["HOME"]) / "Lunar"
    if kind == "file":
        path.write_text("keep")
    elif kind == "symlink":
        path.symlink_to(path.parent / "absent")
    else:
        path.mkdir()
        executable(path / "install.sh", 'echo unexpected > "$HOME/ran"')
    status, log = bootstrap(env)
    assert status and b"already exists" in log
    assert list(path.parent.iterdir()) == [path]


@pytest.mark.parametrize("tool", ["bash", "git", "pacman", "sudo"])
def test_missing_tool(env: dict[str, str], tool: str) -> None:
    (Path(env["PATH"]) / tool).unlink()
    status, log = bootstrap(env)
    assert status and f"Missing required command: {tool}".encode() in log
    assert not list(Path(env["HOME"]).iterdir())


def test_missing_terminal(env: dict[str, str]) -> None:
    result = subprocess.run(["/bin/bash"], input=SCRIPT, env=env, capture_output=True, start_new_session=True)
    assert result.returncode and b"/dev/tty" in result.stderr
    assert not list(Path(env["HOME"]).iterdir())


@pytest.mark.parametrize("home", ["", "relative", "/", "/nonexistent/lunar-user"])
def test_invalid_home(env: dict[str, str], home: str) -> None:
    status, log = bootstrap({**env, "HOME": home})
    assert status and b"HOME must be" in log


@pytest.mark.parametrize("answer", [b"\n", b"no\n", b"y\n", b"yes\n"])
def test_python_consent(env: dict[str, str], answer: bytes) -> None:
    (Path(env["PATH"]) / "python3").unlink()
    home = Path(env["HOME"])
    status, log = bootstrap(env, answer)
    assert b"sudo pacman -S --needed python" in log
    if answer.startswith(b"y"):
        assert status == 0 and (home / "installer.log").exists()
        assert (home / "sudo.log").read_text().strip() == "pacman -S --needed python"
    else:
        assert status and not list(home.iterdir())


@pytest.mark.parametrize("failure", ["sudo", "missing", "git", "incomplete"])
def test_failure_stops_install(env: dict[str, str], failure: str) -> None:
    (Path(env["PATH"]) / "python3").unlink()
    status, _ = bootstrap({**env, "FAIL": failure}, b"y\n")
    assert status and not (Path(env["HOME"]) / "installer.log").exists()


def test_partial_download(env: dict[str, str]) -> None:
    assert SCRIPT.splitlines()[-1] == b'main "$@"'
    for cut in (len(SCRIPT) // 2, SCRIPT.rindex(b'main "$@"')):
        bootstrap(env, script=SCRIPT[:cut])
        assert not list(Path(env["HOME"]).iterdir())
