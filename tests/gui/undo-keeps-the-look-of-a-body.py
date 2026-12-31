"""Undo and redo give a body and its features the look each had.

Register 1613. The look of a body is given to its tip, and a new tip's to the
body -- also while an undo put the recorded values back one by one, the tip
being another feature then: the colour undone went to the pad before, and a
pad with a colour of its own came back with the body's.

Claims, for a body worked on by a pad, a fillet, colours given to the body and
to the pad, and the tip moved back:
  - each undo gives every value of every view as it was before the step;
  - each redo as it was after it.
"""
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = App.ParamGet("User parameter:BaseApp/Preferences/View/Render")
DOCS = App.ParamGet("User parameter:BaseApp/Preferences/Document")
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + ("" if cond else " | " + str(detail)))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def plain(value):
    """A property's value as something to compare and print"""
    if hasattr(value, "DiffuseColor"):
        return [plain(getattr(value, n)) for n in
                ("AmbientColor", "DiffuseColor", "SpecularColor", "EmissiveColor",
                 "Shininess", "Transparency")]
    if isinstance(value, float):
        return round(value, 5)
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if hasattr(value, "Name") and hasattr(value, "TypeId"):
        return value.Name
    return value if isinstance(value, (bool, int, str, type(None))) else str(value)


def look(doc):
    """Every value of every view, and what the object says of being shown"""
    out = {}
    for obj in doc.Objects:
        view = obj.ViewObject
        values = {"the object's Visibility": obj.Visibility}
        for name in view.PropertiesList:
            # the size of an origin's axes and planes is worked out from what
            # is drawn, whose tessellation is not the same each time
            if name == "Proxy" or (name == "Size" and obj.TypeId in
                                   ("App::Origin", "App::Line", "App::Plane")):
                continue
            try:
                values[name] = plain(getattr(view, name))
            except NotImplementedError:
                pass    # a kind of value Python cannot ask for
        out[obj.Name] = values
    return out


def same(a, b):
    """Equal, colours to what a .FCStd keeps of them: a byte a component"""
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 1 / 255
    return a == b


def differences(want, got):
    """What is not as it was: of being shown, and of the rest"""
    shown, other = {}, {}
    for name in want:
        for prop in sorted(set(want[name]) | set(got.get(name, {}))):
            a, b = want[name].get(prop), got.get(name, {}).get(prop)
            if not same(a, b):
                where = shown if prop.endswith("Visibility") else other
                where["%s.%s" % (name, prop)] = "%s -> %s" % (str(a)[:60], str(b)[:60])
    return shown, other


def circle(body, name, x):
    sketch = body.newObject("Sketcher::SketchObject", name)
    sketch.addGeometry(Part.Circle(V(x, 5, 0), V(0, 0, 1), 2))
    return sketch


def make(path):
    doc = App.newDocument("Look")
    doc.UndoMode = 1
    for name in ("One", "Two", "Three"):
        body = doc.addObject("PartDesign::Body", name)
        if name != "Three":
            block = body.newObject("PartDesign::AdditiveBox", name + "Block")
            block.Length, block.Width, block.Height = 20, 10, 5
        circle(body, name + "First", 5)
        circle(body, name + "Second", 14)
        doc.recompute()
        if name != "Three":
            pad = body.newObject("PartDesign::Pad", name + "Pad")
            pad.Profile = doc.getObject(name + "First")
            pad.Length = 9
            doc.recompute()
            pad.Visibility = True
            for old in (name + "Block", name + "First"):
                doc.getObject(old).Visibility = False
    for name in ("Plain", "ToHide", "ToShow", "StaysHidden", "Untouched"):
        doc.addObject("Part::Box", name)
    doc.recompute()
    for name in ("ToShow", "StaysHidden"):
        doc.getObject(name).Visibility = False
    if not os.path.splitext(path)[1]:
        os.makedirs(path)
    doc.saveAs(path)
    settle(500)
    App.closeDocument(doc.Name)


def step(doc, name, change):
    doc.openTransaction(name)
    change()
    doc.recompute()
    doc.commitTransaction()
    settle(100)


def command(doc, body, name, pick):
    """A feature by its command and its panel's OK"""
    before = {o.Name for o in doc.Objects}
    Gui.ActiveDocument.ActiveView.setActiveObject("pdbody", doc.getObject(body))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, body, pick)
    settle(200)
    Gui.runCommand(name, 0)
    settle(1000)
    dialog = Gui.Control.activeTaskDialog()
    if dialog is not None:
        dialog.accept()
    settle(800)
    Gui.Selection.clearSelection()
    return [o.Name for o in doc.Objects if o.Name not in before]


def colour(obj, rgb, transparency, width):
    view = obj.ViewObject
    view.ShapeColor = rgb
    view.LineColor = (rgb[2], rgb[0], rgb[1])
    view.Transparency = transparency
    view.LineWidth = width


def ready(doc):
    """The views built and nothing more to come"""
    for _ in range(40):
        settle(250)
        if not Gui.getDocument(doc.Name).ActiveView is None and not doc.Restoring:
            break
    settle(1500)


def run():
    had = RENDER.GetBool("ProgressiveLoad", True)
    try:
        DOCS.SetInt("TransactionLog", 2)
        RENDER.SetBool("ProgressiveLoad", False)
        Gui.activateWorkbench("PartDesignWorkbench")
        settle(1000)
        path = os.path.join(OUT, "look.TStd")
        make(path)
        doc = App.openDocument(path)
        doc.UndoMode = 1
        ready(doc)
        steps = (
            ("a pad", lambda: command(doc, "One", "PartDesign_Pad", "OneSecond.")),
            ("the body's colour", lambda: step(
                doc, "1", lambda: colour(doc.One, (0.0, 1.0, 0.0), 40, 4.0))),
            ("the pad's colour", lambda: step(
                doc, "2", lambda: colour(doc.Pad, (1.0, 1.0, 0.0), 10, 3.0))),
            ("a fillet", lambda: command(doc, "Two", "PartDesign_Fillet", "TwoPad.Edge1")),
            ("the other body's colour", lambda: step(
                doc, "3", lambda: colour(doc.Two, (0.0, 1.0, 1.0), 30, 6.0))),
            ("the tip moved back", lambda: step(
                doc, "4", lambda: setattr(doc.One, "Tip", doc.OnePad))),
            ("the body's colour again", lambda: step(
                doc, "5", lambda: colour(doc.One, (1.0, 0.0, 1.0), 50, 2.0))),
        )
        states, counts = [look(doc)], [doc.UndoCount]
        for _what, change in steps:
            change()
            settle(300)
            states.append(look(doc))
            counts.append(doc.UndoCount)
        if not check("each is a step or more", all(a < b for a, b in zip(counts, counts[1:])),
                     (counts, doc.UndoNames)):
            return
        for i in reversed(range(len(steps))):
            while doc.UndoCount > counts[i]:
                doc.undo()
            settle(300)
            wrong = differences(states[i], look(doc))
            check("undone: " + steps[i][0], not any(wrong), wrong)
        for i, (what, _change) in enumerate(steps, 1):
            while doc.UndoCount < counts[i] and doc.RedoCount:
                doc.redo()
            settle(300)
            wrong = differences(states[i], look(doc))
            check("redone: " + what, not any(wrong), wrong)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        RENDER.SetBool("ProgressiveLoad", had)
        note("DONE")
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
