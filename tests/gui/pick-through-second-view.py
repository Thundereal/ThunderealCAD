"""A view opened later picks a datum through a face as the first one does.

Found 2026-12-04: in a 3D view opened after a PartDesign datum point was
made, the point behind its body's face was drawn through the face and not
picked through it -- the face was picked -- until something changed the
datum (it was highlighted in the first view, moved, hidden and shown).
Measured on the code of 08e82e1259 with the pointer moved into the new view
first; with the pointer in the first view first the highlight there made
the new view learn of the datum, which is how it had gone unseen.

Each view's render cache manager kept the paths to the nodes picked through
what is in front of them, noted only where its own capture walked over such
a node. The caches of the nodes are shared by the managers, so a second
view's capture found a datum's caches whole and never walked it. An origin's
features are drawn at a size of the view and so walked by every view. Now
the nodes are known to every manager, and each finds its own paths to them
when it picks (SoFCRenderCacheManager.cpp, doThroughPick()).

The pointer is moved and clicked through the window (QTest) into a view by
that view's own widget; preselection read before the click, selection
after. A body with a 100 box; behind the box's face a PartDesign datum
point, and the origin's X axis. Claims:
  - a second view opened, the pointer into the NEW view first: the origin's
    axis is picked through the face (the control: before as well), and the
    datum point is;
  - then in the first view, both;
  - a datum point of Part made while both views are open: picked through
    the face in the new view first, then in the first;
  - deleted: the face is picked on its place in both;
  - a datum point made hidden, the pointer in the new view on its place (the
    face), then shown: picked through the face in the new view first;
  - the body shown a second time through a link: the body's own datum point
    is picked in both views still, and again when the link is deleted (the
    point behind the LINKED box's face is not picked through it, before as
    after: INFO);
  - a datum point of Part in a group (App::Part) behind the face: picked in
    both views; the group moved: picked at its new place in both; the group
    hidden: the face in both;
  - the datum point hidden in the new view only (the view's own visibility):
    the face there, the point in the first view;
  - a second document with a view of its own, a box at the same place and
    no datum: its face is picked there; the first document closed: the
    second's face still; and the program is alive.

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
DOC = "SecondView"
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


def preselection():
    sel = FreeCADGui.Selection.getPreselection()
    try:
        if not sel.Object:
            return ""
        return "%s.%s" % (sel.ObjectName, ".".join(sel.SubElementNames))
    except Exception:
        return ""


def selection():
    return ["%s.%s" % (s.ObjectName, ".".join(s.SubElementNames))
            for s in FreeCADGui.Selection.getSelectionEx("", 0)]


# 30 behind the middle of the box's top face along the isometric view: far
# from the box's edges as drawn, in a wide view and a narrow one
AT = V(-17, 17, 33)
AXIS = V(18, 0, 0)


def views():
    return FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor")


def window_point(v, model_point):
    x, y = v.getPointOnViewport(model_point)
    w = v.graphicsView()
    height = v.getSize()[1]
    local = QtCore.QPoint(int(round(x)), int(round(height - 1 - y)))
    target = w.viewport() if hasattr(w, "viewport") else w
    return mw().mapFromGlobal(target.mapToGlobal(local)), (int(round(x)), int(round(y)))


def pick_in(v, model_point):
    """Move into a view to a point of the model, read the preselection,
    click, read the selection; the selection cleared first and after."""
    win = mw().windowHandle()
    at, pixel = window_point(v, model_point)
    FreeCADGui.Selection.clearSelection()
    pump(10)
    QtTest.QTest.mouseMove(win, at + QtCore.QPoint(30, 30))
    pump(10)
    QtTest.QTest.mouseMove(win, at + QtCore.QPoint(1, 0))
    pump(10)
    QtTest.QTest.mouseMove(win, at)
    pump(40)
    pre = preselection()
    QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, at)
    pump(10)
    QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, at)
    pump(60)
    sel = selection()
    FreeCADGui.Selection.clearSelection()
    pump(10)
    return pre, sel, pixel


def is_object(text, name):
    return ("." + name + ".") in ("." + text + ".")


def both(pre, sel, name):
    return is_object(pre, name) and len(sel) == 1 and is_object(sel[0], name)


def is_face(pre, sel):
    return ".Face" in pre and len(sel) == 1 and "Face" in sel[0]


def claim(what, v, model_point, name=None):
    """The named object picked at a point in a view; a face with no name."""
    pre, sel, pixel = pick_in(v, model_point)
    ok = both(pre, sel, name) if name else is_face(pre, sel)
    return check(what, ok, "pre %s, sel %s at %s" % (pre, sel, pixel))


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a view opened later picks a datum through a face | the platform is "
             "offscreen: no render engine draws there; run on a screen (xvfb is one)")
        STEPS[:] = []
        return
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    VIEW.SetBool("EnablePreselection", True)
    mw().showNormal()
    mw().setGeometry(QtCore.QRect(40, 40, 1000, 700))
    pump(30)
    mw().activateWindow()
    for dock in mw().findChildren(QtWidgets.QDockWidget):
        dock.hide()
    pump(30)
    d = FreeCAD.newDocument(DOC)
    d.UndoMode = 0
    body = d.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-50, -50, -50)
    d.recompute()
    point = body.newObject("PartDesign::Point", "Point")
    point.Placement.Base = AT
    body.Origin.ViewObject.Visibility = True
    for f in body.Origin.OriginFeatures:
        f.ViewObject.Visibility = f.Role == "X_Axis"
        if f.Role == "X_Axis":
            S["axis"] = f.Name
    d.recompute()
    pump(30)
    view().setCameraType("Orthographic")
    view().viewIsometric()
    view().fitAll()
    pump(150)


def fit(vs=None):
    for v in vs or views():
        v.viewIsometric()
        v.fitAll()
    pump(150)


def opened():
    first = views()
    FreeCADGui.runCommand("Std_ViewCreate")
    pump(250)
    now = views()
    if len(first) != 1 or len(now) != 2:
        note("SKIP a second view | it was not opened (%d views, then %d)" % (len(first), len(now)))
        STEPS[:] = []
        return
    S["old"] = now[0]
    S["new"] = now[1]
    fit()
    note("INFO two views, %s and %s" % (S["old"].getSize(), S["new"].getSize()))
    # the pointer into the new view first
    claim("in a view opened after them, the pointer there first: the origin's axis is picked "
          "through the box's face", S["new"], AXIS, S["axis"])
    claim("in a view opened after it, the pointer there first: the datum point is picked "
          "through the box's face", S["new"], AT, "Point")
    claim("then in the first view: the origin's axis", S["old"], AXIS, S["axis"])
    claim("then in the first view: the datum point", S["old"], AT, "Point")


def made_later():
    d = doc()
    at = V(-30, 5, 30)
    p = d.addObject("Part::DatumPoint", "Later")
    p.Placement.Base = at
    d.recompute()
    pump(80)
    claim("a datum point made with both views open: picked through the face in the new view "
          "first", S["new"], at, "Later")
    claim("and in the first view", S["old"], at, "Later")
    d.removeObject("Later")
    d.recompute()
    pump(80)
    claim("deleted: the box's face is picked on its place in the new view", S["new"], at)
    claim("and in the first view", S["old"], at)


def linked():
    d = doc()
    off = V(260, 0, 0)
    link = d.addObject("App::Link", "Link")
    link.LinkedObject = d.getObject("Body")
    link.Placement.Base = off
    d.recompute()
    pump(100)
    fit()
    # Not claimed: through the LINK's box the body's datum point is not
    # picked, in either view, before this change as after it (2026-12-04).
    for which in ("new", "old"):
        pre, sel, pixel = pick_in(S[which], AT + off)
        note("INFO the body shown again through a link, its datum point behind the linked "
             "box's face, in the %s view: pre %s, sel %s at %s" % (which, pre, sel, pixel))
    claim("the body's own datum point in the new view still", S["new"], AT, "Point")
    d.removeObject("Link")
    d.recompute()
    pump(100)
    fit()
    claim("the link deleted: the body's own datum point is picked in the new view", S["new"],
          AT, "Point")
    claim("and in the first view", S["old"], AT, "Point")


def grouped():
    d = doc()
    at = V(-25, -20, 5)
    group = d.addObject("App::Part", "Group")
    p = d.addObject("Part::DatumPoint", "Grouped")
    p.Placement.Base = at
    group.addObject(p)
    d.recompute()
    pump(100)
    claim("a datum point in a group, behind the face: picked in the new view", S["new"], at,
          "Grouped")
    claim("and in the first view", S["old"], at, "Grouped")
    move = V(30, 25, 10)
    group.Placement.Base = move
    d.recompute()
    pump(100)
    claim("the group moved: picked at its new place in the new view", S["new"], at + move,
          "Grouped")
    claim("and in the first view", S["old"], at + move, "Grouped")
    claim("and no more at the old place: the face, in the new view", S["new"], at)
    group.ViewObject.Visibility = False
    pump(100)
    claim("the group hidden: the box's face is picked there in the new view", S["new"], at + move)
    claim("and in the first view", S["old"], at + move)
    d.removeObject("Grouped")
    d.removeObject("Group")
    d.recompute()
    pump(80)


def hidden_when_looked_for():
    """A datum hidden while the new view first has to look for it, then
    shown: the new view picks it. (Showing it tells the views nothing new;
    the path has to be there from the look.)"""
    d = doc()
    at = V(-35, 30, 28)
    p = d.addObject("Part::DatumPoint", "Shy")
    p.Placement.Base = at
    p.ViewObject.Visibility = False
    d.recompute()
    pump(80)
    claim("a datum point made hidden: the box's face is picked on its place in the new view",
          S["new"], at)
    p.ViewObject.Visibility = True
    pump(80)
    claim("shown: it is picked through the face in the new view, the pointer there first",
          S["new"], at, "Shy")
    claim("and in the first view", S["old"], at, "Shy")
    d.removeObject("Shy")
    d.recompute()
    pump(80)


def per_view():
    point = doc().getObject("Point")
    try:
        S["new"].setObjectVisibility(point, False, "")
    except Exception as e:
        note("SKIP the datum point hidden in one view only | %r" % (e,))
        return
    pump(120)
    claim("the datum point hidden in the new view only: the box's face is picked there",
          S["new"], AT)
    claim("and the point in the first view", S["old"], AT, "Point")
    S["new"].setObjectVisibility(point, True, "")
    pump(120)
    claim("shown in the new view again: the point is picked there", S["new"], AT, "Point")


def other_document():
    other = FreeCAD.newDocument("OtherDocument")
    box = other.addObject("Part::Box", "OtherBox")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-50, -50, -50)
    other.recompute()
    pump(150)
    ov = FreeCADGui.getDocument("OtherDocument").mdiViewsOfType("Gui::View3DInventor")[0]
    ov.viewIsometric()
    ov.fitAll()
    pump(150)
    pre, sel, pixel = pick_in(ov, AT)
    check("another document, a box at the same place and no datum: its face is picked there",
          "OtherBox" in pre and len(sel) == 1 and "OtherBox" in sel[0],
          "pre %s, sel %s at %s" % (pre, sel, pixel))
    # the first document's views again, the other one open
    area = mw().findChild(QtWidgets.QMdiArea)
    shown = False
    for w in area.subWindowList():
        area.setActiveSubWindow(w)
        pump(150)
        if S["new"].getSize()[0] > 300 and FreeCADGui.ActiveDocument.Document.Name == DOC:
            shown = True
            break
    if shown:
        claim("the first document's datum point in its new view, the other document open",
              S["new"], AT, "Point")
    else:
        note("SKIP the first document's datum point, the other document open | its window "
             "could not be brought to the front")
    FreeCAD.closeDocument(DOC)
    pump(150)
    for w in area.subWindowList():
        area.setActiveSubWindow(w)
        pump(150)
    ov = FreeCADGui.getDocument("OtherDocument").mdiViewsOfType("Gui::View3DInventor")[0]
    ov.viewIsometric()
    ov.fitAll()
    pump(150)
    pre, sel, pixel = pick_in(ov, AT)
    check("the first document closed: the other document's face is picked still",
          "OtherBox" in pre and len(sel) == 1 and "OtherBox" in sel[0],
          "pre %s, sel %s at %s" % (pre, sel, pixel))


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, opened, made_later, hidden_when_looked_for, linked, grouped, per_view, other_document]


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
