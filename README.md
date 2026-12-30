# WordCraft for Python (`wordcraft-docx`)

Create, edit, convert and inspect `.docx` documents from Python through the real
[WordCraft](https://github.com/storytold/wordcraft) engine. The package runs the headless
`wordcraft-cli bridge` process, so documents use the same layout, fields, styles and
Microsoft Word-compatible OOXML writer as the WordCraft application.

- **Install:** `pip install wordcraft-docx` (import name `wordcraft`). Platform wheels bundle
  the stripped engine; source checkouts can point `WORDCRAFT_CLI` at a built `wordcraft-cli`.
- **Runtime:** Python 3.10–3.13, standard library only.
- **Licence:** MIT OR Apache-2.0.

```python
from wordcraft import Document, RGB

with Document.new() as doc:
    doc.execute("text.insert", {"text": "Hello from WordCraft"})
    doc.execute("format.color", {"color": RGB.from_hex("#1F4E79").hex})
    doc.properties.title = "My Paper"
    doc.properties.author = "A. Author"
    doc.properties.custom["Grant"] = "12345"
    doc.save("paper.docx")
    doc.export_pdf("paper.pdf")
```

## Metadata safety

Editing an existing `.docx` never changes metadata unless you explicitly edit it.
`doc.properties` reads a snapshot; assigning an attribute (or a custom property) records an
explicit pending edit. Saving sends only those edited fields, and content-only saves preserve
core, extended (`app.xml`) and custom metadata: unmodelled XML and opaque app fields survive,
while WordCraft continues to regenerate Word-maintained statistics and the application name.

```python
from wordcraft import Document

with Document.open("existing.docx") as doc:
    doc.execute("text.insert", {"text": "A new paragraph. "})
    doc.properties.title = "Only the title changes"
    doc.save("edited.docx")   # other editable metadata stays as it was read
```

New documents stamp Word-style save metadata (modified time, revision, last modified by,
empty created) unless you edit a stamped field yourself or pass `preserve_metadata=True`.
See the [metadata guide](docs/guide/metadata.md).

## Documentation and examples

The docs live in [`docs/`](docs/index.md), are hosted at
<https://rahebsaeed.github.io/wordcraft-python/>, and are built with MkDocs Material
and mkdocstrings:

- [Installation](docs/guide/installation.md) — wheels, binary discovery, checkout builds.
- [Quickstart](docs/guide/quickstart.md) — documents, commands, batches, inspection, rendering.
- [Metadata](docs/guide/metadata.md) — core/app/custom properties and preservation rules.
- [Commands and batches](docs/guide/commands.md) — the live command catalog and error model.
- [Saving, PDFs and images](docs/guide/output.md) — save options, PDF export and PNG rendering.
- [API reference](docs/api/index.md).

Runnable examples are in [`examples/`](examples/):

```sh
WORDCRAFT_CLI=/path/to/wordcraft-cli python examples/quickstart.py --out build/quickstart
WORDCRAFT_CLI=/path/to/wordcraft-cli python examples/edit_existing_metadata.py \
    input.docx output.docx --title "Revised Title"
```

## Package layout

- `wordcraft.transport` — finds the engine binary, starts one long-lived bridge process,
  frames JSON lines, handles timeouts and clean shutdown.
- `wordcraft.client` — `Client`: engine session, documents, commands, batch, inspect, save,
  export, render and command catalog.
- `wordcraft.document` — `Document`: one open document; also `Document.new()` / `Document.open()`
  convenience factories with a private client.
- `wordcraft.properties` — explicit-edit metadata API: core, extended (`app`) and custom
  properties.
- `wordcraft.units` — `Pt`, `Cm`, `Mm`, `Inches`, `Twips`, `Emu` and `RGB`.

## Licence

MIT OR Apache-2.0. Platform wheels bundle a compiled WordCraft engine; its
third-party notices and licence texts (fonts, language data and the PDF backend)
are in [`NOTICE`](NOTICE), [`ATTRIBUTION.md`](ATTRIBUTION.md) and
[`licenses/`](licenses/README.md), and are installed with the wheel.

## Development

```sh
python -m pip install -e ".[dev]"
python -m pytest
WORDCRAFT_CLI=/path/to/wordcraft-cli python -m pytest   # engine integration tests
python tools/bundle_binary.py --cli /path/to/wordcraft-cli   # platform wheel with engine
python -m mkdocs build --strict   # with the docs extra
```

Engine-dependent tests are skipped when no binary is available. Before a release, smoke-test
an installed wheel with `tools/wheel_smoke.py` and validate generated documents with
`wordcraft-cli validate` and the WordCraft `wcf verify --roundtrip` tool. CI runs lint, strict
typing, tests and a strict documentation build on Linux, macOS and Windows for Python
3.10–3.13 (without an engine; engine integration tests run when a wheel or `WORDCRAFT_CLI`
is available).

Release artifacts (the platform wheel and source distribution) are attached to a GitHub
release. The `Publish to PyPI` workflow publishes those attached artifacts using PyPI
trusted publishing (workflow `publish.yml`, environment `pypi`) when run manually with
the release tag.
