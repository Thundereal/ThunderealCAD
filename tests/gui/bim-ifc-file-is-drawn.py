# SPDX-License-Identifier: LGPL-2.1-or-later
"""An IFC file is drawn, opened and imported as a user does it (register 1455).

Native IFC gave the objects triangles and no shape unless told otherwise, and those did not
stay in the view: it was empty, with exceptions in the report. Claims, each counting what is
drawn, with no error in the report:
  - opened and imported with the settings as they come, by the box that asks for them, which
    offers the shape as the default and not the triangles alone;
  - with the triangles alone stored in the settings from before;
  - an annotation's line is drawn too;
  - without 3D representation nothing is drawn, as that says;
  - a saved document whose objects were made with triangles alone has shapes after it is opened,
    in whatever order the timers of the opening come, by one recompute and with the view fitted
    after it; closed before they come, it leaves no error (register 1505);
  - the page of the preferences shows the same choice, and stores the numbers as before.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PATH = os.path.join(OUT, "two.ifc")
SETTINGS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/NativeIFC")
SHAPE, TRIANGLES, NOTHING = 0, 1, 2  # as stored
heard = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def hear(notifier, message, level):
    if level == "Error" or "Traceback" in message:
        heard.append(message.strip()[:300])


def settle(seconds=1.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def drawn(doc):
    """The triangles and the lines in the scenes of a document's objects"""
    from pivy import coin

    triangles = lines = 0
    for obj in doc.Objects:
        root = getattr(obj.ViewObject, "RootNode", None)
        if root is not None and obj.ViewObject.Visibility:
            action = coin.SoGetPrimitiveCountAction()
            action.apply(root)
            triangles += action.getTriangleCount()
            lines += action.getLineCount()
    return triangles, lines


def asked(call, expected):
    """call(), with the box of the options answered by OK as it comes; expected: the mode shown"""
    seen = []

    def answer():
        box = QtWidgets.QApplication.activeModalWidget()
        if box is None:
            QtCore.QTimer.singleShot(100, answer)
            return
        modes = box.findChild(QtWidgets.QComboBox, "comboShapeMode")
        if modes is not None:
            offered = [i for i in range(modes.count()) if modes.model().item(i).isEnabled()]
            seen.append((modes.currentIndex(), offered))
        box.accept()

    QtCore.QTimer.singleShot(200, answer)
    call()
    settle()
    check("the box shows the mode %d, and does not offer the triangles alone" % expected,
          seen == [(expected, [SHAPE, NOTHING])], seen)


def draws(name, doc, wanted=True):
    triangles, lines = drawn(doc)
    if wanted:
        check("%s: two blocks are drawn" % name, triangles == 24, (triangles, lines))
    else:
        check("%s: nothing is drawn" % name, triangles == 0, (triangles, lines))
    check("%s: no error in the report" % name, not heard, heard[:3])
    heard.clear()


def as_it_comes():
    asked(lambda: FreeCADGui.open(PATH), SHAPE)
    doc = FreeCAD.ActiveDocument
    draws("opened as it comes", doc)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.newDocument("Imported")
    asked(lambda: FreeCADGui.insert(PATH, doc.Name), SHAPE)
    draws("imported as it comes", doc)
    FreeCAD.closeDocument(doc.Name)


def stored():
    SETTINGS.SetInt("ShapeMode", TRIANGLES)
    asked(lambda: FreeCADGui.open(PATH), SHAPE)
    draws("opened, the triangles alone stored", FreeCAD.ActiveDocument)
    FreeCAD.closeDocument(FreeCAD.ActiveDocument.Name)
    SETTINGS.SetInt("ShapeMode", TRIANGLES)
    SETTINGS.SetBool("AskAgain", False)
    for name, strategy in (("one object", 0), ("all children", 2)):
        SETTINGS.SetInt("ImportStrategy", strategy)
        FreeCADGui.open(PATH)
        settle()
        draws("opened without a question, " + name, FreeCAD.ActiveDocument)
        FreeCAD.closeDocument(FreeCAD.ActiveDocument.Name)
    SETTINGS.SetInt("ShapeMode", NOTHING)
    FreeCADGui.open(PATH)
    settle()
    draws("opened without 3D representation", FreeCAD.ActiveDocument, wanted=False)
    FreeCAD.closeDocument(FreeCAD.ActiveDocument.Name)
    SETTINGS.RemInt("ShapeMode")


def annotations():
    from bimtests.TestIFCSolids import File
    from nativeifc import ifc_tools

    f = File()
    line = f.add("IFCPOLYLINE((%s,%s))", f.point(0, 0), f.point(9, 0))
    lines = f.add("IFCGEOMETRICCURVESET((%s))", line)
    shape = "IFCSHAPEREPRESENTATION(%s,'Annotation','GeometricCurveSet',(%s))"
    shape = f.add("IFCPRODUCTDEFINITIONSHAPE($,$,(%s))", f.add(shape, f.context, lines))
    guid = "7YvctVUKr0kugbFTf53O9L"
    text = "IFCANNOTATION('%s',$,'line',$,$,%s,%s)"
    f.products.append(f.add(text, guid, f.place, shape))
    path = os.path.join(OUT, "lines.ifc")
    f.write(path, "IFC4")
    doc = FreeCAD.newDocument("Lines")
    ifc_tools.create_document_object(doc, filename=path, silent=True, strategy=2)
    settle()
    found = {o.Label: drawn_one(o) for o in doc.Objects}
    check("an annotation's line is drawn", found.get("line", 0) > 0, found)
    check("lines: no error in the report", not heard, heard[:3])
    heard.clear()
    FreeCAD.closeDocument(doc.Name)


def drawn_one(obj):
    from pivy import coin

    root = getattr(obj.ViewObject, "RootNode", None)
    if root is None:
        return 0
    action = coin.SoGetPrimitiveCountAction()
    action.apply(root)
    return action.getLineCount()


def as_before(strategy, ending):
    """The path of a document as it was saved when its objects had triangles and no shape, and
    the label of the object that is hidden in it"""
    from nativeifc import ifc_tools

    doc = FreeCAD.newDocument("Before")
    ifc_tools.create_document_object(doc, filename=PATH, silent=True, strategy=strategy)
    hidden = strategy == 2 and doc.Objects[-1].Label
    for obj in doc.Objects:
        obj.ViewObject.Visibility = obj.Label != hidden
        obj.ShapeMode = ["Shape", "Coin", "None"]
        obj.ShapeMode = "Coin"
        obj.Shape = Part.Shape()
        obj.purgeTouched()
    path = os.path.join(OUT, "before-%d%s" % (strategy, ending))
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    heard.clear()
    return path, hidden


def saved_before(ending):
    for name, strategy in (("one object", 0), ("all children", 2)):
        path, hidden = as_before(strategy, ending)
        FreeCADGui.open(path)
        settle(2.0)
        doc = FreeCAD.ActiveDocument
        what = "saved with triangles alone as %s, %s" % (ending, name)
        if hidden:
            shown = {o.Label: o.ViewObject.Visibility for o in doc.Objects}
            check(what + ": what was hidden is, and nothing else",
                  [k for k, v in shown.items() if not v] == [hidden], shown)
            for obj in doc.Objects:
                obj.ViewObject.Visibility = True
            settle()
        draws(what, doc)
        modes = sorted({(o.ShapeMode, len(o.getEnumerationsOfProperty("ShapeMode")))
                        for o in doc.Objects})
        check(what + ": its mode is the shape now", modes == [("Shape", 2)], modes)
        FreeCAD.closeDocument(doc.Name)


class Recomputes:
    """Counts the recomputes of documents"""

    def __init__(self):
        self.count = 0

    def slotRecomputedDocument(self, doc):
        self.count += 1


def timers_in_any_order():
    from nativeifc import ifc_objects, ifc_tools

    defer, fit_all = ifc_tools.defer, ifc_objects.ifc_object.fit_all
    waiting, fitted = [], []

    def held(callback, delay=100):
        waiting.append(callback)

    def fit(self):
        fitted.append(drawn(FreeCAD.ActiveDocument))
        fit_all(self)

    for name, strategy in (("one object", 0), ("all children", 2)):
        what = "the timers come the wrong way round, %s" % name
        path, _hidden = as_before(strategy, ".TStd")
        ifc_tools.defer, ifc_objects.ifc_object.fit_all = held, fit
        counter = Recomputes()
        try:
            FreeCADGui.open(path)
            settle()
            FreeCAD.addDocumentObserver(counter)
            while waiting:
                late = waiting[::-1]
                del waiting[:]
                for callback in late:
                    callback()
            settle()
            doc = FreeCAD.ActiveDocument
            for obj in doc.Objects:
                obj.ViewObject.Visibility = True
            settle()
            draws(what, doc)
            check(what + ": one recompute", counter.count == 1, counter.count)
            check(what + ": the view fitted once, with the shapes in it",
                  len(fitted) == 1 and fitted[0][0] > 0, fitted)
            FreeCAD.closeDocument(doc.Name)
            del waiting[:], fitted[:]

            FreeCADGui.open(path)
            FreeCAD.closeDocument(FreeCAD.ActiveDocument.Name)
            again = FreeCAD.newDocument("Before")
            failed = []
            for callback in list(waiting):
                try:
                    callback()
                except Exception as e:
                    failed.append(repr(e))
            del waiting[:]
            check(what + ": closed before, no error", not failed and not heard, (failed, heard))
            FreeCAD.closeDocument(again.Name)
        finally:
            ifc_tools.defer, ifc_objects.ifc_object.fit_all = defer, fit_all
            FreeCAD.removeDocumentObserver(counter)
            heard.clear()


def preferences():
    def page(change):
        seen = []

        def look():
            box = QtWidgets.QApplication.activeModalWidget()
            if box is None:
                QtCore.QTimer.singleShot(200, look)
                return
            for modes in box.findChildren(QtWidgets.QComboBox):
                if bytes(modes.property("prefEntry") or b"") == b"ShapeMode":
                    offered = [i for i in range(modes.count()) if modes.model().item(i).isEnabled()]
                    seen.append((modes.currentIndex(), offered))
                    if change is not None:
                        modes.setCurrentIndex(change)
            box.accept()

        QtCore.QTimer.singleShot(1500, look)
        FreeCADGui.showPreferences("BIM", 2)
        settle()
        return seen

    FreeCADGui.activateWorkbench("BIMWorkbench")
    settle()
    seen = page(NOTHING)
    check("the preferences show the shape, and do not offer the triangles alone",
          seen == [(SHAPE, [SHAPE, NOTHING])], seen)
    check("no 3D representation is stored as before", SETTINGS.GetInt("ShapeMode", -1) == NOTHING,
          SETTINGS.GetInt("ShapeMode", -1))
    SETTINGS.SetInt("ShapeMode", TRIANGLES)
    seen = page(None)
    check("the triangles alone stored: they show the shape", [s[0] for s in seen] == [SHAPE], seen)
    SETTINGS.RemInt("ShapeMode")


def main():
    try:
        import ifcopenshell  # noqa: F401
    except ImportError:
        note("SKIP no ifcopenshell")
    else:
        try:
            from bimtests.TestIFCSolids import File, corners

            f = File()
            f.product("block", f.facets())
            f.product("beam", f.facets(corners(5, 0, 0, 1, 2, 3)))
            f.write(PATH, "IFC4")
            FreeCAD.Console.AttachObserver(hear)
            as_it_comes()
            stored()
            annotations()
            saved_before(".FCStd")
            saved_before(".TStd")
            timers_in_any_order()
            preferences()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, main)
