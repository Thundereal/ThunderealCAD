# SPDX-License-Identifier: LGPL-2.1-or-later
"""Change Line Attributes, and Extend or Shorten Line on a centre line, are one undo step each,
and an undo puts the line back as it was.

Register 431. Both commands open a step and then change the line itself -- its format,
or how far a centre line reaches past its ends -- not the view's list of lines that
holds it. A step that sets no property records nothing: no undo step, or one that puts
back nothing.

A box seen from the top, with a centre line on its face and a cosmetic line. Claims:
  - Change Line Attributes on the centre line, and on the cosmetic line: the format
    changed, one undo step named for the command, and one undo puts the format back;
  - Extend Line, and Shorten Line, on the centre line: its extension changed by the
    stretch, one undo step named for the command, and one undo puts the extension back.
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
DOC = "LineCommandsUndo"
STATE = {"done": False}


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
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def name_of(view, tag, getter):
    for i in range(len(view.getEdgeNames())):
        try:
            line = getattr(view, getter)("Edge%d" % i)
        except Exception:
            continue
        if line is not None and line.Tag == tag:
            return "Edge%d" % i
    return None


def make():
    doc = FreeCAD.newDocument(DOC)
    src = doc.addObject("Part::Feature", "Shape")
    src.Shape = Part.makeBox(40, 20, 10)
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    page.addView(view)
    view.Source = [src]
    view.Direction = (0.0, 0.0, 1.0)
    view.X, view.Y = 120, 120
    doc.recompute()
    # the view's geometry is made off the main thread: wait for it
    settle(4)
    doc.recompute()
    settle(1)
    view.makeCenterLine(["Face0"], 0)
    ctag = view.CenterLines[-1].Tag
    etag = view.makeCosmeticLine(FreeCAD.Vector(-10, -15, 0), FreeCAD.Vector(10, -15, 0))
    # a format no default has, so Change Line Attributes must change it
    odd = {"style": 3, "weight": 1.7, "color": (0.9, 0.1, 0.6, 0.0), "visible": True}
    for prop in ("CenterLines", "CosmeticEdges"):
        lines = getattr(view, prop)
        for line in lines:
            line.Format = odd
        setattr(view, prop, lines)
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    doc.clearUndos()
    doc.UndoMode = 1
    return doc, view, ctag, etag


def line_of(view, tag, kind):
    lines = view.CenterLines if kind == "centre" else view.CosmeticEdges
    for line in lines:
        if line.Tag == tag:
            return line
    return None


def run_on(doc, view, tag, kind, getter, command, read):
    """the line selected, the command run: (value before, after, undo steps added, their
    names, the value after one undo)"""
    sub = name_of(view, tag, getter)
    if not check("%s: the %s line has a selection name" % (command, kind), sub is not None,
                 sub):
        return None
    before = read(line_of(view, tag, kind))
    undos = doc.UndoCount
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    settle(0.3)
    FreeCADGui.runCommand(command, 0)
    settle(1.5)
    after = read(line_of(view, tag, kind))
    added = doc.UndoCount - undos
    names = list(doc.UndoNames[:max(added, 0)])
    undone = None
    if added > 0:
        doc.undo()
        settle(1)
        undone = read(line_of(view, tag, kind))
    FreeCADGui.Selection.clearSelection()
    note("INFO %s on the %s line %s: before %s, after %s, undo steps +%d %s, after undo %s"
         % (command, kind, sub, before, after, added, names, undone))
    return before, after, added, names, undone


def claims(label, step, result):
    if result is None:
        return
    before, after, added, names, undone = result
    check("%s: it changed the line" % label, after != before, (before, after))
    check("%s: one undo step, named %r" % (label, step), added == 1 and names == [step],
          (added, names))
    check("%s: one undo puts the line back" % label, added > 0 and undone == before,
          (before, undone))


def run():
    try:
        doc, view, ctag, etag = make()

        def fmt(line):
            return tuple(sorted((k, str(v)) for k, v in line.Format.items())) if line is not None else None

        def ext(line):
            return round(line.Extension, 6) if line is not None else None

        claims("Change Line Attributes on the centre line", "Change Line Attributes",
               run_on(doc, view, ctag, "centre", "getCenterLineBySelection",
                      "TechDraw_ExtensionChangeLineAttributes", fmt))
        claims("Change Line Attributes on the cosmetic line", "Change Line Attributes",
               run_on(doc, view, etag, "cosmetic", "getCosmeticEdgeBySelection",
                      "TechDraw_ExtensionChangeLineAttributes", fmt))
        claims("Extend Line on the centre line", "Extend/Shorten Line",
               run_on(doc, view, ctag, "centre", "getCenterLineBySelection",
                      "TechDraw_ExtensionExtendLine", ext))
        claims("Shorten Line on the centre line", "Extend/Shorten Line",
               run_on(doc, view, ctag, "centre", "getCenterLineBySelection",
                      "TechDraw_ExtensionShortenLine", ext))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
