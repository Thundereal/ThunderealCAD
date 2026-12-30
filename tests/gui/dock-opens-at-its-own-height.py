"""A dock opened for the first time is as high as it asks to be (942).

The transaction panel, opened for the first time in a new profile, got its
least height, its list three rows of a 1024 px window instead of eight. Qt's
main window gives a dock area what its docks ask only until a layout is
restored or a width set in it; the task view sets the Combo View's in a new
profile (771), and a profile with a saved layout was so already.

Several starts are needed: this script starts the sessions below one after
another, each running this same script with its steps in the environment
(GT_DOCK_STEPS), the sessions of one case in one home. Each writes the heights
it saw.

Claims, for the transaction panel in the bottom dock area:
  - a new profile: it opens at the height it asks for;
  - a profile with a saved layout that never had it open: the same;
  - dragged lower, then closed and opened again, and after a restart: the
    user's height;
  - opened in an area the user dragged higher than the panel asks for: that
    height stays, the two as tabs and side by side; side by side in a lower
    area, the area is as high as the panel asks. Where the panel beside the
    other dock is not 1.6 times as wide as high its panes are stacked and it
    asks for more than the dragged height (a 1280 px screen): then the area
    is as high as it asks or half of what it shares with the view, and never
    lower than the user's height;
  - a low window: the 3D view keeps at least half of what the two share, or
    the panel has its least height;
  - one opened in an overlay, not docked, leaves the dock areas alone.

Run through scripts/gui-test.cmd (Windows, hidden desktop) or
scripts/gui-test.sh (xvfb).
"""
import json
import os
import shutil
import subprocess
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

STEPS = os.environ.get("GT_DOCK_STEPS", "")
Qt = QtCore.Qt


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def dock(of):
    for d in mw().findChildren(QtWidgets.QDockWidget):
        if d.objectName() == of or (d.widget() is not None and cls(d.widget()) == of):
            return d
    return None


def log_dock():
    return dock("Gui::DockWnd::TransactionLogView")


def bottom_docks():
    """The docks seen in the bottom area: of those sharing a place, the one in front"""
    return [d for d in mw().findChildren(QtWidgets.QDockWidget)
            if (d.parentWidget() is mw() and d.isVisible() and not d.isFloating()
                and mw().dockWidgetArea(d) == Qt.BottomDockWidgetArea and d.x() >= 0)]


def bottom_dock():
    return next(iter(bottom_docks()), None)


# --- a session: its steps, each noting what it saw


def drag_bottom_to(height):
    """The bottom area's upper edge dragged, as the mouse does it"""
    w = mw()
    d = bottom_dock()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = d.geometry()
    start = QtCore.QPoint(g.center().x(), g.top() - max(ext, 2) // 2 - 1)
    dy = g.height() - height

    def send(kind, pos, buttons):
        QtWidgets.QApplication.sendEvent(w, QtGui.QMouseEvent(
            kind, QtCore.QPointF(pos), QtCore.QPointF(w.mapToGlobal(pos)),
            Qt.LeftButton, buttons, Qt.NoModifier))

    send(QtCore.QEvent.MouseMove, start, Qt.NoButton)
    settle(0.1)
    send(QtCore.QEvent.MouseButtonPress, start, Qt.LeftButton)
    for i in range(1, 11):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(0, dy * i // 10), Qt.LeftButton)
        settle(0.03)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(0, dy), Qt.NoButton)
    settle(1.0)


def session():
    seen = {}
    out = os.environ["GT_DOCK_OUT"]

    def see(name):
        d, low = log_dock(), bottom_dock()
        seen[name] = {
            "open": d.isVisible(),
            "docked": d.parentWidget() is mw(),
            "height": d.height(),
            "width": d.width(),
            "asks": d.sizeHint().height(),
            "least": d.minimumSizeHint().height(),
            "area": low.height() if low else 0,
            "others": [o.height() for o in bottom_docks() if o is not d],
            "centre": mw().centralWidget().height(),
            "window": mw().height(),
        }

    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        FreeCAD.newDocument("DockHeight")
        settle(2)
        for step in STEPS.split(","):
            if step == "open":
                log_dock().toggleViewAction().trigger()
                log_dock().raise_()
                settle(1.5)
            elif step == "close":
                log_dock().toggleViewAction().trigger()
                settle(1)
            elif step == "beside":
                # the panel's place beside the area's other docks, not on them
                # (held meanwhile: taken off the window, it is its wrapper's)
                panel = log_dock()
                mw().removeDockWidget(panel)
                mw().addDockWidget(Qt.BottomDockWidgetArea, panel, Qt.Horizontal)
                panel.hide()
                settle(1)
            elif step == "overlay":
                FreeCADGui.runCommand("Std_DockOverlayAll")
                settle(2.5)
            elif step.startswith("window="):
                mw().resize(mw().width(), int(step[7:]))
                settle(1)
            elif step == "drag=lower":
                # halfway from the least height to the one it asks for, whatever they are
                d = log_dock()
                drag_bottom_to((d.sizeHint().height() + d.minimumSizeHint().height()) // 2)
            elif step.startswith("drag="):
                drag_bottom_to(int(step[5:]))
            elif step.startswith("see="):
                see(step[4:])
    except Exception:
        seen["error"] = traceback.format_exc()
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(seen, f)
        QtCore.QTimer.singleShot(300, mw().close)


# --- the row: the sessions one after another, and what they saw


def parent():
    from freecad import hiddenprocess
    OUT = os.environ["GT_OUT"]
    RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

    def note(msg):
        with open(RESULT, "a", encoding="utf-8") as f:
            f.write(str(msg) + "\n")
            f.flush()

    def check(name, cond, detail=""):
        note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
        return cond

    def run(case, number, steps):
        home = os.path.join(OUT, "home-" + case)
        if number == 1:
            shutil.rmtree(home, ignore_errors=True)
            os.makedirs(home)
            # this run's own starting configuration, a made home's
            mine = FreeCAD.ConfigGet("UserParameter")
            if mine and os.path.isfile(mine):
                shutil.copyfile(mine, os.path.join(home, "user.cfg"))
        out = os.path.join(OUT, "%s-%d.json" % (case, number))
        if os.path.exists(out):
            os.remove(out)
        env = dict(os.environ)
        env.update(GT_DOCK_STEPS=steps, GT_DOCK_OUT=out, FREECAD_USER_HOME=home)
        script = os.environ.get("GT_SCRIPT") or os.path.abspath(__file__)
        prog = hiddenprocess.Popen(
            [QtCore.QCoreApplication.applicationFilePath(),
             "--user-cfg", os.path.join(home, "user.cfg"),
             "--system-cfg", os.path.join(home, "system.cfg"), script],
            env=env, cwd=OUT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 100
        while time.monotonic() < end and prog.poll() is None:
            settle(0.3)
        ended = prog.poll() is not None
        if not ended:
            prog.kill()
        seen = {}
        if os.path.exists(out):
            with open(out, encoding="utf-8") as f:
                seen = json.load(f)
        ok = check("%s, session %d: it ran and ended" % (case, number),
                   ended and seen and "error" not in seen,
                   seen.get("error", "").replace("\n", " | ") or prog.returncode)
        for name in seen:
            if name != "error":
                note("INFO %s, session %d, %s: %s" % (case, number, name, seen[name]))
        return seen if ok else None

    def asked(what, s):
        # What it asks, or half of what it shares with the view where it asks
        # for more: the view keeps half, as in a low window. A Mac's window is
        # 950 px high at most on a screen of 1080, and the panel asks 793
        # there: no window has room for that twice
        half = (s["centre"] + s["height"]) // 2
        want = min(s["asks"], half)
        note("INFO %s: asks %d, half of what it shares with the view %d" % (
            what, s["asks"], half))
        check("%s: precondition, docked, more to have than its least height" % what,
              s["open"] and s["docked"] and want > s["least"] + 20, s)
        check("%s: as high as it asks to be, or half where it asks for more" % what,
              abs(s["height"] - want) <= 4, (s["height"], want, s["asks"], s["least"]))

    def new_profile():
        a = run("new", 1, "see=start,open,see=open,drag=lower,see=dragged,close,open,see=again")
        if not a:
            return
        check("a new profile: precondition, closed at the start", not a["start"]["open"])
        asked("a new profile", a["open"])
        low = a["dragged"]["height"]
        check("dragged lower: precondition, lower than it asks", low < a["open"]["asks"] - 20,
              (low, a["open"]["asks"]))
        check("dragged lower, closed and opened: the user's height",
              abs(a["again"]["height"] - low) <= 4, (low, a["again"]["height"]))
        b = run("new", 2, "see=start,close,open,see=again")
        if b:
            check("dragged lower, restarted: the user's height",
                  b["start"]["open"] and abs(b["start"]["height"] - low) <= 4,
                  (low, b["start"]["height"]))
            check("dragged lower, restarted, closed and opened: the user's height",
                  abs(b["again"]["height"] - low) <= 4, (low, b["again"]["height"]))

    def saved_layout():
        if not run("saved", 1, "see=start"):
            return
        b = run("saved", 2, "see=start,open,see=open")
        if b:
            check("a saved layout: precondition, closed at the start", not b["start"]["open"])
            asked("a saved layout that never had it open", b["open"])

    def higher():
        a = run("higher", 1, "drag=430,see=dragged,open,see=open")
        if not a:
            return
        high = a["dragged"]["area"]
        check("an area dragged higher: precondition, higher than the panel asks",
              high > a["open"]["asks"] + 10, (high, a["open"]["asks"]))
        # the two share the place, whose tab bar takes its own height of it
        check("an area dragged higher: the user's height stays",
              abs(a["open"]["centre"] - a["dragged"]["centre"]) <= 4,
              (a["dragged"], a["open"]))

    def beside():
        # at 400 the panel beside the other dock is side by side on a 1280 px
        # screen too (653 px wide there, 1.63 times the height): the user's
        # height stays, claimed on every system
        for case, steps in (("beside", ""), ("beside-high", "drag=430,"),
                            ("beside-400", "drag=400,")):
            a = run(case, 1, "beside,%ssee=start,open,see=open" % steps)
            if not a:
                continue
            s, area = a["open"], a["start"]["area"]
            check("%s: precondition, closed, then the two seen side by side" % case,
                  not a["start"]["open"] and s["docked"] and s["others"], (a["start"], s))
            if steps:
                # The panel has its panes stacked where it is not 1.6 times as
                # wide as high, and asks for more than twice as much as with
                # them side by side. Half the bottom area of a 1280 px screen
                # is such a place at 430 (744 asked there, 793 on a Mac, 358
                # side by side on a wide screen): the case claims by what the
                # panel asks as it stands
                half = (s["centre"] + s["height"]) // 2
                note("INFO %s: the panel, %dx%d, asks %d; the area was dragged to %d, half %d" % (
                    case, s["width"], s["height"], s["asks"], area, half))
                if area > s["asks"] + 10:
                    check("%s: higher than the panel asks, the user's height stays, for both"
                          % case,
                          abs(s["height"] - area) <= 4 and abs(s["others"][0] - area) <= 4,
                          (area, s["height"], s["others"]))
                else:
                    want = max(area, min(s["asks"], half))
                    check("%s: the panel asks for more: that or half, never lower than the "
                          "user's height, for both" % case,
                          abs(s["height"] - want) <= 4 and abs(s["others"][0] - want) <= 4,
                          (area, want, s["height"], s["others"]))
            else:
                asked(case, s)

    def low_window():
        # In the lower one less than half is left for the panel's least height, and it has
        # no more than that: its compare row had asked for two lines before it had a width,
        # and nobody took the second one's height back (register 1526)
        for case, high in (("low", 700), ("lower", 560)):
            a = run(case, 1, "window=%d,see=start,open,see=open" % high)
            if not a:
                return
            s = a["open"]
            half = (s["height"] + s["centre"]) // 2
            check("a %s window: precondition, the panel asks for more than half" % case,
                  s["asks"] > half, (s["asks"], half))
            check("a %s window: the view keeps half, or the panel has its least height" % case,
                  s["height"] <= max(half, s["least"]) + 4, s)

    def in_overlay():
        # overlaying all the docks opens the panel there
        a = run("overlay", 1, "see=start,overlay,see=over")
        if not a:
            return
        s, o = a["start"], a["over"]
        check("in an overlay: precondition, closed, then open there and not docked",
              not s["open"] and o["open"] and not o["docked"], (s, o))
        check("in an overlay: the view has the dock area's room",
              o["centre"] >= s["centre"] + s["area"] - 4, (s, o))

    try:
        new_profile()
        saved_layout()
        higher()
        beside()
        low_window()
        in_overlay()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, session if STEPS else parent)
