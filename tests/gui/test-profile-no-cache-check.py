"""A GUI test's start leaves the account's own Qt settings as they were.

The cache size check (Gui::ApplicationCache::periodicCheckOfSize, from
Application::checkForPreviousCrashes at every GUI start) writes the date it
ran as LastCacheCheck into QSettings(ExeVendor, ExeName), once its period
is up. Those are Qt's native settings, which no made user home moves: the
account's own registry key on Windows, its ~/Library/Preferences plist on
macOS, ~/.config on Linux unless XDG_CONFIG_HOME is made too. A test run
with a made home wrote the real account's on Windows (11-28, 11-30) and on
macOS (12-04). The test profile (scripts/gui-test-profile.py) sets the
period to never, until the program's QSettings follow the user home.

This script runs from the command line, in MainWindow::delayedStartup's
processFiles, before checkForPreviousCrashes: what it reads at its top
level is before the start's cache check, and what it reads on a timer is
after it.

Claimed:
  - the test profile's cache check period is never (CacheDirectory/Period
    5);
  - the store of QSettings(ExeVendor, ExeName) -- the registry key's last
    write time on Windows, the file's modification time elsewhere, or that
    it is absent -- and its LastCacheCheck are the same after the start's
    cache check as before it.

Fail-before, said plainly: a write needs the check to be due, and with
the period at weekly it is due once a week on a box, from the first GUI
start after the week is up -- the moment cannot be made in a test's own
location until the settings follow the user home. Without the profile's
line this test fails on the first run of a week and passes the others.
"""
import datetime
import os
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ.get("GT_OUT", "."), "result.txt"))
VENDOR = FreeCAD.ConfigGet("ExeVendor")
NAME = FreeCAD.ConfigGet("ExeName")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def store():
    """Where QSettings(ExeVendor, ExeName) lives and its stamp: None when it
    is not there"""
    settings = QtCore.QSettings(VENDOR, NAME)
    where = settings.fileName()
    value = settings.value("LastCacheCheck")
    if sys.platform == "win32":
        import winreg

        sub = "Software\\%s\\%s" % (VENDOR, NAME)
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, sub, 0, winreg.KEY_READ) as key:
                written = winreg.QueryInfoKey(key)[2]
            stamp = str(datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=written // 10))
        except FileNotFoundError:
            stamp = None
    else:
        try:
            stamp = str(datetime.datetime.fromtimestamp(os.stat(where).st_mtime))
        except OSError:
            stamp = None
    return where, stamp, str(value)


BEFORE = store()


def after():
    try:
        cache = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/CacheDirectory")
        period = cache.GetInt("Period", 2)
        check("the test profile's cache check period is never (CacheDirectory/Period 5)",
              "Period" in cache.GetInts() and period == 5, period)
        now = store()
        note("INFO the program's Qt settings: %s; before the start's cache check: stamp %s, "
             "LastCacheCheck %s" % BEFORE)
        check("the program's Qt settings are the same after the start's cache check as before",
              now == BEFORE, "after: stamp %s, LastCacheCheck %s" % now[1:])
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


# after delayedStartup has returned, and with it the cache check
QtCore.QTimer.singleShot(1500, after)
