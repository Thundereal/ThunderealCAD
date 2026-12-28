# SPDX-License-Identifier: LGPL-2.1-or-later
"""On a TechDraw page a picture, a symbol and a text are picked where they are
drawn at any zoom.

Register 961, the user, on a picture with the page's frames hidden, the page
drawn at 0.187 pixels a unit: "at this scale, I cannot select the ActiveView007.
It only works when zoomed in a bit". Such a view passes clicks where it is clear
and is picked where something is drawn. Qt asks for a point as the pixel under
the pointer, and a path more than 4 page units across was taken for a rubber
band: below 0.25 pixels a unit that was every point, and nothing of the view
could be hit. And on a page opened with its frames hidden an image, a symbol and
an annotation were not hit at any zoom: Qt looks inside an item's bounding
rectangle, which was the frame's, laid out only once the frame had shown.

An image, a symbol, an annotation and a rich annotation, the frames hidden and not
shown before; Qt draws the page, as the picking is Qt's with either renderer. What
is drawn and what is clear is read from a picture of the scene, so no place is
taken from the code under test. Claims, at 1, 0.187 and 0.05 pixels a unit:
  - eight places drawn on, spread over the view, its thin lines and strokes among
    them: a pointer there names the view, a click selects it;
  - a right click on one opens the view's menu, the page's menu below it, and
    selects the view;
  - two clear places inside the image and the symbol, more than 4 pixels and 1 mm
    from anything drawn: a click selects nothing, as before;
  - a rubber band over something drawn selects nothing while the frame is hidden,
    at 8 pixels a unit too, where one 20 pixels across was taken for a point; with
    the frames shown one across the frame's line selects the view, one inside it
    does not. (The page starts no band by hand today; it is asked for as Qt's own
    asks, QGraphicsScene::setSelectionArea.)
GT_RATIO=2 with QT_SCALE_FACTOR=2 is the same on a high resolution screen: the
least scale the run is to have, for the factor comes on top of the screen's own.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import numpy
from PySide import QtCore, QtGui, QtWidgets

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RATIO = float(os.environ.get("GT_RATIO", "1"))
DOC = "PickContentAnyZoom"
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
    "PageRendererVg", False)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView").SetString(
    "DocViewTarget", "Tab")
S = {"done": False}
#: where each view is on the page, mm from its lower left corner
PLACE = {"Image": (75, 155), "Symbol": (215, 155), "Note": (75, 55), "Rich": (215, 55)}
#: half of the piece of the page each is looked for in, in page units
HALF_W, HALF_H = 480, 320
#: the block at the left and the thin sloped lines both pictures have
BLOCK = (0, 0, 150, 400)
LINES = ((300, 30, 590, 60), (300, 340, 590, 380))
SVG = ('<svg xmlns="http://www.w3.org/2000/svg" width="60mm" height="40mm" viewBox="0 0 600 400">'
       '<rect x="0" y="0" width="150" height="400" fill="#204080"/>'
       + "".join('<line x1="%d" y1="%d" x2="%d" y2="%d" stroke="#000000" stroke-width="3"/>' % ln
                 for ln in LINES) + "</svg>")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    raise RuntimeError("the page is not shown")


def picture():
    img = QtGui.QImage(600, 400, QtGui.QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QtGui.QPainter(img)
    p.fillRect(*BLOCK, QtGui.QColor("#204080"))
    p.setPen(QtGui.QPen(QtGui.QColor("#000000"), 3))
    for ln in LINES:
        p.drawLine(*ln)
    p.end()
    path = os.path.join(OUT, "picture.png")
    img.save(path)
    return path


def make():
    import TechDrawGui  # noqa: F401  the view providers

    doc = FreeCAD.newDocument(DOC)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    image = doc.addObject("TechDraw::DrawViewImage", "Image")
    image.ImageFile = picture()
    image.Width, image.Height = 60, 40
    symbol = doc.addObject("TechDraw::DrawViewSymbol", "Symbol")
    symbol.Symbol = SVG
    text = doc.addObject("TechDraw::DrawViewAnnotation", "Note")
    text.Text, text.TextSize = ["HAH"], 18
    rich = doc.addObject("TechDraw::DrawRichAnno", "Rich")
    rich.AnnoText = '<p style="font-size:48pt">HAH</p>'
    rich.ShowFrame = False
    for view in (image, symbol, text, rich):
        page.addView(view)
        view.X, view.Y = PLACE[view.Name]
    doc.recompute()
    page.ViewObject.ShowFrames = False
    page.ViewObject.show()
    settle(3)
    return page


def middle(name):
    x, y = PLACE[name]
    return QtCore.QPointF(x * 10.0, -y * 10.0)


def drawn(name):
    """what is drawn about a view, a page unit a pixel: an array of true and false"""
    img = QtGui.QImage(2 * HALF_W, 2 * HALF_H, QtGui.QImage.Format_RGB32)
    img.fill(Qt.white)
    p = QtGui.QPainter(img)
    m = middle(name)
    page_view().scene().render(p, QtCore.QRectF(0, 0, 2 * HALF_W, 2 * HALF_H),
                               QtCore.QRectF(m.x() - HALF_W, m.y() - HALF_H,
                                             2 * HALF_W, 2 * HALF_H))
    p.end()
    img.save(os.path.join(OUT, "drawn-%s.png" % name))
    raw = numpy.frombuffer(bytes(img.constBits()), numpy.uint8)
    return raw.reshape(2 * HALF_H, 2 * HALF_W, 4)[:, :, :3].min(axis=2) < 128


def scene_of(name, x, y):
    m = middle(name)
    return QtCore.QPointF(m.x() - HALF_W + x + 0.5, m.y() - HALF_H + y + 0.5)


def drawn_places(name, ink):
    """eight drawn places, evenly from left to right over the view"""
    ys, xs = numpy.nonzero(ink)
    order = numpy.lexsort((ys, xs))
    picks = [order[int((i + 0.5) * len(order) / 4)] for i in range(4)]
    # and four of the thin: the right part, where both pictures have lines only
    # and the texts their last letter's strokes
    right = [i for i in order if xs[i] > xs.max() - (xs.max() - xs.min()) * 0.45]
    picks += [right[int((i + 0.5) * len(right) / 4)] for i in range(4)]
    return [scene_of(name, xs[i], ys[i]) for i in picks]


def pixel_square(gv, pixel):
    """the piece of the page a pixel of the view covers"""
    return gv.viewportTransform().inverted()[0].mapRect(
        QtCore.QRectF(pixel.x(), pixel.y(), 1, 1))


def zoom(k, centre):
    gv = page_view()
    gv.setTransform(QtGui.QTransform.fromScale(k, k))
    gv.centerOn(centre)
    settle(0.5)
    return gv


def mouse(kind, pixel, button=Qt.NoButton, buttons=Qt.NoButton):
    port = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pixel), QtCore.QPointF(port.mapToGlobal(pixel)),
                           button, buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(port, ev)


def hovered():
    try:
        return FreeCADGui.Selection.getPreselection().ObjectName
    except Exception:
        return ""


def selected():
    return sorted(s.ObjectName for s in FreeCADGui.Selection.getSelectionEx("", 0))


def click(pixel, button=Qt.LeftButton):
    """the pointer from the empty paper onto a pixel and a button clicked there:
    (what the hover named, what was selected)"""
    FreeCADGui.Selection.clearSelection()
    QtWidgets.QApplication.sendEvent(page_view().viewport(), QtCore.QEvent(QtCore.QEvent.Leave))
    FreeCADGui.Selection.clearPreselection()
    mouse(QtCore.QEvent.MouseMove, QtCore.QPoint(2, 2))
    settle(0.05)
    mouse(QtCore.QEvent.MouseMove, pixel)
    settle(0.15)
    named = hovered()
    mouse(QtCore.QEvent.MouseButtonPress, pixel, button, button)
    settle(0.05)
    mouse(QtCore.QEvent.MouseButtonRelease, pixel, button, Qt.NoButton)
    settle(0.15)
    return named, selected()


def popup():
    m = QtWidgets.QApplication.activePopupWidget()
    return m if isinstance(m, QtWidgets.QMenu) else None


def close_menus():
    for _ in range(5):
        m = QtWidgets.QApplication.activePopupWidget()
        if m is None:
            return
        m.close()
        settle(0.1)


def right_click(pixel):
    """(the entries of the menu a right click opens, what is selected then)"""
    close_menus()
    click(pixel, Qt.RightButton)
    if popup() is None:
        # the test's events come from no system, which brings the menu's own
        port = page_view().viewport()
        ev = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, pixel,
                                     port.mapToGlobal(pixel))
        QtCore.QTimer.singleShot(0, lambda: QtWidgets.QApplication.sendEvent(port, ev))
    for _ in range(40):
        settle(0.05)
        if popup() is not None:
            break
    menu = popup()
    names = [] if menu is None else [
        a.menu().objectName() if a.menu() else a.text() for a in menu.actions()
        if not a.isSeparator()]
    got = selected()
    close_menus()
    return names, got


def band(rect):
    """what a rubber band over a piece of the page selects"""
    FreeCADGui.Selection.clearSelection()
    settle(0.1)
    gv = page_view()
    path = QtGui.QPainterPath()
    path.addRect(rect)
    gv.scene().setSelectionArea(path, Qt.ReplaceSelection, Qt.IntersectsItemShape,
                                gv.viewportTransform())
    settle(0.3)
    got = selected()
    gv.scene().clearSelection()
    FreeCADGui.Selection.clearSelection()
    return got


def about(point, pixels, k):
    size = pixels / k
    return QtCore.QRectF(point.x() - size / 2, point.y() - size / 2, size, size)


def clear_places(name, ink, k):
    """two clear places between the block and the lines' far end, clear for 4
    pixels and 1 mm round"""
    ys, xs = numpy.nonzero(ink)
    reach = int(max(10.0, 4.0 / k)) + 2
    found = []
    for y in range(int(ys.min()) + reach, int(ys.max()) - reach, 10):
        for x in range(int(xs.min()) + reach, int(xs.max()) - reach, 10):
            if not ink[y - reach:y + reach + 1, x - reach:x + reach + 1].any():
                found.append((x, y))
    if len(found) < 2:
        return []
    return [scene_of(name, *found[len(found) // 3]), scene_of(name, *found[2 * len(found) // 3])]


def hidden_frames(inks):
    for k in (1.0, 0.187, 0.05):
        for name in PLACE:
            what = "%s at %g pixels a unit" % (name, k)
            gv = zoom(k, middle(name))
            places = drawn_places(name, inks[name])
            pixels = [gv.mapFromScene(p) for p in places]
            got = [click(p) for p in pixels]
            check("%s: the pointer on what is drawn names it" % what,
                  [g[0] for g in got] == [name] * 8, [g[0] for g in got])
            check("%s: a click on what is drawn selects it" % what,
                  [g[1] for g in got] == [[name]] * 8, [g[1] for g in got])
            menu, chosen = right_click(pixels[1])
            check("%s: a right click opens its menu and selects it" % what,
                  "Page" in menu and len(menu) > 1 and chosen == [name], (menu, chosen))
            if name in ("Image", "Symbol"):
                clear = [click(gv.mapFromScene(p)) for p in clear_places(name, inks[name], k)]
                check("%s: a click on a clear place in it selects nothing" % what,
                      clear == [("", [])] * 2, clear)
            got = band(about(places[1], 20, k))
            check("%s, frame hidden: a rubber band over it selects nothing" % what,
                  got == [], got)
    for name in PLACE:
        place = drawn_places(name, inks[name])[1]
        zoom(8.0, place)
        got = band(about(place, 20, 8.0))
        check("%s at 8 pixels a unit, frame hidden: a rubber band over it selects nothing" % name,
              got == [], got)


def shown_frames(page):
    page.ViewObject.ShowFrames = True
    for view in page.Views:
        if hasattr(view, "requestPaint"):
            view.requestPaint()
    settle(1)
    for k in (8.0, 1.0, 0.187, 0.05):
        for name in ("Image", "Symbol"):
            m = middle(name)
            zoom(k, m)
            # both are 60 by 40 mm; the band goes from inside to 15 mm outside
            across = band(QtCore.QRectF(m.x() + 200, m.y() - 20, 250, 40))
            inside = band(QtCore.QRectF(m.x() - 60, m.y() - 20, 80, 40))
            check("%s at %g pixels a unit, frame shown: a rubber band across the frame selects it,"
                  " one inside does not" % (name, k), (across, inside) == ([name], []),
                  (across, inside))


def body():
    mw().showMaximized()
    settle(1)
    ratio = mw().devicePixelRatioF()
    if not check("the screen's scale is %g at least" % RATIO, ratio >= RATIO, ratio):
        return
    page = make()
    inks = dict((name, drawn(name)) for name in PLACE)
    empty = [name for name, ink in inks.items() if ink.sum() < 500]
    if not check("the four views are drawn", not empty,
                 dict((n, int(i.sum())) for n, i in inks.items())):
        return
    hidden_frames(inks)
    shown_frames(page)


def run():
    try:
        body()
    except Exception:
        note("FAIL the script | " + traceback.format_exc().replace("\n", " | "))
    finally:
        if not S["done"]:
            S["done"] = True
            for name in list(FreeCAD.listDocuments().keys()):
                FreeCAD.closeDocument(name)
            note("DONE")
            QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
