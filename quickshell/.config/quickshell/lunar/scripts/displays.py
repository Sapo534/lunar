"""Discover Hyprland outputs and supervise temporary layout changes."""

import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import select
import subprocess
import sys
import tempfile
import time
from typing import Any

from lunar_apply import MARKER, verify_lua


TIMEOUT = 15
HEADER = f"-- {MARKER}\n"
MODE = re.compile(r"([1-9]\d{0,4})x([1-9]\d{0,4})@(\d{1,4}(?:\.\d{1,6})?)Hz", re.ASCII)
COLORS = ("auto", "srgb", "wide", "edid", "hdr", "hdredid", "dp3", "dcip3", "adobe")
Layout = list[dict[str, Any]]


def destination() -> Path:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return config / "lunar/displays.lua"


def ctl(*args: str) -> str:
    if not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        raise OSError("No Hyprland session")
    return subprocess.run(["hyprctl", *args], check=True, timeout=1.5,
                          capture_output=True, text=True).stdout.strip()


def normalize(rows: Layout) -> Layout:
    """Keep the connector as the rule selector, including for identical panels."""
    outputs = []
    for row in rows:
        if row.get("disabled"):
            continue
        if row.get("mirrorOf", "none") not in ("none", ""):
            raise ValueError("Mirrored layouts cannot be edited")
        name = row["name"]
        if not re.fullmatch(r"[a-zA-Z0-9._-]{1,128}", name):
            raise ValueError("Invalid connector")
        identity = [name, row.get("make"), row.get("model"), row.get("serial")]
        modes = [m for m in row["availableModes"] if MODE.fullmatch(m)]
        size = f"{row['width']}x{row['height']}@"
        current = [m for m in modes if m.startswith(size)]
        if not current:
            raise ValueError("Current mode is not advertised")
        mode = min(current, key=lambda m: abs(float(m.split("@")[1][:-2]) - row["refreshRate"]))
        if abs(float(mode.split("@")[1][:-2]) - row["refreshRate"]) > 0.02:
            raise ValueError("Unknown refresh rate")
        details = row.get("hardwareDetails") or {}
        cm = row.get("colorManagementPreset", "srgb").lower()
        if cm not in COLORS:
            raise ValueError("Unsupported color management preset")
        outputs.append({
            "id": hashlib.sha256(json.dumps(identity).encode()).hexdigest(),
            "name": name, "model": row.get("model", ""), "modes": modes, "mode": mode,
            "x": row["x"], "y": row["y"], "scale": row["scale"], "transform": row["transform"],
            "hdrCapable": details.get("hdr") is True, "hdr": cm in ("hdr", "hdredid"),
            "cm": cm, "depth": 10 if "10" in row.get("currentFormat", "") else 8,
            "brightness": row.get("sdrBrightness", 1), "saturation": row.get("sdrSaturation", 1),
            "sdrMin": row.get("sdrMinLuminance", 0.2), "sdrMax": row.get("sdrMaxLuminance", 80),
            "vrrCapable": details.get("vrrCapable") is True, "vrr": -1,
        })
    if not outputs or len({o["name"] for o in outputs}) != len(outputs):
        raise ValueError("No unambiguous active display layout")
    return sorted(outputs, key=lambda item: item["name"])


def query() -> Layout:
    outputs = normalize(json.loads(ctl("-j", "monitors", "all")))
    # hyprctl reports whether VRR is currently active, not its configured policy.
    path = destination()
    if path.is_file() and not path.is_symlink():
        with path.open(encoding="utf-8") as file:
            if file.readline() == HEADER:
                policy = file.readline().removeprefix("-- VRR ")
                if policy.startswith("{"):
                    values = json.loads(policy)
                    if not isinstance(values, dict):
                        raise ValueError("Invalid VRR metadata")
                    for output in outputs:
                        if output["vrrCapable"]:
                            output["vrr"] = integer(values.get(output["name"], -1), -1, 2)
    return outputs


def number(value: float, low: float, high: float) -> float:
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError("Invalid number")
    return value


def integer(value: int, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError("Invalid integer")
    return value


def render(before: Layout, layout: Layout, *, restore: bool = False) -> str:
    """Build Lua from discovered connector names and strictly typed draft fields."""
    if not before or len(before) != len(layout):
        raise ValueError("Incomplete layout")
    rules = []
    policies = {}
    boxes = []
    for output, item in zip(before, layout):
        name = output["name"]
        if item["id"] != output["id"] or item["name"] != name:
            raise ValueError("Display changed")
        mode = item["mode"]
        match = MODE.fullmatch(mode)
        if not match or mode not in output["modes"]:
            raise ValueError("Unsupported mode")
        x = integer(item["x"], -65535, 65535)
        y = integer(item["y"], -65535, 65535)
        scale = number(item["scale"], 0.5, 4)
        transform = integer(item["transform"], 0, 7)
        width, height = (math.floor(int(v) / scale + 0.5) for v in match.group(1, 2))
        if transform % 2:
            width, height = height, width
        if not restore and any(x < r and y < b and x + width > l and y + height > t
                               for l, t, r, b in boxes):
            raise ValueError("Overlapping displays")
        boxes.append((x, y, x + width, y + height))
        hdr = item["hdr"]
        if type(hdr) is not bool or (hdr and not output["hdrCapable"] and not output["hdr"]):
            raise ValueError("Unsupported HDR")
        cm = output["cm"] if hdr == output["hdr"] else ("hdr" if hdr else "srgb")
        depth = 10 if hdr else output["depth"]
        rule = (f'hl.monitor({{ output = "{name}", mode = "{mode[:-2]}", position = "{x}x{y}", '
                f'scale = {scale:g}, transform = {transform}, bitdepth = {depth}, cm = "{cm}"')
        if hdr:
            rule += (f', sdrbrightness = {number(output["brightness"], 0, 10):g}'
                     f', sdrsaturation = {number(output["saturation"], 0, 10):g}'
                     f', sdr_min_luminance = {number(output["sdrMin"], 0, 100):g}'
                     f', sdr_max_luminance = {integer(output["sdrMax"], 1, 10000)}')
        vrr = integer(item["vrr"], -1, 2)
        if vrr != -1:
            if not output["vrrCapable"]:
                raise ValueError("Unsupported VRR")
            policies[name] = vrr
            rule += f", vrr = {vrr}"
        elif output["vrrCapable"]:
            # An omitted field can retain the previous live rule after hl.monitor.
            rule += ', vrr = hl.get_config("misc.vrr")'
        rules.append(rule + " })")
    return HEADER + "-- VRR " + json.dumps(policies) + "\n" + "\n".join(rules) + "\n"


def apply(source: str) -> None:
    rules = [line for line in source.splitlines() if line.startswith("hl.monitor(")]
    if not rules or ctl("eval", "; ".join(rules)) != "ok":
        raise OSError("Hyprland rejected display rules")


def automatic(before: Layout) -> str:
    return HEADER + "".join(
        f'hl.monitor({{ output = "{item["name"]}", mode = "preferred", position = "auto", '
        'scale = "auto", transform = 0, bitdepth = 8, cm = "srgb", vrr = hl.get_config("misc.vrr") })\n'
        for item in before
    )


def matches(actual: Layout, expected: Layout) -> bool:
    keys = ("id", "mode", "x", "y", "transform", "hdr")
    return len(actual) == len(expected) and all(
        all(a[key] == b[key] for key in keys) and abs(a["scale"] - b["scale"]) < 0.001
        for a, b in zip(actual, expected)
    )


def confirm(layout: Layout, deadline: float) -> bool:
    """The watchdog owns the clock. EOF, hotplug and late answers mean revert."""
    while time.monotonic() < deadline:
        left = deadline - time.monotonic()
        print(math.ceil(left), flush=True)
        ready, _, _ = select.select([sys.stdin], [], [], min(1, max(0, left)))
        if ready:
            return os.read(sys.stdin.fileno(), 16) == b"keep\n" and time.monotonic() < deadline
        if time.monotonic() >= deadline or not matches(query(), layout):
            return False
    return False


def restore(before: Layout) -> None:
    try:
        connected = {item["name"]: item["id"] for item in query()}
        # Clear trial rules even on unplugged ports, but leave replacements alone.
        original = [item for item in before if connected.get(item["name"], item["id"]) == item["id"]]
        remaining = [item for item in original if item["name"] in connected]
        if remaining:
            apply(render(original, original, restore=True))
            ids = {item["id"] for item in remaining}
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                if matches([item for item in query() if item["id"] in ids], remaining):
                    return
                time.sleep(0.1)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    # The persisted configuration still contains the last confirmed rules.
    if ctl("reload") != "ok":
        raise OSError("Cannot restore display configuration")


def previous(path: Path) -> bytes | None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Expected a regular display configuration")
    return path.read_bytes() if path.exists() else None


def test_layout(request: dict[str, Any]) -> int:
    path = destination()
    lock_path = path.with_name(".displays.lock")
    if path.parent.is_symlink() or path.parent.parent.is_symlink() or lock_path.is_symlink():
        raise ValueError("Linked display configuration")
    path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a") as lock, tempfile.TemporaryDirectory(dir=path.parent) as stage:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        old = previous(path)
        if old is not None and not old.startswith(HEADER.encode()):
            raise ValueError("Unmanaged display configuration")
        before = query()
        if before != request["before"]:
            return 4
        render(before, before, restore=True)
        reset = request.get("automatic") is True
        layout = request["layout"]
        source = automatic(before) if reset else render(before, layout)
        candidate = Path(stage) / "displays.lua"
        candidate.write_text(source, encoding="utf-8")
        candidate.chmod(0o600)
        verify_lua(candidate)
        if before != query() or previous(path) != old:
            return 4
        kept = False
        try:
            deadline = time.monotonic() + TIMEOUT
            apply(source)
            if reset:
                time.sleep(0.25)
                layout = query()
                if [item["id"] for item in layout] != [item["id"] for item in before]:
                    return 4
                if any(item["transform"] or item["hdr"] for item in layout):
                    return 5
            settle = min(deadline, time.monotonic() + 2)
            while not matches(query(), layout):
                if time.monotonic() >= settle:
                    return 5
                time.sleep(0.1)
            if not confirm(layout, deadline):
                return 2
            if not matches(query(), layout) or time.monotonic() >= deadline:
                return 4
            if previous(path) != old or time.monotonic() >= deadline:
                return 4
            if reset:
                path.unlink(missing_ok=True)
            else:
                candidate.replace(path)
            kept = True
            return 0
        finally:
            if not kept:
                restore(before)


def main() -> int:
    action = sys.argv[1]
    if action == "test":
        # Quickshell may terminate its direct child on shutdown. The supervisor
        # inherits the editor pipes but runs in its own session.
        return subprocess.call([sys.executable, "-B", __file__, "watch"], start_new_session=True)
    try:
        if action == "list":
            print(json.dumps(query()))
            return 0
        if action == "watch":
            # Leave any early Revert in the pipe for select() in confirm().
            return test_layout(json.loads(sys.stdin.buffer.raw.readline()))
    except (ValueError, KeyError, TypeError, IndexError):
        return 3
    except (OSError, subprocess.SubprocessError):
        return 5
    return 1


if __name__ == "__main__":
    sys.exit(main())
