"""view-resize-memory.py -- register 710, FreeCAD's side: a 3D view resized
through the sizes of scripts/qopenglwidget-resize-memory.py, with the same
measures (DXGI per process for every adapter, the whole adapters' counters
at the checkpoints, private bytes).

A box document's view; the main window resized in 50 steps and back, each
step a timer callback on the main loop once the view has drawn the size;
idle 3 s; the same sweep again; idle; the document closed. The backend is
the profile's: seed one (GT_SEED_CFG) whose View/Render/Type is "Legacy",
"bgfx - Direct3D11" or "bgfx - OpenGL". Writes result.txt in GT_OUT, the
backend and the GL renderer on its first line. Run on the full screen:
    set GT_SCREEN=full & set GT_SEED_CFG=<profile>
    scripts\\gui-test.cmd scripts\\view-resize-memory.py OUTDIR 600
"""
import importlib.util
import json
import os
import re
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
spec = importlib.util.spec_from_file_location(
    "qrm", os.path.join(REPO, "scripts", "qopenglwidget-resize-memory.py"))
qrm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qrm)
DX = qrm.Dxgi()
SIZES = qrm.sizes(50)
S = {"plan": [], "waiting": False, "token": 0}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")


def mw():
    return FreeCADGui.getMainWindow()


def view():
    d = FreeCADGui.getDocument("Sweep") if "Sweep" in FreeCAD.listDocuments() else None
    vs = d.mdiViewsOfType("Gui::View3DInventor") if d else []
    return vs[0] if vs else None


def gl_of(v):
    gv = v.graphicsView()
    gl = [w for w in [gv.viewport()] + gv.findChildren(QtWidgets.QWidget)
          if hasattr(w, "frameSwapped")]
    return gl[0] if gl else None


def sample(phase, step="-", counters=False):
    use = DX.usage()
    v = view()
    size = "-"
    if v is not None:
        g = gl_of(v)
        size = "%dx%d" % (g.width(), g.height()) if g else "?"
    line = "%-10s %4s %-9s %s | private %.1f" % (
        phase, step, size,
        " ".join("%s loc %.1f nonloc %.1f" % (k, a, b) for k, (a, b) in DX.usage().items()),
        qrm.private_mib())
    if counters:
        line += " | adapters " + qrm.adapter_counters()
    note(line)


def later(ms, fn):
    def run():
        try:
            fn()
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
            QtCore.QTimer.singleShot(300, mw().close)
    QtCore.QTimer.singleShot(ms, run)


def start():
    mw().showNormal()
    mw().resize(*SIZES[0])
    d = FreeCAD.newDocument("Sweep")
    d.addObject("Part::Box", "Box")
    d.recompute()
    v = view()
    v.viewIsometric()
    v.fitAll()
    g = gl_of(v)
    if g:
        g.frameSwapped.connect(painted)
    later(2500, begin)


def begin():
    v = view()
    backend = "?"
    try:
        path = os.path.join(OUT, "backend.png")
        v.saveRenderDump(path)
        meta = json.load(open(path + ".json"))
        backend = "%s / %s" % (meta.get("backend"), meta.get("device"))
    except Exception as e:
        backend = "no dump (%s)" % str(e)[:60]
    log = ""
    try:
        log = open(os.path.join(OUT, "FreeCAD.log"), errors="replace").read()
    except OSError:
        pass
    m = re.search(r"OpenGL renderer is: (.*)", log)
    note("# backend %s; GL %s; type %s" % (backend, m.group(1).strip() if m else "?",
                                          FreeCAD.ParamGet(
                                              "User parameter:BaseApp/Preferences/View/Render"
                                          ).GetString("Type")))
    S["plan"] = ([("sample", "start", True)]
                 + [("sweep", i) for i in range(len(SIZES))]
                 + [("sample", "sweep1", True), ("settle", 3000), ("sample", "idle1", True)]
                 + [("sweep", i) for i in range(len(SIZES))]
                 + [("sample", "sweep2", True), ("settle", 3000), ("sample", "idle2", True),
                    ("close",), ("settle", 3000), ("sample", "closed", True), ("end",)])
    later(0, step)


def painted():
    if S["waiting"]:
        S["waiting"] = False
        later(30, step)


def unstick(token):
    if S["waiting"] and token == S["token"]:
        S["waiting"] = False
        step()


def step():
    if not S["plan"]:
        return
    item = S["plan"].pop(0)
    kind = item[0]
    if kind == "settle":
        later(item[1], step)
        return
    if kind == "sample":
        sample(item[1], counters=item[2])
    elif kind == "sweep":
        i = item[1]
        mw().resize(*SIZES[i])
        if i % 5 == 0:
            sample("sweep", i)
        S["waiting"] = True
        S["token"] += 1
        token = S["token"]
        v = view()
        if v is not None:
            v.redraw()
        later(1000, lambda: unstick(token))
        return
    elif kind == "close":
        FreeCAD.closeDocument("Sweep")
    elif kind == "end":
        note("DONE")
        later(300, mw().close)
        return
    later(0, step)


later(3000, start)
