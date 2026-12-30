from __future__ import annotations

import pytest

from wordcraft import (
    ClipboardEmptyError,
    CommandError,
    CommandFailedError,
    DisabledCommandError,
    InvalidParamsError,
    UnknownCommandError,
)
from wordcraft.errors import command_error


@pytest.mark.parametrize(
    ("code", "error_type"),
    [
        ("unknown_command", UnknownCommandError),
        ("invalid_params", InvalidParamsError),
        ("disabled", DisabledCommandError),
        ("failed", CommandFailedError),
        ("clipboard_empty", ClipboardEmptyError),
    ],
)
def test_command_error_maps_codes_to_classes(code: str, error_type: type[CommandError]) -> None:
    error = command_error(code, "boom", command="text.insert")
    assert type(error) is error_type
    assert error.code == code
    assert error.message == "boom"
    assert error.command == "text.insert"
    assert str(error) == "boom"


def test_unknown_codes_keep_the_base_error_with_the_code() -> None:
    error = command_error("future_code", "new failure", command="x")
    assert type(error) is CommandError
    assert error.code == "future_code"
    assert error.command == "x"
    assert CommandError("plain").code == "failed"
