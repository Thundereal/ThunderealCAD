# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document opened with no room for temporary files says what it lacks.

Register 959. A FEM mesh is read through a temporary file, as SMESH reads one.
With the disk full a part of it was taken for the mesh, nothing said so, and
the next save wrote the part. The room is taken away with a limit on the size
of a file this process writes (RLIMIT_FSIZE).

Claims, opened as File > Open opens it:
  - one box, which names the mesh by its object's label and says that it is
    kept and saved with the document;
  - a document that is whole, opened then, brings no box;
  - saved with room and opened again the mesh is whole, and there is no box.
"""
import os
import signal
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NODES = 20000
boxes = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def answer():
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QMessageBox):
        boxes.append(box.windowTitle() + ": " + box.text())
        box.buttons()[0].click()


class Room:
    """No file this process writes grows past 100 KB."""

    def __enter__(self):
        import resource

        self.kind = resource.RLIMIT_FSIZE
        self.set = resource.setrlimit
        self.had = resource.getrlimit(self.kind)
        self.handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        self.set(self.kind, (100000, self.had[1]))

    def __exit__(self, *_):
        self.set(self.kind, self.had)
        signal.signal(signal.SIGXFSZ, self.handler)


def close():
    for n in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(n)
    settle()


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    try:
        import Fem

        path, plain = os.path.join(OUT, "mesh.FCStd"), os.path.join(OUT, "plain.FCStd")
        doc = FreeCAD.newDocument("Plain")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.saveAs(plain)
        close()
        doc = FreeCAD.newDocument("Mesh")
        obj = doc.addObject("Fem::FemMeshObject", "Mesh")
        obj.Label = "Beam's mesh"
        mesh = Fem.FemMesh()
        for i in range(1, NODES + 1):
            mesh.addNode(i % 20 + 0.123, i // 20 % 20, i // 400, i)
        obj.FemMesh = mesh
        doc.saveAs(path)
        close()

        boxes.clear()
        with Room():
            FreeCADGui.open(path)
            settle(1.0)
        note("INFO opened: %s" % [(d.FileName, [(o.Label, o.FemMesh.NodeCount)
                                                for o in d.Objects if hasattr(o, "FemMesh")])
                                  for d in FreeCAD.listDocuments().values()])
        mine = [b for b in boxes if "Beam's mesh" in b]
        check("opened without room: one box names the mesh by its label", len(mine) == 1, boxes)
        check("opened without room: it says that it is kept",
              mine and "kept as it is in the file" in mine[0] and "saved" in mine[0], mine)
        boxes.clear()
        FreeCADGui.open(plain)
        settle(1.0)
        check("a whole document opened then brings no box", not boxes, boxes)
        next(d for d in FreeCAD.listDocuments().values() if d.FileName == path).save()
        close()
        boxes.clear()
        FreeCADGui.open(path)
        settle(1.0)
        doc = next(d for d in FreeCAD.listDocuments().values() if d.FileName == path)
        check("saved and opened again: the mesh is whole",
              doc.getObject("Mesh").FemMesh.NodeCount == NODES,
              doc.getObject("Mesh").FemMesh.NodeCount)
        check("saved and opened again: no box", not boxes, boxes)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    timer.stop()
    close()
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


if sys.platform == "win32":
    note("SKIP no limit on the size of a file on Windows")
    note("DONE")
    QtCore.QTimer.singleShot(3000, FreeCADGui.getMainWindow().close)
else:
    QtCore.QTimer.singleShot(3000, run)
