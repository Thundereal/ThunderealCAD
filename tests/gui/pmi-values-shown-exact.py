"""A drawing value reads in the Property View and in its panel as the drawing
gives it (register 724).

A flatness of 0.254 mm read "0.25 mm" in the Property View -- every length
there takes the user's decimals, 2 by default -- while its callout said
0.254 and its edit panel "0.254000 mm". A tolerance must never read as a
different value than the drawing. As ruled: at least the user's decimals,
more where the value has them, no trailing zeros past those, at most 6.

A Body with a flatness on its top face (0.254), a dimension of 8.001
+0.2032 / -0.2032, claims:
  - Property View: the flatness's Value reads "0.254 mm";
  - the dimension's Nominal "8.001 mm", its Upper "0.2032 mm";
  - a value of 0.5 reads "0.50 mm", the user's decimals as every length;
  - one of 0.12345678 reads "0.123457 mm", at most 6 decimals;
  - the flatness's edit panel reads "0.254 mm", not "0.254000 mm";
  - saved and opened again, the Property View still reads "0.254 mm";
  - a file saved before the change (pmi-values-saved-before-724.FCStd)
    reads 0.254 mm and 8.001 mm too.

  scripts/gui-test.sh tests/gui/pmi-values-shown-exact.py /tmp/pmi-exact
"""

import os
import shutil
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HERE = os.path.dirname(os.path.abspath(__file__))
V = App.Vector
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def face_at(shape, point):
    for i, face in enumerate(shape.Faces):
        if face.isInside(point, 1e-6, True):
            return "Face%d" % (i + 1)
    raise AssertionError("no face at %s" % point)


def property_text(obj, name):
    """What the Property View shows for \\a name of \\a obj, selected alone"""
    Gui.Selection.clearSelection()
    pump(5)
    Gui.Selection.addSelection(obj.Document.Name, obj.Name)
    pump(20)
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeView):
        if tree.metaObject().className() != "Gui::PropertyEditor::PropertyEditor":
            continue
        if not tree.isVisible():
            continue
        model = tree.model()
        todo = [QtCore.QModelIndex()]
        while todo:
            parent = todo.pop()
            for r in range(model.rowCount(parent)):
                key = model.index(r, 0, parent)
                if key.data(QtCore.Qt.DisplayRole) == name:
                    return model.index(r, 1, parent).data(QtCore.Qt.DisplayRole)
                todo.append(key)
    return None


def run():
    try:
        App.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        doc = App.newDocument("PMIExact")
        body = doc.addObject("PartDesign::Body", "Body")
        box = body.newObjectAt("PartDesign::AdditiveBox", "Box")
        box.Length, box.Width, box.Height = 40, 20, 10
        doc.recompute()
        import PMI

        pmi = PMI.getSet(body)
        doc.recompute()
        solid = body.SolidBodies[0]

        def feature(point):
            return PMI.feature(pmi, solid, [face_at(solid.Shape, point)])

        def add(kind, name, **props):
            obj = doc.addObject("PMI::" + kind, name)
            pmi.addObject(obj)
            for k, v in props.items():
                setattr(obj, k, v)
            return obj

        flat = add("GeometricTolerance", "Flatness", Characteristic="Flatness",
                   Feature=feature(V(5, 5, 10)), Value=0.254)
        half = add("GeometricTolerance", "Half", Characteristic="Flatness",
                   Feature=feature(V(5, 5, 0)), Value=0.5)
        fine = add("GeometricTolerance", "Fine", Characteristic="Flatness",
                   Feature=feature(V(0, 5, 5)), Value=0.12345678)
        dim = add("Dimension", "Width", Features=[feature(V(5, 0, 5)), feature(V(5, 20, 5))],
                  Nominal=App.Units.Quantity("8.001 mm"),
                  Upper=App.Units.Quantity("0.2032 mm"),
                  Lower=App.Units.Quantity("-0.2032 mm"))
        doc.recompute()
        Gui.activateWorkbench("PMIWorkbench")
        pump(30)
        note("INFO user decimals %d" % App.ParamGet(
            "User parameter:BaseApp/Preferences/Units").GetInt("Decimals", 2))

        t = property_text(flat, "Value")
        check("Property View: the flatness's Value reads 0.254 mm", t == "0.254 mm", t)
        t = property_text(dim, "Nominal")
        check("the dimension's Nominal reads 8.001 mm", t == "8.001 mm", t)
        t = property_text(dim, "Upper")
        check("its Upper reads 0.2032 mm", t == "0.2032 mm", t)
        t = property_text(half, "Value")
        check("a value of 0.5 reads 0.50 mm, the user's decimals", t == "0.50 mm", t)
        t = property_text(fine, "Value")
        check("one of 0.12345678 reads 0.123457 mm, at most 6 decimals",
              t == "0.123457 mm", t)

        Gui.Selection.clearSelection()
        Gui.ActiveDocument.setEdit(flat.Name, 0)
        pump(40)
        spins = [w for w in Gui.getMainWindow().findChildren(QtWidgets.QDoubleSpinBox, "value")
                 if w.isVisible()]
        t = spins[0].text() if spins else None
        check("the flatness's edit panel reads 0.254 mm", t == "0.254 mm", t)
        Gui.Control.closeDialog()
        pump(20)
        Gui.ActiveDocument.resetEdit()
        pump(10)

        path = os.path.join(OUT, "pmi-exact.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        pump(10)
        doc = App.openDocument(path)
        pump(30)
        t = property_text(doc.getObject("Flatness"), "Value")
        check("saved and opened again: still 0.254 mm", t == "0.254 mm", t)

        # A file saved before the change (the build of 53b7f17df7): nothing
        # about the display is in a file, so its values read exact too
        old = os.path.join(OUT, "pmi-values-saved-before-724.FCStd")
        shutil.copyfile(os.path.join(HERE, "pmi-values-saved-before-724.FCStd"), old)
        doc = App.openDocument(old)
        pump(30)
        t = property_text(doc.getObject("Flatness"), "Value")
        check("a file saved before: the flatness reads 0.254 mm", t == "0.254 mm", t)
        t = property_text(doc.getObject("Width"), "Nominal")
        check("and the dimension 8.001 mm", t == "8.001 mm", t)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(App.listDocuments().keys()):
        App.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def close_modals():
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        text = getattr(w, "text", lambda: "")()
        note("FAIL a modal dialog came up | " + str(text))
        w.close()


modal_timer = QtCore.QTimer()
modal_timer.timeout.connect(close_modals)
modal_timer.start(500)
QtCore.QTimer.singleShot(1500, run)
