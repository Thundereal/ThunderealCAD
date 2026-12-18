"""The Turn View Frames On/Off button is checked while the page's frames are
shown, and unchecked while they are off -- on every page it is shown for.

Register 538: the button showed CHECKED while frames were OFF (the command
set its check to the opposite of the frame state). FreeCAD 26.3's button
has no check at all; ours keeps it, and a check means the frames are on.

Claims, the TechDraw workbench active and the button's own QAction read:
  - a page with its frames off: unchecked;
  - Turn View Frames On/Off: frames on and checked; again: off and
    unchecked;
  - a second page saved with frames on, made the active window: checked;
    back to the first: unchecked;
  - ShowFrames set as the property editor sets it on the active page: the
    check follows.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "ToggleFrameCheck"
CMD = "TechDraw_ToggleFrame"
STEPS = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def step(delay_ms):
    def deco(fn):
        STEPS.append((delay_ms, fn))
        return fn
    return deco


def page_vp(name):
    return FreeCADGui.getDocument(DOC).getObject(name)


def action():
    acts = FreeCADGui.Command.get(CMD).getAction()
    return acts[0] if acts else None


def active_page():
    view = FreeCADGui.activeView()
    return view.getPage().Name if hasattr(view, "getPage") else None


def state_rows(what, page, shown):
    """the page is the active one, its frames as said, the button agrees"""
    vp = page_vp(page)
    check("%s: %s is the active window" % (what, page), active_page() == page, active_page())
    check("%s: frames %s" % (what, "on" if shown else "off"), vp.ShowFrames is shown,
          vp.ShowFrames)
    act = action()
    if check("%s: the button is there and checkable" % what,
             act is not None and act.isCheckable(), act):
        check("%s: the button is %s" % (what, "checked" if shown else "unchecked"),
              act.isChecked() == shown, "isChecked %s" % act.isChecked())


def show(page):
    mdi = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in mdi.subWindowList():
        widget = sub.widget()
        if widget is not None and hasattr(widget, "getPage") and widget.getPage().Name == page:
            mdi.setActiveSubWindow(sub)
            return
    page_vp(page).show()


@step(1000)
def make():
    FreeCADGui.activateWorkbench("TechDrawWorkbench")
    doc = FreeCAD.newDocument(DOC)
    box = doc.addObject("Part::Box", "Box")
    for name in ("Page", "Page2"):
        page = doc.addObject("TechDraw::DrawPage", name)
        template = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
        template.Template = os.path.join(
            FreeCAD.getResourceDir(), "Mod", "TechDraw", "Templates", "A4_LandscapeTD.svg")
        page.Template = template
        view = doc.addObject("TechDraw::DrawViewPart", name + "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = FreeCAD.Vector(0, 0, 1)
    doc.recompute()
    page_vp("Page2").ShowFrames = True
    page_vp("Page2").show()
    page_vp("Page").show()


@step(3000)
def opened():
    state_rows("a page with its frames off", "Page", False)
    FreeCADGui.runCommand(CMD)


@step(1500)
def toggled_on():
    state_rows("Turn View Frames On/Off once", "Page", True)
    FreeCADGui.runCommand(CMD)


@step(1500)
def toggled_off():
    state_rows("Turn View Frames On/Off again", "Page", False)
    show("Page2")


@step(1500)
def other_page():
    state_rows("the page saved with frames on, made active", "Page2", True)
    show("Page")


@step(1500)
def back():
    state_rows("back to the first page", "Page", False)
    page_vp("Page").ShowFrames = True


@step(1500)
def property_set():
    state_rows("ShowFrames set on in the property editor", "Page", True)


def finish():
    try:
        FreeCAD.closeDocument(DOC)
    except Exception:
        pass
    note("DONE")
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
            note("ABORT in %s: %s" % (
                fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
