#!/usr/bin/env python3
"""Select a VLESS subscription node and update the active Xray config.

Node indexes are zero-based: 0 is the first link, 1 is the second.
The existing config is used as a template, so TUN/DNS/routing settings remain.
"""

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

DEFAULT_SUB = Path.home() / ".local/share/lunar-vpn/subscription.txt"
DEFAULT_CONFIG = Path.home() / ".config/xray/config.json"


def read_subscription(path):
    raw = path.read_text(encoding="utf-8-sig").strip()
    if not raw:
        raise ValueError("Subscription file is empty")
    compact = re.sub(r"\s+", "", raw)
    if "vless://" not in raw and re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        try:
            decoded = base64.urlsafe_b64decode(
                compact + "=" * (-len(compact) % 4)
            ).decode()
            if "vless://" in decoded:
                raw = decoded
        except (ValueError, UnicodeDecodeError):
            pass
    nodes = list(
        dict.fromkeys(
            match.rstrip("),;]") for match in re.findall(r"vless://[^\s\"'<>]+", raw)
        )
    )
    if not nodes:
        raise ValueError("No vless:// links found in subscription")
    return nodes


def qvalue(query, *keys, default=""):
    for key in keys:
        values = query.get(key)
        if values and values[0]:
            return values[0]
    return default


def make_outbound(uri):
    parsed = urlsplit(uri)
    if parsed.scheme != "vless" or not parsed.hostname or not parsed.username:
        raise ValueError("Invalid VLESS URI")
    if not parsed.port:
        raise ValueError("VLESS URI has no port")

    q = parse_qs(parsed.query, keep_blank_values=True)

    security = qvalue(q, "security", default="none").lower()
    network = qvalue(q, "type", "network", default="tcp").lower()

    user = {
        "id": unquote(parsed.username),
        "encryption": qvalue(q, "encryption", default="none"),
    }

    flow = qvalue(q, "flow")
    if flow:
        user["flow"] = flow

    stream = {
        "network": network,
        "security": security,
    }

    if security == "tls":
        tls = {"allowInsecure": False}

        for target, keys in (
            ("serverName", ("sni", "servername", "serverName")),
            ("fingerprint", ("fp", "fingerprint")),
        ):
            value = qvalue(q, *keys)
            if value:
                tls[target] = value

        alpn = qvalue(q, "alpn")
        if alpn:
            tls["alpn"] = [item.strip() for item in alpn.split(",") if item.strip()]

        stream["tlsSettings"] = tls

    elif security == "reality":
        reality = {}

        for target, keys in (
            ("serverName", ("sni", "servername", "serverName")),
            ("fingerprint", ("fp", "fingerprint")),
            ("publicKey", ("pbk", "publicKey")),
            ("shortId", ("sid", "shortId")),
            ("spiderX", ("spx", "spiderX")),
        ):
            value = qvalue(q, *keys)
            if value:
                reality[target] = value

        stream["realitySettings"] = reality

    if network in ("xhttp", "splithttp"):
        settings = {}

        for target in ("path", "host", "mode"):
            value = qvalue(q, target)
            if value:
                settings[target] = value

        # XHTTP extra is a JSON object encoded in the VLESS URI.
        extra = qvalue(q, "extra")
        if extra:
            try:
                extra_config = json.loads(extra)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid XHTTP extra JSON: {exc}") from exc

            if not isinstance(extra_config, dict):
                raise ValueError("XHTTP extra must be a JSON object")

            settings["extra"] = extra_config

        stream["network"] = "xhttp"
        stream["xhttpSettings"] = settings

    elif network == "ws":
        settings = {}

        path = qvalue(q, "path")
        host = qvalue(q, "host")

        if path:
            settings["path"] = path
        if host:
            settings["headers"] = {"Host": host}

        stream["wsSettings"] = settings

    elif network == "grpc":
        service = qvalue(q, "serviceName")
        stream["grpcSettings"] = {"serviceName": service} if service else {}

    elif network == "tcp":
        header = qvalue(q, "headerType", default="none")
        if header != "none":
            stream["tcpSettings"] = {"header": {"type": header}}

    else:
        raise ValueError(f"Unsupported VLESS transport: {network}")

    name = unquote(parsed.fragment) or f"{parsed.hostname}:{parsed.port}"

    return {
        "tag": "proxy",
        "protocol": "vless",
        "settings": {
            "vnext": [
                {
                    "address": parsed.hostname,
                    "port": parsed.port,
                    "users": [user],
                }
            ]
        },
        "streamSettings": stream,
    }, name


def main():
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
        nodes = read_subscription(args.subscription)
        if not 0 <= args.index < len(nodes):
            raise ValueError(
                f"Index out of range: found {len(nodes)} servers (0..{len(nodes) - 1})"
            )
        outbound, name = make_outbound(nodes[args.index])

        config = json.loads(args.config.read_text(encoding="utf-8"))
        outbounds = config.get("outbounds")
        if not isinstance(outbounds, list):
            raise ValueError("Existing config has no outbounds array")
        for i, item in enumerate(outbounds):
            if isinstance(item, dict) and item.get("tag") == "proxy":
                outbounds[i] = outbound
                break
        else:
            outbounds.append(outbound)

        args.config.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=args.config.parent,
            prefix=".xray-config-",
            suffix=".tmp.json",
            delete=False,
        ) as handle:
            json.dump(config, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            temp_path = Path(handle.name)
        os.chmod(temp_path, 0o600)

        test = subprocess.run(
            [args.xray, "run", "-test", "-config", str(temp_path)],
            capture_output=True,
            text=True,
        )
        if test.returncode:
            temp_path.unlink(missing_ok=True)
            raise RuntimeError(
                (test.stderr or test.stdout).strip() or "Xray config test failed"
            )

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = args.config.with_name(args.config.name + ".backup-" + stamp)
        shutil.copy2(args.config, backup)
        os.chmod(backup, 0o600)
        os.replace(temp_path, args.config)
        os.chmod(args.config, 0o600)

        print(f"Selected [{args.index}]: {name}")
        print(f"Validated config written to: {args.config}")
        print(f"Previous config backed up to: {backup}")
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
