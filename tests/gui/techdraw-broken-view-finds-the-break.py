# SPDX-License-Identifier: LGPL-2.1-or-later
"""Broken View finds the sketch that marks the break however it was selected (1477).

A sketch of two parallel lines selected with the object to break: as a whole in the tree,
as part of its body, or by an edge of it clicked in the 3D view. By an edge, or with its
body in a part, the command said "No break objects found in this selection". Claims: the
broken view is made of the object with that sketch as its break, for a sketch
  - on its own, selected whole and by an edge;
  - of a body, selected whole and by an edge;
  - of a body in a part, selected whole and by an edge;
  - and once only, selected by both of its edges.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MESSAGES = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def answer():
    """Notes a message box and closes it"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box:
        MESSAGES.append(getattr(box, "text", lambda: type(box).__name__)())
        box.close()


def add_page(doc):
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    return page


def two_lines(sketch):
    for x in (3, 6):
        sketch.addGeometry(
            Part.LineSegment(FreeCAD.Vector(x, 0, 0), FreeCAD.Vector(x, 10, 0)), False)


def claims():
    doc = FreeCAD.newDocument("Breaks")
    doc.addObject("Part::Box", "Box")
    alone = doc.addObject("Sketcher::SketchObject", "Alone")
    two_lines(alone)
    body = doc.addObject("PartDesign::Body", "Body")
    inside = body.newObject("Sketcher::SketchObject", "Inside")
    two_lines(inside)
    part = doc.addObject("App::Part", "Part")
    other = doc.addObject("PartDesign::Body", "Other")
    part.addObject(other)
    deep = other.newObject("Sketcher::SketchObject", "Deep")
    two_lines(deep)
    page = add_page(doc)
    doc.recompute()
    settle()
    for name, top, subs, sketch in (
        ("on its own, whole", alone, [""], alone),
        ("on its own, by an edge", alone, ["Edge1"], alone),
        ("of a body, whole", body, ["Inside."], inside),
        ("of a body, by an edge", body, ["Inside.Edge1"], inside),
        ("of a body in a part, whole", part, ["Other.Deep."], deep),
        ("of a body in a part, by an edge", part, ["Other.Deep.Edge1"], deep),
        ("by both its edges, once", alone, ["Edge1", "Edge2"], alone),
    ):
        del MESSAGES[:]
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "Box")
        for sub in subs:
            FreeCADGui.Selection.addSelection(doc.Name, top.Name, sub)
        FreeCADGui.runCommand("TechDraw_BrokenView")
        settle()
        made = page.Views
        check("a sketch " + name, len(made) == 1 and made[0].Breaks == [sketch]
              and made[0].Source == [doc.Box] and not MESSAGES,
              (MESSAGES, [(v.Source, v.Breaks) for v in made]))
        for view in made:
            doc.removeObject(view.Name)
        settle(0.2)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    try:
        claims()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        timer.stop()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
