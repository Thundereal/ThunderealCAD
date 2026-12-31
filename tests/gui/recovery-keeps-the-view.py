"""A document recovered from a crash looks as it did when the program ended.

Register 1613. A feature made since the file was opened came back hidden: the
views of a file are built after its opening (View/Render/ProgressiveLoad), and
the recovery wrote what the log holds before they were there. The records of
the file came last and showed each old feature for a moment, on which its body
hid the new one; and a value of an old object's view, a colour changed since
the opening, had no view to go to and was dropped.

A file with three bodies and some boxes is opened and worked on: a pad and a
fillet made after others by their commands, the first pad of a body, objects
shown, hidden, coloured, new ones made. Its transient folder is copied as a
crash leaves it, and recovered.

Claims, for a .TStd, a .FCStd and a folder, each with the views built after the
opening and during it:
  - every object is shown or hidden as before the crash, its view and the
    object alike;
  - every other value of every view is as before;
  - the shapes are, and an undo takes back the last colour.
"""
import os
import shutil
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


def volumes(doc):
    return {o.Name: round(o.Shape.Volume, 4) for o in doc.Objects
            if hasattr(o, "Shape") and not o.Shape.isNull()}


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


def work(doc):
    """What the user did since the opening"""
    made = command(doc, "One", "PartDesign_Pad", "OneSecond.")
    made += command(doc, "Two", "PartDesign_Fillet", "TwoPad.Edge1")
    made += command(doc, "Three", "PartDesign_Pad", "ThreeFirst.")
    step(doc, "hide", lambda: setattr(doc.ToHide.ViewObject, "Visibility", False))
    step(doc, "show", lambda: setattr(doc.ToShow.ViewObject, "Visibility", True))
    step(doc, "new", lambda: doc.addObject("Part::Box", "New"))
    step(doc, "new hidden", lambda: doc.addObject("Part::Box", "NewHidden"))
    step(doc, "hide the new", lambda: setattr(doc.NewHidden.ViewObject, "Visibility", False))
    step(doc, "colour the new", lambda: colour(doc.New, (0.0, 0.0, 1.0), 20, 3.0))
    step(doc, "colour the body", lambda: colour(doc.One, (0.0, 1.0, 0.0), 40, 4.0))
    step(doc, "colour", lambda: colour(doc.Plain, (1.0, 0.0, 0.0), 60, 5.0))
    return made


def ready(doc):
    """The views built and nothing more to come

    A command is refused while a file is still being filled in, which on a busy
    machine takes longer than any fixed time: ask until twice in a row there is
    nothing left to build.
    """
    still = 0
    for _ in range(480):
        settle(250)
        busy = (Gui.getDocument(doc.Name).ActiveView is None or doc.Restoring
                or doc.LiveImport or Gui.isBuildingVisuals())
        still = 0 if busy else still + 1
        if still == 2:
            break
    settle(1500)


def one(tag, path, progressive):
    make(path)
    RENDER.SetBool("ProgressiveLoad", progressive)
    doc = App.openDocument(path)
    doc.UndoMode = 1
    ready(doc)
    made = work(doc)
    if not check(tag + "the pads and the fillet are made", len(made) == 3
                 and all(doc.getObject(n).isValid() for n in made), made):
        App.closeDocument(doc.Name)
        return
    settle(500)
    want, solid = look(doc), volumes(doc)
    note("INFO %sshown before: %s" % (tag, sorted(n for n, v in want.items() if v["Visibility"]
                                                  and "_" not in n and "Origin" not in n)))
    doc.getTransactionLog(0, 1)   # waits until all is written
    crashed = os.path.join(App.getUserCachePath(), "FreeCAD_Doc_look%s_abcdef_99999001"
                           % "".join(c for c in tag if c.isalnum()))
    os.makedirs(crashed)
    for sub in ("history", "blobs"):
        if os.path.isdir(os.path.join(doc.TransientDir, sub)):
            shutil.copytree(os.path.join(doc.TransientDir, sub), os.path.join(crashed, sub))
    App.closeDocument(doc.Name)
    settle(300)

    doc = App.recoverDocument(crashed)
    ready(doc)
    got = look(doc)
    check(tag + "the objects are those there were", sorted(got) == sorted(want),
          sorted(set(got) ^ set(want)))
    shown, other = differences(want, got)
    check(tag + "every object is shown or hidden as before", not shown, shown)
    check(tag + "every other value of every view is as before", not other, other)
    check(tag + "the shapes are as before", volumes(doc) == solid, volumes(doc))
    if doc.UndoNames[:1] == ["colour"]:
        doc.undo()
        settle(300)
        check(tag + "an undo takes the last colour back, and only it",
              doc.Plain.ViewObject.Transparency == 0 and doc.One.ViewObject.Transparency == 40,
              (doc.Plain.ViewObject.Transparency, doc.One.ViewObject.Transparency))
    else:
        check(tag + "the last step is the colour", False, doc.UndoNames[:3])
    App.closeDocument(doc.Name)
    settle(300)


def run():
    had = RENDER.GetBool("ProgressiveLoad", True)
    try:
        DOCS.SetInt("TransactionLog", 2)
        Gui.activateWorkbench("PartDesignWorkbench")
        settle(1000)
        for progressive in (True, False):
            for name in ("look.TStd", "look.FCStd", "look"):
                kind = os.path.splitext(name)[1] or "folder"
                when = "after" if progressive else "during"
                folder = os.path.join(OUT, when)
                os.makedirs(folder, exist_ok=True)
                one("%s, views built %s the opening: " % (kind, when),
                    os.path.join(folder, name), progressive)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        RENDER.SetBool("ProgressiveLoad", had)
        note("DONE")
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
