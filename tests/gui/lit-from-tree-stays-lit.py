"""What is lit from the tree stays lit when something of it changes (register 1133).

The user, 2026-12-25: "tree view preselection of pmi dimension still only
highlight the referenced geometry, not lable or arrows. selection and 3d view
hover highlights both". The dimension was lit, and lost its light at once: the
outline of its faces, shown a moment later, is a change under it, and the view
dropped what it drew. With the pointer in the view it is picked anew.

By the render engine and by the old Coin rendering, read from the view's own
frame:
  - the pointer on a dimension's line in the tree: its value and the outline of
    its faces in the highlight's colour, a second later still; away: at rest;
  - an ordinary box lit from outside the view, as the tree does it: lit, and lit
    still after its line width, and after its placement was changed;
  - cleared, and changed again after: not lit; another box lit instead: the
    first not, whichever changes;
  - lit and hidden, lit and deleted: nothing lit is left, and no crash;
  - selected and changed: in the selection's colour still;
  - the pointer resting on an ordinary box's own line in the tree while a script
    changes it: lit still, with the keyboard in the tree as well (register 1552:
    the tree is hidden and shown again when it is brought up to date, and that
    was taken for the pointer coming to it);
  - the pointer going from the view to the tree, and a panel coming up under the
    resting pointer: what the view had lit is lit no more.

  scripts/gui-test.sh tests/gui/lit-from-tree-stays-lit.py /tmp/lit-from-tree
"""
import os

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "pmi-light.py"), encoding="utf-8").read()
# how that test looks at colours in the view: its helpers alone
exec(compile(_src[: _src.index("def run():")], "pmi-light.py", "exec"))

LIT = (0, 4, 255)
CHOSEN = (0, 255, 0)


def tree_point(name):
    """The tree, and the point of the line of that name in its viewport"""
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if not tree.isVisible():
            continue
        tree.expandAll()
        pump(20)
        model = tree.model()
        todo = [model.index(i, 0) for i in range(model.rowCount())]
        while todo:
            index = todo.pop()
            if str(index.data()) == name:
                tree.scrollTo(index)
                rect = tree.visualRect(index)
                # on its text: on the eye and the icon the tree lights nothing
                return tree, QtCore.QPoint(rect.left() + 75, rect.center().y())
            todo += [model.index(i, 0, index) for i in range(model.rowCount(index))]
    return None, None


def on_line(name):
    """The pointer comes to a line of the tree"""
    tree, at = tree_point(name)
    for dx in (6, 3, 0):
        glob = tree.viewport().mapToGlobal(at + QtCore.QPoint(dx, 0))
        QtGui.QCursor.setPos(glob)
        main = Gui.getMainWindow()
        QtTest.QTest.mouseMove(main.windowHandle(), main.mapFromGlobal(glob))
        settle(0.3)
    settle(0.7)


def off_line(name):
    """The pointer leaves the lines"""
    tree, _at = tree_point(name)
    glob = tree.viewport().mapToGlobal(QtCore.QPoint(60, tree.viewport().height() - 6))
    QtGui.QCursor.setPos(glob)
    main = Gui.getMainWindow()
    QtTest.QTest.mouseMove(main.windowHandle(), main.mapFromGlobal(glob))
    settle(0.6)


def light(obj):
    """As the tree lights a line's object: from outside the view"""
    Gui.Selection.setPreselection(obj, "", 0, 0, 0, 2)
    settle(0.4)


def edge_of(box, y):
    """Points on the box's front edge as it stands"""
    p = box.Placement.Base
    return [V(p.x + x, p.y + y, p.z + 10) for x in (3, 5, 7)]


def dimension(kind):
    doc = App.newDocument("TreePMI" + kind)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    doc.recompute()
    Gui.activateWorkbench("PMIWorkbench")
    pump(30)
    look()
    pick(doc, body, box, V(0, 10, 5), V(40, 10, 5))
    Gui.runCommand("PMI_Dimension")
    pump(20)
    width = newest(doc, "PMI::Dimension")
    press(QtWidgets.QDialogButtonBox.Ok)
    Gui.Selection.clearSelection()
    width.ViewObject.LineWidth = 3
    doc.recompute()
    settle(0.5)
    label = value_strokes(width)
    sides = [V(x, y, 10) for x in (0, 40) for y in (4, 8, 12, 16)]
    away()
    rest = colour(label)
    check("%s: a dimension at rest is in its own colour" % kind, same(rest, OWN), rest)
    on_line(width.Label)
    pre = Gui.Selection.getPreselection()
    if check("%s: the pointer on its line in the tree preselects it" % kind,
             any("Dimension" in s for s in pre.SubElementNames)
             or pre.ObjectName == width.Name, (pre.ObjectName, pre.SubElementNames)):
        settle(1)
        Gui.getMainWindow().grab().save(os.path.join(OUT, "tree-%s.png" % kind))
        got = colour(label), colour(sides)
        check("%s: ... its value and the outline of its faces are lit" % kind,
              same(got[0], LIT) and same(got[1], LIT), got)
    off_line(width.Label)
    away()
    check("%s: ... and at rest again after" % kind, same(colour(label), rest), colour(label))
    App.closeDocument(doc.Name)
    settle(0.4)


def ordinary(kind):
    doc = App.newDocument("TreeBox" + kind)
    a = doc.addObject("Part::Box", "A")
    b = doc.addObject("Part::Box", "B")
    b.Placement.Base = V(0, 30, 0)
    for o in (a, b):
        o.ViewObject.LineWidth = 3
        o.ViewObject.LineColor = (0.6, 0.0, 0.0)
    doc.recompute()
    look()
    Gui.ActiveDocument.ActiveView.getCameraNode().height.setValue(70)
    away()

    def lit(o):
        return same(colour(edge_of(o, 0)), LIT)

    light(a)
    if not check("%s: a box lit from outside the view is lit" % kind, lit(a) and not lit(b),
                 (colour(edge_of(a, 0)), colour(edge_of(b, 0)))):
        return
    a.ViewObject.LineWidth = 4
    settle(0.5)
    check("%s: ... still after its line width changed" % kind, lit(a), colour(edge_of(a, 0)))
    a.Placement.Base = V(5, 0, 0)
    doc.recompute()
    settle(0.5)
    check("%s: ... still after it was moved" % kind, lit(a), colour(edge_of(a, 0)))
    Gui.Selection.clearPreselection()
    settle(0.3)
    a.ViewObject.LineWidth = 3
    settle(0.5)
    check("%s: cleared and changed again: not lit" % kind, not lit(a), colour(edge_of(a, 0)))
    light(a)
    light(b)
    a.ViewObject.LineWidth = 4
    b.ViewObject.LineWidth = 4
    settle(0.5)
    check("%s: another lit instead: that one, whichever changes" % kind, lit(b) and not lit(a),
          (colour(edge_of(a, 0)), colour(edge_of(b, 0))))
    at = edge_of(b, 0)
    a.ViewObject.LineWidth = 3
    b.ViewObject.LineWidth = 3
    b.ViewObject.Visibility = False
    Gui.Selection.clearPreselection()
    settle(0.5)
    check("%s: hidden while lit: nothing is left" % kind, not same(colour(at), LIT), colour(at))
    b.ViewObject.Visibility = True
    light(b)
    doc.removeObject(b.Name)
    settle(0.6)
    check("%s: deleted while lit: nothing is left" % kind, not same(colour(at), LIT), colour(at))
    Gui.Selection.clearPreselection()
    Gui.Selection.addSelection(a)
    settle(0.4)
    first = colour(edge_of(a, 0))
    a.ViewObject.LineWidth = 4
    a.Placement.Base = V(2, 0, 0)
    doc.recompute()
    settle(0.5)
    check("%s: selected and changed: in the selection's colour still" % kind,
          same(first, CHOSEN) and same(colour(edge_of(a, 0)), CHOSEN),
          (first, colour(edge_of(a, 0))))
    Gui.Selection.clearSelection()
    App.closeDocument(doc.Name)
    settle(0.4)


def lit_now():
    return Gui.Selection.getPreselection().ObjectName


def own_line(kind):
    """The pointer rests on the box's line in the tree"""
    doc = App.newDocument("TreeLine" + kind)
    a = doc.addObject("Part::Box", "OwnLine")
    a.ViewObject.LineWidth = 3
    a.ViewObject.LineColor = (0.6, 0.0, 0.0)
    doc.recompute()
    look()
    Gui.ActiveDocument.ActiveView.getCameraNode().height.setValue(70)
    away()

    def lit():
        return lit_now() == a.Name and same(colour(edge_of(a, 0)), LIT)

    def state():
        return lit_now(), colour(edge_of(a, 0))

    on_line(a.Label)
    if not check("%s: the pointer on a box's line in the tree lights it" % kind, lit(), state()):
        return
    a.ViewObject.LineWidth = 4
    settle(0.8)
    check("%s: ... still when a script changed its line width" % kind, lit(), state())
    on_line(a.Label)
    a.Placement.Base = V(5, 0, 0)
    doc.recompute()
    settle(0.8)
    check("%s: ... still when a script moved it" % kind, lit(), state())
    tree, _at = tree_point(a.Label)
    Gui.getMainWindow().activateWindow()
    tree.setFocus()
    on_line(a.Label)
    had = tree.hasFocus()
    a.ViewObject.LineWidth = 3
    settle(0.8)
    check("%s: ... still with the keyboard in the tree, which has it after" % kind,
          had and lit() and tree.hasFocus(), (had, tree.hasFocus()) + state())
    QtGui.QCursor.setPos(port().mapToGlobal(QtCore.QPoint(40, port().height() - 40)))
    away()
    check("%s: the pointer out of the tree: not lit" % kind, not lit_now(), state())

    def over_the_box():
        at = V(10, 5, 10)
        QtGui.QCursor.setPos(port().mapToGlobal(pixel(at)))
        hover(at)
        settle(0.5)
        return lit_now()

    first = over_the_box()
    off_line(a.Label)
    check("%s: from the view to the tree: what the view lit is lit no more" % kind,
          first == a.Name and not lit_now(), (first, lit_now()))
    first = over_the_box()
    main = Gui.getMainWindow()
    panel = QtWidgets.QFrame(main)
    panel.setAutoFillBackground(True)
    at = main.mapFromGlobal(QtGui.QCursor.pos())
    panel.setGeometry(at.x() - 40, at.y() - 40, 80, 80)
    panel.show()
    panel.raise_()
    settle(0.5)
    check("%s: a panel comes up under the resting pointer: lit no more" % kind,
          first == a.Name and not lit_now(), (first, lit_now()))
    panel.hide()
    panel.deleteLater()
    away()
    App.closeDocument(doc.Name)
    settle(0.4)


def run():
    saved = (RENDER.GetString("Type", "Default"), VIEW.GetInt("AntiAliasing", 3))
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        VIEW.SetInt("AntiAliasing", 0)
        VIEW.SetUnsigned("HighlightColor", packed(LIT))
        VIEW.SetUnsigned("SelectionColor", packed(CHOSEN))
        for kind in ("Default", "Legacy"):
            RENDER.SetString("Type", kind)
            settle(0.5)
            dimension(kind)
            ordinary(kind)
            own_line(kind)
        check("nothing was reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
    finally:
        VIEW.RemUnsigned("HighlightColor")
        VIEW.RemUnsigned("SelectionColor")
        RENDER.SetString("Type", saved[0])
        VIEW.SetInt("AntiAliasing", saved[1])
        note("DONE")
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
