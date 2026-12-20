"""A 3D view closed with a cull-audit readback in flight does not crash the
next frame (718).

The cull audit (Render/DebugCullAudit) reads its id image back once a
second with the deferred form of bgfx::readTexture() into idPixels, a
member of the view's renderer: bgfx writes it two frames after the frame
that asked, from inside bgfx::frame(). A renderer destroyed in between
freed idPixels, and the next frame of any other view landed the image in
freed memory -- the exposure 715 closed for the readback composite's ring,
in another owner.

Where it is exposed. Frames that land the read while idPixels still
stands hide it, and three paths run such frames: on the readback
composite's copy route a frame that waits spins until its ring copy lands
(syncReadback), and a closed view lands its ring's copies (715) -- the
audit's read was asked in the same frame and lands with them; and on
Direct3D 11 the trim after a view is released runs a frame inside the
renderer's teardown. bgfx's OpenGL backend writes a read at once, at the
frame that executes it, so nothing is left in flight there. Exposed: a
deferred backend (Direct3D 11, Vulkan, Metal) with no ring copies to wait
for -- the shared route, or no composite -- and no trim. The row is
registered with FC_BGFX_READBACK=0 (no composite) and FC_BGFX_D3D11_TRIM=0,
which is that case on any box. On macOS a plain run can pass with the bug
present (a write into freed memory does not fault there on its own);
guard malloc proves it (DYLD_INSERT_LIBRARIES=/usr/lib/libgmalloc.dylib,
or MallocGuardEdges=1).

The test keeps one document's view open. A control round turns the audit
on over a second view and lets it report, which proves an audit runs here.
Then ROUNDS times: a second document with a box is opened, the audit
turned on and the view drawn until the audit has reported once; then no
frame for longer than the audit's once-a-second cadence, so that the next
frame asks for a read; that frame is drawn, and right after it the audit
is turned off and the document closed from the main loop; the kept view
then draws. Claims: every round's audit reported before its close, every
round drew the frame that asked, the kept view drew after each close, and
the process lives through them all. Before the fix the first close
crashes on the kept view's frame (Direct3D 11: finishReadbacks, memCopy
into the freed image). SKIP: an offscreen platform, a backend that cannot
read a texture back, views not on the backend named, no audit report in
the control round.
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
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
VIEWP = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
ROUNDS = 8
CADENCE_MS = 1300  # the audit reads back once a second (cullAuditDue)
# The platform's deferred backend, named (GT_AUDIT_BACKEND overrides)
BACKEND = os.environ.get("GT_AUDIT_BACKEND") or {
    "win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal",
    "linux": "bgfx - Vulkan"}.get(sys.platform, "")
if BACKEND:
    RENDER.SetString("Type", BACKEND)
VIEWP.SetInt("RenderCache", 3)
RENDER.SetBool("DebugCullAudit", False)
S = {"round": 0, "closed": 0, "asked": 0, "kept_frames": 0, "kept_drew": 0}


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
    RENDER.SetBool("DebugCullAudit", False)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    later(300, mw().close)


def skip(why):
    note("SKIP " + why)
    end()


def flush_stdio():
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass


def log_text():
    """FreeCAD.log (the --log-file) on Windows, run.log elsewhere"""
    flush_stdio()
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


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


def start():
    if QtWidgets.QApplication.platformName() == "offscreen":
        return skip("no screen (offscreen platform): the renderer does not run")
    name, v = new_box_doc("Kept")
    S["kept_view"] = v
    gl = gl_of(v)
    if gl:
        gl.frameSwapped.connect(lambda: S.__setitem__("kept_frames", S["kept_frames"] + 1))
    later(1500, control)


def backend_of(v):
    path = os.path.join(OUT, "backend.png")
    try:
        v.saveRenderDump(path)
        with open(path + ".json", encoding="utf-8") as f:
            return json.load(f).get("backend", "")
    except Exception as e:
        return "none (%s)" % e


def control():
    """An audit over a second view, left to report: one runs here"""
    name, v = new_box_doc("Control")
    S["control"] = name
    backend = backend_of(v)
    note("INFO backend %r, asked %r" % (backend, BACKEND))
    if BACKEND and backend != BACKEND:
        FreeCAD.closeDocument(name)
        return skip("the views run %r, not %r: the backend is chosen at the start, so the"
                    " row is seeded with a profile naming it (GT_SEED_CFG)" % (backend, BACKEND))
    RENDER.SetBool("DebugCullAudit", True)
    for k in range(8):
        later(100 * (k + 1), v.redraw)
    later(1500, control_judged)


def control_judged():
    RENDER.SetBool("DebugCullAudit", False)
    text = log_text()
    reports = re.findall(r"render cull audit: \d+x\d+.*", text)
    refused = re.findall(r"render cull audit: this backend cannot read.*", text)
    FreeCAD.closeDocument(S["control"])
    if refused:
        return skip("this backend cannot read a texture back: %s" % refused[0][:120])
    if not reports:
        return skip("the control round's audit never reported (no 'render cull audit:' line)")
    note("INFO the control round's audit: %s" % reports[0][:160])
    later(CADENCE_MS, open_round)


def audit_reports():
    return len(re.findall(r"render cull audit: \d+x\d+", log_text()))


def open_round():
    S["round"] += 1
    r = S["round"]
    name, v = new_box_doc("Audited")
    S["doc"], S["view"] = name, v
    # The audit on over this view until it has reported once: it runs here
    # and now; then no frame for longer than its cadence, so that the next
    # frame is one that asks
    S["reports"] = audit_reports()
    RENDER.SetBool("DebugCullAudit", True)
    S["primed"] = 0
    later(100, lambda: prime(r))


def prime(r):
    if S["round"] != r or S.get("ended"):
        return
    if audit_reports() > S["reports"]:
        S["primed_rounds"] = S.get("primed_rounds", 0) + 1
        later(CADENCE_MS, lambda: ask(r))
        return
    S["primed"] += 1
    if S["primed"] > 50:
        note("NOTE round %d: the audit did not report within 5 s" % r)
        later(CADENCE_MS, lambda: ask(r))
        return
    S["view"].redraw()
    later(100, lambda: prime(r))


def ask(r):
    v = S["view"]
    gl = gl_of(v)

    def drawn():
        if S["round"] != r or S.get("asked_round") == r:
            return
        S["asked_round"] = r
        S["asked"] += 1
        RENDER.SetBool("DebugCullAudit", False)
        # Posted, not inline: the close runs from the main loop right after
        # the frame that asked for the read, which is still in flight.
        later(0, close_round)

    if gl:
        gl.frameSwapped.connect(drawn)
    v.redraw()
    later(5000, lambda: S.get("asked_round") == r or stalled(r))


def stalled(r):
    if S["round"] == r and not S.get("ended"):
        RENDER.SetBool("DebugCullAudit", False)
        close_round()


def close_round():
    S["closed"] += 1
    FreeCAD.closeDocument(S["doc"])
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
    if drew > 0:
        S["kept_drew"] += 1
    note("ROW round %d: the frame that asked drawn %s, the kept view drew %d after"
         % (S["round"], S.get("asked_round") == S["round"], drew))
    if S["round"] < ROUNDS:
        later(CADENCE_MS, open_round)
    else:
        later(200, judge)


def judge():
    ok = (S["asked"] == ROUNDS and S["kept_drew"] == ROUNDS
          and S.get("primed_rounds", 0) == ROUNDS)
    note(("PASS " if ok else "FAIL ")
         + "%d views closed with a cull-audit readback in flight, and the process lives | "
           "the audit reported before the close: %d of %d; the frame that asked drawn: "
           "%d of %d; the kept view drew after: %d of %d; FC_BGFX_D3D11_TRIM=%r"
         % (S["closed"], S.get("primed_rounds", 0), ROUNDS, S["asked"], ROUNDS,
            S["kept_drew"], ROUNDS,
            os.environ.get("FC_BGFX_D3D11_TRIM")))
    end()


later(2500, start)
