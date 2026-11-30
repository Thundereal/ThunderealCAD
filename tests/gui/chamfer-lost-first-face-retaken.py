"""A chamfer whose first face on record is lost is cured by the user's OK, and by nothing less.

realthunder/FreeCAD#580 (branch chamfer-first-face-rename): a two-size
chamfer keeps the face its first size is measured on by name (_FirstFaces).
A face on record that is neither of the edge's faces is an error, not a
guess -- and the user's way out is the chamfer's panel: open, look at the
preview (the faces taken as they are now), OK.

A PartDesign box, a two-size chamfer (3 and 1) on one edge, its record
pointed at no face on purpose. Claims:
  - the recompute fails, and the error names the edge and says to edit and
    confirm the chamfer;
  - a plain recompute does not clear it: still in error, the record as it was;
  - the panel opened: the preview is the chamfer (valid), the record at one
    of the edge's faces;
  - Cancel: the error and the lost record back;
  - the panel opened again and OK: the chamfer valid, the record at one of
    the edge's faces, and a recompute after keeps both.

Runs offscreen as well.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ChamferLostFirstFace"
LOST = "no such face"

state = {"done": False}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def button(text):
    for b in mw().findChildren(QtWidgets.QPushButton):
        if b.isVisible() and b.text().replace("&", "") == text:
            return b
    return None


def in_error(obj):
    return not obj.isValid() or "Invalid" in obj.State


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = box.Height = 10
        doc.recompute()
        shape = box.Shape
        # an edge of the top, along x
        index = [i for i, e in enumerate(shape.Edges)
                 if all(abs(v.Point.z - 10.0) < 1e-7 and abs(v.Point.y) < 1e-7
                        for v in e.Vertexes)][0]
        edgeSub = "Edge%d" % (index + 1)
        edge = shape.Edges[index]
        faces = [i for i, f in enumerate(shape.Faces) if any(e.isSame(edge) for e in f.Edges)]
        names = shape.ElementReverseMap
        edgeName = names[edgeSub]
        faceNames = [names["Face%d" % (i + 1)] for i in faces]

        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        chamfer.Base = (box, [edgeSub])
        chamfer.ChamferType = "Two distances"
        chamfer.Size = 3.0
        chamfer.Size2 = 1.0
        doc.recompute()
        if not check("the chamfer is made, its first face on record",
                     chamfer.isValid() and dict(chamfer._FirstFaces).get(edgeName) in faceNames,
                     dict(chamfer._FirstFaces)):
            return

        # the dead end, made on purpose
        chamfer._FirstFaces = {edgeName: LOST}
        chamfer.touch()
        doc.recompute()
        status = chamfer.getStatusString()
        check("a lost face on record: the recompute fails", in_error(chamfer), chamfer.State)
        check("... the error names the edge and the cure",
              edgeSub in status and "edit the chamfer and confirm it" in status, status)

        chamfer.touch()
        doc.recompute()
        check("a plain recompute does not clear it",
              in_error(chamfer) and dict(chamfer._FirstFaces) == {edgeName: LOST},
              (chamfer.State, dict(chamfer._FirstFaces)))

        gdoc = FreeCADGui.getDocument(DOC)
        gdoc.setEdit(chamfer, 0)
        pump(120)
        record = dict(chamfer._FirstFaces)
        check("the panel opened: the preview is the chamfer, the faces taken as they are",
              not in_error(chamfer) and record.get(edgeName) in faceNames,
              (chamfer.State, record))

        cancel = button("Cancel")
        if not check("the panel's Cancel button", cancel is not None):
            return
        cancel.click()
        pump(150)
        doc.recompute()
        check("Cancel: the error and the lost record back",
              in_error(chamfer) and dict(chamfer._FirstFaces) == {edgeName: LOST},
              (chamfer.State, dict(chamfer._FirstFaces)))

        gdoc.setEdit(chamfer, 0)
        pump(120)
        ok = button("OK")
        if not check("the panel's OK button", ok is not None):
            return
        ok.click()
        pump(150)
        record = dict(chamfer._FirstFaces)
        check("OK: the chamfer valid, its record at one of the edge's faces",
              not in_error(chamfer) and record.get(edgeName) in faceNames,
              (chamfer.State, record))
        chamfer.touch()
        doc.recompute()
        check("... and a recompute after keeps both",
              not in_error(chamfer) and dict(chamfer._FirstFaces) == record,
              (chamfer.State, dict(chamfer._FirstFaces)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
            pump()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
