"""Objectloom engine. Importing this package never loads a model."""

from __future__ import annotations

from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Console entry point (``objectloom``); delegates to ``objectloom.cli``."""
    from objectloom.cli import main as cli_main

    return cli_main(argv)
