"""Where a PMI view cuts the part open, set in the 3D view (register 1306).

A plate with a hole, and a PMI view that looks at its front, in two 3D views.
Set Up Clipping, from the view's menu in the tree:

  - makes the PMI view active and cuts the part through its middle, facing the
    reader, or through a hole that was selected; one that has a plane keeps it;
  - the arrow and a ring of the handle, dragged with the mouse, move the cut
    and tilt it, each drag one undo step; the camera stays where the user has
    turned it; the other 3D view is cut the same and has no handle;
  - Position, Tilt, Flip Side, Face the Reader, Through Selected, Start Over and
    the switch do what they say, one undo step each;
  - Shift+Esc keeps it and Cancel puts back the plane, the clip and what was
    active, and leaves no step;
  - an annotation's panel that is up is taken as with OK, and a double click on an
    annotation goes on to it the same way; beside another panel the entry is grey;
  - no handle and no panel is left when it is over: also when the PMI view is
    let go or deleted, or the document closed, while it is up.

  scripts/gui-test.sh tests/gui/pmi-clip-on-screen.py /tmp/pmi-clip
"""

import math
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("UseSpinningAnimations", False)
V = App.Vector
FRONT = App.Rotation(V(1, 0, 0), 90)
Z = V(0, 0, 1)
MIDDLE = V(50, 30, 10)
# The panels' floor (tests/gui/pmi-panel-width.py)
MOST = 240


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.4):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def main():
    return Gui.getMainWindow()


def panel():
    for w in main().findChildren(QtWidgets.QWidget, "PMITaskClip"):
        if w.isVisible():
            return w
    return None


def field(name):
    return panel().findChild(QtWidgets.QWidget, name)


def push(name):
    field(name).click()
    settle(0.2)


def type_in(name, text):
    box = field(name)
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    QtTest.QTest.keyClick(box, Qt.Key_Return)
    settle(0.2)


def callouts():
    """The annotations' panels that are up"""
    return [w for w in main().findChildren(QtWidgets.QWidget, "PMITaskCallout")
            if w.isVisible()]


def button(which):
    for box in main().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle()
            return True
    return False


def tree():
    for t in main().findChildren(QtWidgets.QTreeWidget):
        if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible():
            return t
    return None


def from_menu(obj):
    """Set Up Clipping, chosen from the menu of the PMI view's line in the tree"""
    t = tree()
    t.expandAll()
    settle(0.3)
    found = t.model().match(t.model().index(0, 0), Qt.DisplayRole, obj.Label, -1,
                            Qt.MatchExactly | Qt.MatchRecursive)
    item = QtCore.QPersistentModelIndex(found[0])
    t.scrollTo(QtCore.QModelIndex(item))
    t.setCurrentIndex(QtCore.QModelIndex(item))
    settle(0.2)
    where = t.visualRect(QtCore.QModelIndex(item)).center()
    got, said = [], []

    def look():
        menu = QtWidgets.QApplication.activePopupWidget()
        if not isinstance(menu, QtWidgets.QMenu):
            return
        got.extend(a for a in menu.actions() if a.objectName() == "PMISetUpClipping")
        said.extend(a.text() for a in got)
        menu.close()
        if got and got[0].isEnabled():
            got[0].trigger()

    QtCore.QTimer.singleShot(500, look)
    QtWidgets.QApplication.sendEvent(
        t.viewport(), QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, where,
                                              t.viewport().mapToGlobal(where)))
    settle(0.9)
    return said[0] if said else None


def handles(gview):
    """The handles of a clipping plane in that 3D view"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("ClipDragger"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(gview.getViewer().getSoRenderManager().getSceneGraph())
    return search.getPaths().getLength()


def cut_of(gview):
    """The clipping planes of that 3D view: each the side that stays, and how far"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("ClipPlane"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(gview.getViewer().getSoRenderManager().getSceneGraph())
    out = []
    for i in range(search.getPaths().getLength()):
        node = coin.cast(search.getPaths()[i].getTail(), "SoClipPlane")
        p = node.plane.getValue()
        out.append((V(*p.getNormal().getValue()), p.getDistanceFromOrigin()))
    return out


def dragger_at(gview, x, y):
    """The name of the handle's part under a pixel of the 3D view, y up"""
    from pivy import coin

    rm = gview.getViewer().getSoRenderManager()
    a = coin.SoRayPickAction(rm.getViewportRegion())
    a.setPoint(coin.SbVec2s(int(round(x)), int(round(y))))
    # As a press has it: a ring's end is as near to an arrow's as this
    a.setRadius(5)
    a.apply(rm.getSceneGraph())
    p = a.getPickedPoint()
    if p is None:
        return None
    path = coin.cast(p.getPath(), "SoFullPath")
    names = [path.getNode(i).getTypeId().getName().getString() for i in range(path.getLength())]
    for name in ("TPlanarDragger", "TDragger", "RDragger"):
        if name in names:
            return name
    return None


def grab(gview, at, direction, kind):
    """A pixel of the handle's part `kind`, the nearest to the ray from `at` along
    `direction` as it shows: (x, y), y up. Not on the part's rim: the mouse goes by
    whole points, and one is two pixels on some screens"""
    x0, y0 = gview.getPointOnViewport(at)
    x1, y1 = gview.getPointOnViewport(at + direction * 10)
    n = math.hypot(x1 - x0, y1 - y0)
    # as far as a whole point may be off; none where a point is a pixel, the arrow is thin
    rim = math.ceil(2 * (gview.graphicsView().devicePixelRatioF() - 1))
    ux, uy = (x1 - x0) / n, (y1 - y0) / n
    best = []
    for r in range(100, 14, -1):
        for a in range(-6, 7):
            x, y = x0 + r * ux - a * uy, y0 + r * uy + a * ux
            x, y = int(round(x)), int(round(y))
            if all(dragger_at(gview, x + i, y + j) == kind
                   for i, j in ((0, 0), (-rim, 0), (rim, 0), (0, -rim), (0, rim))):
                best.append((abs(a), -r, x, y))
    return min(best)[2:] if best else None


def mouse(gview, points):
    """The left button pressed at the first pixel, moved over the others, released"""
    w = gview.graphicsView()
    if hasattr(w, "viewport"):
        w = w.viewport()
    ratio, high = w.devicePixelRatioF(), gview.getSize()[1]
    # to the window's handle: the desktop's own pointer never moves
    top = w.window()
    window = top.windowHandle()
    at = [top.mapFromGlobal(w.mapToGlobal(
        QtCore.QPoint(int(round(x / ratio)), int(round((high - 1 - y) / ratio)))))
          for x, y in points]
    QtTest.QTest.mouseMove(window, at[0] + QtCore.QPoint(2, 0))
    settle(0.1)
    QtTest.QTest.mouseMove(window, at[0])
    settle(0.1)
    QtTest.QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, at[0])
    settle(0.1)
    for p in at[1:]:
        QtTest.QTest.mouseMove(window, p)
        settle(0.08)
    QtTest.QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, at[-1])
    settle(0.3)


def marked(doc):
    """What a recompute is wanted for"""
    return [o.Name for o in doc.Objects if "Touched" in o.State]


def camera(gview):
    c = gview.getCameraNode()
    return (tuple(c.position.getValue().getValue()) + tuple(c.orientation.getValue().getValue())
            + (c.height.getValue(),))


def near(one, other, by=1e-4):
    return len(one) == len(other) and all(abs(a - b) < by for a, b in zip(one, other))


def side(pmi):
    return pmi.ClipPlane.Rotation.multVec(Z)


def through(pmi, point):
    return abs(side(pmi).dot(pmi.ClipPlane.Base - point)) < 1e-4


def model():
    doc = App.newDocument("ClipOnScreen")
    doc.UndoMode = 1
    plate = doc.addObject("Part::Box", "Plate")
    plate.Length, plate.Width, plate.Height = 100, 60, 20
    drill = doc.addObject("Part::Cylinder", "Drill")
    drill.Radius, drill.Height = 6, 30
    drill.Placement.Base = V(20, 15, -5)
    part = doc.addObject("Part::Cut", "Part")
    part.Base, part.Tool = plate, drill
    pmi = doc.addObject("PMI::AnnotationSet", "PMI")
    pmi.Part = part
    front = doc.addObject("PMI::View", "Front")
    other = doc.addObject("PMI::View", "Other")
    for one in (front, other):
        pmi.addObject(one)
        one.Camera = App.Placement(MIDDLE, FRONT)
        one.Height = 120
    doc.recompute()
    doc.clearUndos()
    gview = Gui.ActiveDocument.ActiveView
    gview.setCameraType("Orthographic")
    settle()
    return doc, part, front, other, gview


def turned(gview):
    """As the user turns the 3D view, to see the cut from the side"""
    gview.setCameraOrientation(App.Rotation(V(0.55, 0.16, 0.21), 66).Q)
    Gui.SendMsgToActiveView("ViewFit")
    settle()


def hole_of(part):
    return next("Face%d" % (i + 1) for i, f in enumerate(part.Shape.Faces)
                if f.Surface.TypeId == "Part::GeomCylinder")


def drags(doc, front, gview, second):
    turned(gview)
    was, start, steps = camera(gview), front.ClipPlane, doc.UndoCount
    away = -side(front)
    pixel = grab(gview, start.Base, away, "TDragger")
    if not check("the arrow of the cut's direction is there to take", pixel):
        return
    x0, y0 = gview.getPointOnViewport(start.Base)
    x1, y1 = gview.getPointOnViewport(start.Base + away * 12)
    mouse(gview, [(pixel[0] + (x1 - x0) * k / 8, pixel[1] + (y1 - y0) * k / 8)
                  for k in range(9)])
    moved = front.ClipPlane
    by = (moved.Base - start.Base).dot(away)
    check("dragged, the cut moves along its direction", 8 < by < 16, (by, pixel, (x0, y0)))
    check("and stays as it was turned", moved.Rotation.isSame(start.Rotation, 1e-6))
    check("one drag is one undo step", doc.UndoCount == steps + 1, doc.UndoCount - steps)
    check("the camera is where the user turned it", near(camera(gview), was))
    check("dragged, nothing waits for a recompute", not marked(doc), marked(doc))
    check("Position has it", abs(field("PMIClipPosition").property("rawValue")
                                 - moved.Base.dot(away)) < 0.01,
          field("PMIClipPosition").property("rawValue"))
    check("the other 3D view is cut the same, and has no handle",
          any(near(tuple(n), tuple(away), 1e-5) and abs(d - moved.Base.dot(away)) < 1e-3
              for n, d in cut_of(second)) and handles(second) == 0 and handles(gview) == 1,
          (cut_of(second), handles(second), handles(gview)))
    doc.undo()
    settle(0.2)
    check("undone, the cut and the handle are back",
          front.ClipPlane.isSame(start, 1e-9) and panel()
          and grab(gview, start.Base, away, "TDragger"), front.ClipPlane)
    check("undone, nothing waits for a recompute", not marked(doc), marked(doc))
    doc.redo()
    settle(0.2)
    check("and redone there again", front.ClipPlane.isSame(moved, 1e-9), front.ClipPlane)
    check("nor redone", not marked(doc), marked(doc))

    was, start, steps = camera(gview), front.ClipPlane, doc.UndoCount
    right, up = (start.Rotation.multVec(V(*d)) for d in ((1, 0, 0), (0, 1, 0)))
    ring = None
    for d in (right, -right, up, -up):
        ring = ring or grab(gview, start.Base, (d + away).normalize(), "RDragger")
    if not check("a ring is there to take", ring):
        return
    cx, cy = gview.getPointOnViewport(start.Base)
    mouse(gview, [(cx + (ring[0] - cx) * math.cos(a) - (ring[1] - cy) * math.sin(a),
                   cy + (ring[0] - cx) * math.sin(a) + (ring[1] - cy) * math.cos(a))
                  for a in (0.05 * k for k in range(9))])
    tilt = math.degrees(side(front).getAngle(side_of(start)))
    check("a ring dragged tilts it", 3 < tilt < 60, tilt)
    check("about where the handle stands", (front.ClipPlane.Base - start.Base).Length < 1e-3,
          front.ClipPlane.Base - start.Base)
    check("one undo step, and the camera stays",
          doc.UndoCount == steps + 1 and near(camera(gview), was), doc.UndoCount - steps)
    tilts = [field(n).property("rawValue") for n in ("PMIClipTiltUp", "PMIClipTiltSide")]
    check("Tilt has it", abs(math.hypot(*tilts) - tilt) < 2, (tilts, tilt))
    check("and the line for a tilted cut is there", "Tilted" in field("PMIClipHint").text())


def side_of(plane):
    return plane.Rotation.multVec(Z)


def numbers(doc, part, front, gview):
    def one_step(name, act):
        steps, was = doc.UndoCount, camera(gview)
        act()
        check(name + ": one undo step, the camera stays",
              doc.UndoCount == steps + 1 and near(camera(gview), was), doc.UndoCount - steps)
        check(name + ": nothing waits for a recompute", not marked(doc), marked(doc))

    one_step("Face the Reader", lambda: push("PMIClipFace"))
    check("it faces the reader", side(front).isEqual(V(0, -1, 0), 1e-9), side(front))
    check("and the line for a tilted cut is gone", "Tilted" not in field("PMIClipHint").text())
    said = [field(n).findChild(QtWidgets.QLineEdit).text()
            for n in ("PMIClipTiltUp", "PMIClipTiltSide")]
    check("and Tilt says nought, without a minus", all(t.startswith("0") for t in said), said)
    one_step("a position typed", lambda: type_in("PMIClipPosition", "25"))
    check("the cut is there", through(front, V(0, 25, 0)), front.ClipPlane)
    at = front.ClipPlane.Base
    high = panel().height()
    check("square to the reader, no word of a tilt",
          "Tilted" not in field("PMIClipHint").text(), field("PMIClipHint").text())
    one_step("a tilt typed", lambda: type_in("PMIClipTiltUp", "30"))
    check("tilted, a line says what a drawing page makes of it, and the panel stands still (1494)",
          "Tilted" in field("PMIClipHint").text() and "Face the Reader" in
          field("PMIClipHint").text() and panel().height() == high,
          (field("PMIClipHint").text(), panel().height(), high))
    panel().grab().save(os.path.join(OUT, "tilted.png"))
    check("the cut leans by it, about the handle",
          abs(math.degrees(side(front).getAngle(V(0, -1, 0))) - 30) < 1e-6
          and through(front, at), (side(front), front.ClipPlane.Base))
    was = side(front)
    one_step("Flip Side", lambda: push("PMIClipFlip"))
    check("the other half is cut away, at the same place",
          side(front).isEqual(-was, 1e-9) and through(front, at), side(front))
    check("which Tilt does not take for one",
          abs(field("PMIClipTiltUp").property("rawValue") - 30) < 1e-6,
          field("PMIClipTiltUp").property("rawValue"))

    Gui.Selection.addSelection(doc.Name, part.Name, hole_of(part))
    settle(0.1)
    one_step("Through Selected", lambda: push("PMIClipThrough"))
    check("through the hole's axis, facing the reader",
          through(front, V(20, 15, 0)) and through(front, V(20, 15, 20))
          and side(front).isEqual(V(0, -1, 0), 1e-9), front.ClipPlane)
    Gui.Selection.clearSelection()
    top = next("Face%d" % (i + 1) for i, f in enumerate(part.Shape.Faces)
               if f.Surface.TypeId == "Part::GeomPlane" and f.CenterOfMass.z > 19.9)
    Gui.Selection.addSelection(doc.Name, part.Name, top)
    settle(0.1)
    push("PMIClipThrough")
    check("in a flat face's plane, outside of it cut away",
          through(front, V(0, 0, 20)) and side(front).isEqual(Z, 1e-9), front.ClipPlane)
    Gui.Selection.clearSelection()
    one_step("the switch", lambda: push("PMIClipOn"))
    check("the part is whole, and no handle there",
          not front.Clip and handles(gview) == 0 and not cut_of(gview),
          (front.Clip, handles(gview), cut_of(gview)))
    push("PMIClipOn")
    check("and cut again", front.Clip and handles(gview) == 1 and len(cut_of(gview)) == 1)
    one_step("Start Over", lambda: push("PMIClipOver"))
    check("the plane it was opened with",
          through(front, MIDDLE) and side(front).isEqual(V(0, -1, 0), 1e-9), front.ClipPlane)


def gone(name, gview):
    check(name + ": the panel and the handle are gone, and no edit is left",
          panel() is None and handles(gview) == 0 and Gui.ActiveDocument.getInEdit() is None,
          (panel(), handles(gview)))
    check(name + ": the part is picked again", takes(gview), PART_AT.get("info"))


PART_AT = {}


def takes(gview):
    """Whether anything of the model is picked in that 3D view, looked for all over it"""
    width, high = gview.getSize()
    for y in range(high // 8, high, high // 8):
        for x in range(width // 12, width, width // 12):
            info = gview.getObjectInfo((x, y))
            if info and info.get("Object"):
                PART_AT.update(at=(x, y), info=info)
                return True
    return False


def clicked(gview, at):
    """What a click there selects"""
    Gui.Selection.clearSelection()
    mouse(gview, [at, at])
    return [s.ObjectName for s in Gui.Selection.getSelectionEx()]


def handle_option(doc, part, front, gview, second):
    """Show handle (1475): on by itself, and nothing else picked meanwhile"""
    turned(gview)
    show = field("PMIClipShowHandle")
    check("Show handle is there, and on", show and show.isChecked() and handles(gview) == 1)
    check("while it shows nothing of the model is picked here", not takes(gview), dict(PART_AT))
    check("and all of it in the other 3D view", takes(second))
    Gui.Selection.clearSelection()
    settle(0.2)
    check("Through Selected is grey, and says why",
          not field("PMIClipThrough").isEnabled()
          and "Show handle" in field("PMIClipThrough").toolTip(),
          field("PMIClipThrough").toolTip())
    Gui.Selection.addSelection(doc.Name, part.Name, hole_of(part))
    settle(0.2)
    check("with a hole selected it is not",
          field("PMIClipThrough").isEnabled()
          and "Show handle" not in field("PMIClipThrough").toolTip())
    Gui.Selection.clearSelection()
    settle(0.2)
    # Many in one go: looked at once, when all are in (it was once for each)
    for i in range(len(part.Shape.Edges)):
        Gui.Selection.addSelection(doc.Name, part.Name, "Edge%d" % (i + 1))
    Gui.Selection.addSelection(doc.Name, part.Name, hole_of(part))
    check("many selected in one go: not looked at meanwhile, ...",
          not field("PMIClipThrough").isEnabled())
    settle(0.1)
    check("... and right after", field("PMIClipThrough").isEnabled())
    Gui.Selection.clearSelection()
    plane, steps = front.ClipPlane, doc.UndoCount
    push("PMIClipShowHandle")
    check("switched off: no handle, the cut stays, no step",
          handles(gview) == 0 and len(cut_of(gview)) == 1 and doc.UndoCount == steps
          and front.ClipPlane.isSame(plane, 0), (handles(gview), doc.UndoCount - steps))
    got = takes(gview) and clicked(gview, PART_AT["at"])
    check("and a click selects the part", got, (got, dict(PART_AT)))
    at = PART_AT["at"]
    Gui.Selection.clearSelection()
    settle(0.2)
    check("Through Selected can be pressed then, and says what to select",
          field("PMIClipThrough").isEnabled())
    push("PMIClipThrough")
    check("... with nothing selected it does nothing",
          doc.UndoCount == steps and "hole" in field("PMIClipHint").text(),
          field("PMIClipHint").text())
    check("the panel is as narrow as before", panel().minimumSizeHint().width() <= MOST,
          panel().minimumSizeHint().width())
    panel().grab().save(os.path.join(OUT, "handle-off.png"))
    button(QtWidgets.QDialogButtonBox.Ok)
    Gui.ActiveDocument.setEdit(front)
    settle()
    check("opened again it is off as it was left",
          not field("PMIClipShowHandle").isChecked() and handles(gview) == 0 and takes(gview))
    push("PMIClipShowHandle")
    check("on again: the handle is there, and a click at the part selects nothing",
          handles(gview) == 1 and not clicked(gview, at), clicked(gview, at))
    push("PMIClipOn")
    check("the part left whole: no handle, and it is picked", not handles(gview) and takes(gview))
    push("PMIClipOn")
    panel().grab().save(os.path.join(OUT, "handle-on.png"))


def ways(doc, part, front, other, gview):
    """In and out"""
    plane, steps = front.ClipPlane, doc.UndoCount
    # Where the keyboard is as a user works: in the 3D view
    gview.graphicsView().setFocus()
    Gui.runCommand("Std_ResetEdit")
    settle()
    gone("Shift+Esc", gview)
    check("it keeps the plane, and the PMI view active",
          front.ClipPlane.isSame(plane, 0) and front.Clip
          and gview.getActiveObject("pmiview") == front)
    check("the whole of it is one undo", doc.UndoCount == steps, doc.UndoCount)

    # One that has a plane keeps it, and nothing is a step
    front.ClipPlane = App.Placement(V(50, 40, 10), FRONT)
    doc.recompute()
    plane, steps = front.ClipPlane, doc.UndoCount
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, part.Name, hole_of(part))
    Gui.ActiveDocument.setEdit(front)
    settle()
    check("opened again it has its own plane, and that is no step",
          front.ClipPlane.isSame(plane, 0) and doc.UndoCount == steps, front.ClipPlane)
    type_in("PMIClipPosition", "10")
    push("PMIClipFlip")
    button(QtWidgets.QDialogButtonBox.Cancel)
    gone("Cancel", gview)
    check("it puts the plane back, and leaves no step",
          front.ClipPlane.isSame(plane, 1e-9) and doc.UndoCount == steps
          and gview.getActiveObject("pmiview") == front, (front.ClipPlane, doc.UndoCount - steps))
    doc.redo()
    settle(0.2)
    check("a redo brings all of it back",
          through(front, V(0, 10, 0)) and side(front).isEqual(V(0, 1, 0), 1e-9), front.ClipPlane)
    doc.undo()
    settle(0.2)

    # Another PMI view, never cut: through what is selected
    steps, was = doc.UndoCount, other.ClipPlane
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, part.Name, hole_of(part))
    Gui.ActiveDocument.setEdit(other)
    settle()
    check("opened with a hole selected it is through that",
          panel() and other.Clip and through(other, V(20, 15, 0))
          and gview.getActiveObject("pmiview") == other, other.ClipPlane)
    button(QtWidgets.QDialogButtonBox.Cancel)
    check("Cancel: its clip off, its plane and the one active before are back",
          not other.Clip and other.ClipPlane.isSame(was, 1e-12) and doc.UndoCount == steps
          and gview.getActiveObject("pmiview") == front,
          (other.Clip, other.ClipPlane, gview.getActiveObject("pmiview")))

    # Let go while the panel is up
    Gui.ActiveDocument.setEdit(front)
    settle()
    type_in("PMIClipPosition", "12")
    gview.setActiveObject("pmiview", None)
    settle()
    gone("the PMI view let go", gview)
    check("what was set stays", through(front, V(0, 12, 0)) and not cut_of(gview), front.ClipPlane)

    # Deleted while the panel is up
    Gui.ActiveDocument.setEdit(other)
    settle()
    check("a panel is up", panel())
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, "PMI", other.Name + ".")
    Gui.runCommand("Std_Delete")
    settle()
    check("it is deleted", doc.getObject("Other") is None)
    gone("the PMI view deleted", gview)
    check("and the part is whole", not cut_of(gview), cut_of(gview))


def held(doc, front):
    """The user's recomputes switched off, and something that waited before"""
    plate = doc.getObject("Plate")
    doc.RecomputesFrozen = True
    Gui.ActiveDocument.setEdit(front)
    settle()
    type_in("PMIClipPosition", "14")
    button(QtWidgets.QDialogButtonBox.Ok)
    check("with recomputes switched off OK makes none: the view waits, as for any edit",
          marked(doc) == ["Front"], marked(doc))
    doc.RecomputesFrozen = False
    doc.recompute()
    plate.touch()
    before = marked(doc)
    Gui.ActiveDocument.setEdit(front)
    settle()
    button(QtWidgets.QDialogButtonBox.Cancel)
    check("Cancel with nothing done: what waited before waits still, and no more",
          marked(doc) == before == ["Plate"], (before, marked(doc)))
    doc.recompute()
    Gui.ActiveDocument.setEdit(front)
    settle()
    type_in("PMIClipPosition", "16")
    button(QtWidgets.QDialogButtonBox.Cancel)
    check("Cancel after a change: nothing waits", not marked(doc), marked(doc))


def beside(doc, part, front, other, gview):
    """With another panel up"""
    vp = Gui.ActiveDocument
    wide = doc.addObject("PMI::Dimension", "Wide")
    doc.getObject("PMI").addObject(wide)
    ends = [i + 1 for i, f in enumerate(part.Shape.Faces)
            if f.Surface.TypeId == "Part::GeomPlane" and abs(f.normalAt(0, 0).x) > 0.9]
    wide.References = [(part, tuple("Face%d" % i for i in ends))]
    doc.recompute()
    vp.setEdit(wide)
    settle()
    if not check("an annotation's panel is up", callouts()):
        return
    from_menu(front)
    check("Set Up Clipping beside it: its panel goes, this one is up",
          panel() and not callouts() and vp.getInEdit() == front.ViewObject,
          (panel(), callouts()))
    check("the annotation is there still", doc.getObject("Wide") is not None)
    from_menu(front)
    check("chosen again, the panel is up still",
          panel() and vp.getInEdit() == front.ViewObject and handles(gview) == 1)
    from_menu(other)
    check("chosen for another PMI view, it goes on to that",
          panel() and vp.getInEdit() == other.ViewObject and handles(gview) == 1
          and gview.getActiveObject("pmiview") == other)
    wide.ViewObject.doubleClicked()
    settle()
    check("a double click on an annotation goes on to that",
          callouts() and not panel() and not handles(gview)
          and vp.getInEdit() == wide.ViewObject, (panel(), callouts()))
    button(QtWidgets.QDialogButtonBox.Ok)

    class Other:
        def __init__(self):
            self.form = QtWidgets.QLabel("Another")

    Gui.Control.showDialog(Other())
    settle()
    said = from_menu(front)
    check("beside a panel of something else the entry is there and does nothing",
          said and not panel() and Gui.Control.activeDialog(), said)
    Gui.Control.closeDialog()
    # As it was, for what comes
    other.Clip, other.ClipPlane = False, App.Placement()
    doc.recompute()
    settle()


def run():
    main().resize(1200, 900)
    settle()
    doc, part, front, other, gview = model()
    Gui.runCommand("Std_ViewCreate")
    settle()
    views = Gui.ActiveDocument.mdiViewsOfType("Gui::View3DInventor")
    if not check("two 3D views", len(views) == 2, len(views)):
        return
    second = next(v for v in views if v != gview)
    second.setActiveObject("pmiview", front)
    main().setActiveWindow(gview)
    settle()

    steps = doc.UndoCount
    text = from_menu(front)
    if not check("Set Up Clipping is in the PMI view's menu", text == "Set Up Clipping", text):
        return
    if not check("its panel is up", panel()):
        return
    check("the PMI view is active, and the part cut through its middle, facing the reader",
          gview.getActiveObject("pmiview") == front and front.Clip and through(front, MIDDLE)
          and side(front).isEqual(V(0, -1, 0), 1e-9), front.ClipPlane)
    check("one undo step", doc.UndoCount == steps + 1, doc.UndoCount - steps)
    check("opened, nothing waits for a recompute (1478)", not marked(doc), marked(doc))
    check("a handle in this 3D view, none in the other",
          (handles(gview), handles(second)) == (1, 0), (handles(gview), handles(second)))
    wide = panel().minimumSizeHint().width()
    check("the panel is as narrow as the others", wide <= MOST, wide)
    drags(doc, front, gview, second)
    numbers(doc, part, front, gview)
    handle_option(doc, part, front, gview, second)
    button(QtWidgets.QDialogButtonBox.Ok)
    check("OK, nothing waits for a recompute", not marked(doc), marked(doc))
    held(doc, front)
    beside(doc, part, front, other, gview)
    Gui.ActiveDocument.setEdit(front)
    settle()
    ways(doc, part, front, other, gview)

    # The document closed while the panel is up
    Gui.ActiveDocument.setEdit(front)
    settle()
    check("a panel is up, the last time", panel())
    App.closeDocument(doc.Name)
    settle(0.6)
    check("the document closed: no panel is left", panel() is None and not App.listDocuments())


def start():
    try:
        run()
    except Exception:
        note("FAIL " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(300, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
