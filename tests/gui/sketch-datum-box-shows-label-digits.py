"""A dimension's value box opens on the number its label shows (register 475).

The label and the box each formatted the value their own way: the label with six
significant digits, the box with the user's decimals -- a distance of 12.3456789 read
"12.3457 mm" on the label and "12.35 mm" in the box. Now the box opens on the label's own
text, in the editor at the label and in the dialog; typing more digits is taken whole, and
applying without typing changes nothing -- the value is not cut to the digits shown.

Sketch: three lines, a Distance of 12.3456789 on the first, a horizontal distance of 10
on the second, an Angle of 33.3333333 degrees on the third.

For each dimension, in the editor at the label and in the dialog (the preference
Mod/Sketcher/General/EditDatumInPlace off):
  - the box opens on the label's text;
  - applying it untyped leaves the value as it was, to the last digit;
  - typing 7.25 (in the dialog 8.5) sets exactly that.
"""
import math
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
GENERAL = "User parameter:BaseApp/Preferences/Mod/Sketcher/General"
state = {"done": False, "dialog": None}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(n=12):
    for _ in range(n):
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.02)


def boxes():
    return [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QLineEdit,
                                                               "DatumValueEditorLine")
            if w.isVisible()]


def type_in(box, text):
    box.setText(text)
    box.textEdited.emit(text)
    settle(3)


def key(box, k):
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(box, QtGui.QKeyEvent(kind, k, QtCore.Qt.NoModifier))
    settle()


def labels(view):
    """the text of each dimension's label in the edit scene, in constraint order"""
    from pivy import coin

    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoDatumLabel"))
    search.setInterest(coin.SoSearchAction.ALL)
    search.apply(view.getAuxSceneGraph())
    out = []
    for i in range(search.getPaths().getLength()):
        node = search.getPaths()[i].getTail()
        text = str(node.getField("string").get().getString()).strip()
        if text.startswith('"') and text.endswith('"'):
            text = text[1:-1]
        out.append(text)
    return out


def dialog_action():
    """what the watchdog does with the next modal dialog: read its box, then OK, with or
    without typing first"""
    dialog = QtWidgets.QApplication.activeModalWidget()
    if dialog is None or state["dialog"] is None:
        return
    todo = state["dialog"]
    state["dialog"] = None
    edits = [w for w in dialog.findChildren(QtWidgets.QAbstractSpinBox)
             if w.objectName() == "labelEdit"]
    if not edits:
        todo["text"] = None
        dialog.reject()
        return
    line = edits[0].lineEdit()
    todo["text"] = line.text()
    if todo.get("type") is not None:
        line.selectAll()
        QtTest_type(line, todo["type"])
    buttons = dialog.findChild(QtWidgets.QDialogButtonBox)
    ok = buttons.button(QtWidgets.QDialogButtonBox.Ok) if buttons else None
    if ok is not None:
        ok.click()
    else:
        dialog.accept()


def QtTest_type(line, text):
    line.setText(text)
    line.textEdited.emit(text)
    QtCore.QCoreApplication.processEvents()


def run():
    try:
        import Part
        import Sketcher

        FreeCAD.ParamGet(GENERAL).RemBool("EditDatumInPlace")
        timer = QtCore.QTimer()
        timer.timeout.connect(dialog_action)
        timer.start(150)
        state["timer"] = timer

        FreeCADGui.getMainWindow().showMaximized()
        V = FreeCAD.Vector
        doc = FreeCAD.newDocument("DatumBoxDigits")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(-30, 10, 0), V(-15, 10, 0)), False)
        sk.addGeometry(Part.LineSegment(V(-30, -20, 0), V(-20, -20, 0)), False)
        sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(30, 12, 0)), False)
        sk.addConstraint(Sketcher.Constraint("Distance", 0, 12.3456789))
        sk.addConstraint(Sketcher.Constraint("DistanceX", 1, 10.0))
        sk.addConstraint(Sketcher.Constraint("Angle", 2, math.radians(33.3333333)))
        doc.recompute()
        FreeCADGui.getDocument(doc.Name).setEdit(sk)
        view = FreeCADGui.activeDocument().activeView()
        view.viewTop()
        view.fitAll()
        settle(40)
        panel = FreeCADGui.getMainWindow().findChild(QtWidgets.QListWidget,
                                                     "listWidgetConstraints")

        def value(k):
            v = sk.Constraints[k].Value
            return math.degrees(v) if k == 2 else v

        names = ("the distance of 12.3456789", "the distance of 10", "the angle")
        start = labels(view)
        note("INFO labels: %s" % start)
        if not check("the three labels are read", len(start) == 3, start):
            return

        for k, name in enumerate(names):
            # -- the editor at the label --------------------------------
            before = value(k)
            label = labels(view)[k]
            panel.itemActivated.emit(panel.item(k))
            settle()
            found = boxes()
            if check("at the label, %s: the box opens" % name, len(found) == 1, len(found)):
                text = found[0].text()
                check("at the label, %s: the box opens on the label's text" % name,
                      text == label, (text, label))
                key(found[0], QtCore.Qt.Key_Return)
                check("at the label, %s: applied untyped, the value is as it was" % name,
                      value(k) == before and not boxes(), (repr(before), repr(value(k))))
            # -- the dialog -------------------------------------------------
            FreeCAD.ParamGet(GENERAL).SetBool("EditDatumInPlace", False)
            settle()
            before = value(k)
            label = labels(view)[k]
            todo = {"type": None}
            state["dialog"] = todo
            panel.itemActivated.emit(panel.item(k))
            settle(25)
            check("in the dialog, %s: the box opens on the label's text" % name,
                  todo.get("text") == label, (todo.get("text"), label))
            check("in the dialog, %s: OK untyped leaves the value as it was" % name,
                  value(k) == before, (repr(before), repr(value(k))))
            todo = {"type": "8.5"}
            state["dialog"] = todo
            panel.itemActivated.emit(panel.item(k))
            settle(25)
            check("in the dialog, %s: typed 8.5 sets 8.5" % name,
                  abs(value(k) - 8.5) < 1e-9, (todo.get("text"), repr(value(k))))
            FreeCAD.ParamGet(GENERAL).RemBool("EditDatumInPlace")
            settle()
            panel.itemActivated.emit(panel.item(k))
            settle()
            found = boxes()
            if found:
                type_in(found[0], "7.25")
                key(found[0], QtCore.Qt.Key_Return)
            check("at the label, %s: typed 7.25 sets 7.25" % name,
                  abs(value(k) - 7.25) < 1e-9, repr(value(k)))

        # -- typing more digits than shown keeps them all --------------------
        panel.itemActivated.emit(panel.item(0))
        settle()
        found = boxes()
        if found:
            type_in(found[0], "12.3456789")
            key(found[0], QtCore.Qt.Key_Return)
        check("at the label: typed 12.3456789 is kept whole", value(0) == 12.3456789,
              repr(value(0)))
        label = labels(view)[0]
        panel.itemActivated.emit(panel.item(0))
        settle()
        found = boxes()
        if found:
            check("and the box opens again on the label's text", found[0].text() == label,
                  (found[0].text(), label))
            key(found[0], QtCore.Qt.Key_Return)
        check("and applied untyped, it stays whole", value(0) == 12.3456789, repr(value(0)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    FreeCAD.ParamGet(GENERAL).RemBool("EditDatumInPlace")
    try:
        FreeCADGui.activeDocument().resetEdit()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
