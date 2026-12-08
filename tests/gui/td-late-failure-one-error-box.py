"""The migration prompt's recompute says a view's late failure in the same
one "Recompute error" box as an inline failure (docs/TechDrawErrors.md 3.5).

A threaded TechDraw making the recompute leaves running fails after the
recompute returned. The box was decided at the return, so it came only when
the failure happened to arrive while the recompute still ran (a long
recompute on the user's file) and not otherwise; held to the recompute's
end (cbd7103063), it never came. The prompt's Yes now waits for the makings
its recompute left running -- their failure, their success, an abort, the
view or the document going -- and decides one box from the recompute's
error or an error logged since it began.

A file wanting the migration (a box whose shape has no element names): a
page, a view of the box, a section of it with its plane behind the box, a
dimension on the section, and an object between the section and the page
that takes 0, 0.3 or 1 s. Opened, the prompt answered Yes by a timer.
Claims:
  - at 0, 0.3 and 1 s: inline, exactly one box, and the section's failure
    in by then; threaded the same, three runs of three, with the same
    objects in error when the box came and at the end;
  - the plane in the box, so that the making ends well: no box, both ways;
  - with an object failing inside the recompute as well, the section
    deleted while its making runs: the one box comes within 3 s, both
    ways -- the wait ends with the view.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
TD = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
V = FreeCAD.Vector
BEHIND = V(-5, 5, 5)
MIDDLE = V(5, 5, 5)
RUNS = 3

# the slow object's class, importable when the file is opened again
with open(os.path.join(OUT, "late_box_slow.py"), "w", encoding="utf-8") as f:
    f.write("import time\n\n\nclass Slow:\n"
            "    def __init__(self, obj):\n        obj.Proxy = self\n\n"
            "    def execute(self, obj):\n        time.sleep(obj.Seconds)\n\n"
            "    def dumps(self):\n        return None\n\n"
            "    def loads(self, state):\n        return None\n")
sys.path.insert(0, OUT)
import late_box_slow  # noqa: E402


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


def errors(doc):
    return tuple(sorted(o.Name for o in doc.Objects if "Invalid" in o.State))


class Boxes:
    """Answers Yes to the migration prompt; notes and closes each
    "Recompute error" box, with what was in error when it came"""

    def __init__(self):
        self.asked = False
        self.boxes = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(50)

    def look(self):
        for w in QtWidgets.QApplication.topLevelWidgets():
            if not isinstance(w, QtWidgets.QMessageBox) or not w.isVisible():
                continue
            if "migration" in w.text():
                self.asked = True
                w.button(QtWidgets.QMessageBox.Yes).click()
                return
            if "Failed to recompute" in w.text():
                docs = list(FreeCAD.listDocuments().values())
                doc = docs[0] if len(docs) == 1 else None
                self.boxes.append((time.time(), errors(doc) if doc else None))
                w.close()
                return

    def stop(self):
        self.timer.stop()


def make(path, slow, plane, failing=False):
    TD.SetBool("MakeInline", False)
    DOC.SetBool("ContentStringIds", False)
    try:
        doc = FreeCAD.newDocument("LateBox")
    finally:
        DOC.RemBool("ContentStringIds")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [box]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = MIDDLE
    obj = doc.addObject("App::FeaturePython", "Slow")
    late_box_slow.Slow(obj)
    obj.addProperty("App::PropertyFloat", "Seconds").Seconds = slow
    obj.addProperty("App::PropertyLink", "After").After = section
    page.addProperty("App::PropertyLink", "Wait").Wait = obj
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dim")
    dim.Type = "DistanceX"
    dim.References2D = [(section, "Edge0")]
    page.addView(dim)
    if failing:
        fail = doc.addObject("App::FeatureTest", "Failing")
        fail.Link = box
    doc.recompute()
    end = time.time() + 30
    while time.time() < end and any(
            o.waitingForResult() for o in doc.Objects if hasattr(o, "waitingForResult")):
        pump(0.1)
    section.SectionOrigin = plane
    doc.recompute()
    pump(2.0)
    if failing:
        doc.Failing.ExceptionType = 2
    # no element names: the open wants the migration
    box.Shape = Part.makeBox(10, 10, 10)
    for o in doc.Objects:
        o.purgeTouched()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def opened(path, on, delete=False):
    """(boxes, in error at each box, in error at the end, seconds from the
    deletion to the box)"""
    TD.SetBool("MakeInline", on)
    boxes = Boxes()
    doc = FreeCAD.openDocument(path)
    deleted = None
    if delete:
        making = [o.Name for o in doc.Objects
                  if hasattr(o, "waitingForResult") and o.waitingForResult()]
        if "Section" in making:
            deleted = time.time()
            doc.removeObject("Section")
        else:
            note("INFO %s: the section's making had ended when the open returned"
                 % ("inline" if on else "threaded"))
    pump(4.0)
    boxes.stop()
    if not boxes.asked:
        note("INFO the migration was not asked")
    got = (len(boxes.boxes), tuple(b[1] for b in boxes.boxes), errors(doc),
           round(boxes.boxes[0][0] - deleted, 1) if deleted and boxes.boxes else None)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)
    return got


def run():
    try:
        import TechDraw  # noqa: F401

        DOC.SetInt("AutoSaveTimeout", 0)
        DOC.SetBool("WarnRecomputeOnRestore", True)
        WORKERS.SetBool("RecomputeCommand", False)
        TD.SetBool("StoreProjectedGeometry", False)
        for slow in (0.0, 0.3, 1.0):
            path = os.path.join(OUT, "late-%d.FCStd" % int(slow * 10))
            make(path, slow, BEHIND)
            want = opened(path, True)
            note("INFO %.1f s, inline: %s" % (slow, (want,)))
            check("%.1f s, inline: one box, the section in error when it came" % slow,
                  want[0] == 1 and "Section" in (want[1][0] or ()), want)
            got = [opened(path, False) for _ in range(RUNS)]
            same = [g[:3] == want[:3] for g in got]
            check("... threaded the same, %d runs of %d" % (same.count(True), RUNS),
                  all(same), got)
        path = os.path.join(OUT, "late-well.FCStd")
        make(path, 0.3, MIDDLE)
        want = opened(path, True)
        check("the plane in the box, inline: no box", want[0] == 0, want)
        got = [opened(path, False) for _ in range(RUNS)]
        check("... threaded: no box, %d runs of %d" % (
            [g[0] for g in got].count(0), RUNS), all(g[0] == 0 for g in got), got)
        path = os.path.join(OUT, "late-deleted.FCStd")
        make(path, 0.0, BEHIND, failing=True)
        want = opened(path, True, delete=True)
        check("an object failing too, inline: one box", want[0] == 1, want)
        got = [opened(path, False, delete=True) for _ in range(RUNS)]
        ok = [g[0] == 1 and (g[3] is None or g[3] < 3.0) for g in got]
        check("... threaded, the section deleted while it is made: the one box within "
              "3 s, %d runs of %d" % (ok.count(True), RUNS), all(ok), got)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        TD.RemBool("MakeInline")
        TD.RemBool("StoreProjectedGeometry")
        WORKERS.RemBool("RecomputeCommand")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
