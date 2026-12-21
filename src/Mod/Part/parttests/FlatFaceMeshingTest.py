# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fast meshing of flat faces (register 798 A).

With FastFlatFaceMeshing of Preferences/Mod/Part on (the default), the
flat faces of a shape a view meshes are meshed by a faster method than
the other faces; a flat face it leaves without a mesh is meshed the usual
way after it. Measured on a plate of 2300 round holes (dell): 9.95 s
before, 1.42 s with it, the same triangles. Off, a shape is meshed as it
always was.

What is asserted, here and in a helper (Part.meshShape, docs/WorkerProcess.md
sec 65):
  - a plate of many holes is meshed at least three times faster with it on;
  - on and off mesh the same faces, with the same triangles and the same
    edge polygons, on every shape here;
  - off is the mesher's usual result, bit for bit: the same as with OCCT's
    own choice of mesher (CSF_MeshAlgo=watson), which the setting leaves
    alone;
  - on reaches the mesher: the plate's flat faces are meshed differently;
  - a flat face the fast method fails is meshed the usual way, so the
    shape comes out as it does with the setting off;
  - the setting is on by default and listed with its title.

Before the change there was no such setting: the plate took as long either
way and the test's own failure hook did not exist.
"""

import math
import os
import time
import unittest

import FreeCAD as App
import Part

PATH = "User parameter:BaseApp/Preferences/Mod/Part"
NAME = "FastFlatFaceMeshing"
TITLE = "Fast meshing of flat faces"
ANGLE = 0.5


def plate(holes, pitch=10.0):
    """A flat plate of round holes: one face of many wires each side"""
    n = int(math.ceil(math.sqrt(holes)))
    s = pitch * (n + 1)
    V = App.Vector
    wires = [Part.makePolygon([V(0, 0, 0), V(s, 0, 0), V(s, s, 0), V(0, s, 0), V(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(
            V(pitch * (k % n + 1), pitch * (k // n + 1), 0), V(0, 0, 1), pitch * 0.3
        )
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires).extrude(V(0, 0, 2))


def deflection(shape):
    """The view's deflection at its default Deviation (ViewProviderPartExt)"""
    box = shape.BoundBox
    return (box.XLength + box.YLength + box.ZLength) / 300.0 * 0.5


def shapes():
    V = App.Vector
    holed = Part.makeBox(40, 30, 10)
    for x in (10, 20, 30):
        holed = holed.cut(Part.makeCylinder(3, 20, V(x, 15, -5)))
    slot = Part.Face(
        [
            Part.makePolygon([V(0, 0, 0), V(50, 0, 0), V(50, 20, 0), V(0, 20, 0), V(0, 0, 0)]),
            Part.makePolygon(
                [V(10, 8, 0), V(10, 12, 0), V(40, 12, 0), V(40, 8, 0), V(10, 8, 0)]
            ),
        ]
    )
    return {
        "plate": plate(300),
        "box": Part.makeBox(10, 20, 30),
        "cylinder": Part.makeCylinder(5, 12),
        "sphere": Part.makeSphere(7),
        "torus": Part.makeTorus(10, 2),
        "fused": Part.makeBox(10, 20, 30).fuse(Part.makeCylinder(4, 40, V(5, 10, -5))),
        "holed box": holed,
        "slot": slot,
    }


def summary(digest):
    """The digest's counts: faces meshed, triangles, edge polygons, free edges"""
    return digest.rsplit(" ", 1)[0]


class FlatFaceMeshingTest(unittest.TestCase):
    def setUp(self):
        self.params = App.ParamGet(PATH)
        if NAME in self.params.GetBools():
            self.addCleanup(self.params.SetBool, NAME, self.params.GetBool(NAME))
        else:
            self.addCleanup(self.params.RemBool, NAME)
        algo = os.environ.pop("CSF_MeshAlgo", None)
        if algo is not None:
            self.addCleanup(os.environ.__setitem__, "CSF_MeshAlgo", algo)

    def set(self, on):
        self.params.SetBool(NAME, on)

    def mesh(self, shape, where, *test):
        copy = shape.copy()
        self.assertTrue(Part.meshShape(copy, deflection(copy), ANGLE, where, False, *test))
        return Part.meshDigest(copy)

    def testPlateIsFaster(self):
        big = plate(1200)
        took = {}
        for on in (False, True):
            self.set(on)
            copy = big.copy()
            began = time.monotonic()
            Part.meshShape(copy, deflection(copy), ANGLE, "here")
            took[on] = time.monotonic() - began
        self.assertLess(
            took[True] * 3, took[False], "on %.2f s, off %.2f s" % (took[True], took[False])
        )

    def testSameCounts(self):
        for where in ("here", "worker"):
            for name, shape in shapes().items():
                self.set(False)
                off = self.mesh(shape, where)
                self.set(True)
                on = self.mesh(shape, where)
                self.assertEqual(summary(on), summary(off), "%s, %s" % (name, where))

    def testOffIsTheUsualMesh(self):
        for where in ("here", "worker"):
            for name, shape in shapes().items():
                self.set(False)
                off = self.mesh(shape, where)
                self.set(True)
                os.environ["CSF_MeshAlgo"] = "watson"
                try:
                    usual = self.mesh(shape, where)
                finally:
                    del os.environ["CSF_MeshAlgo"]
                self.assertEqual(off, usual, "%s, %s" % (name, where))

    def testOnReachesTheMesher(self):
        for where in ("here", "worker"):
            self.set(False)
            off = self.mesh(plate(300), where)
            self.set(True)
            on = self.mesh(plate(300), where)
            self.assertNotEqual(on, off, where)
            # a shape with no flat face is meshed as it was
            self.set(False)
            off = self.mesh(Part.makeSphere(7), where)
            self.set(True)
            self.assertEqual(self.mesh(Part.makeSphere(7), where), off, where)

    def testFailedFlatFacesAreMeshedTheUsualWay(self):
        for where in ("here", "worker"):
            for name, shape in shapes().items():
                self.set(False)
                off = self.mesh(shape, where)
                self.set(True)
                before = Part.meshServiceInfo()
                failed = self.mesh(shape, where, True)
                after = Part.meshServiceInfo()
                self.assertEqual(failed, off, "%s, %s" % (name, where))
                if where == "here" and name != "sphere" and name != "torus":
                    self.assertGreater(
                        after["FlatRetried"], before["FlatRetried"], "%s, %s" % (name, where)
                    )

    def testOnByDefault(self):
        self.params.RemBool(NAME)
        self.set(False)
        off = self.mesh(plate(300), "here")
        self.params.RemBool(NAME)
        self.assertNotEqual(self.mesh(plate(300), "here"), off)
        rows = [r for r in App.listParams() if r["displayPath"].endswith("Mod/Part/" + NAME)]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0].get("title"), TITLE)
