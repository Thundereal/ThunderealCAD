"""The sketch grid's look when nothing is chosen, on a dark and a light background (1504).

The grid was too strong on a dark background and hardly to be seen on a light one: one grey for
both, 60% transparent. It has a colour for each now, chosen by the view's background as the
constraints' colours are: the minor lines dotted, the major ones dashed. It was opaque at
first; on a light face that was stronger than the sketch, and it is 60% transparent (1635).

Claims, with GT_GRID_LOOK naming the settings the program was started from:
  - none, "fresh": the new look, on a dark background and on a light one, and it follows a
    background changed while the sketch is in edit;
  - "old": the old defaults stored, as OK in the preferences stores what a page shows: the same,
    and they are stored no more;
  - "pattern": a pattern and a width of the user's own: those stay, the colours are the new ones;
  - "own", "colour": a transparency or a colour of the user's own: the whole look they had, on
    both backgrounds, as the two were chosen together;
  - "again": the old values stored after the old defaults were taken away: a second start leaves
    what it finds;
  - and a colour chosen for one background leaves the other's alone.
"""

import os
import traceback

import FreeCAD as App
import FreeCADGui as Gui
from pivy import coin
from PySide import QtCore

RESULT = os.environ.get("GT_RESULT", os.path.join(os.environ["GT_OUT"], "result.txt"))
LOOK = os.environ.get("GT_GRID_LOOK", "fresh")
GRID = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Sketcher/General")
VIEW = App.ParamGet("User parameter:BaseApp/Preferences/View")
DARK, LIGHT, OLD = 0x525252, 0xACACAC, 0xB2B2B2
ENTRIES = ("GridLineColor", "GridDivLineColor", "GridTransparency", "GridLinePattern",
           "GridDivLinePattern")


def note(text):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(text) + "\n")


def check(name, good, detail=""):
    note(("PASS " if good else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))


def background(rgb):
    VIEW.SetUnsigned("BackgroundColor", (rgb << 8) | 0xFF)
    VIEW.SetBool("Gradient", False)
    VIEW.SetBool("RadialGradient", False)


def grid():
    """(pattern, width, colour, transparency in percent) of the minor and the major lines"""
    search = coin.SoSearchAction()
    search.setType(coin.SoType.fromName("SoFCGrid"))
    search.setInterest(coin.SoSearchAction.FIRST)
    search.setSearchingAll(True)
    view = Gui.activeDocument().activeView()
    for graph in (view.getSceneGraph(), view.getAuxSceneGraph()):
        if graph is None:
            continue
        search.apply(graph)
        if search.getPath():
            n = search.getPath().getTail()

            def part(pattern, width, rgba):
                rgba = int(rgba.getValue())
                return (hex(pattern.getValue()), int(width.getValue()), "%06x" % (rgba >> 8),
                        round(100 - (rgba & 0xFF) / 2.55))

            return (part(n.minorPattern, n.minorWidth, n.minorColor),
                    part(n.majorPattern, n.majorWidth, n.majorColor))
    return None


def look(rgb, transparency=60):
    return (("0xaaaa", 1, "%06x" % rgb, transparency), ("0xeeee", 2, "%06x" % rgb, transparency))


def wanted(rgb):
    """the grid on the background whose new colour is rgb"""
    new = "%06x" % rgb
    if LOOK == "own":
        return look(OLD, 90)
    if LOOK == "pattern":
        return ("0xf0f", 1, new, 60), ("0xeeee", 3, new, 60)
    if LOOK == "colour":
        return ("0xffff", 1, "3366cc", 60), ("0xffff", 2, "%06x" % OLD, 60)
    if LOOK == "again":
        # the light colours are not stored: they are what nobody chose
        old = "%06x" % OLD if rgb == DARK else new
        return ("0xffff", 1, old, 60), ("0xffff", 2, old, 60)
    return look(rgb)


def steps():
    stored = [n for _t, n, _v in GRID.GetContents() or [] if n in ENTRIES]
    note("INFO started from %s, stored now: %s" % (LOOK, stored))
    doc = App.newDocument("GridLook")
    sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
    doc.recompute()
    background(0x3C3C3C)
    yield 500
    Gui.activeDocument().setEdit(sketch)
    yield 800
    check("on a dark background", grid() == wanted(DARK), grid())
    background(0xC3C3C3)
    yield 500
    check("the background made light with the sketch in edit", grid() == wanted(LIGHT), grid())
    check("the start is marked, for the next", GRID.GetInt("GridLookVersion", 0) == 1)
    if LOOK in ("own", "colour", "again"):
        check("the look the user had is stored", sorted(stored) == sorted(ENTRIES), stored)
    elif LOOK == "pattern":
        check("the pattern of their own alone is stored", stored == ["GridLinePattern"], stored)
    else:
        check("no default is stored", not stored, stored)
        GRID.SetUnsigned("GridLineColor", 0xFF0000FF)
        yield 300
        check("a colour chosen for a dark background is not taken on a light one",
              grid() == look(LIGHT), grid())
        background(0x3C3C3C)
        yield 500
        check("and is on a dark one", grid() and grid()[0][2] == "ff0000", grid())
    Gui.activeDocument().resetEdit()
    yield 300
    App.closeDocument(doc.Name)
    yield 200


running = steps()


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(200, Gui.getMainWindow().close)


def step():
    try:
        wait = next(running)
    except StopIteration:
        finish()
        return
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " | "))
        finish()
        return
    QtCore.QTimer.singleShot(wait, step)


QtCore.QTimer.singleShot(2000, step)
