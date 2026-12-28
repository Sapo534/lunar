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
def config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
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
    {"hidePanelPopups": 1},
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


def test_wofi_rounds_content_inside_transparent_window() -> None:
    colors = COLORS | {"accent": "#abcdef", "background": "#223344"}
    generated = backend.render({"sync": {"wofi": True}}, colors)["wofi"]
    fallback = (ROOT / "wofi/.config/wofi/style.css").read_text()
    for css in (generated, fallback):
        window = css.split("#window {")[1].split("}")[0]
        panel = css.split("#outer-box {")[1].split("}")[0]
        assert "background: transparent;" in window
        assert "border-radius:" in panel and "border:" in panel
    assert "background: #223344;" in generated
    assert "box-shadow: inset 3px 0 #abcdef;" in generated


PROFILE = {
    "theme": "user", "palette": COLORS, "panel": {"edge": "bottom"}, "hyprland": STYLE,
    "animations": {"fade": {"duration": 250, "x1": 10, "x2": 30, "y1": 90, "y2": 100}},
    "notifications": {"origin": "top-right", "width": 300, "radius": 4, "frame": 1},
    "toolkits": {"font": "Example Sans", "fontSize": 12, "icons": "Example Icons"},
}
COLLECTION = {"version": 1, "selected": "user:Test", "items": [{"name": "Test", "settings": PROFILE}]}
PORTABLE = {"format": "lunar-appearance", "version": 1, "name": "Lunar", "settings": PROFILE}


def test_portable_file_round_trip_and_protected_destinations(config: Path) -> None:
    path = config / "profile.json"
    backend.export_profile(path, "Lunar", PROFILE)
    assert backend.read_profile(path) == PORTABLE
    assert path.stat().st_mode & 0o777 == 0o600
    backend.export_profile(path, "Updated", PROFILE)
    assert backend.read_profile(path)["name"] == "Updated"
    link = config / "link.json"
    link.symlink_to(path)
    with pytest.raises(ValueError):
        backend.read_profile(link)
    with pytest.raises(FileExistsError):
        backend.export_profile(link, "Test", PROFILE)
    assert link.is_symlink() and backend.read_profile(path)["name"] == "Updated"
    settings = config / "lunar/settings.json"
    request = {"action": "export", "path": str(settings), "name": "Test", "settings": PROFILE}
    assert backend.transfer_profile(config, request) == 4
    assert not settings.exists()
    with pytest.raises(ValueError):
        backend.export_profile(path, "Test", PROFILE | {"clipboard": {}})
    assert backend.read_profile(path)["name"] == "Updated"


@pytest.mark.parametrize("change", [
    {"format": "other"}, {"version": 0}, {"version": True}, {"name": "/home/user/theme"},
    {"settings": PROFILE | {"wallpapers": {}}}, {"settings": PROFILE | {"panel": {"edge": "left"}}},
    {"items": []}, {"settings": PROFILE | {"toolkits": {"font": "/local/font"}}},
    {"settings": PROFILE | {"animations": {"fade": {"duration": 100}}}},
])
def test_reject_invalid_portable_profile(config: Path, change: dict[str, object]) -> None:
    path = config / "invalid.json"
    path.write_text(json.dumps(PORTABLE | change))
    with pytest.raises(ValueError):
        backend.read_profile(path)


def test_reject_duplicate_and_oversized_profile(config: Path) -> None:
    path = config / "invalid.json"
    valid = json.dumps(PORTABLE)
    for data in (valid.replace('"edge":', '"edge":"top","edge":'), " " * backend.PROFILE_LIMIT + valid):
        path.write_text(data)
        with pytest.raises(ValueError):
            backend.read_profile(path)


def test_saving_profiles_does_not_activate_snapshots(config: Path) -> None:
    backend.commit(config, None, {"appearanceProfiles": COLLECTION}, COLORS)
    saved = config / "lunar/settings.json"
    assert json.loads(saved.read_text()) == {"appearanceProfiles": COLLECTION}
    assert set(saved.parent.iterdir()) == {saved, saved.parent / ".apply.lock"}
    backend.commit(config, saved.read_text(), {"theme": "light"}, COLORS)
    assert json.loads(saved.read_text())["appearanceProfiles"] == COLLECTION


@pytest.mark.parametrize("change", [
    {"version": 2}, {"version": True}, {"selected": "user:Missing"}, {"items": {}},
    {"items": [{"name": " ", "settings": PROFILE}]},
    {"items": [{"name": "Test", "settings": PROFILE}, {"name": "test", "settings": PROFILE}]},
])
def test_invalid_profile_collection(config: Path, change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        backend.commit(config, None, {"appearanceProfiles": COLLECTION | change}, COLORS)
    assert not (config / "lunar/settings.json").exists()


@pytest.mark.parametrize("change", [
    {"wallpapers": {}}, {"behavior": {}}, {"language": "en_US"}, {"sync": {}},
    {"panel": {"order": []}}, {"panel": {"private": True}},
    {"palette": COLORS | {"accent": "red"}}, {"theme": "light"},
    {"toolkits": {"font": "/local/font"}}, {"toolkits": {"gtk": True}},
    {"hyprland": STYLE | {"enabled": False, "border": 900}},
    {"notifications": {"origin": "left"}}, {"animations": {"fade": {}}},
])
def test_invalid_profile_snapshot(config: Path, change: dict[str, object]) -> None:
    profiles = COLLECTION | {"items": [{"name": "Test", "settings": PROFILE | change}]}
    with pytest.raises(ValueError):
        backend.commit(config, None, {"appearanceProfiles": profiles}, COLORS)
    assert not (config / "lunar/settings.json").exists()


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
    monkeypatch.setattr(backend, "hyprland_command", lambda *args: pytest.fail("Reload before commit"))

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


def test_reload_only_after_changed_window_or_animation_files(
    config: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    saved = config / "lunar/settings.json"
    appearance = config / "lunar/appearance.lua"
    animations = config / "lunar/animations.lua"
    calls = []

    def reload(*args: str) -> bool:
        assert args == ("reload", "config-only")
        settings = json.loads(saved.read_text())
        assert appearance.exists() == bool(settings.get("behavior"))
        assert animations.exists() == bool(settings.get("animations"))
        calls.append(settings)
        return True

    monkeypatch.setattr(backend, "verify_lua", lambda path: None)
    monkeypatch.setattr(backend, "hyprland_command", reload)
    behavior = {"layout": "master", "followMouse": 0}
    curve = {"duration": 345, "x1": 23, "y1": 100, "x2": 32, "y2": 100}
    backend.commit(config, None, {"behavior": behavior, "animations": {"windows": curve}}, COLORS)
    assert len(calls) == 1
    backend.commit(config, saved.read_text(), {"language": "ru_RU", "toolkits": {"gtk": True}}, COLORS)
    assert len(calls) == 1
    backend.commit(config, saved.read_text(), {"animations": {}}, COLORS)
    assert len(calls) == 2
    backend.commit(config, saved.read_text(), {"behavior": {}}, COLORS)
    assert len(calls) == 3


@pytest.mark.parametrize("failure", [FileNotFoundError(), subprocess.TimeoutExpired("hyprctl", 2),
                                     subprocess.CalledProcessError(1, "hyprctl")])
def test_reload_unavailable(monkeypatch: pytest.MonkeyPatch, failure: Exception) -> None:
    def fail(*args: object, **kwargs: object) -> None:
        raise failure

    monkeypatch.setattr(subprocess, "run", fail)
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    assert backend.hyprland_command("reload", "config-only")
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "test")
    assert not backend.hyprland_command("reload", "config-only")


def test_cursor_upgrade_and_combined_failure(config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = config / "lunar/settings.json"
    saved.write_text('{"toolkits":{"cursorEnabled":true,"cursor":"Legacy"}}')
    monkeypatch.setenv("XCURSOR_THEME", "Legacy")
    monkeypatch.setenv("HYPRCURSOR_THEME", "Personal")
    monkeypatch.setenv("HYPRCURSOR_SIZE", "30")
    calls = []

    def reject(*args: str) -> bool:
        calls.append(args)
        return False

    monkeypatch.setattr(backend, "hyprland_command", reject)
    monkeypatch.setattr(backend, "verify_lua", lambda path: None)
    draft = {"toolkits": {}, "hyprland": STYLE}
    assert backend.commit(config, saved.read_text(), draft, COLORS) == 7
    assert calls == [("reload", "config-only"), ("setcursor", "--", "Personal", "30")]
    assert json.loads(saved.read_text()) == draft


def test_cursor_fallback_and_inactive_changes(config: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    saved = config / "lunar/settings.json"
    monkeypatch.delenv("HYPRCURSOR_THEME", raising=False)
    monkeypatch.delenv("XCURSOR_THEME", raising=False)
    monkeypatch.setenv("HYPRCURSOR_SIZE", "24")
    monkeypatch.setenv("XCURSOR_SIZE", "24")
    calls = []

    def record(*args: str) -> bool:
        calls.append(args)
        return True

    monkeypatch.setattr(backend, "hyprland_command", record)
    monkeypatch.setattr(backend, "verify_lua", lambda path: None)
    options = {"cursorEnabled": True, "cursor": "First", "hyprcursor": "Primary"}
    backend.commit(config, None, {"toolkits": options}, COLORS)
    options["cursor"] = "Second"
    backend.commit(config, saved.read_text(), {"toolkits": options}, COLORS)
    options["hyprcursor"] = ""
    backend.commit(config, saved.read_text(), {"toolkits": options}, COLORS)
    backend.commit(config, saved.read_text(), {"toolkits": {}}, COLORS)
    assert calls == [("setcursor", "--", theme, "24") for theme in ("Primary", "Second", "default")]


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
