"""Direct3D 11 frame timings on the hidden desktop: one leg, one run.

scripts/render-bench.py drives its frames with redraw() + waitFrameComplete(),
which never ends on the hidden desktop. This drives them from the main loop:
every paint of the 3D view's GL widget posts the next camera step, and the
time between two paints is the frame. The engine's own once-a-second report
lines (DebugTiming) give bgfx::frame and the readback composite, as
render-bench reads them, with its settings (PBR lit by the HDR, every
adaptive stage off, no MSAA), so a boxes row is the scene render-bench
timed.

Env: BENCH_SCENE  boxes:N (render-bench's grid) or curved:N (N curved
                  solids, finely tessellated: a triangle-heavy model)
     BENCH_FRAMES timed frames (400), BENCH_WARMUP (60), BENCH_SIZE (1280x720)
Writes bench.txt (key = value), frames.txt (one paint-to-paint interval a
line, ms) and fixed.png (the backend's dump at a fixed camera) into GT_OUT.

Run (Windows, one leg; seed a cfg whose View/Render Type is
"bgfx - Direct3D11" with GT_SEED_CFG, and set GT_SCREEN=full):
    set FC_BGFX_NO_VSYNC=1 & set FC_SWAP_INTERVAL=0 & set FC_BGFX_READBACK_SYNC=0
    set BENCH_SCENE=boxes:6000
    scripts\\gui-test.cmd scripts\\d3d-frame-bench.py OUTDIR 600
The leg is chosen by FC_BGFX_READBACK_SHARE (0 for the copy, unset for the
build's default); "route line" in bench.txt is the composite's route as the
log named it. Run legs one at a time, in mirrored order run to run.
"""
import ctypes
import hashlib
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtOpenGL, QtOpenGLWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SCENE = os.environ.get("BENCH_SCENE", "boxes:200")
FRAMES = int(os.environ.get("BENCH_FRAMES", "400"))
WARMUP = int(os.environ.get("BENCH_WARMUP", "60"))
SIZE = tuple(int(v) for v in os.environ.get("BENCH_SIZE", "1280x720").lower().split("x"))
BACKEND = "bgfx - Direct3D11"
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEWP = "User parameter:BaseApp/Preferences/View"
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HDR = os.path.join(REPO, "src/3rdParty/MaterialX/resources/Lights/san_giuseppe_bridge.hdr")

# render-bench.py's configuration
FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEWP).SetInt("RenderCache", 3)
FreeCAD.ParamGet(VIEWP).SetInt("AntiAliasing", 0)
p = FreeCAD.ParamGet(RENDER)
p.SetBool("PBR", True)
p.SetBool("PBRFromSpecular", False)
p.SetBool("PBREnvBackground", True)
p.SetFloat("PBREnvBlur", 0.0)
p.SetFloat("PBREnvIntensity", 1.0)
p.SetString("PBREnvImage", HDR)
for off in ("AO", "Cavity", "Matcap", "Bloom", "Volumetric", "GroundReflection", "Shadow",
            "Light"):
    p.SetBool(off, False)
p.SetBool("TemporalAccum", False)
p.SetInt("OutputTransform", 1)
p.SetBool("DebugTiming", True)
p.SetFloat("Exposure", 1.0)
p.SetInt("BackgroundReleaseDelay", 0)
p.SetBool("ProgressiveLoad", False)
p.SetInt("CoarseTessellation", -1)
p.SetInt("CoarseDeferFaces", -1)
p.SetFloat("LevelTolerance", 0.0)
p.SetFloat("LevelScale", 1.0)
p.SetInt("GpuMemoryBudgetMB", 1 << 20)
# pipelined frames, as an orbit's are (readback-share.py)
p.SetInt("ReadbackFrameMode", 2)
for off in ("ShowAxisCross", "ShowNaviCube", "CornerCoordSystem", "ShowFPS"):
    FreeCAD.ParamGet(VIEWP).SetBool(off, False)
_doc = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
_doc.SetInt("AutoSaveTimeout", 0)
_doc.SetBool("AutoSaveEnabled", False)

FRAME_RE = re.compile(
    r"render frame: frames:(?P<frames>\d+) (?P<w>\d+)x(?P<h>\d+) "
    r"frame (?P<frame>-?[\d.]+)ms submit (?P<submit>-?[\d.]+)ms "
    r"gpu (?:(?P<gpu>-?[\d.]+)ms\(n=(?P<gpun>\d+)\)|n/a) \| "
    r"draws (?P<draws>-?[\d.]+) prims (?P<prims>-?[\d.]+).*"
    r"cpu ours (?P<ours>-?[\d.]+)ms \(bgfx::frame (?P<bgfx>-?[\d.]+)ms\) "
    r"outside (?P<outside>-?[\d.]+)ms")
COMP_RE = re.compile(
    r"render readback composite \(ms/frame\): queue (?P<queue>-?[\d.]+) \| "
    r"wait (?P<wait>-?[\d.]+) \| convert (?P<convert>-?[\d.]+) \| "
    r"upload (?P<upload>-?[\d.]+) \| quad (?P<quad>-?[\d.]+) \| "
    r"total (?P<total>-?[\d.]+) -- (?P<frames>\d+) frames, "
    r"(?P<landed>\d+) landed, (?P<stale>\d+) stale, "
    r"mean latency (?P<latency>-?[\d.]+) frames"
    r"(?: \| route (?P<route>\w+))?")


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def put(key, value):
    with open(os.path.join(OUT, "bench.txt"), "a") as f:
        f.write("%s = %s\n" % (key, value))


class Report(object):
    """Frame-weighted means of the engine's lines while `on`; the first
    window after switching on straddles the warm-up and is dropped."""

    def __init__(self):
        self.on = False
        self.seen = 0
        self.frames = 0
        self.sums = dict((k, 0.0) for k in ("frame", "submit", "bgfx", "ours", "draws", "prims"))
        self.gpu = 0.0
        self.gpun = 0
        self.size = None
        self.cseen = 0
        self.cframes = 0
        self.clanded = 0
        self.cstale = 0
        self.ctotal = 0.0
        self.clat = 0.0
        self.routes = set()

    def __call__(self, notifier, message, level):
        if not self.on:
            return
        for line in message.splitlines():
            m = FRAME_RE.search(line)
            if m:
                n = int(m.group("frames"))
                self.seen += 1
                if self.seen == 1 or not n:
                    continue
                self.frames += n
                self.size = "%sx%s" % (m.group("w"), m.group("h"))
                for k in self.sums:
                    self.sums[k] += float(m.group(k)) * n
                if m.group("gpu"):
                    gn = int(m.group("gpun")) or n
                    self.gpu += float(m.group("gpu")) * gn
                    self.gpun += gn
                continue
            m = COMP_RE.search(line)
            if m:
                n = int(m.group("frames"))
                self.cseen += 1
                if self.cseen == 1 or not n:
                    continue
                self.cframes += n
                self.clanded += int(m.group("landed"))
                self.cstale += int(m.group("stale"))
                self.ctotal += float(m.group("total")) * n
                self.clat += float(m.group("latency")) * int(m.group("landed"))
                self.routes.add(m.group("route") or "(none printed)")

    def mean(self, k):
        return self.sums[k] / self.frames if self.frames else None


def fmt(v, spec="%.3f"):
    return "n/a" if v is None else spec % v


def gl_widget():
    best = None
    for w in FreeCADGui.getMainWindow().findChildren(QtOpenGLWidgets.QOpenGLWidget):
        if w.isVisible() and (best is None or w.width() * w.height() > best.width() * best.height()):
            best = w
    return best


def held(tag):
    """What the view's GL widget holds for the screen (readback-share.py)."""
    w = gl_widget()
    gl = ctypes.windll.opengl32
    w.makeCurrent()
    try:
        ctx = QtGui.QOpenGLContext.currentContext()
        dpr = w.devicePixelRatioF()
        pw, ph = int(w.width() * dpr), int(w.height() * dpr)
        buf = (ctypes.c_ubyte * (pw * ph * 4))()
        while gl.glGetError():
            pass
        resolved = QtOpenGL.QOpenGLFramebufferObject(pw, ph)
        extra = ctx.extraFunctions()
        extra.glBindFramebuffer(0x8CA8, w.defaultFramebufferObject())
        extra.glBindFramebuffer(0x8CA9, resolved.handle())
        extra.glBlitFramebuffer(0, 0, pw, ph, 0, 0, pw, ph, 0x4000, 0x2600)
        extra.glBindFramebuffer(0x8D40, resolved.handle())
        gl.glPixelStorei(0x0D05, 1)
        gl.glReadPixels(0, 0, pw, ph, 0x1908, 0x1401, buf)
        extra.glBindFramebuffer(0x8D40, w.defaultFramebufferObject())
        resolved = None
    finally:
        w.doneCurrent()
    img = QtGui.QImage(bytes(buf), pw, ph, pw * 4, QtGui.QImage.Format_RGBA8888)
    img = img.flipped(QtCore.Qt.Vertical) if hasattr(img, "flipped") else img.mirrored(False, True)
    img = img.convertToFormat(QtGui.QImage.Format_RGB32)
    img.save(os.path.join(OUT, tag + ".png"))
    return img


def dumped(view, tag):
    path = os.path.join(OUT, tag + ".png")
    view.saveRenderDump(path)
    return path, QtGui.QImage(path).convertToFormat(QtGui.QImage.Format_RGB32)


def diff(a, b):
    if a.isNull() or b.isNull() or a.size() != b.size():
        return -1.0
    tot, n = 0, 0
    for y in range(0, a.height(), 3):
        for x in range(0, a.width(), 3):
            p, q = a.pixel(x, y), b.pixel(x, y)
            tot += (abs(((p >> 16) & 255) - ((q >> 16) & 255))
                    + abs(((p >> 8) & 255) - ((q >> 8) & 255)) + abs((p & 255) - (q & 255)))
            n += 3
    return tot / float(n)


def build(doc):
    kind, n = SCENE.split(":")
    n = int(n)
    if kind == "boxes":
        # render-bench.py's boxes:N
        for i in range(n):
            b = doc.addObject("Part::Box", "Box")
            b.Length = b.Width = b.Height = 10
            b.Placement.Base = FreeCAD.Vector((i % 20) * 15, (i // 20) * 15, 0)
    elif kind == "curved":
        makers = ("Part::Sphere", "Part::Torus", "Part::Cylinder", "Part::Cone")
        side = 25
        for i in range(n):
            o = doc.addObject(makers[i % 4], "Solid")
            if makers[i % 4] == "Part::Sphere":
                o.Radius = 6
            elif makers[i % 4] == "Part::Torus":
                o.Radius1, o.Radius2 = 6, 2
            elif makers[i % 4] == "Part::Cylinder":
                o.Radius, o.Height = 5, 12
            else:
                o.Radius1, o.Radius2, o.Height = 6, 2, 12
            o.Placement.Base = FreeCAD.Vector((i % side) * 16, ((i // side) % side) * 16,
                                              (i // (side * side)) * 16)
    else:
        raise ValueError(SCENE)
    doc.recompute()
    if kind == "curved":
        for o in doc.Objects:
            o.ViewObject.Deviation = 0.1
            o.ViewObject.AngularDeflection = 10.0
        doc.recompute()


def restage(view):
    area = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    sub = area.activeSubWindow() or (area.subWindowList() or [None])[-1]
    if sub is None:
        return tuple(view.getSize())
    if sub.isMaximized():
        sub.showNormal()
    for _ in range(8):
        got = tuple(view.getSize())
        if got == SIZE:
            break
        sub.resize(sub.width() + SIZE[0] - got[0], sub.height() + SIZE[1] - got[1])
        FreeCADGui.updateGui()
    return tuple(view.getSize())


class Bench(QtCore.QObject):
    def __init__(self):
        super().__init__()
        self.stage = None
        self.paints = []
        self.step = 0
        self.rep = Report()
        self.base = FreeCAD.Rotation(0.4247, 0.1759, 0.3389, 0.8226)

    def later(self, ms, fn):
        def run():
            try:
                fn()
            except Exception:
                note("ABORT " + traceback.format_exc().replace("\n", " | "))
                self.done()
        QtCore.QTimer.singleShot(ms, run)

    def cam(self, step):
        q = FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), step * 1.0).multiply(self.base).Q
        self.view.setCameraOrientation((q[0], q[1], q[2], q[3]))

    def start(self):
        t0 = time.perf_counter()
        self.doc = FreeCAD.newDocument("D3DBench")
        FreeCADGui.ActiveDocument = FreeCADGui.getDocument(self.doc.Name)
        build(self.doc)
        put("scene", SCENE)
        put("objects", len(self.doc.Objects))
        put("build s", "%.1f" % (time.perf_counter() - t0))
        self.view = FreeCADGui.getDocument(self.doc.Name).mdiViewsOfType("Gui::View3DInventor")[0]
        self.view.setAnimationEnabled(False)
        put("viewport", "%dx%d" % restage(self.view))
        self.view.setCameraOrientation(self.base.Q)
        self.view.fitAll()
        self.widget = gl_widget()
        self.widget.installEventFilter(self)
        self.t_settle = time.perf_counter()
        self.last_px, self.since = None, time.perf_counter()
        self.later(100, self.settle)

    def settle(self):
        """Until the drain is done and the covered pixels hold still 3 s (cap 180 s)."""
        self.view.redraw()
        try:
            busy = bool(FreeCADGui.isBuildingVisuals())
        except AttributeError:
            busy = False
        try:
            px = int(self.view.getRenderStats()["geometryPixels"])
        except Exception:
            px = -1
        now = time.perf_counter()
        if px != self.last_px or busy:
            self.last_px, self.since = px, now
        elif now - self.since >= 3.0 and now - self.t_settle >= 5.0:
            put("settle s", "%.1f (geometry %d px)" % (now - self.t_settle, px))
            self.view.fitAll()
            self.view.redraw()
            self.later(1500, self.fixed)
            return
        if now - self.t_settle > 180:
            put("settle s", "GAVE UP at 180 s, %d px, building %s" % (px, busy))
            self.later(1500, self.fixed)
            return
        self.later(200, self.settle)

    def fixed(self):
        path, _ = dumped(self.view, "fixed")
        with open(path, "rb") as f:
            put("fixed dump sha1", hashlib.sha1(f.read()).hexdigest())
        FreeCAD.Console.AttachObserver(self.rep)
        self.stage = "warm"
        self.next_frame()

    def eventFilter(self, obj, ev):
        if ev.type() == QtCore.QEvent.Paint and self.stage in ("warm", "timed"):
            self.paints.append(time.perf_counter())
            # the next step once this paint is through
            QtCore.QTimer.singleShot(0, self.next_frame)
        return False

    def next_frame(self):
        if self.stage == "warm" and len(self.paints) >= WARMUP:
            self.stage = "timed"
            self.paints = self.paints[-1:]
            self.rep.on = True
            self.t_timed = time.perf_counter()
        elif self.stage == "timed" and len(self.paints) > FRAMES and \
                time.perf_counter() - self.t_timed >= 6.0:
            self.stage = None
            self.rep.on = False
            self.later(0, self.report)
            return
        if self.stage is None:
            return
        self.step += 1
        self.cam(self.step)
        self.view.redraw()

    def report(self):
        FreeCAD.Console.DetachObserver(self.rep)
        iv = sorted((b - a) * 1000.0 for a, b in zip(self.paints, self.paints[1:]))
        with open(os.path.join(OUT, "frames.txt"), "w") as f:
            for a, b in zip(self.paints, self.paints[1:]):
                f.write("%.3f\n" % ((b - a) * 1000.0))
        n = len(iv)
        put("timed frames", n)
        put("frame median ms", "%.3f" % iv[n // 2])
        put("frame p95 ms", "%.3f" % iv[min(n - 1, int(n * 0.95))])
        put("frame mean ms", "%.3f" % (sum(iv) / n))
        r = self.rep
        put("engine size", r.size)
        put("engine frames", r.frames)
        for k in ("frame", "submit", "bgfx", "ours", "draws", "prims"):
            put("engine %s" % k, fmt(r.mean(k)))
        put("engine gpu", fmt(r.gpu / r.gpun if r.gpun else None))
        put("composite frames", r.cframes)
        put("composite total ms", fmt(r.ctotal / r.cframes if r.cframes else None))
        put("composite landed", r.clanded)
        put("composite stale", r.cstale)
        put("composite latency frames", fmt(r.clat / r.clanded if r.clanded else None, "%.2f"))
        put("composite routes", ",".join(sorted(r.routes)) or "none")
        # the camera stops: the view should hold the final camera
        self.last = self.step
        self.later(1000, self.stopped)

    def stopped(self):
        """What the view holds 1 s after the orbit stopped, against the
        backend's dumps of the last cameras: the one it matches best is
        how many frames behind the screen stayed."""
        self.screen = held("stop-held")
        self.diffs = []
        self.back(0)

    def back(self, k):
        # the camera for k was set (and drawn) a callback ago
        _, img = dumped(self.view, "stop-back%d" % k)
        self.diffs.append(diff(self.screen, img))
        if k < 5:
            self.cam(self.last - k - 1)
            self.view.redraw()
            self.later(300, lambda: self.back(k + 1))
        else:
            self.stopped2()

    def stopped2(self):
        best = min(range(len(self.diffs)), key=lambda i: self.diffs[i])
        put("camera stop held-vs-last-k", " ".join("%d:%.3f" % (i, d)
                                                   for i, d in enumerate(self.diffs)))
        put("camera stop frames behind", best if self.diffs[best] < 1.0 else
            "%d? (no close match, best %.3f)" % (best, self.diffs[best]))
        try:
            with open(os.path.join(OUT, "FreeCAD.log"), errors="replace") as f:
                text = f.read()
            said = re.findall(r"render readback composite: (.*)", text)
            put("route line", said[0] if said else "none")
        except OSError:
            put("route line", "log unreadable")
        note("PASS bench ran")
        self.done()

    def done(self):
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


BENCH = Bench()
QtCore.QTimer.singleShot(1500, lambda: BENCH.later(0, BENCH.start))
