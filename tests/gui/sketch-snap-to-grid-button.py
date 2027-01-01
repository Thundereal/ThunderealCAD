""""Snap to grid" as a button of its own, which can take a shortcut (1631).

The setting was a checkbox behind the arrow of the Snap button and in the menu
of the solver panel, and nothing else. In a sketch's edit:

  1. the button stands on the tool bar and a click of it changes the setting;
  2. the setting changed by a script, by the button or by either checkbox: the
     button and both checkboxes show the same, the menus open or not;
  3. the button and the checkboxes are greyed with snapping off and with the
     grid hidden, and the setting stays what it was; they wake at once, in a
     menu that is open too;
  4. a key given to it works in the middle of a line: its first point is put
     free, its second on the grid; and with the tool bar hidden, and with the
     window too narrow for the button;
  5. it is greyed where no sketch is in edit, a second document's window too.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout); registered in ctest by tests/gui/CMakeLists.txt.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2 import QtTest
    from PySide2.QtWidgets import QOpenGLWidget

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SketchSnapToGridButton"
COMMAND = "Sketcher_SnapToGrid"
KEY = "Ctrl+Alt+K"
V = FreeCAD.Vector

GENERAL = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")
SNAP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/Snap")
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
SET = {
    (GENERAL, "Int"): {"GridSizePixelThreshold": 15},
    (SNAP, "Bool"): {"Snap": True, "SnapToGrid": False, "SnapToObjects": False},
    (VIEW, "Bool"): {"PerViewEdit": False},
}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=500):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def set_prefs():
    kept = []
    for (grp, kind), values in SET.items():
        for k, v in values.items():
            had = getattr(grp, "Get" + kind)(k, *((0,) if kind != "Bool" else (False,)))
            # a key not stored before is removed after, never written back
            probe = getattr(grp, "Get" + kind)(k, *((12345,) if kind != "Bool" else (True,)))
            stored = probe == had
            kept.append((grp, kind, k, had if stored else None))
            getattr(grp, "Set" + kind)(k, v)
    return kept


def restore_prefs(kept):
    for grp, kind, k, v in kept:
        if v is None:
            getattr(grp, "Rem" + kind)(k)
        else:
            getattr(grp, "Set" + kind)(k, v)


def activate(view):
    FreeCADGui.getMainWindow().setActiveWindow(view)
    settle(150)


def views3d(gdoc):
    return gdoc.mdiViewsOfType("Gui::View3DInventor")


def gl_widget(view):
    w = view.graphicsView()
    found = w.findChildren(QOpenGLWidget)
    return found[0] if found else (w if isinstance(w, QOpenGLWidget) else None)


def look(view, height):
    view.setCameraType("Orthographic")
    view.viewTop()
    cam = view.getCameraNode()
    cam.position.setValue(0, 0, 100)
    cam.height.setValue(height)
    view.redraw()


def pixel(view, p):
    return view_point(view, *view.getPointOnViewport(p))


def per_pixel(view):
    """a pixel in model units"""
    return 100.0 / (pixel(view, V(100, 0, 0)).x() - pixel(view, V(0, 0, 0)).x())


def point_to(view, pos):
    gl = gl_widget(view)
    QtTest.QTest.mouseMove(gl, pos - QtCore.QPoint(3, 3))
    settle(100)
    QtTest.QTest.mouseMove(gl, pos)
    settle(200)
    return gl


def line(view, sk, p, q, between):
    """a line by the line tool, two clicks; `between` is called after the first"""
    n = len(sk.Geometry)
    activate(view)
    FreeCADGui.runCommand("Sketcher_CreateLine")
    settle(300)
    for at in (p, q):
        pos = pixel(view, at)
        gl = point_to(view, pos)
        QtTest.QTest.mouseClick(gl, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, pos)
        settle(400)
        if at is p:
            between(gl)
            settle(300)
    for _ in range(2):
        QtTest.QTest.keyClick(gl_widget(view), QtCore.Qt.Key_Escape)
        settle(200)
    if len(sk.Geometry) <= n:
        return None
    g = sk.Geometry[n]
    return [(round(v.x, 3), round(v.y, 3)) for v in (g.StartPoint, g.EndPoint)]


def setting():
    return SNAP.GetBool("SnapToGrid", False)


def set_by_script(on):
    SNAP.SetBool("SnapToGrid", on)
    settle(50)


def checkboxes():
    """the "Snap to grid" checkboxes there are"""
    return [w for w in QtWidgets.QApplication.allWidgets()
            if isinstance(w, QtWidgets.QCheckBox) and w.text() == "Snap to grid"]


def open_menus():
    """the two menus with the checkbox opened once, as a user would, and closed"""
    opened = []
    for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QToolButton):
        menu = b.menu()
        if menu is None or not b.isVisible():
            continue
        menu.aboutToShow.emit()
        settle(20)
        if any(isinstance(w, QtWidgets.QCheckBox) and w.text() == "Snap to grid"
               for w in menu.findChildren(QtWidgets.QCheckBox)):
            menu.popup(b.mapToGlobal(QtCore.QPoint(0, b.height())))
            settle(200)
            opened.append(b.objectName() or b.toolTip()[:30])
            menu.close()
            settle(100)
    return opened


def states(action):
    return [action.isChecked()] + [c.isChecked() for c in checkboxes()]


def run():
    kept = set_prefs()
    cmd = None
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1270, 900)
        settle(1000)
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        doc.recompute()
        gdoc = FreeCADGui.getDocument(doc.Name)
        settle(500)
        view = views3d(gdoc)[0]
        GENERAL.SetBool("ShowGrid", True)
        GENERAL.SetBool("GridAuto", False)
        sk.ViewObject.GridSize = 10
        gdoc.setEdit(sk.Name)
        settle(2000)
        look(view, 100.0)
        settle(500)
        cmd = FreeCADGui.Command.get(COMMAND)
        if not check("there is a command for it", cmd is not None):
            return
        actions = cmd.getAction()
        if not check("... and it is in the window", bool(actions)):
            return
        action = actions[0]
        info = cmd.getInfo()
        note("INFO %r, tooltip %r" % (info["menuText"], info["toolTip"]))
        check("no key is given to it from the start", not info["shortcut"], info["shortcut"])

        # 1. the button
        buttons = [b for b in mw.findChildren(QtWidgets.QToolButton)
                   if b.defaultAction() is action or action in b.actions()]
        shown = [b for b in buttons if b.isVisible()]
        check("the button is on a tool bar", bool(shown), len(buttons))
        check("it can be used in the edit, and is off",
              action.isEnabled() and not action.isChecked(),
              (action.isEnabled(), action.isChecked()))
        off = action.icon().pixmap(24, 24).toImage()
        if shown:
            QtTest.QTest.mouseClick(shown[0], QtCore.Qt.LeftButton)
            settle(200)
            check("a click turns the setting on", setting() and action.isChecked(),
                  (setting(), action.isChecked()))
            check("... and its picture says so", action.icon().pixmap(24, 24).toImage() != off)
            QtTest.QTest.mouseClick(shown[0], QtCore.Qt.LeftButton)
            settle(200)
            check("the next click turns it off", not setting() and not action.isChecked(),
                  (setting(), action.isChecked()))
        FreeCADGui.runCommand(COMMAND)
        settle(200)
        check("run as a command it turns the setting on", setting() and action.isChecked())
        set_by_script(False)

        # 2. the three places
        opened = open_menus()
        boxes = checkboxes()
        check("the checkbox is in two menus: the Snap button's and the solver panel's",
              len(opened) == 2 and len(boxes) == 2, (opened, len(boxes)))
        for on in (True, False, True):
            set_by_script(on)
            check("a script sets it %s: the button and the checkboxes show it" % on,
                  states(action) == [on] * (1 + len(boxes)), states(action))
        for i, box in enumerate(boxes):
            box.click()
            settle(100)
            want = setting()
            check("checkbox %d clicked: it is changed, and the three agree" % (i + 1),
                  want == (i == 1) and states(action) == [want] * (1 + len(boxes)),
                  (want, states(action)))
        action.trigger()
        settle(100)
        check("the button changed: the three agree",
              not setting() and states(action) == [False] * (1 + len(boxes)), states(action))

        # 3. greyed
        def greyed(why, want):
            settle(700)  # the commands are asked for their state by a timer
            open_menus()
            got = [action.isEnabled()] + [c.isEnabled() for c in boxes]
            check("%s: the button and the checkboxes are %s" % (why, "greyed" if want else "not"),
                  got == [not want] * (1 + len(boxes)), got)

        set_by_script(True)
        greyed("snapping on, the grid shown", False)
        SNAP.SetBool("Snap", False)
        greyed("snapping off", True)
        SNAP.SetBool("Snap", True)
        greyed("snapping on again", False)
        GENERAL.SetBool("ShowGrid", False)
        greyed("the grid hidden", True)
        check("the setting is what it was", setting() and action.isChecked())
        GENERAL.SetBool("ShowGrid", True)
        greyed("the grid shown again", False)
        # at once: no timer, no menu opened anew
        for drawn in (False, True):
            GENERAL.SetBool("ShowGrid", drawn)
            got = [action.isEnabled()] + [c.isEnabled() for c in boxes]
            check("the grid %s: the three know at once" % ("shown" if drawn else "hidden"),
                  got == [drawn] * (1 + len(boxes)), got)
        for box in boxes:
            menu = box.parentWidget()
            while menu is not None and not isinstance(menu, QtWidgets.QMenu):
                menu = menu.parentWidget()
            GENERAL.SetBool("ShowGrid", False)
            menu.popup(mw.mapToGlobal(QtCore.QPoint(100, 100)))
            settle(200)
            before = (box.isVisible(), box.isEnabled())
            GENERAL.SetBool("ShowGrid", True)
            after = (box.isVisible(), box.isEnabled())
            menu.close()
            settle(100)
            check("the grid shown while the menu is open: its checkbox wakes",
                  before == (True, False) and after == (True, True), (before, after))

        # 4. a key in the middle of a line
        set_by_script(False)
        cmd.setShortcut(KEY)
        settle(200)

        def press(gl):
            mw.activateWindow()
            gl.setFocus()
            QtTest.QTest.keyClick(gl, QtCore.Qt.Key_K,
                                  QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier)

        tol = 1.6 * per_pixel(view)
        pts = line(view, sk, V(11.4, 11.4, 0), V(31.4, 21.4, 0), press)
        check("the key turns it on", setting() and action.isChecked(), setting())
        check("... in the middle of a line: the first point is free, the second on the grid",
              pts is not None and abs(pts[0][0] - 11.4) <= tol and abs(pts[0][1] - 11.4) <= tol
              and pts[1] == (30.0, 20.0), pts)

        bar = shown[0].parentWidget() if shown else None
        while bar is not None and not isinstance(bar, QtWidgets.QToolBar):
            bar = bar.parentWidget()
        if check("the button's tool bar is found", bar is not None):
            bar.hide()
            settle(300)
            was = setting()
            press(gl_widget(view))
            settle(200)
            check("the key works with the tool bar hidden", setting() != was, (was, setting()))
            bar.show()
            settle(300)
            wide = bar.size()
            bar.setFixedWidth(40)
            settle(300)
            was, hidden = setting(), not shown[0].isVisible()
            press(gl_widget(view))
            settle(200)
            check("... and with the button behind the tool bar's arrow",
                  hidden and setting() != was, (hidden, was, setting()))
            bar.setMinimumWidth(0)
            bar.setMaximumWidth(16777215)
            bar.resize(wide)
            settle(300)

        # 5. no sketch in edit there
        other = FreeCAD.newDocument(DOC + "Other")
        settle(1000)
        check("greyed in a second document", not action.isEnabled())
        FreeCAD.closeDocument(other.Name)
        settle(300)
        FreeCAD.setActiveDocument(doc.Name)
        activate(view)
        settle(1000)
        check("... and not back in the first", action.isEnabled())
        gdoc.resetEdit()
        settle(1000)
        check("greyed with the edit left", not action.isEnabled())
        set_by_script(False)
        check("the setting changed with no edit: the button follows", not action.isChecked())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if cmd is not None:
            cmd.setShortcut("")
        restore_prefs(kept)
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
