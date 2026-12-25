"""An edit that an edit begun in another 3D view ends (register 1123).

One edit per view (View/PerViewEdit). An assembly's edit runs alone in its
document, so it ends the one of another 3D view. Claims, for a Part Design box
with a length changed in its panel, a sketch with a line drawn, and a
thickness, each in edit in the first 3D view when the assembly is put in edit
in the second:
  - the first edit is over and its panel gone, in both views;
  - what was changed is kept, and one undo takes it back;
  - the assembly is in edit.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
V = FreeCAD.Vector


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
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def boxes():
    """The button boxes of the task panels there are, seen or not"""
    return [b for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)
            if b.button(QtWidgets.QDialogButtonBox.Ok) or b.button(QtWidgets.QDialogButtonBox.Close)]


def design_box(doc):
    body = doc.addObject("PartDesign::Body", "Body")
    b = body.newObject("PartDesign::AdditiveBox", "Box")
    return b, "Length", 10, 17


def thickness(doc):
    b = doc.addObject("Part::Box", "Block")
    doc.recompute()
    t = doc.addObject("Part::Thickness", "Thickness")
    t.Faces = (b, ["Face6"])
    t.Value = 1
    return t, "Value", 1, 2


def sketch(doc):
    s = doc.addObject("Sketcher::SketchObject", "Sketch")
    s.addGeometry(Part.LineSegment(V(0, 0, 0), V(9, 0, 0)), False)
    return s, None, 1, 2


def one(name, make):
    doc = FreeCAD.newDocument("Two" + name.replace(" ", ""))
    doc.UndoMode = 1
    try:
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.Type = "Assembly"
        obj, prop, was, new = make(doc)
        doc.recompute()
        doc.clearUndos()
        gdoc = FreeCADGui.getDocument(doc.Name)
        settle(0.4)
        FreeCADGui.runCommand("Std_ViewCreate", 0)
        settle(0.6)
        views = gdoc.mdiViewsOfType("Gui::View3DInventor")
        main = FreeCADGui.getMainWindow()

        def value():
            got = getattr(obj, prop) if prop else len(obj.Geometry)
            return getattr(got, "Value", got)

        main.setActiveWindow(views[0])
        settle(0.4)
        gdoc.setEdit(obj, 0)
        settle(0.8)
        doc.openTransaction("a change in the panel")
        if prop:
            setattr(obj, prop, new)
        else:
            obj.addGeometry(Part.LineSegment(V(0, 5, 0), V(9, 6, 0)), False)
        doc.commitTransaction()
        doc.recompute()
        settle(0.3)
        n = len(boxes())
        main.setActiveWindow(views[1])
        settle(0.4)
        gdoc.setEdit(asm, 0)
        settle(1)
        vp = gdoc.getInEdit()
        check("%s: the assembly is in edit, the other over and its panel gone" % name,
              vp is not None and vp.TypeId == "AssemblyGui::ViewProviderAssembly"
              and n > 0 and len(boxes()) == n - 1, (vp and vp.TypeId, n, len(boxes())))
        check("%s: what was changed is kept" % name, value() == new, value())
        gdoc.resetEdit()
        settle(0.5)
        doc.undo()
        doc.recompute()
        settle(0.3)
        check("%s: one undo takes it back" % name, value() == was,
              (value(), doc.UndoCount, doc.UndoNames))
    finally:
        FreeCADGui.getDocument(doc.Name).resetEdit()
        FreeCAD.closeDocument(doc.Name)
        settle(0.4)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        VIEW.SetBool("PerViewEdit", True)
        import AssemblyApp  # noqa: F401
        import AssemblyGui  # noqa: F401
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        for name, make in (("design box", design_box), ("thickness", thickness),
                           ("sketch", sketch)):
            one(name, make)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        VIEW.RemBool("PerViewEdit")
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
