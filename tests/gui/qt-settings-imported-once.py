"""What an account has in the old native Qt settings is taken over once.

The program's own values are in the parameters since 2026-12-04
(no-native-qt-settings.py). On a normal start -- no made user home -- the
first GUI start takes over what the native store still holds
(Gui::Application, importQtSettingsOnce): the date of the last cache check,
a main window layout of before the parameters held it, the download
manager's policy, size and list. Read only, and once: the marker
General/QtSettingsImported.

A normal start reads the account's own store, so this test makes one only
where the launcher has put the XDG homes into the test's folder (gui-test.sh
on Linux; elsewhere it SKIPs whole): the "native" files are then files the
test makes and seeds under a made XDG_CONFIG_HOME, and HOME is made too.

Claims, by two starts of the program in those folders:
  - the first start's parameters hold the seeded date, window geometry,
    status bar switch, download policy, size and download, and the marker;
  - the seeded files are byte for byte and by modification time as they
    were after it;
  - seeded anew with other values, a second start does not take them: the
    parameters hold the first values still.

Before the change: no such parameters.
"""
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SELF = "tests/gui/qt-settings-imported-once.py"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def source_root():
    given = list(sys.argv) + [os.environ.get("GT_SCRIPT", ""), globals().get("__file__", "")]
    for arg in given:
        if arg and arg.replace("\\", "/").endswith(SELF):
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(arg))))
            if os.path.isdir(os.path.join(root, "src", "Gui")):
                return root
    return None


def values(got):
    return {
        "LastCacheCheck": got["CacheDirectory"].get("LastCacheCheck"),
        "Geometry": got["MainWindow"].get("Geometry"),
        "StatusBar": got["MainWindow"].get("StatusBar"),
        "Policy": got["DownloadManager"].get("RemoveDownloadsPolicy"),
        "Size": got["DownloadManager"].get("Size"),
        "Url": got["Download0"].get("Url"),
        "Location": got["Download0"].get("Location"),
        "marker": got["General"].get("QtSettingsImported"),
    }


def run():
    root = source_root()
    if root is None:
        note("SKIP the one-time import | the source tree is not beside this script")
        return
    sys.path.insert(0, os.path.join(root, "tests", "gui"))
    import qt_settings_child as child

    why = child.may_start(OUT)
    if why or not child.program():
        note("SKIP the one-time import of the old Qt settings | "
             + (why or "the program is not found in the build"))
        return
    base = os.path.join(OUT, "normal")
    made = child.folders(base)
    own, plain = child.seed(made, 0)
    stamps = (child.stamp(own), child.stamp(plain))
    first = child.start(made, base)
    if "error" in first:
        check("the first start reported", False, first["error"])
        return
    want = {
        "LastCacheCheck": "2021-03-04",
        "Geometry": "31 47 801 603",
        "StatusBar": False,
        "Policy": "SuccessFullDownload",
        "Size": "411 307",
        "Url": "https://example.invalid/a0.zip",
        "Location": "/nowhere/a0.zip",
        "marker": True,
    }
    got = values(first)
    check(
        "a normal start: the parameters hold what the native store had, and the marker",
        first["made"] == "" and got == want,
        "UserHomeMade %r; %s" % (first["made"], got if got != want else "all eight as seeded"),
    )
    now = (child.stamp(own), child.stamp(plain))
    check(
        "the native files are as they were after that start",
        now == stamps,
        "%s and %s" % (own, plain) if now == stamps else "before %s, after %s" % (stamps, now),
    )
    child.seed(made, 1)
    second = child.start(made, base)
    if "error" in second:
        check("the second start reported", False, second["error"])
        return
    again = values(second)
    # the cache check of the first start has put today's date in since
    keep = {k: v for k, v in want.items() if k != "LastCacheCheck"}
    held = {k: v for k, v in again.items() if k != "LastCacheCheck"}
    check(
        "seeded anew with other values, a second start does not take them",
        held == keep and again["LastCacheCheck"] != "2021-03-05",
        "%s; LastCacheCheck %s" % (held if held != keep else "the first values still",
                                   again["LastCacheCheck"]),
    )


def after():
    try:
        run()
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, after)
