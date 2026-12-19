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

A look applied must also leave the panel where it was (661). On Windows the
Dark look left the dialog's page hidden: the style sheet applied has Qt show
the maximized sub window normal and maximized again, the keyboard went along
the tab chain into the box's 3D view in the next cell of the split view, that
became the active view, and the task view showed the page for it -- its
other one. On the Mac the keyboard came back to the page, but the 3D view
was the active one in between all the same. Claims, for each look: the
dialog's own page is the one its task view shows; the page stays the active
view while the look is applied (the active view read at each move of the
focus); the task view does not leave the dialog meanwhile, which is what
deactivates a dialog. The active view before, just after and once settled,
and each move of the focus, are noted. Then a Python task panel on the
page, through Light, Dark and Classic: it is not deactivated by any. Last,
the application's style sheet changed straight from Python, as the console
can, and put back, the keyboard in the page: the same three claims.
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


FOCUS = []
FOCUS_T0 = [0.0]


def short(w, parts=4):
    """a widget and its first few parents, for a line of the focus log"""
    if w is None:
        return "None"
    chain = []
    while w is not None and len(chain) < parts:
        chain.append(w.metaObject().className() + ("(%s)" % w.objectName() if w.objectName() else ""))
        w = w.parentWidget()
    return " < ".join(chain)


ACTIVE_SEEN = []
SWITCHES = []


def on_shown(dialog):
    if not dialog:
        SWITCHES.append("+%.2f s" % (time.time() - FOCUS_T0[0]))


def task_views():
    return [w for w in QtWidgets.QApplication.allWidgets()
            if w.metaObject().className() == "Gui::TaskView::TaskView"]


class ProbePanel:
    """a Python task panel that counts what its task view tells it"""

    def __init__(self):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Look probe")
        QtWidgets.QVBoxLayout(self.form).addWidget(QtWidgets.QLabel("Look probe", self.form))
        self.activated = 0
        self.deactivated = 0

    def panelActivated(self):
        self.activated += 1

    def panelDeactivated(self):
        self.deactivated += 1

    def reject(self):
        FreeCADGui.Control.closeDialog()


PANEL = []


def on_focus(old, now):
    v = FreeCADGui.activeView()
    ACTIVE_SEEN.append(type(v).__name__ if v is not None else "None")
    FOCUS.append("+%.2f s %s -> %s, then %s" % (time.time() - FOCUS_T0[0], short(old), short(now),
                                              active_view()))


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
    QtWidgets.QApplication.instance().focusChanged.connect(on_focus)
    for tv in task_views():
        QtCore.QObject.connect(tv, QtCore.SIGNAL("shownDialogChanged(bool)"), on_shown)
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
        before = active_view()
        note("INFO %s: the focus before: %s" % (theme, short(QtWidgets.QApplication.focusWidget())))
        FOCUS[:] = []
        ACTIVE_SEEN[:] = []
        SWITCHES[:] = []
        FOCUS_T0[0] = time.time()
        check("%s applies" % theme, FreeCADGui.applyTheme(theme))
        note("INFO %s: the active view before: %s; just after: %s" % (theme, before, active_view()))

    def reactivate():
        page = PAGE_VIEW[0]
        now = FreeCADGui.activeView()
        if type(now).__name__ != type(page).__name__:
            note("INFO %s: the active view had moved to a %s; the page's view made active "
                 "again (707)" % (theme, type(now).__name__))
        FreeCADGui.getMainWindow().setActiveWindow(page)

    def judge():
        w, waited = wait_dial(10)
        shown, why = page_shown()
        note("INFO %s: the active view now: %s" % (theme, active_view()))
        note("INFO %s: the focus moved %d times since the look: %s" % (
            theme, len(FOCUS), "; ".join(FOCUS) if FOCUS else "-"))
        # On the Mac the focus comes back to the page, and the active view
        # with it; the 3D view was the active one in between all the same,
        # and the task view showed its other page meanwhile
        others = sorted(set(a for a in ACTIVE_SEEN if a != "MDIViewPagePy"))
        check("%s: the page stays the active view while the look is applied" % theme,
              not others, "also active: %s" % ", ".join(others))
        # A dialog is deactivated when its task view goes to another page
        # (TaskView::syncActivation): the Section View's has no hook to
        # count, its task view's switches are
        check("%s: the task view does not leave the dialog while the look is applied" % theme,
              not SWITCHES, "left it at %s" % ", ".join(SWITCHES))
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
    reactivate.__name__ = "reactivate_" + theme
    judge.__name__ = "judge_" + theme
    STEPS.append((500, apply_it))
    STEPS.append((1500, reactivate))
    STEPS.append((1000, judge))


for _t in ("Classic", "Light", "Dark"):
    look(_t)


@step(500)
def odd_palette():
    w, _ = wait_dial(10)
    if w is None:
        why_no_dial("the odd palette")
        check("the odd palette: the dial is there", False)
        STEPS[:] = [x for x in STEPS if x[1].__name__ not in ("judge_odd_palette",)]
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


@step(500)
def probe_panel():
    FreeCADGui.Control.closeDialog()
    FreeCADGui.getDocument(DOC).getObject("Page").show()


@step(1500)
def probe_panel_open():
    panel = ProbePanel()
    PANEL.append(panel)
    FreeCADGui.Control.showDialog(panel)


@step(1500)
def probe_panel_shown():
    panel = PANEL[0]
    note("INFO the Python panel: activated %d, deactivated %d; the active view: %s"
         % (panel.activated, panel.deactivated, active_view()))
    check("a Python task panel on the page is active", panel.activated == 1 and not panel.deactivated,
          "activated %d, deactivated %d" % (panel.activated, panel.deactivated))


def panel_look(theme):
    def apply_it():
        PANEL[0].deactivated = 0
        check("%s applies, the Python panel open" % theme, FreeCADGui.applyTheme(theme))

    def judge():
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(500, loop.quit)
        loop.exec()
        panel = PANEL[0]
        check("%s: the Python panel is not deactivated by the look" % theme, not panel.deactivated,
              "deactivated %d times; the active view: %s" % (panel.deactivated, active_view()))

    apply_it.__name__ = "panel_apply_" + theme
    judge.__name__ = "panel_judge_" + theme
    STEPS.append((500, apply_it))
    STEPS.append((2500, judge))


for _t in ("Light", "Dark", "Classic"):
    panel_look(_t)


def raw_sheet(what, sheet_of):
    """the application's style sheet set straight from Python, as the
    console can, around Application::setStyleSheet: the keyboard in the
    page first, which is what the repolish took into the next cell"""
    def apply_it():
        pages = [w for w in QtWidgets.QApplication.allWidgets()
                 if w.metaObject().className() == "TechDrawGui::QGVPage" and w.isVisible()]
        if pages:
            pages[0].setFocus()
        app = QtWidgets.QApplication.instance()
        if "sheet" not in SEEN:
            SEEN["sheet"] = app.styleSheet()
        PANEL[0].deactivated = 0
        FOCUS[:] = []
        ACTIVE_SEEN[:] = []
        SWITCHES[:] = []
        FOCUS_T0[0] = time.time()
        note("INFO %s: the focus before: %s" % (what, short(QtWidgets.QApplication.focusWidget())))
        app.setStyleSheet(sheet_of(SEEN["sheet"]))

    def judge():
        note("INFO %s: the focus moved %d times: %s" % (
            what, len(FOCUS), "; ".join(FOCUS) if FOCUS else "-"))
        others = sorted(set(a for a in ACTIVE_SEEN if a != "MDIViewPagePy"))
        check("%s: the page stays the active view" % what, not others,
              "also active: %s" % ", ".join(others))
        check("%s: the task view does not leave the Python panel" % what, not SWITCHES,
              "left it at %s" % ", ".join(SWITCHES))
        check("%s: the Python panel is not deactivated" % what, not PANEL[0].deactivated,
              "deactivated %d times; the active view: %s" % (PANEL[0].deactivated, active_view()))

    apply_it.__name__ = "raw_apply_" + what.split()[0]
    judge.__name__ = "raw_judge_" + what.split()[0]
    STEPS.append((500, apply_it))
    STEPS.append((1500, judge))


raw_sheet("changed: QApplication.setStyleSheet() from Python",
          lambda sheet: sheet + "\n/* 661 */ QToolTip { border: 1px solid gray; }\n")
raw_sheet("restored: QApplication.setStyleSheet() from Python", lambda sheet: sheet)


def finish():
    # Not while the views close
    QtWidgets.QApplication.instance().focusChanged.disconnect(on_focus)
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
