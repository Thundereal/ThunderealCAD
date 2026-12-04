"""The program writes no native Qt settings store, and a made profile does
not even read one.

Found 2026-12-04 on three platforms: what the program kept in QSettings --
the cache size check's LastCacheCheck, the download manager's list, an old
main window layout -- was in Qt's native store (the registry, a plist under
~/Library/Preferences, ~/.config/<vendor>/<name>.conf), which no made user
home moves. Test runs on a made home wrote the account's own; and
MainWindow::saveWindowSettings removed an old group there at every exit of
any run. All of it is in the parameters (user.cfg) now; what an account
still has in the native store is taken over once on a normal start
(qt-settings-imported-once.py), read only.

This script runs from the command line, before the start's cache check:
its top level is before the check, its timer after it.

Claims:
  - the run is on a made profile (Config "UserHomeMade"), and the marker of
    the one-time import is not set: a made profile does not import;
  - after a due cache check the date is today's in the parameters
    (CacheDirectory/LastCacheCheck), and the native store -- its file's
    modification time, the registry key's last write time on Windows, or
    that it is absent -- is as before the check;
  - a second start on a made home whose "native" files the test has seeded
    (only where the launcher makes the XDG homes; elsewhere SKIP): none of
    the seeded values is in its parameters, no marker, and the seeded files
    are byte for byte and by modification time as they were;
  - the guard: a QSettings is made under src (3rdParty apart) in exactly
    four places -- the two reads of the Windows version from HKLM, the
    Material module reading a card file by its path, and the one-time
    import -- and none of them is written to.

Before the change, through gui-test.sh on Linux (whose made XDG_CONFIG_HOME
is where the "native store" then is): the date is not in the parameters,
the native store's stamp changes, and the guard names the other places.
"""
import datetime
import os
import re
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VENDOR = FreeCAD.ConfigGet("ExeVendor")
NAME = FreeCAD.ConfigGet("ExeName")
SELF = "tests/gui/no-native-qt-settings.py"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def source_root():
    """The tree this script is in. Its path is in sys.argv when the program
    is given it; gui-test.cmd runs a test through scripts/gui-test-guard.py,
    which sets __file__ and GT_SCRIPT and leaves only the guard in sys.argv."""
    given = list(sys.argv) + [os.environ.get("GT_SCRIPT", ""), globals().get("__file__", "")]
    for arg in given:
        if arg and arg.replace("\\", "/").endswith(SELF):
            root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(arg))))
            if os.path.isdir(os.path.join(root, "src", "Gui")):
                return root
    return None


def native():
    """Where the native store is, and its stamp: None when it is not there.
    Asked for by format, read by its file or key -- nothing is written."""
    where = QtCore.QSettings(
        QtCore.QSettings.NativeFormat, QtCore.QSettings.UserScope, VENDOR, NAME
    ).fileName()
    if sys.platform == "win32":
        import winreg

        sub = "Software\\%s\\%s" % (VENDOR, NAME)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as key:
                written = winreg.QueryInfoKey(key)[2]
            stamp = str(
                datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=written // 10)
            )
        except FileNotFoundError:
            stamp = None
    else:
        try:
            stamp = str(datetime.datetime.fromtimestamp(os.stat(where).st_mtime))
        except OSError:
            stamp = None
    return where, stamp


# ---- before the start's cache check -------------------------------------
CACHE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/CacheDirectory")
GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
BEFORE = {}
try:
    BEFORE["made"] = FreeCAD.ConfigGet("UserHomeMade")
    BEFORE["marker"] = "QtSettingsImported" in [c[1] for c in GENERAL.GetContents() or []]
    # the check due: the period weekly, the last check long ago
    CACHE.SetInt("Period", 2)
    CACHE.SetString("LastCacheCheck", "2020-01-01")
    BEFORE["native"] = native()
except Exception:
    note("FAIL the test could not be set up | " + traceback.format_exc().replace("\n", " | "))


def second_start():
    root = source_root()
    if root is None:
        note("SKIP the second start on a made home | the source tree is not beside this script")
        return
    sys.path.insert(0, os.path.join(root, "tests", "gui"))
    import qt_settings_child as child

    why = child.may_start(OUT)
    if why or not child.program():
        note("SKIP the second start on a made home with seeded native files | "
             + (why or "the program is not found in the build"))
        return
    base = os.path.join(OUT, "second")
    made = child.folders(base)
    home = os.path.join(base, "userhome")
    os.makedirs(home, exist_ok=True)
    own, plain = child.seed(made, 0)
    stamps = (child.stamp(own), child.stamp(plain))
    got = child.start(made, base, {"FREECAD_USER_HOME": home})
    if "error" in got:
        check("a second start on a made home reported", False, got["error"])
        return
    seeded = []
    if "LastCacheCheck" in got["CacheDirectory"]:
        seeded.append("CacheDirectory/LastCacheCheck %s" % got["CacheDirectory"]["LastCacheCheck"])
    if got["DownloadManager"].get("RemoveDownloadsPolicy"):
        seeded.append("DownloadManager/RemoveDownloadsPolicy")
    if "Download0" in got["DownloadManager"]["__groups__"]:
        seeded.append("DownloadManager/Download0")
    if got["MainWindow"].get("Geometry", "").startswith("31 47"):
        seeded.append("MainWindow/Geometry")
    check(
        "a made home with seeded native files: none of their values is in its parameters",
        got["made"] == "1" and not seeded and "QtSettingsImported" not in got["General"],
        "UserHomeMade %r; seeded values found: %s; marker %s; its configuration folder %s"
        % (got["made"], seeded or "none", "QtSettingsImported" in got["General"], got["config"]),
    )
    now = (child.stamp(own), child.stamp(plain))
    check(
        "the seeded native files are as they were after that start",
        now == stamps,
        "%s and %s" % (own, plain) if now == stamps else "before %s, after %s" % (stamps, now),
    )


def guard():
    root = source_root()
    if root is None:
        note("SKIP the guard over src | the source tree is not beside this script")
        return
    allowed = {
        "src/Gui/Application.cpp": 3,  # the HKLM read; the import's two stores
        "src/Gui/Splashscreen.cpp": 1,  # the HKLM read
        "src/Mod/Material/App/MaterialConfigLoader.cpp": 1,  # a card file by its path
    }
    make = re.compile(r"\bQSettings\s+(\w+)\s*[({;]|\bQSettings\s*\(")
    made, written = {}, []
    for folder, dirs, files in os.walk(os.path.join(root, "src")):
        dirs[:] = [d for d in dirs if d not in ("3rdParty", "__pycache__")]
        for name in files:
            if not name.endswith((".cpp", ".h", ".py")):
                continue
            path = os.path.join(folder, name)
            try:
                text = open(path, encoding="utf-8", errors="replace").read()
            except OSError:
                continue
            if "QSettings" not in text:
                continue
            rel = os.path.relpath(path, root).replace("\\", "/")
            names = []
            lines = text.splitlines()
            for line in lines:
                code = line.split("#")[0] if name.endswith(".py") else line.split("//")[0]
                for match in make.finditer(code):
                    made[rel] = made.get(rel, 0) + 1
                    if match.group(1):
                        names.append(match.group(1))
            for var in names:
                write = re.compile(r"\b%s\s*\.\s*(setValue|remove|clear|sync)\s*\(" % re.escape(var))
                for number, line in enumerate(lines, 1):
                    if write.search(line.split("//")[0]):
                        written.append("%s:%d" % (rel, number))
    check(
        "a QSettings is made under src only for the HKLM reads, a material card and the import",
        made == allowed,
        "found %s" % dict(sorted(made.items())),
    )
    check("none of them is written to", not written, written or "no setValue, remove, clear or sync")


def after():
    try:
        note("INFO the configuration folder %s; the native store %s, stamp %s"
             % (FreeCAD.getUserConfigDir(), BEFORE["native"][0], BEFORE["native"][1]))
        check(
            "the run is on a made profile, and the one-time import has left no marker",
            BEFORE["made"] == "1" and not BEFORE["marker"],
            "UserHomeMade %r; QtSettingsImported present: %s" % (BEFORE["made"], BEFORE["marker"]),
        )
        got = CACHE.GetString("LastCacheCheck", "")
        today = QtCore.QDate.currentDate().toString(QtCore.Qt.ISODate)
        check(
            "after a due cache check the date in the parameters is today's",
            got == today,
            "CacheDirectory/LastCacheCheck %r; today %s" % (got, today),
        )
        now = native()
        check(
            "the native store is as before the start's cache check",
            now == BEFORE["native"],
            "before %s, after %s" % (BEFORE["native"], now),
        )
        second_start()
        guard()
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


# after delayedStartup has returned, and with it the cache check
QtCore.QTimer.singleShot(1500, after)
