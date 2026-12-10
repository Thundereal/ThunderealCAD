"""The looks a document read from an older file adopted are settled without
dropping the worker's migration recompute.

notes 12-10 (the user's "who cancelled my worker", 302): on dell the scanner's
migration Yes, answered while the file was still being read, handed the
recompute to a worker; the load then ended and ViewProviderPartExt's settle
pass (settleAdopted -> Part::Feature::updateAppearance) wrote a binder's
drawn looks, outside any recompute, while the job was out: "the design
changed: Binder010.ElementAppearance written", the job dropped, nothing put
in. What updateAppearance writes is derived output, the same the object's
recompute makes: no change to the design.

A made older-format document: a binder created before its source, the
source box coloured, so the binder's looks adopted in the read are composed
before its source's and the settle pass composes them again. The file is
then made what an older file is: no ElementAppearance saved, and the colour
mapping flags (MapFaceColor ...) on the VIEW PROVIDERS, not the objects -- a
file saved by this version carries them on the object, and adopting the
view provider's defaults over them is a change no older file makes. Opened
with the migration question answered Yes the moment it shows (inside the
read, as the user does), by a worker:
  - the recompute is put in, not dropped (Applied 1, Cancelled 0), and no
    Reason naming an ElementAppearance;
  - an ElementAppearance written outside a recompute while the job was out
    is reported (INFO) with its object, and the load's end;
  - the settle pass opens no undo step;
  - the binder is drawn in its source's colour.

The claim on every platform: "an older file answered Yes during the read:
the worker's result is applied, nothing cancelled". It FAILS FIRST on
Windows at main 5d2ab3d379: the question 9.25 s, Yes at once, the load's end
11.56 s; Cancelled 1, "the design changed: Box.MapFaceColor written" -- the
progressive load still makes view providers after the Yes, and
ViewProviderPartExt::adoptAppearance sets the Map* flags on the feature
unconditionally, the same value a Dirty write all the same; ElementAppearance
of Box and Binder written again 0.12 s after the Yes, outside a recompute;
the binder drawn (1.0, 0.84, 0.0), not its box's red. On Linux (dell) the
settle pass's Binder010.ElementAppearance dropped the user's model's job
the same way. Not registered until the fix that makes it pass.
"""
import os
import shutil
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
            if "Failed to recompute" in w.text():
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
    note("INFO the file made older: ElementAppearance taken out %d; colour mapping flags "
         "moved to the view providers %d of %d" % (gone, put, sum(len(v) for v in moved.values())))
    files["Document.xml"] = text(doc)
    files["GuiDocument.xml"] = text(gui)
    tmp = path + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item, _ in items:
            zout.writestr(item, files[item.filename])
    shutil.move(tmp, path)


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
        check("the settle pass opens no undo step", doc.UndoCount == undo0,
              (undo0, doc.UndoCount, doc.UndoNames))
        binder = doc.getObject("Binder")
        colour = tuple(round(c, 2) for c in binder.ViewObject.ShapeColor[:3])
        check("the binder is drawn in its source's colour", colour == RED, colour)
        FreeCAD.closeDocument(doc.Name)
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
