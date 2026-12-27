"""The list of what an annotation is on shows its lines whole (register 1245).

A dimension on two faces, one on five holes, and that with a hole gone, docked, wide and at the panel's least width, Classic
and Dark. Claims:
  - up to four lines are seen whole, without a scroll, however much room a theme gives a line;
  - the list never scrolls sideways: a name longer than the list is wide is cut with an ellipsis;
  - a line's tooltip says its name whole.
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.003)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def name_of(widget):
    return widget.metaObject().className()


def holder(widget, of):
    while widget is not None and name_of(widget) != of:
        widget = widget.parentWidget()
    return widget


def lay(over):
    """The docks laid over the view, or docked"""
    for _ in range(4):
        tab = holder(shown("PMITaskCallout"), "Gui::OverlayTabWidget")
        if (tab is not None) == over:
            return True
        Gui.runCommand("Std_DockOverlayAll")
        settle(2.0)
    return False


def annotate(holes, gone=False):
    """A box with holes, and a dimension on all of them, or on the box' two ends; its panel is up"""
    doc = App.newDocument("Panel")
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 20 * (holes + 1), 20, 10
    last = box
    for i in range(max(holes, 1)):
        last = body.newObjectAt("PartDesign::SubtractiveCylinder", "ThroughHoleOfTheBracket")
        last.Radius, last.Height = 3, 10
        last.Placement = App.Placement(V(10 + 20 * i, 10, 0), App.Rotation())
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    settle(0.5)
    Gui.Selection.clearSelection()
    if holes:
        points = [V(13 + 20 * i, 10, 5) for i in range(holes)]
    else:
        points = [V(0, 5, 5), V(20, 5, 5)]
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name,
                                   "%s.%s" % (last.Name, face_at(last.Shape, p)))
    Gui.runCommand("PMI_Dimension")
    settle(0.5)
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
        settle(0.3)
    made = [o for o in doc.Objects if o.TypeId == "PMI::Dimension"]
    Gui.Selection.clearSelection()
    if gone:
        # its line says "-- missing", longer than the panel at its least has room for
        last.Suppress = True
        doc.recompute()
        settle(0.3)
    made[-1].ViewObject.doubleClicked()
    settle(1.0)
    return shown("PMITaskCallout")


def look(what, lines, gone):
    panel = shown("PMITaskCallout")
    box = panel.findChild(QtWidgets.QListWidget, "elements")
    if not check("%s: the list is up with its lines" % what,
                 box.isVisible() and box.count() == lines, (box.isVisible(), box.count())):
        return
    texts = [box.item(i).text() for i in range(box.count())]
    if gone:
        check("%s: precondition, a line says it is missing" % what,
              any("missing" in t for t in texts), texts)
    room = box.viewport().rect()
    rects = [box.visualItemRect(box.item(i)) for i in range(box.count())]
    note("INFO %s: list %dx%d frame %d, viewport %dx%d, hint %d/%d, lines %s, bars %s %s" % (
        what, box.width(), box.height(), box.frameWidth(), room.width(), room.height(),
        box.sizeHintForRow(0), box.sizeHintForColumn(0),
        [(r.x(), r.y(), r.width(), r.height()) for r in rects],
        box.horizontalScrollBar().isVisible(), box.verticalScrollBar().isVisible()))
    least = min(4, lines)
    check("%s: %d lines are seen whole" % (what, least),
          all(r.top() >= 0 and r.bottom() <= room.bottom() for r in rects[:least]),
          "viewport %d high, lines to %d" % (room.height(), rects[least - 1].bottom() + 1))
    check("%s: no more bars than needed" % what,
          box.verticalScrollBar().isVisible() == (lines > 4))
    check("%s: nothing scrolls sideways" % what,
          not box.horizontalScrollBar().isVisible() and box.horizontalScrollBar().maximum() == 0
          and all(r.right() <= room.right() for r in rects),
          "viewport %d wide, a line %d" % (room.width(), rects[0].width()))
    check("%s: a line's tooltip is its name whole" % what,
          all(box.item(i).text() and box.item(i).text() in box.item(i).toolTip()
              for i in range(box.count())), box.item(0).toolTip())
    box.grab().save(os.path.join(OUT, "%s.png" % what.replace(" ", "-").replace(",", "")))


def run():
    try:
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        settle(0.5)
        for theme in ("Classic", "Dark"):
            Gui.applyTheme(theme)
            settle(1.0)
            for holes, lines, gone in ((0, 2, False), (5, 5, False), (5, 5, True)):
                what = "%s, %d lines%s" % (theme, lines, ", one missing" if gone else "")
                if not check("%s: the panel is up" % what, annotate(holes, gone) is not None):
                    continue
                check("%s: docked" % what, lay(False))
                dock = shown("PMITaskCallout")
                while not isinstance(dock, QtWidgets.QDockWidget):
                    dock = dock.parentWidget()
                for width in (420, 150):
                    main.resizeDocks([dock], [width], Qt.Horizontal)
                    settle(0.4)
                    look("%s, %s" % (what, "wide" if width > 200 else "narrow"), lines, gone)
                Gui.Control.closeDialog()
                settle(0.3)
                App.closeDocument(App.ActiveDocument.Name)
                settle(0.3)
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
