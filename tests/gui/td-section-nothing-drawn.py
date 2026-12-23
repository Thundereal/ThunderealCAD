# SPDX-License-Identifier: LGPL-2.1-or-later
"""Undo back to a section that had nothing drawn shows nothing, at once (register 927).

A section whose plane misses the part has nothing to draw. Moved into the part
it is drawn, and an undo of the move took the plane back but left the drawing
of the state it left: a projection that drew nothing and one never stored read
the same, "nothing stored", and the view only waited for the next recompute.

A box and a section of it, at x -5 (outside, nothing drawn) and at x 4. Claims:
  - moved in and undone: nothing is drawn, before any recompute, and the move
    can be redone; redone, the drawing is back at once and nothing waits;
  - a recompute after the undo writes no step and leaves nothing drawn, and
    the redo after it is as complete;
  - saved in that state and opened: nothing drawn;
  - moved out of the part and undone: the drawing of the state inside, at once;
  - with drawings not stored (the preference, and files from before), the redo
    is there after the undo, and the recompute that finds nothing to draw takes
    the drawing of the other state away.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TDGEN = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
V = FreeCAD.Vector


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def waiting(doc):
    return [o.Name for o in doc.Objects if hasattr(o, "waitingForResult") and o.waitingForResult()]


def settle(doc, most=60):
    end = time.monotonic() + most
    pump(0.3)
    while time.monotonic() < end:
        if not waiting(doc):
            pump(0.8)
            if not waiting(doc):
                return
        pump(0.05)


def make(name, at):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [box]
    view.Direction = V(0, 0, 1)
    doc.recompute()
    settle(doc)
    section = doc.addObject("TechDraw::DrawViewSection", "Section")
    page.addView(section)
    section.BaseView = view
    section.Source = [box]
    section.SectionNormal = V(1, 0, 0)
    section.Direction = V(1, 0, 0)
    section.SectionOrigin = V(at, 5, 5)
    section.X = 200
    doc.recompute()
    settle(doc)
    doc.UndoMode = 1
    doc.clearUndos()
    return doc, section


def move(doc, section, to):
    doc.openTransaction("Move section line")
    section.SectionOrigin = V(to, 5, 5)
    doc.commitTransaction()
    doc.recompute()
    settle(doc)


def drawn(section):
    return len(section.getEdgeNames())


def redone(tag, doc, section):
    ok = list(doc.RedoNames) == ["Move section line"]
    doc.redo()
    check("%s: the move redone, the drawing back at once, nothing cut" % tag,
          ok and drawn(section) == 4 and not waiting(doc) and "Touched" not in section.State,
          (ok, drawn(section), waiting(doc), section.State, doc.UndoRefusal))


def out_and_in():
    doc, section = make("OutIn", -5)
    check("made outside the part: precondition, nothing drawn", drawn(section) == 0,
          (drawn(section), section.State))
    move(doc, section, 4)
    if not check("moved in: precondition, drawn", drawn(section) == 4, drawn(section)):
        return
    doc.undo()
    check("undone: nothing is drawn, at once", drawn(section) == 0, drawn(section))
    redone("undone", doc, section)
    doc.undo()
    before = list(doc.RedoNames)
    section.touch()
    doc.recompute()
    settle(doc)
    check("undone and recomputed: nothing is drawn, the redo is there",
          drawn(section) == 0 and list(doc.RedoNames) == before, (drawn(section), doc.RedoNames))
    redone("undone and recomputed", doc, section)
    doc.undo()
    settle(doc)
    path = os.path.join(OUT, "nothing-drawn.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    settle(doc)
    check("saved there and opened: nothing is drawn", drawn(doc.Section) == 0, drawn(doc.Section))
    FreeCAD.closeDocument(doc.Name)


def in_and_out():
    doc, section = make("InOut", 4)
    move(doc, section, -5)
    doc.undo()
    check("moved out of the part and undone: the drawing inside, at once",
          drawn(section) == 4 and not waiting(doc), (drawn(section), waiting(doc)))
    FreeCAD.closeDocument(doc.Name)


def not_stored():
    TDGEN.SetBool("StoreProjectedGeometry", False)
    try:
        doc, section = make("NotStored", -5)
        move(doc, section, 4)
        doc.undo()
        check("not stored: undone, the redo is there and the view waits for a recompute",
              list(doc.RedoNames) == ["Move section line"] and "Touched" in section.State,
              (list(doc.RedoNames), section.State))
        section.touch()
        doc.recompute()
        settle(doc)
        check("not stored: recomputed, the cut fails and the other state's drawing goes",
              drawn(section) == 0 and list(doc.RedoNames) == ["Move section line"],
              (drawn(section), section.State, list(doc.RedoNames)))
        FreeCAD.closeDocument(doc.Name)
    finally:
        TDGEN.SetBool("StoreProjectedGeometry", True)


def run():
    for case in (out_and_in, in_and_out, not_stored):
        try:
            case()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
