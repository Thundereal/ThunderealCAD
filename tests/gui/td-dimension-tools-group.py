"""TechDraw's dimension tools in one toolbar button, Insert Dimension its default
(register 596, upstream 26.3's TechDraw_CompDimensionTools, as the Sketcher's
Dimension group).

The user, on stage 18: "I think we should do what sketch do, just group all the
dimension tools that smart dimension can do and put smart dimension as default tool".

The workbench activated first, then a box seen from above on a page. Claims:
  - by default (Single Dimensioning Tool on, Separated Dimensioning Tools off), the
    TechDraw Dimensions toolbar starts with one button for the dimension tools, showing
    Insert Dimension -- its icon as in the list, not the greyed one the button was made
    with before the page opened -- and has no separate Length button;
  - its list starts with Insert Dimension, and holds the kinds, the extents and the
    chain, coordinate and chamfer tools;
  - Insert Length Dimension picked from the list, with an edge selected: it runs (a
    length dimension is made), and the button shows it from then on;
  - Separated Dimensioning Tools on, Single off, the workbench activated again: a button
    for each kind, no group;
  - both on: Insert Dimension's own button and the separate ones, no group.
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
GRP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/dimensioning")
KEYS = ("SingleDimensioningTool", "SeparatedDimensioningTools")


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


def techdraw_again():
    """the workbench activated again, so its toolbars are made from the settings"""
    FreeCADGui.activateWorkbench("PartWorkbench")
    settle(0.5)
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    settle(1.0)


def the_bar():
    return next((b for b in mw().findChildren(QtWidgets.QToolBar)
                 if b.windowTitle() == "TechDraw Dimensions"), None)


def bar_actions():
    bar = the_bar()
    return list(bar.actions()) if bar is not None else []


def list_of(action):
    """the drop-down list of a toolbar button: a group's is the menu of the tool
    button the toolbar made for its action (ActionGroup::addTo)"""
    bar = the_bar()
    button = bar.widgetForAction(action) if bar is not None and action is not None else None
    menu = button.menu() if isinstance(button, QtWidgets.QToolButton) else None
    return menu


def at(acts, command):
    mine = FreeCADGui.Command.get(command).getAction()
    return next((i for i, a in enumerate(acts) if any(a is m for m in mine)), -1)


def text(action):
    return action.text().replace("&", "") if action is not None else None


def group_at(acts):
    """the toolbar's dimension tools' button: the one whose list starts with Insert
    Dimension (the button keeps the group's own text, Dimension)"""
    for i, a in enumerate(acts):
        m = list_of(a)
        firsts = [x for x in m.actions() if not x.isSeparator()] if m is not None else []
        if firsts and text(firsts[0]) == "Insert Dimension":
            return i
    return -1


def face(action):
    """the tool a group's button shows: the one of its list whose icon it has (until a
    pick its tip is the group's own, "Dimension tools", as the Sketcher's group's)"""
    menu = list_of(action)
    if menu is None:
        return None
    mine = action.icon().pixmap(32, 32).toImage()
    for x in menu.actions():
        if x.isSeparator():
            continue
        if x.icon().pixmap(32, 32).toImage() == mine:
            return text(x)
    return None


def run():
    had = {k: (k in GRP.GetBools(), GRP.GetBool(k)) for k in KEYS}
    try:
        # the workbench up before any page, as a session starts: the button is made
        # while its tools cannot run, and must show them as they can once a page opens
        for k in KEYS:
            GRP.RemBool(k)
        techdraw_again()
        doc = FreeCAD.newDocument("DimGroup")
        box = doc.addObject("Part::Feature", "Box")
        box.Shape = Part.makeBox(40, 20, 10)
        page = doc.addObject("TechDraw::DrawPage", "Page")
        tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                     "TestTemplate.svg")
        page.Template = tmpl
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = (0.0, 0.0, 1.0)
        view.X, view.Y = 120, 120
        doc.recompute()
        settle(3)
        page.ViewObject.doubleClicked()
        settle(2)

        acts = bar_actions()
        group = group_at(acts)
        check("by default: the dimension tools' button first on the toolbar, no separate Length",
              group == 0 and at(acts, "TechDraw_LengthDimension") == -1,
              (group, at(acts, "TechDraw_LengthDimension"), [text(a) for a in acts][:4]))
        button = acts[group] if group >= 0 else None
        note("INFO the button: text %r, tip %r; its list's tips %r" % (
            text(button), button.statusTip() if button else None,
            [(text(x), x.statusTip()[:30]) for x in (list_of(button).actions()
                                                     if list_of(button) else [])][:3]))
        check("... it shows Insert Dimension, its icon as the tool's in the list -- not the "
              "greyed one it had before the page opened",
              face(button) == "Insert Dimension", face(button))
        menu = list_of(button)
        listed = [text(a) for a in menu.actions() if not a.isSeparator()] if menu else []
        note("INFO the list: %s" % listed)
        want = ["Insert Dimension", "Insert Length Dimension", "Insert Horizontal Dimension",
                "Insert Vertical Dimension", "Insert Radius Dimension",
                "Insert Diameter Dimension", "Insert Angle Dimension",
                "Insert 3-Point Angle Dimension", "Insert Area Dimension"]
        check("... its list: Insert Dimension first, then the kinds it makes",
              listed[:len(want)] == want, listed[:len(want)])
        check("... and the extents, chains, coordinates and chamfers after them",
              len(listed) == 20, len(listed))

        # Insert Length Dimension picked from the list, an edge selected
        edge = None
        for i in range(8):
            try:
                e = view.getEdgeByIndex(i)
            except Exception:
                break
            if e is not None and len(e.Vertexes) == 2:
                edge = "Edge%d" % i
                break
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(doc.Name, view.Name, edge)
        before = [o.Name for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")]
        length = next((a for a in menu.actions() if text(a) == "Insert Length Dimension"), None)
        length.trigger()
        settle(1.5)
        made = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")
                and o.Name not in before]
        check("Insert Length Dimension picked from the list: it runs, a length is made",
              len(made) == 1 and made[0].Type == "Distance",
              [(o.Name, o.Type) for o in made])
        acts = bar_actions()
        button = acts[group_at(acts)] if group_at(acts) >= 0 else None
        check("... and the button shows it from then on",
              face(button) == "Insert Length Dimension", face(button))

        GRP.SetBool("SingleDimensioningTool", False)
        GRP.SetBool("SeparatedDimensioningTools", True)
        techdraw_again()
        acts = bar_actions()
        check("Separated tools: a button for each kind, no group",
              group_at(acts) == -1
              and at(acts, "TechDraw_LengthDimension") >= 0
              and at(acts, "TechDraw_AreaDimension") >= 0,
              [text(a) for a in acts])

        GRP.SetBool("SingleDimensioningTool", True)
        techdraw_again()
        acts = bar_actions()
        # the order on a toolbar made again in the same session is the toolbar
        # manager's: it keeps the buttons it has and adds the new ones after them
        check("both: Insert Dimension's own button and the separate ones, no group",
              group_at(acts) == -1 and at(acts, "TechDraw_Dimension") >= 0
              and at(acts, "TechDraw_LengthDimension") >= 0,
              [text(a) for a in acts])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for k, (present, value) in had.items():
            if present:
                GRP.SetBool(k, value)
            else:
                GRP.RemBool(k)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
