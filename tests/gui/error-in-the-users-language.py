"""An object's error is shown in the user's language, and kept in English.

Register 1651. A feature's recompute fails with a text filed for the translators
under "Exception". The German files have nearly all of PartDesign's, and nobody
saw them: the tree's tip looked the text up under the object's type, the panel
of a fillet under its own class, the other places nowhere.

A language made up for the run: the texts of "Exception" in square brackets, one
more under a type's name, as the older language files have them, where a text
has nothing under "Exception". Claims:
  - a fillet of radius 0: the tree's tip, the DAG view's, the list of errors of
    the search box, the panel and the message of a refused OK have its error in
    the language; so has the panel of a helix of pitch 0 and of a pattern of
    length 0;
  - a text filed under the type's name alone is found there;
  - a text that is filed nowhere is shown as it is;
  - what a script reads and what the file holds is the English.

Run with QT_QPA_PLATFORM=offscreen: the pointer moved here is that platform's
own. The run starts with the DAG view on (GT_SEED_CFG).
"""

# gui-test: offscreen-only
import html
import os
import re
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Part
import shiboken6
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "Spoken"
RADIUS = "Fillet radius must be greater than zero"
PITCH = "Error: Pitch too small"
OWN = "Nobody filed this one under Exception"
NOWHERE = "Nobody filed this one"


class MadeUp(QtCore.QTranslator):
    def translate(self, context, text, _comment=None, _n=-1):
        if context == "Exception" and text not in (OWN, NOWHERE):
            return "[[" + text + "]]"
        if context == "App::FeaturePython" and text == OWN:
            return "{{" + text + "}}"
        return None

    def isEmpty(self):
        return False


def said(text):
    return "[[" + text + "]]"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=200):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def plain(text):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).split())


def tree_view():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
                return w
        except RuntimeError:
            pass
    return None


def tree_tip(label):
    tree = tree_view()
    tree.scrollToTop()
    index = tree.indexAt(QtCore.QPoint(4, 4))
    while index.isValid() and not (index.data(QtCore.Qt.DisplayRole) or "").startswith(label):
        index = tree.indexBelow(index)
    if not index.isValid():
        return "no row " + label
    tree.scrollTo(index, QtWidgets.QAbstractItemView.PositionAtCenter)
    settle(100)
    rect = tree.visualRect(index)
    at = QtCore.QPoint(min(rect.left() + 40, tree.viewport().width() - 30), rect.center().y())
    QtGui.QCursor.setPos(tree.viewport().mapToGlobal(at))
    settle(30)
    QtTest.QTest.mouseMove(tree.viewport(), at)
    settle(900)
    found = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.isVisible() and w.windowType() == QtCore.Qt.ToolTip:
            labels = w.findChildren(QtWidgets.QLabel)
            if isinstance(w, QtWidgets.QLabel):
                labels.append(w)
            found += [plain(x.text()) for x in labels if x.text() and "<table>" not in x.text()]
    QtGui.QCursor.setPos(mw().mapToGlobal(mw().rect().center()))
    settle(700)
    return " ".join(found)


def dag_tips():
    out = []
    for view in mw().findChildren(QtWidgets.QGraphicsView):
        if view.scene() and view.scene().metaObject().className() == "Gui::DAG::Model":
            items = view.scene().items()
            out += [" ".join(i.toolTip().split()) for i in items if i.toolTip()]
            for item in items:  # let go, without the items going with them
                shiboken6.invalidate(item)
    return out


def named(name):
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == name:
            return w
    return None


def error_list():
    for kind in (QtCore.QEvent.KeyPress, QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(
            tree_view(), QtGui.QKeyEvent(kind, QtCore.Qt.Key_F, QtCore.Qt.ControlModifier, "\x06")
        )
    settle(500)
    box, edit = named("OmniSearchBox"), named("OmniSearchEdit")
    if box is None or edit is None:
        return "no search box"
    box.activateWindow()
    edit.setFocus(QtCore.Qt.OtherFocusReason)
    settle(300)
    edit.setText("/error ")
    edit.textEdited.emit("/error ")
    settle(600)
    out = []
    for w in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(w, QtWidgets.QAbstractItemView) and w.isVisible() and w.model():
            model = w.model()
            out += [
                str(model.index(i, 0).data(QtCore.Qt.ToolTipRole)) for i in range(model.rowCount())
            ]
            w.hide()
    box.hide()
    settle(300)
    return " ".join(" ".join(out).split())


def panel_texts():
    return [
        plain(w.text()) for w in mw().findChildren(QtWidgets.QLabel) if w.isVisible() and w.text()
    ]


def panel(obj, text, name):
    FreeCADGui.getDocument(DOC).setEdit(obj, 0)
    settle(700)
    # a panel says its feature's error once something happens in it: a selection
    # for a dress-up's, a number changed for a pattern's
    FreeCADGui.Selection.addSelection(DOC, "Box")
    FreeCADGui.Selection.clearSelection()
    for box in mw().findChildren(QtWidgets.QSpinBox):
        if box.isVisible() and box.text() == str(getattr(obj, "Occurrences", None)):
            box.stepUp()
            settle(1000)
            break
    settle(300)
    found = [t for t in panel_texts() if text in t]
    check(name, any(said(text) in t for t in found), found or panel_texts()[-6:])


def refused_ok(name):
    """OK in the panel now open: the box it answers with"""
    seen = []

    def answer():
        box = QtWidgets.QApplication.activeModalWidget()
        if isinstance(box, QtWidgets.QMessageBox):
            seen.append(box.text())
            box.accept()
        elif not seen:
            QtCore.QTimer.singleShot(200, answer)

    QtCore.QTimer.singleShot(200, answer)
    ok = [
        b.button(QtWidgets.QDialogButtonBox.Ok)
        for b in mw().findChildren(QtWidgets.QDialogButtonBox)
        if b.isVisible()
    ]
    ok = [b for b in ok if b is not None]
    if not check(name + ": there is an OK", bool(ok)):
        return
    ok[0].click()
    settle(500)
    check(name, bool(seen) and said(RADIUS) in plain(seen[0]), seen)


class Failing:
    def __init__(self, obj, text):
        self.text = text
        obj.Proxy = self

    def execute(self, _obj):
        raise RuntimeError(self.text)

    def dumps(self):
        return None

    def loads(self, _state):
        return None


def run():
    doc = FreeCAD.newDocument(DOC)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, ["Edge1"])
    fillet.Radius = 0
    for name, text in (("Own", OWN), ("Nowhere", NOWHERE)):
        Failing(doc.addObject("App::FeaturePython", name), text)
    rod = doc.addObject("PartDesign::Body", "Rod")
    sketch = rod.newObject("Sketcher::SketchObject", "Sketch")
    sketch.addGeometry(Part.Circle(FreeCAD.Vector(20, 0, 0), FreeCAD.Vector(0, 0, 1), 1))
    helix = rod.newObject("PartDesign::AdditiveHelix", "Helix")
    helix.Profile = sketch
    helix.ReferenceAxis = (sketch, ["V_Axis"])
    helix.Mode = "pitch-height-angle"
    helix.Pitch = 0
    other = doc.addObject("PartDesign::Body", "Row")
    block = other.newObject("PartDesign::AdditiveBox", "Block")
    row = other.newObject("PartDesign::LinearPattern", "Pattern")
    row.Originals = [block]
    row.Direction = (other.Origin.OriginFeatures[0], [""])
    row.Length = 0
    row.Occurrences = 3
    doc.recompute()
    stopped = row.getStatusString()
    check("the pattern of length 0 is in error", "Invalid" in row.State, stopped)
    settle(600)

    check(
        "a script reads the English",
        fillet.getStatusString() == RADIUS and helix.getStatusString() == PITCH,
        (fillet.getStatusString(), helix.getStatusString()),
    )
    path = os.path.join(OUT, "spoken.FCStd")
    doc.saveAs(path)
    with zipfile.ZipFile(path) as file:
        text = file.read("Document.xml").decode("utf-8")
    check("the file has the English", RADIUS in text and "[[" not in text)
    tree_view().expandAll()
    settle(300)

    tip = tree_tip("Fillet")
    check("the tree's tip is in the language", said(RADIUS) in tip, tip)
    tip = tree_tip("Own")
    check("the tree's tip: one filed under the type is found", "{{" + OWN + "}}" in tip, tip)
    tip = tree_tip("Nowhere")
    check(
        "the tree's tip: one filed nowhere is shown as it is",
        NOWHERE in tip and "[[" not in tip and "{{" not in tip,
        tip,
    )
    tips = [t for t in dag_tips() if RADIUS in t]
    check(
        "the DAG view's tip is in the language",
        bool(tips) and all(said(RADIUS) in t for t in tips),
        tips or dag_tips(),
    )
    found = error_list()
    check(
        "the list of errors is in the language",
        said(RADIUS) in found and NOWHERE in found,
        found[:300],
    )

    panel(fillet, RADIUS, "the fillet's panel is in the language")
    refused_ok("the message of a refused OK is in the language")
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(400)
    panel(helix, PITCH, "the helix's panel is in the language")
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(400)
    panel(row, stopped, "the pattern's panel is in the language")
    FreeCADGui.getDocument(DOC).resetEdit()
    settle(300)


def start():
    platform = QtGui.QGuiApplication.platformName()
    language = MadeUp()
    try:
        if platform != "offscreen":
            note(
                "SKIP the platform is %r; this script moves the pointer and runs only with "
                "QT_QPA_PLATFORM=offscreen" % platform
            )
        else:
            QtCore.QCoreApplication.installTranslator(language)
            settle(500)
            run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        QtCore.QCoreApplication.removeTranslator(language)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, start)
