"""The Welding Symbol panel reads in every look: its buttons show their whole text, and
the weld symbols are drawn in the widget's text colour (registers 848, 849).

Found on the WeldSymbol manual page's pictures. In the dark look the symbols, on the
panel's Symbol buttons and in the Select a symbol dialog, were black lines on dark
grey: the symbol files draw in black, and their icons were made from the files as they
are. In the classic look the panel's Flip Sides button cut its text off: it, and
Delete, were fixed at 60 px, and the classic look's font needs more.

GT_THEME picks the look (FreeCADGui.applyTheme): Classic, Light or Dark. On a box's
view with a leader line, the leader selected, Add Welding Information. Claims:
  - the panel as wide as its contents ask -- the classic look's dock widened to it,
    as a user would, where it starts narrower --, every button of the panel with a
    text has the room for it inside its frame: no text cut. (Not its size hint: that
    has spare room in it, and a layout takes 2 px of it on a Mac with the text whole.)
  - in the Select a symbol dialog, a symbol's icon contrasts CONTRAST to 1 or more
    with the list's ground, both read off the list as it draws;
  - the symbol picked, the arrow side's Symbol button likewise, read off the button.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
THEME = os.environ.get("GT_THEME", "Light")
REZ = 10.0
# a symbol's lines against their ground (WCAG's ratio): 3 is the least for a
# picture a user has to make out
CONTRAST = 3.0
SEEN = {}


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
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def page_view():
    for w in mw().findChildren(QtWidgets.QGraphicsView):
        if w.isVisible() and w.metaObject().className() == "TechDrawGui::QGVPage":
            return w
    return None


def widget(name):
    for w in mw().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel_ok():
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(QtWidgets.QDialogButtonBox.Ok):
            box.button(QtWidgets.QDialogButtonBox.Ok).click()
            settle(1.5)
            return True
    return False


def mouse(kind, pos, button, buttons):
    port = page_view().viewport()
    ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(port.mapToGlobal(pos)),
                           button, buttons, QtCore.Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(port, ev)


def at(view, x, y):
    scene = QtCore.QPointF((view.X.Value + x) * REZ, -(view.Y.Value + y) * REZ)
    return page_view().mapFromScene(scene)


def leader(doc, view, points):
    """a leader as a user makes it: the view selected, Add Leaderline, its points
    clicked, Save Points, OK"""
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_LeaderLine")
    settle(1.5)
    tracker = widget("pbTracker")
    tracker.click()
    settle(1.0)
    L = QtCore.Qt.LeftButton
    for x, y in points:
        p = at(view, x, y)
        mouse(QtCore.QEvent.MouseMove, p, QtCore.Qt.NoButton, QtCore.Qt.NoButton)
        settle(0.1)
        mouse(QtCore.QEvent.MouseButtonPress, p, L, L)
        mouse(QtCore.QEvent.MouseButtonRelease, p, L, QtCore.Qt.NoButton)
        settle(0.4)
    tracker.click()
    settle(1.0)
    panel_ok()
    doc.recompute()
    settle(1.5)
    made = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawLeaderLine"]
    return made[-1] if made else None


def luminance(c):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(c[0]) + 0.7152 * ch(c[1]) + 0.0722 * ch(c[2])


def ratio(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def drawn_contrast(img, rect):
    """the contrast of what is drawn in rect against its ground, as drawn: the
    ground is the colour most of rect has; what is drawn, the colour in it that
    stands out from that ground the most. (ratio, ground, drawn)"""
    counts = {}
    px = []
    for y in range(max(0, rect.top()), min(img.height(), rect.bottom() + 1)):
        for x in range(max(0, rect.left()), min(img.width(), rect.right() + 1)):
            c = QtGui.QColor(img.pixel(x, y))
            rgb = (c.red(), c.green(), c.blue())
            px.append(rgb)
            counts[rgb] = counts.get(rgb, 0) + 1
    if not px:
        return 0.0, None, None
    ground = max(counts, key=counts.get)
    drawn = max(px, key=lambda c: ratio(c, ground))
    return ratio(drawn, ground), ground, drawn


def in_chooser(dlg):
    """the Select a symbol dialog: a symbol not picked, read off the list as it
    draws; then filletUp picked, OK"""
    try:
        lw = dlg.findChild(QtWidgets.QListWidget)
        settle(0.5)
        # the whole dialog as it draws: a style sheet paints the list's ground
        # from outside its viewport, whose own grab is empty
        img = dlg.grab().toImage()
        img.save(os.path.join(OUT, "chooser-%s.png" % THEME))
        item = next(lw.item(i) for i in range(lw.count()) if lw.item(i).text() == "plug")
        r = lw.visualItemRect(item)
        top = lw.viewport().mapTo(dlg, r.topLeft())
        dpr = img.devicePixelRatio()
        # the icon's square: the item's top, the list's icon size, centred
        size = lw.iconSize()
        icon = QtCore.QRect(int((top.x() + r.width() / 2 - size.width() / 2) * dpr),
                            int(top.y() * dpr), int(size.width() * dpr),
                            int(size.height() * dpr))
        SEEN["chooser"] = drawn_contrast(img, icon)
        want = next(i for i in range(lw.count()) if lw.item(i).text() == "filletUp")
        lw.setCurrentRow(want)
        lw.itemClicked.emit(lw.item(want))
        settle(0.3)
    finally:
        bb = dlg.findChild(QtWidgets.QDialogButtonBox)
        if dlg.isVisible() and bb is not None and bb.button(QtWidgets.QDialogButtonBox.Ok):
            bb.button(QtWidgets.QDialogButtonBox.Ok).click()
        elif dlg.isVisible():
            dlg.reject()


def chooser_when_shown():
    dlg = QtWidgets.QApplication.activeModalWidget()
    if dlg is None:
        dlg = next((w for w in QtWidgets.QApplication.topLevelWidgets()
                    if w.isVisible() and w.isModal() and isinstance(w, QtWidgets.QDialog)),
                   None)
    if dlg is None:
        if SEEN.get("tries", 0) < 30:
            SEEN["tries"] = SEEN.get("tries", 0) + 1
            QtCore.QTimer.singleShot(200, chooser_when_shown)
        return
    in_chooser(dlg)


def run():
    try:
        applied = FreeCADGui.applyTheme(THEME)
        settle(1.5)
        if not check("the %s look applied" % THEME, applied, applied):
            return
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument("WeldLook")
        src = doc.addObject("Part::Feature", "Shape")
        src.Shape = Part.makeBox(40, 20, 10)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [src]
        view.Direction = (0.0, 0.0, 1.0)
        view.ScaleType = "Custom"
        view.Scale = 1.0
        view.X, view.Y = 100, 120
        doc.recompute()
        page.ViewObject.doubleClicked()
        settle(3)
        lead = leader(doc, view, ((5, 10), (20, 22), (40, 22)))
        if not check("a leader on the view", lead is not None):
            return
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, lead.Name)
        FreeCADGui.runCommand("TechDraw_WeldSymbol")
        settle(1.5)
        form = mw().findChild(QtWidgets.QWidget, "TaskWeldingSymbol")
        if not check("the Welding Symbol panel", form is not None and form.isVisible()):
            return
        # as wide as its contents ask, as a user widens it: the classic look's
        # docked panel starts narrower than that (262 px against 297 here), and
        # in a panel that narrow every widget is squeezed, which is not this
        # claim's (noted)
        need = form.minimumSizeHint().width()
        note("INFO the panel %d px wide, its contents' least %d" % (form.width(), need))
        if form.width() < need:
            dock = form
            while dock is not None and not isinstance(dock, QtWidgets.QDockWidget):
                dock = dock.parentWidget()
            if dock is not None:
                mw().resizeDocks([dock], [dock.width() + need - form.width() + 20],
                                 QtCore.Qt.Horizontal)
                settle(1.0)
            note("INFO widened to %d px" % form.width())
        check("the panel is as wide as its contents ask", form.width() >= need,
              "%d px, %d asked" % (form.width(), need))
        cut = []
        # the panel's own buttons: the folder chooser's "..." is narrow by design
        for b in form.findChildren(QtWidgets.QPushButton):
            if b.isVisible() and b.text() and b.parent() is not None \
                    and b.parent().metaObject().className() != "Gui::FileChooser":
                opt = QtWidgets.QStyleOptionButton()
                opt.initFrom(b)
                opt.text = b.text()
                room = b.style().subElementRect(QtWidgets.QStyle.SE_PushButtonContents,
                                                opt, b).width()
                text = b.fontMetrics().size(QtCore.Qt.TextShowMnemonic, b.text()).width()
                note("INFO %s %r: %d px wide, its size hint %d; the text %d in %d"
                     % (b.objectName(), b.text(), b.width(), b.sizeHint().width(),
                        text, room))
                if room < text:
                    cut.append("%s %r %d in %d" % (b.objectName(), b.text(), text, room))
        check("every button with a text has the room for it: no text cut",
              not cut, cut)

        QtCore.QTimer.singleShot(300, chooser_when_shown)
        widget("pbArrowSymbol").click()
        settle(1.5)
        got = SEEN.get("chooser")
        if check("the Select a symbol dialog was read", got is not None):
            r, ground, drawn = got
            check("in the dialog, a symbol's lines contrast %.0f to 1 or more with the list's "
                  "ground" % CONTRAST, r >= CONTRAST,
                  "%.2f: drawn %s on %s" % (r, drawn, ground))
        button = widget("pbArrowSymbol")
        settle(0.5)
        img = button.grab().toImage()
        img.save(os.path.join(OUT, "button-%s.png" % THEME))
        dpr = img.devicePixelRatio()
        size = button.iconSize()
        c = button.rect().center()
        icon = QtCore.QRect(int((c.x() - size.width() / 2) * dpr),
                            int((c.y() - size.height() / 2) * dpr),
                            int(size.width() * dpr), int(size.height() * dpr))
        r, ground, drawn = drawn_contrast(img, icon)
        check("on the arrow side's Symbol button, the symbol's lines contrast %.0f to 1 or "
              "more with the button" % CONTRAST, r >= CONTRAST,
              "%.2f: drawn %s on %s" % (r, drawn, ground))
        FreeCADGui.Control.closeDialog()
        settle(0.5)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
