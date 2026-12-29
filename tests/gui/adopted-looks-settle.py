"""The looks a document read from an older file adopts are taken without
dropping the worker's migration recompute.

notes 12-10 (the user's "who cancelled my worker", 302): on dell the scanner's
migration Yes, answered while the file was still being read, handed the
recompute to a worker, and the job was dropped for a look written while it
was out ("the design changed: Binder010.ElementAppearance written").

A made older-format document: a binder created before its source, the
source box coloured. The file is then made what an older file is: no
ElementAppearance saved, and the colour mapping flags (MapFaceColor ...) on
the VIEW PROVIDERS, not the objects. Opened with the migration question
answered Yes the moment it shows (inside the read, as the user does), by a
worker:
  - the recompute is put in, not dropped (Applied 1, Cancelled 0), and no
    Reason naming an ElementAppearance;
  - no box shown but the question;
  - the read opens no undo step;
  - an ElementAppearance written outside a recompute while the job was out
    is reported (INFO) with its object, and the load's end.
And the guard on the other side, so what lets the adoption through hides no
edit: opened again the same way, a user's write (in a transaction, as the
property editor makes it) right after the open, while the job is out --
to Box.MapFaceColor, and to Box.Length -- drops the job naming it, as before.

What the runs showed (Linux, 2026-12-11, main 5d2ab3d379): the question
2.79 s, the load's end 3.29 s; Cancelled 1, "the design changed:
Box.MapFaceColor written". The writes were the progressive load's: the
default look an older object gets as it is restored
(Part::Feature::onDocumentRestored -> giveDefaultAppearance, before the Yes),
then, after it, Gui::Document::runDeferredRestoreSlice ->
ViewProviderPartExt::finishRestoring -> finishAppearance -> adoptAppearance,
which set the five flags on the object whether they differed or not and
wrote the looks it took. With the flags written only where they differ the
drop moved to "Box.ElementAppearance written", and past that to
"Binder.ForceMapColors written": each a real change of how the objects are
drawn, none a change of the design -- the worker's put-in carries the shapes
alone (Box.Shape, Binder.Shape). The fix: those writes are made under
App::WriteCause::Adoption, which neither the pool's judge nor the held
result's counts as a design change.

The first version of this test also claimed "the binder is drawn in its
source's colour" from binder.ViewObject.ShapeColor. That can never pass: a
binder draws its source's colour face by face (DiffuseColor), and its
ShapeColor is the default yellow even in the document as made. The binder's
faces are claimed in binder-keeps-face-colours-on-older-read.py.

The older file carries the looks where an older build kept them
(scanner.FCStd): ShapeColor, and DiffuseColor in its own archive entry, on
the view provider -- the box's red, the binder's own yellow, one entry. The
first fixture kept no looks at all, which no real older file is.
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


class Writes:
    """ElementAppearance written outside a recompute, by whom and when"""

    def __init__(self):
        self.seen = []
        FreeCAD.addDocumentObserver(self)

    def slotChangedObject(self, obj, prop):
        if prop != "ElementAppearance":
            return
        try:
            d = obj.Document
            if d.Recomputing or "Restore" in obj.State or "Recompute" in obj.State:
                return
            self.seen.append((obj.Name, round(time.time() - T0, 2), reading(d)))
        except Exception:
            pass

    def stop(self):
        FreeCAD.removeDocumentObserver(self)


def make(path):
    PARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("Adopting")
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
    # deflate, which zipfile reads, for the rewrite below
    doc.BlobCompression = "Deflate"
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(20)
    older(path)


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
    # them: ShapeColor, and DiffuseColor in its own archive entry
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


def edited(path, write):
    """Open, Yes during the read; `write(doc)` right after the open returns,
    while the worker has the job; wait for it all to settle"""
    boxes = Boxes()
    doc = FreeCAD.openDocument(path)
    pool = FreeCAD.workerPool(doc)
    handed = pool.recomputing()
    # the reason of a drop is there until the job is started again (1268)
    reasons = set()
    if handed:
        write(doc)
        reasons.add(pool.recomputeInfo()["Reason"])
    end = time.time() + 120
    quiet = 0
    while time.time() < end and quiet < 30:
        pump(10)
        reasons.add(pool.recomputeInfo()["Reason"])
        quiet = 0 if (pool.recomputing() or doc.Recomputing or reading(doc)) else quiet + 1
    pump(50)
    boxes.stop()
    info = pool.recomputeInfo()
    left = [o.Name for o in doc.Objects if o.MustExecute]
    FreeCAD.closeDocument(doc.Name)
    pump(20)
    return handed, info, sorted(reasons - {""}), left


def run():
    warn = PARAM.GetBool("WarnRecomputeOnRestore", True)
    writes = None
    try:
        PARAM.SetBool("WarnRecomputeOnRestore", True)
        path = os.path.join(OUT, "adopting.FCStd")
        make(path)
        writes = Writes()
        boxes = Boxes()
        doc = FreeCAD.openDocument(path)
        pool = FreeCAD.workerPool(doc)
        undo0 = doc.UndoCount
        loadEnd = None
        end = time.time() + 120
        quiet = 0
        while time.time() < end and quiet < 30:
            pump(10)
            if loadEnd is None and not reading(doc):
                loadEnd = time.time()
            quiet = 0 if (pool.recomputing() or doc.Recomputing or reading(doc)) else quiet + 1
        pump(50)
        boxes.stop()
        writes.stop()
        info = pool.recomputeInfo()
        keys = ("Started", "Applied", "Cancelled", "Failed", "Unfit", "Reason")
        brief = {k: info[k] for k in keys}
        note("INFO the question %.2f s, the load's end %s s, worker %s"
             % ((boxes.yesAt or 0) - T0, loadEnd and round(loadEnd - T0, 2), brief))
        note("INFO ElementAppearance written outside a recompute: %s" % (writes.seen,))
        check("the migration question came and was answered Yes", boxes.asked)
        check("the recompute went to a worker", info["Started"] >= 1, brief)
        check("put in, not dropped", (info["Applied"], info["Cancelled"]) == (1, 0), brief)
        check("no drop names an ElementAppearance", "ElementAppearance" not in info["Reason"],
              info["Reason"])
        check("no box shown but the question", boxes.others == [], boxes.others)
        check("the read opens no undo step", doc.UndoCount == undo0,
              (undo0, doc.UndoCount, doc.UndoNames))
        FreeCAD.closeDocument(doc.Name)
        pump(20)

        # the guard: a user's write while the job is out drops it as before
        def colour_map(d):
            box = d.getObject("Box")
            d.openTransaction("Change MapFaceColor")
            box.MapFaceColor = not box.MapFaceColor
            d.commitTransaction()

        def length(d):
            box = d.getObject("Box")
            d.openTransaction("Change Length")
            box.Length = box.Length.Value + 1
            d.commitTransaction()

        for what, write in (("Box.MapFaceColor", colour_map), ("Box.Length", length)):
            handed, info, reasons, left = edited(path, write)
            brief = {k: info[k] for k in keys}
            note("INFO a user's write to %s under the job: %s, reasons %s" % (what, brief, reasons))
            check("guard, %s: the job was out when it was written" % what, handed)
            check("guard, %s: a user's write drops the job, naming it" % what,
                  info["Cancelled"] >= 1 and any(what in r for r in reasons), (brief, reasons))
            check("guard, %s: what was asked for is made again with the write in it" % what,
                  info["Applied"] == 1 and left == [], (brief, left))
    except Exception:
        note("ABORT " + traceback.format_exc().replace(chr(10), " | "))
    finally:
        if writes is not None:
            try:
                writes.stop()
            except Exception:
                pass
        PARAM.SetBool("WarnRecomputeOnRestore", warn)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
