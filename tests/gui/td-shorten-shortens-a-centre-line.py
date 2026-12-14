# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shorten Line shortens a line and Extend Line extends it, on a centre line and on a
cosmetic line.

Register 461. On a cosmetic line both commands moved the ends the way they say; on a
centre line both added the stretch to how far the line reaches past its ends, so Shorten
Line made a centre line longer.

A box seen from the top, with a centre line on its face and a cosmetic line. Claims, each
line selected and the command run once:
  - Extend Line on the centre line, and on the cosmetic line: the line on the page is
    longer, by twice the stretch;
  - Shorten Line on each: the line on the page is shorter, by twice the stretch.
Reported, not claimed: the centre line shortened again and again, past where its ends
meet.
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
DOC = "ShortenShortens"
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
    doc.recompute()
    settle(2)
    page.ViewObject.doubleClicked()
    settle(3)
    return doc, view, ctag, etag


def length_of(view, tag, getter):
    sub = name_of(view, tag, getter)
    if sub is None:
        return None, None
    return sub, view.getEdgeBySelection(sub).Length


def cosmetic_tags(view):
    return [e.Tag for e in view.CosmeticEdges]


def run_command(doc, view, sub, command):
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.Name, view.Name, sub)
    settle(0.3)
    FreeCADGui.runCommand(command, 0)
    settle(1.5)
    FreeCADGui.Selection.clearSelection()


def on_centre(doc, view, ctag, command):
    sub, before = length_of(view, ctag, "getCenterLineBySelection")
    if not check("%s: the centre line has a selection name" % command, sub is not None, sub):
        return None
    run_command(doc, view, sub, command)
    _, after = length_of(view, ctag, "getCenterLineBySelection")
    note("INFO %s on the centre line %s: length %.4f -> %s" % (command, sub, before, after))
    return before, after


def on_cosmetic(doc, view, etag, command):
    """the command takes the cosmetic line away and adds a new one: the line after is
    the one tag that is new"""
    sub, before = length_of(view, etag, "getCosmeticEdgeBySelection")
    if not check("%s: the cosmetic line has a selection name" % command, sub is not None,
                 sub):
        return None, etag
    tags = set(cosmetic_tags(view))
    run_command(doc, view, sub, command)
    new = [t for t in cosmetic_tags(view) if t not in tags]
    if not check("%s: one new cosmetic line" % command, len(new) == 1, new):
        return None, etag
    _, after = length_of(view, new[0], "getCosmeticEdgeBySelection")
    note("INFO %s on the cosmetic line %s: length %.4f -> %s" % (command, sub, before, after))
    return (before, after), new[0]


def claim(label, longer, result, stretch):
    if result is None:
        return
    before, after = result
    if after is None:
        check("%s: the line is still on the page" % label, False)
        return
    want = before + 2 * stretch if longer else before - 2 * stretch
    check("%s: the line is %s, by twice the stretch" % (label, "longer" if longer else
                                                        "shorter"),
          abs(after - want) < 1e-3, (round(before, 4), round(after, 4), round(want, 4)))


def run():
    try:
        doc, view, ctag, etag = make()
        # the stretch the commands use; Extend from a fresh line tells it
        sub, l0 = length_of(view, ctag, "getCenterLineBySelection")
        ext0 = [c for c in view.CenterLines if c.Tag == ctag][0].Extension
        res = on_centre(doc, view, ctag, "TechDraw_ExtensionExtendLine")
        ext1 = [c for c in view.CenterLines if c.Tag == ctag][0].Extension
        stretch = ext1 - ext0
        note("INFO the stretch: %s" % stretch)
        check("the stretch is above zero", stretch > 0, stretch)
        claim("Extend Line on the centre line", True, res, stretch)
        claim("Shorten Line on the centre line", False,
              on_centre(doc, view, ctag, "TechDraw_ExtensionShortenLine"), stretch)
        res, etag = on_cosmetic(doc, view, etag, "TechDraw_ExtensionExtendLine")
        claim("Extend Line on the cosmetic line", True, res, stretch)
        res, etag = on_cosmetic(doc, view, etag, "TechDraw_ExtensionShortenLine")
        claim("Shorten Line on the cosmetic line", False, res, stretch)

        # reported: the centre line shortened past where its ends meet
        steps = int(l0 / (2 * stretch)) + 3 if stretch > 0 else 0
        for i in range(steps):
            sub, _ = length_of(view, ctag, "getCenterLineBySelection")
            if sub is None:
                note("INFO shortened %d times: the centre line has no selection name" % i)
                break
            run_command(doc, view, sub, "TechDraw_ExtensionShortenLine")
            _, length = length_of(view, ctag, "getCenterLineBySelection")
            ext = [c for c in view.CenterLines if c.Tag == ctag][0].Extension
            note("INFO shortened %d times: Extension %s, length on the page %s"
                 % (i + 1, ext, length))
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
