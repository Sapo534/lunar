"""Exercise the actual editor and preview services without starting a desktop."""

from collections.abc import Iterator
from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import pytest


ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "quickshell/.config/quickshell/lunar"
pytestmark = pytest.mark.skipif(not shutil.which("qs"), reason="requires Quickshell")


class Instance:
    def __init__(self, path: Path, env: dict[str, str]) -> None:
        self.command = ["qs", "-p", str(path)]
        self.env = env
        self.log = path.with_suffix(".log")
        with self.log.open("w") as log:
            self.process = subprocess.Popen(self.command, env=env, stdout=log, stderr=log)

    def call(self, method: str, *args: str) -> str:
        result = subprocess.run(
            [*self.command, "ipc", "call", "probe", method, *args],
            env=self.env, text=True, capture_output=True, timeout=3, check=True,
        )
        return result.stdout.strip()

    def expect(self, **expected: object) -> None:
        deadline = time.monotonic() + 5
        state = {}
        while self.process.poll() is None and time.monotonic() < deadline:
            try:
                state = json.loads(self.call("state"))
            except subprocess.CalledProcessError:
                pass  # The IPC endpoint is registered asynchronously.
            if expected.items() <= state.items():
                return
            time.sleep(0.03)
        pytest.fail(f"Expected {expected}, got {state}\n{self.log.read_text()}")

    def click(self, label: str) -> None:
        assert self.call("click", label) == "true", self.log.read_text()

    def select(self, label: str, index: int) -> None:
        assert self.call("select", label, str(index)) == "true", self.log.read_text()


class Desktop:
    def __init__(self, home: Path) -> None:
        self.config = home / "config"
        self.settings = self.config / "lunar/settings.json"
        self.settings.parent.mkdir(parents=True)
        self.app = self.config / "quickshell/lunar"
        shutil.copytree(SHELL, self.app)
        # Instrument a disposable copy only. No test hooks in the deployed shell.
        shutil.copy(ROOT / "tests/qml/Probe.qml", self.app)
        editor = self.app / "settings.qml"
        editor.write_text(editor.read_text().replace(
            "ShellRoot {", "ShellRoot {\n    Probe { editorWindow: window }"
        ))
        (self.app / "receiver.qml").write_text(
            'import Quickshell\nimport "services"\nShellRoot { PreviewServer {} Probe {} }\n'
        )
        self.env = {
            "HOME": str(home), "PATH": os.environ["PATH"], "LANG": "C.UTF-8",
            "XDG_CONFIG_HOME": str(self.config), "XDG_CACHE_HOME": str(home / "cache"),
            "XDG_RUNTIME_DIR": str(home), "QT_QPA_PLATFORM": "offscreen",
            "QT_QUICK_BACKEND": "software", "QT_SCALE_FACTOR": "1.5",
        }

    @contextmanager
    def run(self, name: str = "settings", *, ready: bool = True) -> Iterator[Instance]:
        instance = Instance(self.app / f"{name}.qml", self.env)
        try:
            if ready:
                instance.expect(ready=True)
            yield instance
        finally:
            if instance.process.poll() is None:
                instance.process.kill()
            instance.process.wait(timeout=3)
        log = instance.log.read_text()
        assert "TypeError" not in log and "ReferenceError" not in log, log


@pytest.fixture
def desktop() -> Iterator[Desktop]:
    # Keep Unix socket paths short even with long pytest test names.
    with tempfile.TemporaryDirectory() as home:
        yield Desktop(Path(home))


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Lua validation")
def test_display_confirmation_and_editor_crash(desktop: Desktop) -> None:
    home = desktop.config.parent
    desktop.env.update(PATH=f"{home}:{desktop.env['PATH']}", HYPRLAND_INSTANCE_SIGNATURE="fake")
    state = home / "outputs.json"
    output = {
        "width": 1920, "height": 1080, "refreshRate": 60, "scale": 1, "transform": 0,
        "availableModes": ["1920x1080@60.00Hz", "1280x720@60.00Hz"], "model": "Twin", "y": 0,
        "hardwareDetails": {"hdr": True, "vrrCapable": True},
    }
    state.write_text(json.dumps([output | {"name": f"Test-{i}", "x": i * 1920} for i in range(2)]))
    fake = home / "hyprctl"
    fake.write_text("""#!/usr/bin/env python
import json, re, sys
from pathlib import Path
path = Path.home() / "outputs.json"
if sys.argv[1:] == ["-j", "monitors", "all"]:
    print(path.read_text())
elif sys.argv[1] == "eval":
    rows = json.loads(path.read_text())
    for row, rule in zip(rows, sys.argv[2].split("; ")):
        row["transform"] = int(re.search(r"transform = (\\d)", rule)[1])
    stage = path.with_suffix(".tmp")
    stage.write_text(json.dumps(rows))
    stage.replace(path)
    print("ok")
else:
    sys.exit(1)
""")
    fake.chmod(0o700)
    target = desktop.settings.with_name("displays.lua")
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Displays")
        editor.expect(displaysReady=True)
        editor.select("Resolution", 1)
        editor.select("VRR", 2)
        editor.click("HDR")
        editor.click("Arrange in a row")
        editor.click("Cancel")
        editor.call("resize", "360")
        for angle, answer in ((1, "Revert"), (2, "Keep"), (3, None)):
            editor.expect(displaysReady=True)
            editor.select("Rotation", angle)
            editor.click("Test layout")
            editor.expect(confirming=True)
            assert json.loads(state.read_text())[0]["transform"] == angle
            if answer is None:
                editor.process.kill()
                editor.process.wait(timeout=3)
                break
            assert not target.exists()
            editor.click(answer)
            editor.expect(confirming=False, displaysReady=True)
            if answer == "Revert":
                assert json.loads(state.read_text())[0]["transform"] == 0
                assert not target.exists()
            else:
                assert "transform = 2" in target.read_text()
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline and json.loads(state.read_text())[0]["transform"] != 2:
        time.sleep(0.03)
    assert json.loads(state.read_text())[0]["transform"] == 2
    assert "transform = 2" in target.read_text() and not desktop.settings.exists()


def test_preview_cancel_apply_and_restart(desktop: Desktop) -> None:
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.call("resize", "360")
        editor.expect(narrow=True)
        editor.call("change", '{"theme":"light","language":"ru_RU"}')
        shell.expect(theme="light", label="Применить", writable=False)
        shell.call("change", '{"theme":"dark"}')
        editor.call("color", "#AbCdEf")
        shell.expect(theme="user", accent="#abcdef")
        assert not desktop.settings.exists()
        editor.call("cancel")
        shell.expect(theme="dark", language="en_US", writable=True)
        editor.call("resize", "1080")
        editor.expect(narrow=False)
        editor.call("color", "#abcdef")
        editor.call("apply")
        editor.expect(dirty=False, pending=False)
        shell.expect(dirty=False, accent="#abcdef")
        assert json.loads(desktop.settings.read_text())["palette"]["accent"] == "#abcdef"
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.expect(theme="user", accent="#abcdef")
        shell.expect(theme="user", accent="#abcdef")
        shell.call("change", '{"theme":"light"}')
        editor.expect(theme="light", dirty=False)


def test_widget_drag(desktop: Desktop) -> None:
    runner = shutil.which("/usr/lib/qt6/bin/qmltestrunner") or shutil.which("qmltestrunner6")
    if not runner:
        pytest.skip("requires Qt 6 Quick Test")
    settings = desktop.app / "settings"
    shutil.copy(ROOT / "tests/qml/tst_WidgetOrder.qml", settings)
    services = desktop.app / "services"
    (services / "qmldir").write_text("singleton Theme 1.0 Theme.qml\nsingleton I18n 1.0 I18n.qml\n")
    (services / "I18n.qml").write_text("pragma Singleton\nimport QtQuick\nQtObject { function t(s) { return s } }")
    roles = ("hover", "control", "accent", "text", "accentText", "secondary", "muted")
    (services / "Theme.qml").write_text(
        "pragma Singleton\nimport QtQuick\nQtObject {\n"
        + "".join(f'property color {role}: "black"\n' for role in roles) + "}\n"
    )
    subprocess.run([runner, "-input", settings], check=True, timeout=10, env=desktop.env)


def test_panel_preview_on_two_screens(desktop: Desktop) -> None:
    shutil.copy(ROOT / "tests/qml/panels.qml", desktop.app)
    initial = [[False, 0, 56, 580, 1160], [False, 0, 56, None, 560]]
    moved = [[True, 56, 0, 580, 1160], [True, 56, 0, None, 560]]
    with desktop.run("panels") as shell, desktop.run() as editor:
        shell.expect(panels=initial)
        editor.call("change", '{"panel":{"order":["clock","clock"]}}')
        shell.expect(panels=initial, previewing=True)
        editor.call("cancel")
        shell.expect(panels=initial, previewing=False)
        editor.call("resize", "1080")
        editor.click("Panel")
        editor.select("Panel position", 1)
        editor.select("Workspace indicators", 1)
        editor.select("Active window", 2)
        editor.click("Move Control Center down")
        shell.expect(panels=moved, previewing=True)
        editor.click("Move Control Center up")
        shell.expect(panels=[[True, *row[1:]] for row in initial])
        editor.click("Move Control Center down")
        shell.expect(panels=moved, previewing=True)
        assert not desktop.settings.exists()
        editor.click("Cancel")
        shell.expect(panels=initial, previewing=False)
        editor.select("Panel position", 1)
        editor.click("Move Control Center down")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        shell.expect(panels=moved, previewing=False)
        editor.click("Reset panel")
        shell.expect(panels=initial)
        editor.call("close")
        shell.expect(panels=moved, previewing=False)
    with desktop.run() as editor:
        editor.call("resize", "360")
        editor.select("Settings", 9)
        editor.select("Workspace indicators", 2)
        editor.select("Active window", 1)
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        panel = json.loads(desktop.settings.read_text())["panel"]
        assert panel["indicator"] == "names" and panel["title"] == "app" and panel["edge"] == "bottom"
        assert panel["order"][:2] == ["workspaces", "center"]
        editor.click("Reset panel")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, panel={})


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Lua validation")
def test_window_behavior_and_notifications(desktop: Desktop) -> None:
    fragment = desktop.settings.with_name("appearance.lua")
    dunst = desktop.config / "dunst/dunstrc.d/90-lunar.conf"
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Windows")
        editor.click("Manage window behavior")
        editor.select("Window layout", 1)
        editor.click("Focus follows the pointer")
        editor.click("Applications")
        editor.click("Style Dunst notifications")
        editor.select("Notification position", 3)
        assert not fragment.exists() and not dunst.exists()
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert 'layout = "master"' in fragment.read_text() and "follow_mouse = 0" in fragment.read_text()
        assert "origin = bottom-left" in dunst.read_text() and "urgency" not in dunst.read_text()
        editor.click("Dunst")
        editor.click("Windows")
        editor.click("Manage Hyprland appearance")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert "decoration" in fragment.read_text() and "master" in fragment.read_text()
        assert "urgency_normal" in dunst.read_text() and "corner_radius = 8" in dunst.read_text()
        editor.click("Manage window behavior")
        editor.click("Applications")
        editor.click("Style Dunst notifications")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert "decoration" in fragment.read_text() and "follow_mouse" not in fragment.read_text()
        assert "urgency_normal" in dunst.read_text() and "origin" not in dunst.read_text()
        editor.click("Dunst")
        editor.click("Style Dunst notifications")
        editor.click("Windows")
        editor.click("Manage Hyprland appearance")
        editor.click("Manage window behavior")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert "decoration" not in fragment.read_text() and "follow_mouse = 1" in fragment.read_text()
        assert "urgency_normal" not in dunst.read_text() and "origin = top-right" in dunst.read_text()
        editor.click("Manage window behavior")
        editor.click("Applications")
        editor.click("Style Dunst notifications")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert not fragment.exists() and not dunst.exists()


@pytest.mark.parametrize("crash", [False, True])
def test_disconnect_reverts_preview(desktop: Desktop, crash: bool) -> None:
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.call("change", '{"theme":"light"}')
        shell.expect(theme="light")
        if crash:
            editor.process.kill()
        else:
            editor.call("close")
        editor.process.wait(timeout=3)
        shell.expect(theme="dark", writable=True)
        assert not desktop.settings.exists()


def test_standalone_legacy_and_reset(desktop: Desktop) -> None:
    legacy = desktop.settings.with_name("theme.json")
    legacy.write_text('{"accent":"#123456"}')
    original = '{"theme":"user","extra":{"keep":true}}'
    desktop.settings.write_text(original)
    with desktop.run() as editor:
        editor.expect(accent="#123456")
        editor.call("color", "invalid")
        editor.expect(dirty=False)
        editor.call("reset")
        editor.expect(dirty=True, accent="#b6a2ff")
        assert desktop.settings.read_text() == original
        editor.call("cancel")
        editor.expect(accent="#123456")
        editor.call("color", "#abcdef")
        editor.call("apply")
        editor.expect(dirty=False)
    assert json.loads(desktop.settings.read_text())["extra"] == {"keep": True}
    assert legacy.read_text() == '{"accent":"#123456"}'


def test_external_change_blocks_apply(desktop: Desktop) -> None:
    desktop.settings.write_text("{}")
    with desktop.run() as editor:
        editor.call("change", '{"theme":"light"}')
        desktop.settings.write_text('{"language":"ru_RU"}')
        editor.expect(conflict=True, writable=False)
        editor.call("apply")
        editor.call("cancel")
        editor.expect(theme="dark", language="ru_RU", conflict=False)
        assert desktop.settings.read_text() == '{"language":"ru_RU"}'


def test_sync_switches_and_quick_theme(desktop: Desktop) -> None:
    kitty = desktop.config / "kitty/lunar-colors.conf"
    wofi = desktop.config / "lunar/wofi.css"
    dunst = desktop.config / "dunst/dunstrc.d/90-lunar.conf"
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Applications")
        editor.click("Kitty")
        editor.click("Kitty")
        editor.expect(dirty=False)
        editor.click("Kitty")
        editor.click("Cancel")
        editor.expect(dirty=False)
        for app in ("Kitty", "Wofi", "Dunst"):
            editor.click(app)
        editor.call("color", "#abc123")
        assert not any(path.exists() for path in (kitty, wofi, dunst))
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        shell.expect(writable=True, accent="#abc123")
        for path in (kitty, wofi, dunst):
            assert "#abc123" in path.read_text()
        for theme, accent in (("light", "#25252b"), ("user", "#abc123"), ("dark", "#e8e8e8")):
            shell.call("change", json.dumps({"theme": theme}))
            shell.expect(writable=True, theme=theme)
            editor.expect(theme=theme, accent=accent)
            for path in (kitty, wofi, dunst):
                assert accent in path.read_text()
        editor.click("Kitty")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert not kitty.exists() and wofi.exists() and dunst.exists()


def test_launcher_reuses_window_and_preserves_draft(desktop: Desktop) -> None:
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Language")
        editor.click("Русский")
        editor.click("Приложения")
        editor.click("Dunst")
        subprocess.run(
            [ROOT / "quickshell/.local/bin/lunar-settings"],
            env=desktop.env, check=True, timeout=4,
        )
        editor.expect(dirty=True, language="ru_RU")
        editor.click("Отмена")
        editor.expect(dirty=False)
        assert not desktop.settings.exists()


def test_wallpaper_gallery_and_scaling(desktop: Desktop) -> None:
    screens = desktop.config.parent / "screens.json"
    screens.write_text(json.dumps({"screens": [
        {"name": f"Test-{index}", "x": index * 1080, "y": 0, "width": 1080, "height": 900}
        for index in range(2)
    ]}))
    desktop.env["QT_QPA_PLATFORM"] = f"offscreen:configfile={screens}"
    directory = desktop.config.parent / "Pictures/Wallpapers"
    directory.mkdir(parents=True)
    shutil.copy(ROOT / "hypr/.config/hypr/wallpaper.jpg", directory / "Sky at dawn.jpg")
    generated = desktop.config / "lunar/hyprpaper.conf"
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Wallpapers")
        editor.expect(images=1)
        editor.select("Display", 2)
        editor.click("Sky at dawn.jpg")
        editor.select("Scaling", 1)
        assert not generated.exists()
        editor.click("Apply")
        editor.expect(dirty=False, writable=True)
        assert "fit_mode = contain" in generated.read_text()
        assert "monitor = Test-1" in generated.read_text()
        editor.click("Clear assignment")
        editor.click("Cancel")
        assert generated.exists()
        editor.click("Clear assignment")
        editor.click("Apply")
        editor.expect(dirty=False, writable=True)
        assert not generated.exists()


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Hyprland with Lua")
def test_style_and_animation_controls(desktop: Desktop) -> None:
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Desktop styles")
        editor.click("Sync GTK 3 and 4")
        editor.click("Sync Qt 6 via qt6ct")
        editor.select("Interface font", 0)
        editor.click("Animations")
        editor.select("Animation group", 1)
        editor.click("Linear")
        editor.click("Replay")
        editor.click("Cancel")
        assert not desktop.settings.exists()
        editor.click("Ease in-out")
        editor.click("Desktop styles")
        editor.click("Sync Qt 6 via qt6ct")
        editor.select("Interface font", 0)
        editor.click("Apply")
        editor.expect(dirty=False, writable=True)
        saved = json.loads(desktop.settings.read_text())
        assert saved["animations"]["workspaces"]["x1"] == 65
        assert saved["toolkits"]["font"]
        assert (desktop.config / "qt6ct/qt6ct.conf").is_file()
        assert not (desktop.config / "gtk-3.0/gtk.css").exists()
    with desktop.run() as editor:
        editor.call("resize", "360")
        editor.select("Settings", 5)
        editor.click("Reset desktop styles")
        editor.select("Settings", 6)
        editor.select("Animation group", 1)
        editor.click("Override this group")
        editor.click("Apply")
        editor.expect(dirty=False, writable=True)
        assert not (desktop.config / "lunar/animations.lua").exists()
        assert not (desktop.config / "qt6ct/qt6ct.conf").exists()


def test_folded_directory_blocks_save_until_repaired(desktop: Desktop) -> None:
    directory = desktop.config / "kitty"
    directory.symlink_to(desktop.settings.parent)
    with desktop.run() as editor:
        editor.call("change", '{"sync":{"kitty":true}}')
        editor.call("apply")
        editor.expect(error="Linked configuration directory. Reinstall the affected Stow package.",
                      dirty=True, writable=True)
        assert not desktop.settings.exists()
        assert not (directory / "lunar-colors.conf").exists()
        directory.unlink()
        editor.call("apply")
        editor.expect(writable=True, dirty=False)
        assert (directory / "lunar-colors.conf").is_file()


@pytest.fixture
def hyprctl_log(desktop: Desktop) -> Path:
    home = desktop.config.parent
    desktop.env.update(PATH=f"{home}:{desktop.env['PATH']}", HYPRLAND_INSTANCE_SIGNATURE="fake")
    log = home / "reloads"
    fake = home / "hyprctl"
    fake.write_text("""#!/bin/sh
echo "$*" >> "$HOME/reloads"
if [ -f "$HOME/reject" ]; then echo rejected; else echo ok; fi
""")
    fake.chmod(0o700)
    return log


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Hyprland with Lua support")
def test_automatic_reload_and_recovery(desktop: Desktop, hyprctl_log: Path) -> None:
    home = desktop.config.parent
    log = hyprctl_log
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Windows")
        editor.click("Manage Hyprland appearance")
        editor.click("Cancel")
        editor.click("Manage Hyprland appearance")
        assert not log.exists()
        (home / "reject").touch()
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, pending=False,
                      warning="Settings saved. Hyprland reload failed. Run hyprctl reload config-only.")
        assert json.loads(desktop.settings.read_text())["hyprland"]["enabled"]
        assert log.read_text().splitlines() == ["reload config-only"]
        (home / "reject").unlink()
        shell.expect(writable=True, hyprlandEnabled=True)
        shell.call("change", '{"theme":"light"}')
        shell.expect(writable=True, theme="light", error="")
        editor.expect(theme="light")
        assert log.read_text().splitlines() == ["reload config-only"] * 2
        editor.click("Manage Hyprland appearance")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, error="", warning="")
        assert log.read_text().splitlines() == ["reload config-only"] * 3


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Hyprland with Lua support")
def test_live_cursor_and_reset(desktop: Desktop, hyprctl_log: Path) -> None:
    home = desktop.config.parent
    icons = home / ".icons"
    (icons / "Sample Cursor/cursors").mkdir(parents=True)
    (icons / "Sample Hyprcursor").mkdir()
    (icons / "Sample Hyprcursor/manifest.hl").touch()
    desktop.env.update(XDG_DATA_DIRS=str(home), HYPRCURSOR_THEME="Original", HYPRCURSOR_SIZE="28")
    hardware = desktop.settings.with_name("hardware.lua")
    personal = """-- hl.env("XCURSOR_SIZE", "50")
hl.env('HYPRCURSOR_THEME', 'Original')
hl.env("HYPRCURSOR_SIZE", "28")
"""
    hardware.write_text(personal)
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Desktop styles")
        editor.expect(cursorOverrides=["HYPRCURSOR_SIZE", "HYPRCURSOR_THEME"])
        editor.click("Set Xcursor theme")
        editor.click("Cancel")
        assert not hyprctl_log.exists()
        editor.click("Set Xcursor theme")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, warning="")
        assert hyprctl_log.read_text().splitlines() == ["setcursor -- Sample Cursor 24"]
        editor.select("Hyprcursor theme", 1)
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, warning="")
        assert hyprctl_log.read_text().splitlines()[-1] == "setcursor -- Sample Hyprcursor 24"
        editor.call("change", '{"toolkits":{"hyprcursor":"Sample Hyprcursor","cursorSize":32}}')
        (home / "reject").touch()
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, error="",
                      warning="Settings saved. Could not update the cursor. Start a new Hyprland session.")
        assert hyprctl_log.read_text().splitlines()[-1] == "setcursor -- Sample Hyprcursor 32"
        assert json.loads(desktop.settings.read_text())["toolkits"]["cursorSize"] == 32
    (home / "reject").unlink()
    desktop.env.update(HYPRCURSOR_THEME="Sample Hyprcursor", HYPRCURSOR_SIZE="32")
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Desktop styles")
        editor.click("Reset desktop styles")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, warning="")
        assert hyprctl_log.read_text().splitlines()[-1] == "setcursor -- Original 28"
        assert "cursorRestore" not in json.loads(desktop.settings.read_text())
        assert not desktop.settings.with_name("toolkits.lua").exists()
        assert hardware.read_text() == personal


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Hyprland with Lua support")
def test_window_controls_and_hyprland_config(desktop: Desktop) -> None:
    fragment = desktop.config / "lunar/appearance.lua"
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Windows")
        editor.click("Manage Hyprland appearance")
        editor.click("Shadows")
        editor.click("Reset window settings")
        editor.click("Blur")
        assert not fragment.exists()
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert "shadow = { enabled = true" in fragment.read_text()
        assert "blur = { enabled = false" in fragment.read_text()
        for hardware in (False, True):
            if hardware:
                fragment.with_name("hardware.lua").write_text("hl.config({general={gaps_in=7}})")
            subprocess.run(
                ["Hyprland", "--verify-config", "-c", ROOT / "hypr/.config/hypr/hyprland.lua"],
                env=desktop.env, check=True, capture_output=True, timeout=10,
            )
        editor.click("Manage Hyprland appearance")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert not fragment.exists()


@pytest.mark.parametrize("invalid", ["{", "[]", "null"])
def test_invalid_settings_are_preserved(desktop: Desktop, invalid: str) -> None:
    desktop.settings.write_text(invalid)
    with desktop.run(ready=False) as editor:
        editor.expect(error="Could not read settings", writable=False)
        editor.call("change", '{"theme":"light"}')
        editor.call("apply")
        editor.expect(dirty=False)
        assert desktop.settings.read_text() == invalid
        desktop.settings.write_text("{}")
        editor.expect(writable=True)


@pytest.mark.skipif(os.geteuid() == 0, reason="requires ordinary file permissions")
def test_failed_write_can_be_retried(desktop: Desktop) -> None:
    with desktop.run() as editor:
        editor.call("change", '{"theme":"light"}')
        desktop.settings.parent.chmod(0o500)
        try:
            editor.call("apply")
            editor.expect(error="Could not save settings", dirty=True, pending=False)
        finally:
            desktop.settings.parent.chmod(0o700)
        editor.call("apply")
        editor.expect(dirty=False, error="")
        assert json.loads(desktop.settings.read_text())["theme"] == "light"


def test_vpn_controls_offscreen(desktop: Desktop) -> None:
    """Run only the VPN page against private command stubs, including the import pipe."""
    home = desktop.config.parent
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    desktop.env.update(PATH=f"{bin_dir}:{desktop.env['PATH']}")
    for name in ("vpn-bypass", "systemctl", "xray-servers"):
        command = bin_dir / name
        command.write_text("""#!/usr/bin/env python
import json, os, sys
from pathlib import Path
home = Path.home()
name = Path(sys.argv[0]).name
args = sys.argv[1:]
if name == 'systemctl':
    print('inactive')
elif name == 'xray-servers':
    if args[0] == 'list':
        nodes = [
            {'id': 'n-111111111111', 'name': '🇩🇪 Karlsruhe', 'host': '192.0.2.1',
             'port': 443, 'transport': 'tcp', 'security': 'reality', 'kind': 'uri'},
            {'id': 'n-222222222222', 'name': '🇩🇪 Karlsruhe', 'host': '192.0.2.2',
             'port': 2113, 'transport': 'tcp', 'security': 'reality', 'kind': 'uri'},
            {'id': 'n-333333333333', 'name': '🇩🇪 Berlin', 'host': '192.0.2.3',
             'port': 443, 'transport': 'tcp', 'security': 'reality', 'kind': 'uri'},
        ]
        print(json.dumps({'profiles': [{'id': 'sub-test', 'name': 'Test', 'kind': 'subscription',
                                        'nodes': nodes, 'lastError': None}],
                          'active': None, 'activeKnown': False,
                          'protected': (home / 'protected').exists()}))
    elif args[0] == 'apply':
        with (home / 'applied').open('a') as log:
            log.write(' '.join(args) + '\\n')
    elif args[0] == 'lock':
        if args[1] == 'on':
            (home / 'locked').touch()
        print('on' if (home / 'locked').exists() else 'off')
    elif args[0] == 'protect':
        (home / 'protected').touch()
    elif args[0] == 'import-sub':
        assert 'LUNAR_XRAY_STDIN' not in os.environ and len(args) == 1
        assert sys.stdin.readline().strip() == 'https://test.invalid/sample'
        (home / 'imported').touch()
    else:
        (home / 'unexpected').touch()
""")
        command.chmod(0o700)
    page = desktop.app / "controlcenter/VpnPage.qml"
    page.write_text(page.read_text().replace("id: page", """id: page
    function testImport() {
        subField.text = "https://test.invalid/sample"
        importSubscription()
    }""", 1))
    (desktop.app / "vpn.qml").write_text("""
import QtQuick
import Quickshell
import Quickshell.Io
import "controlcenter"
ShellRoot {
    Window {
        width: 420; height: 640; visible: true
        VpnPage { id: vpn; anchors.fill: parent }
    }
    IpcHandler {
        target: "probe"
        function state(): string {
            return JSON.stringify({ready: vpn.profilesReady, lock: vpn.lockState,
                encrypted: vpn.protectedProfiles, armed: vpn.armedSecurity,
                busy: vpn.busy, notice: vpn.message?.key,
                rows: vpn.rows.map(r => ({kind: r.kind, count: r.count || 0,
                    collapsed: r.collapsed ?? null,
                    nodeId: r.kind === 'group' ? r.first.id : (r.node?.id || '')}))})
        }
        function open(): void { vpn.active = true }
        function toggle(name: string): void { vpn.toggleSecurity(name, true) }
        function importSub(): void { vpn.testImport() }
        function expand(index: int): void { vpn.toggleGroup(vpn.rows[index].key) }
        function connect(index: int): void { vpn.activateRow(vpn.rows[index]) }
    }
}
""")
    with desktop.run("vpn", ready=False) as instance:
        instance.expect(ready=False, lock="unknown")
        instance.call("open")
        instance.expect(ready=True, lock="off", encrypted=False)
        instance.call("toggle", "lock")
        instance.expect(armed="lockon", lock="off")
        assert not (home / "locked").exists()
        instance.call("toggle", "lock")
        instance.expect(armed="", lock="on", busy=False)
        instance.call("toggle", "protect")
        instance.expect(armed="protecton", encrypted=False)
        instance.call("toggle", "protect")
        instance.expect(armed="", encrypted=True, busy=False)
        instance.call("importSub")
        instance.expect(notice="SUBSCRIPTION ADDED", busy=False)
        assert (home / "imported").exists()
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["kind"] for row in rows] == ["header", "group", "node"]
        assert rows[1]["count"] == 2 and rows[1]["collapsed"]
        assert rows[1]["nodeId"] == "n-111111111111"
        instance.call("connect", "1")
        instance.expect(notice="APPLIED", busy=False)
        assert (home / "applied").read_text().splitlines()[-1] == \
            "apply sub-test n-111111111111 --restart"
        instance.call("expand", "1")
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["kind"] for row in rows] == ["header", "group", "node", "node", "node"]
        assert [row["nodeId"] for row in rows[2:4]] == ["n-111111111111", "n-222222222222"]
        assert rows[1]["collapsed"] is False
        instance.call("connect", "3")
        instance.expect(notice="APPLIED", busy=False)
        assert (home / "applied").read_text().splitlines()[-1] == \
            "apply sub-test n-222222222222 --restart"
        assert not (home / "unexpected").exists()
