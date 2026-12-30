"""Document properties (metadata) with explicit-edit semantics.

``Document.properties`` is a snapshot of the editable core, extended
(``docProps/app.xml``) and custom properties. Reading it sends no changes. A
setter records an explicit edit locally; :meth:`Properties.apply` (called
automatically by :meth:`~wordcraft.Document.save`) sends *only* the fields that
were actually changed. This is what lets a caller edit an existing document
without touching any metadata it never asked to change.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, MutableMapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Protocol

__all__ = ["CustomProperties", "CustomProperty", "Properties"]

_UNSET: Any = object()

# Python attribute -> (bridge parameter name, file.properties response key)
_CORE_FIELDS: dict[str, tuple[str, str]] = {
    "title": ("title", "title"),
    "subject": ("subject", "subject"),
    "author": ("author", "creator"),
    "keywords": ("keywords", "keywords"),
    "comments": ("comments", "description"),
    "category": ("category", "category"),
    "status": ("status", "contentStatus"),
    "last_modified_by": ("lastModifiedBy", "lastModifiedBy"),
    "created": ("created", "created"),
    "modified": ("modified", "modified"),
    "last_printed": ("lastPrinted", "lastPrinted"),
}
_APP_FIELDS: dict[str, tuple[str, str]] = {
    "template": ("template", "template"),
    "manager": ("manager", "manager"),
    "company": ("company", "company"),
    "hyperlink_base": ("hyperlinkBase", "hyperlinkBase"),
}
_FIELD_PARAMS: dict[str, str] = {
    **{attr: param for attr, (param, _key) in _CORE_FIELDS.items()},
    "revision": "revision",
    **{attr: param for attr, (param, _key) in _APP_FIELDS.items()},
}
_STAMP_PARAMS = frozenset({"created", "modified", "lastModifiedBy", "revision"})


class _PropertiesOwner(Protocol):
    def _properties_read(self) -> Mapping[str, Any]: ...

    def _properties_write(self, changes: Mapping[str, Any]) -> Mapping[str, Any]: ...


def _fold(name: str) -> str:
    """ASCII-only case folding, matching the engine's ``eq_ignore_ascii_case``."""
    return "".join(chr(ord(ch) + 32) if "A" <= ch <= "Z" else ch for ch in name)


def _format_datetime(value: datetime) -> str:
    if value.tzinfo is not None:
        value = value.astimezone(timezone.utc)
    text = value.strftime("%Y-%m-%dT%H:%M:%S")
    if value.microsecond:
        text += f".{value.microsecond:06d}".rstrip("0")
    if value.tzinfo is not None:
        text += "Z"
    return text


@dataclass(frozen=True, slots=True)
class CustomProperty:
    """One custom document property with its stored variant type and bookmark link."""

    name: str
    value: str
    kind: str = "lpwstr"
    link_target: str | None = None


class CustomProperties(MutableMapping[str, str]):
    """Case-insensitive mapping of custom property names to string values.

    Values are strings. Assigning ``None`` removes the property. Use
    :meth:`set` to control a property's bookmark link target: by default a
    plain assignment keeps an existing link (as Word's dialog does), while
    ``link_target=None`` removes the link and a string sets it.
    """

    def __init__(self) -> None:
        self._current: dict[str, CustomProperty] = {}
        self._original: dict[str, CustomProperty] = {}

    @staticmethod
    def _check_name(name: Any) -> str:
        if not isinstance(name, str):
            raise TypeError(f"custom property name must be a string, not {type(name).__name__}")
        if not name.strip():
            raise ValueError("custom property name must not be empty")
        if len(name) > 255:
            raise ValueError("custom property name must be at most 255 characters")
        return name

    def __getitem__(self, name: str) -> str:
        key = _fold(self._check_name(name))
        prop = self._current.get(key)
        if prop is None:
            raise KeyError(name)
        return prop.value

    def __setitem__(self, name: str, value: str | None) -> None:
        if value is None:
            key = _fold(self._check_name(name))
            self._current.pop(key, None)
            return
        self.set(name, value)

    def __delitem__(self, name: str) -> None:
        key = _fold(self._check_name(name))
        if key not in self._current:
            raise KeyError(name)
        del self._current[key]

    def __iter__(self) -> Iterator[str]:
        return iter([prop.name for prop in self._current.values()])

    def __len__(self) -> int:
        return len(self._current)

    def __contains__(self, name: object) -> bool:
        if not isinstance(name, str):
            return False
        return _fold(name) in self._current

    def __repr__(self) -> str:
        return repr({prop.name: prop.value for prop in self._current.values()})

    def set(self, name: str, value: str, *, link_target: str | None = _UNSET) -> None:
        """Set *value* for *name*.

        When *link_target* is omitted an existing bookmark link is kept; pass
        a string to point the property at that bookmark, or ``None`` to unlink
        it.
        """
        name = self._check_name(name)
        if not isinstance(value, str):
            raise TypeError(f"custom property value must be a string, not {type(value).__name__}")
        if link_target is not _UNSET and link_target is not None and not isinstance(link_target, str):
            raise TypeError(f"link_target must be a string or None, not {type(link_target).__name__}")
        key = _fold(name)
        existing = self._current.get(key)
        if existing is None:
            display_name = name
            kind = "lpwstr"
            target: str | None = None
        else:
            display_name = existing.name
            kind = existing.kind
            target = existing.link_target
        if link_target is not _UNSET:
            target = link_target
        self._current[key] = CustomProperty(name=display_name, value=value, kind=kind, link_target=target)

    def get_property(self, name: str) -> CustomProperty:
        """Return the full record (kind and link target) for *name*."""
        key = _fold(self._check_name(name))
        prop = self._current.get(key)
        if prop is None:
            raise KeyError(name)
        return prop

    def properties(self) -> list[CustomProperty]:
        """Every custom property in document order."""
        return list(self._current.values())

    def _load(self, payload: Sequence[Mapping[str, Any]]) -> None:
        current: dict[str, CustomProperty] = {}
        for item in payload:
            raw_name = item.get("name")
            if not isinstance(raw_name, str):
                continue
            raw_target = item.get("linkTarget")
            prop = CustomProperty(
                name=raw_name,
                value=str(item.get("value", "")),
                kind=str(item.get("kind", "lpwstr")),
                link_target=raw_target if isinstance(raw_target, str) else None,
            )
            current[_fold(prop.name)] = prop
        self._current = current
        self._original = dict(current)

    def _pending_changes(self) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        for key, original in self._original.items():
            if key not in self._current:
                changes[original.name] = None
        for key, prop in self._current.items():
            original_prop = self._original.get(key)
            if original_prop is None:
                if prop.link_target is None:
                    changes[prop.name] = prop.value
                else:
                    changes[prop.name] = {"value": prop.value, "linkTarget": prop.link_target}
            elif prop.value != original_prop.value or prop.link_target != original_prop.link_target:
                if prop.link_target != original_prop.link_target:
                    changes[prop.name] = {"value": prop.value, "linkTarget": prop.link_target}
                else:
                    changes[prop.name] = prop.value
        return changes

    def _is_dirty(self) -> bool:
        return bool(self._pending_changes())


class _AppView:
    """Attribute view of the four editable extended properties (``props.app``)."""

    __slots__ = ("_properties",)

    def __init__(self, properties: Properties) -> None:
        self._properties = properties

    @property
    def template(self) -> str:
        return str(self._properties._fields["template"])

    @template.setter
    def template(self, value: str | None) -> None:
        self._properties._set_text("template", value)

    @property
    def manager(self) -> str:
        return str(self._properties._fields["manager"])

    @manager.setter
    def manager(self, value: str | None) -> None:
        self._properties._set_text("manager", value)

    @property
    def company(self) -> str:
        return str(self._properties._fields["company"])

    @company.setter
    def company(self, value: str | None) -> None:
        self._properties._set_text("company", value)

    @property
    def hyperlink_base(self) -> str:
        return str(self._properties._fields["hyperlink_base"])

    @hyperlink_base.setter
    def hyperlink_base(self, value: str | None) -> None:
        self._properties._set_text("hyperlink_base", value)


class Properties:
    """Editable metadata of one document, loaded from the engine on creation.

    Attributes are read from the last snapshot plus any edits made on this
    object. Assigning an attribute records an explicit pending edit; nothing
    is sent to the engine until :meth:`apply` or a save. Assigning the same
    value the document already has leaves no pending edit.
    """

    __slots__ = ("_fields", "_original_fields", "_owner", "_touched", "custom")

    def __init__(self, owner: _PropertiesOwner) -> None:
        self._owner = owner
        self._fields: dict[str, Any] = {}
        self._original_fields: dict[str, Any] = {}
        self._touched: set[str] = set()
        self.custom = CustomProperties()
        self._load(owner._properties_read())

    # ---- loading and transmitting -------------------------------------------------

    def _load(self, payload: Mapping[str, Any]) -> None:
        app = payload.get("app")
        app_map: Mapping[str, Any] = app if isinstance(app, Mapping) else {}

        def text(source: Mapping[str, Any], key: str) -> str:
            value = source.get(key, "")
            return value if isinstance(value, str) else ""

        raw_revision = payload.get("revision", 0)
        revision = raw_revision if isinstance(raw_revision, int) and not isinstance(raw_revision, bool) else 0
        fields: dict[str, Any] = {}
        for attr, (_param, response_key) in _CORE_FIELDS.items():
            fields[attr] = text(payload, response_key)
        fields["revision"] = revision
        for attr, (_param, response_key) in _APP_FIELDS.items():
            fields[attr] = text(app_map, response_key)
        self._fields = fields
        self._original_fields = dict(fields)
        self._touched.clear()
        custom_payload = payload.get("custom")
        custom_items = custom_payload if isinstance(custom_payload, list) else []
        self.custom._load(custom_items)

    def pending(self) -> dict[str, Any]:
        """The exact ``file.properties`` parameters the next apply would send."""
        changes: dict[str, Any] = {}
        for attr, param in _FIELD_PARAMS.items():
            if attr in self._touched and self._fields[attr] != self._original_fields[attr]:
                changes[param] = self._fields[attr]
        custom_changes = self.custom._pending_changes()
        if custom_changes:
            changes["custom"] = custom_changes
        return changes

    @property
    def is_dirty(self) -> bool:
        """Whether this object holds edits not yet sent to the engine."""
        return bool(self.pending())

    def _touches_stamp_fields(self) -> bool:
        pending = self.pending()
        return any(param in pending for param in _STAMP_PARAMS)

    def apply(self) -> None:
        """Send pending edits to the engine and take its resulting snapshot.

        Does nothing (and sends no request) when there are no edits. On failure
        the edits stay pending so they can be corrected and retried.
        """
        changes = self.pending()
        if not changes:
            return
        response = self._owner._properties_write(changes)
        self._load(response)

    def reload(self) -> None:
        """Re-read all properties from the engine, discarding pending edits."""
        self._load(self._owner._properties_read())

    def snapshot(self) -> dict[str, Any]:
        """All current property values as a plain Python dictionary."""
        data = dict(self._fields)
        data["custom"] = {prop.name: prop.value for prop in self.custom.properties()}
        return data

    def __repr__(self) -> str:
        return f"Properties(title={self._fields.get('title', '')!r}, author={self._fields.get('author', '')!r})"

    # ---- setting helpers ------------------------------------------------------------

    def _mark(self, attr: str, value: Any) -> None:
        self._fields[attr] = value
        if value == self._original_fields[attr]:
            self._touched.discard(attr)
        else:
            self._touched.add(attr)

    def _set_text(self, attr: str, value: str | None) -> None:
        if value is None:
            text = ""
        elif isinstance(value, str):
            text = value
        else:
            raise TypeError(f"{attr} must be a string or None, not {type(value).__name__}")
        self._mark(attr, text)

    def _set_date(self, attr: str, value: date | datetime | str | None) -> None:
        if value is None:
            text = ""
        elif isinstance(value, datetime):
            text = _format_datetime(value)
        elif isinstance(value, date):
            text = value.isoformat()
        elif isinstance(value, str):
            text = value
        else:
            raise TypeError(f"{attr} must be a date, datetime, string or None, not {type(value).__name__}")
        self._mark(attr, text)

    def _set_revision(self, value: int) -> None:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"revision must be an int, not {type(value).__name__}")
        if not 0 <= value <= 0xFFFFFFFF:
            raise ValueError("revision must be from 0 to 4294967295")
        self._mark("revision", value)

    # ---- core properties -----------------------------------------------------------

    @property
    def title(self) -> str:
        return str(self._fields["title"])

    @title.setter
    def title(self, value: str | None) -> None:
        self._set_text("title", value)

    @property
    def subject(self) -> str:
        return str(self._fields["subject"])

    @subject.setter
    def subject(self, value: str | None) -> None:
        self._set_text("subject", value)

    @property
    def author(self) -> str:
        return str(self._fields["author"])

    @author.setter
    def author(self, value: str | None) -> None:
        self._set_text("author", value)

    @property
    def keywords(self) -> str:
        return str(self._fields["keywords"])

    @keywords.setter
    def keywords(self, value: str | None) -> None:
        self._set_text("keywords", value)

    @property
    def comments(self) -> str:
        return str(self._fields["comments"])

    @comments.setter
    def comments(self, value: str | None) -> None:
        self._set_text("comments", value)

    @property
    def category(self) -> str:
        return str(self._fields["category"])

    @category.setter
    def category(self, value: str | None) -> None:
        self._set_text("category", value)

    @property
    def status(self) -> str:
        return str(self._fields["status"])

    @status.setter
    def status(self, value: str | None) -> None:
        self._set_text("status", value)

    @property
    def last_modified_by(self) -> str:
        return str(self._fields["last_modified_by"])

    @last_modified_by.setter
    def last_modified_by(self, value: str | None) -> None:
        self._set_text("last_modified_by", value)

    @property
    def revision(self) -> int:
        return int(self._fields["revision"])

    @revision.setter
    def revision(self, value: int) -> None:
        self._set_revision(value)

    @property
    def created(self) -> str:
        return str(self._fields["created"])

    @created.setter
    def created(self, value: date | datetime | str | None) -> None:
        self._set_date("created", value)

    @property
    def modified(self) -> str:
        return str(self._fields["modified"])

    @modified.setter
    def modified(self, value: date | datetime | str | None) -> None:
        self._set_date("modified", value)

    @property
    def last_printed(self) -> str:
        return str(self._fields["last_printed"])

    @last_printed.setter
    def last_printed(self, value: date | datetime | str | None) -> None:
        self._set_date("last_printed", value)

    # ---- extended (app.xml) properties ---------------------------------------------

    @property
    def app(self) -> _AppView:
        """Attribute view of the extended properties (template, manager, company, hyperlink_base)."""
        return _AppView(self)

    @property
    def template(self) -> str:
        return str(self._fields["template"])

    @template.setter
    def template(self, value: str | None) -> None:
        self._set_text("template", value)

    @property
    def manager(self) -> str:
        return str(self._fields["manager"])

    @manager.setter
    def manager(self, value: str | None) -> None:
        self._set_text("manager", value)

    @property
    def company(self) -> str:
        return str(self._fields["company"])

    @company.setter
    def company(self, value: str | None) -> None:
        self._set_text("company", value)

    @property
    def hyperlink_base(self) -> str:
        return str(self._fields["hyperlink_base"])

    @hyperlink_base.setter
    def hyperlink_base(self, value: str | None) -> None:
        self._set_text("hyperlink_base", value)
