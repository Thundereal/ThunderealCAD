"""A view docked back from full screen leaves the document windows as they
were (register 635).

Two documents, each in its window, the windows maximized -- the main
window's default: the active window is maximized, and so is each window
made active after it. The second one's view goes full screen and comes back
(the menu's View > Document window > Fullscreen, then Docked). Before the
change the windows came back unmaximized, the other document's as well:
the view was set normal on its way out of full screen, and its window
follows its view's state. Undocked and back, by the same menu, already
kept them.

Claims, for undocked (true before the change too) and then full screen:
  - before, the active window is maximized;
  - the view went full screen (undocked: a window of its own);
  - docked again, it is a document window, not a window of its own;
  - its window is maximized, and active;
  - the other document made active, its window is maximized.
And with the windows tiled, none maximized: full screen and back leaves
them so -- the view's window comes back unmaximized, the other one stays
unmaximized.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCS = ("KeepMaxA", "KeepMaxB")
GROUP = "Std_ViewDockUndockFullscreen"
DOCKED, UNDOCKED, FULL_SCREEN = 0, 1, 2


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(ms=300):
    end = QtCore.QTime.currentTime().addMSecs(ms)
    while QtCore.QTime.currentTime() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)


def mw():
    return FreeCADGui.getMainWindow()


def area():
    return mw().findChild(QtWidgets.QMdiArea)


def view_of(doc):
    return FreeCADGui.getDocument(doc).mdiViewsOfType("Gui::View3DInventor")[0]


def widget_of(doc):
    w = view_of(doc).graphicsView()
    while w is not None and w.metaObject().className() != "Gui::View3DInventor":
        w = w.parentWidget()
    return w


def window_of(doc):
    """The document window the view is in, or None while it is a window itself."""
    for sub in area().subWindowList():
        if sub.isAncestorOf(widget_of(doc)):
            return sub
    return None


def maximized(sub):
    return sub is not None and bool(sub.windowState() & QtCore.Qt.WindowMaximized)


def state(sub):
    return str(sub.windowState()) if sub is not None else None


def round_trip(how, index, out_ok):
    a, b = DOCS
    mw().setActiveWindow(view_of(b))
    settle(300)
    check("%s: before, the active window is maximized" % how,
          maximized(window_of(b)) and area().activeSubWindow() is window_of(b),
          state(window_of(b)))
    FreeCADGui.runCommand(GROUP, index)
    settle(800)
    check("%s: the view went %s" % (how, how), out_ok(widget_of(b)),
          (widget_of(b).isWindow(), widget_of(b).isFullScreen()))
    mw().setActiveWindow(view_of(b))
    settle(300)
    FreeCADGui.runCommand(GROUP, DOCKED)
    settle(800)
    sub = window_of(b)
    check("%s, then docked: it is a document window again" % how,
          sub is not None and not widget_of(b).isWindow())
    check("%s, then docked: its window is maximized, and active" % how,
          maximized(sub) and area().activeSubWindow() is sub,
          (state(sub), area().activeSubWindow() is sub))
    mw().setActiveWindow(view_of(a))
    settle(400)
    check("%s, then docked: the other document made active, its window is maximized" % how,
          maximized(window_of(a)), state(window_of(a)))


def tiled():
    a, b = DOCS
    area().tileSubWindows()
    settle(400)
    mw().setActiveWindow(view_of(b))
    settle(300)
    check("tiled: before, no window is maximized",
          not maximized(window_of(a)) and not maximized(window_of(b)),
          (state(window_of(a)), state(window_of(b))))
    FreeCADGui.runCommand(GROUP, FULL_SCREEN)
    settle(800)
    check("tiled: the view went full screen", widget_of(b).isFullScreen())
    mw().setActiveWindow(view_of(b))
    settle(300)
    FreeCADGui.runCommand(GROUP, DOCKED)
    settle(800)
    sub = window_of(b)
    check("tiled, full screen, then docked: its window is a document window, not maximized",
          sub is not None and not widget_of(b).isWindow() and not maximized(sub), state(sub))
    check("tiled, full screen, then docked: the other one is not maximized either",
          not maximized(window_of(a)), state(window_of(a)))


def run():
    try:
        mw().showNormal()
        mw().resize(1400, 900)
        settle(300)
        for name in DOCS:
            d = FreeCAD.newDocument(name)
            d.addObject("Part::Box", "Box")
            d.recompute()
            FreeCADGui.SendMsgToActiveView("ViewFit")
            settle(500)
        round_trip("undocked", UNDOCKED, lambda w: w.isWindow() and not w.isFullScreen())
        round_trip("full screen", FULL_SCREEN, lambda w: w.isFullScreen())
        tiled()
    except Exception:
        note("ABORT: " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments().keys()):
            try:
                FreeCAD.closeDocument(name)
            except Exception:
                pass
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(1500, run)
