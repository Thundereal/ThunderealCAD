"""The element colours' panel goes without a word as it is deleted (register 1212)

The user, 2026-12-26: "the test session just crashed. I was trying to set element color
for a partdesign box edge". The panel let its on-top drawing go as it was deleted, by
commands the Python console prints. The line changed the range of the console's scroll
bar, the bars laid over an overlaid console were placed anew, and that went through the
task panel's widgets, one of which had just lost a child.

An edge's colour panel on a PartDesign box, closed by OK, by Cancel and
with its document, first with the docks beside the view and then
overlaid and see-through, the console open. Each step is a turn of the event loop of its
own: a closed panel is deleted only then.
Claims: what the closing prints is printed as the panel closes, nothing as it is deleted;
the panel is deleted; and the program is still there.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
COLOUR = 3  # Gui::ViewProvider::Color
state = {"overlaid": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def widgets(name):
    return [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
            if w.metaObject().className() == name]


def console():
    return next(w for w in widgets("Gui::PythonConsole"))


def lines():
    return console().toPlainText().splitlines()


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            return True
    return False


def part(name):
    doc = App.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    body.newObjectAt("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    Gui.ActiveDocument.ActiveView.viewIsometric()
    Gui.SendMsgToActiveView("ViewFit")
    return doc, body


def close_ways(where):
    """Each way of closing, as steps"""
    doc, body = part("Colours")
    gdoc = Gui.getDocument(doc.Name)
    yield 400
    ways = (
        ("OK", lambda: press(QtWidgets.QDialogButtonBox.Ok)),
        ("Cancel", lambda: press(QtWidgets.QDialogButtonBox.Cancel)),
        ("its document", lambda: App.closeDocument(doc.Name)),
    )
    for turn in range(2):
        for i, (how, go) in enumerate(ways):
            if how == "its document" and turn == 0:
                continue
            name = "%s, closed by %s (%d)" % (where, how, turn + 1)
            note("INFO " + name)
            gdoc.setEdit(body, COLOUR, "Box.Edge%d" % (i + 1))
            yield 200
            check(name + ": precondition, the panel is up", len(widgets("Gui::ElementColors")) == 1)
            if state["overlaid"]:
                bars = [c.metaObject().className() for c in console().children()]
                check(name + ": precondition, bars are laid over the console",
                      console().isVisible() and "Gui::OverlayScrollBars" in bars, bars)
            before = len(lines())
            go()
            closed = lines()
            yield 300
            after = lines()
            told = [s for s in closed[before - 1:] if "_taskElementColorView" in s]
            check(name + ": what it had on top is let go of as it closes",
                  any("del(" in s for s in told), told)
            late = [s for s in after[len(closed) - 1:] if "_taskElementColorView" in s]
            check(name + ": nothing is printed as it is deleted", not late, late)
            check(name + ": the panel is deleted", not widgets("Gui::ElementColors"))


def steps():
    dock = next(d for d in Gui.getMainWindow().findChildren(QtWidgets.QDockWidget)
                if d.objectName() == "Python console")
    dock.show()
    yield 300
    yield from close_ways("docks beside the view")
    Gui.runCommand("Std_DockOverlayAll")
    yield 500
    Gui.runCommand("Std_DockOverlayTransparentAll")
    state["overlaid"] = True
    yield 500
    dock.show()
    yield 300
    yield from close_ways("docks overlaid")
    # Many lines in one turn: the bars are still placed, and follow
    for i in range(40):
        Gui.doCommandGui("pass # %d" % i)
    yield 300
    own = console().verticalScrollBar()
    ours = [b for b in console().findChildren(QtWidgets.QScrollBar)
            if b.objectName() == "OverlayScrollBarV"]
    check("the laid over bar has the console's range", ours and own.maximum() > 0
          and ours[0].maximum() == own.maximum(),
          (own.maximum(), [b.maximum() for b in ours]))
    area = console().rect()
    check("and stands within the console", ours and area.contains(ours[0].geometry()),
          (area, [b.geometry() for b in ours]))


def finish():
    if state["overlaid"]:
        Gui.runCommand("Std_DockOverlayTransparentAll")
        Gui.runCommand("Std_DockOverlayAll")
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


running = steps()


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(1500, step)
