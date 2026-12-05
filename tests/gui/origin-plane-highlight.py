"""An origin plane, highlighted, keeps its size, keeps the pointer across its
whole face, and is highlighted as a face is (docs/HandsOnQueue.md entry 235,
the reporter 2026-10-28: "the plane then shows in full, but no highlight
color. and also when the mouse move off the edge, it immediate remove the
pre-selection, i.e. the plane goes back to quater size ... I want the plane
to have whole face high picking priority once it is already highlighted,
and I want highlight like other object, following the outline/color
setting, and do not change the plane size when (pre)selected. same for
selection behavior").

A body's origin seen from the top, a box under it (behind the XY plane,
which a pick through the plane's face would find). The pointer is moved by
Qt events. Runs on a real screen: the pictures are saveRenderDump's.

Claims:
  - the pointer on the XY plane's edge preselects it;
  - the plane keeps its size: outside the corner it is drawn as, the
    picture is as it was;
  - it is highlighted in the preselection colour along all four sides of
    that corner (its outline);
  - the pointer brought across the face to its middle, over the box behind
    it, keeps it preselected;
  - clicked, it is selected, keeps its size, and the selection colour runs
    along all four sides;
  - the pointer taken far off, nothing is preselected;
  - an origin axis preselected, and then selected, is in that colour along
    its length clear of the plane's edge (which lies on it from the top, and
    is drawn over it, the OpenGL renderer as the backend): on the bgfx backend the dashed copy of a datum's lines
    drawn through what is in front lay over the coloured line, the colour
    only between the dashes (the reporter: "yes fix the bgfx").
"""
import json
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "OriginPlaneHighlight"
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
Qt = QtCore.Qt
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def to_window(x, y):
    """A viewport pixel (y up) as a point of the main window"""
    width, height = view().getSize()
    w = view().graphicsView()
    local = QtCore.QPoint(int(x), int(height - 1 - y))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def move(x, y):
    QtTest.QTest.mouseMove(mw().windowHandle(), to_window(x, y))
    pump(0.15)


def glide(a, b, steps=10):
    for i in range(1, steps + 1):
        move(a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps)


def picked(x, y):
    info = view().getObjectInfo((int(x), int(y)))
    return info["Object"] if info else None


def presel():
    """The preselection as a path: the top object and its subname (a body's
    origin plane is Body.Origin.XY_Plane.)"""
    p = FreeCADGui.Selection.getPreselection()
    try:
        if not p or not p.Object:
            return None
        subs = p.SubElementNames
        return p.Object.Name + "." + (subs[0] if subs else "")
    except Exception:
        return None


def dump(name):
    path = os.path.join(OUT, name + ".png")
    try:
        if STATE.get("engine") is False:
            # known not to draw: a dump would wait 5 s for a frame first
            raise RuntimeError("the engine is not drawing here")
        view().saveRenderDump(path, metadata=False)
    except RuntimeError:
        # no render engine (Render/Type Legacy): the GL view's own frame
        # buffer, whatever window is in front; else the view's own picture
        gl = [c for c in view().graphicsView().findChildren(QtWidgets.QWidget)
              if c.metaObject().className() == "QOpenGLWidget"
              or c.inherits("QOpenGLWidget")]
        if not gl and view().graphicsView().inherits("QOpenGLWidget"):
            gl = [view().graphicsView()]
        if gl:
            pump(0.3)
            # QWidget.grab() of a GL widget reads its frame buffer
            gl[0].grab().save(path)
            return QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)
        # not a GL widget: its grab() draws it as it is, where the screen
        # can show another window in front, or -- on gui-test.cmd's hidden
        # desktop -- the pixels of the user's own screen
        pump(0.3)
        w = view().graphicsView()
        w = w.viewport() if hasattr(w, "viewport") else w
        w.grab().save(path)
    return QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)

def renderer_line():
    """The renderer's own word for falling back, when it said one"""
    report = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    for line in (report.toPlainText() if report else "").splitlines():
        if "drawing through the render cache instead" in line or "below the 3.1" in line:
            return line.strip()
    return ""


def engine_drawing():
    """(True, backend) when a frame of the render engine arrives (a dump that
    waits on nothing gives up after 5 s without one) and its sidecar names a
    bgfx backend; else (False, why): a GL context below 3.1 or a Mac's legacy
    2.1 one, where the render cache draws instead, or the type is Legacy"""
    path = os.path.join(OUT, "engine.png")
    try:
        view().saveRenderDump(path, wait=False)
        with open(path + ".json", encoding="utf-8") as f:
            backend = json.load(f).get("backend") or ""
    except (RuntimeError, OSError, ValueError) as e:
        return False, renderer_line() or "no frame of it: %s" % e
    if not backend.startswith("bgfx"):
        return False, renderer_line() or "the backend drawing is %r" % backend
    return True, backend


def legacy_asked():
    """Whether the render type asked for is Legacy (the render cache's own GL)"""
    kind = os.environ.get("GT_RENDER_TYPE") or ""
    return kind == "Legacy"


def which_drawing():
    """Says whose frames the pictures are: the render engine's, or the render
    cache's own where the engine does not draw (a GL context below 3.1, a
    Mac's legacy 2.1 one) or Legacy is asked for. The picks and the highlight
    colours stand on either; the axis's colour along its length clear of the
    plane's edge is the bgfx backend's fix, claimed only on its frames."""
    drawing, why = engine_drawing()
    STATE["engine"] = drawing
    if drawing:
        note("INFO the frames are the engine's (%s)" % why)
    else:
        note("INFO the engine is not drawing here (%s); the frames are Coin's" % why)



def colour(key, default):
    c = VIEW.GetUnsigned(key, default)
    return ((c >> 24) & 255, (c >> 16) & 255, (c >> 8) & 255)


def near_colour(px, rgb, tol=60):
    c = QtGui.QColor(px)
    return abs(c.red() - rgb[0]) + abs(c.green() - rgb[1]) + abs(c.blue() - rgb[2]) <= tol


def changed_outside(a, b, box, margin=12):
    """Pixels that differ outside the box (image coordinates, y down), and
    within as far again of it each way: where the whole plane would be drawn
    if it grew (the rest of a screen grab may differ by the frame)"""
    n = 0
    around = box.adjusted(-box.width(), -box.height(), box.width(), box.height())
    for y in range(max(0, around.top()), min(a.height(), around.bottom()), 2):
        for x in range(max(0, around.left()), min(a.width(), around.right()), 2):
            if (box.left() - margin <= x <= box.right() + margin
                    and box.top() - margin <= y <= box.bottom() + margin):
                continue
            if a.pixel(x, y) != b.pixel(x, y):
                n += 1
    return n


def sides(img, box, rgb):
    """For each side of the box, whether pixels of the colour lie along it"""
    out = {}
    for name, pts in (
            ("top", [(x, box.top()) for x in range(box.left() + 4, box.right() - 4, 2)]),
            ("bottom", [(x, box.bottom()) for x in range(box.left() + 4, box.right() - 4, 2)]),
            ("left", [(box.left(), y) for y in range(box.top() + 4, box.bottom() - 4, 2)]),
            ("right", [(box.right(), y) for y in range(box.top() + 4, box.bottom() - 4, 2)])):
        hits = 0
        for x, y in pts:
            if any(near_colour(img.pixel(x + dx, y + dy), rgb)
                   for dx in range(-5, 6) for dy in range(-5, 6)
                   if 0 <= x + dx < img.width() and 0 <= y + dy < img.height()):
                hits += 1
        out[name] = (hits, len(pts))
    return out


def coloured(img, box, rgb, margin=8):
    """How many pixels of the colour on the plane's corner and around it"""
    n = 0
    for y in range(max(0, box.top() - margin), min(img.height(), box.bottom() + margin)):
        for x in range(max(0, box.left() - margin), min(img.width(), box.right() + margin)):
            if near_colour(img.pixel(x, y), rgb):
                n += 1
    return n


def start():
    # GT_RENDER_TYPE: "Legacy" draws through the render cache's own OpenGL
    # renderer, unset through the render engine (bgfx)
    kind = os.environ.get("GT_RENDER_TYPE")
    if kind:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render").SetString("Type", kind)
    note("INFO render type %r" % FreeCAD.ParamGet(
        "User parameter:BaseApp/Preferences/View/Render").GetString("Type", "Default"))
    VIEW.SetBool("ShowNaviCube", False)
    VIEW.SetBool("UseNavigationAnimations", False)
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    box = doc.addObject("Part::Box", "Under")
    box.Length, box.Width, box.Height = 200, 200, 5
    box.Placement.Base = FreeCAD.Vector(-100, -100, -40)
    doc.recompute()
    body.Origin.ViewObject.Visibility = True
    for f in body.Origin.OriginFeatures:
        f.ViewObject.Visibility = True
    v = view()
    v.viewTop()
    v.fitAll()


def find_plane():
    width, height = view().getSize()
    hits = []
    for y in range(0, height, 4):
        for x in range(0, width, 4):
            if (picked(x, y) or "").startswith("XY_Plane"):
                hits.append((x, y))
    if not check("the XY plane is somewhere to point at", len(hits) > 4, len(hits)):
        STEPS[:] = []
        return
    xs = [h[0] for h in hits]
    ys = [h[1] for h in hits]
    STATE["bbox"] = (min(xs), min(ys), max(xs), max(ys))
    # on its edge, where its line is: the left side, halfway up (the face
    # in from the edges has the box behind it, which is picked there until
    # the plane is highlighted)
    STATE["edge"] = (min(xs) + 1, (min(ys) + max(ys)) // 2)
    STATE["middle"] = ((min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2)
    note("INFO the XY plane picked at %d points, from %s to %s; middle %s, the box there: %s" % (
        len(hits), (min(xs), min(ys)), (max(xs), max(ys)), STATE["middle"],
        picked(*STATE["middle"])))
    FreeCADGui.Selection.clearSelection()
    move(5, 5)
    STATE["rest"] = dump("0-rest")
    box = img_box()
    note("INFO the plane drawn at rest: %s in %s; picked %s" % (
        box.getRect() if box is not None else None, STATE.get("border"),
        picked_box().getRect()))
    # not blind: no outline found, nothing to sample along
    if not check("the plane's outline is found in the picture at rest",
                 box is not None and box.width() >= 8 and box.height() >= 8,
                 box.getRect() if box is not None else None):
        STEPS[:] = []


def picked_box():
    """Where the plane was picked, in image coordinates (y down)"""
    x0, y0, x1, y1 = STATE["bbox"]
    h = STATE["rest"].height()
    return QtCore.QRect(QtCore.QPoint(x0, h - 1 - y1), QtCore.QPoint(x1, h - 1 - y0))


def drawn_box():
    """The plane's corner as drawn at rest, image coordinates (y down), or
    None. Its picks fall short of it where an origin axis lies along it --
    from the top the X axis on the bottom side, the Y axis on the left --
    by about the pick radius (9 and 10 px on the Mac mini's short view,
    past the sides' +-5 sampling). So the box is the plane's own border:
    the colour most drawn near the picks that is not the ground, and of
    its pixels the outermost rows and columns that run most of the way
    across -- an axis going on past the plane adds a row or column of a
    few pixels only."""
    img = STATE["rest"]
    near = picked_box().adjusted(-12, -12, 12, 12).intersected(img.rect())
    ground = QtGui.QColor(img.pixel(near.left(), near.top()))
    counts = {}
    for y in range(near.top(), near.bottom() + 1):
        for x in range(near.left(), near.right() + 1):
            c = QtGui.QColor(img.pixel(x, y))
            rgb = (c.red(), c.green(), c.blue())
            if max(rgb) - min(rgb) < 80 or near_colour(img.pixel(x, y), (
                    ground.red(), ground.green(), ground.blue())):
                continue
            counts[rgb] = counts.get(rgb, 0) + 1
    if not counts:
        return None
    border = max(counts, key=counts.get)
    rows, cols = {}, {}
    for y in range(near.top(), near.bottom() + 1):
        for x in range(near.left(), near.right() + 1):
            if near_colour(img.pixel(x, y), border):
                rows[y] = rows.get(y, 0) + 1
                cols[x] = cols.get(x, 0) + 1
    if not rows:
        return None
    full_rows = [y for y, n in rows.items() if n >= 0.6 * max(rows.values())]
    full_cols = [x for x, n in cols.items() if n >= 0.6 * max(cols.values())]
    box = QtCore.QRect(QtCore.QPoint(min(full_cols), min(full_rows)),
                       QtCore.QPoint(max(full_cols), max(full_rows)))
    STATE["border"] = border
    return box


def img_box():
    """The plane's corner in image coordinates (y down): as drawn at rest
    (drawn_box()), found once"""
    if "box" not in STATE:
        STATE["box"] = drawn_box()
    return STATE["box"]


def hover_edge():
    # glided in from outside, then a pixel at a time across the edge's line
    # (found on a grid of four)
    x, y = STATE["edge"]
    glide((x - 40, y), (x - 4, y), 6)
    for dx in range(-4, 5):
        move(x + dx, y)
        if "XY_Plane" in (presel() or ""):
            STATE["edge"] = (x + dx, y)
            break
    check("the pointer on the XY plane's edge preselects it",
          "XY_Plane" in (presel() or ""), presel())
    img = dump("1-preselected")
    box = img_box()
    n = changed_outside(STATE["rest"], img, box)
    check("preselected, the plane keeps its size: outside its corner the picture is as it was",
          n < 40, "%d pixels changed outside %s" % (n, box.getRect()))
    hl = colour("HighlightColor", 0xE1E114FF)
    s = sides(img, box, hl)
    note("INFO preselection colour %s along the sides: %s; %d pixels of it on the plane" % (
        hl, s, coloured(img, box, hl)))
    check("preselected, the preselection colour runs along all four sides",
          all(h >= t * 0.5 for h, t in s.values()), s)


def across():
    glide(STATE["edge"], STATE["middle"])
    check("the pointer brought across the face to its middle keeps it preselected",
          "XY_Plane" in (presel() or ""),
          "%s; a pick there now finds %s" % (presel(), picked(*STATE["middle"])))


def click():
    win = mw().windowHandle()
    p = to_window(*STATE["edge"])
    QtTest.QTest.mouseMove(win, p)
    pump(0.1)
    QtTest.QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(0.5)
    sel = [o.Name for o in FreeCADGui.Selection.getSelection()]
    check("clicked, it is selected", any(n.startswith("XY_Plane") for n in sel), sel)
    move(5, 5)
    pump(0.5)
    img = dump("2-selected")
    box = img_box()
    n = changed_outside(STATE["rest"], img, box)
    check("selected, the plane keeps its size", n < 40,
          "%d pixels changed outside %s" % (n, box.getRect()))
    sc = colour("SelectionColor", 0x1CAD1CFF)
    s = sides(img, box, sc)
    note("INFO selection colour %s along the sides: %s; %d pixels of it on the plane" % (
        sc, s, coloured(img, box, sc)))
    check("selected, the selection colour runs along all four sides",
          all(h >= t * 0.5 for h, t in s.values()), s)
    check("the pointer taken off, nothing is preselected", presel() is None, presel())


def axis():
    """The X axis: hovered, then clicked, coloured along its length"""
    FreeCADGui.Selection.clearSelection()
    move(5, 5)
    width, height = view().getSize()
    hits = [(x, y) for y in range(0, height, 2) for x in range(0, width, 2)
            if (picked(x, y) or "").startswith("X_Axis")]
    if not check("the X axis is somewhere to point at", len(hits) > 4, len(hits)):
        return
    # the axis's own pixels: its row, from the picks
    ys = sorted(h[1] for h in hits)
    row = ys[len(ys) // 2]
    xs = sorted(h[0] for h in hits if abs(h[1] - row) <= 1)
    spot = (xs[len(xs) // 2], row)
    glide((spot[0], spot[1] + 40), spot, 6)
    for dy in range(-3, 4):
        move(spot[0], row + dy)
        if "X_Axis" in (presel() or ""):
            spot = (spot[0], row + dy)
            break
    check("the pointer on the X axis preselects it", "X_Axis" in (presel() or ""), presel())

    # the axis as it is drawn at rest, in its own red, near its row: the
    # part clear of the side-on XZ plane's edge, which lies on it to the
    # plane's corner and is drawn over it on both renderers
    move(5, 5)
    rest = dump("5-axis-rest")
    hr = rest.height()
    red = [x for x in range(rest.width())
           if any(near_colour(rest.pixel(x, hr - 1 - row + dy), (255, 0, 0))
                  for dy in range(-3, 4) if 0 <= hr - 1 - row + dy < hr)]
    # the line's own run: its red label lies past its end
    run = red[:1]
    for x in red[1:]:
        if x - run[-1] > 2:
            break
        run.append(x)
    red = run
    note("INFO the X axis drawn in red at rest from x %s to %s" % (
        red and min(red), red and max(red)))
    # where the XZ plane's edge lies on it: from the origin to the red run
    # (entry 243, the reporter: "I thought highlighted line always render on
    # top with the highest priority, preselection higher then selection")
    # the axis's own line starts a little out from the origin
    xaxis = [o for o in FreeCAD.ActiveDocument.Objects if o.Name.startswith("X_Axis")][0]
    start = xaxis.ViewObject.getBoundingBox().XMin
    ox = int(round(view().getPointOnScreen(FreeCAD.Vector(start, 0, 0))[0]))
    under = list(range(ox + 3, min(red) - 2)) if red else []
    note("INFO the axis's line starts at x %d; the plane's edge over it from x %s to %s" % (
        ox, under and min(under), under and max(under)))
    move(*spot)

    def along(img, rgb, cols=None):
        h = img.height()
        cols = red if cols is None else cols
        lit = 0
        for x in cols:
            if any(near_colour(img.pixel(x, h - 1 - row + dy), rgb) for dy in range(-3, 4)
                   if 0 <= h - 1 - row + dy < h):
                lit += 1
        return lit, len(cols)

    hl = colour("HighlightColor", 0xE1E114FF)
    img = dump("5-axis-preselected")
    lit, n = along(img, hl)
    if STATE.get("engine") is False:
        note("SKIP the X axis preselected is in the preselection colour along its length "
             "(the bgfx backend's fix): the engine is not drawing here")
    else:
        check("the X axis preselected is in the preselection colour along its length",
              n > 0 and lit >= 0.9 * n, "%d of %d columns" % (lit, n))
    lit, n = along(img, hl, under)
    check("... and where the XZ plane's edge lies on it: the highlight on top",
          n > 0 and lit >= 0.9 * n, "%d of %d columns" % (lit, n))
    win = mw().windowHandle()
    QtTest.QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, to_window(*spot))
    pump(0.5)
    move(5, 5)
    pump(0.5)
    sel = [o.Name for o in FreeCADGui.Selection.getSelection()]
    check("clicked, the X axis is selected", any(n.startswith("X_Axis") for n in sel), sel)
    sc = colour("SelectionColor", 0x1CAD1CFF)
    img = dump("6-axis-selected")
    lit, n = along(img, sc)
    if STATE.get("engine") is False:
        note("SKIP the X axis selected is in the selection colour along its length "
             "(the bgfx backend's fix): the engine is not drawing here")
    else:
        check("the X axis selected is in the selection colour along its length",
              n > 0 and lit >= 0.9 * n, "%d of %d columns" % (lit, n))
    lit, n = along(img, sc, under)
    check("... and where the XZ plane's edge lies on it: the selection on top",
          n > 0 and lit >= 0.9 * n, "%d of %d columns" % (lit, n))
    # selected and preselected again: the preselection over the selection
    move(*spot)
    pump(0.3)
    img = dump("7-axis-selected-preselected")
    lit, n = along(img, hl, red + under)
    check("selected and preselected: the preselection colour over the selection's",
          n > 0 and lit >= 0.9 * n, "%d of %d columns" % (lit, n))
    move(5, 5)
    FreeCADGui.Selection.clearSelection()


def box_face():
    """For the eye: the box's top face preselected and selected, under the
    same settings, beside the plane's pictures (crops of both saved)"""
    FreeCADGui.Selection.clearSelection()
    x0, y0, x1, y1 = STATE["bbox"]
    spot = (x0 - 3 * (x1 - x0) // 2, (y0 + y1) // 2)
    move(*spot)
    note("INFO the box's face under the pointer: %s" % presel())
    img = dump("3-box-preselected")
    win = mw().windowHandle()
    p = to_window(*spot)
    QtTest.QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(0.5)
    move(5, 5)
    pump(0.5)
    img2 = dump("4-box-selected")
    h = img.height()
    box = QtCore.QRect(QtCore.QPoint(spot[0] - 60, h - 1 - spot[1] - 60), QtCore.QSize(120, 120))
    plane = img_box().adjusted(-20, -20, 20, 20)
    for name, im, r in (("crop-plane-preselected", QtGui.QImage(os.path.join(OUT, "1-preselected.png")), plane),
                        ("crop-plane-selected", QtGui.QImage(os.path.join(OUT, "2-selected.png")), plane),
                        ("crop-box-preselected", img, box), ("crop-box-selected", img2, box)):
        im.copy(r).save(os.path.join(OUT, name + ".png"))
    FreeCADGui.Selection.clearSelection()


def finish():
    FreeCADGui.Selection.clearSelection()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    QtCore.QTimer.singleShot(1500, advance)


STEPS[:] = [start, which_drawing, find_plane, hover_edge, across, click, axis, box_face]
QtCore.QTimer.singleShot(3000, advance)
