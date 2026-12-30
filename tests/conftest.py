"""Shared pytest fixtures for the WordCraft Python library tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from wordcraft import EngineNotFoundError, resolve_cli


def _forced_cli_path() -> Path:
    """The engine binary for tests: ``WORDCRAFT_CLI`` or the bundled wheel engine, never PATH."""
    configured = os.environ.get("WORDCRAFT_CLI")
    if configured:
        return resolve_cli(configured)
    return resolve_cli(None, env={"PATH": ""})


@pytest.fixture(scope="session")
def cli_path() -> Path:
    """The ``wordcraft-cli`` binary for engine tests; skip when none is available."""
    try:
        path = _forced_cli_path()
    except EngineNotFoundError as exc:
        pytest.skip(f"no WordCraft engine binary available: {exc}")
    if not path.is_file():
        pytest.skip(f"WORDCRAFT_CLI points to {path}, which does not exist")
    return path
