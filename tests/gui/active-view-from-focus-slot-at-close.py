# SPDX-License-Identifier: LGPL-2.1-or-later
"""Gui.activeView() asked from a focusChanged slot while a document closes (662).

Seen writing 661's row on the Mac: a slot on QApplication.focusChanged that
asked FreeCADGui.activeView() was still connected when the document and the
window closed, and the process wrote DONE and died with SIGSEGV after it,
in View3DInventorViewer::Private::deferRedraw from Coin's delay queue. The
keyboard leaves the document's views as they close; with no view active,
Gui.activeView() makes a 3D view of the active document -- the one closing
-- and that view outlived its document and drew from freed memory. A user's
macro can hold such a slot.

A document with a box and its 3D view, a TechDraw page of it beside, the
keyboard in the page and then the 3D view; a slot on focusChanged that asks
Gui.activeView() each time, kept connected to the end. Claims: the slot ran
(it is what is tested); the document closed with it connected, its views
are gone and no 3D view was made for it as it went. Then the window closes,
the slot still connected, and the process must end with status 0 -- the
runner judges that: a DONE followed by a crash fails the row. What the slot
saw during the close is written to a file of its own, not the result.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
CLOSING = os.path.join(OUT, "slot-while-closing.txt")
DOC = "FocusSlotClose"
STEPS = []
SEEN = {"calls": 0, "closing": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def on_focus(old, now):
    v = FreeCADGui.activeView()
    SEEN["calls"] += 1
    if SEEN["closing"]:
        with open(CLOSING, "a") as f:
            f.write("%s %s\n" % (type(v).__name__ if v is not None else "None",
                                 now.metaObject().className() if now is not None else "None"))


def step(delay):
    def deco(fn):
        STEPS.append((delay, fn))
        return fn
    return deco


@step(3000)
def make():
    import TechDrawGui  # noqa: F401
    d = FreeCAD.newDocument(DOC)
    box = d.addObject("Part::Box", "Box")
    page = d.addObject("TechDraw::DrawPage", "Page")
    t = d.addObject("TechDraw::DrawSVGTemplate", "Template")
    t.Template = os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates",
                              "A4_Landscape_blank.svg")
    page.Template = t
    v = d.addObject("TechDraw::DrawViewPart", "View")
    page.addView(v)
    v.Source = [box]
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(2000)
def connect():
    QtWidgets.QApplication.instance().focusChanged.connect(on_focus)
    viewers = [w for w in QtWidgets.QApplication.allWidgets()
               if w.metaObject().className() == "Gui::View3DInventorViewer" and w.isVisible()]
    pages = [w for w in QtWidgets.QApplication.allWidgets()
             if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible()]
    # Into the page and the 3D view, so the slot is heard from
    for w in pages[:1] + viewers[:1]:
        w.setFocus()
        QtWidgets.QApplication.processEvents()


def views3d():
    return [w for w in QtWidgets.QApplication.allWidgets()
            if w.metaObject().className() == "Gui::View3DInventor"]


@step(1000)
def heard():
    check("the focusChanged slot ran, asking Gui.activeView()", SEEN["calls"] > 0,
          "%d calls" % SEEN["calls"])


@step(500)
def close_document():
    # The slot stays connected: closing with it is what is tested. The
    # document first, its views with it, as a macro's end might
    SEEN["views before"] = len(views3d())
    SEEN["views of it"] = len(FreeCADGui.getDocument(DOC).mdiViewsOfType("Gui::View3DInventor"))
    SEEN["closing"] = True
    FreeCAD.closeDocument(DOC)


@step(1500)
def closed():
    left = len(views3d())
    want = SEEN["views before"] - SEEN["views of it"]
    check("the closed document's views are gone, and no 3D view was made for it as it closed",
          left == want, "3D views before %d, of it %d, now %d"
          % (SEEN["views before"], SEEN["views of it"], left))
    check("the document is closed", DOC not in FreeCAD.listDocuments())


def finish():
    note("DONE")
    # Then the window, the slot still connected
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
