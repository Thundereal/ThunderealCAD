"""A complex section on a closed profile, and a page whose section fails (register 584).

dell (CRASH-PASS, main fa9f3a3fca): every closed profile failed, even a flat
rectangle in the base view's plane, with "gp_Vec::Normalized() - vector has
zero norm", Offset and Aligned alike: the profile's direction was taken from
its first point to its last, which are one point on a closed profile, before
the closed case was told apart. With Aligned the same error escaped
page.ViewObject.doubleClicked() from the base view's section line, and the
page did not open.

A 40 x 20 x 10 box seen from above; a closed rectangle inside it, in a plane
of the base view; sections looking along Y.
  - Offset on the rectangle: made, not in error, edges drawn, no "zero norm".
  - Aligned on the rectangle: the same.
  - An Aligned section that fails whatever is fixed -- its profile, a line
    along the section normal -- is in error and says why; the page opens
    with it all the same (doubleClicked() raises nothing, the page's window
    is there), and the base view and the other sections are drawn on it.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ClosedProfileSection"

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def busy(doc):
    return any(hasattr(o, "waitingForResult") and o.waitingForResult() for o in doc.Objects)


def wait_done(doc, seconds=30):
    end = time.time() + seconds
    while time.time() < end and busy(doc):
        settle(0.1)
    settle(1.0)


def section(doc, page, name, base, box, profile, strategy, x):
    s = doc.addObject("TechDraw::DrawComplexSection", name)
    page.addView(s)
    s.Source = [box]
    s.BaseView = base
    s.CuttingToolWireObject = profile
    s.Direction = (0.0, 1.0, 0.0)
    s.SectionNormal = (0.0, 1.0, 0.0)
    s.SectionOrigin = (20.0, 10.0, 5.0)
    s.ProjectionStrategy = strategy
    s.X, s.Y = x, 60
    return s


def setup():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    if not templates:
        raise RuntimeError("no A4 landscape template under %s" % FreeCAD.getResourceDir())
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 80, 150
    # a closed rectangle inside the box, in a plane of the base view
    loop = doc.addObject("Part::Feature", "Loop")
    loop.Shape = Part.makePolygon([FreeCAD.Vector(10, 5, 5), FreeCAD.Vector(30, 5, 5),
                                   FreeCAD.Vector(30, 15, 5), FreeCAD.Vector(10, 15, 5),
                                   FreeCAD.Vector(10, 5, 5)])
    # a line along the section normal: no aligned section can be made on it
    along = doc.addObject("Part::Feature", "Along")
    along.Shape = Part.makePolygon([FreeCAD.Vector(20, -5, 5), FreeCAD.Vector(20, 25, 5)])
    ofs = section(doc, page, "Ofs", view, box, loop, "Offset", 60)
    alg = section(doc, page, "Alg", view, box, loop, "Aligned", 140)
    bad = section(doc, page, "Bad", view, box, along, "Aligned", 220)
    doc.recompute()
    wait_done(doc)
    return doc, page, view, ofs, alg, bad


def made(name, s):
    status = s.getStatusString() if hasattr(s, "getStatusString") else ""
    note("INFO %s: State %s, status %r" % (name, s.State, status))
    edges = s.getVisibleEdges() if "Invalid" not in s.State else []
    check("%s on a closed rectangle: made, not in error" % name,
          "Invalid" not in s.State and "zero norm" not in status, (s.State, status))
    check("%s on a closed rectangle: it draws edges" % name, len(edges) > 0, len(edges))


def page_windows(doc):
    gdoc = FreeCADGui.getDocument(doc.Name)
    return list(gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage"))


def drawn_views():
    """the views the open page's scene draws, by their objects' names"""
    names = set()
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() != "TechDrawGui::QGVPage" or v.scene() is None:
            continue
        for it in v.scene().items():
            if it.data(0) == "QGIV" and it.data(1):
                names.add(str(it.data(1)))
    return names


def run():
    try:
        doc, page, view, ofs, alg, bad = setup()
        made("Offset", ofs)
        made("Aligned", alg)
        status = bad.getStatusString()
        check("an Aligned section on a line along the normal: in error, and says why",
              "Invalid" in bad.State and "parallel" in status, (bad.State, status))
        raised = None
        try:
            page.ViewObject.doubleClicked()
        except Exception as e:
            raised = "%s: %s" % (type(e).__name__, e)
        settle(3.0)
        wait_done(doc)
        check("the page opens with a failing Aligned section: doubleClicked() raises nothing",
              raised is None, raised)
        check("... and the page's window is there", len(page_windows(doc)) == 1,
              len(page_windows(doc)))
        names = drawn_views()
        note("INFO drawn %s" % sorted(names))
        check("... the base view and the other sections are drawn on it",
              {"View", "Ofs", "Alg"} <= names, sorted(names))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
