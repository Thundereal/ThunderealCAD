"""qopenglwidget-resize-memory.py -- does a bare QOpenGLWidget keep graphics
memory for every size it was resized to, with no FreeCAD in the process?

Register 710: a FreeCAD 3D view holds graphics memory for each distinct size
it was resized to until the view closes -- about 275 MiB a sweep on NVIDIA's
copy route, +240 on the Legacy renderer (Coin alone), +780 on bgfx's OpenGL
-- while bgfx's own texture and frame buffer counts stay flat. The question
is whether that is Qt's QOpenGLWidget (its frame buffer object made again at
every size) with the GL driver keeping the storage it freed until the
context goes, i.e. not FreeCAD's.

One process, one window, one mode:
  widget      a plain QWidget that fills itself: the control
  gl          a QOpenGLWidget whose paintGL() clears
  gl-upload   the same, and one texture re-specified at every new size
              (glTexImage2D with no data, then glTexSubImage2D), as the
              readback composite's upload texture is
              (BGFXView::blitReadback)
  gl-newtex   the same, but the texture deleted and made again at every
              new size
The window is resized in STEPS steps from 1280x1024 to 1480x1061 and back,
each step a timer callback on the main loop once the previous size has been
painted; then it idles; then a second sweep over the same sizes; then it
idles again; then the widget is deleted, and last the window.

Measures, all for the calling process unless said:
  - DXGI: IDXGIAdapter3::QueryVideoMemoryInfo, local and non-local segment
    groups, for every adapter (an integrated GPU's GL allocations are mostly
    non-local);
  - the whole adapter: the "GPU Adapter Memory(*)" counters, Dedicated and
    Shared Usage, at the checkpoints only (a PowerShell call each);
  - the process's private bytes (GetProcessMemoryInfo).
NOT the per-process "GPU Process Memory" counter, which miscounts a GL
import of a Direct3D 11 texture (docs/DeviceAdoption.md sec 17).

Run (Windows, with the PySide6 of the conda env, on a desktop where GL
works -- scripts/run-on-hidden-desktop.ps1 for one nobody sees):
    python scripts/qopenglwidget-resize-memory.py MODE OUTFILE [STEPS]
Writes a line per sample to OUTFILE: phase, step, size, then the measures.
Installs nothing; needs only ctypes and PySide6. Desktop GL is asked for
(Qt::AA_UseDesktopOpenGL, as FreeCAD does); the GL renderer is written at
the head of OUTFILE -- a software GL there means nothing was measured.
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time

from PySide6 import QtCore, QtGui, QtOpenGLWidgets, QtWidgets

# ---- DXGI per process, through COM vtables -----------------------------------


class GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16),
                ("d", ctypes.c_ubyte * 8)]

    def __init__(self, text):
        h = text.replace("-", "")
        super().__init__(int(h[0:8], 16), int(h[8:12], 16), int(h[12:16], 16),
                         (ctypes.c_ubyte * 8)(*bytes.fromhex(h[16:32])))


class LUID(ctypes.Structure):
    _fields_ = [("low", ctypes.c_uint32), ("high", ctypes.c_int32)]


class ADAPTER_DESC1(ctypes.Structure):
    _fields_ = [("Description", ctypes.c_wchar * 128), ("VendorId", ctypes.c_uint),
                ("DeviceId", ctypes.c_uint), ("SubSysId", ctypes.c_uint),
                ("Revision", ctypes.c_uint), ("DedicatedVideoMemory", ctypes.c_size_t),
                ("DedicatedSystemMemory", ctypes.c_size_t),
                ("SharedSystemMemory", ctypes.c_size_t), ("AdapterLuid", LUID),
                ("Flags", ctypes.c_uint)]


class VIDMEM_INFO(ctypes.Structure):
    _fields_ = [("Budget", ctypes.c_uint64), ("CurrentUsage", ctypes.c_uint64),
                ("AvailableForReservation", ctypes.c_uint64),
                ("CurrentReservation", ctypes.c_uint64)]


IID_FACTORY1 = GUID("770aae78-f26f-4dba-a829-253c83d1b387")
IID_ADAPTER3 = GUID("645967a4-1392-4310-a798-8053ce3e93fd")
HR = ctypes.c_long


def vcall(obj, index, restype, *argtypes):
    vtbl = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(vtbl[index])


class Dxgi:
    """The adapters, each with its IDXGIAdapter3 for QueryVideoMemoryInfo"""

    def __init__(self):
        dxgi = ctypes.WinDLL("dxgi")
        factory = ctypes.c_void_p()
        dxgi.CreateDXGIFactory1(ctypes.byref(IID_FACTORY1), ctypes.byref(factory))
        self.adapters = []
        i = 0
        while True:
            a1 = ctypes.c_void_p()
            # IDXGIFactory1::EnumAdapters1 is entry 12
            if vcall(factory, 12, HR, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))(
                    factory, i, ctypes.byref(a1)) != 0:
                break
            desc = ADAPTER_DESC1()
            vcall(a1, 10, HR, ctypes.POINTER(ADAPTER_DESC1))(a1, ctypes.byref(desc))
            a3 = ctypes.c_void_p()
            vcall(a1, 0, HR, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))(
                a1, ctypes.byref(IID_ADAPTER3), ctypes.byref(a3))
            if a3 and not (desc.Flags & 2):  # not the software adapter
                # keyed by LUID too: one GPU can be listed twice under one name
                # (a virtual display driver's view of it), and two adapters of
                # one name would otherwise read as one
                name = "%s(0x%04x)luid%x" % (desc.Description.split("(")[0].strip()[:24],
                                             desc.VendorId, desc.AdapterLuid.low)
                self.adapters.append((name, a3, (desc.AdapterLuid.high, desc.AdapterLuid.low)))
            i += 1

    def usage(self):
        """MiB in use by this process: {adapter: (local, non-local)}"""
        out = {}
        for name, a3, _ in self.adapters:
            vals = []
            for group in (0, 1):
                info = VIDMEM_INFO()
                # IDXGIAdapter3::QueryVideoMemoryInfo is entry 14
                vcall(a3, 14, HR, ctypes.c_uint, ctypes.c_int, ctypes.POINTER(VIDMEM_INFO))(
                    a3, 0, group, ctypes.byref(info))
                vals.append(info.CurrentUsage / 1048576.0)
            out[name] = tuple(vals)
        return out


def adapter_counters():
    """The whole adapters' Dedicated and Shared Usage, MiB, by instance"""
    cmd = ("$s = (Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage',"
           "'\\GPU Adapter Memory(*)\\Shared Usage' -ErrorAction SilentlyContinue).CounterSamples;"
           "$s | ForEach-Object { '{0}|{1}|{2}' -f $_.InstanceName, $_.Path, $_.CookedValue }")
    try:
        text = subprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                              timeout=60, creationflags=0x08000000).stdout.decode(errors="replace")
    except Exception as e:
        return "counters failed: %s" % e
    rows = {}
    for line in text.splitlines():
        parts = line.strip().split("|")
        if len(parts) != 3:
            continue
        inst, path, value = parts
        kind = "ded" if "dedicated" in path.lower() else "sh"
        try:
            rows.setdefault(inst, {})[kind] = float(value) / 1048576.0
        except ValueError:
            pass
    return " ".join("%s ded %.1f sh %.1f" % (k[-12:], v.get("ded", 0), v.get("sh", 0))
                    for k, v in sorted(rows.items()) if v.get("ded", 0) + v.get("sh", 0) > 1)


class PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD)]
    _fields_ += [(n, ctypes.c_size_t) for n in (
        "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
        "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage", "QuotaNonPagedPoolUsage",
        "PagefileUsage", "PeakPagefileUsage", "PrivateUsage")]


_K32 = ctypes.WinDLL("kernel32")
_K32.GetCurrentProcess.restype = ctypes.c_void_p
_PSAPI = ctypes.WinDLL("psapi")
_PSAPI.GetProcessMemoryInfo.argtypes = (ctypes.c_void_p, ctypes.POINTER(PMC), wt.DWORD)


def private_mib():
    pmc = PMC()
    pmc.cb = ctypes.sizeof(PMC)
    _PSAPI.GetProcessMemoryInfo(_K32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
    return pmc.PrivateUsage / 1048576.0


# ---- the widgets -------------------------------------------------------------

GL = ctypes.WinDLL("opengl32")
GL_TEXTURE_2D, GL_RGBA, GL_UNSIGNED_BYTE = 0x0DE1, 0x1908, 0x1401
GL_COLOR_BUFFER_BIT = 0x4000
for name, args in (("glGenTextures", (ctypes.c_int, ctypes.POINTER(ctypes.c_uint))),
                   ("glDeleteTextures", (ctypes.c_int, ctypes.POINTER(ctypes.c_uint))),
                   ("glBindTexture", (ctypes.c_uint, ctypes.c_uint)),
                   ("glTexImage2D", (ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                     ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint,
                                     ctypes.c_void_p)),
                   ("glTexSubImage2D", (ctypes.c_uint, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                        ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p)),
                   ("glClearColor", (ctypes.c_float,) * 4),
                   ("glClear", (ctypes.c_uint,)),
                   ("glFinish", ()),
                   ("glGetIntegerv", (ctypes.c_uint, ctypes.POINTER(ctypes.c_int)))):
    getattr(GL, name).argtypes = args


class GLView(QtOpenGLWidgets.QOpenGLWidget):
    def __init__(self, upload):
        super().__init__()
        self.upload = upload  # None, "respec" or "new"
        self.tex = ctypes.c_uint(0)
        self.texSize = (0, 0)
        self.pixels = None

    def paintGL(self):
        if not getattr(self, "said", False):
            self.said = True
            f = self.context().functions()
            # GL_SAMPLES of the frame buffer bound here, the widget's own: its
            # format() says the context's surface (0) even when the widget's
            # frame buffer is multisampled
            samples = ctypes.c_int(-1)
            GL.glGetIntegerv(0x80A9, ctypes.byref(samples))
            self.renderer = "%s / %s; samples %d (bound frame buffer), %d (format)" % (
                f.glGetString(0x1F00), f.glGetString(0x1F01), samples.value,
                self.format().samples())
        GL.glClearColor(0.2, 0.3, 0.4, 1.0)
        GL.glClear(GL_COLOR_BUFFER_BIT)
        if not self.upload:
            return
        dpr = self.devicePixelRatioF()
        w, h = int(self.width() * dpr), int(self.height() * dpr)
        if (w, h) != self.texSize:
            if self.upload == "new" and self.tex.value:
                GL.glDeleteTextures(1, ctypes.byref(self.tex))
                self.tex = ctypes.c_uint(0)
            if not self.tex.value:
                GL.glGenTextures(1, ctypes.byref(self.tex))
            GL.glBindTexture(GL_TEXTURE_2D, self.tex.value)
            GL.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, None)
            self.texSize = (w, h)
            self.pixels = (ctypes.c_ubyte * (w * h * 4))()
        GL.glBindTexture(GL_TEXTURE_2D, self.tex.value)
        GL.glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, w, h, GL_RGBA, GL_UNSIGNED_BYTE,
                           self.pixels)
        GL.glBindTexture(GL_TEXTURE_2D, 0)


class PlainView(QtWidgets.QWidget):
    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), QtGui.QColor(50, 75, 100))


# ---- the sweep ---------------------------------------------------------------

def sizes(steps):
    half = steps // 2
    out = [(1280 + (200 * i) // half, 1024 + (37 * i) // half) for i in range(half + 1)]
    return out + out[-2::-1]


class Run:
    def __init__(self, mode, outfile, steps):
        self.mode, self.out, self.steps = mode, outfile, steps
        self.dxgi = Dxgi()
        self.win = QtWidgets.QWidget()
        self.win.setWindowTitle("qopenglwidget-resize-memory " + mode)
        lay = QtWidgets.QVBoxLayout(self.win)
        lay.setContentsMargins(0, 0, 0, 0)
        if mode == "widget":
            self.view = PlainView()
        else:
            self.view = GLView({"gl": None, "gl-upload": "respec", "gl-newtex": "new"}[mode])
            self.view.frameSwapped.connect(self.painted)
        lay.addWidget(self.view)
        self.sizes = sizes(steps)
        self.plan = []
        self.waiting = False
        with open(self.out, "w") as f:
            f.write("# mode %s, %d steps, %d distinct sizes; adapters: %s\n" % (
                mode, len(self.sizes), len(set(self.sizes)),
                ", ".join(n for n, _, _ in self.dxgi.adapters)))

    def sample(self, phase, step="-", counters=False):
        use = self.dxgi.usage()
        size = "%dx%d" % (self.view.width(), self.view.height()) if self.view else "-"
        if phase == "start" and getattr(self.view, "renderer", None):
            with open(self.out, "a") as f:
                f.write("# GL: %s\n" % self.view.renderer)
        line = "%-10s %4s %-9s %s | private %.1f" % (
            phase, step, size,
            " ".join("%s loc %.1f nonloc %.1f" % (k, v[0], v[1]) for k, v in use.items()),
            private_mib())
        if counters:
            line += " | adapters " + adapter_counters()
        with open(self.out, "a") as f:
            f.write(line + "\n")

    def start(self):
        self.win.resize(*self.sizes[0])
        self.win.show()
        self.plan = ([("settle", 1500)] + [("sample", "start", True)]
                     + [("sweep", i) for i in range(len(self.sizes))]
                     + [("sample", "sweep1", True), ("settle", 3000),
                        ("sample", "idle1", True)]
                     + [("sweep", i) for i in range(len(self.sizes))]
                     + [("sample", "sweep2", True), ("settle", 3000),
                        ("sample", "idle2", True), ("drop",), ("settle", 2000),
                        ("sample", "dropped", True), ("close",), ("settle", 2000),
                        ("sample", "closed", True), ("quit",)])
        QtCore.QTimer.singleShot(0, self.next)

    def painted(self):
        if self.waiting:
            self.waiting = False
            QtCore.QTimer.singleShot(30, self.next)

    def next(self):
        if not self.plan:
            return
        step = self.plan.pop(0)
        kind = step[0]
        if kind == "settle":
            QtCore.QTimer.singleShot(step[1], self.next)
            return
        if kind == "sample":
            self.sample(step[1], counters=step[2])
        elif kind == "sweep":
            i = step[1]
            self.win.resize(*self.sizes[i])
            if i % 5 == 0:
                self.sample("sweep", i)
            if self.mode != "widget":
                # the next step once this size has been painted; a timer in
                # case no frame comes
                self.waiting = True
                self.token = getattr(self, "token", 0) + 1
                token = self.token
                self.view.update()
                QtCore.QTimer.singleShot(1000, lambda: self.unstick(token))
                return
            self.view.update()
            QtCore.QTimer.singleShot(60, self.next)
            return
        elif kind == "drop":
            self.view.setParent(None)
            self.view.deleteLater()
            self.view = None
        elif kind == "close":
            self.win.close()
            self.win.deleteLater()
        elif kind == "quit":
            QtCore.QTimer.singleShot(200, QtWidgets.QApplication.quit)
            return
        QtCore.QTimer.singleShot(0, self.next)

    def unstick(self, token):
        if self.waiting and token == self.token:
            self.waiting = False
            self.next()


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    mode, outfile = sys.argv[1], sys.argv[2]
    steps = int(sys.argv[3]) if len(sys.argv) > 3 else 50
    # The driver's GL, as FreeCAD asks for it (Gui::Application): left to
    # itself Qt chose its bundled software GL here (llvmpipe), which no
    # graphics memory measure sees at all
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.AA_UseDesktopOpenGL)
    app = QtWidgets.QApplication(sys.argv[:1])
    # the window is closed before the last samples
    app.setQuitOnLastWindowClosed(False)
    run = Run(mode, outfile, steps)
    run.start()
    app.exec()
    return 0


if __name__ == "__main__":
    sys.exit(main())
