from __future__ import annotations

import math
from pathlib import Path

import pytest

from wordcraft import (
    BatchResult,
    BridgeClosedError,
    Client,
    CommandFailedError,
    Document,
    DocumentClosedError,
    InvalidParamsError,
    UnknownCommandError,
)


def test_commands_catalog_and_query_filter(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path) as client:
        catalog = client.commands()
        assert len(catalog) > 20
        ids = [entry.id for entry in catalog]
        assert len(ids) == len(set(ids))
        assert "text.insert" in ids
        insert = next(entry for entry in catalog if entry.id == "text.insert")
        assert insert.mutates is True
        assert insert.label and insert.params
        assert insert.raw["id"] == "text.insert"

        filtered = client.commands("PROPERTIES")
        assert filtered
        assert len(filtered) < len(catalog)
        assert all("properties" in f"{e.id} {e.label} {e.location}".lower() for e in filtered)
        assert any(entry.id == "file.properties" for entry in filtered)
        assert client.commands("no-such-command-xyz") == []
        with pytest.raises(TypeError):
            client.commands(5)  # type: ignore[arg-type]


def test_execute_text_inspect_fields_and_errors(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path, author="Test Author") as client:
        doc = client.new_document()
        doc.execute("text.insert", {"text": "Hello"})
        assert doc.text() == "Hello"
        assert "Hello" in doc.text(stories=True)
        doc.execute("text.newParagraph")
        doc.execute("text.insert", {"text": "Second"})
        assert doc.text() == "Hello\nSecond"

        text_commands = doc.commands("text.insert")
        assert any(entry.id == "text.insert" for entry in text_commands)
        assert all("text.insert" in f"{e.id} {e.label} {e.location}".lower() for e in text_commands)

        overview = doc.inspect()
        assert isinstance(overview["blocks"], list) and overview["blocks"]
        assert overview["pages"] >= 1
        assert overview["words"] >= 2
        assert "Hello" in str(overview["blocks"])
        without_text = doc.inspect(text=False)
        assert isinstance(without_text, dict) and "blocks" in without_text

        fields = doc.fields()
        assert fields == {"fields": [], "total": 0, "truncated": False}
        assert doc.fields(limit=1)["fields"] == []
        with pytest.raises(ValueError):
            doc.fields(limit=-1)
        with pytest.raises(TypeError):
            doc.fields(limit=True)
        with pytest.raises(TypeError):
            doc.fields(story=5)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            doc.fields(limit="2")  # type: ignore[arg-type]

        with pytest.raises(UnknownCommandError) as unknown:
            doc.execute("not.a.command")
        assert unknown.value.code == "unknown_command"
        assert unknown.value.command == "not.a.command"
        with pytest.raises(InvalidParamsError) as invalid:
            doc.execute("file.properties", {"revision": -1})
        assert invalid.value.code == "invalid_params"
        assert invalid.value.command == "file.properties"
        with pytest.raises(ValueError):
            doc.execute("", {})
        with pytest.raises(TypeError):
            doc.execute("text.insert", [("text", "x")])  # type: ignore[arg-type]


def test_batch_run_modes_and_client_side_validation(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path) as client:
        doc = client.new_document()
        batch = doc.batch(
            [
                ("text.insert", {"text": "One"}),
                "text.newParagraph",
                {"command": "text.insert", "params": {"text": "Two"}},
                {"command": "text.newParagraph", "params": None},
            ]
        )
        assert isinstance(batch, BatchResult)
        assert batch.all_ok is True
        assert batch.stopped is False
        assert batch.completed == 4
        assert len(batch) == 4
        assert [item.command for item in batch] == [
            "text.insert",
            "text.newParagraph",
            "text.insert",
            "text.newParagraph",
        ]
        assert all(item.ok and item.error is None for item in batch)
        assert batch.results[0].result is not None
        assert doc.text().splitlines() == ["One", "Two"]

        other = client.new_document()
        stopped = other.batch([{"command": "not.a.command"}, {"command": "text.insert", "params": {"text": "Skipped"}}])
        assert stopped.stopped is True
        assert stopped.completed == 1
        assert len(stopped) == 1
        assert stopped.all_ok is False
        failed = stopped.results[0]
        assert failed.ok is False and failed.result is None
        assert isinstance(failed.error, UnknownCommandError)
        assert "Skipped" not in other.text()

        continued = other.batch(
            [
                {"command": "not.a.command", "params": None},
                ["text.insert", {"text": "Ran"}],
                ["text.insert", {"text": 42}],
            ],
            keep_going=True,
        )
        assert continued.stopped is False
        assert continued.all_ok is False
        assert continued.completed == 3
        assert [item.ok for item in continued] == [False, True, False]
        assert isinstance(continued.results[0].error, UnknownCommandError)
        assert isinstance(continued.results[2].error, InvalidParamsError)
        assert "Ran" in other.text()

        with pytest.raises(TypeError):
            client.batch("text.insert")
        with pytest.raises(TypeError):
            doc.batch([123])
        with pytest.raises(ValueError):
            doc.batch([""])
        with pytest.raises(ValueError):
            doc.batch([{"command": "x", "extra": 1}])
        with pytest.raises(TypeError):
            doc.batch([("x",)])
        with pytest.raises(TypeError):
            doc.batch([("x", "not-a-mapping")])
        with pytest.raises(TypeError):
            doc.batch(["text.newParagraph"], keep_going="yes")  # type: ignore[arg-type]


def test_save_copy_export_pdf_and_render_page(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path, author="Save Author") as client:
        doc = client.new_document()
        doc.execute("text.insert", {"text": "Report body"})
        with pytest.raises(InvalidParamsError, match="path"):
            doc.save()

        saved = doc.save("report.docx")
        assert saved.saved is True
        assert saved.path == client.root / "report.docx"
        assert saved.path is not None and saved.path.is_file() and saved.path.stat().st_size > 0
        assert saved.encrypted is False
        assert saved.copy is False
        assert saved.rewritten is False
        info = client.documents()[0]
        assert info.path == saved.path
        assert info.dirty is False

        copied = doc.save("copy.docx", copy=True)
        assert copied.saved is True and copied.copy is True
        assert copied.path == client.root / "copy.docx"
        assert copied.path is not None and copied.path.is_file()
        assert client.documents()[0].path == saved.path

        pdf = doc.export_pdf("report")
        assert pdf == client.root / "report.pdf"
        assert pdf.read_bytes().startswith(b"%PDF-")
        explicit = doc.export_pdf(client.root / "explicit.pdf")
        assert explicit == client.root / "explicit.pdf"
        assert explicit.is_file()
        with pytest.raises(ValueError):
            doc.export_pdf("")
        with pytest.raises(TypeError):
            doc.export_pdf("x.pdf", markup="yes")  # type: ignore[arg-type]

        image = doc.render_page()
        assert image.png.startswith(b"\x89PNG\r\n\x1a\n")
        assert bytes(image) == image.png
        assert image.page == 1
        assert image.pages >= 1
        assert image.width > 0 and image.height > 0
        assert image.scale == 1.0
        bigger = doc.render_page(1, scale=2.0)
        assert bigger.scale == 2.0
        assert bigger.width > image.width and bigger.height > image.height
        out = image.save(client.root / "page1.png")
        assert out.read_bytes() == image.png
        with pytest.raises(InvalidParamsError):
            doc.render_page(image.pages + 1)
        with pytest.raises(ValueError):
            doc.render_page(0)
        with pytest.raises(TypeError):
            doc.render_page(True)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            doc.render_page(1, scale=0)
        with pytest.raises(ValueError):
            doc.render_page(1, scale=math.nan)
        with pytest.raises(TypeError):
            doc.render_page(1, scale=True)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            doc.render_page(1, scale="1")  # type: ignore[arg-type]


def test_document_lifecycle_addressing_and_closing(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path, author="Lifecycle Author") as client:
        first = client.new_document()
        first.execute("text.insert", {"text": "FirstToken"})
        assert [d.id for d in client.documents()] == [first.id]
        second = client.new_document("sample")
        docs = client.documents()
        assert len(docs) == 2
        assert [d.id for d in docs if d.active] == [second.id]
        assert first.id != second.id

        first.execute("text.insert", {"text": " AddressedToken"})
        assert first.text() == "FirstToken AddressedToken"
        assert "AddressedToken" not in second.text()
        client.execute("text.insert", {"text": " extra"}, doc=first)
        assert first.text() == "FirstToken AddressedToken extra"
        assert client.text(doc=first) == "FirstToken AddressedToken extra"
        assert "blocks" in client.inspect(doc=first)
        batch = client.batch([("text.insert", {"text": "!"})], doc=first)
        assert batch.all_ok and first.text().endswith("!")
        assert [d.id for d in client.documents() if d.active] == [second.id]
        assert client.document(first.id) is first
        with pytest.raises(DocumentClosedError):
            client.document(999_999)

        closed_second = client.close_document(second)
        assert closed_second.closed == second.id
        assert second.closed is True
        assert first.closed is False
        first.execute("text.insert", {"text": " dirty"})
        with pytest.raises(CommandFailedError):
            first.close()
        assert first.closed is False
        close_result = first.close(force=True)
        assert close_result.closed == first.id
        assert first.closed is True
        assert len(client.documents()) == 1
        assert client.documents()[0].active is True
        assert client.documents()[0].id != first.id

        with pytest.raises(DocumentClosedError):
            first.text()
        with pytest.raises(DocumentClosedError):
            first.execute("text.newParagraph")
        with pytest.raises(DocumentClosedError):
            _ = first.properties
        with pytest.raises(DocumentClosedError):
            first.save("closed.docx")
        with pytest.raises(DocumentClosedError):
            first.render_page()
        with pytest.raises(DocumentClosedError):
            first.commands()


def test_open_document_reuses_open_handle(tmp_path: Path, cli_path: Path) -> None:
    with Client(root=tmp_path, cli=cli_path) as client:
        doc = client.new_document()
        doc.execute("text.insert", {"text": "Opened body"})
        doc.save("open.docx")
        doc.close()
        reopened = client.open_document("open.docx")
        assert reopened.text() == "Opened body"
        assert client.documents()[0].active is True
        assert any(d.id == reopened.id for d in client.documents())
        again = client.open_document(client.root / "open.docx")
        assert again is reopened
        with pytest.raises(CommandFailedError):
            client.open_document("missing-file.docx")
        with pytest.raises(ValueError):
            client.open_document("")
        with pytest.raises(TypeError):
            client.open_document("open.docx", password=5)  # type: ignore[arg-type]


def test_document_convenience_factories_own_their_client(tmp_path: Path, cli_path: Path) -> None:
    with Document.new(cli=cli_path, root=tmp_path, author="Convenience Author") as doc:
        assert doc.client.closed is False
        doc.execute("text.insert", {"text": "Convenience body"})
        doc.properties.title = "Convenience Title"
        saved = doc.save("conv.docx")
        assert saved.saved and (tmp_path / "conv.docx").is_file()
        pdf = doc.export_pdf("conv")
        assert pdf == (tmp_path / "conv.pdf").resolve()
        assert pdf.read_bytes().startswith(b"%PDF-")
        owned = doc.client
    assert doc.closed is True
    assert owned.closed is True

    with Document.open("conv.docx", root=tmp_path, cli=cli_path) as reopened:
        assert "Convenience body" in reopened.text()
        assert reopened.properties.title == "Convenience Title"
        reopened_client = reopened.client
        assert reopened_client.closed is False
    assert reopened.closed is True
    assert reopened_client.closed is True

    with Document.new(cli=cli_path, root=tmp_path) as dirty:
        dirty.execute("text.insert", {"text": "discarded on exit"})
        dirty_client = dirty.client
    assert dirty.closed is True
    assert dirty_client.closed is True

    with pytest.raises(InvalidParamsError):
        Document.new("not-a-template", cli=cli_path, root=tmp_path)
    with pytest.raises(CommandFailedError):
        Document.open("missing.docx", cli=cli_path, root=tmp_path)


def test_client_argument_validation_and_closed_behavior(tmp_path: Path, cli_path: Path) -> None:
    with pytest.raises(TypeError):
        Client(root=tmp_path, cli=cli_path, author=5)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Client(root=tmp_path, cli=cli_path, timeout=0)
    with pytest.raises(ValueError):
        Client(root=tmp_path, cli=cli_path, startup_timeout=-1)

    client = Client(root=tmp_path, cli=cli_path)
    try:
        doc = client.new_document()
        other = Client(root=tmp_path, cli=cli_path)
        try:
            other_doc = other.new_document()
            with pytest.raises(ValueError):
                client.execute("text.newParagraph", doc=other_doc)
            with pytest.raises(ValueError):
                client.close_document(other_doc)
        finally:
            other.close()
        with pytest.raises(TypeError):
            client.new_document(5)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.document(True)
        with pytest.raises(TypeError):
            client.document("1")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.close_document(force="yes")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.close_document(doc="1")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.save(doc=doc, preserve_metadata=1)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            client.export_pdf("")
        with pytest.raises(TypeError):
            client.export_pdf("x.pdf", markup="yes")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.text(stories="yes")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.inspect(text="yes")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.render_page(page=True)
        with pytest.raises(ValueError):
            client.render_page(page=0)
        with pytest.raises(ValueError):
            client.render_page(scale=math.nan)
        with pytest.raises(TypeError):
            client.render_page(scale=True)  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            doc.save(preserve_metadata=1)  # type: ignore[arg-type]
        with pytest.raises(ValueError):
            client.execute("")  # type: ignore[arg-type]
        with pytest.raises(TypeError):
            client.execute("text.newParagraph", "params")  # type: ignore[arg-type]
    finally:
        client.close()

    assert client.closed is True
    with pytest.raises(BridgeClosedError):
        client.text()
    with pytest.raises(BridgeClosedError):
        client.new_document()
