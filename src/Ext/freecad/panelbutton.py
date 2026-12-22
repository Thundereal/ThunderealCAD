# SPDX-License-Identifier: LGPL-2.1-or-later

"""The button a task panel's clicked() is given."""


def _number(value):
    """The number of a standard button, however it is given; None for
    anything else, another enumeration's member too."""
    if isinstance(value, int):
        return int(value)
    if type(value).__name__ in ("StandardButton", "StandardButtons"):
        return value.value if hasattr(value, "value") else int(value)
    return None


class PanelButton(int):
    """A standard button that is equal to PySide's member and to its number.

    Panels written in Python ask "button == QDialogButtonBox.Apply". The
    button used to be a plain number, and since PySide 6 made the buttons an
    enum.Flag no member is equal to one: Apply did nothing, in any panel that
    asks so, and said nothing (register 886). A member instead of the number
    would fail the panels that compare numbers. This is both: ==, "in", match,
    & | ^ with a member or a number, int() and StandardButton(button) work.

    What cannot work is a dict or a set with the members as its keys: a value
    has one hash, and StandardButton(button) needs the number's.
    """

    __slots__ = ()

    def __eq__(self, other):
        number = _number(other)
        return NotImplemented if number is None else int(self) == number

    def __ne__(self, other):
        number = _number(other)
        return NotImplemented if number is None else int(self) != number

    __hash__ = int.__hash__

    def __and__(self, other):
        number = _number(other)
        return NotImplemented if number is None else PanelButton(int(self) & number)

    def __or__(self, other):
        number = _number(other)
        return NotImplemented if number is None else PanelButton(int(self) | number)

    def __xor__(self, other):
        number = _number(other)
        return NotImplemented if number is None else PanelButton(int(self) ^ number)

    __rand__ = __and__
    __ror__ = __or__
    __rxor__ = __xor__
