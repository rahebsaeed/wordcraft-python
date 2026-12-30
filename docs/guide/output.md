# Saving, PDFs and images

All paths passed to save/export methods are relative to the client's `root` folder
unless absolute. A leading `~` is expanded. Returned paths are absolute `pathlib.Path`
objects.

## Saving a document

`Document.save(path=None, **options)` applies pending metadata edits, saves the
document, and returns a `SaveResult`.

- For `Document.new()` or a client-created blank document, `path` is required on the
  first save.
- For an opened document, or after a normal save, `path` may be omitted to save back
  to the document's own file.
- Use `save_as` semantics by passing a new `path` without `copy=True`; the document
  then becomes associated with the new file.
- On a successful non-copy save, `doc` becomes file-backed and its `Properties`
  snapshot is reloaded.

```python
from wordcraft import Document

with Document.new(root="out") as doc:
    doc.execute("text.insert", {"text": "Draft"})
    first = doc.save("draft.docx")
    print(first.saved, first.path)

    doc.execute("text.insert", {"text": " revised"})
    second = doc.save()                 # writes out/draft.docx again
    print(second.saved, second.path)
```

### Metadata option

`preserve_metadata` controls Word's save stamp. The default depends on the document:

| Call | Default behaviour |
| --- | --- |
| `doc.save("new.docx")` on a new document | stamp (`preserve_metadata=False`) unless an explicit edit touched `created`, `modified`, `last_modified_by` or `revision` |
| `doc.save()` on an opened or already saved document | preserve (`preserve_metadata=True`) |
| `doc.save(..., preserve_metadata=True)` | never stamp; write metadata as it stands |
| `doc.save(..., preserve_metadata=False)` | always stamp |

Read [Metadata](metadata.md#saving-and-preservation-rules) for the stamped fields and
the preservation guarantee. `Client.save(doc, path, preserve_metadata=True)` defaults
to preserving metadata.

### Other save options

| Python argument | Engine parameter | Meaning |
| --- | --- | --- |
| `copy=True` | `copy` | Export a copy at `path`; the document keeps its own file, unsaved state and path. Cannot be combined with `password`. |
| `password="…"` | `password` | Encrypt this and later saves with the password, as File › Encrypt does. Not valid with `copy=True`. |
| `markup=True/False` | `markup` | Print Markup setting for formats where it applies (PDF, PNG, HTML, Markdown or text copies): show comments and tracked changes as marked up. |
| `strict=True/False` | `strict` | For PDF/PNG output: refuse, writing nothing, if a character cannot be drawn or a picture is missing. |
| `metric_font_notices=True` | `metricFontNotices` | For a native PDF save, include metric-font notice data in the result's `raw` payload. |
| `flatten_radio_controls=True/False` | `flattenRadioControls` | For a Word package copy of a document containing radio button groups: write them as locked labels. Requires `copy=True` for such documents; otherwise the save is refused. |
| `if_unchanged=True` | `ifUnchanged` | Refuse, writing nothing, if another program changed or removed the document's own file since it was opened or last saved here. |
| `format="flatopc"` or `"wordml2003"` | `format` | XML document format when saving an `.xml` file: Word XML Document (Flat OPC, default) or Word 2003 XML Document. |

Boolean options are validated in Python (`bool` or `None`). When `None`, the engine
default applies.

### `SaveResult`

| Attribute | Description |
| --- | --- |
| `saved` | `True` when the file was written |
| `path` | Absolute `Path` of the written file, or `None` |
| `encrypted` | Whether the document is encrypted with a password |
| `copy` | Whether this was a copy export rather than the document's own save |
| `rewritten` | Engine-reported rewrite flag when present, else `None` |
| `warning` | Engine warning text when present, else `None` |
| `raw` | The complete unmodified engine result mapping |

A refused save raises a `CommandError` subclass such as `CommandFailedError` or
`InvalidParamsError`; in that case Python does not mark the document file-backed or
reload its properties.

## Exporting PDF

`doc.export_pdf(path, *, markup=None, strict=None)` exports the document through the
engine's PDF writer and returns the written path. A `.pdf` extension is appended when
`path` does not already end with it (case-insensitive).

```python
from wordcraft import Document

with Document.open("report.docx") as doc:
    pdf_path = doc.export_pdf("report")          # -> <root>/report.pdf
    explicit = doc.export_pdf("exports/report.pdf")
    print(pdf_path.is_file(), explicit.is_file())
```

`markup` and `strict` have the same meanings as in the save table. PDF export does not
change the document's own file path or metadata; it is an export, not a save.

`Client.export_pdf(path, doc=..., markup=..., strict=...)` does the same for an open
document id or the active document.

## Rendering pages as PNG

`doc.render_page(page=1, *, scale=1.0)` lays out and renders one page in the engine and
returns a `PageImage`; nothing is written to disk by the call.

```python
from wordcraft import Document

with Document.open("report.docx") as doc:
    image = doc.render_page(1, scale=2.0)
    print(image.page, image.pages)         # 1-based page and total pages
    print(image.width, image.height, image.scale)
    assert image.png.startswith(b"\x89PNG\r\n\x1a\n")
    image.save("page1.png")                # also bytes(image) == image.png
```

- `page` is 1-based; values below 1 raise `ValueError` and pages past the end raise
  `InvalidParamsError` from the engine.
- `scale` is pixels per point. It must be a positive finite number in Python; the
  engine clamps it to the supported `0.1`–`4.0` range and reports the applied value in
  `PageImage.scale`.
- `PageImage.width` and `height` are the rendered PNG dimensions in pixels.
- `PageImage.pages` is the document's total page count after layout.
- `PageImage.save(path)` writes the PNG bytes and returns the `Path`.

`Client.render_page(doc=..., page=..., scale=...)` and
`Client.export_pdf(path, doc=...)` expose the same operations for a client-addressed
document.

## Validation in pipelines

When the WordCraft source checkout is available, generated documents can be checked
with its structural validator and round-trip verifier:

```sh
wordcraft-cli validate generated.docx
/path/to/wordcraft/tools/wcf/wcf verify --roundtrip generated.docx
```

`wordcraft-cli validate` exits non-zero unless the structure passes. The Python test
suite uses the same engine binary that runs the documents, and the wheel smoke test
creates, reopens, exports and inspects a document through the bundled engine.
