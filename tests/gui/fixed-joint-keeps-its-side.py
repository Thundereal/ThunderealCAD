# SPDX-License-Identifier: LGPL-2.1-or-later
"""A Fixed joint keeps the side its Reverse button gave it.

Register 1694. Reverse in a joint's panel turns the part over on the other one.
On a Fixed joint the next solve turned it back: a part held by one Fixed joint
to what stands is put where the two sides' axes are alike, always the same way
round. The other types with the button kept the side.

A pin stands on a grounded base, end on end, by each of the joints made in
the panel that have the button. After every step the pin's axis is measured
against the base's, and that its end still lies on the base's:
  - a joint takes the side the pin stands on when it is made (but for Fixed, not
    claimed here);
  - Reverse turns the pin over, and a solve, OK, a recompute, a change of the
    base's height, and the file saved and opened again leave it so;
  - undo takes the whole edit back as one step, redo brings it again;
  - Reverse then Cancel changes nothing; Reverse a second time turns it back;
  - Offset and Rotation entered afterwards act, and the side stays; Reverse ten
    times leaves the joint's offset the very one it was;
  - of a Fixed joint, a base whose face turns by 120 degrees and more takes the pin
    with it on the side it has;
  - a file of before, its pin reversed and nothing in the joint to say so, is
    not changed by opening it, and does not turn over in a solve, nor in one
    after the base's height changed.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
V = FreeCAD.Vector
KINDS = ("Fixed", "Revolute", "Cylindrical", "Slider", "Parallel", "Distance")
TOUCHING = ("Fixed", "Revolute")  # the others leave the pin free along the axis
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "Traceback" in msg:
        reported.append("%s: %s" % (level, msg.strip()[-300:]))


def settle(seconds=0.2):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def button(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        if box.isVisible() and box.button(which) is not None:
            box.button(which).click()
            settle(0.4)
            return True
    return False


def ok():
    return button(QtWidgets.QDialogButtonBox.Ok)


def cancel():
    return button(QtWidgets.QDialogButtonBox.Cancel)


def task():
    import JointObject

    return JointObject.activeTask


def reverse():
    b = task().jForm.PushButtonReverse
    if not b.isVisible() or not b.isEnabled():
        return False
    b.click()
    settle(0.3)
    return True


class Scene:
    """A grounded base of height 10 and a pin of 20 on its upper end"""

    def __init__(self, name, kind, holder=False, over=False):
        import UtilsAssembly

        self.kind = kind
        self.doc = doc = FreeCAD.newDocument(name)
        doc.UndoMode = 1
        settle()
        FreeCADGui.runCommand("Assembly_CreateAssembly")
        settle(0.4)
        asm = UtilsAssembly.activeAssembly()
        self.base = "Base"
        self.face = "Base.Face3"
        if holder:
            part = asm.newObject("App::Part", "Holder")
            base = part.newObject("Part::Cylinder", "Base")
            self.face = "Holder.Base.Face3"
        else:
            part = base = asm.newObject("Part::Cylinder", "Base")
        base.Radius, base.Height = 10, 10
        pin = asm.newObject("Part::Cylinder", "Pin")
        pin.Radius, pin.Height = 5, 20
        turn = FreeCAD.Rotation(V(1, 0, 0), 180 if over else 0)
        pin.Placement = FreeCAD.Placement(V(40, 0, 3), turn)
        doc.recompute()
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, asm.Name, part.Name + ".")
        FreeCADGui.runCommand("Assembly_ToggleGrounded")
        FreeCADGui.Selection.clearSelection()
        settle(0.3)

    asm = property(lambda s: [o for o in s.doc.Objects
                              if o.isDerivedFrom("Assembly::AssemblyObject")][0])
    joint = property(lambda s: [o for o in s.doc.Objects if hasattr(o, "JointType")][0])

    def make(self):
        """The joint made in its panel, which stays open"""
        FreeCADGui.runCommand("Assembly_CreateJoint" + self.kind)
        settle(0.4)
        for sub, at in ((self.face, V(0, 0, 10)), ("Pin.Face2", V(40, 0, 3))):
            FreeCADGui.Selection.addSelection(self.doc.Name, self.asm.Name, sub, at.x, at.y, at.z)
            settle(0.3)
        return task() is not None and len(task().refs) == 2

    def edit(self):
        v = self.joint.ViewObject
        v.Proxy.doubleClicked(v)
        settle(0.4)
        return task() is not None

    def frames(self):
        """The two ends joined: the base's (middle, normal out), the pin's"""
        base, pin = self.doc.Base, self.doc.Pin
        face = self.asm.getSubObject(self.face)
        mid = face.CenterOfMass
        out = face.normalAt(0, 0)
        return mid, out, pin.Placement.Base, pin.Placement.Rotation.multVec(V(0, 0, 1))

    def side(self):
        """+1 where the pin stands out of the base, -1 where it goes into it, 0
        for any other way"""
        mid, out, at, axis = self.frames()
        d = out.dot(axis)
        return 1 if d > 1 - 1e-9 else -1 if d < -1 + 1e-9 else 0

    def gap(self):
        mid, out, at, axis = self.frames()
        return (at - mid).Length

    def says(self):
        mid, out, at, axis = self.frames()
        t = lambda v: "(%.4g %.4g %.4g)" % tuple(v)
        return "side %d, the base's end at %s, the pin's at %s, its axis %s" % (
            self.side(), t(mid), t(at), t(axis))

    def is_on(self, what, side, touching=True):
        # Cylindrical and Slider leave the pin free along the axis
        near = not touching or self.kind not in TOUCHING or self.gap() < 1e-6
        return check("%s: %s" % (self.kind, what), self.side() == side and near, self.says())

    def solve(self):
        self.asm.solve()
        settle(0.1)

    def close(self):
        if FreeCADGui.Control.activeDialog():
            cancel()
        FreeCAD.closeDocument(self.doc.Name)
        settle(0.3)

    def again(self, name):
        """The file saved, closed and opened"""
        path = os.path.join(OUT, name + ".FCStd")
        self.doc.saveAs(path)
        FreeCAD.closeDocument(self.doc.Name)
        settle(0.3)
        self.doc = FreeCAD.openDocument(path)
        settle(0.8)


def as_it_stood(kind):
    """The side of a joint at its making, with the pin upright and turned over"""
    for over in (False, True):
        how = "made with the pin " + ("turned over" if over else "upright")
        s = Scene("Made%s%d" % (kind, over), kind, over=over)
        stood = s.side()
        s.make()
        s.is_on(how + ", on that side", stood)
        s.solve()
        ok()
        s.is_on(how + ", OK and a solve", stood)
        s.close()


def stays(kind):
    s = Scene("Side" + kind, kind)
    doc = s.doc
    if not check(kind + ": the panel has the two sides", s.make(), task() and task().refs):
        s.close()
        return
    made = s.side()
    note("INFO %s: made: %s" % (kind, s.says()))
    s.solve()
    s.is_on("made, a solve leaves it", made)
    was = made
    turned = -was
    check(kind + ": Reverse is there to press", reverse())
    s.is_on("Reverse turns the pin over", turned)
    s.solve()
    s.is_on("reversed, a solve leaves it", turned)
    ok()
    s.is_on("reversed, OK leaves it", turned)
    doc.recompute(None, True)
    s.is_on("reversed, a recompute of all leaves it", turned)
    doc.Base.Height = 25
    doc.recompute()
    s.is_on("reversed, the base 15 higher, the pin goes along", turned)
    s.solve()
    s.is_on("reversed, and a solve after it", turned)
    s.again("side-" + kind)
    doc = s.doc
    s.is_on("reversed, opened again", turned)
    s.solve()
    s.is_on("reversed, opened again, a solve", turned)
    doc.Base.Height = 15
    doc.recompute()
    s.is_on("reversed, opened again, the base 10 lower", turned)

    # an edit that reverses, undone and redone
    doc.UndoMode = 1
    steps = doc.UndoCount
    if not check(kind + ": the joint's panel opens", s.edit()):
        s.close()
        return
    reverse()
    s.solve()
    s.is_on("Reverse once more turns it back", was)
    ok()
    s.is_on("turned back, OK leaves it", was)
    check(kind + ": the edit is one undo step", doc.UndoCount == steps + 1,
          "%d, then %d: %s" % (steps, doc.UndoCount, doc.UndoNames))
    doc.undo()
    settle(0.3)
    s.is_on("undone", turned)
    s.solve()
    s.is_on("undone, a solve", turned)
    doc.redo()
    settle(0.3)
    s.is_on("redone", was)
    s.solve()
    s.is_on("redone, a solve", was)

    s.edit()
    reverse()
    cancel()
    s.is_on("Reverse and Cancel leave it", was)
    s.solve()
    s.is_on("Reverse and Cancel, a solve", was)
    s.close()


def values():
    """Offset and Rotation entered on a reversed Fixed joint"""
    s = Scene("Values", "Fixed")
    s.make()
    was = s.side()
    reverse()
    form = task().jForm
    shown = (form.offsetSpinbox.property("rawValue"), form.rotationSpinbox.property("rawValue"))
    check("Fixed: Reverse leaves Offset and Rotation as they were shown",
          max(abs(x) for x in shown) < 1e-9, shown)
    form.offsetSpinbox.setProperty("rawValue", 5.0)
    settle(0.3)
    s.solve()
    check("Fixed: reversed, an offset of 5: the pin 5 off on its side",
          s.side() == -was and abs(s.gap() - 5) < 1e-6, s.says())
    form.rotationSpinbox.setProperty("rawValue", 30.0)
    settle(0.3)
    s.solve()
    check("Fixed: reversed, a rotation of 30: the side stays",
          s.side() == -was and abs(s.gap() - 5) < 1e-6, s.says())
    shown = (form.offsetSpinbox.property("rawValue"), form.rotationSpinbox.property("rawValue"))
    check("Fixed: the panel shows 5 and 30", abs(shown[0] - 5) < 1e-9 and abs(shown[1] - 30) < 1e-9,
          shown)
    ok()
    check("Fixed: reversed, offset and turned, OK leaves it",
          s.side() == -was and abs(s.gap() - 5) < 1e-6, s.says())
    s.edit()
    form = task().jForm
    shown = (form.offsetSpinbox.property("rawValue"), form.rotationSpinbox.property("rawValue"))
    check("Fixed: opened again the panel shows 5 and 30",
          abs(shown[0] - 5) < 1e-9 and abs(shown[1] - 30) < 1e-9, shown)
    import JointObject

    def offset():
        p = JointObject.jointOffset(s.joint, 2)
        q = p.Rotation.Q
        return tuple(p.Base) + tuple(x if q[3] >= 0 else -x for x in q)

    before = offset()
    reverse()
    between = offset()
    for i in range(9):
        reverse()
    after = offset()
    note("INFO Fixed: the offset %s, reversed %s, after ten %s" % (before, between, after))
    check("Fixed: ten times Reverse give the offset there was, with no drift",
          before == after or before[:3] == after[:3]
          and tuple(-x for x in before[3:]) == after[3:], after)
    s.solve()
    check("Fixed: and the pin where it was", s.side() == -was and abs(s.gap() - 5) < 1e-6, s.says())
    cancel()
    s.close()


def turns_with_the_face(reversed_):
    what = "reversed" if reversed_ else "as made"
    s = Scene("Turns" + ("R" if reversed_ else ""), "Fixed", holder=True)
    s.make()
    if reversed_:
        reverse()
        s.solve()
    ok()
    side = s.side()
    note("INFO Fixed, on a part's body, %s: %s" % (what, s.says()))
    for angle in (80, 200, 320):
        s.doc.Base.Placement = FreeCAD.Placement(V(), FreeCAD.Rotation(V(1, 0, 0), angle))
        s.doc.recompute()
        s.is_on("%s, the base's face turned to %d: the pin with it" % (what, angle), side)
    s.close()


def of_before():
    """What a file of before holds: the pin turned over by hand, the joint the
    same as if it had not been"""
    s = Scene("Before", "Fixed")
    s.make()
    ok()
    was = s.side()
    pin = s.doc.Pin
    mid, out, at, axis = s.frames()
    pin.Placement = FreeCAD.Placement(mid, FreeCAD.Rotation(V(1, 0, 0), 180)
                                      * pin.Placement.Rotation)
    pin.purgeTouched()
    settle(0.2)
    s.is_on("a file of before is written with the pin turned over", -was)
    s.again("of-before")
    s.is_on("a file of before, opened", -was)
    check("Fixed: opening it changed nothing",
          not FreeCADGui.getDocument(s.doc.Name).Modified
          and not [o.Name for o in s.doc.Objects if "Touched" in o.State],
          [o.Name for o in s.doc.Objects if "Touched" in o.State])
    s.solve()
    s.is_on("a file of before, a solve", -was)
    s.again("of-before-2")
    s.doc.Base.Height = 25
    s.doc.recompute()
    s.is_on("a file of before, the base 15 higher", -was)
    s.solve()
    s.is_on("a file of before, and a solve after it", -was)
    s.again("of-before-3")
    s.solve()
    s.is_on("a file of before, saved after that and opened, a solve", -was)
    s.close()

    # opened and looked at, then an edit undone
    s.doc = FreeCAD.openDocument(os.path.join(OUT, "of-before.FCStd"))
    settle(0.5)
    FreeCADGui.activeDocument().activeView().viewIsometric()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    for name in ("Pin", "Base", s.joint.Name):
        FreeCADGui.Selection.addSelection(s.doc.Name, name)
        settle(0.3)
    FreeCADGui.Selection.clearSelection()
    settle(0.5)
    check("Fixed: a file of before looked at is not marked changed",
          not FreeCADGui.getDocument(s.doc.Name).Modified)
    s.doc.UndoMode = 1
    s.doc.openTransaction("Base's height")
    s.doc.Base.Height = 25
    s.doc.recompute()
    s.doc.commitTransaction()
    s.is_on("a file of before, the base 15 higher in one step", -was)
    check("Fixed: that is one undo step", s.doc.UndoCount == 1, s.doc.UndoNames)
    s.doc.undo()
    settle(0.3)
    s.is_on("a file of before, that undone", -was)
    s.solve()
    s.is_on("a file of before, that undone, a solve", -was)
    s.close()

    # Reverse, before anything was solved
    s.doc = FreeCAD.openDocument(os.path.join(OUT, "of-before.FCStd"))
    settle(0.5)
    s.edit()
    reverse()
    s.is_on("a file of before, Reverse turns the pin back", was)
    s.solve()
    s.is_on("a file of before, Reverse and a solve", was)
    ok()
    s.is_on("a file of before, Reverse and OK", was)
    s.close()


def run():
    FreeCADGui.getMainWindow().showMaximized()
    FreeCADGui.activateWorkbench("AssemblyWorkbench")
    for part in [lambda k=k: as_it_stood(k) for k in KINDS[1:]] + [
            lambda k=k: stays(k) for k in KINDS] + [
            values, lambda: turns_with_the_face(False), lambda: turns_with_the_face(True),
            of_before]:
        try:
            part()
        except Exception:
            note("FAIL a part of the test broke off | "
                 + traceback.format_exc().replace("\n", " | "))
            if FreeCADGui.Control.activeDialog():
                cancel()
            for name in list(FreeCAD.listDocuments()):
                FreeCAD.closeDocument(name)
            settle(0.3)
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
