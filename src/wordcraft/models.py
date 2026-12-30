"""Typed result and information objects returned by the client."""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import CommandError, command_error

__all__ = [
    "BatchItem",
    "BatchResult",
    "BridgeInfo",
    "CloseResult",
    "CommandInfo",
    "DocumentInfo",
    "PageImage",
    "SaveResult",
]


def _path_or_none(value: Any) -> Path | None:
    if value is None:
        return None
    return Path(os.fspath(value))


@dataclass(frozen=True)
class DocumentInfo:
    """One open document, as ``Client.documents()`` lists it."""

    id: int
    title: str
    path: Path | None
    dirty: bool
    active: bool

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> DocumentInfo:
        return cls(
            id=int(payload["id"]),
            title=str(payload.get("title", "")),
            path=_path_or_none(payload.get("path")),
            dirty=bool(payload.get("dirty", False)),
            active=bool(payload.get("active", False)),
        )


@dataclass(frozen=True)
class BridgeInfo:
    """The engine process's greeting from ``hello``."""

    protocol: int
    name: str
    version: str
    root: Path
    documents: tuple[DocumentInfo, ...]

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> BridgeInfo:
        documents = payload.get("documents") or []
        return cls(
            protocol=int(payload["protocol"]),
            name=str(payload.get("name", "")),
            version=str(payload.get("version", "")),
            root=Path(os.fspath(payload["root"])),
            documents=tuple(DocumentInfo.from_payload(item) for item in documents),
        )


@dataclass(frozen=True)
class CloseResult:
    """The outcome of closing a document."""

    closed: int
    active: int
    documents: tuple[DocumentInfo, ...]

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> CloseResult:
        documents = payload.get("documents") or []
        return cls(
            closed=int(payload["closed"]),
            active=int(payload["active"]),
            documents=tuple(DocumentInfo.from_payload(item) for item in documents),
        )


@dataclass(frozen=True)
class CommandInfo:
    """One entry of the engine command catalog."""

    id: str
    label: str
    location: str
    shortcut: str
    params: str
    mutates: bool
    raw: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> CommandInfo:
        return cls(
            id=str(payload.get("id", "")),
            label=str(payload.get("label", "")),
            location=str(payload.get("location", "")),
            shortcut=str(payload.get("shortcut") or ""),
            params=str(payload.get("params", "")),
            mutates=bool(payload.get("mutates", False)),
            raw=dict(payload),
        )


@dataclass(frozen=True)
class SaveResult:
    """The result of saving or exporting a document."""

    saved: bool
    path: Path | None
    encrypted: bool = False
    copy: bool = False
    rewritten: bool | None = None
    warning: str | None = None
    raw: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> SaveResult:
        rewritten = payload.get("rewritten")
        return cls(
            saved=bool(payload.get("saved", False)),
            path=_path_or_none(payload.get("path")),
            encrypted=bool(payload.get("encrypted", False)),
            copy=bool(payload.get("copy", False)),
            rewritten=bool(rewritten) if rewritten is not None else None,
            warning=str(payload["warning"]) if payload.get("warning") is not None else None,
            raw=dict(payload),
        )


@dataclass(frozen=True)
class PageImage:
    """A rendered page as PNG bytes (rendered in the engine, not written to disk)."""

    page: int
    png: bytes
    width: int
    height: int
    pages: int
    scale: float

    def save(self, path: str | os.PathLike[str]) -> Path:
        """Write the PNG to *path* and return it."""
        target = Path(path)
        target.write_bytes(self.png)
        return target

    def __bytes__(self) -> bytes:
        return self.png


@dataclass(frozen=True)
class BatchItem:
    """One command's outcome inside a batch."""

    command: str
    ok: bool
    result: Any = None
    error: CommandError | None = None

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> BatchItem:
        command = str(payload.get("command", ""))
        ok = bool(payload.get("ok", False))
        if ok:
            return cls(command=command, ok=True, result=payload.get("result"))
        raw_error = payload.get("error") or {}
        error = command_error(
            str(raw_error.get("code", "failed")),
            str(raw_error.get("message", "command failed")),
            command=command,
        )
        return cls(command=command, ok=False, error=error)


@dataclass(frozen=True)
class BatchResult:
    """The outcome of running several commands in order on one document."""

    results: tuple[BatchItem, ...]
    stopped: bool
    completed: int
    raw: Mapping[str, Any] = field(default_factory=dict, repr=False, compare=False)

    @property
    def all_ok(self) -> bool:
        """Whether every command succeeded (and, unless stopped, all ran)."""
        return not self.stopped and all(item.ok for item in self.results)

    def __iter__(self) -> Iterator[BatchItem]:
        return iter(self.results)

    def __len__(self) -> int:
        return len(self.results)

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> BatchResult:
        items = payload.get("results") or []
        results = tuple(BatchItem.from_payload(item) for item in items)
        completed = payload.get("completed")
        return cls(
            results=results,
            stopped=bool(payload.get("stopped", False)),
            completed=int(completed) if completed is not None else len(results),
            raw=dict(payload),
        )
