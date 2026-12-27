"""A sketch edit that is cancelled takes back its own changes and none of the
edit before it (register 1235).

A sketch drawn in and ended with OK, edited again and cancelled: what the first
edit drew went as well, with nothing done in the second. The step still open as
the edit is left was counted among those to undo; empty, it is dropped as the
undo begins, which took one step more -- the edit before, one step as a whole.
Claims, the transaction log on and off, the edit begun by a script and by a
double click:

  - cancelled with nothing done: the line of the edit before stays, no step of
    Undo is gone;
  - cancelled with a line drawn: that line goes and no other; an edit after it,
    cancelled with nothing done, changes nothing; one Redo brings the line;
  - two lines drawn, one undone in the edit, then cancelled: both gone, and
    nothing else; the same with both undone, and with an Undo further, into the
    edit before: the sketch is as the edit found it;
  - from inside a Pad's edit, the Pad's length changed there before: the length
    stays, and so does a sketch made there, without what was drawn in it;
  - from inside an assembly's edit.
"""
import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCP = App.ParamGet("User parameter:BaseApp/Preferences/Document")
V = App.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def button(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            return b
    return None


class Case:
    """One document with one sketch, edited one time after another"""

    def __init__(self, what, by_hand):
        self.what = what
        self.by_hand = by_hand
        self.doc = App.newDocument("CancelKeeps")
        self.doc.UndoMode = 1
        self.y = 10

    def setup(self, make):
        self.doc.openTransaction("Setup")
        made = make(self.doc)
        self.doc.commitTransaction()
        self.doc.recompute()
        settle()
        return made

    def enter(self, obj):
        if self.by_hand:
            obj.ViewObject.doubleClicked()
        else:
            Gui.getDocument(self.doc.Name).setEdit(obj)
        settle(0.8)

    def line(self, sk):
        self.doc.openTransaction("Add line")
        sk.addGeometry(Part.LineSegment(V(0, self.y, 0), V(10, self.y, 0)), True)
        self.doc.commitTransaction()
        self.y += 5
        settle(0.2)

    def end(self, which):
        b = button(which)
        if b is None:
            raise RuntimeError("no such button: %s" % which)
        b.click()
        settle(0.8)

    def ok(self):
        self.end(QtWidgets.QDialogButtonBox.Ok)

    def cancel(self):
        self.end(QtWidgets.QDialogButtonBox.Cancel)

    def lines(self, sk, want, claim):
        check("%s: %s" % (self.what, claim), len(sk.Geometry) == want,
              (len(sk.Geometry), self.doc.UndoNames, self.doc.RedoNames))

    def close(self):
        gdoc = Gui.getDocument(self.doc.Name)
        for _ in range(3):
            if gdoc.getInEdit():
                gdoc.resetEdit()
                settle(0.3)
        Gui.Control.closeDialog()
        App.closeDocument(self.doc.Name)
        settle(0.3)


def new_sketch(doc):
    sk = doc.addObject("Sketcher::SketchObject", "Sketch")
    sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 5, 0)), False)
    return sk


def redo(doc):
    if doc.RedoCount:
        Gui.runCommand("Std_Redo")
        settle(0.5)


def undo():
    Gui.runCommand("Std_Undo")
    settle(0.5)


def one_after_another(what, by_hand):
    c = Case(what, by_hand)
    doc = c.doc
    sk = c.setup(new_sketch)
    c.enter(sk)
    c.line(sk)
    c.ok()
    c.lines(sk, 2, "a line drawn and the edit ended with OK")
    steps = doc.UndoCount
    c.enter(sk)
    c.cancel()
    c.lines(sk, 2, "the next edit cancelled with nothing done, the line stays")
    check("%s: ... and every step of Undo" % what, doc.UndoCount >= steps,
          (steps, doc.UndoNames))
    c.enter(sk)
    c.line(sk)
    c.cancel()
    c.lines(sk, 2, "cancelled with a second line drawn, that one goes and no other")
    c.enter(sk)
    c.cancel()
    c.lines(sk, 2, "an edit after a cancelled one, cancelled with nothing done, changes nothing")
    c.enter(sk)
    c.line(sk)
    c.cancel()
    redo(doc)
    if len(sk.Geometry) == 2:  # what leaving the edit recomputed is a step by itself
        redo(doc)
    c.lines(sk, 3, "what a Cancel took, Redo brings")
    undo()
    c.lines(sk, 2, "... and Undo takes again, alone")

    for undone, claim in ((1, "two lines drawn, one undone in the edit, cancelled: both gone"),
                          (2, "both undone in the edit, cancelled: as the edit found it"),
                          (3, "undone into the edit before, cancelled: as the edit found it")):
        c.enter(sk)
        c.line(sk)
        c.line(sk)
        for _ in range(undone):
            undo()
        if Gui.getDocument(doc.Name).getInEdit() is None:
            note("INFO %s: %d times Undo ended the edit" % (what, undone))
            c.close()
            return
        c.cancel()
        c.lines(sk, 2, claim)
    c.close()


def inside_a_pad(what, by_hand):
    c = Case(what, by_hand)
    doc = c.doc

    def make(doc):
        body = doc.addObject("PartDesign::Body", "Body")
        profile = body.newObject("Sketcher::SketchObject", "Profile")
        p = [V(0, 0, 0), V(40, 0, 0), V(40, 20, 0), V(0, 20, 0)]
        profile.addGeometry([Part.LineSegment(p[i], p[(i + 1) % 4]) for i in range(4)], False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = profile
        pad.Length = 10
        return body, profile, pad

    body, profile, pad = c.setup(make)
    c.enter(profile)
    c.line(profile)
    c.ok()
    c.enter(pad)
    doc.openTransaction("Length")
    pad.Length = 33
    doc.commitTransaction()
    settle(0.3)
    Gui.getDocument(doc.Name).setEdit(profile)
    settle(0.8)
    c.line(profile)
    c.cancel()
    c.lines(profile, 5, "in a Pad's edit, its sketch cancelled: its own line goes and no other")
    check("%s: ... and the Pad's length stays" % what, pad.Length.Value == 33, pad.Length)
    for _ in range(2):
        if Gui.getDocument(doc.Name).getInEdit():
            Gui.getDocument(doc.Name).resetEdit()
            settle(0.4)
    c.enter(pad)
    doc.openTransaction("New sketch")
    new = body.newObject("Sketcher::SketchObject", "New")
    Gui.getDocument(doc.Name).setEdit(new)
    settle(0.8)
    c.line(new)
    name = new.Name
    c.cancel()
    new = doc.getObject(name)
    check("%s: a sketch made in the Pad's edit, cancelled: it stays, empty" % what,
          new is not None and len(new.Geometry) == 0,
          (new and len(new.Geometry), doc.UndoNames, doc.RedoNames))
    check("%s: ... with the Pad as it was" % what,
          pad.Length.Value == 33 and len(profile.Geometry) == 5,
          (pad.Length, len(profile.Geometry)))
    c.close()


def inside_an_assembly(what, by_hand):
    try:
        import AssemblyGui  # noqa: F401
    except ImportError as e:
        note("INFO no assembly: %s" % e)
        return
    c = Case(what, by_hand)
    doc = c.doc
    asm, sk = c.setup(lambda d: (d.addObject("Assembly::AssemblyObject", "Assembly"),
                                 new_sketch(d)))
    c.enter(sk)
    c.line(sk)
    c.ok()
    for draw in (False, True):
        Gui.getDocument(doc.Name).setEdit(asm)
        settle(0.8)
        doc.openTransaction("Label")
        asm.Label = "Named %d" % draw
        doc.commitTransaction()
        Gui.getDocument(doc.Name).setEdit(sk)
        settle(0.8)
        if draw:
            c.line(sk)
        c.cancel()
        c.lines(sk, 2, "from an assembly's edit, cancelled %s"
                % ("with a line drawn: that one goes" if draw else "with nothing done"))
        check("%s: ... and what the assembly's edit did stays" % what,
              asm.Label == "Named %d" % draw, asm.Label)
        for _ in range(2):
            if Gui.getDocument(doc.Name).getInEdit():
                Gui.getDocument(doc.Name).resetEdit()
                settle(0.4)
    c.close()


CASES = [(kind, log, by_hand) for log in (2, 0) for by_hand in (False, True)
         for kind in (one_after_another, inside_a_pad, inside_an_assembly)]


def step():
    if not CASES:
        DOCP.RemInt("TransactionLog")
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)
        return
    kind, log, by_hand = CASES.pop(0)
    DOCP.SetInt("TransactionLog", log)
    what = "log %s, %s" % ("on" if log else "off", "double click" if by_hand else "setEdit")
    try:
        kind(what, by_hand)
    except Exception:
        note("FAIL %s, %s: exception\n%s" % (kind.__name__, what, traceback.format_exc()))
        for name in list(App.listDocuments()):
            Gui.getDocument(name).resetEdit()
            Gui.Control.closeDialog()
            App.closeDocument(name)
    QtCore.QTimer.singleShot(300, step)


QtCore.QTimer.singleShot(2000, step)
