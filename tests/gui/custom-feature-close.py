"""A Part::CustomFeature made and dropped in one transaction does not crash
the commit.

PartGui::ViewProviderCustom draws a custom feature through a child view
provider per geometry property, attached to the same object. Nothing but
the parent knows a child: the Gui document does not, and nothing deleted
one. What a child changed went into the open transaction as a view of the
object; an object created and removed in one transaction is destroyed
outright, and the commit's journal (TransactionLog's describe()) read the
child entry's dead owner -- an access violation, at the next implicit
commit (a script's add-then-remove) or at commitTransaction().

Now the transaction drops a view's entry with its owner when it destroys
the owner (Transaction::addObjectNew), and the children are a part of the
parent's drawing (SecondaryView: in no transaction) that goes with it.

Claims, case by case in one process (CASES, environment: a subset):
  add       -- made, the events run, the document closes;
  recompute -- made, recomputed, removed, the events run, closed;
  remove    -- made and removed, the events run (the implicit commit), closed;
  txn       -- the same between openTransaction and commitTransaction.
Each: the process lives through it and nothing is left pending.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
CASES = os.environ.get("CASES", "add,recompute,remove,txn").split(",")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def case(name):
    doc = FreeCAD.newDocument("CustomClose_" + name)
    note("INFO case %s: begins" % name)
    if name == "txn":
        doc.openTransaction("Custom")
    obj = doc.addObject("Part::CustomFeature", "Custom")
    if name == "recompute":
        doc.recompute()
    if name != "add":
        doc.removeObject(obj.Name)
    if name == "txn":
        doc.commitTransaction()
    pump(1.0)
    check("%s: the process lives through the commit" % name, True)
    check("%s: nothing is left pending" % name, not doc.HasPendingTransaction,
          doc.HasPendingTransaction)
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)
    check("%s: and through the close" % name, True)


def run():
    try:
        import Part  # noqa: F401  registers Part::CustomFeature

        for name in CASES:
            case(name)
    except Exception:  # noqa
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
