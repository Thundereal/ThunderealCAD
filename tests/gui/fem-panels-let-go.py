"""What a FEM panel holds is given back however the panel goes, and the panels of
constraints open on a mesh that has no shape (registers 1159 and 1158).

A FEM edit ended as such closes its panel without OK and without Cancel,
which alone took the panel's selection observer off -- and, of the advanced
mesh refinement, its document observer. Every later pick was then handed to a
panel that is gone, and the part shown for the panel stayed shown.

Eight constraint panels asked the mesh of the analysis for the shape it was
made from. One read from a file has none: the panel did not open, with an error
in the report view.

Claims, for each panel that picks geometry, with "Add" pressed in each of its
lists, ended by OK, Cancel, the edit's end, Control.closeDialog() and the
closing of the document:
  - no observer of the panel's is left;
  - the part, shown for the panel in place of the mesh, is as visible as before;
for the eight that show the part in place of the mesh, opened as a user does it,
by the command or by a double click in the tree, the mesh shown and the part not:
  - Cancel leaves both as they were; OK and the edit's end leave the part hidden;
  - undone, both are as they were, and redone as after the edit;
and for the eight on a mesh without a shape:
  - the panel opens and says that there is no shape to select on;
  - on a mesh made from a shape it does not say so.

GT_ONLY names the parts to run: go, shown, shapeless.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = [s for s in os.environ.get("GT_ONLY", "").split(",") if s]
WAYS = ("OK", "Cancel", "the edit's end", "closeDialog()", "closing the document")
NEW_MESH = ("Region", "BoundaryLayer", "Distance", "Manipulate", "Advanced")
NEW_MESH += ("Group", "TransfiniteCurve", "TransfiniteSurface", "TransfiniteVolume")
ON_SHAPE = ("BodyHeatSource", "CurrentDensity", "ElectricChargeDensity", "Electromagnetic")
ON_SHAPE += ("FlowVelocity", "InitialFlowVelocity", "InitialPressure", "Magnetization")
PANELS = ["makeConstraint" + n for n in ON_SHAPE]
PANELS += ["makeConstraint" + n for n in ("Centrif", "SectionPrint", "Tie")]
PANELS += ["makeElement" + n for n in ("Fluid1D", "Geometry1D", "Geometry2D")]
PANELS += ["makeMaterialSolid"] + ["makeMesh" + n for n in NEW_MESH]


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


class Observers:
    """Who is on the lists of observers, told by the two calls that change them"""

    def __init__(self):
        self.held = []
        self.watch(FreeCADGui.Selection, "addObserver", "removeObserver")
        self.watch(FreeCAD, "addDocumentObserver", "removeDocumentObserver")

    def watch(self, where, add, remove):
        really_add, really_remove = getattr(where, add), getattr(where, remove)

        def added(observer, *args):
            self.held.append(observer)
            return really_add(observer, *args)

        def removed(observer, *args):
            self.held = [o for o in self.held if o is not observer]
            return really_remove(observer, *args)

        setattr(where, add, added)
        setattr(where, remove, removed)

    def names(self):
        # the preview's log panel has one that goes with its document
        names = [type(o).__name__ for o in self.held]
        return [n for n in names if n != "_CloseObserver"]


def scene(shape):
    """An analysis with a part, and a mesh made from it or, without a shape, a plain one"""
    import ObjectsFem

    doc = FreeCAD.newDocument("FemLetGo")
    part = doc.addObject("Part::Box", "Block")
    analysis = ObjectsFem.makeAnalysis(doc, "Analysis")
    if shape:
        mesh = ObjectsFem.makeMeshGmsh(doc, "Mesh")
        mesh.Shape = part
    else:
        mesh = doc.addObject("Fem::FemMeshObject", "Mesh")
    analysis.addObject(mesh)
    doc.recompute()
    mesh.ViewObject.Visibility = True
    part.ViewObject.Visibility = False
    return doc, analysis, mesh, part


def make(doc, analysis, mesh, maker):
    import ObjectsFem

    args = [mesh] if maker.startswith("makeMesh") else []
    if maker == "makeElementGeometry1D":
        obj = ObjectsFem.makeElementGeometry1D(doc)
    else:
        obj = getattr(ObjectsFem, maker)(doc, *args)
    if not args:
        analysis.addObject(obj)
    doc.recompute()
    return obj


def lists():
    """The panel's lists of geometry"""
    from femguiutils.selection_widgets import GeometryElementsSelection

    main = FreeCADGui.getMainWindow()
    return [
        w
        for w in main.findChildren(QtWidgets.QWidget)
        if isinstance(w, GeometryElementsSelection) and w.isVisible()
    ]


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(which)
        if button is not None and button.isVisible():
            button.click()
            return True
    return False


def answer_boxes():
    """A panel's own question about too few references: gone on with"""
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        button = box.button(QtWidgets.QMessageBox.Ignore) or box.buttons()[0]
        button.click()


def end(way, doc):
    if way == "OK":
        press(QtWidgets.QDialogButtonBox.Ok)
    elif way == "Cancel":
        press(QtWidgets.QDialogButtonBox.Cancel)
    elif way == "the edit's end":
        FreeCADGui.getDocument(doc.Name).resetEdit()
    elif way == "closeDialog()":
        FreeCADGui.Control.closeDialog()
    else:
        FreeCAD.closeDocument(doc.Name)
    settle(0.2)


def however_it_goes():
    observers = Observers()
    for maker in PANELS:
        for way in WAYS:
            name = "%s, %s" % (maker[4:], way)
            doc, analysis, mesh, part = scene(True)
            obj = make(doc, analysis, mesh, maker)
            before = observers.names()
            seen = part.ViewObject.Visibility
            FreeCADGui.getDocument(doc.Name).setEdit(obj.Name)
            settle(0.1)
            found = lists()
            for each in found:
                each.add_references()
            if not check(name + ": picks geometry", found, len(found)):
                close("FemLetGo")
                continue
            note("INFO now " + name)
            end(way, doc)
            check(name + ": no panel is left", not FreeCADGui.Control.activeDialog())
            left = observers.names()[len(before) :]
            check(name + ": no observer is left", not left, left)
            if way != WAYS[4]:
                # not the mesh: every edit of FEM's hides the meshes, for good
                now = part.ViewObject.Visibility
                check(name + ": the part is seen as before", now == seen, now)
            # what was left is not this panel's when the next is asked
            for observer in list(observers.held):
                if type(observer).__name__ == "FemSelectionObserver":
                    FreeCADGui.Selection.removeObserver(observer)
                elif type(observer).__name__ == "_TaskPanel":
                    FreeCAD.removeDocumentObserver(observer)
            close("FemLetGo")


def double_click(obj):
    """On the object's row in the tree"""
    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        found = tree.findItems(obj.Label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0)
        if not tree.isVisible() or not found:
            continue
        tree.scrollToItem(found[0])
        settle(0.2)
        at = tree.visualItemRect(found[0]).center()
        for kind in (
            QtCore.QEvent.MouseButtonPress,
            QtCore.QEvent.MouseButtonRelease,
            QtCore.QEvent.MouseButtonDblClick,
            QtCore.QEvent.MouseButtonRelease,
        ):
            event = QtGui.QMouseEvent(
                kind,
                QtCore.QPointF(at),
                QtCore.QPointF(tree.viewport().mapToGlobal(at)),
                QtCore.Qt.LeftButton,
                QtCore.Qt.LeftButton,
                QtCore.Qt.NoModifier,
            )
            QtWidgets.QApplication.sendEvent(tree.viewport(), event)
        return


def what_is_shown():
    """The mesh and the part, in the step of the command or of the double click"""
    import FemGui

    first = (True, False)
    cases = [(n, "command", way) for n in ON_SHAPE for way in ("OK", "Cancel", "the edit's end")]
    cases += [("InitialPressure", "double click", way) for way in ("OK", "Cancel", "the edit's end")]
    for panel, opened, way in cases:
        name = "%s by its %s, %s" % (panel, opened, way)
        doc, analysis, mesh, part = scene(True)
        doc.UndoMode = 1
        FemGui.setActiveAnalysis(analysis)
        if opened == "double click":
            obj = make(doc, analysis, mesh, "makeConstraint" + panel)
            settle(0.3)
        doc.clearUndos()

        def shown():
            return (mesh.ViewObject.Visibility, part.ViewObject.Visibility)

        check(name + ": the mesh is shown first, not the part", shown() == first, shown())
        if opened == "double click":
            double_click(obj)
        else:
            FreeCADGui.runCommand("FEM_Constraint" + panel, 0)
        settle(0.3)
        if not check(name + ": the panel shows the part", shown() == (False, True), shown()):
            close("FemLetGo")
            continue
        end(way, doc)
        after = shown()
        if way == "Cancel":
            check(name + ": both are as they were", after == first, after)
        else:
            check(name + ": the part is hidden again", not after[1], after)
            doc.undo()
            check(name + ": undone, both are as they were", shown() == first, shown())
            doc.redo()
            check(name + ": redone, both are as after it", shown() == after, shown())
        close("FemLetGo")


def without_a_shape():
    for maker in ["makeConstraint" + n for n in ON_SHAPE]:
        for shape in (False, True):
            name = "%s, a mesh %s a shape" % (maker[4:], "with" if shape else "without")
            doc, analysis, mesh, _part = scene(shape)
            obj = make(doc, analysis, mesh, maker)
            try:
                FreeCADGui.getDocument(doc.Name).setEdit(obj.Name)
            except Exception as err:
                note("INFO %s: %s" % (name, err))
            settle(0.1)
            if check(name + ": the panel opens", len(lists()) == 1):
                label = lists()[0].findChild(QtWidgets.QLabel, "lb_no_shape")
                said = label is not None and label.isVisible() and bool(label.text())
                check(name + ": it %s" % ("says nothing" if shape else "says so"), said != shape)
                check(name + ": Cancel closes it", press(QtWidgets.QDialogButtonBox.Cancel))
            close(doc.Name)


def close(name):
    if name in FreeCAD.listDocuments():
        FreeCADGui.getDocument(name).resetEdit()
        FreeCADGui.Control.closeDialog()
        FreeCAD.closeDocument(name)
    settle(0.05)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer_boxes)
    timer.start(100)
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("FemWorkbench")
        settle(1)
        parts = (("shapeless", without_a_shape), ("shown", what_is_shown), ("go", however_it_goes))
        for name, part in parts:
            if ONLY and name not in ONLY:
                continue
            try:
                part()
            except Exception:
                check(name + ": ran to its end", False, traceback.format_exc())
                for doc in list(FreeCAD.listDocuments()):
                    close(doc)
        check("all parts done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        timer.stop()
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
