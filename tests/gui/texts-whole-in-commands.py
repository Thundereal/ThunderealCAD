"""A text a document holds goes into a command whole, whatever it holds.

Panels and commands write what they do as Python, and a text of the document's
-- an object's label, the name of a referenced face -- goes into it as a
literal. With a quote, a backslash at its end or a new line in it the text
ended early: the command failed, or the text came out another one
(register 1354). Any text is a label, and a link property keeps the name of a
face as it was given, also one its shape has not. What is checked, with such
texts, by OK of the panel or by the command itself:

  - a pad's references (up to shape, start, axis) are after OK as before;
  - a hole's start reference;
  - an attachment, its offset changed;
  - a FEM constraint's references and a force's direction, also with a colon in
    a name, which the panel's own list has between object and name;
  - a part with such a label inserted into an assembly: what is recorded for a
    macro gives the link the label;
  - an object dragged on the tree to make a link of it: the same;
  - nothing of it is reported as an error;
  - an ordinary name is written in the command as ever: 'Face1'.

  scripts/gui-test.sh tests/gui/texts-whole-in-commands.py /tmp/texts-whole
"""

import ast
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
App.ParamGet("User parameter:BaseApp/Preferences/Macro").SetBool("ScriptToPyConsole", True)
Qt = QtCore.Qt
V = App.Vector
TEXTS = {
    "a quote": "Bob's plate",
    "a double quote": 'the 3" plate',
    "a backslash at its end": "plate\\",
    "a new line": "plate\nof two lines",
}
reported = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical") or "SyntaxError" in msg:
        reported.append(msg.strip()[-160:])


def settle(ms=250):
    timer = QtCore.QElapsedTimer()
    timer.start()
    while timer.elapsed() < ms or Gui.isBuildingVisuals():
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)


def boxes_away():
    """A message box a failed command puts up is closed, and told"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        reported.append("a box: " + (box.text() if hasattr(box, "text") else box.windowTitle()))
        box.close()


def okay():
    """OK of the open panel; whether there was one"""
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        ok = box.button(QtWidgets.QDialogButtonBox.Ok)
        if box.isVisible() and ok is not None:
            ok.click()
            settle()
            return True
    return False


def shut():
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    if Gui.ActiveDocument:
        Gui.ActiveDocument.resetEdit()
    settle()


def console():
    w = Gui.getMainWindow().findChild(QtWidgets.QPlainTextEdit, "Python console")
    return w.toPlainText() if w else ""


def refs(prop):
    """A link property's value, as the object's name and the faces' names"""
    if not prop:
        return prop
    if isinstance(prop, tuple):
        prop = [prop]
    return [(o.Name, tuple([s] if isinstance(s, str) else s)) for o, s in prop]


def rectangle(sketch, w, h):
    p = [V(0, 0), V(w, 0), V(w, h), V(0, h)]
    for i in range(4):
        sketch.addGeometry(Part.LineSegment(p[i], p[(i + 1) % 4]))


def body(name):
    doc = App.newDocument(name)
    b = doc.addObject("PartDesign::Body", "Body")
    s = b.newObject("Sketcher::SketchObject", "Sketch")
    rectangle(s, 40, 30)
    pad = b.newObject("PartDesign::Pad", "Pad")
    pad.Profile = s
    pad.Length = 10
    other = doc.addObject("Part::Box", "Other")
    doc.recompute()
    settle()
    return doc, b, s, pad, other


def edited(what, obj, names, refusal=()):
    """The object's panel opened and OK pressed: its references are kept. OK may
    be refused with one of the words given, for a face there is none of"""
    before = {n: refs(getattr(obj, n)) for n in names}
    reported.clear()
    Gui.ActiveDocument.setEdit(obj.Name)
    settle()
    opened = okay()
    refused = any(words in r for words in refusal for r in reported)
    if refused:
        reported[:] = [r for r in reported if "literal" in r or "syntax" in r]
    after = {n: refs(getattr(obj, n)) for n in names}
    check("%s: the panel opened and closed by OK" % what,
          opened and (refused or not Gui.Control.activeDialog()), reported[:2])
    check("%s: its references are as they were" % what, after == before,
          "" if after == before else (after, before))
    check("%s: nothing is reported" % what, not reported, reported[:2])
    shut()


def pads():
    doc, b, s, pad, other = body("Pads")
    pad.UpToShape = [(other, ["Face1"])]
    pad.StartReference = (other, ["Face1"])
    pad.Type = "Length"
    doc.recompute()
    edited("a pad, an ordinary name", pad, ("UpToShape", "StartReference"))
    line = next((l for l in reversed(console().splitlines()) if ".StartReference = " in l), "")
    check("a pad, an ordinary name: it is written in the command as ever",
          line.endswith("StartReference = (App.getDocument('Pads').getObject('Other'), "
                        "['Face1'])"), line)
    for why, text in TEXTS.items():
        pad.UpToShape = [(other, [text])]
        pad.UpToShape2 = [(other, [text])]
        pad.StartReference = (other, [text])
        pad.Type = "Length"
        doc.recompute()
        edited("a pad, %s" % why, pad, ("UpToShape", "UpToShape2", "StartReference"))
    App.closeDocument(doc.Name)


def holes():
    doc, b, s, pad, other = body("Holes")
    c = b.newObject("Sketcher::SketchObject", "Circle")
    c.Placement.Base = V(0, 0, 10)
    c.addGeometry(Part.Circle(V(20, 15), V(0, 0, 1), 3))
    doc.recompute()
    hole = b.newObject("PartDesign::Hole", "Hole")
    hole.Profile = c
    hole.Diameter = 6
    hole.Depth = 5
    doc.recompute()
    for why, text in TEXTS.items():
        hole.StartReference = (other, [text])
        doc.recompute()
        edited("a hole, %s" % why, hole, ("StartReference",))
    App.closeDocument(doc.Name)


def attachments():
    doc = App.newDocument("Attached")
    other = doc.addObject("Part::Box", "Other")
    plane = doc.addObject("Part::Plane", "Plane")
    doc.recompute()
    settle()
    for why, text in TEXTS.items():
        plane.AttachmentSupport = [(other, text)]
        plane.MapMode = "Deactivated"
        doc.recompute()
        before = refs(plane.AttachmentSupport)
        reported.clear()
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(doc.Name, plane.Name)
        Gui.runCommand("Part_EditAttachment")
        settle()
        flip = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QCheckBox, "checkBoxFlip")
                if w.isVisible()]
        for w in flip:
            w.click()
        settle(100)
        opened = okay()
        check("an attachment, %s: its panel opened, changed and closed by OK" % why,
              opened and bool(flip) and not Gui.Control.activeDialog(), (opened, len(flip)))
        after = refs(plane.AttachmentSupport)
        check("an attachment, %s: it is as it was" % why, after == before,
              "" if after == before else (after, before))
        check("an attachment, %s: nothing is reported" % why, not reported, reported[:2])
        shut()
    App.closeDocument(doc.Name)


def constraints():
    doc = App.newDocument("Constraints")
    other = doc.addObject("Part::Box", "Other")
    fixed = doc.addObject("Fem::ConstraintFixed", "Fixed")
    force = doc.addObject("Fem::ConstraintForce", "Force")
    force.References = [(other, "Face1")]
    doc.recompute()
    settle()
    none = "which the constraint refers to"
    for why, text in list(TEXTS.items()) + [("a colon", "plate: Bob")]:
        fixed.References = [(other, "Face1"), (other, text)]
        edited("a fixed constraint, %s" % why, fixed, ("References",), (none,))
        force.Direction = (other, [text])
        edited("a force, %s" % why, force, ("References", "Direction"),
               ("Invalid shape name", none))
        # a face there is none of is reported at each recompute, the next
        # constraint's too
        force.Direction = None
        doc.recompute()
    App.closeDocument(doc.Name)


def label_recorded(command):
    """The label the recorded command gives; None: it is no Python, or gives none"""
    try:
        for one in ast.parse(command).body:
            if isinstance(one, ast.Assign) and ast.unparse(one.targets[0]) == "item.Label":
                return ast.literal_eval(one.value)
    except (SyntaxError, ValueError):
        pass
    return None


def assemblies():
    Gui.activateWorkbench("AssemblyWorkbench")
    settle()
    App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetInt("GroundFirstPart", 2)
    recorded = []
    record = Gui.doCommandSkip

    def kept(command):
        recorded.append(command)
        return record(command)
    Gui.doCommandSkip = kept
    try:
        inserts(recorded)
    finally:
        Gui.doCommandSkip = record


def inserts(recorded):
    for why, text in TEXTS.items():
        doc = App.newDocument("Assembled")
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.newObject("Assembly::JointGroup", "Joints")
        part = doc.addObject("Part::Box", "Plate")
        part.Label = text
        doc.recompute()
        settle()
        Gui.ActiveDocument.setEdit(asm.Name)
        settle()
        reported.clear()
        recorded.clear()
        Gui.runCommand("Assembly_InsertLink")
        settle()
        lists = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget, "partList")
                 if w.isVisible()]
        row = None
        if lists:
            for i in range(lists[0].topLevelItemCount()):
                top = lists[0].topLevelItem(i)
                for j in range(top.childCount()):
                    if top.child(j).text(0) == text:
                        row = top.child(j)
        if check("inserted into an assembly, %s: the part is listed" % why, row is not None):
            lists[0].itemClicked.emit(row, 0)
            settle()
        okay()
        got = [o.Label for o in asm.Group if o.isDerivedFrom("App::Link")]
        said = label_recorded("\n".join(recorded))
        check("inserted into an assembly, %s: the label recorded is the link's" % why,
              len(got) == 1 and said == got[0], (said, got))
        check("inserted into an assembly, %s: nothing is reported" % why, not reported,
              reported[:2])
        shut()
        App.closeDocument(doc.Name)
        settle()


def tree():
    return next(t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
                if t.isVisible() and t.metaObject().className() == "Gui::TreeWidget")


def line_of(label):
    """The tree's line of a label, as the model's index"""
    m = tree().model()
    found = m.match(m.index(0, 0), Qt.DisplayRole, label, 1, Qt.MatchExactly | Qt.MatchRecursive)
    return QtCore.QPersistentModelIndex(found[0]) if found else None


def drags():
    for why, text in TEXTS.items():
        doc = App.newDocument("Dragged")
        part = doc.addObject("Part::Box", "Plate")
        part.Label = text
        doc.recompute()
        settle()
        t = tree()
        t.expandAll()
        settle()
        item = line_of(text)
        # the document's line, which has a mark after the name while unsaved
        target = item.parent() if item else None
        if not check("dragged, %s: both lines are in the tree" % why,
                     target is not None and target.isValid()):
            App.closeDocument(doc.Name)
            continue
        reported.clear()
        t.clearSelection()
        t.selectionModel().select(QtCore.QModelIndex(item), QtCore.QItemSelectionModel.Select
                                  | QtCore.QItemSelectionModel.Rows)
        settle(100)
        data = QtCore.QMimeData()
        data.setData("application/x-qabstractitemmodeldatalist", QtCore.QByteArray(b"x"))
        at = QtCore.QPointF(t.visualRect(QtCore.QModelIndex(target)).center())
        acts = Qt.MoveAction | Qt.CopyAction | Qt.LinkAction
        action = Qt.LinkAction
        for kind in (QtGui.QDragEnterEvent, QtGui.QDragMoveEvent):
            e = kind(at.toPoint(), acts, data, Qt.LeftButton, Qt.AltModifier)
            QtWidgets.QApplication.sendEvent(t.viewport(), e)
            if e.isAccepted():
                action = e.dropAction()
        e = QtGui.QDropEvent(at, acts, data, Qt.LeftButton, Qt.AltModifier)
        e.setDropAction(action)
        QtWidgets.QApplication.sendEvent(t.viewport(), e)
        QtWidgets.QApplication.sendEvent(t.viewport(), QtGui.QDragLeaveEvent())
        settle()
        got = [o.Label for o in doc.Objects if o.isDerivedFrom("App::Link")]
        check("dragged, %s: the link has the object's label" % why,
              len(got) == 1 and got[0].startswith(text), got)
        check("dragged, %s: nothing is reported" % why, not reported, reported[:2])
        App.closeDocument(doc.Name)
        settle()


def run():
    App.Console.AttachObserver(observe)
    watch = QtCore.QTimer()
    watch.timeout.connect(boxes_away)
    watch.start(300)
    Gui.activateWorkbench("PartDesignWorkbench")
    settle()
    for case in (pads, holes, attachments, constraints, assemblies, drags):
        try:
            case()
        except Exception:
            check("%s: the case ran" % case.__name__, False, traceback.format_exc()[-600:])
            shut()
    watch.stop()


def finish():
    note("DONE")
    App.Console.DetachObserver(observe)
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    Gui.getMainWindow().close()
    QtCore.QTimer.singleShot(3000, lambda: os._exit(0))


def start():
    try:
        run()
    except Exception:
        note("FAIL the test ran | " + traceback.format_exc())
    finish()


QtCore.QTimer.singleShot(2500, start)
