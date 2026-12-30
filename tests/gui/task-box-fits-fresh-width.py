"""The idle task panel fits the Combo View at its fresh width (register 771).

mini, on the Mac: after a Draft tool the docked Combo View was back at its
150 px floor and Draft's idle "Modify Objects" box was cut ("Modify Ob...")
with a horizontal scroll bar under it. The box asked for 216 px: 200 of it a
fixed floor every task box took from QSint::ActionGroup, whatever it held,
the rest the panel's margins; what it holds needs about 139. The idle page
asks the dock for no room (501's ruling), and its titles and entries,
QToolButtons, neither wrap nor elide: the panel was scrolled and cut.

As ruled (notes, 2026-12-21): a box asks only for what its layout needs; a
title or an entry narrower than its text elides it with "..."; a docked Combo
View the user never dragged is, with no dialog shown, as wide as the
watchers' command boxes need -- every watcher of the workbench counts, the
widest this session, no more than a quarter of the window -- and once the
user drags it their width wins, down to its least width of 150, the titles
eliding below the need. The jump while a dialog is shown stays (501).

The default docked layout, a fresh profile, Draft, a new document. Claims:
  - idle, nothing selected (Create Objects): the idle page has no horizontal
    scroll bar, and every title and entry in it shows its text whole;
  - a Line typed (two points), the line selected (Modify Objects): the same;
  - a title made narrower than its text ends in an ellipsis, not in a cut
    letter: the last stretch of its ink as wide as the ellipsis's own is no
    taller than half the font's x-height (the three dots), where a cut letter
    is as tall as the x-height or more;
  - the Line's panel shows with no horizontal scroll bar, and after it the
    dock is back at its idle width (501);
  - PartDesign entered: the dock is no narrower than before (the widest need
    this session counts: the profile may have started in PartDesign, whose
    datum boxes hold "Create a local coordinate system"), and the idle page
    fits;
  - unchanged from 501: a panel that needs more widens the dock while it is
    shown, and the dock is back at its idle width after;
  - a command box whose title is wider than a quarter of the window (a long
    translated label): the Combo View is no wider than that quarter, the
    idle page has no horizontal scroll bar, and the title ends in an
    ellipsis (notes' cap, 2026-12-21);
  - the Pad's dialog asks for its least width, no more (notes, 2026-12-21:
    the preferred width stretched every field, 431 px): its panel has no
    horizontal scroll bar, and its profile row's caption button and clear
    button are whole -- the row's reference table alone gives way (the
    clear button was a 2 px sliver below the table's preferred width);
  - every dock overlaid, the dock never dragged: the overlay on the right is as
    wide as the dock was before the idle need widened it (a fresh Combo View's
    least width), not the idle need: that covered 270 px of the 3D view for a
    box asking 113, was saved as the user's width, and the colour bars slid
    clear of it (GuiColorBarClearOfOverlays). Docked again, the dock is at its
    idle need again;
  - PartDesign, a box's vertex selected (Vertex tools, its "Create a local
    coordinate system"), the dock dragged to 180 by the user, Draft and back:
    the dock is still 180, there is no horizontal scroll bar, and an entry
    narrower than its text ends in an ellipsis.
Only command boxes count -- titles and command entries, the text a box
elides; a watcher holding other widgets keeps the user's width as 501 ruled
(GuiTaskPanelWidth*'s 560 px watcher).

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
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


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def combo_dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.objectName() == "Combo View":
            return d
    return None


def idle_area(d):
    """The task view's watchers' page: the shown scroll area holding the task panel"""
    for a in d.findChildren(QtWidgets.QScrollArea):
        w = a.widget()
        if a.isVisible() and w is not None and cls(w) == "Gui::TaskView::TaskPanel":
            return a
    return None


def labels(area):
    return [lab for lab in area.widget().findChildren(QtWidgets.QToolButton)
            if cls(lab) == "QSint::ActionLabel" and lab.isVisible() and lab.text()]


def fits(tag):
    d = combo_dock()
    a = idle_area(d)
    if not check("%s: the idle page is shown" % tag, a is not None):
        return
    hb = a.horizontalScrollBar()
    note("INFO %s: dock %d, viewport %d, panel %d (least %d)" % (
        tag, d.width(), a.viewport().width(), a.widget().width(),
        a.widget().minimumSizeHint().width()))
    check("%s: no horizontal scroll bar" % tag, not hb.isVisible(),
          "range 0..%d" % hb.maximum())
    labs = labels(a)
    check("%s: titles and entries are shown" % tag, len(labs) >= 2, len(labs))
    cut = ["%s %d<%d" % (lab.text(), lab.width(), lab.sizeHint().width()) for lab in labs
           if lab.width() < lab.sizeHint().width()]
    check("%s: every title and entry shows its text whole" % tag, not cut, cut)


def headers_least(tag):
    """A box's header asks for its title, its fold button and 8 px inside
    its frame: 2 at either end and 4 between the two. What a style has
    between two widgets was between them before, about 10 px on a Mac: with
    it the idle page's least width was 137 in a view of 132, a dock dragged
    to 180, and the page scrolled across by 5 (942)"""
    a = idle_area(combo_dock())
    if not check("%s: the idle page is shown, for its headers" % tag, a is not None):
        return
    seen = []
    for h in a.widget().findChildren(QtWidgets.QFrame):
        if cls(h) != "QSint::TaskHeader" or not h.isVisible():
            continue
        title = next((c for c in h.children() if cls(c) == "QSint::ActionLabel"), None)
        fold = next((c for c in h.children() if type(c) is QtWidgets.QLabel), None)
        if title is None or fold is None:
            continue
        seen.append((title.text(), h.minimumSizeHint().width(),
                     title.minimumSizeHint().width(), fold.width(), 2 * h.frameWidth(),
                     h.layout().spacing()))
    note("INFO %s: headers (title, least, the title's least, fold button, frame, spacing) %s"
         % (tag, seen))
    check("%s: a header that folds is shown" % tag, seen, len(seen))
    check("%s: a header asks for its title, its fold button and 8 px" % tag,
          all(least <= title + fold + frame + 8 for _, least, title, fold, frame, _ in seen),
          [v for v in seen if v[1] > v[2] + v[3] + v[4] + 8])


def title_of(area, text):
    for lab in labels(area):
        if lab.text() == text:
            return lab
    return None


def ink(img, bg):
    """Columns -> (top, bottom) rows where img differs from bg, seen on white or
    on black: a grab may have a transparent ground, and a pixel's colour alone
    is black there, the text's too"""
    def seen(c):
        a = c.alpha()
        over = [v * a // 255 for v in (c.red(), c.green(), c.blue())]
        return over, [v + 255 - a for v in over]

    cols = {}
    for x in range(img.width()):
        for y in range(img.height()):
            a, b = seen(img.pixelColor(x, y)), seen(bg.pixelColor(x, y))
            if max(sum(abs(v - w) for v, w in zip(p, q)) for p, q in zip(a, b)) > 90:
                top, bot = cols.get(x, (y, y))
                cols[x] = (min(top, y), max(bot, y))
    return cols


def ink_on_transparent():
    """A label with no ground of its own is grabbed on a transparent one, as
    some themes have the titles: its text is ink there, dark or light (935)"""
    for name in ("black", "white"):
        shots = []
        for text in ("Title", ""):
            img = QtGui.QImage(60, 20, QtGui.QImage.Format_ARGB32_Premultiplied)
            img.fill(QtCore.Qt.transparent)
            p = QtGui.QPainter(img)
            p.setPen(QtGui.QColor(name))
            p.drawText(img.rect(), QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
            p.end()
            shots.append(img)
        cols = ink(*shots)
        check("%s text on a transparent ground is seen" % name, len(cols) > 5, len(cols))


def ends_in_ellipsis(tag, lab, text):
    """The label's drawn text ends in an ellipsis: the last ellipsis-wide stretch
    of its ink (against the label drawn with no text) is no taller than half
    the x-height. The picture is in the screen's own pixels, the font's
    measures are not: at 2x the dots are twice as many pixels (on the Mac 3
    against an x-height said as 5, read as a cut letter)"""
    width = lab.width()
    lab.setFixedWidth(width)
    shot = lab.grab().toImage()
    lab.setText("")
    settle(0.3)
    bg = lab.grab().toImage()
    lab.setText(text)
    lab.setMinimumWidth(0)
    lab.setMaximumWidth(16777215)
    settle(0.5)
    if not check("%s: the two pictures match in size" % tag, shot.size() == bg.size(),
                 (shot.size(), bg.size())):
        return
    shot.save(os.path.join(OUT, "title-%d.png" % len(os.listdir(OUT))))
    cols = ink(shot, bg)
    fm = QtGui.QFontMetrics(lab.font())
    # the dots' own ink, not their advance: that reaches back into the letter
    scale = shot.devicePixelRatio()
    dots = round(fm.tightBoundingRect(chr(0x2026)).width() * scale)
    xheight = fm.xHeight() * scale
    if not check("%s: the title draws text" % tag, bool(cols), width):
        return
    last = max(cols)
    tail = [cols[x] for x in cols if x > last - dots]
    height = max(b for _, b in tail) - min(t for t, _ in tail) + 1
    note("INFO %s: %d of %d px, at %.2f: ink to x=%d of %d, last %d px of ink %d px tall, "
         "x-height %.1f" % (tag, width, lab.sizeHint().width(), scale, last, shot.width(), dots,
                            height, xheight))
    check("%s: the title ends in an ellipsis, not a cut letter" % tag,
          height <= max(2, xheight / 2), (height, xheight))


def elided_title(text):
    a = idle_area(combo_dock())
    lab = title_of(a, text) if a is not None else None
    if not check("the title %r is found" % text, lab is not None):
        return
    lab.setFixedWidth(max(40, lab.sizeHint().width() // 2))
    settle(0.5)
    ends_in_ellipsis("%r narrower than its text" % text, lab, text)


LONG = ("A command box title as long as a translated label can be, much wider than a "
        "quarter of the window")


def long_title():
    """LONG, as often as it takes to be wider than a quarter of the window: once
    is 553 px, and on a window 3840 wide the quarter is 960"""
    fm = QtGui.QFontMetrics(mw().font())
    title = LONG
    while fm.horizontalAdvance(title) < mw().width() // 4 * 1.2:
        title += ", " + LONG
    return title


class LongTitleWatcher:
    """An idle command box whose title is wider than a quarter of the window"""
    def __init__(self):
        self.commands = ["Draft_Line", "Draft_Wire"]
        self.title = long_title()

    def shouldShow(self):
        return True


def capped():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Control.addTaskWatcher([LongTitleWatcher()])
    settle(2)
    d = combo_dock()
    a = idle_area(d)
    quarter = mw().width() // 4
    title = long_title()
    lab = title_of(a, title) if a is not None else None
    if not check("a long title: its box is shown", lab is not None):
        return
    note("INFO a long title: dock %d, a quarter of the window %d, the title's text needs %d" % (
        d.width(), quarter, lab.sizeHint().width()))
    check("a long title: the title is wider than a quarter of the window",
          lab.sizeHint().width() > quarter, (lab.sizeHint().width(), quarter))
    check("a long title: the Combo View is no wider than a quarter of the window",
          d.width() <= quarter + 4, (d.width(), quarter))
    check("a long title: no horizontal scroll bar", not a.horizontalScrollBar().isVisible(),
          "range 0..%d" % a.horizontalScrollBar().maximum())
    ends_in_ellipsis("a long title", lab, title)
    FreeCADGui.Control.clearTaskWatcher()
    settle(1)


def drag_edge(dock, dx):
    """The dock's edge toward the 3D view dragged by dx away from the dock (less
    than 0: toward it), as the mouse does it: a press on the main window's
    separator beside the dock, moves, a release (task-panel-content-width.py)"""
    w = mw()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = dock.geometry()
    if w.dockWidgetArea(dock) == QtCore.Qt.LeftDockWidgetArea:
        start = QtCore.QPoint(g.right() + max(ext, 2) // 2 + 1, g.center().y())
        dx = -dx
    else:
        start = QtCore.QPoint(g.left() - max(ext, 2) // 2 - 1, g.center().y())

    def send(kind, pos, buttons):
        ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(w.mapToGlobal(pos)),
                               QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(w, ev)

    send(QtCore.QEvent.MouseMove, start, QtCore.Qt.NoButton)
    settle(0.1)
    send(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton)
    steps = 10
    for i in range(1, steps + 1):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(-dx * i // steps, 0),
             QtCore.Qt.LeftButton)
        settle(0.03)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(-dx, 0), QtCore.Qt.NoButton)
    settle(0.8)


class WidePanel:
    """One whose content needs 400 px"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Wide")
        self.form.setMinimumWidth(400)
        QtWidgets.QVBoxLayout(self.form).addWidget(QtWidgets.QLabel("Wide"))

    def reject(self):
        return True


def partdesign(draft_idle):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    settle(2.5)
    d = combo_dock()
    note("INFO PartDesign entered: dock %d (Draft idle %d)" % (d.width(), draft_idle))
    check("PartDesign entered: the dock is no narrower than before",
          d.width() >= draft_idle - 4, (draft_idle, d.width()))
    fits("PartDesign entered")
    idle = d.width()
    # one made for it: a sketch's panel needs no more than the idle dock has
    # any more (register 1116)
    panel = WidePanel()
    FreeCADGui.Control.showDialog(panel)
    settle(2.5)
    wide = combo_dock().width()
    FreeCADGui.Control.closeDialog()
    settle(2.5)
    after = combo_dock().width()
    note("INFO the wide panel: dock idle %d, during %d, after %d" % (idle, wide, after))
    check("501: a panel that needs more widens the dock while shown", wide > idle + 8, (idle, wide))
    check("501: after it the dock is back at its idle width", abs(after - idle) <= 4,
          (idle, after))


def pad_row():
    sk = sketch()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(sk)
    settle(1)
    FreeCADGui.runCommand("PartDesign_Pad")
    settle(3)
    d = combo_dock()
    try:
        if not check("the Pad's dialog is shown", FreeCADGui.Control.activeDialog()):
            return
        areas = [a for a in d.findChildren(QtWidgets.QScrollArea)
                 if a.isVisible() and a.widget() is not None
                 and cls(a.widget()) == "Gui::TaskView::TaskPanel"]
        panel = areas[0].widget() if areas else None
        note("INFO the Pad's dialog: dock %d, panel %s, least %s, preferred %s" % (
            d.width(), panel.width() if panel else None,
            panel.minimumSizeHint().width() if panel else None,
            panel.sizeHint().width() if panel else None))
        check("the Pad: no horizontal scroll bar",
              areas and not areas[0].horizontalScrollBar().isVisible(), len(areas))
        check("the Pad: the dock is narrower than the panel's preferred width",
              panel is not None and panel.width() < panel.sizeHint().width() - 8,
              (panel.width(), panel.sizeHint().width()) if panel else None)
        rows = [w for w in d.findChildren(QtWidgets.QWidget)
                if cls(w) == "PartDesignGui::LinkSubWidget" and w.isVisible()]
        if not check("the Pad: its profile row is shown", rows, len(rows)):
            return
        for row in rows:
            buttons = [b for b in row.findChildren(QtWidgets.QPushButton)
                       if b.isVisible() and b.parentWidget() is row]
            caption = ([b.text() for b in buttons if b.text()] or ["?"])[0]
            check("the Pad, the %s row: a caption and a clear button" % caption,
                  len(buttons) == 2, [b.text() for b in buttons])
            for b in buttons:
                what = "%r button" % b.text() if b.text() else "the clear button"
                check("the Pad, the %s row: %s is whole" % (caption, what),
                      b.width() >= b.sizeHint().width() - 1, (b.width(), b.sizeHint().width()))
    finally:
        if FreeCADGui.Control.activeDialog():
            FreeCADGui.Control.closeDialog()
        settle(1.5)


def sketch():
    import Part
    doc = FreeCAD.ActiveDocument
    body = doc.getObject("Body") or doc.addObject("PartDesign::Body", "Body")
    sk = doc.getObject("Sketch")
    if sk is None:
        sk = body.newObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
        doc.recompute()
        settle(1)
    return sk


def vertex_selected():
    """A Part box's vertex: PartDesign's Vertex tools, its datum entries"""
    doc = FreeCAD.ActiveDocument
    box = doc.getObject("Box")
    if box is None:
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        settle(1)
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, box.Name, "Vertex1")
    settle(1.5)


def overlay_of(d):
    """The overlay holding the dock, None while it is docked"""
    w = d
    while w is not None and cls(w) != "Gui::OverlayTabWidget":
        w = w.parentWidget()
    return w


def overlaid():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.activateWorkbench("DraftWorkbench")
    settle(1.5)
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    settle(2)
    d = combo_dock()
    idle = d.width()
    fresh = d.minimumSizeHint().width()
    if not check("overlaid: docked, the idle need holds the dock wider than a fresh one",
                 overlay_of(d) is None and idle > fresh + 8, (idle, fresh)):
        return
    FreeCADGui.runCommand("Std_DockOverlayAll")
    settle(2.5)
    hold = overlay_of(combo_dock())
    if not check("overlaid: the Combo View is in an overlay", hold is not None):
        return
    stored = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/OverlayRight")
    note("INFO overlaid: dock %d, a fresh one %d; the overlay %d, stored %d" % (
        idle, fresh, hold.width(), stored.GetInt("Width", 0)))
    check("overlaid: the overlay is as wide as a fresh dock, not as the idle need",
          abs(hold.width() - fresh) <= 8, (hold.width(), fresh, idle))
    FreeCADGui.runCommand("Std_DockOverlayAll")
    settle(2.5)
    d = combo_dock()
    check("overlaid, docked again: the dock is at its idle need again",
          overlay_of(d) is None and abs(d.width() - idle) <= 4,
          (overlay_of(d) is None, d.width(), idle))


def dragged():
    # PartDesign's own watchers back: capped() cleared the long title's
    FreeCADGui.activateWorkbench("DraftWorkbench")
    settle(1.5)
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    settle(2)
    vertex_selected()
    d = combo_dock()
    drag_edge(d, 180 - d.width())
    settle(1)
    after_drag = d.width()
    note("INFO the dock dragged to 180: %d" % after_drag)
    check("the dock is dragged to 180", abs(after_drag - 180) <= 4, after_drag)
    FreeCADGui.activateWorkbench("DraftWorkbench")
    settle(2)
    FreeCADGui.activateWorkbench("PartDesignWorkbench")
    settle(2)
    vertex_selected()
    now = combo_dock().width()
    check("dragged, Draft and back: the dock keeps the user's width",
          abs(now - after_drag) <= 4, (after_drag, now))
    a = idle_area(combo_dock())
    if not check("dragged: the idle page is shown", a is not None):
        return
    headers_least("dragged")
    check("dragged: no horizontal scroll bar", not a.horizontalScrollBar().isVisible(),
          "range 0..%d" % a.horizontalScrollBar().maximum())
    short = [lab for lab in labels(a) if lab.width() < lab.sizeHint().width()]
    note("INFO dragged: elided %r" % [lab.text() for lab in short])
    if check("dragged: an entry or a title is narrower than its text", short):
        lab = max(short, key=lambda l: l.sizeHint().width() - l.width())
        ends_in_ellipsis("dragged, %r" % lab.text(), lab, lab.text())


lineBar = [False]


def typed_line():
    FreeCADGui.runCommand("Draft_Line")
    settle(2)
    wide = combo_dock().width()
    a = idle_area(combo_dock())
    lineBar[0] = a is None or a.horizontalScrollBar().isVisible()
    tb = FreeCADGui.draftToolBar
    tb.x, tb.y, tb.z = 0.0, 0.0, 0.0
    tb.validatePoint()
    settle(1)
    tb.x, tb.y, tb.z = 100.0, 0.0, 0.0
    tb.validatePoint()
    settle(2.5)
    return wide


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("DraftWorkbench")
        settle(2)
        FreeCAD.newDocument("FreshWidth")
        settle(2.5)
        d = combo_dock()
        if not check("the Combo View is docked", d is not None and not d.isFloating()):
            return
        idle = d.width()
        fits("idle, nothing selected (Create Objects)")
        ink_on_transparent()
        elided_title("Create Objects")
        wide = typed_line()
        after = combo_dock().width()
        note("INFO dock idle %d, the Line's panel %d, after %d" % (idle, wide, after))
        check("the Line's panel: no horizontal scroll bar", not lineBar[0], lineBar[0])
        check("501: after the Line the dock is back at its idle width",
              abs(after - idle) <= 4, (idle, after))
        check("a Line typed: the line is selected",
              len(FreeCADGui.Selection.getSelection()) == 1)
        fits("the line selected (Modify Objects)")
        elided_title("Modify Objects")
        FreeCADGui.Selection.clearSelection()
        settle(1)
        partdesign(idle)
        pad_row()
        overlaid()
        capped()
        dragged()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        cmd = getattr(FreeCAD, "activeDraftCommand", None)
        if cmd is not None:
            try:
                cmd.finish()
            except Exception:
                pass
        note("INFO %d passed, %d failed" % (counts["pass"], counts["fail"]))
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
