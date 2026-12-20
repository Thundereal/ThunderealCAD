"""Every 3D view drawn with the cull audit on reports it, each once a second
(728).

The cull audit (Render/DebugCullAudit) reads its id image back once a
second. Whether a frame is the one that asks was decided by cullAuditDue(),
which kept one time of the last report for the whole process: the first
view to draw after the second had passed took the turn, and with two views
drawn one after the other at each tick, the second never asked and never
reported. With the readback composite on, the trailing frames of its copy
route hide it; with no composite (FC_BGFX_READBACK=0, as the row is
registered) the read waits for the view that asked to draw again, and the
starved view is plain.

Two documents, a box each, their views as sub-windows of different sizes,
both visible. A control round draws each view alone with the audit on and
notes the size of the image its report names. Then both views are drawn at
each tick, the first one first, for SECONDS. Claim: each view's report
appears at least SECONDS / 2 times, half its once-a-second cadence. SKIP: an offscreen platform, a backend that cannot
read a texture back, views not on the backend named, a control round with
no report, or two views whose reports name the same size (they could not
be told apart).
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
SECONDS = 6
TICK_MS = 100
# The platform's deferred backend, named (GT_AUDIT_BACKEND overrides)
BACKEND = os.environ.get("GT_AUDIT_BACKEND") or {
    "win32": "bgfx - Direct3D11", "darwin": "bgfx - Metal",
    "linux": "bgfx - Vulkan"}.get(sys.platform, "")
if BACKEND:
    RENDER.SetString("Type", BACKEND)
VIEWP.SetInt("RenderCache", 3)
RENDER.SetBool("DebugCullAudit", False)
S = {}
REPORT = re.compile(r"render cull audit: (\d+x\d+)")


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


def log_text():
    """FreeCAD.log (the --log-file) on Windows, run.log elsewhere"""
    try:
        ctypes.CDLL(None).fflush(None)
    except Exception:
        pass
    name = "FreeCAD.log" if sys.platform == "win32" else "run.log"
    try:
        with open(os.path.join(OUT, name), errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def reports():
    return REPORT.findall(log_text())


def view_of(doc):
    vs = FreeCADGui.getDocument(doc).mdiViewsOfType("Gui::View3DInventor")
    return vs[0] if vs else None


def backend_of(v):
    path = os.path.join(OUT, "backend.png")
    try:
        v.saveRenderDump(path)
        with open(path + ".json", encoding="utf-8") as f:
            return json.load(f).get("backend", "")
    except Exception as e:
        return "none (%s)" % e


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
    _, a = new_box_doc("AuditA")
    _, b = new_box_doc("AuditB")
    mdi = mw().findChild(QtWidgets.QMdiArea)
    mdi.setViewMode(QtWidgets.QMdiArea.SubWindowView)
    subs = mdi.subWindowList()
    if len(subs) < 2:
        return skip("no two sub-windows in the main window's area")
    geo = {"AuditA": QtCore.QRect(0, 0, 420, 330), "AuditB": QtCore.QRect(430, 0, 560, 400)}
    for sw in subs:
        title = sw.windowTitle()
        for name, rect in geo.items():
            if title.startswith(name):
                sw.showNormal()
                sw.setGeometry(rect)
    S["views"] = {"A": a, "B": b}
    backend = backend_of(a)
    note("INFO backend %r, asked %r, FC_BGFX_READBACK=%r"
         % (backend, BACKEND, os.environ.get("FC_BGFX_READBACK")))
    if BACKEND and backend != BACKEND:
        return skip("the views run %r, not %r: the backend is chosen at the start, so the"
                    " row is seeded with a profile naming it (GT_SEED_CFG)" % (backend, BACKEND))
    later(1000, lambda: control("A"))


def drive(keys, ms, then):
    """Redraws the views named by keys, in that order, at each tick for ms"""
    S["ticks"] = ms // TICK_MS

    def tick():
        if S.get("ended"):
            return
        for k in keys:
            S["views"][k].redraw()
        S["ticks"] -= 1
        if S["ticks"] > 0:
            later(TICK_MS, tick)
        else:
            later(TICK_MS, then)

    tick()


def control(key):
    """One view drawn alone with the audit on: the size its report names"""
    before = len(reports())
    RENDER.SetBool("DebugCullAudit", True)

    def judged():
        RENDER.SetBool("DebugCullAudit", False)
        text = log_text()
        if re.search(r"render cull audit: this backend cannot read", text):
            return skip("this backend cannot read a texture back")
        got = reports()[before:]
        if not got:
            return skip("the control round of view %s never reported" % key)
        S["size_" + key] = got[-1]
        note("INFO view %s alone: %d reports, size %s" % (key, len(got), got[-1]))
        if key == "A":
            later(1500, lambda: control("B"))
        elif S["size_A"] == S["size_B"]:
            skip("the two views' reports name the same size %s: they cannot be told apart"
                 % S["size_A"])
        else:
            later(1500, both)

    drive([key], 2500, judged)


def both():
    S["before"] = len(reports())
    RENDER.SetBool("DebugCullAudit", True)
    drive(["A", "B"], SECONDS * 1000, judge)


def judge():
    RENDER.SetBool("DebugCullAudit", False)
    got = reports()[S["before"]:]
    a = got.count(S["size_A"])
    b = got.count(S["size_B"])
    least = SECONDS // 2
    note(("PASS " if a >= least and b >= least else "FAIL ")
         + "both views drawn at each tick for %d s with the audit on: each reports at least"
           " %d times | view A (%s) %d, view B (%s) %d, all %s"
         % (SECONDS, least, S["size_A"], a, S["size_B"], b, got))
    end()


later(2500, start)
