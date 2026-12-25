"""The hand-over of a recompute to a worker, edit after edit: where its time
goes in the asking process (register 1103).

A document of HG_BOXES boxes (200) that read one length. HG_EDITS times (40):
the length is changed in a step of its own, the recompute is handed to a
worker, and what start() took in this process is noted with the phases of the
copy the pool took for it (pool.info()["CopyPhases"]), then the result is
waited for and put in. HG_PAUSE seconds (1.0) pass between two edits.

Measured on one box, eight edits: "flush after" -- the wait for the log's own
thread to write the version just taken -- went 0.05 s -> 0.5 s, edit by edit,
1 s apart and 4 s apart alike. This says whether it is linear, and where it
levels off.

Run it headless:
    <program>Cmd handover-growth.py
or in the window (scripts/gui-test.sh, gui-test.cmd): the same file; it runs
from the event loop and closes the window when it is done.

Settings, all by environment:
    HG_EDITS   edits to make (40)
    HG_PAUSE   seconds between two edits (1.0)
    HG_BOXES   boxes that read the length (200)
    HG_SAVE    0: the document is never saved (default); N: saved to a
               scratch file before the first edit and again after every Nth
    HG_OUT     the table's file (handover-growth.tsv in GT_OUT, else in the
               system's temp folder)
    HG_MARK    "A-B": a file handover-growth.mark holding this process's id is
               written beside the table as edit A begins, and
               handover-growth.stop as edit B ends, for a sampler of stacks

The table, tab separated, a line an edit: the edit, start() in seconds, each
phase of the copy, the job's times as this process saw them
(recomputeInfo()["Times"]), the copy's version, and the bytes of the log's
files. A summary follows: the first, the middle and the last five edits.
"""
import glob
import os
import sys
import tempfile
import time
import traceback

import FreeCAD

EDITS = int(os.environ.get("HG_EDITS", "40"))
PAUSE = float(os.environ.get("HG_PAUSE", "1.0"))
BOXES = int(os.environ.get("HG_BOXES", "200"))
SAVE = int(os.environ.get("HG_SAVE", "0"))
OUT = os.environ.get("HG_OUT") or os.path.join(
    os.environ.get("GT_OUT") or tempfile.gettempdir(), "handover-growth.tsv")
RESULT = os.environ.get("GT_RESULT")
MARK = [int(n) for n in os.environ.get("HG_MARK", "0-0").split("-")]

PHASES = ("prepare", "commit", "flush before", "unchanged", "snapshot", "flush after",
          "versions", "export blobs", "materialise", "save copy", "swap", "settings",
          "proxies", "tell workers", "prune", "clients", "here", "total")
TIMES = ("Start", "Queued", "Setup", "Job", "Returned", "Held", "Read", "Apply", "Total")
lines = []


def say(text):
    print(text)
    sys.stdout.flush()
    with open(OUT, "a", encoding="utf-8") as f:
        f.write(text + "\n")
    if RESULT:
        with open(RESULT, "a", encoding="utf-8") as f:
            f.write(text + "\n")


def events():
    if FreeCAD.GuiUp:
        from PySide import QtWidgets
        QtWidgets.QApplication.processEvents()


def pause(seconds, pool):
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        events()
        pool.poll(20)
        time.sleep(0.02)


def log_bytes(doc):
    """The bytes of the log's own files, wherever the document keeps them"""
    total = 0
    seen = set()
    for root in (doc.TransientDir, os.path.dirname(doc.FileName) if doc.FileName else ""):
        if not root or not os.path.isdir(root):
            continue
        for path in glob.glob(os.path.join(root, "**", "log.db*"), recursive=True):
            if path not in seen:
                seen.add(path)
                try:
                    total += os.path.getsize(path)
                except OSError:
                    pass
    return total


def run():
    if os.path.exists(OUT):
        os.remove(OUT)
    say("# handover-growth: %d edits, %.1f s apart, %d boxes, save %d, %s, %s" % (
        EDITS, PAUSE, BOXES, SAVE, "window" if FreeCAD.GuiUp else "headless", sys.platform))
    import Part  # noqa: F401

    doc = FreeCAD.newDocument("HandOverGrowth")
    doc.UndoMode = 1
    pool = FreeCAD.workerPool(doc)
    pool.expectedRecompute()
    src = doc.addObject("Part::Box", "Src")
    src.Placement.Base = FreeCAD.Vector(-40, 0, 0)
    for i in range(BOXES):
        box = doc.addObject("Part::Box", "B%03d" % i)
        box.Placement.Base = FreeCAD.Vector(12 * (i % 20), 12 * (i // 20), 0)
        box.setExpression("Length", "Src.Length")
    began = time.perf_counter()
    doc.recompute()
    say("# first made here in %.2f s" % (time.perf_counter() - began))
    scratch = None
    if SAVE:
        scratch = os.path.join(tempfile.mkdtemp(prefix="handover-growth-"), "HandOverGrowth.FCStd")
        doc.saveAs(scratch)
    pause(1.0, pool)

    say("\t".join(("edit", "start") + PHASES + tuple("job " + t for t in TIMES)
                  + ("version", "copies", "log bytes", "made", "saved")))
    for k in range(1, EDITS + 1):
        if k == MARK[0]:
            with open(os.path.join(os.path.dirname(OUT), "handover-growth.mark"), "w") as f:
                f.write(str(os.getpid()))
        doc.openTransaction("Edit")
        src.Length = 10 + (k % 50) * 0.5
        doc.commitTransaction()
        # the pool keeps the phases of its last copies only: a new one is
        # one that was not the last before
        before = pool.info()["CopyPhases"]
        began = time.perf_counter()
        handed = pool.recompute()
        start = time.perf_counter() - began
        info = pool.info()
        after = info["CopyPhases"]
        phases = dict(after[-1]) if after and (len(after) > len(before)
                                               or after[-1] != before[-1]) else {}
        if not handed:
            say("# edit %d: not handed over: %s" % (k, pool.recomputeInfo()["Reason"]))
            doc.recompute()
            continue
        back = pool.waitRecompute(300)
        events()
        job = pool.recomputeInfo()
        made = sum(1 for o in doc.Objects if "Touched" not in o.State)
        saved = ""
        if SAVE and k % SAVE == 0:
            began = time.perf_counter()
            doc.save()
            saved = "%.3f" % (time.perf_counter() - began)
        row = [str(k), "%.3f" % start]
        row += ["%.3f" % phases.get(name, 0.0) for name in PHASES]
        row += ["%.3f" % job["Times"].get(name, 0.0) for name in TIMES]
        row += [str(info["Version"]), str(len(info["CopyPhases"])), str(log_bytes(doc)),
                "%d/%d%s" % (made, len(doc.Objects), "" if back else " (not back)"), saved]
        lines.append((k, start, phases.get("flush before", 0.0), phases.get("snapshot", 0.0),
                      phases.get("flush after", 0.0)))
        say("\t".join(row))
        if k == MARK[1]:
            with open(os.path.join(os.path.dirname(OUT), "handover-growth.stop"), "w") as f:
                f.write(str(k))
        pause(PAUSE, pool)

    say("# edit: start, flush before, snapshot, flush after (seconds)")
    picked = sorted(set(list(range(5)) + list(range(len(lines) // 2 - 2, len(lines) // 2 + 3))
                        + list(range(len(lines) - 5, len(lines)))))
    for i in picked:
        if 0 <= i < len(lines):
            say("# %3d: %.3f, %.3f, %.3f, %.3f" % lines[i])
    if len(lines) >= 10:
        first = sum(row[4] for row in lines[:5]) / 5
        last = sum(row[4] for row in lines[-5:]) / 5
        say("# flush after: %.3f s over the first five edits, %.3f s over the last five; "
            "start: %.3f s, %.3f s" % (first, last, sum(row[1] for row in lines[:5]) / 5,
                                      sum(row[1] for row in lines[-5:]) / 5))
    FreeCAD.closeDocument(doc.Name)
    if scratch:
        try:
            os.remove(scratch)
        except OSError:
            pass
    say("# the table is in " + OUT)


def main():
    try:
        run()
    except Exception:
        say("# ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if RESULT:
            with open(RESULT, "a", encoding="utf-8") as f:
                f.write("DONE\n")
        if FreeCAD.GuiUp:
            import FreeCADGui
            from PySide import QtCore
            QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


if FreeCAD.GuiUp:
    from PySide import QtCore
    QtCore.QTimer.singleShot(3000, main)
else:
    main()
