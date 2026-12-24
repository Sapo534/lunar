"""List local desktop resources for the settings editor."""

import json
import os
from pathlib import Path
import re


IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
NAME = re.compile(r"[\w .+()-]{1,128}")


def children(directory: Path) -> list[Path]:
    try:
        return sorted(directory.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        return []


def cursor_overrides(path: Path) -> list[str]:
    """Report direct cursor environment assignments without running personal Lua."""
    try:
        if not path.is_file():
            return []
        source = path.read_text(errors="replace")
    except OSError:
        return []
    return sorted(set(re.findall(
        r"""^\s*hl\.env\s*\(\s*["']((?:HYPR|X)CURSOR_(?:THEME|SIZE))["']\s*,""",
        source, re.MULTILINE,
    )))


def icon_themes() -> dict[str, list[str]]:
    """Find icon and cursor themes without inspecting unrelated desktop settings."""
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    roots = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    icons: set[str] = set()
    cursors: set[str] = set()
    hyprcursors: set[str] = set()
    for root in [home / ".icons", data / "icons", *(Path(root) / "icons" for root in roots if root)]:
        for theme in children(root):
            if not NAME.fullmatch(theme.name):
                continue
            if (theme / "cursors").is_dir():
                cursors.add(theme.name)
            if (theme / "manifest.hl").is_file() or (theme / "manifest.toml").is_file():
                hyprcursors.add(theme.name)
            index = theme / "index.theme"
            if index.is_file():
                try:
                    if re.search(r"^Directories\s*=", index.read_text(errors="replace"), re.MULTILINE):
                        icons.add(theme.name)
                except OSError:
                    continue
    return {
        "icons": sorted(icons, key=str.casefold),
        "cursors": sorted(cursors, key=str.casefold),
        "hyprcursors": sorted(hyprcursors, key=str.casefold),
    }


def catalog() -> dict[str, list[str]]:
    home = Path.home()
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local/share")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
    files = [config / "hypr/wallpaper.jpg"]
    for directory in (data / "lunar/wallpapers", home / "Pictures/Wallpapers"):
        files.extend(children(directory))
    return {
        **icon_themes(),
        "cursorOverrides": cursor_overrides(config / "lunar/hardware.lua"),
        "wallpapers": list(dict.fromkeys(str(p) for p in files if p.suffix.lower() in IMAGE_TYPES and p.is_file())),
    }


if __name__ == "__main__":
    print(json.dumps(catalog()))
