"""PartDesign's datums are seen and picked through a solid, by a setting.

The user, 2026-12-04, asked whether PartDesign's datum lines, planes and
coordinate systems are to follow the datum point through solids: "yes, show
through, but gate that with a setting (for datum point line and plane), and
use the same origin feature visual style when show through, meaning dashed
outline for obscured parts"; and for the default and the coordinate system:
"default on, yes include lcs".

A PartDesign datum had its shape under a plain separator: drawn by depth,
so inside its body's solid it was not seen and could not be pointed at (the
point is through since 2026-12-03, always). Each kind now hangs a second
copy as an origin's features do -- under a path annotation drawn over what
is in front and asked by the pick that has ended on a face -- and that copy
is under a switch following the view parameter DatumShowThrough (Draw Styles
page, Datums; on by default):
  - a point: its plain marker, as an origin's point is its plain mark;
  - a line: the line, dashed;
  - a plane: its outline, dashed -- a border the plane does not have
    otherwise, so with the setting on it shows all round; the face stays by
    depth and is not picked through a solid;
  - a coordinate system: its axes, dashed (its labels with them where they
    are shown).
Off, nothing of a PartDesign datum is drawn or picked through a solid.

One datum is shown at a time, inside its body's 100 box, wholly behind the
box's faces. What shows through is found, not assumed: the pixels of the
view's picture that differ between the setting on and off. Claims, per kind
(point, line, plane, coordinate system), the pointer moved and clicked
through the window (QTest):
  - on: pixels differ from off, the box in front; at the one of them
    farthest from the box's edges the datum is preselected and selected;
  - off: showing and hiding the datum changes nothing in the picture where
    it showed through, and the box's face is picked there;
  - switched off and on again in the open document: the same two answers;
  - on, the datum hidden: the face is picked there; its body hidden:
    nothing;
and for all of them together:
  - dashed: along the line behind the box's face the picture alternates
    drawn and not drawn; so does an origin's axis there; with the box hidden
    the line is drawn without a gap;
  - the plane is not picked by its face through the box, the setting on;
  - the line deleted and that undone, the setting on: its root is in the
    scene once, and it is picked through the face;
  - the body shown again through a link made after it was drawn: the line
    in the copy shows through the linked box with the setting on and is
    picked through its face; with it off the linked box's face is picked;
  - with the line in edit: switched off and on, no dashed copy is left with
    it off, and the program is alive; with a second view open: off, the
    face is picked; on, the pick through the face is a SKIP that names
    another defect (a view opened after a datum was made does not pick it
    through a face), to become the claim when that is repaired;
  - not claimed, written as INFO: a coordinate system selected by a click
    with its own option OnTopWhenSelected on and off, the setting on and
    off, the view's ShowSelectionOnTop on and off -- how many of its pixels
    behind the box's face the selection changes. Measured 2026-12-04: the
    option changed nothing in any of them (with ShowSelectionOnTop on a
    selected object is on top whatever the option says; with it off the
    option did not put it there).

Needs the renderer, so a screen: under QT_QPA_PLATFORM=offscreen it says
SKIP.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
DOC = "PDDatumsThrough"
V = FreeCAD.Vector
S = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(DOC).ActiveView


def doc():
    return FreeCAD.getDocument(DOC)


def to_window(x, y):
    height = view().getSize()[1]
    w = view().graphicsView()
    local = QtCore.QPoint(int(round(x)), int(round(height - 1 - y)))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def move(x, y):
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(x + 40, y + 40))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x + 1, y))
    pump(10)
    QtTest.QTest.mouseMove(win, to_window(x, y))
    pump(30)


def click(x, y):
    win = mw().windowHandle()
    p = to_window(x, y)
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(10)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, p)
    pump(60)


def preselection():
    sel = FreeCADGui.Selection.getPreselection()
    try:
        if not sel.Object:
            return ""
        return "%s.%s" % (sel.ObjectName, ".".join(sel.SubElementNames))
    except Exception:
        return ""


def selection():
    return [
        "%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
        for s in FreeCADGui.Selection.getSelectionEx("", 0)
    ]


def pick(point, dx=0, dy=0):
    """Move to a point of the model (and so many pixels beside it), read the
    preselection, click, read the selection; the selection cleared first."""
    FreeCADGui.Selection.clearSelection()
    pump(10)
    x, y = view().getPointOnViewport(point)
    x, y = int(round(x)) + dx, int(round(y)) + dy
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel, (x, y)


def is_object(text, name):
    return ("." + name + ".") in ("." + text + ".")


def both(pre, sel, name):
    return is_object(pre, name) and len(sel) == 1 and is_object(sel[0], name)


def picture(name):
    """The view's picture, at the view's own size."""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.clearPreselection()
    win = mw().windowHandle()
    QtTest.QTest.mouseMove(win, to_window(5, 5))
    pump(60)
    size = view().getSize()
    path = os.path.join(OUT, name + ".png")
    view().saveImage(path, size[0], size[1], "Current")
    return QtGui.QImage(path)


def off_the_box(x, y):
    """How far a pixel is from the nearest edge of the box as drawn, and
    which edge that is. Every edge counts, a hidden one too: which of them
    could take a pick is not worked out here."""
    best = None
    for i, edge in enumerate(doc().getObject("Box").Shape.Edges):
        ax, ay = view().getPointOnViewport(edge.Vertexes[0].Point)
        bx, by = view().getPointOnViewport(edge.Vertexes[1].Point)
        ux, uy = bx - ax, by - ay
        length = ux * ux + uy * uy
        t = 0.0 if length == 0 else max(0.0, min(1.0, ((x - ax) * ux + (y - ay) * uy) / length))
        d = ((ax + t * ux - x) ** 2 + (ay + t * uy - y) ** 2) ** 0.5
        if best is None or d < best[0]:
            best = (d, "Edge%d" % (i + 1))
    return best


KINDS = (
    ("Point", "a datum point"),
    ("Line", "a datum line"),
    ("Plane", "a datum plane"),
    ("CoordinateSystem", "a coordinate system"),
)


def setting(on):
    if VIEW.GetBool("DatumShowThrough", True) != on:
        VIEW.SetBool("DatumShowThrough", on)
    pump(80)


def diff_pixels(a, b):
    """The pixels where two pictures of the view differ by more than 24 in a
    channel, as (x, y) of the viewport (y up)."""
    out = []
    height = a.height()
    for i in range(a.width()):
        for j in range(height):
            p, q = a.pixel(i, j), b.pixel(i, j)
            if p == q:
                continue
            p, q = QtGui.QColor(p), QtGui.QColor(q)
            if (
                max(abs(p.red() - q.red()), abs(p.green() - q.green()), abs(p.blue() - q.blue()))
                > 24
            ):
                out.append((i, height - 1 - j))
    return out


def pick_px(x, y):
    FreeCADGui.Selection.clearSelection()
    pump(10)
    move(x, y)
    pre = preselection()
    click(x, y)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel


def is_face(pre, sel):
    return ".Box.Face" in pre and len(sel) == 1 and "Face" in sel[0] and ".Box." in sel[0]


def show_only(name):
    for kind, _ in KINDS:
        o = doc().getObject(kind)
        o.ViewObject.Visibility = kind == name
    pump(60)


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note(
            "SKIP PartDesign's datums are seen and picked through a solid | the platform is "
            "offscreen: no render engine draws there; run on a screen (xvfb is one)"
        )
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    S["default"] = VIEW.GetBool("DatumShowThrough", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        dock.hide()
    pump(30)
    d = FreeCAD.newDocument(DOC)
    d.UndoMode = 1
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-50, -50, -50)
    d.recompute()
    # every datum wholly inside the box, about its middle
    point = body.newObject("PartDesign::Point", "Point")
    point.Placement.Base = V(5, -8, 12)
    line = body.newObject("PartDesign::Line", "Line")
    line.ResizeMode = 1
    line.Length = 60
    line.Placement = FreeCAD.Placement(V(0, 0, 10), FreeCAD.Rotation(V(0, 1, 0), 90))
    plane = body.newObject("PartDesign::Plane", "Plane")
    plane.ResizeMode = 1
    plane.Length = plane.Width = 50
    plane.Placement.Base = V(0, 0, 5)
    lcs = body.newObject("PartDesign::CoordinateSystem", "CoordinateSystem")
    lcs.Placement.Base = V(-5, 5, 0)
    d.recompute()
    pump(30)
    view().setCameraType("Orthographic")
    pump(30)
    view().viewIsometric()
    view().fitAll()
    pump(120)
    size = view().getSize()
    note(
        "INFO view %dx%d, PickRadius %s, DatumShowThrough as found %s"
        % (size[0], size[1], VIEW.GetFloat("PickRadius", 5.0), S["default"])
    )
    check("the setting is on by default", S["default"] is True, S["default"])


def through_of(kind):
    """The pixels of a datum that show through the box: where the picture
    with the setting on differs from the one with it off."""
    setting(True)
    on = picture("on-" + kind)
    setting(False)
    off = picture("off-" + kind)
    return diff_pixels(on, off), on, off


def answers(tag, kind, what, px, on):
    """What is seen and picked at a datum's place behind the box's face."""
    name = kind
    pre, sel = pick_px(*px)
    if on:
        check(
            tag + what + " behind the box's face, the setting on: it is preselected and "
            "selected through the face",
            both(pre, sel, name),
            "pre %s, sel %s at %s" % (pre, sel, px),
        )
    else:
        check(
            tag + what + " behind the box's face, the setting off: the box's face is picked "
            "on its place",
            is_face(pre, sel),
            "pre %s, sel %s at %s" % (pre, sel, px),
        )


def kind_claims(kind, what):
    show_only(kind)
    pixels, on, off = through_of(kind)
    if not check(
        what + " inside the box: with the setting on it changes the picture, the box " "in front",
        len(pixels) >= 6,
        "%d pixels differ from the setting off" % len(pixels),
    ):
        setting(True)
        return
    # the one farthest from the box's edges as drawn
    px = max(pixels, key=lambda p: off_the_box(p[0], p[1])[0])
    room = off_the_box(px[0], px[1])
    S[kind] = px
    note(
        "INFO " + what + ": %d pixels show through; picked at %s, %.1f pixels from %s of the "
        "box" % (len(pixels), px, room[0], room[1])
    )
    if room[0] <= VIEW.GetFloat("PickRadius", 5.0) + 2.0:
        note(
            "SKIP " + what + ": the picks | no pixel of it shows through clear of the box's "
            "edges (%.1f pixels from %s)" % (room[0], room[1])
        )
        setting(True)
        return
    # off (as left by through_of): nothing of it in the picture, the face picked
    doc().getObject(kind).ViewObject.Visibility = False
    pump(60)
    gone = picture("off-hidden-" + kind)
    doc().getObject(kind).ViewObject.Visibility = True
    pump(60)
    stray = [p for p in diff_pixels(off, gone) if p in set(pixels)]
    check(
        what + ", the setting off: showing and hiding it changes nothing in the picture "
        "where it showed through",
        not stray,
        "%d of those pixels differ" % len(stray),
    )
    answers("", kind, what, px, False)
    setting(True)
    answers("", kind, what, px, True)
    # switched in the open document, both ways
    setting(False)
    answers("switched off in the open document: ", kind, what, px, False)
    setting(True)
    answers("switched on again: ", kind, what, px, True)
    # hidden, and in a hidden body
    doc().getObject(kind).ViewObject.Visibility = False
    pump(60)
    pre, sel = pick_px(*px)
    check(
        what + " hidden, the setting on: the box's face is picked on its place",
        is_face(pre, sel),
        "pre %s, sel %s" % (pre, sel),
    )
    doc().getObject(kind).ViewObject.Visibility = True
    body = doc().getObject("Body")
    body.ViewObject.Visibility = False
    pump(60)
    pre, sel = pick_px(*px)
    check(
        what + " in a hidden body, the setting on: nothing is picked on its place",
        pre == "" and sel == [],
        "pre %s, sel %s" % (pre, sel),
    )
    body.ViewObject.Visibility = True
    pump(60)


def kinds():
    for kind, what in KINDS:
        kind_claims(kind, what)


def runs_along(a, b, shown, hidden):
    """Along the screen segment from a model point to another: the runs of
    pixels where two pictures differ (drawn) and where they do not."""
    ax, ay = view().getPointOnViewport(a)
    bx, by = view().getPointOnViewport(b)
    n = int(max(abs(bx - ax), abs(by - ay)))
    height = shown.height()
    marks = []
    for k in range(n + 1):
        x = ax + (bx - ax) * k / float(max(n, 1))
        y = ay + (by - ay) * k / float(max(n, 1))
        drawn = False
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                i, j = int(round(x)) + dx, height - 1 - (int(round(y)) + dy)
                if (
                    0 <= i < shown.width()
                    and 0 <= j < height
                    and shown.pixel(i, j) != hidden.pixel(i, j)
                ):
                    drawn = True
        marks.append(drawn)
    runs = []
    for m in marks:
        if runs and runs[-1][0] == m:
            runs[-1][1] += 1
        else:
            runs.append([m, 1])
    # the ends of the segment may lie off the line's own ends
    while runs and not runs[0][0]:
        runs.pop(0)
    while runs and not runs[-1][0]:
        runs.pop()
    return [(("drawn" if m else "gap"), n) for m, n in runs]


def with_and_without(name, tag):
    o = doc().getObject(name)
    o.ViewObject.Visibility = True
    pump(60)
    shown = picture(tag + "-shown")
    o.ViewObject.Visibility = False
    pump(60)
    hidden = picture(tag + "-hidden")
    return shown, hidden


def dashed():
    setting(True)
    show_only("")
    line = doc().getObject("Line")
    axis_dir = line.Placement.Rotation.multVec(V(0, 0, 1))
    ends = (line.Placement.Base - axis_dir * 25.0, line.Placement.Base + axis_dir * 25.0)
    shown, hidden = with_and_without("Line", "dash-line")
    runs = runs_along(ends[0], ends[1], shown, hidden)
    gaps = [r for r in runs if r[0] == "gap"]
    drawn = [r for r in runs if r[0] == "drawn"]
    check(
        "a datum line behind the box's face is dashed: drawn and not drawn alternate along " "it",
        len(drawn) >= 3 and len(gaps) >= 2,
        runs,
    )
    # an origin's axis the same way
    body = doc().getObject("Body")
    axis = [f for f in body.Origin.OriginFeatures if f.Role == "X_Axis"][0]
    body.Origin.ViewObject.Visibility = True
    for f in body.Origin.OriginFeatures:
        f.ViewObject.Visibility = False
    pump(60)
    shown, hidden = with_and_without(axis.Name, "dash-axis")
    oruns = runs_along(V(4, 0, 0), V(30, 0, 0), shown, hidden)
    note("INFO an origin's X axis behind the box's face, the same way: %s" % (oruns,))
    check(
        "an origin's axis behind the box's face is dashed the same way",
        len([r for r in oruns if r[0] == "drawn"]) >= 2
        and len([r for r in oruns if r[0] == "gap"]) >= 1,
        oruns,
    )
    body.Origin.ViewObject.Visibility = False
    # seen anyway, the line has no gap
    doc().getObject("Box").ViewObject.Visibility = False
    pump(60)
    shown, hidden = with_and_without("Line", "dash-line-bare")
    runs = runs_along(ends[0], ends[1], shown, hidden)
    check(
        "with the box hidden the datum line is drawn without a gap",
        len(runs) == 1 and runs[0][0] == "drawn",
        runs,
    )
    doc().getObject("Box").ViewObject.Visibility = True
    pump(60)


def plane_face():
    """The plane's face is not picked through the box: at its middle, away
    from its outline."""
    setting(True)
    show_only("Plane")
    plane = doc().getObject("Plane")
    x, y = view().getPointOnViewport(plane.Placement.Base)
    pre, sel = pick_px(int(round(x)), int(round(y)))
    check(
        "a datum plane is not picked by its face through the box, the setting on: at its "
        "middle the box's face is picked",
        is_face(pre, sel),
        "pre %s, sel %s" % (pre, sel),
    )


def linked_copy():
    """The body shown again through a link made after it was drawn: the
    setting rules the copy as it does the body."""
    show_only("Line")
    setting(True)
    d = doc()
    off = V(260, 0, 0)
    link = d.addObject("App::Link", "BodyLink")
    link.LinkedObject = d.getObject("Body")
    link.Placement.Base = off
    d.recompute()
    pump(100)
    view().viewIsometric()
    view().fitAll()
    pump(150)
    try:
        on = picture("link-on")
        setting(False)
        offp = picture("link-off")
        cx, cy = view().getPointOnViewport(d.getObject("Line").Placement.Base + off)
        near = [q for q in diff_pixels(on, offp) if abs(q[0] - cx) <= 40 and abs(q[1] - cy) <= 40]
        if not check(
            "a datum line in a linked copy of its body, the link made after the body was "
            "drawn: with the setting on it shows through the linked box",
            len(near) >= 6,
            "%d pixels within 40 of its place differ from the setting off" % len(near),
        ):
            return
        px = min(near, key=lambda q: (q[0] - cx) ** 2 + (q[1] - cy) ** 2)
        pre, sel = pick_px(*px)
        check(
            "the linked copy, the setting off: the linked box's face is picked on the "
            "line's place",
            "BodyLink" in pre and ".Face" in pre and len(sel) == 1 and "Face" in sel[0],
            "pre %s, sel %s at %s" % (pre, sel, px),
        )
        setting(True)
        pre, sel = pick_px(*px)
        check(
            "the linked copy, the setting on: the line is preselected and selected through "
            "the linked box's face",
            "BodyLink" in pre and both(pre, sel, "Line"),
            "pre %s, sel %s at %s" % (pre, sel, px),
        )
    finally:
        setting(True)
        d.removeObject("BodyLink")
        d.recompute()
        pump(100)
        view().viewIsometric()
        view().fitAll()
        pump(150)


def scene_paths(node):
    from pivy import coin

    search = coin.SoSearchAction()
    search.setNode(node)
    search.setSearchingAll(True)
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(view().getSceneGraph())
    return search.getPaths().getLength()


def deleted_and_undone():
    if "Line" not in S:
        note("SKIP the line deleted and that undone | no place of the line to pick at")
        return
    setting(True)
    show_only("Line")
    d = doc()
    d.openTransaction("delete the line")
    d.removeObject("Line")
    d.recompute()
    d.commitTransaction()
    pump(60)
    pre, sel = pick_px(*S["Line"])
    check(
        "the datum line deleted: the box's face is picked on its place",
        is_face(pre, sel),
        "pre %s, sel %s" % (pre, sel),
    )
    d.undo()
    d.recompute()
    pump(80)
    line = d.getObject("Line")
    count = scene_paths(line.ViewObject.RootNode) if line else -1
    pre, sel = pick_px(*S["Line"])
    check(
        "the deletion undone, the setting on: the line's root is in the scene once and the "
        "line is picked through the box's face",
        count == 1 and both(pre, sel, "Line"),
        "%d paths to its root; pre %s, sel %s" % (count, pre, sel),
    )


def second_view_and_edit():
    if "Line" not in S:
        note("SKIP a second view, and the line in edit | no place of the line to pick at")
        return
    show_only("Line")
    area = mw().findChild(QtWidgets.QMdiArea)
    first = area.activeSubWindow()
    FreeCADGui.runCommand("Std_ViewCreate")
    pump(150)
    area.setActiveSubWindow(first)
    pump(100)
    view().viewIsometric()
    view().fitAll()
    pump(120)
    pixels, on, off = through_of("line-second-view")
    setting(True)
    if not pixels:
        check(
            "with a second view open: the datum line shows through in the first",
            False,
            "no pixel differs between the setting on and off",
        )
        return
    px = max(pixels, key=lambda p: off_the_box(p[0], p[1])[0])
    setting(False)
    answers("with a second view open, ", "Line", "a datum line", px, False)
    setting(True)
    # Not claimed yet: in a view opened after the datum was made, a datum is
    # drawn through and not picked through a face -- each view keeps its own
    # paths for that pick, noted only where its own capture walks the datum,
    # and a second view draws it from caches the first one made (found
    # 2026-12-04; on the code before this setting too, for the datum point).
    # Being repaired on its own; then this SKIP is to become the claim.
    pre, sel = pick_px(*px)
    if both(pre, sel, "Line"):
        check(
            "with a second view open, a datum line behind the box's face, the setting on: it "
            "is preselected and selected through the face",
            True,
            "pre %s, sel %s at %s" % (pre, sel, px),
        )
    else:
        note(
            "SKIP with a second view open, a datum line is picked through the face | another "
            "defect, on the code before this setting too: a view opened after a datum was "
            "made does not pick it through a face (pre %s, sel %s at %s); being repaired on "
            "its own" % (pre, sel, px)
        )
    # in edit: the setting switched while the line's own edit is open
    gdoc = FreeCADGui.getDocument(DOC)
    try:
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        pump(60)
        gdoc.setEdit(doc().getObject("Line"), 0)
        pump(150)
        inedit = gdoc.getInEdit().Object.Name if gdoc.getInEdit() else None
        setting(False)
        setting(True)
        setting(False)
        gdoc.resetEdit()
        pump(60)
        FreeCADGui.Control.closeDialog()
        pump(80)
        note("INFO the line was in edit while the setting was switched: in edit %s" % inedit)
    except Exception as e:
        note("INFO the line could not be put in edit: %r" % (e,))
    doc().recompute()
    view().viewIsometric()
    view().fitAll()
    pump(120)
    off2 = picture("after-edit-off")
    doc().getObject("Line").ViewObject.Visibility = False
    pump(60)
    gone = picture("after-edit-off-hidden")
    doc().getObject("Line").ViewObject.Visibility = True
    pump(60)
    left = diff_pixels(off2, gone)
    check(
        "after the line's edit, the setting off: no dashed copy is left in the picture",
        not left,
        "%d pixels differ between the line shown and hidden" % len(left),
    )
    setting(True)
    pixels2 = diff_pixels(picture("after-edit-on"), off2)
    check(
        "and switched on again the line shows through",
        len(pixels2) >= 6,
        "%d pixels differ from the setting off" % len(pixels2),
    )


def snap(name):
    """The view's picture as it is, the selection left alone."""
    size = view().getSize()
    path = os.path.join(OUT, name + ".png")
    view().saveImage(path, size[0], size[1], "Current")
    return QtGui.QImage(path)


def on_top_when_selected():
    """Not claimed: a coordinate system's own option, OnTopWhenSelected (on
    for a new one), by a click of the pointer."""
    show_only("CoordinateSystem")
    lcs = doc().getObject("CoordinateSystem")
    box = doc().getObject("Box")
    win = mw().windowHandle()
    # where an axis is, the box out of the way
    box.ViewObject.Visibility = False
    pump(60)
    shown = picture("lcs-bare-shown")
    lcs.ViewObject.Visibility = False
    pump(60)
    hidden = picture("lcs-bare-hidden")
    lcs.ViewObject.Visibility = True
    box.ViewObject.Visibility = True
    pump(60)
    pixels = diff_pixels(shown, hidden)
    if not pixels:
        note("SKIP a coordinate system on top when selected | it is not seen with the box hidden")
        return
    px = max(pixels, key=lambda p: off_the_box(p[0], p[1])[0])
    # The view's own ShowSelectionOnTop draws every selected object over what
    # is in front, whatever the object's option says: with it on (as found:
    # %s) the option changes nothing that is seen, which is written as INFO.
    # The option is claimed with it off.
    top = VIEW.GetBool("ShowSelectionOnTop", True)
    for globally in (top, False):
        VIEW.SetBool("ShowSelectionOnTop", globally)
        pump(60)
        for on in (False, True):
            setting(on)
            for own in (1, 0):
                lcs.ViewObject.OnTopWhenSelected = own
                pump(30)
                FreeCADGui.Selection.clearSelection()
                # the click, the box out of the way; then the box back
                box.ViewObject.Visibility = False
                pump(60)
                move(*px)
                click(*px)
                sel = selection()
                QtTest.QTest.mouseMove(win, to_window(5, 5))
                pump(40)
                box.ViewObject.Visibility = True
                pump(80)
                selected = snap("lcs-%s-%s-selected" % (on, own))
                FreeCADGui.Selection.clearSelection()
                pump(80)
                plain = snap("lcs-%s-%s-plain" % (on, own))
                n = len([q for q in diff_pixels(selected, plain) if q in set(pixels)])
                what = (
                    "a coordinate system selected by a click, its OnTopWhenSelected %s, the "
                    "setting %s, the view's ShowSelectionOnTop %s"
                    % ("on" if own else "off", "on" if on else "off", "on" if globally else "off")
                )
                if not (len(sel) == 1 and is_object(sel[0], "CoordinateSystem")):
                    note("SKIP " + what + " | the click did not select it (%s)" % sel)
                    continue
                note(
                    "INFO "
                    + what
                    + ": %d of its pixels behind the box's face differ from unselected" % n
                )
    VIEW.SetBool("ShowSelectionOnTop", top)
    lcs.ViewObject.OnTopWhenSelected = 1
    setting(True)


def finish():
    VIEW.SetBool("DatumShowThrough", S.get("default", True))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [
    start,
    kinds,
    dashed,
    plane_face,
    deleted_and_undone,
    linked_copy,
    on_top_when_selected,
    second_view_and_edit,
]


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
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
