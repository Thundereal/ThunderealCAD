# SPDX-License-Identifier: LGPL-2.1-or-later
"""A new datum target's datum is active, and the next targets are its own (1386).

The user: "how about making the newly created datum active so later datum target can be added
automatically, like pmi view", and "yes deactivate the datum when the panel closes". Each target
after the first needed the datum selected with the spot; forgotten, it began datum B.

A box, spots on its top picked one after the other, with the command in between. Claims:
  1. the first target makes datum A, which is active: marked in the tree, and the panel says what
     the next target is;
  2. the next spots, nothing else selected, are A2 and A3, each a step of its own;
  3. another annotation selected, or made, leaves the datum active;
  4. let go of by the panel's link, or the menu of the datum, the next spot begins B, active then;
  5. A selected with the spot, or a target of it, the spot is A's, and A is active from then on;
  6. made active by the menu, with no panel, it takes the next spot;
  7. the panel closed by OK or by Cancel, no datum is active, and the next spot begins a new one;
  8. a spot on another part begins a datum there;
  9. the datum undone or deleted, none is active; none is after the document is closed, saved and
     opened; it being active is no step and no change of the document.
Picture panel.png, the panel with the line, goes to notes.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
KEY = "pmidatum"
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(turns=25):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def active():
    return Gui.ActiveDocument.ActiveView.getActiveObject(KEY)


def targets(doc):
    return [o.EquivalentText for o in doc.Objects if o.TypeId == "PMI::DatumTarget"]


def datums(doc):
    return {o.Letter: o for o in doc.Objects if o.TypeId == "PMI::Datum"}


def spot(doc, x, y, part="Box", also=(), face="Face6"):
    """A spot on the top picked, `also` selected with it, and the command"""
    Gui.Selection.clearSelection()
    for obj in also:
        Gui.Selection.addSelection(obj)
    Gui.Selection.addSelection(doc.Name, part, face, x, y, 10)
    pump(5)
    Gui.runCommand("PMI_DatumTarget")
    pump()


def panel():
    return Gui.getMainWindow().findChild(QtWidgets.QWidget, "PMITaskCallout")


def line():
    """What the panel says of the next target, None where it says nothing"""
    w = panel()
    label = w.findChild(QtWidgets.QLabel, "nextTarget") if w else None
    return label if label is not None and label.isVisible() else None


def said():
    label = line()
    if label is None:
        return None
    doc = QtGui.QTextDocument()
    doc.setHtml(label.text())
    return doc.toPlainText()


def button(which):
    for box in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = box.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump()
            return True
    return False


def lines(tree, obj):
    """The datum's lines in the tree, "Datum A" (1387), under the PMI set of its own part; as the
    model's indexes, a tree item in Python goes with its line"""
    text = "Datum %s" % obj.Letter if obj.Label == obj.Name else obj.Label
    of = [o.Label for o in obj.InList if o.TypeId == "PMI::AnnotationSet"]
    m = tree.model()
    return [QtCore.QPersistentModelIndex(i) for i in m.match(
        m.index(0, 0), QtCore.Qt.DisplayRole, text, -1,
        QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive) if i.parent().data() in of]


def entry(obj, name):
    """The entry `name` of the menu of `obj`, for its view provider alone"""
    Gui.Selection.clearSelection()
    trees = [t for t in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget)
             if t.metaObject().className() == "Gui::TreeWidget" and t.isVisible()]
    for tree in trees:
        found = lines(tree, obj)
        if not found:
            continue
        item = QtCore.QModelIndex(found[0])
        tree.setCurrentIndex(item)
        tree.scrollTo(item)
        pump()
        got = {}

        def answer():
            popup = QtWidgets.QApplication.activePopupWidget()
            if isinstance(popup, QtWidgets.QMenu):
                for a in popup.actions():
                    if a.objectName() == name:
                        got["text"] = a.text()
                        a.trigger()
                popup.close()
            else:
                QtCore.QTimer.singleShot(50, answer)

        QtCore.QTimer.singleShot(200, answer)
        at = tree.visualRect(QtCore.QModelIndex(found[0])).center()
        event = QtGui.QContextMenuEvent(QtGui.QContextMenuEvent.Mouse, at,
                                        tree.viewport().mapToGlobal(at))
        QtWidgets.QApplication.sendEvent(tree.viewport(), event)
        pump()
        return got.get("text")
    return None


def bold(obj):
    """Whether the tree marks the object as active, as its delegate reads it"""
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget" or not tree.isVisible():
            continue
        for item in lines(tree, obj):
            font = QtCore.QModelIndex(item).data(QtCore.Qt.FontRole)
            if font is not None and font.bold():
                return True
    return False


def first_spots(doc):
    before = doc.UndoCount
    spot(doc, 5, 5)
    a = datums(doc).get("A")
    check("1. the first target makes datum A", targets(doc) == ["A1"] and a is not None,
          targets(doc))
    check("1. ... which is active", active() == a, active())
    check("1. ... and marked in the tree", bold(a))
    check("1. the panel says what the next one is", "A2" in (said() or ""), said())
    if panel() is not None:
        panel().grab().save(os.path.join(OUT, "panel.png"))
        note("PICTURE panel.png")
    check("9. being active is no step of its own", doc.UndoCount == before + 1,
          (before, doc.UndoCount))
    spot(doc, 35, 5)
    spot(doc, 20, 15)
    check("2. the next spots are A2 and A3", targets(doc) == ["A1", "A2", "A3"], targets(doc))
    check("2. the panel goes on: A4", "A4" in (said() or ""), said())
    return a


def others(doc, a):
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection([o for o in doc.Objects if o.TypeId == "PMI::DatumTarget"][0])
    pump()
    check("3. another annotation selected leaves it active", active() == a
          and "A4" in (said() or ""), (active(), said()))
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(doc.Name, "Box", "Face3", 20, 0, 5)
    Gui.runCommand("PMI_Note")
    pump()
    check("3. one made between leaves it active", active() == a and "A4" in (said() or ""),
          (active(), said()))


def letting_go(doc, a):
    label = line()
    if check("4. the line has a link to begin a new datum", label is not None
             and "href" in label.text(), label.text() if label else None):
        label.linkActivated.emit("new")
        pump()
    check("4. let go, none is active and the line is gone", active() is None and said() is None,
          (active(), said()))
    check("4. ... nor is it marked", not bold(a))
    spot(doc, 10, 10)
    b = datums(doc).get("B")
    check("4. the next spot begins B, active now", targets(doc)[-1] == "B1" and active() == b,
          (targets(doc), active()))
    spot(doc, 12, 10, also=[a])
    check("5. with A selected the spot is A's", targets(doc)[-1] == "A4" and active() == a,
          (targets(doc), active()))
    spot(doc, 14, 10, also=[b.Targets[0]])
    check("5. with a target of B selected it is B's", targets(doc)[-1] == "B2" and active() == b,
          (targets(doc), active()))
    text = entry(b, "PMIDatumActive")
    check("4. the datum's menu lets go of it", text is not None and active() is None,
          (text, active()))
    return b


def closing(doc, a):
    check("7. the panel closes by OK", button(QtWidgets.QDialogButtonBox.Ok) and panel() is None)
    text = entry(a, "PMIDatumActive")
    check("6. the menu makes A active with no panel", text is not None and active() == a,
          (text, active()))
    spot(doc, 16, 10)
    check("6. ... and it takes the next spot", targets(doc)[-1] == "A5", targets(doc))
    button(QtWidgets.QDialogButtonBox.Ok)
    check("7. closed by OK none is active", active() is None, active())
    spot(doc, 18, 10)
    c = datums(doc).get("C")
    check("7. the next spot begins C", targets(doc)[-1] == "C1" and active() == c, targets(doc))
    button(QtWidgets.QDialogButtonBox.Cancel)
    check("7. closed by Cancel C is gone and none is active", "C" not in datums(doc)
          and active() is None, (list(datums(doc)), active()))


def another_part(doc, a):
    spot(doc, 22, 10, also=[a])
    spot(doc, 105, 5, part="Other")
    of = [d for d in datums_of(doc, "Other")]
    check("8. a spot on another part begins a datum of its own there", len(of) == 1
          and active() == of[0], ([d.Name for d in of], active()))
    button(QtWidgets.QDialogButtonBox.Ok)


def datums_of(doc, part):
    return [o for o in doc.Objects if o.TypeId == "PMI::Datum" and o.Targets
            and o.Targets[0].References[0][0].Name == part]


def undone_and_reopened(doc):
    spot(doc, 24, 10)
    made = active()
    name = made.Name
    button(QtWidgets.QDialogButtonBox.Ok)
    entry(made, "PMIDatumActive")
    check("9. active again", active() == made, active())
    doc.undo()
    pump()
    check("9. undone with its datum, none is active", doc.getObject(name) is None
          and active() is None, (doc.getObject(name), active()))
    a = datums(doc)["A"]
    path = os.path.join(OUT, "active.TStd")
    doc.saveAs(path)
    entry(a, "PMIDatumActive")
    check("9. it changes nothing in the document", active() == a
          and not Gui.ActiveDocument.Modified, (active(), Gui.ActiveDocument.Modified))
    App.closeDocument(doc.Name)
    pump()
    doc = App.openDocument(path)
    pump(60)
    check("9. opened again none is active", active() is None, active())
    return doc


def run():
    try:
        doc = App.newDocument("PMIActiveDatum")
        doc.UndoMode = 1
        for name, x in (("Box", 0), ("Other", 100)):
            box = doc.addObject("Part::Box", name)
            box.Length, box.Width, box.Height = 40, 20, 10
            box.Placement.Base.x = x
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump()
        Gui.ActiveDocument.ActiveView.viewTop()
        Gui.SendMsgToActiveView("ViewFit")
        pump()
        a = first_spots(doc)
        others(doc, a)
        letting_go(doc, a)
        closing(doc, a)
        another_part(doc, a)
        undone_and_reopened(doc)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if Gui.Control.activeDialog():
        Gui.Control.closeDialog()
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        note("FAIL a modal dialog came up | " + str(getattr(w, "text", lambda: "")()))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(3000, run)
