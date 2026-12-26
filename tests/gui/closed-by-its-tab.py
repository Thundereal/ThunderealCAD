"""What a script asked a view or a document for, closed by its tab (register 1177).

A view closed by its tab goes from the event queue, and so does the document with
its last view: no Python call is around it. The Python objects that C++ ones keep
of themselves -- of a spreadsheet's and a drawing page's view, of a link's
LinkView, of an object's extension -- were let go of there without Python's lock,
once a script had asked for them. That crashes now and then and lives most
often, so it is counted: a library in front of the program tells of every Python
object freed without the lock (tests/gui/unlocked-frees-shim.c).

The same of every document object deleted, whose undo step goes as the list of
steps is full, and of a 3D view's viewer (register 1187).

Claims, for a sheet's view, a page's view, a 3D view, a document with a link and
a group, and objects that go with their undo step:
  - closed from the event queue, the program goes on, and nothing is freed
    without the lock (Linux, where the library can be put in front);
  - what the script kept of a view says that the view is gone.

  - a Proxy's __del__ that reads its object as that goes harms nothing.

GT_ONLY names the parts to run: sheet, page, view, document, step.
"""

import ctypes
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = [s for s in os.environ.get("GT_ONLY", "").split(",") if s]


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def unlocked():
    """The types of the Python objects freed without the lock so far; None where
    nothing counts them"""
    path = os.environ.get("FC_UNLOCKED_FREES_SHIM")
    if not path:
        return None
    shim = ctypes.PyDLL(path)
    shim.fc_unlocked_free.restype = ctypes.c_char_p
    return [shim.fc_unlocked_free(i).decode() for i in range(min(shim.fc_unlocked_frees(), 64))]


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def sheet(doc):
    return doc.addObject("Spreadsheet::Sheet", "Sheet"), "SheetView"


def page(doc):
    made = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    folder = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates")
    found = [
        os.path.join(at, name)
        for at, _dirs, names in os.walk(folder)
        for name in sorted(names)
        if name.endswith(".svg")
    ]
    template.Template = found[0]
    made.Template = template
    return made, "MDIViewPage"


def close_the_tab(area):
    # as its button does: asked of the window by a queued call
    window = area.activeSubWindow()
    QtCore.QMetaObject.invokeMethod(window, "close", QtCore.Qt.QueuedConnection)


def told(name):
    freed = unlocked()
    if freed is None:
        note("INFO %s: nothing counts the frees here" % name)
        check(name + ": the program goes on", True)
        return
    new, SEEN[:] = freed[len(SEEN) :], freed
    check(name + ": nothing is freed without the lock", not new, new)


SEEN = []


def a_document(area):
    """A link asked for its LinkView and a group asked for what its extension does"""
    for i in range(3):
        name = "a document closed by its last tab, %d" % i
        doc = FreeCAD.newDocument("Views")
        group = doc.addObject("App::Part", "Group")
        group.newObject("Part::Box", "Box")
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = doc.Box
        doc.recompute()
        asked = (link.ViewObject.LinkView, group.getObject("Box"))
        check(name + ": a link has its LinkView", asked[0] is not None)
        del asked, group, link
        doc.saveAs(os.path.join(OUT, "Views.FCStd"))
        del doc
        settle(0.3)
        note("INFO now " + name)
        for _ in range(4):
            if "Views" not in FreeCAD.listDocuments():
                break
            close_the_tab(area)
            settle(0.4)
        check(name + ": it is closed", "Views" not in FreeCAD.listDocuments())
        told(name)


def a_3d_view(area):
    """Beside another, asked for its viewer"""
    for i in range(3):
        name = "a 3D view asked for its viewer, %d" % i
        doc = FreeCAD.newDocument("Views")
        doc.saveAs(os.path.join(OUT, "Views.FCStd"))
        FreeCADGui.runCommand("Std_ViewCreate", 0)
        settle(0.3)
        viewer = FreeCADGui.getMainWindow().getActiveWindow().getViewer()
        check(name + ": it has one", viewer is not None)
        viewer = None
        before = len(area.subWindowList())
        note("INFO now " + name)
        close_the_tab(area)
        settle(0.4)
        check(name + ": it is closed", len(area.subWindowList()) < before)
        told(name)
        if "Views" in FreeCAD.listDocuments():
            FreeCAD.closeDocument("Views")


class Reader:
    """A Proxy that reads its object as it goes itself"""

    said = []

    def __init__(self, obj):
        self.obj = obj
        obj.Proxy = self

    def __del__(self):
        try:
            Reader.said.append(str(self.obj.Name))
        except Exception as err:
            Reader.said.append(type(err).__name__)


def an_undo_step():
    """Deleted in a step, which goes as the list of steps is full: with the event
    that ends the newest one"""
    for i in range(2):
        name = "objects that go with their undo step, %d" % i
        doc = FreeCAD.newDocument("Steps")
        doc.UndoMode = 1
        for type_, name_ in (
            ("Part::Box", "Box"),
            ("App::Part", "Group"),
            ("Sketcher::SketchObject", "Sketch"),
            ("App::FeaturePython", "Read"),
            ("App::FeaturePython", "Stays"),
        ):
            doc.addObject(type_, name_)
        Reader(doc.Read)
        doc.recompute()
        settle(0.2)
        # asked for, so that they have Python objects, theirs alone from here on
        check(name + ": they are there", len([o.Label for o in doc.Objects]) >= 5)
        for each in ("Box", "Group", "Sketch", "Read"):
            doc.removeObject(each)
        settle(0.2)
        del Reader.said[:]
        note("INFO now " + name)
        for step in range(30):
            doc.Stays.Label = "Label %d" % step
            settle(0.05)
        check(name + ": their step is dropped", len(Reader.said) == 1, Reader.said)
        told(name)
        FreeCAD.closeDocument("Steps")
        settle(0.1)


def answer_boxes():
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        check("no question is asked", False, box.windowTitle())
        box.close()


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer_boxes)
    timer.start(500)
    try:
        area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
        for what, make in (("sheet", sheet), ("page", page)):
            if ONLY and what not in ONLY:
                continue
            for keep in (False, True):
                name = "a %s's view, %s" % (what, "kept" if keep else "not kept")
                for i in range(4):
                    doc = FreeCAD.newDocument("Views")
                    obj, kind = make(doc)
                    doc.recompute()
                    # a view beside it, and nothing to be asked about
                    FreeCADGui.runCommand("Std_ViewCreate", 0)
                    doc.saveAs(os.path.join(OUT, "Views.FCStd"))
                    obj.ViewObject.doubleClicked()
                    settle(0.5)
                    view = FreeCADGui.getMainWindow().getActiveWindow()
                    if i == 0:
                        check(name + ": it is in front", kind in str(type(view)) + repr(view), view)
                    if not keep:
                        view = None
                    before = len(area.subWindowList())
                    note("INFO now " + name + " %d" % i)
                    close_the_tab(area)
                    settle(0.4)
                    closed = len(area.subWindowList()) < before
                    if not closed or i == 0:
                        check(name + ": its tab is closed", closed, before)
                    if keep:
                        try:
                            said = view.getObject() if what == "sheet" else view.getPage()
                        except Exception as err:
                            said = err
                        if i == 0 or not isinstance(said, Exception):
                            check(
                                name + ": it says that it is gone",
                                isinstance(said, Exception),
                                said,
                            )
                    if "Views" in FreeCAD.listDocuments():
                        FreeCAD.closeDocument("Views")
                    settle(0.1)
                told(name)
        if not ONLY or "document" in ONLY:
            a_document(area)
        if not ONLY or "view" in ONLY:
            a_3d_view(area)
        if not ONLY or "step" in ONLY:
            an_undo_step()
        check("all done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        timer.stop()
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
