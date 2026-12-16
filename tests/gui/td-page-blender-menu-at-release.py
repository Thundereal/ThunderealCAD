# SPDX-License-Identifier: LGPL-2.1-or-later
"""On a TechDraw page in the Blender navigation style, the page menu is decided
at the right button's release, whatever the platform sends it with.

The user, 2026-12-10, on Ubuntu (register 323): "with blender navigation
style, hold both left and right button is supposed to pan, but often it
false trigger the right click context menu", then "the double button drag
pan works on and off. the last one I did flash the menu instead of trigger
the pan". Their event log showed why: on xcb Qt sends the context menu event
at the right button's PRESS (styleHints().contextMenuTrigger is Press; on
Windows it is the release). A chord begun with the right button had no left
button down yet when the menu was asked for, so QGVNavStyleBlender let it
open, and the pan never started. A chord begun with the left button, or any
chord on Windows, was refused, which is why it worked on and off.

The gestures go in through the main window's QWindow (QTest), so Qt keeps
its own button state and asks for the menu when the platform would. Each
records whether the page menu opened and in which phase:
  - a right click: the menu opens once, at the release;
  - right then left down, moved, released: a pan, no menu;
  - right then left down, not moved: no menu;
  - left then right down, moved (the control, refused before too): no menu;
  - right then left down, the right released first: no menu;
  - a right press while a view is dragged with the left: no menu (what the
    drag does with it is the drag's own rule, docs/DragAbort.md).
Before the fix, on Linux, every gesture that begins with the right button
opened the menu at that press.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PageMenu"
Qt = QtCore.Qt
L, R = Qt.LeftButton, Qt.RightButton
VIEWPARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
state = {"done": False}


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


def page_view():
    for v in FreeCADGui.getMainWindow().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage":
            return v
    return None


def win():
    """the main window's QWindow: a press there sets Qt's button state and
    gets the menu asked for as the platform asks for it"""
    return FreeCADGui.getMainWindow().windowHandle()


def to_win(vp_point):
    return page_view().viewport().mapTo(FreeCADGui.getMainWindow(), vp_point)


class Popups:
    """records, with the phase it came in, and closes any menu that opens"""

    def __init__(self):
        self.seen = []
        self.phase = ""
        self.timer = QtCore.QTimer()
        self.timer.setInterval(30)
        self.timer.timeout.connect(self.poll)

    def poll(self):
        popup = QtWidgets.QApplication.activePopupWidget()
        if popup is not None:
            self.seen.append(self.phase)
            popup.close()

    def __enter__(self):
        self.timer.start()
        return self

    def __exit__(self, *exc):
        settle(0.4)
        self.poll()
        self.timer.stop()
        return False


def act(pop, phase, fn, *args):
    pop.phase = phase
    fn(win(), *args)
    settle(0.15)


def press(pop, phase, button, p):
    act(pop, phase, QtTest.QTest.mousePress, button, Qt.NoModifier, p)


def release(pop, phase, button, p):
    act(pop, phase, QtTest.QTest.mouseRelease, button, Qt.NoModifier, p)


def move(pop, phase, p):
    pop.phase = phase
    QtTest.QTest.mouseMove(win(), p)
    settle(0.03)


def path(p, dx=60, dy=40, n=8):
    return [QtCore.QPoint(p.x() + dx * i // n, p.y() + dy * i // n) for i in range(1, n + 1)]


def blank_point():
    """a point of the page with no view under it"""
    vp = page_view().viewport()
    return QtCore.QPoint(vp.width() // 6, vp.height() // 6)


def centre_scene():
    v = page_view()
    return v.mapToScene(v.viewport().rect().center())


def gestures():
    start = to_win(blank_point())
    away = QtCore.QPoint(start.x() + 200, start.y() + 150)

    with Popups() as pop:
        move(pop, "hover", start)
        press(pop, "right press", R, start)
        release(pop, "right release", R, start)
    check("a right click: the page menu opens once, at the release",
          pop.seen == ["right release"], pop.seen)

    before = centre_scene()
    with Popups() as pop:
        move(pop, "hover", start)
        press(pop, "right press", R, start)
        press(pop, "left press", L, start)
        last = start
        for q in path(start):
            move(pop, "moving", q)
            last = q
        release(pop, "left release", L, last)
        release(pop, "right release", R, last)
    moved = centre_scene() - before
    check("right then left down, moved: no menu", pop.seen == [], pop.seen)
    check("right then left down, moved: the page pans",
          abs(moved.x()) + abs(moved.y()) > 1.0, (round(moved.x(), 1), round(moved.y(), 1)))

    with Popups() as pop:
        move(pop, "hover", start)
        press(pop, "right press", R, start)
        press(pop, "left press", L, start)
        release(pop, "left release", L, start)
        release(pop, "right release", R, start)
    check("right then left down, not moved: no menu", pop.seen == [], pop.seen)

    with Popups() as pop:
        move(pop, "hover", start)
        press(pop, "left press", L, start)
        press(pop, "right press", R, start)
        last = start
        for q in path(start):
            move(pop, "moving", q)
            last = q
        release(pop, "right release", R, last)
        release(pop, "left release", L, last)
    check("left then right down, moved: no menu", pop.seen == [], pop.seen)

    with Popups() as pop:
        move(pop, "hover", start)
        press(pop, "right press", R, start)
        press(pop, "left press", L, start)
        last = start
        for q in path(start):
            move(pop, "moving", q)
            last = q
        release(pop, "right release", R, last)
        release(pop, "left release", L, last)
    check("right then left down, the right released first: no menu", pop.seen == [], pop.seen)

    # a right press in the middle of a left drag of a view
    view = page_view_item()
    if check("(a view to drag is found)", view is not None):
        vp = page_view().mapFromScene(view)
        at = to_win(vp)
        with Popups() as pop:
            move(pop, "hover", at)
            press(pop, "left press", L, at)
            last = at
            for q in path(at, 30, 0, 5):
                move(pop, "dragging", q)
                last = q
            press(pop, "right press", R, last)
            release(pop, "right release", R, last)
            release(pop, "left release", L, last)
        check("a right press during a left drag of a view: no menu", pop.seen == [], pop.seen)
        FreeCADGui.getMainWindow().setFocus()
        FreeCAD.ActiveDocument.undo() if FreeCAD.ActiveDocument.UndoCount else None

    # a plain right click still works after all of that
    with Popups() as pop:
        move(pop, "hover", away)
        press(pop, "right press", R, away)
        release(pop, "right release", R, away)
    check("a right click after the chords: the menu opens once, at the release",
          pop.seen == ["right release"], pop.seen)


def page_view_item():
    """a scene point where a press goes to the part view (its frame line)"""
    v = page_view()
    want = 65536 + 102
    for it in v.scene().items():
        if it.type() != want:
            continue
        r = it.sceneBoundingRect()
        for i in range(1, 24):
            for p in (QtCore.QPointF(r.left() + r.width() * i / 24, r.top() + 4.0),
                      QtCore.QPointF(r.left() + 4.0, r.top() + r.height() * i / 24)):
                for hit in v.items(v.mapFromScene(p)):
                    if hit.flags() & QtWidgets.QGraphicsItem.ItemIsSelectable:
                        if hit is it or hit.type() == want:
                            return p
                        break
    return None


def run():
    try:
        import TechDrawGui  # noqa: F401
        import Part  # noqa: F401

        VIEWPARAM.SetString("NavigationStyle", "Gui::BlenderNavigationStyle")
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        d = FreeCAD.newDocument(DOC)
        box = d.addObject("Part::Box", "Box")
        page = d.addObject("TechDraw::DrawPage", "Page")
        template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                         "Templates", "A4_Landscape_blank.svg")
        page.Template = template
        view = d.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.X, view.Y = 150, 100
        d.recompute()
        d.UndoMode = 1
        FreeCADGui.getDocument(DOC).getObject("Page").ShowFrames = True
        FreeCADGui.getDocument(DOC).getObject("Page").show()
        settle(3.0)
        if not check("the page is shown", page_view() is not None):
            return
        page_view().setFocus()
        settle(0.5)
        note("INFO context menu trigger: %s" % QtWidgets.QApplication.styleHints()
             .contextMenuTrigger())
        gestures()
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
