from __future__ import annotations

import copy
from collections.abc import Mapping
from datetime import date, datetime, timezone
from typing import Any

import pytest

from wordcraft import CommandFailedError, CustomProperty, InvalidParamsError, Properties

BASELINE: dict[str, Any] = {
    "title": "Base Title",
    "subject": "Base Subject",
    "creator": "Base Author",
    "keywords": "base, keywords",
    "description": "Base Comments",
    "category": "Base Category",
    "contentStatus": "Draft",
    "lastModifiedBy": "Base Editor",
    "revision": 4,
    "created": "2020-01-01T00:00:00Z",
    "modified": "2020-01-02T00:00:00Z",
    "lastPrinted": "2020-01-03",
    "app": {
        "template": "Base.dotm",
        "manager": "Base Manager",
        "company": "Base Company",
        "hyperlinkBase": "https://base.example/",
    },
    "custom": [
        {"name": "Grant", "kind": "lpwstr", "value": "1"},
        {"name": "Num", "kind": "i4", "value": "42"},
        {"name": "Linked", "kind": "lpwstr", "value": "v", "linkTarget": "Bm"},
    ],
}

_RESPONSE_KEY = {
    "author": "creator",
    "comments": "description",
    "status": "contentStatus",
    "lastModifiedBy": "lastModifiedBy",
    "lastPrinted": "lastPrinted",
}
_APP_KEYS = {"template": "template", "manager": "manager", "company": "company", "hyperlinkBase": "hyperlinkBase"}


def _fold(name: str) -> str:
    return name.lower()


class FakeOwner:
    def __init__(self, payload: Mapping[str, Any] | None = None) -> None:
        self.payload: dict[str, Any] = copy.deepcopy(dict(payload or BASELINE))
        self.writes: list[dict[str, Any]] = []
        self.fail: Exception | None = None

    def _properties_read(self) -> Mapping[str, Any]:
        return copy.deepcopy(self.payload)

    def _properties_write(self, changes: Mapping[str, Any]) -> Mapping[str, Any]:
        if self.fail is not None:
            raise self.fail
        changes = copy.deepcopy(dict(changes))
        self.writes.append(changes)
        for key, value in changes.items():
            if key == "custom":
                self._apply_custom(value)
            elif key in _APP_KEYS:
                self.payload["app"][key] = value
            else:
                self.payload[_RESPONSE_KEY.get(key, key)] = value
        return copy.deepcopy(self.payload)

    def _apply_custom(self, changes: Mapping[str, Any]) -> None:
        items: list[dict[str, Any]] = self.payload["custom"]
        for name, change in changes.items():
            if change is None:
                self.payload["custom"] = [p for p in items if _fold(p["name"]) != _fold(name)]
                items = self.payload["custom"]
                continue
            existing = next((p for p in items if _fold(p["name"]) == _fold(name)), None)
            if isinstance(change, str):
                value, target = change, None
            else:
                value, target = change["value"], change.get("linkTarget")
            if existing is None:
                entry: dict[str, Any] = {"name": name, "kind": "lpwstr", "value": value}
                if target is not None:
                    entry["linkTarget"] = target
                items.append(entry)
            else:
                existing["value"] = value
                if isinstance(change, dict):
                    if target is None:
                        existing.pop("linkTarget", None)
                    else:
                        existing["linkTarget"] = target


def _properties(owner: FakeOwner | None = None) -> tuple[Properties, FakeOwner]:
    owner = owner or FakeOwner()
    return Properties(owner), owner


def test_snapshot_maps_every_engine_response_field() -> None:
    props, owner = _properties()
    assert props.title == "Base Title"
    assert props.subject == "Base Subject"
    assert props.author == "Base Author"
    assert props.keywords == "base, keywords"
    assert props.comments == "Base Comments"
    assert props.category == "Base Category"
    assert props.status == "Draft"
    assert props.last_modified_by == "Base Editor"
    assert props.revision == 4
    assert props.created == "2020-01-01T00:00:00Z"
    assert props.modified == "2020-01-02T00:00:00Z"
    assert props.last_printed == "2020-01-03"
    assert props.template == "Base.dotm"
    assert props.manager == "Base Manager"
    assert props.company == "Base Company"
    assert props.hyperlink_base == "https://base.example/"
    assert props.app.template == props.template
    assert props.app.manager == props.manager
    assert props.app.company == props.company
    assert props.app.hyperlink_base == props.hyperlink_base
    snapshot = props.snapshot()
    assert snapshot["author"] == "Base Author"
    assert snapshot["custom"] == {"Grant": "1", "Num": "42", "Linked": "v"}
    assert props.is_dirty is False
    assert props.pending() == {}
    assert owner.writes == []
    assert "Base Title" in repr(props)


def test_pending_maps_attribute_names_to_engine_parameters() -> None:
    props, owner = _properties()
    props.title = "New Title"
    props.author = "New Author"
    props.comments = "New Comments"
    props.status = "Final"
    props.last_printed = date(2025, 1, 2)
    props.revision = 9
    props.hyperlink_base = "https://new.example/"
    props.custom["Grant"] = "2"

    assert props.pending() == {
        "title": "New Title",
        "author": "New Author",
        "comments": "New Comments",
        "status": "Final",
        "lastPrinted": "2025-01-02",
        "revision": 9,
        "hyperlinkBase": "https://new.example/",
        "custom": {"Grant": "2"},
    }
    assert owner.writes == []
    assert props.is_dirty is True
    props.apply()
    assert len(owner.writes) == 1
    assert props.is_dirty is False
    assert props.pending() == {}
    assert props.author == "New Author"
    assert owner.payload["creator"] == "New Author"
    assert owner.payload["description"] == "New Comments"
    assert owner.payload["contentStatus"] == "Final"
    assert owner.payload["revision"] == 9
    assert owner.payload["app"]["hyperlinkBase"] == "https://new.example/"


def test_setting_unchanged_or_reverted_values_leaves_no_pending_edit() -> None:
    props, owner = _properties()
    props.title = "Base Title"
    assert props.is_dirty is False
    props.title = "Changed"
    assert props.pending() == {"title": "Changed"}
    props.title = "Base Title"
    assert props.is_dirty is False
    props.title = None
    assert props.pending() == {"title": ""}
    props.title = "Base Title"
    props.apply()
    assert owner.writes == []


def test_date_and_datetime_formatting() -> None:
    props, owner = _properties()
    props.created = datetime(2024, 5, 6, 7, 8, 9, tzinfo=timezone.utc)
    props.modified = datetime(2024, 5, 6, 9, 8, 7, 120_000)
    props.last_printed = date(2024, 6, 7)
    assert props.pending() == {
        "created": "2024-05-06T07:08:09Z",
        "modified": "2024-05-06T09:08:07.12",
        "lastPrinted": "2024-06-07",
    }
    props.created = None
    props.modified = datetime(2024, 5, 6, 9, 0, 0, tzinfo=timezone.utc)
    assert props.pending()["created"] == ""
    assert props.pending()["modified"] == "2024-05-06T09:00:00Z"
    props.apply()
    assert owner.payload["modified"] == "2024-05-06T09:00:00Z"


def test_app_view_reads_and_edits_extended_properties() -> None:
    props, owner = _properties()
    assert props.app.manager == "Base Manager"
    props.app.manager = "New Manager"
    props.app.template = "New.dotx"
    props.app.company = None
    props.app.hyperlink_base = "https://other.example/"
    assert props.pending() == {
        "template": "New.dotx",
        "manager": "New Manager",
        "company": "",
        "hyperlinkBase": "https://other.example/",
    }
    props.apply()
    assert owner.payload["app"] == {
        "template": "New.dotx",
        "manager": "New Manager",
        "company": "",
        "hyperlinkBase": "https://other.example/",
    }


def test_invalid_values_raise_before_recording_edits() -> None:
    props, owner = _properties()
    with pytest.raises(TypeError):
        props.title = 12  # type: ignore[assignment]
    with pytest.raises(TypeError):
        props.created = 12  # type: ignore[assignment]
    with pytest.raises(TypeError):
        props.revision = True
    with pytest.raises(TypeError):
        props.revision = "5"  # type: ignore[assignment]
    with pytest.raises(ValueError):
        props.revision = -1
    with pytest.raises(ValueError):
        props.revision = 0x1_0000_0000
    with pytest.raises(TypeError):
        props.custom["X"] = 5  # type: ignore[assignment]
    with pytest.raises(TypeError):
        props.custom.set(5, "v")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        props.custom["   "] = "v"
    with pytest.raises(ValueError):
        props.custom["x" * 256] = "v"
    with pytest.raises(TypeError):
        props.custom.set("X", "v", link_target=5)  # type: ignore[arg-type]
    assert props.is_dirty is False
    assert owner.writes == []


def test_failed_apply_keeps_pending_edits_for_retry() -> None:
    props, owner = _properties()
    props.title = "Attempted"
    props.created = "not-a-date"
    owner.fail = InvalidParamsError("bad date")
    with pytest.raises(InvalidParamsError):
        props.apply()
    assert props.is_dirty is True
    assert props.pending() == {"title": "Attempted", "created": "not-a-date"}
    assert owner.payload["title"] == "Base Title"
    assert owner.payload["created"] == "2020-01-01T00:00:00Z"

    props.created = "2020-01-01T00:00:00Z"
    owner.fail = CommandFailedError("disk full")
    with pytest.raises(CommandFailedError):
        props.apply()
    assert props.pending() == {"title": "Attempted"}
    owner.fail = None
    props.apply()
    assert not props.is_dirty
    assert owner.payload["title"] == "Attempted"
    assert owner.payload["created"] == "2020-01-01T00:00:00Z"


def test_reload_discards_pending_edits() -> None:
    props, owner = _properties()
    props.title = "Unsaved"
    assert props.is_dirty
    props.reload()
    assert props.title == "Base Title"
    assert props.is_dirty is False
    assert owner.writes == []


def test_custom_properties_are_case_insensitive_and_keep_kind() -> None:
    props, owner = _properties()
    custom = props.custom
    assert custom["grant"] == "1"
    assert "GRANT" in custom
    assert 5 not in custom  # type: ignore[operator]
    assert custom.get_property("num").kind == "i4"
    assert custom.get_property("LINKED").link_target == "Bm"
    assert [p.name for p in custom.properties()] == ["Grant", "Num", "Linked"]
    assert isinstance(custom.properties()[1], CustomProperty)
    with pytest.raises(KeyError):
        custom["Missing"]
    with pytest.raises(KeyError):
        del custom["Missing"]
    with pytest.raises(KeyError):
        custom.get_property("Missing")

    custom["NUM"] = "43"
    assert props.pending() == {"custom": {"Num": "43"}}
    props.apply()
    assert owner.payload["custom"][1] == {"name": "Num", "kind": "i4", "value": "43"}
    assert custom.get_property("Num").kind == "i4"
    assert repr(custom) == "{'Grant': '1', 'Num': '43', 'Linked': 'v'}"


def test_custom_property_links_and_removal() -> None:
    props, owner = _properties()
    custom = props.custom
    custom["Linked"] = "v2"
    assert props.pending() == {"custom": {"Linked": "v2"}}
    props.apply()
    linked = next(p for p in owner.payload["custom"] if p["name"] == "Linked")
    assert linked == {"name": "Linked", "kind": "lpwstr", "value": "v2", "linkTarget": "Bm"}
    assert custom.get_property("Linked").link_target == "Bm"

    custom.set("Linked", "v3", link_target=None)
    assert props.pending() == {"custom": {"Linked": {"value": "v3", "linkTarget": None}}}
    props.apply()
    linked = next(p for p in owner.payload["custom"] if p["name"] == "Linked")
    assert linked == {"name": "Linked", "kind": "lpwstr", "value": "v3"}
    assert custom.get_property("Linked").link_target is None

    custom.set("Fresh", "new value", link_target="Bm2")
    assert props.pending() == {"custom": {"Fresh": {"value": "new value", "linkTarget": "Bm2"}}}
    props.apply()
    fresh = next(p for p in owner.payload["custom"] if p["name"] == "Fresh")
    assert fresh == {"name": "Fresh", "kind": "lpwstr", "value": "new value", "linkTarget": "Bm2"}

    del custom["grant"]
    assert props.pending() == {"custom": {"Grant": None}}
    props.apply()
    assert all(p["name"] != "Grant" for p in owner.payload["custom"])
    assert "grant" not in custom

    custom["Temporary"] = "temp"
    del custom["temporary"]
    assert props.is_dirty is False
    props.custom["ToClear"] = "x"
    props.custom["ToClear"] = None
    assert props.is_dirty is False


def test_touches_stamp_fields_only_for_stamped_properties() -> None:
    props, _owner = _properties()
    props.title = "A Title"
    props.author = "An Author"
    props.custom["Grant"] = "5"
    assert props._touches_stamp_fields() is False
    for attribute, value in (
        ("created", "2024-01-01"),
        ("modified", "2024-01-02"),
        ("last_modified_by", "Editor"),
        ("revision", 10),
    ):
        props, _owner = _properties()
        setattr(props, attribute, value)
        assert props._touches_stamp_fields() is True
    props, _owner = _properties()
    props.last_printed = date(2024, 1, 1)
    assert props._touches_stamp_fields() is False
