# SPDX-License-Identifier: LGPL-2.1-or-later
"""A tap goes where the finger is, wherever the mouse pointer rests.

Register 949, found under 947. The overlays pass a click on what they leave clear
on to the view under them, and asked where the POINTER was, not where the event
was. A finger's tap and a click sent by a program leave the pointer where it is: with
it resting over a clear part of a panel, a tap on the page was passed on although no
panel was there -- the page got one press and two releases, a tool took two points
of one click -- and a tap on a row of the tree went to the page behind the panel.

A TechDraw page, every dock overlaid, the tree's panel see-through. The pointer is
set for the overlays (Gui._setOverlayTestPointer), so the user's is not moved: first
at the window's corner, clear of the panels, then over a clear part of the tree's
panel. Each time a finger taps, and a click is sent:
  - on the page, clear of the panels: the page gets one press and one release, both
    there, and the view tapped is selected;
  - on a row of the tree: the row's object is selected, the page gets nothing;
  - on the clear part of the panel: the page under it gets one press and one release
    there. This one is by the panel's rule, "pass through on full transparent
    background", and holds wherever the pointer is.
And where the event passed on is not where the pointer is, the log says so (the
Report view with the "Dock" log level at Log).
"""
import os
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
    "PageRendererVg", False)
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView").SetString(
    "DocViewTarget", "Tab")
SAID = re.compile(r"overlay: event (\d+) at (-?\d+),(-?\d+) passed on")
S = {"done": False, "said": []}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(ms=300):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def named(name):
    for w in mw().findChildren(QtWidgets.QWidget):
        if cls(w) == name and w.isVisible():
            return w
    return None


def overlay_of(w):
    while w is not None and cls(w) != "Gui::OverlayTabWidget":
        w = w.parentWidget()
    return w


def see_through(tab):
    """the panel's transparent mode on, by its own button"""
    for button in tab.findChildren(QtWidgets.QAbstractButton):
        if button.objectName() == "OBTN Transparent":
            if not button.isChecked():
                button.click()
                settle(800)
            return button.isChecked()
    return False


class Heard(QtCore.QObject):
    """the presses and releases a widget gets, and where"""

    NAMES = {QtCore.QEvent.MouseButtonPress: "press", QtCore.QEvent.MouseButtonRelease: "release",
             QtCore.QEvent.MouseButtonDblClick: "double"}

    def __init__(self):
        super().__init__()
        self.got = []

    def eventFilter(self, _o, ev):
        name = self.NAMES.get(ev.type())
        if name:
            self.got.append((name, ev.globalPosition().toPoint().toTuple()))
        return False


def observe(_notifier, msg, _level):
    m = SAID.search(msg)
    if m:
        S["said"].append((int(m.group(2)), int(m.group(3))))


def tap(port, at):
    QtTest.QTest.touchEvent(port, S["device"]).press(0, at, port).commit()
    settle(60)
    QtTest.QTest.touchEvent(port, S["device"]).release(0, at, port).commit()


def click(port, at):
    for kind, buttons in ((QtCore.QEvent.MouseButtonPress, Qt.LeftButton),
                          (QtCore.QEvent.MouseButtonRelease, Qt.NoButton)):
        ev = QtGui.QMouseEvent(kind, QtCore.QPointF(at), QtCore.QPointF(port.mapToGlobal(at)),
                               Qt.LeftButton, buttons, Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(port, ev)
        settle(60)


def selected():
    return [o.Name for o in FreeCADGui.Selection.getSelection()]


def painted_near(image, at, reach):
    for dx in range(-reach, reach + 1):
        for dy in range(-reach, reach + 1):
            p = at + QtCore.QPoint(dx, dy)
            if image.rect().contains(p) and (image.pixel(p) >> 24) & 255:
                return True
    return False


def clear_spot(tab, port):
    """a point of the screen inside the panel, over the page, with nothing painted
    within 10 pixels"""
    image = tab.grab().toImage().convertToFormat(QtGui.QImage.Format_ARGB32)
    page = QtCore.QRect(port.mapToGlobal(QtCore.QPoint(0, 0)), port.size())
    for y in range(tab.height() - 40, 40, -7):
        for x in range(20, tab.width() - 20, 7):
            at = QtCore.QPoint(x, y)
            glob = tab.mapToGlobal(at)
            if page.contains(glob) and not painted_near(image, at, 10) \
                    and overlay_of(QtWidgets.QApplication.widgetAt(glob)) is tab:
                return glob
    return None


def document():
    doc = FreeCAD.newDocument("Parked")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    text = doc.addObject("TechDraw::DrawViewAnnotation", "Block")
    text.Text, text.TextSize = [chr(0x2588) * 3], 20
    page.addView(text)
    text.X, text.Y = 150, 105
    doc.recompute()
    page.ViewObject.show()
    settle(2500)
    return doc


def dark_place(gv):
    """a viewport pixel of the page on the text's ink, by what is painted"""
    image = gv.viewport().grab().toImage()
    ratio = image.devicePixelRatio()
    middle = gv.mapFromScene(QtCore.QPointF(1500, -1050))
    for r in range(0, 60, 2):
        for dx, dy in ((r, 0), (-r, 0), (0, r), (0, -r)):
            p = middle + QtCore.QPoint(dx, dy)
            q = QtCore.QPoint(int(p.x() * ratio), int(p.y() * ratio))
            if image.rect().contains(q) and image.pixelColor(q).lightness() < 80:
                return p
    return None


def round_of(where, tree, tab, port, page_at, row_at, spot):
    heard = Heard()
    port.installEventFilter(heard)
    try:
        page_glob = port.mapToGlobal(page_at).toTuple()
        for how, act in (("a finger's tap", tap), ("a click sent", click)):
            what = "the pointer %s, %s" % (where, how)
            FreeCADGui.Selection.clearSelection()
            settle(500)
            heard.got.clear()
            act(port, page_at)
            settle(600)
            check("%s on the page: one press, one release, there" % what,
                  heard.got == [("press", page_glob), ("release", page_glob)], heard.got)
            check("%s on the page: the view there is selected" % what, selected() == ["Block"],
                  selected())

            FreeCADGui.Selection.clearSelection()
            settle(500)
            heard.got.clear()
            act(tree.viewport(), row_at)
            settle(600)
            check("%s on a row of the tree: its object is selected" % what,
                  selected() == ["Template"], selected())
            check("%s on a row of the tree: the page gets nothing" % what, heard.got == [],
                  heard.got)

            FreeCADGui.Selection.clearSelection()
            settle(500)
            heard.got.clear()
            S["said"].clear()
            act(tree.viewport(), tree.viewport().mapFromGlobal(spot))
            settle(600)
            check("%s on the panel's clear part: the page under it gets one press, one release"
                  % what,
                  heard.got == [("press", spot.toTuple()), ("release", spot.toTuple())], heard.got)
            if where.startswith("clear"):
                check("%s on the panel's clear part: the log says the pointer is elsewhere" % what,
                      spot.toTuple() in S["said"], S["said"])
    finally:
        port.removeEventFilter(heard)


def body():
    mw().showMaximized()
    settle(1000)
    S["device"] = QtTest.QTest.createTouchDevice()
    document()
    if overlay_of(named("Gui::TreeWidget")) is None:
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2500)
    tree = named("Gui::TreeWidget")
    tab = overlay_of(tree) if tree is not None else None
    gv = named("TechDrawGui::QGVPage")
    if not check("the page is shown, and the tree in a panel over it, see-through",
                 tab is not None and gv is not None and see_through(tab)):
        return
    port = gv.viewport()
    gv.setTransform(QtGui.QTransform.fromScale(0.3, 0.3))
    gv.centerOn(QtCore.QPointF(1500, -1050))
    tree.expandAll()
    settle(1500)
    page_at = dark_place(gv)
    items = tree.findItems("Template", Qt.MatchExactly | Qt.MatchRecursive)
    row = tree.visualItemRect(items[0]) if items else QtCore.QRect()
    row_at = QtCore.QPoint(row.left() + 40, row.center().y())
    spot = clear_spot(tab, port)
    under = QtWidgets.QApplication.widgetAt(port.mapToGlobal(page_at)) if page_at else None
    if not check("a place on the view clear of the panels, a row of the tree, a clear part of its "
                 "panel over the page", under is port and row.height() > 0
                 and tree.viewport().rect().contains(row_at) and spot is not None,
                 (cls(under) if under is not None else None, row.getRect(),
                  spot.toTuple() if spot else None)):
        return
    corner = mw().mapToGlobal(QtCore.QPoint(3, mw().height() - 3))
    FreeCAD.setLogLevel("Dock", "Log")
    FreeCAD.Console.AttachObserver(observe)
    for where, at in (("clear of the panels", corner), ("over the panel's clear part", spot)):
        FreeCADGui._setOverlayTestPointer(at.x(), at.y())
        settle(1000)
        round_of(where, tree, tab, port, page_at, row_at, spot)


def run():
    try:
        body()
    except Exception:
        note("FAIL the script | " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCADGui._setOverlayTestPointer()
        if not S["done"]:
            S["done"] = True
            for name in list(FreeCAD.listDocuments().keys()):
                FreeCAD.closeDocument(name)
            note("DONE")
            QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
