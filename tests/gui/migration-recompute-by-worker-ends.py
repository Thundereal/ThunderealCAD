"""The migration recompute made by a worker ends as the one made in process.

docs/WorkerProcess.md sec 92, the user 2026-12-08 on scanner.FCStd: the
prompt's Yes handed the recompute to a worker, a drawing's projection ended
in this process meanwhile and wrote its result, the worker's job was dropped
for it ("the design changed") and 233 objects stayed marked, none depending
on the one object that fails.

A document that comes back wanting the migration (a box whose shape has no
element names, a cut naming elements by counted ids), with one object that
fails and one reading it. Opened four times, the prompt answered Yes by a
timer:
  - workers off: the reference -- what stays touched, what is in error, the
    "Recompute error" box;
  - by a worker, nothing written under the job: the same;
  - by a worker, one object recomputed alone in this process under the job
    (its own output written): not dropped, the same end;
  - by a worker, a value the program keeps by itself written under the job
    (no undo step): dropped, handed over again without asking, the same end;
  - by a worker, an edit of the user's under the job: dropped, taken up again
    with the edit in it, the same end, the error box once (register 1268).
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
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")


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


class Boxes:
    """Answers Yes to the migration prompt, and notes and closes the
    "Recompute error" box"""

    def __init__(self):
        self.asked = False
        self.errors = 0
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(100)

    def look(self):
        for w in QtWidgets.QApplication.topLevelWidgets():
            if not isinstance(w, QtWidgets.QMessageBox) or not w.isVisible():
                continue
            if "migration" in w.text():
                self.asked = True
                w.button(QtWidgets.QMessageBox.Yes).click()
                return
            if "Failed to recompute" in w.text():
                self.errors += 1
                w.close()
                return

    def stop(self):
        self.timer.stop()


def make(path):
    PARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("Migrating")
    finally:
        PARAM.RemBool("ContentStringIds")
    box = doc.addObject("Part::Box", "Box")
    a = doc.addObject("Part::Box", "A")
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = FreeCAD.Vector(5, 5, 5)
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base = a
    cut.Tool = b
    failing = doc.addObject("App::FeatureTest", "Failing")
    after = doc.addObject("App::FeatureTest", "After")
    after.Link = failing
    doc.recompute()
    box.Shape = Part.makeBox(10, 10, 10)
    for obj in doc.Objects:
        obj.purgeTouched()
    # Saved touched, to fail when the recompute reaches it
    failing.ExceptionType = 2
    # in the standard format, as the older file it stands for: such a one has
    # things put in after its open that no save keeps (register 1266)
    doc.SaveSchemaVersion = 4
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(20)


def state(doc):
    return {
        "touched": sorted(o.Name for o in doc.Objects if "Touched" in o.State),
        "pending": sorted(o.Name for o in doc.Objects if "MigrationPending" in o.State),
        "errors": sorted((o.Name, o.getStatusString()) for o in doc.Objects
                         if "Invalid" in o.State),
        "named": doc.getObject("Box").Shape.ElementMapSize > 0,
        "digests": doc.Hasher.ContentIds,
    }


def making(doc):
    """A drawing view still being made on its thread"""
    for obj in doc.Objects:
        ask = getattr(obj, "waitingForResult", None)
        if ask is not None and ask():
            return True
    return False


def make_drawing(path):
    """A migrating document with a drawing whose section fails its first
    making after the open (no projection stored, its plane put behind the
    box after it was made), a dimension on that section made while it was
    good, its page in a group (docs/WorkerProcess.md sec 99)"""
    td = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    td.SetBool("StoreProjectedGeometry", False)
    PARAM.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("MigratingDrawing")
    finally:
        PARAM.RemBool("ContentStringIds")
    box = doc.addObject("Part::Box", "Box")
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    group.addObject(page)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [box]
    section.SectionNormal = FreeCAD.Vector(1, 0, 0)
    section.Direction = FreeCAD.Vector(1, 0, 0)
    section.SectionOrigin = FreeCAD.Vector(5, 5, 5)
    doc.recompute()
    end = time.time() + 60
    while making(doc) and time.time() < end:
        pump(10)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(section, "Edge0")]
    page.addView(dim)
    doc.recompute()
    while making(doc) and time.time() < end:
        pump(10)
    box.Shape = Part.makeBox(10, 10, 10)
    section.SectionOrigin = FreeCAD.Vector(-5, 5, 5)
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    td.RemBool("StoreProjectedGeometry")
    pump(20)


def opened(path, under=None, seconds=120):
    """Open, Yes; `under(doc)` right after the open returns, which is under
    the worker's job; wait for the recompute and the error box"""
    boxes = Boxes()
    doc = FreeCAD.openDocument(path)
    pool = FreeCAD.workerPool(doc)
    handed = pool.recomputing()
    if under:
        under(doc)
    end = time.time() + seconds
    quiet = 0
    while time.time() < end and quiet < 20:
        pump(10)
        quiet = 0 if (pool.recomputing() or doc.Recomputing or making(doc)) else quiet + 1
    pump(50)
    boxes.stop()
    info = pool.recomputeInfo()
    got = state(doc)
    got["box"] = boxes.errors
    FreeCAD.closeDocument(doc.Name)
    pump(20)
    return boxes.asked, handed, info, got


def brief(info):
    return {k: info[k] for k in ("Started", "Applied", "Cancelled", "Failed", "Unfit", "Reason")}


def run():
    warn = PARAM.GetBool("WarnRecomputeOnRestore", True)
    try:
        PARAM.SetBool("WarnRecomputeOnRestore", True)
        path = os.path.join(OUT, "migrating.FCStd")
        make(path)

        WORKERS.SetBool("RecomputeCommand", False)
        asked, handed, info, here = opened(path)
        WORKERS.RemBool("RecomputeCommand")
        note("INFO in process: %s" % (here,))
        check("in process: the prompt came, nothing handed over", asked and not handed, brief(info))
        check("in process: only the failing object is left touched",
              here["touched"] == ["Failing"] and not here["pending"], here)
        check("in process: it is in error with its message",
              [e[0] for e in here["errors"]] == ["Failing"]
              and "Testexception" in here["errors"][0][1], here["errors"])
        check("in process: the error box is shown once", here["box"] == 1, here["box"])

        asked, handed, info, got = opened(path)
        note("INFO by a worker: %s %s" % (brief(info), got))
        check("worker: the prompt came and the recompute was handed over", asked and handed)
        check("worker: put in, not dropped",
              (info["Applied"], info["Cancelled"], info["Failed"]) == (1, 0, 0), brief(info))
        check("worker: the touched set is the one in process",
              got["touched"] == here["touched"], (got["touched"], here["touched"]))
        check("worker: ends as in process, the error box too", got == here, (got, here))

        def alone(doc):
            doc.getObject("Cut").recompute()

        asked, handed, info, got = opened(path, alone)
        note("INFO an object recomputed alone under the job: %s %s" % (brief(info), got))
        check("own output: handed over", asked and handed)
        check("own output: the job is not dropped for it",
              (info["Started"], info["Applied"], info["Cancelled"], info["Failed"]) == (1, 1, 0, 0),
              brief(info))
        check("own output: the touched set is the one in process",
              got["touched"] == here["touched"], (got["touched"], here["touched"]))
        check("own output: ends as in process", got == here, (got, here))

        def kept(doc):
            a = doc.getObject("A")
            a.setPropertyStatus("Length", "NoModify")
            a.Length = a.Length.Value + 1

        asked, handed, info, got = opened(path, kept)
        note("INFO a kept value written under the job: %s %s" % (brief(info), got))
        check("no edit: handed over", asked and handed)
        check("no edit: dropped once and handed over again",
              (info["Started"], info["Applied"], info["Cancelled"], info["Failed"]) == (2, 1, 1, 0),
              brief(info))
        check("no edit: the touched set is the one in process",
              got["touched"] == here["touched"], (got["touched"], here["touched"]))
        check("no edit: ends as in process", got == here, (got, here))

        def edited(doc):
            doc.openTransaction("Edit")
            doc.getObject("A").Length = doc.getObject("A").Length.Value + 1
            doc.commitTransaction()

        asked, handed, info, got = opened(path, edited)
        note("INFO an edit under the job: %s %s" % (brief(info), got))
        check("an edit: handed over", asked and handed)
        check("an edit: dropped once and taken up again",
              (info["Started"], info["Applied"], info["Cancelled"], info["Failed"]) == (2, 1, 1, 0),
              brief(info))
        check("an edit: ends as in process, the error box once", got == here, (got, here))

        # A drawing whose section fails its first making after the open: the
        # reference is the recompute in process with the views made inline
        # (a console's, a worker's); the worker route, its result put in
        # here, ends with the same objects touched and in error (sec 99)
        drawing = os.path.join(OUT, "migrating-drawing.FCStd")
        make_drawing(drawing)
        td = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
        WORKERS.SetBool("RecomputeCommand", False)
        td.SetBool("MakeInline", True)
        try:
            asked, handed, info, inline = opened(drawing)
        finally:
            td.RemBool("MakeInline")
            WORKERS.RemBool("RecomputeCommand")
        note("INFO drawing, in process, made inline: %s" % (inline,))
        check("drawing in process: the prompt came, nothing handed over",
              asked and not handed, brief(info))
        check("drawing in process: the section is in error",
              "Section" in [e[0] for e in inline["errors"]], inline["errors"])

        asked, handed, info, got = opened(drawing)
        note("INFO drawing, by a worker: %s %s" % (brief(info), got))
        check("drawing worker: handed over and put in",
              asked and handed and info["Applied"] >= 1 and info["Failed"] == 0, brief(info))
        check("drawing worker: the touched set is the inline one",
              got["touched"] == inline["touched"], (got["touched"], inline["touched"]))
        check("drawing worker: the objects in error are the inline ones",
              [e[0] for e in got["errors"]] == [e[0] for e in inline["errors"]],
              (got["errors"], inline["errors"]))

        # The same drawing opened with no question asked, its dimension in
        # error and not marked; then only the box changed. Its section fails
        # again in the recompute and asks the dimension there; a worker's
        # put-in asks it again as the view does, adding no mark (sec 99)
        def source_changed(by_worker):
            PARAM.SetBool("WarnRecomputeOnRestore", False)
            try:
                doc = FreeCAD.openDocument(drawing)
            finally:
                PARAM.SetBool("WarnRecomputeOnRestore", True)
            end = time.time() + 120
            while making(doc) and time.time() < end:
                pump(10)
            doc.recompute()
            while making(doc) and time.time() < end:
                pump(10)
            before = state(doc)
            doc.getObject("Box").Length = doc.getObject("Box").Length.Value + 1
            pool = FreeCAD.workerPool(doc)
            info = None
            if by_worker:
                handed = pool.recompute()
                while pool.recomputing() and time.time() < end:
                    pump(10)
                info = pool.recomputeInfo()
                if not handed:
                    note("INFO source changed: not handed over: %s" % brief(info))
            else:
                doc.recompute()
            pump(20)
            while making(doc) and time.time() < end:
                pump(10)
            pump(50)
            got = state(doc)
            FreeCAD.closeDocument(doc.Name)
            pump(20)
            return before, info, got

        td.SetBool("MakeInline", True)
        WORKERS.SetBool("RecomputeCommand", False)
        try:
            before, _, inline = source_changed(False)
        finally:
            WORKERS.RemBool("RecomputeCommand")
            td.RemBool("MakeInline")
        note("INFO source changed, inline: before %s after %s" % (before, inline))
        before, info, got = source_changed(True)
        note("INFO source changed, by a worker: before %s; %s after %s"
             % (before, info and brief(info), got))
        check("source changed: the dimension is in error and not marked before",
              "Dim" in [e[0] for e in before["errors"]] and "Dim" not in before["touched"],
              before)
        check("source changed: handed over and put in",
              info is not None and info["Applied"] >= 1 and info["Failed"] == 0,
              info and brief(info))
        check("source changed: the worker route's touched set is the inline one",
              got["touched"] == inline["touched"], (got["touched"], inline["touched"]))
        check("source changed: the objects in error are the inline ones",
              [e[0] for e in got["errors"]] == [e[0] for e in inline["errors"]],
              (got["errors"], inline["errors"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("RecomputeCommand")
        PARAM.SetBool("WarnRecomputeOnRestore", warn)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
