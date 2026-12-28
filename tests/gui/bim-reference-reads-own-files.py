# SPDX-License-Identifier: LGPL-2.1-or-later
"""A BIM reference to a document this build wrote shows its parts and colours, .TStd and
.FCStd alike.

Register 473. A BIM reference reads the referenced document's zip itself, and knew only
the layout upstream writes: a shape in an entry the document names. This build keeps
shapes in its blob store, compressed, named by their hash, in both .FCStd and .TStd, and
a reference took only .FCStd: a reference to a .TStd was refused, and one to this
build's .FCStd found no parts. Such a document is now read through FreeCAD's own loader,
opened hidden and closed again.

The referenced document: a box with a hole cut through it (Part::Cut, its first face
red), the cutting cylinder then moved off the box and the document saved without a
recompute -- the cut touched, its saved shape still with the hole. Claims:
  - as .TStd and as .FCStd written by this build: the reference's shape is the cut as
    saved (with the hole: nothing was recomputed), its first face red, the referenced
    file not written, no document left open, the active document still this one;
  - as .FCStd written in upstream's format (schema 4), the layout read as before: the
    same shape;
  - the referenced .TStd already open: the same shape, and the document stays open,
    still touched, not marked as changed;
  - a broken .TStd, its blob store gone: no parts, and the report says the file's
    parts could not be read.
"""
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False}
RED = (1.0, 0.0, 0.0)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def report():
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


BOX = 10 * 10 * 3


def referenced(path, schema=None):
    """a box with a hole cut through it, a red first face; the cutter then moved off
    the box without a recompute"""
    doc = FreeCAD.newDocument("Referenced")
    if schema is not None:
        doc.SaveSchemaVersion = schema
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 10, 10, 3
    tool = doc.addObject("Part::Cylinder", "Tool")
    tool.Radius, tool.Height = 2, 10
    tool.Placement.Base = FreeCAD.Vector(5, 5, -2)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = box, tool
    doc.recompute()
    settle(0.5)
    mats = list(cut.ViewObject.ShapeAppearance)
    red = FreeCAD.Material()
    red.DiffuseColor = RED + (1.0,)
    mats = [red] + [mats[0]] * (len(cut.Shape.Faces) - 1)
    cut.ViewObject.ShapeAppearance = mats
    tool.Placement.Base = FreeCAD.Vector(50, 5, -2)
    doc.saveAs(path)
    name = doc.Name
    FreeCAD.closeDocument(name)
    settle(0.5)
    return path


def make_reference(host, path):
    import Arch

    before = set(FreeCAD.listDocuments())
    ref = Arch.makeReference(path, "Cut")
    host.recompute()
    settle(1.5)
    left = set(FreeCAD.listDocuments()) - before
    return ref, left


def colours(ref):
    try:
        mats = ref.Proxy.getColors(ref)
    except Exception as e:
        return "error %s" % e
    return [tuple(round(c, 2) for c in m.DiffuseColor[:3]) for m in mats]


def claims(label, host, path, written_form):
    mtime = os.path.getmtime(path)
    ref, left = make_reference(host, path)
    volume = None if ref.Shape.isNull() else round(ref.Shape.Volume, 3)
    note("INFO %s: %s, volume %s (the box alone %s), colours %s, left open %s"
         % (label, written_form, volume, BOX, colours(ref), left))
    check("%s: the reference shows the cut as saved, with its hole" % label,
          volume is not None and 0 < volume < BOX - 1, volume)
    if written_form != "upstream":
        cols = colours(ref)
        check("%s: its first face is red" % label,
              isinstance(cols, list) and cols and cols[0] == RED, cols)
    check("%s: the referenced file not written" % label, os.path.getmtime(path) == mtime)
    check("%s: no document left open" % label, not left, left)
    check("%s: the active document is still this one" % label,
          FreeCAD.ActiveDocument is not None and FreeCAD.ActiveDocument.Name == host.Name,
          FreeCAD.ActiveDocument.Name if FreeCAD.ActiveDocument else None)
    return ref


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        tstd = referenced(os.path.join(OUT, "ref.TStd"))
        # As a build of before 1220 wrote it: this program's format under that name
        fcstd = os.path.join(OUT, "ref.FCStd")
        os.replace(referenced(os.path.join(OUT, "renamed.TStd")), fcstd)
        upstream = referenced(os.path.join(OUT, "upstream.FCStd"), schema=4)
        for path in (tstd, fcstd, upstream):
            with zipfile.ZipFile(path) as z:
                xml = z.read("Document.xml").decode("utf8", "replace")
            note("INFO %s: Document.xml shape %s" % (os.path.basename(path),
                 "by hash" if '<Part ElementMap' in xml and 'hash=' in xml else "by file"))
        host = FreeCAD.newDocument("Host")
        FreeCAD.setActiveDocument(host.Name)
        claims("the .TStd", host, tstd, "this build")
        claims("this build's .FCStd", host, fcstd, "this build")
        claims("an upstream .FCStd", host, upstream, "upstream")

        # the referenced document already open
        open_doc = FreeCAD.openDocument(tstd)
        FreeCAD.setActiveDocument(host.Name)
        settle(1)
        touched = [o.Name for o in open_doc.Objects if "Touched" in o.State]
        ref, left = make_reference(host, tstd)
        volume = None if ref.Shape.isNull() else round(ref.Shape.Volume, 3)
        check("the .TStd already open: the reference shows the cut as saved",
              volume is not None and 0 < volume < BOX - 1, volume)
        check("... the document stays open", open_doc.Name in FreeCAD.listDocuments())
        now = [o.Name for o in open_doc.Objects if "Touched" in o.State]
        check("... its objects touched as they were: nothing recomputed",
              now == touched and touched, (touched, now))
        FreeCAD.closeDocument(open_doc.Name)
        FreeCAD.setActiveDocument(host.Name)

        # a broken one: its blob store gone, the shapes it names nowhere (a
        # Document.xml cut short is not used: the open crashes on it, a register
        # row of its own)
        broken = os.path.join(OUT, "broken.TStd")
        with zipfile.ZipFile(tstd) as src, zipfile.ZipFile(broken, "w") as dst:
            for info in src.infolist():
                if info.filename.startswith("blobs/") or info.compress_type not in (0, 8):
                    continue
                dst.writestr(info.filename, src.read(info.filename))
        said = len(report())
        ref, left = make_reference(host, broken)
        text = report()[said:]
        check("a broken .TStd: no parts", ref.Shape.isNull(), ref.Shape.isNull())
        check("... the report says its parts could not be read",
              "Could not read the parts of" in text and "broken.TStd" in text, text[-300:])
        check("... no document left open", not left, left)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
