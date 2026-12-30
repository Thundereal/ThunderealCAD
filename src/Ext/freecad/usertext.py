# SPDX-License-Identifier: LGPL-2.1-or-later

"""A text file that a user brings, whatever program wrote it.

    with usertext.reader(filename) as f:
        for line in f:
            ...

in place of open(filename) for a file that names no encoding of its own: a
CSV, G-code, an airfoil. Most are UTF-8. Older ones, and what Excel writes as
plain CSV, are in the code page of the Windows they come from, and as strict
UTF-8 a single umlaut stops the reading (register 1460).
"""

import io
import sys


def code_page():
    """The name of the system's old code page; cp1252 where there is none

    Not from locale: the program's own code page is UTF-8 (FreeCAD.manifest).
    """
    if sys.platform == "win32":
        import winreg

        try:
            path = r"SYSTEM\CurrentControlSet\Control\Nls\CodePage"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
                name = "cp" + winreg.QueryValueEx(key, "ACP")[0]
            "".encode(name)
        except (OSError, LookupError, TypeError):
            return "cp1252"
        if name != "cp65001":
            return name
    return "cp1252"


def reader(filename):
    """The text of the file, to be read like the file itself

    As UTF-8, a byte order mark dropped; where it is none, in the system's old
    code page; where it is not that either, as cp1252 with the letters that
    has not replaced. The ends of the lines are "\\n", as with open().
    """
    with open(filename, "rb") as f:
        data = f.read()
    for encoding in ("utf-8-sig", code_page()):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    else:
        text = data.decode("cp1252", "replace")
    return io.StringIO(text, newline=None)
