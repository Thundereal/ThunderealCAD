"""A datum's letter in its panel (register 1161).

A PartDesign Body, a 40 x 20 x 10 box, with the datums A and B and two
tolerances that cite A. What is checked:

  - a double click on a datum opens its panel with the letter at the top;
  - a letter typed there is the datum's at once, and the tolerances citing it
    read it at once too; a small letter typed is the capital;
  - OK is one undo step for the datum and the tolerances; Cancel puts all of
    them back;
  - a letter another datum of the part has, and what is no datum letter, are
    not taken: the panel says why, and the field shows the datum's letter again
    once it is left;
  - under ASME the letter I is refused, and that is said;
  - no other annotation's panel has the row.

  scripts/gui-test.sh tests/gui/pmi-datum-letter.py /tmp/pmi-datum-letter
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
import PMI
from PySide import QtCore, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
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


def panel():
    """The annotation's panel, while it is up"""
    for w in Gui.getMainWindow().findChildren(QtWidgets.QWidget, "PMITaskCallout"):
        if w.isVisible():
            return w
    return None


def letter():
    """The panel's field for the letter"""
    p = panel()
    return p.findChild(QtWidgets.QLineEdit, "letter") if p is not None else None


def refusal():
    """What the panel says of a letter it does not take; empty when nothing"""
    p = panel()
    said = p.findChild(QtWidgets.QLabel, "letterNote") if p is not None else None
    return said.text() if said is not None and said.isVisible() else ""


def opened(obj):
    obj.ViewObject.doubleClicked()
    settle(0.3)
    return letter()


def typed(text):
    field = letter()
    field.setFocus()
    field.selectAll()
    QtTest.QTest.keyClicks(field, text)
    settle(0.2)


def press(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            settle(0.3)
            return True
    return False


def run():
    try:
        App.Console.AttachObserver(observe)
        OK, CANCEL = QtWidgets.QDialogButtonBox.Ok, QtWidgets.QDialogButtonBox.Cancel
        doc = App.newDocument("DatumLetter")
        doc.UndoMode = 1
        body = doc.addObject("PartDesign::Body", "Body")
        box = doc.addObject("PartDesign::AdditiveBox", "Box")
        body.addObject(box)
        box.Length, box.Width, box.Height = 40, 20, 10
        pmi = doc.addObject("PMI::AnnotationSet", "PMI")
        body.addObject(pmi)
        doc.recompute()
        solid = body.SolidBodies[0]

        def add(kind, name, point, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for key, value in props.items():
                setattr(obj, key, value)
            obj.References = [(solid, [face_at(solid.Shape, point)])]
            return obj

        a = add("Datum", "DatumA", V(5, 5, 0), Letter="A")
        b = add("Datum", "DatumB", V(0, 5, 5), Letter="B")
        cites = [add("GeometricTolerance", "GT", at, Characteristic="Position", Value=0.05,
                     DatumSystem=PMI.frame(pmi, frame))
                 for at, frame in ((V(5, 5, 10), ["A", "B"]), (V(40, 5, 5), ["A"]))]
        doc.recompute()
        doc.clearUndos()
        Gui.ActiveDocument.ActiveView.viewIsometric()
        Gui.SendMsgToActiveView("ViewFit")
        settle(0.5)

        def frames():
            return [list(gt.DatumSystem.Compartments) for gt in cites]

        def drawn():
            return [gt.Presentation.hashCode() for gt in cites]

        field = opened(a)
        check("a datum's panel has its letter", field is not None and field.text() == "A",
              field.text() if field is not None else panel())
        if field is None:
            return
        rows = [w for w in panel().findChildren(QtWidgets.QWidget)
                if w.isVisible() and w.objectName() and not w.objectName().startswith("qt_")
                and w.objectName() not in ("annotation", "annotationLabel")]
        top = min(rows, key=lambda w: w.mapTo(panel(), QtCore.QPoint(0, 0)).y())
        check("at the top", top is field, top.objectName())
        before = drawn()
        typed("C")
        check("a letter typed is the datum's at once", a.Letter == "C" and not refusal(),
              (a.Letter, refusal()))
        check("the tolerances citing it read it", frames() == [["C", "B"], ["C"]], frames())
        check("and are drawn so at once", all(x != y for x, y in zip(before, drawn())))
        press(OK)
        check("OK is one undo step", doc.UndoCount == 1 and a.Letter == "C",
              (doc.UndoNames, a.Letter))
        doc.undo()
        settle(0.2)
        check("one undo puts all back", a.Letter == "A" and frames() == [["A", "B"], ["A"]],
              (a.Letter, frames()))
        doc.redo()
        settle(0.2)
        check("one redo sets all again", a.Letter == "C" and frames() == [["C", "B"], ["C"]],
              (a.Letter, frames()))
        doc.undo()
        doc.recompute()
        steps = doc.UndoCount

        opened(a)
        typed("d")
        check("a small letter is taken as the capital",
              a.Letter == "D" and letter().text() == "D", (a.Letter, letter().text()))
        press(CANCEL)
        check("Cancel puts the datum and the tolerances back",
              a.Letter == "A" and frames() == [["A", "B"], ["A"]] and doc.UndoCount == steps,
              (a.Letter, frames(), doc.UndoCount))

        opened(a)
        typed("B")
        check("a letter in use is not taken, and that is said",
              a.Letter == "A" and frames() == [["A", "B"], ["A"]] and "B" in refusal(),
              (a.Letter, frames(), refusal()))
        panel().findChild(QtWidgets.QAbstractSpinBox, "textHeight").setFocus()
        settle(0.2)
        check("left, the field has the datum's letter again", letter().text() == "A",
              letter().text())
        typed("7")
        check("what is no letter is not taken, and that is said",
              a.Letter == "A" and bool(refusal()), (a.Letter, refusal()))
        typed("E")
        check("a good one after it is, and nothing is said any more",
              a.Letter == "E" and not refusal(), (a.Letter, refusal()))
        press(CANCEL)
        check("nothing changed after Cancel", a.Letter == "A" and doc.UndoCount == steps)

        pmi.Standard = "ASME Y14.5-2018"
        doc.recompute()
        opened(b)
        typed("I")
        check("ASME has no datum I, and that is said",
              b.Letter == "B" and "ASME" in refusal(), (b.Letter, refusal()))
        press(CANCEL)

        opened(cites[1])
        check("a tolerance's panel has no such row", panel() is not None and letter() is None)
        press(CANCEL)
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
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
