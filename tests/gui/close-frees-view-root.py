"""A 3D view closed lets go of its scene root, and with it its render caches.

Found 2026-12-05 on dell: every open and close of a document kept about
16 MiB of the program's memory on the default render path (the scanner
model, 60 rounds, linear). Each view's scene root (Gui::SoFCUnifiedSelection)
was never destroyed: its render cache manager -- a member of the root --
held the root itself (the scene root of the pick-through paths, since
3c3f943d93), and the paths it keeps start at the root and hold it too. So
the root, the manager, its renderer and every cache built for the document
stayed after the view was gone.

The test holds each view's root through view.getViewer().getSceneGraph(),
which takes a reference of its own for the handle: once the view is closed
(from the main loop: every step is a timer callback) the root's reference
count must be 1 -- the handle's only. Claims:
  - a document with a Part box, closed: its view's root is let go;
  - a document with a PartDesign body, a datum point behind the box's face
    and the origin's X axis shown (nodes picked through a face, whose paths
    the view keeps), a second view opened on it and closed: that view's
    root is let go, and the first view still picks the datum point through
    the face;
  - another document linking the body (App::Link), closed while the body's
    document stays open: its root is let go;
  - the body's document (saved) closed: its first view's root is let go;
  - the same file opened again: the new view picks the datum point through
    the face at its first pick (its paths found anew).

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
V = FreeCAD.Vector
S = {}
# behind the middle of the box's top face along the isometric view
AT = V(-17, 17, 33)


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


def views(name):
    return FreeCADGui.getDocument(name).mdiViewsOfType("Gui::View3DInventor")


def root_of(v):
    """The view's scene root, with a reference of the handle's own"""
    return v.getViewer().getSceneGraph()


def let_go(what, key):
    """The view of S[key] is closed: its root is held by the handle alone"""
    root = S[key]
    count = root.getRefCount()
    return check(what, count == 1, "%s, reference count %d (1: the test's handle only)"
                 % (root.getTypeId().getName(), count))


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
    w = v.graphicsView()
    under = QtWidgets.QApplication.widgetAt(mw().mapToGlobal(at))
    inside = under is not None and (under is w or w.isAncestorOf(under) or under.isAncestorOf(w))
    if not w.isVisible() or v.getSize()[0] < 300 or not inside:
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


def picks_point(what, v):
    try:
        pre, sel, pixel = pick_in(v, AT)
    except RuntimeError as e:
        note("SKIP %s | %s" % (what, e))
        return False
    ok = is_object(pre, "Point") and len(sel) == 1 and is_object(sel[0], "Point")
    return check(what, ok, "pre %s, sel %s at %s" % (pre, sel, pixel))


def fit(v):
    v.setCameraType("Orthographic")
    v.viewIsometric()
    v.fitAll()
    pump(150)


def front(name):
    """The first 3D view of a document brought to the front: its window
    made the active one of the main window's area"""
    area = mw().findChild(QtWidgets.QMdiArea)
    want = views(name)[0]
    w = want.graphicsView()
    for sub in area.subWindowList():
        if sub.isAncestorOf(w):
            area.setActiveSubWindow(sub)
            pump(60)
            break
    return want


def start():
    if QtGui.QGuiApplication.platformName() == "offscreen":
        note("SKIP a view closed lets go of its scene root | the platform is offscreen: no "
             "render engine draws there; run on a screen (xvfb is one)")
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
    d = FreeCAD.newDocument("PlainBox")
    d.UndoMode = 0
    d.addObject("Part::Box", "Box")
    d.recompute()
    pump(30)
    v = views("PlainBox")[0]
    fit(v)
    S["plain"] = root_of(v)
    note("INFO the view's root is a %s, reference count %d with the view open"
         % (S["plain"].getTypeId().getName(), S["plain"].getRefCount()))


def close_plain():
    FreeCAD.closeDocument("PlainBox")


def plain_closed():
    let_go("a document with a Part box closed: its view's scene root is let go", "plain")


def body():
    d = FreeCAD.newDocument("Bodies")
    d.UndoMode = 0
    b = d.addObject("PartDesign::Body", "Body")
    box = b.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 100
    box.Placement.Base = V(-50, -50, -50)
    d.recompute()
    point = b.newObject("PartDesign::Point", "Point")
    point.Placement.Base = AT
    b.Origin.ViewObject.Visibility = True
    for f in b.Origin.OriginFeatures:
        f.ViewObject.Visibility = f.Role == "X_Axis"
    d.recompute()
    pump(30)
    v = views("Bodies")[0]
    fit(v)
    S["first"] = root_of(v)
    picks_point("control: the body's view picks the datum point through the box's face", v)


def second_view():
    first = views("Bodies")
    FreeCADGui.runCommand("Std_ViewCreate")
    pump(250)
    now = views("Bodies")
    if len(first) != 1 or len(now) != 2:
        note("SKIP a second view | it was not opened (%d views, then %d)" % (len(first), len(now)))
        return
    fit(now[1])
    S["second"] = root_of(now[1])
    picks_point("control: the second view picks the datum point through the face", now[1])
    # a second view is a cell of the same view area (split views): closed as
    # the user does, the active cell -- the one just picked in -- by
    # Std_ViewSplitClose
    active = FreeCADGui.getDocument("Bodies").ActiveView
    if active.getViewer().getSceneGraph().getNodeId() != S["second"].getNodeId():
        note("SKIP closing the second view | it is not the active one")
        S.pop("second")
        return
    FreeCADGui.runCommand("Std_ViewSplitClose")


def second_closed():
    if "second" not in S:
        return
    check("the second view is gone, the first stays", len(views("Bodies")) == 1,
          "%d views" % len(views("Bodies")))
    let_go("a second view of the body's document closed: its scene root is let go", "second")
    v = front("Bodies")
    fit(v)
    picks_point("the first view still picks the datum point through the face", v)


def linking():
    d = FreeCAD.newDocument("Linking")
    d.UndoMode = 0
    link = d.addObject("App::Link", "Link")
    link.LinkedObject = FreeCAD.getDocument("Bodies").getObject("Body")
    d.recompute()
    pump(30)
    v = views("Linking")[0]
    fit(v)
    S["linking"] = root_of(v)
    FreeCAD.closeDocument("Linking")


def linking_closed():
    let_go("a document linking the body closed, the body's document open: its view's scene "
           "root is let go", "linking")
    # Not picked in the body's view here: selecting in it after the linking
    # document is closed crashes the tree (TreeWidget::getSelection reaches
    # an object of the closed document; found by this test 2026-12-05, as
    # old as 2026-11-04 at least) -- a bug of its own, not this test's.


def close_body():
    d = FreeCAD.getDocument("Bodies")
    S["file"] = os.path.join(OUT, "bodies.FCStd")
    d.saveAs(S["file"])
    FreeCAD.closeDocument(d.Name)


def body_closed():
    let_go("the body's document closed: its view's scene root is let go", "first")


def reopen():
    d = FreeCAD.openDocument(S["file"])
    pump(30)
    v = views(d.Name)[0]
    fit(v)
    picks_point("the same file opened again: its new view picks the datum point through the "
                "face at its first pick", v)


def finish():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    S.clear()
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


STEPS = [start, close_plain, plain_closed, body, second_view, second_closed, linking,
         linking_closed, close_body, body_closed, reopen]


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
