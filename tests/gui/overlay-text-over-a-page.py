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
  - the same in a TechDraw dimension's task panel, its edit open.
GT_KIND Dark3D and Light3D: the same over the 3D view and its own background
(the log's panel only, read from the screen, which has the GL picture): the
ground made more opaque for a page must leave text over a light 3D background
as readable. The window is fitted to the screen there, and a text to be
judged that lies past the screen's edge fails the row: read from the
screen, it would be the black beyond it.
A disabled control's text is grey by design and is left out, as WCAG does;
so is a text scrolled past its panel's fold, which is not on the screen.
Measured from the main window's grab: what is painted, the page's part
included (a 3D view's GL picture would not be in it, so no 3D view is under
the panels here).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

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


def read(image, w, rect):
    """grounds and ink under rect of w, in the window's grab: the grounds are
    the colours covering a sixth of it at least -- a see-through ground shows
    what lies under it, and the page's black frame through a tab made a
    second ground beside the white's -- and the ink is the darkest or the
    lightest colour (past the 1% tail, 3 pixels at least), whichever lies
    farther from every ground. Returns the ground the ink contrasts least
    with, and the ink."""
    top_left = w.mapTo(mw(), rect.topLeft())
    seen = {}
    for y in range(top_left.y(), top_left.y() + rect.height()):
        for x in range(top_left.x(), top_left.x() + rect.width()):
            if 0 <= x < image.width() and 0 <= y < image.height():
                v = image.pixel(x, y)
                rgb = ((v >> 16) & 255, (v >> 8) & 255, v & 255)
                seen[rgb] = seen.get(rgb, 0) + 1
    if not seen:
        return None, None
    total = sum(seen.values())
    ground = max(seen, key=seen.get)
    grounds = [c for c, n in seen.items() if n * 6 >= total] or [ground]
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


def judge(tag, root):
    if OVER3D:
        # the screen, as the X server shows it: a widget grab has no GL picture
        top_left = mw().mapToGlobal(QtCore.QPoint(0, 0))
        image = QtGui.QGuiApplication.primaryScreen().grabWindow(
            0, top_left.x(), top_left.y(), mw().width(), mw().height()).toImage()
        image = image.convertToFormat(QtGui.QImage.Format_RGB32)
    else:
        image = mw().grab().toImage().convertToFormat(QtGui.QImage.Format_RGB32)
    image.save(os.path.join(OUT, "%s-%s.png" % (THEME.lower(), tag)))
    low = []
    read_ = 0
    names = []
    off = []
    screen = QtGui.QGuiApplication.primaryScreen().geometry()
    found = texts(root)
    for what, w, rect in found:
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
        ground, ink = read(image, w, rect)
        if ground is None:
            continue
        read_ += 1
        names.append(what)
        c = contrast(ground, ink)
        # below 1.1 no ink is told from the ground at all: text not seen
        if c < LEAST:
            low.append((what, ground, ink, round(c, 2)))
    note("INFO %s: %d texts, %d shown and read: %s" % (tag, len(found), read_, names))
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
