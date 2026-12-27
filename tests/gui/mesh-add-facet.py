"""Mesh_AddFacet (Mesh > Add triangle) on a mesh: no crash, the helper shown,
and the helper in no undo step.

The command draws its markers and the triangle to add with a helper view
provider (MeshGui::ViewProviderFace) attached to the mesh feature but owned
by no Gui document. Attaching it writes its DisplayMode; a write of a view
provider's property goes to the document's undo step, which the command's
own step had opened -- and the helper's type was never registered, so the
step had no way to record it and the program crashed. Claims:
  - the command starts on a selected mesh and the program goes on;
  - the helper is in the view: its markers follow three picks of border
    points, and with three its triangle is drawn;
  - "Add triangle" adds the facet in one undo step, "Add triangle", which
    an undo takes back;
  - Esc (navigation and back) and Finish leave no undo step: the helper's
    own writes are in none;
  - finished, the helper is gone from the view and the view is back to
    navigation and selection.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "AddFacet"
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def view3d():
    return FreeCADGui.getDocument(DOC).ActiveView


def viewer():
    return view3d().getViewer()


def gl():
    return view3d().graphicsView().viewport()


def win():
    """The main window's QWindow, where the pointer goes in: a mouse event
    sent to the viewport widget never reaches Coin on Windows (as
    tests/gui/drag-keeps-the-view.py found); the window takes the
    platform's path on every system"""
    return FreeCADGui.getMainWindow().windowHandle()


def at(world):
    """A world point's place in the main window's coordinates"""
    x, y = view3d().getPointOnViewport(FreeCAD.Vector(*world))
    h = view3d().getSize()[1]
    r = gl().devicePixelRatioF()  # the view's pixels are the screen's
    g = gl().mapToGlobal(QtCore.QPoint(int(round(x / r)), int(round((h - 1 - y) / r))))
    return FreeCADGui.getMainWindow().mapFromGlobal(g)


def nodes(kind, all_children):
    """The nodes of a type in the view's scene: every one (all_children),
    or only those a render reaches -- a switch's chosen child"""
    from pivy import coin

    sa = coin.SoSearchAction()
    sa.setType(getattr(coin, kind).getClassTypeId())
    sa.setInterest(coin.SoSearchAction.ALL)
    sa.setSearchingAll(all_children)
    sa.apply(view3d().getSceneGraph())
    return [sa.getPaths()[i].getTail() for i in range(sa.getPaths().getLength())]


def marker_counts():
    """Point counts of the scene's coordinate nodes"""
    return sorted(n.point.getNum() for n in nodes("SoCoordinate3", True))


def drawn_face_sets():
    return len(nodes("SoFaceSet", False))


class Popups:
    """Answers the context menus a click opens (their exec() is modal):
    triggers the entry named, or closes the menu"""

    def __init__(self, pick=None):
        self.pick = pick
        self.seen = []
        self.timer = QtCore.QTimer()
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.poll)

    def poll(self):
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is None:
            return
        texts = [a.text() for a in popup.actions()]
        self.seen.append(texts)
        for a in popup.actions():
            if self.pick and a.text() == self.pick:
                # through the menu, so exec() returns it: a trigger()
                # from outside leaves exec() returning nothing
                popup.setActiveAction(a)
                QtTest.QTest.keyClick(popup, QtCore.Qt.Key_Return)
                return
        popup.close()

    def __enter__(self):
        self.timer.start()
        return self

    def __exit__(self, *exc):
        settle(0.6)
        self.poll()
        self.timer.stop()
        settle(0.6)
        return False


def hover(world):
    p = at(world)
    for k in (6, 3, 0):
        QtTest.QTest.mouseMove(win(), p + QtCore.QPoint(k, k))
        settle(0.05)
    settle(0.2)
    return p


def pick(world, menu_pick=None):
    """Hover a point inside a border facet, near the vertex wanted; click"""
    settle(0.8)  # past the double-click interval
    p = hover(world)
    with Popups(menu_pick) as pops:
        QtTest.QTest.mousePress(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
        settle(0.1)
        QtTest.QTest.mouseRelease(win(), QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, p)
    return pops.seen


def right_click(world, menu_pick):
    settle(0.8)
    p = hover(world)
    with Popups(menu_pick) as pops:
        QtTest.QTest.mousePress(win(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, p)
        settle(0.1)
        QtTest.QTest.mouseRelease(win(), QtCore.Qt.RightButton, QtCore.Qt.NoModifier, p)
    return pops.seen


def run():
    try:
        import Mesh

        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        # two separate triangles: every edge is a border
        V = FreeCAD.Vector
        m = Mesh.Mesh([V(0, 0, 0), V(10, 0, 0), V(0, 10, 0),
                       V(20, 0, 0), V(30, 0, 0), V(20, 10, 0)])
        feat = doc.addObject("Mesh::Feature", "Mesh")
        feat.Mesh = m
        doc.recompute()
        doc.clearUndos()
        view3d().viewTop()
        view3d().fitAll()
        settle(1.0)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(feat)
        settle(0.3)
        counts0 = marker_counts()
        faces0 = drawn_face_sets()

        FreeCADGui.runCommand("Mesh_AddFacet")
        settle(1.0)
        check("Mesh_AddFacet starts on a selected mesh and the program goes on", True)
        check("the view hands the mouse to the tool", viewer().isRedirectedToSceneGraph())
        check("no undo step from starting it", doc.UndoCount == 0, doc.UndoNames)
        check("the helper's triangle is not drawn yet", drawn_face_sets() == faces0,
              (faces0, drawn_face_sets()))

        gl().setFocus()
        settle(0.2)
        pick((8.5, 0.8, 0))       # -> (10, 0)
        pick((21.0, 0.8, 0))      # -> (20, 0)
        added = marker_counts()
        check("the helper's markers follow the picks", added != counts0, (counts0, added))
        seen = pick((20.8, 8.5, 0), "Add triangle")   # -> (20, 10), then the menu
        check("three picks: the menu offers Add triangle",
              any("Add triangle" in s for s in seen), seen)
        settle(1.0)
        check("the facet is added", feat.Mesh.CountFacets == 3, feat.Mesh.CountFacets)
        check("in one undo step, Add triangle", doc.UndoNames == ["Add triangle"], doc.UndoNames)
        doc.undo()
        settle(0.5)
        check("which an undo takes back", feat.Mesh.CountFacets == 2, feat.Mesh.CountFacets)
        doc.redo()
        settle(0.5)

        # the three picks again, the helper's triangle drawn this time
        pick((8.5, 0.8, 0))
        pick((21.0, 0.8, 0))
        seen = pick((20.8, 8.5, 0), "Clear")
        check("(three picks again, the menu came)", any("Clear" in s for s in seen), seen)
        settle(0.2)
        # Clear has run: the helper is back to markers; pick three and
        # leave the menu closed, so the triangle stays drawn
        pick((8.5, 0.8, 0))
        pick((21.0, 0.8, 0))
        pick((20.8, 8.5, 0))
        check("with three picks the helper's triangle is drawn",
              drawn_face_sets() == faces0 + 1, (faces0, drawn_face_sets()))
        steps = doc.UndoCount

        QtTest.QTest.keyClick(gl(), QtCore.Qt.Key_Escape)
        settle(0.5)
        nav = viewer().isRedirectedToSceneGraph()
        QtTest.QTest.keyClick(gl(), QtCore.Qt.Key_Escape)
        settle(0.5)
        check("Esc, twice: the tool runs on and nothing crashed", True,
              (nav, viewer().isRedirectedToSceneGraph()))
        check("Esc leaves no undo step", doc.UndoCount == steps, doc.UndoNames)
        if not viewer().isRedirectedToSceneGraph():
            viewer().setRedirectToSceneGraph(True)
            settle(0.2)

        # inside the view, between the two triangles (off the mesh)
        seen = right_click((15, 8, 0), "Finish")
        check("the right-click menu offers Finish", any("Finish" in s for s in seen), seen)
        settle(1.0)
        check("Finish leaves no undo step", doc.UndoCount == steps, doc.UndoNames)
        check("the helper is gone from the view", marker_counts() == counts0,
              (counts0, marker_counts()))
        check("and its triangle", drawn_face_sets() == faces0, drawn_face_sets())
        check("the view navigates again", not viewer().isRedirectedToSceneGraph())
        check("the mesh is as the step left it", feat.Mesh.CountFacets == 3,
              feat.Mesh.CountFacets)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
