"""The docked task view's automatic width is never kept as the user's (771).

Register 771 widens a Combo View the user never dragged to what the idle
command boxes need. That width was handed to an overlay as the user's and
saved there (an idle panel over 270 px of the 3D view, for a box asking 113),
and at the next start nothing told a widened dock from a dragged one: a dock
dragged to 180 was widened again. As ruled (notes, 2026-12-22): an automatic
width is never saved or handed over as the user's; one the user dragged is.

A restart needs programs of its own: this one starts the sessions below one
after another, each running this same script with its steps in the
environment (GT_WIDTH_STEPS), the sessions of one case in one home. Each
writes the widths it saw.

Claims:
  - never dragged: the dock is at its idle need, wider than a fresh one; the
    overlay is not that wide, but as the dock was before; docked again and
    overlaid again the same; after a restart docked and one overlaid, the same;
  - dragged narrower than the idle need: the overlay takes the dragged width
    and it is the one saved; docked again, and after a restart, docked and
    overlaid, still the dragged width;
  - dragged wider while a task panel holds the dock at its need: after the
    panel, overlaid, and after a restart, the dragged width. The panel is one
    made here with a least width of its own: a sketch's asks for less than the
    idle boxes since register 1116.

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

STEPS = os.environ.get("GT_WIDTH_STEPS", "")
OVERLAY = "User parameter:BaseApp/MainWindow/DockWindows/OverlayRight"


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def combo_dock():
    for d in mw().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.objectName() == "Combo View":
            return d
    return None


def overlay_of(d):
    w = d
    while w is not None and cls(w) != "Gui::OverlayTabWidget":
        w = w.parentWidget()
    return w


# --- a session: its steps, each noting what it saw


def drag_edge(dx):
    """The dock's edge toward the 3D view dragged by dx away from the dock, as
    the mouse does it (task-box-fits-fresh-width.py)"""
    w = mw()
    dock = combo_dock()
    ext = w.style().pixelMetric(QtWidgets.QStyle.PM_DockWidgetSeparatorExtent, None, w)
    g = dock.geometry()
    if w.dockWidgetArea(dock) == QtCore.Qt.LeftDockWidgetArea:
        start = QtCore.QPoint(g.right() + max(ext, 2) // 2 + 1, g.center().y())
        dx = -dx
    else:
        start = QtCore.QPoint(g.left() - max(ext, 2) // 2 - 1, g.center().y())

    def send(kind, pos, buttons):
        ev = QtGui.QMouseEvent(kind, QtCore.QPointF(pos), QtCore.QPointF(w.mapToGlobal(pos)),
                               QtCore.Qt.LeftButton, buttons, QtCore.Qt.NoModifier)
        QtWidgets.QApplication.sendEvent(w, ev)

    send(QtCore.QEvent.MouseMove, start, QtCore.Qt.NoButton)
    settle(0.1)
    send(QtCore.QEvent.MouseButtonPress, start, QtCore.Qt.LeftButton)
    for i in range(1, 11):
        send(QtCore.QEvent.MouseMove, start + QtCore.QPoint(-dx * i // 10, 0),
             QtCore.Qt.LeftButton)
        settle(0.03)
    send(QtCore.QEvent.MouseButtonRelease, start + QtCore.QPoint(-dx, 0), QtCore.Qt.NoButton)
    settle(1.5)


class Panel:
    """A task panel that asks for `width` px, whatever the texts of real ones take"""

    def __init__(self, width):
        self.form = QtWidgets.QWidget()
        self.form.setWindowTitle("Made for this row")
        self.form.setMinimumSize(width, 100)


def session():
    seen = {}
    out = os.environ["GT_WIDTH_OUT"]

    def see(name):
        d = combo_dock()
        hold = overlay_of(d)
        seen[name] = {
            "overlaid": hold is not None,
            "width": (hold or d).width(),
            "fresh": d.minimumSizeHint().width(),
            "stored": FreeCAD.ParamGet(OVERLAY).GetInt("Width", 0),
            "window": mw().width(),
        }

    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        # One size for every session: the idle need is held to a quarter of the
        # window and an overlay to a third, and a first start's window may be
        # small (macOS: 640 px, 1120 at the second start)
        mw().showNormal()
        mw().resize(1500, 800)
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(2)
        FreeCAD.newDocument("WidthKept")
        settle(2.5)
        see("start")
        for step in STEPS.split(","):
            if step == "toggle":
                FreeCADGui.runCommand("Std_DockOverlayAll")
                settle(2.5)
            elif step.startswith("drag="):
                drag_edge(int(step[5:]) - combo_dock().width())
            elif step.startswith("widen="):
                drag_edge(int(step[6:]))
            elif step == "panel":
                FreeCADGui.Control.showDialog(Panel(combo_dock().width() + 30))
                settle(2.5)
            elif step == "end":
                FreeCADGui.Control.closeDialog()
                settle(2.5)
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
        env.update(GT_WIDTH_STEPS=steps, GT_WIDTH_OUT=out, FREECAD_USER_HOME=home)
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

    def holds(what, seen, name, overlaid, width):
        s = seen[name]
        check(what, s["overlaid"] == overlaid and abs(s["width"] - width) <= 4,
              "%s %d, expected %s %d" % ("overlaid" if s["overlaid"] else "docked", s["width"],
                                         "overlaid" if overlaid else "docked", width))

    def never_dragged():
        a = run("fresh", 1, "toggle,see=over,toggle,see=docked,toggle,see=over2,toggle")
        if not a:
            return
        idle, fresh = a["start"]["width"], a["start"]["fresh"]
        check("never dragged: docked, the idle need holds the dock wider than a fresh one",
              not a["start"]["overlaid"] and idle > fresh + 8, (idle, fresh))
        holds("never dragged: the overlay is as wide as the dock was before", a, "over", True,
              fresh)
        holds("never dragged: docked again, the idle need", a, "docked", False, idle)
        holds("never dragged: overlaid again, the same", a, "over2", True, fresh)
        b = run("fresh", 2, "toggle,see=over")
        if not b:
            return
        holds("never dragged, restarted docked: the idle need", b, "start", False, idle)
        holds("never dragged, restarted docked, then overlaid: as before the restart", b, "over",
              True, fresh)
        c = run("fresh", 3, "toggle,see=docked")
        if c:
            holds("never dragged, restarted overlaid: the overlay as it was", c, "start", True,
                  fresh)
            holds("never dragged, restarted overlaid, then docked: the idle need", c, "docked",
                  False, idle)

    def dragged_idle():
        a = run("dragged", 1, "drag=200,see=dragged,toggle,see=over,toggle,see=docked")
        if not a:
            return
        w = a["dragged"]["width"]
        check("dragged: narrower than the idle need, wider than a fresh dock",
              a["start"]["fresh"] + 8 < w < a["start"]["width"] - 8,
              (w, a["start"]["fresh"], a["start"]["width"]))
        holds("dragged: the overlay takes the user's width", a, "over", True, w)
        check("dragged: and it is the width saved", abs(a["over"]["stored"] - w) <= 4,
              (a["over"]["stored"], w))
        holds("dragged: docked again, the user's width", a, "docked", False, w)
        b = run("dragged", 2, "toggle,see=over")
        if b:
            holds("dragged, restarted docked: the user's width", b, "start", False, w)
            holds("dragged, restarted docked, then overlaid: the user's width", b, "over", True,
                  w)

    def dragged_with_a_panel():
        a = run("panel", 1, "panel,see=panel,widen=40,see=dragged,end,see=after,toggle,see=over,"
                            "toggle")
        if not a:
            return
        w = a["dragged"]["width"]
        check("dragged with a panel: its need held the dock, and the drag widened it",
              a["panel"]["width"] > a["start"]["width"] + 8 and w > a["panel"]["width"] + 20,
              (a["start"]["width"], a["panel"]["width"], w))
        holds("dragged with a panel: after it, the user's width", a, "after", False, w)
        holds("dragged with a panel: the overlay takes the user's width", a, "over", True, w)
        b = run("panel", 2, "toggle,see=over")
        if b:
            holds("dragged with a panel, restarted: the user's width", b, "start", False, w)
            holds("dragged with a panel, restarted, then overlaid: the user's width", b, "over",
                  True, w)

    try:
        never_dragged()
        dragged_idle()
        dragged_with_a_panel()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, session if STEPS else parent)
