# SPDX-License-Identifier: LGPL-2.1-or-later
"""The typed values of the 3D sketch, with a decimal comma set by a script (register 1558).

The tools of the 3D sketch write their numbers into commands. With the comma of the locale
in them "1.25" was two numbers: no line was made, and a distance was one of another kind.
The claims are those of sketch3d-typed-values.py, which runs here as it is.
"""
import locale
import os

HERE = os.path.dirname(os.path.realpath(__file__))
OTHER = os.path.join(HERE, "sketch3d-typed-values.py")


# en_DK is the one of a Linux system that has only the English ones
COMMA = (
    "de_DE.UTF-8",
    "de_DE.utf8",
    "fr_FR.UTF-8",
    "fr_FR.utf8",
    "en_DK.UTF-8",
    "en_DK.utf8",
    "de-DE",
    "de_DE",
)


def comma():
    for name in COMMA:
        try:
            locale.setlocale(locale.LC_ALL, name)
        except locale.Error:
            continue
        if locale.localeconv()["decimal_point"] == ",":
            return True
    return False


if comma():
    with open(OTHER, encoding="utf-8") as script:
        exec(compile(script.read(), OTHER, "exec"))
else:
    from PySide import QtCore

    result = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
    with open(result, "a", encoding="utf-8") as out:
        out.write("SKIP this computer has no locale with a decimal comma\nDONE\n")
    QtCore.QTimer.singleShot(1500, QtCore.QCoreApplication.quit)
