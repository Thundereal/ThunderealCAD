"""File > Export of a mesh there is not the memory for ends with a box that
says so and names the object, by a worker and here (register 1203).

docs/WorkerProcess.md sec 127. The helpers live as in a machine with 700 MB
free, 512 of them to be left (FC_TEST_HELPER_ROOM_MB): a sphere of 10 mm at
the deviation for export of 0.002 mm takes 1 GB. Claims, with the export made
by a worker, as it comes, and here (ExportCommand off):
  - one box, "Export failed", naming the object and what to do;
  - the file that was there is as it was;
  - at a deviation of 0.05 mm the file is written, with no box.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Mesh
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
DIALOG = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
MESH = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Mesh")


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


def exportTo(path):
    """Std_Export, its file dialog answered with `path`"""
    done = []

    def answer():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QFileDialog) and w.isVisible():
                w.selectNameFilter([f for f in w.nameFilters() if "STL" in f][0])
                w.setDirectory(os.path.dirname(path))
                edit = w.findChild(QtWidgets.QLineEdit, "fileNameEdit")
                edit.setText(os.path.basename(path))
                w.accept()
                # Run once the command is back from the dialog and done
                QtCore.QTimer.singleShot(0, lambda: done.append(True))
                return
        QtCore.QTimer.singleShot(100, answer)

    QtCore.QTimer.singleShot(300, answer)
    FreeCADGui.runCommand("Std_Export")
    end = time.time() + 120
    while not done and time.time() < end:
        pump(0.05)
    return bool(done)


BOXES = []


def closeBoxes():
    """The question whether to replace the file is said yes to; any other
    message box is a failure told: noted, and closed"""
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
            yes = w.button(QtWidgets.QMessageBox.Yes)
            if yes is not None:
                yes.click()
                continue
            BOXES.append((w.windowTitle(), w.text()))
            note("message box: " + w.windowTitle() + ": " + w.text())
            w.grab().save(os.path.join(OUT, "box-%d.png" % len(BOXES)))
            w.close()


def run():
    boxes = QtCore.QTimer()
    boxes.timeout.connect(closeBoxes)
    boxes.start(200)
    os.environ["FC_TEST_HELPER_ROOM_MB"] = "700"
    RENDER.SetInt("LevelMemoryFloorMB", 512)
    DIALOG.SetBool("DontUseNativeDialog", True)
    try:
        doc = FreeCAD.newDocument("TooFine")
        # Not smaller: the mesher took 271 MB for a rod of 0.1 mm at 0.002 mm,
        # 21 MB for this one of as many triangles
        for label, shape in (("Small", Part.makeCylinder(10, 10)),
                             ("The ball", Part.makeSphere(10))):
            o = doc.addObject("Part::Feature", "F")
            o.Label, o.Shape = label, shape
        doc.recompute()
        pump(1.0)
        pool = FreeCAD.workerPool(doc)

        def export(path):
            FreeCAD.setActiveDocument(doc.Name)
            FreeCADGui.Selection.clearSelection()
            for o in doc.Objects:
                FreeCADGui.Selection.addSelection(o)
            before = len(BOXES)
            answered = exportTo(path)
            busy = pool.info()["Busy"] + pool.info()["Queued"]
            end = time.time() + 120
            while (pool.info()["Busy"] or pool.info()["Queued"]) and time.time() < end:
                pump(0.05)
            pump(1.0)
            return answered, busy, BOXES[before:]

        for where, byWorker in (("by a worker", True), ("here", False)):
            if byWorker:
                WORKERS.RemBool("ExportCommand")
            else:
                WORKERS.SetBool("ExportCommand", False)
            path = os.path.join(OUT, "%s.stl" % where.split()[-1])
            with open(path, "wb") as f:
                f.write(b"as it was")
            MESH.SetFloat("MaxDeviationExport", 0.002)
            answered, busy, said = export(path)
            check(where + ": the dialog was answered", answered)
            check("... it was made " + where, bool(busy) == byWorker, busy)
            # A message box has no title on macOS: Qt drops the one it is given
            check("... one box, that the export failed", len(said) == 1
                  and (sys.platform == "darwin" or said[0][0] == "Export failed"), said)
            words = said[0][1] if said else ""
            check("... it names the object", "'The ball'" in words, words)
            check("... and says what to do", "Not enough memory to mesh" in words
                  and "larger deviation" in words, words)
            with open(path, "rb") as f:
                check("... the file is as it was", f.read(100) == b"as it was")
            MESH.SetFloat("MaxDeviationExport", 0.05)
            answered, busy, said = export(path)
            check(where + ": with a larger deviation no box", answered and not said, said)
            facets = Mesh.Mesh(path).CountFacets if os.path.getsize(path) > 100 else 0
            check("... and the file is written", facets > 1000, facets)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        os.environ.pop("FC_TEST_HELPER_ROOM_MB", None)
        RENDER.RemInt("LevelMemoryFloorMB")
        WORKERS.RemBool("ExportCommand")
        DIALOG.RemBool("DontUseNativeDialog")
        MESH.RemFloat("MaxDeviationExport")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
