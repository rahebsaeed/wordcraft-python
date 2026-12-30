# Quickstart

## Create a document

`Document.new()` starts a private engine process for one document. Use a `with`
block so the engine stops when you finish.

```python
from wordcraft import Document

with Document.new(root="out") as doc:
    doc.execute("text.insert", {"text": "WordCraft Quickstart"})
    doc.execute("para.style", {"style": "Heading 1"})
    doc.execute("text.newParagraph")
    doc.execute("text.insert", {"text": "Hello from the real WordCraft engine."})
    doc.execute("para.justify")

    saved = doc.save("quickstart.docx")
    print(saved.path)                 # …/out/quickstart.docx
    print(doc.text())

    pdf = doc.export_pdf("quickstart")  # appends .pdf when missing
    page = doc.render_page(1, scale=1.5)
    page.save(doc.client.root / "quickstart-page1.png")
```

`root` is the working folder relative paths in open, save and export calls resolve
against; it defaults to the current directory. `Document.open()` works the same way
for an existing file:

```python
from wordcraft import Document

with Document.open("existing.docx") as doc:
    print(doc.text())
    doc.execute("text.newParagraph")
    doc.execute("text.insert", {"text": "Added at the end."})
    doc.save()                          # saves back to existing.docx
```

By default an opened document saves with its existing metadata preserved. See
[Metadata](metadata.md).

## Several documents in one engine process

Use `Client` when you want to keep more than one document open in one engine
session. Each document has a stable id for the session; calls address their own
document without changing which document is active.

```python
from wordcraft import Client

with Client(root="out", author="A. Author") as client:
    first = client.new_document()
    first.execute("text.insert", {"text": "First document"})
    first.save("first.docx")

    second = client.open_document("first.docx")
    print(second.id, second.text())

    print(client.documents())           # DocumentInfo entries (id, title, path, dirty, active)
    client.execute("text.insert", {"text": " (edited)"}, doc=first)
    print(first.text())
```

`Document.new()` and `Document.open()` are conveniences that own a private client.
`Client.new_document(template=...)` accepts the built-in templates `"blank"`,
`"sample"`, `"letter"`, `"resume"` and `"report"`.

## Run commands

Commands are the same registry the WordCraft application uses. `execute` returns the
command's raw JSON result; parameters are a mapping matching the command's parameter
documentation.

```python
from wordcraft import Client, RGB

with Client(root="out") as client:
    doc = client.new_document()
    doc.execute("text.insert", {"text": "Find out more"})
    doc.execute("format.bold", {"value": True})
    doc.execute("format.color", {"color": RGB.from_hex("#1F4E79").hex})

    doc.execute("text.newParagraph")
    doc.execute("insert.table", {"rows": 2, "cols": 2})
    doc.execute("text.insert", {"text": "Cell text"})
```

Discover commands and their parameter summaries from the live engine:

```python
from wordcraft import Document

with Document.new() as doc:
    for command in doc.commands("text."):
        print(command.id, "—", command.label)
        print("  ", command.params)

    properties_help = doc.commands("file.properties")
    print(properties_help[0].params)
```

See [Commands and batches](commands.md) for the result and error model.

## Batch several edits

`batch` sends several commands in one request and reports each outcome:

```python
from wordcraft import Document

with Document.new() as doc:
    result = doc.batch(
        [
            ("text.insert", {"text": "One"}),
            "text.newParagraph",
            {"command": "text.insert", "params": {"text": "Two"}},
        ]
    )
    assert result.all_ok
    print(result.completed)             # 3
    print(doc.text())                   # One\nTwo
    assert len(result) == 3
```

Pass `keep_going=True` to run later commands after a failure and inspect each item's
`ok`, `result` and `error`.

## Read the document

```python
from wordcraft import Document

with Document.open("existing.docx") as doc:
    text = doc.text()                   # body text; list labels and line breaks included
    full_text = doc.text(stories=True)  # also headers, footers, text boxes and comments

    overview = doc.inspect()            # blocks, pages, words, styles, tables, sections, parts
    counts = {key: overview[key] for key in ("pages", "words")}

    fields = doc.fields()               # fields in the main story with displayed text
    header_fields = doc.fields(story="header1", limit=50)
```

`inspect(text=False)` leaves per-block text out when you only need structure.
`fields` returns `{"fields": [...], "total": n, "truncated": bool}`.

## Render and export

```python
from wordcraft import Document

with Document.open("existing.docx") as doc:
    pdf_path = doc.export_pdf("preview.pdf")
    first_page = doc.render_page(1)
    print(first_page.page, first_page.pages, first_page.width, first_page.height)
    first_page.save("page1.png")
```

`render_page` lays out the page in the engine and returns a `PageImage` containing
PNG bytes plus dimensions and page count; it does not write to disk until you call
`.save()` or use `bytes(page)`. `scale` is pixels per point (default `1.0`; the
engine accepts/clamps `0.1`–`4.0`). Asking for a page past the end raises
`InvalidParamsError`.

## Lifecycle and errors

```python
from wordcraft import Document, DocumentClosedError, UnknownCommandError

try:
    with Document.open("missing.docx") as doc:
        doc.execute("not.a.command")
except UnknownCommandError as exc:
    print(exc.code, exc.command, exc.message)

with Document.new() as doc:
    doc.execute("text.insert", {"text": "Unsaved edit"})
# Leaving the `with` block closes the document, discarding unsaved changes.
# Use doc.close(force=True) explicitly if you need the CloseResult.
```

- A document obtained from `Document.new()` or `Document.open()` owns its private
  client; closing the document stops the engine.
- A document obtained from `Client` does not own the client. Closing it closes only
  that document and leaves the other documents open.
- Closing a dirty document without `force=True` raises `CommandFailedError` and
  leaves it open, matching the engine's refusal. The context manager closes with
  `force=True` on exit.
- Closing the last document in a client leaves a fresh blank document.
- Calling methods on a closed document raises `DocumentClosedError`; using a closed
  client raises `BridgeClosedError`.

See [Errors](../api/errors.md) for the complete exception hierarchy.
