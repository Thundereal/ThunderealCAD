# SPDX-License-Identifier: LGPL-2.1-or-later
"""A hatch whose face reference is in error does not fill another face (681).

A hatch on a face of a view, then a change to the part that renumbers the view's
faces and takes that face away: the hatch is in error and says so, but the page filled
the face that had its old number now -- another face, in the hatch's own look, with
nothing on the page to say so (seen writing the manual on batch-m). The ruling: it never
fills that face; it draws its last good region in the error colour, with its reason as
a tool tip on the page, as a dimension in error does; with no last good region, nothing.
It stays editable: Reattach and its panel work as before.

The manual's bracket, its front view, an SVG hatch on the left rib's triangle; then the
ribs taken off the part. Read from the page itself, drawn into a picture: the rib's
triangle hatched before; after, the hatch is in error; the face that has its old number
now is not filled; the triangle is drawn in the error colour; an item on the page has
the hatch's reason as its tool tip. Then its panel, Reattach, the boss's face picked, OK:
the hatch is in order on that face, and no error colour is left on the page.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "HatchErrorRegion"
UT = QtWidgets.QGraphicsItem.UserType


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(s):
    end = time.time() + s
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def bracket_shape(ribs=True):
    """the manual's bracket (thundereal-help shots/_td.py), without its ribs on request"""
    V = FreeCAD.Vector
    plate = Part.makeBox(100, 60, 12)
    corners = [e for e in plate.Edges
               if abs(e.Vertexes[0].Point.x - e.Vertexes[1].Point.x) < 1e-6
               and abs(e.Vertexes[0].Point.y - e.Vertexes[1].Point.y) < 1e-6]
    plate = plate.makeFillet(6, corners)
    for x, y in ((12, 12), (88, 12), (12, 48), (88, 48)):
        plate = plate.cut(Part.makeCylinder(4.5, 20, V(x, y, -4)))
    boss = Part.makeCylinder(20, 40, V(50, 30, 12))
    ribs_ = []
    for sgn in ((-1, 1) if ribs else ()):
        x0, x1 = 50 + sgn * 18, 50 + sgn * 44
        w = Part.makePolygon([V(x0, 26, 12), V(x1, 26, 12), V(x0, 26, 42), V(x0, 26, 12)])
        ribs_.append(Part.Face(w).extrude(V(0, 8, 0)))
    body = plate.fuse([boss] + ribs_).removeSplitter()
    return body.cut(Part.makeCylinder(10, 60, V(50, 30, -5)))


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def view_item(obj):
    want = QtCore.QPointF(obj.X.Value * 10.0, -obj.Y.Value * 10.0)
    for it in page_view().scene().items():
        if it.type() == UT + 102 and (abs(it.scenePos().x() - want.x())
                                      + abs(it.scenePos().y() - want.y())) < 1.0:
            return it
    return None


def face_rect(view, index):
    """the scene rectangle of a face of the view, from its geometry"""
    bb = view.getFaceByIndex(index).BoundBox
    item = view_item(view)
    a = item.mapToScene(QtCore.QPointF(bb.XMin * 10.0, -bb.YMin * 10.0))
    b = item.mapToScene(QtCore.QPointF(bb.XMax * 10.0, -bb.YMax * 10.0))
    return QtCore.QRectF(a, b).normalized()


def face_index(view, test):
    for i in range(len(view.getFaceNames())):
        if test(view.getFaceByIndex(i).BoundBox):
            return i
    return None


def picture(tag):
    """the page's scene drawn into a picture, selection cleared, 4 px a mm"""
    FreeCADGui.Selection.clearSelection()
    pump(0.5)
    scene = page_view().scene()
    rect = scene.itemsBoundingRect()
    k = 0.4
    img = QtGui.QImage(int(rect.width() * k), int(rect.height() * k), QtGui.QImage.Format_RGB32)
    img.fill(QtGui.QColor("white"))
    p = QtGui.QPainter(img)
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    scene.render(p, QtCore.QRectF(0, 0, img.width(), img.height()), rect)
    p.end()
    img.save(os.path.join(OUT, tag + ".png"))
    return img, rect, k


def inside(shot, r, shrink=0.25):
    """the counts of hatch-grey and error-red pixels well inside a scene rectangle"""
    img, rect, k = shot
    w, h = r.width() * shrink, r.height() * shrink
    inner = r.adjusted(w, h, -w, -h)
    grey = red = 0
    for y in range(int((inner.top() - rect.top()) * k), int((inner.bottom() - rect.top()) * k)):
        for x in range(int((inner.left() - rect.left()) * k), int((inner.right() - rect.left()) * k)):
            if 0 <= x < img.width() and 0 <= y < img.height():
                c = img.pixelColor(x, y)
                if c.red() > 170 and c.green() < 100 and c.blue() < 100:
                    red += 1
                elif max(c.red(), c.green(), c.blue()) < 215 and abs(c.red() - c.green()) < 30:
                    grey += 1
    return grey, red


def run():
    d = FreeCAD.newDocument(DOC)
    part = d.addObject("Part::Feature", "Bracket")
    part.Shape = bracket_shape()
    page = d.addObject("TechDraw::DrawPage", "Page")
    tmpl = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                 "A4_Landscape_blank.svg")
    page.Template = tmpl
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = FreeCAD.Vector(0, -1, 0)
    view.X, view.Y = 120, 130
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()
    pump(3.0)
    # the left rib's triangle: a face left of the boss, above the plate
    rib = face_index(view, lambda b: b.XMax < -15.0 and b.YMax > 0.0 and b.YMin > -15.0)
    if not check("the left rib's triangle is a face of the view", rib is not None, rib):
        return
    rib_rect = face_rect(view, rib)
    hatch = d.addObject("TechDraw::DrawHatch", "Hatch")
    hatch.Source = (view, ["Face%d" % rib])
    d.recompute()
    pump(1.5)
    grey, red = inside(picture("1-before"), rib_rect)
    check("the hatch fills the rib's triangle", grey > 20 and red == 0, (grey, red))

    part.Shape = bracket_shape(ribs=False)
    d.recompute()
    pump(1.0)
    d.recompute()
    pump(2.0)
    status = hatch.getStatusString()
    check("the ribs taken off: the hatch is in error, and says why",
          "Invalid" in hatch.State and "is not the face it was made on" in status,
          (hatch.State, status[:120]))
    now = rib if rib < len(view.getFaceNames()) else None
    note("INFO the face that has its old number now: %s" % now)
    shot = picture("2-in-error")
    if now is not None:
        grey, red = inside(shot, face_rect(view, now))
        check("the face that has its old number now is not filled", grey < 10, (grey, red))
    grey, red = inside(shot, rib_rect)
    check("its last good region, the rib's triangle, is drawn in the error colour",
          red > 20, (grey, red))
    tips = []
    for it in page_view().scene().items():
        try:
            t = it.toolTip()
        except RuntimeError:
            continue
        if t:
            tips.append(t)
    check("an item on the page has its reason as its tool tip", status in tips,
          [t[:80] for t in tips][:3])

    # repaired: its panel, Reattach, the boss's face picked, OK
    boss = face_index(view, lambda b: b.XMin > -25.0 and b.XMax < 25.0 and b.YMin > -15.0)
    hatch.ViewObject.doubleClicked()
    pump(1.5)
    reattach = next((b for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QPushButton)
                     if b.isVisible() and b.text() == "Reattach"), None)
    if not check("its panel opens, with Reattach", reattach is not None):
        return
    reattach.click()
    pump(0.5)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(d.Name, view.Name, "Face%d" % boss)
    pump(1.0)
    for bb in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = bb.button(QtWidgets.QDialogButtonBox.Ok)
        if bb.isVisible() and b:
            b.click()
            break
    pump(1.5)
    d.recompute()
    pump(1.5)
    check("Reattach to the boss's face, OK: the hatch in order",
          "Invalid" not in hatch.State and hatch.Source[1] == ["Face%d" % boss],
          (hatch.State, hatch.Source[1]))
    shot = picture("3-reattached")
    grey, red = inside(shot, face_rect(view, boss))
    check("... the boss's face filled, and no error colour left on the page",
          grey > 20 and inside(shot, page_view().scene().itemsBoundingRect(), 0.0)[1] == 0,
          (grey, red))


def go():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, go)
