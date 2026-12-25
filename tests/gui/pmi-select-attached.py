"""A command goes from picked geometry to its annotations, and back (register 1156).

The user, 2026-12-25: "add a pmi command to select the pmi features attached to
the current selected geometry", in the place of a face lighting its annotations;
and "maybe using the same command for selecting the associated geometry from the
current selected pmi feature".

A PartDesign Body, a 40 x 20 x 10 box with a through hole: a flatness on its top,
datum A below, a position of the hole citing A, a length along an edge. Claims for PMI_SelectAttached:
  - it is on the PMI toolbar and in the PMI menu;
  - the top face selected: the flatness is, and nothing else;
  - the bottom face: datum A alone, not the position that cites it;
  - an edge: the length measured along it;
  - the top face, the hole and the edge together: all three, each once;
  - a face with nothing on it: what was selected stays;
  - the flatness selected: the top face is, on the part; the position: the hole;
    the length: its edge; run once more: the annotation again;
  - both kinds selected: the kind picked last decides;
  - no undo step comes of it;
  - not offered with nothing selected, nor with the Body.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = App.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def run():
    try:
        doc = App.newDocument("PMISelect")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        doc.recompute()
        import PMI

        pmi = PMI.getSet(body)
        doc.recompute()
        solid = body.SolidBodies[0]

        def edge_at(shape, point):
            for i, edge in enumerate(shape.Edges):
                if edge.distToShape(Part.Vertex(point))[0] < 1e-6:
                    return "Edge%d" % (i + 1)
            raise AssertionError("no edge at %s" % point)

        def add(kind, name, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for k, v in props.items():
                setattr(obj, k, v)
            return obj

        def feature(point, *kind):
            return PMI.feature(pmi, solid, [face_at(solid.Shape, point)], *kind)

        flat = add("GeometricTolerance", "Flatness", Characteristic="Flatness",
                   Feature=feature(V(5, 5, 10)), Value=0.05)
        datum = add("Datum", "DatumA", Letter="A", Feature=feature(V(5, 5, 0)))
        pos = add("GeometricTolerance", "Position", Characteristic="Position",
                  Feature=feature(V(23, 10, 5), "Axis"), Value=0.1, ZoneShape="Diameter",
                  DatumSystem=PMI.frame(pmi, ["A"]))
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump(40)
        Gui.ActiveDocument.ActiveView.viewIsometric()

        def pick(where, point):
            return "%s.%s" % (hole.Name, where(hole.Shape, point))

        rim = pick(edge_at, V(10, 0, 0))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, body.Name, rim)
        Gui.runCommand("PMI_Dimension")
        pump(40)
        if Gui.Control.activeDialog():
            for b in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
                ok = b.button(QtWidgets.QDialogButtonBox.Ok)
                if ok is not None and ok.isVisible():
                    ok.click()
        pump(20)
        lengths = doc.findObjects("PMI::Dimension")
        if not check("precondition: a length along an edge", len(lengths) == 1, len(lengths)):
            raise RuntimeError("no dimension")
        length = lengths[0]

        name = "PMI_SelectAttached"
        command = Gui.Command.get(name)
        if not check("the command is there", command is not None):
            raise RuntimeError("no command")
        actions = command.getAction()
        bars = [b for b in Gui.getMainWindow().findChildren(QtWidgets.QToolBar)
                if b.objectName() == "PMI" and any(a in b.actions() for a in actions)]
        check("it is on the PMI toolbar", len(bars) == 1, len(bars))
        menus = [m for m in Gui.getMainWindow().findChildren(QtWidgets.QMenu)
                 if m.title().replace("&", "") == "PMI" and any(a in m.actions() for a in actions)]
        check("it is in the PMI menu", menus, len(menus))
        check("it has an icon", not actions[0].icon().isNull())

        def picked(*subs):
            Gui.Selection.clearSelection()
            for sub in subs:
                if sub:
                    Gui.Selection.addSelection(doc.Name, body.Name, sub)
            pump(10)

        def leaves():
            # the annotation itself, by whichever way the tree names it
            res = []
            for s in Gui.Selection.getSelectionEx("", 0):
                for sub in s.SubElementNames or [""]:
                    obj = s.Object.getSubObject(sub, 1) if sub else s.Object
                    res.append(obj.Name)
            return sorted(res)

        def claim(what, subs, want):
            picked(*subs)
            ready = command.isActive()
            Gui.runCommand(name)
            pump(20)
            check(what, ready and leaves() == sorted(o.Name for o in want), (ready, leaves()))

        steps = doc.UndoCount
        top, bottom = pick(face_at, V(5, 5, 10)), pick(face_at, V(5, 5, 0))
        bore = pick(face_at, V(23, 10, 5))
        claim("the top face: its flatness", [top], [flat])
        claim("the bottom face: datum A, and not the position citing it", [bottom], [datum])
        claim("the edge: the length along it", [rim], [length])
        claim("three together: the annotation of each, once", [top, bore, rim], [flat, pos, length])

        def elements():
            # what is selected, by where it lies: names differ by feature
            res = []
            for s in Gui.Selection.getSelectionEx("", 0):
                res += [s.Object.getSubObject(sub) for sub in s.SubElementNames if sub]
            return [e for e in res if e is not None and not e.isNull()]

        for obj, kind, point in ((flat, "Face", V(5, 5, 10)), (pos, "Face", V(23, 10, 5)),
                                 (length, "Edge", V(10, 0, 0))):
            Gui.Selection.clearSelection()
            Gui.Selection.addSelection(obj)
            pump(10)
            ready = command.isActive()
            Gui.runCommand(name)
            pump(20)
            got = elements()
            check("%s selected: its geometry is" % obj.Name, ready and len(got) == 1
                  and got[0].ShapeType == kind
                  and got[0].distToShape(Part.Vertex(point))[0] < 1e-6,
                  (ready, [e.ShapeType for e in got]))
            Gui.runCommand(name)
            pump(20)
            check("%s: and once more, the annotation" % obj.Name, leaves() == [obj.Name], leaves())
        picked(bottom)
        Gui.Selection.addSelection(flat)
        pump(10)
        Gui.runCommand(name)
        pump(20)
        got = elements()
        check("a face and then the flatness selected: the flatness's face is",
              len(got) == 1 and got[0].distToShape(Part.Vertex(V(5, 5, 10)))[0] < 1e-6, len(got))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(flat)
        Gui.Selection.addSelection(doc.Name, body.Name, bottom)
        pump(10)
        Gui.runCommand(name)
        pump(20)
        check("the flatness and then a face selected: the face's annotation is",
              leaves() == [datum.Name], leaves())
        check("no undo step comes of it", doc.UndoCount == steps, (steps, doc.UndoCount))
        bare = pick(face_at, V(40, 5, 5))
        picked(bare)
        before = [(s.ObjectName, s.SubElementNames) for s in Gui.Selection.getSelectionEx("", 0)]
        Gui.runCommand(name)
        pump(20)
        after = [(s.ObjectName, s.SubElementNames) for s in Gui.Selection.getSelectionEx("", 0)]
        check("a face with nothing on it: it stays selected", before == after and before,
              (before, after))
        picked()
        check("not offered with nothing selected", not command.isActive())
        Gui.Selection.addSelection(body)
        pump(10)
        check("not offered with the Body selected", not command.isActive())
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    Gui.Selection.clearSelection()
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
