"""The document layer: a handle for one open document in a :class:`~wordcraft.Client`.

``Document`` adds document-addressed operations (reading text and structure,
running commands, batching, rendering, exporting) on top of the client, and
owns the :class:`~wordcraft.Properties` metadata view with explicit-edit
semantics.

``Document.new()`` and ``Document.open()`` are convenience factories that start
a private client for the document; close the document when finished (or use it
as a context manager). A document obtained from an existing :class:`Client` does
not own that client, and closing it leaves the other documents running.
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .errors import DocumentClosedError, ProtocolError
from .models import BatchResult, CloseResult, CommandInfo, PageImage, SaveResult
from .properties import Properties

if TYPE_CHECKING:
    from .client import Client

__all__ = ["Document"]


class Document:
    """One open document in a WordCraft engine session."""

    def __init__(
        self,
        client: Client,
        doc_id: int,
        *,
        is_new: bool = False,
        file_backed: bool | None = None,
        owned_client: Client | None = None,
    ) -> None:
        self._client = client
        self._id = doc_id
        self._closed = False
        self._file_backed = (not is_new) if file_backed is None else file_backed
        self._owned_client = owned_client
        self._properties: Properties | None = None

    # ---- factories ------------------------------------------------------------------

    @classmethod
    def new(
        cls,
        template: str = "blank",
        *,
        root: str | os.PathLike[str] | None = None,
        author: str | None = None,
        cli: str | os.PathLike[str] | None = None,
        timeout: float = 60.0,
        startup_timeout: float = 30.0,
        env: Mapping[str, str] | None = None,
    ) -> Document:
        """Create a document in a private client started with these options.

        The caller owns the returned document; close it when finished (or use a
        ``with`` block) so the engine process stops promptly. To keep several
        documents in one engine process, use :class:`wordcraft.Client` instead.
        """
        from .client import Client

        client = Client(root=root, author=author, cli=cli, timeout=timeout, startup_timeout=startup_timeout, env=env)
        try:
            document = client.new_document(template)
        except BaseException:
            client.close()
            raise
        document._owned_client = client
        return document

    @classmethod
    def open(
        cls,
        path: str | os.PathLike[str],
        *,
        password: str | None = None,
        root: str | os.PathLike[str] | None = None,
        author: str | None = None,
        cli: str | os.PathLike[str] | None = None,
        timeout: float = 60.0,
        startup_timeout: float = 30.0,
        env: Mapping[str, str] | None = None,
    ) -> Document:
        """Open a document file in a private client started with these options.

        Relative *path* values resolve against *root* (the current directory by
        default). The caller owns the returned document; close it when finished.
        """
        from .client import Client

        client = Client(root=root, author=author, cli=cli, timeout=timeout, startup_timeout=startup_timeout, env=env)
        try:
            document = client.open_document(path, password=password)
        except BaseException:
            client.close()
            raise
        document._owned_client = client
        return document

    # ---- identity and state ---------------------------------------------------------

    @property
    def id(self) -> int:
        """The document's id within its client (fixed for the session)."""
        return self._id

    @property
    def client(self) -> Client:
        """The client that owns the engine session this document lives in."""
        return self._client

    @property
    def closed(self) -> bool:
        """Whether this handle has been closed or its client has ended."""
        return self._closed

    @property
    def _is_file_backed(self) -> bool:
        return self._file_backed

    def _check_open(self) -> None:
        if self._closed:
            raise DocumentClosedError("the document is closed")

    def _mark_closed(self) -> None:
        self._closed = True

    def __repr__(self) -> str:
        state = "closed" if self._closed else "open"
        return f"Document(id={self._id}, {state})"

    # ---- commands -------------------------------------------------------------------

    def execute(self, command: str, params: Mapping[str, Any] | None = None) -> Any:
        """Run one engine command on this document and return its raw result.

        Command ids, parameters and results are documented in the WordCraft
        command catalog (``Client.commands()``). Errors raise subclasses of
        :class:`~wordcraft.CommandError`.
        """
        self._check_open()
        return self._client.execute(command, params, doc=self._id)

    def batch(
        self,
        commands: Iterable[str | Mapping[str, Any] | Sequence[Any]],
        *,
        keep_going: bool = False,
    ) -> BatchResult:
        """Run several commands in order on this document and report each outcome.

        Entries are command ids, ``{"command": id, "params": {...}}`` mappings or
        ``(id, params)`` pairs. Without ``keep_going`` the first failure stops
        the batch; with it every command runs and each result carries its own
        success or error.
        """
        self._check_open()
        return self._client.batch(commands, doc=self._id, keep_going=keep_going)

    # ---- reading --------------------------------------------------------------------

    def text(self, *, stories: bool = False) -> str:
        """The document's body text (or body plus headers, footers and comments)."""
        self._check_open()
        return self._client.text(doc=self._id, stories=stories)

    def inspect(self, *, text: bool | None = True) -> dict[str, Any]:
        """Structured overview: blocks, styles, formatting, tables, sections and parts."""
        self._check_open()
        return self._client.inspect(doc=self._id, text=text)

    def fields(self, *, story: str | None = None, limit: int | None = None) -> dict[str, Any]:
        """List fields in *story* (or the main body) with the text each shows."""
        self._check_open()
        return self._client.fields(doc=self._id, story=story, limit=limit)

    def commands(self, query: str | None = None) -> list[CommandInfo]:
        """The engine command catalog, optionally filtered by id, label or location.

        Use the returned command ids with :meth:`execute` or :meth:`batch`.
        """
        self._check_open()
        return self._client.commands(query)

    # ---- metadata -------------------------------------------------------------------

    @property
    def properties(self) -> Properties:
        """The document's editable metadata, with explicit-edit semantics.

        The first access reads the document's current metadata (sending no
        changes). Assigning attributes records pending edits; they are sent only
        when :meth:`Properties.apply` runs or when :meth:`save` writes the
        document. Reading or editing content never changes metadata on its own.
        """
        self._check_open()
        if self._properties is None:
            self._properties = Properties(self)
        return self._properties

    def _properties_read(self) -> Mapping[str, Any]:
        self._check_open()
        result = self._client.execute("file.properties", {}, doc=self._id)
        if not isinstance(result, Mapping):
            raise ProtocolError("the file.properties reply was not an object")
        return result

    def _properties_write(self, changes: Mapping[str, Any]) -> Mapping[str, Any]:
        self._check_open()
        result = self._client.execute("file.properties", changes, doc=self._id)
        if not isinstance(result, Mapping):
            raise ProtocolError("the file.properties reply was not an object")
        return result

    # ---- saving, exporting and rendering --------------------------------------------

    def save(
        self,
        path: str | os.PathLike[str] | None = None,
        *,
        preserve_metadata: bool | None = None,
        password: str | None = None,
        markup: bool | None = None,
        strict: bool | None = None,
        metric_font_notices: bool | None = None,
        copy: bool | None = None,
        flatten_radio_controls: bool | None = None,
        if_unchanged: bool | None = None,
        format: str | None = None,
    ) -> SaveResult:
        """Save the document to *path* or its current file.

        Pending metadata edits made through :attr:`properties` are applied first.
        ``preserve_metadata`` chooses whether the engine adds Word's save stamp
        (modified time, last-modified-by, revision and an empty created):

        * ``None`` (the default) preserves metadata for a document opened from or
          previously saved to a file, so editing content never rewrites existing
          metadata; for a brand-new document it stamps the save unless an
          explicit metadata edit touched one of the stamped fields.
        * ``True`` always writes the metadata as it stands.
        * ``False`` always adds the save stamp, which replaces the stamped fields.

        ``copy=True`` exports to *path* while the document keeps its own file and
        stays as it was; a normal save to a new path makes that file the
        document's own.
        """
        self._check_open()
        if preserve_metadata is not None and not isinstance(preserve_metadata, bool):
            raise TypeError(f"preserve_metadata must be a bool or None, not {type(preserve_metadata).__name__}")
        properties = self._properties
        stamp_edited = properties is not None and properties._touches_stamp_fields()
        if properties is not None and properties.is_dirty:
            properties.apply()
        if preserve_metadata is None:
            preserve_metadata = True if self._file_backed else stamp_edited
        result = self._client.save(
            self,
            path,
            preserve_metadata=preserve_metadata,
            password=password,
            markup=markup,
            strict=strict,
            metric_font_notices=metric_font_notices,
            copy=copy,
            flatten_radio_controls=flatten_radio_controls,
            if_unchanged=if_unchanged,
            format=format,
        )
        if result.saved and not result.copy:
            self._file_backed = True
            if properties is not None:
                properties.reload()
        return result

    def export_pdf(
        self,
        path: str | os.PathLike[str],
        *,
        markup: bool | None = None,
        strict: bool | None = None,
    ) -> Path:
        """Export the document to a PDF and return the written path.

        A ``.pdf`` extension is appended when *path* does not already end in it.
        """
        self._check_open()
        return self._client.export_pdf(path, doc=self._id, markup=markup, strict=strict)

    def render_page(self, page: int = 1, *, scale: float = 1.0) -> PageImage:
        """Render one page as laid out in the engine and return its PNG bytes."""
        self._check_open()
        return self._client.render_page(doc=self._id, page=page, scale=scale)

    # ---- lifecycle ------------------------------------------------------------------

    def close(self, *, force: bool = False) -> CloseResult:
        """Close the document; a dirty document is refused unless ``force=True``.

        A document that owns its client (from :meth:`new` or :meth:`open`) also
        stops that client's engine process once the document closes.
        """
        self._check_open()
        result = self._client.close_document(self, force=force)
        self._mark_closed()
        if self._owned_client is not None:
            self._owned_client.close()
        return result

    def __enter__(self) -> Document:
        self._check_open()
        return self

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        if self._closed:
            return
        with contextlib.suppress(DocumentClosedError):
            self.close(force=True)
