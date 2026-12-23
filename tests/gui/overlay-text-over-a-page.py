"""Text in a see-through overlay reads over a page as it does over a 3D view
(register 479).

A see-through overlay backs the tree's items and the console's and report
view's lines with a ground of their own -- why it is see-through over any view
(docs/HandsOnQueue.md entries 98 and 120: "with item background feature, we
can enable transparency mode in all cases"). Its other text had none: a label,
a check box's text, a group box's title, a tab's. Over a 3D view the view's
own dark or light background stood behind it; over a TechDraw page the
sheet's white did, and in Dark the light ink sat on white -- the Transaction
log's branch line measured 1.14 on Windows (g1pro; Light 16.3, and 9.5 over
the 3D view).

The theme applied (GT_KIND: Dark or Light), every dock overlaid as one
Std_DockOverlayAll from the default profile lays them out, a TechDraw page
the view shown and zoomed until its sheet fills it, so every overlay lies over
the sheet's white. Claims:
  - the Transaction log's panel, its tab in front: every label, check box,
    radio button, group box title and tab with text shown in it reaches a
    WCAG contrast of 4.5 between its ink and what is painted under its text;
  - the same in a TechDraw dimension's task panel, its edit open;
  - every row's text the tree shows, and every line with text the Python
    console shows (each line a long one wraps into), over the page the same
    way, the overlays' transparent mode on: what g1pro's report named, on
    Windows (479 left their ground, the overlay's item ground, as it was).
GT_KIND Dark3D and Light3D: the same over the 3D view and its own background
(the log's panel only, read as window_picture.py has it: the screen, which
has the GL picture, or on Windows the window's own grab): the ground made
more opaque for a page must leave text over a light 3D background as
readable. The window is fitted to the screen there, and a text to be
judged that lies past the screen's edge fails the row: read from the
screen, it would be the black beyond it.
A disabled control's text is grey by design and is left out, as WCAG does;
so is a text scrolled past its panel's fold, which is not on the screen.
Measured from the main window's grab: what is painted, the page's part
included (a 3D view's GL picture would not be in it, so no 3D view is under
the panels here).
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point, window_image  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_KIND", "Dark")
# Dark3D / Light3D: over the 3D view and its own background instead of a
# page -- the ground made more opaque for the page must not spoil this one
OVER3D = KIND.endswith("3D")
THEME = KIND[:-2] if OVER3D else KIND
LEAST = 4.5


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=600):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def overlay_of(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def lum(rgb):
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def contrast(a, b):
    la, lb = lum(a), lum(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def texts(root):
    """(what, widget, rect in the widget) of every text shown in root"""
    out = []
    for w in root.findChildren(QtWidgets.QWidget):
        # a disabled control is grey by design (WCAG leaves it out)
        if not w.isVisible() or w.width() <= 0 or not w.isEnabled():
            continue
        if isinstance(w, QtWidgets.QLabel) and w.text() and w.pixmap() is None:
            r = w.fontMetrics().boundingRect(w.contentsRect(), int(w.alignment())
                                             | QtCore.Qt.TextWordWrap, w.text())
            out.append(("label %r" % w.text()[:30], w, r & w.contentsRect()))
        elif isinstance(w, (QtWidgets.QCheckBox, QtWidgets.QRadioButton)) and w.text():
            # where the style puts the text, past the indicator
            opt = QtWidgets.QStyleOptionButton()
            opt.initFrom(w)
            opt.text = w.text()
            element = QtWidgets.QStyle.SE_RadioButtonContents \
                if isinstance(w, QtWidgets.QRadioButton) else QtWidgets.QStyle.SE_CheckBoxContents
            room = w.style().subElementRect(element, opt, w)
            r = w.fontMetrics().boundingRect(room, int(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter),
                                             w.text())
            out.append(("%s %r" % (type(w).__name__, w.text()[:30]), w, r & w.rect()))
        elif isinstance(w, QtWidgets.QGroupBox) and w.title():
            opt = QtWidgets.QStyleOptionGroupBox()
            opt.initFrom(w)
            opt.text = w.title()
            opt.textAlignment = w.alignment()
            opt.subControls = QtWidgets.QStyle.SC_GroupBoxLabel
            r = w.style().subControlRect(QtWidgets.QStyle.CC_GroupBox, opt,
                                         QtWidgets.QStyle.SC_GroupBoxLabel, w)
            out.append(("group %r" % w.title()[:30], w, r & w.rect()))
        elif isinstance(w, QtWidgets.QTabBar):
            for i in range(w.count()):
                if w.tabText(i):
                    out.append(("tab %r" % w.tabText(i)[:30], w, w.tabRect(i)))
    return out


def tree_texts(tree):
    """(what, viewport, rect) of every row's text the tree shows: where the
    style puts the text of an item with an icon, its ink's own extent"""
    out = []
    vp = tree.viewport()
    item = tree.itemAt(QtCore.QPoint(4, 4))
    seen = 0
    while item is not None and seen < 40:
        seen += 1
        row = tree.visualItemRect(item)
        if row.top() >= vp.height():
            break
        text = item.text(0)
        if text:
            opt = QtWidgets.QStyleOptionViewItem()
            opt.initFrom(tree)
            opt.rect = QtCore.QRect(row.left(), row.top(), tree.columnWidth(0) - row.left(),
                                    row.height())
            opt.text = text
            opt.font = tree.font()
            opt.displayAlignment = QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter
            features = QtWidgets.QStyleOptionViewItem.ViewItemFeature.HasDisplay
            if not item.icon(0).isNull():
                opt.icon = item.icon(0)
                # as the tree's delegate has it (TreeWidgetItemDelegate::
                # initStyleOption): an object's icon is its eye and its own
                # side by side, as wide as their pixmap at the tree's icon
                # height -- the icon size alone left the icon's blue face
                # in the text read, 4.3 on Windows for a white "Box" at 11.4
                size = tree.iconSize()
                if not size.isValid():
                    size = QtCore.QSize(16, 16)
                whole = item.icon(0).actualSize(QtCore.QSize(0xffff, 0xffff))
                if whole.height() > 0:
                    size = QtCore.QSize(whole.width() * size.height() // whole.height(),
                                        size.height())
                opt.decorationSize = size
                features |= QtWidgets.QStyleOptionViewItem.ViewItemFeature.HasDecoration
            opt.features = features
            room = tree.style().subElementRect(QtWidgets.QStyle.SE_ItemViewItemText, opt, tree)
            r = tree.fontMetrics().boundingRect(
                room, int(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter), text)
            note("INFO tree row %r: row %s, icon %s, text read at %s" % (
                text[:30], row.getRect(), (opt.decorationSize.width(),
                                           opt.decorationSize.height()),
                (r & room & vp.rect()).getRect()))
            out.append(("tree row %r" % text[:30], vp, r & room & vp.rect()))
        item = tree.itemBelow(item)
    return out


def format_inks(console, block, start, length):
    """The colours the console gives the characters of block from start on,
    length of them, spaces left out: the highlighter's formats where they
    lie, else the character's own format, else the console's text colour.
    The colour a theme specifies is what its contrast is judged by -- a line
    of one thin glyph, a lone ')', never shows its full colour on the screen
    (anti-aliasing), so its pixels read lower than the colour is"""
    text = block.text()
    # the colour taken while the range lives: its format is the range's own
    # member, gone with it
    ranges = []
    for f in block.layout().formats():
        brush = f.format.foreground()
        if brush.style() != QtCore.Qt.NoBrush:
            ranges.append((f.start, f.start + f.length, brush.color()))
    plain = console.palette().color(QtGui.QPalette.Text)
    cursor = QtGui.QTextCursor(block)
    inks = set()
    for i in range(start, min(start + length, len(text))):
        if text[i].isspace():
            continue
        c = None
        for a, b, colour in ranges:
            if a <= i < b:
                c = colour
        if c is None:
            cursor.setPosition(block.position() + i + 1)
            brush = cursor.charFormat().foreground()
            c = brush.color() if brush.style() != QtCore.Qt.NoBrush else plain
        inks.add((c.red(), c.green(), c.blue()))
    return sorted(inks)


def console_texts(console):
    """(what, viewport, rect, inks) of every line the console shows with
    text, each laid-out line of a wrapped one; inks are the colours its
    characters are given (format_inks)"""
    out = []
    vp = console.viewport()
    offset = console.contentOffset()
    block = console.firstVisibleBlock()
    while block.isValid():
        geo = console.blockBoundingGeometry(block).translated(offset)
        if geo.top() >= vp.height():
            break
        text = block.text()
        layout = block.layout()
        if block.isVisible() and text.strip() and layout is not None:
            # every line it is laid out in: a long one wraps, and its second
            # line held the comment's green
            for n in range(layout.lineCount()):
                line = layout.lineAt(n)
                part = text[line.textStart():line.textStart() + line.textLength()]
                if not part.strip():
                    continue
                r = line.naturalTextRect().translated(geo.topLeft()).toAlignedRect()
                inks = format_inks(console, block, line.textStart(), line.textLength())
                out.append(("console line %r" % part[:30], vp, r & vp.rect(), inks))
        block = block.next()
    return out


def front(dock):
    """dock's tab in front in its overlay, shown"""
    tab = overlay_of(dock)
    if tab is None:
        return None
    if not dock.toggleViewAction().isChecked():
        dock.toggleViewAction().trigger()
    for i in range(tab.count()):
        if tab.widget(i) is not None and tab.tabText(i) == dock.windowTitle():
            tab.setCurrentIndex(i)
    return tab


def read(image, w, rect, inks=None):
    """grounds and ink under rect of w, in the window's grab: the grounds are
    the colours covering a sixth of it at least, and of its top and bottom
    lines or its sides -- a see-through ground shows what lies under it, and
    the page's black frame through a tab made a second ground beside the
    white's; a bold text on a screen of 2x covers a sixth in one colour too,
    but does not run out at the edges -- and the ink is the darkest or the
    lightest colour (past the 1% tail, 3 pixels at least), whichever lies
    farther from every ground. Returns the ground the ink contrasts least
    with, and the ink. With inks -- the colours the text is given -- the ink
    is the one of them that contrasts least with a ground."""
    top_left = w.mapTo(mw(), rect.topLeft())
    seen, level, upright = {}, {}, {}   # all of it, its top and bottom lines, its sides
    for y in range(top_left.y(), top_left.y() + rect.height()):
        for x in range(top_left.x(), top_left.x() + rect.width()):
            if 0 <= x < image.width() and 0 <= y < image.height():
                v = image.pixel(x, y)
                rgb = ((v >> 16) & 255, (v >> 8) & 255, v & 255)
                seen[rgb] = seen.get(rgb, 0) + 1
                if y in (top_left.y(), top_left.y() + rect.height() - 1):
                    level[rgb] = level.get(rgb, 0) + 1
                if x in (top_left.x(), top_left.x() + rect.width() - 1):
                    upright[rgb] = upright.get(rgb, 0) + 1
    if not seen:
        return None, None
    total = sum(seen.values())
    ground = max(seen, key=seen.get)
    grounds = [c for c, n in seen.items() if n * 6 >= total
               and any(edge.get(c, 0) * 6 >= sum(edge.values())
                       for edge in (level, upright))] or [ground]
    if inks:
        return min(((g, i) for g in grounds for i in inks), key=lambda p: contrast(*p))
    # the ends of the luminance order, past the 1% tail (3 pixels at least):
    # anti-aliased text over two grounds has few pixels of one exact colour
    order = sorted((c for c in seen for _ in range(seen[c])), key=lum)
    tail = max(3, len(order) // 100)
    darkest = order[min(tail, len(order) - 1)]
    lightest = order[max(len(order) - 1 - tail, 0)]

    def apart(c):
        return min(abs(lum(c) - lum(g)) for g in grounds)
    ink = darkest if apart(darkest) >= apart(lightest) else lightest
    worst = min(grounds, key=lambda g: contrast(g, ink))
    return worst, ink


def judge(tag, root, found=None):
    if OVER3D:
        # what is shown over the 3D view: the screen under Xvfb (a widget
        # grab has no GL picture there), the window's own grab on Windows,
        # where the screen is the user's or black (window_picture.py)
        image = per_point(window_image())
    else:
        image = per_point(mw().grab().toImage()).convertToFormat(QtGui.QImage.Format_RGB32)
    image.save(os.path.join(OUT, "%s-%s.png" % (THEME.lower(), tag)))
    low = []
    read_ = 0
    off = []
    readings = []
    screen = QtGui.QGuiApplication.primaryScreen().geometry()
    if found is None:
        found = texts(root)
    for what, w, rect, *inks in found:
        # what is shown of it: a text scrolled past a panel's fold is not on
        # the screen, and the grab there is whatever else is drawn
        if rect.isEmpty() or not w.visibleRegion().boundingRect().contains(rect):
            continue
        # a text meant to be judged that lies past the screen's edge is read
        # as the black beyond it, or not at all: a fault of the run, never a
        # pass (the 3D rows read the screen)
        if OVER3D and not screen.contains(
                QtCore.QRect(w.mapToGlobal(rect.topLeft()), rect.size())):
            off.append(what)
            continue
        ground, ink = read(image, w, rect, inks[0] if inks else None)
        if ground is None:
            continue
        read_ += 1
        c = contrast(ground, ink)
        readings.append((what, ground, ink, round(c, 2)))
        # below 1.1 no ink is told from the ground at all: text not seen
        if c < LEAST:
            low.append((what, ground, ink, round(c, 2)))
    note("INFO %s: %d texts, %d shown and read: %s" % (tag, len(found), read_, readings))
    if OVER3D:
        check("%s: every text judged lies on the screen grabbed" % tag, not off, off)
    check("%s: every text shown reaches a contrast of %.1f with what is under it"
          % (tag, LEAST), read_ > 0 and not low, low if read_ else "no text read")


def run():
    try:
        check("the %s theme applies" % THEME, FreeCADGui.applyTheme(THEME))
        settle(3500)
        mw().showNormal()
        if OVER3D:
            # read from the screen: the window on it whole, or a text past
            # its edge reads as the black beyond it (Xvfb's screen is 1280
            # wide, and the log's check boxes lay past it)
            room = QtGui.QGuiApplication.primaryScreen().availableGeometry()
            mw().move(room.topLeft())
            mw().resize(min(1600, room.width()), min(1000, room.height()))
        else:
            mw().resize(1600, 1000)
        settle(500)
        doc = FreeCAD.newDocument("TextOverAPage")
        box = doc.addObject("Part::Box", "Box")
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tpl.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                    "A4_Landscape_blank.svg")
        page.Template = tpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        doc.recompute()
        dim = doc.addObject("TechDraw::DrawViewDimension", "Dimension")
        dim.Type = "Distance"
        dim.References2D = [(view, "Edge0")]
        page.addView(dim)
        doc.recompute()
        settle(1000)
        if not any(overlay_of(d) for d in mw().findChildren(QtWidgets.QDockWidget)
                   if d.isVisible()):
            FreeCADGui.runCommand("Std_DockOverlayAll")
            settle(2500)
        # A layout that has some docks in overlays already (the Light and Dark
        # themes' Overlay layout) skips the line above, and the Transaction
        # log may stay docked: it goes into an overlay by itself, toggled with
        # the test pointer on it (Std_DockOverlayToggle takes the dock under
        # the pointer)
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if d.objectName() != "Transaction log" or overlay_of(d) is not None:
                continue
            if not d.toggleViewAction().isChecked():
                d.toggleViewAction().trigger()
                settle(1000)
            if d.isVisible() and not d.isFloating():
                c = d.mapToGlobal(d.rect().center())
                FreeCADGui._setOverlayTestPointer(c.x(), c.y())
                settle(300)
                FreeCADGui.runCommand("Std_DockOverlayToggle")
                settle(2500)
                FreeCADGui._setOverlayTestPointer()
            note("INFO the Transaction log put in an overlay by itself: %s"
                 % (overlay_of(d).objectName() if overlay_of(d) else None))
        if OVER3D:
            page = None
        else:
            page.ViewObject.doubleClicked()
            settle(2500)
        # the sheet filling the page view, so its white is what lies under
        # every overlay (g1pro's case: the log's text over the sheet), not
        # the view's ground around a small sheet
        for v in ([] if OVER3D else mw().findChildren(QtWidgets.QGraphicsView)):
            if cls(v) == "TechDrawGui::QGVPage" and v.isVisible():
                v.resetTransform()
                v.scale(6.0, 6.0)
                v.centerOn(v.sceneRect().center())
        settle(1500)
        # the page alone in the view area: every overlay lies over it
        for v in ([] if OVER3D else
                  FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")):
            v.close()
        settle(1500)

        log = None
        for d in mw().findChildren(QtWidgets.QDockWidget):
            if d.objectName() == "Transaction log":
                log = d
        tab = overlay_of(log) if log is not None else None
        if check("the Transaction log is in an overlay", tab is not None,
                 tab.objectName() if tab else None):
            if not log.toggleViewAction().isChecked():
                log.toggleViewAction().trigger()
            for i in range(tab.count()):
                if tab.widget(i) is not None and tab.tabText(i) == log.windowTitle():
                    tab.setCurrentIndex(i)
            FreeCADGui._setOverlayTestPointer(10, 10)
            settle(1500)
            judge("log", log.widget())

        if OVER3D:
            raise StopIteration   # the log alone over the 3D view

        # The tree's rows and the Python console's lines over the page: what
        # g1pro's report named (Windows). Their ground is the overlay's item
        # ground, which 479's text ground left as it was. The sheet's white
        # under the left and the bottom overlays too: zoomed on its upper
        # left part, clear of the drawing in its middle (zoomed on the
        # middle, the left overlay lay over the view's grey beside the sheet)
        for v in mw().findChildren(QtWidgets.QGraphicsView):
            if cls(v) != "TechDrawGui::QGVPage" or not v.isVisible() or v.scene() is None:
                continue
            sheet = max((i.sceneBoundingRect() for i in v.scene().items()),
                        key=lambda r: r.width() * r.height(), default=None)
            if sheet is None or sheet.isEmpty():
                continue
            v.resetTransform()
            k = v.viewport().width() / (0.3 * sheet.width())
            v.scale(k, k)
            v.centerOn(sheet.left() + 0.25 * sheet.width(), sheet.top() + 0.3 * sheet.height())
            note("INFO the sheet %s, zoomed %.2f on its upper left part" % (
                sheet.getRect(), k))
        settle(1500)
        # see-through, as the report has it: the overlays' transparent mode on
        eyes = [b for o in mw().findChildren(QtWidgets.QTabWidget)
                if cls(o) == "Gui::OverlayTabWidget" and o.count()
                for b in o.findChildren(QtWidgets.QAbstractButton)
                if b.objectName() == "OBTN Transparent"]
        if eyes and not all(b.isChecked() for b in eyes):
            FreeCADGui.runCommand("Std_DockOverlayTransparentAll")
            settle(1500)
        check("the overlays' transparent mode is on", eyes and all(b.isChecked() for b in eyes),
              [b.isChecked() for b in eyes])
        docks = {d.objectName(): d for d in mw().findChildren(QtWidgets.QDockWidget)}
        tree_dock = docks.get("Tree view")
        tree = None
        for w in QtWidgets.QApplication.allWidgets():
            if cls(w) == "Gui::TreeWidget" and tree_dock is not None \
                    and tree_dock.isAncestorOf(w):
                tree = w
        if check("the tree is in an overlay", tree is not None and front(tree_dock) is not None,
                 overlay_of(tree_dock).objectName() if tree_dock and overlay_of(tree_dock)
                 else None):
            tree.expandAll()
            settle(1500)
            judge("tree", tree, tree_texts(tree))
        console_dock = docks.get("Python console")
        console = None
        for w in QtWidgets.QApplication.allWidgets():
            if cls(w) == "Gui::PythonConsole" and console_dock is not None \
                    and console_dock.isAncestorOf(w):
                console = w
        if check("the Python console is in an overlay",
                 console is not None and front(console_dock) is not None,
                 overlay_of(console_dock).objectName() if console_dock
                 and overlay_of(console_dock) else None):
            for line in ("x = 1", "print('text over a page')", "y = x + 2"):
                FreeCADGui.doCommand(line)
            settle(1500)
            judge("console", console, console_texts(console))
        FreeCADGui.getDocument(doc.Name).setEdit(dim, 0)
        settle(2500)
        tv = None
        for w in QtWidgets.QApplication.allWidgets():
            if cls(w) == "Gui::TaskView::TaskView" and w.isVisible():
                tv = w
        if check("the dimension's task panel is in an overlay",
                 tv is not None and overlay_of(tv) is not None,
                 overlay_of(tv).objectName() if tv is not None and overlay_of(tv) else None):
            judge("dimension panel", tv)
        FreeCADGui.getDocument(doc.Name).resetEdit()
        settle(1000)
        FreeCADGui._setOverlayTestPointer()
    except StopIteration:
        FreeCADGui._setOverlayTestPointer()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for n in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(n)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
