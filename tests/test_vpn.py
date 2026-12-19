"""Use synthetic profiles and isolated network namespaces; never query the host VPN."""

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from types import ModuleType
from urllib.request import Request

import pytest


ROOT = Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "vpn-system"
CORE = ROOT / "vpn/.local/lib/lunar-vpn/xray_core.py"
LINK = "vless://00000000-0000-4000-8000-000000000001@192.0.2.1:443?security=tls&sni=example.com"


@pytest.fixture
def core(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(key, str(tmp_path))
    monkeypatch.delenv("DBUS_SESSION_BUS_ADDRESS", raising=False)
    spec = importlib.util.spec_from_file_location("vpn_test", CORE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.LOCK_HELPER = str(tmp_path / "lock")
    module.CONFIG.parent.mkdir(parents=True)
    shutil.copy(SYSTEM / "xray-base-config.json", module.TEMPLATE)
    return module


@pytest.mark.parametrize("query", ["", "security=none", "security=unknown", "security=reality",
                                   "security=tls&type=xhttp&extra=%7B%22downloadSettings%22%3A%7B%7D%7D"])
def test_reject_unsafe_transport(core: ModuleType, query: str) -> None:
    with pytest.raises(ValueError):
        core.add_link(LINK.partition("?")[0] + "?" + query)
    assert not core.CONFIG.exists()


def test_provider_config_is_rebuilt_for_apply_and_probes(core: ModuleType) -> None:
    outbound, _ = core.make_outbound(LINK)
    outbound["streamSettings"]["tlsSettings"]["allowInsecure"] = True
    provider = {
        "remarks": "Test",
        "inbounds": [{"tag": "foreign"}],
        "outbounds": [{"protocol": "freedom", "tag": "foreign"}, outbound],
        "routing": {"rules": [{"outboundTag": "foreign"}]},
        "dns": {"servers": ["foreign"]}, "api": {"tag": "foreign"},
        "log": {"dnsLog": True, "access": "foreign"},
    }
    node, = core.nodes_from_payload(json.dumps([provider]))
    assert node["name"] == "Test" and "config" not in node
    for entry in (node, {"config": provider}):
        config = core._runtime_config(entry)
        assert core._lock_compatible(config)
        assert config["log"] == {"loglevel": "warning", "dnsLog": False}
        assert config["dns"]["disableFallback"]
        assert config["routing"]["rules"][1]["outboundTag"] == "proxy"
        for result in (config, core._probe_config(entry, 1080)):
            assert "foreign" not in json.dumps(result)
            assert not result["outbounds"][0]["streamSettings"]["tlsSettings"]["allowInsecure"]
    assert not core._lock_compatible(core._runtime_config(core.node_from_uri(LINK.replace("192.0.2.1", "example.com"))))


@pytest.mark.skipif(not shutil.which("xray"), reason="requires Xray config validation")
def test_xray_accepts_local_config(core: ModuleType) -> None:
    node = core.node_from_uri(LINK)
    config = core._runtime_config(node)
    core.validate_config(config)
    core.validate_config(core._probe_config(node, 1080))
    core.write_config(config)
    assert core.current_proxy_id() == node["id"]
    assert core.CONFIG.stat().st_mode & 0o777 == 0o600


def test_subscription_origin_and_privacy(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    url = "https://one.example/path?token=sample"
    identity = core.get_hwid(url)
    assert identity == core.get_hwid("https://ONE.example:443/other")
    assert identity != core.get_hwid("https://two.example/path")
    handler = core.SubscriptionRedirect()
    request = Request(url)
    redirect = handler.redirect_request(request, None, 302, "", {}, "https://one.example/new")
    assert redirect.full_url.endswith("/new")
    for target in ("https://two.example/", "http://one.example/", "https://one.example:444/",
                   "https://user@one.example/"):
        with pytest.raises((ValueError, RuntimeError)):
            handler.redirect_request(request, None, 302, "", {}, target)

    def download(value: str) -> list[dict]:
        assert value == url
        return [core.node_from_uri(LINK)]

    monkeypatch.setattr(core, "_download", download)
    core.add_subscription(url)
    public = json.dumps(core.public_state())
    assert "token=" not in public and "vless://" not in public and identity not in public


def test_kill_switch_checks_config_but_always_allows_recovery(
    core: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = []

    def helper(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        assert args[:-1] == ["sudo", "-n", core.LOCK_HELPER]
        calls.append(args[-1])
        return subprocess.CompletedProcess(args, 0, stdout=args[-1].encode())

    monkeypatch.setattr(subprocess, "run", helper)
    with pytest.raises(RuntimeError, match="IPv4"):
        core.network_lock("on")
    core.write_config(core._runtime_config(core.node_from_uri(LINK)))
    assert core.network_lock("on") == "on"
    core.CONFIG.unlink()
    assert core.network_lock("off") == "off"
    assert calls == ["on", "off"]


def test_probe_never_retries_outside_tun(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def curl(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        assert args[:4] == ["curl", "-q", "--noproxy", "*"]
        assert args[args.index("--interface") + 1] == "if!xray0"
        calls.append(args)
        return subprocess.CompletedProcess(args, 7)

    monkeypatch.setattr(subprocess, "run", curl)
    monkeypatch.setattr(core.time, "sleep", lambda seconds: None)
    with pytest.raises(RuntimeError, match="HTTPS check"):
        core._check_tunnel(core._runtime_config(core.node_from_uri(LINK)))
    assert len(calls) == 3


def test_bypass_rejects_unsupported_input(tmp_path: Path) -> None:
    stub = tmp_path / "systemctl"
    stub.write_text("#!/bin/sh\nexit 1\n")
    stub.chmod(0o700)
    command = [ROOT / "vpn/.local/bin/vpn-bypass", "add"]
    env = {"HOME": str(tmp_path), "PATH": f"{tmp_path}:/usr/bin"}
    for value in ("2001:db8::1", "192.0.2.900", "192.0.2.0/42", "unrelated clipboard text"):
        result = subprocess.run([*command, value], env=env, text=True, capture_output=True)
        assert result.returncode and value not in result.stderr
    subprocess.run([*command, "192.0.2.0/24"], env=env, check=True)
    assert (tmp_path / ".config/vpn-bypass/ips.txt").read_text() == "192.0.2.0/24\n"


def test_same_name_nodes_keep_distinct_identities(core: ModuleType) -> None:
    first = core.node_from_uri(LINK)
    duplicate = core.nodes_from_links([LINK, LINK])
    assert [node["id"] for node in duplicate] == [first["id"]]
    second = core.node_from_uri(LINK.replace("00000001", "00000002"))
    assert core._dedupe([first, second]) == [first, second]
    assert first["id"] != second["id"]


def test_runtime_dns_rules_are_not_duplicated(core: ModuleType) -> None:
    template = json.loads(core.TEMPLATE.read_text())
    template["inbounds"][0]["settings"]["autoSystemDnsToGateway"] = True
    template["routing"] = {"rules": [{"type": "field", "inboundTag": ["tun-in"], "port": 53,
                                      "outboundTag": "dns-out"}, {"inboundTag": ["lunar-dns"],
                                      "outboundTag": "proxy"}]}
    core.TEMPLATE.write_text(json.dumps(template))
    config = core._runtime_config(core.node_from_uri(LINK))
    assert [rule["outboundTag"] for rule in config["routing"]["rules"]] == ["dns-out", "proxy"]
    assert "autoSystemDnsToGateway" not in config["inbounds"][0]["settings"]
    assert "autoSystemDnsToGateway" in json.loads(core.TEMPLATE.read_text())["inbounds"][0]["settings"]


def test_system_service_grants_tun_capabilities() -> None:
    script = (SYSTEM / "install-system.sh").read_text()
    start = script.index('cat > "$tmp/50-lunar-vpn.conf"')
    snippet = script[start:script.index("\nEOF\n", start)]
    assert "AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE" in snippet
    assert "CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE" in snippet
    assert "NoNewPrivileges=true" in snippet
    assert "Restart=on-failure" in snippet


def test_profile_encryption_and_locked_keyring(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    pytest.importorskip("cryptography.fernet")
    stored = {}

    def secret_tool(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        assert args[0] == "secret-tool"
        if args[1] == "store":
            stored[args[-1]] = kwargs["input"]
        return subprocess.CompletedProcess(args, 0, stdout=stored.get(args[-1], b""))

    monkeypatch.setattr(subprocess, "run", secret_tool)
    core.add_link(LINK)
    core.protect_profiles(True)
    core.add_link(LINK.replace("192.0.2.1", "192.0.2.2"))
    assert core.public_state()["protected"]
    encrypted = core.SERVERS.read_bytes()
    assert b"vless" not in encrypted and b"192.0.2." not in encrypted
    assert core.SERVERS.stat().st_mode & 0o777 == 0o600
    key_id, key = stored.popitem()
    assert key not in encrypted
    with pytest.raises(RuntimeError, match="keyring"):
        core.add_link(LINK)
    assert core.SERVERS.read_bytes() == encrypted
    stored[key_id] = key
    core.protect_profiles(False)
    assert LINK in core.SERVERS.read_text()
    assert len(core.load_state()["profiles"][0]["nodes"]) == 2


@pytest.mark.parametrize("failure", ["restart", "probe", "save", "none"])
@pytest.mark.parametrize("running", [False, True])
def test_apply_transaction(core: ModuleType, monkeypatch: pytest.MonkeyPatch, failure: str, running: bool) -> None:
    node = core.add_link(LINK)
    before = core.SERVERS.read_bytes()
    if running:
        core.CONFIG.write_bytes(b'{"previous":true}')
    calls = []

    def service(action: str, unit: str) -> None:
        assert unit == "xray.service"
        calls.append(action)
        if failure == "restart" and len(calls) == 1:
            raise RuntimeError("restart failed")

    def probe(config: dict) -> None:
        assert json.loads(core.CONFIG.read_bytes()) == config
        if failure == "probe":
            raise RuntimeError("probe failed")

    def fail_save(data: dict) -> None:
        raise OSError("no space")

    monkeypatch.setattr(core, "validate_config", lambda config, binary: None)
    monkeypatch.setattr(core, "_systemctl", service)
    monkeypatch.setattr(core, "_service_active", lambda: running)
    monkeypatch.setattr(core, "_check_tunnel", probe)
    if failure == "save":
        monkeypatch.setattr(core, "_save_locked", fail_save)
    if failure == "none":
        core.apply_node(node["profile"], node["node"], restart=True)
        assert calls == ["restart"]
        assert core.load_state()["active"]["node"] == node["node"]
    else:
        with pytest.raises(RuntimeError, match="restored"):
            core.apply_node(node["profile"], node["node"], restart=True)
        assert calls == ["restart", "restart" if running else "stop"]
        assert core.SERVERS.read_bytes() == before
        if running:
            assert core.CONFIG.read_bytes() == b'{"previous":true}'
        else:
            assert not core.CONFIG.exists()


def test_firewall_in_private_network_namespace() -> None:
    if not all(shutil.which(name) for name in ("ip", "unshare", "nft")):
        pytest.skip("requires iproute2, unshare and nftables")
    isolated = ["unshare", "-Urn"]
    if subprocess.run([*isolated, "nft", "-c", "add table inet lunar_test"], capture_output=True).returncode:
        pytest.skip("unprivileged network namespaces unavailable")
    script = """
import socket
import subprocess

def run(*args):
    return subprocess.check_output(args, text=True).strip()

for cmd in ("link set lo up", "link add outside type dummy", "link set outside up",
            "address add 192.0.2.1/24 dev outside", "-6 address add 2001:db8::1/64 dev outside nodad",
            "link add xray0 type dummy", "link set xray0 up", "address add 198.51.100.1/24 dev xray0"):
    run("ip", *cmd.split())

def allowed(address, port=443, mark=0):
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    with socket.socket(family, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_MARK, mark)
        try:
            sock.sendto(b"test", (address, port))
        except PermissionError:
            return False
        return True

assert allowed("192.0.2.2") and allowed("2001:db8::2")
for _ in range(2):
    run("nft", "-f", "lunar-vpn-lock.nft")
assert run("bash", "lunar-vpn-lock", "status") == "on"
assert not allowed("192.0.2.2") and not allowed("2001:db8::2")
assert not allowed("192.0.2.2", mark=0x10000000)
assert allowed("192.0.2.2", mark=0x4c550001)
assert all(not allowed("192.0.2.2", port, 0x4c550001) for port in (53, 853))
assert allowed("127.0.0.1") and allowed("198.51.100.2")
run("ip", "link", "del", "xray0")
assert not allowed("192.0.2.2")
assert run("bash", "lunar-vpn-lock", "off") == "off"
assert allowed("192.0.2.2") and allowed("2001:db8::2")
"""
    subprocess.run([*isolated, sys.executable, "-I", "-c", script], cwd=SYSTEM,
                   env={"PATH": os.environ["PATH"]}, timeout=10, check=True)
