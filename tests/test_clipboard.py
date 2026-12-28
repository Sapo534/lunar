"""Use real cliphist with synthetic input and no Wayland or desktop access."""

import base64
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import shutil
import subprocess
import time

import pytest


CLI = Path(__file__).resolve().parents[1] / "hypr/.local/bin/lunar-clipboard"
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
pytestmark = pytest.mark.skipif(not shutil.which("cliphist"), reason="requires cliphist")


@pytest.fixture
def env(tmp_path: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/bin", "HOME": str(tmp_path), "XDG_CONFIG_HOME": str(tmp_path / "config"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"), "XDG_RUNTIME_DIR": str(tmp_path),
    }


def call(env: dict[str, str], *args: str, data: bytes = b"", code: int = 0) -> dict:
    result = subprocess.run([CLI, *args], input=data, capture_output=True, env=env, timeout=10)
    assert result.returncode == code
    assert not result.stderr
    if args[0] == "store" or code:
        assert not result.stdout
        return {}
    return json.loads(result.stdout)


def clip(env: dict[str, str], *args: str, data: bytes = b"") -> bytes:
    return subprocess.check_output(["cliphist", *args], input=data, env=env, timeout=5)


def save(env: dict[str, str], **changes: object) -> dict:
    state = call(env, "status")
    request = {"revision": state["revision"], "settings": state["settings"] | changes}
    return call(env, "save", data=json.dumps(request).encode())


def test_exclusions_precede_storage(env: dict[str, str], tmp_path: Path) -> None:
    for kind in ("text", "image"):
        for state in ("sensitive", "nil", "clear", "unknown"):
            call(env | {"CLIPBOARD_STATE": state}, "store", kind, data=b"synthetic")
    for text in (b"password: synthetic", b"vless://synthetic", b"Authorization: Bearer synthetic",
                 b"-----BEGIN OPENSSH PRIVATE KEY-----", b"x" * 250 + b" API_KEY=synthetic"):
        call(env, "store", "text", data=text)
    assert not list(tmp_path.rglob("*.*"))
    assert not (tmp_path / "cache").exists()
    save(env, patterns=["ПрИвАтНо", "[.*]"], excludeImages=True)
    rules = tmp_path / "config/lunar/clipboard.json"
    assert rules.stat().st_mode & 0o777 == 0o600
    for text in ("x" * 150 + "\nприватно", "prefix [.*]"):
        call(env, "store", "text", data=text.encode())
    call(env, "store", "image", data=PNG)
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == [rules]
    call(env, "store", "text", data=b"ordinary")
    save(env, excludeText=True, excludeImages=False)
    call(env, "store", "text", data=b"skip")
    call(env, "store", "image", data=PNG)
    assert call(env, "status")["count"] == 2
    assert clip(env, "decode", "2") == PNG
    assert clip(env, "decode", "1") == b"ordinary"
    save(env, excludeText=False, excludeSensitive=False)
    call(env, "store", "text", data=b"password: synthetic")
    call(env | {"CLIPBOARD_STATE": "sensitive"}, "store", "text", data=b"still excluded")
    assert call(env, "status")["count"] == 3


@pytest.mark.parametrize("text", [
    "ab1c-d2ef", "A1bc2de3", "12345678", "abcd-efgh", "ab1c d2ef", "* ab1c-d2ef",
    "Discord Backup Codes\r\n* abcd-efgh\r\n* ijkl-mnop",
    "Резервные коды Discord:\nabcdefgh",
    "Backup code: abcdefgh",
    "a1b2c3d4\ne5f6g7h8", "* abcd-efgh\n* ijkl-mnop",
])
def test_discord_backup_codes(env: dict[str, str], tmp_path: Path, text: str) -> None:
    data = text.encode()
    call(env, "store", "text", data=data)
    assert not (tmp_path / "cache").exists()

    save(env, excludeSensitive=False)
    call(env, "store", "text", data=data)
    index = tmp_path / "cache/lunar/clipboard-index.json"
    records = json.loads(index.read_text())
    item = records["items"]["1"]
    assert item["sensitive"]
    # Simulate the old detector's verdict, including cliphist's flattened previews.
    item["sensitive"] = False
    index.write_text(json.dumps(records))
    view = call(env, "list")
    row, = view["entries"]
    assert row["sensitive"] and row["masked"] and row["preview"] == ""
    assert call(env, "reveal", row["id"], view["token"])["preview"] == text


def test_ordinary_text_near_backup_code_formats(env: dict[str, str]) -> None:
    samples = ["ordinary", "ordinary sentence", "test case", "release-2026", "abc123456",
               "https://example.org/ab12-cd34", "12345678-abcd-1234-abcd-123456789abc"]
    for text in samples:
        call(env, "store", "text", data=text.encode())
    assert [row["preview"] for row in call(env, "list")["entries"]] == samples[::-1]


def test_legacy_history_pause_resume_and_confirm(env: dict[str, str]) -> None:
    for i in range(120):
        clip(env, "store", data=f"entry {i}".encode())
    before = clip(env, "list")
    status = call(env, "status")
    assert status["count"] == 120 and status["settings"]["limit"] == 50
    assert "entry" not in json.dumps(status)
    call(env, "store", "image", data=PNG)
    call(env, "store", "text", data=b"paused")
    assert clip(env, "list") == before
    save(env, limit=125)
    call(env, "store", "text", data=b"resumed")
    reset = save(env, **status["defaults"])
    assert reset["count"] == 121
    call(env, "trim", data=json.dumps({"revision": reset["revision"]}).encode(), code=3)
    call(env, "trim", data=json.dumps(status).encode(), code=3)
    assert clip(env, "list").endswith(before)
    result = call(env, "trim", data=json.dumps(reset).encode())
    assert result["count"] == 50
    assert clip(env, "list").splitlines()[1:] == before.splitlines()[:49]
    call(env, "store", "text", data=b"newest")
    assert call(env, "status")["count"] == 50
    assert clip(env, "decode", "122") == b"newest"


def test_stale_review_and_external_edit(env: dict[str, str]) -> None:
    for i in range(4):
        clip(env, "store", data=str(i).encode())
    review = save(env, limit=2)
    clip(env, "store", data=b"2")  # Same count, different IDs and eviction candidates.
    before = clip(env, "list")
    call(env, "trim", data=json.dumps(review).encode(), code=3)
    current = save(env, limit=4)
    call(env, "save", data=json.dumps(review).encode(), code=3)
    assert call(env, "status") == current
    assert clip(env, "list") == before


def test_replaced_database_with_reused_ids(env: dict[str, str], tmp_path: Path) -> None:
    for i in range(3):
        clip(env, "store", data=str(i).encode())
    review = save(env, limit=1)
    (tmp_path / "cache/cliphist/db").rename(tmp_path / "old")
    for i in range(3):
        clip(env, "store", data=f"replacement {i}".encode())
    call(env, "trim", data=json.dumps(review).encode(), code=3)
    assert call(env, "status")["count"] == 3


def test_concurrent_watchers_and_deduplication(env: dict[str, str]) -> None:
    save(env, limit=3)
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda i: call(env, "store", "text", data=str(i).encode()), range(12)))
    assert call(env, "status")["count"] == 3
    call(env, "store", "image", data=PNG)
    call(env, "store", "image", data=PNG)
    assert call(env, "status")["count"] == 3
    assert clip(env, "decode", "14") == PNG


@pytest.mark.parametrize("patch", [
    {"version": 2}, {"limit": False}, {"limit": 0}, {"limit": 10001}, {"excludeImages": 1},
    {"patterns": ["x" * 129]}, {"patterns": ["x"] * 33}, {"patterns": ["\n"]}, {"unknown": True},
])
def test_invalid_rules_preserve_previous_settings(env: dict[str, str], patch: dict) -> None:
    original = save(env, excludeText=True)
    request = original | {"settings": original["settings"] | patch}
    call(env, "save", data=json.dumps(request).encode(), code=1)
    assert call(env, "status") == original


def test_fail_closed_on_invalid_preferences_or_history(env: dict[str, str], tmp_path: Path) -> None:
    state = save(env, excludeText=True)
    rules = tmp_path / "config/lunar/clipboard.json"
    rules.write_text("invalid")
    call(env, "store", "text", data=b"secret", code=1)
    rules.unlink()
    rules.symlink_to(tmp_path / "missing")
    call(env, "store", "text", data=b"secret", code=1)
    rules.unlink()
    assert call(env, "status")["count"] == 0
    fake = tmp_path / "cliphist"
    fake.write_text("#!/bin/sh\necho 'unexpected preview'\necho 'secret' >&2\n")
    fake.chmod(0o755)
    broken = env | {"PATH": f"{tmp_path}:/usr/bin"}
    call(broken, "store", "text", data=b"secret", code=1)
    call(broken, "trim", data=json.dumps(state).encode(), code=1)


def test_legacy_settings_and_redacted_listing(env: dict[str, str], tmp_path: Path) -> None:
    config = tmp_path / "config/lunar/clipboard.json"
    config.parent.mkdir(parents=True)
    original = json.dumps({
        "version": 1, "limit": 50, "excludeText": False, "excludeImages": False,
        "excludeSensitive": False, "patterns": ["private phrase"],
    })
    config.write_text(original)
    clip(env, "store", data=b"[[ binary data 800 B png 30x30 ]]")
    clip(env, "store", data=b"legacy secret " + b"a" * 300)
    call(env, "store", "text", data=b"not visible " + b"b" * 320 + b" token: synthetic")
    view = call(env, "list")
    assert config.read_text() == original
    assert not any(word in json.dumps(view) for word in ("private phrase", "legacy secret", "not visible"))
    recent, legacy, fake = view["entries"]
    assert recent["masked"] and legacy["masked"] and not fake["image"]
    assert legacy["at"] == fake["at"] == 0
    assert call(env, "reveal", recent["id"], view["token"])["preview"].startswith("not visible")
    save(env, maskSensitive=False)
    call(env, "reveal", recent["id"], view["token"], code=3)
    assert all(not row["masked"] for row in call(env, "list")["entries"])


def test_capture_index_tracks_only_live_entries(env: dict[str, str], tmp_path: Path) -> None:
    path = tmp_path / "cache/lunar/clipboard-index.json"
    save(env, limit=3)
    start = time.time_ns() // 1_000_000
    for data in (b"example", b"second", b"third", b"example", b"last"):
        call(env, "store", "text", data=data)
    view = call(env, "list")
    assert [row["id"] for row in view["entries"]] == ["5", "4", "3"]
    assert all(start <= row["at"] <= time.time_ns() // 1_000_000 for row in view["entries"])
    assert path.stat().st_mode & 0o777 == 0o600 and "example" not in path.read_text()
    assert set(json.loads(path.read_text())["items"]) == {"3", "4", "5"}
    clip(env, "delete", data=b"4")
    call(env, "status")
    assert set(json.loads(path.read_text())["items"]) == {"3", "5"}
    review = save(env, limit=1)
    call(env, "trim", data=json.dumps(review).encode())
    assert set(json.loads(path.read_text())["items"]) == {"5"}
    clip(env, "wipe")
    assert call(env, "list")["entries"] == [] and not path.exists()


def test_thumbnail_is_bounded_and_stale_actions_fail(env: dict[str, str], tmp_path: Path) -> None:
    image = pytest.importorskip("PIL.Image")
    output = io.BytesIO()
    image.new("RGB", (800, 400)).save(output, "PNG")
    call(env, "store", "image", data=output.getvalue())
    view = call(env, "list")
    row, = view["entries"]
    assert row["image"] and row["ratio"] == 2 and row["preview"] == ""
    uri = call(env, "thumbnail", row["id"], view["token"])["source"]
    assert image.open(io.BytesIO(base64.b64decode(uri.split(",")[1]))).size == (360, 180)
    assert not list(tmp_path.rglob("*.png"))
    (tmp_path / "cache/cliphist/db").rename(tmp_path / "old")
    clip(env, "store", data=b"replacement")
    copier = tmp_path / "wl-copy"
    copier.write_text('#!/bin/sh\ncat > "$HOME/copied"\n')
    copier.chmod(0o755)
    for operation in ("thumbnail", "copy", "reveal"):
        call(env | {"PATH": f"{tmp_path}:/usr/bin"}, operation, row["id"], view["token"], code=3)
    assert not (tmp_path / "copied").exists()
    assert call(env, "list")["entries"][0]["at"] == 0
