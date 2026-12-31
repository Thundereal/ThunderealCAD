"""A 3D view on a read-back backend shows the frame that was drawn.

On Direct3D, Vulkan and Metal the backend's frame reaches the Qt view by
being read back (docs/DeviceAdoption.md section 10). Pipelined, a frame
shows the newest copy that has landed, a frame or two old, and nothing
asked for the frame that would catch the screen up: a hover highlight
came with the NEXT redraw, stayed after the mouse had left, and a view
kept its old picture at its old size after a resize (docs/HandsOnQueue.md
entries 9 and 10). Render/ReadbackFrameMode decides it now.

Claims. What the view holds is read out of its GL widget with no paint
of the test's own, a second after the event.

  With the default, 'Pipelined while animating':
  - the mouse rests on a face: the face is highlighted;
  - it leaves: the highlight is gone;
  - the wheel is turned eight steps over the view: the view holds the
    picture it still holds four redraws later;
  - the window takes a new size, three times: the view holds the picture
    it still holds four redraws later;
  - while the view spins, no frame waits for its copy;
  - the spin stopped: the view holds the picture it still holds four
    redraws later.

  With 'Pipelined': the first four again -- the frame that waits comes
  by itself when the redraws stop -- and no frame of a spin waits.

  With 'Wait': the first four again, and the frames of a spin wait.

  And the claims on drained copies are asked of something: over two sizes
  in consecutive frames 'Pipelined' has the first one's copy under way at
  the second, drains it and says so, and the test hears it. Where a copy
  is left to land outside the paint (register 800: the copy route on a
  backend that polls its reads) nothing waits for that copy, so none is
  drained there; FC_BGFX_READBACK_POLL=0 has the drain, in a row of its own.

  Between the modes: a spin waits more per frame in 'Wait' than in either
  pipelined mode. What a copy costs is the GPU's (0.1 to 0.4 ms on the
  Windows box), so no claim is a number of milliseconds; and a report line
  counts as the spin's by its share of the busiest line, not by a number of
  frames: a sleeping display paces even the hidden desktop's frames to about
  10 a second, where the screen gives about 60.

The waiting is read from the renderer's own report (Render/DebugTiming,
"render readback composite"), which only a read-back backend prints; on
OpenGL the frame is blitted, those claims are noted as not applicable
and the rest hold whatever the mode. Where the report says "route shared"
(direct sharing, docs/DeviceAdoption.md section 16: Vulkan with a GL that
imports its textures) every copy lands in the frame that made it, so no
mode waits: the spins claim that, and the modes are not compared.
GT_RENDER_TYPE names another backend than the default: Linux draws with
OpenGL under Xvfb, and the row is run on Vulkan beside it, with the copy.

Scored against the tree before the change: see the commit message.
"""
import ctypes
import os
import sys
import re
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from window_picture import view_pointf  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FrameMode"
RENDER = "User parameter:BaseApp/Preferences/View/Render"
MODES = {0: "Wait", 1: "Pipelined while animating", 2: "Pipelined"}
# each mode's wait per frame over its spin (ms), for the claim between modes
SPIN_WAIT = {}
# how many copies each mode drained over two sizes in consecutive frames
TWO_SIZES = {}
REPORT = re.compile(r"render readback composite \(ms/frame\):.*?wait ([0-9.]+) .*?-- (\d+) frames")

LEFT_TO_LAND = re.compile(r"bounded wait: (\d+) came, .*?, (\d+) late, (\d+) behind"
                          r" \| present-only (\d+) taken")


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
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.005)


def gl_widget():
    best = None
    for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and (best is None or w.width() * w.height() > best.width() * best.height()):
            best = w
    return best


def held(tag):
    """What the view's GL widget holds for the screen, as it stands."""
    w = gl_widget()
    if os.name == "nt":
        gl = ctypes.windll.opengl32
    elif sys.platform == "darwin":
        # glReadPixels and the rest are in the system's OpenGL framework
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
        # With anti-aliasing on, the widget's framebuffer is multisampled,
        # and glReadPixels from one is GL_INVALID_OPERATION: zeros read, and
        # the error left queued for the renderer's next check to report as
        # its own. Resolved into a plain framebuffer first, and read there.
        resolved = QtOpenGL.QOpenGLFramebufferObject(pw, ph)
        extra = ctx.extraFunctions()
        extra.glBindFramebuffer(0x8CA8, w.defaultFramebufferObject())  # READ
        extra.glBindFramebuffer(0x8CA9, resolved.handle())  # DRAW
        extra.glBlitFramebuffer(0, 0, pw, ph, 0, 0, pw, ph, 0x4000, 0x2600)  # colour, NEAREST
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
    # flipped(), where there is one: mirrored() is deprecated in PySide6, and
    # its warning opens the Report view, which takes 24 px from the 3D view.
    img = img.flipped(QtCore.Qt.Vertical) if hasattr(img, "flipped") else img.mirrored(False, True)
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def highlighted(img):
    """Samples in a highlight colour: far from grey."""
    n = 0
    for y in range(0, img.height(), 2):
        for x in range(0, img.width(), 2):
            p = img.pixel(x, y)
            c = ((p >> 16) & 255, (p >> 8) & 255, p & 255)
            if max(c) - min(c) > 90:
                n += 1
    return n


def differing(a, b):
    if a.size() != b.size():
        return -1
    n = 0
    for y in range(0, a.height(), 2):
        for x in range(0, a.width(), 2):
            pa, pb = a.pixel(x, y), b.pixel(x, y)
            if max(abs(((pa >> s) & 255) - ((pb >> s) & 255)) for s in (16, 8, 0)) > 12:
                n += 1
    return n


def move_mouse(pos):
    w = gl_widget()
    p = QtCore.QPointF(pos[0], pos[1])
    target = w.parentWidget() if w.parentWidget() is not None else w
    for cand in (w, target):
        QtWidgets.QApplication.sendEvent(
            cand, QtGui.QMouseEvent(QtCore.QEvent.MouseMove, p,
                                    QtCore.QPointF(cand.mapToGlobal(p.toPoint())),
                                    QtCore.Qt.NoButton, QtCore.Qt.NoButton, QtCore.Qt.NoModifier))


def redraws(view, n=4):
    for _ in range(n):
        view.redraw()
        settle(0.25)


def flush_stdio():
    """The C library's buffered stdout and stderr written out: the console
    prints its messages with printf, which a file holds back in a buffer"""
    try:
        if os.name == "nt":
            libc = ctypes.CDLL("ucrtbase")
        else:
            libc = ctypes.CDLL(None)
        libc.fflush(None)
    except Exception:
        pass


def report():
    """The read-back lines of the renderer's timing report so far: (wait
    in ms a frame, frames) each.

    Read from the run's own log, the process's stdout that both launchers
    write to GT_OUT/run.log, where every console message lands in full. The
    Report view is no source for them: the test profile hides it on a short
    screen, and there it held none of these lines (the mini, 2026-12-01: one
    report view, not visible, no read-back line in it, while run.log had
    them) -- so on Metal the waiting claims were never asked. The Report view
    is read only where there is no log."""
    out = []
    log = os.path.join(OUT, "run.log")
    if os.path.exists(log):
        flush_stdio()
        with open(log, errors="replace", encoding="utf-8") as f:
            text = f.read()
    else:
        text = "".join(w.toPlainText()
                       for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTextEdit)
                       if "ReportOutput" in w.metaObject().className())
    for m in REPORT.finditer(text):
        out.append((float(m.group(1)), int(m.group(2))))
    return out


def left_to_land():
    """Does the composite leave its copies to land outside the paint
    (register 800)? Its report then counts frames that waited for their copy
    with a bound, or paints that only presented one."""
    flush_stdio()
    text = ""
    for name in ("run.log", "FreeCAD.log"):
        try:
            with open(os.path.join(OUT, name), errors="replace", encoding="utf-8") as f:
                text += f.read()
        except OSError:
            pass
    return any(any(int(n) for n in m) for m in LEFT_TO_LAND.findall(text))


def shared_route():
    """Does the composite share its frames with GL rather than copy them?
    Every report line says "route shared" then (docs/DeviceAdoption.md
    section 16)."""
    flush_stdio()
    text = ""
    # run.log under xvfb, FreeCAD.log (the --log-file) on Windows.
    for name in (("FreeCAD.log",) if sys.platform == "win32" else ("run.log",)):
        try:
            with open(os.path.join(OUT, name), errors="replace") as f:
                text += f.read()
        except OSError:
            pass
    routes = re.findall(r"render readback composite \(ms/frame\):.*\| route (\w+)", text)
    return bool(routes) and all(r == "shared" for r in routes)


def hover(view, tag):
    w = gl_widget()
    p = view.getPointOnViewport(FreeCAD.Vector(5, 5, 10))
    at = view_pointf(view, *p)
    face = (at.x(), at.y())
    away = (8, 8)
    move_mouse(away)
    settle(0.4)
    redraws(view)
    plain = highlighted(held(tag + "-0-plain"))
    move_mouse((face[0] - 2, face[1]))
    settle(0.05)
    move_mouse(face)
    settle(1.0)
    rest = highlighted(held(tag + "-1-rest")) - plain
    redraws(view)
    settled = highlighted(held(tag + "-1-rest-settled")) - plain
    check(tag + ": the face the mouse rests on is highlighted", settled > 50 and rest == settled,
          "highlight samples over plain: %d a second later, %d once settled" % (rest, settled))
    move_mouse(away)
    settle(1.0)
    left = highlighted(held(tag + "-2-left")) - plain
    check(tag + ": the highlight is gone when the mouse has left", left == 0,
          "%d highlight samples over plain" % left)


def wheel(view, tag):
    w = gl_widget()
    cam = view.getCameraNode()
    before = (cam.height.getValue() if hasattr(cam, "height") else 0.0,
              tuple(cam.position.getValue().getValue()))
    p = QtCore.QPointF(w.width() / 2.0, w.height() / 2.0)
    g = QtCore.QPointF(w.mapToGlobal(p.toPoint()))
    for target in (w, w.parentWidget()):
        if target is None:
            continue
        for _ in range(8):
            QtWidgets.QApplication.sendEvent(
                target, QtGui.QWheelEvent(p, g, QtCore.QPoint(0, 0), QtCore.QPoint(0, 120),
                                          QtCore.Qt.NoButton, QtCore.Qt.NoModifier,
                                          QtCore.Qt.NoScrollPhase, False))
            settle(0.03)
        after = (cam.height.getValue() if hasattr(cam, "height") else 0.0,
                 tuple(cam.position.getValue().getValue()))
        if after != before:
            break
    settle(1.0)
    first = held(tag + "-wheel-0")
    redraws(view)
    later = held(tag + "-wheel-1")
    n = differing(first, later)
    check(tag + ": a second after eight wheel steps the view holds its settled picture",
          after != before and n == 0,
          "%d samples differ; the camera %s" % (n, "moved" if after != before else "did NOT move"))
    view.viewIsometric()
    view.fitAll()
    settle(0.5)


def resize(view, tag):
    mw = FreeCADGui.getMainWindow()
    for rnd, size in enumerate(((1300, 950), (900, 700), (1000, 800))):
        mw.resize(*size)
        settle(1.0)
        first = held("%s-size%d-0" % (tag, rnd))
        redraws(view)
        later = held("%s-size%d-1" % (tag, rnd))
        n = differing(first, later)
        check("%s: a second after taking the size %dx%d the view holds its settled picture" % (
            tag, size[0], size[1]), n == 0,
            "%d of %d samples differ" % (n, (first.width() // 2) * (first.height() // 2)))


FRAMES = {"n": 0, "hooked": None, "t0": None, "ms": []}
DRAIN = re.compile(r"render readback drain: .*")


class PaintStart(QtCore.QObject):
    def eventFilter(self, obj, event):
        if event.type() == QtCore.QEvent.Paint:
            FRAMES["t0"] = time.perf_counter()
        return False


def swapped():
    FRAMES["n"] += 1
    if FRAMES["t0"] is not None:
        FRAMES["ms"].append(1000.0 * (time.perf_counter() - FRAMES["t0"]))
        FRAMES["t0"] = None


def count_frames():
    """Count the frames the view's GL widget swaps (QOpenGLWidget.frameSwapped):
    the host's frames, one per paint, whatever the backend does inside one;
    and time each, from its paint event to its swap."""
    w = gl_widget()
    if FRAMES["hooked"] is not w:
        FRAMES["filter"] = PaintStart()
        w.installEventFilter(FRAMES["filter"])
        w.frameSwapped.connect(swapped)
        FRAMES["hooked"] = w


def drains():
    """The renderer's drain lines so far (Render/DebugTiming): a waiting
    frame that dropped a copy at the size the view had left."""
    log = os.path.join(OUT, "run.log")
    if not os.path.exists(log):
        return []
    flush_stdio()
    with open(log, errors="replace", encoding="utf-8") as f:
        return DRAIN.findall(f.read())


def next_frame(timeout=2.0):
    """Run the event loop until the view has swapped one more frame."""
    want = FRAMES["n"] + 1
    end = time.monotonic() + timeout
    while FRAMES["n"] < want and time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.001)
    return FRAMES["n"] >= want


def settled_claim(view, tag, what):
    """The view holds, a second after `what`, the picture it holds four
    redraws later."""
    first = held("%s-%s-0" % (tag, what.replace(" ", "-")))
    redraws(view)
    later = held("%s-%s-1" % (tag, what.replace(" ", "-")))
    n = differing(first, later)
    check("%s: a second after %s the view holds its settled picture" % (tag, what), n == 0,
          "%d of %d samples differ; view %dx%d" % (
              n, (first.width() // 2) * (first.height() // 2), first.width(), first.height()))


def restore(view, size):
    FreeCADGui.getMainWindow().resize(*size)
    settle(1.0)
    redraws(view)


def one_width(view, tag):
    """A new size the screen cannot clamp: the width alone."""
    mw = FreeCADGui.getMainWindow()
    base = (mw.width(), mw.height())
    restore(view, base)
    mw.resize(base[0] + 60, base[1])
    settle(1.0)
    settled_claim(view, tag, "one width-only resize")
    restore(view, base)


def two_sizes(view, tag):
    """Two sizes in consecutive frames -- a size, one frame drawn at it,
    another size -- the way a window manager that clamps the window gives a
    view two sizes for one resize (the Mac mini's 1280x720 screen does:
    886x654, then 886x311). The second size meets the first one's copy still
    in flight. What the frames of it cost is noted: how many there were, the
    longest from its paint to its swap, and the renderer's drain lines."""
    mw = FreeCADGui.getMainWindow()
    base = (mw.width(), mw.height())
    restore(view, base)
    before = len(drains())
    FRAMES["ms"] = []
    start = FRAMES["n"]
    mw.resize(base[0] + 80, base[1])
    drawn = next_frame()
    mw.resize(base[0] + 40, base[1])
    settle(1.0)
    frames, ms = FRAMES["n"] - start, list(FRAMES["ms"])
    lines = drains()[before:]
    if not drawn:
        note("NOTE %s: no frame was drawn between the two sizes" % tag)
    else:
        TWO_SIZES[tag] = len(lines)
    note("NOTE %s two sizes: %d frames, the longest %.1f ms (%s); drains: %s" % (
        tag, frames, max(ms) if ms else 0.0, ", ".join("%.1f" % m for m in ms),
        "; ".join(lines) if lines else "none"))
    settled_claim(view, tag, "two sizes in consecutive frames")
    restore(view, base)


def spin_then_resize(view, tag):
    """An animated run that ends in a resize: the spin stopped and the width
    changed in one turn of the event loop, so the first still frame is drawn
    at the new size while the spin's last copy is still in flight."""
    mw = FreeCADGui.getMainWindow()
    base = (mw.width(), mw.height())
    view.startAnimating(0, 0, 1, 0.3)
    settle(2.0)
    view.stopAnimating()
    mw.resize(base[0] + 60, base[1])
    settle(1.0)
    settled_claim(view, tag, "a spin that ends in a resize")
    restore(view, base)
    view.viewIsometric()
    view.fitAll()
    settle(1.0)


def frame_counts(view, tag):
    """How many frames an interaction takes: an orbit of twenty fixed steps,
    and four static redraws. Noted, to be compared between two builds."""
    from pivy import coin

    redraws(view)
    settle(0.5)
    cam = view.getCameraNode()
    start = FRAMES["n"]
    for _ in range(20):
        cam.orientation.setValue(
            cam.orientation.getValue() * coin.SbRotation(coin.SbVec3f(0, 0, 1), 0.03))
        settle(0.1)
    settle(1.0)
    orbit = FRAMES["n"] - start
    start = FRAMES["n"]
    redraws(view)
    settle(1.0)
    static = FRAMES["n"] - start
    note("NOTE %s frames: an orbit of 20 steps %d, 4 static redraws %d" % (tag, orbit, static))
    view.viewIsometric()
    view.fitAll()
    settle(1.0)


def spin(view, tag, readback, waits):
    before = len(report())
    view.startAnimating(0, 0, 1, 0.3)
    settle(4.5)
    lines = report()[before:]
    view.stopAnimating()
    settle(1.0)
    first = held(tag + "-spin-0-stopped")
    redraws(view)
    later = held(tag + "-spin-1-settled")
    n = differing(first, later)
    check(tag + ": a second after the spin stopped the view holds its settled picture", n == 0,
          "%d samples differ" % n)
    # Asked again here, after a spin of its own: the composite's report is
    # printed once a second or so, and the first look, 2.5 s after the view
    # came up, could come before the first line of it (the mini: one line by
    # then, in one run of three)
    readback = readback or bool(report())
    if not readback:
        note("NOTE %s: no read-back composite on this backend; the waiting is not claimed" % tag)
        return
    # the first line may hold frames from before the spin, the last one
    # frames from after it
    body = lines[1:-1] if len(lines) > 2 else lines
    # A line of the spin carries the frames of a second of it: about 60 where
    # the screen paces the frames, about 10 where the display sleeps -- the
    # hidden desktop's frames are paced by it too (2026-12-10: 60, then 8-12
    # in the same run once the monitor went off). So a line counts as the
    # spin's by its share of the busiest line, not by a number of frames.
    most = max([l[1] for l in body] or [0])
    busy = [l for l in body if l[1] >= max(3, most / 2.0)]
    text = ", ".join("%.2f ms over %d frames" % l for l in lines)
    note("NOTE %s: the spin's frames per report line %s" % (tag, [l[1] for l in body]))
    if busy:
        SPIN_WAIT[tag] = sum(l[0] * l[1] for l in busy) / sum(l[1] for l in busy)
    if waits and shared_route():
        # Shared, the copy is in GL's hands the moment its frame is
        # submitted and GL waits for it on the GPU: a frame that waits has
        # nothing left to wait for.
        check(tag + ": with direct sharing no frame of a spin waits, even here",
              bool(busy) and all(l[0] == 0.0 for l in busy), text)
    elif waits:
        check(tag + ": the frames of a spin wait for their copy",
              bool(busy) and all(l[0] > 0.0 for l in busy), text)
    else:
        check(tag + ": no frame of a spin waits for its copy",
              bool(busy) and all(l[0] == 0.0 for l in busy), text)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View").SetBool("ShowNaviCube", False)
        params = FreeCAD.ParamGet(RENDER)
        params.SetBool("DebugTiming", True)
        if os.environ.get("GT_RENDER_TYPE"):
            params.SetString("Type", os.environ["GT_RENDER_TYPE"])
        mode = params.GetInt("ReadbackFrameMode", 1)
        check("the default is 'Pipelined while animating'", mode == 1, MODES.get(mode, mode))
        doc = FreeCAD.newDocument(DOC)
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1000, 800)
        settle(0.5)
        view = FreeCADGui.getDocument(DOC).activeView()
        view.viewIsometric()
        view.fitAll()
        settle(2.5)
        readback = bool(report())
        note("backend %r, read-back composite %s, forced by FC_BGFX_READBACK_SYNC=%s" % (
            params.GetString("Type", ""), readback, os.environ.get("FC_BGFX_READBACK_SYNC")))
        for mode, waits in ((1, False), (2, False), (0, True)):
            params.SetInt("ReadbackFrameMode", mode)
            settle(0.5)
            tag = "mode%d" % mode
            note("-- %s" % MODES[mode])
            count_frames()
            steady = {}

            def counted(name, fn, *a):
                n = len(drains())
                fn(*a)
                steady[name] = len(drains()) - n

            counted("hover", hover, view, tag)
            counted("wheel", wheel, view, tag)
            counted("three resizes", resize, view, tag)
            view.viewIsometric()
            view.fitAll()
            settle(1.0)
            counted("one width-only resize", one_width, view, tag)
            two_sizes(view, tag)
            spin_then_resize(view, tag)
            counted("frame counts", frame_counts, view, tag)
            counted("spin", spin, view, tag, readback, waits)
            # A drain is for a waiting frame at a size the ring is not at,
            # with a copy in flight. Mode 2 meets that in the three
            # resizes where the screen clamps the window; nothing else here
            # may drain at all.
            if mode == 2:
                steady.pop("three resizes")
            check("%s: no copy is drained where the view keeps its size or takes one" % tag,
                  not any(steady.values()), steady)
        # None heard is a claim only of one who can hear (register 1506)
        if not report():
            note("NOTE no frame is read back here, so no copy is drained and none is heard")
        elif shared_route():
            note("NOTE direct sharing: no copy is under way at a new size, none is drained")
        elif "mode2" in TWO_SIZES and left_to_land():
            check("mode2: the copy under way at the second of two sizes is left to land, not"
                  " waited for", TWO_SIZES["mode2"] == 0, TWO_SIZES)
        elif "mode2" in TWO_SIZES:
            check("mode2: the copy under way at the second of two sizes is drained, and that is"
                  " heard", TWO_SIZES["mode2"] >= 1, TWO_SIZES)
        # Between the modes, whatever a frame's copy costs on this GPU: a
        # spin in 'Wait' waits more per frame than one in either pipelined mode
        if len(SPIN_WAIT) == 3 and shared_route():
            note("NOTE direct sharing: no mode waits (%s), so the modes are not compared"
                 % ", ".join("%s %.3f ms" % (k, v) for k, v in sorted(SPIN_WAIT.items())))
        elif len(SPIN_WAIT) == 3:
            check("a spin waits more per frame in 'Wait' than in either pipelined mode",
                  SPIN_WAIT["mode0"] > max(SPIN_WAIT["mode1"], SPIN_WAIT["mode2"]),
                  ", ".join("%s %.3f ms" % (k, v) for k, v in sorted(SPIN_WAIT.items())))
        elif readback or report():
            check("each mode's spin is measured, for the claim between the modes", False,
                  sorted(SPIN_WAIT))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        try:
            FreeCAD.ParamGet(RENDER).RemInt("ReadbackFrameMode")
            if os.environ.get("GT_RENDER_TYPE"):
                FreeCAD.ParamGet(RENDER).RemString("Type")
            FreeCAD.closeDocument(DOC)
        except Exception:
            pass
        note("DONE")
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
