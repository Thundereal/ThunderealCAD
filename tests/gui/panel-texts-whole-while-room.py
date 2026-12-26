"""A PartDesign panel shows its texts whole while there is room, "..." below.

opwin, in the Classic look, the right overlay dragged to 320 px: the Pad's
"Reversed" had 72 of the 79 px it needs, "Linearize" 72 of 78. PartDesign's
panels let a text go down to about six letters so that a panel can be made
narrow (the reporter, 2026-10-23: "to have sensible minimum size too"), and
asked for no more than that: 226 px for the Pad as an overlay, 299 with every
text whole. Width alone did not cure it either: the Hole's panel as wide as all
its texts take still gave "Include in depth" 74 of its 109 px.

As ruled (notes, 2026-12-22): a panel whose width nobody chose asks for its
whole texts, up to a third of the window; a width the user dragged stays, also
one dragged before the panel opened, widened to the least width only; what does
not fit ends in "...", the whole text in its hint; a panel does not move back
and forth as its texts change with its mode.

The Classic look, a fresh profile. For the Pad, the Pocket, the Revolution, the
Hole and the Fillet, claims:
  - docked, never dragged: every text whole; the edit ended, the dock is back;
  - laid over the view, never dragged: the same, solid and see-through, and the
    overlay no wider than a third of the window;
  - the overlay dragged to 200 before: no wider than the panel's least width;
    a text is cut, each one cut has its whole text first in its hint, and is
    drawn with "..."; the edit ended, 200 again;
  - the overlay dragged to 320 before: it stays at 320, and every text is whole
    where 320 is as wide as the panel's texts take. How wide that is depends on
    the fonts (g1pro's Revolution: 333), so it is the panel's own width that
    says it, the one it took undragged;
  - the overlay dragged to that own width before: it stays, every text whole.
And:
  - the Pad's Type and the Hole's Threaded switched there and back, docked and
    overlaid: never narrower than before, as wide the second time as the first,
    and every text whole after each switch;
  - a text of the Pad's made longer during the edit, docked and overlaid: it is
    whole as well; the width stays when it is short again, and is back after
    the edit;
  - the dock dragged narrower during the Pad's edit: it stays there, at the
    least width or above, its cut texts with "...", and a text made longer
    then does not widen it;
  - "Select reference..." chosen in the Pad's direction box and in a Linear
    pattern's, whose button or box blinks between two texts while it waits:
    the panel does not grow at each blink, and nothing in it changes its width
    (register 982: fourteen of its names and boxes stood wide for a moment at
    every blink), and a label that blinks is held from the start at what the
    longer of its two texts takes: measured by the texts seen so far, the
    panel took its place a second time when the other one first showed
    (register 982 again, on the Mac: "Axis:" and "Selecting", 304 px and then
    306), docked, overlaid, and with the dock
    dragged narrow, where it does not move at all; and it can be dragged
    narrower than its texts take whole, the pattern's form in a splitter too;
  - the Pad's direction fields, hidden until a direction is asked for: not
    shown, a number field holds no more than its few letters' width; shown,
    what its number takes; hidden and shown again, the same (register 1073).
Pictures of each, texts-<panel>-<phase>.png, go to notes.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "PanelTexts"
KINDS = ("Pad", "Pocket", "Revolution", "Hole", "Fillet")
counts = {"pass": 0, "fail": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    cond = bool(cond)
    counts["pass" if cond else "fail"] += 1
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def until(so, limit):
    """Until it is so in two looks, one after the other: what a panel does after a change
    waits for windows to paint, and is slow where few frames are composed (register 1208)"""
    end, looks = time.time() + limit, 0
    while looks < 2 and time.time() < end:
        looks = looks + 1 if so() else 0
        settle(0.05)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def combo_dock():
    return next((d for d in mw().findChildren(QtWidgets.QDockWidget)
                 if d.objectName() == "Combo View"), None)


def show_tasks():
    d = combo_dock()
    d.show()
    tabs = d.widget().findChild(QtWidgets.QTabWidget)
    for i in range(tabs.count() if tabs else 0):
        if tabs.tabText(i).replace("&", "") == "Tasks":
            tabs.setCurrentIndex(i)
    settle(0.6)


def holder():
    """The overlay the Combo View is in, or its dock"""
    w = combo_dock()
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return combo_dock()


def overlaid():
    return cls(holder()) == "Gui::OverlayTabWidget"


def task_area():
    for a in combo_dock().findChildren(QtWidgets.QScrollArea):
        w = a.widget()
        if a.isVisible() and w is not None and cls(w) == "Gui::TaskView::TaskPanel":
            return a
    return None


def task_view():
    return next((w for w in combo_dock().findChildren(QtWidgets.QWidget)
                 if cls(w) == "Gui::TaskView::TaskView"), None)


def plain(w):
    return w.text().replace("&", "")


losses = {}


def lost(w, opt, what, control):
    """What the style draws less of a button's text than its contents have room
    for, seen by a line of underscores too long for it (register 1186)"""
    app = QtWidgets.QApplication.instance()
    key = (control, app.style().objectName(), app.styleSheet(), w.font().toString())
    if key not in losses:
        opt.rect = QtCore.QRect(0, 0, 200, max(w.height(), w.fontMetrics().height() + 8))
        opt.icon = QtGui.QIcon()
        opt.state |= QtWidgets.QStyle.State_Enabled
        pictures = []
        ratio = w.devicePixelRatioF()
        for text in (" ", "_" * 200):
            image = QtGui.QImage(opt.rect.size() * ratio, QtGui.QImage.Format_ARGB32_Premultiplied)
            image.setDevicePixelRatio(ratio)
            image.fill(w.palette().color(w.backgroundRole()))
            painter = QtGui.QPainter(image)
            painter.setFont(w.font())
            opt.text = text
            w.style().drawControl(control, opt, painter, w)
            painter.end()
            pictures.append(image)
        bare, line = pictures
        seen = [x for x in range(line.width()) if any(bare.pixel(x, y) != line.pixel(x, y)
                                             for y in range(line.height()))]
        shown = (seen[-1] - seen[0] + 1) / ratio if seen else 200
        losses[key] = max(0, int(w.style().subElementRect(what, opt, w).width() - shown + 0.02))
        note("INFO the style draws %d px less of a %s's text than it has room for"
             % (losses[key], type(w).__name__))
    return losses[key]


def text_width(w, text):
    """To the end of the last letter, up to a pixel of the screen (register 1200)"""
    fm = QtGui.QFontMetricsF(w.font())
    end = fm.horizontalAdvance(text) - max(0.0, fm.rightBearing(text[-1]))
    ratio = w.devicePixelRatioF()
    return math.ceil(end * ratio - 1e-6) / ratio


def room_and_text(w):
    """The width the widget has for its text, and the text's own: in whole
    pixels, up, and one that fits as wide as its room at the most"""
    has, takes = room_and_exact(w)
    return has, has if takes <= has + 0.02 else max(has + 1, math.ceil(takes - 0.02))


def room_and_exact(w):
    if isinstance(w, QtWidgets.QLabel):
        pad = 8 if cls(w) == "Gui::ElideLabel" else 0
        return (w.contentsRect().width() - 2 * w.margin() - pad, text_width(w, w.text()))
    opt = QtWidgets.QStyleOptionButton()
    opt.initFrom(w)
    opt.text = w.text()
    opt.icon = w.icon()
    opt.iconSize = w.iconSize()
    if isinstance(w, QtWidgets.QPushButton):
        if w.autoDefault():
            opt.features |= QtWidgets.QStyleOptionButton.AutoDefaultButton
        what = QtWidgets.QStyle.SE_PushButtonContents
        control = QtWidgets.QStyle.CE_PushButton
    elif isinstance(w, QtWidgets.QRadioButton):
        what = QtWidgets.QStyle.SE_RadioButtonContents
        control = QtWidgets.QStyle.CE_RadioButton
    else:
        what = QtWidgets.QStyle.SE_CheckBoxContents
        control = QtWidgets.QStyle.CE_CheckBox
    icon = 0 if w.icon().isNull() else w.iconSize().width() + 4
    room = w.style().subElementRect(what, opt, w).width() - icon
    return (room - lost(w, opt, what, control),
            text_width(w, plain(w)))


def texts():
    out = []
    kinds = (QtWidgets.QCheckBox, QtWidgets.QRadioButton, QtWidgets.QLabel, QtWidgets.QPushButton)
    for w in task_area().widget().findChildren(QtWidgets.QWidget):
        if not isinstance(w, kinds) or not w.isVisible() or not w.text():
            continue
        if isinstance(w, QtWidgets.QLabel) and (w.wordWrap() or "<" in w.text()):
            continue
        out.append(w)
    return out


def cut():
    res = []
    for w in texts():
        has, takes = room_and_text(w)
        if has < takes:
            res.append((w, has, takes))
    return res


def told(items):
    return ["%s %r %d<%d" % (cls(w), plain(w)[:20], has, takes) for w, has, takes in items]


def picture(name):
    holder().grab().save(os.path.join(OUT, "texts-%s.png" % name))


def hint_of(w):
    """What the widget's hint says, asked as the pointer resting on it does"""
    QtWidgets.QToolTip.hideText()
    p = QtCore.QPoint(4, w.height() // 2)
    QtWidgets.QApplication.sendEvent(
        w, QtGui.QHelpEvent(QtCore.QEvent.ToolTip, p, w.mapToGlobal(p)))
    text = QtWidgets.QToolTip.text()
    QtWidgets.QToolTip.hideText()
    return text


def dotted(w, has):
    """Drawn as the text shortened with "..." is: the same picture as the
    widget holding that shorter text, at the same size. An Elide widget is
    left out: it draws itself."""
    if cls(w).startswith("Gui::Elide"):
        return True
    full = w.text()
    short = w.fontMetrics().elidedText(full, Qt.ElideRight, has, Qt.TextShowMnemonic)
    now = w.grab().toImage()
    was = w.blockSignals(True)
    w.setText(short)
    other = w.grab().toImage()
    w.setText(full)
    w.blockSignals(was)
    return now == other


def check_cut(tag):
    """Each text cut is drawn with "...", its hint begins with the whole of it"""
    items = cut()
    note("INFO %s: cut %s" % (tag, told(items)))
    bad = []
    for w, has, takes in items:
        hint = hint_of(w)
        if not hint.replace("<p>", "").startswith(plain(w)):
            bad.append("%r hint %r" % (plain(w), hint[:50]))
        if not dotted(w, has):
            bad.append("%r not drawn with dots" % plain(w))
    check("%s: each cut text ends in '...', the whole of it in its hint" % tag, not bad, bad)
    return items


def make():
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    sk = body.newObject("Sketcher::SketchObject", "Sketch")
    sk.Support = (box, ["Face6"])
    sk.MapMode = "FlatFace"
    sk.addGeometry(Part.Circle(FreeCAD.Vector(5, 5, 0), FreeCAD.Vector(0, 0, 1), 2))
    doc.recompute()
    return doc, body, box, sk


def feature(doc, body, box, sk, kind):
    f = body.newObject("PartDesign::" + kind, kind)
    if kind == "Fillet":
        f.Base = (box, ["Edge1", "Edge2"])
    else:
        f.Profile = sk
    if kind == "Revolution":
        f.ReferenceAxis = (sk, ["V_Axis"])
    doc.recompute()
    return f


def edit(f):
    FreeCADGui.getDocument(DOC).setEdit(f, 0)
    settle(2.5)


def end():
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(1.5)


def focus_field():
    """The focus in a field of the panel: an overlay is solid then"""
    mw().activateWindow()
    spin = next((w for w in task_area().widget().findChildren(QtWidgets.QAbstractSpinBox)
                 if w.isVisible() and w.isEnabled()), None)
    if spin is not None:
        spin.setFocus()
    settle(0.8)


def drag_overlay(width):
    """The overlay's size grip dragged until it is width px wide: brought up by
    the pointer on the title, pressed, and moved with the button held. A move
    with no button held is passed on through a clear part of the panel to the
    view (register 949), so the grip never saw one that ended over the panel"""
    win = mw().windowHandle()

    def point(p, wait):
        FreeCADGui._setOverlayTestPointer(p.x(), p.y())
        QtTest.QTest.mouseMove(win, mw().mapFromGlobal(p))
        settle(wait)

    try:
        for _ in range(3):
            hold = holder()
            if abs(hold.width() - width) <= 1:
                break
            g = hold.mapToGlobal(QtCore.QPoint(0, 0))
            grip = None
            for step in range(12):
                point(g + QtCore.QPoint(hold.width() // 2 + step % 3, 6 + 4 * (step // 3 % 3)), 0.3)
                grip = next((w for w in hold.findChildren(QtWidgets.QWidget)
                             if cls(w) == "Gui::OverlaySizeGrip" and w.isVisible()), None)
                if grip is not None:
                    break
            if grip is None:
                note("INFO the overlay's size grip did not come up")
                return
            middle = mw().mapToGlobal(QtCore.QPoint(0, 0)).x() + mw().width() // 2
            at_left = g.x() + hold.width() // 2 < middle
            start = grip.mapToGlobal(grip.rect().center())
            # to where the edge is to be, not by as much as it has to move
            end = QtCore.QPoint(g.x() + (width if at_left else hold.width() - width), start.y())
            point(start, 0.2)
            QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, mw().mapFromGlobal(start))
            for i in range(1, 6):
                point(start + (end - start) * i / 5, 0.05)
            QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, mw().mapFromGlobal(end))
            settle(0.4)
    finally:
        FreeCADGui._setOverlayTestPointer()
        settle(0.4)


def drag_edge(dock, dx):
    """The dock's edge toward the 3D view dragged by dx away from the dock, as
    the mouse does it (task-box-fits-fresh-width.py)"""
    w = mw()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = dock.geometry()
    if w.dockWidgetArea(dock) == Qt.LeftDockWidgetArea:
        start = QtCore.QPoint(g.right() + max(ext, 2) // 2 + 1, g.center().y())
        dx = -dx
    else:
        start = QtCore.QPoint(g.left() - max(ext, 2) // 2 - 1, g.center().y())

    def send(kind, pos, buttons):
        QtWidgets.QApplication.sendEvent(w, QtGui.QMouseEvent(
            kind, QtCore.QPointF(pos), QtCore.QPointF(w.mapToGlobal(pos)),
            Qt.LeftButton, buttons, Qt.NoModifier))

    send(QtCore.QEvent.MouseMove, start, Qt.NoButton)
    settle(0.1)
    send(QtCore.QEvent.MouseButtonPress, start, Qt.LeftButton)
    for i in range(1, 11):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(-dx * i // 10, 0), Qt.LeftButton)
        settle(0.03)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(-dx, 0), Qt.NoButton)
    settle(0.8)


own = {}   # as wide as each panel's overlay is by itself, solid, every text whole


def undragged(features, phase):
    for kind, f in features.items():
        show_tasks()
        before = holder().width()
        edit(f)
        tag = "%s, %s" % (kind, phase)
        third = mw().width() // 3
        for look in ("solid", "see-through") if overlaid() else ("",):
            if look == "see-through":
                FreeCADGui.runCommand("Std_DockOverlayTransparentAll")
            focus_field()
            name = tag + (", " + look if look else "")
            note("INFO %s: %d before, %d now, a third of the window %d, least %d, room %d" % (
                name, before, holder().width(), third, task_view().minimumSizeHint().width(),
                task_area().viewport().width()))
            picture("%s-%s%s" % (kind, phase, "-" + look if look else ""))
            items = cut()
            whole_here = check("%s: every text is whole" % name, not items, told(items))
            if look == "solid" and whole_here:
                own[kind] = holder().width()
            check("%s: no wider than a third of the window" % name, holder().width() <= third + 8,
                  (holder().width(), third))
        if overlaid():
            FreeCADGui.runCommand("Std_DockOverlayTransparentAll")
            settle(0.8)
        end()
        after = holder().width()
        check("%s: the edit ended, the width is back" % tag, abs(after - before) <= 8,
              (before, after))


def longer(f, phase):
    """A text that grows during the edit, as a mode's or a language's may"""
    show_tasks()
    before = holder().width()
    edit(f)
    opened = holder().width()
    label = next((w for w in texts() if isinstance(w, QtWidgets.QLabel)
                  and plain(w).startswith("Length")), None)
    if check("%s: the Pad has its Length label" % phase, label is not None):
        was = label.text()
        label.setText("Length measured along the axis")
        settle(1.5)
        until(lambda: not cut(), 6)
        items = cut()
        wide = holder().width()
        check("%s: a text made longer during the edit is whole too" % phase, not items,
              (told(items), opened, wide))
        picture("Pad-longer-%s" % phase)
        label.setText(was)
        settle(1.5)
        check("%s: short again, the width stays" % phase, abs(holder().width() - wide) <= 2,
              (wide, holder().width()))
    end()
    check("%s: the edit with the longer text ended, the width is back" % phase,
          abs(holder().width() - before) <= 8, (before, holder().width()))


def modes(features, phase):
    def swing(name, switch, there, back):
        name = "%s, %s" % (name, phase)
        first = holder().width()
        bad = []

        def at(value):
            switch(value)
            settle(1.2)
            bad.extend(told(cut()))
            return holder().width()

        second, third, fourth = at(there), at(back), at(there)
        check("%s: every text is whole after each switch" % name, not bad, bad)
        note("INFO %s: %s" % (name, (first, second, third, fourth)))
        check("%s: never narrower, no moving back and forth" % name,
              first <= second == third == fourth, (first, second, third, fourth))

    edit(features["Pad"])
    combo = next((w for w in task_area().widget().findChildren(QtWidgets.QComboBox)
                  if w.objectName() == "changeMode" and w.isVisible()), None)
    if check("the Pad has its Type box", combo is not None):
        now = combo.currentIndex()
        for i in range(combo.count()):
            if i != now:
                swing("the Pad's Type %d, %d and back" % (now, i), combo.setCurrentIndex, i, now)
        combo.setCurrentIndex(now)
        settle(1)
    end()
    edit(features["Hole"])
    boxes = [w for w in task_area().widget().findChildren(QtWidgets.QComboBox) if w.isVisible()]
    note("INFO the Hole's boxes: %s" % [(w.objectName(), w.count()) for w in boxes])
    thread = next((w for w in boxes if w.objectName() == "ThreadType" and w.count() > 1), None)
    if check("the Hole has its Standard box", thread is not None):
        now = thread.currentIndex()
        other = 1 if now != 1 else 0
        swing("the Hole's Standard %d, %d and back" % (now, other), thread.setCurrentIndex,
              other, now)
        thread.setCurrentIndex(now)
        settle(1)
    end()


def pattern(doc):
    # a body of its own: the box alone, as a user patterns it
    body = doc.addObject("PartDesign::Body", "PatternBody")
    box = body.newObject("PartDesign::AdditiveBox", "PatternBox")
    box.Length = box.Width = box.Height = 10
    f = body.newObject("PartDesign::LinearPattern", "Linear")
    f.Originals = [box]
    f.Direction = (box, ["Edge1"])
    f.Length = 100
    f.Occurrences = 2
    doc.recompute()
    return f


def says(w):
    # what Gui::WidgetBlinker blinks: any of these
    if isinstance(w, QtWidgets.QComboBox):
        return w.currentText()
    if isinstance(w, QtWidgets.QLineEdit):
        return w.placeholderText()
    if isinstance(w, (QtWidgets.QAbstractButton, QtWidgets.QLabel)):
        return plain(w)
    return ""


def wait_for_pick(tag, dragged_narrow=False):
    """The open panel's "Select reference..." chosen: the widths while it waits"""
    select = "Select reference..."
    box = next((w for w in task_area().widget().findChildren(QtWidgets.QComboBox)
                if w.isVisible() and w.findText(select) >= 0), None)
    if not check("%s: a box with %r is shown" % (tag, select), box is not None):
        return
    before = holder().width()
    index = box.findText(select)
    box.setCurrentIndex(index)
    box.activated.emit(index)
    widths, blinked = [], set()
    # every name, number and box of the panel, at each turn of the event loop
    # and not a tenth of a second later: a width that is back by then was seen
    members = [w for w in task_area().widget().findChildren(QtWidgets.QWidget)
               if w.isVisible() and w.property("fitMinWidth") is not None]
    had, moved = {}, {}
    # the box itself, each time one of these changes: what it shows, its width,
    # the least width it is held at, and what Qt would have for it. A width
    # that moves says by these who moved it (the macOS run: 130 and 163 by
    # turns in a panel that stood still)
    held = []
    # each label that blinks: the least width it is held at, from a moment
    # after the choice on -- the panel is measured at the next turn of the
    # event loop -- past the first showing of its other text
    labels = {}

    def box_now():
        return (says(box), box.width(), box.minimumWidth(), box.sizeHint().width(),
                box.minimumSizeHint().width())
    begun = time.time()
    while time.time() < begun + 6:
        turned = time.time()
        while time.time() < turned + 0.1:
            QtWidgets.QApplication.processEvents()
            for i, w in enumerate(members):
                now = w.width()
                # from the second blink on: they may take their place at the first
                if time.time() > begun + 1.4 and had.get(i, now) != now:
                    moved.setdefault("%s '%s'" % (type(w).__name__, says(w)), []).append(
                        (had[i], now))
                had[i] = now
            if not held or held[-1] != box_now():
                held.append(box_now())
            if time.time() > begun + 0.25:
                for w in task_area().widget().findChildren(QtWidgets.QLabel):
                    if w.isVisible() and w.property("widgetBlinks"):
                        seen = labels.setdefault(w.objectName() or says(w), [])
                        if not seen or seen[-1] != (says(w), w.minimumWidth()):
                            seen.append((says(w), w.minimumWidth()))
            time.sleep(0.005)
        blinked.add("Selecting" in [says(w) for w in
                                    task_area().widget().findChildren(QtWidgets.QWidget)
                                    if w.isVisible()])
        now = (holder().width(), box.width())
        if not widths or widths[-1] != now:
            widths.append(now)
    check("%s: precondition, it waits and blinks" % tag, blinked == {True, False}, blinked)
    # it may take its place once, at the first blink; not step by step
    if not check("%s: waiting for the pick, the panel does not grow at each blink" % tag,
                 len(widths) <= 2, (before, widths)):
        note("INFO %s: the box, few letters %s, in a viewport of %d: "
             "(shows, width, least, hint, least hint) %s"
             % (tag, box.property("fitMinWidth"), task_area().viewport().width(), held[:16]))
    check("%s: waiting for the pick, nothing in the panel changes its width at a blink" % tag,
          not moved, (len(moved), {k: v[:4] for k, v in list(moved.items())[:4]}))
    for name, seen in labels.items():
        # it takes its place for the text it shows first, before the other shows; where few
        # frames are composed that is later than the first look
        while len(seen) > 1 and seen[0][0] == seen[1][0]:
            seen.pop(0)
        check("%s: waiting for the pick, the label %r is held at one width for both its texts"
              % (tag, name), len(set(least for _, least in seen)) == 1, seen[:6])
    if not labels:
        note("INFO %s: no label blinks here" % tag)
    if dragged_narrow:
        check("%s: waiting for the pick, the dock stays as dragged" % tag,
              all(abs(w[0] - before) <= 2 for w in widths), (before, widths))
    picture("waiting-%s" % tag.replace(" ", "-").replace(",", ""))


def choose(box, text):
    index = box.findText(text)
    box.setCurrentIndex(index)
    box.activated.emit(index)
    settle(1.5)


def hidden_numbers(f):
    """The Pad's direction fields, hidden with their group until a direction
    is asked for: not shown, a number field holds no more than its few
    letters' width; shown, it is measured as it is laid out; hidden and
    shown again it is as wide as before (register 1073: never laid out, a
    field is 640x480, and a style that sizes a field's arrows by its height
    had 250 px of arrows for it -- 279 px held by each of three fields that
    nobody saw, and the dock went from 246 to 408 when they were shown)"""
    show_tasks()
    edit(f)
    panel = task_area().widget()
    fields = [w for w in panel.findChildren(QtWidgets.QAbstractSpinBox)
              if w.property("fitMinWidth") is not None]
    unseen = [w for w in fields if not w.isVisible()]
    seen = [w for w in fields if w.isVisible()]
    note("INFO the Pad's number fields not shown: %s" % [
        (w.objectName(), "%dx%d" % (w.width(), w.height()), w.minimumWidth(),
         w.property("fitMinWidth")) for w in unseen])
    if not check("the Pad: precondition, number fields shown and not shown", seen and unseen,
                 (len(seen), len(unseen))):
        end()
        return
    check("the Pad: a number field not shown holds no more than its few letters' width",
          all(w.minimumWidth() <= w.property("fitMinWidth") for w in unseen),
          [(w.objectName(), w.minimumWidth(), w.property("fitMinWidth")) for w in unseen
           if w.minimumWidth() > w.property("fitMinWidth")])
    select = "Select reference..."
    box = next((w for w in panel.findChildren(QtWidgets.QComboBox)
                if w.isVisible() and w.findText(select) >= 0), None)
    if not check("the Pad: its direction box is shown", box is not None):
        end()
        return
    home = box.currentText()
    most = max(w.minimumWidth() for w in seen)
    widths = []
    for turn in (1, 2):
        choose(box, select)
        now = [w for w in unseen if w.isVisible()]
        if not check("the Pad, a direction asked for (%d): its fields are shown" % turn, now,
                     len(now)):
            break
        widths.append([w.minimumWidth() for w in now])
        note("INFO the Pad, a direction asked for (%d): %s; the widest of the others holds %d"
             % (turn, [(w.objectName(), w.text(), w.width(), w.minimumWidth()) for w in now],
                most))
        # a direction's "0.00" takes no more than a length with its unit
        check("the Pad, a direction asked for (%d): a field shown holds what its number takes"
              % turn, all(w.minimumWidth() <= most + 8 for w in now),
              [(w.objectName(), w.minimumWidth()) for w in now])
        choose(box, home)
        check("the Pad, the direction as it was (%d): its fields are not shown" % turn,
              not any(w.isVisible() for w in now))
    if len(widths) == 2:
        check("the Pad: hidden and shown again, the fields hold what they held",
              widths[0] == widths[1], widths)
    end()


whole = {}   # as wide as each panel is with every text whole, nothing dragged


def picks(features, linear, phase):
    for name, f in (("the Pad", features["Pad"]), ("the Linear pattern", linear)):
        show_tasks()
        before = holder().width()
        edit(f)
        whole[name] = holder().width()
        wait_for_pick("%s, %s" % (name, phase))
        end()
        check("%s, %s: the edit ended while it waited, the width is back" % (name, phase),
              abs(holder().width() - before) <= 8, (before, holder().width()))


def picks_dragged(features, linear):
    for name, f in (("the Pad", features["Pad"]), ("the Linear pattern", linear)):
        show_tasks()
        edit(f)
        d = combo_dock()
        least = task_view().minimumSizeHint().width() + d.width() - task_view().width()
        drag_edge(d, least - d.width() - 60)
        settle(1)
        # the pattern's form is in a splitter: its least width was the whole one
        check("%s, docked: it can be dragged narrower than its texts take whole" % name,
              d.width() <= whole[name] - 30, (whole[name], d.width()))
        # what the panel measured at each blink goes to the log beside
        # ("task texts: least ... whole ... room ... given ...")
        FreeCAD.setLogLevel("TaskView", "Log")
        try:
            wait_for_pick("%s, docked, dragged narrow" % name, True)
        finally:
            FreeCAD.setLogLevel("TaskView", "Default")
        end()


def dragged(features):
    show_tasks()
    drag_overlay(200)
    if not check("the overlay is dragged to 200", abs(holder().width() - 200) <= 4,
                 holder().width()):
        return
    some = 0
    for kind, f in features.items():
        show_tasks()
        edit(f)
        focus_field()
        tag = "%s, dragged to 200 before" % kind
        least = task_view().minimumSizeHint().width()
        around = holder().width() - task_view().width()
        note("INFO %s: %d wide, least %d, around %d" % (tag, holder().width(), least, around))
        picture("%s-dragged-200" % kind)
        check("%s: as wide as its least width and no more" % tag,
              holder().width() <= max(200, least + around + 12), (holder().width(), least, around))
        some += len(check_cut(tag))
        end()
        check("%s: the edit ended, 200 again" % tag, abs(holder().width() - 200) <= 4,
              holder().width())
    check("precondition: texts were cut at that width", some > 0, some)
    show_tasks()
    drag_overlay(320)
    for kind, f in features.items():
        show_tasks()
        edit(f)
        focus_field()
        tag = "%s, dragged to 320 before" % kind
        wide = holder().width()
        least = task_view().minimumSizeHint().width()
        around = wide - task_view().width()
        check("%s: it stays, or has the least width" % tag,
              abs(wide - max(320, least + around)) <= 12, (wide, least, around))
        items = check_cut(tag)
        picture("%s-dragged-320" % kind)
        note("INFO %s: %d wide, by itself %s" % (tag, wide, own.get(kind)))
        if kind in own and own[kind] <= wide:
            check("%s: room for every text, and each is whole" % tag, not items, told(items))
        end()
    for kind, f in features.items():
        if not check("%s: precondition, its own width is known" % kind, kind in own):
            continue
        show_tasks()
        drag_overlay(own[kind])
        edit(f)
        focus_field()
        tag = "%s, dragged to its own width before" % kind
        wide = holder().width()
        check("%s: it stays" % tag, abs(wide - own[kind]) <= 4, (wide, own[kind]))
        items = cut()
        picture("%s-dragged-own" % kind)
        check("%s: every text is whole" % tag, not items, told(items))
        end()


def dock_dragged(features):
    show_tasks()
    edit(features["Pad"])
    d = combo_dock()
    least = task_view().minimumSizeHint().width() + d.width() - task_view().width()
    drag_edge(d, least - d.width() - 60)
    settle(1)
    narrow = d.width()
    note("INFO the dock dragged during the Pad's edit: %d, least %d" % (narrow, least))
    check("the Pad docked, dragged as narrow as it goes: near its least width, and it stays",
          abs(narrow - least) <= 8, (narrow, least))
    picture("Pad-dock-dragged")
    items = check_cut("the Pad docked, dragged narrow")
    # One of Gui's own tips shown, as a field's "f(x)" has: from then on it
    # answers for whatever has a hint of its own, a cut check box too (996)
    sign = next((w for w in task_area().widget().findChildren(QtWidgets.QLabel)
                 if isinstance(w.parentWidget(), QtWidgets.QLineEdit)), None)
    if check("precondition: a field of the Pad has its expression sign", sign is not None):
        p = QtCore.QPoint(2, 2)
        QtWidgets.QApplication.sendEvent(
            sign, QtGui.QHelpEvent(QtCore.QEvent.ToolTip, p, sign.mapToGlobal(p)))
        settle(0.5)
        with_hint = [w for w, _, _ in cut() if w.toolTip()]
        check("precondition: a text with a hint of its own is cut", with_hint, len(with_hint))
        check_cut("the Pad docked, dragged narrow, after a tip of Gui's own")
    check("the Pad docked, dragged narrow: precondition, a text is cut", items, len(items))
    label = next(w for w in texts() if isinstance(w, QtWidgets.QLabel)
                 and plain(w).startswith("Length"))
    label.setText("Length measured along the axis")
    settle(1.5)
    check("the Pad docked, dragged narrow: a text made longer does not widen it",
          abs(d.width() - narrow) <= 2, (narrow, d.width()))
    end()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        check("the Classic look is applied", FreeCADGui.applyTheme("Classic"))
        settle(2.5)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        doc, body, box, sk = make()
        features = {kind: feature(doc, body, box, sk, kind) for kind in KINDS}
        linear = pattern(doc)
        if not check("the Combo View is docked", not overlaid()):
            return
        hidden_numbers(features["Pad"])
        undragged(features, "docked")
        longer(features["Pad"], "docked")
        modes(features, "docked")
        picks(features, linear, "docked")
        dock_state = mw().saveState()
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2.5)
        show_tasks()
        if check("every dock overlaid: the Combo View is in an overlay", overlaid()):
            undragged(features, "overlaid")
            longer(features["Pad"], "overlaid")
            modes(features, "overlaid")
            picks(features, linear, "overlaid")
            dragged(features)
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle(2.5)
        if check("docked again", not overlaid()):
            mw().restoreState(dock_state)
            settle(1)
            dock_dragged(features)
            picks_dragged(features, linear)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
