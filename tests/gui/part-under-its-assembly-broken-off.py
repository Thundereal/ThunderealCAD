"""A part put into an assembly stands under it in the tree however the recompute ends
(register 1517).

What a group shows below itself is listed anew once it is out of its recompute; asked
for within one, the request is kept (group-lists-its-members-after-recompute.py). A
recompute that is broken off, as by the Stop command, leaves by another way than one
that is through, and one with a failed object in it goes to its end.

Claims, for an assembly given a part, and a later object of the same recompute that
reads what the assembly claims or lets the event loop run: when the recompute is
through, when that object fails, and when the recompute is stopped at it,
  - the part is no root of the tree;
  - its row stands under the assembly's.

Run through scripts/gui-test.sh or gui-test.cmd (isolated configuration, external
timeout).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCUMENT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
DOCUMENT.SetBool("AutoSaveEnabled", False)
DOCUMENT.SetBool("CanAbortRecompute", True)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


class Later:
    """Worked out after the group, which it links"""

    def __init__(self, obj, how, fails):
        self.how = how
        self.fails = fails
        self.waited = None
        obj.Proxy = self

    def execute(self, obj):
        group = obj.Document.getObject("Group")
        self.waited = "Touched" not in group.State
        if self.how == "read":
            group.ViewObject.claimChildren()
        else:
            # long enough for the tree to be brought up to date within it
            settle(0.6)
        if self.fails == "an error":
            raise RuntimeError("meant to fail")
        if self.fails == "broken off":
            # taken at the recompute's next step
            FreeCADGui.runCommand("Std_Stop")

    def dumps(self):
        return None

    def loads(self, state):
        return None


def rows():
    """{label of a row: label of the row it stands under} of the tree"""
    found = {}

    def walk(item, above):
        found.setdefault(item.text(0), []).append(above)
        for i in range(item.childCount()):
            walk(item.child(i), item.text(0))

    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget":
            continue
        tree.expandAll()
        settle(0.2)
        for i in range(tree.topLevelItemCount()):
            walk(tree.topLevelItem(i), None)
        break
    return found


def one(how, fails):
    name = "%s, %s" % (how, fails or "through")
    doc = FreeCAD.newDocument("Claims")
    try:
        group = doc.addObject("Assembly::AssemblyObject", "Group")
        doc.recompute()
        settle()
        later = doc.addObject("App::FeaturePython", "Later")
        proxy = Later(later, how, fails)
        later.ViewObject.Proxy = 0
        # the link orders the two and claims nothing
        later.addProperty("App::PropertyLinkGlobal", "Reads")
        later.Reads = group
        group.addObject(doc.addObject("Part::Box", "Member"))
        try:
            doc.recompute()
            ended = "through"
        except FreeCAD.Base.FreeCADAbort:
            ended = "broken off"
        settle(1.0)
        check(name + ": setup, how the recompute ended",
              ended == ("broken off" if fails == "broken off" else "through"), ended)
        check(name + ": setup, the group was done when it was asked", proxy.waited, proxy.waited)
        # the rows first: who asks for the roots may have the list made
        above = rows().get("Member")
        check(name + ": the member's row stands under the group's", above == ["Group"], above)
        roots = [o.Name for o in FreeCADGui.getDocument(doc.Name).TreeRootObjects]
        check(name + ": the member is no root", "Member" not in roots, roots)
    finally:
        FreeCAD.closeDocument(doc.Name)
        settle(0.2)


def run():
    try:
        for fails in ("", "an error", "broken off"):
            for how in ("read", "events"):
                one(how, fails)
    except Exception:
        check("the test ran", False, traceback.format_exc()[-900:])
    note("DONE")
    QtCore.QTimer.singleShot(0, QtWidgets.QApplication.instance().quit)


QtCore.QTimer.singleShot(1000, run)
