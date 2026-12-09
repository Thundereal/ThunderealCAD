"""A parameter call that fails inside a Qt slot ends as a Python exception
in the slot (ParameterGrpPy::guarded, docs/PythonBindings.md).

ParamGet(...).Import of a file that is not there throws Base::FileException.
PyCXX's dispatch catches only its own exceptions, so before, that C++
exception went on through the slot's Python frames, PySide and Qt into
GUIApplication::notify ("Unhandled Base::Exception caught"): the slot's
except and the line after it skipped, and the interpreter left half-unwound
for notify's report, which crashed (SIGSEGV in PyEval_GetFrame; on macOS an
abort) where the exception was a parameter read refused under
FC_PARAM_WORKER_STRICT. Claims:
  - in a timer's slot, the failing Import's except is reached, with a
    Python exception, and so is the line after the try;
  - in a slot that does not catch it, the exception ends as a Python
    traceback: the slot does not return, a timer after it still fires, and
    the program runs on to DONE;
  - the caught exception is OSError and str(e) is the message, as a
    generated binding gives it -- not the repr of a dict.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MISSING = os.path.join(OUT, "no-such-file.FCParam")
GROUP = "User parameter:BaseApp/Preferences/ParamSlotTest"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


seen = {}


def caught():
    reached = []
    try:
        FreeCAD.ParamGet(GROUP).Import(MISSING)
        reached.append("returned")
    except Exception as e:
        reached.append(type(e).__name__)
        seen["shown"] = str(e)
    reached.append("after")
    seen["caught"] = reached


def uncaught():
    seen["uncaught-started"] = True
    FreeCAD.ParamGet(GROUP).Import(MISSING)
    seen["uncaught-returned"] = True


def later():
    seen["later"] = True


def finish():
    try:
        reached = seen.get("caught")
        note("INFO caught %s" % reached)
        check("in a slot, the failing Import raised in Python and its except ran",
              bool(reached) and reached[0] not in ("returned", None), reached)
        check("... and the line after the try ran", bool(reached) and reached[-1] == "after",
              reached)
        check("a slot not catching it began, and did not return",
              seen.get("uncaught-started") and not seen.get("uncaught-returned"), seen)
        check("a timer after the uncaught exception still fired", seen.get("later"), seen)
        shown = seen.get("shown")
        check(
            "the caught exception's str(e) is its message, not a dict",
            shown == "ParameterGrp::import() cannot load document: " + MISSING,
            shown,
        )
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences").RemGroup("ParamSlotTest")
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, caught)
QtCore.QTimer.singleShot(2500, uncaught)
QtCore.QTimer.singleShot(3000, later)
QtCore.QTimer.singleShot(3500, finish)
