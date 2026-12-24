"""A link in a part that links to that same part (register 1080).

It cannot be made: the link links to what holds it, and the shape of the one
needs that of the other. Part.getShape() went round until the program ended.
A file written before that was refused may have one all the same.

What is done, in the 3D view and the tree of the open window:
  - a link to a part is dropped onto that part, by the calls the tree makes
    (as tests/gui/link-group-drag-out.py);
  - a file that holds such a link is opened, drawn, its tree unfolded, both
    objects asked for their bounds and their shape;
  - the link is taken out of the part, then put to another object.

Claims:
  - the drop is refused with both named, and nothing is moved;
  - the file opens, the part shows its box, the link shows nothing;
  - out of the part and recomputed, the link shows the part;
  - in the part and linked to the box, it shows the box.
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def size(obj):
    """What the object shows, in the 3D view: the length of its bounds"""
    box = obj.ViewObject.getBoundingBox()
    return round(box.XLength, 3) if box.isValid() else 0.0


def solids(obj):
    return len(Part.getShape(obj).Solids)


def unfold():
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        for _ in range(4):
            tree.expandAll()
            settle(0.1)


def make():
    doc = FreeCAD.newDocument("InItself")
    doc.UndoMode = 1
    part = doc.addObject("App::Part", "Holder")
    part.Label = "The holder"
    part.addObject(doc.addObject("Part::Box", "Box"))
    link = doc.addObject("App::Link", "Link")
    link.Label = "The link"
    doc.recompute()
    return doc, part, link


def dropped():
    doc, part, link = make()
    link.LinkedObject = part
    doc.recompute()
    settle()
    doc.openTransaction("Drop object")
    said = ""
    try:
        part.ViewObject.dropObject(link)
        doc.commitTransaction()
    except Exception as e:
        said = str(e)
        doc.abortTransaction()
    settle()
    check("the drop is refused, with both named",
          "'The holder'" in said and "'The link'" in said, said)
    check("nothing is moved", [o.Name for o in part.Group] == ["Box"] and link.LinkedObject == part,
          [o.Name for o in part.Group])
    FreeCAD.closeDocument(doc.Name)


def fileWithOne():
    """As the program before made it: the link's target is set in the file"""
    doc, part, link = make()
    link.LinkedObject = doc.Box
    part.addObject(link)
    link.Placement.Base.x = 100
    doc.recompute()
    settle()
    path = os.path.join(OUT, "InItselfFile")
    os.makedirs(path, exist_ok=True)
    doc.saveCopy(path, False)
    FreeCAD.closeDocument(doc.Name)
    name = os.path.join(path, "Link.xml")
    with open(name, encoding="utf-8") as f:
        text = f.read()
    text, count = re.subn(r'(<Property name="LinkedObject"[^>]*>\s*<XLink [^>]*name=")Box"',
                          r'\g<1>Holder"', text)
    check("the case: the link in the file links to the part", count == 1, count)
    with open(name, "w", encoding="utf-8") as f:
        f.write(text)
    return path


def opened():
    doc = FreeCAD.openDocument(fileWithOne())
    settle(1.0)
    unfold()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle()
    part, link = doc.Holder, doc.Link
    check("the case: the link is in the part it links to",
          link in part.Group and link.LinkedObject == part, [o.Name for o in part.Group])
    check("the part shows its box, the link nothing", (size(part), size(link)) == (10.0, 0.0),
          (size(part), size(link)))
    check("so do their shapes", (solids(part), solids(link)) == (1, 0),
          (solids(part), solids(link)))
    link.touch()
    doc.recompute()
    settle()
    check("the link says so", not link.isValid() and "'The holder'" in link.getStatusString(),
          link.getStatusString())
    part.removeObject(link)
    link.touch()
    doc.recompute()
    unfold()
    check("out of the part it shows the part",
          link.isValid() and (size(part), size(link), solids(link)) == (10.0, 10.0, 1),
          (link.getStatusString(), size(part), size(link), solids(link)))
    link.LinkedObject = doc.Box
    part.addObject(link)
    doc.recompute()
    unfold()
    check("linked to the box and in the part, it shows the box",
          link.isValid() and size(part) > 100 and (size(link), solids(part)) == (10.0, 2),
          (link.getStatusString(), size(part), size(link), solids(part)))


def run():
    try:
        dropped()
        opened()
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
