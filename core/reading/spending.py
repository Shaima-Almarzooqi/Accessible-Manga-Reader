"""Telling what a run over a book took. In tokens, because prices change."""

from core.services.client import Usage
from core.texts import tr


def told(used: Usage) -> str:
    """Nothing when nothing was answered, or the service did not say."""
    if not used.read + used.written:
        return ""
    return tr("reading-tokens", read=f"{used.read:,}", written=f"{used.written:,}")
