"""An offset a file has from before, some of whose outlines grew as others
shrank, says so and is made anew from its panel (register 1326).

Part::Offset2D and a SubShapeBinder's Offset went by the way each outline was
drawn. What a file has of that is kept, _OffsetRule -1, for others may be built
on it: it is no error, and the object tells of it.

Run with QT_QPA_PLATFORM=offscreen: the pointer moved here is that platform's
own.

Claims, of an offset of a rectangle and of one drawn the other way round:
  - by the older rule one shrank and one grew, and it is not in error; the
    report view says so once at a recompute;
  - its tip in the tree has the note, and the binder's of such a kind too; the
    tip of an offset made now has none;
  - its panel opened and cancelled leaves it;
  - its panel opened and closed with OK, nothing changed in it, has both
    outlines shrunk, and the note is gone from the tip;
  - one undo has the older one back, with its note;
  - its source gets a spline, with which the older way may end the program: made
    by the present rule, which the report view says once, and the note is gone,
    there and from the tip.
"""
# gui-test: offscreen-only
# (scripts/gui-test.cmd and gui-test.sh: it holds only on QT_QPA_PLATFORM=offscreen
# and says SKIP elsewhere, so both launchers run it there)
import html
import os
import re
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
QTest = QtTest.QTest
NOTE = "Made by an older rule: some outlines grew and others shrank."
ANEW = "made anew by the present rule"
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=150):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def tree_view():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
                return w
        except RuntimeError:
            pass
    return None


def spot(tree, label):
    index = tree.indexAt(QtCore.QPoint(4, 4))
    while index.isValid():
        if (index.data(QtCore.Qt.DisplayRole) or "") == label:
            rect = tree.visualRect(index)
            return QtCore.QPoint(min(rect.left() + 40, tree.viewport().width() - 30),
                                 rect.center().y())
        index = tree.indexBelow(index)
    return None


def tips():
    """The texts of the tips that are up, as plain text in one line"""
    out = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        try:
            if not w.isVisible() or w.windowType() != QtCore.Qt.ToolTip:
                continue
            labels = [l for l in w.findChildren(QtWidgets.QLabel) if l.text()]
            if isinstance(w, QtWidgets.QLabel) and w.text():
                labels.append(w)
            for label in labels:
                if "<table>" not in label.text():
                    text = html.unescape(re.sub(r"<[^>]+>", " ", label.text()))
                    out.append(" ".join(text.split()))
        except RuntimeError:
            pass
    return out


def tip_of(label):
    tree = tree_view()
    at = spot(tree, label) if tree else None
    if at is None:
        return "no row of that label"
    QtGui.QCursor.setPos(tree.viewport().mapToGlobal(at))
    settle(30)
    QTest.mouseMove(tree.viewport(), at)
    settle(900)
    up = tips()
    QtGui.QCursor.setPos(mw().mapToGlobal(mw().rect().center()))
    settle(700)
    return " / ".join(up)


def widths(obj):
    return sorted(round(w.BoundBox.XLength, 3) for w in obj.Shape.Wires)


def told(text=NOTE):
    """How often the report view has the note, or another text"""
    for w in mw().findChildren(QtWidgets.QTextEdit):
        if w.metaObject().className() == "Gui::DockWnd::ReportOutput":
            return w.toPlainText().count(text)
    return None


def rectangle(x, back=False):
    at = [V(x, 0, 0), V(x + 30, 0, 0), V(x + 30, 20, 0), V(x, 20, 0)]
    if back:
        at.reverse()
    return Part.makePolygon(at + at[:1])


def close_panel(which):
    buttons = [b for box in mw().findChildren(QtWidgets.QDialogButtonBox) if box.isVisible()
               for b in [box.button(which)] if b is not None and b.isVisible()]
    if len(buttons) != 1:
        return False
    buttons[0].click()
    settle(500)
    return True


def run():
    doc = FreeCAD.newDocument("OlderOffset")
    doc.UndoMode = 1
    source = doc.addObject("Part::Feature", "Source")
    source.Shape = Part.makeCompound([rectangle(0), rectangle(60, True)])
    made = {}
    for label, rule in (("Older", -1), ("Present", 1)):
        offset = doc.addObject("Part::Offset2D", label)
        offset.Source = source
        offset.Value = -2
        offset.Intersection = True
        offset._OffsetRule = rule
        made[label] = offset
    plate = doc.addObject("Part::Feature", "Plate")
    big = Part.makePolygon([V(0, 0, 0), V(200, 0, 0), V(200, 90, 0), V(0, 90, 0), V(0, 0, 0)])
    hole = rectangle(20)
    hole.translate(V(0, 20, 0))
    plate.Shape = Part.makeFace([big, hole], "Part::FaceMakerBullseye")
    binder = doc.addObject("PartDesign::SubShapeBinder", "Binder")
    binder.Support = [(plate, ("Face1",))]
    binder.Offset = 2
    binder._OffsetRule = -1
    doc.recompute()
    settle(600)

    older, present = made["Older"], made["Present"]
    check("by the older rule one outline shrank and one grew, by the present both shrank",
          widths(older) == [26, 34] and widths(present) == [26, 26],
          (widths(older), widths(present)))
    check("it is not in error", older.isValid() and binder.isValid(), (older.State, binder.State))
    was = told()
    older.touch()
    doc.recompute()
    settle(400)
    check("the report view says so once at a recompute", was is not None and told() == was + 1,
          (was, told()))

    # a binder has its label from what it binds
    for obj in (older, binder):
        tip = tip_of(obj.Label)
        check("%s: its tip in the tree has the note" % obj.Name, NOTE in tip, tip)
    # which has nothing to tell but its label, and so shows no tip
    tip = tip_of("Present")
    check("Present: its tip has none", tip in ("", "Present"), tip)

    if check("the panel opens", FreeCADGui.ActiveDocument.setEdit(older.Name)):
        settle(600)
        check("... and is cancelled", close_panel(QtWidgets.QDialogButtonBox.Cancel))
        check("cancelled, it is as it was", older._OffsetRule == -1 and widths(older) == [26, 34],
              (older._OffsetRule, widths(older)))
    before = doc.UndoCount
    doc.openTransaction("Edit offset")
    if check("the panel opens again", FreeCADGui.ActiveDocument.setEdit(older.Name)):
        settle(600)
        check("... and is closed with OK", close_panel(QtWidgets.QDialogButtonBox.Ok))
        check("both outlines shrank", older._OffsetRule == 1 and widths(older) == [26, 26],
              (older._OffsetRule, widths(older)))
        tip = tip_of("Older")
        check("the note is gone from its tip", tip in ("", "Older"), tip)
        check("that was one undo step", doc.UndoCount == before + 1, (before, doc.UndoCount))
        doc.undo()
        settle(400)
        check("undone, the older one is back", older._OffsetRule == -1
              and widths(older) == [26, 34], (older._OffsetRule, widths(older)))
        tip = tip_of("Older")
        check("... with its note", NOTE in tip, tip)

    curve = Part.BSplineCurve()
    curve.interpolate([V(120, 10, 0), V(132, 2, 0), V(144, 10, 0), V(132, 18, 0)],
                      PeriodicFlag=True)
    was = told(), told(ANEW)
    for how in ("a spline comes in", "again"):
        source.Shape = Part.makeCompound([rectangle(0), rectangle(60, True),
                                          Part.Wire(curve.toShape())])
        doc.recompute([older])
        settle(400)
        check("%s: by the present rule, all shrank" % how, older._OffsetRule == 1
              and max(widths(older)) == 26, (older._OffsetRule, widths(older)))
        check("%s: the report view has said so once, and the note no more" % how,
              (told(), told(ANEW)) == (was[0], was[1] + 1), (was, told(), told(ANEW)))
    tip = tip_of("Older")
    check("the note is gone from its tip then", tip in ("", "Older"), tip)


def start():
    platform = QtGui.QGuiApplication.platformName()
    if platform != "offscreen":
        note("SKIP the platform is %r; this script moves the pointer and runs only with "
             "QT_QPA_PLATFORM=offscreen" % platform)
    else:
        try:
            run()
        except Exception:
            note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, start)
