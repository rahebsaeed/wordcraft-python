from __future__ import annotations

import os
import sys
import textwrap
import time
from pathlib import Path

import pytest

from wordcraft import (
    BridgeClosedError,
    BridgeStartupError,
    BridgeTimeoutError,
    Client,
    EngineNotFoundError,
    InvalidParamsError,
    ProtocolError,
    resolve_cli,
)
from wordcraft.transport import BridgeTransport

EXE_NAME = "wordcraft-cli.exe" if os.name == "nt" else "wordcraft-cli"
needs_posix = pytest.mark.skipif(os.name == "nt", reason="fake engine uses a POSIX shebang script")

_FAKE_TEMPLATE = """#!{python}
import json
import sys
import time

def send(obj):
    sys.stdout.write(json.dumps(obj) + "\\n")
    sys.stdout.flush()

for line in sys.stdin:
    try:
        req = json.loads(line)
    except Exception:
        continue
    rid = req.get("id")
    method = req.get("method")
    if method == "quit":
        send({{"id": rid, "ok": True, "result": {{"bye": True}}}})
        break
{body}
"""


def _fake_cli(tmp_path: Path, *parts: str) -> Path:
    path = tmp_path / "fake-wordcraft-cli"
    body = "\n".join(textwrap.dedent(part).strip("\n") for part in parts)
    script = _FAKE_TEMPLATE.format(python=sys.executable, body=textwrap.indent(body, "    "))
    path.write_text(script, encoding="utf-8")
    path.chmod(0o755)
    return path


HELLO_OK = """
if method == "hello":
    send({"id": rid, "ok": True, "result": {
        "protocol": 1, "name": "wordcraft-cli", "version": "test",
        "root": "/fake/root", "documents": [],
    }})
"""


def _make_executable(path: Path) -> Path:
    path.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    if os.name != "nt":
        path.chmod(0o755)
    return path


# ---- binary discovery ----------------------------------------------------------------


def test_resolve_cli_prefers_explicit_then_env_then_bundled_then_path(tmp_path: Path) -> None:
    explicit = _make_executable(tmp_path / "explicit-cli")
    env_cli = _make_executable(tmp_path / "env-cli")
    package = tmp_path / "pkg"
    bundled = package / "_bin" / EXE_NAME
    bundled.parent.mkdir(parents=True)
    bundled = _make_executable(bundled)
    path_dir = tmp_path / "bin"
    path_dir.mkdir()
    on_path = _make_executable(path_dir / EXE_NAME)
    env = {"WORDCRAFT_CLI": str(env_cli), "PATH": str(path_dir)}

    assert resolve_cli(explicit, env=env, package_dir=package) == explicit
    assert resolve_cli(None, env=env, package_dir=package) == env_cli
    assert resolve_cli(None, env={"PATH": str(path_dir)}, package_dir=package) == bundled
    assert resolve_cli(None, env={"PATH": str(path_dir)}, package_dir=tmp_path / "empty") == on_path


def test_resolve_cli_makes_bundled_binary_executable(tmp_path: Path) -> None:
    if os.name == "nt":
        pytest.skip("POSIX executable bits only")
    package = tmp_path / "pkg"
    bundled = package / "_bin" / EXE_NAME
    bundled.parent.mkdir(parents=True)
    bundled.write_bytes(b"binary")
    bundled.chmod(0o644)

    found = resolve_cli(None, env={}, package_dir=package)

    assert found == bundled
    assert os.access(bundled, os.X_OK)


def test_resolve_cli_resolves_bare_name_against_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    filename = "my-wordcraft.exe" if os.name == "nt" else "my-wordcraft"
    if os.name == "nt":
        monkeypatch.setenv("PATHEXT", ".EXE")
    target = _make_executable(bindir / filename)
    env = {"PATH": str(bindir)}

    assert resolve_cli("my-wordcraft", env=env, package_dir=tmp_path / "none") == target
    env_with_cli = {"WORDCRAFT_CLI": "my-wordcraft", "PATH": str(bindir)}
    assert resolve_cli(None, env=env_with_cli, package_dir=tmp_path / "none") == target


def test_resolve_cli_reports_missing_and_bad_candidates(tmp_path: Path) -> None:
    with pytest.raises(EngineNotFoundError, match="no WordCraft engine binary"):
        resolve_cli(None, env={}, package_dir=tmp_path / "empty")
    with pytest.raises(EngineNotFoundError, match="does not exist"):
        resolve_cli(tmp_path / "missing", env={})
    with pytest.raises(EngineNotFoundError, match="not a file"):
        resolve_cli(tmp_path, env={})
    with pytest.raises(EngineNotFoundError, match="is empty"):
        resolve_cli("", env={})
    with pytest.raises(EngineNotFoundError, match="no-such-binary-xyz"):
        resolve_cli("no-such-binary-xyz", env={"PATH": str(tmp_path)})
    if os.name != "nt":
        plain = tmp_path / "not-executable"
        plain.write_text("#!/bin/sh\n", encoding="utf-8")
        plain.chmod(0o644)
        with pytest.raises(EngineNotFoundError, match="not executable"):
            resolve_cli(plain, env={})


# ---- protocol behavior with a scripted engine ---------------------------------------


@needs_posix
def test_client_rejects_wrong_protocol_version(tmp_path: Path) -> None:
    body = """
        if method == "hello":
            send({"id": rid, "ok": True, "result": {
                "protocol": 2, "name": "fake", "version": "1", "root": ROOT_PATH, "documents": [],
            }})
        """.replace("ROOT_PATH", repr(str(tmp_path)))
    cli = _fake_cli(tmp_path, body)
    with pytest.raises(BridgeStartupError, match="protocol"):
        Client(root=tmp_path, cli=cli)


@needs_posix
def test_client_rejects_malformed_reply_json(tmp_path: Path) -> None:
    cli = _fake_cli(
        tmp_path,
        """
        if method == "hello":
            sys.stdout.write("this is not json\\n")
            sys.stdout.flush()
        """,
    )
    with pytest.raises(ProtocolError, match="invalid JSON"):
        Client(root=tmp_path, cli=cli)


@needs_posix
def test_client_rejects_mismatched_reply_id_and_non_object_reply(tmp_path: Path) -> None:
    wrong_dir = tmp_path / "wrong"
    wrong_dir.mkdir()
    wrong_id = _fake_cli(
        wrong_dir,
        """
        if method == "hello":
            send({"id": (rid or 0) + 100, "ok": True, "result": {}})
        """,
    )
    with pytest.raises(ProtocolError, match="reply id"):
        Client(root=tmp_path, cli=wrong_id)
    other_dir = tmp_path / "other"
    other_dir.mkdir()
    cli = _fake_cli(
        other_dir,
        """
        if method == "hello":
            sys.stdout.write("[1, 2, 3]\\n")
            sys.stdout.flush()
        """,
    )
    with pytest.raises(ProtocolError, match="object"):
        Client(root=tmp_path, cli=cli)


@needs_posix
def test_client_startup_failure_includes_engine_stderr(tmp_path: Path) -> None:
    cli = _fake_cli(
        tmp_path,
        """
        sys.stderr.write("fatal: cannot open workspace\\n")
        sys.stderr.flush()
        sys.exit(3)
        """,
    )
    with pytest.raises(BridgeStartupError) as caught:
        Client(root=tmp_path, cli=cli)
    text = str(caught.value)
    assert "exit code 3" in text
    assert "fatal: cannot open workspace" in text


@needs_posix
def test_client_timeout_stops_engine_and_later_requests_fail(tmp_path: Path) -> None:
    cli = _fake_cli(
        tmp_path,
        HELLO_OK,
        """
        if method == "text":
            time.sleep(30)
        """,
    )
    client = Client(root=tmp_path, cli=cli, timeout=0.3)
    try:
        started = time.monotonic()
        with pytest.raises(BridgeTimeoutError, match="did not answer"):
            client.text()
        assert time.monotonic() - started < 5
        with pytest.raises(BridgeClosedError):
            client.ping()
    finally:
        client.close()


@needs_posix
def test_transport_validates_requests_and_closes_cleanly(tmp_path: Path) -> None:
    cli = _fake_cli(tmp_path, HELLO_OK)
    transport = BridgeTransport(cli, root=tmp_path, timeout=2.0)
    assert transport.pid > 0
    result = transport.request("hello", {})
    assert result["protocol"] == 1
    with pytest.raises(ValueError, match="method"):
        transport.request("", {})
    with pytest.raises(TypeError, match="mapping"):
        transport.request("hello", [1])  # type: ignore[arg-type]
    with pytest.raises(TypeError, match="JSON serializable"):
        transport.request("hello", {"x": float("nan")})
    transport.close()
    transport.close()
    with pytest.raises(BridgeClosedError, match="closed"):
        transport.request("hello", {})


@needs_posix
def test_transport_error_reply_maps_to_command_error(tmp_path: Path) -> None:
    cli = _fake_cli(
        tmp_path,
        HELLO_OK,
        """
        if method == "fail":
            send({"id": rid, "ok": False, "error": {"code": "invalid_params", "message": "bad thing"}})
        """,
    )
    transport = BridgeTransport(cli, root=tmp_path, timeout=2.0)
    try:
        with pytest.raises(InvalidParamsError, match="bad thing") as caught:
            transport.request("fail", {})
        assert caught.value.command == "fail"
    finally:
        transport.close()


@needs_posix
def test_transport_detects_engine_exit_before_reply(tmp_path: Path) -> None:
    cli = _fake_cli(
        tmp_path,
        HELLO_OK,
        """
        if method == "die":
            sys.stderr.write("engine crashed\\n")
            sys.stderr.flush()
            sys.exit(7)
        """,
    )
    transport = BridgeTransport(cli, root=tmp_path, timeout=5.0)
    try:
        with pytest.raises(BridgeClosedError, match="engine crashed"):
            transport.request("die", {})
    finally:
        transport.close()


# ---- real engine --------------------------------------------------------------------


def test_client_greeting_ping_and_context_manager(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path, author="Test Author") as client:
        info = client.info
        assert info.protocol == 1
        assert client.protocol_version == 1
        assert info.name == "wordcraft-cli"
        assert info.version == client.engine_version
        assert info.version
        assert client.root == tmp_path.resolve()
        assert len(info.documents) == 1
        assert info.documents[0].active is True
        assert client.ping() is True
        assert client.closed is False
    assert client.closed is True
    with pytest.raises(BridgeClosedError):
        client.ping()
    with pytest.raises(BridgeClosedError):
        client.__enter__()


def test_client_startup_rejects_missing_root(tmp_path: Path, cli_path: Path) -> None:
    with pytest.raises(BridgeStartupError, match="no such file|Not a directory|--root"):
        Client(root=tmp_path / "does-not-exist", cli=cli_path)
