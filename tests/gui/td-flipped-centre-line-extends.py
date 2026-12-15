# SPDX-License-Identifier: LGPL-2.1-or-later
"""Extend Line and Shorten Line on a centre line through two points work the same with Flip
set.

Register 467. On a centre line made through two points, Flip swaps its ends; the reach past
them was then added toward the middle, so Extend Line shortened a flipped line and Shorten
Line lengthened it.

A box seen from the top, with two centre lines through the same two corners, one of them
flipped. Claims:
  - Flip alone does not change the line's length;
  - Extend Line on each: longer by twice the stretch;
  - Shorten Line on each: shorter by twice the stretch.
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
DOC = "FlippedExtends"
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
    tags = {}
    for flip in (False, True):
        # mode 2: through two points
        view.makeCenterLine(["Vertex0", "Vertex1"], 2)
        tags[flip] = view.CenterLines[-1].Tag
    lines = view.CenterLines
    for line in lines:
        if line.Tag == tags[True]:
            line.Flip = True
    view.CenterLines = lines
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, view, tags


def length_of(view, tag):
    sub = name_of(view, tag, "getCenterLineBySelection")
    if sub is None:
        return None, None
    return sub, view.getEdgeBySelection(sub).Length


def extension(view, tag):
    return [c for c in view.CenterLines if c.Tag == tag][0].Extension


def run_command(doc, view, sub, command):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    settle(0.3)
    FreeCADGui.runCommand(command, 0)
    settle(1.5)
    FreeCADGui.Selection.clearSelection()


def run():
    try:
        doc, view, tags = make()
        plain = length_of(view, tags[False])[1]
        flipped = length_of(view, tags[True])[1]
        note("INFO lengths: plain %s, flipped %s" % (plain, flipped))
        if not check("both lines are on the page", plain is not None and flipped is not None):
            return
        check("Flip alone does not change the length", abs(plain - flipped) < 1e-6,
              (plain, flipped))
        for flip in (False, True):
            label = "the flipped line" if flip else "the plain line"
            tag = tags[flip]
            for command, sign in (("TechDraw_ExtensionExtendLine", 1),
                                  ("TechDraw_ExtensionShortenLine", -1)):
                sub, before = length_of(view, tag)
                ext0 = extension(view, tag)
                run_command(doc, view, sub, command)
                _, after = length_of(view, tag)
                stretch = abs(extension(view, tag) - ext0)
                note("INFO %s, %s: length %s -> %s, Extension %s -> %s"
                     % (label, command, before, after, ext0, extension(view, tag)))
                if after is None:
                    check("%s, %s: the line is still on the page" % (label, command), False)
                    continue
                want = before + sign * 2 * stretch
                check("%s, %s: %s by twice the stretch"
                      % (label, command, "longer" if sign > 0 else "shorter"),
                      stretch > 0 and abs(after - want) < 1e-3,
                      (round(before, 4), round(after, 4), round(want, 4)))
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
