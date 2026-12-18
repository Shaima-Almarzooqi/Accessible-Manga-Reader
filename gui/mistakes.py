"""A mistake of ours in the handler of a key or button.

wxWidgets only prints it and goes on, so to the reader the button did nothing.
main.py makes this the place where every such mistake ends.
"""

import threading
from types import TracebackType

import wx

from core import diagnostics
from core.texts import tr

from .messages import complain

# One that returns with every move of the mouse would open a window each time.
_one_at_a_time = threading.Lock()


def tell(kind: type[BaseException], error: BaseException, _trace: TracebackType | None) -> None:
    diagnostics.failure("app", "mistake in a window", error)
    if _one_at_a_time.acquire(blocking=False):
        try:
            said = tr("common-mistake-in-app", error=f"{kind.__name__}: {error}")
            complain(wx.GetActiveWindow(), said)
        finally:
            _one_at_a_time.release()
