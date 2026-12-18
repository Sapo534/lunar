"""Exercise validation and rollback independently of Quickshell."""

import importlib
import json
from pathlib import Path
import subprocess
import sys

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "quickshell/.config/quickshell/lunar/scripts"))
backend = importlib.import_module("lunar_apply")
sys.path.pop(0)
COLORS = {key: "#123456" for key in backend.ROLES}
STYLE = {key: high for key, (_, high) in backend.RANGES.items()} | {
    "enabled": True, "shadow": True, "blur": False,
}


@pytest.fixture
def config(tmp_path: Path) -> Path:
    directory = tmp_path / "xdg config"
    (directory / "lunar").mkdir(parents=True)
    return directory


@pytest.mark.parametrize("key,value", [
    ("border", True), ("gapsIn", -1), ("rounding", 2.5), ("blurPasses", 6),
    ("activeOpacity", 0), ("shadow", "true"), ("blurSize", "1}, invalid = {"),
])
def test_invalid_window_option(config: Path, key: str, value: object) -> None:
    with pytest.raises(ValueError):
        backend.commit(config, None, {"hyprland": STYLE | {key: value}}, COLORS)
    assert not (config / "lunar/appearance.lua").exists()
    assert not (config / "lunar/settings.json").exists()


@pytest.mark.parametrize("draft", [
    {"sync": {"kitty": "false"}}, {"theme": "other"}, {"language": 10},
    {"palette": {"accent": "#fff"}}, {"hyprland": []},
    {"panel": {"order": list(backend.WIDGETS[:-1]) + ["center"]}},
    {"panel": {"edge": "side"}}, {"panel": {"indicator": 2}}, {"panel": {"title": False}},
    {"behavior": {"layout": "master", "followMouse": True}},
    {"behavior": {"layout": 'dwindle"}', "followMouse": 0}},
    {"notifications": {"origin": "top-right\n[other]", "width": 300, "radius": 4, "frame": 1}},
    {"notifications": {"origin": "bottom-left", "width": 300, "radius": 33, "frame": 1}},
    {"notifications": {"origin": "top-left", "width": False, "radius": 4, "frame": 1}},
])
def test_invalid_draft(config: Path, draft: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        backend.commit(config, None, draft, COLORS)
    assert not (config / "lunar/settings.json").exists()


def test_invalid_color_cannot_insert_config(config: Path) -> None:
    with pytest.raises(ValueError):
        backend.commit(config, None, {"sync": {"kitty": True}},
                       COLORS | {"accent": "#abcdef\nfont_size 100"})
    assert not (config / "kitty").exists()


def test_unmanaged_and_linked_files_are_preserved(config: Path) -> None:
    target = config / "kitty/lunar-colors.conf"
    target.parent.mkdir()
    target.write_text("# Personal theme")
    draft = {"sync": {"kitty": True}}
    with pytest.raises(ValueError, match="Unmanaged"):
        backend.commit(config, None, draft, COLORS)
    assert target.read_text() == "# Personal theme"
    target.unlink()
    target.symlink_to(config / "missing")
    with pytest.raises(ValueError, match="linked"):
        backend.commit(config, None, draft, COLORS)
    target.unlink()
    target.parent.rmdir()
    target.parent.symlink_to(config / "lunar")
    with pytest.raises(ValueError, match="linked"):
        backend.commit(config, None, draft, COLORS)
    assert not target.exists()


def test_native_verification_failure_preserves_previous_files(
    config: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject(path: Path) -> None:
        assert path.name == "appearance.lua"
        raise subprocess.CalledProcessError(1, "Hyprland")

    monkeypatch.setattr(backend, "verify_lua", reject)
    saved = config / "lunar/settings.json"
    saved.write_text("{}")
    with pytest.raises(subprocess.CalledProcessError):
        backend.commit(config, "{}", {"hyprland": STYLE, "sync": {"wofi": True}}, COLORS)
    assert saved.read_text() == "{}"
    assert not (config / "lunar/appearance.lua").exists()
    assert not (config / "lunar/wofi.css").exists()


def test_racing_edit_during_validation(config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = config / "lunar/settings.json"
    monkeypatch.setattr(backend, "verify_lua", lambda path: saved.write_text('{"extra":42}'))
    with pytest.raises(backend.Conflict):
        backend.commit(config, None, {"hyprland": STYLE}, COLORS)
    assert json.loads(saved.read_text()) == {"extra": 42}
    assert not (config / "lunar/appearance.lua").exists()


def test_rollback_restores_replaced_and_removed_files(
    config: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved = config / "lunar/settings.json"
    kitty = config / "kitty/lunar-colors.conf"
    wofi = config / "lunar/wofi.css"
    dunst = config / "dunst/dunstrc.d/90-lunar.conf"
    backend.commit(config, None, {"sync": {"kitty": True, "wofi": True}}, COLORS)
    before = {path: path.read_bytes() for path in (saved, kitty, wofi)}
    replace = Path.replace

    def fail_last(path: Path, destination: Path) -> Path:
        if destination == saved:
            assert not kitty.exists()
            assert "#abcdef" in wofi.read_text()
            assert dunst.exists()
            raise OSError("Simulated failure")
        return replace(path, destination)

    monkeypatch.setattr(Path, "replace", fail_last)
    with pytest.raises(OSError, match="Simulated failure"):
        backend.commit(config, saved.read_text(), {"sync": {"wofi": True, "dunst": True}},
                       COLORS | {"accent": "#abcdef"})
    assert not dunst.exists()
    for path, content in before.items():
        assert path.read_bytes() == content
