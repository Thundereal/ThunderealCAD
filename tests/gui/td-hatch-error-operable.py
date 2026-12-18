"""A hatch of a face its view does not have is in error, keeps that error
through a worker's recompute, and stays operable while in error (register 530).

530: the view checks its hatches' faces once it has found its own; made
synchronously -- a console process -- that was before the hatch's own
recompute, which put the hatch back to Up-to-date (console:
TDTest.HatchErrorKeptTest). Here, the two GUI routes and the rule that an
error leaves the object usable.

A box seen from the front (one face, Face0), a hatch on it. Claims:
  - pointed at Face99 and recomputed here (the faces found in threads):
    the hatch is in error, naming Face99;
  - in error, it is selectable, its edit opens (the hatch task) and closes;
  - re-pointed at Face0 it is Up-to-date again (back by an undo or a redo
    is register 636: an undo out of an error leaves any object Invalid and
    untouched);
  - pointed at Face99 again and in error, Std_Delete on it removes it;
  - (637) re-pointed at Face99 and its view made again: it stays on Face99,
    in error -- what was saved of Face0 did not put it back there -- and its
    edit, opened, takes no face by name for it; the error says Face99 is
    "not in" the view, never there to be lost ("no longer" is for a face
    that was);
  - a worker's recompute (Std_Refresh, Preferences/Workers RecomputeCommand,
    the projection stored as the user's files have it), the box changed and
    the hatch pointed at Face99 in the same edit: the result is put in, and
    the hatch is in error once the view has its faces.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
DOC = "HatchError530"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def making(doc):
    return any(getattr(o, "waitingForResult", lambda: False)() for o in doc.Objects
               if hasattr(o, "waitingForResult"))


def settle(doc, seconds=60):
    end = time.time() + seconds
    pump(0.5)
    while (making(doc) or doc.Recomputing) and time.time() < end:
        pump(0.1)
    pump(1.0)


def recompute(doc):
    doc.recompute()
    settle(doc)


def in_error(h):
    return "Invalid" in h.State and "Face99" in h.getStatusString()


def fine(h):
    return "Invalid" not in h.State and "Up-to-date" in h.State


def state(h):
    return (h.State, h.getStatusString()[:90])


def close_modal():
    """a modal box left open would hang the row: closed, and said"""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        note("INFO a modal was open: %s %r" % (w.metaObject().className(), w.windowTitle()))
        w.reject()


def make(path):
    from TDTest.TechDrawTestUtilities import createPageWithSVGTemplate
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    page = createPageWithSVGTemplate(doc)
    page.Scale = 5.0
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    page.addView(view)
    recompute(doc)
    hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (view, ["Face0"])
    recompute(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(2.0)
    check("first: the hatch on Face0 is Up-to-date", fine(hatch), state(hatch))
    doc.saveAs(path)
    return doc


def here(doc):
    hatch = doc.getObject("Hatch")
    view = doc.getObject("View")
    doc.openTransaction("Face99")
    hatch.Source = (view, ["Face99"])
    doc.commitTransaction()
    recompute(doc)
    check("recomputed here: the hatch of Face99 is in error, naming it", in_error(hatch),
          state(hatch))


def operable(doc):
    hatch = doc.getObject("Hatch")
    view = doc.getObject("View")
    gdoc = FreeCADGui.getDocument(doc.Name)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Hatch")
    pump(0.3)
    picked = [o.Name for o in FreeCADGui.Selection.getSelection(doc.Name)]
    check("in error: it is selectable", picked == ["Hatch"], picked)
    FreeCADGui.Selection.clearSelection()

    QtCore.QTimer.singleShot(3000, close_modal)
    opened = gdoc.setEdit("Hatch")
    pump(1.0)
    dialog = FreeCADGui.Control.activeDialog()
    check("in error: its edit opens", bool(opened) and dialog, (opened, dialog))
    FreeCADGui.Control.closeDialog()
    gdoc.resetEdit()
    pump(1.0)
    check("in error: its edit closes", not FreeCADGui.Control.activeDialog()
          and gdoc.getInEdit() is None, (FreeCADGui.Control.activeDialog(), gdoc.getInEdit()))

    doc.openTransaction("Face0")
    hatch.Source = (view, ["Face0"])
    doc.commitTransaction()
    recompute(doc)
    check("re-pointed at Face0: Up-to-date again", fine(hatch), state(hatch))
    hatch.Source = (view, ["Face99"])
    recompute(doc)
    check("pointed at Face99 again: in error", in_error(hatch), state(hatch))

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, "Hatch")
    QtCore.QTimer.singleShot(3000, close_modal)
    FreeCADGui.runCommand("Std_Delete")
    pump(1.0)
    check("in error: Std_Delete removes it", doc.getObject("Hatch") is None,
          [o.Name for o in doc.Objects])


def repointed(path):
    """637: the user's new face kept over what was saved of the old one"""
    doc = FreeCAD.openDocument(path)
    settle(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(2.0)
    hatch = doc.getObject("Hatch")
    view = doc.getObject("View")
    gdoc = FreeCADGui.getDocument(doc.Name)
    doc.openTransaction("Face99")
    hatch.Source = (view, ["Face99"])
    doc.commitTransaction()
    note("INFO re-pointed: saved %s" % [n[:24] for n in hatch.SavedNames])
    view.touch()
    recompute(doc)
    check("re-pointed at Face99, the view made again: still on Face99",
          list(hatch.Source[1]) == ["Face99"], list(hatch.Source[1]))
    check("re-pointed at Face99, the view made again: in error, naming it", in_error(hatch),
          state(hatch))
    check("re-pointed at Face99: Face99 is not in the view, never there to be lost",
          "are not in the view" in hatch.getStatusString()
          and "no longer" not in hatch.getStatusString(), state(hatch))
    QtCore.QTimer.singleShot(4000, close_modal)
    gdoc.setEdit("Hatch")
    pump(1.5)
    check("its edit opened: no face taken by name for it", list(hatch.Source[1]) == ["Face99"],
          list(hatch.Source[1]))
    FreeCADGui.Control.closeDialog()
    gdoc.resetEdit()
    pump(1.0)
    check("its edit closed: still on Face99", list(hatch.Source[1]) == ["Face99"],
          list(hatch.Source[1]))
    name = doc.Name
    FreeCAD.closeDocument(name)


def by_worker(path):
    doc = FreeCAD.openDocument(path)
    settle(doc)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(2.0)
    hatch = doc.getObject("Hatch")
    view = doc.getObject("View")
    check("opened: the hatch on Face0 is Up-to-date", fine(hatch), state(hatch))
    box = doc.getObject("Box")
    box.Height = box.Height.Value + 1
    hatch.Source = (view, ["Face99"])
    pool = FreeCAD.workerPool(doc)
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.5)
    end = time.time() + 120
    while (pool.recomputing() or making(doc)) and time.time() < end:
        pump(0.1)
    settle(doc)
    info = pool.recomputeInfo()
    note("INFO worker: %s" % {k: info.get(k) for k in (
        "Applied", "Borrowed", "Cancelled", "Failed", "ExecutedHere", "ExecutedHereNames",
        "Reason")})
    check("a worker's recompute: put in", info.get("Applied", 0) >= 1,
          {k: info.get(k) for k in ("Applied", "Cancelled", "Failed", "Reason")})
    check("a worker's recompute: the hatch of Face99 is in error, naming it", in_error(hatch),
          state(hatch))
    check("a worker's recompute: the view is made", "Up-to-date" in view.State
          and len(view.getVisibleEdges()) >= 4, (view.State, len(view.getVisibleEdges())))
    return doc


def run():
    names = []
    try:
        TDGEN.SetBool("StoreProjectedGeometry", True)
        WORKERS.SetBool("RecomputeCommand", True)
        path = os.path.join(OUT, "hatch530.FCStd")
        doc = make(path)
        names.append(doc.Name)
        here(doc)
        operable(doc)
        name = doc.Name
        FreeCAD.closeDocument(name)
        names.remove(name)
        repointed(path)
        doc = by_worker(path)
        names.append(doc.Name)
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        TDGEN.RemBool("StoreProjectedGeometry")
        for name in names:
            try:
                FreeCAD.closeDocument(name)
            except Exception:
                pass
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
