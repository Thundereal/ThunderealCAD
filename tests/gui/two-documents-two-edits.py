"""An edit in each of two documents: the end of one leaves the other its panel (register 1123).

The user, 2026-12-25: "when switch to the editing document, the edit panel is
already gone, dismissed by finishing editing in the other document". The panel
of an annotation was closed a moment after its edit ended, by a call that names
no panel: its own was gone by then, and the one left was the other document's.
The Surface tools and Part's thickness closed theirs the same way.

Claims, for an annotation, a surface network, a thickness and a Part Design box
in edit in the first document, and in edit in the second one each of them:
  - both are in edit, each with its panel;
  - OK in the second: its edit is over and its panel gone, the first is in edit
    with its panel still, and there it is when one comes back to the first;
  - Cancel in the first then: over, no panel left anywhere;
  - the same with the second edit ended by "End edit" (resetEdit) while the first
    document is the one in front;
  - Gui.Control.closeDialog() where the document in front has none: the other
    document's panel stays.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def gui(doc):
    return FreeCADGui.getDocument(doc.Name)


def front(doc):
    FreeCADGui.getMainWindow().setActiveWindow(
        gui(doc).mdiViewsOfType("Gui::View3DInventor")[0])
    FreeCAD.setActiveDocument(doc.Name)
    settle(0.5)


def in_edit(doc):
    vp = gui(doc).getInEdit()
    return vp.Object.Name if vp else None


def panel():
    """Whether the document in front has a panel with an OK button in sight"""
    return any(b.isVisible() and b.button(QtWidgets.QDialogButtonBox.Ok) is not None
               for b in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox)) \
        and bool(FreeCADGui.Control.activeDialog())


def press(which):
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle(0.8)
            return True
    return False


def annotation(doc):
    import PMI
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    pmi = PMI.getSet(body)
    doc.recompute()
    solid = body.SolidBodies[0]
    n = doc.addObject("PMI::Note", "Note")
    pmi.addObject(n)
    n.References = [(solid, ["Face1"])]
    n.Text = ["note"]
    return n


def network(doc):
    import Surface  # noqa: F401
    import SurfaceGui  # noqa: F401
    lines = [((0, 0, 0), (10, 0, 0)), ((0, 10, 0), (10, 10, 0)),
             ((0, 0, 0), (0, 10, 0)), ((10, 0, 0), (10, 10, 0))]
    made = []
    for k, (p, q) in enumerate(lines):
        o = doc.addObject("Part::Feature", "Line%d" % k)
        o.Shape = Part.makeLine(V(*p), V(*q))
        made.append(o)
    n = doc.addObject("Surface::Network", "Network")
    n.Profiles = [(made[0], ("Edge1",)), (made[1], ("Edge1",))]
    n.Guides = [(made[2], ("Edge1",)), (made[3], ("Edge1",))]
    return n


def thickness(doc):
    b = doc.addObject("Part::Box", "Block")
    doc.recompute()
    t = doc.addObject("Part::Thickness", "Thickness")
    t.Faces = (b, ["Face6"])
    t.Value = 1
    return t


def design_box(doc):
    body = doc.addObject("PartDesign::Body", "DesignBody")
    return body.newObject("PartDesign::AdditiveBox", "DesignBox")


KINDS = (("annotation", annotation), ("network", network), ("thickness", thickness),
         ("design box", design_box))


def pair(a_name, make_a, b_name, make_b, count):
    """An edit of the one kind in a first document, of the other in a second"""
    what = "%s, then %s" % (a_name, b_name)
    A = FreeCAD.newDocument("First%d" % count)
    a = make_a(A)
    A.recompute()
    B = FreeCAD.newDocument("Second%d" % count)
    b = make_b(B)
    B.recompute()
    try:
        for end in ("OK", "End edit"):
            front(A)
            gui(A).setEdit(a)
            settle(0.6)
            had = panel()
            front(B)
            gui(B).setEdit(b)
            settle(0.6)
            if not check("%s: both in edit, each with its panel" % what,
                         had and panel() and in_edit(A) == a.Name and in_edit(B) == b.Name,
                         (had, panel(), in_edit(A), in_edit(B))):
                return
            if end == "OK":
                press(QtWidgets.QDialogButtonBox.Ok)
                gone = not panel()
                front(A)
            else:
                front(A)
                gui(B).resetEdit()
                settle(0.8)
                gone = True
            check("%s, %s in the second: the first is in edit with its panel" % (what, end),
                  gone and in_edit(B) is None and in_edit(A) == a.Name and panel(),
                  (gone, in_edit(B), in_edit(A), panel()))
            front(B)
            FreeCADGui.Control.closeDialog()
            settle(0.4)
            front(A)
            check("%s: a close asked for where there is none leaves it" % what, panel(), panel())
            press(QtWidgets.QDialogButtonBox.Cancel)
            check("%s: Cancel in the first: over" % what,
                  in_edit(A) is None and not panel(), (in_edit(A), panel()))
            gui(A).resetEdit()
    finally:
        for d in (A, B):
            gui(d).resetEdit()
            FreeCAD.closeDocument(d.Name)
        settle(0.3)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1)
        count = 0
        for i, (a_name, make_a) in enumerate(KINDS):
            for b_name, make_b in (KINDS[i], KINDS[(i + 1) % len(KINDS)]):
                count += 1
                pair(a_name, make_a, b_name, make_b, count)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
