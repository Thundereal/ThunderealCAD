"""Reattach: an annotation is put on other faces from its panel (register 975, step 5).

A PartDesign Body -- a 40 x 20 x 10 box with three through holes -- with the
position and the diameter of one hole, stacked, and a distance from another
hole to a side. What is checked:

  - an annotation's panel says what it is on, a row for each side ("On", or
    "From" and "To" of a distance), with a Pick button, and lists the other
    annotations on the same place, ticked;
  - Pick pressed, a face selected in the 3D view is what the annotation is on
    at once: its value is measured anew, it is drawn there, and its automatic
    position stays on; the ticked ones go along and stay stacked;
  - one unticked is put back where it was, and the one that moved alone
    leaves the stack; ticked again it goes along again, stacked as before;
  - a face that does not suit -- a plane for a diameter -- is refused and
    said, and nothing of the annotation changes;
  - Esc ends the picking and leaves the panel up; a selection after that
    changes nothing;
  - OK is one undo step for all of them; Cancel puts all back;
  - the other side of a distance is picked the same way, by its own button;
  - with the hole suppressed, the annotation is shown as missing in
    its panel, the face named without a mark; one of the others unticked
    then is missing as it was, and comes right when the hole is back;
  - several faces selected together are taken together; one of another part
    among them is refused and what was taken before it stays;
    Reattach on it opens the panel waiting for the pick, and a click on a
    face in the 3D view puts it there, the others with it;
  - the right-click menu of an annotation has Reattach;
  - a document from before the annotations held their references is taken
    over the same way: picked, one undo step, undone;
  - saved and opened again, they are on what was picked.

  scripts/gui-test.sh tests/gui/pmi-reattach.py /tmp/pmi-reattach
"""

import math
import os
import shutil
import sys
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from navi_cube_box import viewport_point  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
Qt = QtCore.Qt
V = App.Vector
state = {"done": False}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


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


def newest(doc, type_id):
    objs = [o for o in doc.Objects if o.TypeId == type_id]
    return objs[-1] if objs else None


def shown(name):
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, name):
        if w.isVisible():
            return w
    return None


def panel():
    """The annotation's panel, while it is up"""
    return shown("PMITaskCallout")


def field(kind, name):
    p = panel()
    return p.findChild(kind, name) if p is not None else None


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def escape(target, modifier=Qt.NoModifier):
    """Esc, or Shift+Esc, typed with the keys going to target"""
    target.setFocus()
    if modifier == Qt.NoModifier:
        for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                     QtCore.QEvent.KeyRelease):
            QtWidgets.QApplication.sendEvent(
                target, QtGui.QKeyEvent(kind, Qt.Key_Escape, Qt.NoModifier))
    else:
        QtTest.QTest.keyClick(target, Qt.Key_Escape, modifier)
    pump(40)


def double_click_object(obj):
    """What the tree does on a double click"""
    done = obj.ViewObject.doubleClicked()
    pump(20)
    return done


def port():
    return [
        w
        for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
        if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()
    ][0]


def pixel(at):
    ratio = port().devicePixelRatioF()
    return QtCore.QPoint(*viewport_point(Gui.ActiveDocument.ActiveView, at, ratio))


def window(p):
    main = Gui.getMainWindow()
    # the desktop's own pointer stays where it is
    return main.windowHandle(), main.mapFromGlobal(port().mapToGlobal(p))


def hover(at):
    """The pointer comes to the point; the object lit there"""
    p = pixel(at)
    QtTest.QTest.mouseMove(*window(p + QtCore.QPoint(3, 0)))
    settle(0.3)
    QtTest.QTest.mouseMove(*window(p))
    settle(0.3)
    pre = Gui.Selection.getPreselection()
    if not pre or not pre.Object:
        return ""
    # the object itself, or the last object of the way to it through its part
    subs = pre.SubElementNames
    way = [n for n in (subs[0].split(".") if subs else []) if n]
    return way[-1] if way and pre.Object.Document.getObject(way[-1]) else pre.Object.Name


def near(a, b):
    return abs(a - b) < 1e-9

def centre(obj, prop="ReferenceShape"):
    """Where what the annotation is on lies: x and y of its middle"""
    shape = getattr(obj, prop)
    if shape.isNull():
        return None
    c = shape.BoundBox.Center
    return (round(c.x, 3), round(c.y, 3))


def on(obj, prop="References"):
    """The elements an annotation is on, as it has them"""
    return [(o.Name, tuple(subs)) for o, subs in getattr(obj, prop)]


def seen(widget):
    """A row that does not apply is there and hidden"""
    return widget if widget is not None and widget.isVisible() else None


def label(side):
    return seen(field(QtWidgets.QLabel, "reference%d" % side))


def pick_button(side):
    return seen(field(QtWidgets.QPushButton, "pick%d" % side))


def others(side):
    return field(QtWidgets.QListWidget, "others%d" % side)


def listed(side):
    """The annotations listed under a side: name -> ticked"""
    box = others(side)
    if box is None:
        return {}
    return {box.item(i).data(Qt.UserRole): box.item(i).checkState() == Qt.Checked
            for i in range(box.count())}


def tick(side, name, state):
    box = others(side)
    for i in range(box.count()):
        if box.item(i).data(Qt.UserRole) == name:
            box.item(i).setCheckState(Qt.Checked if state else Qt.Unchecked)
    pump(20)


def refusal():
    said = field(QtWidgets.QLabel, "pickNote")
    return said.text() if said is not None and said.isVisible() else ""


def lit_element():
    pre = Gui.Selection.getPreselection()
    subs = pre.SubElementNames if pre and pre.Object else []
    return subs[0] if subs else ""


def click(at):
    hover(at)
    w, p = window(pixel(at))
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.1)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.5)


def answer_menu(text):
    """The entry of that text in the context menu that is up is chosen; the
    menu is closed if it has none. What was found is in state["menu"]"""
    menu = QtWidgets.QApplication.activePopupWidget()
    if not isinstance(menu, QtWidgets.QMenu):
        state["menu"] = "no menu"
        return
    chosen = None
    for action in menu.actions():
        if action.text().replace("&", "").split("\t")[0] == text:
            chosen = action
    if chosen is not None and chosen.isVisible() and chosen.isEnabled():
        state["menu"] = "chosen"
        menu.setActiveAction(chosen)
        QtTest.QTest.keyClick(menu, Qt.Key_Return)
    else:
        state["menu"] = "no entry: %s" % [a.text() for a in menu.actions()][:12]
        menu.close()


def tree_item(obj):
    """The tree's item of an object: its tree and the item's middle"""
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget" or not tree.isVisible():
            continue
        # an item is made when what it is in is opened
        for _ in range(3):
            tree.expandAll()
            pump(20)
        found = tree.findItems(obj.Label, Qt.MatchExactly | Qt.MatchRecursive, 0)
        if found:
            tree.scrollToItem(found[0])
            pump(10)
            return tree, tree.visualItemRect(found[0]).center()
    return None, None


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        pump(30)
        doc = App.newDocument("PMIReattach")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        holes = []
        for name, x, r in (("HoleA", 10, 3), ("HoleC", 16, 1.5), ("HoleB", 30, 4)):
            hole = body.newObjectAt("PartDesign::SubtractiveCylinder", name)
            hole.Radius, hole.Height = r, 10
            hole.Placement = App.Placement(V(x, 10, 0), App.Rotation())
            holes.append(hole)
        hole_a, hole_c, hole_b = holes
        doc.recompute()
        # as the commands leave a body: its last feature shown, the ones before not
        for feature in (box, hole_a, hole_c):
            feature.Visibility = False
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)
        wall_a, wall_b, wall_c = V(13, 10, 5), V(34, 10, 5), V(17.5, 10, 5)
        top, left, right = V(2, 2, 10), V(0, 5, 5), V(40, 5, 5)

        pick(doc, body, hole_b, wall_a)
        Gui.runCommand("PMI_GeometricTolerance")
        pump(20)
        pos = newest(doc, "PMI::GeometricTolerance")
        press(QtWidgets.QDialogButtonBox.Ok)
        pick(doc, body, hole_b, wall_a)
        Gui.runCommand("PMI_Dimension")
        pump(20)
        dia = newest(doc, "PMI::Dimension")
        pick(doc, body, hole_b, wall_c, left)
        Gui.runCommand("PMI_Dimension")
        pump(20)
        dist = newest(doc, "PMI::Dimension")
        Gui.Selection.clearSelection()
        ok = check("the part has the position and the diameter of a hole, stacked, and a distance",
                   pos is not None and dia is not None and dist is not None and dist is not dia
                   and dia.Type == "Diameter" and near(dia.Nominal.Value, 6)
                   and dia.AttachedTo == pos and dist.Type == "Distance"
                   and near(dist.Nominal.Value, 16) and centre(dia) == (10.0, 10.0),
                   [o and (o.Name, getattr(o, "Type", ""), getattr(o, "Nominal", "")) for o in
                    (pos, dia, dist)] + [dia and dia.AttachedTo and dia.AttachedTo.Name,
                                         dia and centre(dia)])
        if not ok:
            return
        home = {o.Name: on(o) for o in (pos, dia, dist)}

        # ---- the panel says what it is on ----
        double_click_object(dia)
        row, button = label(0), pick_button(0)
        ok = check("the diameter's panel has a row for what it is on, with a Pick button",
                   row is not None and button is not None and button.isCheckable()
                   and not button.isChecked() and label(1) is None and pick_button(1) is None,
                   (row, button, label(1)))
        if not ok:
            return
        check("the row names the face, and that its axis is meant",
              dia.References[0][1][0] in row.text() and "axis" in row.text()
              and not row.property("lost"), row.text())
        check("the position on the same hole is listed under it, ticked",
              listed(0) == {pos.Name: True}, listed(0))

        # ---- picked: at once, the ticked one along ----
        steps = doc.UndoCount
        button.click()
        pump(20)
        check("Pick pressed stays down and waits", button.isChecked(), button.text())
        pick(doc, body, hole_b, wall_b)
        check("a face picked is what the diameter is on, at once",
              centre(dia) == (30.0, 10.0) and on(dia) != home[dia.Name]
              and dia.Condition == "Ok" and dia.ReferenceCondition == "Ok",
              (centre(dia), on(dia), dia.Condition, dia.ReferenceCondition))
        check("its value is measured anew", near(dia.Nominal.Value, 8), dia.Nominal)
        check("its automatic position stays on", dia.AutoPlace)
        check("the row says the new face",
              dia.References[0][1][0] in label(0).text(), label(0).text())
        check("the ticked position went along and the two stay stacked",
              on(pos) == on(dia) and centre(pos) == (30.0, 10.0) and dia.AttachedTo == pos
              and pos.Condition == "Ok",
              (on(pos), centre(pos), dia.AttachedTo and dia.AttachedTo.Name, pos.Condition))
        check("the distance, on other faces, is where it was", on(dist) == home[dist.Name],
              on(dist))
        drawn = dia.Presentation.BoundBox.Center

        # ---- unticked: back; ticked: along again ----
        tick(0, pos.Name, False)
        check("unticked, the position is back on the first hole",
              on(pos) == home[pos.Name] and centre(pos) == (10.0, 10.0)
              and centre(dia) == (30.0, 10.0),
              (on(pos), centre(pos), centre(dia)))
        check("and the diameter, moved alone, no longer stands under it",
              dia.AttachedTo is None, dia.AttachedTo and dia.AttachedTo.Name)
        tick(0, pos.Name, True)
        check("ticked again, it goes along again and they are stacked as before",
              on(pos) == on(dia) and dia.AttachedTo == pos
              and (dia.Presentation.BoundBox.Center - drawn).Length < 1e-6,
              (on(pos), dia.AttachedTo and dia.AttachedTo.Name,
               dia.Presentation.BoundBox.Center, drawn))

        # ---- refused ----
        was = (on(dia), dia.Nominal.Value, dia.Type, dia.ReferenceKind, dia.Condition,
               dia.Plane, on(pos))
        pick(doc, body, hole_b, top)
        now = (on(dia), dia.Nominal.Value, dia.Type, dia.ReferenceKind, dia.Condition,
               dia.Plane, on(pos))
        check("a plane picked for a diameter is refused: nothing of it changes",
              now[:5] == was[:5] and now[5].isSame(was[5], 1e-9) and now[6] == was[6],
              (now, was))
        check("and the panel says that it was not taken, and why", len(refusal()) > 12,
              refusal())
        check("the button still waits", pick_button(0).isChecked())

        # ---- Esc ends the picking, not the panel ----
        escape(port())
        check("Esc ends the picking and leaves the panel up",
              panel() is not None and not pick_button(0).isChecked(),
              (panel(), pick_button(0) and pick_button(0).isChecked()))
        pick(doc, body, hole_b, wall_a)
        check("a selection after that changes nothing", centre(dia) == (30.0, 10.0),
              centre(dia))
        Gui.Selection.clearSelection()

        # ---- OK: one undo step ----
        press(QtWidgets.QDialogButtonBox.Ok)
        check("OK is one undo step for the diameter and the position",
              panel() is None and doc.UndoCount == steps + 1 and centre(dia) == (30.0, 10.0)
              and centre(pos) == (30.0, 10.0),
              (doc.UndoCount, steps, centre(dia), centre(pos)))
        doc.undo()
        pump(20)
        check("one undo puts both back, the value and the stack too",
              on(dia) == home[dia.Name] and on(pos) == home[pos.Name]
              and near(dia.Nominal.Value, 6) and dia.AttachedTo == pos
              and centre(dia) == (10.0, 10.0),
              (on(dia), on(pos), dia.Nominal, dia.AttachedTo and dia.AttachedTo.Name,
               centre(dia)))
        doc.redo()
        pump(20)
        check("one redo sets both again",
              centre(dia) == (30.0, 10.0) and centre(pos) == (30.0, 10.0)
              and near(dia.Nominal.Value, 8) and dia.AttachedTo == pos,
              (centre(dia), centre(pos), dia.Nominal))
        moved = {o.Name: on(o) for o in (pos, dia)}

        # ---- Cancel ----
        steps = doc.UndoCount
        double_click_object(dia)
        pick_button(0).click()
        pump(20)
        pick(doc, body, hole_b, wall_a)
        went = centre(dia) == (10.0, 10.0) and centre(pos) == (10.0, 10.0)
        press(QtWidgets.QDialogButtonBox.Cancel)
        check("Cancel puts back what was picked, of both, and leaves no undo step",
              went and panel() is None and on(dia) == moved[dia.Name]
              and on(pos) == moved[pos.Name] and near(dia.Nominal.Value, 8)
              and doc.UndoCount == steps,
              (went, on(dia), on(pos), dia.Nominal, doc.UndoCount, steps))
        Gui.Selection.clearSelection()

        # ---- the other side of a distance ----
        double_click_object(dist)
        ok = check("a distance's panel has a row and a Pick button for each side",
                   label(0) is not None and label(1) is not None and pick_button(0) is not None
                   and pick_button(1) is not None,
                   (label(0), label(1)))
        if ok:
            check("the rows say what each side is on",
                  dist.References[0][1][0] in label(0).text()
                  and dist.SecondReferences[0][1][0] in label(1).text(),
                  (label(0).text(), label(1).text()))
            pick_button(1).click()
            pump(20)
            first = on(dist)
            pick(doc, body, hole_b, right)
            check("the second side picked: measured to the other side of the part",
                  near(dist.Nominal.Value, 24) and on(dist) == first
                  and on(dist, "SecondReferences") != home[dist.Name]
                  and dist.Condition == "Ok",
                  (dist.Nominal, on(dist), on(dist, "SecondReferences"), dist.Condition))
            pick_button(0).click()
            pump(20)
            check("one button waits at a time",
                  pick_button(0).isChecked() and not pick_button(1).isChecked())
            pick(doc, body, hole_b, wall_b)
            check("the first side picked: from the other hole",
                  near(dist.Nominal.Value, 10) and centre(dist) == (30.0, 10.0),
                  (dist.Nominal, centre(dist)))
            press(QtWidgets.QDialogButtonBox.Ok)
        Gui.Selection.clearSelection()

        # ---- the face gone: missing, and Reattach ----
        # the hole is suppressed: its wall is no more
        hole_b.Suppress = True
        doc.recompute()
        pump(30)
        ok = check("with the hole suppressed the three are missing what they were on",
                   dia.ReferenceCondition == "Broken" and pos.ReferenceCondition == "Broken"
                   and dist.ReferenceCondition == "Broken" and dia.Condition != "Ok"
                   and pos.Condition != "Ok" and dist.Condition != "Ok"
                   and len(hole_b.Shape.Faces) == 8,
                   (dia.ReferenceCondition, pos.ReferenceCondition, dist.ReferenceCondition,
                    dia.Condition, pos.Condition, dist.Condition, len(hole_b.Shape.Faces)))
        lost = on(dia)
        lost_dist = (on(dist), dist.Nominal.Value)
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, dia.Name)
        pump(10)
        steps = doc.UndoCount
        Gui.runCommand("PMI_Reattach")
        pump(30)
        ok = check("Reattach on the diameter opens its panel, waiting for the pick",
                   panel() is not None and panel().property("annotation") == dia.Name
                   and pick_button(0) is not None and pick_button(0).isChecked(),
                   (panel() and panel().property("annotation"),
                    pick_button(0) and pick_button(0).isChecked()))
        if not ok:
            return
        check("the row shows it as missing",
              bool(label(0).property("lost")) and "missing" in label(0).text()
              and "?" not in label(0).text() and len(label(0).toolTip()) > 3,
              (label(0).text(), label(0).toolTip()))
        check("the position and the distance, lost with it, are listed, ticked",
              listed(0) == {pos.Name: True, dist.Name: True}, listed(0))
        check("what it was on is kept until a face is picked", on(dia) == lost, on(dia))
        # a click in the view on the first hole's wall
        view = Gui.ActiveDocument.ActiveView
        view.viewIsometric()
        view.fitAll()
        settle(0.5)
        wall = face_at(hole_b.Shape, wall_a)
        at = None
        for z in (9.0, 8.0, 9.5, 7.0):
            for deg in (135, 120, 150, 105, 165):
                p = V(10 + 3 * math.cos(math.radians(deg)), 10 + 3 * math.sin(math.radians(deg)), z)
                hover(p)
                if lit_element().endswith("." + wall) or lit_element() == wall:
                    at = p
                    break
            if at is not None:
                break
        if check("the first hole's wall is found under the pointer", at is not None,
                 lit_element()):
            click(at)
            check("a click on a face in the view puts the diameter there",
                  dia.Condition == "Ok" and centre(dia) == (10.0, 10.0)
                  and near(dia.Nominal.Value, 6),
                  (dia.Condition, dia.ConditionMessage, centre(dia), dia.Nominal, refusal()))
            check("the position with it, stacked; the distance's side too",
                  pos.Condition == "Ok" and on(pos) == on(dia) and dia.AttachedTo == pos
                  and dist.Condition == "Ok" and on(dist) == on(dia)
                  and near(dist.Nominal.Value, 30),
                  (pos.Condition, on(pos), dia.AttachedTo and dia.AttachedTo.Name,
                   dist.Condition, on(dist), dist.Nominal))
            check("the row is no longer shown as missing",
                  not label(0).property("lost") and "missing" not in label(0).text(),
                  label(0).text())
            # one that was missing when the panel opened, unticked: missing as before
            tick(0, dist.Name, False)
            check("unticked, the distance is missing as it was, on the suppressed hole's face",
                  (on(dist), dist.Nominal.Value) == lost_dist
                  and dist.ReferenceCondition == "Broken" and dist.Condition != "Ok"
                  and centre(dia) == (10.0, 10.0) and dia.Condition == "Ok",
                  (on(dist), dist.Nominal, lost_dist, dist.ReferenceCondition, dist.Condition,
                   centre(dia), refusal()))
            tick(0, pos.Name, False)
            check("the position unticked: missing as it was, the diameter by itself",
                  on(pos) == lost and pos.ReferenceCondition == "Broken"
                  and dia.AttachedTo is None and dia.Condition == "Ok"
                  and centre(dia) == (10.0, 10.0),
                  (on(pos), lost, pos.ReferenceCondition, dia.AttachedTo and dia.AttachedTo.Name,
                   dia.Condition, centre(dia), refusal()))
            tick(0, pos.Name, True)
            check("ticked again, it is with the diameter, stacked",
                  pos.Condition == "Ok" and on(pos) == on(dia) and dia.AttachedTo == pos,
                  (pos.Condition, on(pos), on(dia), dia.AttachedTo and dia.AttachedTo.Name))
        press(QtWidgets.QDialogButtonBox.Ok)
        check("OK is one undo step for all of it", doc.UndoCount == steps + 1,
              (doc.UndoCount, steps))
        Gui.Selection.clearSelection()
        hole_b.Suppress = False
        doc.recompute()
        pump(30)
        check("with the hole back, the distance left on it comes right by itself",
              dist.Condition == "Ok" and dist.ReferenceCondition == "Ok"
              and centre(dist) == (30.0, 10.0) and near(dist.Nominal.Value, lost_dist[1])
              and centre(dia) == (10.0, 10.0) and centre(pos) == (10.0, 10.0)
              and dia.Condition == "Ok" and pos.Condition == "Ok",
              (dist.Condition, dist.ReferenceCondition, centre(dist), dist.Nominal, on(dist),
               centre(dia), centre(pos), dia.Condition, pos.Condition))

        # ---- the right-click menu ----
        tree, where = tree_item(dia)
        if check("the diameter is in the tree", tree is not None):
            tree.setCurrentItem(tree.itemAt(where))
            pump(10)
            state["menu"] = "not asked"
            QtCore.QTimer.singleShot(600, lambda: answer_menu("Reattach"))
            QtWidgets.QApplication.sendEvent(
                tree.viewport(),
                QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                        tree.viewport().mapToGlobal(where)))
            settle(1.2)
            check("the right-click menu of an annotation has Reattach",
                  state["menu"] == "chosen", state["menu"])
            check("chosen, the panel is up and waits for the pick",
                  panel() is not None and panel().property("annotation") == dia.Name
                  and pick_button(0) is not None and pick_button(0).isChecked(),
                  panel() and panel().property("annotation"))
            press(QtWidgets.QDialogButtonBox.Cancel)
        Gui.Selection.clearSelection()

        # ---- saved, opened ----
        kept = {o.Name: (on(o), on(o, "SecondReferences") if o.Type == "Distance" else None)
                for o in (dia, dist)}
        kept[pos.Name] = (on(pos), None)
        path = os.path.join(OUT, "pmi-reattach.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        pump(20)
        doc = App.openDocument(path)
        pump(30)
        back = {}
        for name in kept:
            o = doc.getObject(name)
            back[name] = (on(o), on(o, "SecondReferences")
                          if getattr(o, "Type", "") == "Distance" else None)
        check("saved and opened again, they are on what was picked", back == kept, (back, kept))
        doc.recompute()
        bad = [(o.Name, o.Condition) for o in doc.Objects
               if getattr(o, "Condition", "Ok") != "Ok"]
        check("and nothing is missing or invalid after a recompute", not bad, bad)
        App.closeDocument(doc.Name)
        pump(20)

        # ---- a document from before ----
        import PMITests
        source = os.path.join(os.path.dirname(PMITests.__file__), "data",
                              "before-975-kinds.FCStd")
        if not check("the document from before is there", os.path.isfile(source), source):
            return
        path = os.path.join(OUT, "before-975-kinds.FCStd")
        shutil.copy(source, path)
        doc = App.openDocument(path)
        pump(40)
        old = doc.getObject("Diameter")
        bore = doc.getObject("Position")
        body = [o for o in doc.Objects if o.TypeId == "PartDesign::Body"][0]
        tip = body.Tip
        ok = check("its diameter of the bore is taken over, on the bore",
                   old is not None and bore is not None and len(on(old)) == 1
                   and near(old.Nominal.Value, 12) and centre(old) == (30.0, 20.0),
                   old and (on(old), old.Nominal, centre(old)))
        if not ok:
            return
        before = {o.Name: on(o) for o in (old, bore)}
        other = doc.addObject("Part::Box", "Other")
        other.Placement = App.Placement(V(0, 0, 50), App.Rotation())
        doc.recompute()
        pump(20)
        steps = doc.UndoCount
        double_click_object(old)
        check("its panel lists the others on the bore, the position among them",
              listed(0).get(bore.Name) is True, listed(0))
        pick_button(0).click()
        pump(20)
        pick(doc, body, tip, V(11, 8, 5))
        check("picked onto a pin hole: measured there, the position along",
              near(old.Nominal.Value, 6) and centre(old) == (8.0, 8.0)
              and on(bore) == on(old) and old.Condition == "Ok",
              (old.Nominal, centre(old), on(bore), on(old), old.Condition, refusal()))
        # with Ctrl: a second hole of the same size, then a face of another part
        Gui.Selection.addSelection(doc.Name, body.Name,
                                   "%s.%s" % (tip.Name, face_at(tip.Shape, V(55, 8, 5))))
        pump(10)
        two = on(old)
        check("a second pin hole added to the selection: the diameter is of the two",
              len(two) == 1 and len(two[0][1]) == 2 and near(old.Nominal.Value, 6)
              and old.Condition == "Ok" and not refusal(),
              (two, old.Nominal, old.Condition, old.ConditionMessage, refusal()))
        Gui.Selection.addSelection(doc.Name, other.Name, "Face1")
        pump(10)
        check("a face of another part added is refused: it stays on the two holes",
              on(old) == two and near(old.Nominal.Value, 6) and old.Condition == "Ok",
              (on(old), two, old.Nominal, old.Condition))
        check("and the panel says why", len(refusal()) > 12, refusal())
        press(QtWidgets.QDialogButtonBox.Ok)
        check("OK is one undo step there too", doc.UndoCount == steps + 1,
              (doc.UndoCount, steps))
        doc.undo()
        pump(20)
        check("and one undo puts them back on the bore",
              on(old) == before[old.Name] and on(bore) == before[bore.Name]
              and near(old.Nominal.Value, 12),
              (on(old), on(bore), old.Nominal))
        check("nothing reported as an error", not reported, reported[:3])
    except Exception:
        note("FAIL exception | " + traceback.format_exc())
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        App.Console.DetachObserver(observe)
    except Exception:
        pass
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
