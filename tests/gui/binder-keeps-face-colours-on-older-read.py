"""A binder read from an older file keeps its source's face colours.

notes 12-11 (register 359, found while measuring 302): an older file's
binder, its view provider read before its source's, loses the colours it
maps from its source's faces. In the document as made the binder's faces
are red, its source's; after the older file is read they are the default
(DiffuseColor [(0.8, 0.8, 0.9)]) -- with workers off as well as on.

A made older-format document (the same as adopted-looks-settle.py): a
binder created before its source, the source box coloured red, so the
binder's view provider comes before its source's in GuiDocument.xml. The
file is then made what an older file is: no ElementAppearance saved, and
the colour mapping flags (MapFaceColor ...) on the VIEW PROVIDERS, not the
objects. The made file is kept in the test's output folder.

Two rows, each opened with the migration question answered Yes the moment
it shows (inside the read, as the user does):
  - workers off;
  - workers on.
In each: the binder's faces are drawn red, as in the document as made
(every DiffuseColor entry red), and the box's are still red.
And a user's edit while the job is out: Box.Length written in a
transaction, which drops the job; after the edit's own recompute the
binder's faces are its source's red, the box's red.

The older file's looks: as scanner.FCStd keeps them, on the view provider
-- ShapeColor, and DiffuseColor in its own archive entry, one entry for a
binder (its own yellow; its source's colours are mapped when drawn), the
box's red. The first fixture, copied from adopted-looks-settle.py, kept no
looks at all (ElementAppearance taken out, nothing put back on the view
providers): the box itself then came back default grey, and so did the
binder -- the "with workers off as well" of 359 was that fixture's.

What the runs showed (Linux, 2026-12-11): on main 79f076095f, before the
302 fix, workers off the binder red, the box red; workers on the box red,
the binder its own yellow, one entry -- the worker's job dropped ("the
design changed: Box.MapFaceColor written"). With the fix (d3d6625a13) all
rows pass; the edit row drops the job ("Box.Length written") and the
binder is red after the drop and after the edit's recompute.
"""
import os
import shutil
import struct
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
RED = (1.0, 0.0, 0.0)
T0 = time.time()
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
        time.sleep(0.01)


def reading(doc):
    try:
        return bool(doc.Restoring) or bool(FreeCADGui.isBuildingVisuals())
    except Exception:
        return True


class Boxes:
    """Yes to the migration question the moment it shows; the "Recompute
    error" box closed"""

    def __init__(self):
        self.asked = False
        self.yesAt = None
        self.others = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(50)

    def look(self):
        for w in QtWidgets.QApplication.topLevelWidgets():
            if not isinstance(w, QtWidgets.QMessageBox) or not w.isVisible():
                continue
            if "migration" in w.text() and not self.asked:
                self.asked = True
                self.yesAt = time.time()
                w.button(QtWidgets.QMessageBox.Yes).click()
                return
            if "migration" not in w.text():
                self.others.append(w.text()[:80])
                w.close()
                return

    def stop(self):
        self.timer.stop()


def faces(obj):
    """The colours its faces are drawn in, RGB rounded"""
    return [tuple(round(c, 3) for c in col[:3]) for col in obj.ViewObject.DiffuseColor]


def red(cols):
    return bool(cols) and all(c == RED for c in cols)


def make(path):
    PARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("BinderLooks")
    finally:
        PARAM.RemBool("ContentStringIds")
    # the binder first: its view provider is read before its source's
    binder = doc.addObject("Part::SubShapeBinder", "Binder")
    box = doc.addObject("Part::Box", "Box")
    box.ViewObject.ShapeColor = RED
    binder.Support = [(box, ("",))]
    doc.recompute()
    # a shape set outside a recompute has no element names: the file asks
    # for the migration when read again
    box.Shape = Part.makeBox(10, 10, 10)
    for obj in doc.Objects:
        obj.purgeTouched()
    pump(20)
    made = {"Binder": faces(binder), "Box": faces(box)}
    # deflate, which zipfile reads, for the rewrite below
    doc.BlobCompression = "Deflate"
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(20)
    older(path)
    return made


#: what an older file kept on the view provider, the object now: moved back
MAPS = ("MapFaceColor", "MapLineColor", "MapPointColor", "MapTransparency", "ForceMapColors")
#: the looks an older build saved on the view provider, packed RGBA (this
#: build's ProgramVersion: alpha is opacity, 0xff opaque)
OLD_LOOKS = {"Box": 0xFF0000FF, "Binder": 0xFFD700FF}


def older(path):
    """The file as one from before ElementAppearance: no ElementAppearance
    saved, and the colour mapping flags on the VIEW PROVIDER, not the object
    (scanner.FCStd: 275 MapFaceColor in GuiDocument.xml, none in
    Document.xml). Each <Properties Count="N"> holds N <Property>: an element
    moved, its counts with it."""
    import xml.etree.ElementTree as ET

    def text(root):
        return ('<?xml version="1.0" encoding="utf-8"?>\n'
                + ET.tostring(root, encoding="unicode")).encode("utf-8")

    with zipfile.ZipFile(path) as zin:
        items = [(item, zin.read(item.filename)) for item in zin.infolist()]
    files = {item.filename: data for item, data in items}
    doc = ET.fromstring(files["Document.xml"])
    moved, gone = {}, 0
    for obj in doc.iter("Object"):
        props = obj.find("Properties")
        if props is None:
            continue
        out = [p for p in props.findall("Property")
               if p.get("name") == "ElementAppearance" or p.get("name") in MAPS]
        for p in out:
            props.remove(p)
            if p.get("name") == "ElementAppearance":
                gone += 1
            else:
                p.attrib.pop("status", None)
                moved.setdefault(obj.get("name"), []).append(p)
        if out and props.get("Count") is not None:
            props.set("Count", str(int(props.get("Count")) - len(out)))
    gui = ET.fromstring(files["GuiDocument.xml"])
    put = 0
    for vp in gui.iter("ViewProvider"):
        flags = moved.get(vp.get("name"))
        props = vp.find("Properties")
        if not flags or props is None:
            continue
        for p in flags:
            props.append(p)
            put += 1
        if props.get("Count") is not None:
            props.set("Count", str(int(props.get("Count")) + len(flags)))
    # and the looks themselves on the view provider, as an older build kept
    # them (scanner.FCStd): ShapeColor, and DiffuseColor in its own archive
    # entry -- the binder's its own yellow, one entry, its source's colours
    # mapped when drawn; the box's red
    looks = 0
    for vp in gui.iter("ViewProvider"):
        name = vp.get("name")
        props = vp.find("Properties")
        if name not in OLD_LOOKS or props is None:
            continue
        colour = OLD_LOOKS[name]
        shape = ET.SubElement(props, "Property", name="ShapeColor", type="App::PropertyColor")
        ET.SubElement(shape, "PropertyColor", value=str(colour))
        entry = "%s.ViewObject.DiffuseColor.bin" % name
        diffuse = ET.SubElement(props, "Property", name="DiffuseColor",
                                type="App::PropertyColorList")
        ET.SubElement(diffuse, "ColorList", file=entry)
        files[entry] = struct.pack("<II", 1, colour)
        if props.get("Count") is not None:
            props.set("Count", str(int(props.get("Count")) + 2))
        looks += 1
    note("INFO the file made older: ElementAppearance taken out %d; colour mapping flags "
         "moved to the view providers %d of %d; looks put on the view providers %d"
         % (gone, put, sum(len(v) for v in moved.values()), looks))
    files["Document.xml"] = text(doc)
    files["GuiDocument.xml"] = text(gui)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item, _ in items:
            zout.writestr(item, files.pop(item.filename))
        for name, data in files.items():
            zout.writestr(name, data)
    shutil.move(tmp, path)


def order(path):
    """The view providers' order in the made file's GuiDocument.xml"""
    import xml.etree.ElementTree as ET

    with zipfile.ZipFile(path) as z:
        gui = ET.fromstring(z.read("GuiDocument.xml"))
    return [vp.get("name") for vp in gui.iter("ViewProvider")]


def settled(doc, pool):
    end = time.time() + 120
    quiet = 0
    while time.time() < end and quiet < 30:
        pump(10)
        quiet = 0 if (pool.recomputing() or doc.Recomputing or reading(doc)) else quiet + 1
    pump(50)


def opened(path, workers, write=None):
    """Open with workers on or off, Yes during the read; `write(doc)` right
    after the open returns, while the worker has the job; settle; the faces'
    colours, the worker's counts, the boxes shown"""
    WORKERS.SetBool("Enabled", workers)
    boxes = Boxes()
    doc = FreeCAD.openDocument(path)
    pool = FreeCAD.workerPool(doc)
    handed = pool.recomputing()
    if write is not None and handed:
        write(doc)
    settled(doc, pool)
    boxes.stop()
    info = pool.recomputeInfo()
    got = {"Binder": faces(doc.getObject("Binder")), "Box": faces(doc.getObject("Box"))}
    if write is not None:
        touched = [o.Name for o in doc.Objects if "Touched" in o.State]
        note("INFO the edit under the job: handed %s, worker %s; after the drop: binder %s, "
             "touched %s" % (handed, {k: info[k] for k in ("Applied", "Cancelled", "Reason")},
                             got["Binder"], touched))
        got["handed"] = handed
        got["dropped"] = info["Cancelled"] >= 1
        # the edit's own recompute, as the user's F5 after the edit
        doc.recompute()
        settled(doc, pool)
        got["Binder"] = faces(doc.getObject("Binder"))
        got["Box"] = faces(doc.getObject("Box"))
        got["touched"] = [o.Name for o in doc.Objects if "Touched" in o.State]
    flags = {k: getattr(doc.getObject("Binder"), k, None) for k in MAPS}
    FreeCAD.closeDocument(doc.Name)
    pump(20)
    return got, boxes, info, flags


def run():
    warn = PARAM.GetBool("WarnRecomputeOnRestore", True)
    was = WORKERS.GetBool("Enabled", True)
    try:
        PARAM.SetBool("WarnRecomputeOnRestore", True)
        path = os.path.join(OUT, "binder-looks.FCStd")
        made = make(path)
        note("INFO as made: binder %s, box %s" % (made["Binder"], made["Box"]))
        check("as made, the binder's faces are its source's red", red(made["Binder"]),
              made["Binder"])
        names = order(path)
        check("the made file has the binder's view provider before its source's",
              "Binder" in names and "Box" in names
              and names.index("Binder") < names.index("Box"), names)
        keys = ("Started", "Applied", "Cancelled", "Failed", "Reason")
        for workers in (False, True):
            row = "workers on" if workers else "workers off"
            got, boxes, info, flags = opened(path, workers)
            brief = {k: info[k] for k in keys}
            note("INFO %s: binder %s, box %s; binder flags %s; worker %s"
                 % (row, got["Binder"], got["Box"], flags, brief))
            check("%s: the migration question came and was answered Yes" % row, boxes.asked)
            check("%s: the box's faces are still red" % row, red(got["Box"]), got["Box"])
            check("%s: the binder's faces are its source's red, as made" % row,
                  red(got["Binder"]), got["Binder"])
            check("%s: no box shown but the question" % row, boxes.others == [], boxes.others)

        # a real edit while the job is out drops it; the edit's own recompute
        # must still leave the binder in its source's colours
        def length(d):
            box = d.getObject("Box")
            d.openTransaction("Change Length")
            box.Length = box.Length.Value + 1
            d.commitTransaction()

        got, boxes, info, flags = opened(path, True, length)
        note("INFO an edit under the job, after its recompute: binder %s, box %s, touched %s"
             % (got["Binder"], got["Box"], got["touched"]))
        check("an edit under the job: the job was out when it was written", got["handed"])
        check("an edit under the job: it drops the job", got["dropped"],
              {k: info[k] for k in ("Applied", "Cancelled", "Reason")})
        check("an edit under the job: after its recompute the box's faces are red",
              red(got["Box"]), got["Box"])
        check("an edit under the job: after its recompute the binder's faces are its "
              "source's red", red(got["Binder"]), got["Binder"])
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        PARAM.SetBool("WarnRecomputeOnRestore", warn)
        WORKERS.SetBool("Enabled", was)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
