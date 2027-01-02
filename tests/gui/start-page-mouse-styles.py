# SPDX-License-Identifier: LGPL-2.1-or-later
"""The welcome page shows what the mouse does in each navigation style (register 1693).

Under the three boxes of the first start stands a band: turn, move and zoom, each with a
drawing of a mouse and the sentence the preferences have for it.

Claims, for every style the box offers: each of the three movements has a drawing and a
sentence; the drawing agrees with the sentence; choosing the style changes the band at
once; and a 3D view in that style does, with the buttons and keys drawn, what the band
says. The style the page starts with is the default one, CAD. The sentences are whole, in
English, German and Russian, at the least width the page has: each label is as high as
its text is at its width.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MOVES = ("Turn", "Move", "Zoom")
Qt = QtCore.Qt
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=15):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def band():
    found = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QFrame)
             if w.objectName() == "MouseStyleWidget"]
    return found[0] if len(found) == 1 else None


def style_box(widget):
    """The box with the styles: the one whose items carry a style's type name"""
    # from the main window, which Python keeps: with the handle of a parent asked for on
    # the way the handles of its children go as well
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QComboBox):
        data = bytes(box.itemData(0) or b"")
        if data.endswith(b"NavigationStyle"):
            return box
    return None


def shown(widget):
    """{movement: (buttons, keys, sentence, whether the drawing is shown)}"""
    out = {}
    for name in MOVES:
        drawing = widget.findChild(QtWidgets.QWidget, "mouseDrawing" + name)
        text = widget.findChild(QtWidgets.QLabel, "mouseText" + name)
        out[name] = (drawing.property("buttons"), int(drawing.property("keys")), text.text(),
                     not drawing.isHidden())
    return out


def value(flag):
    return int(getattr(flag, "value", flag))


CTRL, SHIFT, ALT = (value(k) for k in (Qt.ControlModifier, Qt.ShiftModifier, Qt.AltModifier))


def agrees(buttons, keys, sentence):
    """The drawing is the first way the English sentence names with a mouse: one that
    begins with the fingers on a touch screen has it after the first OR, in capitals. What
    a sentence says after its first stop is about editing."""
    ways = sentence.split(" OR ")
    first = ways[1] if "screen" in ways[0] and len(ways) > 1 else ways[0].split(" or ")[0]
    first = first.split(". ")[0].lower()
    want = {b for b, word in (("L", "left"), ("M", "middle"), ("R", "right")) if word in first}
    if "scroll" in first:
        want = {"W"}
    want_keys = ((CTRL * ("ctrl" in first)) | (SHIFT * ("shift" in first))
                 | (ALT * ("alt" in first)))
    return set(buttons) == want and keys == want_keys


def camera(view):
    cam = view.getCameraNode()
    turn = cam.orientation.getValue().getValue()
    return (tuple(turn), tuple(cam.position.getValue().getValue()), cam.height.getValue())


def what_happened(before, after):
    """Which of the three it was; a turn moves the camera too, and a zoom may"""
    turned = max(abs(a - b) for a, b in zip(before[0], after[0])) > 1e-3
    zoomed = abs(after[2] / before[2] - 1) > 1e-3
    moved = max(abs(a - b) for a, b in zip(before[1], after[1])) > 1e-3
    return "Turn" if turned else "Zoom" if zoomed else "Move" if moved else "nothing"


def do(view, port, buttons, keys):
    """What the band draws, done in the middle of the 3D view, by presses the window gets:
    a style may ask Qt which buttons are held, and an event sent to the view alone does not
    tell it"""
    window = port.window().windowHandle()
    spot = port.mapTo(port.window(), port.rect().center())
    mods = Qt.KeyboardModifiers(Qt.NoModifier)
    port.window().activateWindow()
    port.setFocus()
    QTest.mouseEvent(QTest.MouseAction.MouseMove, window, Qt.NoButton, mods, spot)
    pump(2)
    held_keys = [(mod, key) for bit, mod, key in ((CTRL, Qt.ControlModifier, Qt.Key_Control),
                                                  (SHIFT, Qt.ShiftModifier, Qt.Key_Shift),
                                                  (ALT, Qt.AltModifier, Qt.Key_Alt))
                 if keys & bit]
    for mod, key in held_keys:
        mods |= mod
        QTest.keyPress(window, key, mods)
    before = camera(view)
    if "W" in buttons:
        QTest.wheelEvent(window, QtCore.QPointF(spot), QtCore.QPoint(0, 120),
                         QtCore.QPoint(), mods)
        pump(5)
        after = camera(view)
    else:
        # the middle one first, as one holds it before the other
        which = {"L": Qt.LeftButton, "M": Qt.MiddleButton, "R": Qt.RightButton}
        order = [which[b] for b in "MLR" if b in buttons]
        for button in order:
            QTest.mousePress(window, button, mods, spot)
            pump(2)
        at = spot
        for step in range(1, 13):
            at = spot + QtCore.QPoint(5 * step, 7 * step)
            # with the keys: one that comes without them says that they were let go
            QTest.mouseEvent(QTest.MouseAction.MouseMove, window, Qt.NoButton, mods, at)
            pump(2)
        after = camera(view)
        for button in reversed(order):
            QTest.mouseRelease(window, button, mods, at)
            pump(2)
    for mod, key in reversed(held_keys):
        QTest.keyRelease(window, key, Qt.NoModifier)
    pump(5)
    return what_happened(before, after)


def texts_cut(widget):
    cut = []
    for name in MOVES:
        text = widget.findChild(QtWidgets.QLabel, "mouseText" + name)
        if not text.text() or text.height() < text.heightForWidth(text.width()):
            cut.append((name, text.height(), text.heightForWidth(text.width())))
    return cut


def run():
    view_prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
    try:
        mw = FreeCADGui.getMainWindow()
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Start").SetBool(
            "FirstStart2024", True)
        FreeCADGui.runCommand("Start_Start")
        pump(40)
        widget = band()
        if not check("the first start's page has the band", widget is not None):
            return
        box = style_box(widget)
        check("the page starts with the default style",
              bytes(box.currentData()) == b"Gui::CADNavigationStyle", bytes(box.currentData()))
        styles = [(box.itemText(i), bytes(box.itemData(i)).decode()) for i in range(box.count())]
        note("INFO styles: %s" % ", ".join(n for n, _ in styles))

        drawn = {}
        last = None
        for i, (label, name) in enumerate(styles):
            box.setCurrentIndex(i)
            drawn[name] = now = shown(widget)
            check("%s: a drawing and a sentence for each movement" % label,
                  all(v[3] and v[2] and (v[0] or v[1]) for v in now.values()), now)
            check("%s: the band changed with the choice" % label, now != last)
            check("%s: no sentence has a sign of the source in it" % label,
                  not [v[2] for v in now.values() if "&&" in v[2] or "||" in v[2]])
            check("%s: the drawings agree with the sentences" % label,
                  all(agrees(*v[:3]) for v in now.values()),
                  [m for m, v in now.items() if not agrees(*v[:3])])
            last = now

        # each sentence whole, at the least width the page takes
        size = mw.size()
        general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/General")
        english = {n: {m: v[2] for m, v in d.items()} for n, d in drawn.items()}
        for language in ("English", "German", "Russian"):
            general.SetString("Language", language)
            FreeCADGui.setLocale(language)
            pump(20)
            for width, height in ((1600, 1000), (640, 480)):
                mw.showNormal()
                mw.resize(width, height)
                pump(20)
                cut = {}
                for i, (label, name) in enumerate(styles):
                    style_box(widget).setCurrentIndex(i)
                    pump(5)
                    bad = texts_cut(widget)
                    if bad:
                        cut[name] = bad
                check("%s, window %dx%d: no sentence is cut" % (language, mw.width(), mw.height()),
                      not cut, cut)
            if language != "English":
                same = []
                for i, (label, name) in enumerate(styles):
                    style_box(widget).setCurrentIndex(i)
                    same += [(name, m) for m, v in shown(widget).items()
                             if v[2] == english[name][m]]
                check("%s: every sentence is translated" % language, not same, same)
        general.SetString("Language", "English")
        FreeCADGui.setLocale("English")
        mw.resize(size)
        pump(20)

        # and the 3D view does what is drawn
        doc = FreeCAD.newDocument("Mouse")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        pump(20)
        view = FreeCADGui.getDocument(doc.Name).ActiveView
        view.setAnimationEnabled(False)
        view.setCameraType("Orthographic")
        port = view.graphicsView().viewport()
        for label, name in styles:
            view.setNavigationType(name)
            did = {}
            for move in MOVES:
                view.viewIsometric()
                view.fitAll()
                pump(5)
                did[move] = do(view, port, *drawn[name][move][:2])
            check("%s: the 3D view does what the band says" % label,
                  all(did[m] == m for m in MOVES), did)
        FreeCAD.closeDocument(doc.Name)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    finally:
        view_prefs.RemString("NavigationStyle")
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    mw = FreeCADGui.getMainWindow()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(0, mw.close)


QtCore.QTimer.singleShot(1500, run)
