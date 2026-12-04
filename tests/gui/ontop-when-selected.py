"""An object's OnTopWhenSelected counts in the default render mode too.

OnTopWhenSelected (every view provider: Disabled, Enabled, Object,
Element) says whether an object hidden behind another is drawn on top
while it is selected, when the view's "show selection on top"
(View/ShowSelectionOnTop) is off. The legacy on-top groups (render cache
modes 0 to 2) read it; the render manager (mode 3, the default, and what
the render engine draws by) never did, from the day it came (2020-08-24) --
there only the view's parameter counted. It reads the same rule now
(ViewProviderDocumentObject::selectedOnTop).

The scene: a 10 mm box wholly hidden by a box in front of it, front view.
"On top", for the whole object: the pixel at the view's centre changes
when it is selected -- it comes on top filled. (Not "the picture changes":
in mode 0 a selected hidden object that is NOT on top still shows a thin
outline of itself.) For its near face: the picture changes at all -- on top
it is filled in mode 0 and an outline in mode 3, and nothing otherwise.

Claims, in mode 3 (the default render type), then in mode 0 (render type
Legacy) as the control that passed before:
  - with the view's parameter on: on top in all eight cases (the four
    values, the whole object and a face);
  - with it off: Disabled no; Enabled yes, whole and face; Object the
    whole object only; Element a face only;
  - in mode 3 also: with Object, the face selected in place of the whole
    object is not on top, and back; and a PartDesign coordinate system,
    whose OnTopWhenSelected PartDesign sets (CoordinateSystemSelectOnTop),
    hidden behind a solid and selected with the view's parameter off, is
    on top;
  - in mode 3, two views of the one document: an object on top by its
    property is on top in both, and in neither once nothing is selected;
  - in both modes, the property changed while its object is selected
    changes nothing until the next selection (set to Disabled it stays on
    top, set to Enabled it stays off) -- the two modes do the same.

Before the change, mode 3: the five "yes" cases with the parameter off
fail, and the coordinate system.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtOpenGLWidgets import QOpenGLWidget

OUT = os.environ.get("GT_OUT", ".")
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
V = FreeCAD.Vector
NAMES = ("Disabled", "Enabled", "Object", "Element")
# with the view's parameter off: (whole object, a face) on top?
RULE = {0: (False, False), 1: (True, True), 2: (True, False), 3: (False, True)}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def picture():
    gl = [w for w in FreeCADGui.getMainWindow().findChildren(QOpenGLWidget) if w.isVisible()]
    return gl[0].grabFramebuffer()


def scene(name):
    doc = FreeCAD.newDocument(name)
    front = doc.addObject("Part::Box", "Front")
    front.Length, front.Width, front.Height = 40, 10, 40
    front.Placement.Base = V(-20, -30, -20)
    behind = doc.addObject("Part::Box", "Behind")
    behind.Placement.Base = V(-5, 0, -5)
    doc.recompute()
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewFront()
    view.fitAll()
    face = [
        "Face%d" % i for i, f in enumerate(behind.Shape.Faces, 1) if abs(f.CenterOfMass.y) < 1e-6
    ][0]
    return doc, behind, face


def differs(now, clear, whole):
    """On top by the measure the header gives: the centre pixel for a whole
    object, any pixel for a face."""
    if not whole:
        return now != clear
    x, y = clear.width() // 2, clear.height() // 2
    return now.pixel(x, y) != clear.pixel(x, y)


def on_top(obj, sub):
    """Select obj (or its sub-element) from nothing: is it on top?"""
    FreeCADGui.Selection.clearSelection()
    yield 350
    clear = picture()
    if sub:
        FreeCADGui.Selection.addSelection(obj, sub)
    else:
        FreeCADGui.Selection.addSelection(obj)
    yield 600
    yield ("answer", differs(picture(), clear, not sub))


def ask(obj, sub, into):
    for step in on_top(obj, sub):
        if isinstance(step, tuple):
            into.append(step[1])
        else:
            yield step


def while_selected(mode, behind):
    """The property changed while its object is selected."""
    VIEW.SetBool("ShowSelectionOnTop", False)
    seen = []
    for first, then in ((1, 0), (0, 1)):
        behind.ViewObject.OnTopWhenSelected = first
        FreeCADGui.Selection.clearSelection()
        yield 350
        clear = picture()
        FreeCADGui.Selection.addSelection(behind)
        yield 600
        seen.append(differs(picture(), clear, True))
        behind.ViewObject.OnTopWhenSelected = then
        yield 800
        seen.append(differs(picture(), clear, True))
        # ...and it counts from the next selection
        FreeCADGui.Selection.clearSelection()
        yield 350
        FreeCADGui.Selection.addSelection(behind)
        yield 600
        seen.append(differs(picture(), clear, True))
    FreeCADGui.Selection.clearSelection()
    check("%s: OnTopWhenSelected changed while its object is selected counts from the next "
          "selection -- Enabled: on top; set to Disabled: still on top; selected anew: not. "
          "Disabled: not; set to Enabled: still not; selected anew: on top" % mode,
          seen == [True, True, False, False, False, True], seen)


def two_views(behind):
    """Two views of the one document, in mode 3."""
    VIEW.SetBool("ShowSelectionOnTop", False)
    behind.ViewObject.OnTopWhenSelected = 1
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.runCommand("Std_ViewCreate")
    yield 1200
    second = FreeCADGui.ActiveDocument.ActiveView
    second.viewFront()
    second.fitAll()
    yield 800
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    subs = area.subWindowList()
    made = FreeCADGui.ActiveDocument.mdiViewsOfType("Gui::View3DInventor")
    if len(subs) != 2 or len(made) != 2:
        check("mode 3, two views of the document were made", False,
              "%d windows, %d 3D views" % (len(subs), len(made)))
        return

    def shot(sub):
        area.setActiveSubWindow(sub)
        yield 500
        yield ("picture", picture())  # the one 3D view that shows now

    pictures = {}
    for when in ("clear", "selected", "after"):
        if when == "selected":
            FreeCADGui.Selection.addSelection(behind)
            yield 600
        if when == "after":
            FreeCADGui.Selection.clearSelection()
            yield 500
        for i, sub in enumerate(subs):
            for step in shot(sub):
                if isinstance(step, tuple):
                    pictures[(when, i)] = step[1]
                else:
                    yield step
    seen = [differs(pictures[(when, i)], pictures[("clear", i)], True)
            for when in ("selected", "after") for i in (0, 1)]
    check("mode 3, two views of one document: an object on top by its property is on top in "
          "both, and in neither once nothing is selected",
          seen == [True, True, False, False], seen)


def table(mode, behind, face):
    for show in (True, False):
        VIEW.SetBool("ShowSelectionOnTop", show)
        yield 200
        wrong, rows = [], []
        for value in range(4):
            behind.ViewObject.OnTopWhenSelected = value
            for sub, want in zip(("", face), (True, True) if show else RULE[value]):
                got = []
                yield from ask(behind, sub, got)
                rows.append("%s %s %s" % (NAMES[value], "face" if sub else "whole",
                                          "on top" if got[0] else "not"))
                if got[0] != want:
                    wrong.append(rows[-1])
        if show:
            check("%s, the view's parameter on: a selection is on top in all eight cases" % mode,
                  not wrong, wrong or "the four values, whole and face")
        else:
            check("%s, the view's parameter off: on top by the object's OnTopWhenSelected -- "
                  "Disabled no, Enabled yes, Object the whole object only, Element a face only"
                  % mode, not wrong, "wrong: %s" % wrong if wrong else "; ".join(rows))


def steps():
    # ---- mode 3, the default render type ----
    VIEW.SetInt("RenderCache", 3)
    doc, behind, face = scene("OnTopMode3")
    yield 1500
    note("INFO render type %r, render cache %d; the near face of the hidden box is %s"
         % (RENDER.GetString("Type", "(default)"), VIEW.GetInt("RenderCache", -1), face))
    yield from table("mode 3", behind, face)

    # whole -> face -> whole with Object, the parameter off
    VIEW.SetBool("ShowSelectionOnTop", False)
    behind.ViewObject.OnTopWhenSelected = 2
    FreeCADGui.Selection.clearSelection()
    yield 350
    clear = picture()
    seen = []
    FreeCADGui.Selection.addSelection(behind)
    yield 600
    seen.append(differs(picture(), clear, True))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(behind, face)
    yield 600
    seen.append(differs(picture(), clear, False))
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(behind)
    yield 600
    seen.append(differs(picture(), clear, True))
    FreeCADGui.Selection.clearSelection()
    yield 350
    seen.append(differs(picture(), clear, False))
    check("mode 3, Object: on top as the whole object, not when its face is selected in its "
          "place, on top again as the whole object, and gone when nothing is selected",
          seen == [True, False, True, False], seen)
    yield from while_selected("mode 3", behind)
    yield from two_views(behind)
    FreeCAD.closeDocument(doc.Name)
    yield 400

    # a PartDesign coordinate system behind a solid
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/PartDesign").SetBool(
        "CoordinateSystemSelectOnTop", True)
    VIEW.SetBool("DatumShowThrough", False)  # or it shows through the solid anyway
    doc = FreeCAD.newDocument("OnTopCS")
    front = doc.addObject("Part::Box", "Front")
    front.Length, front.Width, front.Height = 60, 10, 60
    front.Placement.Base = V(-30, -40, -30)
    body = doc.addObject("PartDesign::Body", "Body")
    cs = body.newObject("PartDesign::CoordinateSystem", "LCS")
    doc.recompute()
    view = FreeCADGui.ActiveDocument.ActiveView
    view.viewFront()
    view.fitAll()
    yield 1200
    got = []
    FreeCADGui.Selection.clearSelection()
    yield 350
    clear = picture()
    FreeCADGui.Selection.addSelection(cs)
    yield 600
    got.append(picture() != clear)  # it has no fill at the centre: any pixel
    check("mode 3: a PartDesign coordinate system (OnTopWhenSelected set by PartDesign) hidden "
          "behind a solid is on top when selected, the view's parameter off",
          cs.ViewObject.OnTopWhenSelected == "Enabled" and got[0],
          "OnTopWhenSelected %s; on top: %s" % (cs.ViewObject.OnTopWhenSelected, got[0]))
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    VIEW.SetBool("DatumShowThrough", True)
    yield 400

    # ---- mode 0, render type Legacy: the control ----
    RENDER.SetString("Type", "Legacy")
    VIEW.SetInt("RenderCache", 0)
    yield 400
    doc, behind, face = scene("OnTopMode0")
    yield 1500
    note("INFO render type %r, render cache %d"
         % (RENDER.GetString("Type", "(default)"), VIEW.GetInt("RenderCache", -1)))
    yield from table("mode 0 (the control)", behind, face)
    yield from while_selected("mode 0 (the control)", behind)
    FreeCADGui.Selection.clearSelection()
    FreeCAD.closeDocument(doc.Name)
    VIEW.SetBool("ShowSelectionOnTop", True)


GEN = steps()


def step():
    try:
        delay = next(GEN)
        QtCore.QTimer.singleShot(delay, step)
        return
    except StopIteration:
        pass
    except Exception:
        note("FAIL the test did not finish | " + traceback.format_exc().replace("\n", " | "))
    note("DONE")
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, step)
