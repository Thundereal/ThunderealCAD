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

A block with a hundred holes, drawn by a view and a section on a page shown
in its own window; a timer asking the page and the 3D view to repaint every
20 ms. Claims:
  - inline, the drawing remade: no "parameter read on a worker thread" in
    the report and no QBackingStore line; the view and the section made;
  - threaded, the same remaking: none either, and the same edge counts --
    the threaded route is unchanged;
  - the making's own reads are still audited: the rig's strict variable
    names TechDraw (what refused the paints refuses a read inside `work`).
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
    block.Length = 100
    block.Width = 100
    block.Height = 10
    holes = []
    for i in range(10):
        for j in range(10):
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
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [cut]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = V(51, 50, 5)
    doc.recompute()
    settle(doc)
    page.ViewObject.doubleClicked()
    pump(1.0)
    return doc


def remake(doc, inline):
    """the drawing remade, inline or threaded, with paints asked every 20 ms:
    (the report's lines naming SAID, edge counts)"""
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    pref.SetBool("MakeInline", inline)
    timer = QtCore.QTimer()

    def paint():
        for w in QtWidgets.QApplication.topLevelWidgets():
            w.update()
        for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
            v.viewport().update()

    timer.timeout.connect(paint)
    timer.start(20)
    before = len(report_text())
    try:
        for name in ("View", "Section"):
            doc.getObject(name).touch()
        doc.Plate.touch()
        doc.recompute()
        settle(doc)
        pump(1.0)
    finally:
        timer.stop()
    edges = (len(doc.View.getVisibleEdges()), len(doc.Section.getVisibleEdges()))
    return said(before), edges


def run():
    pref = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
    try:
        strict = os.environ.get("FC_PARAM_WORKER_STRICT") or ""
        note("INFO strict %s" % strict)
        check("the rig refuses a TechDraw worker read (strict names TechDraw)",
              strict == "1" or "TechDraw" in strict.split(","), strict)
        doc = build()
        lines, inline = remake(doc, True)
        note("INFO inline: %d lines, edges %s" % (len(lines), inline))
        for l in lines[:10]:
            note("INFO   " + l[:250])
        check("inline: no paint's preference read charged to the making, no abandoned paint",
              not lines, len(lines))
        check("inline: the view and the section made", inline[0] > 0 and inline[1] > 0, inline)
        lines, threaded = remake(doc, False)
        note("INFO threaded: %d lines, edges %s" % (len(lines), threaded))
        check("threaded: none either", not lines, lines[:3])
        check("threaded: the same edges as inline", threaded == inline, (inline, threaded))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        pref.RemBool("MakeInline")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
