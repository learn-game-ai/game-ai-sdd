"""Game AI SDD package and command-line entry point."""

from __future__ import annotations

from importlib.metadata import PackageNotFoundError, version

def _version() -> str:
    try:
        return version("game-ai-sdd")
    except PackageNotFoundError:
        return "0.1.0"


__version__ = _version()

from .cli import app, main  # noqa: E402

__all__ = ["__version__", "app", "main"]
