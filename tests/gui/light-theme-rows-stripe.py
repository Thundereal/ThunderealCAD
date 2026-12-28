"""Under the Light theme a list's second rows are told apart (335; the user:
"also use alternative item background for the lists in the transaction
panel", and, asked which way, chose "Light theme, app-wide").

FreeCAD.qss gives every item view `alternate-background-color:
@GeneralAlternateBackgroundColor`; the Light theme's parameters
(src/Gui/Stylesheets/parameters/Light.yaml) set it to @PrimaryColor, the
colour of the rows themselves, so a view that alternates its rows -- the
property editor, the transaction panel's lists -- showed them all alike.
The Dark theme's stripes always showed.

In a made home, the Light theme applied (FreeCADGui.applyTheme), a document
of a dozen undo steps -- a fusion of two boxes, a box hidden, a box in
error -- and a box selected. Claims, read from widget renders --
each row's colour is the one most of its pixels have, across the view's
width, so a row's text does not count; the screen is never read:
  - the property editor: two adjacent rows differ;
  - the transaction list: two adjacent rows differ, the selected row
    differs from both, and so does a second row under the pointer;
  - in both, every row's text -- the transaction list's greyed rows too --
    has a contrast of 3 or more against its row's colour.
Pictures for the user: the tree and the property editor, and the
transaction panel, `views.png` and `panel.png`, whichever build it runs on.
"""
import os
import sys
import time
import traceback
from collections import Counter

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import per_point  # noqa: E402

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "LightStripes"
STEPS = 12

state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()

def dock_all():
    """The light and dark themes come with the overlay on (register 477): every
    panel emptied and not see-through, the dock windows docked -- the start this
    test was written from"""
    for panel in ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom"):
        group = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/DockWindows/" + panel)
        group.SetBool("Transparent", False)
        group.SetString("Widgets", "")


def mw():
    return FreeCADGui.getMainWindow()


def hexof(rgb):
    return "#%06x" % (rgb & 0xFFFFFF)


def row_colour(image, rect):
    """the colour most of the row's pixels have"""
    seen = Counter()
    for y in range(rect.top() + 1, rect.bottom(), 2):
        for x in range(rect.left(), rect.right(), 2):
            if 0 <= x < image.width() and 0 <= y < image.height():
                seen[image.pixel(x, y) & 0xFFFFFF] += 1
    return seen.most_common(1)[0][0] if seen else None


def luminance(rgb):
    def lin(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def text_contrast(image, rect, ground):
    """the row's text against its colour: the pixel farthest from it"""
    best = 1.0
    for y in range(rect.top() + 1, rect.bottom()):
        for x in range(rect.left(), rect.right()):
            if 0 <= x < image.width() and 0 <= y < image.height():
                best = max(best, contrast(image.pixel(x, y) & 0xFFFFFF, ground))
    return best


def band(view, index):
    r = view.visualRect(index)
    return QtCore.QRect(0, r.y(), view.viewport().width(), r.height())


def item_band(view, item):
    r = view.visualItemRect(item)
    return QtCore.QRect(0, r.y(), view.viewport().width(), r.height())


def shot(view):
    """the viewport as the window paints it: a grab of the viewport alone
    leaves out the ground its parents paint, and reads it as black"""
    top = view.window()
    at = view.viewport().mapTo(top, QtCore.QPoint(0, 0))
    return per_point(top.grab(QtCore.QRect(at, view.viewport().size())).toImage())


def unplace(widget):
    """the made home's folder said as '...' in a picture"""
    home = os.path.realpath(os.environ.get("FREECAD_USER_HOME", OUT))
    for label in widget.findChildren(QtWidgets.QLabel):
        text = label.text()
        for form in (home, home.replace("\\", "/")):
            if form and form.lower() in text.lower():
                at = text.lower().index(form.lower())
                text = text[:at] + "..." + text[at + len(form):]
        if text != label.text():
            label.setText(text)


def views(area):
    """the picture of the tree and the property editor, their docks' part of
    the main window"""
    mw().grab(area).save(os.path.join(OUT, "views.png"))
    note("PICTURE views.png %dx%d" % (area.width(), area.height()))


def panel():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def run():
    try:
        if not check("the Light theme applies", FreeCADGui.applyTheme("Light")):
            return
        dock_all()
        pump(1.5)
        mw().resize(1500, 950)
        pump(1.0)
        sheet = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow").GetString(
            "StyleSheet", "")
        check("its style sheet is FreeCAD.qss", sheet == "FreeCAD.qss", sheet)

        doc = FreeCAD.newDocument(DOC)
        doc.UndoMode = 1
        for i in range(STEPS):
            doc.openTransaction("Step %d" % i)
            box = doc.addObject("Part::Box", "Box%d" % i)
            box.Length = 10 + i
            doc.recompute()
            doc.commitTransaction()
        # for the pictures: nested objects, one hidden, one in error
        doc.openTransaction("Fuse")
        fusion = doc.addObject("Part::MultiFuse", "Fusion")
        fusion.Shapes = [doc.getObject("Box0"), doc.getObject("Box1")]
        bad = doc.addObject("Part::Box", "InError")
        bad.Length = 0
        doc.recompute()
        doc.commitTransaction()
        doc.getObject("Box9").ViewObject.Visibility = False
        FreeCADGui.getDocument(DOC).getObject("Fusion").show()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.getObject("Box10"))
        pump(1.0)

        # the property editor
        editors = [v for v in mw().findChildren(QtWidgets.QTreeView)
                   if v.metaObject().className() == "Gui::PropertyEditor::PropertyEditor"
                   and v.isVisible()]
        if check("the property editor is shown", bool(editors), len(editors)):
            ed = editors[0]
            check("the property editor alternates its rows", ed.alternatingRowColors())
            model = ed.model()
            ed.expandAll()
            pump(0.3)
            # three rows one below the other, none a group's
            rows, ix = [], model.index(0, 0)
            while ix.isValid() and len(rows) < 3:
                rows = rows + [ix] if ix.parent().isValid() else []
                ix = ed.indexBelow(ix)
            note("INFO property editor rows: %s" % [ix.data() for ix in rows])
            image = shot(ed)
            colours = [row_colour(image, band(ed, ix)) for ix in rows]
            note("INFO property editor colours: %s" % [hexof(c) for c in colours if c is not None])
            check("the property editor: two adjacent rows differ",
                  len(colours) >= 2 and colours[0] != colours[1],
                  [hexof(c) for c in colours if c is not None])
            check("the property editor: rows two apart are alike",
                  len(colours) >= 3 and colours[0] == colours[2],
                  [hexof(c) for c in colours if c is not None])
            ratios = [round(text_contrast(image, band(ed, ix), c), 1)
                      for ix, c in zip(rows, colours) if c is not None]
            check("the property editor: every row's text reads, contrast 3 or more",
                  ratios and min(ratios) >= 3.0, ratios)

        # the transaction list
        dock, log = panel()
        if not check("the transaction panel is there", log is not None):
            return
        dock.show()
        dock.setFloating(True)
        dock.resize(1300, 900)
        pump(0.5)
        # the list is a view over the store's model (register 343): the
        # view whose model's column 1 is Seq and shows the Name, column 4
        lists = [t for t in log.findChildren(QtWidgets.QTreeView)
                 if t.model() is not None and t.model().columnCount() > 1
                 and t.model().headerData(1, QtCore.Qt.Horizontal) == "Seq"
                 and not t.isColumnHidden(4)]
        lst = lists[0] if lists else None

        def count():
            return lst.model().rowCount() if lst is not None else None

        def row_band(i):
            r = lst.visualRect(lst.model().index(i, 4))
            return QtCore.QRect(0, r.y(), lst.viewport().width(), r.height())

        end = time.time() + 20
        while lst is not None and time.time() < end and count() < 8:
            pump(0.2)
        if check("the transaction list has its rows",
                 lst is not None and count() >= 8, count()):
            lst.setCurrentIndex(lst.model().index(4, 1))
            pump(0.3)
            image = shot(lst)
            note("INFO transaction rows at %s in %dx%d" % (
                [row_band(i).y() for i in range(6)],
                image.width(), image.height()))
            colours = [row_colour(image, row_band(i))
                       for i in range(6)]
            said = [hexof(c) if c is not None else None for c in colours]
            note("INFO transaction rows 0-5, 4 selected: %s" % said)
            check("the transaction list: two adjacent rows differ", colours[1] != colours[2], said)
            check("the transaction list: rows two apart are alike", colours[1] == colours[3],
                  said)
            check("the transaction list: the selected row differs from both",
                  colours[4] not in (colours[2], colours[3]), said)
            # the pointer over a second row
            vp = lst.viewport()
            at = QtCore.QPointF(row_band(3).center())
            far = QtCore.QPointF(vp.mapToGlobal(at.toPoint()))
            QtWidgets.QApplication.sendEvent(vp, QtGui.QHoverEvent(
                QtCore.QEvent.HoverEnter, at, far, QtCore.QPointF(-1, -1)))
            QtWidgets.QApplication.sendEvent(vp, QtGui.QHoverEvent(
                QtCore.QEvent.HoverMove, at, far, at))
            pump(0.3)
            hovered = row_colour(shot(lst), row_band(3))
            QtWidgets.QApplication.sendEvent(vp, QtGui.QHoverEvent(
                QtCore.QEvent.HoverLeave, QtCore.QPointF(-1, -1), QtCore.QPointF(-1, -1), at))
            pump(0.3)
            note("INFO transaction row 3 under the pointer: %s" % hexof(hovered))
            check("the transaction list: a second row under the pointer differs from the "
                  "rows and from the selected one",
                  hovered not in (colours[2], colours[3], colours[4]), hexof(hovered))
            # the greyed rows (the recomputes) and the plain ones alike
            ratios = [round(text_contrast(image, row_band(i), colours[i]), 1) for i in range(6)]
            kinds = [lst.model().index(i, 2).data() for i in range(6)]
            check("the transaction list: every row's text reads, contrast 3 or more, greyed "
                  "rows too", min(ratios) >= 3.0, list(zip(kinds, ratios)))

        # pictures
        trees = [t for t in mw().findChildren(QtWidgets.QTreeWidget)
                 if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible()]
        if check("the model tree is shown", bool(trees) and bool(editors), len(trees)):
            tree = trees[0]
            docks = [d for d in mw().findChildren(QtWidgets.QDockWidget)
                     if d.isVisible() and (d.isAncestorOf(tree) or d.isAncestorOf(editors[0]))]
            docks.sort(key=lambda d: not d.isAncestorOf(tree))
            mw().resizeDocks(docks, [380] * len(docks), QtCore.Qt.Horizontal)
            if len(docks) == 2:
                mw().resizeDocks(docks, [430, 400], QtCore.Qt.Vertical)
            pump(0.5)
            tree.expandAll()
            tree.scrollToBottom()
            pump(0.3)
            area = QtCore.QRect()
            for d in docks:
                area = area.united(d.geometry())
            views(area)
        unplace(log)
        log.grab().save(os.path.join(OUT, "panel.png"))
        note("PICTURE panel.png %dx%d" % (log.width(), log.height()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
