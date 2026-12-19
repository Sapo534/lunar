"""Commit a Lunar draft and its optional desktop configuration fragments."""

from contextlib import ExitStack
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any

import personalization
from personalization import MARKER

ROLES = ("background", "surface", "control", "border", "text", "muted",
         "accent", "success", "warning", "error")
WIDGETS = ("center", "workspaces", "window", "player", "tray", "stats", "clipboard", "volume", "clock")
RANGES = {
    "border": (0, 10), "gapsIn": (0, 30), "gapsOut": (0, 60), "rounding": (0, 40),
    "activeOpacity": (20, 100), "inactiveOpacity": (20, 100),
    "shadowRange": (1, 50), "blurSize": (1, 20), "blurPasses": (1, 5),
}
TARGETS = {
    "hyprland": "lunar/appearance.lua",
    "kitty": "kitty/lunar-colors.conf",
    "wofi": "lunar/wofi.css",
    "dunst": "dunst/dunstrc.d/90-lunar.conf",
    **personalization.TARGETS,
}


class Conflict(Exception):
    """The editor's baseline no longer matches the file on disk."""


class LinkedDirectory(ValueError):
    """Writing under a folded Stow directory could modify the checkout."""


def validate_colors(colors: dict[str, str]) -> None:
    if not isinstance(colors, dict) or not all(
        isinstance(colors.get(key), str) and re.fullmatch(r"#[a-fA-F0-9]{6}", colors[key])
        for key in ROLES
    ):
        raise ValueError("Invalid palette")


def hyprland(style: dict[str, Any], colors: dict[str, str]) -> str:
    for key, (low, high) in RANGES.items():
        value = style.get(key)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"Invalid {key}")
    if not all(type(style.get(key)) is bool for key in ("shadow", "blur")):
        raise ValueError("Invalid effect switch")
    return f"""-- {MARKER}
hl.config({{
    general = {{
        border_size = {style['border']}, gaps_in = {style['gapsIn']}, gaps_out = {style['gapsOut']},
        col = {{ active_border = "rgba({colors['accent'][1:]}ff)", inactive_border = "rgba({colors['border'][1:]}aa)" }},
    }},
    decoration = {{
        rounding = {style['rounding']},
        active_opacity = {style['activeOpacity'] / 100:.2f},
        inactive_opacity = {style['inactiveOpacity'] / 100:.2f},
        shadow = {{ enabled = {str(style['shadow']).lower()}, range = {style['shadowRange']} }},
        blur = {{ enabled = {str(style['blur']).lower()}, size = {style['blurSize']}, passes = {style['blurPasses']} }},
    }},
}})
"""


def validate_panel(panel: dict[str, Any]) -> None:
    if not isinstance(panel, dict):
        raise ValueError("Invalid panel settings")
    order = panel.get("order", list(WIDGETS))
    if (not isinstance(order, list) or len(order) != len(WIDGETS)
            or not all(widget in order for widget in WIDGETS)
            or panel.get("edge", "top") not in ("top", "bottom")
            or panel.get("indicator", "numbers") not in ("numbers", "dots", "names")
            or panel.get("title", "both") not in ("both", "app", "title")):
        raise ValueError("Invalid panel layout")


def window_behavior(options: dict[str, Any]) -> str:
    layout = options.get("layout")
    focus = options.get("followMouse")
    if layout not in ("dwindle", "master") or type(focus) is not int or focus not in (0, 1):
        raise ValueError("Invalid window behavior")
    return f'hl.config({{ general = {{ layout = "{layout}" }}, input = {{ follow_mouse = {focus} }} }})\n'


def notification_style(options: dict[str, Any]) -> str:
    origin = options.get("origin")
    if origin not in ("top-right", "top-left", "bottom-right", "bottom-left"):
        raise ValueError("Invalid notification origin")
    for key, low, high in (("width", 240, 600), ("radius", 0, 32), ("frame", 0, 8)):
        value = options.get(key)
        if type(value) is not int or not low <= value <= high:
            raise ValueError(f"Invalid notification {key}")
    return (f"[global]\norigin = {origin}\nwidth = {options['width']}\n"
            f"corner_radius = {options['radius']}\nframe_width = {options['frame']}\n")


def render(settings: dict[str, Any], colors: dict[str, str]) -> dict[str, str]:
    validate_colors(colors)
    validate_panel(settings.get("panel", {}))
    behavior = settings.get("behavior", {})
    notifications = settings.get("notifications", {})
    if not isinstance(behavior, dict) or not isinstance(notifications, dict):
        raise ValueError("Invalid desktop settings")
    if settings.get("theme", "dark") not in ("light", "dark", "user"):
        raise ValueError("Invalid theme")
    if settings.get("language", "") not in ("", "en_US", "ru_RU"):
        raise ValueError("Invalid language")
    style = settings.get("hyprland", {})
    sync = settings.get("sync", {})
    if not isinstance(style, dict) or type(style.get("enabled", False)) is not bool:
        raise ValueError("Invalid Hyprland settings")
    if not isinstance(sync, dict) or any(type(sync.get(key, False)) is not bool
                                        for key in ("kitty", "wofi", "dunst")):
        raise ValueError("Invalid application selection")
    output = {}
    if style.get("enabled"):
        output["hyprland"] = hyprland(style, colors)
    if behavior:
        output["hyprland"] = output.get("hyprland", f"-- {MARKER}\n") + window_behavior(behavior)
    if sync.get("kitty"):
        output["kitty"] = f"""# {MARKER}
foreground {colors['text']}
background {colors['background']}
cursor {colors['accent']}
selection_foreground {colors['text']}
selection_background {colors['control']}
active_border_color {colors['accent']}
inactive_border_color {colors['border']}
color1 {colors['error']}
color2 {colors['success']}
color3 {colors['warning']}
color4 {colors['accent']}
"""
    if sync.get("wofi"):
        output["wofi"] = f"""/* {MARKER} */
window {{
  background-color: {colors['background']};
  border: 2px solid {colors['border']};
  border-radius: 12px;
  font-family: "JetBrainsMono Nerd Font";
}}
#input, #inner-box, #outer-box {{ margin: 5px; border: none; }}
#input {{ background-color: {colors['control']}; color: {colors['text']}; border-radius: 8px; }}
#text {{ color: {colors['text']}; }}
#entry:selected {{ background-color: {colors['surface']}; border-radius: 8px; }}
#text:selected {{ color: {colors['accent']}; }}
"""
    if notifications or sync.get("dunst"):
        output["dunst"] = f"# {MARKER}\n"
    if notifications:
        output["dunst"] += notification_style(notifications)
    if sync.get("dunst"):
        output["dunst"] += "".join(
            f'[{level}]\nbackground = "{colors["surface"]}"\n'
            f'foreground = "{colors["text"]}"\nframe_color = "{colors[role]}"\n'
            for level, role in (("urgency_low", "muted"), ("urgency_normal", "accent"),
                                ("urgency_critical", "error"))
        )
    return output


def verify_lua(path: Path) -> None:
    # Verify only our fragment, never execute personal hardware.lua or startup code.
    with tempfile.TemporaryDirectory() as home:
        env = dict(HOME=home, XDG_RUNTIME_DIR=home, XDG_CONFIG_HOME=home, XDG_CACHE_HOME=home,
                   PATH=os.environ["PATH"])
        subprocess.run(["Hyprland", "--verify-config", "-c", path], env=env,
                       capture_output=True, check=True, timeout=8)


def read_settings(path: Path) -> str | None:
    # Match FileView text exactly, including CRLF in externally edited files.
    return path.read_bytes().decode("utf-8") if path.exists() else None


def replace_files(changes: dict[Path, str | None], settings: Path, baseline: str | None) -> None:
    """Stage next to each destination. Publish settings.json last, undo on failure."""
    with ExitStack() as cleanup:
        staged = {}
        for path, content in changes.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            stage = Path(cleanup.enter_context(tempfile.TemporaryDirectory(dir=path.parent)))
            if path.exists():
                os.link(path, stage / "old")
            if content is not None:
                new = stage / path.name
                new.write_text(content, encoding="utf-8")
                new.chmod(0o600)
                if path.suffix == ".lua":
                    verify_lua(new)
            staged[path] = stage

        # Native validation may take a while. An external editor doesn't take our lock.
        if read_settings(settings) != baseline:
            raise Conflict
        with ExitStack() as rollback:
            for path, stage in staged.items():
                if changes[path] is None:
                    path.unlink()
                else:
                    (stage / path.name).replace(path)
                old = stage / "old"
                if old.exists():
                    rollback.callback(old.replace, path)
                else:
                    rollback.callback(path.unlink, missing_ok=True)
            rollback.pop_all()


def hyprland_command(*args: str) -> bool:
    """Request a live change only in the current Hyprland session."""
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        return True  # Offline edits take effect at login.
    try:
        result = subprocess.run(["hyprctl", *args], capture_output=True, check=True, timeout=2)
    except (OSError, subprocess.SubprocessError):
        return False
    return result.stdout.strip() == b"ok"


def commit(config: Path, baseline: str | None, draft: dict[str, Any], colors: dict[str, str]) -> int:
    """Raise on save failure; return a warning code for failed live updates."""
    settings = config / "lunar/settings.json"
    if settings.parent.is_symlink() or config.is_symlink():
        raise LinkedDirectory("Refusing linked settings directory")
    if settings.is_symlink() or (settings.exists() and not settings.is_file()):
        raise ValueError("Expected a regular settings file")
    with (settings.parent / ".apply.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = read_settings(settings)
        if current != baseline:
            raise Conflict
        saved = json.loads(current) if current is not None else {}
        if "palette" in draft:
            validate_colors(draft["palette"])
        pending = {**saved, **draft}
        output = render(pending, colors)
        # A wallpaper on an unmounted volume must not block unrelated changes.
        native = pending if "wallpapers" in draft else {**pending, "wallpapers": {}}
        output.update(personalization.render(native, colors, config))
        previous = personalization.targets(saved)
        if "wallpapers" not in draft:
            previous.discard("wallpapers")
        if saved.get("behavior") or (isinstance(saved.get("hyprland"), dict)
                                     and saved["hyprland"].get("enabled") is True):
            previous.add("hyprland")
        if saved.get("notifications"):
            previous.add("dunst")
        if isinstance(saved.get("sync"), dict):
            previous.update(key for key in ("kitty", "wofi", "dunst") if saved["sync"].get(key) is True)
        changes: dict[Path, str | None] = {}
        for key, relative in TARGETS.items():
            path = config / relative
            if key not in output and key not in previous:
                continue
            # A folded Stow directory can point directly into the checkout.
            if path.parent.resolve() != config.resolve() / Path(relative).parent:
                raise LinkedDirectory("Refusing linked output directory")
            if path.is_symlink() or (path.exists() and not path.is_file()):
                raise ValueError("Refusing linked or non-regular output")
            old = path.read_text(encoding="utf-8") if path.exists() else None
            header = {".lua": f"-- {MARKER}", ".css": f"/* {MARKER} */"}.get(path.suffix, f"# {MARKER}")
            if key in ("qt", "scheme"):
                header = f"; {MARKER}"
            if old is not None and old.partition("\n")[0] != header:
                raise ValueError("Unmanaged configuration")
            if old != output.get(key):
                changes[path] = output.get(key)
        cursor = personalization.cursor_change(saved, pending) if "toolkits" in draft else None
        changes[settings] = json.dumps(pending, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
        replace_files(changes, settings, baseline)
        reload_needed = any(config / TARGETS[key] in changes for key in ("hyprland", "animations"))
        reloaded = not reload_needed or hyprland_command("reload", "config-only")
        # Set the cursor after reload, even if the reload was not acknowledged.
        cursor_ok = not cursor or hyprland_command("setcursor", "--", cursor[0], str(cursor[1]))
        if "wallpapers" in draft:
            personalization.apply_wallpapers(pending.get("wallpapers", {}), config,
                                             saved.get("wallpapers"))
        if not cursor_ok:
            return 6 if reloaded else 7
        return 0 if reloaded else 5


def main() -> int:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    try:
        request = json.loads(sys.stdin.readline())
        return commit(config, request["baseline"], request["draft"], request["colors"])
    except Conflict:
        return 10
    except LinkedDirectory:
        return 4
    except (ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        return 3
    except OSError as error:
        print(error, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
