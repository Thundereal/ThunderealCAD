# SPDX-License-Identifier: LGPL-2.1-or-later
"""With the page renderer on, Qt does not go through the items of the views
the renderer draws.

Register 761 (b). With the page renderer on (Mod/TechDraw/General/
PageRendererVg) the renderer's layer draws the views it has been fed, and
Qt's items for them are not painted. Qt went through them all the same: with
IndirectPainting it listed every item of the page in each frame, worked out
a style option and a view rectangle for each and handed them to drawItems,
which then skipped the ones the layer holds -- tens of thousands at a big
page's fit, a third of the frame (docs/TechDrawPortAndSection.md sec 40).

The page's vgItemsListed counts the items Qt goes through in a frame: with
IndirectPainting the ones it hands to drawItems; painted directly, the ones
it reaches walking down from the top-level items, which stops at a view the
layer holds.

Claims, the page read back into a raster viewport, at fit:
  - the layer holds the views (vgItemsCovered over 0);
  - Qt goes through fewer of the page's items than the layer holds, and
    some (the template's, the sheet's);
  - the same after a pan and a zoom;
  - with PageRendererVgVerify on, which paints every item over the layer to
    compare them, Qt goes through all of them: more than the layer held at
    fit, each painted.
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
DOC = "VgQtSkipsCovered"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True),
        ("PageRendererVgVerify", False), ("PageRendererVgRoundLineWidth", False))
HAD = [GEN.GetBool(k, d) for k, d in KEYS]
STATE = {}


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


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def counts(gv):
    """listed, covered, painted, read right after a whole paint of the
    viewport (every paint sets them anew)"""
    gv.viewport().repaint()
    return tuple(int(gv.property(n) or 0)
                 for n in ("vgItemsListed", "vgItemsCovered", "vgItemsPainted"))


def plate():
    shape = Part.makeBox(120, 80, 8)
    holes = [Part.makeCylinder(1.2, 20, FreeCAD.Vector(5 + i * 5.8, 3 + j * 3.9, -5))
             for i in range(20) for j in range(20)]
    return shape.cut(Part.makeCompound(holes))


def make():
    import TechDrawGui  # noqa: F401
    for k, d in KEYS:
        GEN.SetBool(k, d)
    GEN.SetBool("PageRendererVgComposite", False)
    doc = FreeCAD.newDocument(DOC)
    src = doc.addObject("Part::Feature", "Plate")
    src.Shape = plate()
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A3_LandscapeTD.svg")
    page.Template = template
    doc.recompute()
    for k, (x, y) in enumerate([(110, 200), (300, 200), (110, 90), (300, 90)]):
        v = doc.addObject("TechDraw::DrawViewPart", "View%d" % k)
        page.addView(v)
        v.Source = [src]
        v.Direction = [FreeCAD.Vector(0, 0, 1), FreeCAD.Vector(0, -1, 0),
                       FreeCAD.Vector(1, 0, 0), FreeCAD.Vector(1, -1, 1)][k]
        v.ScaleType = "Custom"
        v.Scale = 1.0
        v.X, v.Y = x, y
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    settle(2.0)
    gv = page_view()
    if not check("the page is open in a page view", gv is not None):
        return
    STATE["gv"] = gv
    GEN.SetBool("PageRendererVg", True)
    settle(3.0)
    gv.fitInView(gv.scene().sceneRect(), QtCore.Qt.KeepAspectRatio)
    settle(2.0)

    listed, covered, painted = counts(gv)
    check("with the page renderer on, the layer holds the views' items",
          covered > 0, (listed, covered, painted))
    check("at fit Qt goes through fewer of the page's items than the layer holds, "
          "and some", 0 < listed < covered, "listed %d, covered %d" % (listed, covered))

    gv.horizontalScrollBar().setValue(gv.horizontalScrollBar().value() + 40)
    gv.scale(1.25, 1.25)
    settle(1.5)
    listed2, covered2, _ = counts(gv)
    check("panned and zoomed, the same", 0 < listed2 < covered2,
          "listed %d, covered %d" % (listed2, covered2))

    gv.fitInView(gv.scene().sceneRect(), QtCore.Qt.KeepAspectRatio)
    GEN.SetBool("PageRendererVgVerify", True)
    settle(2.5)
    # Verify paints every item over the layer: none is covered then, so the
    # measure is the number the layer held at fit, above
    listed3, _, painted3 = counts(gv)
    check("with PageRendererVgVerify on, Qt goes through every item, as many as "
          "the layer held at fit and more", listed3 > covered and painted3 == listed3,
          "listed %d, painted %d, covered at fit %d" % (listed3, painted3, covered))
    GEN.SetBool("PageRendererVgVerify", False)
    settle(1.0)


def finish():
    for (k, _), had in zip(KEYS, HAD):
        GEN.SetBool(k, had)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def run():
    try:
        make()
    except Exception:
        note("FAIL exception: " + traceback.format_exc().replace("\n", " | "))
    finish()


QtCore.QTimer.singleShot(1500, run)
