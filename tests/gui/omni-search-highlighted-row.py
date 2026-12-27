"""The omni search's highlighted row can be read, whatever paints it.

docs/HandsOnQueue.md entry 43: "the omni search list box's highlighted text
color is white, which does not look good with light blue highlight
background". The box's row delegate wrote a selected row in the palette's
HighlightedText. That goes with the palette's Highlight -- and the native
Windows style, which a profile that has chosen no theme runs under, does
not paint the Highlight behind a selected row: it paints a pale blue panel
and writes on it in the ordinary text colour itself. White on pale blue,
a contrast of 1.3.

Claims, for a profile that has chosen no theme and then under each theme
(Light, Dark, Classic): with a row of the command list highlighted, the
text on it stands out from what is painted behind it -- a contrast of 3 or
more (WCAG's ratio; what it asks of large text); and the list comes up with
its first row marked, as Return takes that one: it was current only, and
looked as the others.

And that the mark is seen (register 1278): Windows 11's own style, which
Classic and a profile with no theme run under, paints none, and the marked row
was as white as the others. For a command that is available and one that is not,
a group of commands, an object and a property of it: the marked row's ground is
told from the list's, it is the style's own mark where the style paints one that
is seen and the palette's Highlight where not, and what is written on it, and a
group's arrow, stand out from it by 3 or more. The Down key takes the mark to
the next row and leaves the first as it was. What is no command, an object or a
property, is offered no shortcut, on its marked row and on the one under the
pointer, and a click where a command has it picks the row; a command is offered one
under the pointer.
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
Qt = QtCore.Qt
READABLE = 3.0
SEEN = 1.15  # the contrast of a mark to the list that can be told
ARROW = 4 + 16  # from a group's row's end to the start of its arrow


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def widget(name):
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == name:
            return w
    return None


def popup_lists():
    """The completers' lists: top-level list views with a model."""
    return [w for w in QtWidgets.QApplication.allWidgets()
            if isinstance(w, QtWidgets.QListView) and w.isWindow() and w.model() is not None]


def luminance(rgb):
    def lin(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return (0.2126 * lin((rgb >> 16) & 255) + 0.7152 * lin((rgb >> 8) & 255)
            + 0.0722 * lin(rgb & 255))


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def main_window_active():
    """The box is brought up from the main window, as the user does. On Windows' hidden
    desktop (gui-test.cmd) no window is active after the box has gone, and the box brought
    up then is not either: no list comes to it"""
    mw = FreeCADGui.getMainWindow()
    if QtWidgets.QApplication.activeWindow() is None:
        mw.activateWindow()
        settle(0.3)
    return mw.isActiveWindow()


def put_away(edit):
    QtWidgets.QApplication.sendEvent(
        edit, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    settle(0.5)


def grab(view):
    settle(0.2)
    return view.grab().toImage()


def spot(view, image, row):
    """A row's ground, right of its icon"""
    rect = view.visualRect(view.model().index(row, 0))
    at = view.viewport().mapTo(view, rect.topLeft()) + QtCore.QPoint(36, 2)
    scale = image.devicePixelRatio()
    return image.pixel(int(at.x() * scale), int(at.y() * scale)) & 0xFFFFFF


def stands_out(view, image, left, right, top, bottom, ground):
    """The most that anything drawn there stands out from the ground, x and y in
    the first row's coordinates, x from its right end where negative"""
    rect = view.visualRect(view.model().index(0, 0))
    at = view.viewport().mapTo(view, rect.topLeft())
    scale = image.devicePixelRatio()
    x0, x1 = (at.x() + (x if x >= 0 else rect.width() + x) for x in (left, right))
    seen = {image.pixel(x, y) & 0xFFFFFF
            for y in range(int((at.y() + top) * scale), int((at.y() + bottom) * scale))
            for x in range(int(x0 * scale), int(x1 * scale))}
    return max(contrast(p, ground) for p in seen)


def styles_own(view, enabled):
    """What the style paints for a marked row, on the list's own ground"""
    option = QtWidgets.QStyleOptionViewItem()
    option.initFrom(view.viewport())
    option.palette = view.palette()
    option.rect = QtCore.QRect(0, 0, 48, 45)
    option.showDecorationSelected = True
    option.state = QtWidgets.QStyle.State_Selected | QtWidgets.QStyle.State_Active
    if enabled:
        option.state |= QtWidgets.QStyle.State_Enabled
    image = QtGui.QImage(48, 45, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(view.palette().color(QtGui.QPalette.Normal, QtGui.QPalette.Base))
    painter = QtGui.QPainter(image)
    view.style().drawPrimitive(QtWidgets.QStyle.PE_PanelItemViewItem, option, painter, view)
    painter.end()
    return image.pixel(24, 22) & 0xFFFFFF


def pointed(say, edit, view, ground, command):
    """The first row under the pointer and not marked, at its right end"""
    port = view.viewport()
    first = view.model().index(0, 0)
    name = str(first.data())
    rect = view.visualRect(first)
    at = QtCore.QPoint(rect.right() - 12, rect.top() + rect.height() // 2 - 4)
    view.clearSelection()
    for place in (QtCore.QPoint(rect.left() + 60, at.y()), at):
        move = QtGui.QMouseEvent(QtCore.QEvent.MouseMove, QtCore.QPointF(place),
                                 QtCore.QPointF(port.mapToGlobal(place)), Qt.NoButton,
                                 Qt.NoButton, Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(port, move)
        settle(0.1)
    image = grab(view)
    # the row's own ground there: the style may have one for the row under the pointer
    under = spot(view, image, 0)
    ink = stands_out(view, image, -90, -3, 4, rect.height() // 2 - 1, under)
    hand = port.cursor().shape() == Qt.PointingHandCursor
    if command:
        check(say + "under the pointer a shortcut is offered", ink >= READABLE and hand,
              "%.1f, hand %s" % (ink, hand))
        return
    check(say + "under the pointer no shortcut is offered", ink < 1.1 and not hand,
          "%.1f, hand %s" % (ink, hand))
    QTest.mouseClick(port, Qt.LeftButton, Qt.NoModifier, at)
    settle(0.5)
    panel = widget("OmniShortcutPanel")
    check(say + "a click there picks the row",
          edit.text().endswith(name) and not (panel and panel.isVisible()),
          "'%s', the text is '%s'" % (name, edit.text()))


def mark(tag, what, text, enabled=True, group=False):
    """The list that comes for text, its first row marked and not"""
    say = "%s, %s: " % (tag, what)
    main_window_active()
    FreeCADGui.runCommand("Std_OmniSearch")
    settle(0.6)
    edit = widget("OmniSearchEdit")
    edit.setText(text)
    edit.setCursorPosition(len(text))
    edit.textEdited.emit(text)
    settle(0.8)
    shown = [w for w in popup_lists() if w.isVisible()]
    if not check(say + "a list comes", len(shown) == 1, "%d lists shown" % len(shown)):
        put_away(edit)
        return
    view = shown[0]
    first = view.model().index(0, 0)
    # an object's list comes with none marked, as Return takes what is typed there.
    # Marked and not current, which would write the row's name in the text
    view.selectionModel().select(first, QtCore.QItemSelectionModel.ClearAndSelect)
    marked = grab(view)
    view.clearSelection()
    plain = grab(view)
    view.selectionModel().select(first, QtCore.QItemSelectionModel.ClearAndSelect)
    on, off = spot(view, marked, 0), spot(view, plain, 0)
    check(say + "the mark is seen", contrast(on, off) >= SEEN,
          "'%s' #%06x, unmarked #%06x, contrast %.2f"
          % (first.data(), on, off, contrast(on, off)))
    own = styles_own(view, enabled)
    if contrast(own, off) >= SEEN:
        check(say + "it is the style's own", contrast(on, own) < 1.05,
              "#%06x, the style's #%06x" % (on, own))
    else:
        highlight = view.palette().color(QtGui.QPalette.Active, QtGui.QPalette.Highlight)
        check(say + "the style paints none that is seen: it is the palette's Highlight",
              contrast(on, highlight.rgb() & 0xFFFFFF) < 1.05,
              "#%06x, the style's #%06x, Highlight %s" % (on, own, highlight.name()))
    high = view.visualRect(first).height()
    middle = high // 2
    parts = [("the title", 38, 200, 4, middle - 1)]
    if text.startswith("/cmd"):
        end = -(ARROW + 4) if group else 0
        parts += [("the description", 38, 200, middle + 4, high - 3),
                  ("the shortcut", end - 24, end - 3, 4, middle - 1)]
    else:
        ink = stands_out(view, marked, -90, -3, 4, middle - 1, on)
        check(say + "no shortcut is offered", ink < 1.1, "%.1f" % ink)
    if group:
        parts += [("the arrow", -ARROW, -4, middle - 8, middle + 8)]
    for part, left, right, top, bottom in parts:
        best = stands_out(view, marked, left, right, top, bottom, on)
        check(say + part + " stands out from the mark", best >= READABLE, "%.1f" % best)
    view.grab().save(os.path.join(OUT, "mark-%s-%s.png" % (tag, what)))
    if view.model().rowCount() > 1:
        view.setCurrentIndex(first)
        QtWidgets.QApplication.sendEvent(
            view, QtGui.QKeyEvent(QtCore.QEvent.KeyPress, Qt.Key_Down, Qt.NoModifier))
        moved = grab(view)
        now = [spot(view, moved, i) for i in (0, 1)]
        check(say + "Down takes the mark to the second row",
              view.currentIndex().row() == 1 and contrast(now[0], off) < 1.05
              and contrast(now[1], off) >= SEEN,
              "row %d, #%06x and #%06x" % (view.currentIndex().row(), now[0], now[1]))
    if not group and enabled:
        pointed(say, edit, view, off, text.startswith("/cmd"))
    put_away(edit)


def marks(tag):
    mark(tag, "a command", "/cmd Std_New")
    mark(tag, "a command not available", "/cmd PartDesign_Pad", enabled=False)
    mark(tag, "a group", "/cmd Std_DrawStyle", enabled=False, group=True)
    mark(tag, "many commands", "/cmd view", enabled=False)
    doc = FreeCAD.newDocument("Marks")
    doc.addObject("Part::Box", "Crate")
    doc.addObject("Part::Box", "Crate2")
    doc.recompute()
    settle(0.5)
    mark(tag, "an object", "/ Crat")
    mark(tag, "a property", "/ Crate.")
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def look(tag):
    note("INFO %s: the main window is active: %s" % (tag, main_window_active()))
    FreeCADGui.runCommand("Std_OmniSearch")
    settle(1.0)
    edit = widget("OmniSearchEdit")
    if not check("%s: the box comes up" % tag, edit is not None and edit.isVisible()):
        return
    text = "/cmd pad"
    edit.setText(text)
    edit.setCursorPosition(len(text))
    edit.textEdited.emit(text)
    settle(0.8)
    shown = [w for w in popup_lists() if w.isVisible()]
    if check("%s: asking for a command shows a list" % tag, len(shown) == 1,
             "%d lists shown" % len(shown)):
        view = shown[0]
        first = view.model().index(0, 0)
        opened = view.grab().toImage()  # what Return would take, marked or not
        view.setCurrentIndex(first)
        settle(0.3)
        image = view.grab().toImage()
        image.save(os.path.join(OUT, "list-%s.png" % tag))
        rect = view.visualRect(first)
        # Past the icon. Behind the text: the colour most pixels have. The
        # text: the colour that stands out most from it.
        counts = {}
        for y in range(rect.top() + 2, rect.bottom() - 1):
            for x in range(rect.left() + 40, min(rect.right() - 2, rect.left() + 400)):
                p = image.pixel(x, y) & 0xFFFFFF
                counts[p] = counts.get(p, 0) + 1
        if check("%s: the highlighted row is painted" % tag, len(counts) > 1, len(counts)):
            back = max(counts, key=counts.get)
            ink = max(counts, key=lambda p: contrast(p, back))
            ratio = contrast(ink, back)
            # the ground right of the icon, and what it is with no row marked
            # (not the next row's: the list may have this one only)
            scale = image.devicePixelRatio()
            spot = (int((rect.left() + 36) * scale), int((rect.top() + 2) * scale))
            view.setCurrentIndex(QtCore.QModelIndex())
            view.clearSelection()
            settle(0.3)
            plain = view.grab().toImage()
            view.setCurrentIndex(first)
            settle(0.3)
            grounds = tuple(i.pixel(*spot) & 0xFFFFFF for i in (opened, plain))
            check("%s: the first row is marked as the list comes up" % tag,
                  grounds[0] != grounds[1], "#%06x, with no row marked #%06x" % grounds)
            check("%s: the text of the highlighted row stands out from the row" % tag,
                  ratio >= READABLE,
                  "text #%06x on #%06x, contrast %.1f" % (ink, back, ratio))
    put_away(edit)


def run():
    try:
        settle(1.0)
        mw = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
        check("the profile has chosen no theme", mw.GetString("Theme", "") == "",
              mw.GetString("Theme", ""))
        look("no theme")
        marks("no theme")
        for theme in ("Light", "Dark", "Classic"):
            if check("%s: the theme applies" % theme, FreeCADGui.applyTheme(theme)):
                settle(3.0)
                look(theme)
                marks(theme)
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
