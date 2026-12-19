"""Accessible Manga Reader entry point.

Run from source with:  python main.py
Dependencies:          pip install -r requirements.txt
"""

import argparse
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="Accessible Manga Reader")
    parser.add_argument("--self-test", type=Path, metavar="REPORT", help="see self_test.py")
    report = parser.parse_args().self_test
    if report:
        import self_test

        return self_test.run(report)

    import wx

    from core import running
    from gui import mistakes
    from gui.library import MainFrame

    running.say_so()
    sys.excepthook = mistakes.tell
    app = wx.App()
    frame = MainFrame()
    frame.Show()
    app.MainLoop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
