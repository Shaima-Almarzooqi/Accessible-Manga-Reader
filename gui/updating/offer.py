"""Looking for a newer version of the app when it starts, and offering it."""

import threading
import webbrowser
from typing import TYPE_CHECKING

import wx

from core import app_settings, config, jobs, updating
from core.texts import tr
from core.updating import Asset, Kind, Update
from gui.messages import tell

from .dialog import UpdateDialog
from .download import UpdateDownloadWindow

if TYPE_CHECKING:
    from gui.library.window import MainFrame


def look(window: "MainFrame") -> None:
    """On a thread, so the app does not wait for GitHub."""
    threading.Thread(target=_look, args=(window,), daemon=True).start()


def _look(window: "MainFrame") -> None:
    update = updating.look_for_update(
        config.APP_VERSION, include_betas=window.settings["include_beta_updates"]
    )
    if update and update.version != window.settings["dismissed_update_version"]:
        wx.CallAfter(_offer, window, update)


def _offer(window: "MainFrame", update: Update) -> None:
    dialog = UpdateDialog(window, update)
    answer = dialog.ShowModal()
    if dialog.dismissed():
        window.settings["dismissed_update_version"] = update.version
        app_settings.save(window.settings)
    asset, kind = dialog.asset, dialog.kind
    dialog.Destroy()
    if answer == wx.ID_YES:
        webbrowser.open(update.url)
    elif answer == wx.ID_OK and asset:
        _install(window, update, asset, kind)


def _install(window: "MainFrame", update: Update, asset: Asset, kind: Kind) -> None:
    """Installing closes the app, so not while a book is being read."""
    if jobs.registry.is_busy():
        title = jobs.registry.current_title() or tr("library-a-book")
        tell(
            window,
            tr("update-still-being-processed-update", current_title=title),
            tr("update-update"),
        )
        return
    UpdateDownloadWindow(window, update, asset, kind).Show()
