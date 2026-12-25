"""A 3D dimension picked onto an edge that goes another way turns with it (register 1142).

The user, 2026-12-25: "re-picking a pmi dimension does not reset dimension
style. for example, for a dimention on one of the box edge, if picking another
edge that is perpendicular to that original one, the dimension does not change
its orientation, the old doulbe arrow become a single one".

A Body, a 40 x 20 x 10 box, the length of its top edge along x, by the panel:
its Pick pressed, the edge along y selected. Claims, for a dimension placed by
the program, for one moved by hand, and for the second one on an edge whose
first was moved by hand:
  - it measures the new edge, lies along it, and is drawn between its two ends;
  - Automatic is on; the deviations, the decimals and the text height stay;
  - one Undo puts the edge, the direction and the place back.
And moved by hand, then picked onto the parallel edge: it stays where it was put.
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "pmi-reattach.py"), encoding="utf-8").read()
# the helpers of the test of Pick: the panel, its buttons, the pointer
exec(compile(_src[: _src.index("def run():")], "pmi-reattach.py", "exec"))

ALONG_X, ALONG_Y, PARALLEL = V(20, 0, 10), V(40, 10, 10), V(20, 20, 10)


def pick_edge(doc, body, box, middle):
    names = ["Edge%d" % (i + 1) for i, e in enumerate(box.Shape.Edges)
             if (e.valueAt((e.FirstParameter + e.LastParameter) / 2) - middle).Length < 1e-6]
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (box.Name, names[0]))
    pump(5)


def make(doc, body, box):
    pick_edge(doc, body, box, ALONG_X)
    Gui.runCommand("PMI_Dimension")
    pump(20)
    dim = newest(doc, "PMI::Dimension")
    if panel() is not None:
        press(QtWidgets.QDialogButtonBox.Ok)
    dim.Upper, dim.Lower = 0.2, -0.1
    dim.DecimalPlaces = 1
    dim.TextHeight = 3
    doc.recompute()
    return dim


def direction(dim):
    x = dim.Plane.Rotation.multVec(V(1, 0, 0))
    return tuple(abs(round(c, 3)) for c in x)


def repick(doc, body, box, dim, middle):
    Gui.Selection.clearSelection()
    double_click_object(dim)
    pick_button(0).click()
    pump(20)
    pick_edge(doc, body, box, middle)
    settle(0.3)


def turned(name, doc, body, box, dim):
    place = dim.Plane
    steps = doc.UndoCount
    auto = dim.AutoPlace
    repick(doc, body, box, dim, ALONG_Y)
    bb = dim.Presentation.BoundBox
    check("%s: it measures the new edge and lies along it" % name,
          near(dim.Nominal.Value, 20) and direction(dim) == (0, 1, 0),
          (dim.Nominal, direction(dim)))
    check("%s: it is drawn between the edge's two ends" % name,
          bb.YMin < 0.5 and bb.YMax > 19.5, (bb.YMin, bb.YMax))
    check("%s: Automatic is on, the rest as it was" % name,
          dim.AutoPlace and near(dim.Upper.Value, 0.2) and near(dim.Lower.Value, -0.1)
          and dim.DecimalPlaces == 1 and near(dim.TextHeight.Value, 3),
          (dim.AutoPlace, dim.Upper, dim.Lower, dim.DecimalPlaces, dim.TextHeight))
    press(QtWidgets.QDialogButtonBox.Ok)
    check("%s: one step, and one Undo puts it back" % name, doc.UndoCount == steps + 1,
          (steps, doc.UndoCount))
    doc.undo()
    pump(20)
    check("%s: ... the edge, the direction, the place" % name,
          near(dim.Nominal.Value, 40) and direction(dim) == (1, 0, 0)
          and (dim.Plane.Base - place.Base).Length < 1e-6 and dim.AutoPlace == auto,
          (dim.Nominal, direction(dim), dim.Plane.Base, place.Base, dim.AutoPlace))


def by_hand(doc, dim, move):
    doc.openTransaction("moved")
    dim.AutoPlace = False
    dim.Plane = App.Placement(dim.Plane.Base + move, dim.Plane.Rotation)
    doc.commitTransaction()
    doc.recompute()


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        for name in ("placed by the program", "moved by hand",
                     "the second on an edge, its first moved by hand"):
            doc = App.newDocument("PMIRepick")
            doc.UndoMode = 1
            body = doc.addObject("PartDesign::Body", "Body")
            box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
            box.Length, box.Width, box.Height = 40, 20, 10
            doc.recompute()
            Gui.activateWorkbench("PMIWorkbench")
            pump(30)
            dim = make(doc, body, box)
            if name != "placed by the program":
                by_hand(doc, dim, V(0, -35, 0))
            if name.startswith("the second"):
                dim = make(doc, body, box)
            turned(name, doc, body, box, dim)
            if name == "moved by hand":
                put = App.Vector(dim.Plane.Base)
                repick(doc, body, box, dim, PARALLEL)
                check("moved by hand, picked onto the parallel edge: it stays where it was put",
                      near(dim.Nominal.Value, 40) and not dim.AutoPlace
                      and (dim.Plane.Base - put).Length < 1e-6,
                      (dim.AutoPlace, dim.Plane.Base, put))
                press(QtWidgets.QDialogButtonBox.Ok)
            Gui.getDocument(doc.Name).resetEdit()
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
