# SPDX-License-Identifier: LGPL-2.1-or-later
"""A new section view is one named undo step; its Cancel takes it away and nothing else.

Registers 514 and 515. The section panel took the id of the transaction active BEFORE
it opened its own, and opened its first step before the section had a name ("Edit "),
then a second ("Edit SectionView"). Its Cancel undid back to that wrong id: after a
first section and OK, a second section's Cancel undid the first one's step too; after a
re-edit of the first, the second section's Cancel undid nothing and the section stayed.
A re-edit's unchanged OK wrote every property again, an "Edit Section  - " step, and a
section with no identifier was labelled "Section  - ".

A part, a page, a view of it (g1pro's orders, register 514):
  A. a section made (Down), OK; a second (Right), Cancel;
  B. a section made, OK; it re-edited, OK unchanged; a second, Cancel.
Claims:
  - a new section, OK: one undo step, "Create Section View";
  - with no identifier it is labelled "Section";
  - a re-edit's OK with nothing changed: no undo step; one giving it an identifier, one;
  - a second section's Cancel: it is gone, and the undo list is as before it; Redo
    makes it, and Undo takes it away again.

Register 726: OK pressed with the keyboard still in the Identifier field. The
field's focus-out at the panel's close sent editingFinished, the live update's
timer applied it, and the apply opened a second "Create Section View" step
after OK had closed the panel's (668).
  C. a section made (Down), an identifier typed, OK with the field still focused.
Claims:
  - the field holds the keyboard as OK is pressed (else the row proves nothing);
  - one undo step, "Create Section View", the section given the typed identifier;
  - no step is left open after OK.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panel():
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "TechDrawGui::TaskSectionView" and w.isVisible():
            return w
    return None


def button(which):
    for bb in mw().findChildren(QtWidgets.QDialogButtonBox):
        if bb.isVisible() and bb.button(which):
            bb.button(which).click()
            settle(2.5)
            return True
    return False


def sections(doc):
    return [o.Name for o in doc.Objects if o.TypeId == "TechDraw::DrawViewSection"]


def new_section(doc, view, direction):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name)
    FreeCADGui.runCommand("TechDraw_SectionView", 0)
    settle(2)
    panel().findChild(QtWidgets.QPushButton, direction).click()
    settle(2.5)


def setup(name):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Block")
    box.Length, box.Width, box.Height = 60, 40, 20
    doc.recompute()
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    doc.recompute()
    page.ViewObject.doubleClicked()
    settle(2)
    doc.recompute()
    settle(1)
    doc.clearUndos()
    return doc, view


def run():
    try:
        import TechDrawGui  # noqa: F401
        for order in ("A", "B"):
            doc, view = setup("Sec" + order)
            new_section(doc, view, "pbDown")
            # the panel may offer the next free identifier (td-section-auto-label):
            # cleared, so the section is made with none
            ident = panel().findChild(QtWidgets.QLineEdit, "leSymbol")
            if ident.text():
                note("INFO the panel offered the identifier %r: cleared" % ident.text())
                ident.setFocus()
                ident.setText("")
                ident.editingFinished.emit()
                settle(1)
            button(QtWidgets.QDialogButtonBox.Ok)
            first = list(doc.UndoNames)
            sec = doc.getObject(sections(doc)[0])
            check(order + ": a new section, OK: one undo step, Create Section View",
                  first == ["Create Section View"], first)
            check(order + ": with no identifier it is labelled Section", sec.Label == "Section",
                  repr(sec.Label))
            if order == "B":
                sec.ViewObject.doubleClicked()
                settle(2)
                button(QtWidgets.QDialogButtonBox.Ok)
                check("B: the re-edit's OK with nothing changed: no undo step",
                      list(doc.UndoNames) == first, list(doc.UndoNames))
                first = list(doc.UndoNames)
                # a re-edit that does change it still makes its step
                sec.ViewObject.doubleClicked()
                settle(2)
                ident = panel().findChild(QtWidgets.QLineEdit, "leSymbol")
                ident.setFocus()
                ident.setText("A")
                ident.editingFinished.emit()
                settle(1)
                button(QtWidgets.QDialogButtonBox.Ok)
                check("B: a re-edit giving it identifier A, OK: one undo step, the label Section A - A",
                      len(doc.UndoNames) == len(first) + 1 and sec.Label == "Section A - A",
                      (list(doc.UndoNames), sec.Label))
                first = list(doc.UndoNames)
            new_section(doc, view, "pbRight")
            button(QtWidgets.QDialogButtonBox.Cancel)
            check(order + ": a second section's Cancel: it is gone, the undo list as before",
                  sections(doc) == [sec.Name] and list(doc.UndoNames) == first,
                  (sections(doc), list(doc.UndoNames)))
            # What a Cancel takes back can be redone (register 1191)
            check(order + ": it is the one step Redo has", len(doc.RedoNames) == 1,
                  list(doc.RedoNames))
            doc.redo()
            settle(1)
            check(order + ": Redo makes it", len(sections(doc)) == 2
                  and len(doc.UndoNames) == len(first) + 1 and doc.RedoCount == 0,
                  (sections(doc), list(doc.UndoNames)))
            doc.undo()
            settle(1)
            check(order + ": and Undo takes it away again",
                  sections(doc) == [sec.Name] and list(doc.UndoNames) == first,
                  (sections(doc), list(doc.UndoNames)))
        focused_ok()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def focused_ok():
    """C: OK with the keyboard still in the Identifier field (register 726)."""
    doc, view = setup("SecC")
    new_section(doc, view, "pbDown")
    mw().activateWindow()
    settle(0.5)
    ident = panel().findChild(QtWidgets.QLineEdit, "leSymbol")
    ident.setFocus(QtCore.Qt.OtherFocusReason)
    settle(0.5)
    ident.selectAll()
    QtTest.QTest.keyClicks(ident, "K")
    settle(0.5)
    if not check("C: the Identifier field holds the keyboard as OK is pressed",
                 ident.hasFocus(), (ident.hasFocus(), repr(ident.text()))):
        return
    button(QtWidgets.QDialogButtonBox.Ok)
    # the live update's delay is 300 ms by default: a step it opened is there now
    settle(1.5)
    steps = list(doc.UndoNames)
    names = sections(doc)
    sec = doc.getObject(names[0]) if names else None
    check("C: OK with the field focused: one undo step, Create Section View, the identifier K",
          steps == ["Create Section View"] and sec is not None and sec.SectionSymbol == "K",
          (steps, names, sec.SectionSymbol if sec else None))
    tid = FreeCAD.getActiveTransaction()
    check("C: no step is left open after OK", not tid, tid)


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
