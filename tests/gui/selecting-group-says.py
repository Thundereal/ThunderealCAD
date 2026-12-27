"""'Toggle selecting group' says what it does (register 1257)

The user: "check context menu item 'Toggle selecting group'. add some tooltips to
explain what it does". It had none. A group with a Body in it, and a Body by itself,
seen from the top. What is checked:

  - the entry in the menu of a group and in that of the document has a tooltip that
    says what a click does with it on and with it off, and the menu shows tooltips;
  - what it says is so: off, a click selects the face; on for the group, a click on
    the Body in it selects all of the Body, the next the face, and the Body beside it
    is as ever; on for the document, the group is selected whole, and the other Body;
    chosen again it is off.

  scripts/gui-test.sh tests/gui/selecting-group-says.py /tmp/selecting-group-says
"""

import os
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
ENTRY = "Toggle selecting group"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def window(at, off=0):
    """The main window and the place in it of a point of the model"""
    main = Gui.getMainWindow()
    port = next(w for w in main.findChildren(QtWidgets.QWidget)
                if "View3DInventorViewer" in w.metaObject().className() and w.isVisible())
    p = QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at,
                                      port.devicePixelRatioF()))
    there = port.mapToGlobal(p + QtCore.QPoint(off, 0))
    QtGui.QCursor.setPos(there)
    return main.windowHandle(), main.mapFromGlobal(there)


def click(at):
    """A click on the point; what is selected then, from the top object"""
    QtTest.QTest.mouseMove(*window(at, 3))
    settle(0.3)
    w, p = window(at)
    QtTest.QTest.mouseMove(w, p)
    settle(0.3)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.8)
    return [(s.Object.Name, list(s.SubElementNames)) for s in Gui.Selection.getSelectionEx("", 0)]


def twice(at):
    Gui.Selection.clearSelection()
    settle(0.6)
    return click(at), click(at)


def is_face(sel, top):
    return len(sel) == 1 and sel[0][0] == top and len(sel[0][1]) == 1 and "Face" in sel[0][1][0]


def entry(label, choose=False):
    """The entry in the right-click menu of a line of the tree: its tooltip, and
    whether the menu shows tooltips"""
    t = next(t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
             if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible())
    # The document's line may have a mark after its name
    item = t.findItems(label, Qt.MatchStartsWith | Qt.MatchRecursive, 0)[0]
    t.clearSelection()
    t.setCurrentItem(item)
    t.scrollToItem(item)
    settle(0.1)
    where = t.visualItemRect(item).center()
    got = []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        act = next((a for a in menu.actions() if a.text() == ENTRY), None)
        if act is not None:
            got.append((act.toolTip(), menu.toolTipsVisible()))
        menu.close()
        if act is not None and choose:
            act.trigger()

    QtCore.QTimer.singleShot(500, look)
    QtWidgets.QApplication.sendEvent(
        t.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                              t.viewport().mapToGlobal(where)))
    settle(0.8)
    return got[0] if got else ("", False)


def says(tip):
    tip = " ".join(tip.split())
    return "On: " in tip and "Off: " in tip and "again to turn it off" in tip


def run():
    try:
        doc = App.newDocument("SelGroup")
        group = doc.addObject("App::Part", "Group")
        for name, x in (("Inside", 0), ("Alone", 30)):
            body = doc.addObject("PartDesign::Body", name)
            box = body.newObjectAt("PartDesign::AdditiveBox", name + "Box")
            box.Length = box.Width = box.Height = 10
            body.Placement.Base = V(x, 0, 0)
        group.addObject(doc.Inside)
        doc.recompute()
        Gui.ActiveDocument.ActiveView.viewTop()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)
        inside, alone = V(5, 5, 10), V(35, 5, 10)

        first, _ = twice(inside)
        check("off, a click selects the face", is_face(first, "Group"), first)

        tip, visible = entry("Group", choose=True)
        check("the entry of a group says what it does on and off", says(tip), repr(tip))
        check("and its menu shows tooltips", visible)
        check("chosen, the group is the one marked", doc.SelectingGroup == "Group.",
              doc.SelectingGroup)
        first, second = twice(inside)
        check("on for the group, a click selects all of the Body in it",
              first == [("Group", ["Inside."])], first)
        check("and the next one the face", is_face(second, "Group"), second)
        first, _ = twice(alone)
        check("a Body beside the group is as ever", is_face(first, "Alone"), first)

        tip, visible = entry(doc.Label, choose=True)
        check("the entry of the document says it too", says(tip) and visible, repr(tip))
        first, second = twice(inside)
        check("on for the document, a click selects the whole group",
              first == [("Group", [])], first)
        check("and the next one the face there", is_face(second, "Group"), second)
        first, _ = twice(alone)
        check("and the Body by itself whole", first == [("Alone", [])], first)

        entry(doc.Label, choose=True)
        first, _ = twice(inside)
        check("chosen again it is off", doc.SelectingGroup == "" and is_face(first, "Group"),
              (doc.SelectingGroup, first))
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        for name in list(App.listDocuments().keys()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
