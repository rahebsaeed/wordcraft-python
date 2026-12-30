"""WordCraft for Python: build, edit and convert Word documents through the real WordCraft engine.

A :class:`Client` starts one ``wordcraft-cli bridge`` engine process and keeps
documents open between calls; :class:`Document` wraps one open document with
commands, inspection, saving, PDF export, page rendering and an explicit-edit
metadata API. ``Document.new()`` and ``Document.open()`` start a private client
for a single document.
"""

from __future__ import annotations

from ._version import __engine_version__, __version__
from .client import Client
from .document import Document
from .errors import (
    BridgeClosedError,
    BridgeStartupError,
    BridgeTimeoutError,
    ClipboardEmptyError,
    CommandError,
    CommandFailedError,
    DisabledCommandError,
    DocumentClosedError,
    EngineNotFoundError,
    InvalidParamsError,
    ProtocolError,
    UnknownCommandError,
    WordCraftError,
)
from .models import (
    BatchItem,
    BatchResult,
    BridgeInfo,
    CloseResult,
    CommandInfo,
    DocumentInfo,
    PageImage,
    SaveResult,
)
from .properties import CustomProperties, CustomProperty, Properties
from .transport import resolve_cli
from .units import RGB, Cm, Emu, Inches, Length, Mm, Pt, Twips

__all__ = [
    "BatchItem",
    "BatchResult",
    "BridgeClosedError",
    "BridgeInfo",
    "BridgeStartupError",
    "BridgeTimeoutError",
    "Client",
    "ClipboardEmptyError",
    "CloseResult",
    "Cm",
    "CommandError",
    "CommandFailedError",
    "CommandInfo",
    "CustomProperties",
    "CustomProperty",
    "DisabledCommandError",
    "Document",
    "DocumentClosedError",
    "DocumentInfo",
    "Emu",
    "EngineNotFoundError",
    "Inches",
    "InvalidParamsError",
    "Length",
    "Mm",
    "PageImage",
    "Properties",
    "ProtocolError",
    "Pt",
    "RGB",
    "SaveResult",
    "Twips",
    "UnknownCommandError",
    "WordCraftError",
    "__engine_version__",
    "__version__",
    "resolve_cli",
]
