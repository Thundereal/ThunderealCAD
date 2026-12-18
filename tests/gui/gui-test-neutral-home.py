"""GT_NEUTRAL_HOME=1 puts the run's home where no path names the account
(scripts/gui-test.sh, gui-test.cmd; docs/Testing.md).

Pictures for the manual and the guides are taken through the GUI test
launchers. FreeCAD shows paths under its home in the window -- the
transaction panel's log, a file dialog -- and with the home under the output
folder, often in the account's own folders, published pictures said
/home/<account>/... (2026-12-18). Run with GT_NEUTRAL_HOME=1 (the ctest row
sets it). Claims:
  - FreeCAD's home, temporary and cache folders name neither the account
    nor the output folder;
  - nor does the transient folder of a document made in the run, the one the
    transaction panel says.
GT_KIND=leftovers (run by gui-test-neutral-home-leftovers.py, which judges
the launcher's report): the run also leaves a crash.log where FreeCAD writes
its own (<UserAppData>, MainGui.cpp) and a file in FreeCAD's temporary
folder, for the launcher to report and keep after the neutral home is gone.
"""
import getpass
import os
import re

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def names(path):
    """what in a path names the account or the output folder"""
    user = getpass.getuser().lower()
    full = os.path.normcase(os.path.realpath(path))
    parts = [p.lower() for p in re.split(r"[\\/]", full) if p]
    said = []
    if user in parts:
        said.append("the account")
    if full.startswith(os.path.normcase(os.path.realpath(OUT))):
        said.append("the output folder")
    return said


def run():
    try:
        places = {"home": App.getUserAppDataDir(), "temp": App.getTempPath(),
                  "cache": App.getUserCachePath()}
        note("INFO %s" % places)
        bad = {k: names(v) for k, v in places.items() if names(v)}
        check("the run's home, temporary and cache folders name neither the account "
              "nor the output folder", not bad, bad)
        doc = App.newDocument("NeutralHome")
        transient = doc.TransientDir
        note("INFO a document's transient folder %s" % transient)
        check("nor does a document's transient folder", not names(transient),
              names(transient))
        App.closeDocument(doc.Name)
        if os.environ.get("GT_KIND") == "leftovers":
            crash = os.path.join(App.getUserAppDataDir(), "crash.log")
            with open(crash, "w") as f:
                f.write("a crash log the run leaves on purpose (gui-test-neutral-home)\n")
            stray = os.path.join(App.getTempPath(), "stray-leftover.txt")
            with open(stray, "w") as f:
                f.write("a temporary file the run leaves on purpose\n")
            note("INFO left on purpose: %s and %s" % (crash, stray))
    except Exception as e:
        note("ABORT %r" % e)
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
