"""Exercise the actual editor and preview services without starting a desktop."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, timedelta
import json
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import time
import zlib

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
        window = self.app / "settings/SettingsWindow.qml"
        window.write_text(window.read_text().replace(
            "id: window", "id: window\n    property alias testVpn: vpn\n    property alias testAppearance: appearance"
        ))
        appearance = self.app / "settings/AppearancePage.qml"
        appearance.write_text(appearance.read_text().replace("id: page", """id: page
    property alias testOpen: openFile
    property alias testSave: saveFile
    property alias testTransfer: transfer"""))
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


def test_compact_choices_and_long_profile(desktop: Desktop) -> None:
    shutil.copy(ROOT / "tests/qml/choices.qml", desktop.app)
    window = desktop.app / "settings/SettingsWindow.qml"
    window.write_text(window.read_text().replace(
        "id: window\n", "id: window\n    property alias testNavigation: navigation\n"
        "    property alias testProfile: appearance.testProfile\n"
    ))
    appearance = desktop.app / "settings/AppearancePage.qml"
    appearance.write_text(appearance.read_text().replace(
        "id: page\n", "id: page\n    property alias testProfile: profileChoice\n"
    ))
    name = "Long personal appearance profile for the desktop"
    snapshot = dict(theme="dark", panel={}, hyprland={}, animations={}, notifications={}, toolkits={})
    desktop.settings.write_text(json.dumps({"appearanceProfiles": {
        "version": 1, "selected": f"user:{name}", "items": [{"name": name, "settings": snapshot}]
    }}))
    with desktop.run("choices") as editor:
        editor.expect(shortened=True, label=f"Profile: {name}")
        editor.call("focus")
        editor.call("key", "Space")
        editor.expect(open=True, inside=True, highlighted=0)
        editor.call("hover")
        editor.call("key", "End")
        editor.expect(highlighted=9, inView=True)
        editor.call("resize")
        editor.expect(inside=True, inView=True)
        editor.call("key", "Home")
        editor.call("key", "Down")
        editor.call("key", "Return")
        editor.expect(open=False, page=1, index=1, title="Palette")
        editor.call("language")
        editor.expect(index=1, title="Палитра", dirty=True)
        editor.call("key", "Space")
        editor.expect(open=True, highlighted=1)
        editor.call("key", "Up")
        editor.call("key", "Escape")
        editor.expect(open=False, index=1, page=1, dirty=True)


def test_popup_focus_fullscreen_and_screenshots(desktop: Desktop) -> None:
    # Keep the actual IPC handlers and bindings, without starting desktop services.
    bar = desktop.app / "bar/Bar.qml"
    enum = next(line for line in bar.read_text().splitlines() if "enum Popup" in line)
    bar.write_text(f"import QtQuick\nQtObject {{\n{enum}\n}}\n")
    shell = desktop.app / "shell.qml"
    source = shell.read_text().split("id: shell", 1)[1]
    source = source[:source.index("    ClockService")] + source[source.index("    function togglePopup"):]
    source = source[:source.index("    Variants")].replace("Hyprland", "compositor")
    probe = (ROOT / "tests/qml/popups.qml").read_text()
    shell.write_text(probe.replace("id: shell", "id: shell" + source))
    with desktop.run("shell") as panel:
        def ipc(action: str) -> None:
            subprocess.run([*panel.command, "ipc", "call", "lunar", action], env=desktop.env,
                           timeout=3, check=True)

        ipc("toggleControlCenter")
        panel.expect(open=True, visible=True, keyboard=False)
        panel.call("clickField")
        panel.expect(keyboard=True)
        ipc("hold")
        panel.expect(held=True, visible=True, keyboard=False, inLayer=True)
        ipc("release")
        panel.expect(held=False, visible=True, keyboard=True)
        panel.call("clickCard")
        panel.expect(keyboard=False)
        panel.call("fullscreen", "true")
        panel.expect(blocked=True, open=False, visible=False)
        for action in ("toggleControlCenter", "toggleMonitor", "toggleClipboard"):
            ipc(action)
            panel.expect(open=False)
        panel.call("focus", "false")
        panel.expect(blocked=True)
        panel.call("monitor", "2")
        panel.expect(blocked=False, open=False)
        ipc("toggleMonitor")
        ipc("hold")
        panel.call("monitor", "1")
        panel.expect(first=False, visible=True, blocked=False)
        ipc("release")
        panel.expect(first=True, open=False, blocked=True)
        panel.call("mode", "1")
        panel.expect(blocked=False, open=False)
        ipc("toggleClipboard")
        panel.expect(open=True)
        panel.call("mode", "2")
        panel.expect(blocked=True, open=False)
        panel.call("mode", "0")
        panel.expect(blocked=False, open=False)


@pytest.mark.parametrize("zone", ["America/Los_Angeles", "Pacific/Auckland"])
def test_calendar_month_and_event(desktop: Desktop, zone: str) -> None:
    desktop.env["TZ"] = zone
    shutil.copy(ROOT / "tests/qml/calendar.qml", desktop.app)
    page = desktop.app / "clock/ClockPopup.qml"
    page.write_text(page.read_text().replace(
        "id: cp\n", "id: cp\n    property alias testText: evText\n    property alias testAdd: addEv\n"
    ))
    with desktop.run("calendar") as calendar:
        for day, delta, expected in [
            ("2027-01-31", 1, "2027-02-28"), ("2026-03-15", 1, "2026-04-15"),
            ("2026-12-31", 1, "2027-01-31"), ("2027-01-01", -1, "2026-12-01"),
            ("2028-03-31", -1, "2028-02-29"), ("2028-01-31", 1, "2028-02-29"),
        ]:
            assert calendar.call("move", day, str(delta)) == f"{expected} {expected[:8]}01"
        calendar.call("add")
        calendar.expect(saved="2028-02-29")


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


@pytest.mark.parametrize("theme", ["light", "dark", "user"])
def test_installed_profile_in_editor(desktop: Desktop, theme: str) -> None:
    installer = runpy.run_path(str(ROOT / "defaults/install.py"))
    settings = {
        "theme": theme, "panel": {"edge": "bottom"}, "animations": {}, "hyprland": {},
        "toolkits": {"fontSize": 12, "font": "Sans Serif"}, "notifications": {},
    }
    if theme == "user":
        settings["palette"] = {role: "#AbC123" for role in reversed(installer["lunar_apply"].ROLES)}
        colors = {role: "#abc123" for role in settings["palette"]}
    else:
        colors = installer["BUILTINS"][theme]
    desktop.settings.parent.rmdir()
    installer["install"]({"name": "Example", "settings": settings}, desktop.config)
    original = desktop.settings.read_bytes()
    with desktop.run() as editor:
        editor.expect(selectedProfile="user:Example", theme=theme, colors=colors,
                      panel={"edge": "bottom"}, dirty=False)
        assert editor.call("hasText", "Profile: Example") == "true"
        editor.select("Appearance profile", 0)
        editor.click("Cancel")
        editor.expect(selectedProfile="user:Example", theme=theme, dirty=False)
    assert desktop.settings.read_bytes() == original


def test_appearance_profiles_preview_save_and_switch(desktop: Desktop) -> None:
    original = {
        "wallpapers": {"Test-1": {"path": "/offline/test.png", "fit": "cover"}},
        "toolkits": {"font": "Example Sans", "fontSize": 12, "gtk": False, "qt": False},
        "sync": {"kitty": True}, "extra": {"keep": True},
    }
    desktop.settings.write_text(json.dumps(original))
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.call("resize", "360")
        editor.call("change", '{"panel":{"title":"app"}}')
        editor.call("color", "#abc123")
        assert editor.call("enterName", "  Вечер  ") == "true"
        editor.click("Save as new profile")
        editor.expect(profileNames=["Вечер"], selectedProfile="user:Вечер")
        assert editor.call("hasText", "Profile: Вечер") == "true"
        shell.expect(theme="user", accent="#abc123", panel={"title": "app"}, profileNames=[])
        assert editor.call("enterName", "вечер") == "true"
        assert editor.call("click", "Save as new profile") == "false"
        editor.select("Appearance profile", 1)
        assert editor.call("hasText", "Preset: Daybreak") == "true"
        shell.expect(theme="light", panel={"title": "app", "edge": "bottom", "indicator": "names"})
        editor.click("Cancel")
        shell.expect(theme="dark", panel={}, writable=True)
        editor.expect(profileNames=[], selectedProfile="")
        assert json.loads(desktop.settings.read_text()) == original

        editor.call("color", "#abc123")
        assert editor.call("enterName", "Вечер") == "true"
        editor.click("Save as new profile")
        editor.select("Appearance profile", 0)
        editor.click("Apply")
        editor.expect(writable=True, dirty=False, selectedProfile="preset:nightfall")
        shell.expect(profileNames=["Вечер"], theme="dark")
        saved = json.loads(desktop.settings.read_text())
        profile = saved["appearanceProfiles"]["items"][0]["settings"]
        assert profile["palette"]["accent"] == "#abc123"
        assert profile["toolkits"] == {"font": "Example Sans", "fontSize": 12}
        assert not profile.keys() & {"wallpapers", "language", "sync", "extra", "behavior", "cursorRestore"}
        assert original.items() <= saved.items()

    with desktop.run() as editor:
        editor.expect(selectedProfile="preset:nightfall")
        assert editor.call("hasText", "Preset: Nightfall") == "true"
        editor.call("color", "#112233")
        editor.call("change", '{"language":"ru_RU","toolkits":{"fontSize":20,"qt":false}}')
        editor.select("Профиль оформления", 2)
        editor.expect(accent="#abc123", panel={}, language="ru_RU")
        editor.call("color", "#aabbcc")
        assert editor.call("hasText", "Профиль: Вечер (изменён)") == "true"
        editor.click("Обновить профиль")
        editor.click("Применить")
        editor.expect(writable=True, dirty=False, selectedProfile="user:Вечер")
        saved = json.loads(desktop.settings.read_text())
        assert saved["appearanceProfiles"]["items"][0]["settings"]["palette"]["accent"] == "#aabbcc"
        assert saved["toolkits"] == {"font": "Example Sans", "fontSize": 12, "qt": False}
        assert saved["wallpapers"] == original["wallpapers"]
        editor.click("Удалить профиль")
        editor.click("Подтвердить удаление")
        editor.expect(profileNames=[], accent="#aabbcc")
        editor.click("Отмена")
        editor.expect(profileNames=["Вечер"])
        editor.click("Удалить профиль")
        editor.click("Подтвердить удаление")
        editor.click("Применить")
        editor.expect(writable=True, dirty=False, selectedProfile="", profileNames=[])
        assert json.loads(desktop.settings.read_text())["palette"]["accent"] == "#aabbcc"


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires toolkit Lua validation")
def test_switch_personal_profiles_and_preserve_local_changes(desktop: Desktop) -> None:
    desktop.settings.with_name("theme.json").write_text('{"accent":"#abcdef"}')
    with desktop.run() as editor:
        editor.call("change", '{"theme":"user","toolkits":{"icons":"Example"}}')
        editor.expect(accent="#abcdef")
        assert editor.call("enterName", "First") == "true"
        editor.click("Save as new profile")
        editor.call("color", "#123456")
        editor.call("change", '{"panel":{"edge":"bottom"},"toolkits":{"qt":true}}')
        assert editor.call("enterName", "Second") == "true"
        editor.click("Save as new profile")
        editor.expect(profileNames=["First", "Second"])
        editor.select("Appearance profile", 2)
        editor.expect(panel={}, accent="#abcdef")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert json.loads(desktop.settings.read_text())["toolkits"] == {"icons": "Example", "qt": True}

    with desktop.run() as editor:
        assert editor.call("hasText", "Profile: First") == "true"
        editor.select("Appearance profile", 3)
        editor.expect(panel={"edge": "bottom"}, accent="#123456")
        editor.call("color", "#ffcc88")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
    with desktop.run() as editor:
        assert editor.call("hasText", "Profile: Second (modified)") == "true"
        editor.select("Appearance profile", 3)
        editor.expect(accent="#123456")
        editor.click("Cancel")
        editor.expect(accent="#ffcc88", dirty=False)


def test_portable_profile_across_desktops(desktop: Desktop) -> None:
    path = desktop.config.parent / "Мой профиль #1.json"
    with desktop.run() as editor:
        editor.call("change", json.dumps({
            "panel": {"edge": "bottom", "indicator": "dots"},
            "wallpapers": {"Source-1": {"path": "/home/source/private.jpg", "fit": "tile"}},
            "toolkits": {"font": "Source Sans 123", "fontSize": 20, "icons": "Source Icons",
                         "cursorEnabled": True, "cursor": "Source Cursor", "cursorSize": 48, "gtk": True},
            "sync": {"kitty": True}, "behavior": {"layout": "master", "followMouse": 0},
            "extra": "private", "clipboard": {"exclude": "private"},
        }))
        editor.call("color", "#123456")
        editor.call("enterName", "Вечер")
        editor.click("Save as new profile")
        editor.call("color", "#334455")
        editor.call("profileFile", "export", path.as_uri())
        editor.expect(transferMessage="Profile exported.", dirty=True)
        assert not desktop.settings.exists()
        assert not (desktop.config / "kitty/lunar-colors.conf").exists()
    data = json.loads(path.read_text())
    assert data["format"] == "lunar-appearance" and data["version"] == 1
    assert data["name"] == "Вечер" and data["settings"]["palette"]["accent"] == "#334455"
    assert "private" not in path.read_text() and "Source-1" not in path.read_text()
    assert "gtk" not in data["settings"]["toolkits"] and "behavior" not in data["settings"]

    with tempfile.TemporaryDirectory() as home:
        target = Desktop(Path(home))
        target.env["XDG_DATA_DIRS"] = home
        initial = {
            "language": "ru_RU", "extra": "keep", "sync": {"kitty": True},
            "wallpapers": {"Target-2": {"path": "/offline/different.png", "fit": "cover"}},
            "toolkits": {"font": "Local Sans", "fontSize": 10, "icons": "Local Icons", "qt": False,
                         "cursor": "Local Cursor", "cursorEnabled": False, "cursorSize": 24},
        }
        target.settings.write_text(json.dumps(initial))
        kitty = target.config / "kitty/lunar-colors.conf"
        with target.run("receiver") as shell, target.run() as editor:
            editor.call("resize", "360")
            editor.call("profileFile", "import", path.as_uri())
            editor.expect(importName="Вечер", dirty=False)
            warning = ("Недоступные ресурсы: Source Sans 123, Source Icons, Source Cursor. "
                       "Для них сохранятся местные настройки.")
            assert editor.call("hasText", warning) == "true"
            editor.click("Предпросмотр")
            shell.expect(theme="user", accent="#334455", panel={"edge": "bottom", "indicator": "dots"})
            assert not kitty.exists() and json.loads(target.settings.read_text()) == initial
            editor.click("Отмена")
            shell.expect(theme="dark", writable=True)
            editor.expect(profileNames=[])
            editor.call("profileFile", "import", path.as_uri())
            editor.expect(importName="Вечер")
            editor.click("Предпросмотр")
            editor.click("Применить")
            editor.expect(writable=True, dirty=False, selectedProfile="user:Вечер")
            assert initial.items() <= json.loads(target.settings.read_text()).items()
            assert "#334455" in kitty.read_text()

        with target.run() as editor:
            editor.expect(profileNames=["Вечер"], accent="#334455")
            editor.call("profileFile", "import", path.as_uri())
            editor.expect(importName="Вечер (2)")
            editor.click("Предпросмотр")
            editor.expect(profileNames=["Вечер", "Вечер (2)"])
            editor.call("close")
            editor.process.wait(timeout=3)
            assert len(json.loads(target.settings.read_text())["appearanceProfiles"]["items"]) == 1


def test_import_available_assets_and_inactive_windows(desktop: Desktop) -> None:
    icons = desktop.config.parent / ".local/share/icons/Lunar Test"
    icons.mkdir(parents=True)
    (icons / "index.theme").write_text("[Icon Theme]\nDirectories=apps\n")
    style = {
        "enabled": False, "border": 2, "gapsIn": 4, "gapsOut": 12, "rounding": 9,
        "activeOpacity": 95, "inactiveOpacity": 70, "shadow": True, "shadowRange": 6,
        "blur": True, "blurSize": 5, "blurPasses": 3,
    }
    path = desktop.config.parent / "available.json"
    settings = {"theme": "light", "panel": {}, "animations": {}, "notifications": {},
                "hyprland": style, "toolkits": {"icons": "Lunar Test"}}
    path.write_text(json.dumps({"format": "lunar-appearance", "version": 1,
                                "name": "Available", "settings": settings}))
    with desktop.run() as editor:
        editor.call("profileFile", "import", path.as_uri())
        editor.expect(importName="Available")
        editor.click("Preview profile")
        editor.expect(theme="light", hyprlandEnabled=False)
        assert editor.call("hasText", "Profile: Available") == "true"
        editor.click("Apply")
        editor.expect(dirty=False, writable=True)
        saved = json.loads(desktop.settings.read_text())
        assert saved["toolkits"] == settings["toolkits"]
        assert saved["hyprland"] == style
        assert not desktop.settings.with_name("appearance.lua").exists()


def test_profile_file_errors_leave_draft_intact(desktop: Desktop) -> None:
    path = desktop.config.parent / "example.json"
    path.write_text('{"keep": 42}')
    with desktop.run() as editor:
        editor.call("color", "#c0ffee")
        editor.call("profileFile", "export", path.as_uri())
        editor.expect(transferMessage="This file is protected. Choose another filename.")
        assert path.read_text() == '{"keep": 42}'
        editor.call("profileFile", "import", path.as_uri())
        editor.expect(transferMessage="Invalid profile. Check the name, format and settings.", importName="")
        path.write_text('{"format":"lunar-appearance","version":2,"name":"X","settings":{}}')
        editor.call("profileFile", "import", path.as_uri())
        editor.expect(transferMessage="Unsupported profile version.", dirty=True, accent="#c0ffee")
        path.unlink()
        editor.call("profileFile", "export", path.as_uri())
        editor.expect(transferMessage="Profile exported.")
        editor.call("profileFile", "import", path.as_uri())
        editor.expect(importName="Lunar")
        editor.click("Dismiss")
        editor.expect(importName="", dirty=True, profileNames=[], accent="#c0ffee")
        assert not desktop.settings.exists()


def test_unknown_profile_version_preserved(desktop: Desktop) -> None:
    future = {"version": 2, "items": [], "extra": 42}
    desktop.settings.write_text(json.dumps({"appearanceProfiles": future}))
    with desktop.run() as editor:
        assert editor.call("hasText", "Unsupported profile collection. Check settings.json.") == "true"
        assert editor.call("select", "Appearance profile", "0") == "false"
        editor.call("color", "#123456")
        editor.click("Apply")
        editor.expect(writable=True, dirty=False)
        assert json.loads(desktop.settings.read_text())["appearanceProfiles"] == future


def test_profile_close_and_conflict(desktop: Desktop) -> None:
    with desktop.run() as editor:
        editor.select("Appearance profile", 1)
        editor.call("close")
        editor.process.wait(timeout=3)
        assert not desktop.settings.exists()
    with desktop.run() as editor:
        editor.select("Appearance profile", 1)
        desktop.settings.write_text('{"extra":42}')
        editor.expect(conflict=True, writable=False)
        editor.call("apply")
        editor.click("Cancel")
        editor.expect(dirty=False, selectedProfile="", theme="dark")
        assert json.loads(desktop.settings.read_text()) == {"extra": 42}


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


@pytest.mark.skipif(not shutil.which("cliphist"), reason="requires cliphist")
def test_clipboard_rules_and_confirmation(desktop: Desktop) -> None:
    helper = desktop.config.parent / ".local/bin/lunar-clipboard"
    helper.parent.mkdir(parents=True)
    shutil.copy(ROOT / "hypr/.local/bin/lunar-clipboard", helper)
    for i in range(3):
        subprocess.run(["cliphist", "store"], input=str(i).encode(), env=desktop.env, check=True)
    rules = desktop.settings.with_name("clipboard.json")
    with desktop.run() as editor:
        editor.expect(hasClipboard=True)
        editor.call("resize", "360")
        editor.call("color", "#123456")
        editor.select("Settings", 10)
        editor.expect(clipboardReady=True)
        assert editor.call("hasText", "Stored entries: 3") == "true"
        assert editor.call("editField", "Maximum entries (1–10,000)", "1") == "true"
        assert editor.call("editField", "Excluded phrases", "пример\nSample") == "true"
        editor.click("Exclude images")
        editor.click("Show images in a separate tab")
        editor.click("Use static dots for reduced motion")
        editor.click("Mask sensitive previews")
        editor.click("Save rules")
        editor.expect(clipboardReady=True, dirty=True)
        saved = json.loads(rules.read_text())
        assert saved["separateImages"] and saved["reducedMotion"] and not saved["maskSensitive"]
        assert saved["limit"] == 1 and saved["excludeImages"] and saved["patterns"] == ["пример", "Sample"]
        editor.click("Review removal")
        assert editor.call("hasText", "Permanently delete the oldest entries (2)? This cannot be undone.") == "true"
        editor.click("Cancel")
        assert len(subprocess.check_output(["cliphist", "list"], env=desktop.env).splitlines()) == 3
        editor.click("Review removal")
        editor.click("Confirm deletion")
        editor.expect(clipboardReady=True)
        assert editor.call("hasText", "Stored entries: 1") == "true"
        assert not desktop.settings.exists()
        editor.call("resize", "1080")
        editor.call("change", '{"language":"ru_RU"}')
        editor.click("Сбросить правила")
        editor.click("Сохранить правила")
        editor.expect(clipboardReady=True, dirty=True, accent="#123456")
        assert json.loads(rules.read_text())["limit"] == 50
        assert editor.call("hasText", "Записей в истории: 1") == "true"
        editor.click("Палитра")
        editor.click("Отмена")
        editor.expect(dirty=False)
        assert not desktop.settings.exists()


@pytest.fixture
def history_view(desktop: Desktop) -> Desktop:
    if not shutil.which("cliphist"):
        pytest.skip("requires cliphist")
    helper = desktop.config.parent / ".local/bin/lunar-clipboard"
    helper.parent.mkdir(parents=True)
    shutil.copy(ROOT / "hypr/.local/bin/lunar-clipboard", helper)
    desktop.env["PATH"] = f"{helper.parent}:/usr/bin"
    copier = helper.with_name("wl-copy")
    copier.write_text('#!/bin/sh\ncat > "$HOME/copied"\n')
    copier.chmod(0o755)
    shutil.copy(ROOT / "tests/qml/clipboard.qml", desktop.app)
    page = desktop.app / "bar/ClipboardHistory.qml"
    aliases = ("viewport", "search", "sort", "type", "sensitivity", "date", "action")
    page.write_text(page.read_text().replace("id: view\n", "id: view\n" + "".join(
        f"    property alias test{name.capitalize()}: {name}\n" for name in aliases
    )))
    return desktop


@pytest.mark.parametrize("language", ["en_US", "ru_RU"])
def test_clipboard_menu_dismissal(history_view: Desktop, language: str) -> None:
    desktop = history_view
    desktop.settings.write_text(json.dumps({"language": language}))
    subprocess.run(["cliphist", "store"], input=b"password: synthetic-hidden", env=desktop.env, check=True)
    with desktop.run("clipboard") as popup:
        popup.call("filter", "date", "1")
        popup.expect(ids=["1"], revealed="")
        popup.call("toggleSort")
        popup.expect(menu=True)
        assert popup.call("dismissOnTile") == "true"
        popup.expect(menu=False, closed=False, actionStarted=False, revealed="")
        popup.call("toggleSort")
        popup.expect(menu=True)
        popup.call("key", "Escape")
        popup.expect(menu=False, closed=False, actionStarted=False, revealed="")
        popup.call("filter", "sensitivity", "2")
        popup.expect(ids=["1"], truncated=False)
        popup.call("clickTile", "0")
        popup.expect(actionStarted=True, revealed="1")
        assert not (desktop.config.parent / "copied").exists()


@pytest.mark.parametrize("language", ["en_US", "ru_RU"])
def test_clipboard_hidden_keyboard_and_filters(history_view: Desktop, language: str) -> None:
    desktop = history_view
    desktop.settings.write_text(json.dumps({"language": language}))
    copied = desktop.config.parent / "copied"
    secret = b"password: synthetic-hidden"
    for data in (b"example", secret):
        subprocess.run(["cliphist", "store"], input=data, env=desktop.env, check=True)
    with desktop.run("clipboard") as popup:
        popup.expect(ids=["2", "1"], revealed="", error="", columns=2)
        popup.call("filter", "search", "synthetic-hidden")
        popup.expect(ids=[])
        popup.call("filter", "search", "")
        popup.call("key", "Down")
        popup.expect(current=1)
        popup.call("key", "Up")
        popup.call("key", "Return")
        popup.expect(revealed="2")
        assert not copied.exists()
        popup.call("filter", "sort", "1")
        popup.expect(ids=["1", "2"], revealed="")
        popup.call("filter", "sensitivity", "2")
        popup.expect(ids=["2"])
        popup.call("clickTile", "0")
        popup.expect(revealed="2")
        assert not copied.exists()
        popup.call("clickTile", "0")
        popup.expect(closed=True)
        assert copied.read_bytes() == secret and "synthetic-hidden" not in popup.log.read_text()
    with desktop.run("clipboard") as popup:
        popup.expect(revealed="")
        popup.call("filter", "sensitivity", "1")
        popup.call("key", "Return")
        popup.expect(closed=True)
        assert copied.read_bytes() == b"example"


def test_clipboard_tabs_and_original_image(history_view: Desktop) -> None:
    pytest.importorskip("PIL")
    desktop = history_view
    image = solid_wallpaper(desktop, "clipboard.png", b"\x00\xee\x99\xff").read_bytes()
    state = json.loads(subprocess.check_output(["lunar-clipboard", "status"], env=desktop.env))
    state["settings"]["separateImages"] = True
    subprocess.run(["lunar-clipboard", "save"], input=json.dumps(state).encode(), env=desktop.env, check=True,
                   capture_output=True)
    subprocess.run(["cliphist", "store"], input=b"token=synthetic", env=desktop.env, check=True)
    subprocess.run(["lunar-clipboard", "store", "image"], input=image, env=desktop.env, check=True)
    with desktop.run("clipboard") as popup:
        popup.expect(ids=["1"], previews=[])
        popup.call("key", "Return")
        popup.expect(revealed="1")
        popup.call("filter", "tab", "images")
        popup.expect(ids=["2"], revealed="", previews=["2"], headings=["Today"])
        popup.call("filter", "tab", "text")
        popup.expect(ids=["1"], revealed="", previews=[])
        popup.call("filter", "tab", "images")
        popup.call("key", "Return")
        popup.expect(closed=True)
        assert (desktop.config.parent / "copied").read_bytes() == image


def test_clipboard_scrolling_and_dates(history_view: Desktop) -> None:
    desktop = history_view
    for i in range(35):
        subprocess.run(["cliphist", "store"], input=f"entry {i}".encode(), env=desktop.env, check=True)
    subprocess.run(["cliphist", "store"], input=b"token=hidden", env=desktop.env, check=True)
    subprocess.run(["lunar-clipboard", "store", "text"], input=b"today", env=desktop.env, check=True)
    with desktop.run("clipboard") as popup:
        assert json.loads(popup.call("midnight")) == [[-1, 23, 22, -1], [0, -1, -1]]
        popup.expect(columns=3, headings=["Today", "Unknown date"])
        popup.call("filter", "date", "1")
        popup.expect(ids=["37"])
        popup.call("filter", "date", "2")
        popup.expect(headings=["Unknown date"])
        popup.call("filter", "width", "350")
        popup.expect(columns=1)
        popup.call("key", "Return")
        popup.expect(revealed="36")
        popup.call("filter", "scroll", "1800")
        popup.expect(revealed="")
        popup.call("filter", "scroll", "0")
        popup.call("key", "Return")
        popup.expect(revealed="36", closed=False)
        popup.call("filter", "type", "2")
        popup.expect(ids=[], revealed="")
        popup.call("key", "Escape")
        popup.expect(closed=True)
        assert not (desktop.config.parent / "copied").exists()


def solid_wallpaper(desktop: Desktop, name: str, rgba: bytes) -> Path:
    """Make an RGBA PNG with no dependency on an image library."""
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    path = desktop.config.parent / "Pictures/Wallpapers" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    header = struct.pack(">II5B", 32, 32, 8, 6, 0, 0, 0)
    pixels = zlib.compress((b"\0" + rgba * 32) * 32)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", pixels) + chunk(b"IEND", b""))
    return path


@pytest.mark.parametrize(("theme", "pixel"), [("dark", "ff3500ff"), ("light", "002affff"), ("dark", "888888ff")])
def test_wallpaper_palette(desktop: Desktop, theme: str, pixel: str) -> None:
    def luminance(color: str) -> float:
        rgb = [v / 255 for v in bytes.fromhex(color[1:])]
        linear = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in rgb]
        return sum(v * weight for v, weight in zip(linear, (0.2126, 0.7152, 0.0722))) + 0.05

    image = solid_wallpaper(desktop, "Цвет 1.png", bytes.fromhex(pixel))
    original = json.dumps({"theme": theme, "extra": 42})
    desktop.settings.write_text(original)
    native = desktop.config / "lunar/hyprpaper.conf"
    with desktop.run("receiver") as shell, desktop.run() as editor:
        editor.call("resize", "1080")
        editor.click("Wallpapers")
        editor.expect(images=1, canGenerate=False)
        editor.click(image.name)
        editor.expect(canGenerate=True)
        editor.click("Generate palette")
        editor.expect(theme="user", dirty=True)
        assert editor.call("hasText", "CUSTOM PALETTE") == "true"
        colors = json.loads(editor.call("state"))["colors"]
        shell.expect(theme="user", colors=colors)
        assert len(colors) == 10 and all(c.startswith("#") and len(c) == 7 for c in colors.values())
        assert (luminance(colors["background"]) < 0.5) == (theme == "dark")
        for base in ("background", "surface", "control"):
            for role in ("text", "muted", "accent", "success", "warning", "error"):
                ratio = luminance(colors[role]) / luminance(colors[base])
                assert max(ratio, 1 / ratio) >= 4.5, (base, role, colors)
        red, green, blue = bytes.fromhex(colors["accent"][1:])
        if pixel.startswith("ff"):
            assert red > green > blue
        elif pixel.startswith("00"):
            assert blue > green > red
        else:
            assert red == green == blue
        assert desktop.settings.read_text() == original and not native.exists()
        editor.click("Cancel")
        shell.expect(theme=theme, writable=True)
        assert desktop.settings.read_text() == original and not native.exists()

        editor.call("resize", "360")
        editor.call("change", '{"language":"ru_RU"}')
        editor.select("Настройки", 4)
        editor.click(image.name)
        editor.expect(canGenerate=True)
        editor.click("Создать палитру")
        editor.expect(colors=colors, theme="user")
        editor.call("color", "#abc123")
        editor.click("Применить")
        editor.expect(dirty=False, writable=True)
        saved = json.loads(desktop.settings.read_text())
        assert saved["palette"] == colors | {"accent": "#abc123"}
        assert saved["extra"] == 42 and saved["wallpapers"][""]["path"] == str(image)
        assert native.exists()


def test_empty_wallpaper_palette_preserves_draft(desktop: Desktop) -> None:
    image = solid_wallpaper(desktop, "Transparent.png", bytes(4))
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.call("color", "#778899")
        editor.click("Wallpapers")
        editor.expect(images=1)
        editor.click(image.name)
        editor.expect(canGenerate=True)
        editor.click("Generate palette")
        editor.expect(canGenerate=True, accent="#778899", dirty=True)
        assert editor.call("hasText", "Could not extract colors. Try another image.") == "true"
        editor.click("Cancel")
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
        generated = fragment.read_text()
        assert "shadow = { enabled = true" in generated
        assert "active_opacity = 1.00" in generated
        assert "inactive_opacity = 0.90" in generated
        assert "blur = { enabled = false, size = 11, passes = 3 }" in generated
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


def test_vpn_absent_and_invalid_route(desktop: Desktop) -> None:
    desktop.env["LUNAR_SETTINGS_VPN"] = "security"
    with desktop.run() as editor:
        editor.call("resize", "1080")
        editor.expect(vpnSection="", vpnReady=False)
        assert editor.call("click", "VPN") == "false"
        result = subprocess.run([ROOT / "quickshell/.local/bin/lunar-settings", "vpn", "invalid"],
                                env=desktop.env, timeout=4)
        assert result.returncode == 2


def test_spark_motion(desktop: Desktop) -> None:
    (desktop.app / "spark.qml").write_text("""
import QtQuick
import Quickshell
import Quickshell.Io
import "components"
ShellRoot {
    Window {
        width: 420; height: 100; visible: true
        Spark {
            id: chart
            anchors.fill: parent
            values: Array.from({length: 60}, (_, i) => i % 2 ? 10 : 80)
            values2: [20, 40, 30]
        }
    }
    IpcHandler {
        target: "probe"
        function state(): string {
            return JSON.stringify({ready: chart.drawing, moving: chart.progress > 0 && chart.progress < 1,
                done: chart.progress === 1, revealing: chart.reveal > 0 && chart.reveal < 1})
        }
        function tick(): void { chart.values = chart.values.concat([70]) }
        function toggle(): void { chart.live = !chart.live }
    }
}
""")
    with desktop.run("spark") as chart:
        chart.call("tick")
        chart.expect(moving=True)
        chart.expect(done=True)
        chart.call("toggle")
        chart.call("tick")
        chart.expect(ready=False, done=True)
        chart.call("toggle")
        chart.expect(revealing=True)
    assert "Error:" not in chart.log.read_text()


def test_vpn_diagnostics_read_failures(desktop: Desktop) -> None:
    """Keep independent diagnostic results usable when another command fails."""
    home = desktop.config.parent
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    desktop.env.update(PATH=f"{bin_dir}:{desktop.env['PATH']}", LUNAR_SETTINGS_VPN="diagnostics")
    shutil.copy(ROOT / "vpn/.local/bin/vpn-bypass", bin_dir)
    for name, body in {
        "systemctl": "echo inactive",
        "xray-servers": """case "$1" in
    list) if test -f "$HOME/locked"; then echo 'keyring locked' >&2; exit 1; fi
          echo '{"profiles":[],"tun":"test0"}' ;;
    lock) echo off ;;
    diagnostics) cat "$HOME/diagnostics" ;;
    *) exit 1 ;;
esac""",
    }.items():
        command = bin_dir / name
        command.write_text("#!/bin/sh\n" + body + "\n")
        command.chmod(0o700)

    rules = home / ".config/vpn-bypass"
    rules.mkdir(parents=True)
    (rules / "ips.txt").write_text("192.0.2.1\n# comment\n")
    (rules / "domains.txt").mkdir()  # Fail after emitting the first rule.
    diagnostics = home / "diagnostics"
    with desktop.run() as editor:
        editor.expect(vpnSection="diagnostics", vpnReady=True, vpnBypassState="failed", vpnRules=0)
        assert editor.call("hasText", "Configured tunnel · test0 · Status unavailable") == "true"
        assert editor.call("hasText", "Could not read saved bypass rules.") == "true"
        assert editor.call("hasText", "No saved bypass rules") == "false"
        assert editor.call("hasText", "Saved bypass rules · 0") == "false"

        (rules / "domains.txt").rmdir()
        (home / "locked").touch()
        diagnostics.write_text('{"tun":"test1","tunPresent":true}')
        editor.click("Refresh")
        editor.expect(vpnReady=False, vpnTunPresent=True, vpnBypassState="ready", vpnRules=1)
        assert editor.call("hasText", "Configured tunnel · test1 · Interface present") == "true"
        assert editor.call("hasText", "Could not read saved bypass rules.") == "false"

        (rules / "ips.txt").unlink()
        (home / "locked").unlink()
        diagnostics.write_text('{"tun":"test0","tunPresent":false}')
        editor.click("Refresh")
        editor.expect(vpnReady=True, vpnTunPresent=False, vpnBypassState="ready", vpnRules=0)
        assert editor.call("hasText", "Configured tunnel · test0 · Interface absent") == "true"
        assert editor.call("hasText", "No saved bypass rules") == "true"

        diagnostics.write_text('{"tun":"test0"}')
        editor.click("Refresh")
        editor.expect(vpnTunPresent=None)
        assert editor.call("hasText", "Configured tunnel · test0 · Status unavailable") == "true"


def test_vpn_controls_offscreen(desktop: Desktop) -> None:
    """Run the compact client and the real settings editor with private commands."""
    home = desktop.config.parent
    bin_dir = home / ".local/bin"
    bin_dir.mkdir(parents=True)
    desktop.env.update(PATH=f"{bin_dir}:{desktop.env['PATH']}")
    apps = home / "data/applications"
    apps.mkdir(parents=True)
    desktop.env.update(XDG_DATA_HOME=str(apps.parent), XDG_DATA_DIRS=str(home / "empty"))
    for name, launch in (("Hidden", "hidden\nNoDisplay=true"), ("Terminal", "term\nTerminal=true"),
                         ("Bad", 'player "two words"'), ("Player", "player --new %U")):
        (apps / f"{name}.desktop").write_text(f"[Desktop Entry]\nType=Application\nName={name}\nExec={launch}\n")
    desktop.env.update(XDG_STATE_HOME=str(home / "state"))
    for name in ("vpn-bypass", "systemctl", "xray-servers"):
        command = bin_dir / name
        command.write_text("""#!/usr/bin/env python
import json, os, sys, time
from pathlib import Path
home = Path.home()
name = Path(sys.argv[0]).name
args = sys.argv[1:]
if name == 'systemctl':
    print('inactive' if (home / 'stopped').exists() else 'active')
elif name == 'vpn-bypass':
    if args[0] == 'add':
        (home / 'added').write_text(args[1])
    elif args[0] == 'add-app':
        (home / 'launcher').write_text(args[1])
    else:
        print('domain\\texample.org')
elif name == 'xray-servers':
    if args[0] == 'traffic':
        import xray_core as core
        if args[1] == 'watch':
            def counters(self):
                count = int(time.monotonic() * 1000)
                return (1, count, 2 * count)
            core._Traffic.counters = counters
            core.watch_traffic()
        else:
            core.traffic_history(args[1])
    elif args[0] == 'list':
        nodes = [
            {'id': 'n-111111111111', 'name': '🇩🇪 Karlsruhe', 'host': '192.0.2.1',
             'port': 443, 'transport': 'tcp', 'security': 'reality', 'kind': 'uri'},
            {'id': 'n-222222222222', 'name': '🇩🇪 Karlsruhe', 'host': '192.0.2.2',
             'port': 2113, 'transport': 'xhttp', 'security': 'reality', 'kind': 'uri'},
            {'id': 'n-333333333333', 'name': '🇩🇪 Berlin', 'host': '192.0.2.3',
             'port': 443, 'transport': 'tcp', 'security': 'reality', 'kind': 'uri'},
        ]
        nodes[2]['favorite'] = (home / 'pinned').exists()
        profiles = [{'id': 'sub-test', 'name': 'Test', 'kind': 'subscription',
                     'nodes': nodes, 'lastError': None}]
        if (home / 'quotas').exists():
            profiles[0]['userInfo'] = {'used': 173400000000, 'total': 250000000000,
                                       'remaining': 76600000000, 'upload': 30600000000,
                                       'download': 142800000000, 'expire': 1956528000,
                                       'reset': 1893456000}
            profiles.insert(0, {'id': 'other', 'name': 'Second', 'kind': 'subscription',
                                'nodes': [], 'lastError': 'Refresh failed',
                                'userInfo': {'upload': 0, 'download': 123,
                                             'total': 0, 'expire': 0}})
        print(json.dumps({'profiles': profiles,
                          'active': {'profile': 'sub-test', 'node': (home / 'current').read_text()
                                     if (home / 'current').exists() else nodes[0]['id']}, 'tun': 'test0',
                          'interface': {'showEndpoints': not (home / 'hide').exists()},
                          'protected': (home / 'protected').exists()}))
    elif args[0] == 'interface':
        assert args[1:] == ['showEndpoints', 'off']
        (home / 'hide').touch()
    elif args[0] == 'check':
        if (home / 'slow').exists():
            print(json.dumps({'id': 'n-111111111111', 'profile': 'sub-test', 'state': 'ALIVE', 'ms': 10}), flush=True)
            time.sleep(10)
            sys.exit(0)
        for i in [3, 1, 2]:
            item = {'id': 'n-' + str(i)*12, 'profile': 'sub-test', 'state': 'TIMEOUT'}
            if i != 1:
                item.update(state='ALIVE', ms=100-i)
            print(json.dumps(item))
    elif args[0] == 'probe':
        if (home / 'unavailable').exists():
            print('Start Xray before checking the tunnel', file=sys.stderr)
            sys.exit(1)
        if (home / 'fail').exists():
            print(json.dumps({'check': 'failed'}))
            print('Synthetic HTTPS failure', file=sys.stderr)
            sys.exit(1)
    elif args[0] == 'speedtest':
        print(json.dumps({'state': 'OK', 'down_mbps': 123.4, 'up_mbps': 56.7}))
    elif args[0] == 'favorite':
        assert args[1:] == ['sub-test', 'n-333333333333', 'on']
        (home / 'pinned').touch()
    elif args[0] == 'apply':
        with (home / 'applied').open('a') as log:
            log.write(' '.join(args) + '\\n')
        deadline = time.monotonic() + 5
        while (home / 'hold-switch').exists() and time.monotonic() < deadline:
            time.sleep(0.02)
        if (home / 'rollback').exists():
            print(json.dumps({'check': 'failed'}))
            print('Previous Xray configuration restored. Tunnel HTTPS check failed', file=sys.stderr)
            sys.exit(1)
        if (home / 'fail').exists():
            print('Xray validation failed: synthetic detail', file=sys.stderr)
            sys.exit(1)
        (home / 'current').write_text(args[2])
    elif args[0] == 'lock':
        if args[1] == 'on':
            (home / 'locked').touch()
        if args[1] == 'off':
            (home / 'locked').unlink(missing_ok=True)
        print('on' if (home / 'locked').exists() else 'off')
    elif args[0] == 'protect':
        (home / 'protected').touch()
    elif args[0] == 'import-sub':
        assert 'LUNAR_XRAY_STDIN' not in os.environ and args == ['import-sub', '--stdin-name']
        assert sys.stdin.readline().strip() == 'https://test.invalid/sample'
        assert sys.stdin.readline().strip() == 'New subscription'
        (home / 'imported').touch()
    elif args[0] == 'rename':
        assert args == ['rename', 'sub-test']
        (home / 'renamed').write_text(sys.stdin.readline().strip())
    elif args[0] == 'refresh':
        assert args == ['refresh', 'sub-test']
        (home / 'quotas').touch()
    elif args[0] == 'refresh-all':
        import runpy
        import xray_core as core
        core.refresh_all = lambda interval: [
            {'profile': 'sub-ok', 'ok': True},
            {'profile': 'sub-test', 'ok': False, 'error': 'Synthetic HTTP 503'},
        ]
        runpy.run_path(str(home / 'xray-servers'), run_name='__main__')
    elif args[0] == 'diagnostics':
        print(json.dumps({'xrayVersion': 'Xray 25.1.0 test', 'tun': 'test0', 'tunPresent': True}))
    else:
        (home / 'unexpected').touch()
""")
        command.chmod(0o700)
    shutil.copy(ROOT / "vpn/.local/lib/lunar-vpn/xray_core.py", bin_dir)
    shutil.copy(ROOT / "vpn/.local/bin/xray-servers", home)
    profiles = desktop.app / "settings/VpnProfiles.qml"
    profiles.write_text(profiles.read_text().replace(
        "id: link", 'id: link\n            onVisibleChanged: if (visible) text = "https://test.invalid/sample"'
    ).replace("id: label", 'id: label\n            onVisibleChanged: if (visible) text = "New subscription"').replace(
        "text: profile.modelData.name\n", 'text: "Renamed"\n'
    ))
    bypass = desktop.app / "settings/VpnBypass.qml"
    bypass.write_text(bypass.read_text().replace("id: address", 'id: address\n            text: "test.invalid"'))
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
            function hasText(item, text) {
                if (!item.visible) return false
                if (item.text === text) return true
                return item.children.some(child => hasText(child, text))
            }
            return JSON.stringify({ready: vpn.backend.ready, lock: vpn.backend.lockState,
                last: vpn.backend.lastCheck, originalName: hasText(vpn, '🇩🇪 Karlsruhe'),
                originalEndpoint: hasText(vpn, 'VLESS · REALITY · XHTTP · 192.0.2.2:2113'),
                expandedError: hasText(vpn, 'Synthetic HTTPS failure'),
                checked: vpn.checkedCount, favorite: vpn.servers.rows[0]?.kind === 'favorites',
                speed: vpn.speedResult,
                health: vpn.backend.checkState, current: vpn.backend.current?.id,
                status: vpn.backend.connectionStatus,
                detail: vpn.backend.detail,
                trafficLive: vpn.traffic.live,
                trafficGraph: vpn.traffic.history.length > 1,
                trafficTotal: vpn.traffic.downTotal > 0 && vpn.traffic.upTotal > 0,
                samples: vpn.traffic.history.length,
                trafficClock: vpn.traffic.durationText.length === 8 && vpn.traffic.durationText !== "00:00:00",
                room: vpn.servers.height > 200 && vpn.contentHeight === vpn.height,
                busy: vpn.backend.busy, pending: vpn.pending, notice: vpn.backend.notice,
                rows: vpn.servers.rows.map(r => ({kind: r.kind, count: r.count || 0,
                    collapsed: !vpn.servers.expanded[r.key], nodeId: r.node?.id || ''}))})
        }
        function open(): void { vpn.active = true }
        function closePage(): void { vpn.active = false }
        function groupSummary(): string {
            return vpn.servers.groupSummary(vpn.servers.rows.find(row => row.kind === 'group'))
        }
        function testAll(): void { vpn.servers.order = 2; vpn.checkAll() }
        function press(label: string): bool {
            function click(item) {
                if (!item.visible || !item.enabled) return false
                if (item.text === label && typeof item.click === 'function') {
                    item.click()
                    return true
                }
                for (const child of item.children)
                    if (click(child)) return true
                return false
            }
            return click(vpn)
        }
        function search(value: string): void { vpn.servers.query = value }
        function transport(value: string): void { vpn.servers.transport = value }
        function connect(index: int): void { vpn.activateRow(vpn.servers.rows[index]) }
    }
}
""")
    # Exercise the actual shell-owned sampler without starting a bar or host services.
    receiver = desktop.app / "receiver.qml"
    shell = (desktop.app / "shell.qml").read_text()
    collector = shell.split("PreviewServer {}", 1)[1].split("Binding {", 1)[0]
    receiver.write_text("import QtQuick\nimport Quickshell.Io\n" + receiver.read_text().replace(
        "Probe {}", "Probe {}\n" + collector + "\n"))
    with desktop.run("receiver"), desktop.run("vpn", ready=False) as instance:
        instance.expect(ready=False, lock="unknown")
        instance.call("open")
        instance.expect(ready=True, lock="off", room=True, health="")
        instance.expect(trafficLive=True, trafficGraph=True, trafficTotal=True, trafficClock=True)
        samples = json.loads(instance.call("state"))["samples"]
        instance.call("closePage")
        instance.expect(trafficLive=False)
        snapshot = home / "lunar-vpn-traffic.json"
        deadline = time.monotonic() + 4
        while len(json.loads(snapshot.read_text())["down"]) <= samples and time.monotonic() < deadline:
            time.sleep(0.05)
        instance.call("open")
        instance.expect(trafficLive=True, trafficTotal=True)
        assert json.loads(instance.call("state"))["samples"] > samples
        assert not (home / "state/lunar-vpn/traffic.json").exists()
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["kind"] for row in rows] == ["header", "group", "node"]
        assert rows[1]["count"] == 2 and rows[1]["collapsed"]
        assert rows[1]["nodeId"] == "n-111111111111"
        assert instance.call("press", "Refresh subscriptions") == "true"
        instance.expect(notice="SUBSCRIPTIONS · using cached list", detail="sub-test: Synthetic HTTP 503",
                        busy=False, rows=rows)
        assert instance.call("press", "Details") == "true"
        assert instance.call("press", "Hide details") == "true"
        instance.call("connect", "1")
        instance.expect(notice="Tunnel check passed", busy=False, health="passed", detail="")
        assert (home / "applied").read_text().splitlines()[-1] == \
            "apply sub-test n-111111111111 --restart"
        assert instance.call("press", "Expand server group") == "true"
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["kind"] for row in rows] == ["header", "group", "node", "node", "node"]
        assert [row["nodeId"] for row in rows[2:4]] == ["n-111111111111", "n-222222222222"]
        assert rows[1]["collapsed"] is False
        instance.call("connect", "3")
        instance.expect(notice="Tunnel check passed", busy=False, current="n-222222222222", health="passed")
        assert (home / "applied").read_text().splitlines()[-1] == \
            "apply sub-test n-222222222222 --restart"
        instance.call("search", "192.0.2.2")
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["nodeId"] for row in rows] == ["", "n-222222222222"]
        (home / "fail").touch()
        instance.call("search", "Berlin")
        previous = json.loads(instance.call("state"))["last"]
        (home / "hold-switch").touch()
        instance.call("connect", "1")
        instance.expect(busy=True, originalName=True, originalEndpoint=True)
        (home / "hold-switch").unlink()
        instance.expect(notice="VPN operation failed", busy=False, pending=None, current="n-222222222222", health="",
                        detail="Xray validation failed: synthetic detail", last=previous)
        assert instance.call("press", "Details") == "true"
        assert instance.call("press", "Hide details") == "true"
        (home / "rollback").touch()
        assert instance.call("press", "Retry") == "true"
        instance.expect(notice="Switch failed. Previous configuration restored.", busy=False,
                        current="n-222222222222", health="")
        last = json.loads(instance.call("state"))["last"]
        assert last["state"] == "failed" and last["node"] == "n-333333333333"
        (home / "rollback").unlink()
        assert instance.call("press", "Check tunnel") == "true"
        instance.expect(health="failed", expandedError=False)
        assert instance.call("press", "Details") == "true"
        instance.expect(expandedError=True)
        assert instance.call("press", "Hide details") == "true"
        (home / "fail").unlink()
        previous = json.loads(instance.call("state"))["last"]
        (home / "unavailable").touch()
        assert instance.call("press", "Check tunnel") == "true"
        instance.expect(notice="Could not check the tunnel.", health="", last=previous)
        (home / "unavailable").unlink()
        assert instance.call("press", "Check tunnel") == "true"
        instance.expect(health="passed")
        instance.call("search", "no matches")
        instance.expect(rows=[])
        instance.call("search", "")
        assert instance.call("press", "Filters") == "true"
        assert instance.call("press", "Available only") == "true"
        instance.expect(rows=[])
        (home / "slow").touch()
        instance.call("testAll")
        instance.expect(checked=1)
        assert instance.call("press", "Cancel") == "true"
        instance.expect(notice="Check cancelled", checked=1)
        (home / "slow").unlink()
        instance.call("testAll")
        instance.expect(checked=3)
        instance.call("transport", "xhttp")
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["nodeId"] for row in rows] == ["", "n-222222222222"]
        assert instance.call("press", "Clear filters") == "true"
        assert instance.call("groupSummary") == "Servers: 2 · Available: 1"
        rows = json.loads(instance.call("state"))["rows"]
        assert rows[1]["nodeId"] == "n-333333333333"
        instance.call("search", "Berlin")
        assert instance.call("press", "Add to favorites") == "true"
        instance.expect(favorite=True)
        instance.call("search", "")
        assert instance.call("press", "Filters") == "true"
        assert instance.call("press", "Favorites only") == "true"
        rows = json.loads(instance.call("state"))["rows"]
        assert [row["nodeId"] for row in rows] == ["", "n-333333333333"]
        assert instance.call("press", "SPEED") == "true"
        instance.expect(speed={"state": "OK", "down_mbps": 123.4, "up_mbps": 56.7})
        instance.call("closePage")
        instance.expect(health="", trafficLive=False)
        (home / "locked").touch()
        (home / "stopped").touch()
        instance.call("open")
        instance.expect(status="Network blocked", lock="on", health="")
        assert instance.call("press", "Disable") == "true"
        assert (home / "locked").exists()
        assert instance.call("press", "Confirm") == "true"
        instance.expect(lock="off", status="Disconnected")
        (home / "stopped").unlink()

    def navigate(section: str) -> None:
        subprocess.run([ROOT / "quickshell/.local/bin/lunar-settings", "vpn", section],
                       env=desktop.env, check=True, timeout=4)

    desktop.env["LUNAR_SETTINGS_VPN"] = "security"
    with desktop.run() as editor:
        editor.expect(vpnSection="security", vpnReady=True, lock="off")
        editor.call("change", '{"theme":"light"}')
        editor.click("Enable kill switch")
        assert not (home / "locked").exists()
        editor.click("Cancel")
        assert not (home / "locked").exists()
        editor.click("Enable kill switch")
        editor.click("Confirm")
        editor.expect(lock="on", dirty=True)
        editor.click("Encrypt profiles")
        editor.click("Confirm")
        editor.expect(encrypted=True)
        navigate("general")
        editor.click("Show server addresses")
        editor.expect(showEndpoints=False)
        navigate("subscriptions")
        editor.expect(vpnSection="subscriptions", dirty=True)
        assert editor.call("click", "Import") == "false"
        editor.click("Add a connection")
        editor.click("Import")
        editor.expect(vpnNotice="SUBSCRIPTION ADDED")
        assert (home / "imported").exists()
        editor.click("Subscription actions")
        editor.click("Rename")
        editor.expect(vpnNotice="Subscription renamed")
        assert (home / "renamed").read_text() == "Renamed"
        editor.call("resize", "360")
        navigate("bypass")
        editor.expect(vpnSection="bypass")
        editor.click("ADD")
        editor.expect(vpnNotice="Bypass rules updated")
        assert (home / "added").read_text() == "test.invalid"
        editor.click("Installed applications")
        assert editor.call("select", "Choose application", "2") == "false"
        editor.select("Choose application", 1)
        assert not (home / "launcher").exists()
        editor.click("Add application")
        editor.expect(vpnNotice="Bypass rules updated")
        assert (home / "launcher").read_text() == "Player|player --new"
        navigate("diagnostics")
        editor.expect(vpnSection="diagnostics", vpnRules=1, lock="on")
        assert editor.call("hasText", "Saved bypass rules · 1") == "true"
        assert editor.call("hasText", "Bypass rules are blocked while the kill switch is on.") == "true"
        navigate("security")
        editor.click("Disable kill switch")
        editor.click("Confirm")
        editor.expect(lock="off", dirty=True)
        editor.call("change", '{"language":"ru_RU"}')
        editor.call("resize", "1080")
        editor.expect(language="ru_RU")
        editor.click("Диагностика")
        editor.expect(vpnSection="diagnostics", vpnXray="Xray 25.1.0 test", vpnTunPresent=True, vpnRules=1)
        assert editor.call("hasText", "Сохранённые правила обхода · 1") == "true"
        (home / "fail").touch()
        editor.click("Проверить туннель")
        editor.expect(vpnLastCheck="failed")
        editor.click("Подробности")
        assert editor.call("hasText", "Synthetic HTTPS failure") == "true"
        editor.click("Скрыть подробности")
        (home / "fail").unlink()
        editor.click("Проверить туннель")
        editor.expect(vpnLastCheck="passed")
        snapshot.write_text(json.dumps({"time": round(time.time() * 1000), "source": "xray",
                                        "rx": 128, "tx": 64, "down": [0, 128], "up": [0, 64], "ms": 1000}))
        navigate("statistics")
        editor.expect(vpnSection="statistics", dirty=True)
        assert editor.call("hasText", "Статистика недоступна") == "true"
        editor.click("Обновить")
        editor.expect(vpnNotice="SUBSCRIPTIONS UPDATED", vpnProfiles=2)
        assert editor.call("hasText", "Всего за сеанс · 192 Б · Xray Stats API") == "true"
        assert editor.call("hasText", "173,4 ГБ") == "true"
        assert editor.call("hasText", "76,6 ГБ") == "true"
        assert editor.call("hasText", "Сброс лимита") == "true"
        assert editor.call("hasText", "Действует до") == "true"
        editor.call("resize", "360")
        editor.select("Подписка", 0)
        assert editor.call("hasText", "Без ограничений") == "true"
        assert editor.call("hasText", "Бессрочно") == "true"
        assert editor.call("hasText", "—") == "true"
        assert editor.call("hasText", "Сброс лимита") == "false"
        assert editor.call("hasText", "Не удалось обновить подписку. Показаны сохранённые данные.") == "true"
        editor.click("Хранить статистику по дням за 30 дней")
        editor.expect(vpnSaving=True)
        stats = home / "state/lunar-vpn/traffic.json"
        stats.write_text(json.dumps({"days": {
            (date.today() - timedelta(days=i)).isoformat(): {"rx": 1024, "tx": 512, "ms": 1000}
            for i in (0, 6, 7, 29, 30)
        }}))
        editor.expect(vpnDownloaded=1024)
        editor.select("Период статистики", 1)
        editor.expect(vpnDownloaded=2048)
        editor.select("Период статистики", 2)
        editor.expect(vpnDownloaded=4096)
        editor.click("Очистить статистику по дням")
        editor.click("Отмена")
        editor.expect(vpnDownloaded=4096)
        editor.click("Очистить статистику по дням")
        editor.click("Подтвердить")
        editor.expect(vpnDownloaded=0)
        editor.click("Хранить статистику по дням за 30 дней")
        editor.click("Подтвердить")
        editor.expect(vpnSaving=False)
        assert not stats.exists()
        assert not (home / "locked").exists()
        assert not desktop.settings.exists()
    assert not (home / "unexpected").exists()
