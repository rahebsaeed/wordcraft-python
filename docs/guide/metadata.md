# Metadata

WordCraft exposes editable core, extended (`docProps/app.xml`) and custom document
properties through `doc.properties`. The API is built around **explicit edits**: a
read never writes, a content edit never writes metadata, and a save sends only the
properties you actually changed.

## The explicit-edit model

```python
from wordcraft import Document

with Document.open("existing.docx") as doc:
    props = doc.properties          # reads a snapshot; sends no change
    print(props.title)              # no write

    props.title = "A New Title"     # recorded locally as a pending edit
    print(props.pending())          # {"title": "A New Title"}
    print(props.is_dirty)           # True

    props.apply()                   # sends only the title edit
    # props now holds the engine's resulting snapshot; pending() is {}
```

- **Reading** attributes reads the last snapshot plus pending local edits.
- **Assigning** records a pending edit. Assigning the value the document already has
  removes the pending edit.
- **`apply()`** sends all pending edits in one `file.properties` command, then reloads
  the snapshot from the result. With no edits it sends nothing.
- **`reload()`** re-reads every property from the engine and discards pending edits.
- **`save()`** applies pending edits before saving, so a normal save writes what you
  edited.
- **`snapshot()`** returns all current fields and custom properties as a plain dict.

If `apply()` (or an implicit save-time apply) fails validation, the engine leaves the
document unchanged and the pending edits stay on `Properties` so you can correct them
and retry:

```python
from wordcraft import Document, InvalidParamsError

with Document.open("existing.docx") as doc:
    props = doc.properties
    props.title = "Attempted Title"
    props.created = "not-a-date"
    try:
        props.apply()
    except InvalidParamsError as exc:
        print(exc)                  # explains the invalid created value
    assert props.pending() == {"created": "not-a-date", "title": "Attempted Title"}
    props.created = "2026-01-31"
    props.apply()
```

## Core properties

| Python attribute | Engine parameter | XML element | Notes |
| --- | --- | --- | --- |
| `title` | `title` | `dc:title` | string; `None` or `""` clears |
| `subject` | `subject` | `dc:subject` | string |
| `author` | `author` | `dc:creator` | string; Word's Author field |
| `keywords` | `keywords` | `cp:keywords` | string |
| `comments` | `comments` | `dc:description` | string; Word's Comments/Description field |
| `category` | `category` | `cp:category` | string |
| `status` | `status` | `cp:contentStatus` | string; Word's Content Status field |
| `last_modified_by` | `lastModifiedBy` | `cp:lastModifiedBy` | string |
| `revision` | `revision` | `cp:revision` | integer from `0` to `4294967295` |
| `created` | `created` | `dcterms:created` | date, datetime or W3CDTF string |
| `modified` | `modified` | `dcterms:modified` | date, datetime or W3CDTF string |
| `last_printed` | `lastPrinted` | `cp:lastPrinted` | date, datetime or W3CDTF string |

The engine response calls some fields by their XML names (`creator`, `description`,
`contentStatus`); the Python attributes use Word's dialog names (`author`,
`comments`, `status`) consistently for reading and writing.

### Values and dates

Text properties accept a `str` or `None`; `None` clears the field.

`created`, `modified` and `last_printed` accept:

- `datetime.date` — stored as `YYYY-MM-DD`;
- `datetime.datetime` — stored in W3CDTF form; a timezone-aware datetime is converted
  to UTC and ends in `Z`, and fractional seconds are written when non-zero;
- a `str` in ISO 8601 / W3CDTF date or date-time form;
- `None` — clears the value.

The engine accepts date-only or date-time values, such as `"2026-01-31"` or
`"2026-01-31T09:30:00Z"`. Invalid values are rejected by the engine (`InvalidParamsError`)
when applied, not when recorded.

```python
from datetime import datetime, timezone

with Document.open("existing.docx") as doc:
    doc.properties.created = datetime(2026, 1, 31, 9, 30, tzinfo=timezone.utc)
    doc.properties.last_printed = "2026-02-01"
    doc.save()
```

## Extended (`app.xml`) properties

Four editable extended properties in `docProps/app.xml` are available both as direct
attributes and through `props.app`:

| Attribute | Engine parameter | XML element |
| --- | --- | --- |
| `template` | `template` | `Template` |
| `manager` | `manager` | `Manager` |
| `company` | `company` | `Company` |
| `hyperlink_base` | `hyperlinkBase` | `HyperlinkBase` |

```python
with Document.open("existing.docx") as doc:
    doc.properties.company = "Example Research Lab"
    doc.properties.app.manager = "Program Manager"
    doc.properties.hyperlink_base = "https://example.org/papers/"
    doc.save()
```

Each extended value is limited by the engine to 2048 bytes and cannot contain tabs or
line breaks; the value must be valid XML 1.0 text. Set `None` or `""` to clear one.

`docProps/app.xml` also holds Word-maintained data. WordCraft manages the application
name/version and regenerates the document statistics (pages, words, paragraphs and so
on) on save, just as the WordCraft application does. Other app fields the library does
not model — such as `ScaleCrop`, `LinksUpToDate`, `SharedDoc` and
`HyperlinksChanged` — are carried through saves unchanged.

## Custom properties

`props.custom` is a case-insensitive mapping of custom property names to string values
(`docProps/custom.xml`):

```python
with Document.open("existing.docx") as doc:
    props = doc.properties

    props.custom["Grant"] = "CONSORT-2026"        # add, or update preserving kind
    print(props.custom["grant"])                  # case-insensitive lookup

    props.custom.set("Project", "WordCraft metadata", link_target="Bookmark1")
    record = props.custom.get_property("project")
    print(record.kind, record.value, record.link_target)

    props.custom.set("Project", "Still linked", link_target=None)  # remove bookmark link
    props.custom["Grant"] = None                  # remove
    del props.custom["Project"]                   # also removes

    doc.save()
```

Rules:

- **Name matching** is ASCII case-insensitive, matching Word and the engine. Updating
  an existing property preserves its stored spelling and variant kind. New properties
  are stored as text (`lpwstr`).
- **Updating with plain assignment** (`props.custom["Project"] = "New value"`) preserves
  any existing bookmark link target on that property. Use `props.custom.set(name,
  value, link_target=...)`: a string sets/replaces the bookmark link, `None` removes it;
  omitting `link_target` keeps the existing link.
- **Removal** with assignment of `None`, `del props.custom[name]`, or `pop` sends a
  removal; all case-insensitive matches are removed. Names must be non-empty and at
  most 255 characters in Python. The engine additionally limits text values and bookmark
  targets to 1 MiB.
- **Records** returned by `get_property()` / `properties()` are `CustomProperty` values
  with `name`, `value`, `kind` and `link_target`.
- Unchanged custom properties are never rewritten.

Custom properties may also be sent explicitly through the raw command if needed:

```python
doc.execute("file.properties", {"custom": {"Reviewer": "Ada", "Obsolete": None}})
```

## Saving and preservation rules

`Document.save(preserve_metadata=None)` chooses how the engine handles save metadata:

1. Pending property edits are applied first.
2. If `preserve_metadata` is `True`, the engine writes metadata as it stands. It adds
   no save stamp.
3. If `preserve_metadata` is `False`, the engine stamps the save like Word's normal
   save: `modified`, `lastModifiedBy`, `revision`, an empty `created`, and view zoom
   are updated; existing other metadata stays as it is.
4. If `preserve_metadata` is `None` (the default):
   - an opened document, or one already saved to a file, **preserves** metadata;
   - a brand-new document **stamps** the save, unless an explicit pending edit touched
     one of the stamped fields (`created`, `modified`, `last_modified_by`,
     `revision`), in which case metadata is preserved so your explicit edit is not
     overwritten.

`Client.save()` is the lower-level API and defaults `preserve_metadata=True` (pass
`False` to stamp).

```python
from wordcraft import Document

# Content-only edit of an existing file: all metadata preserved.
with Document.open("paper.docx") as doc:
    doc.execute("text.insert", {"text": "New sentence."})
    doc.save()

# Force a Word-style stamp even on an existing file:
with Document.open("paper.docx") as doc:
    doc.execute("text.insert", {"text": "New sentence."})
    doc.save(preserve_metadata=False)

# New document: normal Word-style stamping.
with Document.new() as doc:
    doc.execute("text.insert", {"text": "Created today."})
    doc.save("fresh.docx")

# New document with no stamp applied:
with Document.new() as doc:
    doc.execute("text.insert", {"text": "No stamp."})
    doc.properties.title = "Explicit metadata only"
    doc.save("unstamped.docx", preserve_metadata=True)

# Edit a stamped field on a new document; the default preserves it:
with Document.new() as doc:
    doc.execute("text.insert", {"text": "Fixed date."})
    doc.properties.modified = "2020-01-02T03:04:05Z"
    doc.save("fixed-date.docx")
```

When saving to a new path (not `copy=True`), the document becomes file-backed and its
`Properties` snapshot is reloaded after a successful save. A `copy=True` save exports
a copy while the document keeps its own path and file-backed state.

### What preservation covers

A successful content-only save of an opened document keeps:

- the existing core metadata part (`docProps/core.xml`) unchanged — all modelled
  fields plus any unmodelled children such as `dc:language` or `cp:version` that the
  reader preserves;
- the existing custom properties part (`docProps/custom.xml`) unchanged, including
  each property's variant kind and bookmark link target;
- editable extended fields (`Template`, `Manager`, `Company`, `HyperlinkBase`) and
  opaque app fields (`ScaleCrop`, `LinksUpToDate`, `SharedDoc`, `HyperlinksChanged`);
- other package parts (thumbnail, custom XML, bibliography, media and so on) through
  the engine's normal package writer.

WordCraft still regenerates the application name/version and Word-maintained document
statistics in `docProps/app.xml` on every save, and a save stamp updates the stamped
fields when stamping is requested or is the default for a new document. If no
metadata edit was made and no stamp is requested, no editable metadata changes.

## Raw `file.properties` result

`doc.execute("file.properties", {})` returns the engine's view, which is useful when
building lower-level tools. It has the core keys (`title`, `subject`, `creator`,
`keywords`, `description`, `category`, `contentStatus`, `lastModifiedBy`, `revision`,
`created`, `modified`, `lastPrinted`), `custom` (array of `{name, kind, value,
linkTarget?}`), and `app` (`template`, `manager`, `company`, `hyperlinkBase`). The
`Properties` class maps these to the Python attribute names documented above.
