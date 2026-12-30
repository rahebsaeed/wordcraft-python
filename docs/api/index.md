# API reference

The public API is available from the top-level `wordcraft` package:

```python
from wordcraft import (
    BatchItem, BatchResult, BridgeInfo, Client, CloseResult, CommandInfo,
    CustomProperties, CustomProperty, Document, DocumentInfo, PageImage,
    Properties, SaveResult, resolve_cli,
    # errors
    BridgeClosedError, BridgeStartupError, BridgeTimeoutError, ClipboardEmptyError,
    CommandError, CommandFailedError, DisabledCommandError, DocumentClosedError,
    EngineNotFoundError, InvalidParamsError, ProtocolError, UnknownCommandError,
    WordCraftError,
    # units and colours
    RGB, Cm, Emu, Inches, Length, Mm, Pt, Twips,
    # versions
    __version__, __engine_version__,
)
```

## Layers

| Layer | Module | Purpose |
| --- | --- | --- |
| Transport | [`wordcraft.transport`](transport.md) | Finds `wordcraft-cli`, starts the long-lived bridge process, frames JSON lines, handles timeouts and shutdown |
| Client | [`wordcraft.client`](client.md) | One engine session with multiple open documents, commands, batches, saves, exports and renders |
| Document | [`wordcraft.document`](document.md) | One open document; command execution, reading, metadata, save/export/render, lifecycle |
| Metadata | [`wordcraft.properties`](properties.md) | Explicit-edit core, extended and custom properties |
| Models | [`wordcraft.models`](models.md) | Typed results and information objects |
| Units | [`wordcraft.units`](units.md) | Physical lengths and sRGB colours |
| Errors | [`wordcraft.errors`](errors.md) | Exception hierarchy and error-code mapping |

## Quick conventions

- Methods validate Python-level argument types and raise `TypeError` / `ValueError`
  before sending a request.
- Engine failures raise `CommandError` subclasses with `.code`, `.message` and
  `.command`.
- Paths in results are `pathlib.Path` objects; paths in parameters accept `str` or
  `os.PathLike[str]`.
- JSON results from commands, `inspect`, `fields` and `raw` fields preserve the
  engine's JSON structure (`dict`, `list`, scalars).
- All blocking requests have a default timeout of 60 seconds (30 seconds for engine
  startup); a timeout stops the engine process and raises `BridgeTimeoutError`.
