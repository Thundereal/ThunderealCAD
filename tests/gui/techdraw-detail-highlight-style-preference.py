"""TechDraw's Annotation page: the detail highlight style chosen there is what draws.

The page's "Line style of detail highlight on base view" list stored its
choice in Decorations/LineStyleHighlight, which nothing that draws reads: a
view's detail highlight takes Decorations/HighlightStyle (the line's number,
counted from 1), which no page stored. The choice never took. The list also
stored its value whenever the page was merely shown: it was filled after its
restore and the stored value selected with the auto-save listening.

Claims, on a fresh profile with TechDraw loaded:

  - the preferences opened on the Annotation page and cancelled store
    neither key;
  - a style chosen in the list and OK stores HighlightStyle as the line's
    number and no LineStyleHighlight;
  - a view made afterwards draws its detail highlight with that line: its
    HighlightLineStyle is the line chosen;
  - a profile from before the change, holding only LineStyleHighlight: the
    retired key is not moved over -- the page shows HighlightStyle's default
    (line 2), a new view draws with line 2, and LineStyleHighlight is left
    as it was, neither read nor written.

Scored against the tree before the change: see the commit message.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DECORATIONS = "User parameter:BaseApp/Preferences/Mod/TechDraw/Decorations"
KEEP = []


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


def stored():
    group = FreeCAD.ParamGet(DECORATIONS)
    return {
        name: value
        for _, name, value in (group.GetContents() or [])
        if name in ("LineStyleHighlight", "HighlightStyle")
    }


def drive(steps):
    """Opens the preferences and runs `steps` on the dialog, one per tick.

    A step takes the dialog and returns True when it is done. Boxes raised
    meanwhile are recorded and answered No. Every click is sent from a timer
    of its own, and widgets are looked up when the timer fires: a box raised
    by a click is a nested event loop, and a wrapper kept across it can be a
    dead object to PySide.
    """
    state = {"step": 0, "boxes": [], "ticks": 0}
    timer = QtCore.QTimer()

    def act():
        state["ticks"] += 1
        widget = QtWidgets.QApplication.activeModalWidget()
        if widget is None:
            return
        if isinstance(widget, QtWidgets.QMessageBox):
            state["boxes"].append(widget.text())
            QtCore.QTimer.singleShot(0, lambda: widget.button(QtWidgets.QMessageBox.No).click())
            return
        if state["ticks"] < 3:
            return
        if state["step"] < len(steps):
            if steps[state["step"]](widget):
                state["step"] += 1

    timer.timeout.connect(act)
    timer.start(300)
    FreeCADGui.showPreferences()
    timer.stop()
    settle(0.5)
    return state["boxes"], state["step"] == len(steps)


def show_page_of(object_name):
    """A step: clicks the pages in the tree until the widget is shown."""
    progress = {"i": 0}

    def step(dialog):
        found = dialog.findChild(QtWidgets.QWidget, object_name)
        if found is not None and found.isVisible():
            return True
        tree = dialog.findChild(QtWidgets.QTreeView, "groupsTreeView")
        model = tree.model()
        pages = []
        for r in range(model.rowCount()):
            group = model.index(r, 0)
            if model.rowCount(group) == 0:
                pages.append(group)
            for c in range(model.rowCount(group)):
                pages.append(model.index(c, 0, group))
        if progress["i"] >= len(pages):
            raise RuntimeError("no page shows " + object_name)
        tree.clicked.emit(pages[progress["i"]])
        progress["i"] += 1
        return False

    return step


def press(which):
    def step(dialog):
        QtCore.QTimer.singleShot(
            0, lambda: dialog.findChild(QtWidgets.QDialogButtonBox).button(which).click()
        )
        return True

    return step


def run():
    try:
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(2.0)
        check("a fresh profile stores neither key", not stored(), stored())

        boxes, done = drive(
            [
                show_page_of("pcbHighlightStyle"),
                lambda dialog: True,
                press(QtWidgets.QDialogButtonBox.Cancel),
            ]
        )
        check("the Annotation page was shown and cancelled", done)
        check("shown and cancelled, neither key is stored", not stored(), stored())
        note("INFO boxes at Cancel: %s" % boxes)

        chosen = {}

        def choose(dialog):
            box = dialog.findChild(QtWidgets.QComboBox, "pcbHighlightStyle")
            if box.count() < 5:
                raise RuntimeError("the list holds %d lines" % box.count())
            index = 3 if box.currentIndex() != 3 else 4
            box.setCurrentIndex(index)
            chosen["number"] = index + 1
            chosen["text"] = box.itemText(index)
            return True

        boxes, done = drive(
            [
                show_page_of("pcbHighlightStyle"),
                choose,
                lambda dialog: True,
                press(QtWidgets.QDialogButtonBox.Ok),
            ]
        )
        check("a style was chosen and OK pressed", done and chosen, chosen)
        values = stored()
        check(
            "OK stores the line's number in HighlightStyle",
            values.get("HighlightStyle") == chosen.get("number"),
            values,
        )
        check("and no LineStyleHighlight", "LineStyleHighlight" not in values, values)

        doc = FreeCAD.newDocument("HighlightStyle")
        # the view provider takes the style when it is made, page or none
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        settle(0.5)
        vo = view.ViewObject
        names = vo.getEnumerationsOfProperty("HighlightLineStyle")
        drawn = names.index(vo.HighlightLineStyle) if vo.HighlightLineStyle in names else None
        check(
            "a new view's detail highlight draws with the line chosen",
            drawn == chosen.get("number"),
            "HighlightLineStyle %s (%s), chosen %s" % (drawn, vo.HighlightLineStyle, chosen),
        )
        FreeCAD.closeDocument(doc.Name)

        # a profile from before the change: only the retired key, set to a
        # line other than the default
        group = FreeCAD.ParamGet(DECORATIONS)
        group.RemInt("HighlightStyle")
        group.SetInt("LineStyleHighlight", 4)
        shown = {}

        def look(dialog):
            box = dialog.findChild(QtWidgets.QComboBox, "pcbHighlightStyle")
            shown["number"] = box.currentIndex() + 1
            return True

        boxes, done = drive(
            [
                show_page_of("pcbHighlightStyle"),
                look,
                press(QtWidgets.QDialogButtonBox.Cancel),
            ]
        )
        check(
            "an old profile's LineStyleHighlight is not moved over: the page shows line 2",
            done and shown.get("number") == 2,
            shown,
        )
        doc = FreeCAD.newDocument("HighlightOld")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        settle(0.5)
        vo = view.ViewObject
        names = vo.getEnumerationsOfProperty("HighlightLineStyle")
        drawn = names.index(vo.HighlightLineStyle) if vo.HighlightLineStyle in names else None
        check("and a new view draws with line 2", drawn == 2, drawn)
        FreeCAD.closeDocument(doc.Name)
        values = stored()
        check(
            "and LineStyleHighlight is left as it was, HighlightStyle not written",
            values == {"LineStyleHighlight": 4},
            values,
        )
        group.RemInt("LineStyleHighlight")
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
