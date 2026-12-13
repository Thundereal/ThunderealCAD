"""A dimension's panel holding its transaction to OK keeps it past another document closed during
the edit: a copy saved, opened and closed, or any document closed (register 451).

Found by dwin: with View/EditStepEachChange off, in a dimension's edit, another dimension moved
outside the panel, a copy of the document saved and opened -- and the panel's transaction was
committed: Cancel took nothing back, and one undo step was left. The copy's close did it: its
view providers hidden as it went joined the application's step, the panel's, and the copy,
destroyed, committed the step in every document it was open in. A document closed commits its
own share of a step, quietly, and the step goes on (App::Document::clearUndos).

A box's view on a page, dimensions A and B. A's panel opened as a double click opens it, its
format changed in the panel's box; B moved outside the panel. PerViewEdit off, each change not a
step -- the panel holds one transaction, from its opening to OK or Cancel:
  - a copy saved: the edit's step still open, no undo step; Cancel: A's format and B's place
    back, no undo step (as before);
  - a copy saved, opened, closed: the same, at each of the three;
  - a document opened before the edit, closed during it: the same;
  - a copy opened, changed itself, closed: the same, in the held document; the copy's change
    gone with it.
And with PerViewEdit on, each change a step, the edit's steps its own: Cancel after a copy
saved, opened and closed leaves the document as Cancel leaves it with no copy.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
V = FreeCAD.Vector
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")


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


def mw():
    return FreeCADGui.getMainWindow()


def panel(cls):
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.isVisible() and w.metaObject().className() == cls:
            return w
    return None


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            pump(0.8)
            return True
    return False


def build():
    doc = FreeCAD.newDocument("Held")
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    pump(2.0)
    for name, edge, at in (("A", "Edge0", (-20.0, 0.0)), ("B", "Edge1", (20.0, 0.0))):
        dim = doc.addObject("TechDraw::DrawViewDimension", name)
        dim.Type = "Distance"
        dim.References2D = [(view, edge)]
        page.addView(dim)
        dim.X, dim.Y = at
    doc.recompute()
    pump(2.0)
    path = os.path.join(OUT, "held.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    return path


def state(doc):
    return (doc.A.FormatSpec, round(float(doc.B.X), 6), doc.UndoCount, list(doc.UndoNames)[:4])


def open_scene(path):
    doc = FreeCAD.openDocument(path)
    doc.UndoMode = 1
    pump(1.0)
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(1.5)
    doc.clearUndos()
    return doc


def back_to(doc):
    FreeCADGui.getDocument(doc.Name).getObject("Page").doubleClicked()
    pump(0.8)


def edit(doc, leg):
    """A's panel open, its format changed in the panel; B moved outside it"""
    doc.A.ViewObject.doubleClicked()
    pump(1.0)
    p = panel("TechDrawGui::TaskDimension")
    if not check("%s: A's panel open" % leg, p is not None):
        return False
    p.findChild(QtWidgets.QLineEdit, "leFormatSpecifier").setText("%.3f")
    pump(0.5)
    doc.B.X = float(doc.B.X) + 5.0
    doc.recompute()
    pump(0.8)
    return True


def steps(doc):
    """Whether a step is open, and the undo list -- the open one counted in it"""
    return doc.HasPendingTransaction, doc.UndoCount, list(doc.UndoNames)[:4]


def held(doc, leg, when, in_edit):
    check("%s: %s: the edit's step still open, the undo list as the edit left it" % (leg, when),
          steps(doc) == in_edit and in_edit[0], (in_edit, steps(doc)))


def cancelled(doc, leg, before):
    check("%s: Cancel pressed" % leg, press(QtWidgets.QDialogButtonBox.Cancel))
    check("%s: after Cancel: A's format and B's place back, no undo step" % leg,
          state(doc) == before and not doc.HasPendingTransaction, (before, state(doc)))


def leg_save_only(path):
    leg = "a copy saved"
    doc = open_scene(path)
    before = state(doc)
    if edit(doc, leg):
        in_edit = steps(doc)
        doc.saveCopy(os.path.join(OUT, "save-only.FCStd"))
        pump(0.5)
        held(doc, leg, "saved", in_edit)
        cancelled(doc, leg, before)
    FreeCAD.closeDocument(doc.Name)


def leg_save_open_close(path):
    leg = "a copy saved, opened, closed"
    doc = open_scene(path)
    before = state(doc)
    if edit(doc, leg):
        in_edit = steps(doc)
        copy = os.path.join(OUT, "save-open-close.FCStd")
        doc.saveCopy(copy)
        pump(0.5)
        held(doc, leg, "saved", in_edit)
        other = FreeCAD.openDocument(copy)
        pump(1.5)
        held(doc, leg, "opened", in_edit)
        FreeCAD.closeDocument(other.Name)
        pump(0.8)
        held(doc, leg, "closed", in_edit)
        back_to(doc)
        cancelled(doc, leg, before)
    FreeCAD.closeDocument(doc.Name)


def leg_opened_before(path):
    leg = "a document opened before the edit, closed during it"
    scene = build_copy(path, "before")
    other = FreeCAD.openDocument(path)
    pump(1.5)
    doc = open_scene(scene)
    before = state(doc)
    if edit(doc, leg):
        in_edit = steps(doc)
        FreeCAD.closeDocument(other.Name)
        pump(0.8)
        held(doc, leg, "closed", in_edit)
        back_to(doc)
        cancelled(doc, leg, before)
    else:
        FreeCAD.closeDocument(other.Name)
    FreeCAD.closeDocument(doc.Name)


def leg_copy_changed(path):
    leg = "a copy opened, changed itself, closed"
    doc = open_scene(path)
    before = state(doc)
    if edit(doc, leg):
        in_edit = steps(doc)
        copy = os.path.join(OUT, "copy-changed.FCStd")
        doc.saveCopy(copy)
        other = FreeCAD.openDocument(copy)
        other.UndoMode = 1
        pump(1.5)
        moved = float(other.B.Y) + 7.0
        other.B.Y = moved
        joined = (other.HasPendingTransaction, other.UndoCount)
        other.recompute()
        pump(0.8)
        note("INFO %s: the copy's change in a step open, its undo count: %s (the console's "
             "StepCommitCases has the change that joins the held step)" % (leg, joined))
        check("%s: the copy's change made" % leg, abs(float(other.B.Y) - moved) < 1e-9,
              (float(other.B.Y), moved))
        FreeCAD.closeDocument(other.Name)
        pump(0.8)
        held(doc, leg, "closed", in_edit)
        back_to(doc)
        cancelled(doc, leg, before)
    FreeCAD.closeDocument(doc.Name)


def build_copy(path, tag):
    """The scene under another name, so that two may be open at once"""
    doc = FreeCAD.openDocument(path)
    pump(1.0)
    copy = os.path.join(OUT, "held-%s.FCStd" % tag)
    doc.saveCopy(copy)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)
    return copy


def per_view_edit_run(path, round_trip):
    doc = open_scene(path)
    before = state(doc)
    if not edit(doc, "PerViewEdit on"):
        FreeCAD.closeDocument(doc.Name)
        return None, None
    if round_trip:
        copy = os.path.join(OUT, "per-view-edit.FCStd")
        doc.saveCopy(copy)
        other = FreeCAD.openDocument(copy)
        pump(1.5)
        FreeCAD.closeDocument(other.Name)
        pump(0.8)
        back_to(doc)
    press(QtWidgets.QDialogButtonBox.Cancel)
    after = state(doc)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)
    return before, after


def leg_per_view_edit(path):
    leg = "PerViewEdit on"
    VIEW.SetBool("PerViewEdit", True)
    try:
        plain = per_view_edit_run(path, False)
        trip = per_view_edit_run(path, True)
    finally:
        VIEW.SetBool("PerViewEdit", False)
    note("INFO %s: Cancel with no copy %s; after a copy saved, opened, closed %s"
         % (leg, plain, trip))
    check("%s: Cancel after a copy saved, opened, closed leaves the document as Cancel leaves "
          "it with no copy" % leg, plain[1] is not None and plain == trip, (plain, trip))


def run():
    had_each = VIEW.GetBool("EditStepEachChange") if "EditStepEachChange" in VIEW.GetBools() \
        else None
    had_pve = VIEW.GetBool("PerViewEdit") if "PerViewEdit" in VIEW.GetBools() else None
    try:
        import Part  # noqa: F401
        import TechDraw  # noqa: F401

        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        VIEW.SetBool("EditStepEachChange", False)
        VIEW.SetBool("PerViewEdit", False)
        mw().showMaximized()
        path = build()
        leg_save_only(path)
        leg_save_open_close(path)
        leg_opened_before(path)
        leg_copy_changed(path)
        leg_per_view_edit(path)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for key, had in (("EditStepEachChange", had_each), ("PerViewEdit", had_pve)):
            if had is None:
                VIEW.RemBool(key)
            else:
                VIEW.SetBool(key, had)
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCADGui.getDocument(name).resetEdit()
            except Exception:
                pass
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
