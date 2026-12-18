"""The Section View panel's direction dial is readable in every look (576).

In the Dark look the dial was a blank light disc: it filled its face with
the palette's Window colour and drew its ticks, letters and needle in
WindowText, and in that look Window stays light while the text colour is
white (seen by oplab on stage 17).

A box, a page, a view of it; the view selected, Section View started, its
panel open. For each look, Classic, Light and Dark, applied in turn while
the panel is open: the dial drawn (the widget's own rendering, grab()),
its face read as the colour most of the disc has, its ink as the darkest
or lightest colour in the ring of its ticks and letters.
Claim, for each look: the ink stands 4.5 to 1 or better against the face.
The dial's palette roles and the faces are noted.

On the Mac each look gives the dial a matching palette, so the three pass
there before the fix too. The Dark look on Linux did not: Window light,
the text white. That palette, set on the dial itself -- Window and Base
light, WindowText and Text white -- is the fourth case, and the same claim.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
import shiboken6 as shiboken

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "CompassLooks"
STEPS = []
SEEN = {}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def luminance(colour):
    c = QtGui.QColor(colour)
    parts = []
    for v in (c.redF(), c.greenF(), c.blueF()):
        parts.append(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def dials():
    return [w for w in QtWidgets.QApplication.allWidgets()
            if w.metaObject().className() == "TechDrawGui::CompassDialWidget"]


def dial():
    for w in dials():
        if w.isVisible():
            return w
    return None


def wait_dial(seconds):
    """the dial shown, waited for up to `seconds`: a look applied lays the
    window out again (the overlay layout, register 477), and the panel can
    come back later than the step's delay"""
    start = time.time()
    while time.time() - start < seconds:
        w = dial()
        if w is not None:
            return w, time.time() - start
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(100, loop.quit)
        loop.exec()
    return None, time.time() - start


def where(w):
    """the widget and its parents up to the window, each with its class,
    name and whether it is hidden"""
    chain = []
    while w is not None:
        chain.append("%s%s%s" % (w.metaObject().className(),
                                 "(%s)" % w.objectName() if w.objectName() else "",
                                 " HIDDEN" if w.isHidden() else ""))
        w = w.parentWidget()
    return " < ".join(chain)


def why_no_dial(theme):
    """what there is when no dial shows: the dials made, where each sits and
    what of it is hidden; the task dialog; the docks shown"""
    ds = dials()
    note("INFO %s: no dial shown; %d made%s" % (theme, len(ds), "".join(
        "; [%d] visible %s: %s" % (i, d.isVisible(), where(d)) for i, d in enumerate(ds))))
    try:
        active = FreeCADGui.Control.activeDialog()
    except Exception as e:
        active = "?" + str(e)
    docks = [(d.objectName(), d.isVisible(), d.isFloating())
             for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget)
             if d.objectName()]
    note("INFO %s: a task dialog active: %s; docks (name, shown, floating): %s"
         % (theme, active, docks))


def active_view():
    """the view the main window works in, as Gui and the MDI area each say"""
    try:
        v = FreeCADGui.activeView()
        gui = type(v).__name__ if v is not None else "None"
    except Exception as e:
        gui = "?" + str(e)
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    sub = area.activeSubWindow() if area else None
    cur = area.currentSubWindow() if area else None
    return "Gui %s, sub window active %r, current %r" % (
        gui, sub.windowTitle() if sub else None, cur.windowTitle() if cur else None)


def page_shown():
    """whether the task view that holds the dial's page shows that page,
    and what it shows instead"""
    ds = dials()
    if not ds:
        return False, "no dial made"
    w = ds[0]
    while w is not None:
        stack = w.parentWidget()
        if (isinstance(stack, QtWidgets.QStackedWidget) and stack.parentWidget() is not None
                and stack.parentWidget().metaObject().className() == "Gui::TaskView::TaskView"):
            cur = stack.currentWidget()
            if cur is None:
                return False, "its task view shows nothing"
            if shiboken.getCppPointer(cur)[0] == shiboken.getCppPointer(w)[0]:
                return True, ""
            return False, "its task view shows %s, %d pages" % (
                cur.metaObject().className(), stack.count())
        w = stack
    return False, "the page is in no task view: " + where(ds[0])


def face_and_ink(img):
    """the colour most of the disc has, and, in the ring of ticks and
    letters the needle does not reach, the one farthest from it in
    luminance that has at least a few pixels"""
    w, h = img.width(), img.height()
    cx, cy = w / 2.0, h / 2.0
    r = min(w, h) / 2.0
    disc, ring = {}, {}
    for y in range(0, h):
        for x in range(0, w):
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            if d2 > (0.95 * r) ** 2:
                continue
            c = img.pixelColor(x, y)
            key = (c.red() // 8 * 8, c.green() // 8 * 8, c.blue() // 8 * 8)
            disc[key] = disc.get(key, 0) + 1
            if d2 >= (0.68 * r) ** 2:
                ring[key] = ring.get(key, 0) + 1
    face = max(disc, key=disc.get)
    faceL = luminance(QtGui.QColor(*face))
    inks = [k for k, n in ring.items() if n >= 8]
    ink = max(inks, key=lambda k: abs(luminance(QtGui.QColor(*k)) - faceL))
    return QtGui.QColor(*face).name(), QtGui.QColor(*ink).name()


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
    v.Direction = FreeCAD.Vector(0, 0, 1)
    d.recompute()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(3000)
def start_section():
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(FreeCAD.getDocument(DOC).getObject("View"))
    FreeCADGui.runCommand("TechDraw_SectionView")


@step(2000)
def found():
    check("the Section View panel shows its direction dial", dial() is not None)


def look(theme):
    def apply_it():
        before = active_view()
        check("%s applies" % theme, FreeCADGui.applyTheme(theme))
        note("INFO %s: the active view before: %s; just after: %s" % (theme, before, active_view()))

    def judge():
        w, waited = wait_dial(10)
        shown, why = page_shown()
        note("INFO %s: the active view now: %s" % (theme, active_view()))
        check("%s: the Section View dialog's own page is the one its task view shows" % theme,
              shown, why)
        if w is None:
            why_no_dial(theme)
            check("%s: the dial is there" % theme, False, "none shown in %.1f s more" % waited)
            return
        if waited > 0.05:
            note("INFO %s: the dial shown %.1f s after the step's time" % (theme, waited))
        img = w.grab().toImage()
        img.save(os.path.join(OUT, "dial-%s.png" % theme))
        p = w.palette()
        note("INFO %s: palette Window %s WindowText %s Base %s Text %s" % (
            theme, p.color(QtGui.QPalette.Window).name(), p.color(QtGui.QPalette.WindowText).name(),
            p.color(QtGui.QPalette.Base).name(), p.color(QtGui.QPalette.Text).name()))
        face, ink = face_and_ink(img)
        SEEN[theme] = face
        check("%s: the dial's ink stands 4.5 to 1 or better against its face" % theme,
              contrast(face, ink) >= 4.5, "face %s, ink %s, %.1f to 1" % (face, ink, contrast(face, ink)))

    apply_it.__name__ = "apply_" + theme
    judge.__name__ = "judge_" + theme
    STEPS.append((500, apply_it))
    STEPS.append((2500, judge))


for _t in ("Classic", "Light", "Dark"):
    look(_t)


@step(500)
def odd_palette():
    w, _ = wait_dial(10)
    if w is None:
        why_no_dial("the odd palette")
        check("the odd palette: the dial is there", False)
        STEPS[:] = [x for x in STEPS if x[1].__name__ == "faces"]
        return
    SEEN["palette"] = QtGui.QPalette(w.palette())
    p = QtGui.QPalette(w.palette())
    for role, colour in ((QtGui.QPalette.Window, "#ececec"), (QtGui.QPalette.Base, "#ffffff"),
                         (QtGui.QPalette.WindowText, "#ffffff"), (QtGui.QPalette.Text, "#ffffff")):
        p.setColor(role, QtGui.QColor(colour))
    w.setPalette(p)
    w.update()


@step(1000)
def judge_odd_palette():
    w = dial()
    img = w.grab().toImage()
    img.save(os.path.join(OUT, "dial-light-window-white-text.png"))
    face, ink = face_and_ink(img)
    check("a palette with Window light and its text white (the Dark look on Linux): the "
          "dial's ink stands 4.5 to 1 or better against its face", contrast(face, ink) >= 4.5,
          "face %s, ink %s, %.1f to 1" % (face, ink, contrast(face, ink)))
    w.setPalette(SEEN.pop("palette"))


@step(500)
def faces():
    note("INFO faces: %s" % SEEN)


def finish():
    try:
        FreeCADGui.applyTheme("Classic")
    except Exception:
        pass
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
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
            note("ABORT in %s: %s" % (fn.__name__, traceback.format_exc().replace("\n", " | ")))
            STEPS.clear()
        advance()

    QtCore.QTimer.singleShot(delay, run)


advance()
