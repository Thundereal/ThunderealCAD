"""A body's ShowInTree is the body's alone (1647).

A body hands its visual properties to its Tip, and ShowInTree went with them:
taken out of the tree, a body took its Tip's own switch off as well, and with
another feature the Tip, the body shown again came back without the first one.

  - the body taken out of the tree, it and its features are out of it;
  - its Tip keeps its own switch;
  - another feature made the Tip and the body shown again, all are back;
  - a feature taken out by its own switch stays out when the body is shown.

Run through scripts/gui-test.sh; registered in ctest by tests/gui/CMakeLists.txt.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LABELS = ("TreeBody", "One", "Two")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def in_tree():
    """the labels the trees show, each item and all above it not hidden"""
    settle()
    seen = set()

    def walk(items):
        for item in items:
            if not item.isHidden():
                if item.text(0) in LABELS:
                    seen.add(item.text(0))
                walk([item.child(i) for i in range(item.childCount())])

    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        tree.expandAll()
        settle(0.1)
        walk([tree.topLevelItem(i) for i in range(tree.topLevelItemCount())])
    return sorted(seen)


def run():
    try:
        doc = FreeCAD.newDocument("ShowInTree")
        body = doc.addObject("PartDesign::Body", "TreeBody")
        one = body.newObject("PartDesign::AdditiveCylinder", "One")
        doc.recompute()
        check("the body and its feature are in the tree", in_tree() == ["One", "TreeBody"])

        body.ViewObject.ShowInTree = False
        check("the body taken out, both are out", in_tree() == [], in_tree())
        check("its Tip keeps its own switch", one.ViewObject.ShowInTree)

        two = body.newObject("PartDesign::AdditiveSphere", "Two")
        doc.recompute()
        body.ViewObject.ShowInTree = True
        check("shown again with another Tip, all are back", in_tree() == sorted(LABELS), in_tree())

        two.ViewObject.ShowInTree = False
        body.ViewObject.ShowInTree = False
        body.ViewObject.ShowInTree = True
        check(
            "a feature out by its own switch stays out",
            not two.ViewObject.ShowInTree and in_tree() == ["One", "TreeBody"],
            in_tree(),
        )
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
