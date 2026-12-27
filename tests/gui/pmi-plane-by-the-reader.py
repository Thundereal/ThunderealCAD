"""A dimension just made is read from where the user looks (register 1273).

The user, 2026-12-28, of a dimension on the front top edge of a box, made in a PMI view
that looks from the right front above: "Even with the original PMI view direction, the
auto-picked plane of the dimension is still not that good, is it?" It lay in the first
of the planes that suited its edge, the top's, wherever one looked from, and from behind
its value was on the far side.

A Body, a 40 x 20 x 10 box, edges measured with the command. Claims:
  - from the right front above, the front facing more than the top, it lies in the front;
    from the left behind the length and the height face the back;
  - turned to elsewhere and recomputed it stays;
  - made with a PMI view active it goes by that view, not by the 3D view turned since;
  - in its panel, Automatic chosen again and another edge picked go by the present view,
    and one Undo has the plane before back;
  - on a part that stands turned it goes by the part's own planes;
  - on a plain shape that itself stands turned, with a PMI view active, it goes by that
    view (register 1283: by it less the shape's own turn, its plane was seen from the edge).
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "pmi-reattach.py"), encoding="utf-8").read()
# the helpers of the test of Pick: the panel, its buttons, the pointer
exec(compile(_src[: _src.index("def run():")], "pmi-reattach.py", "exec"))

THEIRS, BEHIND = V(0.567, -0.616, 0.547), V(-0.567, 0.616, 0.547)
FRONT_TOP, BACK_TOP, BACK_HEIGHT = V(20, 0, 10), V(20, 20, 10), V(40, 20, 5)


def look(out):
    """The 3D view turned: `out` is the way to the reader, z is up"""
    z = App.Vector(out).normalize()
    up = V(0, 0, 1) - z * z.z
    up.normalize()
    view = Gui.ActiveDocument.ActiveView
    view.setCameraOrientation(App.Rotation(up.cross(z), up, z, "ZYX"))
    Gui.SendMsgToActiveView("ViewFit")
    settle(0.3)


def pick_edge(doc, body, box, middle):
    names = ["Edge%d" % (i + 1) for i, e in enumerate(box.Shape.Edges)
             if (e.CenterOfMass - middle).Length < 1e-6]
    Gui.Selection.clearSelection()
    # as a click has it: from the container it is in down
    holder = body.getParentGeoFeatureGroup()
    way = "%s.%s" % (box.Name, names[0]) if box != body else names[0]
    Gui.Selection.addSelection(doc.Name, holder.Name if holder else body.Name,
                               "%s.%s" % (body.Name, way) if holder else way)
    pump(5)


def make(doc, body, box, middle):
    pick_edge(doc, body, box, middle)
    Gui.runCommand("PMI_Dimension")
    pump(20)
    dim = newest(doc, "PMI::Dimension")
    if panel() is not None:
        press(QtWidgets.QDialogButtonBox.Ok)
    Gui.Selection.clearSelection()
    pump(10)
    return dim


def faces(dim):
    """Which way it is read from, in the part's coordinates"""
    z = dim.Plane.Rotation.multVec(V(0, 0, 1))
    return tuple(int(round(c)) for c in z)


def reader(dim):
    """The way to who it was placed for"""
    return getattr(dim, "Reader", V(0, 0, 0))


def part(name):
    doc = App.newDocument(name)
    doc.UndoMode = 1
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    Gui.ActiveDocument.ActiveView.setCameraType("Orthographic")
    pump(30)
    return doc, body, box


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc, body, box = part("PMIReader")
        view = Gui.ActiveDocument.ActiveView

        look(THEIRS)
        first = make(doc, body, box, FRONT_TOP)
        check("from the right front above it lies in the front", faces(first) == (0, -1, 0),
              (faces(first), reader(first)))
        look(BEHIND)
        length, height = make(doc, body, box, BACK_TOP), make(doc, body, box, BACK_HEIGHT)
        check("from the left behind they face the back",
              faces(length) == (0, 1, 0) and faces(height) == (0, 1, 0),
              (faces(length), faces(height), reader(length)))
        look(V(0.2, -0.3, 0.9))
        box.Length = 50
        for o in (first, length, height):
            o.touch()
        doc.recompute()
        box.Length = 40
        doc.recompute()
        check("the view turned and the part changed, all stay",
              [faces(o) for o in (first, length, height)] == [(0, -1, 0), (0, 1, 0), (0, 1, 0)],
              [faces(o) for o in (first, length, height)])

        # ---- a PMI view active ----
        look(THEIRS)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(body)
        Gui.runCommand("PMI_View")
        pump(20)
        aslant = newest(doc, "PMI::View")
        look(V(0.2, -0.3, 0.9))
        view.setActiveObject("pmiview", aslant)
        settle(0.5)
        look(V(0.2, -0.3, 0.9))
        inside = make(doc, body, box, FRONT_TOP)
        check("made in a PMI view it goes by that, not by the 3D view turned since",
              aslant in inside.Views and faces(inside) == (0, -1, 0),
              ([o.Name for o in inside.Views], faces(inside), reader(inside)))
        view.setActiveObject("pmiview", None)
        settle(0.3)

        # ---- in the panel ----
        look(V(0.2, -0.3, 0.9))
        double_click_object(first)
        plane = field(QtWidgets.QComboBox, "plane")
        plane.activated.emit(plane.findData("Auto"))
        settle(0.3)
        check("Automatic chosen again goes by the present view", faces(first) == (0, 0, 1),
              (faces(first), reader(first)))
        press(QtWidgets.QDialogButtonBox.Ok)
        look(BEHIND)
        double_click_object(first)
        steps = doc.UndoCount
        pick_button(0).click()
        pump(20)
        pick_edge(doc, body, box, BACK_HEIGHT)
        settle(0.3)
        check("another edge picked too", faces(first) == (0, 1, 0) and near(first.Nominal.Value, 10),
              (faces(first), first.Nominal))
        press(QtWidgets.QDialogButtonBox.Ok)
        doc.undo()
        settle(0.3)
        doc.recompute()
        check("one Undo has the plane before back",
              faces(first) == (0, 0, 1) and near(first.Nominal.Value, 40)
              and reader(first).z > 0.8, (faces(first), first.Nominal, reader(first)))
        Gui.getDocument(doc.Name).resetEdit()
        App.closeDocument(doc.Name)
        settle(0.3)

        # ---- a part that stands turned: by a quarter, its front is the right ----
        doc, body, box = part("PMIReaderTurned")
        holder = doc.addObject("App::Part", "Holder")
        holder.addObject(body)
        holder.Placement = App.Placement(V(5, 5, 0), App.Rotation(V(0, 0, 1), 90))
        doc.recompute()
        look(V(0.75, -0.35, 0.56))
        there = make(doc, body, box, FRONT_TOP)
        check("on a part turned in another it goes by the part's own planes",
              faces(there) == (0, -1, 0) and reader(there).y < -0.6,
              (faces(there), reader(there)))
        App.closeDocument(doc.Name)
        settle(0.3)

        # ---- a plain shape that itself stands turned, in a PMI view ----
        doc = App.newDocument("PMIReaderPlain")
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Plain")
        box.Length, box.Width, box.Height = 40, 20, 10
        box.Placement = App.Placement(V(5, 5, 0), App.Rotation(V(0, 0, 1), 90))
        doc.recompute()
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        look(V(0.75, -0.35, 0.56))
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(box)
        Gui.runCommand("PMI_View")
        pump(20)
        aslant = newest(doc, "PMI::View")
        view.setActiveObject("pmiview", aslant)
        settle(0.5)
        look(V(-0.3, 0.2, 0.9))
        there = make(doc, box, box, box.Placement.multVec(FRONT_TOP))
        check("on a plain shape that stands turned it goes by the PMI view",
              aslant in there.Views and faces(there) == (1, 0, 0) and reader(there).x > 0.6,
              ([o.Name for o in there.Views], faces(there), reader(there)))
        App.closeDocument(doc.Name)
        settle(0.3)
        check("nothing was reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for left in list(App.listDocuments()):
            Gui.getDocument(left).resetEdit()
            App.closeDocument(left)
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
