"""What the pages are made of."""

from collections.abc import Callable, Mapping

import wx


def labelled[Field: wx.Window](
    page: wx.Window, sizer: wx.Sizer, label: str, make: Callable[[wx.Window], Field]
) -> Field:
    """A field with its label, made in this order: a screen reader takes the text made just
    before a field for its name."""
    text = wx.StaticText(page, label=label)
    field = make(page)
    row = wx.BoxSizer(wx.HORIZONTAL)
    row.Add(text, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
    row.Add(field, 1, wx.EXPAND)
    sizer.Add(row, 0, wx.EXPAND | wx.ALL, 6)
    return field


def button(
    page: wx.Window,
    sizer: wx.Sizer,
    label: str,
    press: Callable[[], object],
    space: int = wx.BOTTOM,
) -> wx.Button:
    made = wx.Button(page, label=label)
    made.Bind(wx.EVT_BUTTON, lambda _event: press())
    sizer.Add(made, 0, wx.LEFT | space, 6)
    return made


class OneOf(wx.Choice):
    """A choice between values, each shown as its label."""

    def __init__(self, parent: wx.Window, labels: Mapping[str, str], value: str) -> None:
        super().__init__(parent, choices=list(labels.values()))
        self._values = list(labels)
        self.SetSelection(self._values.index(value) if value in labels else 0)

    @property
    def value(self) -> str:
        return self._values[self.GetSelection()]
