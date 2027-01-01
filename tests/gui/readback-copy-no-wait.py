"""On the copy route, a paint does not wait for the GPU's copy of its frame, and
the view catches up by itself (register 800).

A Direct3D 11 frame reaches the Qt view by being copied back to the CPU when
the view's GL cannot share it -- an Intel GL refuses WGL_NV_DX_interop2, so on
Intel this is the default route. A still frame used to wait inside the paint
until its copy was back: a whole GPU frame on a slow iGPU, with nothing else
running. Now the paint waits for it 10 ms at most (the bounded wait); where it is
not here by then the paint shows the newest copy that is back, and when the
frame's own lands, a paint that only presents it (present-only) catches the view
up, the application's events running in between.

The copy route is forced (FC_BGFX_READBACK_SHARE=0), and the GPU made as slow
as asked (FC_BGFX_READBACK_LATENCY_MS, LATENCY below). On a still, settled view,
one change at a time: the camera turned to three standard views, an edit of the
part, a colour for each of its faces (on Intel a 0.55 s stop, sampled in its
paint's wait for the copy), a selection and its clearing (the highlight), and
the axis cross shown and hidden (an overlay). A picture (saveImage) is not among
them: its frame waits for its copy as before. For each, READ_S long, the view's paints are timed -- from the
paint event to a zero-delay timer it posts, which runs once the paint is over --
and so is the event loop, by its longest gap between the ticks of a 5 ms timer.
A paint that waits for its copy is in both. Neither alone will do: what else a
change sets off outside any paint -- a selection's property view and tree,
150-250 ms on Windows -- is in the gap only, and Linux's event loop runs the
zero-delay timer late now and then (dell, Vulkan: a 607 ms "paint" in a window
whose longest gap was 5 ms), which is in the paint only. Both are taken less
the paints' wait for the swap before they draw (getPaintWaitMs): a monitor
asleep paces it 100-250 ms on the hidden desktop, which is not the code's.
Claims, for each:
  - the shorter of the two is less than GAP_SHARE of a copy's latency;
  - but for the camera's turns: what the view holds by itself once quiet -- no
    paint for longer than a copy takes, after READ_S --
    read out of its GL widget, no paint of the test's own -- is what it holds
    after four redraws: the copy that landed was presented, and it was this
    change's, not an older one. After a camera's turn the view is not claimed,
    only noted: the frame drawn for a turn is shaded as from the camera before
    it, on every route, the shared one too, and frames drawn after it shade it
    right -- a defect of its own, not this route's;
  - once quiet, no paint comes in the next two seconds.
Once, from the renderer's report (Render/DebugTiming): the route is the copy, no
frame waited longer for its copy than the bound (and a late sleep), and paints were taken
present-only.

With no latency asked for (the row GuiReadbackCopyNoWait_noknob), the GPU is
as fast as it is: the shorter of the two is under NOKNOB_PAINT_MS -- the
edit's first paint, which builds the part's meshes, noted only. A selection's
150-250 ms of work outside any paint does not trip it: its paints are short, and
the shorter is claimed. How many copies came within the bounded wait, so that
what is drawn is seen in the paint that draws it, is noted and not claimed: that
is the speed of the computer, its GPU and what else it does.

GT_EXPECT_WAIT=1 (the row with FC_BGFX_READBACK_POLL=0, which keeps the frame
waiting for its copy as before): the paint claim is turned round -- some change
has a paint as long as WAIT_SHARE of a copy's latency -- frames spin waiting,
and no paint is taken present-only. The view's picture is claimed the same.
"""
import ctypes
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import console_lines  # before the first view, whose route line it is to hear

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEW = "User parameter:BaseApp/Preferences/View"
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal"}.get(sys.platform,
                                                                    "bgfx - Vulkan")
LATENCY = int(os.environ.get("FC_BGFX_READBACK_LATENCY_MS", "0") or 0)
EXPECT_WAIT = os.environ.get("GT_EXPECT_WAIT") == "1"
# how long each change is watched; where every paint waits for its copy, long
# enough for the paints a change sets off one after another (an edit's refines)
READ_S = 1.5 + (3.0 * LATENCY / 1000.0 if EXPECT_WAIT else 0.0)
# ... and then, before the view is read, no paint for this long (ms): longer
# than a copy takes; given up after QUIET_MAX_S
QUIET_MS = LATENCY + 300
QUIET_MAX_S = 6.0
# no gap this long a share of a copy's latency: a paint that waits for its
# copy stops the loop for all of it, and more
GAP_SHARE = 0.75
# with no latency asked for, the longest paint allowed (ms): a paint's own
# work is under 20 ms on this box, against Intel's 0.3 s wait for a picture's
# copy. The first paint after an edit builds the part's new meshes, up to
# 270 ms here: with no latency to tell it from, that one is noted, not claimed
NOKNOB_PAINT_MS = 150
WAIT_SHARE = 0.9
# pixels (of every other row and column) told apart, of the whole view
SAME_SHARE = 0.002
ROUTE = re.compile(r"render readback composite: (.*)")
REPORT = re.compile(r"render readback composite \(ms/frame\):.*?wait ([0-9.]+) .*?"
                    r"-- (\d+) frames.*\| route (\w+)"
                    r" \| bounded wait: (\d+) came, after ([0-9.]+) ms at most, (\d+) late, "
                    r"(\d+) behind \| present-only (\d+) taken, (\d+) declined")
# the paint's wait for its copy at most (BGFXView::readbackAwaitMs), and what a sleep
# and the last question may add to it
WAIT_MS = 10.0
WAIT_MORE_MS = 5.0
# One wait may be longer: the wait sleeps half a millisecond at a time, and on Windows such
# a sleep ends after 8 to 10 ms now and then, or the graphics card's answer does. 19.7 and
# 22.7 ms were seen. Without a sleep the painting thread used 1 ms of the processor more for
# each paint, and had waits as long (register 1639)
WAIT_ONCE_MORE_MS = 15.0

FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEW).SetInt("RenderCache", 3)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 5)


def gl_widget():
    best = None
    for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and (best is None
                              or w.width() * w.height() > best.width() * best.height()):
            best = w
    return best


def held(tag):
    """What the view's GL widget holds for the screen, as it stands: read out of
    its framebuffer, no paint asked for (as readback-frame-mode.py)"""
    w = gl_widget()
    if os.name == "nt":
        gl = ctypes.windll.opengl32
    elif sys.platform == "darwin":
        gl = ctypes.CDLL("/System/Library/Frameworks/OpenGL.framework/OpenGL")
    else:
        gl = ctypes.CDLL("libGL.so.1")
    w.makeCurrent()
    resolved = None
    try:
        ctx = QtGui.QOpenGLContext.currentContext()
        dpr = w.devicePixelRatioF()
        pw, ph = int(w.width() * dpr), int(w.height() * dpr)
        buf = (ctypes.c_ubyte * (pw * ph * 4))()
        while gl.glGetError():
            pass
        resolved = QtOpenGL.QOpenGLFramebufferObject(pw, ph)
        extra = ctx.extraFunctions()
        extra.glBindFramebuffer(0x8CA8, w.defaultFramebufferObject())  # READ
        extra.glBindFramebuffer(0x8CA9, resolved.handle())  # DRAW
        extra.glBlitFramebuffer(0, 0, pw, ph, 0, 0, pw, ph, 0x4000, 0x2600)
        extra.glBindFramebuffer(0x8D40, resolved.handle())
        gl.glPixelStorei(0x0D05, 1)
        gl.glReadPixels(0, 0, pw, ph, 0x1908, 0x1401, buf)
        error = gl.glGetError()
        if error:
            note("NOTE reading the view: GL error 0x%x" % error)
        extra.glBindFramebuffer(0x8D40, w.defaultFramebufferObject())
    finally:
        resolved = None
        w.doneCurrent()
    img = QtGui.QImage(bytes(buf), pw, ph, pw * 4, QtGui.QImage.Format_RGBA8888)
    img = img.flipped(QtCore.Qt.Vertical) if hasattr(img, "flipped") else img.mirrored(False, True)
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def differing(a, b):
    """pixels told apart, of every other row and column, as a share"""
    if a.size() != b.size():
        return 1.0
    n = total = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            total += 1
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            if max(abs(((pa >> s) & 255) - ((pb >> s) & 255)) for s in (16, 8, 0)) > 12:
                n += 1
    return n / float(max(1, total))


def flush_stdio():
    try:
        libc = ctypes.CDLL("ucrtbase") if os.name == "nt" else ctypes.CDLL(None)
        libc.fflush(None)
    except Exception:
        pass


def log_text(name="run.log"):
    log = os.path.join(OUT, name)
    if not os.path.exists(log):
        return ""
    flush_stdio()
    with open(log, errors="replace", encoding="utf-8") as f:
        return f.read()


def reports():
    """the timing report's read-back lines, a dict each. One is printed by a frame at
    least a second after the last, so a frame is drawn after a second's wait first"""
    settle(1.2)
    gl_widget().update()
    settle(0.5)
    names = ("came", "most", "late", "behind", "taken", "declined")
    return [dict(zip(names, (float(v) for v in m.groups()[3:])), route=m.group(3),
                 spun=float(m.group(1)) * int(m.group(2)), frames=int(m.group(2)))
            for m in REPORT.finditer(log_text())]


def paint_wait_ms():
    """the 3D views' paints' time before drawing, in all (getPaintWaitMs): the
    window system's pacing of the swap, which a monitor asleep stretches to
    100-250 ms a paint on the hidden desktop -- taken out of what is claimed"""
    try:
        return FreeCADGui.ActiveDocument.ActiveView.getPaintWaitMs()
    except Exception:
        return 0.0


class Gaps(QtCore.QObject):
    """The longest stretch the event loop went without running a 5 ms timer,
    less the paints' wait for the swap within it"""

    def __init__(self):
        super().__init__()
        self.timer = QtCore.QTimer()
        self.timer.setInterval(5)
        self.timer.timeout.connect(self.tick)
        self.last = None
        self.longest = 0.0

    def tick(self):
        now, wait = time.monotonic(), paint_wait_ms()
        if self.last is not None:
            self.longest = max(self.longest, now - self.last - (wait - self.wait) / 1000.0)
        self.last, self.wait = now, wait

    def start(self):
        """from now: a paint that stops the loop before the first tick counts"""
        self.last, self.longest, self.wait = time.monotonic(), 0.0, paint_wait_ms()
        self.timer.start()

    def stop(self):
        self.timer.stop()
        return 1000.0 * self.longest


def quiet(view, paints, seconds=1.5, most=15.0):
    """settled: a complete frame, then no paint for a while"""
    start = time.monotonic()
    view.waitFrameComplete(20000)
    last, seen = time.monotonic(), paints.count
    while time.monotonic() - last < seconds and time.monotonic() - start < most:
        settle(0.1)
        if paints.count != seen:
            last, seen = time.monotonic(), paints.count


class Paints(QtCore.QObject):
    """the view's paints, counted, and the longest timed: from the paint event
    to a zero-delay timer posted with it, which runs once the paint is over"""

    def __init__(self):
        super().__init__()
        self.count = 0
        self.longest = 0.0

    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            self.count += 1
            t0, w0 = time.monotonic(), paint_wait_ms()
            QtCore.QTimer.singleShot(0, lambda: self.done(t0, w0))
        return False

    def done(self, t0, w0):
        """less the paint's wait for the swap"""
        self.longest = max(self.longest,
                           time.monotonic() - t0 - (paint_wait_ms() - w0) / 1000.0)


def run():
    try:
        if EXPECT_WAIT and not check("a copy's latency is set for the row "
                                     "(FC_BGFX_READBACK_LATENCY_MS)", LATENCY > 0, LATENCY):
            return
        bound = GAP_SHARE * LATENCY if LATENCY else NOKNOB_PAINT_MS
        note("INFO a copy's latency %d ms; the longest paint allowed %.0f ms" % (LATENCY, bound))
        FreeCAD.ParamGet(VIEW).SetBool("ShowNaviCube", False)
        FreeCAD.ParamGet(VIEW).SetBool("UseNavigationAnimations", False)
        FreeCAD.ParamGet(RENDER).SetBool("DebugTiming", True)
        doc = FreeCAD.newDocument("CopyNoWait")
        box = doc.addObject("Part::Box", "Box")
        cyl = doc.addObject("Part::Cylinder", "Cylinder")
        cyl.Radius, cyl.Height = 4, 18
        cyl.Placement.Base = FreeCAD.Vector(15, 5, 0)
        doc.recompute()
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1000, 800)
        view = FreeCADGui.getDocument(doc.Name).activeView()
        view.viewIsometric()
        view.fitAll()
        paints = Paints()
        gl_widget().installEventFilter(paints)
        quiet(view, paints)
        # the highlight's pipelines built before anything is timed: a first
        # selection built them, 0.4-0.6 s on Vulkan with a cold driver cache,
        # every run being a fresh home (dell, register 847)
        FreeCADGui.Selection.addSelection(doc.Name, box.Name)
        settle(0.5)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.setPreselection(box, "Face1")
        settle(0.5)
        FreeCADGui.Selection.clearPreselection()
        quiet(view, paints)

        # the route as the renderer reports it, the line its first composite
        # writes (as readback-share.py reads it): a log line, which is not in
        # what the program prints
        said = ROUTE.findall(console_lines.text())
        route = said[0].strip() if said else ""
        if not check("the renderer reports the copy route", "the copy" in route,
                     route or "(no route line)"):
            return
        gaps = Gaps()
        # the report's lines from here on: the frames before the view settled
        # are not the changes'
        settled_lines = len(reports())

        def turn(name):
            return lambda: getattr(view, name)()

        def edit():
            box.Length = box.Length.Value + 5
            doc.recompute()

        def colours():
            box.ViewObject.DiffuseColor = [(1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0),
                                           (1.0, 1.0, 0.0), (0.0, 1.0, 1.0), (1.0, 0.0, 1.0)]

        def select():
            FreeCADGui.Selection.addSelection(doc.Name, box.Name)

        def unselect():
            FreeCADGui.Selection.clearSelection()

        # the camera's turns: their pictures are noted (the docstring)
        changes = (("the camera to the front", turn("viewFront"), True),
                   ("the camera to the top", turn("viewTop"), True),
                   ("the camera back to isometric", turn("viewIsometric"), True),
                   ("an edit of the box", edit, False),
                   ("a colour for each of the box's faces", colours, False),
                   ("the box selected", select, False),
                   ("the selection cleared", unselect, False),
                   ("the axis cross shown", lambda: view.setAxisCross(True), False),
                   ("the axis cross hidden", lambda: view.setAxisCross(False), False))
        longest = []
        for i, (what, change, camera) in enumerate(changes):
            before = paints.count
            paints.longest = 0.0
            change()
            # timed from when the change has returned: its own work, done
            # before any paint, is not a paint's
            gaps.start()
            settle(READ_S)
            gap = gaps.stop()
            # then quiet: no paint for longer than a copy takes, so that the
            # catch-up of the change's last frame has come if it was to come.
            # A change sets off frames for a second and more -- an edit's
            # refine is asked for 300 ms after the camera rests -- and on a
            # slower GPU the last one's copy landed after the view was read
            # (opwin's Intel: the edit's view 1-22% off, read at 1.5 s)
            t0 = time.monotonic()
            last, seen = t0, paints.count
            while time.monotonic() - last < QUIET_MS / 1000.0 \
                    and time.monotonic() - t0 < QUIET_MAX_S:
                settle(0.05)
                if paints.count != seen:
                    last, seen = time.monotonic(), paints.count
            quiet_s = time.monotonic() - t0
            paint = 1000.0 * paints.longest
            longest.append(paint)
            by_itself = held("change%d-held" % i)
            # a catch-up paint that is always declined would draw a whole frame
            # with a late copy of its own, and so on
            seen = paints.count
            settle(2.0)
            check("%s: the paints come to an end" % what,
                  paints.count == seen and quiet_s < QUIET_MAX_S,
                  "%d in the next 2 s" % (paints.count - seen))
            for _ in range(4):
                view.redraw()
                settle(0.25)
            after = held("change%d-redrawn" % i)
            share = differing(by_itself, after)
            note("INFO %s: the event loop's longest gap %.0f ms, %d paints; quiet after "
                 "%.1f s more" % (what, gap, paints.count - before, quiet_s))
            if not EXPECT_WAIT and not LATENCY and change is edit:
                note("INFO %s: its first paint builds the meshes, %.0f ms: not claimed "
                     "with no latency to tell it from" % (what, paint))
            elif not EXPECT_WAIT:
                check("%s: no paint stops the event loop for %.0f ms%s"
                      % (what, bound, " (%.0f%% of a copy)" % (100 * GAP_SHARE) if LATENCY
                         else ""), min(paint, gap) < bound,
                      "longest paint %.0f ms, the loop's longest gap %.0f ms" % (paint, gap))
            if camera:
                note("INFO %s: %.2f%% of the view differs from four redraws later (not "
                     "claimed: the docstring)" % (what, 100 * share))
            else:
                check("%s: the view holds by itself what four redraws give it" % what,
                      share <= SAME_SHARE, "%.2f%% of the view differs" % (100 * share))
        if EXPECT_WAIT:
            check("with the polled reads off, a paint waits for its copy: one lasts "
                  "%.0f%% of a copy (%d ms) at least" % (100 * WAIT_SHARE, LATENCY),
                  max(longest) >= WAIT_SHARE * LATENCY,
                  "longest paints %s ms" % [int(g) for g in longest])
        # the report of the frames above
        said = reports()[settled_lines:]
        total = {k: sum(r[k] for r in said)
                 for k in ("came", "late", "behind", "taken", "declined", "spun", "frames")}
        most = max([r["most"] for r in said] or [0.0])
        note("INFO of %(frames)d frames %(came)d copies came in the wait, %(late)d late, "
             "%(behind)d not waited for; present-only %(taken)d taken, %(declined)d declined; "
             "waited %(spun).0f ms in all" % total)
        waited = total["came"] + total["late"]
        if EXPECT_WAIT:
            check("with the polled reads off, no paint is present-only", total["taken"] == 0,
                  "%d taken" % total["taken"])
            check("... no frame waits with a bound", waited == 0, waited)
            check("... and frames spin waiting for their copies", total["spun"] > 0,
                  "%.0f ms" % total["spun"])
        else:
            check("the frames wait %.0f ms at most for their copies, give or take a sleep"
                  % WAIT_MS,
                  waited > 0 and total["spun"] <= waited * (WAIT_MS + WAIT_MORE_MS)
                  and most <= WAIT_MS + WAIT_ONCE_MORE_MS,
                  "%.1f ms over %d frames, the last to come after %.1f"
                  % (total["spun"], waited, most))
        if LATENCY and not EXPECT_WAIT:
            check("paints were taken present-only, catching the view up", total["taken"] > 0,
                  "%(taken)d taken, %(declined)d declined" % total)
        elif not EXPECT_WAIT:
            note("INFO %.0f %% of the copies came within the wait: %d of %d"
                 % (100.0 * total["came"] / max(1, total["frames"]), total["came"],
                    total["frames"]))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        # closed unsaved, or the window's close asks to save it and waits
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
