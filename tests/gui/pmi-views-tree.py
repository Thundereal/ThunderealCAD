"""The annotations under their PMI views in the tree, and a PMI view's eye.

The user: "group dimension under pmi view, make a way to support
adding/removing dimension into pmi view", "the eye/space toggle only change
visibility and not trigger camera switch", "delete key will delete the
dimenion" (register 1127). A PartDesign Body with a width, a flatness and a
note, each of a colour of its own, and two PMI views. What is checked:

  - a script's change of Visibility, and its undo, while a PMI view is active
    is the document's, not that 3D view's alone;
  - the tree has each annotation under every PMI view it is in, and one in none
    straight under the group; all are members of the group, also after a drop;
  - dropped on a PMI view it is in that too, one dragged from another view in
    both; dropped on the group it leaves the view its line stood under, and
    "Remove from" in the line's menu does the same; one undo step each; a drop
    on another part's group leaves nothing half done;
  - a PMI view deleted, its annotations stay, back under the group; an
    annotation deleted is gone from every view;
  - with no view active the eye of a view shows and hides its annotations, but
    none that another view that is on has, nor one in no view; the camera
    stays;
  - with one active its annotations show and no others; another view switched
    on beside it adds its own; the document's Visibility is as it was; let go,
    everything is as it was;
  - none is drawn twice, and hiding a view does not hide what is in another;
  - "Go to saved camera" turns the 3D view and makes nothing active; "Save
    current camera" gives the view the 3D view's camera, one undo step;
  - a line of the tree under the pointer, of an annotation or of a view, lights
    the label;
  - saved and opened again the tree is the same, the views folded as they were.

  scripts/gui-test.sh tests/gui/pmi-views-tree.py /tmp/pmi-views-tree
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGLWidgets, QtTest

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


told = []


def observe(notifier, msg, level):
    told.append(msg.strip())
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


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump(20)
            return True
    return False


def make_part(doc, name):
    body = doc.addObject("PartDesign::Body", name)
    box = body.newObjectAt("PartDesign::AdditiveBox", name + "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    hole = body.newObjectAt("PartDesign::SubtractiveCylinder", name + "Hole")
    hole.Radius, hole.Height = 3, 10
    hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
    doc.recompute()
    return body, hole


COLOURS = {"Dimension": (200, 0, 0), "Tolerance": (0, 150, 0), "Note": (150, 0, 200)}


def tree():
    for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def items(obj):
    """The tree's lines of an object, each with the text of the line above it.
    As the model's indexes: a tree item in Python goes with its line, and the
    tree makes its lines anew"""
    m = tree().model()
    found = m.match(m.index(0, 0), Qt.DisplayRole, obj.Label, -1,
                    Qt.MatchExactly | Qt.MatchRecursive)
    return [(i.parent().data() if i.parent().isValid() else "", QtCore.QPersistentModelIndex(i))
            for i in found]


def under(obj):
    tree().expandAll()
    pump(20)
    return sorted(above for above, _i in items(obj))


def line(obj, above):
    tree().expandAll()
    pump(20)
    return next(i for a, i in items(obj) if a == above)


def select(*lines):
    t = tree()
    t.clearSelection()
    for i in lines:
        t.selectionModel().select(QtCore.QModelIndex(i), QtCore.QItemSelectionModel.Select
                                  | QtCore.QItemSelectionModel.Rows)
    pump(10)


def drop(lines, target):
    """The lines dragged and let go on another, as the tree's own drag does; no
    lines: those selected already"""
    t = tree()
    if lines:
        select(*lines)
    t.scrollTo(QtCore.QModelIndex(target))
    pump(10)
    data = QtCore.QMimeData()
    data.setData("application/x-qabstractitemmodeldatalist", QtCore.QByteArray(b"x"))
    at = QtCore.QPointF(t.visualRect(QtCore.QModelIndex(target)).center())
    action = Qt.MoveAction
    for kind in (QtGui.QDragEnterEvent, QtGui.QDragMoveEvent):
        e = kind(at.toPoint(), Qt.MoveAction | Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(t.viewport(), e)
        if e.isAccepted():
            action = e.dropAction()
    e = QtGui.QDropEvent(at, Qt.MoveAction | Qt.CopyAction, data, Qt.LeftButton, Qt.NoModifier)
    e.setDropAction(action)
    QtWidgets.QApplication.sendEvent(t.viewport(), e)
    # Qt's own drag is over with this: the tree makes no line while one is on.
    # By hand it never is, startDrag() of the tree starts a drag of its own
    QtWidgets.QApplication.sendEvent(t.viewport(), QtGui.QDragLeaveEvent())
    settle(0.4)


def menu_of(item, choose=None):
    """The right-click menu of a line: its entries' names; one chosen if asked"""
    t = tree()
    t.scrollTo(QtCore.QModelIndex(item))
    select(item)
    t.selectionModel().setCurrentIndex(QtCore.QModelIndex(item),
                                       QtCore.QItemSelectionModel.NoUpdate)
    where = t.visualRect(QtCore.QModelIndex(item)).center()
    got = []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        got.extend((a.objectName(), a.text()) for a in menu.actions())
        chosen = next((a for a in menu.actions() if choose and a.objectName() == choose), None)
        menu.close()
        if chosen is not None:
            chosen.trigger()
    QtCore.QTimer.singleShot(500, look)
    QtWidgets.QApplication.sendEvent(
        t.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                              t.viewport().mapToGlobal(where)))
    settle(0.9)
    return got


def status():
    """What the status bar says: its labels' texts"""
    return " | ".join(w.text() for w in Gui.getMainWindow().statusBar().findChildren(
        QtWidgets.QLabel) if w.text())


def space(*objs):
    """Space on the objects, selected in the tree"""
    select(*[items(o)[0][1] for o in objs])
    Gui.runCommand("Std_ToggleVisibility")
    settle(0.3)


def drawn():
    """Which annotations the 3D view shows, by their colours, and how many
    pixels of each"""
    Gui.Selection.clearSelection()
    Gui.Selection.clearPreselection()
    settle(0.4)
    port = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget)
            if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()][0]
    gl = port.findChildren(QtOpenGLWidgets.QOpenGLWidget)
    img = (gl[0] if gl else port).grabFramebuffer()
    counts = dict.fromkeys(COLOURS, 0)
    for y in range(0, img.height()):
        for x in range(0, img.width()):
            c = QtGui.QColor(img.pixel(x, y))
            for name, rgb in COLOURS.items():
                if max(abs(c.red() - rgb[0]), abs(c.green() - rgb[1]),
                       abs(c.blue() - rgb[2])) < 20:
                    counts[name] += 1
    return {n: k for n, k in counts.items() if k > 10}


def shown():
    return sorted(drawn())


def camera():
    return Gui.ActiveDocument.ActiveView.getCameraOrientation()


def same(a, b):
    return a.isSame(b, 1e-6)


def run():
    try:
        App.Console.AttachObserver(observe)
        main = Gui.getMainWindow()
        main.showNormal()
        main.resize(1280, 800)
        VIEW.SetInt("AntiAliasing", 0)
        pump(30)
        doc = App.newDocument("PMIViewsTree")
        doc.UndoMode = 1
        body, tip = make_part(doc, "Body")
        Gui.activateWorkbench("PMIWorkbench")
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        pump(20)
        cam = view.getCameraNode()
        cam.height.setValue(cam.height.getValue() * 1.6)
        settle(0.5)

        def make(command, kind, *points):
            pick(doc, body, tip, *points)
            Gui.runCommand(command)
            pump(20)
            made = newest(doc, kind)
            if Gui.Control.activeDialog():
                press(QtWidgets.QDialogButtonBox.Ok)
            Gui.Selection.clearSelection()
            made.ViewObject.Color = tuple(v / 255.0 for v in COLOURS[made.Name])
            return made

        width = make("PMI_Dimension", "PMI::Dimension", V(0, 5, 5), V(40, 5, 5))
        flat = make("PMI_GeometricTolerance", "PMI::GeometricTolerance", V(5, 5, 10))
        text = make("PMI_Note", "PMI::Note", V(5, 0, 5))
        pmi = width.getParentGroup()

        def new_view(name, standard, *members):
            v = doc.addObject("PMI::View", name)
            pmi.addObject(v)
            v.Standard = standard
            v.AnnotationPlane = False
            for m in members:
                m.Views = m.Views + [v]
            return v

        top = new_view("Plan", "Top", width, flat)
        front = new_view("Elevation", "Front", width)
        doc.recompute()
        settle(0.5)
        every = sorted(COLOURS)
        check("all three are drawn to begin with", shown() == every, drawn())
        once = drawn()

        # ---- a script's Visibility while a view is active is the document's ----
        view.setActiveObject("pmiview", top)
        settle(0.5)
        doc.openTransaction("Hide")
        flat.Visibility = False
        doc.commitTransaction()
        settle(0.3)
        check("a script's Visibility while a PMI view is active reaches the document",
              flat.Visibility is False and flat.ViewObject.Visibility is False,
              (flat.Visibility, flat.ViewObject.Visibility))
        check("and its annotation still shows where that view is active",
              shown() == ["Dimension", "Tolerance"], drawn())
        view.setActiveObject("pmiview", None)
        settle(0.5)
        check("let go, it is hidden as the script had it", shown() == ["Dimension", "Note"],
              drawn())
        doc.undo()
        settle(0.3)
        check("the undo brings it back", flat.Visibility and shown() == every,
              (flat.Visibility, drawn()))

        # ---- the tree ----
        check("each annotation stands under every view it is in, one in none under the group",
              under(width) == ["Elevation", "Plan"] and under(flat) == ["Plan"]
              and under(text) == [pmi.Label], (under(width), under(flat), under(text)))
        steps = doc.UndoCount
        drop([line(text, pmi.Label)], items(front)[0][1])
        check("dropped on a PMI view it is in it, and a member of the group still",
              text.Views == [front] and text in pmi.Group and under(text) == ["Elevation"],
              (text.Views, text in pmi.Group, under(text)))
        check("one undo step", doc.UndoCount == steps + 1, (steps, doc.UndoCount))
        drop([line(flat, "Plan")], items(front)[0][1])
        check("dragged from a view to another it is in both",
              flat.Views == [top, front] and under(flat) == ["Elevation", "Plan"],
              (flat.Views, under(flat)))
        drop([line(flat, "Elevation"), line(text, "Elevation")], items(pmi)[0][1])
        check("dropped on the group, two at once, they leave the view their lines stood under",
              flat.Views == [top] and text.Views == [] and text in pmi.Group
              and flat in pmi.Group and under(text) == [pmi.Label],
              (flat.Views, text.Views, under(flat), under(text)))
        check("one undo step for both", doc.UndoCount == steps + 3, (steps, doc.UndoCount))
        got = menu_of(line(width, "Plan"), "PMIRemoveFromView")
        check('the menu of a line under a view has Remove from "Plan"',
              ("PMIRemoveFromView", 'Remove from "Plan"') in got, got)
        check("which takes it out of that one alone", width.Views == [front]
              and under(width) == ["Elevation"], (width.Views, under(width)))
        doc.undo()
        settle(0.3)
        got = menu_of(line(text, pmi.Label))
        check("the line of one in no view has no such entry",
              "PMIRemoveFromView" not in [n for n, _t in got], got)
        check("undone, it is under both again", under(width) == ["Elevation", "Plan"],
              under(width))
        # one that stands under two views, dragged out by one line, then by both
        drop([line(width, "Plan")], items(pmi)[0][1])
        said = status()
        check("dragged out by one of its two lines it leaves that view alone, and that is said",
              width.Views == [front] and under(width) == ["Elevation"] and "Plan" in said
              and "Elevation" not in said, (width.Views, under(width), said))
        doc.undo()
        settle(0.3)
        # both its lines are selected by selecting it in the 3D view; by hand
        # one of them at a time is, they are one and the same there
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, body.Name, width.Name + ".")
        settle(0.6)
        drop([], items(pmi)[0][1])
        said = status()
        check("by both it leaves both, and that is said", width.Views == []
              and under(width) == [pmi.Label] and "Plan" in said and "Elevation" in said,
              (width.Views, under(width), said))
        doc.undo()
        settle(0.3)
        check("one undo brings both back", sorted(v.Name for v in width.Views)
              == ["Elevation", "Plan"], width.Views)

        # ---- the eye, no view active ----
        before = camera()
        space(top)
        check("a view's eye off hides its annotation that no other view has",
              shown() == ["Dimension", "Note"], drawn())
        space(front)
        check("with the other off too, the one both have goes; one in no view stays",
              shown() == ["Note"], drawn())
        width.Visibility = False
        space(front)
        check("switched on it shows each of its annotations", shown() == ["Dimension", "Note"],
              drawn())
        space(top)
        check("both on, all are there", shown() == every, drawn())
        check("and the camera never turned", same(camera(), before), (camera(), before))
        check("none is drawn twice", all(abs(drawn()[n] - once[n]) <= 0.1 * once[n] + 5
                                         for n in every), (once, drawn()))

        # ---- what stays by another view's eye is said (1256) ----
        def by_hand(*objs):
            """The menu entry's own action, as Space does; what is said then"""
            select(*[items(o)[0][1] for o in objs])
            del told[:]
            # It is off until the program looks at the selection the next time
            action = Gui.Command.get("Std_ToggleVisibility").getAction()[0]
            settle(1.0)
            check("the entry is on", action.isEnabled(), action.text())
            action.trigger()
            settle(0.4)
            return [t for t in told if "visible" in t]

        stays = "1 annotation of Plan stays visible: it is in Elevation too."
        got = by_hand(top)
        check("a view's eye put off by hand, what another view keeps is said, once",
              len(got) == 1 and got[0].endswith(stays) and shown() == ["Dimension", "Note"],
              (got, drawn()))
        got = by_hand(top)
        check("put on it says nothing", got == [] and shown() == every, (got, drawn()))
        got = by_hand(top, front)
        check("both put off together nothing stays, and nothing is said",
              got == [] and shown() == ["Note"], (got, drawn()))
        by_hand(top, front)
        # The eye itself: a picture on the line, its place found by clicking along it
        t = tree()
        at = QtCore.QModelIndex(items(top)[0][1])
        t.scrollTo(at)
        pump(10)
        box = t.visualRect(at)
        del told[:]
        for x in range(box.left() + 2, box.right(), 5):
            QtTest.QTest.mouseClick(t.viewport(), Qt.LeftButton, Qt.NoModifier,
                                    QtCore.QPoint(x, box.center().y()))
            pump(5)
            if not top.Visibility:
                break
        settle(0.4)
        got = [m for m in told if "visible" in m]
        check("a click on the eye says it too, once",
              not top.Visibility and len(got) == 1 and got[0].endswith(stays),
              (top.Visibility, got))
        top.Visibility = True
        settle(0.3)
        del told[:]
        space(top)
        space(top)
        top.Visibility = False
        top.Visibility = True
        settle(0.3)
        check("by a script nothing is said", [t for t in told if "visible" in t] == [], told)
        check("all are there again", shown() == every, drawn())

        # ---- the eye in a step, undone: one hidden by hand before stays so ----
        width.Visibility = False
        doc.openTransaction("Plan off")
        top.Visibility = False
        doc.commitTransaction()
        settle(0.3)
        check("a view switched off in a step hides what only it has",
              shown() == ["Note"] and not flat.Visibility, drawn())
        doc.undo()
        settle(0.3)
        check("undone, that is back, and the one hidden by hand is not",
              top.Visibility and flat.Visibility and not width.Visibility
              and shown() == ["Note", "Tolerance"], (flat.Visibility, width.Visibility, drawn()))
        doc.openTransaction("Plan on")
        top.Visibility = False
        top.Visibility = True
        doc.commitTransaction()
        settle(0.3)
        check("switched on it shows that one too", width.Visibility and shown() == every, drawn())
        doc.undo()
        settle(0.3)
        check("undone, it is hidden as it was by hand", not width.Visibility
              and shown() == ["Note", "Tolerance"], (width.Visibility, drawn()))
        width.Visibility = True
        settle(0.3)

        # ---- the eye, a view active ----
        doc.saveAs(os.path.join(OUT, "eyes.FCStd"))
        settle(0.3)
        was = {o.Name: (o.Visibility, o.ViewObject.Visibility)
               for o in (width, flat, text, top, front)}
        front.ViewObject.doubleClicked()
        settle(0.6)
        check("a double click makes it active: its annotations and no others",
              view.getActiveObject("pmiview") == front and shown() == ["Dimension"], drawn())
        turned = camera()
        space(top)
        check("another view switched on beside it adds its own, the camera stays",
              shown() == ["Dimension", "Tolerance"] and same(camera(), turned),
              (drawn(), camera()))
        space(text)
        check("so does the eye of one in no view", shown() == every, drawn())
        space(top)
        check("switched off again it takes its own away, not what the active one has",
              shown() == ["Dimension", "Note"], drawn())
        now = {o.Name: (o.Visibility, o.ViewObject.Visibility)
               for o in (width, flat, text, top, front)}
        check("nothing of the document changed by it", now == was, (was, now))
        check("and it does not count as changed", not Gui.getDocument(doc.Name).Modified)
        space(top, body)
        check("Space on a view and the Body together: the view's in this 3D view alone, the "
              "Body's in the document", top.Visibility and not body.Visibility
              and top.ViewObject.isVisible() and not body.ViewObject.isVisible(),
              (top.Visibility, top.ViewObject.isVisible(), body.Visibility))
        space(top, body)
        check("and back", top.Visibility and body.Visibility and not top.ViewObject.isVisible(),
              (top.Visibility, top.ViewObject.isVisible(), body.Visibility))
        view.setActiveObject("pmiview", None)
        settle(0.6)
        check("let go, all is as it was", shown() == every, drawn())

        # ---- the two cameras ----
        view.viewIsometric()
        settle(0.6)
        menu_of(items(top)[0][1], "PMIGoToCamera")
        check("Go to saved camera turns the 3D view and makes nothing active",
              same(camera(), top.Camera.Rotation) and view.getActiveObject("pmiview") is None
              and shown() == every, (camera(), top.Camera.Rotation, drawn()))
        view.viewIsometric()
        settle(0.6)
        steps, old = doc.UndoCount, top.Camera
        menu_of(items(top)[0][1], "PMISaveCamera")
        check("Save current camera gives it the 3D view's, one undo step",
              same(top.Camera.Rotation, camera()) and doc.UndoCount == steps + 1,
              (top.Camera.Rotation, camera(), steps, doc.UndoCount))
        doc.undo()
        settle(0.3)
        check("undone, it looks as it did", top.Camera.isSame(old, 1e-9), top.Camera)

        # ---- made from a slant, saved straight (1272) ----
        face = [i + 1 for i, f in enumerate(tip.Shape.Faces)
                if isinstance(f.Surface, Part.Plane) and abs(f.normalAt(0, 0).x) > 0.99]
        aside = doc.addObject("PMI::View", "Aside")
        pmi.addObject(aside)
        aside.AnnotationPlane = False
        aside.Camera = App.Placement(App.Vector(), camera())
        across = doc.addObject("PMI::Dimension", "Across")
        pmi.addObject(across)
        across.Type = "Width"
        across.References = [(tip, ["Face%d" % i for i in face])]
        across.Views = [aside]
        doc.recompute()

        def toward():
            return across.Plane.Rotation.multVec(App.Vector(0, 0, 1))

        settle(0.3)
        first = toward()
        view.viewFront()
        settle(0.6)
        steps = doc.UndoCount
        menu_of(items(aside)[0][1], "PMISaveCamera")
        check("a view made from a slant and saved from the front: a width in it faces the reader",
              across.Condition == "Ok" and first.isEqual(App.Vector(0, 0, 1), 1e-6)
              and toward().isEqual(App.Vector(0, -1, 0), 1e-6) and doc.UndoCount == steps + 1,
              (across.State, first, toward(), doc.UndoCount - steps))
        doc.removeObject(across.Name)
        doc.removeObject(aside.Name)
        doc.recompute()
        settle(0.3)

        # ---- lit from the tree ----
        t = tree()
        for name, obj, lit in (("an annotation's line under a view", line(flat, "Plan"),
                                "Tolerance"),
                               ("an annotation's line under the group", line(text, pmi.Label),
                                "Note"),
                               ("a view's line", items(top)[0][1], "Tolerance")):
            full = drawn()[lit]
            t.scrollTo(QtCore.QModelIndex(obj))
            rect = t.visualRect(QtCore.QModelIndex(obj))
            for d in (6, 3, 0):
                # on its text: on the eye and the icon the tree lights nothing
                at = t.viewport().mapToGlobal(QtCore.QPoint(rect.left() + 75 + d,
                                                            rect.center().y()))
                QtGui.QCursor.setPos(at)
                QtTest.QTest.mouseMove(main.windowHandle(), main.mapFromGlobal(at))
                settle(0.3)
            settle(0.7)
            port = [w for w in main.findChildren(QtWidgets.QWidget)
                    if "View3DInventorViewer" in w.metaObject().className() and w.isVisible()][0]
            gl = port.findChildren(QtOpenGLWidgets.QOpenGLWidget)[0]
            img, rgb = gl.grabFramebuffer(), COLOURS[lit]
            left = sum(1 for y in range(img.height()) for x in range(img.width())
                       if all(abs(a - b) < 20 for a, b in zip(
                           QtGui.QColor(img.pixel(x, y)).getRgb()[:3], rgb)))
            check("%s under the pointer lights the label" % name, left < 0.3 * full, (full, left))
        Gui.Selection.clearPreselection()

        # ---- deleting ----
        steps = doc.UndoCount
        select(items(front)[0][1])
        Gui.runCommand("Std_Delete")
        settle(0.4)
        check("a view deleted, its annotation stays, under the other view it is in",
              doc.getObject("Elevation") is None and doc.getObject(width.Name) is not None
              and width.Views == [top] and under(width) == ["Plan"], (width.Views, under(width)))
        select(items(top)[0][1])
        Gui.runCommand("Std_Delete")
        settle(0.4)
        check("the last one deleted, they are back under the group, none lost",
              under(width) == [pmi.Label] and under(flat) == [pmi.Label]
              and all(o in pmi.Group for o in (width, flat, text)),
              (under(width), under(flat), [o.Name for o in pmi.Group]))
        doc.undo()
        doc.undo()
        settle(0.4)
        top, front = doc.getObject("Plan"), doc.getObject("Elevation")
        check("undone, the tree is as it was", under(width) == ["Elevation", "Plan"]
              and under(flat) == ["Plan"], (under(width), under(flat)))
        select(line(flat, "Plan"))
        Gui.runCommand("Std_Delete")
        settle(0.4)
        check("Delete on a line under a view deletes the annotation",
              doc.getObject("Tolerance") is None and tree().findItems(
                  "Tolerance", Qt.MatchExactly | Qt.MatchRecursive, 0) == [])
        doc.undo()
        settle(0.4)

        # ---- saved and opened ----
        for v in (top, front):
            for _a, i in items(v):
                tree().collapse(QtCore.QModelIndex(i))
        pump(20)
        path = os.path.join(OUT, "tree.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        settle(0.5)
        doc = App.openDocument(path)
        settle(1.0)
        folded = [tree().isExpanded(QtCore.QModelIndex(i)) for v in ("Plan", "Elevation")
                  for _a, i in items(doc.getObject(v))]
        width, flat = doc.getObject("Dimension"), doc.getObject("Tolerance")
        check("opened again, the views are folded as they were", not any(folded), folded)
        check("and the tree is the same", under(width) == ["Elevation", "Plan"]
              and under(flat) == ["Plan"], (under(width), under(flat)))
        check("opening it left the document unchanged", not Gui.getDocument(doc.Name).Modified)
        check("nothing was reported as an error", not reported, reported[:3])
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
    if w is not None and not state.get("asked"):
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
