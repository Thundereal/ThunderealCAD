"""A PartDesign feature whose name is one letter is edited as any other.

Found 2026-12-26 on stage 34: a fillet named "F" on a box, its edit started from
the tree or by a script, ended the program. The path to it in its body, "F.", was
taken for one with no parent (App::SubObjectT::getParent()), so the box shown in
its place was looked for outside the body, where the 3D view has no node of it.

For the names F, A and Fillet, an edit by a double click in the tree and one by a
script. Claims: the feature is in edit, its panel up; OK ends both; the box is
shown in its place meanwhile, as for a longer name (the same picture).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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
        time.sleep(0.01)


def ok():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(QtWidgets.QDialogButtonBox.Ok)
        if b is not None and b.isVisible():
            b.click()
            settle(0.8)
            return True
    return False


def far(a, b):
    """The most two pictures differ, seen from far: a line half a pixel off is no
    difference, a shape not there is"""
    a, b = (i.scaled(60, 60, QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.SmoothTransformation)
            for i in (a, b))
    return max(abs(p - q) for x in range(60) for y in range(60)
               for p, q in zip(a.pixelColor(x, y).getRgb()[:3], b.pixelColor(x, y).getRgb()[:3]))


def edited(name, way):
    tag = "%s, by %s" % (name, way)
    note("INFO " + tag)
    doc = FreeCAD.newDocument("OneLetter")
    settle(0.3)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Plate")
    box.Length, box.Width, box.Height = 20, 20, 10
    f = body.newObject("PartDesign::Fillet", name)
    f.Base = (box, ["Edge1"])
    f.Radius = 3
    doc.recompute()
    check("%s: precondition, the feature has that name" % tag, f.Name == name, f.Name)
    gdoc = FreeCADGui.getDocument(doc.Name)
    gdoc.ActiveView.setActiveObject("pdbody", body)
    gdoc.ActiveView.viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(0.5)
    if way == "the tree":
        f.ViewObject.doubleClicked()
    else:
        gdoc.setEdit(f)
    settle(1.2)
    vp = gdoc.getInEdit()
    check("%s: it is in edit, its panel up" % tag,
          vp is not None and vp.Object == f and FreeCADGui.Control.activeDialog(),
          (vp and vp.Object.Name, FreeCADGui.Control.activeDialog()))
    path = os.path.join(OUT, "%s-%s.png" % (name, way.split()[-1]))
    gdoc.ActiveView.saveImage(path, 300, 300, "White")
    shown = QtGui.QImage(path)
    pressed = ok()
    check("%s: OK ends it" % tag, pressed and gdoc.getInEdit() is None
          and not FreeCADGui.Control.activeDialog(), (pressed, gdoc.getInEdit()))
    FreeCAD.closeDocument(doc.Name)
    settle(0.3)
    return shown


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        for way in ("the tree", "a script"):
            want = edited("Fillet", way)
            for name in ("F", "A"):
                off = far(edited(name, way), want)
                check("%s, by %s: the view shows what it does for a longer name" % (name, way),
                      off < 40, off)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
