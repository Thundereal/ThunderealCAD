# SPDX-License-Identifier: LGPL-2.1-or-later
"""The first annotation of a part decides the text height of all, by the size of the part (1393).

The user: "when first create a pmi annotation feature, try auto decide a sensable text height to be
stored in the PMI group and the new pmi feature will later use. right now the default size often
feels to big for a part", "text height 1mm for a dimension 15mm long", "make that factor a setting
and expose it to PartDesign preference page". Every annotation was 3.5 mm high, or of the size last
typed for any part. Claims:
  1. the first annotation of a 30 x 20 x 15 part is 1 mm high, and so is its PMI set; one undo takes
     both back; the next one, of another kind, is as high;
  2. a size given in the panel is the next one's of this part, and not of another: a 100 x 60 x 20
     part gets its own;
  3. a set from before, with annotations and no size, goes on with theirs; opened, nothing is
     changed by it;
  4. Preferences, Part/Part Design, PMI has the number the part's size is divided by, 40 at first;
     another given there is the next part's;
  5. on a drawing page the lettering is the page's, whatever the height in the model.
Picture preferences.png goes to notes.
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
App.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool("AutoSaveEnabled", False)
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
VIEW.SetBool("UseSpinningAnimations", False)
VIEW.SetBool("ShowNaviCube", False)
PMIP = App.ParamGet("User parameter:BaseApp/Preferences/Mod/PMI")
# what a build before left there: read no more
PMIP.SetFloat("TextHeight", 9.0)
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def near(a, b):
    return abs(a - b) < 1e-9


def box(doc, name, *size):
    part = doc.addObject("Part::Box", name)
    part.Length, part.Width, part.Height = size
    doc.recompute()
    return part


def annotate(doc, part, command, *faces):
    had = set(o.Name for o in doc.Objects)
    Gui.Selection.clearSelection()
    for face in faces:
        c = part.Shape.getElement(face).CenterOfMass
        Gui.Selection.addSelection(doc.Name, part.Name, face, c.x, c.y, c.z)
    Gui.runCommand(command)
    pump()
    made = [o for o in doc.Objects if o.Name not in had and o.isDerivedFrom("PMI::Callout")]
    return made[0] if made else None


def press(which):
    for bar in Gui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        b = bar.button(which)
        if b is not None and b.isVisible():
            b.click()
            pump()
            return True
    return False


def set_of(obj):
    return next(o for o in obj.InList if o.TypeId == "PMI::AnnotationSet")


def typed(value):
    field = next(w for w in Gui.getMainWindow().findChildren(QtWidgets.QDoubleSpinBox, "textHeight")
                 if w.isVisible())
    field.setValue(value)
    pump()


Ok, Cancel = QtWidgets.QDialogButtonBox.Ok, QtWidgets.QDialogButtonBox.Cancel


def first(doc):
    part = box(doc, "Small", 30, 20, 15)
    # the user's: a dimension 15 mm long
    dim = annotate(doc, part, "PMI_Dimension", "Face5", "Face6")
    press(Ok)
    check("1. text 1 mm high for a dimension 15 mm long", dim is not None
          and near(dim.TextHeight.Value, 1.0), dim and dim.TextHeight.Value)
    check("1. ... which its PMI set keeps", near(set_of(dim).TextHeight.Value, 1.0),
          set_of(dim).TextHeight.Value)
    name = dim.Name
    doc.undo()
    pump()
    sets = [o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet"]
    check("1. one undo takes both back", doc.getObject(name) is None
          and not [s for s in sets if s.TextHeight.Value], [s.TextHeight.Value for s in sets])
    doc.redo()
    pump()
    dim = doc.getObject(name)
    flat = annotate(doc, part, "PMI_GeometricTolerance", "Face6")
    press(Ok)
    check("1. the next one, of another kind, is as high", near(flat.TextHeight.Value, 1.0),
          flat.TextHeight.Value)
    return part, dim


def in_the_panel(doc, part, dim):
    text = annotate(doc, part, "PMI_Note", "Face1")
    typed(3.0)
    press(Cancel)
    check("2. given in the panel and cancelled the set has its own",
          near(set_of(dim).TextHeight.Value, 1.0), set_of(dim).TextHeight.Value)
    text = annotate(doc, part, "PMI_Note", "Face1")
    typed(2.0)
    press(Ok)
    check("2. given and accepted it is the set's", near(text.TextHeight.Value, 2.0)
          and near(set_of(dim).TextHeight.Value, 2.0) and near(dim.TextHeight.Value, 1.0),
          (text.TextHeight.Value, set_of(dim).TextHeight.Value, dim.TextHeight.Value))
    more = annotate(doc, part, "PMI_Note", "Face2")
    press(Ok)
    check("2. ... and the next one's", near(more.TextHeight.Value, 2.0), more.TextHeight.Value)
    other = box(doc, "Middle", 100, 60, 20)
    theirs = annotate(doc, other, "PMI_Note", "Face1")
    press(Ok)
    check("2. another part has its own", near(theirs.TextHeight.Value, 2.5),
          theirs.TextHeight.Value)


def from_before(doc, dim):
    pmi = set_of(dim)
    pmi.TextHeight = 0
    for o in pmi.Group:
        o.TextHeight = 5
    doc.recompute()
    path = os.path.join(OUT, "before.TStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    pump()
    doc = App.openDocument(path)
    until = time.monotonic() + 30
    while doc.Loading and time.monotonic() < until:
        pump(0.1)
    pump(0.5)
    pmi = next(o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet"
               and o.Part.Name == "Small")
    check("3. opened, a set with no size has none, and nothing is changed",
          pmi.TextHeight.Value == 0 and not Gui.ActiveDocument.Modified,
          (pmi.TextHeight.Value, Gui.ActiveDocument.Modified))
    more = annotate(doc, doc.Small, "PMI_Note", "Face3")
    press(Ok)
    check("3. the next annotation is as high as the others", near(more.TextHeight.Value, 5.0)
          and near(pmi.TextHeight.Value, 5.0), (more.TextHeight.Value, pmi.TextHeight.Value))
    return doc


def preferences(doc):
    got = {}

    def act():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is None:
            return
        try:
            field = dialog.findChild(QtWidgets.QSpinBox, "TextHeightDivisor")
            got["there"] = field is not None
            if field is not None:
                got["was"] = field.value()
                page = field.parentWidget().parentWidget()
                page.grab().save(os.path.join(OUT, "preferences.png"))
                got["tip"] = field.toolTip()
                field.setValue(80)
        except Exception:
            got["error"] = traceback.format_exc().replace("\n", " | ")
        dialog.findChild(QtWidgets.QDialogButtonBox).button(Ok).click()

    QtCore.QTimer.singleShot(2500, act)
    Gui.showPreferences("Part/Part Design", 0)
    pump()
    note("PICTURE preferences.png")
    check("4. the preferences have the number, 40 at first", got.get("there")
          and got.get("was") == 40 and "smaller text" in got.get("tip", ""), got)
    part = box(doc, "Next", 100, 60, 20)
    text = annotate(doc, part, "PMI_Note", "Face1")
    press(Ok)
    check("4. 80 given there, the next part's text is half as high",
          near(text.TextHeight.Value, 1.4), text.TextHeight.Value)


def a_new_page(tries=40):
    """Where a page is there already the command asks on which: a new one"""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None and box.objectName() == "PMIViewsPage":
        box.findChild(QtWidgets.QComboBox).setCurrentIndex(0)
        box.accept()
    elif tries:
        QtCore.QTimer.singleShot(100, lambda: a_new_page(tries - 1))


def on_a_page(doc):
    sizes = {}
    for name, height in (("Small", 1.0), ("Middle", 7.0)):
        part = doc.getObject(name)
        pmi = next(o for o in doc.Objects if o.TypeId == "PMI::AnnotationSet"
                   and o.Part == part)
        flat = annotate(doc, part, "PMI_GeometricTolerance", "Face6")
        press(Ok)
        flat.TextHeight = height
        view = doc.addObject("PMI::View", "V" + name)
        pmi.addObject(view)
        view.Standard = "Top"
        flat.Views = [view]
        doc.recompute()
        Gui.activateWorkbench("TechDrawWorkbench")
        Gui.Selection.clearSelection()
        Gui.Selection.addSelection(view)
        pump()
        a_new_page()
        Gui.runCommand("TechDraw_PageFromPMIViews")
        until = time.monotonic() + 40
        callouts = []
        while time.monotonic() < until and not callouts:
            pump(0.5)
            callouts = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPMICallout")
                        and o.Source == flat]
        # back to the 3D view, for the next part
        Gui.activateWorkbench("PMIWorkbench")
        Gui.getMainWindow().setActiveWindow(Gui.ActiveDocument.mdiViewsOfType(
            "Gui::View3DInventor")[0])
        pump()
        sizes[height] = [c.ViewObject.Fontsize.Value if hasattr(c.ViewObject, "Fontsize")
                         else c.Fontsize.Value for c in callouts]
    check("5. on a page the lettering is the page's, whatever the height in the model",
          len(sizes[1.0]) == 1 and sizes[1.0] == sizes[7.0], sizes)


def run():
    try:
        doc = App.newDocument("PMITextHeight")
        doc.UndoMode = 1
        Gui.activateWorkbench("PMIWorkbench")
        pump()
        Gui.ActiveDocument.ActiveView.viewIsometric()
        part, dim = first(doc)
        in_the_panel(doc, part, dim)
        doc = from_before(doc, dim)
        preferences(doc)
        on_a_page(doc)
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
    if isinstance(w, QtWidgets.QMessageBox):
        note("FAIL a modal dialog came up | " + w.text())
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(3000, run)
