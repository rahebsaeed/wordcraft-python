"""The transport layer: one ``wordcraft-cli bridge`` child process and JSON-lines framing.

This module knows how to find the engine binary, start the long-lived bridge
session, send one request at a time and read its reply. Higher layers
(:mod:`wordcraft.client`) turn methods into Python calls.
"""

from __future__ import annotations

import contextlib
import json
import os
import queue
import shutil
import stat
import subprocess
import threading
import time
import weakref
from collections import deque
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, BinaryIO, cast

from .errors import (
    BridgeClosedError,
    BridgeTimeoutError,
    EngineNotFoundError,
    ProtocolError,
    WordCraftError,
    command_error,
)

PROTOCOL_VERSION = 1

_EXE_NAME = "wordcraft-cli.exe" if os.name == "nt" else "wordcraft-cli"


def _bundled_cli(package_dir: Path | None = None) -> Path:
    base = Path(__file__).resolve().parent if package_dir is None else package_dir
    return base / "_bin" / _EXE_NAME


def _ensure_executable(path: Path) -> None:
    if os.name == "nt":
        return
    if os.access(path, os.X_OK):
        return
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
        path.chmod(mode | 0o111)
    except OSError as exc:
        raise EngineNotFoundError(f"the bundled WordCraft engine {path} is not executable: {exc}") from exc


def _supported_binary(path: Path, source: str) -> Path:
    if not path.exists():
        raise EngineNotFoundError(f"{source} points to {path}, which does not exist")
    if not path.is_file():
        raise EngineNotFoundError(f"{source} points to {path}, which is not a file")
    if os.name != "nt" and not os.access(path, os.X_OK):
        raise EngineNotFoundError(f"{source} points to {path}, which is not executable")
    return path


def _which(name: str, env: Mapping[str, str]) -> str | None:
    search = env.get("PATH")
    if not search:
        return None
    return shutil.which(name, path=search)


def _locate(value: str | os.PathLike[str], source: str, env: Mapping[str, str]) -> Path:
    text = os.fspath(value)
    if not isinstance(text, str) or not text:
        raise EngineNotFoundError(f"{source} is empty")
    candidate = Path(text).expanduser()
    if candidate.is_file() or os.sep in text or (os.altsep and os.altsep in text):
        return _supported_binary(candidate, source)
    found = _which(text, env)
    if found is None:
        raise EngineNotFoundError(f"{source} names {text!r}, which was not found on PATH")
    return Path(found)


def resolve_cli(
    explicit: str | os.PathLike[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    package_dir: Path | None = None,
) -> Path:
    """Find the ``wordcraft-cli`` binary this client should run.

    The order is: the explicit path, ``WORDCRAFT_CLI``, the binary bundled in
    the installed wheel, then ``wordcraft-cli`` on ``PATH``.
    """
    environment = os.environ if env is None else env
    if explicit is not None:
        return _locate(explicit, "cli", environment)
    configured = environment.get("WORDCRAFT_CLI")
    if configured:
        return _locate(configured, "WORDCRAFT_CLI", environment)
    bundled = _bundled_cli(package_dir)
    if bundled.is_file():
        _ensure_executable(bundled)
        return bundled
    found = _which("wordcraft-cli", environment)
    if found is not None:
        return Path(found)
    raise EngineNotFoundError(
        "no WordCraft engine binary found. Install a platform wheel (which bundles "
        "wordcraft-cli), set WORDCRAFT_CLI to a binary built from a WordCraft checkout "
        "(cargo build --release -p wordcraft-cli), or put wordcraft-cli on PATH."
    )


def _read_stdout(stream: BinaryIO, replies: queue.Queue[bytes | None]) -> None:
    try:
        while True:
            line = stream.readline()
            if not line:
                break
            replies.put(line)
    except (OSError, ValueError):
        pass
    finally:
        replies.put(None)


def _read_stderr(stream: BinaryIO, lines: deque[str], lock: threading.Lock) -> None:
    try:
        while True:
            raw = stream.readline()
            if not raw:
                break
            text = raw.decode("utf-8", errors="replace").rstrip("\r\n")
            with lock:
                lines.append(text)
    except (OSError, ValueError):
        pass


def _force_stop(proc: subprocess.Popen[bytes]) -> None:
    """Best-effort child shutdown used by the finalizer when a client is dropped."""
    if proc.stdin is not None:
        with contextlib.suppress(OSError):
            proc.stdin.close()
    try:
        proc.wait(timeout=1.0)
    except subprocess.TimeoutExpired:
        with contextlib.suppress(OSError):
            proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except subprocess.TimeoutExpired:
            with contextlib.suppress(OSError):
                proc.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=1.0)
    for stream in (proc.stdout, proc.stderr):
        if stream is not None:
            with contextlib.suppress(OSError):
                stream.close()


class BridgeTransport:
    """A running ``wordcraft-cli bridge`` process, driven one request at a time."""

    def __init__(
        self,
        cli: Path,
        *,
        root: Path,
        author: str | None = None,
        timeout: float = 60.0,
        startup_timeout: float = 30.0,
        extra_args: Sequence[str] = (),
    ) -> None:
        if timeout <= 0 or startup_timeout <= 0:
            raise ValueError("timeouts must be positive")
        self.cli = Path(cli)
        self.root = Path(root)
        self.timeout = float(timeout)
        self.startup_timeout = float(startup_timeout)
        self._lock = threading.RLock()
        self._replies: queue.Queue[bytes | None] = queue.Queue()
        self._stderr_lines: deque[str] = deque(maxlen=100)
        self._stderr_lock = threading.Lock()
        self._closed = False
        self._cleaned = False
        self._next_id = 0

        command = [str(self.cli), "bridge", "--root", str(self.root)]
        if author is not None:
            command.extend(["--author", author])
        command.extend(extra_args)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self._proc = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0,
                creationflags=creationflags,
            )
        except OSError as exc:
            raise EngineNotFoundError(f"could not start the WordCraft engine {self.cli}: {exc}") from exc
        assert self._proc.stdin is not None
        assert self._proc.stdout is not None
        assert self._proc.stderr is not None
        self._stdin: BinaryIO = cast(BinaryIO, self._proc.stdin)
        self._stdout: BinaryIO = cast(BinaryIO, self._proc.stdout)
        self._stderr: BinaryIO = cast(BinaryIO, self._proc.stderr)
        self._finalizer = weakref.finalize(self, _force_stop, self._proc)
        self._stdout_thread = threading.Thread(
            target=_read_stdout,
            args=(self._stdout, self._replies),
            name="wordcraft-stdout",
            daemon=True,
        )
        self._stderr_thread = threading.Thread(
            target=_read_stderr,
            args=(self._stderr, self._stderr_lines, self._stderr_lock),
            name="wordcraft-stderr",
            daemon=True,
        )
        self._stdout_thread.start()
        self._stderr_thread.start()

    @property
    def pid(self) -> int:
        """The operating system process id of the engine."""
        return self._proc.pid

    def stderr_tail(self) -> str:
        """The last lines the engine wrote to standard error."""
        with self._stderr_lock:
            return "\n".join(self._stderr_lines)

    def request(
        self,
        method: str,
        params: Mapping[str, Any] | None = None,
        *,
        timeout: float | None = None,
    ) -> Any:
        """Send one request and return its ``result``; raise on errors."""
        if not isinstance(method, str) or not method:
            raise ValueError("method must be a non-empty string")
        if params is not None and not isinstance(params, Mapping):
            raise TypeError("params must be a mapping or None")
        with self._lock:
            if self._closed:
                raise BridgeClosedError("the WordCraft bridge is closed")
            wait = self.timeout if timeout is None else timeout
            return self._roundtrip(method, params, wait)

    def _roundtrip(self, method: str, params: Mapping[str, Any] | None, timeout: float) -> Any:
        self._next_id += 1
        request_id = self._next_id
        request: dict[str, Any] = {"id": request_id, "method": method}
        if params is not None:
            request["params"] = dict(params)
        try:
            payload = json.dumps(request, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode("utf-8")
        except (TypeError, ValueError) as exc:
            raise TypeError(f"parameters for {method} are not JSON serializable: {exc}") from exc
        try:
            self._stdin.write(payload + b"\n")
            self._stdin.flush()
        except (BrokenPipeError, OSError, ValueError) as exc:
            raise self._closed_error(f"could not send `{method}`") from exc

        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                self._abort_timeout(method, timeout)
            try:
                raw = self._replies.get(timeout=max(remaining, 0.0))
            except queue.Empty:
                self._abort_timeout(method, timeout)
            if raw is None:
                raise self._closed_error(f"the engine exited before answering `{method}`")
            try:
                reply = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProtocolError(f"the engine sent invalid JSON: {raw[:200]!r}") from exc
            if not isinstance(reply, dict):
                raise ProtocolError(f"expected a JSON object reply, got {type(reply).__name__}")
            if reply.get("id") != request_id:
                raise ProtocolError(f"reply id {reply.get('id')!r} does not match request id {request_id}")
            ok = reply.get("ok")
            if ok is True:
                return reply.get("result")
            if ok is False:
                error = reply.get("error")
                if not isinstance(error, dict):
                    raise ProtocolError(f"error reply has no error object: {reply!r}")
                code = str(error.get("code", "failed"))
                message = str(error.get("message", "the command failed"))
                raise command_error(code, message, command=method)
            raise ProtocolError(f"reply has no boolean `ok`: {reply!r}")

    def _abort_timeout(self, method: str, timeout: float) -> None:
        with contextlib.suppress(OSError):
            self._proc.terminate()
        self._closed = True
        with contextlib.suppress(OSError):
            self._stdin.close()
        raise BridgeTimeoutError(f"the WordCraft engine did not answer `{method}` within {timeout:.1f}s")

    def _wait_exit(self, timeout: float) -> int | None:
        try:
            return self._proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            return None

    def _closed_error(self, context: str) -> BridgeClosedError:
        returncode = self._wait_exit(5.0)
        self._stderr_thread.join(timeout=2.0)
        parts = [f"{context}: the WordCraft engine is no longer running"]
        if returncode is not None:
            parts.append(f"exit code {returncode}")
        tail = self.stderr_tail()
        if tail:
            parts.append(tail)
        return BridgeClosedError("; ".join(parts))

    def close(self) -> None:
        """End the session cleanly (``quit``) and stop the process; safe to call twice."""
        with self._lock:
            if self._closed:
                self._cleanup()
                return
            try:
                if self._proc.poll() is None:
                    with contextlib.suppress(WordCraftError):
                        self._roundtrip("quit", {}, 5.0)
            finally:
                self._closed = True
                self._cleanup()

    def _cleanup(self) -> None:
        if self._cleaned:
            return
        self._cleaned = True
        with contextlib.suppress(OSError):
            self._stdin.close()
        returncode = self._wait_exit(5.0)
        if returncode is None:
            with contextlib.suppress(OSError):
                self._proc.terminate()
            if self._wait_exit(2.0) is None:
                with contextlib.suppress(OSError):
                    self._proc.kill()
                self._wait_exit(2.0)
        self._stdout_thread.join(timeout=2.0)
        self._stderr_thread.join(timeout=2.0)
        for stream in (self._stdout, self._stderr):
            with contextlib.suppress(OSError):
                stream.close()
        with contextlib.suppress(Exception):
            self._finalizer.detach()
