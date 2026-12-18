"""A TechDraw page opened again in the same turn of the event loop as its
view was replaced in the view area gets its drawing (register 659).

A view area shows one page at a time: opening a page in it replaces the page
shown, and the replaced view is released from its cell with its deferred
delete pending until the event loop runs. A page opened again before that --
a macro or a Python script opening two pages one after the other, within one
turn -- found that released view, showed it (it is nowhere), and then lost
it when the delete ran: no drawing at all, for the user nothing happened. A
user's double clicks are separate turns, so by hand it never showed.

Two pages, Page and Other, in the default split view area:
  - double click: Page shown; then in one turn Other is double clicked, then
    Page. A turn later, Page's drawing is there, shown, and its view is the
    active one;
  - show(): the same with ViewObject.show() in place of the double clicks;
  - a page opened twice in a row in one turn keeps one drawing (the view it
    has is not thrown away when it is not on its way out);
  - the page opened again keeps what the user selects on it: the view let go
    of shares the page's scene, and left connected to it, its own stale list
    of the scene's selection cleared the user's at the next change (a radius
    dimension then found "No View of a Part in selection").
"""

import glob
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
state = {"done": False, "had": None}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note("%s %s%s" % ("PASS" if cond else "FAIL", name,
                      " | %s" % (detail,) if detail != "" else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def drawings():
    """(page name, shown) for every page drawing in the window"""
    out = []
    for v in mw().findChildren(QtWidgets.QGraphicsView):
        if v.metaObject().className() != "TechDrawGui::QGVPage":
            continue
        w = v.parentWidget()
        while w is not None and w.metaObject().className() != "TechDrawGui::MDIViewPage":
            w = w.parentWidget()
        out.append((w.objectName() if w is not None else None, v.isVisible()))
    return out


def active_page(gdoc):
    try:
        return gdoc.activeView().getPage().Name
    except Exception:
        return None


def make(name):
    doc = FreeCAD.newDocument(name)
    tmpl = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                                  "**", "*A4*Landscape*.svg"), recursive=True)
    for n in ("Page", "Other"):
        p = doc.addObject("TechDraw::DrawPage", n)
        t = doc.addObject("TechDraw::DrawSVGTemplate", n + "Template")
        t.Template = tmpl[0]
        p.Template = t
    import Part
    box = doc.addObject("Part::Feature", "Box")
    box.Shape = Part.makeBox(30, 20, 10)
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    doc.getObject("Page").addView(view)
    view.Source = [box]
    doc.recompute()
    return doc


def later(ms, fn):
    """fn in a turn of its own: the deferred deletes of this one run first"""
    def run():
        try:
            fn()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
            finish()
    QtCore.QTimer.singleShot(ms, run)


def case(name, open_page, then):
    doc = make(name)
    gdoc = FreeCADGui.getDocument(doc.Name)

    def first():
        open_page(doc, "Page")
        settle(1)
        check("%s: Page is shown first" % name, ("Page", True) in drawings(), drawings())
        later(500, second)

    def second():
        # in one turn: Other replaces Page in the view area, Page again, and an
        # edge of Page's view selected -- the view let go of still waits for
        # its delete, sharing the page's scene
        open_page(doc, "Other")
        open_page(doc, "Page")
        view = doc.getObject("View")
        end = time.monotonic() + 30
        while view.waitingForResult() and time.monotonic() < end:
            settle(0.1)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, "View", "Edge0")
        settle(0.3)
        later(1500, third)

    def third():
        seen = drawings()
        note("INFO %s: drawings a turn later %s" % (name, seen))
        check("%s: Page opened again in the same turn has its drawing, shown" % name,
              ("Page", True) in seen, seen)
        check("%s: Page's view is the active one" % name, active_page(gdoc) == "Page",
              active_page(gdoc))
        seen = [s for o in FreeCADGui.Selection.getSelectionEx(doc.Name)
                for s in o.SubElementNames]
        check("%s: an edge selected on Page, opened again in the same turn, stays selected"
              % name, "Edge0" in seen, seen)
        FreeCAD.closeDocument(doc.Name)
        later(500, then)

    later(500, first)


def by_click(doc, n):
    doc.getObject(n).ViewObject.doubleClicked()


def by_show(doc, n):
    FreeCADGui.getDocument(doc.Name).getObject(n).show()


def twice():
    doc = make("Twice")

    def go():
        doc.getObject("Page").ViewObject.doubleClicked()
        settle(1)
        doc.getObject("Page").ViewObject.doubleClicked()
        doc.getObject("Page").ViewObject.doubleClicked()
        later(1500, look)

    def look():
        seen = drawings()
        check("a page opened twice in a row keeps one drawing, shown",
              seen.count(("Page", True)) == 1 and len([s for s in seen if s[0] == "Page"]) == 1,
              seen)
        FreeCAD.closeDocument(doc.Name)
        later(300, finish)

    later(500, go)


def run():
    try:
        # the default: each page opens in the split view area
        state["had"] = OPEN_VIEW.GetString("DocViewTarget", "")
        OPEN_VIEW.RemString("DocViewTarget")
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        settle(1)
        case("double click", by_click,
             lambda: case("show()", by_show, twice))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    if state["had"]:
        OPEN_VIEW.SetString("DocViewTarget", state["had"])
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2000, run)
