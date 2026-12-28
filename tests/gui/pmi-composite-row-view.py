"""A composite frame's lower row after a STEP export and import (register 1294).

NIST's FTC-10 (FC_PMI_NIST; skipped without it) draws a composite frame's two
rows in the upper one's picture. This program writes such a lower row linked to
no annotation, so the file says neither the PMI view it is in nor its plane, and
it came back in no PMI view. For the file as NIST has it, and for that written
and read again:

  - each of the three lower rows is in the PMI views its upper is in;
  - with the imported pictures of one frame off and its PMI view active, the
    second row is drawn;
  - a drawing page made from that PMI view has the second row: before 1294 the
    page made after an export and import lost it.

  FC_PMI_NIST=... scripts/gui-test.sh tests/gui/pmi-composite-row-view.py /tmp/row
"""

import os
import time
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NIST = os.path.join(os.environ.get("FC_PMI_NIST", ""), "nist_ftc_10_asme1_ap242-e2.stp")
ROWS = ("Tolerance017", "Tolerance029", "Tolerance037")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds=0.4):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(int(seconds * 1000), loop.quit)
    loop.exec()


def read(path):
    import ImportGui

    doc = App.newDocument("Row")
    ImportGui.insert(path, doc.Name)
    doc.recompute()
    pump()
    return doc


def picture(view, name):
    pump()
    path = os.path.join(OUT, name + ".png")
    view.saveImage(path, 900, 700, "#FFFFFF")
    return QtGui.QImage(path)


def differing(one, other):
    return sum(
        one.pixel(x, y) != other.pixel(x, y)
        for y in range(one.height())
        for x in range(one.width())
    )


def on_page(page):
    """The annotations drawn on the page, by name"""
    return {
        o.Source.Name
        for o in page.Document.Objects
        if o.TypeId.startswith("TechDraw::")
        and getattr(getattr(o, "Source", None), "TypeId", "").startswith("PMI::")
    }


def claims(doc, what):
    lowers = [doc.getObject(n) for n in ROWS]
    check(
        what + ": the three lower rows are there, of their upper frames",
        all(o and o.Composite for o in lowers),
    )
    views = {o.Name: [v.Label for v in o.Views] for o in lowers}
    check(
        what + ": each in the PMI views its upper is in",
        all(o.Views and set(o.Views) == set(o.Composite.Views) for o in lowers),
        views,
    )

    lower = lowers[0]
    upper = lower.Composite
    seen = upper.Views[0]
    # A drawing page made of it, as imported
    Gui.Selection.clearSelection()
    Gui.Selection.addSelection(seen)
    Gui.runCommand("TechDraw_PageFromPMIViews")
    Gui.Selection.clearSelection()
    page = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPage")][-1]
    end = time.time() + 40
    while time.time() < end and upper.Name not in on_page(page):
        pump(0.2)
    pump(1)
    names = on_page(page)
    # Not redrawn with each change that follows
    page.KeepUpdated = False
    check(
        what + ": a drawing page made of the PMI view has both rows",
        upper.Name in names and lower.Name in names,
        sorted(names),
    )

    # The rows drawn by the program itself, the PMI view active
    upper.UseImported = False
    lower.UseImported = False
    doc.recompute()
    view = [
        v for v in Gui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor")
    ][0]
    Gui.getMainWindow().setActiveWindow(view)
    view.setActiveObject("pmiview", seen)
    both = picture(view, what + "-both")
    views, lower.Views = lower.Views, []
    doc.recompute()
    other = picture(view, what + "-lower-in-no-view")
    lower.Views = views
    doc.recompute()
    n = differing(both, other)
    check(what + ": its picture off and the PMI view active, the second row is drawn", n > 40, n)
    view.setActiveObject("pmiview", None)


def run():
    # Its commands
    Gui.activateWorkbench("TechDrawWorkbench")
    import ImportGui

    doc = read(NIST)
    top = [o for o in doc.Objects if not o.InList and not o.TypeId.startswith("PMI::")]
    path = os.path.join(OUT, "again.step")
    ImportGui.export(top, path)
    claims(doc, "nist")
    claims(read(path), "again")


def start():
    if not os.path.exists(NIST):
        note("SKIP no NIST PMI files (FC_PMI_NIST)")
    else:
        try:
            Gui.getMainWindow().resize(1200, 900)
            pump()
            run()
        except Exception:
            note("FAIL " + traceback.format_exc())
    note("DONE")
    for name in list(App.listDocuments()):
        App.closeDocument(name)
    QtCore.QTimer.singleShot(200, QtWidgets.QApplication.quit)


QtCore.QTimer.singleShot(1500, start)
