"""A picture's wait for the graphics card keeps the application running.

Register 800. A frame that has to wait for a read -- a picture taken with
saveImage, a frame nothing follows -- waited for it inside bgfx's frame
boundary, a blocking map of the copy with nothing else running: a whole GPU
frame, 0.4 to 0.55 s on an Intel iGPU, for every picture. It now polls for
the read (bgfx::pollReadbacks) with the application's events running
between polls, user input held back until after, and no other frame may
start meanwhile (Render::Renderer::frameBusy).

The GPU is made that slow on any machine: FC_BGFX_READBACK_LATENCY_MS holds
every read that long after its copy (the row's environment, 400 ms).

Claims:
  - while saveImage waits for its pixels, a 10 ms timer keeps firing: no
    gap between its ticks reaches 100 ms, and a timer due 100 ms into the
    picture runs before the read's 400 ms are over;
  - the pictures are the view's: the box's colour in them, and each the
    same as the first;
  - in the middle of a picture's wait, a timer that redraws another 3D
    view, redraws the view being pictured, closes that view, or closes its
    document leaves the application running, and the other view draws
    once the wait is over.

GT_READBACK_CEILING=1 (the row's environment with a 2600 ms latency): a
read slower than the 2 s the wait polls for is waited for as before, the
picture is still the view's, and the Report view says so once.
"""
import os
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
WARNING = "took more than 2 seconds to finish a picture of the 3D view"


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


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


class Ticks:
    """A 10 ms timer's ticks"""

    def __init__(self):
        self.times = []
        self.timer = QtCore.QTimer()
        self.timer.setInterval(10)
        self.timer.timeout.connect(lambda: self.times.append(time.perf_counter()))
        self.timer.start()

    def longest_gap(self, t0, t1):
        ts = [t0] + [t for t in self.times if t0 <= t <= t1] + [t1]
        return max(b - a for a, b in zip(ts, ts[1:]))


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
    return ok, 1000 * (t1 - t0), 1000 * ticks.longest_gap(t0, t1)


def during(view, path, ticks, action, at_ms=100):
    """A picture with \\a action run by a timer \\a at_ms into it; returns
    (picture's result, when the action ran in ms from the start, or None)"""
    ran = []
    t0 = time.perf_counter()

    def fire():
        ran.append(1000 * (time.perf_counter() - t0))
        action()

    QtCore.QTimer.singleShot(at_ms, fire)
    result = picture(view, path, ticks)
    settle(300)
    return result, (ran[0] if ran else None)


def run():
    note("INFO read latency %d ms" % LATENCY)
    if not check("the reads are held back for the row (FC_BGFX_READBACK_LATENCY_MS)",
                 LATENCY >= 300, "%d ms" % LATENCY):
        return
    ticks = Ticks()
    doc, view = a_box("WaitA")
    settle(1500)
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
    (ok, ms, gap), at = during(view, os.path.join(OUT, "other.png"), ticks, gl_b.update)
    check("another view redrawn in the middle of the wait: the timer ran inside it",
          at is not None and at < LATENCY, "at %s ms of a %d ms read" % (at, LATENCY))
    check("the picture is still the view's",
          ok and red_share(os.path.join(OUT, "other.png")) > 0.02)
    before = counter.count
    gl_b.update()
    settle(500)
    check("the other view draws once the wait is over", counter.count > before,
          "%d paints" % (counter.count - before))

    # the view being pictured, redrawn
    gl_a = gl_widget([w for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QMdiSubWindow)
                      if doc.Name in w.windowTitle()][0])
    (ok, ms, gap), at = during(view, os.path.join(OUT, "self.png"), ticks,
                               lambda: (gl_a.update(), view.redraw()))
    check("the pictured view redrawn in the middle of the wait: the timer ran inside it",
          at is not None and at < LATENCY, "at %s ms" % at)
    check("the picture is still the view's", ok and red_share(os.path.join(OUT, "self.png")) > 0.02)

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
    (ok, ms, gap), at = during(view, os.path.join(OUT, "closed.png"), ticks, mdi_a.close)
    settle(500)
    check("the pictured view closed in the middle of the wait: the timer ran inside it",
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
    (ok, ms, gap), at = during(view, os.path.join(OUT, "doc.png"), ticks,
                               lambda: FreeCAD.closeDocument(name))
    settle(500)
    check("the pictured view's document closed in the middle of the wait: the timer ran inside it",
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
