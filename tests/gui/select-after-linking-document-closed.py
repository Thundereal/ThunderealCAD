"""A selection after the document that linked to it was closed.

Found by dell, 2026-12-05, a crash a user reaches with no 3D interaction:
document A with a PartDesign body (a box and a datum point in it), document
B with a link to A's body, the trees expanded, B closed, and then anything
selected in A's body: at the next update of the commands' states the program
died (SIGSEGV), in Std_LinkMake's "is there anything to link" question --
linkConvertible -> TreeWidget::getSelection -> DocumentObjectItem::getSubName
-> GeoFeatureGroupExtension::getGroupOfObject -> AuxGroup::getOwningGroupOf,
reading an object that was deleted with B.

Every step runs from a timer on the main loop, as a user's would.

Before the fix this test does not FAIL, it dies: the launcher reports the
crash and there is no DONE.

Claims:
  - before B is closed, the body in A is in the link's out list, and the
    link in the body's in list;
  - Gui.Selection.addSelection("A", "Body", "Point.") after B is closed: the
    selection holds it, the commands' states are updated (the main window's
    own update from its timer, waited for, and Std_LinkMake asked by itself)
    and the program is still there;
  - the same once more with the box, and with the selection cleared between;
  - the tree's own selection of the point's item gives the same;
  - and nothing in A names an object of B: the in lists of the body, the box
    and the point hold objects of A only (the cause: a link into a document
    without a file was not let go when its own document closed, tests/src/
    App/XLinkOwnerClosed.cpp).
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
S = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def trees():
    return [
        t
        for t in mw().findChildren(QtWidgets.QTreeWidget)
        if t.objectName() == "DocumentTreeItems" or t.metaObject().className() == "Gui::TreeWidget"
    ]


def owners(obj):
    return sorted("%s#%s" % (o.Document.Name, o.Name) for o in obj.InList)


def selected():
    return [
        "%s#%s.%s" % (s.DocumentName, s.ObjectName, ".".join(s.SubElementNames))
        for s in FreeCADGui.Selection.getSelectionEx("*", 0)
    ]


def make():
    a = FreeCAD.newDocument("A")
    body = a.addObject("PartDesign::Body", "Body")
    body.newObject("PartDesign::AdditiveBox", "Box")
    body.newObject("PartDesign::Point", "Point")
    a.recompute()
    b = FreeCAD.newDocument("B")
    link = b.addObject("App::Link", "Link")
    link.LinkedObject = body
    b.recompute()
    pump()
    check(
        "before the close, the body is what the link links",
        link.LinkedObject == body and "B#Link" in owners(body),
        owners(body),
    )


def expand():
    found = trees()
    note("INFO trees found: %d" % len(found))
    for tree in found:
        tree.expandAll()
    pump()
    FreeCADGui.Selection.clearSelection()
    pump()


def close_b():
    FreeCAD.closeDocument("B")
    pump()
    check("B is closed", "B" not in FreeCAD.listDocuments(), list(FreeCAD.listDocuments()))


def in_lists():
    # last: read before the fix, this is itself the crash, and the steps
    # above are the user's
    a = FreeCAD.getDocument("A")
    names = {o.Name: owners(o) for o in (a.Body, a.Box, a.Point)}
    check(
        "after the close, the in lists in A hold objects of A only",
        all(n.startswith("A#") for v in names.values() for n in v),
        names,
    )


def select(sub, what):
    def step():
        FreeCADGui.Selection.addSelection("A", "Body", sub)
        S["sel"] = selected()
        # the commands' states: the main window updates them from its timer
        # (waited for), and the one that died is asked here by itself --
        # Std_LinkMake's "is there anything to link", which asks the tree
        # for the selection
        pump(150)
        active = FreeCADGui.Command.get("Std_LinkMake").isActive()
        pump(30)
        check(
            "%s selected after the close: the selection holds it" % what,
            S["sel"] == ["A#Body.%s" % sub],
            S["sel"],
        )
        check(
            "... and the commands' states were updated, the program still there",
            True,
            "Std_LinkMake active: %s" % active,
        )

    step.__name__ = "select_" + what
    return step


def clear():
    FreeCADGui.Selection.clearSelection()
    pump(30)
    check("the selection cleared", selected() == [], selected())


def tree_select():
    FreeCADGui.Selection.clearSelection()
    pump(10)
    hit = 0
    for tree in trees():
        for item in tree.findItems("Point", QtCore.Qt.MatchRecursive | QtCore.Qt.MatchExactly, 0):
            tree.setCurrentItem(item)
            hit += 1
            break
        if hit:
            break
    pump(150)
    FreeCADGui.Command.get("Std_LinkMake").isActive()
    pump(30)
    if not hit:
        note("INFO no tree item named Point found: the tree's own selection is not claimed")
        return
    check(
        "the point's item selected in the tree: the selection holds the point",
        any(s.endswith("Point.") or s.endswith("#Point.") for s in selected()),
        selected(),
    )


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [
    make,
    expand,
    close_b,
    select("Point.", "the point"),
    clear,
    select("Box.", "the box"),
    tree_select,
    in_lists,
]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
