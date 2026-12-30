# Commands and batches

Every document operation is an engine command. The Python library adds typed
conveniences for opening, saving, metadata, inspection and rendering, and exposes the
full command registry through `execute`, `batch` and `commands`.

## Discover the catalog

`doc.commands()` returns the live engine catalog; `Client.commands()` does the same for
a client. Each entry is a `CommandInfo`:

| Field | Meaning |
| --- | --- |
| `id` | Command id passed to `execute` / `batch` (for example `text.insert`) |
| `label` | Human-readable name (for example `Type Text`) |
| `location` | Ribbon / menu location in the application |
| `shortcut` | Default shortcut, or `""` |
| `params` | Parameter documentation string from the engine |
| `mutates` | Whether running the command can change the document |
| `raw` | The unmodified JSON object from the engine |

```python
from wordcraft import Document

with Document.new() as doc:
    catalog = doc.commands()
    print(len(catalog))

    table_commands = doc.commands("table")
    for command in table_commands:
        print(command.id, command.label, command.params)

    insert_help = doc.commands("text.insert")[0].params
    print(insert_help)
```

A query matches case-insensitively against the id, label and location. An unknown
query returns an empty list. `doc.commands()` works on blank documents too; commands
that need a particular document state report `DisabledCommandError` if called when
unavailable.

## Execute a command

```python
result = doc.execute("text.insert", {"text": "Hello"})
print(result)   # {"anchor": {...}, "focus": {...}} — the command's own result
```

- `command` must be a non-empty string.
- `params` is a mapping or `None` (equivalent to `{}`).
- The result is the engine command's JSON result, unchanged (`dict`, `list`, scalar or
  `None` depending on the command).
- Commands run on this document even when another document in the client is active.

`Client.execute(command, params, doc=doc)` runs a command against another open
document or the active one when `doc` is omitted.

## Errors

Command failures raise a subclass of `CommandError`. The exception carries:

- `code` — stable machine-readable error code;
- `message` — the engine's explanation;
- `command` — the command id (for errors raised by `execute` / batch items).

| Engine code | Exception | Typical cause |
| --- | --- | --- |
| `invalid_params` | `InvalidParamsError` | Missing/wrong parameter, unknown document id, invalid date, page out of range |
| `unknown_command` | `UnknownCommandError` | No command has that id |
| `disabled` | `DisabledCommandError` | Command unavailable in the current document/state |
| `failed` | `CommandFailedError` | I/O failure, refused save, closing a dirty document |
| `clipboard_empty` | `ClipboardEmptyError` | A paste command had nothing to paste |

An unknown engine error code produces the base `CommandError` with that `code` intact.
Transport and lifecycle failures use separate exceptions: `DocumentClosedError`,
`BridgeClosedError`, `BridgeStartupError`, `BridgeTimeoutError`, `ProtocolError` and
`EngineNotFoundError`. See [Errors](../api/errors.md).

```python
from wordcraft import Document, InvalidParamsError, UnknownCommandError

with Document.new() as doc:
    try:
        doc.execute("file.properties", {"revision": -1})
    except InvalidParamsError as exc:
        print(exc.code, exc.command, exc.message)

    try:
        doc.execute("not.a.command")
    except UnknownCommandError as exc:
        print(exc.command)              # not.a.command
```

## Batch commands

`doc.batch(commands, keep_going=False)` sends several commands in order in one bridge
request. Each entry can be:

- a command id string (`"text.newParagraph"`), or
- a mapping `{"command": "text.insert", "params": {"text": "Two"}}`, or
- a pair `("text.insert", {"text": "Two"})`.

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
    assert result.completed == 3
    assert result.stopped is False
    for item in result:
        assert item.ok
        print(item.command, item.result)
```

Without `keep_going`, the first failing command stops the batch: remaining commands do
not run and `result.stopped` is `True`.

```python
from wordcraft import Document, UnknownCommandError

with Document.new() as doc:
    result = doc.batch(
        [
            {"command": "not.a.command"},
            {"command": "text.insert", "params": {"text": "Skipped"}},
        ]
    )
    assert result.stopped is True
    assert result.completed == 1
    assert len(result) == 1
    failure = result.results[0]
    assert failure.ok is False and isinstance(failure.error, UnknownCommandError)
    assert "Skipped" not in doc.text()
```

With `keep_going=True`, every command is attempted and each `BatchItem` reports its own
outcome. `result.stopped` is `False`; `result.all_ok` is still `False` if any item
failed.

```python
from wordcraft import Document

with Document.new() as doc:
    result = doc.batch(
        [
            {"command": "not.a.command"},
            {"command": "text.insert", "params": {"text": "Ran"}},
            {"command": "text.insert", "params": {"text": 42}},
        ],
        keep_going=True,
    )
    assert result.completed == 3
    assert result.stopped is False
    assert result.all_ok is False
    assert [item.ok for item in result] == [False, True, False]
    assert "Ran" in doc.text()
```

Malformed batch entries (unknown mapping keys, empty command id, non-mapping params) are
rejected before sending, with `ValueError` or `TypeError`. Results can be iterated and
sized; `BatchItem.result` is the command's result and `BatchItem.error` is a
`CommandError` instance for failures.

`Client.batch(commands, doc=..., keep_going=...)` provides the same functionality
addressing a document id or the active document.

## Reading with convenience methods

| Method | Engine command | Result |
| --- | --- | --- |
| `doc.text(stories=False)` | bridge `text` (`fields`/stories) | body text, or body plus active headers, footers, visible text boxes and comments when `stories=True` |
| `doc.inspect(text=True)` | bridge `inspect` (`document.inspect`) | dict with `blocks`, `pages`, `words`, styles/formatting summary, tables, sections, parts; `text=False` omits per-block text |
| `doc.fields(story=None, limit=None)` | bridge `fields` (`fields.list`) | `{"fields": [{pos, instr, text, range, locked}], "total", "truncated"}` |

`text()` keeps list bullet/number labels and represents breaks as line ends.
`fields()` lists fields in the main body unless `story` is given, and `limit` is a
non-negative item cap. These methods raise `DocumentClosedError` after the document is
closed.

## Common command examples

```python
from wordcraft import Document, RGB

with Document.new() as doc:
    doc.execute("text.insert", {"text": "Heading text"})
    doc.execute("para.style", {"style": "Heading 1"})
    doc.execute("text.newParagraph")
    doc.execute("text.insert", {"text": "Body text"})
    doc.execute("format.bold", {"value": True})
    doc.execute("format.color", {"color": RGB(0x1F, 0x4E, 0x79).hex})
    doc.execute("para.justify")
    doc.execute("text.newParagraph")
    doc.execute("insert.table", {"rows": 2, "cols": 2})
    doc.execute("text.insert", {"text": "Cell"})
```

Use `doc.commands(...)` for the live list rather than hard-coding parameter names: the
catalog includes parameter docs for text, formatting, styles, tables, sections,
headers and footers, fields, references, notes, pictures, equations, review and
document tools. The same command ids work in the WordCraft desktop application, CLI
and automation interfaces.
