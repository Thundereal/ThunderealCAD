"""OK on a feature that cannot be made says where to find it again (register 1165).

The edit ends before the recompute that fails, and its panel goes with it, so the
box "Input error" is the last there is of it. A cross break on a plain box, which
is no sheet metal. Claims: the box says that the feature is in the tree and that
a double click opens it; it is there, in error; and a double click opens it.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
said = []
# macOS shows no title on a message box, and Qt gives it back empty
TITLES = ("Input error", "") if sys.platform == "darwin" else ("Input error",)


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


def close_box():
    w = QtWidgets.QApplication.activeModalWidget()
    if isinstance(w, QtWidgets.QMessageBox):
        said.append((w.windowTitle(), w.text()))
        w.close()


timer = QtCore.QTimer()
timer.timeout.connect(close_box)


def run():
    try:
        timer.start(500)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        doc = FreeCAD.newDocument("InputError")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Plate")
        box.Length, box.Width, box.Height = 60, 40, 2
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        gdoc.ActiveView.setActiveObject("pdbody", body)
        settle(0.5)
        FreeCADGui.Selection.addSelection(doc.Name, body.Name, "Plate.Face6")
        settle(0.3)
        FreeCADGui.runCommand("PartDesign_SheetMetalCrossBreak", 0)
        settle(1)
        vp = gdoc.getInEdit()
        if not check("precondition: a cross break is in edit", vp is not None):
            return
        feature = vp.Object
        del said[:]
        for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
            ok = b.button(QtWidgets.QDialogButtonBox.Ok)
            if ok is not None and ok.isVisible():
                ok.click()
                break
        settle(1.5)
        check("OK says what is wrong, and where the feature is",
              len(said) == 1 and said[0][0] in TITLES and "sheet metal" in said[0][1]
              and "in the tree" in said[0][1] and "double click" in said[0][1], said)
        check("it is there, in error", feature in body.Group and not feature.isValid(),
              feature.State)
        if gdoc.getInEdit() is None:
            feature.ViewObject.doubleClicked()
            settle(1)
        vp = gdoc.getInEdit()
        check("a double click opens it", vp is not None and vp.Object == feature
              and FreeCADGui.Control.activeDialog())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
