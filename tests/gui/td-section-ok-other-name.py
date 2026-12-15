"""OK in a section's panel does not abort the process when the section is named otherwise.

Register 316: TaskSectionView::makeSectionLabel and
TaskComplexSection::makeSectionLabel cut the section's object name after
the prefix its command gives ("SectionView", "ComplexSection"). A section
named otherwise -- made from Python, as a script or another workbench makes
one -- is shorter, substr() threw std::out_of_range, uncaught, and the
process aborted ("libc++abi: terminating") on the panel's OK.

A box and its view on a page; a section of it named "Cut", and a complex
section named "Zig" on a sketch's line. Claims, for each: its edit opens
its panel, OK closes it, the process goes on, and the label is the
section's symbol as the panel writes it.
"""
import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "SectionOtherName"

state = {"done": False}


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
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def panels(cls):
    return [w for w in mw().findChildren(QtWidgets.QWidget)
            if w.isVisible() and w.metaObject().className() == cls]


def press(role):
    for box in mw().findChildren(QtWidgets.QDialogButtonBox):
        if not box.isVisible():
            continue
        button = box.button(role)
        if button is not None and button.isVisible():
            button.click()
            settle(1.5)
            return True
    return False


def setup():
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 40, 20, 10
    templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                       "Templates", "**", "*A4*Landscape*.svg"), recursive=True)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    if templates:
        tmpl.Template = templates[0]
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 80, 150
    cut = doc.addObject("TechDraw::DrawViewSection", "Cut")
    page.addView(cut)
    cut.Source = [box]
    cut.BaseView = view
    cut.Direction = (0.0, 1.0, 0.0)
    cut.SectionNormal = (0.0, 1.0, 0.0)
    cut.SectionOrigin = (20.0, 10.0, 5.0)
    cut.SectionSymbol = "A"
    cut.X, cut.Y = 200, 150
    sketch = doc.addObject("Sketcher::SketchObject", "Profile")
    sketch.Placement = FreeCAD.Placement(FreeCAD.Vector(0, 10, 0), FreeCAD.Rotation())
    sketch.addGeometry(Part.LineSegment(FreeCAD.Vector(-5, 0, 0), FreeCAD.Vector(45, 0, 0)))
    zig = doc.addObject("TechDraw::DrawComplexSection", "Zig")
    page.addView(zig)
    zig.Source = [box]
    zig.BaseView = view
    zig.CuttingToolWireObject = sketch
    zig.Direction = (0.0, 1.0, 0.0)
    zig.SectionNormal = (0.0, 1.0, 0.0)
    zig.SectionOrigin = (20.0, 10.0, 5.0)
    zig.SectionSymbol = "B"
    zig.X, zig.Y = 200, 60
    doc.recompute()
    settle(4)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, cut, zig


def ok_on(doc, obj, cls, symbol):
    name = obj.Name
    obj.ViewObject.doubleClicked()
    settle(2)
    if not check("%s (%s): its edit opens %s" % (name, obj.TypeId, cls), len(panels(cls)) == 1,
                 len(panels(cls))):
        FreeCADGui.Control.closeDialog()
        return
    # The identifier confirmed in its box, as a user does, so OK has something
    # to apply: an OK with nothing changed applies nothing and leaves no undo
    # step (register 515), which would skip the labelling this is about
    for box in panels(cls)[0].findChildren(QtWidgets.QLineEdit, "leSymbol"):
        box.setText(symbol)
        box.editingFinished.emit()
    settle(1)
    note("INFO %s: OK about to be pressed" % name)
    check("%s: OK pressed" % name, press(QtWidgets.QDialogButtonBox.Ok))
    check("%s: OK closed the panel, and the process goes on" % name, not panels(cls),
          len(panels(cls)))
    check("%s: labelled with its symbol, as the panel labels a section" % name,
          obj.Label.endswith("%s - %s" % (symbol, symbol)), obj.Label)


def run():
    try:
        doc, cut, zig = setup()
        ok_on(doc, cut, "TechDrawGui::TaskSectionView", "A")
        FreeCADGui.getDocument(doc.Name).resetEdit()
        settle(1)
        ok_on(doc, zig, "TechDrawGui::TaskComplexSection", "B")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
