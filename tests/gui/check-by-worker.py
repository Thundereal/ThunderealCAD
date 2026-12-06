"""Part_CheckGeometry checks in a worker, by default, and here when the
setting says no; the panel lists the same either way.

docs/WorkerProcess.md sec 25. CheckCommand of Preferences/Workers ("Check
geometry in a worker process" in the Document preferences) is on unless
set off. Claims:
  - with the setting as it comes, the panel opens with the check still
    with a worker, and says so;
  - the results come: the bow tie face invalid, its wire self-intersecting,
    the overlapping boxes faulty to the BOP check;
  - set off, the panel lists the same rows, made here at once;
  - on again, a check that runs long -- a grid of overlapping spheres --
    and the panel closed while a worker makes it: the worker is ended
    (sec 26), not left making what no one will see.

The long check has to outlast the pool's EndAfter (the time a dropped job
must have run for its worker to be ended) and the close after it, or the
two last claims have nothing to read. A fixed 25 x 25 grid did on the Mac
mini (about 4 s) and not on a faster Windows box, where the check was done
before EndAfter + 0.5 s (2026-12-06). So the grid is sized on the box: a
timed BOP check of a 6 x 6 grid here, in this process, gives the seconds a
sphere costs -- the check is about linear in them, a little more a sphere
the more there are, so a small dry run errs long -- and the grid gets enough
spheres for four times EndAfter + 0.5 s, 10 x 10 at least and 100 x 100 at
most. The worker is ended at the close, so a grid sized long costs only its
making, display and copy, not its check.

The spheres stand 2 apart, radius 3, so each overlaps some 28 others, not 8
at 4 apart: about four times the work a sphere for the same count (the mini:
6.3 ms a sphere at 4 apart, 25 ms at 2, both on large grids), so the cap
reaches further. At 4 apart a fast Windows box (1.58 ms a sphere) hit the
old 50 x 50 cap at 3.9 s, not the 10 s aimed at. Now the cap reaches the aim
down to a dry run of 1 ms a sphere: the mini (18.6 ms) is 18 times slower
than that, the Windows box about 5.

The grid is hidden before its shape is set: shown, the 100 x 100 cap cost
3.5 s and some 950 MB of footprint on the mini for a picture no claim looks
at. Check Geometry takes it from the selection all the same, and a claim
says the hidden grid's check went to a worker.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
CHECK = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part/CheckGeometry")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def panel():
    """The results' tree and message of the open panel"""
    mw = FreeCADGui.getMainWindow()
    for tree in mw.findChildren(QtWidgets.QTreeView):
        model = tree.model()
        if model and model.headerData(2, QtCore.Qt.Horizontal) == "Error":
            texts = []
            for label in mw.findChildren(QtWidgets.QLabel):
                try:
                    texts.append(label.text())
                except RuntimeError:
                    pass  # gone
            return tree, " / ".join(t for t in texts
                                    if t and ("processed" in t or "worker" in t))
    return None, ""


def sphere_grid(side):
    V = FreeCAD.Vector
    return Part.makeCompound([Part.makeSphere(3, V(i * 2, j * 2, 0))
                              for i in range(side) for j in range(side)])


def long_side(end_after):
    """The grid's side for a check that outlasts EndAfter + 0.5 s four times
    over on this box, from a timed BOP check of a 6 x 6 grid (see the
    module's text); the side and what the dry run read, for an INFO line"""
    probe = sphere_grid(6)
    t0 = time.perf_counter()
    try:
        probe.check(True)
    except Exception:
        pass  # the overlapping spheres are faulty to the BOP check: that is the work
    per = max((time.perf_counter() - t0) / 36.0, 1e-4)
    want = 4.0 * (end_after + 0.5)
    side = int(min(100, max(10, -(-((want / per) ** 0.5) // 1))))
    return side, per, want


def rows(tree):
    model = tree.model()
    out = []

    def walk(parent, depth):
        for r in range(model.rowCount(parent)):
            index = model.index(r, 0, parent)
            out.append((depth,) + tuple(model.index(r, c, parent).data() for c in range(3)))
            walk(index, depth + 1)

    walk(QtCore.QModelIndex(), 0)
    return out


def run():
    try:
        WORKERS.RemBool("CheckCommand")
        CHECK.SetBool("AutoRun", True)
        CHECK.SetBool("RunBOPCheck", True)
        doc = FreeCAD.newDocument("CheckByWorker")
        V = FreeCAD.Vector
        bow = doc.addObject("Part::Feature", "Bow")
        bow.Shape = Part.Face(Part.makePolygon([V(0, 0, 0), V(10, 10, 0), V(10, 0, 0),
                                                V(0, 10, 0), V(0, 0, 0)]))
        overlap = doc.addObject("Part::Feature", "Overlap")
        overlap.Shape = Part.makeCompound([Part.makeBox(10, 10, 10),
                                           Part.makeBox(10, 10, 10, V(5, 5, 5))])
        doc.recompute()
        pump(1.0)
        pool = FreeCAD.workerPool(doc)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(bow)
        FreeCADGui.Selection.addSelection(overlap)

        FreeCADGui.runCommand("Part_CheckGeometry")
        end = time.time() + 20
        while panel()[0] is None and time.time() < end:
            pump(0.05)
        tree, text = panel()
        info = pool.info()
        check("by default, the check is with a worker",
              tree is not None and info["Busy"] + info["Queued"] == 1 and not rows(tree), info)
        check("... and the panel says so", "worker process" in text, text)
        end = time.time() + 180
        while (pool.info()["Busy"] or pool.info()["Queued"]) and time.time() < end:
            pump(0.05)
        pump(0.3)
        tree, text = panel()
        there = rows(tree)
        check("the results come", there and "2 processed" in text, (text, there[:3]))
        top = [r for r in there if r[0] == 0]
        check("... both shapes invalid", [r[1] for r in top] == ["CheckByWorker.Bow",
                                                                  "CheckByWorker.Overlap"], top)
        check("... the bow tie's wire self-intersecting",
              any(r[2] == "Wire" and "ntersect" in (r[3] or "") for r in there), there)
        check("... the boxes faulty to the BOP check",
              any("Self-intersect" in (r[3] or "") or "Self" in (r[3] or "") for r in there
                  if r[0] == 1), there)
        FreeCADGui.Control.closeDialog()
        pump(0.5)

        WORKERS.SetBool("CheckCommand", False)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(bow)
        FreeCADGui.Selection.addSelection(overlap)
        FreeCADGui.runCommand("Part_CheckGeometry")
        end = time.time() + 60
        while panel()[0] is None and time.time() < end:
            pump(0.05)
        pump(0.3)
        tree, text = panel()
        here = rows(tree)
        check("set off, made here at once", here and pool.info()["Busy"] == 0, text)
        check("... the same rows", here == there, (here, there))
        FreeCADGui.Control.closeDialog()
        pump(0.5)

        WORKERS.RemBool("CheckCommand")
        side, per, want = long_side(pool.info()["EndAfter"])
        note("INFO the long check's grid: %d x %d spheres, from a dry run of %.2f ms a sphere "
             "here, for %.1f s of check (4 x (EndAfter %.2f s + 0.5 s))%s"
             % (side, side, per * 1000.0, side * side * per, pool.info()["EndAfter"],
                ", at the cap: short of the aim" if side * side * per < want else ""))
        grid = doc.addObject("Part::Feature", "Grid")
        grid.ViewObject.Visibility = False
        grid.Shape = sphere_grid(side)
        doc.recompute()
        pump(0.5)
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(grid)
        before = pool.info()
        FreeCADGui.runCommand("Part_CheckGeometry")
        end = time.time() + 60
        while not pool.info()["Busy"] and time.time() < end:
            pump(0.05)
        info = pool.info()
        tree, text = panel()
        check("the hidden grid's check goes to a worker",
              not grid.ViewObject.Visibility and tree is not None and "worker process" in text
              and info["Busy"] == 1 and info["Done"] == before["Done"],
              (grid.ViewObject.Visibility, text, before, info))
        pids = info["Pids"]
        done = info["Done"]
        started = time.time()
        pump(info["EndAfter"] + 0.5)
        info = pool.info()
        check("a long check is with a worker still", info["Busy"] == 1,
              (info if info["Done"] == done else
               "the check ended within %.1f s, before EndAfter + 0.5 s: %s"
               % (time.time() - started, info)))
        FreeCADGui.Control.closeDialog()
        pump(0.3)
        info = pool.info()
        check("... closing the panel ends its worker",
              info["Ended"] == 1 and info["Busy"] == 0 and not set(pids) & set(info["Pids"]),
              (pids, info))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        WORKERS.RemBool("CheckCommand")
        CHECK.RemBool("AutoRun")
        CHECK.RemBool("RunBOPCheck")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
