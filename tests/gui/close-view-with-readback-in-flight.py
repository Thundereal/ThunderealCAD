"""A 3D view closed while it spins does not crash the next frame (715).

Found 2026-12-20 on an Intel UHD 770 (driver 32.0.101.7079, GL and
Direct3D 11 both on it): every close of a view whose last frames were pipelined
crashed on the copy route (FC_BGFX_READBACK_SHARE=0), in bgfx's
Direct3D 11 finishReadbacks, writing. A pipelined frame -- one of a run,
a spin or a camera animation (Render/ReadbackFrameMode 1, the default) --
does not wait for the copy it queues: bgfx writes it into the view's slot
buffer two frames later, from inside bgfx::frame(). The view freed that
buffer when it was destroyed, and the next frame -- the Direct3D 11 trim
right after a view is released, or any other view's -- landed the copy
in freed memory. A view closed with no other view left is not exposed:
the last view's release shuts bgfx down, which drops what is pending.

The test keeps one document's view open, then ROUNDS times opens a second
document with a box, spins its view, and closes the document from the
main loop right after one of the spin's frames, while a copy is in
flight; the kept view then draws a few frames. Claims: every round spun
SPIN_FRAMES frames before its close, the kept view drew after it, and the
process lives through all of them. Before the fix the first round's close
crashes the process (no PASS line) on Windows.

Every backend whose frame reaches the widget through the readback copy has
the exposure -- freeReadbackTargets() is backend-neutral -- so the row runs
wherever the view composites through the copy: Direct3D 11 on Windows,
Metal on macOS, Vulkan on Linux, each named (a Vulkan nobody named that
cannot share its frame steps down to OpenGL, and with the copy named it
never can). The route is the composite's report line (Render/DebugTiming),
as readback-share.py reads it. SKIP: an offscreen platform, a backend that
draws into the widget (OpenGL), or a composite that shares the frame
instead of copying it (no buffer to land in) -- each with the route named.

On macOS a plain run can pass with the bug present: the write into the
freed buffer does not crash there on its own. Guard malloc proves it --
run with DYLD_INSERT_LIBRARIES=/usr/lib/libgmalloc.dylib (or
MallocGuardEdges=1 / MallocScribble=1): before the fix it faults in
finishReadbacks, getBytes into the closed view's buffer; after it, 20 of
20.
"""
import ctypes
import json
import os
import re
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROUNDS = 20
SPIN_FRAMES = 12  # frames of the spin before the close
RENDER = "User parameter:BaseApp/Preferences/View/Render"
VIEWP = "User parameter:BaseApp/Preferences/View"
# The platform's readback backend, named: see the docstring
BACKEND = {"win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal",
           "linux": "bgfx - Vulkan"}.get(sys.platform)
if BACKEND:
    FreeCAD.ParamGet(RENDER).SetString("Type", BACKEND)
FreeCAD.ParamGet(VIEWP).SetInt("RenderCache", 3)
# the composite's report lines, which name its route
FreeCAD.ParamGet(RENDER).SetBool("DebugTiming", True)
S = {"round": 0, "frames": 0, "closed": 0, "kept_frames": 0, "spun": 0, "kept_drew": 0}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def later(ms, fn):
    def run():
        try:
            fn()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
            end()

    QtCore.QTimer.singleShot(ms, run)


def mw():
    return FreeCADGui.getMainWindow()


def end():
    if S.get("ended"):
        return
    S["ended"] = True
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    later(300, mw().close)


def skip(why):
    note("SKIP " + why)
    end()


def view_of(doc):
    vs = FreeCADGui.getDocument(doc).mdiViewsOfType("Gui::View3DInventor")
    return vs[0] if vs else None


def gl_of(v):
    gv = v.graphicsView()
    gl = [w for w in [gv.viewport()] + gv.findChildren(QtWidgets.QWidget)
          if hasattr(w, "frameSwapped")]
    return gl[0] if gl else None


def new_box_doc(name):
    d = FreeCAD.newDocument(name)
    d.addObject("Part::Box", "Box")
    d.recompute()
    v = view_of(d.Name)
    v.viewIsometric()
    v.fitAll()
    return d.Name, v


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    """The console as the run wrote it: FreeCAD.log (the --log-file) on
    Windows, whose GUI build has no stdout; run.log elsewhere"""
    flush_stdio()
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def composite_routes():
    """The routes the readback composite's report lines name ("copy",
    "shared"; "none" for a line that names none), one a line"""
    lines = re.findall(r"render readback composite \(ms/frame\):.*", log_text())
    return [m.group(1) if m else "none"
            for m in (re.search(r"\| route (\w+)", ln) for ln in lines)]


def start():
    if QtWidgets.QApplication.platformName() == "offscreen":
        return skip("no screen (offscreen platform): the renderer does not run")
    name, v = new_box_doc("Kept")
    S["kept"], S["kept_view"] = name, v
    gl = gl_of(v)
    if gl:
        gl.frameSwapped.connect(lambda: S.__setitem__("kept_frames", S["kept_frames"] + 1))
    later(1500, lambda: backend_of(v))


def backend_of(v):
    path = os.path.join(OUT, "backend.png")
    try:
        v.saveRenderDump(path)
        with open(path + ".json", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        return skip("no render backend on this view (%s)" % e)
    backend, device = meta.get("backend", ""), meta.get("device", "")
    note("INFO backend %r, device %r, FC_BGFX_READBACK_SHARE=%r"
         % (backend, device, os.environ.get("FC_BGFX_READBACK_SHARE")))
    S["backend"] = backend
    if "OpenGL" in backend:
        return skip("the backend is %r (asked %r): it draws into the widget, no readback"
                    " composite" % (backend, BACKEND))
    later(500, open_round)


def open_round():
    S["round"] += 1
    S["frames"] = 0
    r = S["round"]
    name, v = new_box_doc("Spun")
    S["doc"] = name
    gl = gl_of(v)

    def drawn():
        if S["round"] != r or S.get("closing") == r:
            return
        S["frames"] += 1
        if S["frames"] == SPIN_FRAMES:
            S["closing"] = r
            # Posted, not inline: the close runs from the main loop right
            # after this frame, with its copy still in flight.
            later(0, close_round)

    def stalled():
        # A spin that draws no frames is closed anyway; the round is not
        # counted as spun (judge).
        if S["round"] == r and S.get("closing") != r and not S.get("ended"):
            S["closing"] = r
            close_round()

    if gl:
        gl.frameSwapped.connect(drawn)
    v.startAnimating(0, 0, 1, 1.0)
    later(5000, stalled)


def close_round():
    S["closed"] += 1
    FreeCAD.closeDocument(S["doc"])
    # The kept view draws: its frames are the ones that would land the
    # closed view's copy.
    S["kept_before"] = S["kept_frames"]

    def kept_redraw():
        if not S.get("ended"):
            S["kept_view"].redraw()

    for k in range(4):
        later(50 * (k + 1), kept_redraw)
    later(800, next_round)


def next_round():
    if S.get("ended"):
        return
    drew = S["kept_frames"] - S["kept_before"]
    if S["frames"] >= SPIN_FRAMES:
        S["spun"] += 1
    if drew > 0:
        S["kept_drew"] += 1
    note("ROW round %d: %d spin frames before the close, the kept view drew %d after"
         % (S["round"], S["frames"], drew))
    if S["round"] < ROUNDS:
        later(200, open_round)
    else:
        later(200, judge)


def judge():
    routes = composite_routes()
    if not routes:
        return skip("no readback composite in use (backend %r): the view draws into the"
                    " widget, nothing is read back" % S.get("backend"))
    if any(r == "shared" for r in routes):
        return skip("the composite shares the frame (route shared; FC_BGFX_READBACK_SHARE=%r):"
                    " no buffer to land in" % os.environ.get("FC_BGFX_READBACK_SHARE"))
    note("INFO the composite's route: %s" % ", ".join(sorted(set(routes))))
    ok = S["spun"] == ROUNDS and S["kept_drew"] == ROUNDS
    note(("PASS " if ok else "FAIL ")
         + "%d views closed while they spun, with a copy in flight, and the process lives | "
           "rounds spun %d frames before the close: %d of %d; the kept view drew after: %d of %d"
         % (S["closed"], SPIN_FRAMES, S["spun"], ROUNDS, S["kept_drew"], ROUNDS))
    end()


later(2500, start)
