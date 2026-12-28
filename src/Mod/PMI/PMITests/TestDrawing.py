# SPDX-License-Identifier: LGPL-2.1-or-later
"""The 3D model's PMI in a drawing (docs/GDandT.md sec 9, P4): Import Model
Annotations, headless (TechDrawPMI).

The Body of TestModel -- a 40 x 20 x 10 box with a through hole of radius 3
at (20, 10) -- placed off the origin, with a flatness on its top, a position
on its hole and a note, all in planes facing up; datum A on its bottom and B
on its left. A page with the Body seen from the top: what faces the view and
whose feature it shows comes in, linked, its leader on the feature, standing
where the 3D view shows it; again, it follows the model and keeps the user's
moves.
"""

import math
import os
import shutil
import tempfile
import time
import unittest

import FreeCAD as App
import Part

try:
    import TechDraw  # noqa: F401
    import TechDrawPMI
except ImportError:
    TechDrawPMI = None

from PMITests.TestModel import BOTTOM, HOLE, LEFT, RIGHT, TOP, face_at, needs_part_design

V = App.Vector


def wait_for(view, seconds=20.0):
    """The view's projection: done when it names its edges -- at once headless,
    where it runs in place; in the GUI once its thread's end is delivered"""
    from PySide import QtCore

    end = time.time() + seconds
    while time.time() < end:
        if view.getEdgeNames():
            return True
        loop = QtCore.QEventLoop()
        QtCore.QTimer.singleShot(50, loop.quit)
        loop.exec_()
    return False


@unittest.skipIf(TechDrawPMI is None, "TechDraw is not built")
@needs_part_design
class TestImportModelAnnotations(unittest.TestCase):
    def setUp(self):
        doc = self.doc = App.newDocument("PMIDrawing")
        self.addCleanup(App.closeDocument, doc.Name)
        body = self.body = doc.addObject("PartDesign::Body", "Body")
        box = doc.addObject("PartDesign::AdditiveBox", "Box")
        body.addObject(box)
        box.Length, box.Width, box.Height = 40, 20, 10
        hole = doc.addObject("PartDesign::SubtractiveCylinder", "Hole")
        body.addObject(hole)
        hole.Radius, hole.Height = 3, 10
        hole.Placement = App.Placement(V(20, 10, 0), App.Rotation())
        # Off the origin: the callouts are the Body's, the view the document's
        body.Placement = App.Placement(V(100, 50, 5), App.Rotation())
        pset = doc.addObject("PMI::AnnotationSet", "PMI")
        body.addObject(pset)
        doc.recompute()
        solid = body.SolidBodies[0]

        def add(kind, name, **props):
            o = doc.addObject("PMI::" + kind, name)
            pset.addObject(o)
            for k, v in props.items():
                setattr(o, k, v)
            return o

        def feat(p):
            return add("TolerancedFeature", "Feature",
                       References=[(solid, [face_at(solid.Shape, p)])])

        up = App.Rotation()
        add("Datum", "DatumA", Letter="A", Feature=feat(BOTTOM))
        add("Datum", "DatumB", Letter="B", Feature=feat(LEFT))
        add("GeometricTolerance", "Flatness", Characteristic="Flatness", Value=0.05,
            Feature=feat(TOP), Plane=App.Placement(V(5, 25, 10), up))
        drf = add("DatumReferenceFrame", "DRF", Compartments=["A", "B"])
        add("GeometricTolerance", "Position", Characteristic="Position", Value=0.1,
            ZoneShape="Diameter", Feature=feat(HOLE), DatumSystem=drf,
            Plane=App.Placement(V(28, 14, 10), up))
        add("Note", "Note", Text=["BREAK EDGES"], Feature=feat(V(35, 15, 10)),
            Plane=App.Placement(V(30, -8, 10), up))
        add("Dimension", "HoleSize", Type="Diameter", Features=[feat(HOLE)], Upper=0.1,
            Lower=0.0, DecimalPlaces=1, Plane=App.Placement(V(26, 4, 10), up))
        sides = [face_at(solid.Shape, LEFT), face_at(solid.Shape, RIGHT)]
        add("Dimension", "Width", Type="Width", Upper=0.2, Lower=-0.2,
            Features=[add("TolerancedFeature", "Feature", References=[(solid, sides)])],
            Plane=App.Placement(V(20, 24, 10), up))
        doc.recompute()
        self.page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        # A sheet with a size: without one every view is "larger than page"
        template.Template = App.getResourceDir() + "Mod/TechDraw/Templates/A4_Landscape_blank.svg"
        self.page.Template = template
        view = self.view = doc.addObject("TechDraw::DrawViewPart", "Top")
        self.page.addView(view)
        view.Source = [body]
        view.Direction = V(0, 0, 1)
        view.XDirection = V(1, 0, 0)
        view.ScaleType = "Custom"
        view.Scale = 2.0
        doc.recompute()
        self.assertTrue(wait_for(view), "the view never projected")

    def imported(self):
        return {o.Source.Name: o for o in self.doc.Objects
                if o.isDerivedFrom("TechDraw::DrawPMICallout") and o.Source}

    def dimensions(self):
        return {o.Source.Name: o for o in self.doc.Objects
                if o.isDerivedFrom("TechDraw::DrawViewDimension") and o.Source}

    def test_what_faces_the_view_and_shows(self):
        made, updated, removed = TechDrawPMI.importAnnotations(self.view)
        got = self.imported()
        # A on the bottom is hidden from the top; B on the left does not
        # face the view
        self.assertEqual(sorted(got), ["Flatness", "Note", "Position"])
        self.assertEqual((len(made), updated, removed), (5, [], []))
        for c in got.values():
            self.assertEqual(c.SourceView, self.view)
            self.assertIn(c, self.page.Views)
        # Everything asked for: B too, its feature's top edge seen; A still not:
        # it is seen from behind, and its outline is the top's
        TechDrawPMI.importAnnotations(self.view, every=True)
        got = self.imported()
        self.assertEqual(sorted(got), ["DatumB", "Flatness", "Note", "Position"])
        self.assertEqual(got["DatumB"].EndType, "Filled Triangle")
        self.assertEqual(got["Position"].EndType, "Filled Arrow")
        self.assertEqual(got["Flatness"].EndType, "Dot")

    def test_a_hole_is_pointed_at_its_centre(self):
        """The position's leader ends on the hole's rim, on the frame's side,
        pointed at its centre"""
        TechDrawPMI.importAnnotations(self.view)
        c = self.imported()["Position"]
        rim = next(self.view.getEdgeByIndex(i)
                   for i, (name, _source, _index) in enumerate(self.view.getEdgeNames())
                   if ";HLR:V" in name
                   and isinstance(self.view.getEdgeByIndex(i).Curve, Part.Circle))
        tip = V(c.OriginX.Value, c.OriginY.Value, 0)
        self.assertLess(rim.distToShape(Part.Vertex(tip))[0], 1e-6)
        out = tip - rim.Curve.Center
        frame = V(c.X.Value, c.Y.Value, 0) - rim.Curve.Center
        self.assertLess(out.cross(frame).Length, 1e-6 * frame.Length)
        self.assertGreater(out.dot(frame), 0)
        self.assertEqual(list(c.ImportOffset),
                         [c.X.Value - c.OriginX.Value, c.Y.Value - c.OriginY.Value])

    def test_leaders_and_dimensions_clear(self):
        """No leader crosses a frame, nor a dimension's lines or another leader --
        the part's own outline it does, from a frame outside to a hole or a
        face; each from the middle of its frame's side nearer its end, as
        TechDraw draws it -- and no dimension's lines, from what it measures out
        to its text, cross a frame"""
        TechDrawPMI.importAnnotations(self.view)
        scale = self.view.getScale()
        got = self.imported()
        boxes = {n: TechDrawPMI._box(c, scale) for n, c in got.items()}
        leaders = {}
        for name, c in got.items():
            # From the middle of the frame's side nearer its end
            b = boxes[name]
            tip = (c.OriginX.Value * scale, c.OriginY.Value * scale)
            seg = TechDrawPMI._leader(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                                      (b[2] - b[0], b[3] - b[1]), tip)
            self.assertIsNotNone(seg, name)
            self.assertFalse([o for o, s in leaders.items() if TechDrawPMI._crosses(*seg, *s)],
                             name)
            leaders[name] = seg
            self.assertFalse([o for o, ob in boxes.items()
                              if o != name and TechDrawPMI._clip(ob, *seg)], name)
        dims = [d for d in self.doc.Objects
                if d.isDerivedFrom("TechDraw::DrawViewDimension") and d.Source]
        self.assertEqual(sorted(d.Source.Name for d in dims), ["HoleSize", "Width"])
        for d in dims:
            size = TechDrawPMI._text_size(d.Source, d.Type)
            segs = TechDrawPMI._dimension_lines(self.view, list(d.References2D[0][1]), d.Type,
                                                (d.X.Value, d.Y.Value), size, scale)
            self.assertTrue(segs, d.Source.Name)
            self.assertFalse([o for o, b in boxes.items()
                              if any(TechDrawPMI._clip(b, p, q) for p, q in segs)],
                             d.Source.Name)

    def test_clear_of_each_other_and_of_the_lines(self):
        """On paper the frames keep the 3D view's places where those are clear;
        where one would stand on another or on the view's lines it goes to the
        nearest place that is not"""
        import PMI

        TechDrawPMI.importAnnotations(self.view)
        scale = self.view.getScale()
        height = TechDrawPMI._height()
        lines = []
        for i, (name, _source, _index) in enumerate(self.view.getEdgeNames()):
            if ";HLR:V" in name:
                pts = [(p.x * scale, -p.y * scale)
                       for p in self.view.getEdgeByIndex(i).discretize(Deflection=0.05)]
                lines += list(zip(pts, pts[1:]))
        self.assertTrue(lines, "no visible edge named as the view names them")
        boxes = {}
        for name, c in self.imported().items():
            x0, y0, x1, y1 = PMI.extent(c.Source, height)
            x, y = c.X.Value * scale, c.Y.Value * scale
            boxes[name] = (x - (x1 - x0) / 2, y - (y1 - y0) / 2,
                           x + (x1 - x0) / 2, y + (y1 - y0) / 2)
        self.assertEqual(len(boxes), 3)
        names = sorted(boxes)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                self.assertFalse(TechDrawPMI._overlap(boxes[a], boxes[b]), (a, b))
            for seg in lines:
                self.assertFalse(TechDrawPMI._clip(boxes[a], *seg), (a, seg))

    def test_again_it_follows_the_model_and_keeps_moves(self):
        TechDrawPMI.importAnnotations(self.view)
        got = self.imported()
        moved = got["Flatness"]
        moved.X = moved.X.Value + 7
        offset = (moved.X.Value - moved.OriginX.Value, moved.Y.Value - moved.OriginY.Value)
        before = {n: (c.X.Value, c.Y.Value) for n, c in got.items()}
        made, updated, removed = TechDrawPMI.importAnnotations(self.view)
        self.assertEqual((made, len(updated), removed), ([], 5, []))
        got = self.imported()
        self.assertEqual(sorted(got), ["Flatness", "Note", "Position"])
        # The moved one where the user put it; the others where they were
        self.assertEqual((got["Flatness"].X.Value - got["Flatness"].OriginX.Value,
                          got["Flatness"].Y.Value - got["Flatness"].OriginY.Value), offset)
        for n in ("Note", "Position"):
            self.assertAlmostEqual(got[n].X.Value, before[n][0], places=9)
            self.assertAlmostEqual(got[n].Y.Value, before[n][1], places=9)
        # The note's 3D object gone: its callout goes with it
        self.doc.removeObject("Note")
        self.doc.recompute()
        made, updated, removed = TechDrawPMI.importAnnotations(self.view)
        self.assertEqual(len(removed), 1)
        self.assertEqual(sorted(self.imported()), ["Flatness", "Position"])
        self.assertEqual([o for o in self.doc.Objects
                          if o.isDerivedFrom("TechDraw::DrawPMICallout") and not o.Source], [])

    def test_a_width_taken_along_its_line_comes_where_it_is(self):
        """Its value taken along its line in 3D, the width comes into the drawing
        with its text there, not in the middle of its line"""
        TechDrawPMI.importAnnotations(self.view)
        middle = self.dimensions()["Width"].X.Value
        width = self.doc.getObject("Width")
        width.Plane = App.Placement(V(8, 0, 0), App.Rotation()).multiply(width.Plane)
        self.doc.recompute()
        TechDrawPMI.importAnnotations(self.view, replace=True)
        d = self.dimensions()["Width"]
        self.assertAlmostEqual(d.X.Value - middle, 8 * self.view.getScale(), delta=0.01)
        self.assertAlmostEqual(d.getRawValue(), 40.0, places=6)

    def aslant(self, d, view):
        """The line of a dimension drawn at two angles, on paper: from corner to
        corner along the extension lines, its length and its angle"""
        a, b = [view.getVertexByIndex(int(s[6:])).Point for s in TechDrawPMI._subs(d)]
        line, out = [V(math.cos(math.radians(t)), math.sin(math.radians(t)), 0)
                     for t in (d.LineAngle, d.ExtensionAngle)]
        across = (b - a).cross(out).z / line.cross(out).z
        return abs(across)

    def test_lengths_in_a_slanted_pmi_view(self):
        """A PMI view looking from a slant: a width and an edge's length come
        axonometric, with the 3D one's number and tolerance, on the 3D one's own
        lines; a hole's diameter stays out and is said. Synced after the view
        turned they are the same ones, at their new angles, one moved by hand
        where it was put; from the top, plain ones"""
        pset, width = self.doc.getObject("PMI"), self.doc.getObject("Width")
        solid = self.body.SolidBodies[0]
        edge = next(i for i, e in enumerate(solid.Shape.Edges, 1)
                    if e.Length == 10 and all(v.Point.x < 1e-6 and v.Point.y < 1e-6
                                              for v in e.Vertexes))
        height = self.doc.addObject("PMI::Dimension", "Height")
        pset.addObject(height)
        height.Type = "CurveLength"
        height.References = [(solid, ["Edge%d" % edge])]
        hole = self.doc.getObject("HoleSize")
        pview = self.doc.addObject("PMI::View", "Slant")
        pset.addObject(pview)
        pview.Standard = "Isometric"
        self.doc.recompute()
        for o in (width, height, hole):
            o.AutoPlace = False
            o.Views = [pview]
        self.doc.recompute()
        self.assertAlmostEqual(height.Nominal.Value, 10.0, places=6)
        page, (view,) = TechDrawPMI.pageFromViews([pview], annotate=False)
        got = TechDrawPMI.importAnnotations(view)
        self.assertEqual([(o.Name, why) for o, why in got.left],
                         [("HoleSize", TechDrawPMI.NOT_TRUE)])
        dims = {d.Source.Name: d for d in got[0]}
        self.assertEqual(sorted(dims), ["Height", "Width"])
        self.doc.recompute()

        def right():
            for name, axis in (("Width", V(1, 0, 0)), ("Height", V(0, 0, 1))):
                d, src = dims[name], self.doc.getObject(name)
                self.assertEqual((d.Type, d.AngleOverride), ("Distance", True), name)
                self.assertAlmostEqual(d.getRawValue(), src.Nominal.Value, places=6)
                p = view.projectPoint(axis, False) - view.projectPoint(V(), False)
                angle = math.degrees(math.atan2(p.y, p.x)) % 180
                self.assertAlmostEqual(d.LineAngle, angle, places=4, msg=name)
                # As long on paper as the view shows what it measures
                self.assertAlmostEqual(self.aslant(d, view), src.Nominal.Value
                                       * math.hypot(p.x, p.y), places=4, msg=name)

        right()
        self.assertAlmostEqual(dims["Width"].OverTolerance.Value, width.Upper.Value, places=9)
        # Turned, and synced: the same ones, one stays where it was put
        dims["Height"].X, dims["Height"].Y = 33.0, -21.0
        # to an angle of no standard view: 20 deg about, 35 deg over the ground
        pview.Camera = App.Placement(V(), App.Rotation(V(0, 0, 1), 20).multiply(
            App.Rotation(V(1, 0, 0), 55)))
        self.doc.recompute()
        names = {n: d.Name for n, d in dims.items()}
        TechDrawPMI.syncViews([view], annotate=False)
        got = TechDrawPMI.importAnnotations(view)
        self.doc.recompute()
        self.assertEqual({d.Source.Name: d.Name for d in got[0] + got[1]}, names)
        right()
        self.assertAlmostEqual(dims["Height"].X.Value, 33.0, places=6)
        self.assertAlmostEqual(dims["Height"].Y.Value, -21.0, places=6)
        # Its plane seen on edge, the width's extension lines stand square to it
        width.Plane = App.Placement(V(20, -9, 10), App.Rotation(V(1, 0, 0), 55 - 90))
        self.doc.recompute()
        TechDrawPMI.importAnnotations(view)
        self.doc.recompute()
        right()
        normal = pview.Camera.Rotation.inverted().multVec(
            width.Plane.Rotation.multVec(V(0, 0, 1)))
        self.assertAlmostEqual(dims["Width"].ExtensionAngle,
                               math.degrees(math.atan2(normal.y, normal.x)) % 180, places=3)
        # From the top: the width true, the height looked at along itself
        pview.Standard = "Top"
        self.doc.recompute()
        TechDrawPMI.syncViews([view], annotate=False)
        TechDrawPMI.importAnnotations(view)
        self.doc.recompute()
        d = self.doc.getObject(names["Width"])
        self.assertEqual((d.Type, d.AngleOverride), ("DistanceX", False))
        self.assertAlmostEqual(d.getRawValue(), 40.0, places=6)
        self.assertIsNone(self.doc.getObject(names["Height"]))

    def test_dimensions_linked_one_value(self):
        """The hole's diameter seen end-on and the width between the left and
        right faces seen edge-on come in as TechDraw dimensions on those
        edges, measuring them, their tolerance the 3D one's either way"""
        TechDrawPMI.importAnnotations(self.view)
        got = self.dimensions()
        self.assertEqual(sorted(got), ["HoleSize", "Width"])
        hole, width = got["HoleSize"], got["Width"]
        self.assertEqual(hole.Type, "Diameter")
        self.assertEqual(width.Type, "DistanceX")
        self.assertEqual((len(TechDrawPMI._subs(hole)), len(TechDrawPMI._subs(width))), (1, 2))
        self.doc.recompute()
        self.assertAlmostEqual(hole.getRawValue(), 6.0, places=6)
        self.assertAlmostEqual(width.getRawValue(), 40.0, places=6)
        # Its tolerance and decimals the 3D one's
        self.assertAlmostEqual(hole.OverTolerance.Value, 0.1, places=9)
        self.assertAlmostEqual(hole.UnderTolerance.Value, 0.0, places=9)
        self.assertFalse(hole.EqualTolerance)
        self.assertRegex(hole.FormatSpec, r"%\.1[a-zA-Z]")
        # +0.1 under the diameter's value, not a second diameter sign
        self.assertTrue(hole.FormatSpecOverTolerance.startswith("%+.1"),
                        hole.FormatSpecOverTolerance)
        self.assertTrue(width.EqualTolerance)
        self.assertAlmostEqual(width.OverTolerance.Value, 0.2, places=9)
        # Changed in 3D, the drawing follows
        src = hole.Source
        src.Upper = 0.05
        self.doc.recompute()
        self.assertAlmostEqual(hole.OverTolerance.Value, 0.05, places=9)
        src.Fit = "H7"
        self.doc.recompute()
        self.assertTrue(hole.FormatSpec.endswith(" H7"), hole.FormatSpec)
        self.assertEqual(hole.OverTolerance.Value, 0.0)
        # Edited in the drawing, the 3D one changes: one value; a tolerance
        # typed in replaces the fit
        hole.OverTolerance = 0.08
        self.assertAlmostEqual(src.Upper.Value, 0.08, places=9)
        self.assertEqual(src.Fit, "")
        hole.TheoreticalExact = True
        self.assertTrue(src.Basic)
        self.doc.recompute()
        self.assertEqual(hole.OverTolerance.Value, 0.0)
        src.Basic = False
        self.doc.recompute()
        self.assertFalse(hole.TheoreticalExact)
        self.assertAlmostEqual(hole.OverTolerance.Value, 0.08, places=9)
        # Again: none made twice, the user's place kept
        width.X = width.X.Value + 5
        x = width.X.Value
        made, updated, removed = TechDrawPMI.importAnnotations(self.view)
        self.assertEqual(sorted(self.dimensions()), ["HoleSize", "Width"])
        self.assertEqual(made, [])
        self.assertEqual(self.dimensions()["Width"].X.Value, x)
        # Its 3D one gone: it stays, a plain dimension
        self.doc.removeObject("Width")
        self.doc.recompute()
        TechDrawPMI.importAnnotations(self.view)
        self.assertEqual(sorted(self.dimensions()), ["HoleSize"])
        self.assertEqual(len([o for o in self.doc.Objects
                              if o.isDerivedFrom("TechDraw::DrawViewDimension")]), 2)

    def test_a_page_from_pmi_views(self):
        """Two PMI views, the top and the front, each showing its own: a page
        with a part view for each, looking as its camera does, named after
        it, at a standard scale on the sheet, with what it shows imported --
        whatever its plane -- and nothing it does not"""
        pset = self.doc.getObject("PMI")

        def pmi_view(name, standard):
            v = self.doc.addObject("PMI::View", name)
            pset.addObject(v)
            v.Standard = standard
            return v

        top, front = pmi_view("TopView", "Top"), pmi_view("FrontView", "Front")
        for name in ("Flatness", "Position", "HoleSize"):
            self.doc.getObject(name).Views = [top]
        # The datum on the bottom, seen edge-on from the front
        self.doc.getObject("DatumA").Views = [front]
        self.doc.recompute()
        page, views = TechDrawPMI.pageFromViews([top, front])
        self.assertIsNot(page, self.page)
        self.assertEqual([v.Label for v in views], ["PMI Drawing", "PMI Drawing001"])
        self.assertEqual([v.Caption for v in views], ["TopView", "FrontView"])
        self.assertEqual([v.PMIView for v in views], [top, front])
        dt, df = views
        self.assertTrue(dt.Direction.isEqual(V(0, 0, 1), 1e-9), dt.Direction)
        self.assertTrue(df.Direction.isEqual(V(0, -1, 0), 1e-9), df.Direction)
        self.assertTrue(df.XDirection.isEqual(V(1, 0, 0), 1e-9), df.XDirection)
        # One standard scale, the views apart and on the sheet
        scale = page.Scale
        self.assertTrue(any(abs(scale - k * 10.0**e) < 1e-12
                            for e in range(-4, 4) for k in (1, 2, 5)), scale)
        self.assertEqual({v.getScale() for v in views}, {scale})
        width, height = page.Template.Width.Value, page.Template.Height.Value
        boxes = []
        for v in views:
            w, h = 40 * scale, 20 * scale  # the box from either side, or less
            box = (v.X.Value - w / 2, v.Y.Value - h / 2, v.X.Value + w / 2, v.Y.Value + h / 2)
            self.assertTrue(0 <= box[0] and box[2] <= width and 0 <= box[1]
                            and box[3] <= height, box)
            boxes.append(box)
        self.assertFalse(TechDrawPMI._overlap(boxes[0], boxes[1]), (boxes, scale, width, height))
        # Each with what it shows, the datum though its plane is not the view's
        on = {v.Name: sorted(c.Source.Name for c in self.doc.Objects
                             if c.isDerivedFrom("TechDraw::DrawPMICallout")
                             and c.SourceView == v)
              for v in views}
        self.assertEqual(on, {dt.Name: ["Flatness", "Position"], df.Name: ["DatumA"]})
        # The datum on the bottom, its leader to the bottom line: y up below
        # the middle (the top view, the part symmetric in it, cannot tell)
        datum = [c for c in self.doc.Objects if c.isDerivedFrom("TechDraw::DrawPMICallout")
                 and c.SourceView == df][0]
        self.assertAlmostEqual(datum.OriginY.Value, -5.0, places=6)
        # Square to it, its triangle flat on the line: the leader straight
        # down from the middle of the frame's side nearer it
        b = TechDrawPMI._box(datum, scale)
        tip = (datum.OriginX.Value * scale, datum.OriginY.Value * scale)
        seg = TechDrawPMI._leader(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                                  (b[2] - b[0], b[3] - b[1]), tip)
        self.assertIsNotNone(seg)
        self.assertAlmostEqual(seg[0][0], seg[1][0], places=6)
        # Moved, it stays, and its leader square to the line from there
        datum.X = datum.X.Value - 3.0
        self.doc.recompute()
        TechDrawPMI.importAnnotations(df)
        b = TechDrawPMI._box(datum, scale)
        tip = (datum.OriginX.Value * scale, datum.OriginY.Value * scale)
        seg = TechDrawPMI._leader(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                                  (b[2] - b[0], b[3] - b[1]), tip)
        self.assertAlmostEqual(seg[0][0], seg[1][0], places=6)
        at = (datum.X.Value, datum.OriginX.Value)
        TechDrawPMI.importAnnotations(df)
        self.assertEqual((datum.X.Value, datum.OriginX.Value), at)
        # Every frame on the sheet, clear of the title block and of the
        # other view
        for v in views:
            bounds, others = TechDrawPMI._sheet(v)
            for c in self.doc.Objects:
                if not (c.isDerivedFrom("TechDraw::DrawPMICallout") and c.SourceView == v):
                    continue
                b = TechDrawPMI._box(c, scale)
                self.assertTrue(bounds[0] <= b[0] and b[2] <= bounds[2] and bounds[1] <= b[1]
                                and b[3] <= bounds[3], (c.Label, b, bounds))
                self.assertEqual([o for o in others if TechDrawPMI._overlap(b, o)], [],
                                 c.Label)
        dims = [d for d in self.doc.Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")]
        self.assertEqual([(d.Source.Name, d.References2D[0][0]) for d in dims],
                         [("HoleSize", dt)])
        # Again: the same, nothing more -- the note is not the view's
        made, _updated, _removed = TechDrawPMI.importAnnotations(dt)
        self.assertEqual(made, [])

    def test_a_clipped_view_is_a_section(self):
        """A PMI view from the top clipped at half height: a section view cut
        there, the top taken away, on a base view from the front seeing the
        cut edge-on; on it what the view shows of the hole, not the flatness
        of the top it no longer has"""
        pset = self.doc.getObject("PMI")
        cut = self.doc.addObject("PMI::View", "CutView")
        pset.addObject(cut)
        cut.Standard = "Top"
        cut.Clip = True
        # The document's, as the camera is: the Body is at (100, 50, 5)
        cut.ClipPlane = App.Placement(V(120, 60, 10), App.Rotation())
        for name in ("Flatness", "Position", "HoleSize"):
            self.doc.getObject(name).Views = [cut]
        self.doc.recompute()
        page, views = TechDrawPMI.pageFromViews([cut])
        self.assertEqual(len(views), 1)
        sec = views[0]
        self.assertTrue(sec.isDerivedFrom("TechDraw::DrawViewSection"), sec.TypeId)
        base = sec.BaseView
        self.assertEqual(base.Label, "PMI Drawing Base")
        self.assertTrue(base.Direction.isEqual(V(0, -1, 0), 1e-9), base.Direction)
        self.assertTrue(sec.SectionNormal.isEqual(V(0, 0, 1), 1e-9), sec.SectionNormal)
        # The Body is at z 5: the cut at 10, the part below it kept
        self.assertAlmostEqual(sec.SectionOrigin.z, 10.0, places=9)
        box = sec.getCutPieces().BoundBox
        self.assertAlmostEqual(box.ZMin, 5.0, places=6)
        self.assertAlmostEqual(box.ZMax, 10.0, places=6)
        self.assertEqual(sorted(o.Label for o in page.Views
                                if o.isDerivedFrom("TechDraw::DrawViewPart")),
                         ["PMI Drawing", "PMI Drawing Base"])
        on = sorted(c.Source.Name for c in self.doc.Objects
                    if c.isDerivedFrom("TechDraw::DrawPMICallout") and c.SourceView == sec)
        self.assertEqual(on, ["Position"])
        dims = [d for d in self.doc.Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")]
        self.assertEqual([(d.Source.Name, d.References2D[0][0]) for d in dims],
                         [("HoleSize", sec)])
        self.doc.recompute()
        self.assertAlmostEqual(dims[0].getRawValue(), 6.0, places=6)

    def test_a_page_follows_its_pmi_views_cameras(self):
        """A page from the top and the front PMI views, their cameras changed
        after: the top turned a quarter about itself, the front made the
        right. Each drawing view is out of sync, says what would change, and
        synced looks as its camera does, with what it shows imported again
        -- the dimension placed anew, the datum on the line it sits on now.
        The page's scale stays; synced again, nothing changes"""
        pset = self.doc.getObject("PMI")

        def pmi_view(name, standard):
            v = self.doc.addObject("PMI::View", name)
            pset.addObject(v)
            v.Standard = standard
            return v

        top, front = pmi_view("TopView", "Top"), pmi_view("FrontView", "Front")
        for name in ("Flatness", "Position", "HoleSize"):
            self.doc.getObject(name).Views = [top]
        self.doc.getObject("DatumA").Views = [front]
        self.doc.recompute()
        page, views = TechDrawPMI.pageFromViews([top, front])
        dt, df = views
        self.assertEqual(TechDrawPMI.pmiViews([page]), views)
        self.assertEqual([TechDrawPMI.outOfSync(v) for v in views], [[], []])
        self.assertEqual(TechDrawPMI.syncViews([page]), ([], []))

        def on():
            return {v.Name: sorted(c.Source.Name for c in self.doc.Objects
                                   if c.isDerivedFrom("TechDraw::DrawPMICallout")
                                   and c.SourceView == v)
                    for v in views}

        shown = on()
        scale = page.Scale
        top.Camera = App.Placement(top.Camera.Base,
                                   top.Camera.Rotation.multiply(App.Rotation(V(0, 0, 1), 90)))
        front.Standard = "Right"
        self.doc.recompute()
        self.assertEqual(sorted(p for _o, p, _v in TechDrawPMI.outOfSync(dt)), ["XDirection"])
        self.assertEqual(sorted(p for _o, p, _v in TechDrawPMI.outOfSync(df)),
                         ["Direction", "XDirection"])
        synced, left = TechDrawPMI.syncViews([page])
        self.assertEqual((synced, left), ([dt, df], []))
        self.assertTrue(dt.Direction.isEqual(V(0, 0, 1), 1e-9), dt.Direction)
        self.assertTrue(dt.XDirection.isEqual(V(0, 1, 0), 1e-9), dt.XDirection)
        self.assertTrue(df.Direction.isEqual(V(1, 0, 0), 1e-9), df.Direction)
        self.assertEqual(page.Scale, scale)
        self.assertEqual(on(), shown)
        # The datum on the bottom line, seen from the right as from the front
        datum = [c for c in self.doc.Objects if c.isDerivedFrom("TechDraw::DrawPMICallout")
                 and c.SourceView == df][0]
        self.assertAlmostEqual(datum.OriginY.Value, -5.0, places=6)
        # The hole's diameter, measured on the turned view, placed on the sheet
        dims = [d for d in self.doc.Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")]
        self.assertEqual([(d.Source.Name, d.References2D[0][0]) for d in dims],
                         [("HoleSize", dt)])
        self.doc.recompute()
        self.assertAlmostEqual(dims[0].getRawValue(), 6.0, places=6)
        bounds, _others = TechDrawPMI._sheet(dt)
        # On paper from the view's middle, as the bounds are
        x, y = dims[0].X.Value, dims[0].Y.Value
        self.assertTrue(bounds[0] <= x <= bounds[2] and bounds[1] <= y <= bounds[3],
                        (x, y, bounds))
        self.assertEqual([TechDrawPMI.outOfSync(v) for v in views], [[], []])
        self.assertEqual(TechDrawPMI.syncViews([page]), ([], []))

    def test_a_page_out_of_sync_says_so(self):
        """A page from a PMI view whose camera changed after is marked once
        the document is recomputed -- PMIOutOfSync, which its tree icon shows
        -- and no longer once synced; nothing is drawn again by itself
        (docs/GDandT.md sec 10.29: nothing told the user)"""
        pset = self.doc.getObject("PMI")
        top = self.doc.addObject("PMI::View", "TopView")
        pset.addObject(top)
        top.Standard = "Top"
        self.doc.getObject("Flatness").Views = [top]
        self.doc.recompute()
        page, (dt,) = TechDrawPMI.pageFromViews([top])
        self.doc.recompute()
        self.assertFalse(getattr(page, "PMIOutOfSync", False))
        before = App.Vector(dt.XDirection)
        top.Camera = App.Placement(top.Camera.Base,
                                   top.Camera.Rotation.multiply(App.Rotation(V(0, 0, 1), 90)))
        self.doc.recompute()
        self.assertTrue(getattr(page, "PMIOutOfSync", False))
        # Said, not done: the drawing view looks as it did
        self.assertTrue(dt.XDirection.isEqual(before, 1e-9), dt.XDirection)
        self.assertEqual(TechDrawPMI.markOutOfSync(self.doc), [page])
        TechDrawPMI.syncViews([page])
        self.assertFalse(page.PMIOutOfSync)
        self.assertEqual(TechDrawPMI.markOutOfSync(self.doc), [])

    def test_a_page_follows_what_its_pmi_view_holds(self):
        """An annotation put into a PMI view, or taken out of it, after its page
        was made: the page is marked, and a sync brings it or takes it off, all
        else left where it is (register 1162: a sync said that nothing had
        changed). One the user deleted from the page stays away, and the page is
        not marked for it; Import Model Annotations brings it back"""
        doc = self.doc
        doc.UndoMode = 1
        pset = doc.getObject("PMI")
        top = doc.addObject("PMI::View", "TopView")
        pset.addObject(top)
        top.Standard = "Top"
        flat, pos, size = (doc.getObject(n) for n in ("Flatness", "Position", "HoleSize"))
        flat.Views = [top]
        doc.recompute()
        page, (dt,) = TechDrawPMI.pageFromViews([top])
        doc.recompute()

        def on():
            return sorted(o.Source.Name for o in page.Views if getattr(o, "Source", None)
                          in (flat, pos, size))

        def mark(source):
            return [o for o in page.Views if getattr(o, "Source", None) == source][0]

        def marked():
            return bool(getattr(page, "PMIOutOfSync", False))

        self.assertEqual((on(), marked()), (["Flatness"], False))
        # moved by hand: it is to stay there
        mark(flat).X = mark(flat).X.Value + 7
        doc.recompute()
        stood = (mark(flat).X.Value, mark(flat).Y.Value)

        pos.Views, size.Views = [top], [top]
        doc.recompute()
        self.assertTrue(marked())
        self.assertEqual(on(), ["Flatness"])
        steps = doc.UndoCount
        doc.openTransaction("Sync")
        self.assertEqual(TechDrawPMI.syncViews([page]), ([dt], []))
        doc.commitTransaction()
        self.assertEqual((on(), marked()), (["Flatness", "HoleSize", "Position"], False))
        self.assertEqual((mark(flat).X.Value, mark(flat).Y.Value), stood)
        self.assertEqual(TechDrawPMI.syncViews([page]), ([], []))
        self.assertEqual(doc.UndoCount, steps + 1)
        doc.undo()
        doc.recompute()
        self.assertEqual(on(), ["Flatness"])
        self.assertEqual(TechDrawPMI.markOutOfSync(doc), [page])
        doc.redo()
        doc.recompute()
        self.assertEqual((on(), TechDrawPMI.markOutOfSync(doc)),
                         (["Flatness", "HoleSize", "Position"], []))

        # deleted from the page by hand: it stays away, whatever else comes or
        # goes and however the view turns
        doc.removeObject(mark(pos).Name)
        doc.recompute()
        self.assertEqual((on(), marked()), (["Flatness", "HoleSize"], False))
        size.Views = []
        doc.recompute()
        self.assertTrue(marked())
        TechDrawPMI.syncViews([page])
        self.assertEqual((on(), marked()), (["Flatness"], False))
        top.Camera = App.Placement(top.Camera.Base,
                                   top.Camera.Rotation.multiply(App.Rotation(V(0, 0, 1), 90)))
        doc.recompute()
        TechDrawPMI.syncViews([page])
        self.assertEqual((on(), marked()), (["Flatness"], False))
        # out of the PMI view and in again it is a new one there
        pos.Views = []
        doc.recompute()
        TechDrawPMI.syncViews([page])
        pos.Views = [top]
        doc.recompute()
        TechDrawPMI.syncViews([page])
        self.assertEqual((on(), marked()), (["Flatness", "Position"], False))
        doc.removeObject(mark(pos).Name)
        TechDrawPMI.importAnnotations(dt)
        doc.recompute()
        self.assertEqual((on(), marked()), (["Flatness", "Position"], False))

        # one moved by hand goes too, once it is taken out of the PMI view
        mark(flat).X = mark(flat).X.Value + 7
        flat.Views = []
        doc.recompute()
        TechDrawPMI.syncViews([page])
        self.assertEqual((on(), marked()), (["Position"], False))

    def test_what_its_pmi_view_held_is_saved(self):
        """Opened again a page knows what was on it: one deleted by hand stays
        away, one new in the PMI view marks it. A page from before that says
        what it lacks, once (register 1162)"""
        import os
        import tempfile

        doc = self.doc
        pset = doc.getObject("PMI")
        top = doc.addObject("PMI::View", "TopView")
        pset.addObject(top)
        top.Standard = "Top"
        for name in ("Flatness", "Position"):
            doc.getObject(name).Views = [top]
        doc.recompute()
        page, (dt,) = TechDrawPMI.pageFromViews([top])
        gone = [o for o in page.Views if getattr(o, "Source", None)
                == doc.getObject("Position")][0]
        doc.removeObject(gone.Name)
        doc.recompute()
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "held.FCStd")
            doc.saveCopy(path)
            back = App.openDocument(path)
            try:
                page, dt = back.getObject(page.Name), back.getObject(dt.Name)
                self.assertEqual(TechDrawPMI.outOfSync(dt), [])
                back.getObject("HoleSize").Views = [back.getObject("TopView")]
                back.recompute()
                self.assertEqual([p for _o, p, _v in TechDrawPMI.outOfSync(dt)], ["PMIHeld"])
                # one of before
                back.getObject("HoleSize").Views = []
                back.recompute()
                self.assertEqual(TechDrawPMI.outOfSync(dt), [])
                dt.removeProperty("PMIHeld")
                self.assertEqual([p for _o, p, _v in TechDrawPMI.outOfSync(dt)], ["PMIHeld"])
                TechDrawPMI.syncViews([page])
                self.assertEqual(TechDrawPMI.outOfSync(dt), [])
            finally:
                App.closeDocument(back.Name)

    def test_a_view_of_a_part_that_stands_turned(self):
        """The camera and the clipping plane are the document's, as the 3D view
        shows them: a part turned by 30 deg, looked at square to its front, is
        drawn square to its front, with what is on it, and cut where the 3D
        view cuts it (1131)"""
        self.body.Placement = App.Placement(V(100, 50, 5), App.Rotation(V(0, 0, 1), 30))
        stands = self.body.Placement
        front = stands.Rotation.multVec(V(0, -1, 0))
        pset = self.doc.getObject("PMI")

        def add(kind, name, **props):
            o = self.doc.addObject("PMI::" + kind, name)
            pset.addObject(o)
            for k, v in props.items():
                setattr(o, k, v)
            return o

        solid = self.body.SolidBodies[0]
        pview = add("View", "FrontView")
        turn = stands.Rotation.multiply(App.Rotation(V(1, 0, 0), 90))
        pview.Camera = App.Placement(stands.multVec(V(20, 0, 5)), turn)
        feature = add("TolerancedFeature", "FrontFace",
                      References=[(solid, [face_at(solid.Shape, V(5, 0, 5))])])
        note = add("Note", "FrontNote", Text=["FRONT"], Feature=feature, Views=[pview])
        self.doc.recompute()
        self.assertTrue(note.Plane.Rotation.multVec(V(0, 0, 1)).isEqual(V(0, -1, 0), 1e-6),
                        note.Plane)
        page, views = TechDrawPMI.pageFromViews([pview])
        self.assertEqual(len(views), 1)
        self.assertTrue(V(views[0].Direction).normalize().isEqual(front, 1e-6),
                        views[0].Direction)
        self.assertEqual([o.Source.Name for o in page.Views if getattr(o, "Source", None) == note],
                         [note.Name])
        # Clipped 4 behind the front
        pview.Clip = True
        pview.ClipPlane = App.Placement(stands.multVec(V(20, 4, 5)), turn)
        self.doc.recompute()
        _page, views = TechDrawPMI.pageFromViews([pview])
        sec = views[0]
        self.assertTrue(sec.isDerivedFrom("TechDraw::DrawViewSection"), sec.TypeId)
        self.assertTrue(V(sec.SectionNormal).normalize().isEqual(front, 1e-6), sec.SectionNormal)
        kept = sec.getCutPieces().copy()
        kept.transformShape(stands.inverse().toMatrix())
        self.assertAlmostEqual(kept.BoundBox.YMin, 4.0, places=5)
        self.assertAlmostEqual(kept.BoundBox.YMax, 20.0, places=5)

    def test_a_part_in_a_moved_container(self):
        """A drawing shows its source where it stands in its container, however
        that is placed: the annotations and the views made from PMI views are
        those of the same container unmoved (1134)"""
        doc = self.doc
        pset = doc.getObject("PMI")
        cams = {"P": App.Placement(V(20, 10, 60), App.Rotation()),
                "F": App.Placement(V(20, -50, 5), App.Rotation(V(1, 0, 0), 90)),
                "C": App.Placement(V(20, 10, 60), App.Rotation())}
        views = {}
        for name in cams:
            views[name] = doc.addObject("PMI::View", name)
            pset.addObject(views[name])
        views["C"].Clip = True
        for name, seen in (("Flatness", "P"), ("Position", "C"), ("HoleSize", "P"),
                           ("Width", "P"), ("Note", "P")):
            doc.getObject(name).Views = [views[seen]]
        part = doc.addObject("App::Part", "Holder")
        part.addObject(self.body)
        inner = self.body.Placement

        def rounded(v):
            return tuple(round(x, 4) + 0.0 for x in v)

        def state():
            """The standing view's annotations, then a page from the PMI views"""
            for name, cam in cams.items():
                views[name].Camera = part.Placement * inner * cam
            views["C"].ClipPlane = part.Placement * inner * App.Placement(V(20, 10, 5),
                                                                          App.Rotation())
            doc.recompute()
            self.assertTrue(wait_for(self.view))
            TechDrawPMI.importAnnotations(self.view, replace=True)
            page, made = TechDrawPMI.pageFromViews(list(views.values()))
            self.assertEqual(TechDrawPMI.outOfSync(made[0]), [])
            out = []
            for v in [self.view] + made:
                on = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawPMICallout")
                      and o.SourceView == v]
                on += [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")
                       and o.References2D[0][0] == v]
                out.append((rounded(v.Direction), rounded(v.XDirection), len(v.getEdgeNames()),
                            sorted((o.Source.Name, rounded((o.X.Value, o.Y.Value))) for o in on)))
            cut = made[2]
            out.append((rounded(cut.SectionNormal), rounded(cut.SectionOrigin),
                        rounded(cut.BaseView.Direction)))
            for name in [o.Name for o in list(page.Views) + [page]]:
                if doc.getObject(name):
                    doc.removeObject(name)
            return out

        was = state()
        self.assertEqual([len(v[3]) for v in was[:4]], [5, 4, 0, 1])
        for at in (App.Placement(V(200, -30, 40), App.Rotation()),
                   App.Placement(V(200, -30, 40), App.Rotation(V(0, 0, 1), 90)),
                   App.Placement(V(200, -30, 40), App.Rotation(V(1, 2, 3), 70))):
            part.Placement = at
            self.assertEqual(state(), was, at)

    def test_its_number_after_a_worker(self):
        """A width's part made longer by a worker: the dimension linked to it on
        the page has the new number, as the annotation has (1135)"""
        TechDrawPMI.importAnnotations(self.view)
        self.doc.recompute()
        # Opened again, as a user has it: the annotations' references their own
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "drawn.FCStd")
        self.doc.saveCopy(path)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        doc.UndoMode = 1
        pool = App.workerPool(doc)
        if not pool.info()["Available"]:
            self.skipTest("no workers: " + pool.info()["Reason"])
        box = doc.getObject("Box")
        linked = [o for o in doc.Objects if o.isDerivedFrom("TechDraw::DrawViewDimension")
                  and getattr(o, "Source", None) and o.Source.Type == "Width"]
        self.assertEqual(len(linked), 1)
        dim = linked[0]
        self.assertAlmostEqual(dim.getRawValue(), 40, places=6)
        for length in (60, 75):
            doc.openTransaction("Longer")
            box.Length = length
            doc.commitTransaction()
            self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
            self.assertTrue(pool.waitRecompute(120))
            self.assertEqual(pool.recomputeInfo()["Reason"], "")
            self.assertAlmostEqual(dim.Source.Nominal.Value, length, places=6)
            self.assertAlmostEqual(dim.Source.Presentation.BoundBox.XLength, length, places=6)
            self.assertAlmostEqual(dim.getRawValue(), length, places=6)

    def test_a_section_follows_its_cut(self):
        """A section from a clipped PMI view follows its clipping plane moved; a
        view whose kind its PMI view no longer is -- a plain one clipped now, a
        section unclipped -- another takes the place of (register 1322), with
        its place, scale, name and the annotations in it. What the user put on
        it is not lost without their word"""
        pset = self.doc.getObject("PMI")
        cut = self.doc.addObject("PMI::View", "CutView")
        pset.addObject(cut)
        cut.Standard = "Top"
        cut.Clip = True
        cut.ClipPlane = App.Placement(V(120, 60, 10), App.Rotation())
        plain = self.doc.addObject("PMI::View", "PlainView")
        pset.addObject(plain)
        plain.Standard = "Front"
        self.doc.recompute()
        page, views = TechDrawPMI.pageFromViews([cut, plain])
        sec, dp = views
        cut.ClipPlane = App.Placement(V(120, 60, 8), App.Rotation())
        self.doc.recompute()
        self.assertEqual([p for _o, p, _v in TechDrawPMI.outOfSync(sec)], ["SectionOrigin"])
        self.assertEqual(TechDrawPMI.syncViews([sec]), ([sec], []))
        self.assertAlmostEqual(sec.SectionOrigin.z, 8.0, places=9)
        box = sec.getCutPieces().BoundBox
        self.assertAlmostEqual(box.ZMax, 8.0, places=6)
        cut.Clip = False
        plain.Clip = True
        plain.ClipPlane = App.Placement(V(120, 60, 10), App.Rotation(V(1, 0, 0), -90))
        self.doc.recompute()
        self.assertEqual([[p for _o, p, _v in TechDrawPMI.outOfSync(v)] for v in (sec, dp)],
                         [["Section"], ["Section"]])
        sec.ScaleType, sec.Scale, sec.Label = "Custom", 0.5, "Mine"
        sec.X, sec.Y = 111, 122
        own = self.doc.addObject("TechDraw::DrawViewBalloon", "Own")
        own.SourceView = dp
        page.addView(own)
        self.assertEqual(TechDrawPMI.lostBySync([page]), [own])
        was = dp.Name, dp.X.Value, dp.Y.Value, sec.Name, sec.BaseView.Name
        synced, left = TechDrawPMI.syncViews([page])
        self.assertEqual([v for v, _why in left], [dp])
        self.assertIn("Own", left[0][1])
        self.assertEqual([v.Label for v in synced], ["Mine"])
        whole = synced[0]
        self.assertFalse(whole.isDerivedFrom("TechDraw::DrawViewSection"))
        self.assertEqual((whole.X.Value, whole.Y.Value, whole.ScaleType, whole.Scale),
                         (111, 122, "Custom", 0.5))
        self.assertIsNone(self.doc.getObject(was[3]))
        self.assertIsNone(self.doc.getObject(was[4]), "its base view stays behind")
        synced, left = TechDrawPMI.syncViews([page], lose=True)
        self.assertEqual((len(synced), left), (1, []))
        section = synced[0]
        self.assertTrue(section.isDerivedFrom("TechDraw::DrawViewSection"))
        self.assertEqual((section.X.Value, section.Y.Value), was[1:3])
        self.assertTrue(section.isValid(), section.getStatusString())
        self.assertIn(section.BaseView, page.Views)
        self.assertIsNone(self.doc.getObject(was[0]))
        self.assertIsNone(self.doc.getObject("Own"))
        self.assertEqual(TechDrawPMI.syncViews([page]), ([], []))

    def test_views_onto_a_page_that_is_there(self):
        """PMI views drawn on a page with views on it (register 1324): in free places
        of the sheet at the page's scale, what is there untouched; beside the sheet
        where it is full. An empty page is laid out as a new one"""
        pset = self.doc.getObject("PMI")

        def view(name, standard, clip=False):
            v = self.doc.addObject("PMI::View", name)
            pset.addObject(v)
            v.Standard = standard
            if clip:
                v.Clip = True
                v.ClipPlane = App.Placement(V(120, 60, 10), App.Rotation())
            self.doc.recompute()
            return v

        def box(dv):
            at = dv.X.Value, dv.Y.Value
            size = TechDrawPMI._plan(dv.PMIView)["size"] if dv.PMIView else (0, 0)
            w, h = (s * dv.getScale() / 2 for s in size)
            return at[0] - w, at[1] - h, at[0] + w, at[1] + h

        def clear(boxes):
            return not any(TechDrawPMI._overlap(p, q)
                           for i, p in enumerate(boxes) for q in boxes[:i])

        page, (first,) = TechDrawPMI.pageFromViews([view("A", "Top")])
        page.Scale = page.Scale / 4
        first.X, first.Y = 60, 170
        self.doc.recompute()
        pages = self.doc.findObjects("TechDraw::DrawPage")
        was = page.Scale, page.Views, first.X.Value, first.Y.Value, first.Label
        again, made = TechDrawPMI.pageFromViews([view("B", "Front"), view("C", "Top", True)],
                                                page=page)
        self.assertEqual(again, page)
        self.assertEqual(self.doc.findObjects("TechDraw::DrawPage"), pages)
        self.assertEqual((page.Scale, page.Views[:len(was[1])], first.X.Value, first.Y.Value,
                          first.Label), was)
        self.assertEqual([v.PMIView.Name for v in made], ["B", "C"])
        self.assertTrue(made[1].isDerivedFrom("TechDraw::DrawViewSection"))
        boxes = [box(v) for v in [first] + made]
        for b in boxes[1:]:
            self.assertTrue(0 < b[0] and 0 < b[1] and b[2] < page.PageWidth
                            and b[3] < page.PageHeight, boxes)
        self.assertTrue(clear(boxes), boxes)
        base = made[1].BaseView
        self.assertIn(base, page.Views)
        self.assertEqual(base.X.Value, made[1].X.Value)
        self.assertLess(base.Y.Value, made[1].Y.Value)
        self.assertGreater(base.Y.Value, 0)
        # full: beside the sheet, one under another
        page.Scale = page.Scale * 10
        self.doc.recompute()
        _page, late = TechDrawPMI.pageFromViews([view("D", "Top"), view("E", "Top")], page=page)
        boxes = [box(v) for v in late]
        self.assertTrue(all(b[0] > page.PageWidth for b in boxes), boxes)
        self.assertTrue(clear(boxes), boxes)
        empty = self.doc.addObject("TechDraw::DrawPage", "Empty")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = page.Template.Template
        empty.Template = template
        _page, (alone,) = TechDrawPMI.pageFromViews([pset.Document.getObject("A")], page=empty)
        self.assertEqual((empty.Scale, alone.X.Value > 0), (was[0] * 4, True))

    def test_what_was_imported_goes_to_the_view_drawn_anew(self):
        """A PMI view cut open after its page was made: the marks and dimensions in
        its drawing are the same ones after, one the user moved where they put it"""
        pset = self.doc.getObject("PMI")
        top = self.doc.addObject("PMI::View", "Top")
        pset.addObject(top)
        top.Standard = "Top"
        for name in ("Position", "HoleSize"):
            self.doc.getObject(name).Views = [top]
        self.doc.recompute()
        page, (view,) = TechDrawPMI.pageFromViews([top])

        def there(of):
            return {o.Source.Name: o.Name for o in page.Views
                    if getattr(o, "Source", None) and not isinstance(o.Source, list)
                    and (getattr(o, "SourceView", None) == of
                         or hasattr(o, "References2D") and o.References2D[0][0] == of)}

        before = there(view)
        self.assertEqual(sorted(before), ["HoleSize", "Position"])
        mark = self.doc.getObject(before["Position"])
        mark.X = mark.X.Value + 30
        at = mark.X.Value, mark.Y.Value
        top.Clip = True
        top.ClipPlane = App.Placement(V(120, 60, 10), App.Rotation())
        self.doc.recompute()
        synced, left = TechDrawPMI.syncViews([page])
        self.assertEqual((len(synced), left), (1, []))
        self.assertTrue(synced[0].isDerivedFrom("TechDraw::DrawViewSection"))
        self.assertEqual(there(synced[0]), before)
        self.assertEqual((mark.X.Value, mark.Y.Value), at)

    def test_a_view_not_projected_imports_nothing(self):
        view = self.doc.addObject("TechDraw::DrawViewPart", "Unseen")
        self.page.addView(view)
        view.Source = [self.body]
        self.assertIsNone(TechDrawPMI.importAnnotations(view))


def end_face(view, callout, shape=None):
    """The face of the part a leader's end is on, as a reader of the view sees it:
    the first one a line of sight through it meets"""
    shape = shape or Part.makeCompound([TechDrawPMI._global(o) for o in view.Source])
    d, x = V(view.Direction).normalize(), V(view.XDirection).normalize()
    y = d.cross(x)
    off = TechDrawPMI._offset(view, view.getEdgeNames(), shape)
    p = x * (callout.OriginX.Value - off.x) + y * (callout.OriginY.Value - off.y)
    sight = Part.makeLine(p + d * 1000, p - d * 1000)
    met = []
    for i, f in enumerate(shape.Faces):
        dist, pairs, _info = f.distToShape(sight)
        if dist < 1e-7:
            met.append((max(q[0].dot(d) for q in pairs), i))
    top = max(m[0] for m in met) if met else 0
    return sorted(i for h, i in met if h > top - 1e-6)


@unittest.skipIf(TechDrawPMI is None, "TechDraw is not built")
@needs_part_design
class TestMarksOnTheirOwnFace(unittest.TestCase):
    """Register 871: a mark on a face seen straight on ended on the face's
    outline, where the reader sees the next face, edge-on: the datum of the
    front stood on the top's line. Now its leader ends on the face, with a dot.
    Told by which face a reader sees at the leader's end"""

    def setUp(self):
        doc = self.doc = App.newDocument("PMIMarks")
        self.addCleanup(App.closeDocument, doc.Name)
        self.page = doc.addObject("TechDraw::DrawPage", "Page")
        template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = App.getResourceDir() + "Mod/TechDraw/Templates/A4_Landscape_blank.svg"
        self.page.Template = template
        self.count = 0

    def part(self, shape):
        """\a shape as a part with annotations"""
        self.solid = self.doc.addObject("Part::Feature", "Part")
        self.solid.Shape = shape
        self.pset = self.doc.addObject("PMI::AnnotationSet", "PMI")
        self.pset.Part = self.solid
        self.doc.recompute()

    def add(self, kind, name, **props):
        o = self.doc.addObject("PMI::" + kind, name)
        self.pset.addObject(o)
        for k, v in props.items():
            setattr(o, k, v)
        return o

    def on(self, kind, name, point, facing=V(0, 0, 1), **props):
        """An annotation on the face at \a point, its plane \a facing"""
        feat = self.add("TolerancedFeature", "Feature",
                        References=[(self.solid, [face_at(self.solid.Shape, point)])])
        plane = App.Placement(point, App.Rotation(V(0, 0, 1), facing))
        return self.add(kind, name, Feature=feat, Plane=plane, AutoPlace=False, **props)

    def look(self, direction=V(0, 0, 1), x=V(1, 0, 0), at=(140, 110), scale=1.0):
        self.count += 1
        view = self.doc.addObject("TechDraw::DrawViewPart", "Look%d" % self.count)
        self.page.addView(view)
        view.Source = [self.solid]
        view.Direction, view.XDirection = direction, x
        view.ScaleType = "Custom"
        view.Scale = scale
        view.X, view.Y = at
        self.doc.recompute()
        self.assertTrue(wait_for(view), "the view never projected")
        return view

    def got(self, view):
        return {o.Source.Name: o for o in self.doc.Objects
                if o.isDerivedFrom("TechDraw::DrawPMICallout") and o.Source
                and o.SourceView == view}

    def face(self, point):
        return int(face_at(self.solid.Shape, point)[4:]) - 1

    def plate(self):
        """60 x 40 x 10, a hole 20 across in its middle"""
        self.part(Part.makeBox(60, 40, 10).cut(Part.makeCylinder(10, 10, V(30, 20, 0))))

    def assertOnFace(self, view, callout, point):
        self.assertEqual(callout.EndType, "Dot", callout.Label)
        self.assertEqual(end_face(view, callout), [self.face(point)], callout.Label)

    def test_each_kind_ends_on_its_face(self):
        """A datum, a tolerance, a note and a datum target on the top, seen from
        above: each on the top, clear of its outline and of the hole; the
        target on itself"""
        self.plate()
        top = V(5, 5, 10)
        self.on("Datum", "DatumT", top, Letter="T")
        self.on("GeometricTolerance", "Flat", top, Characteristic="Flatness", Value=0.05)
        self.on("Note", "Say", top, Text=["GROUND"])
        self.on("DatumTarget", "Target", top, Target=App.Placement(V(50, 30, 10), App.Rotation()))
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        got = self.got(view)
        self.assertEqual(sorted(got), ["DatumT", "Flat", "Say", "Target"])
        lines = TechDrawPMI._lines(view, view.getEdgeNames(), 1.0)
        for name, c in got.items():
            with self.subTest(name):
                self.assertOnFace(view, c, top)
                at = (c.OriginX.Value, c.OriginY.Value)
                self.assertGreaterEqual(min(TechDrawPMI._distance(at, a, b) for a, b in lines),
                                        TechDrawPMI.DOT_CLEAR - 1e-6)
        with self.subTest("the target itself"):
            t = got["Target"]
            self.assertAlmostEqual(t.OriginX.Value, 20.0, places=6)
            self.assertAlmostEqual(t.OriginY.Value, 10.0, places=6)

    def test_the_front_datum_on_the_front(self):
        """What was found: the datum of the front, on the view from the front"""
        self.plate()
        front = V(30, 0, 5)
        self.on("Datum", "DatumC", front, facing=V(0, -1, 0), Letter="C")
        view = self.look(V(0, -1, 0))
        TechDrawPMI.importAnnotations(view)
        self.assertOnFace(view, self.got(view)["DatumC"], front)

    def test_edge_on_it_keeps_its_line(self):
        """The bottom's datum from the front: its triangle on the bottom line, its
        frame below it, out of the part"""
        self.plate()
        self.on("Datum", "DatumA", V(5, 5, 0), Letter="A")
        view = self.look(V(0, -1, 0))
        TechDrawPMI.importAnnotations(view, every=True)
        c = self.got(view)["DatumA"]
        self.assertEqual(c.EndType, "Filled Triangle")
        self.assertAlmostEqual(c.OriginY.Value, -5.0, places=6)
        self.assertLess(c.Y.Value, -5.0 - TechDrawPMI.OUTSIDE + 1e-6)

    def test_from_behind_or_covered_it_is_left_out(self):
        """The bottom from above, and a floor a lid covers: no mark, and why; a lid
        over half of it: on the half that is seen"""
        base = Part.makeBox(40, 20, 5).fuse(Part.makeBox(4, 20, 6, V(0, 0, 5)))
        whole = base.fuse(Part.makeBox(40, 20, 3, V(0, 0, 11))).removeSplitter()
        half = base.fuse(Part.makeBox(20, 20, 3, V(0, 0, 11))).removeSplitter()
        self.part(whole)
        floor = V(35, 10, 5)
        a = self.on("Datum", "DatumA", V(5, 5, 0), Letter="A")
        b = self.on("Datum", "DatumB", floor, Letter="B")
        view = self.look()
        got = TechDrawPMI.importAnnotations(view, every=True)
        self.assertEqual(self.got(view), {})
        self.assertEqual({c.Name: why for c, why in got.left},
                         {a.Name: TechDrawPMI.NOT_SEEN, b.Name: TechDrawPMI.NOT_SEEN})
        self.part(half)
        self.on("Datum", "DatumD", floor, Letter="D")
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        self.assertOnFace(view, self.got(view)["DatumD"], floor)

    def test_on_a_section(self):
        """A step cut above its lower floor: the floor's mark on the floor; the
        upper one's, cut away, left out"""
        self.part(Part.makeBox(40, 20, 5).fuse(Part.makeBox(20, 20, 15)).removeSplitter())
        floor, upper = V(30, 10, 5), V(10, 10, 15)
        cut = self.add("View", "Cut", Standard="Top", Clip=True,
                       ClipPlane=App.Placement(V(20, 10, 10), App.Rotation()))
        for name, at in (("Low", floor), ("High", upper)):
            self.on("GeometricTolerance", name, at, Characteristic="Flatness", Value=0.05,
                    Views=[cut])
        self.doc.recompute()
        _page, views = TechDrawPMI.pageFromViews([cut])
        got = self.got(views[0])
        self.assertEqual(sorted(got), ["Low"])
        self.assertEqual(got["Low"].EndType, "Dot")
        pieces = views[0].getCutPieces()
        seen = end_face(views[0], got["Low"], pieces)
        self.assertEqual([round(pieces.Faces[i].CenterOfMass.z, 6) for i in seen], [5.0])

    def test_a_narrow_ring(self):
        """A ring 3 wide on paper: on the ring, not in its hole. A round part, its
        view all full circles, which have no two ends to be told by"""
        self.part(Part.makeCylinder(15, 5).cut(Part.makeCylinder(12, 5)))
        rim = V(13.5, 0, 5)
        self.on("GeometricTolerance", "Flat", rim, Characteristic="Flatness", Value=0.05)
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        self.assertOnFace(view, self.got(view)["Flat"], rim)

    def test_the_frame_outside_where_there_is_room(self):
        """The frames outside the outline, their leaders across it and across no
        dimension's lines nor each other; on a big face in the middle of
        which a hole is, too far for a leader, inside"""
        self.plate()
        top = V(5, 5, 10)
        self.on("GeometricTolerance", "Flat", top, Characteristic="Flatness", Value=0.05)
        self.on("GeometricTolerance", "Bore", V(20, 20, 5), Characteristic="Cylindricity",
                Value=0.1)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        for name, c in self.got(view).items():
            self.assertFalse(TechDrawPMI._overlap(TechDrawPMI._box(c, 1.0), (-30, -20, 30, 20)),
                             name)
        view = self.look(scale=4.0)
        TechDrawPMI.importAnnotations(view)
        c = self.got(view)["Bore"]
        box = TechDrawPMI._box(c, 4.0)
        self.assertTrue(TechDrawPMI._overlap(box, (-120, -80, 120, 80)), box)

    def older(self, view, c):
        """\a c as a drawing made before has it: an arrow on the middle of the
        face's upper outline"""
        c.EndType = "Filled Arrow"
        dx, dy = c.X.Value - c.OriginX.Value, c.Y.Value - c.OriginY.Value
        c.OriginX, c.OriginY = 0.0, 20.0
        c.X, c.Y = dx, 20.0 + dy
        c.ImportOffset = [dx, dy]

    def test_an_older_drawing_is_put_right(self):
        """Imported again, a mark no one moved goes onto its face; one the user
        moved keeps its frame where they put it, its end alone put right; an end
        they moved stays where it is on the face, and one on another face does
        not"""
        self.plate()
        top = V(5, 5, 10)
        for name in ("Left", "Moved"):
            self.on("GeometricTolerance", name, top, Characteristic="Flatness", Value=0.05)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        got = self.got(view)
        for c in got.values():
            self.older(view, c)
        moved = got["Moved"]
        moved.X, moved.Y = 45.0, 30.0
        self.doc.recompute()
        TechDrawPMI.importAnnotations(view)
        self.assertOnFace(view, got["Left"], top)
        self.assertOnFace(view, moved, top)
        self.assertEqual((moved.X.Value, moved.Y.Value), (45.0, 30.0))
        # The end where the user puts it, on the face: kept
        moved.OriginX, moved.OriginY = -27.31, 13.17
        TechDrawPMI.importAnnotations(view)
        self.assertEqual((moved.OriginX.Value, moved.OriginY.Value), (-27.31, 13.17))
        # In the hole, which is not the face
        moved.OriginX, moved.OriginY = 1.0, 2.0
        TechDrawPMI.importAnnotations(view)
        self.assertOnFace(view, moved, top)
        self.assertEqual((moved.X.Value, moved.Y.Value), (45.0, 30.0))

    def test_a_moved_mark_whose_face_is_gone_from_view(self):
        """Neither deleted nor changed, and told; one no one moved goes"""
        self.plate()
        for name in ("Kept", "Gone"):
            self.on("GeometricTolerance", name, V(5, 5, 10), Characteristic="Flatness", Value=0.05)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        kept = self.got(view)["Kept"]
        kept.X = kept.X.Value + 7
        was = [kept.X.Value, kept.Y.Value, kept.OriginX.Value, kept.OriginY.Value, kept.EndType]
        # The same view from below
        view.Direction = V(0, 0, -1)
        self.doc.recompute()
        wait_for(view)
        result = TechDrawPMI.importAnnotations(view)
        self.assertEqual(sorted(self.got(view)), ["Kept"])
        self.assertEqual([kept.X.Value, kept.Y.Value, kept.OriginX.Value, kept.OriginY.Value,
                          kept.EndType], was)
        self.assertEqual({c.Name: why for c, why in result.left},
                         {"Kept": TechDrawPMI.KEPT, "Gone": TechDrawPMI.NOT_SEEN})
        self.assertEqual([(why, [c.Name for c in those])
                          for why, those in TechDrawPMI.leftOut([(view, result)])],
                         [(TechDrawPMI.NOT_SEEN, ["Gone"]), (TechDrawPMI.KEPT, ["Kept"])])

    def test_what_was_left_out_is_counted_once(self):
        """Register 873: what an import left out, by reason, the most first; not
        what another view of the page draws, nor twice what two views left"""
        self.plate()
        front, side, top = V(30, 0, 5), V(0, 20, 5), V(5, 5, 10)
        self.on("Datum", "DatumC", front, facing=V(0, -1, 0), Letter="C")
        self.on("Datum", "DatumB", side, facing=V(-1, 0, 0), Letter="B")
        self.on("Datum", "DatumT", top, Letter="T")
        self.on("Datum", "DatumA", V(5, 5, 0), Letter="A")
        self.doc.recompute()

        def left(*views):
            got = [(v, TechDrawPMI.importAnnotations(v)) for v in views]
            return [(why, sorted(o.Name for o in those))
                    for why, those in TechDrawPMI.leftOut(got)]

        # The left's and the front's face elsewhere, the bottom is behind the top
        above = self.look()
        self.assertEqual(left(above), [(TechDrawPMI.FACES_ELSEWHERE, ["DatumB", "DatumC"]),
                                       (TechDrawPMI.NOT_SEEN, ["DatumA"])])
        # With a front view, only what neither draws, each once
        ahead = self.look(V(0, -1, 0), at=(140, 40))
        want = [(TechDrawPMI.NOT_SEEN, ["DatumA"]), (TechDrawPMI.FACES_ELSEWHERE, ["DatumB"])]
        self.assertEqual(sorted(left(above, ahead)), sorted(want))
        # The top alone again: the front's is on the page already
        self.assertEqual(sorted(left(above)), sorted(want))

    def test_dimensions_measure_what_they_did(self):
        """A width on the lines of its two faces, seen edge-on, a diameter on its
        circle: right before, and left as they were; an angle on its two lines
        (882)"""
        self.plate()
        solid = self.solid

        def feat(*points):
            return self.add("TolerancedFeature", "Feature", References=[
                (solid, [face_at(solid.Shape, p) for p in points])])

        self.add("Dimension", "Long", Type="Width", Features=[feat(V(0, 20, 5), V(60, 20, 5))],
                 Plane=App.Placement(V(30, 45, 10), App.Rotation()))
        self.add("Dimension", "Bore", Type="Diameter", Features=[feat(V(20, 20, 5))],
                 Plane=App.Placement(V(45, 30, 10), App.Rotation()))
        self.add("Dimension", "Turn", Type="Angle",
                 Features=[feat(V(0, 20, 5)), feat(V(30, 0, 5))],
                        Plane=App.Placement(V(5, 5, 10), App.Rotation()))
        self.doc.recompute()
        view = self.look()
        result = TechDrawPMI.importAnnotations(view)
        self.doc.recompute()
        dims = {d.Source.Name: d for d in self.doc.Objects
                if d.isDerivedFrom("TechDraw::DrawViewDimension") and d.Source}
        self.assertEqual(sorted(dims), ["Bore", "Long", "Turn"])
        self.assertAlmostEqual(dims["Turn"].getRawValue(), 90.0, places=6)
        self.assertAlmostEqual(dims["Long"].getRawValue(), 60.0, places=6)
        self.assertAlmostEqual(dims["Bore"].getRawValue(), 20.0, places=6)
        self.assertEqual(result.left, [])

    def dimension_line_gaps(self, view):
        """From each frame to each dimension's line -- not its extension lines --
        on paper, in mm: {(frame, dimension): mm}"""
        out = {}
        for d in self.doc.Objects:
            if not d.isDerivedFrom("TechDraw::DrawViewDimension") or not d.Source \
                    or d.References2D[0][0] != view:
                continue
            size = TechDrawPMI._text_size(d.Source, d.Type)
            p, q = TechDrawPMI._dimension_lines(view, list(d.References2D[0][1]), d.Type,
                                                (d.X.Value, d.Y.Value), size, view.getScale())[-1]
            line = Part.makeLine(V(*p, 0), V(*q, 0))
            for name, c in self.got(view).items():
                x0, y0, x1, y1 = TechDrawPMI._box(c, view.getScale())
                frame = Part.makePlane(x1 - x0, y1 - y0, V(x0, y0, 0))
                out[name, d.Source.Name] = frame.distToShape(line)[0]
        return out

    def test_frames_keep_off_dimension_lines(self):
        """A frame outside the part is 4 mm off its outline; a dimension's line is
        as far from the frame. Also one the user drags onto a frame, imported
        again: the frame no one moved makes way"""
        self.plate()
        sides = self.add("TolerancedFeature", "Feature", References=[
            (self.solid, [face_at(self.solid.Shape, p) for p in (V(30, 0, 5), V(30, 40, 5))])])
        self.add("Dimension", "Deep", Type="Width", Features=[sides],
                 Plane=App.Placement(V(-12, 20, 10), App.Rotation()))
        for name, value in (("Flat", 0.05), ("Flat2", 0.1)):
            self.on("GeometricTolerance", name, V(5, 5, 10), Characteristic="Flatness",
                    Value=value)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        self.doc.recompute()
        gaps = self.dimension_line_gaps(view)
        self.assertEqual(len(gaps), 2, gaps)
        self.assertGreaterEqual(min(gaps.values()), 4.0 - 1e-6, gaps)
        # Its line through the middle of the frame on its side
        dim = [d for d in self.doc.Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")][0]
        beside = min(self.got(view).values(), key=lambda c: c.X.Value)
        self.assertLess(beside.X.Value, -30.0)
        dim.X = beside.X.Value - TechDrawPMI.LINE_UNDER_TEXT[1] \
            * TechDrawPMI._text_size(dim.Source, dim.Type)[0]
        at = (dim.X.Value, dim.Y.Value)
        self.assertLess(min(self.dimension_line_gaps(view).values()), 1e-6)
        TechDrawPMI.importAnnotations(view)
        self.assertEqual((dim.X.Value, dim.Y.Value), at)
        gaps = self.dimension_line_gaps(view)
        self.assertGreaterEqual(min(gaps.values()), 4.0 - 1e-2, gaps)
        # And stands still from then on
        was = {n: (c.X.Value, c.Y.Value) for n, c in self.got(view).items()}
        TechDrawPMI.importAnnotations(view)
        self.assertEqual({n: (c.X.Value, c.Y.Value) for n, c in self.got(view).items()}, was)

    def test_a_moved_frame_at_a_hole_stays(self):
        """The frame of a hole's mark, moved by the user, stays to a hair when it is
        imported again, its end aimed at the hole from there; the hole moved, it
        goes along"""
        self.plate()
        self.on("GeometricTolerance", "Bore", V(20, 20, 5), Characteristic="Cylindricity",
                Value=0.1)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        c = self.got(view)["Bore"]
        c.X, c.Y = -20.0, -35.0
        for _ in range(2):
            TechDrawPMI.importAnnotations(view)
            self.assertAlmostEqual(c.X.Value, -20.0, places=9)
            self.assertAlmostEqual(c.Y.Value, -35.0, places=9)
            end = V(c.OriginX.Value, c.OriginY.Value, 0)
            self.assertAlmostEqual(end.Length, 10.0, places=6)
            self.assertLess(end.cross(V(-20, -35, 0)).Length, 1e-6)
        self.solid.Shape = Part.makeBox(60, 40, 10).cut(Part.makeCylinder(10, 10, V(35, 20, 0)))
        self.doc.recompute()
        self.assertTrue(wait_for(view))
        TechDrawPMI.importAnnotations(view)
        c = self.got(view)["Bore"]
        self.assertAlmostEqual(math.hypot(c.OriginX.Value - 5, c.OriginY.Value), 10.0, places=6)
        self.assertGreater(c.X.Value, -18.0)

    def group(self, *kinds):
        """A projection group of the part, its front view first: {kind: view}"""
        g = self.doc.addObject("TechDraw::DrawProjGroup", "Group")
        self.page.addView(g)
        g.Source = [self.solid]
        g.addProjection("Front")
        g.Anchor.Direction, g.Anchor.XDirection = V(0, -1, 0), V(1, 0, 0)
        g.ScaleType, g.Scale = "Custom", 1.0
        g.X, g.Y = 130, 110
        self.doc.recompute()
        for kind in kinds:
            g.addProjection(kind)
        self.doc.recompute()
        for v in g.Views:
            self.assertTrue(wait_for(v), v.Label)
        return {v.Type: v for v in g.Views}

    def test_on_a_projection_group(self):
        """A view of a projection group is on its group's page: what is imported
        into it is on that page, clear of the group's other views and on the
        sheet; and what an earlier import left on no page comes onto it"""
        self.plate()
        top = V(5, 5, 10)
        self.on("GeometricTolerance", "Flat", top, Characteristic="Flatness", Value=0.05)
        self.on("GeometricTolerance", "Bore", V(20, 20, 5), Characteristic="Cylindricity",
                Value=0.1)
        self.on("Datum", "DatumC", V(30, 0, 5), facing=V(0, -1, 0), Letter="C")
        feature = self.add("TolerancedFeature", "Feature", References=[
            (self.solid, [face_at(self.solid.Shape, p) for p in (V(0, 20, 5), V(60, 20, 5))])])
        self.add("Dimension", "Long", Type="Width", Features=[feature],
                 Plane=App.Placement(V(30, 45, 10), App.Rotation()))
        self.doc.recompute()
        views = self.group("Top", "Right")
        above, ahead = views["Top"], views["Front"]
        got = [(v, TechDrawPMI.importAnnotations(v)) for v in (above, ahead)]
        self.assertEqual(sorted(self.got(above)), ["Bore", "Flat"])
        self.assertEqual(sorted(self.got(ahead)), ["DatumC"])
        for view, (made, _updated, _removed) in got:
            for o in made:
                self.assertIn(o, self.page.Views, o.Label)
        # The dimension came to one of them, so nothing is left out
        self.assertEqual(TechDrawPMI.leftOut(got), [])
        # On the sheet: the group's place and the view's in it
        width, height = self.page.Template.Width.Value, self.page.Template.Height.Value
        base = self.doc.getObject("Group")

        def place(view):
            return base.X.Value + view.X.Value, base.Y.Value + view.Y.Value

        around = {}
        for v in views.values():
            pts = [p for seg in TechDrawPMI._lines(v, v.getEdgeNames(), 1.0) for p in seg]
            x, y = place(v)
            around[v.Type] = (min(p[0] for p in pts) + x, min(p[1] for p in pts) + y,
                              max(p[0] for p in pts) + x, max(p[1] for p in pts) + y)
        for view in (above, ahead):
            x, y = place(view)
            for name, c in self.got(view).items():
                b = TechDrawPMI._box(c, 1.0)
                b = (b[0] + x, b[1] + y, b[2] + x, b[3] + y)
                self.assertTrue(0 < b[0] and b[2] < width and 0 < b[1] and b[3] < height,
                                (name, b))
                for kind, other in around.items():
                    if kind != view.Type:
                        self.assertFalse(TechDrawPMI._overlap(b, other), (name, kind, b, other))
        # As an earlier import left them
        for o in got[0][1][0]:
            self.page.removeView(o)
        TechDrawPMI.importAnnotations(above)
        for o in got[0][1][0]:
            self.assertIn(o, self.page.Views, o.Label)

    def test_again_nothing_moves(self):
        """Imported again with nothing changed, on a drawing with little room, no
        frame moves for the dimensions that came after it"""
        plate = Part.makeBox(80, 50, 10)
        for x in (15, 65):
            plate = plate.cut(Part.makeCylinder(4, 10, V(x, 25, 0)))
        self.part(plate)
        top = V(5, 5, 10)
        self.on("GeometricTolerance", "Flat", top, Characteristic="Flatness", Value=0.05)
        self.on("Datum", "DatumT", top, Letter="T")
        self.on("Note", "Say", top, Text=["GROUND"])
        self.on("GeometricTolerance", "Cyl", V(19, 25, 5), Characteristic="Cylindricity",
                Value=0.1)
        for name, kind, points, at in (
                ("Long", "Width", (V(0, 20, 5), V(80, 20, 5)), V(40, 62, 10)),
                ("Deep", "Width", (V(40, 0, 5), V(40, 50, 5)), V(-12, 25, 10)),
                ("Bore", "Diameter", (V(69, 25, 5),), V(75, 40, 10))):
            feature = self.add("TolerancedFeature", "Feature", References=[
                (self.solid, [face_at(self.solid.Shape, p) for p in points])])
            self.add("Dimension", name, Type=kind, Features=[feature],
                     Plane=App.Placement(at, App.Rotation()))
        self.doc.recompute()
        for scale in (0.5, 0.75, 1.0):
            with self.subTest(scale):
                view = self.look(scale=scale)
                TechDrawPMI.importAnnotations(view)
                self.doc.recompute()

                def places():
                    return {n: (c.X.Value, c.Y.Value, c.OriginX.Value, c.OriginY.Value)
                            for n, c in self.got(view).items()}

                was = places()
                self.assertEqual(len(was), 4)
                TechDrawPMI.importAnnotations(view)
                now = places()
                for n in was:
                    for a, b in zip(was[n], now[n]):
                        self.assertAlmostEqual(a, b, places=6, msg=n)

    def test_out_of_sync_is_said_in_words(self):
        """The notice of a page behind its PMI views names what changed as a user
        does, not by property"""
        self.plate()
        pview = self.add("View", "Plan", Standard="Top")
        self.on("Datum", "DatumT", V(5, 5, 10), Letter="T", Views=[pview])
        self.doc.recompute()
        TechDrawPMI.pageFromViews([pview])
        said = []

        def hear(_who, text, level):
            if level == "Warning":
                said.append(text)

        App.Console.AttachObserver(hear)
        try:
            pview.Standard = "Front"
            self.doc.recompute()
            TechDrawPMI.markOutOfSync(self.doc)
        finally:
            App.Console.DetachObserver(hear)
        said = [text for text in said if "no longer looks" in text]
        self.assertEqual(len(said), 1, said)
        self.assertNotIn("Direction", said[0])
        self.assertIn("the direction it looks in", said[0])

    def test_a_kind_not_brought_over_is_told_as_such(self):
        """A dimension of a kind the import does not know is told of as that, on a
        view it faces and on another alike, not as one the view does not show"""
        # The hole countersunk
        self.part(Part.makeBox(60, 40, 10).cut(Part.makeCylinder(10, 10, V(30, 20, 0)))
                  .cut(Part.makeCone(10, 13, 3, V(30, 20, 7))))
        for i, f in enumerate(self.solid.Shape.Faces):
            if isinstance(f.Surface, Part.Cone):
                cone_name = "Face%d" % (i + 1)
        side, hole = V(0, 20, 5), V(20, 20, 3)
        for name, points in (("Angle", (side, hole)),
                             ("AngularSize", (None,)), ("SphericalDiameter", (side,)),
                             ("SphericalRadius", (side,)), ("Depth", (side,)),
                             ("CurveLength", (side,))):
            features = [self.add("TolerancedFeature", "Feature", References=[
                (self.solid, [face_at(self.solid.Shape, p) if p else cone_name])])
                for p in points]
            self.add("Dimension", name, Type=name, Features=features,
                     Plane=App.Placement(V(5, 5, 10), App.Rotation()))
        self.doc.recompute()
        for view in (self.look(), self.look(V(0, -1, 0), at=(140, 40))):
            result = TechDrawPMI.importAnnotations(view)
            self.assertEqual({d.Name: why for d, why in result.left},
                             {"Angle": TechDrawPMI.AXIS,
                              "AngularSize": TechDrawPMI.ANGLE,
                              "SphericalDiameter": TechDrawPMI.KIND,
                              "SphericalRadius": TechDrawPMI.KIND, "Depth": TechDrawPMI.KIND,
                              "CurveLength": TechDrawPMI.KIND})

    def corner(self, point):
        for i, v in enumerate(self.solid.Shape.Vertexes):
            if v.Point.isEqual(point, 1e-6):
                return "Vertex%d" % (i + 1)
        self.fail("no corner at %s" % point)

    def test_a_distance_to_a_corner(self):
        """Between two corners, or a corner and a face, it comes over on the corners
        the view shows, by its 3D number, and follows the model; not where the view
        shows it shorter (register 1327)"""
        notch = Part.makeBox(20, 15, 10, V(40, 25, 0))
        self.part(Part.makeBox(60, 40, 10).cut(notch))
        shape = self.solid.Shape
        a, b, high = V(40, 40, 10), V(60, 25, 10), V(0, 0, 0)
        up = App.Placement(V(30, 20, 10), App.Rotation())
        left_face = face_at(shape, V(0, 20, 5))
        for name, first, second in (
                ("Slanting", self.corner(a), self.corner(b)),
                ("Level", self.corner(V(0, 0, 10)), self.corner(V(60, 0, 10))),
                ("ToFace", left_face, self.corner(a)),
                ("Through", self.corner(high), self.corner(a))):
            self.add("Dimension", name, Type="Distance", Plane=up, AutoPlace=False,
                     References=[(self.solid, [first])],
                     SecondReferences=[(self.solid, [second])])
        self.doc.recompute()
        view = self.look()
        result = TechDrawPMI.importAnnotations(view)
        got = {o.Source.Name: o for o in result[0]}
        self.assertEqual(sorted(got), ["Level", "Slanting", "ToFace"])
        self.assertEqual({o.Name: why for o, why in result.left},
                         {"Through": TechDrawPMI.NOT_TRUE})
        self.doc.recompute()
        for name, kind, value in (("Slanting", "Distance", 25), ("Level", "DistanceX", 60),
                                  ("ToFace", "DistanceX", 40)):
            self.assertEqual(got[name].Type, kind, name)
            self.assertAlmostEqual(got[name].getRawValue(), value, places=4, msg=name)
            self.assertAlmostEqual(got[name].Source.Nominal.Value, value, places=6, msg=name)
        # aslant: on the same corners, by the same number
        slant = App.Rotation(V(1, 0, 0), 50).multiply(App.Rotation(V(0, 1, 0), 25))
        view = self.look(slant.multVec(V(0, 0, 1)), slant.multVec(V(1, 0, 0)))
        result = TechDrawPMI.importAnnotations(view, every=True)
        self.assertIn("Level", {o.Source.Name for o in result[0]},
                      [(o.Name, why) for o, why in result.left])

    def test_what_is_left_out_is_named_at_each_sync(self):
        """An annotation the page cannot show is told of at each sync, as news only
        the first time (register 1327)"""
        self.plate()
        pview = self.add("View", "Plan", Standard="Top")
        self.add("Dimension", "Height", Type="Distance", Views=[pview],
                 References=[(self.solid, [self.corner(V(0, 0, 0))])],
                 SecondReferences=[(self.solid, [self.corner(V(60, 40, 10))])],
                 Plane=App.Placement(V(5, 5, 10), App.Rotation()), AutoPlace=False)
        self.doc.recompute()
        _page, (view,) = TechDrawPMI.pageFromViews([pview])
        height = self.doc.getObject("Height")
        self.assertEqual(TechDrawPMI.missing(view), [height])
        for _again in range(2):
            got = TechDrawPMI.importAnnotations(view, sync=True)
            self.assertEqual((got.left, got.news), ([(height, TechDrawPMI.NOT_TRUE)], False))
        self.assertEqual(TechDrawPMI.missing(view), [height])

    def edge(self, *points):
        for i, e in enumerate(self.solid.Shape.Edges):
            if all(e.distToShape(Part.Vertex(p))[0] < 1e-6 for p in points):
                return "Edge%d" % (i + 1)
        self.fail("no edge at %s" % (points,))

    def test_the_length_of_an_edge(self):
        """A straight edge's length comes over between its ends, a curved one's along
        it, each following the model; not where the view shows the edge aslant or on
        end, and a closed one's is told of (register 972)"""
        corner = Part.makeCylinder(10, 10, V(50, 30, 0))
        square = Part.makeBox(10, 10, 10, V(50, 30, 0))
        self.part(Part.makeBox(60, 40, 10).cut(square).fuse(corner).removeSplitter()
                  .cut(Part.makeCylinder(4, 10, V(20, 20, 0))))
        on_arc = [V(50 + 10 * math.cos(a), 30 + 10 * math.sin(a), 10)
                  for a in (0, math.pi / 4, math.pi / 2)]
        for name, points in (("Front", (V(1, 0, 10), V(59, 0, 10))), ("Arc", on_arc),
                             ("Rim", (V(24, 20, 10), V(16, 20, 10))),
                             ("Up", (V(0, 0, 1), V(0, 0, 9)))):
            feat = self.add("TolerancedFeature", "Feature",
                            References=[(self.solid, [self.edge(*points)])])
            self.add("Dimension", name, Type="CurveLength", Features=[feat])
        self.doc.getObject("Front").Upper = 0.2
        self.doc.getObject("Front").Lower = -0.2
        self.doc.recompute()
        view = self.look()
        result = TechDrawPMI.importAnnotations(view, every=True)
        got = {o.Source.Name: o for o in result[0]}
        self.assertEqual(sorted(got), ["Arc", "Front"])
        self.assertEqual({o.Name: why for o, why in result.left},
                         {"Rim": TechDrawPMI.CLOSED, "Up": TechDrawPMI.NOT_TRUE})
        self.doc.recompute()
        front, arc = got["Front"], got["Arc"]
        self.assertEqual((front.Type, front.MeasureAlongEdge), ("DistanceX", False))
        self.assertAlmostEqual(front.getRawValue(), 60, places=4)
        self.assertAlmostEqual(front.OverTolerance.Value, 0.2)
        self.assertEqual((arc.Type, arc.MeasureAlongEdge), ("Distance", True))
        self.assertAlmostEqual(arc.getRawValue(), 5 * math.pi, places=4)
        self.assertTrue(arc.FormatSpec.startswith("\u25e0"), arc.FormatSpec)
        for d in (front, arc):
            self.assertNotIn("Invalid", d.State, d.Label)
        # Again: the same two, as they are
        subs = [TechDrawPMI._subs(d) for d in (front, arc)]
        made, updated, removed = TechDrawPMI.importAnnotations(view, every=True)
        self.assertEqual((made, removed), ([], []))
        self.assertEqual(sorted(o.Name for o in updated), sorted((front.Name, arc.Name)))
        self.assertEqual([TechDrawPMI._subs(d) for d in (front, arc)], subs)

    def test_the_size_of_a_picked_edge(self):
        """An arc's radius and a rim's diameter come over from the edge itself, one on
        the far side too, to the circle the view shows there; not where it shows the
        edge from beside (register 972)"""
        box = Part.makeBox(60, 40, 10)
        box = box.makeFillet(5, [e for e in box.Edges if abs(e.tangentAt(0).z) > 0.9])
        self.part(box.cut(Part.makeCylinder(4, 10, V(30, 20, 0))))
        middle = V(55 + 5 * math.cos(math.pi / 4), 35 + 5 * math.sin(math.pi / 4), 0)
        other = V(5 - 5 * math.cos(math.pi / 4), 5 - 5 * math.sin(math.pi / 4), 0)
        for name, kind, points in (
                ("Arc", "Radius", (middle + V(0, 0, 10), V(60, 35, 10))),
                ("Under", "Radius", (other, V(0, 5, 0))),
                ("Rim", "Diameter", (V(34, 20, 10), V(26, 20, 10)))):
            feat = self.add("TolerancedFeature", "Feature",
                            References=[(self.solid, [self.edge(*points)])])
            self.add("Dimension", name, Type=kind, Features=[feat])
        self.doc.recompute()
        view = self.look()
        result = TechDrawPMI.importAnnotations(view, every=True)
        self.assertEqual({o.Name: why for o, why in result.left}, {})
        got = {o.Source.Name: o for o in result[0]}
        self.assertEqual(sorted(got), ["Arc", "Rim", "Under"])
        self.doc.recompute()
        for name, kind, size, centre in (("Arc", "Radius", 5, V(25, 15, 0)),
                                         ("Under", "Radius", 5, V(-25, -15, 0)),
                                         ("Rim", "Diameter", 8, V(0, 0, 0))):
            d = got[name]
            self.assertEqual(d.Type, kind)
            self.assertAlmostEqual(d.getRawValue(), size, places=4)
            self.assertNotIn("Invalid", d.State, name)
            shown = view.getEdgeByIndex(int(TechDrawPMI._subs(d)[0][4:]))
            self.assertLess((shown.Curve.Center - centre).Length, 1e-4, name)
        beside = self.look(V(0, -1, 0), at=(140, 40))
        result = TechDrawPMI.importAnnotations(beside, every=True)
        self.assertEqual({o.Name: why for o, why in result.left},
                         {n: TechDrawPMI.NOT_TRUE for n in ("Arc", "Rim", "Under")})

    def test_one_diameter_for_several_holes(self):
        shape = Part.makeBox(60, 40, 10)
        spots = ((10, 10), (50, 10), (10, 30), (50, 30))
        for x, y in spots:
            shape = shape.cut(Part.makeCylinder(3, 10, V(x, y, 0)))
        self.part(shape)
        feat = self.add("TolerancedFeature", "Feature", References=[
            (self.solid, [face_at(self.solid.Shape, V(x + 3, y, 5)) for x, y in spots])])
        self.add("Dimension", "Holes", Type="Diameter", Features=[feat], Fit="H7")
        self.doc.recompute()
        view = self.look()
        made = TechDrawPMI.importAnnotations(view, every=True)[0]
        self.assertEqual(len(made), 1)
        self.doc.recompute()
        self.assertTrue(made[0].FormatSpec.startswith("4X "), made[0].FormatSpec)
        self.assertTrue(made[0].FormatSpec.endswith(" H7"), made[0].FormatSpec)
        self.assertAlmostEqual(made[0].getRawValue(), 6, places=4)

    def test_one_dimension_outside_another(self):
        """Beside one that is there it stands further out, its extension lines past
        the ends of the other's line, and touches neither its line nor its text"""
        self.plate()
        sides = self.add("TolerancedFeature", "Feature", References=[
            (self.solid, [face_at(self.solid.Shape, p) for p in (V(30, 0, 5), V(30, 40, 5))])])
        plane = App.Placement(V(-10, 20, 10), App.Rotation())
        self.add("Dimension", "Inner", Type="Width", Features=[sides], Plane=plane)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        # The same again, where the first is now
        outer = self.add("Dimension", "Outer", Type="Width", Features=[sides], Plane=plane)
        self.doc.recompute()
        TechDrawPMI.importAnnotations(view)
        dims = {d.Source.Name: d for d in self.doc.Objects
                if d.isDerivedFrom("TechDraw::DrawViewDimension") and d.Source}
        self.assertEqual(sorted(dims), ["Inner", "Outer"])
        size = TechDrawPMI._text_size(outer, "DistanceY")
        drawn = {}
        for name, d in dims.items():
            at = (d.X.Value, d.Y.Value)
            drawn[name] = (TechDrawPMI._dimension_lines(
                view, TechDrawPMI._subs(d), d.Type, at, size, 1.0),
                (at[0] - size[0] / 2, at[1] - size[1] / 2, at[0] + size[0] / 2,
                 at[1] + size[1] / 2))
        for a, b in (("Inner", "Outer"), ("Outer", "Inner")):
            lines, text = drawn[a][0], drawn[b][1]
            self.assertFalse([s for s in lines if TechDrawPMI._clip(text, *s)], (a, b))
        x = {n: lines[-1][0][0] for n, (lines, _t) in drawn.items()}
        self.assertEqual((x["Inner"] < -30, x["Outer"] < -30), (True, True), x)
        self.assertGreater(abs(x["Inner"] - x["Outer"]), 4.0, x)

    def test_the_lettering_is_the_drawing_s(self):
        """With no size set, the places are planned for the size the marks are drawn
        at, TechDraw's own default"""
        grp = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/Dimensions")
        had = grp.GetFloat("FontSize", 0.0)
        grp.RemFloat("FontSize")
        try:
            self.assertEqual(TechDrawPMI._height(), 2.5)
        finally:
            if had:
                grp.SetFloat("FontSize", had)


class TestAngles(TestMarksOnTheirOwnFace):
    """Register 882: an angle between two flat faces seen edge-on becomes
    TechDraw's own angle dimension, linked, showing the number the 3D one has: of
    the two its lines make, 60 and 120, the one meant, or none. In 3D a new one is
    the one its faces form (885); an older file's may be the other"""

    def corner(self, degrees, cut=0.0):
        """A plate with a corner of \a degrees at the origin between its lower side
        and its slanted one, that corner cut off by \a cut: its outline"""
        a = math.radians(degrees)
        d = V(math.cos(a), math.sin(a), 0)
        pts = [V(cut, 0, 0), V(80, 0, 0), V(80, 35, 0), d * (35 / math.sin(a))]
        if cut:
            pts.append(d * cut)
        return Part.Face(Part.makePolygon(pts + pts[:1])).extrude(V(0, 0, 10))

    def angled(self, degrees, given=None, cut=0.0, kind="Angle"):
        """The corner's angle dimensioned in 3D, \a given as a file's value"""
        self.degrees = degrees
        a = math.radians(degrees)
        self.part(self.corner(degrees, cut))
        points = (V(50, 0, 5), V(30 * math.cos(a), 30 * math.sin(a), 5))
        faces = [face_at(self.solid.Shape, p) for p in points]
        if kind == "Angle":
            features = [self.add("TolerancedFeature", "Feature", References=[(self.solid, [f])])
                        for f in faces]
        else:
            features = [self.add("TolerancedFeature", "Feature",
                                 References=[(self.solid, faces)])]
        dim = self.add("Dimension", "Corner", Type=kind, Features=features,
                       Plane=App.Placement(V(0, 0, 10), App.Rotation()))
        if given:
            dim.Nominal = given
        self.doc.recompute()
        self.dim = dim
        return dim

    def drawn(self, view):
        """What is drawn of the 3D dimension on \a view, up to date"""
        self.doc.recompute()
        self.assertTrue(wait_for(view))
        self.doc.recompute()
        got = [d for d in self.doc.Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")
               and d.Source == self.dim and d.References2D[0][0] == view]
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].isValid(), got[0].getStatusString())
        return got[0]

    def imports(self, view):
        result = TechDrawPMI.importAnnotations(view)
        self.assertEqual(result.left, [])
        return self.drawn(view)

    def test_the_side_the_3d_one_measures(self):
        """Sharp and blunt corners, 3D measuring the angle they form or, as a file
        may have it, the other one; two faces of one feature too"""
        for degrees, given, value, beside in ((60, None, 60, False), (120, None, 120, False),
                                              (120, 60, 60, True), (60, 120, 120, True),
                                              (90, None, 90, False), (35, None, 35, False),
                                              (155, None, 155, False), (155, 25, 25, True)):
            for kind in ("Angle", "AngularSize"):
                with self.subTest((degrees, given, kind)):
                    dim = self.angled(degrees, given, kind=kind)
                    self.assertAlmostEqual(dim.Nominal.Value, value, places=6)
                    d = self.imports(self.look())
                    self.assertEqual((d.Type, d.Supplement), ("Angle", beside))
                    self.assertAlmostEqual(d.getRawValue(), value, places=6)

    def test_faces_that_do_not_meet(self):
        """The corner cut off: the lines meet outside the part"""
        for degrees, beside in ((60, False), (120, True)):
            with self.subTest(degrees):
                self.angled(degrees, 60, cut=12.0)
                d = self.imports(self.look())
                self.assertEqual(d.Supplement, beside)
                self.assertAlmostEqual(d.getRawValue(), 60.0, places=6)

    def test_neither_side_is_left_out(self):
        """A 3D value the lines do not make, nor their supplement: nothing drawn,
        and told"""
        dim = self.angled(60)
        view = self.look()
        dim.Nominal = 75
        result = TechDrawPMI.importAnnotations(view)
        self.assertEqual((result[0], result.left), ([], [(dim, TechDrawPMI.NOT_TRUE)]))

    def test_the_model_changed_across_90(self):
        """The part's corner from 60 to 100 and on to 120 and back: the drawing
        shows what the 3D one measures, with nothing imported again"""
        self.angled(60)
        view = self.look()
        d = self.imports(view)
        for degrees in (100, 120, 90, 60, 100):
            with self.subTest(degrees):
                self.solid.Shape = self.corner(degrees)
                self.assertIs(self.drawn(view), d)
                # The 3D one keeps to the angle the faces form (887)
                self.assertAlmostEqual(self.dim.Nominal.Value, degrees, places=6)
                self.assertAlmostEqual(d.getRawValue(), degrees, places=5)

    def test_its_3d_one_gone(self):
        """It keeps the side it shows"""
        self.angled(120, 60)
        view = self.look()
        d = self.imports(view)
        self.doc.removeObject(self.dim.Name)
        d.touch()
        self.doc.recompute()
        self.assertTrue(d.Supplement)
        self.assertAlmostEqual(d.getRawValue(), 60.0, places=6)

    def test_linked_both_ways(self):
        """Tolerance, basic and decimals: set on either, the other has them"""
        dim = self.angled(120, 60)
        dim.Upper, dim.Lower, dim.DecimalPlaces = 0.5, -0.25, 1
        view = self.look()
        d = self.imports(view)
        self.assertAlmostEqual(d.OverTolerance.Value, 0.5)
        self.assertAlmostEqual(d.UnderTolerance.Value, -0.25)
        self.assertRegex(d.FormatSpec, r"%\.1[a-zA-Z]")
        self.assertRegex(d.FormatSpecOverTolerance, r"%\+\.1[a-zA-Z]")
        d.OverTolerance = 1.5
        self.assertAlmostEqual(dim.Upper.Value, 1.5)
        d.TheoreticalExact = True
        self.assertTrue(dim.Basic)
        dim.Basic = False
        self.doc.recompute()
        self.assertFalse(d.TheoreticalExact)
        self.assertAlmostEqual(d.OverTolerance.Value, 1.5)

    def test_again_it_stays(self):
        """Imported again: the one dimension, where it was; where the user put it;
        and after its side changed, drawn on that"""
        self.angled(120, 60)
        view = self.look()
        d = self.imports(view)
        for at in ((d.X.Value, d.Y.Value), (d.X.Value + 6, d.Y.Value + 4)):
            d.X, d.Y = at
            self.assertIs(self.imports(view), d)
            self.assertEqual((d.X.Value, d.Y.Value), at)
            self.assertAlmostEqual(d.getRawValue(), 60.0, places=6)
        self.dim.AngleSide = "Formed"
        self.doc.recompute()
        self.assertAlmostEqual(self.imports(view).getRawValue(), 120.0, places=6)
        self.assertFalse(d.Supplement)

    def test_placed_by_itself_it_comes(self):
        """In 3D placed by itself it lies in the plane its two faces are edge-on in:
        it faces the view that shows it"""
        dim = self.angled(120)
        dim.AutoPlace = True
        self.doc.recompute()
        self.assertGreater(dim.Plane.Rotation.multVec(V(0, 0, 1)).z, 1 - 1e-9)
        self.assertAlmostEqual(self.imports(self.look()).getRawValue(), 120.0, places=6)

    def test_the_text_between_its_lines(self):
        """Its text stands between the two lines it measures, on the sheet and off
        the part's lines, at three scales"""
        for degrees, given in ((30, None), (60, None), (120, None), (120, 60), (150, 30)):
            for scale in (0.5, 1.0, 1.5):
                with self.subTest((degrees, given, scale)):
                    self.angled(degrees, given)
                    view = self.look(scale=scale)
                    d = self.imports(view)
                    wedge = TechDrawPMI._Wedge(view, TechDrawPMI._subs(d), scale, d.Supplement)
                    self.assertAlmostEqual(wedge.degrees(), d.getRawValue(), places=6)
                    at = (d.X.Value, d.Y.Value)
                    a = math.atan2(at[1] - wedge.apex[1], at[0] - wedge.apex[0])
                    part = math.remainder(a - wedge.start, 2 * math.pi) / wedge.sweep
                    self.assertTrue(0.05 < part < 0.95, part)
                    box = wedge.text(at, TechDrawPMI._text_size(self.dim, "Angle"))
                    bounds, _boxes = TechDrawPMI._sheet(view)
                    self.assertTrue(bounds[0] <= box[0] and bounds[1] <= box[1]
                                    and box[2] <= bounds[2] and box[3] <= bounds[3], box)
                    self.assertFalse([s for s in TechDrawPMI._lines(
                        view, view.getEdgeNames(), scale) if TechDrawPMI._clip(box, *s)])

    def test_the_frames_keep_off_it(self):
        """No frame on its text or within 4 mm of its arc, no leader across either"""
        for degrees, given in ((60, None), (120, None), (120, 60)):
            with self.subTest((degrees, given)):
                self.angled(degrees, given)
                top = V(40, 25, 10)
                for name, value in (("Flat", 0.05), ("Flat2", 0.1), ("Flat3", 0.2)):
                    self.on("GeometricTolerance", name, top, Characteristic="Flatness",
                            Value=value)
                self.doc.recompute()
                view = self.look()
                d = self.imports(view)
                size = TechDrawPMI._text_size(self.dim, "Angle")
                at = (d.X.Value, d.Y.Value)
                wedge = TechDrawPMI._Wedge(view, TechDrawPMI._subs(d), 1.0, d.Supplement)
                lines, text = wedge.lines(at, size), wedge.text(at, size)
                got = self.got(view)
                self.assertEqual(len(got), 3)
                for name, c in got.items():
                    b = TechDrawPMI._box(c, 1.0)
                    seg = TechDrawPMI._leader(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                                              (b[2] - b[0], b[3] - b[1]),
                                              (c.OriginX.Value, c.OriginY.Value))
                    self.assertFalse(TechDrawPMI._overlap(b, text), name)
                    self.assertFalse(TechDrawPMI._clip(text, *seg), name)
                    self.assertFalse([s for s in lines if TechDrawPMI._crosses(*seg, *s)], name)
                    frame = Part.makePlane(b[2] - b[0], b[3] - b[1], V(b[0], b[1], 0))
                    for p, q in lines[2:]:
                        arc = Part.makeLine(V(*p, 0), V(*q, 0))
                        self.assertGreater(frame.distToShape(arc)[0], 4.0 - 1e-2, name)


class TestHoleDistances(TestMarksOnTheirOwnFace):
    """Register 891: a distance to a hole or a pin comes to the view along its axis
    as TechDraw's own distance dimension, holding on to the view's point at its
    centre; nothing is added to the view for it"""

    # The holes' and the pin's centres on the plate's top, 100 x 60
    HOLES = {"low": (20, 15), "level": (70, 15), "above": (20, 45), "askew": (60, 45)}
    PIN = (85, 40)

    def drilled(self, sink=False):
        plate = Part.makeBox(100, 60, 10)
        for x, y in self.HOLES.values():
            plate = plate.cut(Part.makeCylinder(4, 10, V(x, y, 0)))
            if sink:
                plate = plate.cut(Part.makeCylinder(7, 4, V(x, y, 6)))
        self.part(plate.fuse(Part.makeCylinder(5, 20, V(*self.PIN, 0))).removeSplitter())

    def feature(self, what):
        """A hole or the pin by its name, or the face at a place"""
        if isinstance(what, App.Vector):
            point = what
        elif what == "pin":
            point = V(self.PIN[0] + 5, self.PIN[1], 15)
        else:
            x, y = self.HOLES[what]
            point = V(x + 4, y, 2)
        return self.add("TolerancedFeature", "Feature",
                        References=[(self.solid, [face_at(self.solid.Shape, point)])])

    def distance(self, a, b, name="Dist", **props):
        dim = self.add("Dimension", name, Type="Distance",
                       Features=[self.feature(a), self.feature(b)], **props)
        self.doc.recompute()
        self.assertEqual(dim.Condition, "Ok", dim.ConditionMessage)
        return dim

    def drawn(self, view, dim):
        self.doc.recompute()
        self.assertTrue(wait_for(view))
        self.doc.recompute()
        got = [d for d in self.doc.Objects if d.isDerivedFrom("TechDraw::DrawViewDimension")
               and d.Source == dim and d.References2D[0][0] == view]
        self.assertEqual(len(got), 1)
        self.assertTrue(got[0].isValid(), got[0].getStatusString())
        return got[0]

    def test_to_the_centres(self):
        """Hole to edge, pin to face, hole to hole and hole to pin: level, upright and
        askew, each its 3D number between the centres; the view has no more lines
        nor points than before"""
        left, low = V(0, 30, 5), V(50, 0, 5)
        for a, b, kind, value in (
                ("low", left, "DistanceX", 20), (low, "low", "DistanceY", 15),
                ("pin", left, "DistanceX", 85), ("low", "level", "DistanceX", 50),
                ("low", "above", "DistanceY", 30), ("above", "low", "DistanceY", 30),
                ("low", "askew", "Distance", 50), ("level", "pin", "Distance",
                                                    math.hypot(15, 25))):
            for scale in (0.75, 1.0):
                with self.subTest((str(a), str(b), scale)):
                    self.drilled()
                    dim = self.distance(a, b)
                    self.assertAlmostEqual(dim.Nominal.Value, value, places=6)
                    view = self.look(scale=scale)
                    had = len(view.getEdgeNames()), len(view.getVertexNames())
                    result = TechDrawPMI.importAnnotations(view)
                    self.assertEqual(result.left, [])
                    d = self.drawn(view, dim)
                    self.assertEqual(d.Type, kind)
                    self.assertAlmostEqual(d.getRawValue(), value, places=5)
                    self.assertEqual((len(view.getEdgeNames()), len(view.getVertexNames())), had)
                    # It ends at the centres
                    ends = d.getLinearPoints()
                    for what, end in zip((a, b), (ends[0], ends[1])):
                        if isinstance(what, str):
                            x, y = self.PIN if what == "pin" else self.HOLES[what]
                            near = min(math.hypot(p.x / scale - (x - 50),
                                                  -p.y / scale - (y - 30)) for p in ends)
                            self.assertLess(near, 1e-4, what)

    def test_each_has_a_line_of_its_own(self):
        """A plate's length and width, and where a hole is from the same sides, all
        brought over at once: no two stand on one line, the shorter one's
        text not on the longer one's line"""
        for scale in (0.75, 1.0, 1.5):
            for size in ((80, 50), (60, 60)):
                with self.subTest((scale, size)):
                    w, h = size
                    self.part(Part.makeBox(w, h, 10).cut(
                        Part.makeCylinder(4, 10, V(20, h / 2, 0))))
                    hole, left, front = V(24, h / 2, 5), V(0, 5, 5), V(5, 0, 5)
                    for name, far in (("Long", V(w, 5, 5)), ("Wide", V(5, h, 5))):
                        self.add("Dimension", name, Type="Distance", Features=[
                            self.feature(left if name == "Long" else front), self.feature(far)])
                    for name, side in (("Across", left), ("Up", front)):
                        self.add("Dimension", name, Type="Distance",
                                 Features=[self.feature(side), self.feature(hole)])
                    self.doc.recompute()
                    view = self.look(scale=scale)
                    self.assertEqual(TechDrawPMI.importAnnotations(view).left, [])
                    lines, texts = {}, {}
                    for d in self.doc.findObjects("TechDraw::DrawViewDimension"):
                        if d.References2D[0][0] != view:
                            continue
                        at, text = (d.X.Value, d.Y.Value), TechDrawPMI._text_size(d.Source, d.Type)
                        name = d.Source.Label.rstrip("0123456789")
                        lines[name] = TechDrawPMI._dimension_lines(
                            view, TechDrawPMI._subs(d), d.Type, at, text, scale)[-1]
                        texts[name] = (at[0] - text[0] / 2, at[1] - text[1] / 2,
                                       at[0] + text[0] / 2, at[1] + text[1] / 2)
                    self.assertEqual(sorted(lines), ["Across", "Long", "Up", "Wide"])
                    for a, b, i in (("Across", "Long", 1), ("Up", "Wide", 0)):
                        self.assertGreater(abs(lines[a][0][i] - lines[b][0][i]), 4.0, (a, lines))
                        for one, other in ((a, b), (b, a)):
                            self.assertFalse(TechDrawPMI._clip(texts[one], *lines[other]),
                                             (one, lines, texts))

    def test_a_counterbored_hole(self):
        """Its bore and its hole have one centre"""
        self.drilled(sink=True)
        dim = self.distance("low", "level")
        view = self.look()
        self.assertEqual(TechDrawPMI.importAnnotations(view).left, [])
        self.assertAlmostEqual(self.drawn(view, dim).getRawValue(), 50, places=5)

    def test_from_the_side_it_is_told(self):
        """Seen from the side a hole has no centre: left out, as not shown true"""
        self.drilled()
        dim = self.distance("low", V(0, 30, 5))
        view = self.look(V(0, -1, 0))
        result = TechDrawPMI.importAnnotations(view, every=True)
        self.assertEqual((result[0], result.left), ([], [(dim, TechDrawPMI.NOT_TRUE)]))

    def test_it_follows_the_hole(self):
        """The hole moved in the model, the drawing follows; its tolerance either way;
        imported again nothing moves"""
        self.drilled()
        dim = self.distance("low", V(0, 30, 5), Upper=0.2, Lower=-0.1)
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        d = self.drawn(view, dim)
        self.assertAlmostEqual(d.OverTolerance.Value, 0.2)
        d.UnderTolerance = -0.3
        self.assertAlmostEqual(dim.Lower.Value, -0.3)
        at = (d.X.Value, d.Y.Value)
        TechDrawPMI.importAnnotations(view)
        self.assertEqual((d.X.Value, d.Y.Value), at)
        self.HOLES = dict(self.HOLES, low=(26, 15))
        plate = Part.makeBox(100, 60, 10)
        for x, y in self.HOLES.values():
            plate = plate.cut(Part.makeCylinder(4, 10, V(x, y, 0)))
        self.solid.Shape = plate.fuse(Part.makeCylinder(5, 20, V(*self.PIN, 0))).removeSplitter()
        self.assertAlmostEqual(self.drawn(view, dim).getRawValue(), 26, places=5)
        self.assertAlmostEqual(dim.Nominal.Value, 26, places=5)

    def test_placed_by_itself_it_comes(self):
        """Placed by itself in 3D it faces the view along the holes, and comes to
        stand as it does there"""
        self.drilled()
        dims = [self.distance("low", "level", "Level"), self.distance("low", "askew", "Askew"),
                self.distance("low", V(0, 30, 5), "Edge")]
        view = self.look()
        self.assertEqual(TechDrawPMI.importAnnotations(view).left, [])
        for dim in dims:
            d = self.drawn(view, dim)
            self.assertAlmostEqual(d.getRawValue(), dim.Nominal.Value, places=5)
            # and stands outside the part, as there; the slanted one where the
            # sheet has room for its lines
            if d.Type != "Distance":
                self.assertFalse(abs(d.X.Value) < 50 and abs(d.Y.Value) < 30,
                                 (dim.Label, d.X.Value, d.Y.Value))

    def test_its_lines_stay_on_the_sheet(self):
        """The part high on the sheet: a slanted distance on the side of it where its
        arrows are inside the border too, not its text alone"""
        self.drilled()
        dim = self.distance("low", "askew")
        for y in (110, 150, 130, 100):
            with self.subTest(y):
                view = self.look(at=(140, y))
                TechDrawPMI.importAnnotations(view)
                d = self.drawn(view, dim)
                bounds, _boxes = TechDrawPMI._sheet(view)
                for line in TechDrawPMI._dimension_lines(
                        view, TechDrawPMI._subs(d), d.Type, (d.X.Value, d.Y.Value),
                        TechDrawPMI._text_size(dim, d.Type), 1.0):
                    for p in line:
                        self.assertTrue(TechDrawPMI._within(bounds, p), (p, bounds))
                # its place is the next one's
                self.doc.removeObject(d.Name)
                self.doc.removeObject(view.Name)

    def test_the_frames_keep_off_it(self):
        """No frame within 4 mm of its line, on its text, nor a leader across it; the
        slanted one's too"""
        self.drilled()
        dims = [self.distance("low", "askew", "Askew"), self.distance("low", "level", "Level")]
        for name, value in (("Flat", 0.05), ("Flat2", 0.1), ("Flat3", 0.2)):
            self.on("GeometricTolerance", name, V(40, 30, 10), Characteristic="Flatness",
                    Value=value)
        self.doc.recompute()
        view = self.look()
        TechDrawPMI.importAnnotations(view)
        got = self.got(view)
        self.assertEqual(len(got), 3)
        for dim in dims:
            d = self.drawn(view, dim)
            lines = TechDrawPMI._dimension_lines(view, TechDrawPMI._subs(d), d.Type,
                                                 (d.X.Value, d.Y.Value),
                                                 TechDrawPMI._text_size(dim, d.Type), 1.0)
            self.assertEqual(len(lines), 3)
            line = Part.makeLine(V(*lines[-1][0], 0), V(*lines[-1][1], 0))
            self.assertAlmostEqual(line.Length, dim.Nominal.Value, places=5)
            for name, c in got.items():
                b = TechDrawPMI._box(c, 1.0)
                frame = Part.makePlane(b[2] - b[0], b[3] - b[1], V(b[0], b[1], 0))
                self.assertGreater(frame.distToShape(line)[0], 4.0 - 1e-2, (name, dim.Label))
                seg = TechDrawPMI._leader(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                                          (b[2] - b[0], b[3] - b[1]),
                                          (c.OriginX.Value, c.OriginY.Value))
                self.assertFalse(TechDrawPMI._crosses(*seg, *lines[-1]), (name, dim.Label))


# Their tests run once, not again in the classes made from it
for _name in [n for n in dir(TestMarksOnTheirOwnFace) if n.startswith("test_")]:
    for _class in (TestAngles, TestHoleDistances):
        if _name not in vars(_class):
            setattr(_class, _name, None)
