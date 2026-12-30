"""Exceptions raised by WordCraft."""

from __future__ import annotations

from collections.abc import Mapping


class WordCraftError(Exception):
    """Base class for every error raised by this library."""


class EngineNotFoundError(WordCraftError):
    """No ``wordcraft-cli`` binary could be found.

    Set ``WORDCRAFT_CLI`` to a built binary, install a wheel that bundles one, or
    put ``wordcraft-cli`` on ``PATH``.
    """


class BridgeStartupError(WordCraftError):
    """The WordCraft engine process could not be started or refused to serve.

    The message includes the engine's diagnostics when it wrote any.
    """


class BridgeClosedError(WordCraftError):
    """The engine process ended before it answered a request."""


class BridgeTimeoutError(WordCraftError, TimeoutError):
    """The engine did not answer within the configured timeout.

    The engine process is stopped when this is raised, so the client cannot be
    used again.
    """


class ProtocolError(WordCraftError):
    """The engine sent a reply that does not follow the bridge protocol."""


class DocumentClosedError(WordCraftError):
    """The document is no longer open in its client."""


class CommandError(WordCraftError):
    """An engine command or bridge method failed.

    Attributes:
        code: Stable machine-readable error code (``"invalid_params"``,
            ``"unknown_command"``, ``"disabled"``, ``"failed"``,
            ``"clipboard_empty"`` or ``"unknown_method"``).
        message: The engine's human-readable explanation.
        command: The command id, or bridge method name when no command applies.
    """

    default_code = "failed"

    def __init__(self, message: str, *, code: str | None = None, command: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.code: str = code if code is not None else self.default_code
        self.command = command


class UnknownCommandError(CommandError):
    """The engine has no command with the given id."""

    default_code = "unknown_command"


class InvalidParamsError(CommandError):
    """A command or bridge method rejected its parameters."""

    default_code = "invalid_params"


class DisabledCommandError(CommandError):
    """The command is not available for the current document or state."""

    default_code = "disabled"


class CommandFailedError(CommandError):
    """The command failed for another reason (I/O, refused save, and so on)."""

    default_code = "failed"


class ClipboardEmptyError(CommandError):
    """A clipboard command had nothing to paste."""

    default_code = "clipboard_empty"


_ERROR_TYPES: Mapping[str, type[CommandError]] = {
    UnknownCommandError.default_code: UnknownCommandError,
    InvalidParamsError.default_code: InvalidParamsError,
    DisabledCommandError.default_code: DisabledCommandError,
    CommandFailedError.default_code: CommandFailedError,
    ClipboardEmptyError.default_code: ClipboardEmptyError,
}


def command_error(code: str, message: str, *, command: str | None = None) -> CommandError:
    """Create the exception class matching an engine error code."""
    error_type = _ERROR_TYPES.get(code, CommandError)
    if code in _ERROR_TYPES:
        return error_type(message, command=command)
    return CommandError(message, code=code, command=command)
