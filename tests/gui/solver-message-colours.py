"""The solver's message has its state's colour in every look (1440).

A fully constrained sketch says so in green and bold. Classic had plain black
for it: the default colours were for a program without any style sheet, and
Classic has the one every look shares. In the overlay the one text colour of
the overlay's own sheet hid the theme's. And the solver's box of an assembly,
put into the task view between two dialogs, had QSint's own look: white text
on white in Dark.

Claims, in Classic (docked), Light and Dark (in the overlay, then docked):
  - fully constrained: green, bold, and it reads on the panel's ground;
  - under constrained: plain text, not bold;
  - of two constraints that conflict: red;
  - the text of an assembly's solver box reads on its ground.

Run through scripts/gui-test.cmd (Windows) or scripts/gui-test.sh (xvfb).
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def until(what, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        found = what()
        if found:
            return found
        settle(0.05)
    return what()


def message(state=None):
    """The label in sight, once it has the state asked for"""
    for w in Gui.getMainWindow().findChildren(QtWidgets.QLabel, "labelStatus"):
        if w.isVisible() and (state is None or w.property("state") == state):
            return w
    return None


def seen(label):
    """The colour a letter of it has most of: what is drawn, not what is asked"""
    # of the window: a label by itself is drawn on the palette's ground
    window = label.window()
    place = QtCore.QRect(label.mapTo(window, QtCore.QPoint(0, 0)), label.size())
    image = window.grab(place).toImage()
    ground = image.pixelColor(image.width() - 1, 0)
    far, best = -1, ground
    for x in range(image.width()):
        for y in range(image.height()):
            c = image.pixelColor(x, y)
            d = sum(abs(p - q) for p, q in zip(c.getRgb()[:3], ground.getRgb()[:3]))
            if d > far:
                far, best = d, c
    return best, ground


def inside(label):
    """The label, once all of it is inside its window: the overlay slides in"""
    window = label.window()
    place = QtCore.QRect(label.mapTo(window, QtCore.QPoint(0, 0)), label.size())
    return label if window.rect().contains(place) else None


def light(c):
    def part(v):
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * part(c.redF()) + 0.7152 * part(c.greenF()) + 0.0722 * part(c.blueF())


def contrast(a, b):
    a, b = sorted((light(a), light(b)))
    return (b + 0.05) / (a + 0.05)


def ink(label):
    return label.palette().color(label.foregroundRole())


def sketch_claims(where):
    import Sketcher

    doc = App.newDocument("SolverMessage")
    try:
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.LineSegment(App.Vector(1, 2, 0), App.Vector(5, 6, 0)))
        doc.recompute()
        Gui.ActiveDocument.setEdit(sketch)
        label = until(lambda: message("under_constrained"))
        if not check(where + ": the message of a line that is free is there", label):
            return
        settle(0.3)
        check(where + ": under constrained is not bold", not label.font().bold())
        c = ink(label)
        check(
            where + ": and is plain text",
            max(c.getRgb()[:3]) - min(c.getRgb()[:3]) < 30,
            c.name(),
        )
        for point, x in ((1, 3), (2, 7)):
            sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, point, x))
            sketch.addConstraint(Sketcher.Constraint("DistanceY", 0, point, x + 1))
        doc.recompute()
        label = until(lambda: message("fully_constrained"))
        if not check(where + ": the message of a fixed line is there", label):
            return
        settle(0.3)
        c = ink(label)
        drawn, ground = seen(label)
        check(
            where + ": fully constrained is green",
            c.green() > c.red() + 40 and c.green() > c.blue() + 40,
            c.name(),
        )
        check(where + ": and bold", label.font().bold())
        check(
            where + ": and drawn so",
            drawn.green() > drawn.red() + 30 and drawn.green() > drawn.blue() + 30,
            (drawn.name(), ground.name()),
        )
        label.window().grab().save(os.path.join(OUT, where.replace(" ", "-") + ".png"))
        sketch.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 9))
        sketch.solve()
        doc.recompute()
        label = until(lambda: message("conflicting_constraints"), 8)
        if check(where + ": the message of a conflict is there", label):
            settle(0.3)
            c = ink(label)
            check(
                where + ": a conflict is red",
                c.red() > c.green() + 40 and c.red() > c.blue() + 40,
                c.name(),
            )
    finally:
        Gui.ActiveDocument.resetEdit()
        settle(0.3)
        App.closeDocument(doc.Name)
        settle(0.3)


def assembly_claims(where):
    try:
        import UtilsAssembly  # noqa: F401
    except ImportError:
        note("INFO Assembly is not built")
        return
    Gui.activateWorkbench("AssemblyWorkbench")
    doc = App.newDocument("SolverBox")
    try:
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.newObject("Part::Box", "A")
        doc.recompute()
        settle(0.5)
        Gui.ActiveDocument.setEdit(asm)
        label = until(message)
        if not check(where + ": the assembly's solver box is there", label):
            return
        settle(0.5)
        until(lambda: inside(label))
        settle(0.2)
        drawn, ground = seen(label)
        check(
            where + ": its text reads on its ground",
            contrast(drawn, ground) >= 4.5,
            (drawn.name(), ground.name(), round(contrast(drawn, ground), 1)),
        )
        label.parentWidget().parentWidget().grab().save(
            os.path.join(OUT, "box-" + where.replace(" ", "-") + ".png")
        )
    finally:
        Gui.ActiveDocument.resetEdit()
        settle(0.3)
        App.closeDocument(doc.Name)
        settle(0.3)


def run():
    try:
        for look in ("Classic", "Light", "Dark"):
            Gui.applyTheme(look)
            settle(1.5)
            Gui.activateWorkbench("SketcherWorkbench")
            where = look if look == "Classic" else look + " in the overlay"
            sketch_claims(where)
            assembly_claims(where)
            if look != "Classic":
                Gui.runCommand("Std_DockOverlayAll")
                settle(1.5)
                sketch_claims(look + " docked")
                assembly_claims(look + " docked")
    except Exception:
        note("FAIL " + traceback.format_exc())
    note("DONE")
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
