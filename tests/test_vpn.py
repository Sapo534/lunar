"""Use synthetic profiles and isolated network namespaces; never query the host VPN."""

import importlib.util
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from email.message import Message
from io import BytesIO
from types import ModuleType
from urllib.request import Request
from urllib.response import addinfourl

import pytest


ROOT = Path(__file__).resolve().parents[1]
SYSTEM = ROOT / "vpn-system"
CORE = ROOT / "vpn/.local/lib/lunar-vpn/xray_core.py"
LINK = "vless://00000000-0000-4000-8000-000000000001@192.0.2.1:443?security=tls&sni=example.com"


@pytest.fixture
def core(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    for key in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME"):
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

    def download(value: str) -> tuple[list[dict], dict | None]:
        assert value == url
        return [core.node_from_uri(LINK)], None

    monkeypatch.setattr(core, "_download", download)
    core.add_subscription(url)
    state = core.public_state()
    assert state["profiles"][0]["userInfo"] is None
    public = json.dumps(state)
    assert "token=" not in public and "vless://" not in public and identity not in public


def test_subscription_userinfo_parsing(core: ModuleType) -> None:
    parse = core._parse_user_info
    assert parse(None) is None
    assert parse("") is None
    assert parse("upload=oops; download=1.5; total=-1; expire=tomorrow") is None
    assert parse(
        "Upload=100; DOWNLOAD=200; Total=1000; Expire=1893456000; "
        "Reset=1893459600; other=ignored"
    ) == {
        "upload": 100,
        "download": 200,
        "total": 1000,
        "expire": 1893456000,
        "reset": 1893459600,
    }
    assert parse("upload=1; upload=2; download=3; total=0; expire=0") == {
        "download": 3,
        "total": 0,
        "expire": 0,
    }
    assert parse("upload=1; reset=30") == {"upload": 1}
    assert parse("upload=1; reset=0") == {"upload": 1}
    assert parse("upload=1; expire=30") == {"upload": 1}
    assert parse("upload=99999999999999999999; download=5") == {"download": 5}


def test_fetch_subscription_reads_userinfo_from_same_response(
    core: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://test.invalid/list"
    headers = Message()
    headers["subscription-userinfo"] = "Upload=10; download=20; total=100; expire=1893456000"
    headers["Subscription-Userinfo"] = "reset=1893459600"
    calls = []

    class Opener:
        def open(self, request: Request, timeout: int) -> addinfourl:
            calls.append(request.full_url)
            return addinfourl(BytesIO(LINK.encode()), headers, url, 200)

    monkeypatch.setattr(core, "build_opener", lambda handler: Opener())
    nodes, info = core._download(url)
    assert calls == [url]
    assert core.fetch_subscription(url) == LINK.encode()
    assert [node["id"] for node in nodes] == [core.node_from_uri(LINK)["id"]]
    assert info == {
        "upload": 10,
        "download": 20,
        "total": 100,
        "expire": 1893456000,
        "reset": 1893459600,
    }


def test_subscription_userinfo_public_state_whitelist(core: ModuleType) -> None:
    def public(value: object) -> dict | None:
        return core._public_user_info({"kind": "subscription", "userInfo": value})

    counters = {"upload": 5, "download": 7, "total": 10}
    assert public({**counters, "used": 999, "remaining": 999, "extra": "ignored"}) == {
        **counters, "used": 12, "remaining": 0,
    }
    assert public({"upload": 0, "download": 0}) == {"upload": 0, "download": 0, "used": 0}
    assert public({"upload": 5, "total": 100}) == {"upload": 5, "total": 100}
    assert public({"download": 7, "total": 100}) == {"download": 7, "total": 100}
    assert public({"upload": True, "download": -1, "total": "x"}) is None
    assert public("garbage") is None


def test_subscription_userinfo_refresh_lifecycle(
    core: ModuleType, monkeypatch: pytest.MonkeyPatch,
) -> None:
    nodes = core.nodes_from_links([LINK])
    url = "https://test.invalid/list"
    responses: list[tuple[list[dict], dict | None] | Exception] = [
        (nodes, {"upload": 10, "download": 20, "total": 100, "expire": 0}),
    ]

    def download(value: str) -> tuple[list[dict], dict | None]:
        assert value == url
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(core, "_download", download)
    profile_id = core.add_subscription(url)["profile"]
    assert core.public_state()["profiles"][0]["userInfo"] == {
        "upload": 10, "download": 20, "total": 100, "expire": 0, "used": 30, "remaining": 70,
    }

    responses.append(
        (nodes, {"upload": 30, "download": 40, "total": 0, "expire": 1893456000})
    )
    core.add_subscription(url)
    before = core.public_state()["profiles"][0]
    assert before["userInfo"] == {
        "upload": 30, "download": 40, "total": 0, "expire": 1893456000, "used": 70,
    }
    responses.append(RuntimeError("Subscription request failed."))
    with pytest.raises(RuntimeError, match="Subscription request failed"):
        core.refresh_profile(profile_id)
    failed = core.public_state()["profiles"][0]
    assert failed["userInfo"] == before["userInfo"]
    assert failed["updated"] == before["updated"]
    assert failed["lastError"] == "Refresh failed"

    responses.append((nodes, None))
    core.refresh_profile(profile_id)
    cleared = core.public_state()["profiles"][0]
    assert cleared["userInfo"] is None
    assert cleared["lastError"] is None

    responses.append((nodes, {"upload": 1, "download": 2}))
    core.add_subscription(url)
    assert core.public_state()["profiles"][0]["userInfo"]["used"] == 3
    responses.append((nodes, None))
    core.add_subscription(url)
    assert core.public_state()["profiles"][0]["userInfo"] is None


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
    with pytest.raises(core.TunnelOperationError, match="HTTPS check") as error:
        core._check_tunnel(core._runtime_config(core.node_from_uri(LINK)))
    assert error.value.check == "failed"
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


def test_vpn_interface_and_favorites(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    first = core.add_link(LINK)
    nodes = core.nodes_from_links([LINK, LINK.replace("192.0.2.1", "192.0.2.2")])
    monkeypatch.setattr(core, "_download", lambda url: (nodes, None))
    sub = core.add_subscription("https://test.invalid/list")
    core.set_favorite(sub["profile"], first["node"], True)
    core.refresh_profile(sub["profile"])
    core.set_interface_option("showEndpoints", False)
    state = core.public_state()
    manual, provider = state["profiles"]
    assert not manual["nodes"][0]["favorite"]
    assert [node["favorite"] for node in provider["nodes"]] == [True, False]
    assert state["interface"] == {"showEndpoints": False, "groupServers": True, "showTraffic": True}
    with pytest.raises(ValueError):
        core.set_interface_option("active", True)
    with pytest.raises(ValueError):
        core.set_favorite(sub["profile"], "unknown", True)
    core.remove_node(sub["profile"], first["node"])
    core.refresh_profile(sub["profile"])
    assert not core.public_state()["profiles"][1]["nodes"][0]["favorite"]
    assert not core.CONFIG.exists()


def test_subscription_label_and_selected_profile(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    manual = core.add_link(LINK)
    monkeypatch.setattr(
        core, "_download", lambda url: (core.nodes_from_links([LINK]), None)
    )
    profile = core.add_subscription("https://test.invalid/list", "Original")["profile"]
    monkeypatch.setattr(core, "validate_config", lambda *args: None)
    core.apply_node(profile, manual["node"])
    runtime = core.CONFIG.read_bytes()
    before = core.SERVERS.read_bytes()
    for name in ("", "  ", "one\ntwo", "x" * 81):
        with pytest.raises(ValueError):
            core.rename_subscription(profile, name)
    with pytest.raises(ValueError):
        core.rename_subscription("manual", "Different")
    assert core.SERVERS.read_bytes() == before
    library = Path.home() / ".local/lib/lunar-vpn"
    library.mkdir(parents=True)
    shutil.copy(CORE, library)
    subprocess.run([ROOT / "vpn/.local/bin/xray-servers", "rename", profile],
                   input="  New label  \n", text=True, check=True)
    core.refresh_profile(profile)
    state = core.public_state()
    assert state["profiles"][1]["name"] == "New label"
    assert state["active"] == {"profile": profile, "node": manual["node"]}
    assert core.CONFIG.read_bytes() == runtime
    core.write_config(core._runtime_config(core.node_from_uri(LINK.replace("192.0.2.1", "192.0.2.3"))))
    assert core.public_state()["active"] is None


def test_manual_tunnel_probe(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    config = core._runtime_config(core.node_from_uri(LINK))
    core.write_config(config)
    monkeypatch.setattr(core, "_service_active", lambda: False)
    calls = []
    monkeypatch.setattr(core, "_check_tunnel", calls.append)
    with pytest.raises(RuntimeError, match="Start Xray"):
        core.probe_tunnel()
    assert not calls
    monkeypatch.setattr(core, "_service_active", lambda: True)
    core.probe_tunnel()
    assert calls == [config]
    assert core.public_state()["tun"] == "xray0"
    config["inbounds"][0]["settings"]["name"] = "../bad"
    core.write_config(config)
    assert not core.public_state()["tun"]


def test_probe_cli_reports_only_attempted_checks(
    core: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    core.write_config(core._runtime_config(core.node_from_uri(LINK)))
    monkeypatch.setitem(sys.modules, "xray_core", core)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    monkeypatch.setattr(sys, "dont_write_bytecode", True)
    monkeypatch.setattr(sys, "argv", ["xray-servers", "probe"])
    main = runpy.run_path(str(ROOT / "vpn/.local/bin/xray-servers"))["main"]
    monkeypatch.setattr(core, "_service_active", lambda: False)
    assert main() == 1
    assert not capsys.readouterr().out

    def timeout(args: list[str], **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(args, 6)

    monkeypatch.setattr(core, "_service_active", lambda: True)
    monkeypatch.setattr(subprocess, "run", timeout)
    assert main() == 1
    output = capsys.readouterr()
    assert json.loads(output.out) == {"check": "failed"}
    assert "timed out" in output.err


def test_traffic_counters(core: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    core.NET_DIR = tmp_path / "net"
    tun = core.NET_DIR / "test0"
    (tun / "statistics").mkdir(parents=True)
    (tun / "statistics/rx_bytes").write_text("1024")
    (tun / "statistics/tx_bytes").write_text("256")
    (tun / "ifindex").write_text("4")
    monkeypatch.setattr(core, "_service_active", lambda: False)
    meter = core._Traffic()
    assert meter.counters() is None
    core.write_config({"inbounds": [{"protocol": "tun", "settings": {"name": "test0"}}]})
    (tun / "tun_flags").touch()
    assert meter.counters() is None
    monkeypatch.setattr(core, "_service_active", lambda: True)
    assert meter.counters() == (4, 1024, 256)
    today = date.today()
    for i in range(65):
        meter.sample((4, 1024 + i * 128, 256 + i * 64), 2 * i, today)
        meter.save(2 * i, today)
    assert meter.session["rx"] == 8192 and meter.session["tx"] == 4096
    assert meter.session["ms"] == 128000
    assert meter.session["down"] == [64] * 61 and meter.session["up"] == [32] * 61
    assert not core.TRAFFIC_FILE.exists() and not meter.pending
    meter.sample((4, 0, 0), 129, today)
    assert meter.session["ms"] == 0
    meter.sample((5, 5000, 9000), 130, today)
    assert meter.session["rx"] == meter.session["tx"] == 0
    meter.sample(None, 131, today)
    assert not meter.session and meter.previous is None


def test_traffic_stats_api(core: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = {"inbounds": [{"protocol": "tun", "tag": "test-in", "settings": {"name": "test0"}}],
              "api": {"services": ["StatsService"]}}
    for address in ("0.0.0.0:8000", "test.invalid:1000", "127.0.0.1:65536", "127.0.0.1:0"):
        config["api"]["listen"] = address
        assert core._stats_target(config) is None
    config["api"]["listen"] = "127.0.0.1:10085"
    core.write_config(config)
    core.NET_DIR = tmp_path / "net"
    tun = core.NET_DIR / "test0"
    (tun / "statistics").mkdir(parents=True)
    (tun / "tun_flags").touch()
    (tun / "ifindex").write_text("6")
    (tun / "statistics/rx_bytes").write_text("999999")
    (tun / "statistics/tx_bytes").write_text("555555")
    monkeypatch.setattr(core, "_service_active", lambda: True)
    prefix = "inbound>>>test-in>>>traffic>>>"
    up = {"name": prefix + "uplink"}
    down = {"name": prefix + "downlink", "value": "512"}
    replies = iter([[up, down], [dict(down, value=768), dict(up, value="64")], [up]])

    def query(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        assert args == ["xray", "api", "statsquery", "--server=127.0.0.1:10085",
                        "-timeout", "1", "-pattern", prefix]
        assert kwargs["timeout"] and kwargs["check"]
        return subprocess.CompletedProcess(args, 0, json.dumps({"stat": next(replies)}))

    monkeypatch.setattr(subprocess, "run", query)
    meter = core._Traffic()
    today = date.today()
    meter.sample(meter.counters(), 0, today)
    meter.sample(meter.counters(), 1, today)
    assert meter.session["source"] == "xray"
    assert (meter.session["rx"], meter.session["tx"]) == (256, 64)
    # A missing direction must not turn a TUN baseline into a traffic spike.
    meter.sample(meter.counters(), 2, today)
    assert meter.session["source"] == "tun"
    assert meter.session["rx"] == meter.session["tx"] == 0
    (tun / "statistics/rx_bytes").write_text("1000000")
    meter.sample(meter.counters(), 3, today)
    assert meter.session["rx"] == 1


def test_traffic_history(core: ModuleType) -> None:
    today = date(2026, 12, 19)
    yesterday = today - timedelta(days=1)
    core.traffic_history("on")
    meter = core._Traffic()
    meter.save(0, yesterday)
    meter.sample((3, 1000, 2000), 0, yesterday)
    meter.sample((3, 1500, 2200), 1, yesterday)
    meter.sample((3, 1600, 3000), 2, today)
    meter.save(2, today, force=True)
    assert json.loads(core.TRAFFIC_FILE.read_text()) == {"days": {
        yesterday.isoformat(): {"ms": 1000, "rx": 500, "tx": 200},
        today.isoformat(): {"ms": 1000, "rx": 100, "tx": 800},
    }}
    assert core.TRAFFIC_FILE.stat().st_mode & 0o777 == 0o600
    assert meter.session["peakDown"] == 500 and meter.session["peakUp"] == 800
    meter.save(20, today + timedelta(days=29))
    assert list(json.loads(core.TRAFFIC_FILE.read_text())["days"]) == [today.isoformat()]
    meter.sample((3, 1700, 3200), 3, today)
    core.traffic_history("reset")
    meter.save(21, today, force=True)
    assert json.loads(core.TRAFFIC_FILE.read_text()) == {"days": {}}
    meter.sample((3, 1800, 3400), 4, today)
    core.traffic_history("off")
    meter.save(22, today, force=True)
    assert not core.TRAFFIC_FILE.exists() and not meter.pending and meter.session["ms"] == 4000


def test_diagnostics_and_check_cancellation(core: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    config = core._runtime_config(core.node_from_uri(LINK))
    core.write_config(config)
    net = tmp_path / "net"
    (net / "xray0").mkdir(parents=True)
    monkeypatch.setattr(core, "NET_DIR", net)
    fake = tmp_path / "xray"
    fake.write_text("#!/bin/sh\necho 'Xray 25.1.0 test'\n")
    fake.chmod(0o700)
    monkeypatch.setattr(core.shutil, "which", lambda name: str(fake) if name == "xray" else None)
    assert core.diagnostics() == {
        "xrayVersion": "Xray 25.1.0 test", "tun": "xray0", "tunPresent": True,
    }
    (net / "xray0").rmdir()
    assert not core.diagnostics()["tunPresent"]
    monkeypatch.setattr(core.shutil, "which", lambda name: None)
    assert not core.diagnostics()["xrayVersion"]

    core.add_link(LINK)
    cancel = threading.Event()
    started = threading.Event()

    def fake_check(node: dict, timeout: int = 5, probe_url: str = "", cancel_event=None) -> dict:
        started.set()
        cancel_event.wait(3)
        return {"id": node["id"], "state": "CANCELLED"}

    monkeypatch.setattr(core, "check_node", fake_check)
    timer = threading.Timer(0.1, cancel.set)
    timer.start()
    before = time.monotonic()
    results = core.check_nodes(cancel=cancel)
    assert time.monotonic() - before < 1.5
    assert results == []
    timer.join()


def test_check_node_reports_measured_latency(core: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    xray = tmp_path / "xray"
    xray.write_text(f"""#!{sys.executable}
import json, socket, sys
from pathlib import Path
config = json.loads(Path(sys.argv[sys.argv.index("-config") + 1]).read_text())
server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", config["inbounds"][0]["port"]))
server.listen()
while True:
    conn, _ = server.accept()
    conn.close()
""")
    curl = tmp_path / "curl"
    curl.write_text(f"""#!{sys.executable}
print("0.012")
""")
    for script in (xray, curl):
        script.chmod(0o700)
    monkeypatch.setattr(core.shutil, "which", lambda name: str(xray if name == "xray" else curl))
    result = core.check_node(core.node_from_uri(LINK), timeout=2)
    assert result["state"] == "ALIVE"
    assert result["ms"] == 12


def test_cancelled_check_stops_helpers(core: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    xray = tmp_path / "xray"
    xray.write_text(f"""#!{sys.executable}
import json, os, socket, sys
from pathlib import Path
Path(os.environ["FAKE_XRAY_PID"]).write_text(str(os.getpid()))
config = json.loads(Path(sys.argv[sys.argv.index("-config") + 1]).read_text())
server = socket.socket()
server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
server.bind(("127.0.0.1", config["inbounds"][0]["port"]))
server.listen()
while True:
    conn, _ = server.accept()
    conn.close()
""")
    curl = tmp_path / "curl"
    curl.write_text(f"""#!{sys.executable}
import os, time
from pathlib import Path
Path(os.environ["FAKE_CURL_PID"]).write_text(str(os.getpid()))
time.sleep(30)
""")
    for script in (xray, curl):
        script.chmod(0o700)
    xray_pid = tmp_path / "xray.pid"
    curl_pid = tmp_path / "curl.pid"
    monkeypatch.setenv("FAKE_XRAY_PID", str(xray_pid))
    monkeypatch.setenv("FAKE_CURL_PID", str(curl_pid))
    monkeypatch.setattr(core.shutil, "which", lambda name: str(xray if name == "xray" else curl))
    cancel = threading.Event()
    result: dict = {}
    worker = threading.Thread(target=lambda: result.update(core.check_node(core.node_from_uri(LINK), cancel=cancel)))
    worker.start()
    deadline = time.monotonic() + 5
    while not curl_pid.exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert curl_pid.exists() and xray_pid.exists()
    cancel.set()
    worker.join(timeout=3)
    assert not worker.is_alive()
    assert result["state"] == "CANCELLED"
    for path in (xray_pid, curl_pid):
        pid = int(path.read_text())
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        else:
            pytest.fail(f"helper {pid} survived cancellation")


@pytest.mark.parametrize(("filename", "entry"), [("domains", "*.Example.org"), ("ips", "192.0.2.0/24")])
def test_remove_commented_rule(tmp_path: Path, filename: str, entry: str) -> None:
    command = ROOT / "vpn/.local/bin/vpn-bypass"
    stub = tmp_path / "systemctl"
    stub.write_text("#!/bin/sh\nexit 1\n")
    stub.chmod(0o700)
    env = {"HOME": str(tmp_path), "PATH": f"{tmp_path}:/usr/bin"}
    rules = tmp_path / f".config/vpn-bypass/{filename}.txt"
    rules.parent.mkdir(parents=True)
    rules.write_text(f"# keep\n  {entry}  # inline")
    subprocess.run([command, "add", entry], env=env, check=True)
    assert rules.read_text() == f"# keep\n  {entry}  # inline"
    value = subprocess.check_output([command, "list"], env=env, text=True).strip().split("\t")[1]
    assert value == entry
    subprocess.run([command, "rm", value], env=env, check=True)
    assert rules.read_text() == "# keep\n"
    assert subprocess.run([command, "rm", value], env=env).returncode


def test_edit_bypass_applications(tmp_path: Path) -> None:
    command = ROOT / "vpn/.local/bin/vpn-bypass"
    env = {"HOME": str(tmp_path), "PATH": "/usr/bin"}
    apps = tmp_path / ".config/vpn-bypass/apps.txt"
    apps.parent.mkdir(parents=True)
    apps.write_text("# keep\n  Test | sample  # inline")
    entry = "Player|player --new"
    for _ in range(2):
        subprocess.run([command, "add-app", entry], env=env, check=True)
    assert apps.read_text().splitlines() == ["# keep", "  Test | sample  # inline", entry]
    for value in ("bad", " |command", "test| ", "Test|app\nanother|cmd", "Name|app#unused"):
        assert subprocess.run([command, "add-app", value], env=env).returncode
    subprocess.run([command, "rm-app", "Test | sample"], env=env, check=True)
    assert apps.read_text().splitlines() == ["# keep", entry]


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
    first = core.public_state()["profiles"][0]["nodes"][0]
    core.set_favorite("manual", first["id"], True)
    core.set_interface_option("groupServers", False)
    core.add_link(LINK.replace("192.0.2.1", "192.0.2.2"))
    nodes = core.nodes_from_links([LINK])
    monkeypatch.setattr(core, "_download", lambda url: (nodes, {"upload": 10, "download": 20}))
    profile_id = core.add_subscription("https://test.invalid/list")["profile"]
    core.refresh_profile(profile_id)
    assert core.public_state()["profiles"][1]["userInfo"]["used"] == 30
    assert core.public_state()["protected"]
    encrypted = core.SERVERS.read_bytes()
    assert b"userInfo" not in encrypted and b"upload" not in encrypted
    assert b"vless" not in encrypted and b"192.0.2." not in encrypted
    assert core.SERVERS.stat().st_mode & 0o777 == 0o600
    key_id, key = stored.popitem()
    assert key not in encrypted
    assert b"favorites" not in encrypted and b"interface" not in encrypted
    with pytest.raises(RuntimeError, match="keyring"):
        core.add_link(LINK)
    assert core.SERVERS.read_bytes() == encrypted
    stored[key_id] = key
    core.protect_profiles(False)
    assert LINK in core.SERVERS.read_text()
    assert len(core.load_state()["profiles"][0]["nodes"]) == 2
    assert core.public_state()["profiles"][0]["nodes"][0]["favorite"]
    assert not core.public_state()["interface"]["groupServers"]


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
            raise core.TunnelOperationError("probe failed", "failed")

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
        with pytest.raises(core.TunnelOperationError, match="restored") as error:
            core.apply_node(node["profile"], node["node"], restart=True)
        assert error.value.check == {"restart": None, "probe": "failed", "save": "passed"}[failure]
        assert calls == ["restart", "restart" if running else "stop"]
        assert core.SERVERS.read_bytes() == before
        if running:
            assert core.CONFIG.read_bytes() == b'{"previous":true}'
        else:
            assert not core.CONFIG.exists()


def test_missing_tun_does_not_interrupt_service(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    node = core.add_link(LINK)
    template = json.loads(core.TEMPLATE.read_bytes())
    template["inbounds"] = []
    core.TEMPLATE.write_text(json.dumps(template))
    previous = b'{"previous":true}'
    core.CONFIG.write_bytes(previous)
    monkeypatch.setattr(core, "validate_config", lambda *args: None)
    monkeypatch.setattr(core, "_service_active", lambda: True)
    monkeypatch.setattr(core, "_systemctl", lambda *args: pytest.fail("Unexpected service change"))
    with pytest.raises(RuntimeError, match="named TUN"):
        core.apply_node(node["profile"], node["node"], restart=True)
    assert core.CONFIG.read_bytes() == previous


def test_kill_switch_during_switch(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """Do not queue activation behind a switch or block emergency recovery."""
    core.write_config(core._runtime_config(core.node_from_uri(LINK)))
    calls = []

    def helper(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        calls.append(args[-1])
        return subprocess.CompletedProcess(args, 0, stdout=b"on" if args[-1] == "status" else b"off")

    monkeypatch.setattr(subprocess, "run", helper)
    with core.locked():
        with pytest.raises(RuntimeError, match="in progress"):
            core.network_lock("on")
        monkeypatch.setattr(core, "locked", lambda **kwargs: pytest.fail("Unexpected profile lock"))
        assert core.network_lock("status") == "on"
        assert core.network_lock("off") == "off"
    assert calls == ["status", "off"]


def test_stop_during_failed_switch(core: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    """A second client's stop must take effect after rollback restarts Xray."""
    trial = core._runtime_config(core.node_from_uri(LINK))
    previous = b'{"previous":true}'
    core.CONFIG.write_bytes(previous)
    calls = []
    started = threading.Event()

    def run(args: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        assert args[1] == "is-active"
        return subprocess.CompletedProcess(args, 0, stdout="inactive")

    def other_client() -> None:
        started.set()
        core.service_action("stop")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(core, "validate_config", lambda *args: None)
    monkeypatch.setattr(core, "_service_active", lambda: True)
    monkeypatch.setattr(core, "_check_tunnel", lambda config: None)
    monkeypatch.setattr(core, "_systemctl", lambda action, unit: calls.append(action))
    with ThreadPoolExecutor(max_workers=1) as pool:
        with pytest.raises(core.TunnelOperationError, match="restored"):
            with core.locked(), core.applied_config(trial, True):
                future = pool.submit(other_client)
                assert started.wait(timeout=2)
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.1)
                raise RuntimeError("save failed")
        future.result(timeout=2)
    assert core.CONFIG.read_bytes() == previous
    assert calls == ["restart", "restart", "stop"]


@pytest.mark.parametrize("failure", ["disk", "still_active"])
def test_failed_rollback_when_disconnected(
    core: ModuleType, monkeypatch: pytest.MonkeyPatch, failure: str,
) -> None:
    node = core.add_link(LINK)
    before = core.SERVERS.read_bytes()
    core.CONFIG.write_bytes(b'{"previous":true}')
    calls = []

    def probe(config: dict) -> None:
        def full_disk(*args: object) -> None:
            raise OSError("no space")

        if failure == "disk":
            monkeypatch.setattr(core, "_atomic_write", full_disk)
        else:
            monkeypatch.setattr(core, "_service_active", lambda: True)
        raise core.TunnelOperationError("probe failed", "failed")

    monkeypatch.setattr(core, "validate_config", lambda *args: None)
    monkeypatch.setattr(core, "_service_active", lambda: False)
    monkeypatch.setattr(core, "_systemctl", lambda action, unit: calls.append(action))
    monkeypatch.setattr(core, "_check_tunnel", probe)
    with pytest.raises(core.TunnelOperationError, match="rollback failed") as error:
        core.apply_node(node["profile"], node["node"], restart=True)
    assert error.value.check == "failed"
    assert core.SERVERS.read_bytes() == before
    assert calls == ["restart", "stop"]
    if failure == "still_active":
        assert core.CONFIG.read_bytes() == b'{"previous":true}'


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
