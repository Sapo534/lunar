"""Verify personalization in a private XDG tree, without running desktop services."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "quickshell/.config/quickshell/lunar/scripts"
ART = ROOT / "hypr/.config/hypr/wallpaper.jpg"
COLORS = {key: "#123456" for key in
          "background surface control border text muted accent success warning error".split()}
CURVE = {"duration": 345, "x1": 23, "y1": 100, "x2": 32, "y2": 100}
TOOLS = {"gtk": True, "qt": True, "cursorEnabled": True, "cursor": "Sample Cursor",
         "icons": "Sample Icons", "font": "Example Sans", "fontSize": 12, "cursorSize": 32}


@pytest.fixture
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    directory = tmp_path / "xdg config"
    (directory / "lunar").mkdir(parents=True)
    for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_DATA_HOME", "XDG_DATA_DIRS", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(directory))
    return directory


def save(config: Path, draft: dict[str, object], code: int = 0) -> None:
    settings = config / "lunar/settings.json"
    request = {"baseline": settings.read_text() if settings.exists() else None,
               "draft": draft, "colors": COLORS}
    result = subprocess.run(
        [sys.executable, "-B", SCRIPTS / "lunar_apply.py"], input=json.dumps(request),
        text=True, capture_output=True, timeout=15,
    )
    assert result.returncode == code, result.stderr


def test_catalog(config: Path) -> None:
    icons = config.parent / "icons"
    (icons / "Sample Icons").mkdir(parents=True)
    (icons / "Sample Icons/index.theme").write_text("[Icon Theme]\nDirectories=16x16/apps\n")
    (icons / "Sample Cursor/cursors").mkdir(parents=True)
    (icons / "Sample Hyprcursor").mkdir()
    (icons / "Sample Hyprcursor/manifest.hl").write_text("name = Sample Hyprcursor")
    directory = config.parent / "Pictures/Wallpapers"
    directory.mkdir(parents=True)
    image = directory / "Sky at dawn.jpg"
    shutil.copy(ART, image)
    (directory / "notes.txt").write_text("skip")
    data = json.loads(subprocess.check_output([sys.executable, SCRIPTS / "discover.py"]))
    assert data["wallpapers"] == [str(image)]
    assert data["icons"] == ["Sample Icons"]
    assert data["cursors"] == ["Sample Cursor"]
    assert data["hyprcursors"] == ["Sample Hyprcursor"]


def test_wallpaper_outputs(config: Path) -> None:
    image = config.parent / "Sky at dawn.jpg"
    shutil.copy(ART, image)
    outputs = {"": {"path": str(image), "fit": "cover"},
               "Test-1": {"path": str(ART), "fit": "contain"}}
    save(config, {"wallpapers": outputs})
    path = config / "lunar/hyprpaper.conf"
    text = path.read_text()
    assert text.count("wallpaper {") == 2
    assert f"monitor = Test-1\n    path = {ART}\n    fit_mode = contain" in text
    assert f"path = {image}\n    fit_mode = cover" in text
    save(config, {"wallpapers": {}})
    assert not path.exists()
    assert image.read_bytes() == ART.read_bytes()


def test_offline_wallpaper_does_not_block_other_changes(config: Path) -> None:
    image = config.parent / "removable.jpg"
    image.write_text("invalid")
    draft = {"wallpapers": {"": {"path": str(image), "fit": "cover"}}}
    save(config, draft, code=3)
    shutil.copy(ART, image)
    save(config, draft)
    image.unlink()
    save(config, {"language": "ru_RU"})
    assert str(image) in (config / "lunar/hyprpaper.conf").read_text()
    save(config, {"wallpapers": {}})
    assert not (config / "lunar/hyprpaper.conf").exists()


@pytest.mark.parametrize("draft", [
    {"wallpapers": {"bad\nkey": {"path": str(ART), "fit": "cover"}}},
    {"wallpapers": {"": {"path": str(ART), "fit": "bad"}}},
    {"wallpapers": {"": {"path": "/missing wallpaper.jpg", "fit": "tile"}}},
    {"animations": {"windows": CURVE | {"duration": -1}}},
    {"animations": {"windows": CURVE | {"x1": 101}}},
    {"animations": {"invalid": CURVE}},
    {"toolkits": TOOLS | {"font": "X\n[Appearance]"}},
    {"toolkits": TOOLS | {"cursor": 'a"); bad()'}},
    {"toolkits": TOOLS | {"cursorSize": 1000}},
])
def test_invalid_personalization(config: Path, draft: dict[str, object]) -> None:
    save(config, draft, code=3)
    assert not (config / "lunar/settings.json").exists()


@pytest.mark.skipif(not shutil.which("Hyprland"), reason="requires Hyprland with Lua")
def test_toolkits_and_animations(config: Path) -> None:
    personal = config / "gtk-3.0/settings.ini"
    personal.parent.mkdir()
    personal.write_text("[Settings]\n")
    save(config, {"toolkits": TOOLS | {"hyprcursor": "Sample Hyprcursor"},
                  "animations": {"windows": CURVE, "workspaces": CURVE}})
    lua = (config / "lunar/animations.lua").read_text()
    assert 'leaf = "windowsIn"' in lua and 'leaf = "workspacesOut"' in lua
    assert "speed = 3.45" in lua and "0.23, 1.00" in lua
    assert "Example Sans 12" in (config / "lunar/gtk/gtk-3.0/settings.ini").read_text()
    assert "#123456" in (config / "gtk-4.0/gtk.css").read_text()
    assert "Sample Icons" in (config / "qt6ct/qt6ct.conf").read_text()
    assert "Sample Cursor" in (config / "lunar/toolkits.lua").read_text()
    assert "Sample Hyprcursor" in (config / "lunar/toolkits.lua").read_text()
    subprocess.run(["Hyprland", "--verify-config", "-c", ROOT / "hypr/.config/hypr/hyprland.lua"],
                   env={k: os.environ[k] for k in ("PATH", "HOME", "XDG_CONFIG_HOME", "XDG_RUNTIME_DIR")},
                   capture_output=True, check=True, timeout=8)
    save(config, {"toolkits": {}, "animations": {}})
    assert personal.read_text() == "[Settings]\n"
    assert {p for p in config.rglob("*") if p.is_file()} == {
        personal, config / "lunar/settings.json", config / "lunar/.apply.lock",
    }


def test_existing_qt_configuration(config: Path) -> None:
    path = config / "qt6ct/qt6ct.conf"
    path.parent.mkdir()
    path.write_text("[Appearance]\nstyle=Fusion")
    save(config, {"toolkits": TOOLS}, code=3)
    assert path.read_text() == "[Appearance]\nstyle=Fusion"
    assert not (config / "lunar/toolkits.lua").exists()
