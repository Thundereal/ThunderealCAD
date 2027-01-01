"""The window's picture, for the tests that read what is shown: text over
the overlays, or the 3D view's pixels.

Not a test itself (it is registered nowhere): the tests import it from
beside them, as the TechDraw page rows import techdraw_page_grab.

Windows: the window's own grab (QWidget.grab), never the screen. There
gui-test.cmd runs every test on a hidden desktop, and a screen read
(QScreen.grabWindow) is the desktop on display: the user's own screen, or
black, every pixel 0,0,0 (register 687). A test that saved it would keep a
picture of the user's screen. The grab holds the 3D view: its viewport is a
QOpenGLWidget and the overlays plain children over it, and the grab composes
the view's picture under them as the window does (against the view's
saveRenderDump, 8 of 57025 samples apart, at the navigation cube's edge).
The grab paints the view anew: it shows the scene as it is now. A scene not
put back (a node left as a drag moved it) is seen; a scene put back but not
redrawn on the screen (a missed update()) is not.

macOS: the window's own grab as well. A test runs on the user's desktop there,
and QScreen.grabWindow() is a picture of it, with a window's id too: Qt then
cuts the window's place out of the screen (qcocoascreen.mm), with whatever
lies in front of it. The 3D view drawn by Metal is in the grab; where it is
not, window_image() raises instead of giving a blank to judge by.

Elsewhere: the screen, which under Xvfb is the test's own, and has the GL
picture that a widget grab lacks there.

    import os, sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from window_picture import window_image, widget_image  # noqa: E402

    img = window_image()          # the main window, a QImage (RGB32)
    img = widget_image(view_gl)   # the part a widget covers, its coordinates
    img = per_point(w.grab().toImage())   # one pixel for each point of w
    img = view_picture(view, path)        # a view's saved picture, the same
    at = view_point(view, x, y)           # a view's pixel, a point of its widget
    at = view_to_window(view, x, y)       # the same, a point of the main window
    x, y = window_to_view(view, at)       # and back
    x, y = pointer_pixel(view, x, y)      # the nearest one the pointer can be at
    pixel = edge_arrow(view, edge)        # a view's pixel on the arrow of an edge
    move_pointer(widget, at)      # the pointer's move, told to the widget itself

On a screen of 2x a picture has two pixels for each point, each way: read at a
widget's coordinates it shows another place (register 935). per_point() makes
the two the same. A 3D view counts in the screen's pixels as well, from below
(getPointOnViewport(), getSize(), the pictures it saves), and a mouse event in
points, from above: view_point() is the way from the one to the other.
"""

import sys

import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets


def reads_screen():
    """Whether pictures come from the screen here (not on Windows or macOS,
    where it is the user's)."""
    return sys.platform not in ("win32", "darwin")


def _views_drawn(window, img):
    """Raises where a 3D view in the window has a picture of its own and the
    window's, img, has one colour in its place, overlays aside."""
    from PySide6.QtOpenGLWidgets import QOpenGLWidget

    ratio = img.devicePixelRatio()
    for port in window.findChildren(QOpenGLWidget):
        if not port.isVisible() or port.width() < 20 or port.height() < 20:
            continue
        # the points no other widget covers
        points = [QtCore.QPoint(port.width() * i // 24, port.height() * j // 24)
                  for i in range(1, 24) for j in range(1, 24)]
        points = [p for p in points if window.childAt(port.mapTo(window, p)) is port]
        places = [port.mapTo(window, p) for p in points]
        shown = {img.pixel(int(p.x() * ratio), int(p.y() * ratio)) & 0xFFFFFF for p in places}
        if len(shown) != 1:
            continue
        own = port.grabFramebuffer()
        each = own.width() / float(port.width())
        drawn = {own.pixel(int(p.x() * each), int(p.y() * each)) & 0xFFFFFF for p in points}
        if len(drawn) > 1:
            raise RuntimeError(
                "the window's own picture has no 3D view in it: one colour, #%06x, at %d points "
                "where the view has %d, and the screen is the user's here"
                % (shown.pop(), len(points), len(drawn)))


def move_pointer(widget, at, held=QtCore.Qt.NoButton):
    """The pointer moved to `at`, a point of the widget, with the buttons `held`: the
    event itself, sent to the widget.

    QTest.mouseMove() given a widget, no button held, sets the system's pointer and
    nothing else (qtestmouse.h). On the hidden desktop of a run on Windows no event
    comes of that, and nothing is hovered: a claim that something comes of it fails, one
    that nothing does holds for nothing (register 1634). Given a window it sends the move."""
    at = QtCore.QPointF(at)
    QtWidgets.QApplication.sendEvent(widget, QtGui.QMouseEvent(
        QtCore.QEvent.MouseMove, at, QtCore.QPointF(widget.mapToGlobal(at)),
        QtCore.Qt.NoButton, held, QtCore.Qt.NoModifier))


def per_point(img):
    """The picture with one pixel for each point, so that a widget's
    coordinates are the picture's: on a screen of 2x every other pixel of
    every other row, as it was drawn and not blended. The picture itself where
    the screen has one pixel for a point."""
    ratio = img.devicePixelRatio()
    if ratio == 1.0:
        return img
    out = img.scaled(round(img.width() / ratio), round(img.height() / ratio),
                     QtCore.Qt.IgnoreAspectRatio, QtCore.Qt.FastTransformation)
    out.setDevicePixelRatio(1.0)
    return out


def view_widget(view):
    """The widget that shows a 3D view, whose points a mouse event is in."""
    shown = view.graphicsView()
    return shown.viewport() if hasattr(shown, "viewport") else shown


def view_ratio(view):
    """How many of a 3D view's pixels, each way, its widget has in a point."""
    return view_widget(view).devicePixelRatioF()


def view_point(view, x, y):
    """The point of view_widget(view), a QPoint, at a 3D view's pixel (x, y)
    as getPointOnViewport() gives it: y from below."""
    at = view_pointf(view, x, y)
    return QtCore.QPoint(int(round(at.x())), int(round(at.y())))


def view_pointf(view, x, y):
    """As view_point(), not rounded: a QPointF. On a screen of 2x a point is four
    pixels, and the view takes the pointer to be at the lower left one of them
    (Quarter's Mouse.cpp: the point counted from below, times the ratio)."""
    ratio = view_ratio(view)
    return QtCore.QPointF(x / ratio, (view.getSize()[1] - y) / ratio - 1)


def view_to_window(view, x, y):
    """The point of the main window at a 3D view's pixel (x, y): where a mouse
    event sent to the window is over what the view shows there."""
    at = view_widget(view).mapToGlobal(view_point(view, x, y))
    return FreeCADGui.getMainWindow().mapFromGlobal(at)


def window_to_view(view, at):
    """The 3D view's pixel (x, y), y from below, that the view takes the pointer
    to be at, at a point of the main window. A point is a whole number, so
    view_to_window() and this are up to half a point off, on a screen of 2x one
    pixel each way."""
    ratio = view_ratio(view)
    local = view_widget(view).mapFromGlobal(FreeCADGui.getMainWindow().mapToGlobal(at))
    return (int(round(local.x() * ratio)),
            int(round(view.getSize()[1] - (local.y() + 1) * ratio)))


def pointer_pixel(view, x, y):
    """The 3D view's pixel nearest (x, y) that the pointer can be at."""
    return window_to_view(view, view_to_window(view, x, y))


def edge_arrow(view, edge, reach=400):
    """A pixel of the 3D view, (x, y) with y from below, on the arrow (a linear
    dragger) that stands on `edge`, a Part.Edge, nearest its middle, and one the
    pointer can be at; None where no shown arrow stands on it, or nothing of it
    is in front.

    Asked of the draggers, not searched for around the edge's middle: there
    another edge's arrow may lie nearer on the screen, and how far off its own
    is goes with the size of the window. `reach` is in points."""
    import FreeCAD
    import Part
    from pivy import coin

    manager = view.getViewer().getSoRenderManager()
    region, root = manager.getViewportRegion(), manager.getSceneGraph()
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoLinearDraggerContainer"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(root)
    middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2.0)
    best = None
    for path in search.getPaths():
        container = path.getTail()
        if not container.visible.getValue():
            continue
        action = coin.SoGetMatrixAction(region)
        action.apply(path)
        matrix = action.getMatrix()
        foot = container.translation.getValue()
        way = container.rotation.getValue().multVec(coin.SbVec3f(0, 1, 0))
        base = FreeCAD.Vector(*matrix.multVecMatrix(foot).getValue())
        tip = FreeCAD.Vector(*matrix.multVecMatrix(foot + way).getValue())
        if edge.distToShape(Part.Vertex(base))[0] > 0.01:
            continue
        if best is None or (base - middle).Length < best[0]:
            best = ((base - middle).Length, base, tip, foot.getValue())
    if best is None:
        return None
    _far, base, tip, foot = best

    def its_own(x, y):
        pick = coin.SoRayPickAction(region)
        pick.setPoint(coin.SbVec2s(int(x), int(y)))
        pick.setRadius(1)
        pick.apply(root)
        point = pick.getPickedPoint()
        if point is None:
            return False
        path = point.getPath()
        for i in range(path.getLength()):
            node = path.getNode(i)
            if node.getTypeId().getName().getString().endswith("LinearDraggerContainer"):
                return node.translation.getValue().getValue() == foot
        return False

    # out along the arrow from where it stands, the longest run of it in front
    ax, ay = view.getPointOnViewport(base)
    bx, by = view.getPointOnViewport(tip)
    long = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
    if long < 1e-6:
        return (ax, ay) if its_own(ax, ay) else None
    ux, uy = (bx - ax) / long, (by - ay) / long
    run, longest = [], []
    for k in range(0, int(reach * view_ratio(view))):
        at = pointer_pixel(view, ax + ux * k, ay + uy * k)
        if run and at == run[-1]:
            continue
        if its_own(*at):
            run.append(at)
            if len(run) > len(longest):
                longest = list(run)
        elif longest:
            run = []
    return longest[len(longest) // 2] if longest else None


def view_picture(view, path):
    """A picture the 3D view saved in its own size (saveRenderDump()), with one
    pixel for each point of its widget."""
    img = QtGui.QImage(path)
    img.setDevicePixelRatio(view_ratio(view))
    return per_point(img)


def window_image(window=None):
    """The picture of window (the main window by default), in its own
    coordinates: a QImage, Format_RGB32."""
    if window is None:
        import FreeCADGui

        window = FreeCADGui.getMainWindow()
    if not reads_screen():
        img = window.grab().toImage()
        if sys.platform == "darwin":
            _views_drawn(window, img)
    else:
        at = window.mapToGlobal(QtCore.QPoint(0, 0))
        img = QtGui.QGuiApplication.primaryScreen().grabWindow(
            0, at.x(), at.y(), window.width(), window.height()).toImage()
    return img.convertToFormat(QtGui.QImage.Format_RGB32)


def widget_image(widget):
    """The part of its window's picture that widget covers, in the widget's
    coordinates: a QImage, Format_RGB32."""
    top = widget.window()
    img = window_image(top)
    at = widget.mapTo(top, QtCore.QPoint(0, 0))
    ratio = img.devicePixelRatio()
    part = img.copy(int(at.x() * ratio), int(at.y() * ratio),
                    int(widget.width() * ratio), int(widget.height() * ratio))
    part.setDevicePixelRatio(ratio)
    return part
