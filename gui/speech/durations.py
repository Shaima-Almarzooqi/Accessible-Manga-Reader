"""How long something takes, as a person says it."""

from core.texts import tr


def duration(seconds: float) -> str:
    """Such as "12 minutes", to put "about" before."""
    if seconds < 60:
        return tr("speech-seconds", seconds=max(1, round(seconds)))
    minutes = round(seconds / 60)
    if minutes < 60:
        return tr("speech-minutes", minutes=minutes)
    return tr("speech-hours", hours=f"{minutes / 60:.1f}")
