"""The Section View panel's direction dial is readable in every look (576).

In the Dark look the dial was a blank light disc: it filled its face with
the palette's Window colour and drew its ticks, letters and needle in
WindowText, and in that look Window stays light while the text colour is
white (seen by oplab on stage 17).

A box, a page, a view of it; the view selected, Section View started, its
panel open. For each look, Classic, Light and Dark, applied in turn while
the panel is open, and the page's view then made active again (707, at
PAGE_VIEW below): the dial drawn (the widget's own rendering, grab()),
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
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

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


def dial():
    for w in QtWidgets.QApplication.allWidgets():
        if w.metaObject().className() == "TechDrawGui::CompassDialWidget" and w.isVisible():
            return w
    return None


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
    PAGE_VIEW.append(FreeCADGui.activeView())
    check("the Section View panel shows its direction dial", dial() is not None)


# The page's view, made active again after each look (register 707): Qt's
# MDI area can hold another sub-window as its active one than FreeCAD's
# active view -- here the 3D view, the page having been made active while
# the application was not in front on the hidden desktop. A look that
# changes the colour scheme (Dark) has Qt activate that sub-window again,
# the 3D view becomes the active view, and the Section View panel, which
# belongs to the page's view, is hidden with the dial in it. The dial is
# still judged by being visible, as the user would see it.
PAGE_VIEW = []


def look(theme):
    def apply_it():
        check("%s applies" % theme, FreeCADGui.applyTheme(theme))

    def reactivate():
        page = PAGE_VIEW[0]
        now = FreeCADGui.activeView()
        if type(now).__name__ != type(page).__name__:
            note("INFO %s: the active view had moved to a %s; the page's view made active "
                 "again (707)" % (theme, type(now).__name__))
        FreeCADGui.getMainWindow().setActiveWindow(page)

    def judge():
        w = dial()
        if w is None:
            check("%s: the dial is there" % theme, False)
            return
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
    reactivate.__name__ = "reactivate_" + theme
    judge.__name__ = "judge_" + theme
    STEPS.append((500, apply_it))
    STEPS.append((1500, reactivate))
    STEPS.append((1000, judge))


for _t in ("Classic", "Light", "Dark"):
    look(_t)


@step(500)
def odd_palette():
    w = dial()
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
