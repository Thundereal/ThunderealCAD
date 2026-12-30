# SPDX-License-Identifier: LGPL-2.1-or-later
"""A saved document with an IFC project opens in the window (register 1370).

The looks of an object have a group of their own, and NativeIFC took every group it does not
know for a property set of the IFC file. Claims, for an empty project, one with a wall and one
with storeys, saved as .FCStd and as .TStd:
  - it opens, with its objects;
  - a color of the wall set in the view, undone and done again is not in the IFC file;
  - the box that adds an IFC property offers the property sets of the wall, not its looks;
  - and no exception is in the report (register 1455).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LOOKS = ("ShapeColor", "Appearance", "Transparency", "MapFaceColor")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


exceptions = []


def hear(notifier, message, level):
    if "Traceback" in message or "Failed to recompute" in message:
        exceptions.append(message.strip()[-300:])


def settle(seconds=0.6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def add(doc, obj, parent):
    from nativeifc import ifc_tools

    doc.recompute()
    obj = ifc_tools.aggregate(obj, parent)
    doc.recompute()
    return obj


def looks_in(project, path):
    """The looks named in the IFC data, in memory and in the file saved"""
    from nativeifc import ifc_tools

    ifc_tools.save(project)
    with open(path) as f:
        texts = (ifc_tools.get_ifcfile(project).to_string(), f.read())
    return [name for name in LOOKS for text in texts if name in text]


def sets_offered(obj):
    """The property sets the box that adds an IFC property offers for this object"""
    from nativeifc import ifc_status

    offered = []

    def look():
        box = QtWidgets.QApplication.activeModalWidget()
        field = box.findChild(QtWidgets.QComboBox, "field_pset")
        offered.extend(field.itemText(i) for i in range(field.count()))
        box.reject()

    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj)
    QtCore.QTimer.singleShot(500, look)
    ifc_status.on_add_property()
    return offered


def model(kind, ending):
    import Arch
    from nativeifc import ifc_tools

    what = "%s, %s" % (kind, ending)
    path = os.path.join(OUT, kind + ending[1:] + ".ifc")
    ifc_tools.create_ifcfile().write(path)
    doc = FreeCAD.newDocument(kind)
    project = ifc_tools.create_document_object(doc, filename=path, strategy=2, silent=True)
    walls = []
    parents = [project]
    if kind == "Storeys":
        parents = [add(doc, Arch.makeFloor(name="Level%d" % i), project) for i in range(3)]
    if kind != "Empty":
        walls = [add(doc, Arch.makeWall(None, 1000, 200, 3000), p).Name for p in parents]
    ifc_tools.save(project)
    settle()
    name, count = project.Name, len(doc.Objects)
    file = os.path.join(OUT, kind + ending)
    doc.saveAs(file)
    settle()
    FreeCAD.closeDocument(doc.Name)

    note("opening " + what)
    doc = FreeCAD.openDocument(file)
    settle()
    project = doc.getObject(name)
    check("%s: opens with its objects" % what, len(doc.Objects) == count, len(doc.Objects))
    found = looks_in(project, path)
    check("%s: no looks in the IFC file" % what, found == [], found)
    if walls:
        view = doc.getObject(walls[0]).ViewObject
        doc.UndoMode = 1
        before = view.ShapeColor
        doc.openTransaction("color")
        view.ShapeColor = (1.0, 0.0, 0.0)
        doc.commitTransaction()
        settle()
        red = view.ShapeColor
        found = looks_in(project, path)
        doc.undo()
        settle()
        undone = view.ShapeColor
        found += looks_in(project, path)
        doc.redo()
        settle()
        found += looks_in(project, path)
        check("%s: a color set, undone, done again" % what,
              red != before and undone == before and view.ShapeColor == red,
              (before, red, undone, view.ShapeColor))
        check("%s: and it is not in the IFC file" % what, found == [], found)
        wall = doc.getObject(walls[0])
        wall.addProperty("App::PropertyInteger", "Bricks", "Counted")
        offered = sets_offered(wall)
        check("%s: the sets offered for a new property" % what,
              "Counted" in offered and not [s for s in offered if "Appearance" in s], offered)
    FreeCAD.closeDocument(doc.Name)
    settle()


def main():
    try:
        import ifcopenshell  # noqa: F401
    except ImportError:
        note("SKIP no ifcopenshell")
    else:
        FreeCAD.Console.AttachObserver(hear)
        try:
            for kind in ("Empty", "Wall", "Storeys"):
                for ending in (".FCStd", ".TStd"):
                    model(kind, ending)
            check("no exception in the report", not exceptions, exceptions[:2])
        except Exception:
            note("ABORT " + traceback.format_exc())
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, main)
