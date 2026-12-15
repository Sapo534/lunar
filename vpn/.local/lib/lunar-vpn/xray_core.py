"""Shared Xray/VLESS helpers for Lunar VPN.

Secrets (VLESS links, subscription URLs, UUIDs) live only in 0600 files and are
never returned by the public ``list`` view used by the Quickshell UI.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit
from urllib.request import Request, urlopen

HOME = Path.home()
CONFIG = HOME / ".config/xray/config.json"
TEMPLATE = HOME / ".config/xray/template.json"
SERVERS = HOME / ".config/xray/servers.json"
LOCK_FILE = HOME / ".config/xray/.servers.lock"

LEGACY_SUB_URL = HOME / ".config/lunar-vpn/subscription-url"
LEGACY_SUB = HOME / ".local/share/lunar-vpn/subscription.txt"
HWID_FILE = HOME / ".local/share/lunar-vpn/hwid"

SUBSCRIPTION_LIMIT = int(os.environ.get("LUNAR_VPN_MAX_SUB", 16 * 1024 * 1024))
DEFAULT_PROBE = "https://cp.cloudflare.com/generate_204"


# ---------------------------------------------------------------- file helpers


@contextmanager
def locked():
    """Serialize read-modify-write access to servers.json."""
    LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
    with open(LOCK_FILE, "a+") as handle:
        os.fchmod(handle.fileno(), 0o600)
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _atomic_write(path: Path, data: bytes, mode: int = 0o600) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-", suffix=".tmp")
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _write_json(path: Path, data: object) -> None:
    _atomic_write(
        path,
        (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8"),
    )


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


# ------------------------------------------------------------- VLESS parsing


def decode_subscription(raw: str) -> str:
    """Return the text of a subscription, decoding base64 lists if needed."""
    raw = raw.lstrip("\ufeff").strip()
    if "vless://" in raw:
        return raw
    compact = re.sub(r"\s+", "", raw)
    if not re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
        return raw
    try:
        decoded = base64.urlsafe_b64decode(compact + "=" * (-len(compact) % 4)).decode()
    except (ValueError, UnicodeDecodeError):
        return raw
    if "vless://" in decoded or decoded.lstrip().startswith(("{", "[")):
        return decoded
    return raw


def extract_links(raw: str) -> list[str]:
    text = decode_subscription(raw)
    links = list(
        dict.fromkeys(
            match.rstrip("),;]") for match in re.findall(r"vless://[^\s\"'<>]+", text)
        )
    )
    if links:
        return links
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return []
    return links_from_json(data)


def _build_uri(host: str, port: int, uuid: str, params: dict, name: str) -> str:
    host = str(host).strip()
    if host.startswith("[") and host.endswith("]"):
        host = host[1:-1]
    if ":" in host:
        host = f"[{host}]"
    query = urlencode({key: value for key, value in params.items() if value not in (None, "")})
    fragment = quote(str(name or f"{host}:{port}"), safe="")
    return f"vless://{quote(str(uuid), safe='')}@{host}:{port}?{query}#{fragment}"


def _xray_uri(outbound: dict) -> str | None:
    """Convert an Xray outbound object into a VLESS URI."""
    if outbound.get("protocol") != "vless":
        return None
    try:
        vnext = outbound["settings"]["vnext"][0]
        user = vnext["users"][0]
        host = vnext["address"]
        port = int(vnext["port"])
        uuid = user["id"]
    except (KeyError, IndexError, TypeError, ValueError):
        return None

    stream = outbound.get("streamSettings") or {}
    network = str(stream.get("network") or "tcp").lower()
    security = str(stream.get("security") or "none").lower()
    params = {
        "encryption": user.get("encryption") or "none",
        "type": network,
        "security": security,
    }
    if user.get("flow"):
        params["flow"] = user["flow"]

    if security == "tls":
        tls = stream.get("tlsSettings") or {}
        if tls.get("serverName"):
            params["sni"] = tls["serverName"]
        if tls.get("fingerprint"):
            params["fp"] = tls["fingerprint"]
        if tls.get("alpn"):
            params["alpn"] = ",".join(tls["alpn"])
    elif security == "reality":
        reality = stream.get("realitySettings") or {}
        if reality.get("serverName"):
            params["sni"] = reality["serverName"]
        if reality.get("fingerprint"):
            params["fp"] = reality["fingerprint"]
        if reality.get("publicKey"):
            params["pbk"] = reality["publicKey"]
        if reality.get("shortId"):
            params["sid"] = reality["shortId"]
        if reality.get("spiderX"):
            params["spx"] = reality["spiderX"]

    if network in ("xhttp", "splithttp"):
        settings = stream.get("xhttpSettings") or {}
        for key in ("path", "host", "mode"):
            if settings.get(key):
                params[key] = settings[key]
        if settings.get("extra"):
            params["extra"] = json.dumps(settings["extra"], ensure_ascii=False)
    elif network == "ws":
        settings = stream.get("wsSettings") or {}
        if settings.get("path"):
            params["path"] = settings["path"]
        headers = settings.get("headers") or {}
        if headers.get("Host"):
            params["host"] = headers["Host"]
    elif network == "grpc":
        service = (stream.get("grpcSettings") or {}).get("serviceName")
        if service:
            params["serviceName"] = service
    elif network == "httpupgrade":
        settings = stream.get("httpupgradeSettings") or {}
        if settings.get("path"):
            params["path"] = settings["path"]
        if settings.get("host"):
            params["host"] = settings["host"]
    elif network == "tcp":
        header = ((stream.get("tcpSettings") or {}).get("header") or {}).get("type")
        if header and header != "none":
            params["headerType"] = header

    name = outbound.get("tag") or f"{host}:{port}"
    return _build_uri(host, port, uuid, params, name)


_NETWORKS = {"tcp", "raw", "ws", "grpc", "xhttp", "splithttp", "httpupgrade", "h2", "http"}
_VLESS_PROTOCOLS = {"", "vless", "vless-reality", "reality", "tls"}
_UUID_RE = re.compile(
    r"^(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}|[0-9a-fA-F]{32})$"
)


def _generic_uri(item: dict) -> str | None:
    """Convert a provider-specific node object into a VLESS URI."""
    uuid = item.get("uuid") or item.get("id")
    if not isinstance(uuid, str) or not _UUID_RE.fullmatch(uuid.strip()):
        return None
    host = item.get("address") or item.get("server") or item.get("hostname")
    if not host:
        return None
    port = item.get("port") or item.get("server_port")
    try:
        port = int(port)
    except (TypeError, ValueError):
        return None

    protocol = str(item.get("protocol") or "").lower()
    kind = str(item.get("type") or "").lower()
    if protocol not in _VLESS_PROTOCOLS and protocol not in _NETWORKS:
        return None
    if kind and kind not in _VLESS_PROTOCOLS and kind not in _NETWORKS:
        return None

    tls = item.get("tls")
    reality: dict = {}
    sni = (
        item.get("sni") or item.get("servername") or item.get("server_name")
        or item.get("serverName") or item.get("peer")
    )
    fingerprint = item.get("fp") or item.get("fingerprint")
    public_key = item.get("pbk") or item.get("public_key") or item.get("publicKey")
    short_id = item.get("sid") or item.get("short_id") or item.get("shortId")

    if isinstance(tls, dict):
        reality = tls.get("reality") or {}
        if not tls.get("enabled", True):
            security = "none"
        elif reality:
            security = "reality"
        else:
            security = "tls"
        sni = sni or tls.get("server_name") or tls.get("serverName")
        utls = tls.get("utls") or {}
        fingerprint = fingerprint or utls.get("fingerprint")
        public_key = public_key or reality.get("public_key") or reality.get("publicKey")
        short_id = short_id or reality.get("short_id") or reality.get("shortId")
    else:
        security = str(item.get("security") or "").lower()
        if not security:
            if public_key:
                security = "reality"
            elif tls is True or str(tls).lower() in ("true", "tls"):
                security = "tls"
            else:
                security = "none"

    transport = item.get("transport") if isinstance(item.get("transport"), dict) else {}
    network = str(transport.get("type") or item.get("network") or "").lower()
    if not network and kind in _NETWORKS:
        network = kind
    if network == "raw":
        network = "tcp"

    path = item.get("path") or transport.get("path")
    host_header = transport.get("host") or item.get("host_header") or item.get("header_host")
    headers = transport.get("headers") or {}
    if isinstance(headers, dict):
        host_header = host_header or headers.get("Host") or headers.get("host")
    service = item.get("serviceName") or transport.get("service_name")
    extra = item.get("extra") or transport.get("extra")

    params = {
        "encryption": item.get("encryption") or "none",
        "security": security,
    }
    if network:
        params["type"] = network
    if item.get("flow"):
        params["flow"] = item["flow"]
    if sni:
        params["sni"] = sni
    if fingerprint:
        params["fp"] = fingerprint
    if public_key:
        params["pbk"] = public_key
    if short_id:
        params["sid"] = short_id
    if path:
        params["path"] = path
    if host_header:
        params["host"] = host_header
    if service:
        params["serviceName"] = service
    if isinstance(extra, dict):
        params["extra"] = json.dumps(extra, ensure_ascii=False)

    name = item.get("name") or item.get("remark") or item.get("remarks") or item.get("tag")
    if isinstance(name, list):
        name = " / ".join(str(part) for part in name)
    return _build_uri(host, port, uuid, params, name or f"{host}:{port}")


def links_from_json(data: object) -> list[str]:
    found: list[str] = []

    def walk(value: object, depth: int = 0) -> None:
        if depth > 10:
            return
        if isinstance(value, dict):
            uri = _xray_uri(value) or _generic_uri(value)
            if uri:
                found.append(uri)
            for nested in value.values():
                walk(nested, depth + 1)
        elif isinstance(value, list):
            for nested in value:
                walk(nested, depth + 1)
        elif isinstance(value, str):
            if "vless://" in value:
                for match in re.findall(r"vless://[^\s\"'<>]+", value):
                    found.append(match.rstrip("),;]"))
                return
            compact = re.sub(r"\s+", "", value)
            if len(compact) < 40 or not re.fullmatch(r"[A-Za-z0-9+/=_-]+", compact):
                return
            try:
                decoded = base64.urlsafe_b64decode(
                    compact + "=" * (-len(compact) % 4)
                ).decode()
            except (ValueError, UnicodeDecodeError):
                return
            if "vless://" in decoded:
                for match in re.findall(r"vless://[^\s\"'<>]+", decoded):
                    found.append(match.rstrip("),;]"))
            elif decoded.lstrip().startswith(("{", "[")):
                try:
                    walk(json.loads(decoded), depth + 1)
                except json.JSONDecodeError:
                    pass

    walk(data)
    return list(dict.fromkeys(found))


def read_subscription(path: Path) -> list[str]:
    nodes = extract_links(path.read_text(encoding="utf-8-sig"))
    if not nodes:
        raise ValueError(f"No vless:// links found in {path}")
    return nodes


def qvalue(query: dict, *keys: str, default: str = "") -> str:
    for key in keys:
        values = query.get(key)
        if values and values[0]:
            return values[0]
    return default


def make_outbound(uri: str) -> tuple[dict, str]:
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

    stream: dict = {"network": network, "security": security}

    if security == "tls":
        tls: dict = {"allowInsecure": False}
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
        reality: dict = {}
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

    elif network == "httpupgrade":
        settings = {}
        path = qvalue(q, "path")
        host = qvalue(q, "host")
        if path:
            settings["path"] = path
        if host:
            settings["host"] = host
        stream["httpupgradeSettings"] = settings

    elif network == "tcp":
        header = qvalue(q, "headerType", default="none")
        if header != "none":
            stream["tcpSettings"] = {"header": {"type": header}}

    else:
        raise ValueError(f"Unsupported VLESS transport: {network}")

    name = unquote(parsed.fragment) or f"{parsed.hostname}:{parsed.port}"
    outbound = {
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
    }
    return outbound, name


def outbound_id(outbound: dict) -> str:
    """Stable node id derived from the connection settings, not the name."""
    payload = {
        "protocol": outbound.get("protocol"),
        "settings": outbound.get("settings"),
        "streamSettings": outbound.get("streamSettings"),
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return f"n-{digest[:12]}"


def node_from_uri(uri: str) -> dict:
    outbound, name = make_outbound(uri)
    parsed = urlsplit(uri)
    stream = outbound["streamSettings"]
    return {
        "id": outbound_id(outbound),
        "name": name,
        "uri": uri,
        "host": parsed.hostname,
        "port": parsed.port,
        "transport": stream.get("network", "tcp"),
        "security": stream.get("security", "none"),
    }


def _is_section_name(name: str) -> bool:
    return name.lstrip().startswith(("⬇", "⬆", "🔽", "🔼", "▼", "▲"))


def _dedupe(nodes: list[dict]) -> list[dict]:
    by_id: dict[str, dict] = {}
    order: list[str] = []
    for node in nodes:
        existing = by_id.get(node["id"])
        if existing is None:
            by_id[node["id"]] = node
            order.append(node["id"])
        elif _is_section_name(existing["name"]) and not _is_section_name(node["name"]):
            # Prefer the real server name over a section divider entry.
            by_id[node["id"]] = node
    return [by_id[node_id] for node_id in order]


def nodes_from_links(links: list[str]) -> list[dict]:
    nodes = []
    for uri in links:
        try:
            nodes.append(node_from_uri(uri))
        except ValueError:
            # A subscription may contain unsupported entries; keep the rest.
            continue
    if not nodes:
        raise ValueError("No usable VLESS nodes found")
    return _dedupe(nodes)


# ------------------------------------------------------------------ state IO


def profile_name_from_url(url: str) -> str:
    host = urlsplit(url).hostname or "subscription"
    return host


def profile_id_from_url(url: str) -> str:
    return "sub-" + hashlib.sha256(url.encode()).hexdigest()[:8]


def _new_subscription_profile(name: str, url: str, nodes: list[dict]) -> dict:
    return {
        "id": profile_id_from_url(url),
        "name": name or profile_name_from_url(url),
        "kind": "subscription",
        "url": url,
        "updated": _now(),
        "lastError": None,
        "nodes": nodes,
    }


def _legacy_url() -> str | None:
    try:
        value = LEGACY_SUB_URL.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def _migrate_locked() -> dict:
    """Build servers.json from the old single-subscription layout."""
    profiles: list[dict] = []
    active = None
    url = _legacy_url()

    if LEGACY_SUB.is_file():
        try:
            nodes = nodes_from_links(read_subscription(LEGACY_SUB))
        except (OSError, ValueError):
            nodes = []
        if nodes:
            if url:
                profiles.append(_new_subscription_profile(profile_name_from_url(url), url, nodes))
            else:
                profiles.append(
                    {
                        "id": "manual",
                        "name": "Manual",
                        "kind": "manual",
                        "url": None,
                        "updated": None,
                        "lastError": None,
                        "nodes": nodes,
                    }
                )

    data = {"version": 1, "profiles": profiles, "active": None}

    proxy_id = current_proxy_id()
    if proxy_id:
        for profile in profiles:
            for node in profile["nodes"]:
                if node["id"] == proxy_id:
                    active = {"profile": profile["id"], "node": node["id"]}
                    break
            if active:
                break
    data["active"] = active
    return data


def _load_locked() -> dict:
    if SERVERS.exists():
        try:
            data = json.loads(SERVERS.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cannot read {SERVERS}: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("profiles"), list):
            raise RuntimeError(f"Invalid state file: {SERVERS}")
        return data
    data = _migrate_locked()
    _write_json(SERVERS, data)
    return data


def load_state() -> dict:
    with locked():
        return _load_locked()


def _save_locked(data: dict) -> None:
    _write_json(SERVERS, data)


# --------------------------------------------------------------- template / config


def ensure_template() -> None:
    if TEMPLATE.exists():
        return
    if not CONFIG.is_file():
        raise RuntimeError(f"No config to use as template: {CONFIG}")
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid existing config: {exc}") from exc
    _write_json(TEMPLATE, config)


def replace_proxy(config: dict, outbound: dict) -> dict:
    outbounds = config.get("outbounds")
    if not isinstance(outbounds, list):
        raise ValueError("Config has no outbounds array")
    for index, item in enumerate(outbounds):
        if isinstance(item, dict) and item.get("tag") == "proxy":
            outbounds[index] = outbound
            return config
    outbounds.insert(0, outbound)
    return config


def _apply_stability_defaults(config: dict) -> None:
    """Keep DNS and outbound health checks working behind censorship.

    A connectivity probe that is unreachable through the tunnel makes the
    burst observatory mark every outbound as down, which makes DNS lookups
    fail intermittently. DNS logging is also what the bypass watcher uses to
    learn wildcard domain IPs.
    """
    log = config.setdefault("log", {})
    log["loglevel"] = "info"
    log["dnsLog"] = True

    dns = config.setdefault("dns", {})
    dns["disableFallback"] = False

    observatory = config.get("burstObservatory")
    if isinstance(observatory, dict):
        ping = observatory.setdefault("pingConfig", {})
        ping["connectivity"] = "https://www.gstatic.com/generate_204"


def _config_from_template(node: dict) -> dict:
    ensure_template()
    try:
        config = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid template: {exc}") from exc
    outbound, _ = make_outbound(node["uri"])
    config = replace_proxy(config, outbound)
    _apply_stability_defaults(config)
    return config


def config_id(config: dict) -> str:
    """Stable id for a full provider config, ignoring the parts we add."""
    payload = {
        key: value
        for key, value in config.items()
        if key not in ("inbounds", "remarks", "log")
    }
    digest = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return f"c-{digest[:12]}"


def _is_config_object(value: object) -> bool:
    if not isinstance(value, dict) or not isinstance(value.get("outbounds"), list):
        return False
    return any(
        isinstance(outbound, dict) and outbound.get("protocol") == "vless"
        for outbound in value["outbounds"]
    )


def _outbound_meta(outbound: dict) -> tuple[str, int, str, str]:
    try:
        vnext = outbound["settings"]["vnext"][0]
        host = str(vnext["address"])
        port = int(vnext["port"])
    except (KeyError, IndexError, TypeError, ValueError):
        return "", 0, "tcp", "none"
    stream = outbound.get("streamSettings") or {}
    return (
        host,
        port,
        str(stream.get("network") or "tcp"),
        str(stream.get("security") or "none"),
    )


def config_node(config: dict) -> dict | None:
    outbounds = [
        outbound
        for outbound in config.get("outbounds") or []
        if isinstance(outbound, dict) and outbound.get("protocol") == "vless"
    ]
    if not outbounds:
        return None
    host, port, network, security = _outbound_meta(outbounds[0])
    name = (
        config.get("remarks")
        or outbounds[0].get("tag")
        or f"{host}:{port}"
    )
    return {
        "id": config_id(config),
        "name": str(name).strip(),
        "kind": "config",
        "config": config,
        "host": host,
        "port": port,
        "transport": network,
        "security": security,
    }


def _xray_asset_available(name: str) -> bool:
    roots = []
    env_root = os.environ.get("XRAY_LOCATION_ASSET")
    if env_root:
        roots.append(Path(env_root))
    xray_bin = shutil.which("xray")
    if xray_bin:
        roots.append(Path(xray_bin).parent)
    return any((root / name).is_file() for root in roots)


def _config_needs_geo(config: dict) -> bool:
    blob = json.dumps(config)
    if "geosite:" in blob and not _xray_asset_available("geosite.dat"):
        return True
    if "geoip:" in blob and not _xray_asset_available("geoip.dat"):
        return True
    return False


def _socks_inbound(port: int) -> dict:
    return {
        "tag": "socks-in",
        "listen": "127.0.0.1",
        "port": port,
        "protocol": "socks",
        "settings": {"auth": "noauth", "udp": False},
        "sniffing": {
            "enabled": True,
            "destOverride": ["http", "tls", "quic"],
        },
    }


def _probe_config(node: dict, port: int) -> dict:
    if node.get("config"):
        config = json.loads(json.dumps(node["config"]))
        config["inbounds"] = [_socks_inbound(port)]
        return config
    return {
        "log": {"loglevel": "warning"},
        "inbounds": [_socks_inbound(port)],
        "outbounds": [make_outbound(node["uri"])[0]],
    }


def _merge_dns(config: dict, tun_tag: str) -> None:
    """Give the TUN inbound a working DNS path and avoid resolver loops."""
    outbounds = config.setdefault("outbounds", [])
    tags = {
        outbound.get("tag")
        for outbound in outbounds
        if isinstance(outbound, dict)
    }
    dns_tag = "dns-out"
    if dns_tag not in tags:
        outbounds.append({"tag": dns_tag, "protocol": "dns", "settings": {}})

    dns = config.setdefault("dns", {})
    servers = dns.get("servers")
    if not isinstance(servers, list) or not servers:
        dns["servers"] = [{"address": "1.1.1.1", "port": 53}]
    else:
        cleaned = []
        for server in servers:
            if isinstance(server, str):
                cleaned.append("1.1.1.1" if server in ("localhost", "127.0.0.1", "::1") else server)
            elif isinstance(server, dict):
                address = str(server.get("address") or "")
                if address in ("localhost", "127.0.0.1", "::1"):
                    server = dict(server)
                    server["address"] = "1.1.1.1"
                cleaned.append(server)
            else:
                cleaned.append(server)
        dns["servers"] = cleaned

    routing = config.setdefault("routing", {})
    rules = routing.get("rules")
    if not isinstance(rules, list):
        rules = []
        routing["rules"] = rules
    rules.insert(
        0,
        {
            "type": "field",
            "inboundTag": [tun_tag],
            "port": 53,
            "outboundTag": dns_tag,
        },
    )


def _runtime_config(node: dict) -> dict:
    if not node.get("config"):
        return _config_from_template(node)
    config = json.loads(json.dumps(node["config"]))
    ensure_template()
    try:
        template = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid template: {exc}") from exc
    tun = json.loads(json.dumps(template["inbounds"][0]))
    tun.setdefault(
        "sniffing",
        {"enabled": True, "destOverride": ["http", "tls", "quic"]},
    )
    tags = {
        inbound.get("tag")
        for inbound in config.get("inbounds") or []
        if isinstance(inbound, dict)
    }
    while tun.get("tag") in tags:
        tun["tag"] = f"{tun.get('tag', 'tun-in')}-1"
    config.setdefault("inbounds", []).append(tun)
    _merge_dns(config, tun.get("tag", "tun-in"))
    _apply_stability_defaults(config)
    return config


def write_config(config: dict, path: Path = CONFIG) -> None:
    _write_json(path, config)


def validate_config(config: dict, xray_bin: str = "xray") -> None:
    """Run ``xray -test`` against a temporary copy of the config."""
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(
        dir=CONFIG.parent, prefix=".xray-check-", suffix=".json"
    )
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(config, handle, ensure_ascii=False, indent=2)
        result = subprocess.run(
            [xray_bin, "run", "-test", "-config", path],
            capture_output=True,
            text=True,
        )
    finally:
        try:
            os.unlink(path)
        except OSError:
            pass
    if result.returncode:
        message = (result.stderr or result.stdout).strip()
        raise RuntimeError(message or "Xray config test failed")


def current_proxy_id() -> str | None:
    if not CONFIG.is_file():
        return None
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    for outbound in config.get("outbounds") or []:
        if isinstance(outbound, dict) and outbound.get("tag") == "proxy":
            return outbound_id(outbound)
    return None


def current_config_id() -> str | None:
    if not CONFIG.is_file():
        return None
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return config_id(config)


def _systemctl(verb: str, unit: str) -> None:
    """Run systemctl as root: passwordless sudo first, then polkit."""
    attempts = (
        ["sudo", "-n", "/usr/bin/systemctl", verb, unit],
        ["/usr/bin/systemctl", verb, unit],
    )
    errors: list[str] = []
    for command in attempts:
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode == 0:
            return
        message = (result.stderr or result.stdout).strip()
        if message:
            errors.append(message)
    raise RuntimeError(
        "; ".join(dict.fromkeys(errors)) or f"systemctl {verb} {unit} failed"
    )


def service_action(action: str) -> dict:
    if action not in ("start", "stop", "restart"):
        raise ValueError(f"Unsupported service action: {action}")
    if action != "stop" and not CONFIG.is_file():
        raise RuntimeError("Apply a server before starting Xray")
    _systemctl(action, "xray.service")
    status = subprocess.run(
        ["/usr/bin/systemctl", "is-active", "xray.service"],
        capture_output=True,
        text=True,
    )
    return {"action": action, "state": status.stdout.strip() or "unknown"}


def apply_node(profile_id: str, node_id: str, restart: bool = False) -> dict:
    """Write the runtime config for one node. The only path that touches it."""
    with locked():
        data = _load_locked()
        profile, node = _find_node(data, profile_id, node_id)
        config = _runtime_config(node)
        validate_config(config)

        if CONFIG.exists():
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            backup = CONFIG.with_name(CONFIG.name + ".backup-" + stamp)
            shutil.copy2(CONFIG, backup)
            os.chmod(backup, 0o600)
        _write_json(CONFIG, config)

        data["active"] = {"profile": profile_id, "node": node_id}
        _save_locked(data)

    if restart:
        try:
            _restart_service()
        except RuntimeError as exc:
            raise RuntimeError(
                f"Config applied, but xray.service restart failed: {exc}"
            ) from exc
    return {"profile": profile_id, "node": node_id, "name": node["name"]}


def _restart_service() -> None:
    _systemctl("restart", "xray.service")


# ------------------------------------------------------------ subscription fetch


def get_hwid() -> str:
    """Stable device id. The existing value is never rewritten."""
    HWID_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(HWID_FILE.parent, 0o700)
    except OSError:
        pass

    if HWID_FILE.exists():
        value = HWID_FILE.read_text(encoding="ascii").strip()
        if re.fullmatch(r"[A-Za-z0-9=-]{10,64}", value):
            return value
        raise RuntimeError(f"Invalid HWID file: {HWID_FILE}")

    value = uuid.uuid4().hex
    fd = os.open(HWID_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as handle:
        handle.write(value + "\n")
    return value


def fetch_subscription(url: str, timeout: int = 30) -> bytes:
    if not url.startswith("https://"):
        raise RuntimeError("Only HTTPS subscription URLs are accepted.")

    headers = {
        "User-Agent": "Lunar-VPN/0.2",
        "x-hwid": get_hwid(),
        "x-device-os": "Linux",
        "x-ver-os": os.uname().release,
        "x-device-model": "Linux Desktop",
    }
    request = Request(url, headers=headers, method="GET")
    try:
        with urlopen(request, timeout=timeout) as response:
            content_type = response.headers.get("Content-Type", "").split(";")[0]
            body = response.read(SUBSCRIPTION_LIMIT + 1)
            if len(body) > SUBSCRIPTION_LIMIT:
                raise RuntimeError(
                    "Subscription response exceeds "
                    f"{SUBSCRIPTION_LIMIT // (1024 * 1024)} MiB "
                    f"(Content-Type: {content_type or 'unknown'})."
                )
            if response.status != 200:
                raise RuntimeError(
                    f"Subscription server returned HTTP {response.status}."
                )
    except HTTPError as exc:
        raise RuntimeError(f"Subscription request failed: HTTP {exc.code}.") from None
    except URLError as exc:
        raise RuntimeError(f"Subscription request failed: {exc.reason}.") from None

    if not body.strip():
        raise RuntimeError("Subscription server returned an empty response.")
    return body


def nodes_from_payload(text: str) -> list[dict]:
    decoded = decode_subscription(text)
    try:
        data = json.loads(decoded)
    except (json.JSONDecodeError, TypeError):
        data = None

    if isinstance(data, list) and any(_is_config_object(item) for item in data):
        nodes: list[dict] = []
        for item in data:
            if not _is_config_object(item):
                continue
            if _config_needs_geo(item):
                continue
            node = config_node(item)
            if node:
                nodes.append(node)
        if not nodes:
            raise ValueError("No usable VLESS configs found in subscription")
        return _dedupe(nodes)

    links = extract_links(decoded)
    if not links:
        lowered = decoded[:2048].lower()
        if "<html" in lowered or "<!doctype" in lowered:
            raise ValueError(
                "Subscription returned an HTML page instead of a node list; "
                "check the URL (it may need a token or a different endpoint)."
            )
        raise ValueError("No recognized VLESS nodes found in subscription")
    return nodes_from_links(links)


def _download(url: str) -> list[dict]:
    body = fetch_subscription(url)
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"Subscription is not UTF-8 text: {exc}") from None
    return nodes_from_payload(text)


# ---------------------------------------------------------------- mutations


def _find_profile(data: dict, profile_id: str) -> dict:
    for profile in data["profiles"]:
        if profile["id"] == profile_id:
            return profile
    raise ValueError(f"Unknown profile: {profile_id}")


def _find_node(data: dict, profile_id: str, node_id: str) -> tuple[dict, dict]:
    profile = _find_profile(data, profile_id)
    for node in profile["nodes"]:
        if node["id"] == node_id:
            return profile, node
    raise ValueError(f"Unknown node: {node_id}")


def add_link(uri: str, profile_name: str = "Manual") -> dict:
    node = node_from_uri(uri.strip())
    with locked():
        data = _load_locked()
        profile = next(
            (item for item in data["profiles"] if item["kind"] == "manual"), None
        )
        if profile is None:
            profile = {
                "id": "manual",
                "name": profile_name or "Manual",
                "kind": "manual",
                "url": None,
                "updated": None,
                "lastError": None,
                "nodes": [],
            }
            data["profiles"].append(profile)
        for index, existing in enumerate(profile["nodes"]):
            if existing["id"] == node["id"]:
                profile["nodes"][index] = node
                break
        else:
            profile["nodes"].append(node)
        _save_locked(data)
    return {"profile": profile["id"], "node": node["id"], "name": node["name"]}


def add_subscription(url: str, name: str = "") -> dict:
    url = url.strip()
    if not url.startswith("https://"):
        raise RuntimeError("Only HTTPS subscription URLs are accepted.")
    nodes = _download(url)
    profile_id = profile_id_from_url(url)
    with locked():
        data = _load_locked()
        existing = next(
            (item for item in data["profiles"] if item["id"] == profile_id), None
        )
        if existing is None:
            profile = _new_subscription_profile(name, url, nodes)
            data["profiles"].append(profile)
        else:
            existing["name"] = name or existing["name"]
            existing["url"] = url
            existing["nodes"] = nodes
            existing["updated"] = _now()
            existing["lastError"] = None
            profile = existing
            if data.get("active") and data["active"]["profile"] == profile_id:
                if not any(n["id"] == data["active"]["node"] for n in nodes):
                    data["active"] = None
        _save_locked(data)
    return {"profile": profile["id"], "name": profile["name"], "nodes": len(nodes)}


def _apply_refresh(profile_id: str, nodes: list[dict] | None, error: str | None) -> None:
    with locked():
        data = _load_locked()
        profile = _find_profile(data, profile_id)
        if error is not None:
            profile["lastError"] = error[:300]
        else:
            profile["nodes"] = nodes or []
            profile["updated"] = _now()
            profile["lastError"] = None
            active = data.get("active")
            if active and active["profile"] == profile_id:
                if not any(node["id"] == active["node"] for node in profile["nodes"]):
                    data["active"] = None
        _save_locked(data)


def refresh_profile(profile_id: str) -> dict:
    state = load_state()
    profile = _find_profile(state, profile_id)
    if profile.get("kind") != "subscription" or not profile.get("url"):
        raise ValueError(f"Profile is not a subscription: {profile_id}")
    try:
        nodes = _download(profile["url"])
    except (OSError, RuntimeError, ValueError) as exc:
        _apply_refresh(profile_id, None, str(exc))
        raise
    _apply_refresh(profile_id, nodes, None)
    return {"profile": profile_id, "nodes": len(nodes)}


def refresh_all(min_interval: int = 0) -> list[dict]:
    state = load_state()
    results = []
    for profile in state["profiles"]:
        if profile.get("kind") != "subscription" or not profile.get("url"):
            continue
        if min_interval > 0 and _fresh_enough(profile.get("updated"), min_interval):
            results.append(
                {"ok": True, "profile": profile["id"], "skipped": True}
            )
            continue
        try:
            results.append({"ok": True, **refresh_profile(profile["id"])})
        except (OSError, RuntimeError, ValueError) as exc:
            results.append(
                {"ok": False, "profile": profile["id"], "error": str(exc)}
            )
    return results


def _fresh_enough(updated: str | None, seconds: int) -> bool:
    if not updated:
        return False
    try:
        moment = datetime.fromisoformat(updated)
    except ValueError:
        return False
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - moment).total_seconds() < seconds


def remove_profile(profile_id: str) -> dict:
    with locked():
        data = _load_locked()
        before = len(data["profiles"])
        data["profiles"] = [
            item for item in data["profiles"] if item["id"] != profile_id
        ]
        if before == len(data["profiles"]):
            raise ValueError(f"Unknown profile: {profile_id}")
        if data.get("active") and data["active"]["profile"] == profile_id:
            data["active"] = None
        _save_locked(data)
    return {"removed": profile_id}


def remove_node(profile_id: str, node_id: str) -> dict:
    with locked():
        data = _load_locked()
        profile = _find_profile(data, profile_id)
        before = len(profile["nodes"])
        profile["nodes"] = [n for n in profile["nodes"] if n["id"] != node_id]
        if before == len(profile["nodes"]):
            raise ValueError(f"Unknown node: {node_id}")
        if not profile["nodes"] and profile["kind"] == "manual":
            data["profiles"] = [
                item for item in data["profiles"] if item["id"] != profile_id
            ]
        if (
            data.get("active")
            and data["active"]["profile"] == profile_id
            and data["active"]["node"] == node_id
        ):
            data["active"] = None
        _save_locked(data)
    return {"profile": profile_id, "removed": node_id}


# ------------------------------------------------------------------ public view


def public_state() -> dict:
    state = load_state()
    ensure_template()

    proxy_id = current_proxy_id()
    runtime_id = current_config_id()
    known = None
    if proxy_id or runtime_id:
        for profile in state["profiles"]:
            for node in profile["nodes"]:
                if node["id"] in (proxy_id, runtime_id):
                    known = {"profile": profile["id"], "node": node["id"]}
                    break
            if known:
                break

    # Config nodes get DNS plumbing added on apply, which changes their
    # runtime hash; trust the recorded selection when it still exists.
    if known is None and runtime_id:
        stored = state.get("active")
        if stored:
            for profile in state["profiles"]:
                if profile["id"] != stored.get("profile"):
                    continue
                if any(node["id"] == stored.get("node") for node in profile["nodes"]):
                    known = {"profile": profile["id"], "node": stored["node"]}
                break

    profiles = []
    for profile in state["profiles"]:
        profiles.append(
            {
                "id": profile["id"],
                "name": profile["name"],
                "kind": profile["kind"],
                "updated": profile.get("updated"),
                "lastError": profile.get("lastError"),
                "nodes": [
                    {
                        "id": node["id"],
                        "name": node["name"],
                        "host": node["host"],
                        "port": node["port"],
                        "transport": node["transport"],
                        "security": node["security"],
                        "kind": node.get("kind", "uri"),
                    }
                    for node in profile["nodes"]
                ],
            }
        )

    return {
        "profiles": profiles,
        "active": known,
        "activeKnown": known is not None,
        "configNode": proxy_id or runtime_id,
    }


# ------------------------------------------------------------------- check


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _wait_port(port: int, process: subprocess.Popen, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            with socket.create_connection(("127.0.0.1", port), 0.2):
                return True
        except OSError:
            time.sleep(0.05)
    return False


def _stop(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
        process.wait(timeout=2)
    except (OSError, subprocess.TimeoutExpired):
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except OSError:
            pass
        try:
            process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            pass


def check_node(node: dict, timeout: int = 5, probe_url: str = DEFAULT_PROBE) -> dict:
    """Measure a real tunnel round-trip through a temporary Xray SOCKS inbound."""
    xray_bin = shutil.which("xray")
    curl_bin = shutil.which("curl")
    if not xray_bin or not curl_bin:
        return {"id": node["id"], "state": "ERROR", "error": "xray or curl not found"}

    result: dict = {"id": node["id"], "name": node["name"]}

    with tempfile.TemporaryDirectory(prefix="lunar-check-") as tmp:
        port = _free_port()
        config = _probe_config(node, port)
        path = Path(tmp) / "config.json"
        path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        log_path = Path(tmp) / "xray.log"

        with open(log_path, "w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [xray_bin, "run", "-config", str(path)],
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            try:
                if not _wait_port(port, process, min(timeout, 5)):
                    if process.poll() is None:
                        result.update({"state": "TIMEOUT"})
                    else:
                        result.update(
                            {"state": "ERROR", "error": "xray failed to start"}
                        )
                    return result

                started = time.monotonic()
                probe = subprocess.run(
                    [
                        curl_bin,
                        "--socks5-hostname",
                        f"127.0.0.1:{port}",
                        "--max-time",
                        str(timeout),
                        "-sS",
                        "-o",
                        "/dev/null",
                        "-w",
                        "%{time_total}",
                        probe_url,
                    ],
                    capture_output=True,
                    text=True,
                )
                if probe.returncode == 0:
                    try:
                        elapsed_ms = int(float(probe.stdout.strip()) * 1000)
                    except ValueError:
                        elapsed_ms = int((time.monotonic() - started) * 1000)
                    result.update({"state": "ALIVE", "ms": elapsed_ms})
                elif probe.returncode == 28:
                    result.update({"state": "TIMEOUT"})
                else:
                    result.update(
                        {
                            "state": "ERROR",
                            "error": f"curl exit {probe.returncode}",
                        }
                    )
                return result
            finally:
                _stop(process)


def check_nodes(
    profile_id: str | None = None,
    node_id: str | None = None,
    jobs: int = 6,
    timeout: int = 5,
    on_result=None,
) -> list[dict]:
    state = load_state()
    todo: list[dict] = []
    for profile in state["profiles"]:
        if profile_id and profile["id"] != profile_id:
            continue
        for node in profile["nodes"]:
            if node_id and node["id"] != node_id:
                continue
            todo.append({**node, "profile": profile["id"]})

    results: list[dict] = []
    if not todo:
        return results

    with ThreadPoolExecutor(max_workers=max(1, jobs)) as pool:
        futures = {
            pool.submit(check_node, node, timeout): node for node in todo
        }
        for future in as_completed(futures):
            node = futures[future]
            try:
                item = future.result()
            except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                item = {"id": node["id"], "name": node["name"], "state": "ERROR", "error": str(exc)}
            item["profile"] = node["profile"]
            results.append(item)
            if on_result:
                on_result(item)
    return results


# ------------------------------------------------------------------ speedtest


SPEED_DOWN = "https://speed.cloudflare.com/__down?bytes={bytes}"
SPEED_UP = "https://speed.cloudflare.com/__up"


def _curl_measure(
    curl_bin: str,
    port: int,
    url: str,
    timeout: int,
    payload: bytes | None = None,
) -> dict:
    args = [
        curl_bin,
        "--socks5-hostname",
        f"127.0.0.1:{port}",
        "--connect-timeout",
        "10",
        "--max-time",
        str(timeout),
        "-sS",
        "-o",
        "/dev/null",
        "-w",
        "%{size_download} %{size_upload} %{time_total}",
    ]
    if payload is not None:
        args += ["--data-binary", "@-"]
    args.append(url)

    process = subprocess.run(args, input=payload, capture_output=True)
    parts = process.stdout.decode(errors="replace").split()
    try:
        downloaded = int(parts[0])
        uploaded = int(parts[1])
        seconds = float(parts[2])
    except (IndexError, ValueError):
        downloaded = uploaded = 0
        seconds = 0.0
    return {
        "rc": process.returncode,
        "downloaded": downloaded,
        "uploaded": uploaded,
        "seconds": seconds,
        "error": process.stderr.decode(errors="replace").strip()[:200],
    }


def _mbps(size: int, seconds: float) -> float:
    if seconds <= 0 or size <= 0:
        return 0.0
    return round(size * 8 / seconds / 1_000_000, 1)


def speedtest_node(
    profile_id: str,
    node_id: str,
    down_mb: float = 25,
    up_mb: float = 5,
    seconds: int = 8,
) -> dict:
    """Measure download/upload through a temporary Xray SOCKS tunnel.

    Each phase runs for at most ``seconds`` seconds; the size arguments are
    caps, so the result is a short real-world throughput sample rather than a
    multi-minute transfer.
    """
    state = load_state()
    _, node = _find_node(state, profile_id, node_id)

    xray_bin = shutil.which("xray")
    curl_bin = shutil.which("curl")
    result: dict = {
        "profile": profile_id,
        "id": node_id,
        "name": node["name"],
        "state": "ERROR",
    }
    if not xray_bin or not curl_bin:
        result["error"] = "xray or curl not found"
        return result

    down_bytes = int(max(0.1, down_mb) * 1024 * 1024)
    up_bytes = int(max(0, up_mb) * 1024 * 1024)
    phase = max(2, seconds)

    with tempfile.TemporaryDirectory(prefix="lunar-speed-") as tmp:
        port = _free_port()
        config = _probe_config(node, port)
        path = Path(tmp) / "config.json"
        path.write_text(json.dumps(config, ensure_ascii=False), encoding="utf-8")
        log_path = Path(tmp) / "xray.log"

        with open(log_path, "w+", encoding="utf-8") as log:
            process = subprocess.Popen(
                [xray_bin, "run", "-config", str(path)],
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
            try:
                if not _wait_port(port, process, 5):
                    result["state"] = "ERROR" if process.poll() is not None else "TIMEOUT"
                    result["error"] = "xray failed to start"
                    return result

                down = _curl_measure(
                    curl_bin,
                    port,
                    SPEED_DOWN.format(bytes=down_bytes),
                    phase,
                )
                result["down_bytes"] = down["downloaded"]
                result["down_seconds"] = round(down["seconds"], 3)
                result["down_mbps"] = _mbps(down["downloaded"], down["seconds"])
                result["down_partial"] = down["rc"] == 28
                if down["rc"] not in (0, 28):
                    result.update(
                        {
                            "state": "ERROR",
                            "stage": "download",
                            "error": down["error"] or f"curl exit {down['rc']}",
                        }
                    )
                    return result
                if down["rc"] == 28 and down["downloaded"] == 0:
                    result.update({"state": "TIMEOUT", "stage": "download"})
                    return result

                if up_bytes > 0:
                    up = _curl_measure(
                        curl_bin,
                        port,
                        SPEED_UP,
                        phase,
                        payload=b"\0" * up_bytes,
                    )
                    result["up_bytes"] = up["uploaded"]
                    result["up_seconds"] = round(up["seconds"], 3)
                    result["up_mbps"] = _mbps(up["uploaded"], up["seconds"])
                    result["up_partial"] = up["rc"] == 28
                    if up["rc"] not in (0, 28):
                        result.update(
                            {
                                "state": "ERROR",
                                "stage": "upload",
                                "error": up["error"] or f"curl exit {up['rc']}",
                            }
                        )
                        return result
                    if up["rc"] == 28 and up["uploaded"] == 0:
                        result.update({"state": "TIMEOUT", "stage": "upload"})
                        return result

                result["state"] = "OK"
                return result
            finally:
                _stop(process)
