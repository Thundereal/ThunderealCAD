"""Every closed region of a projected view is a face, with the wire joiner
(register 376).

The user, with UseWireJoiner switched on in a top view of a plate: "the
center round corner rectangle is not counted as face, yet the upper two
screw holes are ... the lower two screw holes is not counted as face". The
joiner's face finder (DrawViewPart::findFacesJoined) nests the closed
wires it finds and made a face only of those at an even depth: one at an
odd depth was only its parent's hole. On a projected view every closed
region is a face, and a wire inside one is that face's hole and a face of
its own -- entry 148's ruling, "each region a face, a closed loop inside it
a hole".

The model, as the user's: a plate 100 x 60, a rounded-rectangle pocket in
its middle, two through holes inside the pocket and two outside it; a top
view with the joiner on. Claims:
  - six faces: the plate (its outline, the pocket's and the two outer
    holes': four wires), the pocket's floor (its outline and the two inner
    holes': three wires), and each of the four holes (one wire);
  - the faces tile the plate's outline, each region once: their areas sum
    to the outline's, the plate's and the pocket's what is left of them;
  - a section of the plate across the pocket and the inner holes: what its
    cut opened is the cut's own, not the face finder's -- the same faces
    with the joiner on and off;
  - the same profile drawn in a sketch makes the same faces as its internal
    faces (SketchObject::buildInternals): the two are one rule, Part's
    FaceMakerRing on the joiner's wires -- the same count and wires.
"""

import math
import unittest

import FreeCAD
import Part

from .TechDrawTestUtilities import createPageWithSVGTemplate

V = FreeCAD.Vector
HOLE = 3.0
POCKET = (50.0, 30.0, 40.0, 30.0, 5.0)  # centre x, y; width, height; corner radius
INNER = ((42.0, 30.0), (58.0, 30.0))
OUTER = ((15.0, 10.0), (85.0, 10.0))


def roundedGeometry(cx, cy, w, h, r, z):
    """a rounded rectangle's lines and arcs, in order"""
    x0, x1, y0, y1 = cx - w / 2, cx + w / 2, cy - h / 2, cy + h / 2
    up = V(0, 0, 1)

    def arc(c, a0, a1):
        return Part.ArcOfCircle(Part.Circle(c, up, r), a0, a1)

    return [
        Part.LineSegment(V(x0 + r, y0, z), V(x1 - r, y0, z)),
        arc(V(x1 - r, y0 + r, z), -math.pi / 2, 0.0),
        Part.LineSegment(V(x1, y0 + r, z), V(x1, y1 - r, z)),
        arc(V(x1 - r, y1 - r, z), 0.0, math.pi / 2),
        Part.LineSegment(V(x1 - r, y1, z), V(x0 + r, y1, z)),
        arc(V(x0 + r, y1 - r, z), math.pi / 2, math.pi),
        Part.LineSegment(V(x0, y1 - r, z), V(x0, y0 + r, z)),
        arc(V(x0 + r, y0 + r, z), math.pi, 1.5 * math.pi),
    ]


def roundedRectangle(cx, cy, w, h, r, z):
    return Part.Wire([g.toShape() for g in roundedGeometry(cx, cy, w, h, r, z)])


def plateShape():
    plate = Part.makeBox(100, 60, 5)
    cx, cy, w, h, r = POCKET
    pocket = Part.Face(roundedRectangle(cx, cy, w, h, r, 3.0)).extrude(V(0, 0, 3))
    plate = plate.cut(pocket)
    for x, y in INNER + OUTER:
        plate = plate.cut(Part.makeCylinder(HOLE, 10, V(x, y, -2)))
    return plate.removeSplitter()


def profileSketch(doc):
    """the plate's top seen from above, drawn: its outline, the pocket's and
    the four holes"""
    sk = doc.addObject("Sketcher::SketchObject", "Profile")
    for a, b in ((V(0, 0, 0), V(100, 0, 0)), (V(100, 0, 0), V(100, 60, 0)),
                 (V(100, 60, 0), V(0, 60, 0)), (V(0, 60, 0), V(0, 0, 0))):
        sk.addGeometry(Part.LineSegment(a, b))
    cx, cy, w, h, r = POCKET
    for g in roundedGeometry(cx, cy, w, h, r, 0.0):
        sk.addGeometry(g)
    for x, y in INNER + OUTER:
        sk.addGeometry(Part.Circle(V(x, y, 0), V(0, 0, 1), HOLE))
    sk.MakeInternals = True
    return sk


def pocketArea():
    cx, cy, w, h, r = POCKET
    return w * h - (4 - math.pi) * r * r


class WireJoinerFacesTest(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("TDWireJoinerFaces")
        self.page = createPageWithSVGTemplate(self.doc)
        self.plate = self.doc.addObject("Part::Feature", "Plate")
        self.plate.Shape = plateShape()

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def view(self, joiner):
        v = self.doc.addObject("TechDraw::DrawViewPart", "Top")
        self.page.addView(v)
        v.Source = [self.plate]
        v.Direction = V(0, 0, 1)
        v.ScaleType = "Custom"
        v.Scale = 1.0
        v.UseWireJoiner = joiner
        self.doc.recompute()
        return v

    def faces(self, view):
        return [view.getFaceByIndex(i) for i in range(len(view.getFaceNames()))]

    def testEveryRegionIsAFaceItsInnerLoopsItsHoles(self):
        faces = self.faces(self.view(True))
        wires = sorted(len(f.Wires) for f in faces)
        self.assertEqual(wires, [1, 1, 1, 1, 3, 4],
                         "six faces: four holes, the pocket's floor with two holes, the plate "
                         "with three")
        hole = math.pi * HOLE * HOLE
        areas = sorted(f.Area for f in faces)
        for a in areas[:4]:
            self.assertAlmostEqual(a, hole, delta=0.05 * hole, msg="a hole is a face")
        self.assertAlmostEqual(areas[4], pocketArea() - 2 * hole, delta=1.0,
                               msg="the pocket's floor, less its two holes")
        self.assertAlmostEqual(areas[5], 6000.0 - pocketArea() - 2 * hole, delta=1.0,
                               msg="the plate, less the pocket and its two holes")
        self.assertAlmostEqual(sum(areas), 6000.0, delta=1.0,
                               msg="the faces tile the plate's outline, each region once")

    def testTheSketchOfTheProfileMakesTheSameFaces(self):
        sk = profileSketch(self.doc)
        view = self.view(True)
        self.doc.recompute()
        sketched = sorted(len(f.Wires) for f in sk.InternalShape.Faces)
        drawn = sorted(len(f.Wires) for f in self.faces(view))
        self.assertEqual(sketched, drawn, "the sketch's internal faces and the view's faces")
        self.assertEqual(sorted(round(f.Area, 1) for f in sk.InternalShape.Faces),
                         sorted(round(f.Area, 1) for f in self.faces(view)),
                         "... the same regions")

    def testASectionsCutIsNotTheFaceFinders(self):
        cut = {}
        for joiner in (False, True):
            base = self.view(joiner)
            section = self.doc.addObject("TechDraw::DrawViewSection", "Section")
            self.page.addView(section)
            section.BaseView = base
            section.Source = [self.plate]
            section.SectionNormal = V(0, -1, 0)
            section.Direction = V(0, -1, 0)
            section.SectionOrigin = V(50, 30, 2.5)
            section.ScaleType = "Custom"
            section.Scale = 1.0
            section.UseWireJoiner = joiner
            self.doc.recompute()
            faces = section.getCutFaces().Faces
            cut[joiner] = (len(faces), round(sum(f.Area for f in faces), 3))
            FreeCAD.Console.PrintLog("376 section, joiner %s: %d faces found, cut %s\n" % (
                joiner, len(section.getFaceNames()), cut[joiner]))
            self.doc.removeObject(section.Name)
            self.doc.removeObject(base.Name)
            self.doc.recompute()
        self.assertTrue(cut[True][0] > 0, "the section cut something")
        self.assertEqual(cut[True], cut[False],
                         "the cut's faces the same with the joiner on and off")


if __name__ == "__main__":
    unittest.main()
