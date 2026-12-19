"""A 3D view opened and closed leaves no dedicated GPU memory behind on D3D11.

Found 2026-12-05 on g1pro (NVIDIA RTX 5060, driver 610.88): every open and
close of a document kept about 6 MiB of the process's dedicated GPU memory
on the default D3D11 backend (860x586 view, the NIST ftc_09 model, 20
rounds, linear), while every count bgfx keeps -- frame buffers, textures,
their bytes -- stayed flat, and the OpenGL backend and the Legacy renderer
stayed flat too. The holder is the driver: a D3D11 device that never
presents (ours is headless -- frames reach the screen by readback) keeps
the memory of the render targets it destroys and does not reuse it.
IDXGIDevice3::Trim() returns it. The renderer now trims after a view is
released (BGFXRendererLibP::trimDriverMemory).

The test opens and closes a document with a Part box ROUNDS times, twice,
from the main loop (every step a timer callback), and reads the process's
dedicated GPU memory (the "GPU Process Memory" counters, summed over the
adapters) 1.5 s after each close:
  - control: FC_BGFX_D3D11_TRIM=0 (the renderer reads it at each release)
    -- what the driver keeps without the trim;
  - trimmed: the variable removed -- what is left with it.
The growth of each is taken from its round 3 to its last round, past the
first rounds' warm-up. Claims: the trimmed growth stays under BOUND an
open. Without the fix both phases grow and the claim fails (about +6 MiB an
open here, against a bound of 0.5).

"No growth to fix" and "fixed" are told apart by the control: when the
control itself grows less than CONTROL_MIN an open, this driver does not
keep freed memory (Intel/AMD, a software adapter, another NVIDIA driver),
there is nothing for the trim to show, and the test says SKIP with the
number. Also SKIP: not Windows, not the D3D11 backend (the render dump's
sidecar names the backend), no counter, an offscreen platform.
"""
import json
import os
from freecad import hiddenprocess
import sys
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROUNDS = 8
BOUND = 0.5  # MiB an open, trimmed
CONTROL_MIN = 1.5  # MiB an open, below which there is nothing to fix
KNOB = "FC_BGFX_D3D11_TRIM"
S = {"phase": None, "round": 0, "rows": {"control": [], "trimmed": []}}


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
    os.environ.pop(KNOB, None)
    note("DONE")
    later(300, mw().close)


def skip(why):
    note("SKIP " + why)
    end()


def gpu_mib():
    """The process's dedicated GPU memory in MiB, or None"""
    cmd = ("$s = (Get-Counter '\\GPU Process Memory(pid_%d_*)\\Dedicated Usage' "
           "-ErrorAction SilentlyContinue).CounterSamples; "
           "if ($s) { ($s | Measure-Object -Property CookedValue -Sum).Sum } else { -1 }"
           % os.getpid())
    try:
        out = hiddenprocess.run(["powershell", "-NoProfile", "-Command", cmd], capture_output=True,
                                timeout=60, creationflags=0x08000000).stdout.decode().strip()
        v = float(out.splitlines()[-1])
    except Exception:
        return None
    return v / 1048576.0 if v >= 0 else None


def view_of(doc):
    vs = FreeCADGui.getDocument(doc).mdiViewsOfType("Gui::View3DInventor")
    return vs[0] if vs else None


def new_box_doc():
    d = FreeCAD.newDocument("Trim")
    d.addObject("Part::Box", "Box")
    d.recompute()
    v = view_of(d.Name)
    v.viewIsometric()
    v.fitAll()
    return d.Name, v


def start():
    if sys.platform != "win32":
        return skip("the driver retention this guards against is D3D11's: Windows only")
    if QtWidgets.QApplication.platformName() == "offscreen":
        return skip("no screen (offscreen platform): the renderer does not run")
    if gpu_mib() is None:
        return skip("no 'GPU Process Memory' counter for this process")
    name, v = new_box_doc()
    S["probe"] = name
    later(1500, lambda: backend_of(v))


def backend_of(v):
    path = os.path.join(OUT, "backend.png")
    try:
        v.saveRenderDump(path)
        with open(path + ".json", encoding="utf-8") as f:
            meta = json.load(f)
    except Exception as e:
        FreeCAD.closeDocument(S["probe"])
        return skip("no render backend on this view (%s)" % e)
    backend, device = meta.get("backend", ""), meta.get("device", "")
    note("INFO backend %r, device %r" % (backend, device))
    FreeCAD.closeDocument(S["probe"])
    if "Direct3D11" not in backend:
        return skip("the backend is %r, not D3D11: the retention is a D3D11 driver's" % backend)
    share = os.environ.get("FC_BGFX_READBACK_SHARE", "")
    if share not in ("", "0"):
        # The counter this row reads adds every GL open of a Direct3D 11
        # texture and never subtracts it (docs/DeviceAdoption.md sec 17):
        # a sharing session climbs a ring an open while the card's use does
        # not. Registered with the copy for that reason.
        return skip("the composite shares frames (FC_BGFX_READBACK_SHARE=%s), and the"
                    " per-process counter miscounts a GL import of a Direct3D 11"
                    " texture: this row measures with the copy" % share)
    later(1500, lambda: phase("control"))


def phase(name):
    S["phase"], S["round"] = name, 0
    if name == "control":
        os.environ[KNOB] = "0"
    else:
        os.environ.pop(KNOB, None)
    later(200, open_round)


def open_round():
    S["round"] += 1
    name, v = new_box_doc()
    S["doc"] = name
    S["seen"] = False
    r = S["round"]
    gv = v.graphicsView()
    gl = [w for w in [gv.viewport()] + gv.findChildren(QtWidgets.QWidget)
          if hasattr(w, "frameSwapped")]

    def drawn():
        if not S["seen"] and S["round"] == r:
            S["seen"] = True
            # the demand-built targets come with the frames after the first
            later(800, close_round)
    if gl:
        gl[0].frameSwapped.connect(drawn)
    v.redraw()
    later(10000, drawn)


def close_round():
    FreeCAD.closeDocument(S["doc"])
    later(1500, sample)


def sample():
    g = gpu_mib()
    S["rows"][S["phase"]].append(g)
    note("ROW %s round %d gpu %s" % (S["phase"], S["round"], "%.2f" % g if g is not None else "-"))
    if S["round"] < ROUNDS:
        later(200, open_round)
    elif S["phase"] == "control":
        later(200, lambda: phase("trimmed"))
    else:
        later(200, judge)


def growth(rows):
    """MiB an open from round 3 to the last"""
    return (rows[-1] - rows[2]) / float(len(rows) - 3)


def judge():
    c, t = S["rows"]["control"], S["rows"]["trimmed"]
    if None in c or None in t:
        return skip("a counter read failed: control %s, trimmed %s" % (c, t))
    gc, gt = growth(c), growth(t)
    note("INFO control %+.2f MiB an open (%s)" % (gc, " ".join("%.1f" % x for x in c)))
    note("INFO trimmed %+.2f MiB an open (%s)" % (gt, " ".join("%.1f" % x for x in t)))
    if gc < CONTROL_MIN:
        return skip("this driver keeps no freed memory to speak of (control %+.2f MiB an open, "
                    "under %.1f): no growth to fix here" % (gc, CONTROL_MIN))
    note(("PASS " if gt < BOUND else "FAIL ")
         + "a 3D view opened and closed %d times leaves no dedicated GPU memory behind | "
           "trimmed %+.2f MiB an open (bound %.1f), control %+.2f" % (ROUNDS, gt, BOUND, gc))
    end()


later(2500, start)
