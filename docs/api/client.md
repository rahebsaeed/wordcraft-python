# `Client`

`Client` starts and owns one `wordcraft-cli bridge` engine process and manages its
open documents.

```python
from wordcraft import Client

with Client(root="work", author="A. Author") as client:
    doc = client.new_document("blank")
    doc.execute("text.insert", {"text": "Hello"})
    doc.save("hello.docx")
```

- Use it as a context manager or call `client.close()`; closing stops the engine and
  marks all document handles closed.
- `client.info`, `client.root`, `client.engine_version`, `client.protocol_version`
  expose the greeting from the engine.
- Pass `cli=` to choose a specific engine binary, `env=` to give `resolve_cli()` an
  environment mapping, and `timeout=` / `startup_timeout=` (seconds) to adjust the
  request and startup deadlines.
- `author` sets who tracked changes and comments made through the session are by.

::: wordcraft.Client
    options:
      members:
        - __init__
        - info
        - root
        - engine_version
        - protocol_version
        - closed
        - ping
        - documents
        - new_document
        - open_document
        - document
        - close_document
        - execute
        - batch
        - text
        - inspect
        - fields
        - commands
        - save
        - export_pdf
        - render_page
        - close
