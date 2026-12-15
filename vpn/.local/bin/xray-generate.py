#!/usr/bin/env python3
"""Select a VLESS subscription node and update the active Xray config.

Node indexes are zero-based: 0 is the first link, 1 is the second.
The existing config is used as a template, so TUN/DNS/routing settings remain.

This is the legacy CLI kept for compatibility; the Quickshell UI uses
``xray-servers`` instead (profiles, imports and parallel checks).
"""

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path.home() / ".local/lib/lunar-vpn"))

import xray_core as core  # noqa: E402

DEFAULT_SUB = core.LEGACY_SUB
DEFAULT_CONFIG = core.CONFIG


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Generate active Xray config from a VLESS subscription."
    )
    parser.add_argument("index", type=int, help="zero-based server index (0 = first)")
    parser.add_argument("--subscription", type=Path, default=DEFAULT_SUB)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--xray", default="xray")
    parser.add_argument(
        "--restart", action="store_true", help="restart xray.service after writing"
    )
    args = parser.parse_args()

    try:
        nodes = core.read_subscription(args.subscription)
        if not 0 <= args.index < len(nodes):
            raise ValueError(
                f"Index out of range: found {len(nodes)} servers (0..{len(nodes) - 1})"
            )
        outbound, name = core.make_outbound(nodes[args.index])

        source = args.config
        if source == DEFAULT_CONFIG and not source.exists():
            source = core.TEMPLATE
        config = json.loads(source.read_text(encoding="utf-8"))
        core.replace_proxy(config, outbound)
        core.validate_config(config, args.xray)

        if args.config.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = args.config.with_name(args.config.name + ".backup-" + stamp)
            shutil.copy2(args.config, backup)
            backup.chmod(0o600)
            print(f"Previous config backed up to: {backup}")

        core.write_config(config, args.config)

        print(f"Selected [{args.index}]: {name}")
        print(f"Validated config written to: {args.config}")
        print("Existing TUN, DNS and routing settings were preserved.")

        if args.restart:
            result = subprocess.run(["sudo", "systemctl", "restart", "xray.service"])
            if result.returncode:
                return result.returncode
            print("xray.service restarted.")
        else:
            print("Restart manually with: sudo systemctl restart xray.service")
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
