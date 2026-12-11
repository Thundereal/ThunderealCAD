# SPDX-License-Identifier: LGPL-2.1-or-later
"""An erased cosmetic comes back with its undo (389).

Erasing a cosmetic -- edge, centre line, vertex -- deleted its record while
the copy of the list an undo and the transaction log keep held the same
record: the log, saving that copy on its thread, read a deleted record and
FreeCAD crashed; an undo would have put a deleted record back.

Each kind is erased in a transaction and the erase undone in a console
process of its own, with freed memory scrambled (MALLOC_PERTURB_), so a
read of a deleted record fails every time, and a crash is this row's
failure and not the suite's:
the record is gone after the erase, and back after the undo with its id,
its format and its geometry; and the same after a worker's recompute was
put in, after which the transaction copies the list at the erase itself;
and the erase loops found on Windows, forty rounds each: a line made in a step and removed
in another, and a line made outside any step and removed inside one.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import FreeCAD

CHILD = r'''
import json, os
import FreeCAD as App, TechDraw
kind = os.environ["ERASE_KIND"]
V = App.Vector
doc = App.newDocument("EraseUndo")
doc.UndoMode = 1
box = doc.addObject("Part::Box", "Box")
box.Length, box.Width, box.Height = 40, 30, 20
page = doc.addObject("TechDraw::DrawPage", "Page")
t = doc.addObject("TechDraw::DrawSVGTemplate", "T")
t.Template = os.path.join(App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
page.Template = t
v = doc.addObject("TechDraw::DrawViewPart", "View")
page.addView(v)
v.Source = [box]
v.Direction = V(0, 0, 1)
doc.recompute()
if kind == "edge":
    tag = v.makeCosmeticLine(V(-15, -10, 0), V(15, 10, 0))
    rec, rm = (lambda: v.getCosmeticEdge(tag)), v.removeCosmeticEdge
    look = lambda r: (r.Tag, round(dict(r.Format)["weight"], 3),
                      [round(c, 3) for c in (r.Start.x, r.Start.y, r.End.x, r.End.y)])
elif kind == "line":
    tag = v.makeCenterLine(["Face0"], 0)
    rec, rm = (lambda: v.getCenterLine(tag)), v.removeCenterLine
    look = lambda r: (r.Tag, round(dict(r.Format)["weight"], 3), [r.Mode, list(r.Faces)])
else:
    tag = v.makeCosmeticVertex(V(5, 5, 0))
    rec, rm = (lambda: v.getCosmeticVertex(tag)), v.removeCosmeticVertex
    look = lambda r: (r.Tag, round(r.Size, 3), [round(r.Point.x, 3), round(r.Point.y, 3)])


def safe():
    try:
        return rec()
    except Exception:
        return None


if kind != "vertex":
    r = rec()
    f = dict(r.Format)
    f["weight"] = 0.7
    r.Format = f
doc.recompute()
if os.environ.get("ERASE_AFTER_WORKER") == "1":
    # a worker's recompute put in first: the user's state, in which the
    # transaction copies the list at the erase (its log's copy of it is gone)
    App.ParamGet("User parameter:BaseApp/Preferences/Workers").SetInt("Workers", 1)
    pool = App.workerPool(doc)
    box.Height = 25
    pool.recompute()
    pool.waitRecompute(120)
before = look(rec())
doc.openTransaction("Erase")
rm(tag)
doc.commitTransaction()
doc.recompute()
gone = safe() is None
doc.undo()
doc.recompute()
back = safe()
with open(os.environ["ERASE_OUT"], "w") as out:
    json.dump({"before": before, "gone": gone, "back": look(back) if back else None}, out)
'''


#: the erase loops found on Windows (main ada201bb90), 40 rounds: a line made, removed
#: in a step of its own, a vertex made. Every make in a step of its own too
#: (LOOP_STEPS): the step's copy of the list is the log's cached one, which
#: shared the records with the list. The makes in no step: the step copies the
#: list at the erase, the record already deleted in it
LOOP = r'''
import json, os
import FreeCAD as App, TechDraw
V = App.Vector
doc = App.newDocument("EraseLoop")
doc.UndoMode = 1
box = doc.addObject("Part::Box", "Box")
page = doc.addObject("TechDraw::DrawPage", "Page")
t = doc.addObject("TechDraw::DrawSVGTemplate", "T")
t.Template = os.path.join(App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
page.Template = t
v = doc.addObject("TechDraw::DrawViewPart", "View")
page.addView(v)
v.Source = [box]
doc.recompute()
rounds = 0
steps = os.environ.get("LOOP_STEPS") == "1"
for i in range(40):
    if steps:
        doc.openTransaction("Add line")
    tag = v.makeCosmeticLine(V(-4, i * 0.1, 0), V(4, i * 0.1, 0))
    if steps:
        doc.commitTransaction()
    doc.openTransaction("Remove line")
    v.removeCosmeticEdge(tag)
    doc.commitTransaction()
    if steps:
        doc.openTransaction("Add vertex")
    v.makeCosmeticVertex(V(1, i * 0.1, 0))
    if steps:
        doc.commitTransaction()
    doc.recompute()
    rounds += 1
with open(os.environ["ERASE_OUT"], "w") as out:
    json.dump({"rounds": rounds, "edges": len(v.CosmeticEdges),
               "vertices": len(v.CosmeticVertexes)}, out)
'''

def consoleExe():
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


class CosmeticEraseUndoTest(unittest.TestCase):
    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.skipTest("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="fc-erase-undo-")
        self.addCleanup(shutil.rmtree, self.root, True)

    def child(self, code, name, **extra):
        """runs `code` in a console process of its own, freed memory scrambled;
        what it wrote to ERASE_OUT"""
        home = os.path.join(self.root, "home-" + name)
        os.makedirs(home)
        script = os.path.join(self.root, name + ".py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(code)
        out = os.path.join(self.root, name + ".json")
        env = dict(os.environ, ERASE_OUT=out, FREECAD_USER_HOME=home, MALLOC_PERTURB_="165",
                   **extra)
        done = subprocess.run([self.exe, script], env=env, capture_output=True, timeout=300,
                              stdin=subprocess.DEVNULL)
        tail = (done.stdout + done.stderr)[-800:].decode(errors="replace")
        self.assertTrue(os.path.isfile(out),
                        "the child ended (%d) before it could tell: %s" % (done.returncode, tail))
        with open(out, encoding="utf-8") as f:
            return json.load(f)

    def testARecordMadeOutsideAStepAndRemovedInsideOneFortyTimes(self):
        got = self.child(LOOP, "loop")
        self.assertEqual(got, {"rounds": 40, "edges": 0, "vertices": 40}, got)

    def testARecordMadeInAStepAndRemovedInAnotherFortyTimes(self):
        got = self.child(LOOP, "loop-steps", LOOP_STEPS="1")
        self.assertEqual(got, {"rounds": 40, "edges": 0, "vertices": 40}, got)

    def erasedAndUndone(self, kind, worker=False):
        home = os.path.join(self.root, "home-%s-%d" % (kind, worker))
        os.makedirs(home)
        script = os.path.join(self.root, "child.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(CHILD)
        out = os.path.join(self.root, "%s-%d.json" % (kind, worker))
        # freed memory scrambled (glibc): a deleted record read is a crash or
        # garbage every time, not a read that happens to still find it
        env = dict(os.environ, ERASE_KIND=kind, ERASE_OUT=out, FREECAD_USER_HOME=home,
                   MALLOC_PERTURB_="165", ERASE_AFTER_WORKER="1" if worker else "0")
        done = subprocess.run([self.exe, script], env=env, capture_output=True, timeout=180,
                              stdin=subprocess.DEVNULL)
        tail = (done.stdout + done.stderr)[-800:].decode(errors="replace")
        self.assertTrue(os.path.isfile(out),
                        "the child ended (%d) before it could tell: %s" % (done.returncode, tail))
        with open(out, encoding="utf-8") as f:
            got = json.load(f)
        self.assertTrue(got["gone"], got)
        self.assertEqual(got["back"], got["before"], got)

    def testAnErasedCosmeticEdgeComesBackWithItsUndo(self):
        self.erasedAndUndone("edge")

    def testAnErasedCentreLineComesBackWithItsUndo(self):
        self.erasedAndUndone("line")

    def testAnErasedCosmeticVertexComesBackWithItsUndo(self):
        self.erasedAndUndone("vertex")

    # after a worker's recompute was put in: the transaction copies the list
    # at the erase, as the record is deleted -- unless the record is deleted
    # after the list is set
    def testAfterAWorkerAnErasedCosmeticEdgeComesBackWithItsUndo(self):
        self.erasedAndUndone("edge", worker=True)

    def testAfterAWorkerAnErasedCentreLineComesBackWithItsUndo(self):
        self.erasedAndUndone("line", worker=True)

    def testAfterAWorkerAnErasedCosmeticVertexComesBackWithItsUndo(self):
        self.erasedAndUndone("vertex", worker=True)


if __name__ == "__main__":
    unittest.main()
