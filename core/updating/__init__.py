"""A newer version of the app: is there one, which download fits this copy, and putting it in."""

from .applying import apply
from .copies import Kind, asset_for, kind_of_this_copy, why_not_here
from .download import download
from .releases import Asset, Update, look_for_update

__all__ = [
    "Asset",
    "Kind",
    "Update",
    "apply",
    "asset_for",
    "download",
    "kind_of_this_copy",
    "look_for_update",
    "why_not_here",
]
