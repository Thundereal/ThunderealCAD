"""Shift+Enter ends an edit as OK does, Shift+Esc as Cancel does (register
1190).

The user: "shall we differentiate ok and cancel when exit edit by keyboard
shortcut? Shift+enter maybe?" -- "Yes, do it. And hint the shortcut in status
bar when appreciate". Shift+Esc (Std_ResetEdit) was the one key for both, and
kept the changes. Std_ResetEdit still keeps them, its key now Shift+Enter;
Std_CancelEdit, Shift+Esc, takes them back. Each presses the button the
edit's panel has for it. Claims:

  - a Pad's panel: Shift+Enter keeps, a length typed and not confirmed
    included, and so does the number block's Enter; Shift+Esc takes the
    length back, and one Redo brings it again;
  - an OK the panel refuses leaves the edit on;
  - a sketch: Shift+Esc takes its lines back, Redo brings them; opened and
    nothing changed, Shift+Esc leaves nothing for Redo and says nothing;
  - a 3D annotation: Shift+Esc takes the tolerance back and Redo brings it
    (it was aborted, and gone); in a text of several lines Shift+Enter stays
    a new line;
  - an assembly's edit has no Cancel: both keys end it and keep the changes;
    a sketch edited from inside it goes back to it, one level for one press;
  - the status bar: OK and Cancel behind their keys while the panel is up,
    one hint in the assembly's edit, none when the edit is over; a sketch
    tool's own come first and the edit's are back when it ends; a key given
    to the command by the user is the one shown;
  - what Shift+Esc took back is said the first two times and not again.
"""
import os
import re
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import Part
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "OkAndCancelKeys"
Qt = QtCore.Qt
V = App.Vector
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
SHORTCUT = App.ParamGet("User parameter:BaseApp/Preferences/Shortcut")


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


def gdoc():
    return Gui.getDocument(DOC)


def edited():
    vp = gdoc().getInEdit()
    if not vp:
        return None
    # An assembly's view provider is its own Python type, without Object
    return next(o.Name for o in gdoc().Document.Objects if o.ViewObject == vp)


def view_widget():
    return gdoc().mdiViewsOfType("Gui::View3DInventor")[0].graphicsView().viewport()


def enter(obj, mode=0):
    gdoc().setEdit(obj, mode)
    settle(1.0)
    view_widget().setFocus()
    settle(0.3)


def press(key, mods=Qt.ShiftModifier, target=None):
    QtTest.QTest.keyClick(
        target or QtWidgets.QApplication.focusWidget() or Gui.getMainWindow(), key, mods)
    settle(1.2)


def keep():
    press(Qt.Key_Return)


def cancel():
    press(Qt.Key_Escape)


def leave():
    if edited():
        gdoc().resetEdit()
        settle(0.5)
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
        settle(0.3)


def shown(kind, name):
    for w in Gui.getMainWindow().findChildren(kind, name):
        if w.isVisible():
            return w
    return None


def type_into(name, text):
    """Typed into the panel's field, not confirmed"""
    box = shown(QtWidgets.QAbstractSpinBox, name)
    if box is None:
        raise RuntimeError("the panel has no field %s" % name)
    box.setFocus()
    box.selectAll()
    QtTest.QTest.keyClicks(box, text)
    settle(0.2)
    return box


def hint_html():
    # The status bar's registry names it by its id there
    return next(w for w in Gui.getMainWindow().statusBar().findChildren(QtWidgets.QLabel)
                if w.objectName() == "hintLabel").text()


def hints():
    """The messages of the status bar's hints, their keys (pictures) left out"""
    cells = re.findall(r"<td valign=bottom>(.*?)</td>", hint_html())
    return [re.sub(r"<[^>]*>", "", c).strip() for c in cells]


def message():
    label = Gui.getMainWindow().statusBar()
    texts = [w.text() for w in label.findChildren(QtWidgets.QLabel)
             if w.objectName() != "hintLabel"]
    return " ".join(texts)


def said():
    return "took the changes back" in message()


def redo():
    n = App.getDocument(DOC).RedoCount
    if n:
        Gui.runCommand("Std_Redo")
        settle(0.8)
    return n


def face_at(shape, point):
    return next("Face%d" % (i + 1) for i, f in enumerate(shape.Faces)
                if f.isInside(point, 1e-6, True))


def run():
    try:
        VIEW.RemInt("CancelEditNoteShown")
        mw = Gui.getMainWindow()
        mw.showMaximized()
        mw.activateWindow()
        doc = App.newDocument(DOC)
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        profile = body.newObject("Sketcher::SketchObject", "Profile")
        corners = [V(0, 0, 0), V(40, 0, 0), V(40, 20, 0), V(0, 20, 0)]
        profile.addGeometry([Part.LineSegment(corners[i], corners[(i + 1) % 4])
                             for i in range(4)], False)
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = profile
        pad.Length = 10
        profile.Visibility = False
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 5, 0)), False)
        asm = None
        try:
            import AssemblyGui  # noqa: F401
            asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        except Exception as e:
            note("INFO no assembly: %s" % e)
        doc.recompute()
        Gui.SendMsgToActiveView("ViewFit")
        settle(1.0)
        check("no edit, no hint of one", hints() == [], hints())

        # ---- a Pad ----
        doc.clearUndos()
        enter(pad)
        settle(0.5)
        check("a Pad's panel: the status bar has OK and Cancel",
              hints()[-2:] == ["OK", "Cancel"], hints())
        type_into("lengthEdit", "15")
        keep()
        check("Shift+Enter ends the edit", edited() is None, edited())
        check("... and keeps the length typed, not confirmed", pad.Length.Value == 15, pad.Length)
        check("... with nothing left in the status bar", hints() == [], hints())
        leave()
        enter(pad)
        type_into("lengthEdit", "16")
        press(Qt.Key_Enter, Qt.ShiftModifier | Qt.KeypadModifier)
        check("the number block's Enter does the same",
              edited() is None and pad.Length.Value == 16, (edited(), pad.Length))
        leave()
        doc.clearUndos()
        enter(pad)
        type_into("lengthEdit", "25")
        cancel()
        check("Shift+Esc ends the edit", edited() is None, edited())
        check("... and takes the length back", pad.Length.Value == 16, pad.Length)
        check("... and says so, the first time", said(), message())
        check("... and Redo brings it again", redo() and pad.Length.Value == 25, pad.Length)
        leave()

        # ---- an OK that is refused ----
        class Refuses:
            """A panel over the Pad's edit would not do: one that works as an edit"""

            def __init__(self):
                self.form = QtWidgets.QWidget()
                self.form.setWindowTitle("Refuses")
                self.calls = []

            def accept(self):
                self.calls.append("accept")
                return False

            def reject(self):
                self.calls.append("reject")
                Gui.Control.closeDialog()
                return True

        class Proxy:
            panel = None

            def __init__(self, vobj):
                vobj.Proxy = self

            def setEdit(self, vobj, mode=0):
                Proxy.panel = Refuses()
                Gui.Control.showDialog(Proxy.panel)
                return True

            def unsetEdit(self, vobj, mode=0):
                Gui.Control.closeDialog()
                return True

        odd = doc.addObject("Part::FeaturePython", "Odd")
        Proxy(odd.ViewObject)
        doc.recompute()
        enter(odd)
        keep()
        check("an OK the panel refuses leaves the edit on",
              edited() == "Odd" and Proxy.panel.calls == ["accept"], (edited(), Proxy.panel.calls))
        cancel()
        check("... and Shift+Esc is its Cancel", Proxy.panel.calls == ["accept", "reject"],
              Proxy.panel.calls)
        leave()

        # ---- a sketch ----
        doc.clearUndos()
        enter(sk)
        check("a sketch: OK and Cancel in the status bar", hints() == ["OK", "Cancel"], hints())
        Gui.runCommand("Sketcher_CreateLine")
        settle(0.6)
        tool = hints()
        check("a tool begun: its own hints first", tool and tool[0] != "OK", tool)
        QtTest.QTest.keyClick(view_widget(), Qt.Key_Escape)
        settle(1.0)
        check("... and the edit's are back when it ends", hints() == ["OK", "Cancel"], hints())
        doc.openTransaction("Add line")
        sk.addGeometry(Part.LineSegment(V(0, 30, 0), V(10, 30, 0)), False)
        doc.commitTransaction()
        settle(0.3)
        view_widget().setFocus()
        cancel()
        check("Shift+Esc takes a sketch's line back", edited() is None
              and len(sk.Geometry) == 1, (edited(), len(sk.Geometry)))
        check("... and says so, the second time", said(), message())
        for _ in range(5):
            if len(sk.Geometry) == 2 or not redo():
                break
        check("... and Redo brings it again", len(sk.Geometry) == 2, len(sk.Geometry))
        leave()
        doc.recompute()
        doc.clearUndos()
        VIEW.SetInt("CancelEditNoteShown", 0)
        before = VIEW.GetInt("CancelEditNoteShown", 0)
        enter(sk)
        cancel()
        check("a sketch opened and nothing changed: Shift+Esc leaves nothing for Redo",
              edited() is None and doc.RedoCount == 0, (edited(), doc.RedoNames))
        check("... and is no Cancel to speak of",
              VIEW.GetInt("CancelEditNoteShown", 0) == before, message())
        VIEW.SetInt("CancelEditNoteShown", 2)
        leave()

        # ---- a 3D annotation ----
        pmi = doc.addObject("PMI::AnnotationSet", "PMI")
        body.addObject(pmi)
        doc.recompute()
        solid = body.SolidBodies[0]
        width = doc.addObject("PMI::Dimension", "Width")
        pmi.addObject(width)
        width.Type = "Width"
        width.References = [(solid, [face_at(solid.Shape, V(0, 10, 5)),
                                     face_at(solid.Shape, V(40, 10, 5))])]
        text = doc.addObject("PMI::Note", "Note")
        pmi.addObject(text)
        text.Text = ["DEBURR"]
        text.References = [(solid, [face_at(solid.Shape, V(5, 0, 5))])]
        doc.recompute()
        doc.clearUndos()
        enter(width)
        shown(QtWidgets.QDoubleSpinBox, "upper").setValue(0.1)
        settle(0.3)
        was = float(width.Upper)
        view_widget().setFocus()
        cancel()
        check("Shift+Esc takes a dimension's tolerance back",
              edited() is None and was != 0 and float(width.Upper) == 0,
              (edited(), was, width.Upper))
        check("... and Redo brings it again", redo() and float(width.Upper) == was,
              (doc.RedoNames, width.Upper))
        check("... with nothing said the third time",
              VIEW.GetInt("CancelEditNoteShown", 0) == 2, VIEW.GetInt("CancelEditNoteShown", 0))
        leave()
        enter(text)
        field = shown(QtWidgets.QPlainTextEdit, "text") or next(
            (w for w in mw.findChildren(QtWidgets.QPlainTextEdit)
             if w.isVisible() and "DEBURR" in w.toPlainText()), None)
        if check("a note's panel has a text of several lines", field is not None):
            field.setFocus()
            field.moveCursor(field.textCursor().MoveOperation.End)
            QtTest.QTest.keyClick(field, Qt.Key_Return, Qt.ShiftModifier)
            QtTest.QTest.keyClicks(field, "ALL")
            settle(0.8)
            check("... where Shift+Enter is a new line, the edit goes on",
                  edited() == "Note" and len(field.toPlainText().split("\n")) == 2,
                  (edited(), field.toPlainText()))
            view_widget().setFocus()
            keep()
            check("... and ends it from the view", edited() is None
                  and list(text.Text) == ["DEBURR", "ALL"], (edited(), text.Text))
        leave()

        # ---- an edit with nothing to cancel ----
        if asm is not None:
            for name, way in (("Shift+Enter", keep), ("Shift+Esc", cancel)):
                enter(asm)
                check("an assembly's edit: one hint", hints() == ["finish"], hints())
                asm.Label = "By " + name
                view_widget().setFocus()
                way()
                check("... %s ends it and keeps the changes" % name,
                      edited() is None and asm.Label == "By " + name, (edited(), asm.Label))
                leave()
            enter(asm)
            enter(sk)
            check("a sketch from inside the assembly's edit", edited() == "Sketch", edited())
            cancel()
            check("... goes back to it by one Shift+Esc", edited() == "Assembly", edited())
            view_widget().setFocus()
            keep()
            check("... and a Shift+Enter ends that", edited() is None, edited())
            leave()

        # ---- a key of the user's own ----
        enter(sk)
        first = hint_html()
        cmd = Gui.Command.get("Std_ResetEdit")
        cmd.setShortcut("Ctrl+J")
        settle(0.3)
        leave()
        enter(sk)
        check("a key given by the user is the one shown",
              hints() == ["OK", "Cancel"] and hint_html() != first, hints())
        view_widget().setFocus()
        press(Qt.Key_J, Qt.ControlModifier)
        check("... and ends the edit", edited() is None, edited())
        cmd.resetShortcut()
        leave()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    finish()


def finish():
    try:
        leave()
    except Exception:
        pass
    VIEW.RemInt("CancelEditNoteShown")
    SHORTCUT.RemString("Std_ResetEdit")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
