"""A hover that shows or hides an overlay's title bar leaves the task
panel's buttons where they are.

The user (306, 2026-12-10): editing a dimension, the task panel overlaid,
"mouse over will show the dock panel title bar. When the title bar appear,
the dialog box with the ok and cancel button will trigger layout change and
jump a little bit and then return to normal". Measured: at each show and
each hide the OK button was laid out 34 px to the right and 80 px wide, then
back, in the same millisecond, twice -- the overlay set its style sheet
again, the same text, and Qt re-polished everything in it. A paint in
between (Windows) shows the jump; sampling the place between event-loop
turns sees nothing, so an event filter counts every Move and Resize.

The overlay shows its title bar by where it takes the pointer to be: here a
test pointer (FreeCADGui._setOverlayTestPointer), with the mouse moves sent
to the widget under it -- the system pointer is not moved, which it was
(QCursor.setPos) until 324, and which Wayland does not allow at all. Setting
the test pointer refreshes the overlays, as a real pointer does through
their enter and leave events. Those events stay claimed by one row that
moves the system pointer, where that brings them (Xvfb and offscreen; not a
hidden Windows desktop, not Wayland).

Claims, every dock overlaid, each of three panels in the Tasks overlay:
a Python task dialog; a TechDraw dimension in edit, its own task panel (the
user's case); the Python dialog again with the Tasks overlay set to auto
hide:
  - the pointer brought onto the overlay and away, 3 times: its title bar
    shows and hides each time (auto hide: the panel shows and hides), or the
    rest proves nothing;
  - ... and the OK and Cancel buttons have no Move or Resize event (auto
    hide: the panel itself comes and goes, so: none laid out away and back
    within 50 ms; its first reveal narrows them by 2 px for about 250 ms as
    the overlay settles its width, a different thing, logged as INFO);
  - ... and the overlay's style sheet is the one in force throughout.
With the Python dialog, once, the system pointer moved and no test pointer
(Xvfb and offscreen only): the title bar shows and hides, from the overlay's
own enter and leave events.
And a transparency toggle of every overlay (Std_DockOverlayTransparentAll,
twice), a real change of look: no Move or Resize either.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROUNDS = 3
T0 = time.time()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def cls(w):
    return w.metaObject().className()


def ancestors(w):
    while w is not None:
        yield w
        w = w.parentWidget()


def overlay_of(w):
    for a in ancestors(w):
        if cls(a) == "Gui::OverlayTabWidget":
            return a
    return None


def task_buttons():
    found = {}
    for b in QtWidgets.QApplication.allWidgets():
        try:
            if not isinstance(b, QtWidgets.QPushButton) or not b.isVisible():
                continue
            text = b.text().replace("&", "")
            if text in ("OK", "Cancel") and any(
                cls(a) == "Gui::TaskView::TaskView" for a in ancestors(b)
            ):
                found[text] = b
        except RuntimeError:
            pass
    return found


def title_shown(overlay):
    return any(
        cls(c) == "Gui::OverlayTitleBar" and c.isVisible()
        for c in overlay.findChildren(QtWidgets.QWidget)
    )


class Panel:
    def __init__(self):
        self.form = QtWidgets.QWidget()
        lay = QtWidgets.QFormLayout(self.form)
        for i in range(4):
            lay.addRow("Value %d" % i, QtWidgets.QDoubleSpinBox())

    def accept(self):
        return True

    def reject(self):
        return True


class Moves(QtCore.QObject):
    def __init__(self, buttons):
        super().__init__()
        self.seen = []
        self.start = {}
        for b in buttons:
            g = b.geometry()
            self.start[b.text().replace("&", "")] = (g.x(), g.y(), g.width(), g.height())
            b.installEventFilter(self)

    def eventFilter(self, obj, ev):
        if ev.type() in (QtCore.QEvent.Move, QtCore.QEvent.Resize):
            g = obj.geometry()
            self.seen.append(
                (
                    obj.text().replace("&", ""),
                    ev.type().name,
                    (g.x(), g.y(), g.width(), g.height()),
                    round(time.time() - T0, 3),
                )
            )
        return False


def flickers(seen, start, within=0.05):
    """A button laid out away from where it was and back within `within`
    seconds -- the jump of 306 -- as (button, away, seconds)"""
    out = []
    last = dict(start)
    for k, (name, kind, geom, t) in enumerate(seen):
        if kind != "Move":
            continue
        before = last.get(name)
        last[name] = geom
        if before is None or geom == before:
            continue
        for name2, kind2, geom2, t2 in seen[k + 1 :]:
            if name2 == name and kind2 == "Move" and t2 - t <= within and geom2 == before:
                out.append((name, geom, round(t2 - t, 3)))
                break
    return out


#: where the overlays take the pointer to be (FreeCADGui._setOverlayTestPointer)
POINTER = {"at": None}


def glide(to, steps=6):
    """The pointer brought to `to`, global coordinates, in steps: each one
    the overlays' test pointer, and a mouse move sent to the widget under it.
    The user's own pointer is never moved (and on Wayland cannot be)"""
    mw = FreeCADGui.getMainWindow()
    start = POINTER["at"]
    if start is None:
        start = mw.mapToGlobal(mw.rect().center())
    for i in range(1, steps + 1):
        at = start + (to - start) * i / steps
        FreeCADGui._setOverlayTestPointer(at.x(), at.y())
        widget = QtWidgets.QApplication.widgetAt(at) or mw
        local = widget.mapFromGlobal(at)
        event = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(local),
                                  QtCore.QPointF(at), QtCore.Qt.NoButton, QtCore.Qt.NoButton,
                                  QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(widget, event)
        POINTER["at"] = at
        settle(0.02)


def auto_hide(overlay, on):
    """The overlay's auto hide, through its group, which it reloads on a
    change -- what its title bar's mode menu writes"""
    grp = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + overlay.objectName())
    if on:
        grp.SetBool("AutoHide", True)
    else:
        grp.RemBool("AutoHide")
    settle(1.0)
    return True


def make_dimension(doc):
    """A page with a view of a box and a DistanceX dimension on it"""
    import TechDrawGui  # noqa: F401  the view providers

    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg"
    )
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    doc.recompute()
    end = time.time() + 30
    while time.time() < end and view.waitingForResult():
        settle(0.1)
    dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
    dim.Type = "DistanceX"
    dim.References2D = [(view, "Edge0")]
    page.addView(dim)
    doc.recompute()
    page.ViewObject.show()
    settle(1.0)
    return dim


def real_pointer(name):
    """The route a user's pointer takes, kept claimed: the system pointer
    moved (QCursor.setPos), no test pointer, so the overlay hears of it only
    through its enter and leave events. Only where moving the pointer brings
    those events: X11 (Xvfb) and offscreen. A hidden Windows desktop moves it
    without them, and Wayland does not move it at all"""
    platform = QtGui.QGuiApplication.platformName()
    if platform not in ("xcb", "offscreen"):
        note("INFO %s: not on %s, where moving the pointer brings no enter or leave event"
             % (name, platform))
        return
    buttons = task_buttons()
    overlay = overlay_of(buttons["OK"]) if "OK" in buttons else None
    if not check("%s: the Tasks are overlaid" % name, overlay is not None):
        return
    FreeCADGui._setOverlayTestPointer()
    POINTER["at"] = None
    mw = FreeCADGui.getMainWindow()
    away = mw.mapToGlobal(QtCore.QPoint(mw.width() // 2, mw.height() // 2))
    if overlay.rect().contains(overlay.mapFromGlobal(away)):
        away = mw.mapToGlobal(QtCore.QPoint(mw.width() - 60, mw.height() // 2))
    onto = overlay.parentWidget().mapToGlobal(overlay.geometry().center())

    def move(to, steps=6):
        start = QtGui.QCursor.pos()
        for i in range(1, steps + 1):
            QtGui.QCursor.setPos(start + (to - start) * i / steps)
            settle(0.02)

    move(away)
    settle(1.5)
    move(onto)
    settle(1.0)
    shown = title_shown(overlay)
    move(away)
    settle(1.5)
    hidden = not title_shown(overlay)
    check("%s: the title bar shows and hides by the overlay's enter and leave events" % name,
          shown and hidden, (shown, hidden, platform))


def rounds(name, autohide=False):
    """The pointer onto the Tasks overlay and away, ROUNDS times; claims"""
    buttons = task_buttons()
    if not check("%s: a task panel with OK and Cancel" % name, len(buttons) == 2, sorted(buttons)):
        return
    overlay = overlay_of(buttons["OK"])
    if not check("%s: the Tasks are overlaid" % name, overlay is not None):
        return
    if autohide and not check("%s: the overlay set to auto hide" % name, auto_hide(overlay, True)):
        return
    mw = FreeCADGui.getMainWindow()
    away = mw.mapToGlobal(QtCore.QPoint(mw.width() // 2, mw.height() // 2))
    if overlay.rect().contains(overlay.mapFromGlobal(away)):
        away = mw.mapToGlobal(QtCore.QPoint(mw.width() - 60, mw.height() // 2))
    glide(away)
    settle(1.5)
    moves = Moves(buttons.values())
    shown, hidden, sheets = [], [], set()
    try:
        for _ in range(ROUNDS):
            # where the overlay is now: an auto-hidden one is a strip at its edge
            g = overlay.geometry()
            onto = overlay.parentWidget().mapToGlobal(g.center())
            if autohide:
                # hidden whole: its hint strip, the proxy widget, brings it
                proxy = FreeCADGui.getMainWindow().findChild(
                    QtWidgets.QWidget, overlay.objectName() + "Proxy"
                )
                if proxy is not None:
                    onto = proxy.mapToGlobal(proxy.rect().center())
                tb = overlay.tabBar()
                note(
                    "INFO auto hide, away: overlay visible %s %s; tab bar visible %s %s"
                    % (overlay.isVisible(), g.getRect(), tb.isVisible(), tb.geometry().getRect())
                )
            glide(onto)
            settle(1.0)
            if autohide and overlay.isVisible():
                glide(overlay.parentWidget().mapToGlobal(overlay.geometry().center()))
                settle(0.8)
            shown.append(title_shown(overlay) if not autohide else buttons["OK"].isVisible())
            sheets.add(overlay.styleSheet())
            glide(away)
            settle(1.5)
            hidden.append(
                not title_shown(overlay) if not autohide else not buttons["OK"].isVisible()
            )
            sheets.add(overlay.styleSheet())
    finally:
        if autohide:
            auto_hide(overlay, False)
            settle(0.5)
    what = "the panel" if autohide else "the title bar"
    if not check(
        "%s: %s shows and hides at each of %d rounds" % (name, what, ROUNDS),
        all(shown) and all(hidden),
        (shown, hidden),
    ):
        return
    if autohide:
        # the panel itself comes and goes: what is claimed is no jump and back
        jumps = flickers(moves.seen, moves.start)
        check(
            "%s: ... and OK and Cancel never jump and come back (within 50 ms)" % name,
            not jumps,
            jumps[:4],
        )
        note("INFO %s: every Move and Resize: %s" % (name, moves.seen[:16]))
    else:
        check(
            "%s: ... and OK and Cancel have no Move or Resize event" % name,
            not moves.seen,
            "%d events: %s" % (len(moves.seen), moves.seen[:16]),
        )
    check(
        "%s: ... and the overlay's style sheet is one throughout" % name,
        len(sheets) == 1,
        len(sheets),
    )


def run():
    try:
        doc = FreeCAD.newDocument("HoverStill")
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(1.0)
        FreeCADGui.Control.showDialog(Panel())
        settle(1.5)
        rounds("a Python task dialog")
        real_pointer("the system pointer, no test pointer")
        buttons = task_buttons()
        if buttons:
            moves = Moves(buttons.values())
            for _ in range(2):
                FreeCADGui.runCommand("Std_DockOverlayTransparentAll")
                settle(0.8)
            check(
                "a transparency toggle of every overlay, twice: no Move or Resize event",
                not moves.seen,
                "%d events" % len(moves.seen),
            )
        rounds("auto hide", autohide=True)
        FreeCADGui.Control.closeDialog()
        settle(1.0)
        dim = make_dimension(doc)
        FreeCADGui.getDocument(doc.Name).setEdit(dim.Name)
        settle(2.0)
        rounds("a dimension in edit")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCADGui._setOverlayTestPointer()
        try:
            FreeCADGui.Control.closeDialog()
        except Exception:
            pass
        try:
            gdoc = FreeCADGui.getDocument("HoverStill")
            if gdoc is not None:
                gdoc.resetEdit()
        except Exception:
            pass
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
