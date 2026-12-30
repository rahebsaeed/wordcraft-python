"""The client layer: one engine session and document factories."""

from __future__ import annotations

import base64
import binascii
import math
import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .errors import (
    BridgeClosedError,
    BridgeStartupError,
    BridgeTimeoutError,
    CommandError,
    DocumentClosedError,
    ProtocolError,
)
from .models import (
    BatchResult,
    BridgeInfo,
    CloseResult,
    CommandInfo,
    DocumentInfo,
    PageImage,
    SaveResult,
)
from .properties import _PropertiesOwner
from .transport import PROTOCOL_VERSION, BridgeTransport, resolve_cli

if TYPE_CHECKING:
    from .document import Document

__all__ = ["Client"]


def _bool_option(value: bool | None, name: str) -> bool | None:
    if value is None:
        return None
    if not isinstance(value, bool):
        raise TypeError(f"{name} must be a bool or None, not {type(value).__name__}")
    return value


def _string_option(value: str | None, name: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string or None, not {type(value).__name__}")
    return value


def _path_option(value: str | os.PathLike[str] | None, name: str = "path") -> str | None:
    if value is None:
        return None
    text = os.fspath(value)
    if not isinstance(text, str):
        raise TypeError(f"{name} must be a string or PathLike[str], not bytes")
    if not text:
        raise ValueError(f"{name} must not be empty")
    return text


class Client:
    """One WordCraft engine session, holding one or more open documents.

    Start the engine with a working folder (``root``, default the current
    directory) and optional tracked-changes author. Use it as a context manager
    or call :meth:`close`; one engine process runs per client.
    """

    def __init__(
        self,
        root: str | os.PathLike[str] | None = None,
        *,
        author: str | None = None,
        cli: str | os.PathLike[str] | None = None,
        timeout: float = 60.0,
        startup_timeout: float = 30.0,
        env: Mapping[str, str] | None = None,
    ) -> None:
        if author is not None and not isinstance(author, str):
            raise TypeError(f"author must be a string or None, not {type(author).__name__}")
        root_path = Path.cwd() if root is None else Path(os.fspath(root)).expanduser()
        root_path = root_path.resolve()
        cli_path = resolve_cli(cli, env=env)
        self._transport = BridgeTransport(
            cli_path,
            root=root_path,
            author=author,
            timeout=timeout,
            startup_timeout=startup_timeout,
        )
        self._closed = False
        self._documents: dict[int, Document] = {}
        try:
            raw_hello = self._transport.request("hello", {}, timeout=startup_timeout)
        except (BridgeClosedError, BridgeTimeoutError) as exc:
            self._transport.close()
            raise BridgeStartupError(str(exc)) from exc
        except BaseException:
            self._transport.close()
            raise
        if not isinstance(raw_hello, Mapping):
            self._transport.close()
            raise ProtocolError("the engine's hello reply was not a JSON object")
        protocol = raw_hello.get("protocol")
        if protocol != PROTOCOL_VERSION:
            self._transport.close()
            raise BridgeStartupError(
                f"the engine speaks bridge protocol {protocol!r}; this package expects protocol {PROTOCOL_VERSION}"
            )
        self._info = BridgeInfo.from_payload(raw_hello)

    # ---- session information --------------------------------------------------------

    @property
    def info(self) -> BridgeInfo:
        """The engine's startup greeting (version, root, open documents)."""
        return self._info

    @property
    def root(self) -> Path:
        """The working folder relative paths in saves and exports resolve against."""
        return self._info.root

    @property
    def engine_version(self) -> str:
        """The version string reported by the running engine."""
        return self._info.version

    @property
    def protocol_version(self) -> int:
        """The bridge protocol version (currently 1)."""
        return self._info.protocol

    @property
    def closed(self) -> bool:
        return self._closed

    def ping(self) -> bool:
        """Check that the engine is alive and answering."""
        result = self._request("ping", {})
        return isinstance(result, Mapping) and result.get("pong") is True

    def _request(self, method: str, params: Mapping[str, Any] | None = None) -> Any:
        if self._closed:
            raise BridgeClosedError("the WordCraft client is closed")
        return self._transport.request(method, params)

    # ---- documents ------------------------------------------------------------------

    def _apply_documents(self, raw_documents: Sequence[Mapping[str, Any]]) -> list[DocumentInfo]:
        documents = [DocumentInfo.from_payload(item) for item in raw_documents]
        open_ids = {doc.id for doc in documents}
        for doc_id in list(self._documents):
            if doc_id not in open_ids:
                handle = self._documents.pop(doc_id)
                handle._mark_closed()
        return documents

    def documents(self) -> list[DocumentInfo]:
        """All open documents, in tab order, with the active one marked."""
        result = self._request("documents", {})
        if not isinstance(result, Mapping) or not isinstance(result.get("documents"), list):
            raise ProtocolError("the documents reply has no documents list")
        return self._apply_documents(result["documents"])

    def new_document(self, template: str = "blank") -> Document:
        """Create a document from a built-in template: blank, sample, letter, resume or report."""
        if not isinstance(template, str):
            raise TypeError(f"template must be a string, not {type(template).__name__}")
        result = self._request("new", {"template": template})
        if not isinstance(result, Mapping) or "id" not in result:
            raise ProtocolError("the new-document reply has no document id")
        if isinstance(result.get("documents"), list):
            self._apply_documents(result["documents"])
        doc_id = int(result["id"])
        from .document import Document

        handle = Document(self, doc_id, is_new=True)
        self._documents[doc_id] = handle
        return handle

    def open_document(
        self,
        path: str | os.PathLike[str],
        *,
        password: str | None = None,
    ) -> Document:
        """Open a document file; relative paths resolve against :attr:`root`."""
        path_text = _path_option(path)
        assert path_text is not None
        password = _string_option(password, "password")
        params: dict[str, Any] = {"path": path_text}
        if password is not None:
            params["password"] = password
        result = self._request("open", params)
        if not isinstance(result, Mapping) or "id" not in result:
            raise ProtocolError("the open-document reply has no document id")
        if isinstance(result.get("documents"), list):
            self._apply_documents(result["documents"])
        doc_id = int(result["id"])
        existing = self._documents.get(doc_id)
        if existing is not None and not existing.closed:
            existing._file_backed = True
            return existing
        from .document import Document

        handle = Document(self, doc_id, is_new=False, file_backed=True)
        self._documents[doc_id] = handle
        return handle

    def document(self, doc_id: int) -> Document:
        """Return a handle for an already open document id."""
        if isinstance(doc_id, bool) or not isinstance(doc_id, int):
            raise TypeError(f"document id must be an int, not {type(doc_id).__name__}")
        existing = self._documents.get(doc_id)
        if existing is not None and not existing.closed:
            return existing
        info = next((doc for doc in self.documents() if doc.id == doc_id), None)
        if info is None:
            raise DocumentClosedError(f"no open document has id {doc_id}")
        from .document import Document

        handle = Document(self, doc_id, is_new=info.path is None)
        self._documents[doc_id] = handle
        return handle

    def _doc_id(self, doc: Document | int | None) -> int | None:
        from .document import Document

        if doc is None:
            return None
        if isinstance(doc, Document):
            if doc.client is not self:
                raise ValueError("the document belongs to a different Client")
            doc._check_open()
            return doc.id
        if isinstance(doc, int) and not isinstance(doc, bool):
            return doc
        raise TypeError(f"doc must be a Document, an int id or None, not {type(doc).__name__}")

    def close_document(self, doc: Document | int | None = None, *, force: bool = False) -> CloseResult:
        """Close a document (the active one when *doc* is None).

        A document with unsaved changes is refused with
        :class:`~wordcraft.CommandFailedError` unless ``force=True``.
        """
        if not isinstance(force, bool):
            raise TypeError(f"force must be a bool, not {type(force).__name__}")
        doc_id = self._doc_id(doc)
        params: dict[str, Any] = {}
        if doc_id is not None:
            params["id"] = doc_id
        if force:
            params["force"] = True
        result = self._request("close", params)
        if not isinstance(result, Mapping):
            raise ProtocolError("the close reply was not an object")
        raw_documents = result.get("documents")
        documents = self._apply_documents(raw_documents if isinstance(raw_documents, list) else [])
        return CloseResult(closed=int(result["closed"]), active=int(result["active"]), documents=tuple(documents))

    # ---- commands -------------------------------------------------------------------

    def execute(
        self,
        command: str,
        params: Mapping[str, Any] | None = None,
        *,
        doc: Document | int | None = None,
    ) -> Any:
        """Run one engine command and return its raw result.

        Use :meth:`wordcraft.Document.execute` when working with a document
        handle; this form addresses any open document id.
        """
        if not isinstance(command, str) or not command:
            raise ValueError("command must be a non-empty string")
        if params is not None and not isinstance(params, Mapping):
            raise TypeError(f"params must be a mapping or None, not {type(params).__name__}")
        arguments = dict(params) if params is not None else {}
        request: dict[str, Any] = {"command": command, "params": arguments}
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            request["doc"] = doc_id
        try:
            return self._request("run", request)
        except CommandError as exc:
            if exc.command == "run":
                exc.command = command
            raise

    def batch(
        self,
        commands: Iterable[str | Mapping[str, Any] | Sequence[Any]],
        *,
        doc: Document | int | None = None,
        keep_going: bool = False,
    ) -> BatchResult:
        """Run several commands in order, optionally continuing after a failure."""
        if isinstance(commands, (str, bytes)):
            raise TypeError("commands must be an iterable of command ids or {command, params} mappings")
        if not isinstance(keep_going, bool):
            raise TypeError(f"keep_going must be a bool, not {type(keep_going).__name__}")
        normalized: list[Any] = []
        for index, entry in enumerate(commands, start=1):
            normalized.append(self._normalize_batch_entry(entry, index))
        request: dict[str, Any] = {"commands": normalized, "keepGoing": keep_going}
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            request["doc"] = doc_id
        result = self._request("batch", request)
        if not isinstance(result, Mapping):
            raise ProtocolError("the batch reply was not an object")
        return BatchResult.from_payload(result)

    @staticmethod
    def _normalize_batch_entry(entry: str | Mapping[str, Any] | Sequence[Any], index: int) -> Any:
        if isinstance(entry, str):
            if not entry:
                raise ValueError(f"command {index} must not be empty")
            return entry
        if isinstance(entry, Mapping):
            command = entry.get("command")
            if not isinstance(command, str) or not command:
                raise ValueError(f"command {index} needs a non-empty string `command`")
            extra = set(entry) - {"command", "params"}
            if extra:
                raise ValueError(f"command {index} has unknown keys: {', '.join(sorted(extra))}")
            params = entry.get("params")
            if params is None:
                return {"command": command}
            if not isinstance(params, Mapping):
                raise TypeError(f"command {index} (`{command}`): params must be a mapping or None")
            return {"command": command, "params": dict(params)}
        if isinstance(entry, Sequence) and not isinstance(entry, (str, bytes, bytearray)) and len(entry) == 2:
            command = entry[0]
            params = entry[1]
            if not isinstance(command, str) or not command:
                raise ValueError(f"command {index} needs a non-empty string command id")
            if params is None:
                return {"command": command}
            if not isinstance(params, Mapping):
                raise TypeError(f"command {index} (`{command}`): params must be a mapping or None")
            return {"command": command, "params": dict(params)}
        raise TypeError(f"command {index} must be a command id or an object with `command` and optional `params`")

    # ---- reading --------------------------------------------------------------------

    def text(self, *, doc: Document | int | None = None, stories: bool = False) -> str:
        """The document's body text (or body plus header/footer/comment stories)."""
        if not isinstance(stories, bool):
            raise TypeError(f"stories must be a bool, not {type(stories).__name__}")
        params: dict[str, Any] = {"stories": stories}
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            params["doc"] = doc_id
        result = self._request("text", params)
        if not isinstance(result, Mapping) or not isinstance(result.get("text"), str):
            raise ProtocolError("the text reply has no string text")
        return str(result["text"])

    def inspect(self, *, doc: Document | int | None = None, text: bool | None = True) -> dict[str, Any]:
        """Structured document overview (blocks, styles, formatting, tables, sections, parts)."""
        include_text = _bool_option(text, "text")
        params: dict[str, Any] = {}
        if include_text is not None:
            params["text"] = include_text
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            params["doc"] = doc_id
        result = self._request("inspect", params)
        if not isinstance(result, Mapping):
            raise ProtocolError("the inspect reply was not an object")
        return dict(result)

    def fields(
        self,
        *,
        doc: Document | int | None = None,
        story: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """List the fields in a story with the text each shows."""
        params: dict[str, Any] = {}
        story = _string_option(story, "story")
        if story is not None:
            params["story"] = story
        if limit is not None:
            if isinstance(limit, bool) or not isinstance(limit, int):
                raise TypeError(f"limit must be an int or None, not {type(limit).__name__}")
            if limit < 0:
                raise ValueError("limit must not be negative")
            params["limit"] = limit
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            params["doc"] = doc_id
        result = self._request("fields", params)
        if not isinstance(result, Mapping):
            raise ProtocolError("the fields reply was not an object")
        return dict(result)

    def commands(self, query: str | None = None) -> list[CommandInfo]:
        """The engine command catalog, optionally filtered by id, label or location."""
        query = _string_option(query, "query")
        result = self._request("commands", {} if query is None else {"query": query})
        if not isinstance(result, list):
            raise ProtocolError("the commands reply was not a list")
        return [CommandInfo.from_payload(item) for item in result]

    # ---- saving, exporting and rendering --------------------------------------------

    def save(
        self,
        doc: Document | int | None = None,
        path: str | os.PathLike[str] | None = None,
        *,
        preserve_metadata: bool = True,
        password: str | None = None,
        markup: bool | None = None,
        strict: bool | None = None,
        metric_font_notices: bool | None = None,
        copy: bool | None = None,
        flatten_radio_controls: bool | None = None,
        if_unchanged: bool | None = None,
        format: str | None = None,
    ) -> SaveResult:
        """Save a document to *path* (or its current file).

        ``preserve_metadata=True`` (the default here) writes the document's
        metadata exactly as it stands, without Word's save stamp. Passing
        ``False`` stamps modified time, last-modified-by, revision and (when
        empty) created, as an ordinary save does.
        """
        if not isinstance(preserve_metadata, bool):
            raise TypeError(f"preserve_metadata must be a bool, not {type(preserve_metadata).__name__}")
        path_text = _path_option(path)
        password = _string_option(password, "password")
        format = _string_option(format, "format")
        params: dict[str, Any] = {"preserveMetadata": preserve_metadata}
        if path_text is not None:
            params["path"] = path_text
        if password is not None:
            params["password"] = password
        for key, value in (
            ("markup", _bool_option(markup, "markup")),
            ("strict", _bool_option(strict, "strict")),
            ("metricFontNotices", _bool_option(metric_font_notices, "metric_font_notices")),
            ("copy", _bool_option(copy, "copy")),
            ("flattenRadioControls", _bool_option(flatten_radio_controls, "flatten_radio_controls")),
            ("ifUnchanged", _bool_option(if_unchanged, "if_unchanged")),
        ):
            if value is not None:
                params[key] = value
        if format is not None:
            params["format"] = format
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            params["doc"] = doc_id
        result = self._request("save", params)
        if not isinstance(result, Mapping):
            raise ProtocolError("the save reply was not an object")
        return SaveResult.from_payload(result)

    def export_pdf(
        self,
        path: str | os.PathLike[str],
        *,
        doc: Document | int | None = None,
        markup: bool | None = None,
        strict: bool | None = None,
    ) -> Path:
        """Export a PDF and return the file's path (``.pdf`` is added when missing)."""
        path_text = _path_option(path)
        assert path_text is not None
        params: dict[str, Any] = {"path": path_text}
        for key, value in (("markup", _bool_option(markup, "markup")), ("strict", _bool_option(strict, "strict"))):
            if value is not None:
                params[key] = value
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            params["doc"] = doc_id
        result = self._request("export_pdf", params)
        if not isinstance(result, Mapping) or not isinstance(result.get("path"), str):
            raise ProtocolError("the export_pdf reply has no path")
        return Path(result["path"])

    def render_page(
        self,
        *,
        doc: Document | int | None = None,
        page: int = 1,
        scale: float = 1.0,
    ) -> PageImage:
        """Render one page in the engine's layout and return its PNG bytes."""
        if isinstance(page, bool) or not isinstance(page, int):
            raise TypeError(f"page must be an int, not {type(page).__name__}")
        if page < 1:
            raise ValueError("page is 1-based and must be at least 1")
        if isinstance(scale, bool) or not isinstance(scale, (int, float)):
            raise TypeError(f"scale must be a number, not {type(scale).__name__}")
        scale_float = float(scale)
        if not math.isfinite(scale_float) or scale_float <= 0:
            raise ValueError("scale must be a positive finite number")
        params: dict[str, Any] = {"page": page, "scale": scale_float}
        doc_id = self._doc_id(doc)
        if doc_id is not None:
            params["doc"] = doc_id
        result = self._request("render_page", params)
        if not isinstance(result, Mapping) or not isinstance(result.get("png"), str):
            raise ProtocolError("the render_page reply has no png data")
        try:
            png = base64.b64decode(result["png"], validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ProtocolError("the render_page png data is not valid base64") from exc
        return PageImage(
            page=int(result.get("page", page)),
            png=png,
            width=int(result["width"]),
            height=int(result["height"]),
            pages=int(result["pages"]),
            scale=float(result.get("scale", scale_float)),
        )

    # ---- lifecycle ------------------------------------------------------------------

    def close(self) -> None:
        """End the engine session and stop its process; safe to call more than once."""
        if self._closed:
            return
        self._closed = True
        for handle in self._documents.values():
            handle._mark_closed()
        self._documents.clear()
        self._transport.close()

    def __enter__(self) -> Client:
        if self._closed:
            raise BridgeClosedError("the WordCraft client is closed")
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self.close()


# Type-check hint: Document implements this protocol by duck typing.
_ = _PropertiesOwner
