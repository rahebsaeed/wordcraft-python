# `Document`

`Document` is a handle for one open document in a `Client`. The convenience
factories `Document.new()` and `Document.open()` start a private client that the
document owns; close the document (or use a `with` block) to stop the engine.

```python
from wordcraft import Document

with Document.new() as doc:
    doc.execute("text.insert", {"text": "Hello"})
    doc.save("hello.docx")
```

Use `Client.new_document()` / `Client.open_document()` when you want several documents
in one engine process.

::: wordcraft.Document
    options:
      members:
        - new
        - open
        - id
        - client
        - closed
        - execute
        - batch
        - text
        - inspect
        - fields
        - commands
        - properties
        - save
        - export_pdf
        - render_page
        - close
