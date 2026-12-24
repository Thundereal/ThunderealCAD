# SPDX-License-Identifier: LGPL-2.1-or-later
"""Each CAM post processor a job can choose writes its file, and nothing else.

Register 1020. The Post command gives a script the name "-" and writes what it
gives back into the job's output file. Four did not take part: nccad_legacy
gave back the name, and the user's file held "-"; dxf, dynapath_legacy and
rml_legacy gave nothing back and wrote a file named "-" where the program was,
so there was no file for the user at all. And rml_legacy left every arc with a
depth out, which is every arc of our operations: a line cut the corner.

One small job, posted by the program's own command with every post processor
its list offers, each in an empty current folder: the output file is there and
has the job's moves in it, nothing is written beside it, nothing is reported.
heidenhain_legacy does not work and says so. snapmaker_legacy needs its
machine and toolhead told.
"""

import math
import os
import re
import shutil
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
# asks for Path.Op.ProfileEdges, which is gone, and further on passes over
# every move of an operation: not mended without a machine to try it on
BROKEN = {"heidenhain_legacy"}
ARGUMENTS = {"snapmaker_legacy": "--machine=A350 --toolhead=50W_CNC"}
# what a move looks like, where it is not G0 to G3
MOVE = {
    "dxf": r"^(LINE|ARC|LWPOLYLINE|POLYLINE)\s*$",
    "svg": r"<path",
    "rml_legacy": r"^Z-?\d+",
    "opensbp_legacy": r"^(J|M)[2356],",
}
reported = []


def off_the_box(text):
    """How far rml_legacy's lines stray from their path, in mm: the job goes
    round a box of 10 mm with a tool of 5, so 2.5 from it everywhere, also
    half way between two points"""
    cut = [
        (int(x) / 40, int(y) / 40, int(z))
        for x, y, z in re.findall(r"^Z(-?\d+),(-?\d+),(-?\d+);", text, re.M)
    ]
    far = [
        abs(math.hypot(max(-x, 0, x - 10), max(-y, 0, y - 10)) - 2.5)
        for (a, b, h), (c, d, k) in zip(cut, cut[1:])
        if h == k
        for x, y in ((c, d), ((a + c) / 2, (b + d) / 2))
    ]
    return max(far, default=99)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def observe(notifier, msg, level):
    if level in ("Error", "Critical"):
        reported.append(msg.strip()[-200:])


def answer():
    """OK to the editor most scripts show their text in"""
    dialog = QtWidgets.QApplication.activeModalWidget()
    if dialog is None:
        return
    for box in dialog.findChildren(QtWidgets.QDialogButtonBox):
        ok = box.button(QtWidgets.QDialogButtonBox.Ok)
        if ok:
            ok.setEnabled(True)
            ok.click()
            return
    dialog.close()


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    preferences = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/CAM")
    preferences.SetString("PostProcessorOutputPolicy", "Overwrite existing file")
    source = os.path.join(FreeCAD.getHomePath(), "Mod", "CAM", "CAMTests", "boxtest.fcstd")
    shutil.copy(source, os.path.join(OUT, "job.fcstd"))
    doc = FreeCAD.openDocument(os.path.join(OUT, "job.fcstd"))
    job = doc.getObject("Job")
    FreeCADGui.activateWorkbench("CAMWorkbench")
    posts = [n for n in job.getEnumerationsOfProperty("PostProcessor") if n]
    check(
        "the list offers the ones this is about",
        {"nccad_legacy", "dxf", "dynapath_legacy", "rml_legacy"} | BROKEN <= set(posts),
        posts,
    )
    for name in posts:
        here = os.path.join(OUT, "in-" + name)
        path = os.path.join(OUT, name + ".txt")
        # what an earlier run of this row left would be taken for this one's
        shutil.rmtree(here, ignore_errors=True)
        if os.path.exists(path):
            os.remove(path)
        os.makedirs(here)
        os.chdir(here)
        job.PostProcessor = name
        job.PostProcessorArgs = ARGUMENTS.get(name, "")
        job.PostProcessorOutputFile = path
        FreeCADGui.Selection.clearSelection()
        FreeCADGui.Selection.addSelection(job)
        QtWidgets.QApplication.processEvents()
        reported.clear()
        if check(name + ": the command is there", FreeCADGui.Command.get("CAM_Post").isActive()):
            FreeCADGui.runCommand("CAM_Post")
        QtWidgets.QApplication.processEvents()
        if name in BROKEN:
            check(name + ": it says that it cannot be used, and writes no file",
                  any("cannot be used" in r for r in reported) and not os.path.exists(path)
                  and not os.listdir(here), reported[:2])
            os.chdir(OUT)
            continue
        text = ""
        if os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                text = f.read()
        moves = re.findall(MOVE.get(name, r"\bG0?[0-3](?!\d)"), text, re.M)
        wanted = 1 if name == "svg" else 4
        check(
            name + ": its file has the job's moves",
            len(moves) >= wanted,
            "%d moves in %r" % (len(moves), text[:60]),
        )
        if name == "rml_legacy":
            far = off_the_box(text)
            check(name + ": its lines follow the job's arcs", far < 0.05, "%.3f mm off" % far)
        check(name + ": nothing is written elsewhere", not os.listdir(here), os.listdir(here))
        check(name + ": nothing is reported", not reported, reported[:2])
        os.chdir(OUT)
    timer.stop()


def main():
    FreeCAD.Console.AttachObserver(observe)
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    FreeCAD.Console.DetachObserver(observe)
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, main)
