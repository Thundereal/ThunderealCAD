# SPDX-License-Identifier: LGPL-2.1-or-later
"""The symbols of an assembly stay on their parts when an undo puts the parts back.

Register 1033. A joint's panel with both sides given moves the parts to where the
joint puts them. An undo, or Cancel, puts the parts back -- and the axes of ANOTHER
joint on those parts stayed where the parts had been moved to: drawn off their
part, and a click on the part's joint found nothing there.

Three parts, one grounded; the two others joined by a first joint, whose axes are
what is watched. A second joint's panel is given both its sides by clicks in the
view, which moves the two joined parts. Where each symbol is drawn is read from the
scene -- a joint's axes, the padlock -- and held against where its part is; and the
pointer is brought to where the first joint is, by mouse events:
  - before, and while the panel has moved the parts;
  - after Cancel;
  - after an undo while the panel is open;
  - after OK, after the undo of that, after the redo, and after the undo again;
  - after an undo made while a drag of the joined parts goes on, once the
    button is let go;
  - the padlock after its grounded part is moved by a script, which is the only
    way a grounded part moves;
  - a joint to a part behind a link, when the linked box is placed anew in its
    own file; and to a part of an assembly inside the assembly, when the inner
    assembly is placed anew as a whole: by a script, undone after.
With the renderer, and with the legacy render type (View/Render Type = Legacy
and render cache 0; not on macOS, which has none).

And by count, in an assembly of 200 joints made by script: a solve tells each
joint to draw its frames once, the padlock with them when a placement had
changed before it and not otherwise; an undo that puts 200 parts back tells
each joint once, not once for each part.
"""

import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
Qt = QtCore.Qt
TOP = (5, 5, 10)  # of a part: the middle of its upper face
OFF = (3, 5, 10)  # of its upper face, with no edge of the part behind it
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def view():
    return FreeCADGui.activeDocument().activeView()


def port():
    """The view's own widget: with a linked file open there are the views of two
    documents, and the first one found was the other's"""
    return view().graphicsView()


def pixel(at):
    x, y = view().getPointOnViewport(FreeCAD.Vector(*at))
    r = port().devicePixelRatioF()  # the viewport's pixels are the device's
    return QtCore.QPoint(round(x / r), port().height() - 1 - round(y / r))


def window(p):
    """The window and the point in it. Events go in there, as the window
    system's do: the view asks the application which buttons are held"""
    main = FreeCADGui.getMainWindow()
    at = port().mapToGlobal(p)
    QtGui.QCursor.setPos(at)
    return main.windowHandle(), main.mapFromGlobal(at)


def move(p):
    QtTest.QTest.mouseMove(*window(p))


def press(p):
    w, at = window(p)
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, at)


def release(p):
    w, at = window(p)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, at)


def hover(at):
    """The pointer comes to the point; what is lit there"""
    p = pixel(at)
    move(p + QtCore.QPoint(3, 0))
    settle(0.3)
    move(p)
    settle(0.3)
    pre = FreeCADGui.Selection.getPreselection()
    return pre.SubElementNames[0] if pre and pre.SubElementNames else ""


def click(at):
    lit = hover(at)
    p = pixel(at)
    press(p)
    settle(0.1)
    release(p)
    settle(0.8)  # longer than a double click
    return lit


def button(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            settle(0.5)
            return True
    return False


def held():
    """The parts the open panel has, as (part, element)"""
    import JointObject

    task = JointObject.activeTask
    return [(r[0].Name, r[1][0].split(".")[-1]) for r in task.refs] if task else None


def double_click(at):
    hover(at)
    w, p = window(pixel(at))
    QtTest.QTest.mousePress(w, Qt.LeftButton, Qt.NoModifier, p)
    QtTest.QTest.mouseRelease(w, Qt.LeftButton, Qt.NoModifier, p)
    QtTest.QTest.mouseDClick(w, Qt.LeftButton, Qt.NoModifier, p)
    settle(0.8)


def panel(kind="Fixed"):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Assembly_CreateJoint" + kind)
    settle(0.5)
    return bool(FreeCADGui.Control.activeDialog())


def cancel():
    if FreeCADGui.Control.activeDialog():
        button(QtWidgets.QDialogButtonBox.Cancel)
    settle(0.3)


def scene(name, third="box"):
    """A small grounded box, two more parts beside it. The third is a box, a
    link to a box of another file that takes the box's placement with it, or
    an assembly of its own with a box in it"""
    import UtilsAssembly

    far = None
    if third == "link":
        other = FreeCAD.newDocument(name + "Far")
        other.UndoMode = 1
        far = other.addObject("Part::Box", "Far")
        other.recompute()
        other.saveAs(os.path.join(OUT, name + "Far.FCStd"))
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    settle()
    FreeCADGui.runCommand("Assembly_CreateAssembly")
    settle(0.5)
    assembly = UtilsAssembly.activeAssembly()
    for part, x in (("Box", 0), ("Arm", 40), ("Third", -40)):
        at = FreeCAD.Vector(x, -x, 0)
        if part != "Third" or third == "box":
            assembly.newObject("Part::Box", part).Placement.Base = at
        elif third == "link":
            link = assembly.newObject("App::Link", part)
            link.LinkedObject = far
            link.LinkTransform = True
            link.Placement.Base = at
        else:
            inner = assembly.newObject("Assembly::AssemblyObject", part)
            inner.Type = "Assembly"
            inner.newObject("Assembly::JointGroup", "Joints")
            inner.newObject("Part::Box", "Inner")
            inner.Placement.Base = at
    doc.recompute()
    view().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    settle(1)
    camera = view().getCameraNode()
    camera.height = camera.height.getValue() * 1.8
    settle(0.5)
    # the first click of a run can come before the view takes one
    for again in range(3):
        click(TOP)
        FreeCADGui.runCommand("Assembly_ToggleGrounded")
        settle(0.5)
        if any(getattr(o, "ObjectToGround", None) for o in doc.Objects):
            break
        FreeCADGui.Selection.clearSelection()
    else:
        check(name + ": the small box is grounded", False)
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    return doc


def joints(doc):
    return [o for o in doc.Objects if hasattr(o, "JointType")]


def spot_of(part):
    """A point at which a click gives a joint's panel the part: the middle of
    one of its faces that is in view. Found by clicking, the panel closed after"""
    for face in part.Shape.Faces:
        at = tuple(face.CenterOfMass)
        panel("Fixed")
        click(at)
        got = held()
        cancel()
        if got and [r[0] for r in got] == [part.Name]:
            return at
    return None


def drawn(joint):
    """Where the joint's axes are drawn: the places of its markers that show"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoTransform.getClassTypeId())
    search.setInterest(coin.SoSearchAction.ALL)
    search.setSearchingAll(True)
    search.apply(joint.ViewObject.RootNode)
    paths = search.getPaths()
    out = []
    for i in range(paths.getLength()):
        path = paths[i]
        n = path.getLength()
        if n < 3 or not path.getNode(n - 2).isOfType(coin.SoAnnotation.getClassTypeId()):
            continue
        shown = True
        for k in range(n - 1):
            node = path.getNode(k)
            if node.isOfType(coin.SoSwitch.getClassTypeId()):
                shown = shown and node.whichChild.getValue() != coin.SO_SWITCH_NONE
        if shown:
            out.append(FreeCAD.Vector(*path.getTail().translation.getValue().getValue()))
    return out


def due(joint):
    """Where they are due: each side's frame on its part, as the part stands"""
    import JointObject

    out = []
    for side, local in ((1, joint.Placement1), (2, joint.Placement2)):
        ref = JointObject.sideRef(joint, side)
        if ref and ref[0] is not None:
            out.append(ref[0].Placement.multVec(local.Base))
    return out


def lock(doc):
    """The padlock: where it is drawn, and the middle of the part it is on"""
    for o in doc.Objects:
        part = getattr(o, "ObjectToGround", None)
        proxy = getattr(o.ViewObject, "Proxy", None) if part else None
        if proxy is not None and hasattr(proxy, "transform"):
            at = FreeCAD.Vector(*proxy.transform.translation.getValue().getValue())
            return at, part.ViewObject.getBoundingBox().Center
    return None, None


def near(a, b):
    return a is not None and b is not None and (a - b).Length < 1e-3


def short(points):
    return [tuple(round(c, 2) for c in p) for p in points]


def symbols(where, doc, watched, pointer=True):
    at, want = drawn(watched), due(watched)
    check(
        where + ": the first joint's axes are drawn on its parts",
        len(at) == len(want) and all(near(a, b) for a, b in zip(at, want)),
        "drawn %s, the parts' %s" % (short(at), short(want)),
    )
    at, want = lock(doc)
    check(
        where + ": the padlock is drawn on its part",
        near(at, want),
        "drawn %s, the part's %s" % (short([at]) if at else None, short([want]) if want else None),
    )
    if pointer:
        want = due(watched)
        lit = hover(tuple(want[-1])) if want else ""
        check(
            where + ": the pointer finds the first joint on its part",
            lit.startswith(watched.Name),
            lit,
        )
        lit = hover(TOP)
        check(where + ": the pointer finds the padlock", lit.startswith("GroundedJoint"), lit)


def places(doc):
    return {name: doc.getObject(name).Placement for name in ("Box", "Arm", "Third")}


def same(a, b):
    return all(a[k].isSame(b[k], 1e-6) for k in a)


def give_both(where, doc, before, spot):
    """A second joint's panel, both its sides by clicks: the joined parts move"""
    if not check(where + ": the second joint's panel opens", panel("Fixed")):
        return False
    click(spot)
    click(TOP)
    got = held()
    moved = not same(places(doc), before)
    return check(
        where + ": both sides given, the parts have moved",
        got is not None and sorted(r[0] for r in got) == ["Arm", "Box"] and moved,
        (got, moved),
    )


def run_mode(where, doc):
    # the first joint, of the two parts that are not grounded: their upper
    # faces, selected before its panel opens
    FreeCADGui.Selection.clearSelection()
    for part in ("Arm", "Third"):
        FreeCADGui.Selection.addSelection(doc.Name, "Assembly", part + ".Face6")
    FreeCADGui.runCommand("Assembly_CreateJointFixed")
    settle(0.5)
    note("INFO %s: the first joint's sides: %s" % (where, held()))
    button(QtWidgets.QDialogButtonBox.Ok)
    made = joints(doc)
    if not check(where + ": the first joint is made", len(made) == 1, [o.Name for o in made]):
        cancel()
        return None
    watched = made[0]
    watched.Visibility = True
    settle(0.5)
    before = places(doc)
    symbols(where + ", before", doc, watched)
    spot = spot_of(doc.Arm)
    if not check(where + ": a point of the joined part is in view", spot is not None):
        return None
    check(where + ": looking for it moved nothing", same(places(doc), before))

    if give_both(where + ", Cancel", doc, before, spot):
        symbols(where + ", the panel open and the parts moved", doc, watched, pointer=False)
    cancel()
    check(where + ", after Cancel: the parts are back", same(places(doc), before))
    symbols(where + ", after Cancel", doc, watched)

    if give_both(where + ", undo in the panel", doc, before, spot):
        FreeCADGui.runCommand("Std_Undo")
        settle(0.8)
    cancel()
    check(where + ", after an undo in the panel: the parts are back", same(places(doc), before))
    symbols(where + ", after an undo in the panel", doc, watched)

    if give_both(where + ", OK", doc, before, spot):
        button(QtWidgets.QDialogButtonBox.Ok)
        settle(0.5)
    cancel()
    after = places(doc)
    check(
        where + ", after OK: the second joint is made, the parts moved",
        len(joints(doc)) == 2 and not same(after, before),
        [o.Name for o in joints(doc)],
    )
    symbols(where + ", after OK", doc, watched, pointer=False)
    FreeCADGui.runCommand("Std_Undo")
    settle(0.8)
    check(where + ", after the undo of OK: the parts are back", same(places(doc), before))
    symbols(where + ", after the undo of OK", doc, watched)
    FreeCADGui.runCommand("Std_Redo")
    settle(0.8)
    check(where + ", after the redo: the parts are moved again", same(places(doc), after))
    symbols(where + ", after the redo", doc, watched, pointer=False)
    FreeCADGui.runCommand("Std_Undo")
    settle(0.8)
    check(where + ", after the second undo: the parts are back", same(places(doc), before))
    symbols(where + ", after the second undo", doc, watched)
    return watched


def top(part):
    return tuple(part.Placement.multVec(FreeCAD.Vector(*OFF)))


def grip(doc):
    """A point of the joined parts at which the pointer lights the part and
    not the joint's symbol. The symbol's disc lies over the middle of their
    faces and is as large as the view makes it, a share of the height in view:
    far enough out it covers the whole face, and which of the two the pointer
    gets under it is not the same on every box (register 1102). So the first
    of these that lights a part: near the corners of the upper face, on it
    toward its edges, then low on the two side faces in view"""
    spots = [(2, 8, 10), (8, 2, 10), (8, 8, 10), (2, 2, 10)]
    spots += [(9, 5, 10), (5, 9, 10), (1, 5, 10), (5, 1, 10), (9.5, 9.5, 10), (0.5, 0.5, 10)]
    spots += [(10, 5, z) for z in (1, 2, 3)] + [(5, 0, z) for z in (1, 2, 3)]
    for spot in spots:
        at = tuple(doc.Third.Placement.multVec(FreeCAD.Vector(*spot)))
        if hover(at).split(".")[0] in ("Arm", "Third"):
            note("INFO the joined part is taken by %s of its box" % (spot,))
            return at
    return None


def drag_with_undo(where, doc, watched):
    """A joined part dragged by the mouse, an undo while the button is held,
    a little more of the drag, the button let go"""
    before = places(doc)
    at = grip(doc)
    if not check(where + ": a point to drag a joined part by is in view", at is not None):
        return
    start = pixel(at)
    press(start)
    settle(0.2)
    for i in range(1, 7):
        move(start + QtCore.QPoint(7 * i, 0))
        settle(0.1)
    if not check(where + ": the drag moves a joined part", not same(places(doc), before)):
        release(start + QtCore.QPoint(42, 0))
        settle(0.5)
        return
    FreeCADGui.runCommand("Std_Undo")
    settle(0.5)
    # on, until the dragged part's middle is clear of the other part's corner
    for i in range(7, 17):
        move(start + QtCore.QPoint(7 * i, 0))
        settle(0.1)
    release(start + QtCore.QPoint(112, 0))
    settle(0.8)
    FreeCADGui.Selection.clearSelection()
    settle(0.3)
    symbols(
        where + ", an undo while a drag goes on, the button let go", doc, watched, pointer=False
    )
    # on the part that was dragged: it lies over a corner of the other now
    at, want = drawn(watched), due(watched)
    lit = hover(tuple(want[0])) if want else ""
    check(
        where + ", an undo while a drag goes on: the pointer finds the first joint on its part",
        lit.startswith(watched.Name),
        lit,
    )


def padlock(where, doc):
    """A grounded part moves by a script only: its placement is read-only
    while it is grounded"""
    box = doc.Box
    was = box.Placement
    box.setPropertyStatus("Placement", "-ReadOnly")
    box.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 0, 30), FreeCAD.Rotation())
    settle(0.6)
    at, want = lock(doc)
    check(
        where + ", the grounded part moved by a script: the padlock is drawn on its part",
        near(at, want),
        "drawn %s, the part's %s" % (short([at]) if at else None, short([want]) if want else None),
    )
    box.Placement = was
    box.setPropertyStatus("Placement", "ReadOnly")
    settle(0.6)
    at, want = lock(doc)
    check(
        where + ", the grounded part put back: the padlock is drawn on its part",
        near(at, want),
        "drawn %s, the part's %s" % (short([at]) if at else None, short([want]) if want else None),
    )


def behind(where, third, sub):
    """The first joint with one side on a part that is moved from elsewhere:
    by a placement in the file it is linked from, or as the assembly it is in.
    The axes of that side go with it, by as much; those of the other stay"""
    doc = scene("Behind" + third.capitalize(), third)
    FreeCADGui.Selection.clearSelection()
    for name in ("Arm.Face6", sub):
        FreeCADGui.Selection.addSelection(doc.Name, "Assembly", name)
    FreeCADGui.runCommand("Assembly_CreateJointFixed")
    settle(0.5)
    note("INFO %s: the joint's sides: %s" % (where, held()))
    button(QtWidgets.QDialogButtonBox.Ok)
    made = joints(doc)
    if check(where + ": the joint is made", len(made) == 1, [o.Name for o in made]):
        watched = made[0]
        watched.Visibility = True
        settle(0.5)
        by = FreeCAD.Vector(0, 0, 25)
        if third == "link":
            # The box moved in the file it is linked from: the part moves in
            # the assembly, and each joint is told. With both files recomputed
            # the joint's frame on the part behind the link is taken again
            # (register 1070: it was not, the link's readers did not run), so
            # the axes are drawn on the faces as they stand now. The faces
            # are taken from the parts themselves, not through the link: the
            # shape a link keeps is not to be trusted after an undo
            # (register 1079)
            import AssemblyApp
            import UtilsAssembly

            far = FreeCAD.getDocument(doc.Name + "Far")

            def faces():
                return [
                    doc.Arm.Shape.getElement("Face6").CenterOfMass,
                    doc.Third.Placement.multVec(far.Far.Shape.getElement("Face6").CenterOfMass),
                ]

            def on_faces(what):
                at, want = drawn(watched), faces()
                check(
                    "%s, %s: the axes are drawn on the faces as they stand" % (where, what),
                    len(at) == 2 and all(any(near(a, f) for a in at) for f in want),
                    "drawn %s, the faces' %s" % (short(at), short(want)),
                )

            members = len(UtilsAssembly.getJointGroup(UtilsAssembly.activeAssembly()).Group)
            told = AssemblyApp._frameRedraws()
            far.openTransaction("Move")
            far.Far.Placement = FreeCAD.Placement(by, far.Far.Placement.Rotation)
            far.commitTransaction()
            settle(0.8)
            told = AssemblyApp._frameRedraws() - told
            check(
                where + ", its box moved in the file linked from: each joint is told once, "
                "and the padlock",
                told == members,
                (told, members),
            )
            far.recompute()
            doc.recompute()
            settle(0.8)
            on_faces("its box moved in the file linked from, both files recomputed")
            far.openTransaction("Move back")
            far.Far.Placement = FreeCAD.Placement(FreeCAD.Vector(), far.Far.Placement.Rotation)
            far.commitTransaction()
            far.recompute()
            doc.recompute()
            settle(0.8)
            on_faces("its box moved back there, both files recomputed")
        owner, moved = doc, doc.Third

        def gone(was, now, by):
            """One of the two was moved by that much, the other not at all"""
            steps = sorted((n - w).Length for w, n in zip(was, now))
            return len(was) == len(now) == 2 and abs(steps[0]) < 1e-3 and abs(steps[1] - by) < 1e-3

        was = drawn(watched)
        owner.openTransaction("Move")
        moved.Placement = FreeCAD.Placement(moved.Placement.Base + by, moved.Placement.Rotation)
        owner.commitTransaction()
        settle(0.8)
        now = drawn(watched)
        check(
            where + ", moved as a whole: the axes on it go with it, the others stay",
            gone(was, now, by.Length),
            "before %s, after %s" % (short(was), short(now)),
        )
        doc.recompute()
        settle(0.8)
        now = drawn(watched)
        check(
            where + ", moved as a whole, after a recompute: the same",
            gone(was, now, by.Length),
            "before %s, after %s" % (short(was), short(now)),
        )
        owner.undo()
        settle(0.8)
        now = drawn(watched)
        check(
            where + ", the move undone: the axes are back",
            gone(was, now, 0.0),
            "before %s, after %s" % (short(was), short(now)),
        )
        if third == "link":
            # An undo in the linked file: the box is back, and nothing in the
            # file that reads it runs, through a recompute of both; the joint
            # keeps the frame of the moved box. Not this row's and not the
            # link's (a binder straight on the box does the same): register
            # 1078. Said, not claimed
            far.openTransaction("Move")
            far.Far.Placement = FreeCAD.Placement(by, far.Far.Placement.Rotation)
            far.commitTransaction()
            far.recompute()
            doc.recompute()
            settle(0.8)
            on_faces("its box moved there once more, both files recomputed")
            far.undo()
            far.recompute()
            doc.recompute()
            settle(0.8)
            note(
                "INFO %s, that move undone in the file linked from, both files recomputed: "
                "the axes are drawn at %s, the faces stand at %s; not claimed, register 1078"
                % (where, short(drawn(watched)), short(faces()))
            )
    cancel()
    FreeCADGui.activeDocument().resetEdit()
    for name in (doc.Name, doc.Name + "Far"):
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)
    settle(0.5)


def counted(n=200):
    """By count: how many joints are told to draw their frames"""
    import AssemblyApp
    import JointObject
    import UtilsAssembly

    doc = FreeCAD.newDocument("Count")
    doc.UndoMode = 1
    settle()
    FreeCADGui.runCommand("Assembly_CreateAssembly")
    settle(0.5)
    assembly = UtilsAssembly.activeAssembly()
    group = UtilsAssembly.getJointGroup(assembly)
    parts = [assembly.newObject("Part::Box", "P") for i in range(n + 1)]
    doc.recompute()
    JointObject.GroundedJoint(group.newObject("App::FeaturePython", "GroundedJoint"), parts[0])
    for one, two in zip(parts, parts[1:]):
        j = group.newObject("App::FeaturePython", "Joint")
        JointObject.Joint(j, 0)
        j.Proxy.setJointConnectors(j, [[one, ["Face2", "Face2"]], [two, ["Face1", "Face1"]]])
    doc.recompute()
    settle(1.0)
    where = "%d joints by script" % n

    def told(what):
        was = AssemblyApp._frameRedraws()
        what()
        settle(1.0)
        return AssemblyApp._frameRedraws() - was

    first = told(lambda: assembly.solve())
    check(
        where + ": the first solve tells each joint once, and the padlock",
        first in (n, n + 1),
        first,
    )
    again = told(lambda: assembly.solve())
    check(
        where + ": a solve with nothing changed before it tells each joint once", again == n, again
    )
    quiet = told(lambda: None)
    check(where + ": nothing is told with nothing changed", quiet == 0, quiet)

    def all_moved():
        doc.openTransaction("Move all")
        for i, part in enumerate(parts[1:]):
            part.Placement = FreeCAD.Placement(
                FreeCAD.Vector(0, 0, 5.0 + i), part.Placement.Rotation
            )
        doc.commitTransaction()

    moved = told(all_moved)
    check(
        where + ": %d parts moved by a script in one go: each joint told once, and the padlock" % n,
        moved == n + 1,
        moved,
    )
    undone = told(lambda: doc.undo())
    check(
        where + ": the undo that puts %d parts back: each joint told once, and the padlock" % n,
        undone == n + 1,
        undone,
    )
    FreeCADGui.activeDocument().resetEdit()
    FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def run():
    FreeCADGui.getMainWindow().showMaximized()
    FreeCADGui.activateWorkbench("AssemblyWorkbench")
    modes = [("the renderer", None)]
    if sys.platform != "darwin":
        modes.append(("the legacy render type", "Legacy"))
    else:
        note("INFO macOS has no legacy render type: that pass is left out")
    was = (RENDER.GetString("Type", ""), VIEW.GetInt("RenderCache", 3))
    try:
        for where, kind in modes:
            if kind:
                RENDER.SetString("Type", kind)
                VIEW.SetInt("RenderCache", 0)
                settle(0.5)
            doc = scene("Axes" + (kind or "Renderer"))
            note(
                "INFO %s: render type %r, render cache %d"
                % (where, RENDER.GetString("Type", "(default)"), VIEW.GetInt("RenderCache", -1))
            )
            try:
                view().getRenderStats()
                drawn_by = True
            except RuntimeError as e:
                drawn_by = "No external renderer" not in str(e)
            check(
                where
                + ": the view draws "
                + ("the legacy way, by no backend" if kind else "by a backend"),
                drawn_by == (kind is None),
            )
            watched = run_mode(where, doc)
            if watched is not None:
                drag_with_undo(where, doc, watched)
                padlock(where, doc)
            cancel()
            FreeCADGui.activeDocument().resetEdit()
            FreeCAD.closeDocument(doc.Name)
            settle(0.5)
    finally:
        if was[0]:
            RENDER.SetString("Type", was[0])
        else:
            RENDER.RemString("Type")
        VIEW.SetInt("RenderCache", was[1])
    behind("a part behind a link", "link", "Third.Face6")
    behind("a part of an assembly inside the assembly", "assembly", "Third.Inner.Face6")
    counted()
    check("nothing is reported", not reported, reported[:3])


def main():
    FreeCAD.Console.AttachObserver(observe)
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    FreeCAD.Console.DetachObserver(observe)
    if FreeCADGui.Control.activeDialog():
        FreeCADGui.Control.closeDialog()
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
