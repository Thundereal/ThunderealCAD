"""A file of a document's folder that another program changed (register 1097).

docs/TransactionLogJournal.md sec 38.24. A document saved as a folder reads its files
where they are, and git, or an editor, may write into them. Claims, in the window:
  - opened and looked at, the document is not marked as changed;
  - a file that got a new time only says nothing and changes nothing;
  - the picture of an image plane changed outside is met where it is used: the
    document is marked as changed and the view shows it;
  - Std_Save writes what is there, and the document opens with it again;
  - Std_Undo of an older picture whose file is another one now leaves none, Std_Redo
    brings the present one again;
  - a shape read from such a file while a command's step is open has the names of its
    faces by the first recompute after it, though the event loop turned in between.
"""
import os
import shutil
import tempfile
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCUMENT = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")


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


def picture(folder, name, color):
    path = os.path.join(folder, name + ".png")
    image = QtGui.QImage(64, 64, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(*color))
    image.save(path)
    return path


def names_after_a_step(top):
    import Part

    folder = os.path.join(top, "Names")
    os.makedirs(folder)
    doc = FreeCAD.newDocument("Names")
    doc.addObject("Part::Box", "One")
    doc.addObject("Part::Box", "Two").Placement.Base = FreeCAD.Vector(5, 5, 5)
    doc.addObject("Part::Cut", "Cut").Base = doc.One
    doc.Cut.Tool = doc.Two
    doc.recompute()
    doc.saveAs(folder)
    had = doc.Cut.Shape.ElementMap
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)
    blobs = os.path.join(folder, "blobs")
    (one,) = [n for n in os.listdir(blobs) if n.startswith("Cut.Shape.")]
    Part.makeBox(5, 5, 5).exportBrep(os.path.join(top, "other.brp"))
    shutil.copyfile(os.path.join(top, "other.brp"), os.path.join(blobs, one))
    doc = FreeCAD.openDocument(folder)
    doc.UndoMode = 1
    doc.openTransaction("Command")
    doc.One.Label = "Renamed"
    check("a shape changed outside, read with a step open: no names",
          had and doc.Cut.Shape.ElementMapSize == 0, doc.Cut.Shape.ElementMapSize)
    pump(1.0)
    doc.commitTransaction()
    doc.recompute()
    check("... the first recompute after the step brings them", doc.Cut.Shape.ElementMap == had,
          (doc.Cut.Shape.ElementMapSize, len(had)))
    FreeCAD.closeDocument(doc.Name)


def color(path):
    """The color of a picture's middle, None for no picture"""
    if not path or not os.path.isfile(path):
        return None
    image = QtGui.QImage()
    with open(path, "rb") as f:
        image.loadFromData(f.read())
    return None if image.isNull() else image.pixelColor(32, 32).getRgb()[:3]


def shown():
    """How much red, green and blue the view shows in its middle"""
    view = FreeCADGui.ActiveDocument.ActiveView
    path = os.path.join(OUT, "view.png")
    view.saveImage(path, 200, 200, "Current")
    return color_at(path)


def color_at(path):
    image = QtGui.QImage(path)
    return image.pixelColor(100, 100).getRgb()[:3]


def write(source, target):
    with open(source, "rb") as f:
        data = f.read()
    with open(target, "r+b") as f:
        f.write(data)
        f.truncate()


def opened(folder):
    doc = FreeCAD.openDocument(folder)
    FreeCADGui.ActiveDocument.ActiveView.viewTop()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(1.0)
    return doc


def run():
    mode = DOCUMENT.GetInt("TransactionLog", 2)
    top = tempfile.mkdtemp(dir=OUT)
    try:
        DOCUMENT.SetInt("TransactionLog", 2)
        red, green, blue = (picture(top, n, c) for n, c in (
            ("red", (200, 0, 0)), ("green", (0, 200, 0)), ("blue", (0, 0, 200))))
        folder = os.path.join(top, "Plane")
        os.makedirs(folder)
        doc = FreeCAD.newDocument("Plane")
        plane = doc.addObject("Image::ImagePlane", "Plane")
        plane.ImageFile = red
        plane.XSize = plane.YSize = 100
        doc.recompute()
        doc.saveAs(folder)
        FreeCAD.closeDocument(doc.Name)

        doc = opened(folder)
        gui = FreeCADGui.getDocument(doc.Name)
        at = doc.Plane.ImageFile
        check("opened: read in the folder", os.path.realpath(at).startswith(folder), at)
        check("... not marked as changed", not gui.Modified)
        os.utime(at, (1, 1))
        doc.Plane.ImageFile
        pump(0.5)
        check("a new time alone changes nothing", not gui.Modified)
        before = shown()
        write(green, at)
        check("changed outside: its color is there where it is used",
              color(doc.Plane.ImageFile) == (0, 200, 0))
        pump(1.0)
        check("... the document is marked as changed", gui.Modified)
        after = shown()
        check("... and the view shows it", before[0] > before[1] and after[1] > after[0],
              (before, after))
        FreeCADGui.runCommand("Std_Save")
        pump(1.0)
        check("saved: not marked any more", not gui.Modified)
        FreeCAD.closeDocument(doc.Name)
        doc = opened(folder)
        gui = FreeCADGui.getDocument(doc.Name)
        check("... opened again it is the one changed outside",
              color(doc.Plane.ImageFile) == (0, 200, 0))
        check("... and nothing is marked as changed", not gui.Modified)

        doc.UndoMode = 1
        at = doc.Plane.ImageFile
        doc.openTransaction("Picture")
        doc.Plane.ImageFile = blue
        doc.commitTransaction()
        doc.recompute()
        write(red, at)
        FreeCADGui.runCommand("Std_Undo")
        pump(0.5)
        check("undone to a file that is another one now: no picture",
              color(doc.Plane.ImageFile) is None, doc.Plane.ImageFile)
        FreeCADGui.runCommand("Std_Redo")
        pump(0.5)
        check("redone: the present one again", color(doc.Plane.ImageFile) == (0, 0, 200))
        FreeCAD.closeDocument(doc.Name)
        names_after_a_step(top)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        DOCUMENT.SetInt("TransactionLog", mode)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        shutil.rmtree(top, ignore_errors=True)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
