"""Shared Xray/VLESS helpers for Lunar VPN.

Secrets (VLESS links, subscription URLs, UUIDs) live only in 0600 files and are
never returned by the public ``list`` view used by the Quickshell UI.
"""

from __future__ import annotations

import base64
import fcntl
import hashlib
import ipaddress
import json
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import tempfile
import time
import uuid
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager, nullcontext
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

if TYPE_CHECKING:
    from cryptography.fernet import Fernet

HOME = Path.home()
CONFIG = HOME / ".config/xray/config.json"
TEMPLATE = HOME / ".config/xray/template.json"
SERVERS = HOME / ".config/xray/servers.json"
LOCK_FILE = HOME / ".config/xray/.servers.lock"

LEGACY_SUB_URL = HOME / ".config/lunar-vpn/subscription-url"
LEGACY_SUB = HOME / ".local/share/lunar-vpn/subscription.txt"
HWID_DIR = HOME / ".local/share/lunar-vpn/hwids"

SUBSCRIPTION_LIMIT = int(os.environ.get("LUNAR_VPN_MAX_SUB", 16 * 1024 * 1024))
DEFAULT_PROBE = "https://cp.cloudflare.com/generate_204"
XRAY_MARK = 0x4C550001  # Reserved for the proxy socket in lunar-vpn-lock.nft.
LOCK_HELPER = "/usr/local/bin/lunar-vpn-lock"
NET_DIR = Path("/sys/class/net")
TRAFFIC_FILE = Path(os.environ.get("XDG_STATE_HOME") or HOME / ".local/state") / "lunar-vpn/traffic.json"


# ---------------------------------------------------------------- file helpers


@contextmanager
def locked(path: Path = LOCK_FILE, *, wait: bool = True) -> Iterator[None]:
    """Serialize writers without blocking traffic sampling on profile operations."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+") as handle:
        os.fchmod(handle.fileno(), 0o600)
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("VPN operation in progress. Retry when it finishes.") from None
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
    if network == "raw":
        network = "tcp"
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
        if reality.get("publicKey") or reality.get("password"):
            params["pbk"] = reality.get("publicKey") or reality["password"]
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
    if security not in ("tls", "reality"):
        raise ValueError("Lunar requires VLESS with TLS or REALITY")
    if any(ord(c) < 32 or ord(c) == 127 for values in q.values() for value in values for c in value):
        raise ValueError("Invalid control character in transport settings")
    network = qvalue(q, "type", "network", default="tcp").lower()
    if network == "raw":
        network = "tcp"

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
        if not reality.get("publicKey") or not reality.get("serverName"):
            raise ValueError("REALITY requires a public key and server name")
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
            # Do not let a provider introduce a second transport or socket options.
            if not isinstance(extra_config, dict) or any(
                key not in {"xPaddingBytes", "noGRPCHeader", "noSSEHeader", "scMaxEachPostBytes",
                            "scMinPostsIntervalMs", "scStreamUpServerSecs"}
                or type(value) not in (str, int, bool)
                for key, value in extra_config.items()
            ):
                raise ValueError("Unsupported XHTTP extra settings")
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


def _new_subscription_profile(
    name: str, url: str, nodes: list[dict], user_info: dict | None = None
) -> dict:
    return {
        "id": profile_id_from_url(url),
        "name": name or profile_name_from_url(url),
        "kind": "subscription",
        "url": url,
        "updated": _now(),
        "lastError": None,
        "userInfo": _clean_user_info(user_info),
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


def _keyring(key_id: str, new_key: bytes | None = None) -> bytes:
    """Keep the profile encryption key in the desktop Secret Service."""
    if not re.fullmatch(r"[a-f0-9]{32}", key_id):
        raise RuntimeError("Invalid VPN key reference")
    attrs = ["application", "lunar-vpn", "key", key_id]
    try:
        if new_key is not None:
            subprocess.run(["secret-tool", "store", "--label=Lunar VPN profiles", *attrs],
                           input=new_key, capture_output=True, check=True, timeout=30)
        key = subprocess.run(["secret-tool", "lookup", *attrs], stdin=subprocess.DEVNULL,
                             capture_output=True, check=True, timeout=30).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("Unlock the desktop keyring and check secret-tool") from None
    if not key or (new_key is not None and key != new_key):
        raise RuntimeError("Cannot verify the VPN key in the desktop keyring")
    return key


def _cipher(key_id: str, create: bool = False) -> Fernet:
    try:
        from cryptography.fernet import Fernet
    except ImportError:
        raise RuntimeError("Install python-cryptography for encrypted VPN profiles") from None
    return Fernet(_keyring(key_id, Fernet.generate_key() if create else None))


def _load_locked() -> dict:
    if SERVERS.exists():
        try:
            data = json.loads(SERVERS.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Cannot read {SERVERS}: {exc}") from exc
        if isinstance(data, dict) and data.get("version") == 2:
            key_id = data.get("keyId")
            if not isinstance(key_id, str) or not isinstance(data.get("encrypted"), str):
                raise RuntimeError("Invalid encrypted VPN profiles")
            cipher = _cipher(key_id)
            from cryptography.fernet import InvalidToken
            try:
                data = json.loads(cipher.decrypt(data["encrypted"].encode()))
            except (InvalidToken, ValueError):
                raise RuntimeError("Cannot decrypt VPN profiles") from None
            data["_keyId"] = key_id
        if not isinstance(data, dict) or not isinstance(data.get("profiles"), list):
            raise RuntimeError(f"Invalid state file: {SERVERS}")
        return data
    data = _migrate_locked()
    _write_json(SERVERS, data)
    return data


def load_state() -> dict:
    with locked():
        return _load_locked()


def _save_locked(data: dict, *, create_key: bool = False) -> None:
    payload = data.copy()
    key_id = payload.pop("_keyId", None)
    if key_id:
        token = _cipher(key_id, create_key).encrypt(json.dumps(payload).encode())
        payload = {"version": 2, "keyId": key_id, "encrypted": token.decode("ascii")}
    _write_json(SERVERS, payload)


def protect_profiles(enable: bool) -> None:
    """Migrate only the profile store, preserving the boot-time Xray configuration."""
    with locked():
        data = _load_locked()
        if enable == bool(data.get("_keyId")):
            return
        if enable:
            data["_keyId"] = uuid.uuid4().hex
        else:
            data.pop("_keyId")
        _save_locked(data, create_key=enable)


# --------------------------------------------------------------- template / config


def ensure_template() -> None:
    if not TEMPLATE.is_file():
        raise RuntimeError("Missing local Xray template. Rerun vpn-system/install-system.sh.")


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
    """Only enable DNS logging for an explicit local template opt-in."""
    log = config.setdefault("log", {})
    log["dnsLog"] = log.get("dnsLog") is True
    log["loglevel"] = "info" if log["dnsLog"] else "warning"

    observatory = config.get("burstObservatory")
    if isinstance(observatory, dict):
        ping = observatory.setdefault("pingConfig", {})
        ping["connectivity"] = "https://www.gstatic.com/generate_204"


def _runtime_config(node: dict) -> dict:
    ensure_template()
    try:
        config = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Invalid template: {exc}") from exc
    outbound, _ = make_outbound(_node_uri(node))
    outbound["streamSettings"]["sockopt"] = {"mark": XRAY_MARK}
    config = replace_proxy(config, outbound)
    for inbound in config.get("inbounds", []):
        if inbound.get("protocol") == "tun":
            # OS DNS queries enter TUN and are routed to Xray DNS. Avoid a
            # resolvectl dependency that fails for unprivileged services.
            settings = inbound.setdefault("settings", {})
            settings.pop("autoSystemDnsToGateway", None)
            _merge_dns(config, inbound.setdefault("tag", "tun-in"))
            break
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


def _node_uri(node: dict) -> str:
    """Extract connection parameters from cached pre-0.5.2 profiles too."""
    if node.get("config"):
        for outbound in node["config"].get("outbounds", []):
            if isinstance(outbound, dict) and outbound.get("protocol") == "vless":
                uri = _xray_uri(outbound)
                if uri:
                    return uri
                break
        raise ValueError("Invalid cached VLESS config")
    return node["uri"]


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
    return {
        "log": {"loglevel": "warning"},
        "inbounds": [_socks_inbound(port)],
        "outbounds": [make_outbound(_node_uri(node))[0]],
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

    config["dns"] = {"servers": ["https://1.1.1.1/dns-query"], "disableFallback": True,
                     "tag": "lunar-dns"}

    routing = config.setdefault("routing", {})
    rules = [
        rule for rule in routing.get("rules", [])
        if not (isinstance(rule, dict) and (
            rule.get("inboundTag") == ["lunar-dns"]
            or (rule.get("inboundTag") == [tun_tag] and rule.get("port") == 53)
        ))
    ]
    routing["rules"] = rules
    rules[:0] = [
        {
            "type": "field",
            "inboundTag": [tun_tag],
            "port": 53,
            "outboundTag": dns_tag,
        },
        {"type": "field", "inboundTag": ["lunar-dns"], "outboundTag": "proxy"},
    ]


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
        raise RuntimeError("Xray config test failed")


def _current_config() -> dict:
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return config if isinstance(config, dict) else {}


def current_proxy_id(config: dict | None = None) -> str | None:
    if config is None:
        config = _current_config()
    for outbound in config.get("outbounds") or []:
        if isinstance(outbound, dict) and outbound.get("tag") == "proxy":
            stream = outbound.get("streamSettings") or {}
            if stream.get("sockopt") == {"mark": XRAY_MARK}:
                outbound = {**outbound, "streamSettings": {k: v for k, v in stream.items() if k != "sockopt"}}
            return outbound_id(outbound)
    return None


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
    """Wait for any pending switch and rollback before acting on the service."""
    if action not in ("start", "stop", "restart"):
        raise ValueError(f"Unsupported service action: {action}")
    with locked():
        if action != "stop" and not CONFIG.is_file():
            raise RuntimeError("Apply a server before starting Xray")
        _systemctl(action, "xray.service")
        status = subprocess.run(
            ["/usr/bin/systemctl", "is-active", "xray.service"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        return {"action": action, "state": status.stdout.strip() or "unknown"}


def _lock_compatible(config: dict) -> bool:
    """Direct DNS is unavailable while locked. Require an IP bootstrap endpoint."""
    try:
        proxy = next(item for item in config["outbounds"] if item.get("tag") == "proxy")
        endpoint = proxy["settings"]["vnext"][0]
        return (proxy["protocol"] == "vless"
                and proxy["streamSettings"]["sockopt"]["mark"] == XRAY_MARK
                and ipaddress.ip_address(endpoint["address"]).version == 4
                and endpoint["port"] not in (53, 853)
                and any(i.get("protocol") == "tun" and i["settings"]["name"] == "xray0"
                        for i in config["inbounds"]))
    except (ValueError, KeyError, TypeError, IndexError, AttributeError, StopIteration):
        return False


def network_lock(action: str) -> str:
    """Operate the optional host-wide firewall independently of xray.service."""
    if action not in ("status", "on", "off"):
        raise ValueError("Invalid kill switch action")
    # Never queue activation behind a switch: a later emergency unlock
    # must not be undone by a pending request to enable the firewall.
    with locked(wait=False) if action == "on" else nullcontext():
        if action == "on" and (not CONFIG.is_file() or not _lock_compatible(json.loads(CONFIG.read_bytes()))):
            raise RuntimeError("Apply an IPv4 server on a port other than 53 or 853 with the default TUN first")
        result = subprocess.run(["sudo", "-n", LOCK_HELPER, action], capture_output=True, timeout=10)
    state = result.stdout.strip()
    if result.returncode or state not in (b"on", b"off") or (action != "status" and state != action.encode()):
        raise RuntimeError("Check the kill switch installation and nftables")
    return state.decode()


def _service_active() -> bool:
    result = subprocess.run(["/usr/bin/systemctl", "is-active", "xray.service"],
                            capture_output=True, text=True, timeout=5)
    if result.stdout.strip() not in ("active", "inactive", "failed"):
        raise RuntimeError("Cannot determine Xray state; retry once the service settles")
    return result.stdout.strip() == "active"


def _tun_name(config: dict) -> str:
    for inbound in config.get("inbounds") or []:
        if isinstance(inbound, dict) and inbound.get("protocol") == "tun":
            settings = inbound.get("settings")
            name = settings.get("name") if isinstance(settings, dict) else None
            if isinstance(name, str) and re.fullmatch(r"[\w.-]{1,15}", name) and name not in (".", ".."):
                return name
            break
    return ""


class TunnelOperationError(RuntimeError):
    """Keep the HTTPS outcome separate from the operation or rollback error."""

    def __init__(self, message: str, check: str | None) -> None:
        super().__init__(message)
        self.check = check


def _check_tunnel(config: dict) -> None:
    """Bind the HTTPS check to the TUN device. Never fall back to a direct request."""
    name = _tun_name(config)
    if not name:
        raise RuntimeError("The Xray template needs a named TUN interface")
    for attempt in range(3):
        try:
            result = subprocess.run(
                ["curl", "-q", "--noproxy", "*", "-4", "--interface", f"if!{name}", "--max-time", "4",
                 "--silent", "--fail", "--output", "/dev/null", "https://1.1.1.1/"],
                capture_output=True, timeout=6,
            )
        except subprocess.TimeoutExpired:
            raise TunnelOperationError("Tunnel HTTPS check timed out", "failed") from None
        if result.returncode == 0 and _service_active():
            return
        if attempt < 2:
            time.sleep(0.5)
    raise TunnelOperationError("Tunnel HTTPS check failed", "failed")


def probe_tunnel() -> None:
    """Check the current tunnel on explicit request, without restarting Xray."""
    with locked():
        if not _service_active():
            raise RuntimeError("Start Xray before checking the tunnel")
        _check_tunnel(json.loads(CONFIG.read_bytes()))


def _xray_version() -> str:
    xray_bin = shutil.which("xray")
    if not xray_bin:
        return ""
    try:
        result = subprocess.run(
            [xray_bin, "version"], capture_output=True, text=True, timeout=3
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    if result.returncode:
        return ""
    output = result.stdout or result.stderr
    line = next((item.strip() for item in output.splitlines() if item.strip()), "")
    return re.sub(r"[\x00-\x1f\x7f]", "", line)[:160]


def diagnostics() -> dict:
    """Read only non-secret runtime facts for the diagnostics section."""
    config = _current_config()
    tun = _tun_name(config)
    return {
        "xrayVersion": _xray_version(),
        "tun": tun,
        "tunPresent": bool(tun and (NET_DIR / tun).is_dir()),
    }


# -------------------------------------------------------------- TUN accounting


def _revision(path: Path) -> tuple[int, int] | None:
    try:
        info = path.stat()
        return info.st_ino, info.st_mtime_ns
    except FileNotFoundError:
        return None


def traffic_history(action: str) -> None:
    """The presence of the private daily totals file opts in to persistence."""
    with locked(TRAFFIC_FILE.with_suffix(".lock")):
        if action == "off":
            TRAFFIC_FILE.unlink(missing_ok=True)
        elif (action == "on" and not TRAFFIC_FILE.exists()) or (action == "reset" and TRAFFIC_FILE.exists()):
            _write_json(TRAFFIC_FILE, {"days": {}})


def _stats_target(config: dict) -> tuple[str, str] | None:
    """Use only an explicitly configured local StatsService and the TUN inbound."""
    api = config.get("api")
    if not isinstance(api, dict) or not isinstance(api.get("services"), list) or "StatsService" not in api["services"]:
        return None
    address = api.get("listen")
    if not isinstance(address, str) or not re.fullmatch(r"(?:127\.0\.0\.1|\[::1\]):[1-9][0-9]{0,4}", address):
        return None
    if int(address.rsplit(":", 1)[1]) > 65535:
        return None
    for inbound in config.get("inbounds") or []:
        if isinstance(inbound, dict) and inbound.get("protocol") == "tun":
            tag = inbound.get("tag")
            if isinstance(tag, str) and tag:
                return address, f"inbound>>>{tag}>>>traffic>>>"
            break
    return None


def _stats_counters(address: str, prefix: str) -> tuple[int, int]:
    """Read both directions in one non-resetting query. Protobuf omits zero values."""
    result = subprocess.run(
        ["xray", "api", "statsquery", "--server=" + address, "-timeout", "1", "-pattern", prefix],
        capture_output=True, check=True, timeout=1.5,
    )
    data = json.loads(result.stdout)
    if not isinstance(data, dict) or not isinstance(data.get("stat"), list):
        raise ValueError("Missing Xray counters")
    counters = {}
    for entry in data["stat"]:
        if not isinstance(entry, dict):
            continue
        name = entry.get("name")
        if name in (prefix + "downlink", prefix + "uplink"):
            value = str(entry.get("value", 0))
            if not re.fullmatch(r"[0-9]{1,19}", value):
                raise ValueError("Invalid Xray counter")
            counters[name] = int(value)
    if len(counters) != 2:
        raise ValueError("Incomplete Xray counters")
    return counters[prefix + "downlink"], counters[prefix + "uplink"]


class _Traffic:
    """One sampler per desktop user, independent of panels and editor windows."""

    def __init__(self) -> None:
        self.config: tuple[int, int] | None = None
        self.interface: Path | None = None
        self.stats_target: tuple[str, str] | None = None
        self.use_stats = False
        self.previous: tuple[int, int, int, float] | None = None
        self.next_check = 0.0
        self.session: dict = {}
        self.history: tuple[int, int] | None = None
        self.pending: dict[str, dict[str, int]] = {}
        self.next_save = 0.0
        self.save_error = False

    def counters(self) -> tuple[int, int, int] | None:
        revision = _revision(CONFIG)
        if revision != self.config:
            self.config = revision
            self.previous = None
            config = _current_config() if revision else {}
            self.stats_target = _stats_target(config)
            name = _tun_name(config)
            self.interface = NET_DIR / name if name else None
        device = self.interface
        if not device or not (device / "tun_flags").is_file():
            return None
        index = int((device / "ifindex").read_text())
        if not self.previous or self.previous[0] != index or time.monotonic() >= self.next_check:
            if not _service_active():
                return None
            self.next_check = time.monotonic() + 15
        if not self.previous or self.previous[0] != index:
            self.use_stats = bool(self.stats_target)
        counters = None
        if self.use_stats and self.stats_target:
            try:
                counters = _stats_counters(*self.stats_target)
            except (OSError, ValueError, subprocess.SubprocessError):
                # Never subtract one source from another. Retry on the next session.
                self.previous = None
                self.use_stats = False
        if counters is None:
            counters = (int((device / "statistics/rx_bytes").read_text()),
                        int((device / "statistics/tx_bytes").read_text()))
        if int((device / "ifindex").read_text()) != index:
            return None
        return index, *counters

    def sample(self, counters: tuple[int, int, int] | None, now: float, today: date) -> None:
        old = self.previous
        self.previous = (*counters, now) if counters else None
        if not counters:
            self.session = {}
            return
        index, rx, tx = counters
        if not old or index != old[0] or rx < old[1] or tx < old[2] or now <= old[3]:
            self.session = {"source": "xray" if self.use_stats else "tun",
                            "down": [0], "up": [0], "rx": 0, "tx": 0, "ms": 0,
                            "peakDown": 0, "peakUp": 0}
            return
        elapsed = now - old[3]
        delta = {"rx": rx - old[1], "tx": tx - old[2], "ms": round(elapsed * 1000)}
        for key, amount in delta.items():
            self.session[key] += amount
        for field, peak, key in (("down", "peakDown", "rx"), ("up", "peakUp", "tx")):
            rate = round(delta[key] / elapsed)
            self.session[field] = (self.session[field] + [rate])[-61:]
            self.session[peak] = max(self.session[peak], rate)
        if self.history:
            day = self.pending.setdefault(today.isoformat(), {"rx": 0, "tx": 0, "ms": 0})
            for key, amount in delta.items():
                day[key] += amount

    def save(self, now: float, today: date, force: bool = False) -> None:
        """Batch disk writes. Never replay a batch across a reset or opt-out."""
        try:
            revision = _revision(TRAFFIC_FILE)
            if self.history != revision:
                self.history = revision
                self.pending.clear()
                self.save_error = False
                self.next_save = now
            if not revision or (not force and now < self.next_save):
                return
            self.next_save = now + 15
            with locked(TRAFFIC_FILE.with_suffix(".lock")):
                if revision != _revision(TRAFFIC_FILE):
                    return
                stored = json.loads(TRAFFIC_FILE.read_bytes())["days"]
                if not isinstance(stored, dict):
                    raise ValueError("Invalid daily totals")
                cutoff = (today - timedelta(days=29)).isoformat()
                days = {k: v for k, v in stored.items() if cutoff <= k <= today.isoformat()}
                for key, delta in self.pending.items():
                    if cutoff <= key <= today.isoformat():
                        day = days.setdefault(key, {"rx": 0, "tx": 0, "ms": 0})
                        for field, amount in delta.items():
                            day[field] += amount
                if self.pending or len(days) != len(stored):
                    _write_json(TRAFFIC_FILE, {"days": days})
                    self.history = _revision(TRAFFIC_FILE)
                self.pending.clear()
                self.save_error = False
        except (OSError, ValueError, TypeError, KeyError):
            self.save_error = True


def watch_traffic() -> None:
    """Publish a private, volatile graph until the shell closes its stdin pipe."""
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if not runtime:
        raise RuntimeError("Missing XDG_RUNTIME_DIR")
    snapshot = Path(runtime) / "lunar-vpn-traffic.json"
    with snapshot.with_suffix(".lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        meter = _Traffic()
        snapshot.unlink(missing_ok=True)
        try:
            while True:
                start = time.monotonic()
                try:
                    counters = meter.counters()
                except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired):
                    counters = None
                now, today = time.monotonic(), date.today()
                was_active = bool(meter.session)
                meter.sample(counters, now, today)
                meter.save(now, today, force=was_active and not counters)
                if meter.session:
                    _write_json(snapshot, {**meter.session, "time": round(time.time() * 1000),
                                           "saveError": meter.save_error})
                elif was_active:
                    snapshot.unlink(missing_ok=True)
                if select.select([0], [], [], max(0.0, start + 1 - time.monotonic()))[0]:
                    break
        finally:
            snapshot.unlink(missing_ok=True)
            meter.save(time.monotonic(), date.today(), force=True)


def _restore_config(previous: bytes | None, *, restart: bool, was_active: bool) -> None:
    try:
        if previous is None:
            CONFIG.unlink(missing_ok=True)
        else:
            _atomic_write(CONFIG, previous)
    finally:
        # A failed file restore must not leave a trial running if we started it.
        if restart and not was_active:
            _systemctl("stop", "xray.service")
            if _service_active():
                raise RuntimeError("Xray is still running after stop")
    if was_active:
        _restart_service()
        time.sleep(0.3)
        if not _service_active():
            _systemctl("stop", "xray.service")
            raise RuntimeError("Service stopped: the previous configuration also failed")


@contextmanager
def applied_config(config: dict, restart: bool, xray_bin: str = "xray") -> Iterator[None]:
    """Keep the previous configuration in memory until the caller commits its selection."""
    if restart and not _tun_name(config):
        raise RuntimeError("The Xray template needs a named TUN interface")
    validate_config(config, xray_bin)
    if not _lock_compatible(config) and Path(LOCK_HELPER).is_file() and network_lock("status") == "on":
        raise RuntimeError("The server is incompatible with the active kill switch")
    previous = CONFIG.read_bytes() if CONFIG.exists() else None
    was_active = restart and _service_active()
    if was_active and previous is None:
        raise RuntimeError("Cannot restore the running Xray configuration")
    _write_json(CONFIG, config)
    check = None
    try:
        if restart:
            _restart_service()
            _check_tunnel(config)
            check = "passed"
        yield
    except Exception as exc:
        if isinstance(exc, TunnelOperationError):
            check = exc.check
        try:
            _restore_config(previous, restart=restart, was_active=was_active)
        except Exception:
            raise TunnelOperationError("Xray rollback failed. Check the configuration and service.", check) from None
        raise TunnelOperationError(f"Previous Xray configuration restored. {exc}", check) from None


def apply_node(profile_id: str, node_id: str, restart: bool = False) -> dict:
    """Commit the selection only after a requested restart and tunnel check succeed."""
    with locked():
        data = _load_locked()
        _, node = _find_node(data, profile_id, node_id)
        with applied_config(_runtime_config(node), restart):
            data["active"] = {"profile": profile_id, "node": node_id}
            _save_locked(data)
    return {"profile": profile_id, "node": node_id, "name": node["name"]}


def _restart_service() -> None:
    _systemctl("restart", "xray.service")


# ------------------------------------------------------------ subscription fetch


def _origin(url: str) -> tuple[str, int]:
    try:
        parsed = urlsplit(url)
        if (parsed.scheme == "https" and parsed.hostname and parsed.username is None
                and parsed.port != 0 and not any(c.isspace() or ord(c) < 32 for c in url)):
            return parsed.hostname, parsed.port or 443
    except ValueError:
        pass
    raise ValueError("Expected an HTTPS subscription URL without user information")


class SubscriptionRedirect(HTTPRedirectHandler):
    """Keep device headers and subscription traffic on the initial HTTPS origin."""

    def redirect_request(self, req: Request, fp: object, code: int, msg: str,
                         headers: object, newurl: str) -> Request | None:
        if _origin(req.full_url) != _origin(newurl):
            raise RuntimeError("Cross-origin subscription redirect blocked")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def get_hwid(url: str) -> str:
    """Use a separate random ID per HTTPS origin, independent of the legacy HWID."""
    host, port = _origin(url)
    path = HWID_DIR / hashlib.sha256(f"{host}:{port}".encode()).hexdigest()
    with locked():
        HWID_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            _atomic_write(path, uuid.uuid4().hex.encode())
        value = path.read_text(encoding="ascii").strip()
        if not re.fullmatch(r"[0-9a-f]{32}", value):
            raise RuntimeError("Invalid VPN provider device ID")
        return value


_USERINFO_FIELDS = ("upload", "download", "total", "expire", "reset")
_MAX_USERINFO_BYTES = 2**63 - 1
_MIN_TIMESTAMP = 946684800  # 2000-01-01T00:00:00Z
_MAX_TIMESTAMP = 253402300799  # 9999-12-31T23:59:59Z


def _clean_user_info(value: object) -> dict[str, int] | None:
    """Keep only provider counters and Unix dates, including explicit unlimited values."""
    if not isinstance(value, dict):
        return None
    clean: dict[str, int] = {}
    for key in _USERINFO_FIELDS:
        number = value.get(key)
        if type(number) is not int:
            continue
        if key in ("expire", "reset"):
            if not (_MIN_TIMESTAMP <= number <= _MAX_TIMESTAMP or (key == "expire" and number == 0)):
                continue
        elif not 0 <= number <= _MAX_USERINFO_BYTES:
            continue
        clean[key] = number
    return clean or None


def _parse_user_info(raw: str | None) -> dict[str, int] | None:
    """Ignore ambiguous fields, including duplicates across multiple headers."""
    values: dict[str, int | None] = {}
    for part in re.split(r"[;,]", raw or ""):
        key, separator, value = part.partition("=")
        key = key.strip().lower()
        if separator and key in _USERINFO_FIELDS:
            text = value.strip()
            values[key] = int(text) if key not in values and re.fullmatch(r"[0-9]{1,19}", text) else None
    return _clean_user_info(values)


def _fetch_subscription(url: str, timeout: int = 30) -> tuple[bytes, str | None]:
    headers = {
        "User-Agent": "Lunar-VPN/0.6.0",
        "x-hwid": get_hwid(url),
        "x-device-os": "Linux",
        "x-device-model": "Linux Desktop",
    }
    request = Request(url, headers=headers, method="GET")
    try:
        with build_opener(SubscriptionRedirect()).open(request, timeout=timeout) as response:
            body = response.read(SUBSCRIPTION_LIMIT + 1)
            if len(body) > SUBSCRIPTION_LIMIT:
                raise RuntimeError(
                    "Subscription response exceeds "
                    f"{SUBSCRIPTION_LIMIT // (1024 * 1024)} MiB."
                )
            if response.status != 200:
                raise RuntimeError(
                    f"Subscription server returned HTTP {response.status}."
                )
            userinfo = ";".join(response.headers.get_all("Subscription-Userinfo") or [])
    except HTTPError as exc:
        raise RuntimeError(f"Subscription request failed: HTTP {exc.code}.") from None
    except (URLError, OSError, ValueError):
        raise RuntimeError("Subscription request failed. Check HTTPS and redirects.") from None

    if not body.strip():
        raise RuntimeError("Subscription server returned an empty response.")
    return body, userinfo


def fetch_subscription(url: str, timeout: int = 30) -> bytes:
    """Fetch a subscription payload as bytes for the legacy CLI."""
    return _fetch_subscription(url, timeout)[0]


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
            for outbound in item["outbounds"]:
                if not isinstance(outbound, dict):
                    continue
                try:
                    uri = _xray_uri(outbound)
                    if uri:
                        node = node_from_uri(uri)
                        if item.get("remarks"):
                            node["name"] = str(item["remarks"])
                        nodes.append(node)
                except (ValueError, TypeError, AttributeError):
                    continue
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


def _download(url: str) -> tuple[list[dict], dict | None]:
    body, userinfo_header = _fetch_subscription(url)
    try:
        text = body.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise RuntimeError(f"Subscription is not UTF-8 text: {exc}") from None
    return nodes_from_payload(text), _parse_user_info(userinfo_header)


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


def _subscription_name(name: str) -> str:
    name = name.strip()
    if not name or len(name) > 80 or not name.isprintable():
        raise ValueError("Invalid subscription name")
    return name


def rename_subscription(profile_id: str, name: str) -> None:
    """Change only the local label; keep the subscription identity and cache."""
    with locked():
        data = _load_locked()
        profile = _find_profile(data, profile_id)
        if profile["kind"] != "subscription":
            raise ValueError("Expected a subscription")
        profile["name"] = _subscription_name(name)
        _save_locked(data)


def add_subscription(url: str, name: str = "") -> dict:
    if name:
        name = _subscription_name(name)
    url = url.strip()
    if not url.startswith("https://"):
        raise RuntimeError("Only HTTPS subscription URLs are accepted.")
    nodes, user_info = _download(url)
    profile_id = profile_id_from_url(url)
    with locked():
        data = _load_locked()
        existing = next(
            (item for item in data["profiles"] if item["id"] == profile_id), None
        )
        if existing is None:
            profile = _new_subscription_profile(name, url, nodes, user_info)
            data["profiles"].append(profile)
        else:
            existing["name"] = name or existing["name"]
            existing["url"] = url
            existing["nodes"] = nodes
            existing["userInfo"] = _clean_user_info(user_info)
            existing["updated"] = _now()
            existing["lastError"] = None
            profile = existing
            if data.get("active") and data["active"]["profile"] == profile_id:
                if not any(n["id"] == data["active"]["node"] for n in nodes):
                    data["active"] = None
        _save_locked(data)
    return {"profile": profile["id"], "name": profile["name"], "nodes": len(nodes)}


def _apply_refresh(
    profile_id: str,
    nodes: list[dict] | None,
    error: str | None,
    user_info: dict | None = None,
) -> None:
    with locked():
        data = _load_locked()
        profile = _find_profile(data, profile_id)
        if error is not None:
            profile["lastError"] = error[:300]
        else:
            profile["nodes"] = nodes or []
            profile["userInfo"] = _clean_user_info(user_info)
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
        nodes, user_info = _download(profile["url"])
    except (OSError, RuntimeError, ValueError) as exc:
        _apply_refresh(profile_id, None, str(exc))
        raise
    _apply_refresh(profile_id, nodes, None, user_info=user_info)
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


def set_favorite(profile_id: str, node_id: str, enabled: bool) -> None:
    """Pin one connection in its own profile, preserving provider order."""
    with locked():
        data = _load_locked()
        profile, _ = _find_node(data, profile_id, node_id)
        favorites = set(profile.get("favorites", []))
        if enabled:
            favorites.add(node_id)
        else:
            favorites.discard(node_id)
        profile["favorites"] = sorted(favorites)
        _save_locked(data)


UI_DEFAULTS = {"showEndpoints": True, "groupServers": True, "showTraffic": True}


def set_interface_option(key: str, enabled: bool) -> None:
    """Save a single VPN display option in the private profile store."""
    if key not in UI_DEFAULTS or type(enabled) is not bool:
        raise ValueError("Invalid VPN display option")
    with locked():
        data = _load_locked()
        data.setdefault("interface", {})[key] = enabled
        _save_locked(data)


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
        if node_id in profile.get("favorites", []):
            profile["favorites"].remove(node_id)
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


def _public_user_info(profile: dict) -> dict | None:
    if profile.get("kind") != "subscription":
        return None
    clean = _clean_user_info(profile.get("userInfo"))
    if clean is None:
        return None
    if "upload" in clean and "download" in clean:
        clean["used"] = clean["upload"] + clean["download"]
        if clean.get("total"):
            clean["remaining"] = max(0, clean["total"] - clean["used"])
    return clean


def public_state() -> dict:
    with locked():
        state = _load_locked()
        config = _current_config()
    proxy_id = current_proxy_id(config)
    runtime_id = config_id(config) if config else None
    known = None
    # Prefer the selected profile when the same node is saved more than once.
    # The runtime configuration must still match.
    selected = (state.get("active") or {}).get("profile")
    candidates = sorted(state["profiles"], key=lambda p: p["id"] != selected)
    if proxy_id or runtime_id:
        for profile in candidates:
            for node in profile["nodes"]:
                if node["id"] in (proxy_id, runtime_id):
                    known = {"profile": profile["id"], "node": node["id"]}
                    break
            if known:
                break

    # Legacy cached provider configs have a different ID from the rebuilt proxy.
    # Never label a stale recorded selection as the current server.
    if known is None and proxy_id:
        for profile in candidates:
            for node in profile["nodes"]:
                if not node.get("config"):
                    continue
                try:
                    if node_from_uri(_node_uri(node))["id"] == proxy_id:
                        known = {"profile": profile["id"], "node": node["id"]}
                        break
                except (ValueError, TypeError, AttributeError):
                    continue
            if known:
                break

    profiles = []
    for profile in state["profiles"]:
        favorites = set(profile.get("favorites", []))
        profiles.append(
            {
                "id": profile["id"],
                "name": profile["name"],
                "kind": profile["kind"],
                "updated": profile.get("updated"),
                "lastError": "Refresh failed" if profile.get("lastError") else None,
                "userInfo": _public_user_info(profile),
                "nodes": [
                    {
                        "id": node["id"],
                        "name": node["name"],
                        "host": node["host"],
                        "port": node["port"],
                        "transport": node["transport"],
                        "security": node["security"],
                        "kind": node.get("kind", "uri"),
                        "favorite": node["id"] in favorites,
                    }
                    for node in profile["nodes"]
                ],
            }
        )

    return {
        "tun": _tun_name(config),
        "interface": {k: state.get("interface", {}).get(k, v) for k, v in UI_DEFAULTS.items()},
        "protected": bool(state.get("_keyId")),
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


def _cancelled(cancel) -> bool:
    return cancel is not None and cancel.is_set()


def _wait_port(port: int, process: subprocess.Popen, timeout: float, cancel=None) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _cancelled(cancel):
            return False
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


def check_node(
    node: dict, timeout: int = 5, probe_url: str = DEFAULT_PROBE, cancel=None
) -> dict:
    """Measure a real tunnel round-trip through a temporary Xray SOCKS inbound."""
    result: dict = {"id": node["id"], "name": node["name"]}
    if _cancelled(cancel):
        result.update({"state": "CANCELLED"})
        return result
    xray_bin = shutil.which("xray")
    curl_bin = shutil.which("curl")
    if not xray_bin or not curl_bin:
        return {"id": node["id"], "state": "ERROR", "error": "xray or curl not found"}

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
                if not _wait_port(port, process, min(timeout, 5), cancel):
                    if _cancelled(cancel):
                        result.update({"state": "CANCELLED"})
                    elif process.poll() is None:
                        result.update({"state": "TIMEOUT"})
                    else:
                        result.update(
                            {"state": "ERROR", "error": "xray failed to start"}
                        )
                    return result

                started = time.monotonic()
                probe = subprocess.Popen(
                    [
                        curl_bin,
                        "-q", "--noproxy", "",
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
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    start_new_session=True,
                )
                while probe.poll() is None:
                    if _cancelled(cancel):
                        _stop(probe)
                        result.update({"state": "CANCELLED"})
                        return result
                    time.sleep(0.05)
                stdout, stderr = probe.communicate()
                if probe.returncode == 0:
                    try:
                        elapsed_ms = int(float(stdout.strip()) * 1000)
                    except ValueError:
                        elapsed_ms = int((time.monotonic() - started) * 1000)
                    result.update({"state": "ALIVE", "ms": elapsed_ms})
                elif probe.returncode == 28:
                    result.update({"state": "TIMEOUT"})
                else:
                    detail = stderr.strip()[:120]
                    result.update(
                        {
                            "state": "ERROR",
                            "error": f"curl exit {probe.returncode}"
                            + (f": {detail}" if detail else ""),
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
    cancel=None,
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

    executor = ThreadPoolExecutor(max_workers=max(1, jobs))
    futures = {
        executor.submit(check_node, node, timeout, DEFAULT_PROBE, cancel): node
        for node in todo
    }
    pending = set(futures)
    cancelled = False
    try:
        while pending and not _cancelled(cancel):
            done, pending = wait(pending, timeout=0.1, return_when=FIRST_COMPLETED)
            for future in done:
                if _cancelled(cancel):
                    cancelled = True
                    break
                node = futures[future]
                try:
                    item = future.result()
                except Exception as exc:  # noqa: BLE001 - surfaced to the UI
                    item = {"id": node["id"], "name": node["name"], "state": "ERROR", "error": str(exc)}
                if item.get("state") == "CANCELLED":
                    continue
                item["profile"] = node["profile"]
                results.append(item)
                if on_result:
                    on_result(item)
            if cancelled:
                break
        if cancelled or _cancelled(cancel):
            for future in futures:
                future.cancel()
            executor.shutdown(wait=False, cancel_futures=True)
        else:
            executor.shutdown(wait=True)
    except BaseException:
        for future in futures:
            future.cancel()
        executor.shutdown(wait=False, cancel_futures=True)
        raise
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
        "-q", "--noproxy", "",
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
