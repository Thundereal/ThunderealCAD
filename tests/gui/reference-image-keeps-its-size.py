# SPDX-License-Identifier: LGPL-2.1-or-later
"""A reference image keeps the size its user gave it, whatever file it comes out of
(register 1265).

In a standard file the picture is an entry of its own, read after the objects. By then the image
object was not marked as restoring any more, the document only, and the view took the picture for
one newly chosen: it gave the image the size its pixels make, over the saved one, and without a
word. Any standard file with an image scaled by its user was hit, opened in slices (the default).
Claims:
  1. an image of 50 x 30 mm has that size after opening, from x.FCStd and from x.TStd, in slices
     and at once, is drawn at that size, and the document is not marked as modified;
  2. so has one merged into another document, and one copied;
  3. a picture chosen for it in an open document still gives it that picture's size.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def picture(name, width, height):
    path = os.path.join(OUT, name)
    image = QtGui.QImage(width, height, QtGui.QImage.Format_RGB32)
    image.fill(QtGui.QColor(40, 120, 200))
    image.save(path)
    return path


def size(obj):
    return round(obj.XSize.Value, 3), round(obj.YSize.Value, 3)


def drawn(obj):
    box = obj.ViewObject.getBoundingBox()
    return round(box.XLength, 2), round(box.YLength, 2)


def run():
    try:
        first = picture("first.png", 200, 100)
        doc = FreeCAD.newDocument("Made")
        plane = doc.addObject("Image::ImagePlane", "Ref")
        plane.ImageFile = first
        own = size(plane)
        plane.XSize = 50
        plane.YSize = 30
        doc.recompute()
        settle()
        check("0 the instrument: the picture's own size is another", own != (50.0, 30.0), own)
        copy = doc.copyObject(plane)
        settle()
        check("2 a copy has the size", size(copy) == (50.0, 30.0), size(copy))
        doc.removeObject(copy.Name)
        for schema, name in ((4, "image.FCStd"), (5, "image.TStd")):
            doc.SaveSchemaVersion = schema
            doc.saveAs(os.path.join(OUT, name))
        FreeCAD.closeDocument(doc.Name)

        for name in ("image.FCStd", "image.TStd"):
            path = os.path.join(OUT, name)
            for slices in (True, False):
                RENDER.SetBool("ProgressiveLoad", slices)
                doc = FreeCAD.openDocument(path)
                settle(1.5)
                how = "%s opened %s" % (name, "in slices" if slices else "at once")
                check("1 %s: the size is the user's" % how, size(doc.Ref) == (50.0, 30.0),
                      size(doc.Ref))
                check("1 %s: it is drawn so" % how, drawn(doc.Ref) == (50.0, 30.0),
                      drawn(doc.Ref))
                check("1 %s: the document is not modified" % how,
                      not FreeCADGui.getDocument(doc.Name).Modified)
                FreeCAD.closeDocument(doc.Name)
            RENDER.SetBool("ProgressiveLoad", True)
            doc = FreeCAD.newDocument("Into")
            doc.mergeProject(path)
            settle(1.5)
            sizes = [size(o) for o in doc.Objects if o.isDerivedFrom("Image::ImagePlane")]
            check("2 %s merged: the size is the user's" % name, sizes == [(50.0, 30.0)], sizes)
            FreeCAD.closeDocument(doc.Name)

        doc = FreeCAD.openDocument(os.path.join(OUT, "image.FCStd"))
        settle(1.5)
        doc.Ref.ImageFile = picture("second.png", 400, 100)
        settle()
        wide = size(doc.Ref)
        check("3 a picture chosen gives its size", abs(wide[0] / wide[1] - 4) < 0.01, wide)
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        RENDER.SetBool("ProgressiveLoad", True)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
