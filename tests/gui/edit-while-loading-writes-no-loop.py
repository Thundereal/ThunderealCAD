"""A sketch edited while its document still loads does not loop on its own
view property (register 562).

Found by dwin: setEdit on a sketch about a second after openDocument, the
document still loading, crashed with a stack overflow. The sketch in edit,
the load's drain restores its view provider: SectionView, on in the file,
reaches ViewProviderSketch::onChanged, whose toggleViewSection runs
TempoVis.sketchClipPlane, which writes SectionView again with the value it
has -- back to onChanged, and round. A write of the value a property already
has ends as no change, but only by the copy aboutToSetValue takes of the old
value, and it took none while the document restored.

A file of a sketch, its SectionView on, and enough boxes that its open is
still loading on the event loop's next turns, made here. Claims:
  1. the instrument: right after the open the document is still loading;
  2. setEdit on the sketch then returns, the sketch in edit;
  3. the load then finishes -- the program goes on -- the sketch's
     SectionView as the file has it, on.
Whether the edit outlives the load is noted, not claimed: an edit begun
while the document loads ends when the load restores its view provider,
SectionView or not, and that is not this report's.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
COUNT = 1500
DOC = "EditWhileLoading"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def make(path):
    V = FreeCAD.Vector
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    pts = [V(0, 0, 0), V(10, 0, 0), V(10, 10, 0), V(0, 10, 0)]
    sk.addGeometry([Part.LineSegment(pts[i], pts[(i + 1) % 4]) for i in range(4)], False)
    for i in range(COUNT):
        box = doc.addObject("Part::Box", "Box%04d" % i)
        box.Placement.Base = V(12 * (i % 50) + 30, 12 * (i // 50), 0)
    doc.recompute()
    sk.ViewObject.SectionView = True
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        path = os.path.join(OUT, "edit-while-loading.FCStd")
        make(path)

        doc = FreeCAD.openDocument(path)
        loading = doc.Loading
        check("1. the instrument: right after the open the document is still loading",
              loading is True, loading)
        note("INFO setEdit on the sketch, still loading: %s" % doc.Loading)
        gdoc = FreeCADGui.getDocument(doc.Name)
        # As a double-click on the sketch's tree item: once the load has
        # made its view provider, which can be a few turns of the event loop
        # after the open returns. Not looked up with gdoc.getObject(): that
        # finishes the load's restore of every view provider first, and the
        # edit then begins on a restored one, which is not this report's.
        start = time.time()
        while True:
            try:
                gdoc.setEdit(doc.getObject("Sketch"), 0)
                break
            except ValueError:
                if time.time() - start > 30:
                    raise
                QtWidgets.QApplication.processEvents()
                time.sleep(0.005)
        note("INFO setEdit took %.2f s after the open, still loading: %s"
             % (time.time() - start, doc.Loading))
        edited = gdoc.getInEdit()
        check("2. setEdit on the sketch while it loads returns, the sketch in edit",
              edited is not None and edited.Object.Name == "Sketch",
              edited and edited.Object.Name)
        end = time.time() + 60
        while doc.Loading and time.time() < end:
            pump(0.2)
        pump(1)
        edited = gdoc.getInEdit()
        note("INFO once loaded, in edit: %s" % (edited and edited.Object.Name))
        check("3. the load then finishes, the program going on, the sketch's SectionView on",
              not doc.Loading and doc.getObject("Sketch").ViewObject.SectionView,
              (doc.Loading, doc.getObject("Sketch").ViewObject.SectionView))
        if edited is not None:
            gdoc.resetEdit()
        pump(8)
        FreeCAD.closeDocument(doc.Name)
        pump(1)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
