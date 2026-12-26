"""What a plain Escape in an edit says when it cancels nothing: a status bar
message, each time (338; the user: "show it whenever the user press ESC
with nothing to cancel while edit task is open").

Escape stopped ending edits; End edit and Cancel edit do. The in-view notice
that said so (once per edit, three times in all, two buttons) is gone; the
status bar says it instead, every time Escape in an edit found nothing to
cancel:
  "Esc does not end the edit. Press <End edit's key> to keep the changes,
  <Cancel edit's key> to cancel them, or tick '<the checkbox>' in <Preferences> > <Display> > <Navigation>."
and, End edit bound to no key, "Use <Edit> > <End edit>, ..." in place of
the key. Every name in it is read here from the real thing -- the key from
Std_ResetEdit, the checkbox's text, its page's and group's titles and the
dialog's title from the open preferences dialog, the menu and the command
from the menu bar and the command's action -- so a later rename breaks
this test, not the user's message.

Claims, in a sketch edit (the status bar's own messageChanged signal is
listened to; the report view is read):
  - silent when Escape was taken: quitting a sketch tool, cancelling a point
    drag, ending a box selection (Std_BoxSelection), closing a popup menu,
    closing the constraint list's inline editor;
  - shown on a plain Escape with nothing to cancel, in the 3D view and in
    the task panel; again on a second one; the edit stays on;
  - it names the key, the checkbox, the dialog, the group and the page;
  - End edit bound to no key: it names the Edit menu and End edit instead;
  - nothing in the report view; no in-view notice frame;
  - never outside an edit; never with "Escape ends the edit" ticked (the
    edit ends instead).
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

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "EscNotice"
VIEW = "User parameter:BaseApp/Preferences/View"
state = {"done": False, "said": [], "names": None, "shortcut": None}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.01)


def gdoc():
    return FreeCADGui.getDocument(DOC)


def in_edit():
    return gdoc().getInEdit() is not None


def view3d():
    return gdoc().mdiViewsOfType("Gui::View3DInventor")[0]


def viewer_widget():
    return view3d().graphicsView()


def gl():
    return viewer_widget().viewport()


def focus():
    return QtWidgets.QApplication.focusWidget()


def escape(target=None):
    w = target or focus() or FreeCADGui.getMainWindow()
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            w, QtGui.QKeyEvent(kind, QtCore.Qt.Key_Escape, QtCore.Qt.NoModifier))
    settle(0.6)


def shift_escape():
    QtTest.QTest.keyClick(focus() or FreeCADGui.getMainWindow(), QtCore.Qt.Key_Escape,
                          QtCore.Qt.ShiftModifier)
    settle(0.8)


def task_view():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::TaskView::TaskView" and w.isVisible():
            return w
    return None


def enter(sk):
    gdoc().setEdit(sk)
    settle(1.0)
    gl().setFocus()
    settle(0.3)


def leave():
    if in_edit():
        gdoc().resetEdit()
        settle(0.5)


def point_drag(sk, with_escape=True):
    """Press on the line's end point, move, Escape while held, release."""
    # Past the double-click interval since the last click, or the press
    # can be taken as the second click of a double click.
    settle(0.8)
    x, y = view3d().getPointOnScreen(FreeCAD.Vector(10, 5, 0))
    h = view3d().getSize()[1]
    # The view's pixels in Qt's units; and a millimetre's, for the way: in a
    # large view 35 pixels are a third of one
    ratio = gl().devicePixelRatioF()
    start = QtCore.QPoint(int(x / ratio), int((h - 1 - y) / ratio))
    mm = (view3d().getPointOnScreen(FreeCAD.Vector(20, 5, 0))[0] - x) / 10 / ratio
    step = max(1.0, 1.5 * mm / 35)

    def way(i):
        return QtCore.QPoint(int(5 * i * step), int(3 * i * step))

    # Through the main window's QWindow, in its coordinates: mouse events
    # QTest sends to the viewport widget itself never reach Coin (no
    # preselection, no press on the point), so the drag would be no drag.
    mw = FreeCADGui.getMainWindow()
    win = mw.windowHandle()

    def at(p):
        return gl().mapTo(mw, p)

    QtTest.QTest.mouseMove(win, at(start))
    settle(0.2)
    QtTest.QTest.mousePress(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at(start))
    settle(0.1)
    for i in range(1, 8):
        QtTest.QTest.mouseMove(win, at(start + way(i)))
        settle(0.03)
    if with_escape:
        escape(gl())
    QtTest.QTest.mouseRelease(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                              at(start + way(7)))
    settle(0.5)
    return sk.getPoint(0, 2)


def heard(msg):
    state["said"].append(msg)


def said_since(mark):
    """The notice's messages since `mark`: those naming the checkbox"""
    box = state["names"]["box"] if state["names"] else "Escape ends the edit"
    return [m for m in state["said"][mark:] if box in m]


def mark():
    return len(state["said"])


def frames():
    return [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QFrame,
                                                                "EscapeEndsEditNotice")
            if w.isVisible()]


def report():
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


def plain(text):
    return text.replace("&", "")


def until(cond, bound=20.0):
    end = time.monotonic() + bound
    while time.monotonic() < end:
        if cond():
            return True
        settle(0.1)
    return cond()


def dialog():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "Gui::Dialog::DlgPreferencesImp" and w.isVisible():
            return w
    return None


def real_names():
    """The checkbox's text, its page's and group's titles and the dialog's,
    from the open preferences dialog; the Edit menu's and End edit's texts"""
    FreeCADGui.runCommand("Std_DlgPreferences")
    if not until(lambda: dialog() is not None):
        raise RuntimeError("the preferences dialog did not open")
    settle(0.5)
    dlg = dialog()
    names = {"dialog": dlg.windowTitle()}
    for w in dlg.findChildren(QtWidgets.QCheckBox):
        if bytes(w.property("prefEntry") or b"") != b"EscapeEndsEdit":
            continue
        names["box"] = w.text()
        p = w.parentWidget()
        while p is not None and not p.inherits("Gui::Dialog::PreferencePage"):
            p = p.parentWidget()
        names["page"] = p.windowTitle() if p is not None else None
    tree = [v for v in dlg.findChildren(QtWidgets.QTreeView) if v.model() is not None]
    for view in tree:
        model = view.model()
        for r in range(model.rowCount()):
            group = model.index(r, 0)
            for c in range(model.rowCount(group)):
                if model.index(c, 0, group).data() == names.get("page"):
                    names["group"] = group.data()
    dlg.close()
    until(lambda: dialog() is None)
    settle(0.3)
    mb = FreeCADGui.getMainWindow().menuBar()
    for a in mb.actions():
        if a.menu() is not None and a.menu().objectName() in ("&Edit", "Edit"):
            names["menu"] = plain(a.text())
    action = FreeCADGui.Command.get("Std_ResetEdit").getAction()
    names["command"] = plain(action[0].text()) if action else None
    return names


def key_texts():
    seqs = [FreeCADGui.Command.get(n).getShortcut() for n in ("Std_ResetEdit", "Std_CancelEdit")]
    return [QtGui.QKeySequence(s).toString(QtGui.QKeySequence.NativeText) for s in seqs]


def names_all(msg, names, keyed):
    want = [names["box"], names["dialog"], names["group"], names["page"]]
    want += key_texts() if keyed else [names["menu"], names["command"]]
    missing = [w for w in want if not w or w not in msg]
    return not missing, missing


def run():
    try:
        import Part
        import Sketcher

        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        mw.statusBar().messageChanged.connect(heard)
        names = real_names()
        state["names"] = names
        note("INFO the real names: %s; the key %r" % (names, key_texts()))
        check("the real names are all found",
              all(names.get(k) for k in ("box", "dialog", "group", "page", "menu", "command")),
              names)
        doc = FreeCAD.newDocument(DOC)
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(0, 0, 0), FreeCAD.Vector(10, 5, 0)), False)
        sk.addConstraint(Sketcher.Constraint("Distance", 0, 125 ** 0.5))
        doc.recompute()
        settle(1.0)

        # -- outside an edit: never -------------------------------------------
        gl().setFocus()
        settle(0.2)
        m = mark()
        escape(gl())
        check("outside an edit a plain Escape says nothing", not said_since(m), said_since(m))

        # -- taken: silent ------------------------------------------------------
        enter(sk)
        FreeCADGui.runCommand("Sketcher_CreateLine")
        settle(0.5)
        gl().setFocus()
        settle(0.2)
        m = mark()
        escape(gl())
        check("Escape quitting a sketch tool: silent", not said_since(m), said_since(m))

        start = sk.getPoint(0, 2)
        moved = point_drag(sk, with_escape=False)
        check("(the same drag without Escape moves the point: the drag is real)",
              (moved - start).Length > 0.5, (start, moved))
        doc.undo()
        settle(0.5)
        start = sk.getPoint(0, 2)
        m = mark()
        end = point_drag(sk)
        check("Escape cancelling a point drag: the point stays",
              (end - start).Length < 1e-6, (start, end))
        check("and silent", not said_since(m), said_since(m))
        check("and the edit is still on", in_edit())

        # A box selection waiting for its corners (Std_BoxSelection): Escape
        # ends it; the next Escape, nothing left to cancel, speaks
        gl().setFocus()
        settle(0.2)
        FreeCADGui.runCommand("Std_BoxSelection")
        settle(0.5)
        m = mark()
        escape(gl())
        check("Escape ending a box selection: silent", not said_since(m), said_since(m))
        m = mark()
        escape(gl())
        check("(and it was ended: the next Escape speaks)", len(said_since(m)) >= 1,
              said_since(m))

        menu = QtWidgets.QMenu(mw)
        menu.addAction("one")
        menu.addAction("two")
        menu.popup(mw.mapToGlobal(QtCore.QPoint(300, 300)))
        settle(0.5)
        m = mark()
        escape(menu)
        check("Escape closing a popup menu: closed", not menu.isVisible())
        check("and silent", not said_since(m), said_since(m))
        menu.deleteLater()

        tv = task_view()
        lists = [w for w in (tv.findChildren(QtWidgets.QListWidget) if tv else [])
                 if w.objectName() == "listWidgetConstraints"]
        editor = None
        if lists and lists[0].count():
            lists[0].setFocus()
            lists[0].setCurrentItem(lists[0].item(0))
            lists[0].editItem(lists[0].item(0))
            settle(0.5)
            editor = QtWidgets.QApplication.focusWidget()
        opened = isinstance(editor, QtWidgets.QLineEdit)
        m = mark()
        if opened:
            escape(editor)
        try:
            gone = opened and not editor.isVisible()
        except RuntimeError:
            gone = opened  # closed and deleted
        check("Escape closing the constraint list's inline editor: closed", gone, opened)
        check("and silent", not said_since(m), said_since(m))

        # -- nothing to cancel: said, each time ---------------------------------
        gl().setFocus()
        settle(0.2)
        before = report()
        m = mark()
        escape(gl())
        got = said_since(m)
        check("a plain Escape with nothing to cancel says it in the status bar", len(got) >= 1,
              got)
        msg = got[-1] if got else ""
        note("INFO the message: %r" % msg)
        ok, missing = names_all(msg, names, True)
        check("it names End edit's key, the checkbox, the dialog, the group and the page", ok,
              missing)
        check("the edit is still on", in_edit())
        check("nothing in the report view", report() == before,
              report()[len(before):][-200:])
        check("no in-view notice frame", not frames(), len(frames()))
        m = mark()
        escape(gl())
        check("a second Escape says it again", len(said_since(m)) >= 1, said_since(m))

        tv = task_view()
        target = None
        if tv is not None:
            for w in tv.findChildren(QtWidgets.QWidget):
                if (w.isVisible() and w.focusPolicy() != QtCore.Qt.NoFocus
                        and not isinstance(w, (QtWidgets.QLineEdit, QtWidgets.QAbstractItemView))):
                    target = w
                    break
        if target is not None:
            target.setFocus()
            settle(0.3)
        m = mark()
        escape(tv)
        check("an Escape in the edit's task panel says it too",
              tv is not None and len(said_since(m)) >= 1, (tv is not None, said_since(m)))
        check("the edit is still on", in_edit())

        # -- End edit bound to no key -------------------------------------------
        cmd = FreeCADGui.Command.get("Std_ResetEdit")
        state["shortcut"] = cmd.getShortcut()
        cmd.setShortcut("")
        settle(0.3)
        gl().setFocus()
        settle(0.2)
        m = mark()
        escape(gl())
        got = said_since(m)
        msg = got[-1] if got else ""
        note("INFO with no key: %r" % msg)
        ok, missing = names_all(msg, names, False)
        check("with no key it names the Edit menu and End edit instead", bool(got) and ok,
              missing)
        cmd.setShortcut(state["shortcut"])
        state["shortcut"] = None
        settle(0.3)

        # -- the preference ticked: the edit ends, nothing said ------------------
        FreeCAD.ParamGet(VIEW).SetBool("EscapeEndsEdit", True)
        settle(0.3)
        gl().setFocus()
        settle(0.2)
        m = mark()
        escape(gl())
        settle(0.5)
        check("with Escape ends the edit ticked, Escape ends the edit", not in_edit())
        check("and says nothing", not said_since(m), said_since(m))
        FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
        leave()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(VIEW).RemBool("EscapeEndsEdit")
    if state["shortcut"] is not None:
        try:
            FreeCADGui.Command.get("Std_ResetEdit").setShortcut(state["shortcut"])
        except Exception:
            pass
    try:
        leave()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
