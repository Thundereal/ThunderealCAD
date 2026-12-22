# SPDX-License-Identifier: LGPL-2.1-or-later
"""Fast meshing of flat faces (register 798 A).

With FastFlatFaceMeshing of Preferences/Mod/Part on (the default), the
flat faces of a shape a view meshes are meshed by a faster method than
the other faces; a flat face it leaves without a mesh, or with one that does
not cover the face, is meshed the usual way after it. Off, a shape is meshed
as it always was.

The faster method is OCCT's Delabella, used only where the OCCT loaded has it
with exact signs (Part::isOCCTDelabellaExact). Before, and in upstream's, it
filled holes of plates like the ones here, ran for minutes and ended the
program once, where long double is no more than double -- Windows, Apple
silicon. With such an OCCT the setting changes nothing, on or off.

What is asserted, here and in a helper (Part.meshShape, docs/WorkerProcess.md
sec 65):
  - a plate of many holes is meshed at least three times faster with it on;
  - on and off mesh the same faces, with the same triangles and the same
    edge polygons, on every shape here;
  - off is the mesher's usual result, bit for bit: the same as with OCCT's
    own choice of mesher (CSF_MeshAlgo=watson), which the setting leaves
    alone;
  - on reaches the mesher: the plate's flat faces are meshed differently;
  - a flat face the fast method fails, or meshes short of a triangle, is
    meshed the usual way, so the shape comes out as it does with the setting
    off; also where the shape is a document object's own;
  - plates of evenly spaced holes, the ones that came out with holes filled,
    have the triangles' area their boundary encloses, on and off;
  - with an OCCT whose fast method is not exact, on is off, bit for bit;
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
EXACT = Part.hasOCCTFunction("TKMesh", "BRepMesh_Delabella_ExactSigns")
needsExact = unittest.skipUnless(EXACT, "needs an OCCT with the exact Delabella")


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


def holedFace(holes, pitch, cols):
    """A square flat face of round holes of radius 3, cols in a row"""
    V = App.Vector
    s = pitch * (cols + 1)
    wires = [Part.makePolygon([V(0, 0, 0), V(s, 0, 0), V(s, s, 0), V(0, s, 0), V(0, 0, 0)])]
    for k in range(holes):
        circle = Part.Circle(V(pitch * (k % cols + 1), pitch * (k // cols + 1), 0), V(0, 0, 1), 3)
        hole = Part.Wire([circle.toShape()])
        hole.reverse()
        wires.append(hole)
    return Part.Face(wires)


def areaShort(face, holes):
    """How far the triangles are from tiling the face: their count from what
    its points and holes make, and their area"""
    points, triangles = face.tessellate(1e6)
    area = 0.0
    for i, j, k in triangles:
        area += ((points[j] - points[i]).cross(points[k] - points[i])).Length / 2
    return len(triangles) - (len(points) + 2 * holes - 2), area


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

    @needsExact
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

    @needsExact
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

    @needsExact
    def testFaultyFlatFacesAreMeshedTheUsualWay(self):
        for fault in (1, 2):
            for where in ("here", "worker"):
                for name, shape in shapes().items():
                    told = "fault %d, %s, %s" % (fault, name, where)
                    self.set(False)
                    off = self.mesh(shape, where)
                    self.set(True)
                    before = Part.meshServiceInfo()
                    self.assertEqual(self.mesh(shape, where, fault), off, told)
                    after = Part.meshServiceInfo()
                    if where == "here" and name not in ("sphere", "torus"):
                        self.assertGreater(after["FlatRetried"], before["FlatRetried"], told)

    @needsExact
    def testFaultyFlatFacesOfAnObjectsShape(self):
        doc = App.newDocument("FlatFaceMeshing", hidden=True, temp=True)
        self.addCleanup(App.closeDocument, doc.Name)
        digests = {}
        for on, fault in ((False, 0), (True, 2)):
            self.set(on)
            obj = doc.addObject("Part::Feature", "Plate")
            obj.Shape = plate(40)
            shape = obj.Shape
            self.assertTrue(Part.meshShape(shape, deflection(shape), ANGLE, "here", False, fault))
            digests[on] = Part.meshDigest(shape)
        self.assertEqual(digests[True], digests[False])

    def testSoundFlatFacesAreNotMeshedAgain(self):
        self.set(True)
        before = Part.meshServiceInfo()["FlatRetried"]
        for shape in shapes().values():
            self.mesh(shape, "here")
        self.assertEqual(Part.meshServiceInfo()["FlatRetried"], before)

    def testPlatesKeepTheirHoles(self):
        plates = [(20, 5, 10.29, 20), (20, 5, 10.30, 20)]
        plates += [(150, 13, p, a) for p, a in ((10.02, 28.65), (10.17, 28.65), (10.14, 38))]
        plates += [(150, 13, p, 20) for p in (10.11, 10.26)]
        for holes, cols, pitch, angle in plates:
            told = "%d holes, pitch %.2f, angle %s" % (holes, pitch, angle)
            areas = []
            for on in (False, True):
                self.set(on)
                face = holedFace(holes, pitch, cols)
                before = Part.meshServiceInfo()["FlatRetried"]
                self.assertTrue(Part.meshShape(face, 0.5, math.radians(angle), "here"))
                self.assertEqual(Part.meshServiceInfo()["FlatRetried"], before, told)
                excess, area = areaShort(face, holes)
                self.assertEqual(excess, 0, told)
                areas.append(area)
            self.assertAlmostEqual(areas[0], areas[1], places=6, msg=told)

    @unittest.skipIf(EXACT, "the OCCT loaded has the exact Delabella")
    def testUsualMeshWithoutTheExactMethod(self):
        for where in ("here", "worker"):
            for name, shape in shapes().items():
                self.set(False)
                off = self.mesh(shape, where)
                self.set(True)
                self.assertEqual(self.mesh(shape, where), off, "%s, %s" % (name, where))

    def testOnByDefault(self):
        self.params.RemBool(NAME)
        if EXACT:
            self.set(False)
            off = self.mesh(plate(300), "here")
            self.params.RemBool(NAME)
            self.assertNotEqual(self.mesh(plate(300), "here"), off)
        rows = [r for r in App.listParams() if r["displayPath"].endswith("Mod/Part/" + NAME)]
        self.assertEqual(len(rows), 1, rows)
        self.assertEqual(rows[0].get("title"), TITLE)
