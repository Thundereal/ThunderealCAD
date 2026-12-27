"""The Python wrapper of a widget that is deleted is let go of.

Register 1252. The program gave its wrappers of deleted widgets no longer valid,
and left them in shiboken's list under the widget's address. A widget made
there later was given the old wrapper, as long as somebody held it: a task
panel that keeps its button box got that box for a combo box of its next form,
raised, and the edit it had been opened for was lost without a word.

Claims:
  - of the widgets of many forms loaded while forty old button boxes are held,
    each is of its own class and can be asked, also those made where one of the
    boxes was (how many were is noted);
  - the old wrappers gone too, the new ones are the same objects and answer;
  - a widget wrapped twice, one made by Python, one deleted from Python, and
    one the program deletes and Python made: gone, they are said to be, and the
    program goes on;
  - so it does to its end, with wrappers held of the window and the program.
"""
import gc
import os
import traceback

import FreeCAD
import FreeCADGui
import shiboken6
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KEPT = []

FORM = """<?xml version="1.0" encoding="UTF-8"?>
<ui version="4.0"><class>Form</class><widget class="QWidget" name="Form">
<layout class="QVBoxLayout" name="all">%s</layout></widget></ui>"""
KINDS = ("QLabel", "QComboBox", "QCheckBox", "QFrame", "QWidget", "QPushButton")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def address(widget):
    return shiboken6.getCppPointer(widget)[0]


class Panel:
    """Keeps its button box, as CAM's do"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.box = None

    def getStandardButtons(self):
        return QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel

    def modifyStandardButtons(self, box):
        self.box = box


def old_boxes(count):
    """Button boxes of panels closed since, and where they were"""
    boxes, where = [], set()
    for _ in range(count):
        panel = Panel()
        FreeCADGui.Control.showDialog(panel)
        QTest.qWait(20)
        boxes.append(panel.box)
        where.add(address(panel.box))
        FreeCADGui.Control.closeDialog()
        QTest.qWait(40)
    return boxes, where


def forms(path, count):
    """The named widgets of `count` forms: (kind it should be, wrapper)"""
    made = []
    for _ in range(count):
        form = FreeCADGui.PySideUic.loadUi(path)
        KEPT.append(form)
        for i in range(60):
            made.append((KINDS[i % len(KINDS)], getattr(form, "w%d" % i)))
    return made


def gone(widget):
    try:
        widget.objectName()
        return False
    except RuntimeError:
        return True


def run():
    try:
        path = os.path.join(OUT, "form.ui")
        with open(path, "w", encoding="utf-8") as f:
            f.write(FORM % "".join('<item><widget class="%s" name="w%d"/></item>'
                                   % (KINDS[i % len(KINDS)], i) for i in range(60)))
        boxes, where = old_boxes(40)
        check("the boxes of the closed panels are gone", all(gone(b) for b in boxes),
              sum(not gone(b) for b in boxes))
        made = forms(path, 10)
        wrong = []
        met = 0
        for kind, widget in made:
            try:
                met += address(widget) in where
                if type(widget).__name__ != kind or widget.metaObject().className() != kind:
                    wrong.append((kind, type(widget).__name__))
            except RuntimeError as e:
                wrong.append((kind, str(e)[:80]))
        note("INFO %d of %d widgets were made where an old box had been" % (met, len(made)))
        check("every widget is of its own class", wrong == [], (len(wrong), wrong[:3]))

        ids = [id(w) for _k, w in made]
        del boxes
        gc.collect()
        again = [w for form in KEPT[-10:] for w in (getattr(form, "w%d" % i) for i in range(60))]
        check("the old wrappers gone, the new ones are the same and answer",
              [id(w) for w in again] == ids and not any(gone(w) for w in again))

        window = FreeCADGui.getMainWindow()
        for tag, make in (("made by Python", lambda: QtWidgets.QLabel("one")),
                          ("made by the program", lambda: FreeCADGui.UiLoader().createWidget("QLabel"))):
            widget = make()
            window.addStatusBarItem(widget, "probe", "Probe")
            second = window.statusBarItem("probe")
            third = shiboken6.wrapInstance(address(widget), QtWidgets.QWidget)
            check("a widget %s, wrapped again: all answer" % tag,
                  not gone(widget) and not gone(second) and not gone(third))
            window.removeStatusBarItem("probe")
            widget.deleteLater()
            QTest.qWait(200)
            QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
            check("deleted by the program: all are said to be gone",
                  gone(widget) and gone(second), (gone(widget), gone(second), gone(third)))
            del widget, second, third
            gc.collect()

        widget = QtWidgets.QLabel("two")
        window.addStatusBarItem(widget, "probe", "Probe")
        second = window.statusBarItem("probe")
        shiboken6.delete(widget)
        check("deleted from Python: gone too", gone(widget) and gone(second))
        del widget, second
        gc.collect()
        QTest.qWait(300)
        check("and the program goes on", window.isVisible())
        KEPT.extend([window, QtWidgets.QApplication.instance(), window.menuBar(),
                     window.statusBar()])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
