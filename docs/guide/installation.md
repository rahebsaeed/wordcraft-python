# Installation

## Requirements

- Python 3.10, 3.11, 3.12 or 3.13.
- A platform wheel for Linux, macOS or Windows, or a `wordcraft-cli` engine binary
  built from a WordCraft source checkout.
- No third-party Python dependencies at runtime.

## Install a wheel

```sh
pip install wordcraft-docx
```

```python
import wordcraft

print(wordcraft.__version__)
print(wordcraft.__engine_version__)
print(wordcraft.resolve_cli())   # the engine binary that will run
```

The distribution name is `wordcraft-docx`; the import name is `wordcraft`.

A platform wheel contains a stripped headless engine at
`wordcraft/_bin/wordcraft-cli` (or `wordcraft-cli.exe` on Windows). The Python code
is pure Python, but the wheel is tagged for its platform and glibc/macOS version
because of the bundled binary. Build one wheel per target platform from a checkout
built on that platform.

## How the engine binary is found

`wordcraft.resolve_cli()` checks, in order:

1. the explicit `cli=` argument passed to `Client` or `Document.new()` / `Document.open()`;
2. the `WORDCRAFT_CLI` environment variable (a path or a command name resolved on `PATH`);
3. the engine bundled in the installed wheel;
4. `wordcraft-cli` on `PATH`.

A bare command name is resolved on `PATH`; a path containing a directory separator
is used directly. Missing, non-file or non-executable candidates raise
`EngineNotFoundError` with the candidate and source in the message.

## Using a checkout-built engine

If you do not have a wheel, build `wordcraft-cli` from a WordCraft checkout and point
the library at it:

```sh
cargo build --release -p wordcraft-cli
export WORDCRAFT_CLI=/path/to/wordcraft/target/release/wordcraft-cli
```

```python
from wordcraft import Document

with Document.new() as doc:
    doc.execute("text.insert", {"text": "Built from a checkout"})
    doc.save("checkout.docx")
```

Pass `cli="/path/to/wordcraft-cli"` when you want to choose the binary in code
instead of using the environment variable.

The bridge protocol and its `wordcraft-cli bridge` subcommand are documented in the
WordCraft repository (`docs/bridge-protocol.md`).

## Development install

From the `wordcraft-python` project directory:

```sh
python -m venv .venv
. .venv/bin/activate                 # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
WORDCRAFT_CLI=/path/to/wordcraft-cli python -m pytest
```

The test suite uses a scripted fake engine for transport/protocol tests. Engine
integration tests run when a binary is available from `WORDCRAFT_CLI` or a bundled
wheel; without one they are skipped with a clear message rather than falling back to
an unrelated system installation.

Linters and type checks:

```sh
python -m ruff check src tests tools examples
python -m mypy
```

## Building a platform wheel with the engine

`tools/bundle_binary.py` stages a copy of the project, copies and strips the engine
into `src/wordcraft/_bin/`, builds a wheel offline, and retags it as a
platform-specific `py3-none-<platform>` wheel:

```sh
WORDCRAFT_CLI=/path/to/wordcraft/target/release/wordcraft-cli \
    python tools/bundle_binary.py --out dist
```

On Linux the script reads the binary's required GLIBC symbols with `readelf` and
selects the matching `manylinux_<major>_<minor>_<arch>` tag unless `--platform` is
given. On macOS and Windows it uses the host platform tag. `--no-strip` skips
`strip`; `build/` is used as the staging directory and is not part of the source
distribution.

Smoke-test an installed wheel in a clean virtual environment (outside the source
tree, so imports cannot fall back to `src/`):

```sh
python -m venv build/smoke-venv
build/smoke-venv/bin/python -m pip install --no-index --no-deps dist/wordcraft_docx-*.whl
env -u WORDCRAFT_CLI build/smoke-venv/bin/python tools/wheel_smoke.py --out build/smoke-output
```

## Optional documentation build

```sh
python -m pip install -e ".[docs]"
python -m mkdocs build --strict
```

The documentation uses MkDocs Material and mkdocstrings; the API reference is
generated from the package's docstrings.
