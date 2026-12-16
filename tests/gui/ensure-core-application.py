"""The GUI's Qt application is the GUI's own (register 318).

FreeCAD.ensureCoreApplication() makes a console process's Qt application
on its main thread, and only there. In the GUI a QApplication is there
before anything asks: the call finds it, makes nothing, and leaves it the
QApplication it was -- on the main thread, its event dispatcher alive.
"""
import os
import traceback

import FreeCAD
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def run():
    try:
        before = QtCore.QCoreApplication.instance()
        check("the GUI's application is a QApplication",
              isinstance(before, QtWidgets.QApplication), type(before).__name__)
        check("ensureCoreApplication() finds one", FreeCAD.ensureCoreApplication() is True)
        after = QtCore.QCoreApplication.instance()
        check("and it is the same one, still a QApplication",
              after is before and isinstance(after, QtWidgets.QApplication),
              type(after).__name__)
        check("on the main thread, its event dispatcher alive",
              after.thread() == QtCore.QThread.currentThread()
              and QtCore.QAbstractEventDispatcher.instance(after.thread()) is not None)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QCoreApplication.exit(0)


QtCore.QTimer.singleShot(500, run)
