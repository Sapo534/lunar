"""Exercise display trials without connecting to a desktop compositor."""

import importlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "quickshell/.config/quickshell/lunar/scripts"
QML_TEST = shutil.which("/usr/lib/qt6/bin/qmltestrunner") or shutil.which("qmltestrunner6")
sys.path.insert(0, str(SCRIPTS))
displays = importlib.import_module("displays")
sys.path.pop(0)


def monitor(name: str, x: int = 0) -> dict:
    return {
        "name": name, "model": "Twin", "make": "Example", "serial": "",
        "width": 1920, "height": 1080, "refreshRate": 59.999,
        "availableModes": ["1920x1080@60.00Hz", "1280x720@60.00Hz", "1920x1080@90.00Hz"],
        "x": x, "y": 0, "scale": 1, "transform": 0, "vrr": False,
        "disabled": False, "mirrorOf": "none", "colorManagementPreset": "srgb",
        "hardwareDetails": {"hdr": True, "vrrCapable": True},
    }


def test_identical_displays_and_capabilities() -> None:
    outputs = displays.normalize([monitor("Test-2", 1920), monitor("Test-1")])
    assert [item["name"] for item in outputs] == ["Test-1", "Test-2"]
    assert outputs[0]["mode"] == "1920x1080@60.00Hz"
    assert outputs[0]["hdrCapable"] and outputs[0]["vrrCapable"]
    assert len(outputs[0]["modes"]) == 3
    assert displays.normalize([monitor("Test-1") | {"serial": "replacement"}])[0]["id"] != outputs[0]["id"]


@pytest.mark.parametrize("patch", [
    {"name": 'X"); invalid()'}, {"mode": "1920x1080@61.00Hz"}, {"mode": "preferred"},
    {"x": True}, {"scale": 0}, {"scale": float("inf")}, {"transform": 8},
    {"hdr": True}, {"vrr": 1}, {"vrr": True}, {"id": "stale"},
])
def test_reject_unsafe_or_unsupported_options(patch: dict) -> None:
    before = displays.normalize([monitor("Test-1") | {"hardwareDetails": {}}])
    with pytest.raises(ValueError):
        displays.render(before, [before[0] | patch])


def test_overlap_and_missing_output() -> None:
    before = displays.normalize([monitor("Test-1"), monitor("Test-2", 1920)])
    for bad in ([], before[:1], [before[0], before[0]], [before[0], before[1] | {"x": 1919}]):
        with pytest.raises(ValueError):
            displays.render(before, bad)
    displays.render(before, [before[0] | {"transform": 1, "scale": 1.5}, before[1] | {"x": 720}])


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Hyprland with Lua")
def test_generated_rules_verify(tmp_path: Path) -> None:
    before = displays.normalize([monitor("Test-1"), monitor("Test-2", 1920)])
    draft = [before[0] | {"x": -720, "transform": 1, "scale": 1.5, "hdr": True, "vrr": 1},
             before[1] | {"x": 0, "mode": "1920x1080@90.00Hz"}]
    source = displays.render(before, draft)
    assert 'position = "-720x0"' in source and 'cm = "hdr"' in source
    assert "bitdepth = 10" in source and "vrr = 1" in source
    assert "1920x1080@90.00" in source
    path = tmp_path / "displays.lua"
    path.write_text(source)
    displays.verify_lua(path)
    path.write_text(displays.automatic(before))
    displays.verify_lua(path)


@pytest.mark.skipif(not QML_TEST, reason="requires Qt 6 Quick Test")
def test_drag_display(tmp_path: Path) -> None:
    settings = tmp_path / "settings"
    settings.mkdir()
    shutil.copy(SCRIPTS.parent / "settings/DisplayMap.qml", settings)
    shutil.copy(ROOT / "tests/qml/tst_DisplayMap.qml", settings)
    # Qt Quick Test does not host Quickshell's service singletons.
    services = tmp_path / "services"
    services.mkdir()
    (services / "qmldir").write_text("singleton Theme 1.0 Theme.qml\n")
    roles = ("surface", "warning", "border", "accentMuted", "control", "accent", "text")
    (services / "Theme.qml").write_text(
        "pragma Singleton\nimport QtQuick\nQtObject {\n"
        + "".join(f'property color {role}: "black"\n' for role in roles) + "}\n"
    )
    subprocess.run([QML_TEST, "-input", settings], check=True, timeout=10, env={
        "HOME": str(tmp_path), "XDG_RUNTIME_DIR": str(tmp_path), "PATH": os.environ["PATH"],
        "XDG_CONFIG_HOME": str(tmp_path / "config"), "XDG_CACHE_HOME": str(tmp_path / "cache"),
        "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "LANG": "C.UTF-8",
    })


@pytest.fixture
def trial(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, dict]:
    directory = tmp_path / "lunar"
    directory.mkdir()
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    before = displays.normalize([monitor("Test-1")])
    state = before.copy()

    def apply(source: str) -> None:
        state[0] = before[0] | {"scale": 2 if "scale = 2" in source else 1}

    monkeypatch.setattr(displays, "query", lambda: state.copy())
    monkeypatch.setattr(displays, "apply", apply)
    monkeypatch.setattr(displays, "verify_lua", lambda path: None)
    return directory / "displays.lua", {"before": before, "layout": [before[0] | {"scale": 2}]}


def test_confirmation_is_required(trial: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch) -> None:
    path, request = trial

    def confirm(*args: object) -> bool:
        assert not path.exists()
        assert displays.query()[0]["scale"] == 2
        return True

    monkeypatch.setattr(displays, "confirm", confirm)
    assert displays.test_layout(request) == 0
    assert "scale = 2" in path.read_text()
    assert displays.query()[0]["scale"] == 2


def test_automatic_layout_requires_confirmation(trial: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch) -> None:
    path, request = trial
    old = displays.render(request["before"], request["before"])
    path.write_text(old)
    request["automatic"] = True
    assert "transform = 0" in displays.automatic(request["before"])
    monkeypatch.setattr(displays, "confirm", lambda *args: False)
    assert displays.test_layout(request) == 2 and path.read_text() == old
    monkeypatch.setattr(displays, "confirm", lambda *args: True)
    assert displays.test_layout(request) == 0 and not path.exists()


def test_external_edit_during_trial(trial: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch) -> None:
    path, request = trial

    def edit(*args: object) -> bool:
        path.write_text("external")
        return True

    monkeypatch.setattr(displays, "confirm", edit)
    assert displays.test_layout(request) == 4
    assert path.read_text() == "external" and displays.query()[0]["scale"] == 1


def test_linked_display_file(trial: tuple[Path, dict]) -> None:
    path, request = trial
    target = path.with_name("personal.lua")
    target.write_text(displays.HEADER)
    path.symlink_to(target)
    with pytest.raises(ValueError):
        displays.test_layout(request)
    assert path.is_symlink() and target.read_text() == displays.HEADER


def test_hotplug_during_confirmation(trial: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch) -> None:
    path, request = trial
    query = displays.query
    new = displays.normalize([monitor("Test-2", 1920)])

    def hotplug(*args: object) -> bool:
        monkeypatch.setattr(displays, "query", lambda: query() + new)
        return True

    monkeypatch.setattr(displays, "confirm", hotplug)
    assert displays.test_layout(request) != 0
    assert not path.exists() and query()[0]["scale"] == 1


def test_failed_persistence_rolls_back(trial: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch) -> None:
    path, request = trial
    monkeypatch.setattr(displays, "confirm", lambda *args: True)
    monkeypatch.setattr(Path, "replace", lambda *args: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        displays.test_layout(request)
    assert not path.exists() and displays.query()[0]["scale"] == 1


def test_reject_unmanaged_file(trial: tuple[Path, dict]) -> None:
    path, request = trial
    path.write_text("personal")
    with pytest.raises(ValueError):
        displays.test_layout(request)
    assert path.read_text() == "personal" and displays.query()[0]["scale"] == 1


def test_watchdog_timeout(trial: tuple[Path, dict], monkeypatch: pytest.MonkeyPatch) -> None:
    path, request = trial
    assert displays.TIMEOUT == 15
    monkeypatch.setattr(displays, "TIMEOUT", 0.1)
    read, write = os.pipe()
    with os.fdopen(read) as reader, os.fdopen(write, "w"):
        monkeypatch.setattr(sys, "stdin", reader)
        started = time.monotonic()
        assert displays.test_layout(request) != 0
        assert 0.09 <= time.monotonic() - started < 2
    assert not path.exists() and displays.query()[0]["scale"] == 1
