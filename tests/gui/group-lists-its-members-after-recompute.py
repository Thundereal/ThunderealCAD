# SPDX-License-Identifier: LGPL-2.1-or-later
"""What is new in a group is listed in it, whatever reads the group meanwhile (1511).

A group's view keeps the list of what it shows, and builds it anew when the
group has changed. Within a recompute that has the group in it the list can
not be built yet; asked for then, it was not built at all, and what was new in
the group stood beside it in the tree, for good. Two things ask: a reader of
the children, and the event loop, that a long recompute's progress lets run.
Claims, for a part, an assembly and a plain group, with each of the two:

  - the group's view has its new member, and the tree's roots have it not;
  - so it is without anything asking, too.

Usage: Thundereal group-lists-its-members-after-recompute.py
Env: GT_OUT (required), GT_RESULT (default GT_OUT/result.txt)
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


class Asking:
    """Asks after each object a recompute has done"""

    def __init__(self, ask):
        self.ask = ask
        self.asked = []

    def slotRecomputedObject(self, obj):
        self.asked.append(obj.Name)
        self.ask()


def claims(kind, how):
    doc = FreeCAD.newDocument("Members")
    group = doc.addObject(kind, "Holder")
    asks = {
        "nothing asks": lambda: None,
        "its children are read": lambda: group.ViewObject.claimChildren(),
        "the event loop runs": QtWidgets.QApplication.processEvents,
    }
    asking = Asking(asks[how])
    FreeCAD.addDocumentObserver(asking)
    try:
        for name in ("First", "Second"):
            group.addObject(doc.addObject("Part::Box", name))
            doc.recompute()
    finally:
        FreeCAD.removeDocumentObserver(asking)
    what = "%s, %s while it recomputes: " % (kind, how)
    check(what + "the box was recomputed", "Second" in asking.asked, asking.asked)
    # the tree first: a reader of the children has the list built
    settle(0.5)
    roots = [o.Name for o in FreeCADGui.getDocument(doc.Name).TreeRootObjects]
    check(what + "the tree has the group alone at its root", roots == ["Holder"], roots)
    held = [o.Name for o in group.ViewObject.claimChildren() if o.isDerivedFrom("Part::Box")]
    check(what + "the group lists both", held == ["First", "Second"], held)
    FreeCAD.closeDocument(doc.Name)
    settle(0.1)


def run():
    try:
        FreeCADGui.activateWorkbench("AssemblyWorkbench")
        settle(0.3)
        for kind in ("App::Part", "Assembly::AssemblyObject", "App::DocumentObjectGroup"):
            for how in ("nothing asks", "its children are read", "the event loop runs"):
                claims(kind, how)
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " / "))
    finally:
        note("DONE")
        os._exit(0)


QtCore.QTimer.singleShot(1500, run)
