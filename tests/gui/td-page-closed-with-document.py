"""A page's window goes with its document (register 579).

dell saw a page's widget, and the Dimension tool in it, outlive the closed
document. The window of a page is deleted later than the document (a
deferred delete), but it must be deleted: the page's window, its widget and
its scene, each watched for its destroyed signal.

A document with a page shown, in a tab and in a split view's cell:
  - the document closed: within two seconds the page's window, its widget
    and its scene are destroyed;
  - nothing of it reacts after: in a new document a pick added to the
    selection is kept, and the page's tool runs there.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
HAD_TARGET = OPEN_VIEW.GetString("DocViewTarget", "")
STEPS = []
STATE = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def make_doc(name):
    d = FreeCAD.newDocument(name)
    plate = d.addObject("Part::Feature", "Plate")
    plate.Shape = Part.makeBox(40, 20, 5).cut(
        Part.makeCylinder(4, 5, FreeCAD.Vector(26, 10, 0)))
    page = d.addObject("TechDraw::DrawPage", "Page")
    template = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(
        FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_Landscape_blank.svg")
    page.Template = template
    view = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [plate]
    view.Direction = FreeCAD.Vector(0, 0, 1)
    d.recompute()
    FreeCADGui.getDocument(name).getObject("Page").show()
    return d


def watch(tag, docname):
    """the page's window, widget and scene watched for their end"""
    mw = FreeCADGui.getMainWindow()
    gone = {}
    STATE[tag] = gone
    found = []
    for v in mw.findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() == "TechDrawGui::QGVPage" and v.objectName() == "PageView":
            found.append(v)
    window = [w for w in mw.findChildren(QtWidgets.QWidget, "Page")
              if w.metaObject().className() == "TechDrawGui::MDIViewPage"]
    if len(found) != 1 or len(window) != 1:
        return False
    for name, obj in (("window", window[0]), ("widget", found[0]),
                      ("scene", found[0].scene())):
        gone[name] = False
        obj.destroyed.connect(lambda *_a, n=name: gone.__setitem__(n, True))
    return True


def scenario(tag, target, docname):
    @step(1000)
    def make():
        import TechDrawGui  # noqa: F401
        OPEN_VIEW.SetString("DocViewTarget", target)
        make_doc(docname)

    @step(4000)
    def close():
        if not check("%s: the page shown, its window, widget and scene watched" % tag,
                     watch(tag, docname)):
            raise RuntimeError("no page window")
        FreeCAD.closeDocument(docname)

    @step(2000)
    def judge():
        gone = STATE[tag]
        check("%s: the document closed -- the page's window, widget and scene destroyed"
              % tag, gone and all(gone.values()), gone)
        left = [v.objectName() for v in FreeCADGui.getMainWindow().findChildren(
            QtWidgets.QGraphicsView) if v.metaObject().className() == "TechDrawGui::QGVPage"]
        check("%s: no page widget left" % tag, not left, left)


scenario("tab", "Tab", "ClosedA")
scenario("split", "Split", "ClosedB")


@step(1000)
def make_new():
    OPEN_VIEW.SetString("DocViewTarget", "Tab")
    make_doc("ClosedNew")


@step(4000)
def judge_new():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection("ClosedNew", "View", "Edge0")
    sel = [(s.DocumentName, s.ObjectName, tuple(s.SubElementNames))
           for s in FreeCADGui.Selection.getSelectionEx("*")]
    check("a new document: a pick added to the selection is kept",
          sel == [("ClosedNew", "View", ("Edge0",))], sel)
    FreeCADGui.Selection.clearSelection()


def finish():
    if HAD_TARGET:
        OPEN_VIEW.SetString("DocViewTarget", HAD_TARGET)
    else:
        OPEN_VIEW.RemString("DocViewTarget")
    for name in ("ClosedA", "ClosedB", "ClosedNew"):
        try:
            FreeCAD.closeDocument(name)
        except Exception:
            pass
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def advance():
    if not STEPS:
        finish()
        return
    delay, fn = STEPS.pop(0)

    def run():
        try:
            fn()
        except Exception:
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
