"""What the Help menu opens: the manual, the project and who made it."""

import webbrowser

import wx

from core import config
from core.texts import document, tr
from gui.contact_dialog import ContactDialog
from gui.html_view import show_html_view
from gui.messages import tell

PROJECT_URL = "https://github.com/Shaima-Almarzooqi/Accessible-Manga-Reader"


def show_manual(parent: wx.Window) -> None:
    title = tr("library-user-manual-of", app_name=config.APP_NAME)
    show_html_view(parent, title, document("manual.html"), "manual.html")


def visit_project() -> None:
    webbrowser.open(PROJECT_URL)


def report_problem() -> None:
    webbrowser.open(f"{PROJECT_URL}/issues")


def show_contact(parent: wx.Window) -> None:
    dialog = ContactDialog(parent)
    dialog.ShowModal()
    dialog.Destroy()


def show_about(parent: wx.Window) -> None:
    tell(
        parent,
        tr("library-about-text", app_name=config.APP_NAME, app_version=config.APP_VERSION),
        tr("library-about-title", app_name=config.APP_NAME),
    )
