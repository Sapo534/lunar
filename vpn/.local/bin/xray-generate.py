#!/usr/bin/env python3
"""Select a VLESS subscription node and update the active Xray config.

Node indexes are zero-based: 0 is the first link, 1 is the second.
The default path uses Lunar's trusted template and the normal rollback checks.

This is the legacy CLI kept for compatibility; the Quickshell UI uses
``xray-servers`` instead (profiles, imports and parallel checks).
"""

import argparse
import json
import sys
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

        if args.config.resolve() == DEFAULT_CONFIG.resolve():
            with core.locked():
                config = core._runtime_config({"uri": nodes[args.index]})
                with core.applied_config(config, args.restart, args.xray):
                    print("Applied the local Xray template.")
        else:
            if args.restart:
                raise ValueError("Only the default service configuration can be restarted")
            config = json.loads(args.config.read_text(encoding="utf-8"))
            core.replace_proxy(config, outbound)
            core.validate_config(config, args.xray)
            core.write_config(config, args.config)

        print(f"Selected [{args.index}]: {name}")
        print(f"Validated config written to: {args.config}")
        if not args.restart and args.config == DEFAULT_CONFIG:
            print("Restart manually with: sudo systemctl restart xray.service")
        return 0
    except (OSError, ValueError, RuntimeError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
