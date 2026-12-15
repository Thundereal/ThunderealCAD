"""A section is labelled from its identifier, and its panel offers the next free one.

The user, on stage 12e: every section of a document read "Section003  - ",
an empty dash: the panel's Identifier field starts empty, and the label is
"Section" + the name's number + " " + identifier + " - " + identifier. They
asked: "Check Section workflow, add code to auto label".

A box, its view on a page, a section "Sec1" with identifier A and a detail
"Det" with reference B, made from Python, and a complex section "Zig" the
user labelled "Zig cut". Claims:
  - the new section panel's Identifier is C, the first letter no section or
    detail of the document uses; created, the section is "Section C - C";
  - its edit with the identifier cleared labels it "Section", no dash;
  - a label the user gave it is kept when the identifier changes in the
    panel, the identifier taken;
  - the same for a complex section's panel.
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
DOC = "SectionAutoLabel"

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


def symbol_field(cls):
    for p in panels(cls):
        le = p.findChild(QtWidgets.QLineEdit, "leSymbol")
        if le is not None:
            return le
    return None


def type_symbol(cls, text):
    le = symbol_field(cls)
    if le is None:
        return False
    le.setText(text)
    le.editingFinished.emit()
    settle(1.0)
    return True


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
    sec1 = doc.addObject("TechDraw::DrawViewSection", "Sec1")
    page.addView(sec1)
    sec1.Source = [box]
    sec1.BaseView = view
    sec1.Direction = (0.0, 1.0, 0.0)
    sec1.SectionNormal = (0.0, 1.0, 0.0)
    sec1.SectionOrigin = (20.0, 10.0, 5.0)
    sec1.SectionSymbol = "A"
    sec1.X, sec1.Y = 200, 150
    det = doc.addObject("TechDraw::DrawViewDetail", "Det")
    page.addView(det)
    det.BaseView = view
    det.Source = [box]
    det.Direction = (0.0, 0.0, 1.0)
    det.Reference = "B"
    det.X, det.Y = 80, 60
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
    zig.Label = "Zig cut"
    zig.X, zig.Y = 200, 60
    doc.recompute()
    settle(4)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, view, zig


def new_sections(doc):
    return [o for o in doc.Objects
            if o.TypeId == "TechDraw::DrawViewSection" and o.Name.startswith("SectionView")]


def edit_ok(obj, cls, symbol):
    obj.ViewObject.doubleClicked()
    settle(2)
    if not check("%s: its edit opens %s" % (obj.Name, cls), len(panels(cls)) == 1,
                 len(panels(cls))):
        FreeCADGui.Control.closeDialog()
        return False
    typed = type_symbol(cls, symbol)
    check("%s: OK pressed" % obj.Name, typed and press(QtWidgets.QDialogButtonBox.Ok))
    FreeCADGui.getDocument(obj.Document.Name).resetEdit()
    settle(1)
    return True


def run():
    try:
        doc, view, zig = setup()
        cls = "TechDrawGui::TaskSectionView"
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name)
        FreeCADGui.runCommand("TechDraw_SectionView")
        settle(2)
        le = symbol_field(cls)
        if check("the section command opens its panel", le is not None, len(panels(cls))):
            check("the panel's Identifier is the first letter no section or detail uses",
                  le.text() == "C", repr(le.text()))
            right = panels(cls)[0].findChild(QtWidgets.QPushButton, "pbRight")
            right.click()
            settle(2)
            check("created and OK pressed", press(QtWidgets.QDialogButtonBox.Ok))
            settle(1)
        made = new_sections(doc)
        if check("one section made by the panel", len(made) == 1, [o.Name for o in made]):
            sec = made[0]
            check("it is labelled from its identifier", sec.Label == "Section C - C",
                  repr(sec.Label))
            if edit_ok(sec, cls, ""):
                check("the identifier cleared in its edit: labelled with no empty dash",
                      sec.Label == "Section" and sec.SectionSymbol == "",
                      (sec.Label, sec.SectionSymbol))
            sec.Label = "Front cut"
            if edit_ok(sec, cls, "D"):
                check("a label the user gave is kept when the panel changes the identifier",
                      sec.Label == "Front cut" and sec.SectionSymbol == "D",
                      (sec.Label, sec.SectionSymbol))
        if edit_ok(zig, "TechDrawGui::TaskComplexSection", "E"):
            check("the same for a complex section's panel",
                  zig.Label == "Zig cut" and zig.SectionSymbol == "E",
                  (zig.Label, zig.SectionSymbol))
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
