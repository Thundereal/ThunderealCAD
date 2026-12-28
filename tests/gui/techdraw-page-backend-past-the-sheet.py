"""A TechDraw page drawn by the backend (PageRendererVg) fills a view's faces
where they hang past the sheet as Qt does.

A view placed over the sheet's edge -- the user drags it there, or a large
part is scaled up -- is drawn whole by Qt: its faces filled with the face
colour (white by default) beyond the paper as on it. With the layer on, read
back onto the page, the faces past the sheet were not filled: the backdrop
showed through them, while the edges were drawn (seen on a made page,
2026-12-09).

The page is made here: a blank A4 sheet, a box seen from the front placed
so that its face hangs past the sheet's left edge. It is grabbed drawn by
Qt alone and then with the layer, at the same place and zoom, and compared
on a patch of the face outside the sheet -- the face colour in both -- and
on a patch of the backdrop beside it, outside the view, which is the
backdrop in both.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PastTheSheet"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True),
        ("PageRendererVgVerify", False))
HAD = [GEN.GetBool(k, d) for k, d in KEYS]
# The claims compare filled faces: a face is drawn in its colour, as the
# default has it. "Transparent faces" (Colors/ClearFace) on in the profile
# leaves them unfilled; off for the run, put back after
COLORS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Colors")
CLEAR = COLORS.GetBool("ClearFace") if "ClearFace" in COLORS.GetBools() else None
COLORS.SetBool("ClearFace", False)
# the box seen from the front: 60 wide, 40 high, its middle 10 mm right of
# the sheet's left edge -- 20 mm of it past the edge
VIEW_X, VIEW_Y = 10.0, 100.0
BOX_W, BOX_H = 60.0, 40.0
ZOOM = 4.0  # pixels to the millimetre
SHEET_W = 297.0
ISO_Y = 90.0
ISO_AT = []
SEEN = {}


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


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.isVisible():
            return v
    return None


def switch(on):
    # read back into a raster viewport, the path a Windows session takes
    # (its device is Direct3D), which a widget grab reads
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVg", on)


def make():
    import TechDrawGui  # noqa: F401  the view providers
    switch(False)
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = BOX_W, 20, BOX_H
    # a bore through the face, on the sheet: the face is a ring of the box's
    # outline and the circle
    bore = doc.addObject("Part::Cylinder", "Bore")
    bore.Radius, bore.Height = 8, 40
    bore.Placement = FreeCAD.Placement(FreeCAD.Vector(BOX_W * 0.7, 30, BOX_H / 2),
                                       FreeCAD.Rotation(FreeCAD.Vector(1, 0, 0), 90))
    part = doc.addObject("Part::Cut", "Part")
    part.Base, part.Tool = box, bore
    doc.recompute()
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [part]
    view.Direction = FreeCAD.Vector(0, -1, 0)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = VIEW_X, VIEW_Y
    # a block with a bore, a pocket and a slanted pin hole, seen as a
    # projection group's isometric item, hanging past the sheet's right
    # edge: a face's first edge runs away from its second, which the
    # layer's stitching did not turn (seen on a made page, 2026-12-09)
    block = doc.addObject("Part::Box", "Block2")
    block.Length, block.Width, block.Height = 80, 50, 30
    bore2 = doc.addObject("Part::Cylinder", "Bore2")
    bore2.Radius, bore2.Height = 10, 40
    bore2.Placement = FreeCAD.Placement(FreeCAD.Vector(30, 25, -5), FreeCAD.Rotation())
    slot = doc.addObject("Part::Box", "Slot")
    slot.Length, slot.Width, slot.Height = 20, 12, 12
    slot.Placement = FreeCAD.Placement(FreeCAD.Vector(55, 19, 20), FreeCAD.Rotation())
    pin = doc.addObject("Part::Cylinder", "Pin")
    pin.Radius, pin.Height = 4, 40
    pin.Placement = FreeCAD.Placement(FreeCAD.Vector(65, 10, -5),
                                      FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 20))
    c1 = doc.addObject("Part::Cut", "Cut1")
    c1.Base, c1.Tool = block, bore2
    c2 = doc.addObject("Part::Cut", "Cut2")
    c2.Base, c2.Tool = c1, slot
    part2 = doc.addObject("Part::Cut", "Part2")
    part2.Base, part2.Tool = c2, pin
    doc.recompute()
    iso = doc.addObject("TechDraw::DrawViewPart", "Iso")
    page.addView(iso)
    iso.Source = [part2]
    # as a projection group's FrontTopRight item of a front view along +Z
    iso.Direction = FreeCAD.Vector(1, 1, 1)
    iso.XDirection = FreeCAD.Vector(1, 0, -1)
    iso.ScaleType = "Custom"
    iso.Scale = 1.0
    # its middle on the sheet's right edge
    iso.X, iso.Y = SHEET_W, ISO_Y
    doc.recompute()
    ISO_AT[:] = [SHEET_W, ISO_Y]
    note("NOTE the isometric item at %s on the page" % ISO_AT)
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def at(mm_x, mm_y):
    """A point of the page, in millimetres, in the widget's pixels"""
    return page_view().mapFromScene(QtCore.QPointF(mm_x * 10.0, -mm_y * 10.0))


def patch(x0, y0, x1, y1):
    a, b = at(x0, y1), at(x1, y0)
    return QtCore.QRect(a, b).normalized()


def look(x_mm=VIEW_X, y_mm=VIEW_Y):
    v = page_view()
    if v is None:
        raise RuntimeError("no page view")
    v.resetTransform()
    v.scale(ZOOM / 10.0, ZOOM / 10.0)
    v.centerOn(QtCore.QPointF(x_mm * 10.0, -y_mm * 10.0))


def mean(img, rect):
    n, acc = 0, [0, 0, 0]
    for y in range(rect.top(), rect.bottom() + 1):
        for x in range(rect.left(), rect.right() + 1):
            p = img.pixel(x, y)
            acc[0] += (p >> 16) & 255
            acc[1] += (p >> 8) & 255
            acc[2] += p & 255
            n += 1
    return tuple(round(c / n) for c in acc) if n else None


def grab(tag):
    look()
    pump(1.0)
    v = page_view()
    v.viewport().update()
    pump(1.0)
    img = per_point(v.viewport().grab().toImage()).convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    # past the sheet, inside the face: 5 to 15 mm left of the edge, the
    # middle third of the box's height
    face = patch(-15.0, VIEW_Y - BOX_H / 6, -5.0, VIEW_Y + BOX_H / 6)
    # past the sheet, above the box: the backdrop
    backdrop = patch(-15.0, VIEW_Y + BOX_H / 2 + 5, -5.0, VIEW_Y + BOX_H / 2 + 12)
    # on the sheet, inside the face
    sheet = patch(5.0, VIEW_Y - BOX_H / 6, 15.0, VIEW_Y + BOX_H / 6)
    # all that is past the sheet's left edge: white is a face's fill there
    left = at(0.0, 0.0).x()
    strips = [QtCore.QRect(0, 0, max(0, left - 2), img.height())]
    whites = [white(img, strips[0])]
    # and centred on the sheet's right edge, where the group's isometric
    # item hangs past it
    look(*ISO_AT)
    pump(1.0)
    v.viewport().update()
    pump(1.0)
    img2 = per_point(v.viewport().grab().toImage()).convertToFormat(QtGui.QImage.Format_RGB32)
    img2.save(os.path.join(OUT, tag + "-right.png"))
    right = at(SHEET_W, 0.0).x()
    strips.append(QtCore.QRect(right + 2, 0, max(0, img2.width() - right - 2), img2.height()))
    whites.append(white(img2, strips[1]))
    look()
    SEEN[tag] = {"white": whites, "strip": [r.getRect() for r in strips],
                 "face": mean(img, face), "backdrop": mean(img, backdrop),
                 "sheet": mean(img, sheet),
                 "covered": int(v.property("vgItemsCovered") or 0)}
    note("NOTE %s: face past the sheet %s at %s, backdrop %s, face on the sheet %s, "
         "layer covered %d items, white past the sheet %s" % (tag, SEEN[tag]["face"],
                                                              face.getRect(),
                                     SEEN[tag]["backdrop"], SEEN[tag]["sheet"],
                                     SEEN[tag]["covered"], SEEN[tag]["white"]))


def white(img, rect):
    n = 0
    for y in range(rect.top(), rect.bottom() + 1):
        for x in range(rect.left(), rect.right() + 1):
            p = img.pixel(x, y)
            if min((p >> 16) & 255, (p >> 8) & 255, p & 255) >= 235:
                n += 1
    return n


def near(a, b, tol=24):
    return a is not None and b is not None and max(abs(a[i] - b[i]) for i in range(3)) <= tol


def compare():
    qt, vg = SEEN.get("qt"), SEEN.get("backend")
    if not check("both pictures were taken", qt and vg):
        return
    check("the backend drew the page: the layer covers the view's items", vg["covered"] > 0,
          vg["covered"])
    check("Qt fills the face past the sheet, which is not the backdrop",
          not near(qt["face"], qt["backdrop"]), (qt["face"], qt["backdrop"]))
    check("the backdrop beside it is the same in both pictures",
          near(qt["backdrop"], vg["backdrop"]), (qt["backdrop"], vg["backdrop"]))
    check("the face on the sheet is the same in both pictures",
          near(qt["sheet"], vg["sheet"]), (qt["sheet"], vg["sheet"]))
    for i, side in enumerate(("left", "right")):
        q, b = qt["white"][i], vg["white"][i]
        check("past the sheet's %s edge, the faces are filled with the layer as with Qt" % side,
              q > 0 and b >= q * 0.98,
              "white pixels in %s: Qt %d, the layer %d" % (qt["strip"][i], q, b))
    check("the face past the sheet is filled with the layer as with Qt",
          near(qt["face"], vg["face"]), "Qt %s, the layer %s (the backdrop %s)" % (
              qt["face"], vg["face"], vg["backdrop"]))


def finish():
    try:
        compare()
    except Exception:
        note("FAIL the comparison ran | " + traceback.format_exc().replace("\n", " | "))
    for (k, d), had in zip(KEYS, HAD):
        GEN.SetBool(k, had)
    if CLEAR is None:
        COLORS.RemBool("ClearFace")
    else:
        COLORS.SetBool("ClearFace", CLEAR)
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def run():
    try:
        FreeCADGui.getMainWindow().showMaximized()
        make()
        pump(5.0)
        grab("qt")
        switch(True)
        pump(5.0)
        grab("backend")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finish()


QtCore.QTimer.singleShot(2000, run)
