# SPDX-License-Identifier: LGPL-2.1-or-later
"""A TechDraw view deleted while a thread still makes its drawing, and brought back by undo.

A section's cut runs on a thread. The view deleted before that was through -- by the user, or by
Sync PMI Views, which puts a plain view in a section's place -- lives on for the undo, and the end
of the cut came to it in no document: the whole program crashed (register 1493).

A plate with many holes, a plain view of it, a section, a detail, a section along a line, a view
with a break and a view of a projection group. For each, claims:
  1. the instrument: changed, it is still being made as it is deleted;
  2. the program is there after what was made has ended, and the view is gone;
  3. undone, the view is back, and after a recompute at most it is drawn whole again, as before;
  4. deleted while it is made once more, it is gone, and all is well;
and the other ways a view leaves its document meanwhile, with a section:
  5. the step undone that made it; redone it is drawn;
  6. its deletion redone;
  7. the command aborted that made it;
  8. the document closed.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settled(doc, seconds=40):
    """The views' threads through"""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QTest.qWait(100)
        if not any(o.waitingForResult() for o in doc.Objects
                   if o.isDerivedFrom("TechDraw::DrawViewPart")):
            QTest.qWait(300)
            return True
    return False


def plate(doc):
    shape = Part.makeBox(200, 200, 20)
    holes = [Part.makeCylinder(4, 30, V(10 + 15 * i, 10 + 15 * j, -5))
             for i in range(13) for j in range(13)]
    obj = doc.addObject("Part::Feature", "Plate")
    obj.Shape = shape.cut(holes)
    return obj


def views(doc, part):
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    page.Template = template
    plain = doc.addObject("TechDraw::DrawViewPart", "Plain")
    page.addView(plain)
    plain.Source = [part]
    plain.Direction, plain.XDirection = V(0, 0, 1), V(1, 0, 0)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = plain
    section.Source = [part]
    section.SectionNormal = section.Direction = V(0, -1, 0)
    section.SectionOrigin = V(100, 100, 10)
    detail = doc.addObject("TechDraw::DrawViewDetail", "Detail")
    page.addView(detail)
    detail.BaseView = plain
    detail.Source = [part]
    detail.Direction, detail.XDirection = V(0, 0, 1), V(1, 0, 0)
    detail.AnchorPoint = V(0, 0, 0)
    detail.Radius = 40
    line = doc.addObject("Part::Feature", "Line")
    line.Shape = Part.makePolygon([V(-10, 100, 0), V(100, 100, 0), V(100, 70, 0), V(210, 70, 0)])
    along = doc.addObject("TechDraw::DrawComplexSection", "Along")
    page.addView(along)
    along.BaseView = plain
    along.Source = [part]
    along.CuttingToolWireObject = line
    along.SectionNormal = along.Direction = V(0, -1, 0)
    along.SectionOrigin = V(100, 100, 10)
    group = doc.addObject("TechDraw::DrawProjGroup", "Group")
    page.addView(group)
    group.Source = [part]
    front = group.addProjection("Front")
    front.Direction, front.XDirection = V(0, -1, 0), V(1, 0, 0)
    front.recompute()
    names["Item"] = group.addProjection("Top").Name
    cut = doc.addObject("Part::Feature", "Break")
    cut.Shape = Part.makeCompound([Part.makeLine(V(80, 0, 0), V(80, 200, 0)),
                                   Part.makeLine(V(120, 0, 0), V(120, 200, 0))])
    broken = doc.addObject("TechDraw::DrawBrokenView", "Broken")
    page.addView(broken)
    broken.XSource = []
    broken.Source = [part]
    broken.Breaks = [cut]
    broken.Direction, broken.XDirection = V(0, 0, 1), V(1, 0, 0)
    doc.recompute()
    return page


names = {}


def change(view, back=False):
    if view.Name in ("Section", "Along"):
        view.SectionOrigin = V(100, 100 if back else 85, 10)
    elif view.Name == "Detail":
        view.Radius = 40 if back else 45
    elif view.Name == names.get("Item"):
        view.IsoCount = 0 if back else 1
    elif view.Name == "Broken":
        view.Gap = 10 if back else 14
    else:
        view.Direction = V(0, 0, 1) if back else V(0, 0.2, 1)


def one(doc, name):
    settled(doc)
    before = len(doc.getObject(name).getEdgeNames())
    doc.openTransaction("Change")
    change(doc.getObject(name))
    doc.recompute()
    doc.commitTransaction()
    settled(doc)
    edges = len(doc.getObject(name).getEdgeNames())
    doc.openTransaction("Back")
    change(doc.getObject(name), back=True)
    doc.recompute()
    making = doc.getObject(name).waitingForResult()
    doc.commitTransaction()
    doc.openTransaction("Delete")
    doc.removeObject(name)
    doc.commitTransaction()
    check("1. %s: it is still being made as it is deleted" % name, making, (before, edges))
    QTest.qWait(3000)
    check("2. %s: deleted, and the program is there" % name, doc.getObject(name) is None)
    doc.undo()
    QTest.qWait(300)
    view = doc.getObject(name)
    if not check("3. %s: undone it is back" % name, view is not None):
        return
    settled(doc)
    state = list(view.State)
    check("3. %s: its drawing is not of its state, and it waits for a recompute" % name,
          "Touched" in state, state)
    doc.recompute()
    settled(doc)
    check("3. %s: and drawn as before" % name, len(view.getEdgeNames()) == before
          and "Invalid" not in view.State, (len(view.getEdgeNames()), before, state, view.State))
    change(view)
    doc.recompute()
    doc.removeObject(name)
    QTest.qWait(3000)
    check("4. %s: deleted while made once more, the program is there" % name,
          doc.getObject(name) is None)


def another(doc, name):
    """A section more, on the page"""
    section = doc.addObject("TechDraw::DrawViewSection", name)
    doc.Page.addView(section)
    section.BaseView = doc.Plain
    section.Source = [doc.Plate]
    section.SectionNormal = section.Direction = V(0, -1, 0)
    section.SectionOrigin = V(100, 115, 10)
    doc.recompute()
    return section.waitingForResult()


def other_ways(doc):
    settled(doc)
    doc.openTransaction("Make")
    making = another(doc, "More")
    doc.commitTransaction()
    doc.undo()
    check("5. the step undone that makes a section",
          making and doc.getObject("More") is None, making)
    QTest.qWait(3000)
    doc.redo()
    settled(doc)
    doc.recompute()
    settled(doc)
    more = doc.getObject("More")
    check("5. redone it is drawn", more is not None and len(more.getEdgeNames()) > 0,
          more and (len(more.getEdgeNames()), more.State))
    doc.openTransaction("Delete")
    doc.removeObject("More")
    doc.commitTransaction()
    doc.undo()
    more = doc.getObject("More")
    more.touch()
    doc.recompute()
    making = more.waitingForResult()
    doc.redo()
    check("6. its deletion redone while it is made", making and doc.getObject("More") is None,
          (making, doc.getObject("More")))
    QTest.qWait(3000)
    doc.openTransaction("Never")
    making = another(doc, "Third")
    doc.abortTransaction()
    check("7. the command aborted that makes one",
          making and doc.getObject("Third") is None, making)
    QTest.qWait(3000)
    making = another(doc, "Last")
    name = doc.Name
    FreeCAD.closeDocument(name)
    QTest.qWait(3000)
    check("8. the document closed meanwhile, the program is there",
          making and name not in FreeCAD.listDocuments(), making)


def run():
    try:
        import TechDrawGui  # noqa: F401 -- the view providers

        doc = FreeCAD.newDocument("DeletedWhileMade")
        doc.UndoMode = 1
        part = plate(doc)
        doc.recompute()
        views(doc, part).ViewObject.show()
        check("0. the views are drawn", settled(doc))
        for name in ("Detail", "Along", names["Item"], "Broken", "Section"):
            one(doc, name)
        other_ways(doc)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
