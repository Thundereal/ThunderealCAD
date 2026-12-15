# SPDX-License-Identifier: LGPL-2.1-or-later
"""Shorten Line stops before a line would have no length.

Register 466. Shorten Line took twice the stretch off a line each time, and had no
minimum: a centre line went 20, 16, 12, 8, 4, then read 20 and grew again with its ends
swapped; a cosmetic line likewise.

A box seen from the top, with a centre line on its face and a cosmetic line. Each line is
shortened again and again. Claims, for each:
  - while the line is longer than twice the stretch, Shorten Line takes twice the
    stretch off it;
  - when it is not, Shorten Line refuses: the line keeps its length (and a cosmetic
    line is not replaced), no undo step is made, and the status bar says why;
  - at no step is the line on the page longer than before it.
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
DOC = "ShortenStops"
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
    # an empty undo stack: a step made, or not, is told by the count
    doc.clearUndos()
    doc.UndoMode = 1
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


SAID = []


def heard(text):
    if text:
        SAID.append(text)


def status():
    """what the status bar said since the last clear: a selection cleared after the
    command writes over it"""
    return " / ".join(SAID)


def shorten_to_the_end(doc, view, label, tag, getter, stretch, l0, replaced):
    """Shorten Line until it refuses; claims as in the docstring. Returns the tag"""
    steps = int(l0 / (2 * stretch)) + 3
    refused = False
    for i in range(steps):
        sub, before = length_of(view, tag, getter)
        if not check("%s, step %d: the line has a selection name" % (label, i + 1),
                     sub is not None, sub):
            return tag
        tags = set(cosmetic_tags(view))
        if before <= 2 * stretch + 1e-6:
            # the step that should refuse: an empty stack before it, so any step it
            # made shows (steps made one after another from a script's one timer
            # join into one here)
            doc.clearUndos()
        undos = doc.UndoCount
        del SAID[:]
        run_command(doc, view, sub, "TechDraw_ExtensionShortenLine")
        new = [t for t in cosmetic_tags(view) if t not in tags] if replaced else []
        now = new[0] if len(new) == 1 else tag
        _, after = length_of(view, now, getter)
        said = status()
        note("INFO %s, step %d: length %.4f -> %s, undo steps +%d %s, status %r"
             % (label, i + 1, before, after, doc.UndoCount - undos, list(doc.UndoNames[:3]),
                said))
        if after is None:
            check("%s, step %d: the line is still on the page" % (label, i + 1), False)
            return now
        check("%s, step %d: not longer than before" % (label, i + 1), after <= before + 1e-6,
              (round(before, 4), round(after, 4)))
        if before > 2 * stretch + 1e-6:
            check("%s, step %d: twice the stretch off" % (label, i + 1),
                  abs(after - (before - 2 * stretch)) < 1e-3,
                  (round(before, 4), round(after, 4)))
            tag = now
            continue
        refused = True
        check("%s: at %.4f, Shorten Line refuses: the length kept" % (label, before),
              abs(after - before) < 1e-6 and not new, (round(after, 4), new))
        check("%s: ... no undo step" % label, doc.UndoCount == undos, doc.UndoCount - undos)
        check("%s: ... the status bar says why" % label, "Shorten" in said or "short" in said,
              said)
        break
    check("%s: Shorten Line refused before the line had no length" % label, refused)
    return tag


def run():
    try:
        mw().statusBar().messageChanged.connect(heard)
        doc, view, ctag, etag = make()
        # the stretch the commands use: Extend Line on the centre line tells it, and
        # Shorten Line takes it back
        ext0 = [c for c in view.CenterLines if c.Tag == ctag][0].Extension
        sub, _ = length_of(view, ctag, "getCenterLineBySelection")
        run_command(doc, view, sub, "TechDraw_ExtensionExtendLine")
        stretch = [c for c in view.CenterLines if c.Tag == ctag][0].Extension - ext0
        note("INFO the stretch: %s" % stretch)
        if not check("the stretch is above zero", stretch > 0, stretch):
            return
        _, l0 = length_of(view, ctag, "getCenterLineBySelection")
        shorten_to_the_end(doc, view, "the centre line", ctag, "getCenterLineBySelection",
                           stretch, l0, False)
        _, l0 = length_of(view, etag, "getCosmeticEdgeBySelection")
        shorten_to_the_end(doc, view, "the cosmetic line", etag, "getCosmeticEdgeBySelection",
                           stretch, l0, True)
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
