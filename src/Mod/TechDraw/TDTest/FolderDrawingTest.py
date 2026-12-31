# SPDX-License-Identifier: LGPL-2.1-or-later
"""What a drawing has of its own is the same after a save, in a file and in a folder (1587).

Cosmetic vertices, lines and circles, centre lines, formats of edges, a hatch and a geometric
hatch with the files they bring along, the projection a view keeps, and a section with its
hatches. Saved, opened, edited and saved again: each says what it said before, the files are there
byte for byte, and nothing is said.
"""

import os
import shutil
import tempfile
import unittest

import FreeCAD
import Part

from .TechDrawTestUtilities import createPageWithSVGTemplate

V = FreeCAD.Vector
HERE = os.path.dirname(os.path.abspath(__file__))
# Opaque: a line's colour is saved as #RRGGBB, without its opacity
RED = (1.0, 0.0, 0.0, 1.0)
PATTERN = """*Own, lines of our own
0, 0,0, 0,2.5
90, 0,0, 0,2.5
"""


def rounded(value):
    if isinstance(value, dict):
        return tuple((key, rounded(value[key])) for key in sorted(value))
    if isinstance(value, (tuple, list)):
        return tuple(rounded(each) for each in value)
    if isinstance(value, float):
        return round(value, 5)
    if isinstance(value, V):
        return tuple(round(each, 5) for each in value)
    return value


def content(path):
    with open(path, "rb") as file:
        return file.read()


class FolderDrawingTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="td-folder-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.said = []
        FreeCAD.Console.AttachObserver(self.told)
        self.addCleanup(FreeCAD.Console.DetachObserver, self.told)

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def told(self, _who, text, level):
        if level == "Error":
            self.said.append(text)

    def made(self):
        doc = FreeCAD.newDocument("Drawing")
        page = createPageWithSVGTemplate(doc)
        source = doc.addObject("Part::Feature", "Shape")
        source.Shape = Part.makeBox(10, 20, 30)
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [source]
        view.Direction = (0.0, 0.0, 1.0)
        doc.recompute()
        view.makeCosmeticVertex(V(1, 2, 0))
        view.makeCosmeticLine(V(0, 0, 0), V(5, 5, 0), 2, 0.7, RED)
        view.makeCosmeticCircle(V(1, 1, 0), 3.5)
        view.makeCenterLine(["Face0"], 0)
        view.formatGeometricEdge(0, 2, 0.9, RED, 1)
        hatch = doc.addObject("TechDraw::DrawHatch", "Hatch")
        hatch.Source = (view, ["Face0"])
        hatch.HatchPattern = os.path.join(HERE, "TestHatch.svg")
        lines = doc.addObject("TechDraw::DrawGeomHatch", "Lines")
        lines.Source = (view, ["Face0"])
        pattern = os.path.join(self.dir, "own.pat")
        with open(pattern, "w", encoding="ascii") as out:
            out.write(PATTERN)
        lines.FilePattern = pattern
        lines.NamePattern = "Own"
        lines.ScalePattern = 1.5
        section = doc.addObject("TechDraw::DrawViewSection", "Section")
        page.addView(section)
        section.Source = [source]
        section.BaseView = view
        section.Direction = section.SectionNormal = (0.0, 1.0, 0.0)
        section.SectionOrigin = (5.0, 10.0, 15.0)
        section.CutSurfaceDisplay = "PatHatch"
        section.FileHatchPattern = hatch.HatchPattern
        section.FileGeomPattern = pattern
        section.NameGeomPattern = "Own"
        section.HatchScale = 1.5
        doc.addObject("App::FeatureTest", "After").String = "after"
        doc.recompute()
        return doc

    def says(self, doc):
        view = doc.View
        return {
            "vertices": [(each.Tag, rounded(each.Point)) for each in view.CosmeticVertexes],
            "edges": [(each.Tag, rounded(each.Start), rounded(each.End), rounded(each.Format))
                      for each in view.CosmeticEdges],
            "centre lines": [(each.Tag, each.Type, each.Mode, tuple(each.Faces),
                              rounded(each.Format)) for each in view.CenterLines],
            "formats": [(each.GeomIndex, each.GeomName) for each in view.GeomFormats],
            "projection": tuple(view.ProjectedGeometry),
            "hatch": content(doc.Hatch.SvgIncluded),
            "lines' file": content(doc.Lines.PatIncluded),
            "lines": (doc.Lines.NamePattern, doc.Lines.ScalePattern, doc.Lines.Source[1],
                      doc.Lines.TrimmedLines),
            "section's file": content(doc.Section.PatIncluded),
            "section's picture": content(doc.Section.SvgIncluded),
            "section": (doc.Section.CutSurfaceDisplay, doc.Section.NameGeomPattern,
                        doc.Section.HatchScale, doc.Section.CutHatchLines,
                        tuple(doc.Section.ProjectedGeometry)),
        }

    def testItIsTheSame(self):
        for form in ("file", "folder"):
            with self.subTest(form=form):
                doc = self.made()
                had = self.says(doc)
                self.assertEqual([len(had[kind]) for kind in (
                    "vertices", "edges", "centre lines", "formats")], [1, 2, 1, 1])
                self.assertGreater(had["projection"][0], 0)
                self.assertEqual(had["hatch"], content(os.path.join(HERE, "TestHatch.svg")))
                path = os.path.join(self.dir, "drawing" + (".TStd" if form == "file" else ""))
                if form == "folder":
                    os.makedirs(path)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                for step in ("opened", "edited and saved"):
                    del self.said[:]
                    doc = FreeCAD.openDocument(path)
                    self.assertEqual(self.said, [], step)
                    self.assertEqual(doc.After.String, "after", step)
                    now = self.says(doc)
                    for kind in had:
                        self.assertEqual(now[kind], had[kind], (step, kind))
                    for name in ("View", "Hatch", "Lines", "Section"):
                        self.assertNotIn("cannot be read", doc.getObject(name).getStatusString())
                        doc.getObject(name).Label2 = "edited"
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)


if __name__ == "__main__":
    unittest.main()
