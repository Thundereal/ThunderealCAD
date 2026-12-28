"""The coordinate systems of a STEP file's supplemental geometry come in whole
(register 1311).

A file opened or imported in the window is read with the document's Restoring
flag up, which puts the drawing off, and a coordinate system makes no axes under
it: each came in faulty, a red line in the report view and a mark in the tree,
until something recomputed the document. NIST's FTC-10 (FC_PMI_NIST; skipped
without it) has ten. By File > Open, File > Import and ImportGui.insert, with no
recompute after:

  - no object is faulty and the report view has no error;
  - each system has its seven axes, planes and point, and none is left touched;
  - the objects are those Import.insert makes, the console's way;
  - the document is as modified as an import leaves it.

  FC_PMI_NIST=... scripts/gui-test.sh tests/gui/pmi-step-coordinate-systems.py /tmp/lcs
"""

import collections
import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NIST = os.path.join(os.environ.get("FC_PMI_NIST", ""), "nist_ftc_10_asme1_ap242-e2.stp")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds=0.5):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def kinds(doc):
    return collections.Counter(o.TypeId for o in doc.Objects)


def report():
    """The report view's text"""
    pump()
    return "\n".join(
        w.toPlainText()
        for w in Gui.getMainWindow().findChildren(QtWidgets.QTextEdit)
        if "report" in (w.objectName() + w.metaObject().className()).lower()
    )


def claims(what, doc, console, before):
    systems = [o for o in doc.Objects if o.TypeId == "Part::LocalCoordinateSystem"]
    faulty = [o.Name for o in doc.Objects if "Invalid" in o.State or not o.isValid()]
    check(what + ": no object is faulty", not faulty, faulty)
    text = report()[before:]
    check(what + ": no error in the report view", "Failed to recompute" not in text, text[-200:])
    check(
        what + ": ten coordinate systems, each with its axes, planes and point",
        len(systems) == 10 and all(len(o.OriginFeatures) == 7 for o in systems),
        [len(o.OriginFeatures) for o in systems],
    )
    touched = [o.Name for o in doc.Objects if "Touched" in o.State]
    check(what + ": none is left touched", not touched, touched)
    check(
        what + ": the objects the console's way makes",
        kinds(doc) == console,
        {k: (console[k], kinds(doc)[k]) for k in console | kinds(doc) if console[k] != kinds(doc)[k]},
    )
    drawn = [
        o.Name for o in systems if o.ViewObject.Visibility and o.ViewObject.RootNode.getNumChildren()
    ]
    note("INFO %s: modified %s, %d systems shown" % (what, Gui.getDocument(doc.Name).Modified, len(drawn)))


def run():
    import Import
    import ImportGui

    # The report view, and what it is told
    for dock in Gui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        if "eport" in dock.objectName():
            dock.show()
    doc = App.newDocument("Console")
    Import.insert(NIST, doc.Name)
    console = kinds(doc)
    check(
        "the console's way has them whole",
        console["Part::LocalCoordinateSystem"] == 10
        and not [o.Name for o in doc.Objects if "Invalid" in o.State],
        console["Part::LocalCoordinateSystem"],
    )
    App.closeDocument(doc.Name)

    at = len(report())
    Gui.open(NIST)
    claims("File > Open", App.ActiveDocument, console, at)
    App.closeDocument(App.ActiveDocument.Name)

    for what, way in (("File > Import", Gui.insert), ("ImportGui.insert", ImportGui.insert)):
        doc = App.newDocument("In")
        at = len(report())
        way(NIST, doc.Name)
        claims(what, doc, console, at)
        App.closeDocument(doc.Name)


def start():
    if not os.path.exists(NIST):
        note("SKIP no NIST PMI files (FC_PMI_NIST)")
    else:
        try:
            Gui.getMainWindow().resize(1200, 900)
            pump()
            run()
        except Exception:
            note("FAIL " + traceback.format_exc())
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(200, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
