"""A TechDraw page drawn by the backend (PageRendererVg) shows a clip group
as Qt does.

A clip group and the views in it are not the layer's: they are left to Qt
whole (QGVPage::drawVgPreview, drawItems). The page is made here -- a blank
A4 sheet, a view the layer draws, and a clip group holding an isometric view
of the same part, cut by the clip's frame -- and grabbed drawn by Qt alone,
then with the backend's layer read back onto it -- the path a Windows
session takes, its device being Direct3D -- at the same place and zoom. Inside the
clip's rectangle the two pictures are the same: the pixels that differ by
more than 40 in a channel are no more than a thin line's worth along the
frame (antialiasing). Outside it, the view the layer draws is in both
pictures, so the comparison is of a page the layer really drew.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ClipCompare"
GEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
KEYS = (("PageRendererVg", False), ("PageRendererVgComposite", True),
        ("PageRendererVgVerify", False))
HAD = [GEN.GetBool(k, d) for k, d in KEYS]
CLIP_X, CLIP_Y, CLIP_W, CLIP_H = 150.0, 110.0, 60.0, 45.0
VIEW_X, VIEW_Y = 100.0, 110.0
ZOOM = 3.0  # pixels to the millimetre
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
    # read back into a raster viewport, which a widget grab reads
    GEN.SetBool("PageRendererVgComposite", False)
    GEN.SetBool("PageRendererVgVerify", False)
    GEN.SetBool("PageRendererVg", on)


def make():
    import TechDrawGui  # noqa: F401  the view providers
    switch(False)
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 40, 25, 15
    bore = doc.addObject("Part::Cylinder", "Bore")
    bore.Radius, bore.Height = 6, 30
    bore.Placement.Base = FreeCAD.Vector(15, 12.5, -5)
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
    view.Direction = FreeCAD.Vector(0, 0, 1)
    view.ScaleType = "Custom"
    view.Scale = 1.0
    view.X, view.Y = VIEW_X, VIEW_Y
    clip = doc.addObject("TechDraw::DrawViewClip", "Clip")
    page.addView(clip)
    clip.Width, clip.Height = CLIP_W, CLIP_H
    clip.X, clip.Y = CLIP_X, CLIP_Y
    inner = doc.addObject("TechDraw::DrawViewPart", "Clipped")
    inner.Source = [part]
    inner.Direction = FreeCAD.Vector(1, 1, 1)
    inner.ScaleType = "Custom"
    inner.Scale = 2.0
    page.addView(inner)
    clip.addView(inner)
    # off the middle of the clip, so its frame cuts the view
    inner.X, inner.Y = 20, 15
    doc.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


def look():
    v = page_view()
    if v is None:
        raise RuntimeError("no page view")
    v.resetTransform()
    v.scale(ZOOM / 10.0, ZOOM / 10.0)
    v.centerOn(QtCore.QPointF((CLIP_X + VIEW_X) * 5.0, -CLIP_Y * 10.0))
    note("NOTE viewport %dx%d, %s" % (v.viewport().width(), v.viewport().height(),
                                      v.viewport().metaObject().className()))


def in_pixels(v, rect):
    """A rectangle in the widget's points, in the pixels of its picture"""
    ratio = v.viewport().devicePixelRatioF()
    return QtCore.QRect(QtCore.QPoint(round(rect.left() * ratio), round(rect.top() * ratio)),
                        QtCore.QSize(round(rect.width() * ratio), round(rect.height() * ratio)))


def clip_rect(v):
    """The clip's frame in the widget's points, a point inside it"""
    tl = v.mapFromScene(QtCore.QPointF((CLIP_X - CLIP_W / 2) * 10.0,
                                       -(CLIP_Y + CLIP_H / 2) * 10.0))
    br = v.mapFromScene(QtCore.QPointF((CLIP_X + CLIP_W / 2) * 10.0,
                                       -(CLIP_Y - CLIP_H / 2) * 10.0))
    return QtCore.QRect(tl, br).normalized().adjusted(1, 1, -1, -1)


def view_rect(v):
    """Around the view the layer draws: the box seen from above, 40 x 25"""
    tl = v.mapFromScene(QtCore.QPointF((VIEW_X - 25) * 10.0, -(VIEW_Y + 16) * 10.0))
    br = v.mapFromScene(QtCore.QPointF((VIEW_X + 25) * 10.0, -(VIEW_Y - 16) * 10.0))
    return QtCore.QRect(tl, br).normalized()


def grab(tag):
    look()
    pump(1.0)
    v = page_view()
    v.viewport().update()
    pump(1.0)
    img = v.viewport().grab().toImage()
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.setDevicePixelRatio(1.0)
    img.save(os.path.join(OUT, tag + ".png"))
    SEEN[tag] = (img, in_pixels(v, clip_rect(v)), in_pixels(v, view_rect(v)),
                 int(v.property("vgItemsCovered") or 0))
    note("NOTE %s: clip %s, view %s, layer covered %d items" % (
        tag, SEEN[tag][1].getRect(), SEEN[tag][2].getRect(), SEEN[tag][3]))


def ink(img, rect):
    n = 0
    for y in range(rect.top(), rect.bottom() + 1, 2):
        for x in range(rect.left(), rect.right() + 1, 2):
            p = img.pixel(x, y)
            if max((p >> 16) & 255, (p >> 8) & 255, p & 255) < 128:
                n += 1
    return n


def differ(a, b, rect):
    """The pixels of `rect` that differ by more than 40 in a channel"""
    n = 0
    for y in range(rect.top(), rect.bottom() + 1):
        for x in range(rect.left(), rect.right() + 1):
            p, q = a.pixel(x, y), b.pixel(x, y)
            if max(abs(((p >> s) & 255) - ((q >> s) & 255)) for s in (16, 8, 0)) > 40:
                n += 1
    return n


def compare(tag):
    qt, vg = SEEN.get("qt"), SEEN.get(tag)
    if not check("%s: both pictures were taken" % tag, qt and vg):
        return
    rect = qt[1]
    check(tag + ": the clip is in the same place in both pictures", rect == vg[1],
          (rect.getRect(), vg[1].getRect()))
    check(tag + ": the backend drew the page: the layer covers the view's items", vg[3] > 0,
          vg[3])
    vin = (ink(qt[0], qt[2]), ink(vg[0], vg[2]))
    check(tag + ": the view the layer draws is in both pictures", vin[0] > 50 and vin[1] > 50, vin)
    cin = (ink(qt[0], rect), ink(vg[0], rect))
    check(tag + ": Qt's picture has the clipped view in the clip", cin[0] > 50, cin)
    n = differ(qt[0], vg[0], rect)
    frame = 2 * (rect.width() + rect.height())
    a = qt[0].copy(rect)
    b = vg[0].copy(rect)
    pair = QtGui.QImage(a.width() * 2 + 4, a.height(), QtGui.QImage.Format_RGB32)
    pair.fill(QtGui.QColor(255, 0, 0))
    p = QtGui.QPainter(pair)
    p.drawImage(0, 0, a)
    p.drawImage(a.width() + 4, 0, b)
    p.end()
    pair.save(os.path.join(OUT, tag + "-clip-pair.png"))
    check(tag + ": inside the clip the backend's picture is Qt's", n <= frame,
          "%d of %d pixels differ by > 40 (a frame's worth is %d); dark ink Qt %d, "
          "backend %d (%s-clip-pair.png: Qt left)" % (
              n, rect.width() * rect.height(), frame, cin[0], cin[1], tag))


def finish():
    try:
        compare("backend")
    except Exception:
        note("FAIL the comparison ran | " + traceback.format_exc().replace("\n", " | "))
    for (k, d), had in zip(KEYS, HAD):
        GEN.SetBool(k, had)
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
