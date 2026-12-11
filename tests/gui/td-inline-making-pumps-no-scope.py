"""A drawing made inline on the GUI thread (the TechDraw MakeInline
preference) lets the event loop run while it makes -- its progress bar
pumps paints and timers -- and what the loop runs there is not the
making's: a paint reading a preference is no worker read
(ParameterWorkerScope::Paused, docs/WorkerProcess.md sec 102).

On main a making's worker-parameter scope (startMaking, "TechDraw") stayed
in force on the GUI thread through the pump: each preference read of a
paint or timer handler was charged to it and, under this rig's
FC_PARAM_WORKER_STRICT, refused -- "CAUGHT ... parameter read on a worker
thread", the paint abandoned. The user's model showed 8 of them, then 18
"QBackingStore::endPaint() called with active painter".

A plate with four hundred holes, drawn by two views and a section on a page
shown in its own window; a timer every 20 ms asking every window to
repaint, and an event filter counting the paints that run while a view is
in its recompute -- its inline making. The paints are what read the
preferences (/BaseApp/Preferences/MainWindow and the like). The test reads
none itself: a read refused in a Python slot would unwind a C++ exception
through the interpreter (ParameterGrpPy does not convert it), which on main
crashed the program instead of failing the claims. Claims:
  - inline, the drawing remade: paints ran inside a view's making (the
    precondition: the progress bar did pump; on a box fast enough that it
    never does, this FAILS as "nothing proven" rather than the rest passing
    on nothing); no "parameter read on a worker thread" in the report and
    no QBackingStore line; the views and the section made;
  - threaded, the same remaking: none either, and the same edge counts --
    the threaded route is unchanged;
  - the making's own reads are still audited: the strict variable names
    TechDraw (what refused the paints refuses a read inside `work`). The
    suite's profile names it; without that profile the test names it for
    the run and puts it back.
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
SAID = ("parameter read on a worker thread", "QBackingStore::endPaint")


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


def settle(doc, most=120):
    end = time.time() + most
    pump(0.3)
    while time.time() < end:
        if not waiting(doc):
            pump(0.5)
            if not waiting(doc):
                return True
        pump(0.05)
    return False


def report_text():
    texts = []
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit):
        if "Report" in (w.objectName() or "") or "report" in type(w).__name__.lower():
            texts.append(w.toPlainText())
    return "\n".join(texts)


def said(before):
    """the report's lines since `before` (its length) naming SAID"""
    return [l for l in report_text()[before:].splitlines() if any(s in l for s in SAID)]


def build():
    doc = FreeCAD.newDocument("InlinePump")
    block = doc.addObject("Part::Box", "Block")
    block.Length = 200
    block.Width = 200
    block.Height = 10
    holes = []
    for i in range(20):
        for j in range(20):
            c = doc.addObject("Part::Cylinder", "H%d_%d" % (i, j))
            c.Radius = 2
            c.Height = 30
            c.Placement.Base = V(5 + 10 * i, 5 + 10 * j, -10)
            holes.append(c)
    tools = doc.addObject("Part::MultiFuse", "Tools")
    tools.Shapes = holes
    cut = doc.addObject("Part::Cut", "Plate")
    cut.Base = block
    cut.Tool = tools
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [cut]
    view.Direction = V(1, 1, 1)
    other = doc.addObject("TechDraw::DrawViewPart", "Other")
    page.addView(other)
    other.Source = [cut]
    other.Direction = V(-1, 1, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [cut]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = V(55, 100, 5)
    doc.recompute()
    settle(doc)
    page.ViewObject.doubleClicked()
    pump(1.0)
    return doc


def remake(doc, inline):
    """the drawing remade, inline or threaded, with paints asked every 20 ms:
    (the report's lines naming SAID, edge counts, the timer's runs and the
    paints inside a view's recompute, the recompute's seconds)"""
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    pref.SetBool("MakeInline", inline)
    views = [doc.getObject(n) for n in ("View", "Other", "Section")]
    seen = {"ticks": 0, "paints": 0}

    def making():
        # a view in its recompute is in its making: inline, the event loop
        # runs there only because the making's progress bar pumped it
        return any("Recompute" in v.State for v in views)

    class Paints(QtCore.QObject):
        def eventFilter(self, obj, event):
            if event.type() == QtCore.QEvent.Paint and making():
                seen["paints"] += 1
            return False

    paints = Paints()
    QtWidgets.QApplication.instance().installEventFilter(paints)
    timer = QtCore.QTimer()

    def paint():
        if making():
            seen["ticks"] += 1
        for w in QtWidgets.QApplication.topLevelWidgets():
            w.update()
        for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
            v.viewport().update()

    timer.timeout.connect(paint)
    timer.start(20)
    before = len(report_text())
    try:
        for name in ("View", "Other", "Section"):
            doc.getObject(name).touch()
        doc.Plate.touch()
        t0 = time.time()
        doc.recompute()
        seconds = time.time() - t0
        settle(doc)
        pump(1.0)
    finally:
        timer.stop()
        QtWidgets.QApplication.instance().removeEventFilter(paints)
    edges = tuple(len(v.getVisibleEdges()) for v in views)
    return said(before), edges, seen, seconds


def run():
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    # The claims need TechDraw's worker reads refused. The suite's profile
    # names it; a run without that profile (a copy of a user's own) has the
    # variable unset or empty: name it here for the run and put it back
    had = os.environ.get("FC_PARAM_WORKER_STRICT")
    names = [n for n in (had or "").split(",") if n]
    if had != "1" and "TechDraw" not in names:
        os.environ["FC_PARAM_WORKER_STRICT"] = ",".join(names + ["TechDraw"])
        note("INFO strict was %r; set for the run" % had)
    try:
        strict = os.environ.get("FC_PARAM_WORKER_STRICT") or ""
        note("INFO strict %s" % strict)
        check("the rig refuses a TechDraw worker read (strict names TechDraw)",
              strict == "1" or "TechDraw" in strict.split(","), strict)
        doc = build()
        lines, inline, seen, seconds = remake(doc, True)
        note("INFO inline: %d lines, edges %s, recompute %.2f s, inside a making %s"
             % (len(lines), inline, seconds, seen))
        for l in lines[:10]:
            note("INFO   " + l[:250])
        if not check("inline: paints ran inside a view's making (the progress bar pumped)",
                     seen["paints"] > 0, seen):
            note("FAIL inline: no event was pumped during the making: nothing proven")
        check("inline: no paint's preference read charged to the making, no abandoned paint",
              not lines, len(lines))
        check("inline: the views and the section made", all(inline), inline)
        lines, threaded, seen, seconds = remake(doc, False)
        note("INFO threaded: %d lines, edges %s, recompute %.2f s, inside a making %s"
             % (len(lines), threaded, seconds, seen))
        check("threaded: none either", not lines, lines[:3])
        check("threaded: the same edges as inline", threaded == inline, (inline, threaded))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if had is None:
            os.environ.pop("FC_PARAM_WORKER_STRICT", None)
        else:
            os.environ["FC_PARAM_WORKER_STRICT"] = had
        pref.RemBool("MakeInline")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
