# SPDX-License-Identifier: LGPL-2.1-or-later
"""A flexible body's dynamic run that runs out of memory says so, and says
what it leaves behind.

In a child process, its address space limited just before the run to what it
already uses and a little more: the run fails its allocation, and the message
the user is given ends with "the analysis ran out of memory, and the
program's memory may be damaged by it: save your work under another name and
restart" (Chrono::solveFailure()).

What it does NOT claim: that a second solve in the same process then
succeeds. It may not. Eigen 3.5's dense resize frees the old block before it
allocates the new one and keeps the stale pointer when that throws
(Eigen/src/Core/DenseStorage.h:381), and SparseLU's expand() then takes the
stale size for success and copies into the freed block
(Eigen/src/SparseLU/SparseLU_Memory.h:59): the heap is damaged inside the
failed factorization, and a later free aborts with "double free or
corruption" -- TestAssemblyWorkbench crashed so under pytest-split's 8 GB
cap on two boxes (2026-11-29). When Eigen is repaired, this test gains the
second solve and its claim that the process lives.

Linux only: resource.setrlimit(RLIMIT_AS) has no Windows counterpart, and macOS
does not enforce it (the run would succeed there, and prove nothing).

What runs out depends on where the limit is met: Eigen's malloc failing is a
std::bad_alloc ("std::bad_alloc"); operator new failing goes through FreeCAD's
new handler, a Base::MemoryException ("Not enough memory available"). Both are
told the same, and the test claims the sentence, not either word."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

import FreeCAD as App

from Document import consoleExe

SENTENCE = (
    "the analysis ran out of memory, and the program's memory may be damaged by it: "
    "save your work under another name and restart"
)

# The child: the TestFlexibleBody pendulum, its rod made flexible and meshed
# fine, its run started with the address space held to what the process uses
# and MARGIN more. The result is written as soon as the run returns, with the
# limit lifted again, before anything a damaged heap could stop.
CHILD = r"""
import json, os, resource, sys
import FreeCAD as App
import AssemblyApp
import JointObject
import FlexibleBodies

OUT = sys.argv[-1] if sys.argv[-1].endswith(".json") else os.environ["FC_OOM_OUT"]
# 64 MB above the process's own size: measured on Linux the run needs between 256
# MB and 1 GB more (it succeeded with 1024 MB, failed with 16, 64 and 256), so it
# fails by a factor of four at least. The margin is the process's, not the
# box's: a box with more memory gives the same limit
MARGIN = int(os.environ.get("FC_OOM_MARGIN_MB", "64")) * 1024 * 1024
result = {"solvers": AssemblyApp.getAvailableSolvers()}
if "Chrono" not in result["solvers"]:
    result["skip"] = "the Chrono backend is not built"
    json.dump(result, open(OUT, "w"))
    sys.exit(0)

App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly").SetBool("SolveInJointCreation", False)
doc = App.newDocument("FlexibleOutOfMemory")
asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
joints = asm.getGroup("Joints", True)

def box(name, size, at):
    b = asm.newObject("Part::Box", name)
    b.Length, b.Width, b.Height = size
    b.Placement.Base = App.Vector(*at)
    return b

def plc(x, y, z, axis, angle):
    return App.Placement(App.Vector(x, y, z), App.Rotation(axis, angle))

base = box("Base", (10, 10, 10), (0, 0, 0))
ground = joints.newObject("Assembly::GroundedJointPython", "GroundedBase")
JointObject.GroundedJoint(ground, base)
rod = box("Rod", (100, 10, 10), (10, 0, 0))
doc.recompute()
hinge = joints.newObject("App::FeaturePython", "Revolute")
JointObject.Joint(hinge, JointObject.JointTypes.index("Revolute"))
hinge.Detach1 = True
hinge.Detach2 = True
hinge.Reference1 = (base, ["Face2"])
hinge.Reference2 = (rod, ["Face1"])
hinge.Placement1 = plc(10, 5, 5, App.Vector(1, 0, 0), -90)
hinge.Placement2 = plc(0, 5, 5, App.Vector(1, 0, 0), -90)
doc.recompute()
result["kinematic solve"] = asm.solve()
sims = asm.getGroup("Simulations", True)
sim = sims.newObject("Assembly::Simulation", "Simulation")
sim.AnalysisType = "Dynamic"
sim.TimeEnd = 0.01
sim.TimeStepOutput = 1e-3
doc.recompute()
flexible = FlexibleBodies.makeFlexibleBody(asm, rod)
flexible.MeshSize = float(os.environ.get("FC_OOM_MESH", "2.0"))
FlexibleBodies.prepare(flexible)
doc.recompute()
result["nodes"] = len(flexible.Nodes)

messages = []
class Seen:
    def __call__(self, notifier, msg, level):
        messages.append([level, msg])
seen = Seen()
App.Console.AttachObserver(seen)

def used():
    with open("/proc/self/status") as f:
        for line in f:
            if line.startswith("VmSize:"):
                return int(line.split()[1]) * 1024
    return 0

soft, hard = resource.getrlimit(resource.RLIMIT_AS)
limit = used() + MARGIN
result["limit MB"] = limit // (1024 * 1024)
resource.setrlimit(resource.RLIMIT_AS, (limit, hard))
try:
    status = asm.generateSimulation(sim)
except Exception as e:
    status = "raised %s: %s" % (type(e).__name__, e)
resource.setrlimit(resource.RLIMIT_AS, (soft, hard))
App.Console.DetachObserver(seen)
result["status"] = status
result["messages"] = messages
with open(OUT, "w") as f:
    json.dump(result, f)
    f.flush()
    os.fsync(f.fileno())
os._exit(0)
"""


@unittest.skipUnless(
    sys.platform.startswith("linux"), "RLIMIT_AS: no Windows counterpart, and not enforced on macOS"
)
class TestFlexibleOutOfMemory(unittest.TestCase):
    def setUp(self):
        import AssemblyApp

        if "Chrono" not in AssemblyApp.getAvailableSolvers():
            self.skipTest("the Chrono backend is not built")
        self.exe = consoleExe()
        if not self.exe:
            self.fail("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="fc-flexoom-")

    def tearDown(self):
        import shutil

        shutil.rmtree(self.root, ignore_errors=True)

    def testARunOutOfMemoryTellsTheUserToSaveAndRestart(self):
        """the run fails, and its message says the analysis ran out of memory
        and that the program's memory may be damaged: save and restart"""
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        script = os.path.join(self.root, "child.py")
        with open(script, "w") as f:
            f.write(CHILD)
        out = os.path.join(self.root, "result.json")
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP")
        }
        env["FREECAD_USER_HOME"] = home
        env["FC_OOM_OUT"] = out
        done = subprocess.run(
            [
                self.exe,
                "-u",
                os.path.join(self.root, "user.cfg"),
                "-s",
                os.path.join(self.root, "system.cfg"),
                "-c",
                "exec(open(%r).read())" % script,
            ],
            env=env,
            capture_output=True,
            timeout=900,
        )
        self.assertTrue(
            os.path.exists(out),
            (
                "the child wrote no result",
                done.returncode,
                done.stdout[-3000:],
                done.stderr[-3000:],
            ),
        )
        with open(out) as f:
            result = json.load(f)
        if "skip" in result:
            self.skipTest(result["skip"])
        print(
            "flexible run out of memory: %d nodes, limited to %s MB, status %r"
            % (result["nodes"], result["limit MB"], result["status"])
        )
        self.assertNotEqual(result["status"], 0, result)
        said = " | ".join(m for _, m in result["messages"])
        self.assertIn(SENTENCE, said, said[-2000:])


if __name__ == "__main__":
    unittest.main()
