"""A file of another program comes in whole, whichever way the user opens it (register 1483).

A command's write to a document that is still being filled is refused
(App::Document::UserEditGuard). The import that a command asked for fills its document from inside
that command: its own writes were refused, and a STEP of three parts came in as none by File > Open
and as one by File > Import. By Python, with no command around it, all of it came. Claims:
  - each file has all its objects and its whole volume by File > Open and by File > Import, as it
    has by Gui.open() and Gui.insert(): STEP of one and of three parts, IGES, glTF, BREP, STL, OBJ,
    3MF, SVG, CSG, DXF, and IFC where ifcopenshell is there;
  - so by a recent file, by a drop on the window, by Part's own import command, and with two files
    chosen at once;
  - an import is one undo step, a file opened has none;
  - a command clicked while an import runs is refused, and takes nothing of the import along: one
    by the menu, and one by a command that has its own undo step open;
  - an import that stops by itself midway keeps what came and says so in a box; one that its user
    cancelled gets no box.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PREFERENCES = "User parameter:BaseApp/Preferences/"

HALVES = '''# Brings one box of two, then stops: by an error, or as if the user had cancelled
import FreeCAD
from FreeCAD import Base

def open(path):
    insert(path, FreeCAD.newDocument("Halves").Name)

def insert(path, name):
    FreeCAD.getDocument(name).addObject("Part::Box", "Half")
    if "cancelled" in path:
        raise Base.FreeCADAbort("cancelled")
    raise RuntimeError("the second half is missing")
'''


SLOW = '''# Brings four boxes, live as an IFC does, and lets the user click in between
import time
import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

def open(path):
    insert(path, FreeCAD.newDocument("Slow").Name)

def insert(path, name):
    doc = FreeCAD.getDocument(name)
    FreeCADGui.setLiveImport(doc, True)
    try:
        for i in range(4):
            doc.addObject("Part::Box", "Slow")
            QtCore.QTimer.singleShot(0, lambda: FreeCADGui.runCommand("Test_Click"))
            end = time.monotonic() + 0.3
            while time.monotonic() < end:
                QtWidgets.QApplication.processEvents()
                time.sleep(0.01)
    finally:
        FreeCADGui.setLiveImport(doc, False)
'''


class Click:
    """What a user clicks while a file comes in: a box, in a step of its own"""

    clicked = 0
    made = 0

    def GetResources(self):
        return {"MenuText": "Click (test)"}

    def Activated(self):
        Click.clicked += 1
        doc = FreeCAD.ActiveDocument
        doc.openTransaction("Clicked")
        doc.addObject("Part::Box", "Clicked")
        Click.made += 1
        doc.commitTransaction()


class InStep:
    """A workbench's command that imports a file inside its own undo step"""

    file = ""

    def GetResources(self):
        return {"MenuText": "Import in a step (test)"}

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        doc.openTransaction("Of a workbench")
        doc.addObject("Part::Box", "Before")
        FreeCADGui.insert(InStep.file, doc.Name)
        doc.addObject("Part::Box", "After")
        doc.commitTransaction()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def path(name):
    return os.path.join(OUT, name).replace("\\", "/")


def write(name, text):
    with open(path(name), "w", encoding="utf-8") as f:
        f.write(text)
    return path(name)


def close():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    pump(0.3)


def files():
    """{file: its path}, each made here"""
    import ImportGui
    import Mesh

    made = {}
    doc = FreeCAD.newDocument("Source")
    boxes = []
    for i in range(3):
        box = doc.addObject("Part::Box", "Box%d" % i)
        box.Placement.Base.x = 20 * i
        boxes.append(box)
    doc.recompute()
    pump(0.5)
    ImportGui.export(boxes[:1], path("one.step"))
    ImportGui.export(boxes, path("three.step"))
    ImportGui.export(boxes, path("three.iges"))
    ImportGui.export(boxes, path("three.glb"))
    Part.makeCompound([box.Shape for box in boxes]).exportBrep(path("three.brep"))
    for name in ("one.step", "three.step", "three.iges", "three.glb", "three.brep"):
        made[name] = path(name)
    for name in ("three.stl", "three.obj", "three.3mf"):
        Mesh.export(boxes, path(name))
        made[name] = path(name)
    rects = "".join('<rect x="%d" y="9" width="9" height="9" fill="#f00"/>' % x for x in (0, 20))
    head = '<svg xmlns="http://www.w3.org/2000/svg" width="90mm" height="90mm" viewBox="0 0 90 90">'
    made["two.svg"] = write("two.svg", head + rects + "</svg>")
    cube = "cube(size = [%d, 10, 10], center = false);"
    move = "multmatrix([[1,0,0,20],[0,1,0,0],[0,0,1,0],[0,0,0,1]]) { %s }"
    csg = "group() { %s %s }\n" % (cube % 10, move % (cube % 5))
    made["two.csg"] = write("two.csg", csg)
    records = ["0", "SECTION", "2", "ENTITIES"]
    for y in range(4):
        records += ["0", "LINE", "8", "0", "10", "0", "20", str(y), "30", "0"]
        records += ["11", "9", "21", str(y), "31", "0"]
    made["four.dxf"] = write("four.dxf", "\n".join(records + ["0", "ENDSEC", "0", "EOF"]) + "\n")
    try:
        from importers import exportIFC

        exportIFC.export(boxes, path("three.ifc"))
        if os.path.getsize(path("three.ifc")):
            made["three.ifc"] = path("three.ifc")
    except Exception as error:
        note("INFO no IFC here: %r" % error)
    close()
    return made


def by_command(command, *chosen, kind=""):
    """Runs a command; its file dialog, and the question which module is to read, are answered"""

    def look():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if isinstance(dialog, QtWidgets.QFileDialog):
            names = chosen[0] if len(chosen) == 1 else " ".join('"%s"' % f for f in chosen)
            if kind:
                dialog.selectNameFilter(kind)
            dialog.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(names)
            dialog.accept()
            return
        box = dialog.findChild(QtWidgets.QDialogButtonBox) if dialog else None
        if box is None:
            return
        for radio in dialog.findChildren(QtWidgets.QRadioButton):
            # the module Gui.open() takes
            if radio.objectName() == FreeCAD.getImportType(chosen[0].rsplit(".", 1)[1])[0]:
                radio.click()
        yes = box.button(box.StandardButton.Open) or box.button(box.StandardButton.Ok)
        if yes:
            QtTest.QTest.mouseClick(yes, QtCore.Qt.LeftButton)

    # a dialog this does not know must not hold the test
    begun = time.monotonic()

    def watch():
        look()
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is not None and time.monotonic() - begun > 40:
            note("FAIL an unknown dialog, closed: " + ascii(dialog.windowTitle()))
            dialog.reject()

    timer = QtCore.QTimer()
    timer.timeout.connect(watch)
    timer.start(200)
    if isinstance(command, str):
        FreeCADGui.runCommand(command)
    else:
        command()
    timer.stop()


def dropped(file):
    window = FreeCADGui.getMainWindow()
    data = QtCore.QMimeData()
    data.setUrls([QtCore.QUrl.fromLocalFile(file)])
    left, none = QtCore.Qt.LeftButton, QtCore.Qt.NoModifier
    enter = QtGui.QDragEnterEvent(QtCore.QPoint(5, 5), QtCore.Qt.CopyAction, data, left, none)
    QtWidgets.QApplication.sendEvent(window, enter)
    event = QtGui.QDropEvent(QtCore.QPointF(5, 5), QtCore.Qt.CopyAction, data, left, none)
    by_command(lambda: QtWidgets.QApplication.sendEvent(window, event), file)


def content():
    """(the objects that are not ours, their volume), over all documents"""
    count = 0
    volume = 0.0
    for doc in FreeCAD.listDocuments().values():
        for obj in doc.Objects:
            if obj.Name == "Mine":
                continue
            count += 1
            shape = getattr(obj, "Shape", None)
            if shape is not None and not shape.isNull() and not obj.InList:
                volume += shape.Volume
            mesh = getattr(obj, "Mesh", None)
            if mesh is not None:
                volume += mesh.Volume
    return count, round(volume)


def ours():
    doc = FreeCAD.newDocument("Ours")
    doc.UndoMode = 1
    doc.addObject("Part::Sphere", "Mine")
    doc.recompute()
    pump(0.3)
    doc.clearUndos()
    return doc


def tried(what, wanted, act):
    """Whether what came in by act() is as much as by Python"""
    act()
    pump(1.0)
    got = content()
    check(what, got == wanted, got if got == wanted else (got, "by Python", wanted))


def main():
    FreeCAD.ParamGet(PREFERENCES + "Dialog").SetBool("DontUseNativeDialog", True)
    FreeCAD.ParamGet(PREFERENCES + "Mod/Draft").SetBool("dxfShowDialog", False)
    FreeCAD.ParamGet(PREFERENCES + "Mod/Arch").SetBool("ifcShowDialog", False)
    made = files()
    if os.environ.get("ONLY"):
        made = {n: f for n, f in made.items() if n in os.environ["ONLY"]}
    volumes = {"one.step": 1000, "three.step": 3000, "three.glb": 3000, "two.csg": 1500}
    for name, file in made.items():
        by_command(lambda: FreeCADGui.open(file))
        pump(1.0)
        opened = content()
        close()
        doc = ours()
        by_command(lambda: FreeCADGui.insert(file, doc.Name))
        pump(1.0)
        imported = content()
        close()
        check(name + ": there by Python", opened[0] and imported[0], (opened, imported))
        if name in volumes:
            check(name + ": its volume", opened[1] == imported[1] == volumes[name], opened)

        # an SVG may be read by more than one module, and its dialog has them in another order
        if name.endswith(".svg"):
            by_command("Std_Open", file)
            pump(1.0)
            opened = imported = content()
            close()
        tried(name + " by File > Open", opened, lambda: by_command("Std_Open", file))
        steps = [doc.UndoCount for doc in FreeCAD.listDocuments().values()]
        check(name + " opened: no undo step", not any(steps), steps)
        close()
        doc = ours()
        tried(name + " by File > Import", imported, lambda: by_command("Std_Import", file))
        check(name + " imported: one undo step", doc.UndoCount == 1, doc.UndoNames)
        close()

    file = made["three.step"]
    by_command(lambda: FreeCADGui.open(file))
    pump(1.0)
    wanted = content()
    close()
    tried("a recent file", wanted, lambda: FreeCADGui.runCommand("Std_RecentFiles", 0))
    close()
    tried("a file dropped, no document open", wanted, lambda: dropped(file))
    close()
    ours()
    tried("a file dropped, into ours", wanted, lambda: dropped(file))
    close()
    ours()
    colors = "STEP with colors (*.stp *.step)"
    tried("by Part's import", wanted, lambda: by_command("Part_Import", file, kind=colors))
    close()
    ours()
    two = (wanted[0] + 1, wanted[1] + 1000)
    tried("two at once", two, lambda: by_command("Std_Import", file, made["one.step"]))
    close()

    folder = os.path.join(OUT, "modules")
    os.makedirs(folder, exist_ok=True)
    for name, text in (("halves", HALVES), ("slowly", SLOW)):
        with open(os.path.join(folder, name + ".py"), "w", encoding="utf-8") as f:
            f.write(text)
        FreeCAD.addImportType("Test (*.%s)" % name, name)
    sys.path.insert(0, folder)

    FreeCADGui.addCommand("Test_Click", Click())
    FreeCADGui.addCommand("Test_InStep", InStep())
    file = InStep.file = write("four.slowly", "four\n")
    ways = {
        "File > Open": (4, lambda: by_command("Std_Open", file)),
        "File > Import": (4, lambda: by_command("Std_Import", file)),
        "a command with a step of its own": (6, lambda: by_command("Test_InStep")),
    }
    for way, (count, act) in ways.items():
        doc = None if way == "File > Open" else ours()
        Click.clicked = Click.made = 0
        act()
        pump(1.0)
        note("INFO clicked %d times by %s" % (Click.clicked, way))
        check("clicks during " + way + ": refused", Click.clicked and not Click.made, Click.made)
        there = [obj.Name for d in FreeCAD.listDocuments().values() for obj in d.Objects]
        there = [name for name in there if name != "Mine"]
        check("clicks during " + way + ": all is there", len(there) == count, there)
        if doc:
            steps = doc.UndoNames
            step = ["Import" if way == "File > Import" else "Of a workbench"]
            check("clicks during " + way + ": its own undo step alone", steps == step, steps)
            check("clicks during " + way + ": ours is there", doc.getObject("Mine") is not None)
        close()
    for name, says in (("broken.halves", True), ("cancelled.halves", False)):
        file = write(name, "one\n")
        for command in ("Std_Open", "Std_Import"):
            if command == "Std_Import":
                ours()
            met = []

            def look():
                for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMessageBox):
                    if box.isVisible():
                        met.append(box.text() + " / " + box.informativeText())
                        box.accept()

            by_command(command, file)
            pump(0.3)
            look()
            what = "%s by %s" % (name, command)
            check(what + ": the half is kept", content()[0] == 1, content())
            if says:
                told = len(met) == 1 and "second half" in met[0]
                check(what + ": a box says it is a part", told, met)
            else:
                check(what + ": no box", not met, met)
            close()


def run():
    try:
        main()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    note("DONE")
    os._exit(0)


QtCore.QTimer.singleShot(1500, run)
