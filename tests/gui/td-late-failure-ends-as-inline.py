"""A view whose making fails after its recompute returned ends the
document's recompute as an inline failure does: the same touched set and
the same errors, however the thread and the recompute ran
(docs/TechDrawErrors.md 3.5).

A box; a group holding a page; a view of the box, a section of it and a
dimension on the section. Everything touched (as a migration's question
leaves a document), the section's plane behind the box, recomputed. Inline
the section fails inside the recompute and the document takes everything
above it out of the queue, still touched. Threaded the recompute made and
purged those before the thread's end was known -- or not, when a slow
object put the page's turn after it: the end varied with timing.
Claims:
  - a file saved without stored projections and with the plane behind,
    opened, everything touched, recomputed: threaded ends as inline does,
    three runs out of three -- the section, the dimension, the page and the
    group touched, the section and the dimension in error;
  - the same with everything touched but the dimension: inline and
    threaded alike, the dimension ends in error and NOT touched -- it was
    asked once the section had failed (makingFailed), and the recompute
    left it as it found it: untouched. What is above a failed view ends
    touched exactly where it was touched when the recompute began;
  - in session, the plane put behind and everything touched, with an object
    between the section and the page that takes 0, 0.3 and 1 s: threaded
    ends as inline does, three runs out of three, with the page and the
    group touched -- and the slow object between, which the threaded
    recompute made, touched as inline leaves it;
  - the same in session with the plane in the box, so that the making ends
    well: nothing touched and nothing in error, both ways.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
BEHIND = V(-5, 5, 5)
MIDDLE = V(5, 5, 5)
RUNS = 3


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


def settle(doc, most=60):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(1.0)
            if not waiting(doc):
                return True
        pump(0.05)
    return False


def ends(doc):
    """(touched, in error), by name"""
    return (tuple(sorted(o.Name for o in doc.Objects if "Touched" in o.State)),
            tuple(sorted(o.Name for o in doc.Objects if "Invalid" in o.State)))


class Slow:
    """Takes its time: what comes after it in the recompute comes later"""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        time.sleep(obj.Seconds)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def inline(on):
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
        "MakeInline", on)


def build(name, slow=None):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    group = doc.addObject("App::DocumentObjectGroup", "Group")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    group.addObject(page)
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [box]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = MIDDLE
    doc.recompute()
    settle(doc)
    if slow is not None:
        # after the section, before the page
        obj = doc.addObject("App::FeaturePython", "Slow")
        Slow(obj)
        obj.addProperty("App::PropertyFloat", "Seconds").Seconds = slow
        obj.addProperty("App::PropertyLink", "After").After = section
        page.addProperty("App::PropertyLink", "Wait").Wait = obj
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(section, "Edge0")]
    page.addView(dim)
    doc.recompute()
    settle(doc)
    return doc


def fail_all(doc, skip=()):
    for obj in doc.Objects:
        if obj.Name not in skip:
            obj.touch()
    doc.recompute()
    settle(doc)
    pump(1.0)
    return ends(doc)


def opened(path, on, skip=()):
    inline(on)
    doc = FreeCAD.openDocument(path)
    got = fail_all(doc, skip)
    FreeCAD.closeDocument(doc.Name)
    return got


def in_session(name, slow, on, plane=BEHIND):
    inline(False)
    doc = build(name, slow)
    inline(on)
    doc.Section.SectionOrigin = plane
    got = fail_all(doc)
    FreeCAD.closeDocument(doc.Name)
    return got


def run():
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    try:
        import Part  # noqa: F401
        import TechDraw  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        # the file: no stored projection, the plane behind, so the section's
        # first making after the open fails with nothing drawn
        inline(False)
        pref.SetBool("StoreProjectedGeometry", False)
        doc = build("LateFile")
        doc.Section.SectionOrigin = BEHIND
        path = os.path.join(OUT, "late.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        want = opened(path, True)
        note("INFO opened, inline: touched %s, in error %s" % want)
        check("opened and recomputed inline: the section, the dimension, the page and the "
              "group touched; the section and the dimension in error",
              want == (("Dim", "Group", "Page", "Section"), ("Dim", "Section")), want)
        got = [opened(path, False) for _ in range(RUNS)]
        check("... threaded ends the same, %d runs of %d" % (got.count(want), RUNS),
              got == [want] * RUNS, got)

        want = opened(path, True, ("Dim",))
        note("INFO opened, all but the dimension touched, inline: touched %s, in error %s"
             % want)
        check("opened, all but the dimension touched, inline: the dimension in error and "
              "not touched", "Dim" in want[1] and "Dim" not in want[0], want)
        got = [opened(path, False, ("Dim",)) for _ in range(RUNS)]
        check("... threaded ends the same, %d runs of %d" % (got.count(want), RUNS),
              got == [want] * RUNS, got)

        for slow in (0.0, 0.3, 1.0):
            want = in_session("LateInline", slow, True)
            note("INFO in session, %.1f s before the page, inline: touched %s, in error %s"
                 % ((slow,) + want))
            check("in session, %.1f s before the page, inline: the page and the group touched"
                  % slow, "Page" in want[0] and "Group" in want[0] and "Section" in want[1],
                  want)
            got = [in_session("LateThreaded", slow, False) for _ in range(RUNS)]
            check("... threaded ends the same, %d runs of %d" % (got.count(want), RUNS),
                  got == [want] * RUNS, got)
        # a making that ends well: what was touched above it is made, and
        # nothing is touched again
        want = in_session("WellInline", 0.3, True, MIDDLE)
        check("in session, the plane in the box, inline: nothing touched, nothing in error",
              want == ((), ()), want)
        got = [in_session("WellThreaded", 0.3, False, MIDDLE) for _ in range(RUNS)]
        check("... threaded ends the same, %d runs of %d" % (got.count(want), RUNS),
              got == [want] * RUNS, got)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        pref.RemBool("MakeInline")
        pref.RemBool("StoreProjectedGeometry")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
