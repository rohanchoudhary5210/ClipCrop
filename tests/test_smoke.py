"""Faceless mode must never need the optional raw-footage packages."""

import sys


def test_core_imports_without_raw_deps():
    import core.library  # noqa: F401
    import core.render  # noqa: F401
    import core.style  # noqa: F401

    assert "faster_whisper" not in sys.modules
