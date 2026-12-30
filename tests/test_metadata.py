from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest

from wordcraft import Client, Document, InvalidParamsError

CORE_PART = "docProps/core.xml"
APP_PART = "docProps/app.xml"
CUSTOM_PART = "docProps/custom.xml"


def _set_full_metadata(doc: Document) -> None:
    props = doc.properties
    props.title = "Metadata Paper Title"
    props.subject = "Document metadata preservation"
    props.author = "A. Author"
    props.keywords = "docx, metadata, preservation"
    props.comments = "Created to test metadata preservation"
    props.category = "Research"
    props.status = "Draft"
    props.last_modified_by = "Metadata Editor"
    props.revision = 17
    props.created = "2024-01-02T03:04:05Z"
    props.modified = "2024-02-03T04:05:06Z"
    props.last_printed = "2024-03-04"
    props.app.template = "WordCraft Normal.dotm"
    props.app.manager = "Program Manager"
    props.app.company = "Example Research Lab"
    props.app.hyperlink_base = "https://example.org/papers/"
    props.custom["Grant"] = "12345"
    props.custom.set("Project", "WordCraft metadata", link_target="Bookmark1")


def _seed(tmp_path: Path, cli_path: Path, name: str = "baseline.docx") -> Path:
    path = tmp_path / name
    with Client(root=tmp_path, cli=cli_path, author="Seed Author") as client:
        doc = client.new_document()
        _set_full_metadata(doc)
        doc.execute("text.insert", {"text": "Baseline body"})
        result = doc.save(name, preserve_metadata=True)
        assert result.saved is True
    assert path.is_file()
    return path


def _parts(path: Path, names: tuple[str, ...]) -> dict[str, bytes]:
    with zipfile.ZipFile(path) as package:
        return {name: package.read(name) for name in names}


def _metadata_parts(path: Path) -> dict[str, bytes]:
    return _parts(path, (CORE_PART, APP_PART, CUSTOM_PART))


def _xml_text(part: bytes, local_name: str) -> str | None:
    root = ET.fromstring(part)
    for element in root:
        if element.tag.rsplit("}", 1)[-1] == local_name:
            return element.text or ""
    return None


def test_all_editable_metadata_round_trips_through_docx(tmp_path: Path, cli_path: Path) -> None:
    path = _seed(tmp_path, cli_path)
    with Document.open(path.name, root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert props.title == "Metadata Paper Title"
        assert props.subject == "Document metadata preservation"
        assert props.author == "A. Author"
        assert props.keywords == "docx, metadata, preservation"
        assert props.comments == "Created to test metadata preservation"
        assert props.category == "Research"
        assert props.status == "Draft"
        assert props.last_modified_by == "Metadata Editor"
        assert props.revision == 17
        assert props.created == "2024-01-02T03:04:05Z"
        assert props.modified == "2024-02-03T04:05:06Z"
        assert props.last_printed == "2024-03-04"
        assert props.template == "WordCraft Normal.dotm"
        assert props.manager == "Program Manager"
        assert props.company == "Example Research Lab"
        assert props.hyperlink_base == "https://example.org/papers/"
        assert props.custom["Grant"] == "12345"
        linked = props.custom.get_property("Project")
        assert linked.value == "WordCraft metadata"
        assert linked.kind == "lpwstr"
        assert linked.link_target == "Bookmark1"
        assert "Baseline body" in doc.text()


def test_content_only_edit_preserves_every_metadata_part(tmp_path: Path, cli_path: Path) -> None:
    baseline = _seed(tmp_path, cli_path)
    before_bytes = _metadata_parts(baseline)
    with Document.open(baseline.name, root=tmp_path, cli=cli_path) as doc:
        before = doc.properties.snapshot()
        link_before = doc.properties.custom.get_property("Project").link_target
        doc.execute("text.insert", {"text": " Added text that changes the document."})
        doc.execute("text.newParagraph")
        doc.execute("text.insert", {"text": "Second paragraph."})
        saved = doc.save("content-edited.docx")
        assert saved.saved is True

    edited = tmp_path / "content-edited.docx"
    after_bytes = _metadata_parts(edited)
    assert after_bytes[CORE_PART] == before_bytes[CORE_PART]
    assert after_bytes[CUSTOM_PART] == before_bytes[CUSTOM_PART]
    before_app, after_app = before_bytes[APP_PART], after_bytes[APP_PART]
    for field in ("Template", "Manager", "Company", "HyperlinkBase"):
        assert _xml_text(after_app, field) == _xml_text(before_app, field)

    with Document.open(edited.name, root=tmp_path, cli=cli_path) as doc:
        after = doc.properties.snapshot()
        assert after == before
        assert doc.properties.custom.get_property("Project").link_target == link_before
        assert "Added text that changes the document." in doc.text()
        assert "Second paragraph." in doc.text()


def test_reading_properties_without_edits_does_not_touch_metadata(tmp_path: Path, cli_path: Path) -> None:
    baseline = _seed(tmp_path, cli_path)
    before_bytes = _metadata_parts(baseline)
    with Document.open(baseline.name, root=tmp_path, cli=cli_path) as doc:
        assert doc.properties.title == "Metadata Paper Title"
        assert doc.properties.is_dirty is False
        assert doc.properties.pending() == {}
        doc.execute("text.insert", {"text": " content only"})
        doc.save()
    after_bytes = _metadata_parts(baseline)
    assert after_bytes[CORE_PART] == before_bytes[CORE_PART]
    assert after_bytes[CUSTOM_PART] == before_bytes[CUSTOM_PART]
    for field in ("Template", "Manager", "Company", "HyperlinkBase"):
        assert _xml_text(after_bytes[APP_PART], field) == _xml_text(before_bytes[APP_PART], field)


def test_unmodelled_metadata_survives_content_save(tmp_path: Path, cli_path: Path) -> None:
    baseline = _seed(tmp_path, cli_path)
    injected = tmp_path / "injected.docx"
    with zipfile.ZipFile(baseline) as source, zipfile.ZipFile(injected, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == CORE_PART:
                text = data.decode("utf-8")
                text = text.replace(
                    "</cp:coreProperties>",
                    "<dc:language>en-GB</dc:language><cp:version>9</cp:version></cp:coreProperties>",
                )
                data = text.encode("utf-8")
            elif item.filename == APP_PART:
                text = data.decode("utf-8")
                text = text.replace(
                    "</Properties>",
                    "<ScaleCrop>true</ScaleCrop><LinksUpToDate>false</LinksUpToDate>"
                    "<SharedDoc>false</SharedDoc><HyperlinksChanged>false</HyperlinksChanged></Properties>",
                )
                data = text.encode("utf-8")
            target.writestr(item, data)

    with Document.open(injected.name, root=tmp_path, cli=cli_path) as doc:
        before = doc.properties.snapshot()
        assert before["title"] == "Metadata Paper Title"
        doc.execute("text.insert", {"text": " added"})
        saved = doc.save("injected-edited.docx")
        assert saved.saved is True

    parts = _metadata_parts(tmp_path / "injected-edited.docx")
    core = parts[CORE_PART].decode("utf-8")
    app = parts[APP_PART].decode("utf-8")
    assert "<dc:language>en-GB</dc:language>" in core
    assert "<cp:version>9</cp:version>" in core
    for field in ("ScaleCrop", "LinksUpToDate", "SharedDoc", "HyperlinksChanged"):
        assert f"<{field}>" in app
    with Document.open("injected-edited.docx", root=tmp_path, cli=cli_path) as doc:
        assert doc.properties.snapshot() == before


def test_explicit_metadata_edit_changes_only_selected_fields(tmp_path: Path, cli_path: Path) -> None:
    baseline = _seed(tmp_path, cli_path)
    with Document.open(baseline.name, root=tmp_path, cli=cli_path) as doc:
        before = doc.properties.snapshot()
        props = doc.properties
        props.title = "An Explicitly Edited Title"
        props.comments = "An explicitly edited comment"
        props.custom["Grant"] = "CONSORT-2026"
        assert props.pending() == {
            "title": "An Explicitly Edited Title",
            "comments": "An explicitly edited comment",
            "custom": {"Grant": "CONSORT-2026"},
        }
        doc.execute("text.insert", {"text": " with a content edit"})
        saved = doc.save("explicit.docx")
        assert saved.saved is True

    with Document.open("explicit.docx", root=tmp_path, cli=cli_path) as doc:
        after = doc.properties.snapshot()
        assert after["title"] == "An Explicitly Edited Title"
        assert after["comments"] == "An explicitly edited comment"
        assert after["custom"]["Grant"] == "CONSORT-2026"
        edited_keys = {"title", "comments", "custom"}
        assert {k: v for k, v in after.items() if k not in edited_keys} == {
            k: v for k, v in before.items() if k not in edited_keys
        }
        assert after["custom"]["Project"] == before["custom"]["Project"]
        assert after["revision"] == 17
        assert after["modified"] == "2024-02-03T04:05:06Z"
        assert after["last_modified_by"] == "Metadata Editor"
        assert "with a content edit" in doc.text()


def test_custom_property_links_kinds_and_removal_round_trip(tmp_path: Path, cli_path: Path) -> None:
    baseline = _seed(tmp_path, cli_path)
    with Document.open(baseline.name, root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        props.custom["grant"] = "54321"
        props.custom["Project"] = "Updated project"
        props.custom.set("Linked2", "targeted", link_target="Bookmark2")
        saved = doc.save("custom-edited.docx")
        assert saved.saved is True

    with Document.open("custom-edited.docx", root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert props.custom["GRANT"] == "54321"
        project = props.custom.get_property("Project")
        assert project.value == "Updated project"
        assert project.link_target == "Bookmark1"
        linked2 = props.custom.get_property("Linked2")
        assert linked2.value == "targeted"
        assert linked2.link_target == "Bookmark2"
        assert linked2.kind == "lpwstr"
        props.custom.set("Project", "Unlinked project", link_target=None)
        del props.custom["grant"]
        saved = doc.save("custom-removed.docx")
        assert saved.saved is True

    with Document.open("custom-removed.docx", root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert "grant" not in props.custom
        assert "Grant" not in props.custom
        project = props.custom.get_property("Project")
        assert project.value == "Unlinked project"
        assert project.link_target is None
        assert props.custom["Linked2"] == "targeted"


def test_new_document_stamps_unless_preserved_or_stamp_field_edited(tmp_path: Path, cli_path: Path) -> None:
    with Document.new(cli=cli_path, root=tmp_path, author="Stamp Author") as doc:
        doc.execute("text.insert", {"text": "Stamped body"})
        props = doc.properties
        assert props.modified == "" and props.created == "" and props.revision == 0
        saved = doc.save("stamped.docx")
        assert saved.saved is True
        stamped = doc.properties.snapshot()
    assert stamped["modified"] != ""
    assert stamped["created"] != ""
    assert stamped["revision"] >= 1
    assert stamped["last_modified_by"] == "Stamp Author"

    with Document.new(cli=cli_path, root=tmp_path, author="Preserve Author") as doc:
        doc.execute("text.insert", {"text": "Unstamped body"})
        doc.properties.title = "Preserved New Title"
        doc.save("unstamped.docx", preserve_metadata=True)
    with Document.open("unstamped.docx", root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert props.title == "Preserved New Title"
        assert props.modified == ""
        assert props.created == ""
        assert props.revision == 0
        assert props.last_modified_by == ""

    with Document.new(cli=cli_path, root=tmp_path, author="Stamp Author") as doc:
        doc.execute("text.insert", {"text": "Explicit stamp edit"})
        doc.properties.modified = "2020-01-02T03:04:05Z"
        doc.save("explicit-stamp.docx")
    with Document.open("explicit-stamp.docx", root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert props.modified == "2020-01-02T03:04:05Z"
        assert props.created == ""
        assert props.revision == 0
        assert props.last_modified_by == ""

    with Document.new(cli=cli_path, root=tmp_path, author="Stamp Author") as doc:
        doc.execute("text.insert", {"text": "Forced stamp"})
        doc.properties.title = "Kept Title"
        doc.save("forced-stamp.docx", preserve_metadata=False)
    with Document.open("forced-stamp.docx", root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert props.title == "Kept Title"
        assert props.modified != ""
        assert props.revision >= 1
        assert props.last_modified_by == "Stamp Author"


def test_failed_metadata_apply_leaves_document_metadata_unchanged(tmp_path: Path, cli_path: Path) -> None:
    baseline = _seed(tmp_path, cli_path)
    with Client(root=tmp_path, cli=cli_path, author="Retry Author") as client:
        doc = client.open_document(baseline.name)
        props = doc.properties
        props.title = "Attempted Title"
        props.created = "not-an-iso-date"
        with pytest.raises(InvalidParamsError, match="created"):
            props.apply()
        assert props.pending() == {"title": "Attempted Title", "created": "not-an-iso-date"}
        raw = doc.execute("file.properties", {})
        assert raw["title"] == "Metadata Paper Title"
        assert raw["created"] == "2024-01-02T03:04:05Z"
        props.created = "2024-01-02T03:04:05Z"
        doc.execute("text.insert", {"text": " after fixing the date"})
        saved = doc.save("fixed.docx")
        assert saved.saved is True

    with Document.open("fixed.docx", root=tmp_path, cli=cli_path) as doc:
        props = doc.properties
        assert props.title == "Attempted Title"
        assert props.created == "2024-01-02T03:04:05Z"
        assert props.modified == "2024-02-03T04:05:06Z"
        assert props.revision == 17
        assert props.custom["Grant"] == "12345"
        assert "after fixing the date" in doc.text()
