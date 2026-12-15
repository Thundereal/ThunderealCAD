# SPDX-License-Identifier: LGPL-2.1-or-later
"""A face's SVG hatch leaves its holes empty.

Register 516. A face's svg hatch tiles are clipped to the face item's shape(), which
QGIPrimPath::shapeFromPath made as the pen's stroke (QPainterPathStroker, winding fill)
with the face's path added to it: the sum kept the winding rule, the face's even-odd
rule was lost, and a hole running the same way as the outline was filled. The hatch
was drawn across a hole -- on a section's cut face, and on any hatched face.

A 60 x 40 x 20 block with an r8 hole through it, the page as Qt paints it (the backend
layer off). Claims, on the shape the hatch tiles are clipped to:
  - a section cut at Z 10, hatched: the solid in it, the hole's centre not.
A face given a Hatch is the same face item, clipped the same way.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False}
USER = 65536  # QGraphicsItem::UserType
FACE = USER + 104
SECTION = USER + 108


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


def scene():
    for gv in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if gv.isVisible() and gv.scene() is not None:
            return gv.scene()
    return None


def faces_under(parent_type, exclude=None):
    """scene rects of the svg-hatched face items under a view item of parent_type
    (any view for None), read at once: a redraw replaces the items"""
    out = []
    for it in scene().items():
        try:
            if it.type() != FACE:
                continue
            if not any(c.isVisible() for c in it.childItems()):
                continue  # no svg hatch area shown
            p = it.parentItem()
            while p is not None and p.type() < USER + 100:
                p = p.parentItem()
            if p is None or (parent_type is not None and p.type() != parent_type):
                continue
            if exclude is not None and p.type() == exclude:
                continue
            out.append((QtCore.QRectF(it.boundingRect()), QtGui.QPainterPath(it.shape())))
        except RuntimeError:
            continue
    return out


def judge(name, faces):
    """what Qt clips the face's svg hatch tiles to (ItemClipsChildrenToShape): its
    shape, which must hold the solid and leave the hole out"""
    if not check(name + ": its hatched face found", len(faces) >= 1, len(faces)):
        return
    box, shape = max(faces, key=lambda f: f[0].width() * f[0].height())
    centre = box.center()
    solid = QtCore.QPointF(box.left() + box.width() * 0.15, centre.y())
    check(name + ": its hatch is clipped to the solid, the hole left out",
          shape.contains(solid) and not shape.contains(centre),
          ("solid", shape.contains(solid), "hole", shape.contains(centre)))


def run():
    try:
        import TechDrawGui  # noqa: F401
        # the page as Qt paints it (and prints it): no backend layer over it
        gen = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
        gen.SetBool("PageRendererVg", False)
        doc = FreeCAD.newDocument("Holes")
        box = doc.addObject("Part::Box", "Block")
        box.Length, box.Width, box.Height = 60, 40, 20
        hole = doc.addObject("Part::Cylinder", "Hole")
        hole.Radius, hole.Height = 8, 30
        hole.Placement.Base = FreeCAD.Vector(30, 20, -5)
        cut = doc.addObject("Part::Cut", "Part")
        cut.Base, cut.Tool = box, hole
        doc.recompute()
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        front = doc.addObject("TechDraw::DrawViewPart", "Front")
        page.addView(front)
        front.Source = [cut]
        front.Direction = FreeCAD.Vector(0, -1, 0)
        front.XDirection = FreeCAD.Vector(1, 0, 0)
        front.X, front.Y = 80, 150
        sec = doc.addObject("TechDraw::DrawViewSection", "Section")
        page.addView(sec)
        sec.BaseView = front
        sec.Source = [cut]
        sec.SectionNormal = FreeCAD.Vector(0, 0, 1)
        sec.Direction = FreeCAD.Vector(0, 0, 1)
        sec.XDirection = FreeCAD.Vector(1, 0, 0)
        sec.SectionOrigin = FreeCAD.Vector(30, 20, 10)
        sec.CutSurfaceDisplay = "SvgHatch"
        sec.X, sec.Y = 80, 60
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(3)
        doc.recompute()
        settle(2)
        judge("the section's cut face", faces_under(SECTION))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
