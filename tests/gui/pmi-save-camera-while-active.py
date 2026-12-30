"""Save current camera on a PMI view that is active in the 3D view (register 1321)

The active PMI view sets the 3D view's camera at each of its properties written: with the
3D view set to the other type of camera since, the program ended (SIGSEGV), and a new zoom
was not saved. A box, a PMI view of it, active, saved by the tree's menu:
  - turned and zoomed: it has both, and the 3D view keeps them;
  - set to a perspective camera, and back: kept too, and the program runs;
  - saved while another document is the active one: nothing of its document waits for a
    recompute, and the other is not recomputed for it (register 1497).

  scripts/gui-test.sh tests/gui/pmi-save-camera-while-active.py /tmp/pmi-save-camera
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
SLANT = App.Rotation(V(1, 0, 0), 55) * App.Rotation(V(0, 0, 1), 35)
FRONT = App.Rotation(V(1, 0, 0), 90)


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


def three(doc):
    return Gui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]


def save_camera(doc, pview, before=None):
    """The 3D view in front, "Save current camera" of the tree's menu on `pview`. With
    `before`, called as it is chosen, the document in front stays there"""
    if not before:
        Gui.getMainWindow().setActiveWindow(three(doc))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(pview)
    pump()
    tree = next(t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
                if t.isVisible())
    item = tree.findItems(pview.Label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive)[0]
    tree.scrollToItem(item)
    at = tree.visualItemRect(item).center()
    seen = []

    def answer():
        for menu in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(menu, QtWidgets.QMenu) and menu.isVisible():
                for a in menu.actions():
                    if a.objectName() == "PMISaveCamera":
                        seen.append(a.isEnabled())
                        if before:
                            before()
                        a.trigger()
                menu.close()

    QtCore.QTimer.singleShot(500, answer)
    QtWidgets.QApplication.sendEvent(
        tree.viewport(),
        QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, at, tree.viewport().mapToGlobal(at)))
    pump(20)
    Gui.Selection.clearSelection()
    return seen == [True]


def turned(doc, pview, rotation):
    three(doc).setCameraOrientation(rotation)
    pump(5)
    return save_camera(doc, pview) and pview.Camera.Rotation.isSame(rotation, 1e-5)


def height(doc):
    camera = three(doc).getCameraNode()
    if camera.getTypeId().getName().getString().startswith("Orthographic"):
        return camera.height.getValue()
    import math

    return 2 * camera.focalDistance.getValue() * math.tan(camera.heightAngle.getValue() / 2)


def near(a, b):
    return abs(a - b) <= 1e-3 * abs(b)


def box_with_views(*names):
    """A document with a box and a PMI view of each name from the top, the 3D view so"""
    import PMI

    doc = App.newDocument("SavedCamera")
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 60, 40, 20
    doc.recompute()
    three(doc).setAnimationEnabled(False)
    three(doc).setCameraType("Orthographic")
    three(doc).viewTop()
    three(doc).fitAll()
    pump()
    pviews = []
    for name in names:
        v = doc.addObject("PMI::View", name)
        PMI.getSet(box).addObject(v)
        v.Standard = "Top"
        pviews.append(v)
    doc.recompute()
    return doc, pviews


def run():
    doc, (pview,) = box_with_views("One")
    three(doc).setActiveObject("pmiview", pview)
    pump()
    check("precondition: the PMI view is active, the 3D view looks as it does",
          three(doc).getActiveObject("pmiview") == pview
          and three(doc).getCameraOrientation().isSame(App.Rotation(), 1e-5),
          three(doc).getCameraOrientation())
    three(doc).setCameraOrientation(FRONT)
    camera = three(doc).getCameraNode()
    camera.height.setValue(camera.height.getValue() * 0.4)
    want = height(doc)
    saved = save_camera(doc, pview)
    check("active, turned, zoomed and saved: it keeps the zoom",
          saved and pview.Camera.Rotation.isSame(FRONT, 1e-5)
          and near(pview.Height.Value, want), (pview.Height, want))
    check("and so does the 3D view", near(height(doc), want), (height(doc), want))
    for kind in ("Perspective", "Orthographic"):
        three(doc).setCameraType(kind)
        three(doc).setCameraOrientation(SLANT if kind == "Perspective" else FRONT)
        pump()
        want = height(doc)
        saved = save_camera(doc, pview)
        check("active, the 3D view set to %s and saved: kept, and the program runs" % kind,
              saved and pview.Perspective == (kind == "Perspective")
              and near(pview.Height.Value, want) and near(height(doc), want),
              (pview.Perspective, pview.Height, want, height(doc)))
    beside_another(doc, pview)


def beside_another(doc, pview):
    other = App.newDocument("Another")
    waits = other.addObject("Part::Box", "Waits")
    pump()
    check("another document is the active one, with something to recompute",
          App.ActiveDocument == other and "Touched" in waits.State, waits.State)
    three(doc).setCameraOrientation(SLANT)
    pump(5)
    front = []
    saved = save_camera(doc, pview, lambda: front.append(App.ActiveDocument.Name))
    check("saved from there: the PMI view has it", saved
          and pview.Camera.Rotation.isSame(SLANT, 1e-5), (saved, front))
    check("nothing of its document waits for a recompute",
          not [o.Name for o in doc.Objects if "Touched" in o.State],
          [o.Name for o in doc.Objects if "Touched" in o.State])
    check("the other one is left alone", "Touched" in waits.State, waits.State)
    App.closeDocument(other.Name)


def start(run):
    try:
        run()
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(500, QtWidgets.QApplication.quit)


if not globals().get("HELPERS_ONLY"):
    QtCore.QTimer.singleShot(1500, lambda: start(run))
