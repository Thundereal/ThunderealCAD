"""The PMI workbench driven as a user drives it (docs/GDandT.md sec 3, 5-8).

A PartDesign Body -- a 40 x 20 x 10 box with a through hole of radius 3 at
(20, 10) -- and faces picked on it the way a click picks them, on the Body's
tip feature: (Body, "Hole.FaceN"). What is checked:

  - a geometric tolerance on the top face: the Body gets an annotation set
    and a solid body, the frame is a flatness on (Solid, "Face..."), drawn by
    PMIGui's view provider; the command opens the frame builder;
  - datums on the bottom and the front face take A and B;
  - one on the hole: a position of the hole's axis, in a diameter zone; the
    builder offers what a hole admits, and datums and MMR picked in it make
    the frame; Cancel puts back what it changed;
  - a dimension on the hole is its diameter, 6, stacked under the hole's
    position frame; on the two end faces, the width, 40, not stacked; on
    two edges the distance between them, on the hole's rim its diameter; on
    an edge a straightness, between two lines;
  - the callouts are drawn: a top view has their blue, and has none with
    them hidden; their frames, boxes and values read upright from every
    side, from behind and from below too;
  - in PartDesign the PMI tool bar is not offered until the set is made
    active (a double-click), and goes when it is let go;
  - undo takes the last annotation away;
  - in PartDesign, a fresh Body's first annotation is made from the Part
    Design menu's PMI submenu: the Body gets its set, made active, and the
    tool bar comes.

  scripts/gui-test.sh tests/gui/pmi-workbench.py /tmp/pmi-workbench
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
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


def pick(doc, body, tip, *points):
    Gui.Selection.clearSelection()
    for p in points:
        Gui.Selection.addSelection(doc.Name, body.Name, "%s.%s" % (tip.Name, face_at(tip.Shape, p)))
    pump(5)


def edge_at(shape, *points):
    import Part

    for i, edge in enumerate(shape.Edges):
        if all(edge.distToShape(Part.Vertex(p))[0] < 1e-6 for p in points):
            return "Edge%d" % (i + 1)
    raise AssertionError("no edge through %s" % (points,))


def pick_edges(doc, body, tip, *edges):
    """Edges picked as a click picks them, each given by points on it"""
    Gui.Selection.clearSelection()
    for points in edges:
        Gui.Selection.addSelection(doc.Name, body.Name,
                                   "%s.%s" % (tip.Name, edge_at(tip.Shape, *points)))
    pump(5)


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def blue(path):
    img = QtGui.QImage(path)
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            c = QtGui.QColor(img.pixel(x, y))
            if c.blue() > 110 and c.blue() - c.red() > 60 and c.blue() - c.green() > 30:
                n += 1
    return n


def upright_parts(view):
    """For each part of a callout that turns to read upright, as the view
    draws it now: which way its local X and Y point on the screen (x and y
    of each, unit length in the model). A Coin callback pass through the
    viewer's scene, its camera and all, runs the turn the way a render and a
    pick do"""
    from pivy import coin
    found = []

    def cb(_data, action, node):
        # Its strokes' separator, in the part's: the turn beside it
        path = action.getCurPath()
        part = path.getNodeFromTail(2) if path.getLength() > 2 else None
        if (part is not None and part.isOfType(coin.SoGroup.getClassTypeId())
                and part.getNumChildren() > 1
                and part.getChild(1).getTypeId().getName().getString()
                == "SoAutoZoomTranslation"):
            m = action.getModelMatrix().getValue()
            v = action.getViewingMatrix().getValue()

            def screen(row):
                n = sum(m[row][k] ** 2 for k in range(3)) ** 0.5 or 1.0
                return tuple(sum(m[row][k] * v[k][c] for k in range(3)) / n for c in (0, 1))

            found.append(screen(0) + screen(1))
        return coin.SoCallbackAction.CONTINUE

    manager = view.getViewer().getSoRenderManager()
    action = coin.SoCallbackAction(manager.getViewportRegion())
    action.addPreCallback(coin.SoIndexedLineSet.getClassTypeId(), cb, None)
    action.apply(manager.getSceneGraph())
    return found


def reads_wrong(p):
    """A part, as upright_parts gives it, that reads backwards: its X not to
    the right nor up (80 deg below the screen's x to 100 above), or its glyphs
    mirrored, or seen edge on its Y pointing down"""
    x0, x1, y0, y1 = p
    if x0 * 0.98480775 + x1 * 0.17364818 < -1e-4:
        return True
    cross = x0 * y1 - x1 * y0
    return cross < -1e-3 if abs(cross) > 1e-3 else y1 < -1e-3


def panel():
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "PMITaskGeometricTolerance"):
        if w.isVisible():
            return w
    return None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def toolbar():
    for tb in Gui.getMainWindow().findChildren(QtWidgets.QToolBar, "PMI"):
        return tb
    return None


def offered():
    tb = toolbar()
    return tb is not None and tb.isVisible() and tb.toggleViewAction().isVisible()


def pmi_submenu():
    """The commands of the Part Design menu's PMI submenu"""
    for menu in Gui.getMainWindow().menuBar().findChildren(QtWidgets.QMenu):
        if menu.title().replace("&", "") != "Part Design":
            continue
        for act in menu.actions():
            sub = act.menu()
            if sub is not None and act.text().replace("&", "") == "PMI":
                return [a.objectName() for a in sub.actions()]
    return []


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        doc = App.newDocument("PMIWorkbench")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = body.newObjectAt("PartDesign::SubtractiveCylinder", "Hole")
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)
        view = Gui.ActiveDocument.ActiveView

        # A tolerance on the top face
        pick(doc, body, hole, V(5, 5, 10))
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        flat = newest(doc, "PMI::GeometricTolerance")
        pmi = newest(doc, "PMI::AnnotationSet")
        solids = body.SolidBodies
        check("a tolerance on the top face is a flatness", flat is not None
              and flat.Characteristic == "Flatness", flat and flat.Characteristic)
        check("the Body has an annotation set and a solid body",
              pmi is not None and pmi in body.Group and len(solids) == 1,
              (pmi and pmi.Name, [s.Name for s in solids]))
        refs = flat.References if flat else None
        check("it refers to the solid body itself, with no Feature object made",
              refs and refs[0][0] == solids[0]
              and not [o.Name for o in doc.Objects if o.TypeId == "PMI::TolerancedFeature"],
              (refs, [o.Name for o in doc.Objects if o.TypeId == "PMI::TolerancedFeature"]))
        check("drawn by PMIGui's view provider",
              flat.ViewObject.TypeId == "PMIGui::ViewProviderCallout", flat.ViewObject.TypeId)

        check("the command opens the frame builder", panel() is not None)
        press(QtWidgets.QDialogButtonBox.Ok)
        check("and OK closes it", panel() is None)

        # Datums
        pick(doc, body, hole, V(5, 5, 0))
        Gui.runCommand("PMI_Datum")
        pump(20)
        a = newest(doc, "PMI::Datum")
        pick(doc, body, hole, V(5, 0, 5))
        Gui.runCommand("PMI_Datum")
        pump(20)
        b = newest(doc, "PMI::Datum")
        check("datums take A and B", (a.Letter, b.Letter) == ("A", "B"), (a.Letter, b.Letter))

        # A tolerance on the hole: a position of its axis, its frame built
        pick(doc, body, hole, V(23, 10, 5))
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        pos = newest(doc, "PMI::GeometricTolerance")
        check("one on the hole is a position of its axis in a diameter zone",
              pos != flat and pos.Characteristic == "Position" and pos.ZoneShape == "Diameter"
              and pos.ReferenceKind == "Axis", (pos.Characteristic, pos.ReferenceKind))
        p = panel()
        chars = p.findChild(QtWidgets.QComboBox, "characteristic")
        offered_chars = [chars.itemText(i) for i in range(chars.count())]
        check("the builder offers what a hole admits, position first",
              offered_chars[0] == "Position" and "Cylindricity" in offered_chars
              and "Flatness" not in offered_chars, offered_chars)
        p.findChild(QtWidgets.QComboBox, "primary").setCurrentText("A")
        p.findChild(QtWidgets.QComboBox, "secondary").setCurrentText("B")
        p.findChild(QtWidgets.QComboBox, "material").setCurrentIndex(1)
        pump(10)
        drf = pos.DatumSystem
        check("datums picked in it make the frame |A|B, MMR on the hole",
              drf is not None and drf.Compartments == ["A", "B"]
              and pos.MaterialCondition == "Maximum"
              and pos.EquivalentText.endswith("|A|B"),
              (drf and drf.Compartments, pos.MaterialCondition, pos.EquivalentText.encode("unicode_escape")))
        issues = p.findChild(QtWidgets.QLabel, "issues").text()
        check("and it says there is no problem", "No problems" in issues, issues)
        press(QtWidgets.QDialogButtonBox.Ok)

        # Cancel puts it back
        Gui.ActiveDocument.setEdit(pos)
        pump(20)
        panel().findChild(QtWidgets.QDoubleSpinBox, "value").setValue(0.5)
        pump(10)
        changed = abs(pos.Value.Value - 0.5) < 1e-9
        press(QtWidgets.QDialogButtonBox.Cancel)
        check("Cancel puts back what the builder changed",
              changed and abs(pos.Value.Value - 0.1) < 1e-9, pos.Value)

        # Dimensions
        pick(doc, body, hole, V(23, 10, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        dia = newest(doc, "PMI::Dimension")
        check("a dimension on the hole is its diameter, 6",
              dia.Type == "Diameter" and abs(dia.Nominal.Value - 6) < 1e-6,
              (dia.Type, dia.Nominal))
        check("and is stacked under the hole's position frame", dia.AttachedTo == pos,
              dia.AttachedTo and dia.AttachedTo.Name)
        pick(doc, body, hole, V(0, 5, 5), V(40, 5, 5))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        width = newest(doc, "PMI::Dimension")
        check("on the two end faces, the width, 40",
              width.Type == "Width" and abs(width.Nominal.Value - 40) < 1e-6,
              (width.Type, width.Nominal))
        check("a width is not stacked: it has its own lines", width.AttachedTo is None)
        # On edges: the top's front and back edges, 20 apart; the hole's rim
        pick_edges(doc, body, hole, (V(5, 0, 10), V(35, 0, 10)), (V(5, 20, 10), V(35, 20, 10)))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        across = newest(doc, "PMI::Dimension")
        refs = across.References
        check("on two edges, the distance between them, 20, on the solid's edges",
              across.Type == "Distance" and abs(across.Nominal.Value - 20) < 1e-6
              and refs and refs[0][1][0].startswith("Edge"), (across.Type, across.Nominal, refs))
        pick_edges(doc, body, hole, (V(23, 10, 10), V(17, 10, 10)))
        Gui.runCommand("PMI_Dimension")
        pump(20)
        rim = newest(doc, "PMI::Dimension")
        check("on the hole's rim, its diameter, 6",
              rim.Type == "Diameter" and abs(rim.Nominal.Value - 6) < 1e-6,
              (rim.Type, rim.Nominal))
        # A tolerance on an edge: a line element's straightness, two lines its zone
        pick_edges(doc, body, hole, (V(5, 0, 10), V(35, 0, 10)))
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        line = newest(doc, "PMI::GeometricTolerance")
        zone = panel().findChild(QtWidgets.QComboBox, "zone").currentText()
        check("one on an edge is a straightness between two lines",
              line.Characteristic == "Straightness" and zone == "Two lines",
              (line.Characteristic, zone))
        press(QtWidgets.QDialogButtonBox.Ok)
        bad = [o.Name for o in doc.Objects if getattr(o, "Condition", "Ok") == "Invalid"]
        check("nothing invalid", not bad, bad)

        # Drawn
        Gui.Selection.clearSelection()
        view.viewTop()
        Gui.SendMsgToActiveView("ViewFit")
        pump(30)
        shot = os.path.join(OUT, "pmi-top.png")
        view.saveImage(shot, 800, 600, "#FFFFFF")
        n = blue(shot)
        callouts = [o for o in doc.Objects if hasattr(o, "Presentation")]
        for o in callouts:
            o.ViewObject.Visibility = False
        pump(20)
        bare = os.path.join(OUT, "pmi-top-hidden.png")
        view.saveImage(bare, 800, 600, "#FFFFFF")
        m = blue(bare)
        check("the callouts are drawn: blue in a top view, none with them hidden",
              n > 200 and m < n / 20, "with %d, without %d" % (n, m))
        for o in callouts:
            o.ViewObject.Visibility = True
        pump(10)
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        pump(30)
        view.saveImage(os.path.join(OUT, "pmi-iso.png"), 800, 600, "#FFFFFF")

        # Read upright from every side: a frame, a datum's box, a dimension's
        # value turn as a sketch's datum label does -- mirrored back from
        # behind, turned the right way up from below. The camera turned at
        # once: an animated turn under load is still halfway when read
        view.setAnimationEnabled(False)
        sides = {}
        for side in ("Front", "Rear", "Top", "Bottom", "Left", "Right", "Isometric"):
            getattr(view, "view" + side)()
            pump(10)
            parts = upright_parts(view)
            wrong = [p for p in parts if reads_wrong(p)]
            sides[side] = (len(parts), len(wrong))
        check("callouts read upright from every side, from behind and below too",
              all(n > 5 and not w for n, w in sides.values()), sides)
        # And without the turn they would not: what the check is there for
        from pivy import coin
        search = coin.SoSearchAction()
        search.setType(coin.SoType.fromName("SoAutoZoomTranslation"))
        search.setInterest(coin.SoSearchAction.ALL)
        turns = []
        for o in doc.Objects:
            if hasattr(o, "UprightAt"):
                search.apply(o.ViewObject.RootNode)
                paths = search.getPaths()
                turns += [paths[i].getTail() for i in range(paths.getLength())]
        for t in turns:
            t.getField("datumFlip").set("FALSE")
        unturned = {}
        for side in ("Rear", "Bottom"):
            getattr(view, "view" + side)()
            pump(10)
            parts = upright_parts(view)
            unturned[side] = len([p for p in parts if reads_wrong(p)])
        for t in turns:
            t.getField("datumFlip").set("TRUE")
        check("unturned, from the rear and from below some would read backwards",
              turns and all(unturned.values()), (len(turns), unturned))
        view.viewIsometric()
        pump(10)

        # Every fill rimmed by a line: a glyph's strokes thinner than a
        # pixel are rasterized in dots, its rim stays whole
        search = coin.SoSearchAction()
        search.setType(coin.SoIndexedFaceSet.getClassTypeId())
        search.setInterest(coin.SoSearchAction.ALL)
        fills = rimless = 0
        for o in doc.Objects:
            if not hasattr(o, "UprightAt"):
                continue
            search.apply(o.ViewObject.RootNode)
            paths = search.getPaths()
            for i in range(paths.getLength()):
                path = paths[i]
                faces = path.getTail()
                if faces.coordIndex.getNum() == 0:
                    continue
                fills += 1
                parent = path.getNodeFromTail(1)
                at = parent.findChild(faces)
                rim = parent.getChild(at + 1) if at + 1 < parent.getNumChildren() else None
                lines = None
                if rim is not None and rim.isOfType(coin.SoGroup.getClassTypeId()):
                    for k in range(rim.getNumChildren()):
                        if rim.getChild(k).isOfType(coin.SoIndexedLineSet.getClassTypeId()):
                            lines = rim.getChild(k)
                if lines is None or lines.coordIndex.getNum() == 0:
                    rimless += 1
        check("every callout's fills are rimmed by a line", fills and not rimless,
              (fills, rimless))

        # The tool bar in PartDesign
        Gui.activateWorkbench("PartDesignWorkbench")
        pump(40)
        check("in PartDesign the PMI tool bar is not offered", not offered(),
              toolbar() and toolbar().isVisible())
        took = pmi.ViewObject.doubleClicked()
        pump(30)
        check("the group is not something to activate: a double click on it does nothing of its own",
              not took and view.getActiveObject("pmi") is None and not offered(),
              (took, view.getActiveObject("pmi")))
        toggle = Gui.Command.get("Std_ToolContext_PMI").getAction()[0]
        toggle.trigger()
        pump(30)
        check("the toggle offers it", offered() and toggle.isChecked())
        toggle.trigger()
        pump(30)
        check("and takes it away", not offered() and not toggle.isChecked())

        # Undo
        kinds = ("PMI::Dimension", "PMI::GeometricTolerance")
        before = len([o for o in doc.Objects if o.TypeId in kinds])
        doc.undo()
        pump(20)
        after = len([o for o in doc.Objects if o.TypeId in kinds])
        check("undo takes the last annotation away", after == before - 1, (before, after))

        # A Body's first annotation made in PartDesign: from the Part Design
        # menu's PMI submenu, which brings the tool bar
        doc2 = App.newDocument("PMIFirstSet")
        body2 = doc2.addObject("PartDesign::Body", "Body")
        box2 = body2.newObjectAt("PartDesign::AdditiveBox", "Box")
        box2.Length, box2.Width, box2.Height = 30, 20, 10
        doc2.recompute()
        pump(30)
        view2 = Gui.ActiveDocument.ActiveView
        items = pmi_submenu()
        check("the Part Design menu has a PMI submenu", items[:4] == [
            "PMI_Datum", "PMI_GeometricTolerance", "PMI_Dimension", "PMI_Note"], items)
        check("with no set, the tool bar is not offered", not offered())
        pick(doc2, body2, box2, V(5, 5, 0))
        Gui.runCommand("PMI_Datum")
        pump(30)
        sets = [o for o in doc2.Objects if o.TypeId == "PMI::AnnotationSet"]
        datum = newest(doc2, "PMI::Datum")
        check("a datum from it gives the Body its set", len(sets) == 1 and datum is not None
              and datum.Letter == "A" and sets[0] in body2.Group, [o.Name for o in sets])
        check("the first annotation switches the toggle on, and the tool bar comes",
              offered() and toggle.isChecked() and view2.getActiveObject("pmi") is None,
              (offered(), toggle.isChecked(), view2.getActiveObject("pmi")))
        toggle.trigger()
        pump(30)
        pick(doc2, body2, box2, V(5, 5, 10))
        Gui.runCommand("PMI_Datum")
        pump(30)
        Gui.ActiveDocument.resetEdit()
        pump(30)
        check("switched off, it stays so with the next annotation of that Body",
              len([o for o in doc2.Objects if o.TypeId == "PMI::Datum"]) == 2
              and not offered() and not toggle.isChecked(), (offered(), toggle.isChecked()))
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    # A command that refuses shows a message box, which would hang the run:
    # it is closed and said
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
