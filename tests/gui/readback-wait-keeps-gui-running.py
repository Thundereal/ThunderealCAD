"""A picture's wait for the graphics card keeps the application running.

Register 800. A picture taken with saveImage waited for its pixels inside
bgfx's frame boundary, a blocking map of the copy with nothing else running:
a whole GPU frame, 0.4 to 0.55 s on an Intel iGPU, for every picture. Its
frame now only asks for them, and the picture's own event loop
(View3DInventorViewer::pumpFrameDump), outside any paint, polls for them
(bgfx::pollReadbacks) with the application's events running between polls.
No event runs inside a frame: run there, a resize or a repaint lost the
frame's picture, and on a Mac a loop's quit was lost and the application
hung.

The GPU is made that slow on any machine: FC_BGFX_READBACK_LATENCY_MS holds
every read that long after its copy (the row's environment, 400 ms).

Claims:
  - each picture is done within its read's latency and PICTURE_SLACK_MS, with
    nothing else drawing to push its reads to the GPU;
  - while saveImage waits for its pixels, a 10 ms timer keeps firing: no
    gap between its ticks reaches 100 ms, and a timer due 100 ms into the
    picture runs before the read's 400 ms are over;
  - the pictures are the view's: the box's colour in them, and each the
    same as the first;
  - in the middle of a picture's wait, a timer that redraws another 3D view
    has it paint while the picture waits; one that makes the view pictured
    narrower has it paint at its new size while the picture waits, and the
    picture is the frame captured, as before the resize; one that closes
    the view pictured, or its document, leaves the application running.

GT_READBACK_CEILING=1 (the row's environment with a 2600 ms latency): a
read slower than the 2 s the wait polls for is waited for as before, the
picture is still the view's, and the Report view says so once.

The claims are the same on every route. The route is the one the renderer
reports (its first composite's line, as readback-share.py reads it), noted:
on the copy route -- the default on an Intel GPU, whose GL shares nothing
with Direct3D 11 -- the picture's frame used to wait in the paint for its
own copy to the screen, and these rows allowed it one read's latency more;
that copy now lands outside the paint too (register 800).
"""
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

try:
    from PySide6.QtOpenGLWidgets import QOpenGLWidget
except ImportError:
    from PySide2.QtWidgets import QOpenGLWidget

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
LATENCY = int(os.environ.get("FC_BGFX_READBACK_LATENCY_MS") or 0)
CEILING = os.environ.get("GT_READBACK_CEILING") == "1"
# A tick at least every 10 ms while the events run; the picture's own work
# around the wait -- the dump written and read back, the PNG encoded at
# the view's size -- measured 20 to 45 ms here. Blocked, the gap is the
# read's whole latency.
GAP_BOUND_MS = 100
# A picture is done within its read's latency and this: the frame drawn, the
# picture written and read back (20 to 45 ms here), an iGPU's frame work
PICTURE_SLACK_MS = 300
# Before 800, on the copy route, three reads were waited for in turn: 1236
# to 1243 ms
WARNING = "took more than 2 seconds to finish a picture of the 3D view"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def in_wait(name, cond, detail=""):
    """A claim about what runs while the picture's own pixels are on their way,
    on every route"""
    return check(name, cond, detail)


def settle(ms):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def log_text():
    """The console as the run wrote it: FreeCAD.log on Windows, whose GUI
    has no console to print to, run.log elsewhere"""
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def paint_wait_ms():
    """the 3D views' paints' time before drawing, in all (getPaintWaitMs): the
    window system's pacing of the swap, which a monitor asleep stretches"""
    try:
        return FreeCADGui.ActiveDocument.ActiveView.getPaintWaitMs()
    except Exception:
        return None


class Ticks:
    """A 10 ms timer's ticks, each with the paints' wait before drawing so far.
    A gap is claimed less that wait: with the monitor asleep the hidden
    desktop paces a paint's swap 100 to 250 ms before it draws anything, and
    a claim passed or failed by whether the monitor slept (register 800). The
    wait taken out is noted (INFO) beside the claims."""

    def __init__(self):
        self.times = []
        self.timer = QtCore.QTimer()
        self.timer.setInterval(10)
        self.timer.timeout.connect(self.tick)
        self.timer.start()
        self.paced = 0.0

    def tick(self):
        self.times.append((time.perf_counter(), paint_wait_ms()))

    def longest_gap(self, t0, t1):
        """the longest gap from t0 to t1 between ticks, less the paints' wait
        within it (s); the wait taken out of the longest raw gap is kept"""
        ts = [(t0, None)] + [x for x in self.times if t0 <= x[0] <= t1] + [(t1, None)]
        best, raw_best, paced = 0.0, 0.0, 0.0
        for (a, wa), (b, wb) in zip(ts, ts[1:]):
            wait = (wb - wa) / 1000.0 if wa is not None and wb is not None else 0.0
            gap = (b - a) - max(0.0, wait)
            if gap > best:
                best = gap
            if b - a > raw_best:
                raw_best, paced = b - a, max(0.0, wait)
        self.paced = paced
        return best


class PaintCount(QtCore.QObject):
    """Paint events reaching the widget it filters"""

    def __init__(self):
        super().__init__()
        self.count = 0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
        return False


def gl_widget(mdi):
    for w in mdi.findChildren(QOpenGLWidget):
        return w
    return None


def a_box(name):
    doc = FreeCAD.newDocument(name)
    box = doc.addObject("Part::Box", "Box")
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    box.ViewObject.ShapeColor = (0.9, 0.1, 0.1)
    view = FreeCADGui.getDocument(name).ActiveView
    view.viewIsometric()
    view.fitAll()
    return doc, view


def red_share(path):
    """How much of the picture is the box's red"""
    img = QtGui.QImage(path)
    if img.isNull():
        return -1.0
    red = 0
    total = 0
    for y in range(0, img.height(), 4):
        for x in range(0, img.width(), 4):
            c = QtGui.QColor(img.pixel(x, y))
            total += 1
            if c.red() > 150 and c.green() < 90 and c.blue() < 90:
                red += 1
    return red / float(total)


def same_picture(a, b):
    ia, ib = QtGui.QImage(a), QtGui.QImage(b)
    return not ia.isNull() and ia == ib


def picture(view, path, ticks):
    """saveImage at the view's own size, timed; (ok, ms, longest gap ms)"""
    t0 = time.perf_counter()
    try:
        view.saveImage(path, 0, 0, "Current")
        ok = True
    except Exception as e:
        ok = False
        note("INFO saveImage raised: %s" % e)
    t1 = time.perf_counter()
    gap = 1000 * ticks.longest_gap(t0, t1)
    if ticks.paced > 0.02:
        note("INFO %.0f ms of a gap was paints waiting for the swap, taken out"
             % (1000 * ticks.paced))
    return ok, 1000 * (t1 - t0), gap


def during(view, path, ticks, action, at_ms=100, after=None):
    """A picture with \\a action run by a timer \\a at_ms into it; returns
    (picture's result, when the action ran in ms from the start, or None, and
    what \\a after() says the moment the picture is back, if given)"""
    ran = []
    t0 = time.perf_counter()

    def fire():
        ran.append(1000 * (time.perf_counter() - t0))
        action()

    QtCore.QTimer.singleShot(at_ms, fire)
    result = picture(view, path, ticks)
    said = after() if after else None
    settle(300)
    return result, (ran[0] if ran else None), said


def run():
    note("INFO read latency %d ms" % LATENCY)
    if not check("the reads are held back for the row (FC_BGFX_READBACK_LATENCY_MS)",
                 LATENCY >= 300, "%d ms" % LATENCY):
        return
    ticks = Ticks()
    doc, view = a_box("WaitA")
    settle(1500)
    said = re.findall(r"render readback composite: (.*)", log_text())
    note("INFO the route, as the renderer reports it: %s"
         % (said[0].strip() if said else "(no route line: the frame is not read back)"))
    first = os.path.join(OUT, "first.png")

    if CEILING:
        for k in range(2):
            ok, ms, gap = picture(view, os.path.join(OUT, "slow%d.png" % k), ticks)
            check("a read slower than the wait polls for still gives the picture (%d)" % k,
                  ok and red_share(os.path.join(OUT, "slow%d.png" % k)) > 0.02,
                  "%.0f ms" % ms)
        settle(500)
        n = log_text().count(WARNING)
        check("the Report view says once that the picture took that long", n == 1,
              "%d times" % n)
        FreeCAD.closeDocument(doc.Name)
        return

    # The view's first picture builds what every picture after it reuses
    # -- the capture's targets, the image writer -- on the CPU, which is
    # not the wait this is about: its gap is told, not claimed
    ok, ms, gap = picture(view, os.path.join(OUT, "warm.png"), ticks)
    note("INFO the view's first picture: longest gap %.0f ms, %.0f ms in all" % (gap, ms))
    for k in range(3):
        path = first if k == 0 else os.path.join(OUT, "again%d.png" % k)
        ok, ms, gap = picture(view, path, ticks)
        check("picture %d: the timer kept firing while it waited for its pixels" % k,
              ok and gap < GAP_BOUND_MS,
              "longest gap %.0f ms (bound %d), the picture %.0f ms" % (gap, GAP_BOUND_MS, ms))
        # nothing else draws meanwhile: the picture's own reads are flushed to
        # the GPU by its own polls, and land (register 800: a poll flushes once
        # for the reads queued since, not on every poll)
        check("picture %d: done within the read's latency and %d ms, nothing else drawing"
              % (k, PICTURE_SLACK_MS), ok and ms < LATENCY + PICTURE_SLACK_MS,
              "%.0f ms for a %d ms read" % (ms, LATENCY))
        share = red_share(path)
        check("picture %d is the view's: the box is in it" % k, share > 0.02,
              "%.1f%% of it the box's red" % (100 * share))
        if k:
            check("picture %d is the same as the first" % k, same_picture(first, path))

    # In the middle of a wait: another view redrawn
    other, other_view = a_box("WaitB")
    FreeCADGui.runCommand("Std_TileWindows")
    settle(1500)
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    area.setActiveSubWindow(
        [w for w in area.subWindowList() if doc.Name in w.windowTitle()][0])
    FreeCADGui.setActiveDocument(doc.Name)
    view = FreeCADGui.getDocument(doc.Name).ActiveView
    settle(500)
    mdi_b = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow)
             if other.Name in w.windowTitle()]
    gl_b = gl_widget(mdi_b[0]) if mdi_b else None
    if not check("a second 3D view, shown beside the first", gl_b is not None):
        return
    counter = PaintCount()
    gl_b.installEventFilter(counter)
    marks = {}

    def redraw_other():
        marks["at"] = counter.count
        gl_b.update()

    (ok, ms, gap), at, painted = during(view, os.path.join(OUT, "other.png"), ticks,
                                        redraw_other, after=lambda: counter.count)
    in_wait("another view redrawn in the middle of the wait: the timer ran inside it",
          at is not None and at < LATENCY, "at %s ms of a %d ms read" % (at, LATENCY))
    in_wait("... and the other view painted while the picture waited",
          "at" in marks and painted is not None and painted > marks["at"],
          "%s paints" % (None if "at" not in marks else painted - marks["at"]))
    in_wait("... its paint not held up by the picture's read: the timer kept firing",
          gap < GAP_BOUND_MS, "longest gap %.0f ms (bound %d)" % (gap, GAP_BOUND_MS))
    check("the picture is still the view's",
          ok and red_share(os.path.join(OUT, "other.png")) > 0.02)
    before = counter.count
    gl_b.update()
    settle(500)
    check("the other view draws once the wait is over", counter.count > before,
          "%d paints" % (counter.count - before))

    # the view being pictured, made narrower in the middle of the wait: it paints at
    # its new size, and the picture is the frame that was captured, at the old size
    gl_a = gl_widget([w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow)
                      if doc.Name in w.windowTitle()][0])
    sub_a = [w for w in area.subWindowList() if w.isAncestorOf(gl_a)][0]
    ref = os.path.join(OUT, "tiled.png")
    picture(view, ref, ticks)
    settle(300)
    was = sub_a.size()
    own = PaintCount()
    gl_a.installEventFilter(own)
    marks = {}

    def narrower():
        marks["at"] = own.count
        sub_a.resize(was.width() - 80, was.height())

    (ok, ms, gap), at, painted = during(view, os.path.join(OUT, "self.png"), ticks, narrower,
                                        after=lambda: (own.count, gl_a.width()))
    in_wait("the pictured view made narrower in the middle of the wait: the timer ran inside it",
          at is not None and at < LATENCY, "at %s ms" % at)
    in_wait("... it painted at its new size while the picture waited",
          "at" in marks and painted is not None and painted[0] > marks["at"]
          and painted[1] < was.width() - 40,
          "%s paints, %s wide" % (None if "at" not in marks else painted[0] - marks["at"],
                                  painted and painted[1]))
    check("... and the picture is the frame captured, as it was before the resize",
          ok and same_picture(ref, os.path.join(OUT, "self.png")))
    in_wait("... its paints not held up by the picture's read: the timer kept firing",
          gap < GAP_BOUND_MS, "longest gap %.0f ms (bound %d)" % (gap, GAP_BOUND_MS))
    gl_a.removeEventFilter(own)
    sub_a.resize(was)
    settle(500)

    # the view being pictured, closed -- its document keeps a second view,
    # so closing this one asks nothing
    sub_a = [w for w in area.subWindowList() if w.isAncestorOf(gl_a)][0]
    area.setActiveSubWindow(sub_a)
    settle(500)
    FreeCADGui.runCommand("Std_ViewCreate")
    settle(1000)
    gdoc = FreeCADGui.getDocument(doc.Name)
    if not check("the document has a second view",
                 len(gdoc.mdiViewsOfType("Gui::View3DInventor")) == 2,
                 [w.windowTitle() for w in area.subWindowList()]):
        return
    area.setActiveSubWindow(sub_a)
    settle(500)
    view = FreeCADGui.getDocument(doc.Name).ActiveView
    mdi_a = [w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QWidget)
             if w.metaObject().className() == "Gui::View3DInventor" and w.isAncestorOf(gl_a)][0]
    (ok, ms, gap), at, _ = during(view, os.path.join(OUT, "closed.png"), ticks, mdi_a.close)
    settle(500)
    in_wait("the pictured view closed in the middle of the wait: the timer ran inside it",
          at is not None and at < LATENCY, "at %s ms" % at)
    left = len(gdoc.mdiViewsOfType("Gui::View3DInventor"))
    check("the application runs on, the view gone and the document's other view left",
          left == 1, "%d views of it, the picture %s" % (left, "taken" if ok else "not taken"))
    FreeCAD.closeDocument(doc.Name)
    settle(500)

    # its document closed
    doc, view = a_box("WaitC")
    settle(1500)
    name = doc.Name
    (ok, ms, gap), at, _ = during(view, os.path.join(OUT, "doc.png"), ticks,
                               lambda: FreeCAD.closeDocument(name))
    settle(500)
    in_wait("the pictured view's document closed in the middle of the wait: the timer ran "
            "inside it",
          at is not None and at < LATENCY, "at %s ms" % at)
    check("the application runs on, the document gone", name not in FreeCAD.listDocuments())

    # and a picture after all that
    doc, view = a_box("WaitD")
    settle(1500)
    ok, ms, gap = picture(view, os.path.join(OUT, "after.png"), ticks)
    check("a picture after them is the view's, taken without a gap",
          ok and gap < GAP_BOUND_MS and red_share(os.path.join(OUT, "after.png")) > 0.02,
          "longest gap %.0f ms" % gap)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    # closed here, unasked: a modified document would hold the close of
    # the main window on its question
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
