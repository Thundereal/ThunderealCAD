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
  - the body shown a second time through a link made after the body was
    drawn: its datum point is picked through the LINKED box's face in both
    views (before 2026-12-04 the face: the body's nodes hung a second time,
    unchanged, and nobody looked for the new way to them); the link made an
    array: in its second element too; the link pointed at another body:
    that body's point; the link deleted: the body's own, in both views;
  - a link to a body of another document: the copy's point in both views;
    that document closed: alive, the first document's own point picked;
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

A claim whose view cannot be brought to the front SKIPs with that reason
(pick_in, after one try to bring it there). Mind how a run is scored: the
drivers (scripts/gui-test.cmd, gui-test.sh) call a run with SKIP lines and
no PASS a skip (exit 77), but a run with some PASS and some SKIP -- 21 PASS
15 SKIP, seen at -j 3 with the workers on one shared desktop, 2026-12-05 --
a PASS (exit 0), as for every test. Read the SKIP count, not only the
verdict; whether a partial skip should count otherwise is the drivers'
question, not this test's.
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


def in_front(v, model_point):
    """Where a point of the model is in the window, and what is under it:
    (point, pixel, widget under it, whether that is the view's own)."""
    at, pixel = window_point(v, model_point)
    w = v.graphicsView()
    under = QtWidgets.QApplication.widgetAt(mw().mapToGlobal(at))
    inside = under is not None and (under is w or w.isAncestorOf(under) or under.isAncestorOf(w))
    return at, pixel, under, w.isVisible() and v.getSize()[0] >= 300 and inside


def bring_to_front(v):
    """Once, before a claim is given up: the main window raised and made the
    active one, and the view's own window the active one in the MDI area."""
    mw().showNormal()
    mw().raise_()
    mw().activateWindow()
    area = mw().findChild(QtWidgets.QMdiArea)
    w = v.graphicsView()
    if area is not None:
        for sub in area.subWindowList():
            if sub.isAncestorOf(w):
                area.setActiveSubWindow(sub)
                break
    pump(100)


def pick_in(v, model_point):
    """Move into a view to a point of the model, read the preselection,
    click, read the selection; the selection cleared first and after.
    Raises RuntimeError where the view is not in front -- a claim then
    SKIPs with that reason, never ABORTs the run."""
    win = mw().windowHandle()
    # never a blind click: a view that is not in front maps to wherever its
    # widget would be, a toolbar's button for one. Found under load (the GUI
    # set at -j 3, 2026-12-05, Windows): no widget under the pointer at all,
    # every claim given up. So the view is brought to the front once and
    # looked at again before that; the times it was and was not are said at
    # the end (INFO).
    at, pixel, under, ok = in_front(v, model_point)
    size = v.getSize()
    if not (0 <= pixel[0] < size[0] and 0 <= pixel[1] < size[1]):
        # off the view's own picture: nothing to bring to the front
        raise RuntimeError("the point is outside the view (pixel %s of %s; widget under the "
                           "pointer: %r)" % (pixel, size, under))
    if not ok:
        bring_to_front(v)
        at, pixel, under, ok = in_front(v, model_point)
        S["front_tries"] = S.get("front_tries", 0) + 1
        S["front_won"] = S.get("front_won", 0) + (1 if ok else 0)
    if not ok:
        raise RuntimeError("the view is not in front (widget under the pointer: %r)" % (under,))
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
    try:
        pre, sel, pixel = pick_in(v, model_point)
    except RuntimeError as e:
        note("SKIP %s | %s" % (what, e))
        return False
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
    """A link made AFTER its body was drawn: the copy's datum is picked
    through the linked box's face. The body's nodes hang a second time under
    the link, unchanged and so walked by nobody; the link says so."""
    d = doc()
    off = V(260, 0, 0)
    link = d.addObject("App::Link", "Link")
    link.LinkedObject = d.getObject("Body")
    link.Placement.Base = off
    d.recompute()
    pump(100)
    fit()
    claim("the body shown again through a link made after it was drawn: its datum point is "
          "picked through the LINKED box's face in the new view", S["new"], AT + off, "Point")
    claim("and in the first view", S["old"], AT + off, "Point")
    claim("the body's own datum point in the new view still", S["new"], AT, "Point")
    # an array of the link: its second element, set apart
    try:
        link.ShowElement = True
        link.ElementCount = 2
        d.recompute()
        pump(100)
        second = link.ElementList[1]
        second.Placement.Base = V(0, 260, 0)
        d.recompute()
        pump(100)
        fit()
        where = AT + off + V(0, 260, 0)
        claim("the link made an array of two: the datum point in its second element is picked "
              "through that element's box in the new view", S["new"], where, "Point")
        claim("and in the first view", S["old"], where, "Point")
        link.ElementCount = 0
        d.recompute()
        pump(100)
    except Exception as e:
        note("SKIP a link array | %r" % (e,))
    # pointed at another body
    other = d.addObject("PartDesign::Body", "Body2")
    obox = other.newObject("PartDesign::AdditiveBox", "Box2")
    obox.Length = obox.Width = obox.Height = 100
    obox.Placement.Base = V(-50, -50, -50)
    op = other.newObject("PartDesign::Point", "Point2")
    at2 = V(-30, 5, 30)
    op.Placement.Base = at2
    other.Placement.Base = V(0, -260, 0)
    d.recompute()
    pump(100)
    link.LinkedObject = other
    d.recompute()
    pump(100)
    fit()
    claim("the link pointed at another body: that body's datum point is picked through the "
          "linked box's face in the new view", S["new"], at2 + off, "Point2")
    claim("and in the first view", S["old"], at2 + off, "Point2")
    d.removeObject("Link")
    d.recompute()
    pump(100)
    for name in ("Point2", "Box2", "Body2"):
        d.removeObject(name)
    d.recompute()
    pump(100)
    fit()
    claim("the link deleted: the body's own datum point is picked in the new view", S["new"],
          AT, "Point")
    claim("and in the first view", S["old"], AT, "Point")


def front():
    """The first document's two views in front; whether they are."""
    area = mw().findChild(QtWidgets.QMdiArea)
    for w in area.subWindowList():
        area.setActiveSubWindow(w)
        pump(150)
        try:
            if (S["new"].getSize()[0] > 300 and S["new"].graphicsView().isVisible()
                    and FreeCADGui.ActiveDocument.Document.Name == DOC):
                return True
        except Exception:
            pass
    return False


def linked_across():
    """A link to a body of another document."""
    d = doc()
    try:
        d.saveAs(os.path.join(OUT, "second-view.FCStd"))
        src = FreeCAD.newDocument("Source")
        body = src.addObject("PartDesign::Body", "SBody")
        box = body.newObject("PartDesign::AdditiveBox", "SBox")
        box.Length = box.Width = box.Height = 100
        box.Placement.Base = V(-50, -50, -50)
        p = body.newObject("PartDesign::Point", "SPoint")
        p.Placement.Base = AT
        src.recompute()
        src.saveAs(os.path.join(OUT, "source.FCStd"))
        pump(150)
        off = V(-260, 0, 0)
        link = d.addObject("App::Link", "Across")
        link.LinkedObject = body
        link.Placement.Base = off
        d.recompute()
        pump(150)
    except Exception as e:
        note("SKIP a link to a body of another document | %r" % (e,))
        return
    if not front():
        note("SKIP a link to a body of another document | the first document's views could not "
             "be brought to the front")
        return
    fit()
    claim("a link to a body of another document: the copy's datum point is picked through the "
          "linked box's face in the new view", S["new"], AT + off, "SPoint")
    claim("and in the first view", S["old"], AT + off, "SPoint")
    FreeCAD.closeDocument("Source")
    pump(200)
    if not front():
        note("SKIP the linked document closed | the first document's views could not be brought "
             "to the front")
        return
    fit()
    claim("the linked document closed: the program is alive and the first document's own datum "
          "point is picked in the new view", S["new"], AT, "Point")
    try:
        pre, sel, pixel = pick_in(S["new"], AT + off)
        note("INFO the linked document closed, the copy's place in the new view: pre %s, sel %s"
             % (pre, sel))
    except RuntimeError as e:
        note("INFO the linked document closed, the copy's place: %s" % e)
    try:
        d.removeObject("Across")
        d.recompute()
        pump(100)
    except Exception as e:
        note("INFO the link across could not be removed: %r" % (e,))
    fit()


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
    other_box("another document, a box at the same place and no datum: its face is picked there",
              ov)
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
    other_box("the first document closed: the other document's face is picked still", ov)


def other_box(what, ov):
    """The other document's box picked at AT in its view; SKIP where the view is not in front"""
    try:
        pre, sel, pixel = pick_in(ov, AT)
    except RuntimeError as e:
        note("SKIP %s | %s" % (what, e))
        return False
    return check(what, "OtherBox" in pre and len(sel) == 1 and "OtherBox" in sel[0],
                 "pre %s, sel %s at %s" % (pre, sel, pixel))


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    if "front_tries" in S:
        note("INFO a view not in front was brought to the front %d of %d times"
             % (S["front_won"], S["front_tries"]))
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, opened, made_later, hidden_when_looked_for, linked, grouped, per_view, linked_across,
         other_document]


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
