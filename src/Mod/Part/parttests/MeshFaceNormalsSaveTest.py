# SPDX-License-Identifier: LGPL-2.1-or-later

"""A face that is only a mesh -- no surface, a triangulation with normals, as a
STEP file's tessellated geometry imports -- keeps its normals through a save
(register 723).

The document saved its shapes as BRep format 1, which has no place for
normals: the triangles came back, their normals did not, and the view made
new ones from the triangles' winding. NIST's FTC-08 (-e4-tg), whose winding
runs against its own normals, drew black after a save and a reopen.

The face here is written by hand in BRep format 3, the one that carries
normals: four nodes, two triangles, a different normal at each node, so a
normal lost, moved or rebuilt reads as a difference."""

import os
import unittest

import FreeCAD as App
import Part

from TempFolders import TempFolders

_temp = TempFolders("fc-parttest-")
tearDownModule = _temp.remove

NORMALS = ((0.0, 0.0, 1.0), (0.6, 0.0, 0.8), (0.0, 0.6, 0.8), (-0.6, 0.0, 0.8))


def mesh_face_brep(with_normals=True):
    """One face with no surface: its triangulation is all there is"""
    nodes = "0 0 0 10 0 0 10 10 2 0 10 2 "
    triangles = "1 2 3 1 3 4 "
    normals = " ".join("%r %r %r" % n for n in NORMALS) + " " if with_normals else ""
    return ("CASCADE Topology V3, (c) Open Cascade\n"
            "Locations 0\n"
            "Curve2ds 0\n"
            "Curves 0\n"
            "Polygon3D 0\n"
            "PolygonOnTriangulations 0\n"
            "Surfaces 0\n"
            "Triangulations 1\n"
            "4 2 0 %d 0\n"
            "%s%s%s\n"
            "\n"
            "TShapes 1\n"
            "Fa\n"
            "0  1e-07 0 0\n"
            "2  1\n"
            "0101000\n"
            "*\n"
            "\n"
            "+1 0 \n") % (1 if with_normals else 0, nodes, triangles, normals)


def triangulation_normals(text):
    """The normals of the first triangulation of a BRep text, None when it has
    none (format 1 or 2, or written without them)"""
    lines = text.splitlines()
    at = next(i for i, line in enumerate(lines) if line.startswith("Triangulations "))
    if int(lines[at].split()[1]) == 0:
        return None
    head = lines[at + 1].split()
    version = int(text.split("CASCADE Topology V", 1)[1][0])
    nodes, triangles, uv = int(head[0]), int(head[1]), int(head[2])
    has_normals = version >= 3 and int(head[3]) == 1
    if not has_normals:
        return None
    tokens = []
    for line in lines[at + 2:]:
        if line.startswith("TShapes"):
            break
        tokens.extend(line.split())
    start = 3 * nodes + (2 * nodes if uv else 0) + 3 * triangles
    values = [float(t) for t in tokens[start:start + 3 * nodes]]
    return [tuple(values[i:i + 3]) for i in range(0, len(values), 3)]


class MeshFaceNormalsSaveTest(unittest.TestCase):
    def setUp(self):
        self.dir = _temp.mkdtemp(prefix="meshnormals")

    def tearDown(self):
        for name in list(App.listDocuments()):
            if name.startswith("MeshFaceNormals"):
                App.closeDocument(name)

    def face(self, with_normals=True):
        shape = Part.Shape()
        shape.importBrepFromString(mesh_face_brep(with_normals))
        self.assertEqual(len(shape.Faces), 1)
        return shape

    def assertNormals(self, got, msg):
        self.assertIsNotNone(got, msg + ": no normals")
        self.assertEqual(len(got), len(NORMALS), msg)
        for g, want in zip(got, NORMALS):
            for a, b in zip(g, want):
                self.assertAlmostEqual(a, b, places=6, msg="%s: %s against %s" % (msg, g, want))

    def test_fixture_reads(self):
        # the hand-written text is what format 3 reads: the face has no surface
        shape = self.face()
        with self.assertRaises(Exception):
            shape.Faces[0].Surface
        v, f = shape.Faces[0].tessellate(0.1)
        self.assertEqual((len(v), len(f)), (4, 2))

    def test_normals_written(self):
        """The shape written as a save writes it carries the face's normals"""
        text = self.face().exportBrepToString()
        self.assertNormals(triangulation_normals(text), "written")

    def test_normals_through_the_document(self):
        """Saved in a document and opened again, the face has its normals"""
        doc = App.newDocument("MeshFaceNormals")
        feat = doc.addObject("Part::Feature", "MeshFace")
        feat.Shape = self.face()
        doc.recompute()
        path = os.path.join(self.dir, "meshnormals.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        back = doc.getObject("MeshFace").Shape
        self.assertEqual(len(back.Faces), 1)
        self.assertNormals(triangulation_normals(back.exportBrepToString()), "reopened")

    def test_mixed_compound_through_the_document(self):
        """A box beside the face, in one shape: format 3 is written for both,
        and the box comes back whole beside the face with its normals"""
        doc = App.newDocument("MeshFaceNormalsMixed")
        box = Part.makeBox(1, 2, 3)
        feat = doc.addObject("Part::Feature", "Mixed")
        feat.Shape = Part.makeCompound([box, self.face()])
        doc.recompute()
        path = os.path.join(self.dir, "meshnormals-mixed.FCStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        back = doc.getObject("Mixed").Shape
        self.assertEqual(len(back.Solids), 1)
        self.assertEqual(len(back.Faces), 7)
        self.assertTrue(back.Solids[0].isValid())
        self.assertAlmostEqual(back.Solids[0].Volume, 6.0, places=9)
        self.assertNormals(triangulation_normals(back.exportBrepToString()), "mixed, reopened")

    def test_other_shapes_unchanged(self):
        """A shape with no such face is written as before: format 1"""
        text = Part.makeBox(1, 2, 3).exportBrepToString()
        self.assertTrue(text.lstrip().startswith("CASCADE Topology V1, (c) Matra-Datavision"),
                        text[:60])

    def test_mesh_face_without_normals_unchanged(self):
        """A mesh-only face with no normals has none to keep: format 1"""
        text = self.face(with_normals=False).exportBrepToString()
        self.assertTrue(text.lstrip().startswith("CASCADE Topology V1, (c) Matra-Datavision"),
                        text[:60])
        self.assertIsNone(triangulation_normals(text))


if __name__ == "__main__":
    unittest.main()
