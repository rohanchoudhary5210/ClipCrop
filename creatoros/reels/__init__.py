"""Reel Studio: turn ClipCrop scripts and owner footage into edited vertical videos."""

from __future__ import annotations

from creatoros.errors import CreatorOSError


class ReelError(CreatorOSError):
    """A reel analysis, planning or render step failed."""
