"""Initialize a new Lunar installation from an optional portable profile."""

import os
from pathlib import Path
import subprocess
import sys
from typing import Any


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "quickshell/.config/quickshell/lunar/scripts"))
import lunar_apply  # noqa: E402
sys.path.pop(0)


# The offline writer needs the same colors as Theme.qml for native borders.
# The editor tests compare both palettes against the running QML singleton.
BUILTINS = {
    "light": dict(zip(lunar_apply.ROLES, (
        "#f5f5f7", "#ffffff", "#e7e7eb", "#ceced5", "#19191e", "#5e5e69", "#25252b",
        "#217143", "#915008", "#b52b3c",
    ), strict=True)),
    "dark": dict(zip(lunar_apply.ROLES, (
        "#101010", "#171717", "#202020", "#303030", "#eeeeee", "#929292", "#e8e8e8",
        "#8fbf8f", "#c9a86a", "#ff7a7a",
    ), strict=True)),
}


def local_styles(options: dict[str, Any]) -> dict[str, Any]:
    """Drop unavailable resources just as a preview on an empty desktop would."""
    styles = options.copy()
    if styles.get("font", "Sans Serif") != "Sans Serif":
        try:
            fonts = subprocess.check_output(
                ["fc-list", "--format=%{family}\\n"], text=True, timeout=5
            )
        except (OSError, subprocess.SubprocessError):
            fonts = ""
        if styles["font"] not in fonts.replace(",", "\n").splitlines():
            del styles["font"]
            styles.pop("fontSize", None)
    if any(styles.get(key) for key in ("icons", "cursor", "hyprcursor")):
        themes = lunar_apply.icon_themes()
        if styles.get("icons") and styles["icons"] not in themes["icons"]:
            del styles["icons"]
        if ((styles.get("cursor") and styles["cursor"] not in themes["cursors"])
                or (styles.get("hyprcursor") and styles["hyprcursor"] not in themes["hyprcursors"])):
            for key in ("cursor", "cursorEnabled", "cursorSize", "hyprcursor"):
                styles.pop(key, None)
    if styles != options:
        print("[lunar] Unavailable desktop resources skipped.")
    return styles


def check_destination(profile: dict[str, Any], config: Path) -> None:
    """Keep generated files outside Stow and preserve existing Dunst overrides."""
    if not config.is_absolute() or config.is_symlink() or config.resolve().is_relative_to(HERE.parent):
        raise ValueError("Expected an unlinked configuration directory outside the checkout")
    if profile["settings"]["notifications"]:
        target = config / lunar_apply.TARGETS["dunst"]
        if target.exists() or target.is_symlink():
            raise FileExistsError("Existing Dunst configuration")


def install(profile: dict[str, Any], config: Path) -> None:
    """Claim a fresh settings directory and save one selected, editable profile."""
    data = profile["settings"]
    # Match the editor's snapshot order and color normalization.
    snapshot = {key: data[key] for key in ("theme", "panel", "hyprland", "animations", "notifications")}
    options = local_styles(data["toolkits"])
    snapshot["toolkits"] = {key: options[key] for key in (
        "font", "fontSize", "icons", "cursor", "cursorEnabled", "cursorSize", "hyprcursor"
    ) if key in options}
    if data["theme"] == "user":
        colors = {role: data["palette"][role].lower() for role in lunar_apply.ROLES}
        snapshot["palette"] = colors
    else:
        colors = BUILTINS[data["theme"]]
    name = profile["name"]
    library = {"version": 1, "selected": "user:" + name, "items": [{"name": name, "settings": snapshot}]}
    (config / "lunar").mkdir(mode=0o700, parents=True, exist_ok=False)
    lunar_apply.commit(config, None, {**snapshot, "appearanceProfiles": library}, colors)


def main() -> int:
    if sys.argv[1:] not in (["--check"], ["--install"]):
        return 2
    try:
        profile = lunar_apply.read_profile(HERE / "appearance.json")
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        check_destination(profile, config)
        if sys.argv[1] == "--install":
            os.environ.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
            install(profile, config)
    except (ValueError, KeyError, TypeError, RecursionError, OSError, subprocess.SubprocessError,
            lunar_apply.Conflict) as error:
        print(f"[lunar] Cannot initialize defaults/appearance.json: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
