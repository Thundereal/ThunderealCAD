"""A C++ exception from a PyCXX method inside a Qt slot ends as a Python
exception in the slot (the PyCXX hook, docs/PythonBindings.md).

Fem's StdMeshers_MaxElementArea.setMaxArea catches nothing; with a
non-positive area SMESH throws SALOME_Exception. PyCXX's dispatchers caught
only their own exceptions, so before, it went on through the slot's Python
frames, PySide and Qt into GUIApplication::notify: the slot's except and the
line after it skipped. Claims:
  - in a timer's slot, the throwing call's except is reached, with a Python
    exception, and so is the line after the try;
  - in a slot that does not catch it, the exception ends as a Python
    traceback: the slot does not return, a timer after it still fires, and
    the program runs on to DONE.
"""

import os
import traceback

import FreeCAD
import FreeCADGui
import Fem
from PySide import QtCore

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def throwFromPyCxx():
    """A PyCXX method with no catch of its own: SMESH throws SALOME_Exception"""
    Fem.StdMeshers_MaxElementArea(1, Fem.FemMesh()).setMaxArea(-1.0)


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


seen = {}


def caught():
    reached = []
    try:
        throwFromPyCxx()
        reached.append("returned")
    except Exception as e:
        reached.append(type(e).__name__)
    reached.append("after")
    seen["caught"] = reached


def uncaught():
    seen["uncaught-started"] = True
    throwFromPyCxx()
    seen["uncaught-returned"] = True


def later():
    seen["later"] = True


def finish():
    try:
        reached = seen.get("caught")
        note("INFO caught %s" % reached)
        check(
            "in a slot, the PyCXX method's C++ exception raised in Python and its except ran",
            bool(reached) and reached[0] not in ("returned", None),
            reached,
        )
        check(
            "... and the line after the try ran", bool(reached) and reached[-1] == "after", reached
        )
        check(
            "a slot not catching it began, and did not return",
            seen.get("uncaught-started") and not seen.get("uncaught-returned"),
            seen,
        )
        check("a timer after the uncaught exception still fired", seen.get("later"), seen)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, caught)
QtCore.QTimer.singleShot(2500, uncaught)
QtCore.QTimer.singleShot(3000, later)
QtCore.QTimer.singleShot(3500, finish)
