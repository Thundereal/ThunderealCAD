"""A TechDraw view whose making fails ends failed, whichever way it was made
(docs/TechDrawErrors.md 3.5).

A box, a page, a view of the box, a section of it and a dimension on the
section. The section plane is then put behind the box, so the cut leaves
nothing. In the GUI the cut runs on a thread that ends after the section's
recompute returned success; with TechDraw's MakeInline preference, as in a
console process or a worker, it runs inside the recompute and fails it.
Claims, the same for both ways:
  - after the edit and a recompute: the section is touched and in error
    with the cut's message, the dimension and the page are due and not in
    error, the base view is untouched;
  - a second recompute leaves the same;
  - the plane put back: everything valid, nothing due;
  - failed again, saved and opened: the same state both ways, and the same
    after a recompute of the opened document;
  - threaded, the Recompute command with a worker pool: the same end.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAMES = ("View", "Section", "Dim", "Page")
BEHIND = FreeCAD.Vector(-5, 5, 5)
MIDDLE = FreeCAD.Vector(5, 5, 5)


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


def waiting(doc):
    return [o.Name for o in doc.Objects
            if hasattr(o, "waitingForResult") and o.waitingForResult()]


def settle(doc, most=90):
    """Until no view is making, and none starts for a second after"""
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(1.0)
            if not waiting(doc):
                return True
        pump(0.05)
    return False


def state(doc):
    """name -> (touched, in error, the error's text, due); `due` is asked of
    what depends on the section only: of the section itself it reads the
    property marks, which the thread's recompute purged and the inline one
    did not"""
    out = {}
    for name in NAMES:
        o = doc.getObject(name)
        invalid = "Invalid" in o.State
        out[name] = ("Touched" in o.State, invalid,
                     o.getStatusString() if invalid else "",
                     bool(o.MustExecute) if name in ("Dim", "Page") else None)
    return out


def build(name):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [box]
    section.SectionNormal = FreeCAD.Vector(1, 0, 0)
    section.Direction = FreeCAD.Vector(1, 0, 0)
    section.SectionOrigin = MIDDLE
    doc.recompute()
    settle(doc)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(section, "Edge0")]
    page.addView(dim)
    doc.recompute()
    settle(doc)
    return doc


def scenario(tag):
    """The phases' states, by phase"""
    got = {}
    doc = build("Failed" + tag)
    got["made"] = state(doc)
    got["edges"] = len(doc.Section.getVisibleEdges())

    doc.Section.SectionOrigin = BEHIND
    doc.recompute()
    settle(doc)
    got["edit"] = state(doc)
    doc.recompute()
    settle(doc)
    got["again"] = state(doc)

    doc.Section.SectionOrigin = MIDDLE
    doc.recompute()
    settle(doc)
    got["back"] = state(doc)

    doc.Section.SectionOrigin = BEHIND
    doc.recompute()
    settle(doc)
    path = os.path.join(OUT, tag + ".FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    got["opened"] = state(doc)
    doc.recompute()
    settle(doc)
    got["opened, recomputed"] = state(doc)
    FreeCAD.closeDocument(doc.Name)
    return got


def by_worker():
    """Threaded here; the Recompute command hands the document to a worker,
    which makes the views inline. None when no worker took it."""
    doc = build("FailedWorker")
    pool = FreeCAD.workerPool(doc)
    doc.Section.SectionOrigin = BEHIND
    before = pool.recomputeInfo()
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.3)
    end = time.time() + 120
    while pool.recomputing() and time.time() < end:
        pump(0.05)
    settle(doc)
    info = pool.recomputeInfo()
    got = state(doc)
    note("INFO by a worker: %s %s" % (
        {k: info.get(k) for k in ("Started", "Applied", "Cancelled", "Failed", "Unfit",
                                  "Reason")}, got))
    FreeCAD.closeDocument(doc.Name)
    return got if info["Applied"] == before["Applied"] + 1 else None


def run():
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    try:
        import Part  # noqa: F401
        import TechDraw  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        pref.SetBool("MakeInline", False)
        thread = scenario("thread")
        worker = by_worker()
        pref.SetBool("MakeInline", True)
        inline = scenario("inline")
        for tag, got in (("thread", thread), ("inline", inline)):
            for phase in ("made", "edit", "again", "back", "opened", "opened, recomputed"):
                note("INFO %s, %s: %s" % (tag, phase, got[phase]))

        quiet = {name: (False, False, "", False if name in ("Dim", "Page") else None)
                 for name in NAMES}
        for tag, got in (("threaded", thread), ("inline", inline)):
            check("%s: made, everything is valid and nothing is due" % tag,
                  got["made"] == quiet and got["edges"] > 0, (got["made"], got["edges"]))
            edit = got["edit"]
            touched, invalid, why, _due = edit["Section"]
            check("%s: the section whose cut failed is touched and in error" % tag,
                  touched and invalid, edit["Section"])
            check("... with the cut's message", "The section cut failed" in why, why)
            check("... its dimension and its page are due, and not in error",
                  all(edit[n][3] and not edit[n][1] for n in ("Dim", "Page")),
                  (edit["Dim"], edit["Page"]))
            check("... the base view is as it was", edit["View"] == quiet["View"], edit["View"])
            check("%s: a second recompute leaves the same" % tag, got["again"] == edit,
                  got["again"])
            check("%s: the plane put back, everything is valid and nothing is due" % tag,
                  got["back"] == quiet, got["back"])
            opened = got["opened"]
            check("%s: saved and opened, the section is touched and in error" % tag,
                  opened["Section"][0] and opened["Section"][1]
                  and "The section cut failed" in opened["Section"][2], opened["Section"])
        for phase in ("edit", "again", "back", "opened", "opened, recomputed"):
            check("threaded and inline end the same: %s" % phase,
                  thread[phase] == inline[phase], (thread[phase], inline[phase]))
        if worker is None:
            note("INFO no worker took the recompute: the worker's way is not claimed")
        else:
            check("made by a worker and put in, the same end", worker == inline["edit"],
                  (worker, inline["edit"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        pref.RemBool("MakeInline")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
