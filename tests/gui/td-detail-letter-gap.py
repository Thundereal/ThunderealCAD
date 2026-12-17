"""A detail's letter stands clear of its circle, all round (register 621).

A part's view at 2:1 and a detail of it, its letter "B" on the base view's
highlight circle. The letter was placed with its nearest corner on the
circle -- touching it (26.3 places it so too). It now stands a small gap
off it, in every direction the letter is turned to (HighlightAdjust 0 to
315 by 45 degrees): the gap between the circle and the letter as drawn --
its tight box, the nearest point of it to the centre -- is at least a
fifth of the letter's height and no more than its height.
A letter the user dragged keeps where it was put (HighlightOffset): set to
40, it is 40 out from the circle as before.
"""
import math
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "DetailLetterGap"
UT = 65536
EDGE, TEXT, HIGHLIGHT = UT + 103, UT + 130, UT + 176
ANGLES = (0, 45, 90, 135, 180, 225, 270, 315)
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds=0.3):
    end = QtCore.QTime.currentTime().addMSecs(int(seconds * 1000))
    while QtCore.QTime.currentTime() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def mw():
    return FreeCADGui.getMainWindow()


def gv():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible():
            return w
    return None


def items(kind):
    return [it for it in gv().scene().items() if it.type() == kind and it.isVisible()]


def gap_now():
    """the circle's centre and radius on the scene, the letter's tight box
    (its item bounds tightly), and the gap between circle and letter"""
    lights = items(HIGHLIGHT)
    if len(lights) != 1:
        return None
    light = lights[0]
    shape = [e for e in items(EDGE) if light.isAncestorOf(e)]
    letters = [t for t in items(TEXT) if light.isAncestorOf(t)]
    if not shape or not letters:
        return None
    centre = shape[0].sceneBoundingRect().center()
    d, v = STATE["d"], STATE["v"]
    r = d.Radius.Value if hasattr(d.Radius, "Value") else d.Radius
    radius = r * v.Scale * 10.0
    box = letters[0].sceneBoundingRect()
    # the nearest point of the letter's box to the centre
    nx = min(max(centre.x(), box.left()), box.right())
    ny = min(max(centre.y(), box.top()), box.bottom())
    return math.hypot(nx - centre.x(), ny - centre.y()) - radius, box.height()


def run():
    try:
        import TechDrawGui  # noqa: F401
        doc = FreeCAD.newDocument(DOC)
        part = doc.addObject("Part::Feature", "Plate")
        part.Shape = Part.makeBox(60, 40, 10).cut(
            Part.makeCylinder(6, 10, FreeCAD.Vector(30, 20, 0)))
        page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                         "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        v = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(v)
        v.Source = [part]
        v.Direction = FreeCAD.Vector(0, 0, 1)
        v.ScaleType = "Custom"
        v.Scale = 2.0
        v.X, v.Y = 100, 110
        d = doc.addObject("TechDraw::DrawViewDetail", "Detail")
        page.addView(d)
        d.BaseView = v
        d.Source = [part]
        d.AnchorPoint = FreeCAD.Vector(0, 0, 0)
        d.Radius = 10
        d.Reference = "B"
        d.X, d.Y = 220, 110
        doc.recompute()
        STATE.update(d=d, v=v)
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        FreeCADGui.getDocument(DOC).getObject("Page").show()
        settle(4.0)
        vp = d.ViewObject
        for angle in ANGLES:
            vp.HighlightAdjust = float(angle)
            doc.recompute()
            settle(0.6)
            got = gap_now()
            if not check("turned %d: the circle and its letter found" % angle, got is not None):
                continue
            gap, height = got
            check("turned %d: the letter clear of the circle, by a fifth of its height at least"
                  % angle, gap >= 0.2 * height, "gap %.1f, letter %.1f high" % (gap, height))
            check("turned %d: and by its height at most" % angle, gap <= height,
                  "gap %.1f, letter %.1f high" % (gap, height))
        vp.HighlightAdjust = 0.0
        vp.HighlightOffset = 40.0
        doc.recompute()
        settle(0.6)
        got = gap_now()
        if check("dragged out to 40: found", got is not None):
            gap, height = got
            # the offset is to the letter's placing corner: its nearest
            # point is out at 40, within the letter's height beyond
            check("dragged out to 40: it stays out there", 40.0 <= gap <= 40.0 + height,
                  "gap %.1f, letter %.1f high" % (gap, height))
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.closeDocument(DOC)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1000, run)
