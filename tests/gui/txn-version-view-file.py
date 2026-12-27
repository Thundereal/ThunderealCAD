"""A file a view's own property holds is in an older version of a reopened
file, whatever else in the log has its bytes (register 1280).

The transaction log keeps content once, by its hash. The file here is given
the bytes a logged shape was carried in, so that the log has them already, as
an attachment. The view's property is in GuiDocument.xml alone. State only,
no drawing is looked at. Claims, with the document's files text and binary:
  - the log carried the shape in bytes of its own (the case is the case);
  - in the reopened file's first version the view's file has those bytes;
  - and the object its first shape.
"""
import os
import tempfile
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCGROUP = "User parameter:BaseApp/Preferences/Document"

# One handle for the run, a flush per line (register 411)
_result = None


def note(msg):
    global _result
    if _result is None:
        _result = open(RESULT, "a", encoding="utf-8")
    _result.write(str(msg) + "\n")
    _result.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def carried(doc, obj, prop):
    """The bytes a logged value of `prop` was carried in"""
    doc.resolveTransactionLog()
    for row in doc.getTransactionLog():
        for op in doc.getTransactionOps(row["seq"]):
            if op["cid"] != obj.ID or op["prop"] != prop:
                continue
            for ref in (op["before"], op["after"]):
                value = doc.getTransactionValue(ref) if ref else None
                if value and value[1]:
                    return bytes(next(iter(value[1].values())))
    return b""


def contentOf(view, name):
    path = getattr(view, name, "")
    if not path or not os.path.isfile(path):
        return b""
    with open(path, "rb") as f:
        return f.read()


def case(folder, binary):
    kind = "binary" if binary else "text"
    doc = FreeCAD.newDocument("ViewFile")
    doc.PreferBinary = binary
    doc.UndoMode = 1
    doc.openTransaction("create")
    obj = doc.addObject("Part::Feature", "Given")
    obj.Shape = Part.makeBox(1, 2, 3)
    doc.recompute()
    doc.commitTransaction()
    held = carried(doc, obj, "Shape")
    check(kind + ": the log carried the shape in bytes of its own", len(held) > 0, len(held))
    source = os.path.join(folder, "same.dat")
    with open(source, "wb") as f:
        f.write(held)
    view = obj.ViewObject
    view.addProperty("App::PropertyFileIncluded", "Note")
    view.Note = source
    check(kind + ": the view holds the file", contentOf(view, "Note") == held)
    path = os.path.join(folder, kind + ".FCStd")
    doc.saveAs(path)
    with open(source, "wb") as f:
        f.write(b"other")
    view.Note = source
    doc.openTransaction("change")
    obj.Shape = Part.makeBox(4, 4, 4)
    doc.recompute()
    doc.commitTransaction()
    doc.save()
    FreeCAD.closeDocument(doc.Name)

    doc = FreeCAD.openDocument(path)
    check(kind + ": reopened as it was saved", contentOf(doc.Given.ViewObject, "Note") == b"other"
          and round(doc.Given.Shape.Volume, 6) == 64)
    first = min(v["num"] for v in doc.getTransactionVersions())
    version = doc.openTransactionVersion(first)
    got = contentOf(version.Given.ViewObject, "Note")
    check(kind + ": the first version's view has its file", got == held,
          "%d bytes of %d" % (len(got), len(held)))
    shape = version.Given.Shape
    check(kind + ": and its object its shape", not shape.isNull() and round(shape.Volume, 6) == 6,
          "null" if shape.isNull() else shape.Volume)
    FreeCAD.closeDocument(version.Name)
    FreeCAD.closeDocument(doc.Name)


def run():
    group = FreeCAD.ParamGet(DOCGROUP)
    group.SetInt("TransactionLog", 2)
    try:
        with tempfile.TemporaryDirectory(prefix="fc-view-file-", ignore_cleanup_errors=True) as at:
            for binary in (False, True):
                case(at, binary)
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    note("DONE")
    group.RemInt("TransactionLog")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
