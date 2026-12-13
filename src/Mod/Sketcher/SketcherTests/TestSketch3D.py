# SPDX-License-Identifier: LGPL-2.1-or-later

# The 3D sketch, phase S1 (docs/Sketch3D.md section 10): the object, its solver facade,
# external references, the output shape, the Python API and save / restore.

import math
import os
import tempfile
import unittest

import FreeCAD as App
import Part
import Sketcher

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-sketchtest-")
tearDownModule = _temp.remove

V = App.Vector


def addPath(sk):
    """A pipe route from the origin: 10 along X, 20 along Z, then 15 perpendicular to
    both. Fully constrained; returns the constraint indices of the three lengths."""
    l0 = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(9, 0.5, 0.3)))
    l1 = sk.addGeometry(Part.LineSegment(V(9, 0.5, 0.3), V(9.4, 0.2, 18)))
    l2 = sk.addGeometry(Part.LineSegment(V(9.4, 0.2, 18), V(10, 14, 19)))
    cons = [
        Sketcher.Constraint("Coincident", -1, 1, l0, 1),
        Sketcher.Constraint("Coincident", l0, 2, l1, 1),
        Sketcher.Constraint("Coincident", l1, 2, l2, 1),
        Sketcher.Constraint("AlongX", l0),
        Sketcher.Constraint("AlongZ", l1),
        Sketcher.Constraint("Perpendicular", l1, l2),
        Sketcher.Constraint("Perpendicular", l0, l2),
    ]
    sk.addConstraint(cons)
    return sk.addConstraint(
        [
            Sketcher.Constraint("Distance", l0, 10.0),
            Sketcher.Constraint("Distance", l1, 20.0),
            Sketcher.Constraint("Distance", l2, 15.0),
        ]
    )


class TestSketch3D(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("TestSketch3D")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def assertVector(self, a, b, tol=1e-7):
        self.assertLess((a - b).Length, tol, f"{a} != {b}")

    def testDiagnosisAfterUndo(self):
        """Undo and redo leave the diagnosis of what is there, not of what
        was undone"""
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 2)))
        sk.addConstraint(Sketcher.Constraint("AlongX", line))
        self.doc.UndoMode = 1
        self.doc.openTransaction("redundant")
        sk.addConstraint(Sketcher.Constraint("DistanceX", line, 10.0))
        sk.addConstraint(Sketcher.Constraint("Distance", line, 10.0))
        self.doc.commitTransaction()
        self.assertEqual(sk.Redundant, [2])
        self.doc.undo()
        self.assertEqual(len(sk.Constraints), 1)
        self.assertEqual((sk.Redundant, sk.Conflicting, sk.DoF), ([], [], 4))
        self.doc.redo()
        self.assertEqual(len(sk.Constraints), 3)
        self.assertEqual(sk.Redundant, [2])

    def testPathSolves(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        addPath(sk)
        self.assertEqual(sk.solve(), 0)
        self.assertEqual(sk.DoF, 0)
        self.assertEqual((sk.Conflicting, sk.Redundant, sk.Malformed), ([], [], []))
        g = sk.Geometry
        self.assertVector(g[0].EndPoint, V(10, 0, 0))
        self.assertVector(g[1].EndPoint, V(10, 0, 20))
        self.assertVector(g[2].EndPoint, V(10, 15, 20))
        self.doc.recompute()
        self.assertEqual(sk.Shape.ShapeType, "Wire")
        self.assertEqual(len(sk.Shape.Edges), 3)
        self.assertAlmostEqual(sk.Shape.Length, 45, 7)

    def testDiagnosis(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        # a new one, nothing in it: fully constrained, not unknown
        self.assertEqual(sk.DoF, 0)
        line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 2)))
        self.assertEqual(sk.DoF, 6)
        sk.addConstraint(Sketcher.Constraint("AlongX", line))
        self.assertEqual(sk.DoF, 4)
        sk.addConstraint(Sketcher.Constraint("DistanceX", line, 10.0))
        self.assertEqual(sk.DoF, 3)
        # The same length along X again: redundant.
        sk.addConstraint(Sketcher.Constraint("Distance", line, 10.0))
        self.assertEqual(sk.Redundant, [2])
        # A different one: conflicting, and the solve refuses.
        sk.delConstraint(2)
        sk.addConstraint(Sketcher.Constraint("Distance", line, 12.0))
        self.assertEqual(sorted(sk.Conflicting), [1, 2])
        self.assertEqual(sk.solve(), -3)
        # A 2D-only constraint is reported, not solved.
        sk.delConstraint(2)
        sk.addConstraint(Sketcher.Constraint("Horizontal", line))
        self.assertEqual(sk.Malformed, [2])

    def testWorkplaneRectangle(self):
        # A rectangle on a fixed workplane tilted 30 deg: 5 DOF; a fourth right angle
        # is implied and so redundant (docs/Sketch3D.md section 6). Fixed: blocked, as
        # Keep Plane makes it; a workplane without is solved for.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        pln = Part.Plane(V(0, 0, 40), V(0, -math.sin(math.pi / 6), math.cos(math.pi / 6)))
        wp = sk.addGeometry(pln)
        sk.addConstraint(Sketcher.Constraint("Block", wp))
        pts = [V(0, 0, 40), V(20, 0, 40), V(20, 8.7, 45), V(0, 8.7, 45)]
        lines = [sk.addGeometry(Part.LineSegment(pts[i], pts[(i + 1) % 4])) for i in range(4)]
        for i in range(4):
            sk.addConstraint(Sketcher.Constraint("Coincident", lines[i], 2, lines[(i + 1) % 4], 1))
            sk.addConstraint(Sketcher.Constraint("PointOnObject", lines[i], 1, wp))
        for i in range(3):
            sk.addConstraint(Sketcher.Constraint("Perpendicular", lines[i], lines[i + 1]))
        self.assertEqual(sk.DoF, 5)
        self.assertEqual(sk.Redundant, [])
        sk.addConstraint(Sketcher.Constraint("Perpendicular", lines[3], lines[0]))
        self.assertEqual(len(sk.Redundant), 1)
        # The workplane is construction: not in the shape.
        sk.delConstraint(len(sk.Constraints) - 1)
        self.doc.recompute()
        self.assertEqual(len(sk.Shape.Edges), 4)

    def testArcTangentBend(self):
        # Line - arc - line, tangent at both ends, radius 5: the routing bend.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        a = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(20, 0, 0)))
        circ = Part.Circle(V(20, 5, 0), V(0, 0, 1), 5)
        arc = sk.addGeometry(Part.ArcOfCircle(circ, -math.pi / 2, 0))
        # Drawn roughly up Z, as a line gets AlongZ: AlongZ equates the ends' X and Y,
        # so a line drawn along Y would start the solve at zero length.
        b = sk.addGeometry(Part.LineSegment(V(25, 5, 0), V(26, 6, 25)))
        # One at a time, solving after each, as the editor adds them. All at once, the
        # diagnosis runs at the drawn shape -- the arc a quarter turn from where it ends
        # up -- where the rank it measures is not the solution's, and it reports a
        # conflict; the 2D sketch diagnoses before it solves in the same way.
        for c in [
            Sketcher.Constraint("Coincident", -1, 1, a, 1),
            Sketcher.Constraint("AlongX", a),
            Sketcher.Constraint("Tangent", a, 2, arc, 1),
            Sketcher.Constraint("Tangent", arc, 2, b, 1),
            Sketcher.Constraint("Radius", arc, 5.0),
            Sketcher.Constraint("AlongZ", b),
            Sketcher.Constraint("Distance", a, 20.0),
            Sketcher.Constraint("Distance", b, 25.0),
        ]:
            sk.addConstraint(c)
            self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.solve(), 0)
        arcGeo = sk.Geometry[arc]
        self.assertAlmostEqual(arcGeo.Radius, 5, 7)
        # The second line is along Z, so the arc turned out of the XY plane into XZ.
        d = sk.Geometry[b].EndPoint - sk.Geometry[b].StartPoint
        self.assertAlmostEqual(abs(d.z), 25, 7)
        self.assertAlmostEqual(abs(d.x) + abs(d.y), 0, 7)
        self.assertVector(arcGeo.StartPoint, V(20, 0, 0))
        self.assertAlmostEqual(arcGeo.Axis.z, 0, 7)
        self.assertEqual(sk.DoF, 0)

    def testSweepAlongPath(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        addPath(sk)
        circle = self.doc.addObject("Part::Circle", "Profile")
        circle.Radius = 1
        circle.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(0, 1, 0), 90))
        sweep = self.doc.addObject("Part::Sweep", "Sweep")
        sweep.Sections = [circle]
        sweep.Spine = (sk, ["Edge1", "Edge2", "Edge3"])
        sweep.Solid = True
        sweep.Transition = "Right corner"
        self.doc.recompute()
        self.assertTrue(sweep.Shape.isValid())
        self.assertEqual(len(sweep.Shape.Solids), 1)

    def testPipeInBody(self):
        body = self.doc.addObject("PartDesign::Body", "Body")
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        body.addObject(sk)
        self.assertIn(sk, body.Group)
        addPath(sk)
        prof = self.doc.addObject("Sketcher::SketchObject", "Profile")
        body.addObject(prof)
        prof.AttachmentSupport = (self.doc.getObject("YZ_Plane"), [""])
        prof.MapMode = "FlatFace"
        prof.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 1))
        pipe = self.doc.addObject("PartDesign::AdditivePipe", "Pipe")
        body.addObject(pipe)
        pipe.Profile = prof
        pipe.Spine = (sk, ["Edge1", "Edge2", "Edge3"])
        pipe.Transition = "Right corner"
        self.doc.recompute()
        self.assertTrue(pipe.isValid(), pipe.getStatusString())
        self.assertGreater(pipe.Shape.Volume, 0)

    def testEdgeNamesFollowGeometry(self):
        # Output edges are named from the geometry id, so a reference to the last leg
        # follows it through a dimension change and through a new edge that comes
        # first in the wire.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        lengths = addPath(sk)
        self.doc.recompute()
        names = [sk.Shape.getElementMappedName("Edge%d" % (i + 1)) for i in range(3)]
        self.assertEqual(names, ["g1;SKT", "g2;SKT", "g3;SKT"])
        link = self.doc.addObject("App::FeaturePython", "Link")
        link.addProperty("App::PropertyLinkSub", "Leg")
        link.Leg = (sk, ["Edge3"])

        sk.setDatum(lengths[2], 30.0)
        self.doc.recompute()
        self.assertEqual(sk.Shape.getElementMappedName("Edge3"), "g3;SKT")
        self.assertAlmostEqual(sk.Shape.getElement(link.Leg[1][0]).Length, 30, 7)

        # A lead-in before the start: the wire now begins with it.
        lead = sk.addGeometry(Part.LineSegment(V(-5, 0, 0), V(0, 0, 0)))
        sk.addConstraint(Sketcher.Constraint("Coincident", lead, 2, 0, 1))
        self.doc.recompute()
        self.assertAlmostEqual(sk.Shape.getElement(link.Leg[1][0]).Length, 30, 7)
        self.assertEqual(sk.Shape.getElementMappedName(link.Leg[1][0]), "g3;SKT")

    def testExpressionDrivesDimension(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        lengths = addPath(sk)
        cons = sk.Constraints
        cons[lengths[1]].Name = "rise"
        sk.Constraints = cons
        sk.setExpression("Constraints.rise", "2 * 15 mm")
        self.doc.recompute()
        self.assertAlmostEqual(sk.getDatum("rise").Value, 30, 7)
        self.assertVector(sk.Geometry[1].EndPoint, V(10, 0, 30))

    def testReferenceDimension(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        addPath(sk)
        # The diagonal from start to end, measured, not driving.
        i = sk.addConstraint(Sketcher.Constraint("Distance", 0, 1, 2, 2, 1.0))
        sk.setDriving(i, False)
        self.assertEqual(sk.DoF, 0)
        self.assertAlmostEqual(sk.getDatum(i).Value, math.sqrt(10**2 + 15**2 + 20**2), 7)
        with self.assertRaises(ValueError):
            sk.setDatum(i, 5.0)

    def testSaveRestore(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        addPath(sk)
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        sk.addExternal(box, "Vertex8")
        self.doc.recompute()
        path = os.path.join(_temp.mkdtemp(), "sketch3d.FCStd")
        self.doc.saveAs(path)
        name = self.doc.Name
        App.closeDocument(name)
        self.doc = App.openDocument(path)
        sk = self.doc.getObject("Path")
        self.assertEqual(sk.TypeId, "Sketcher::Sketch3DObject")
        self.assertEqual(len(sk.Geometry), 3)
        self.assertEqual(len(sk.Constraints), 10)
        self.assertEqual(sk.Constraints[3].Type, "AlongX")
        self.assertEqual(len(sk.ExternalGeo), 1)
        self.assertEqual(sk.DoF, 0)
        self.assertVector(sk.Geometry[2].EndPoint, V(10, 15, 20))
        self.doc.recompute()
        self.assertTrue(sk.isValid())
        self.assertEqual(len(sk.Shape.Edges), 3)

    def testWorkplaneSaveRestore(self):
        # A kept workplane is a Part.Plane in the geometry list: it is written and
        # read back with its frame and its construction flag (GeomPlane had no
        # persistence: "Not yet implemented: GeomPlane::Save").
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        pl = Part.Plane()
        plm = App.Placement(V(1, 2, 3), App.Rotation(V(1, 1, 0), 40))
        pl.transform(plm.toMatrix())
        wp = sk.addGeometry(pl)
        sk.addConstraint(Sketcher.Constraint("Block", wp))  # kept where it is
        line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 5, 5)))
        sk.addConstraint(Sketcher.Constraint("PointOnObject", line, 2, wp))
        self.assertEqual(sk.solve(), 0)
        self.doc.recompute()
        path = os.path.join(_temp.mkdtemp(), "workplane.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        sk = self.doc.getObject("S")
        plane = sk.Geometry[wp]
        self.assertEqual(type(plane).__name__, "Plane")
        self.assertVector(plane.Position, V(1, 2, 3))
        self.assertVector(plane.Axis, plm.Rotation.multVec(V(0, 0, 1)))
        self.assertVector(plane.value(1, 0) - plane.value(0, 0), plm.Rotation.multVec(V(1, 0, 0)))
        self.assertEqual(sk.DoF, 5)  # the line, one end held on the plane
        self.doc.recompute()
        self.assertTrue(sk.isValid())
        # construction: not in the shape
        self.assertEqual(len(sk.Shape.Edges), 1)

    def testExternalEdgeFollowedThroughNamingChange(self):
        # A line endpoint on a model edge whose index changes when a cut adds edges.
        box = self.doc.addObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 20, 10, 10
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cyl.Radius, cyl.Height = 2, 30
        cyl.Placement.Base = V(50, 5, -5)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, cyl
        self.doc.recompute()

        def topFrontEdge(shape):
            for i, e in enumerate(shape.Edges):
                a, b = e.Vertexes[0].Point, e.Vertexes[-1].Point
                if max(abs(a.y), abs(b.y), abs(a.z - 10), abs(b.z - 10)) < 1e-7:
                    return "Edge%d" % (i + 1)

        before = topFrontEdge(cut.Shape)
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(cut, before)
        self.assertEqual(ext, -7)
        line = sk.addGeometry(Part.LineSegment(V(3, 1, 9), V(3, 20, 30)))
        sk.addConstraint(Sketcher.Constraint("PointOnObject", line, 1, ext))
        sk.addConstraint(Sketcher.Constraint("DistanceX", line, 1, 4.0))

        cyl.Placement.Base = V(5, 5, -5)  # now cuts the box: edges renumbered
        box.Length = 30
        self.doc.recompute()
        self.assertNotEqual(topFrontEdge(cut.Shape), before)
        self.assertEqual(sk.ExternalGeometry[0][1][0], topFrontEdge(cut.Shape))
        self.assertTrue(sk.isValid(), sk.getStatusString())
        self.assertVector(sk.Geometry[line].StartPoint, V(4, 0, 10))
        e = sk.ExternalGeo[0]
        self.assertVector(e.EndPoint - e.StartPoint, V(30, 0, 0))

    def testExternalPlaneAndFrame(self):
        # A point on the frame's XY plane and a datum plane; the sketch frame attached
        # and moved: geometry stays in the frame, references come into it.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        sk.Placement = App.Placement(V(0, 0, 5), App.Rotation())
        plane = self.doc.addObject("App::Plane", "Plane")
        plane.Placement = App.Placement(V(0, 0, 25), App.Rotation())
        line = sk.addGeometry(Part.LineSegment(V(1, 2, 3), V(4, 6, 9)))
        ext = sk.addExternal(plane, "")
        sk.addConstraint(Sketcher.Constraint("PointOnObject", line, 1, -4))  # frame XY
        sk.addConstraint(Sketcher.Constraint("PointOnObject", line, 2, ext))
        self.assertEqual(sk.solve(), 0)
        self.assertAlmostEqual(sk.Geometry[line].StartPoint.z, 0, 7)
        # The datum is 20 above the sketch's frame.
        self.assertAlmostEqual(sk.Geometry[line].EndPoint.z, 20, 7)

    def testMovePoint(self):
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
        sk.addConstraint(Sketcher.Constraint("Coincident", -1, 1, line, 1))
        sk.addConstraint(Sketcher.Constraint("Distance", line, 10.0))
        self.assertEqual(sk.movePoint(line, 2, V(0, 0, 20)), 0)
        # The end goes as near as the length allows: straight up.
        self.assertVector(sk.Geometry[line].EndPoint, V(0, 0, 10), 1e-6)
        self.assertVector(sk.Geometry[line].StartPoint, V(0, 0, 0))

    def testSplineThroughPoints(self):
        # A spline whose points at its knots are sketch points, the points placed.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        pts = [V(0, 0, 0), V(10, 5, 2), V(20, 0, 8), V(30, -5, 4)]
        bs = Part.BSplineCurve()
        bs.interpolate(pts)
        spline = sk.addGeometry(bs)
        knots = bs.getKnots()
        ids = [sk.addGeometry(Part.Point(p), True) for p in pts]
        for k, pid in enumerate(ids):
            c = Sketcher.Constraint(
                "InternalAlignment:Sketcher::BSplineKnotPoint", pid, 1, spline, k
            )
            sk.addConstraint(c)
        sk.addConstraint(Sketcher.Constraint("DistanceZ", ids[2], 1, 12.0))
        self.assertEqual(sk.solve(), 0)
        self.assertEqual(sk.Malformed, [])
        curve = sk.Geometry[spline]
        self.assertVector(curve.value(knots[2]), sk.Geometry[ids[2]].toShape().Point, 1e-7)
        self.assertAlmostEqual(sk.Geometry[ids[2]].Z, 12, 7)

    def test2DSketchRefuses3DTypes(self):
        sk = self.doc.addObject("Sketcher::SketchObject", "S2")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 0)))
        sk.addGeometry(Part.LineSegment(V(0, 5, 0), V(10, 6, 0)))
        with self.assertRaises(ValueError):
            sk.addConstraint(Sketcher.Constraint("AlongX", 0))
        # Horizontal in its form on a 3D sketch's workplane: a line and a plane
        with self.assertRaises(ValueError):
            sk.addConstraint(Sketcher.Constraint("Horizontal", 0, 1))

    # -- S3d: model faces --------------------------------------------------------------

    def testPointOnACurvedFace(self):
        # A cylinder's side as a reference: a point held on it keeps there when the
        # radius changes, and the reference, a cylinder surface, saves and restores.
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cyl.Radius, cyl.Height = 5, 20
        self.doc.recompute()
        side = [
            "Face%d" % (i + 1)
            for i, f in enumerate(cyl.Shape.Faces)
            if f.Surface.TypeId == "Part::GeomCylinder"
        ][0]
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(cyl, side)
        self.assertEqual(type(sk.ExternalGeo[0]).__name__, "Cylinder")
        p = sk.addGeometry(Part.Point(V(7, 1, 8)))
        sk.addConstraint(Sketcher.Constraint("DistanceZ", p, 1, 8.0))
        dof = sk.DoF
        sk.addConstraint(Sketcher.Constraint("PointOnObject", p, 1, ext))
        self.assertEqual(sk.DoF, dof - 1)
        self.assertEqual(sk.Conflicting, [])
        g = sk.Geometry[p]
        self.assertAlmostEqual(math.hypot(g.X, g.Y), 5, 9)
        self.assertAlmostEqual(g.Z, 8, 9)
        cyl.Radius = 9
        self.doc.recompute()
        g = sk.Geometry[p]
        self.assertAlmostEqual(math.hypot(g.X, g.Y), 9, 9)
        path = os.path.join(_temp.mkdtemp(), "curvedface.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        sk = self.doc.getObject("S")
        self.assertEqual(type(sk.ExternalGeo[0]).__name__, "Cylinder")
        self.assertEqual(sk.solve(), 0)
        g = sk.Geometry[p]
        self.assertAlmostEqual(math.hypot(g.X, g.Y), 9, 9)

    def cylinderSide(self, radius=5):
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cyl.Radius, cyl.Height = radius, 20
        self.doc.recompute()
        side = [
            "Face%d" % (i + 1)
            for i, f in enumerate(cyl.Shape.Faces)
            if f.Surface.TypeId == "Part::GeomCylinder"
        ][0]
        return cyl, side

    def addCurveOnFace(self, sk, ext, uvs):
        """A spline through (u, v) points on the face ext, put on it."""
        bs = Part.Geom2d.BSplineCurve2d()
        bs.interpolate([App.Base.Vector2d(u, v) for u, v in uvs])
        surface = sk.ExternalGeo[-ext - 7]
        c = sk.addGeometry(Part.CurveOnSurface(bs, surface))
        sk.addConstraint(Sketcher.Constraint("PointOnObject", c, 0, ext))
        return c

    def assertOnCylinder(self, g, radius):
        for i in range(9):
            u = g.FirstParameter + (g.LastParameter - g.FirstParameter) * i / 8
            p = g.value(u)
            self.assertAlmostEqual(math.hypot(p.x, p.y), radius, 9)

    def testCurveOnAFaceFollowsIt(self):
        # A spline on a cylinder's side, solved in the side's (u, v): its start held at
        # a height, it stays on the side, follows the radius, gives an edge that
        # carries it on the cylinder, and saves and restores.
        cyl, side = self.cylinderSide()
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(cyl, side)
        c = self.addCurveOnFace(sk, ext, [(0.2, 2), (1.0, 6), (2.0, 9), (2.8, 15)])
        g = sk.Geometry[c]
        self.assertEqual(type(g).__name__, "CurveOnSurface")
        npoles = g.Curve2d.NbPoles
        self.assertEqual(sk.DoF, 2 * npoles)
        self.assertEqual(sk.Malformed, [])
        self.assertOnCylinder(g, 5)
        p = sk.addGeometry(Part.Point(V(5, 1, 3)))
        sk.addConstraint(Sketcher.Constraint("Coincident", c, 1, p, 1))
        sk.addConstraint(Sketcher.Constraint("DistanceZ", p, 1, 3.0))
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.Conflicting, [])
        g = sk.Geometry[c]
        self.assertAlmostEqual(g.StartPoint.z, 3, 9)
        self.assertOnCylinder(g, 5)

        cyl.Radius = 8
        self.doc.recompute()
        g = sk.Geometry[c]
        self.assertOnCylinder(g, 8)
        self.assertAlmostEqual(g.StartPoint.z, 3, 9)
        edges = sk.Shape.Edges
        self.assertEqual(len(edges), 1)
        self.assertTrue(edges[0].isValid())
        self.assertEqual(type(edges[0].curveOnSurface(0)[1]).__name__, "Cylinder")

        path = os.path.join(_temp.mkdtemp(), "curveonface.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        sk = self.doc.getObject("S")
        self.assertEqual(type(sk.Geometry[c]).__name__, "CurveOnSurface")
        self.assertEqual(sk.solve(), 0)
        self.assertOnCylinder(sk.Geometry[c], 8)

    def testCurvesOnAFaceJoin(self):
        # Two curves on the same face joined end to end, coincident and then tangent:
        # both ends are on the surface already, so the join is 2 equations and the
        # tangency 1 -- nothing redundant.
        cyl, side = self.cylinderSide()
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(cyl, side)
        a = self.addCurveOnFace(sk, ext, [(0.2, 2), (0.8, 5), (1.4, 6)])
        b = self.addCurveOnFace(sk, ext, [(1.5, 6.5), (2.2, 9), (2.9, 8)])
        dof = sk.DoF
        sk.addConstraint(Sketcher.Constraint("Coincident", a, 2, b, 1))
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.DoF, dof - 2)
        self.assertVector(sk.Geometry[a].EndPoint, sk.Geometry[b].StartPoint, 1e-9)
        sk.delConstraint(len(sk.Constraints) - 1)
        sk.addConstraint(Sketcher.Constraint("Tangent", a, 2, b, 1))
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.DoF, dof - 3)
        ga, gb = sk.Geometry[a], sk.Geometry[b]
        self.assertVector(ga.EndPoint, gb.StartPoint, 1e-9)
        ta = ga.tangent(ga.LastParameter)[0]
        tb = gb.tangent(gb.FirstParameter)[0]
        self.assertLess(ta.cross(tb).Length, 1e-7)

    def testLineTangentToACurveOnAFace(self):
        # A free line leaving a curve on a face tangent to it (G1 off the face).
        cyl, side = self.cylinderSide()
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(cyl, side)
        c = self.addCurveOnFace(sk, ext, [(0.2, 2), (1.0, 6), (2.0, 9)])
        # drawn roughly back along the curve, as a line leaving it would be: started
        # square to the face, the solve may meet the tangency by collapsing the
        # curve's start instead (d2 = s d1 with s = 0, as any 3D tangency may)
        g = sk.Geometry[c]
        t = g.tangent(g.FirstParameter)[0]
        start = g.StartPoint
        line = sk.addGeometry(Part.LineSegment(start - t * 12 + V(0.5, -0.4, 0.3), start))
        sk.addConstraint(Sketcher.Constraint("Tangent", line, 2, c, 1))
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.Conflicting, [])
        g, l = sk.Geometry[c], sk.Geometry[line]
        self.assertVector(l.EndPoint, g.StartPoint, 1e-9)
        t = g.tangent(g.FirstParameter)[0]
        d = l.EndPoint - l.StartPoint
        self.assertLess(t.cross(d).Length, 1e-7 * d.Length)

    def testKnotPointOnACurveOnAFace(self):
        # A sketch point at a knot of the curve: on it, and so on the face, and it
        # drags the curve, which stays on the face.
        cyl, side = self.cylinderSide()
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(cyl, side)
        c = self.addCurveOnFace(sk, ext, [(0.2, 2), (1.0, 6), (2.0, 9), (2.8, 15)])
        p = sk.addGeometry(Part.Point(V(0, 0, 0)), True)
        sk.addConstraint(
            Sketcher.Constraint("InternalAlignment:Sketcher::BSplineKnotPoint", p, 1, c, 1)
        )
        self.assertEqual(sk.Malformed, [])
        g = sk.Geometry[p]
        q = V(g.X, g.Y, g.Z)
        self.assertAlmostEqual(math.hypot(q.x, q.y), 5, 9)
        self.assertLess(sk.Geometry[c].toShape().distToShape(Part.Vertex(q))[0], 1e-7)
        self.assertEqual(sk.movePoint(p, 1, q + V(0, 0, 2)), 0)
        g = sk.Geometry[p]
        self.assertAlmostEqual(g.Z, q.z + 2, 6)
        self.assertOnCylinder(sk.Geometry[c], 5)

    def testUnbuiltReferenceKeepsTheIdsAfterIt(self):
        # A reference whose element is gone keeps its place, so the ones after it keep
        # their ids and their constraints stay on them -- but the sketch is not solved
        # on what the gone element was: it is missing, and the sketch says so (the
        # user, 2026-12-13: a recompute never guesses).
        feat = self.doc.addObject("Part::Feature", "F")
        feat.Shape = Part.makeBox(10, 10, 10)
        other = self.doc.addObject("Part::Feature", "G")
        other.Shape = Part.Vertex(V(30, 0, 0))
        self.doc.recompute()
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        first = sk.addExternal(feat, "Edge12")
        second = sk.addExternal(other, "Vertex1")
        p = sk.addGeometry(Part.Point(V(1, 2, 3)))
        sk.addConstraint(Sketcher.Constraint("Coincident", p, 1, second, 1))
        self.doc.recompute()
        self.assertTrue(sk.isValid(), sk.getStatusString())
        feat.Shape = Part.makeSphere(3)  # no Edge12 now
        other.Shape = Part.Vertex(V(31, 0, 0))
        # A label as a message shows it: quoted, trimmed of spaces and a
        # trailing " -"
        feat.Label = " F -"
        self.doc.recompute()
        self.assertEqual(len(sk.ExternalGeo), 2)
        self.assertEqual(sk.Malformed, [])
        self.assertEqual(first, -7)
        # In error, naming the reference, saying it is missing and what to do
        self.assertIn("Invalid", sk.State)
        why = sk.getStatusString()
        self.assertIn('Edge12 of "F" is missing', why)
        self.assertIn("missing", why)
        self.assertIn("pick it again", why)
        # Not solved on the kept geometry: the point is where the last solve put it
        g = sk.Geometry[p]
        self.assertVector(V(g.X, g.Y, g.Z), V(30, 0, 0))
        with self.assertRaises(ValueError):
            sk.addExternal(feat, "Edge12")  # never built: refused
        # Back: solved again, the error gone
        feat.Shape = Part.makeBox(10, 10, 10)
        self.doc.recompute()
        self.assertTrue(sk.isValid(), sk.getStatusString())
        g = sk.Geometry[p]
        self.assertVector(V(g.X, g.Y, g.Z), V(31, 0, 0))

    # -- S3e: G1 / G2 to model edges --------------------------------------------------

    def modelEdge(self, curve):
        feat = self.doc.addObject("Part::Feature", "Edge")
        feat.Shape = curve.toShape()
        self.doc.recompute()
        return feat

    def curvatureAt(self, g, end):
        return g.curvature(g.LastParameter if end == 2 else g.FirstParameter)

    def testTangentToAModelEdgeAlongIt(self):
        # A line's end on a model arc, tangent to it there: the point along the arc is
        # solved, 4 DOF less (2 on it, 2 tangent).
        arc = self.modelEdge(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 10), 0.2, 2.5))
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(arc, "Edge1")
        line = sk.addGeometry(Part.LineSegment(V(15, 12, 1), V(6, 8, 0.5)))
        dof = sk.DoF
        sk.addConstraint(Sketcher.Constraint("Tangent", line, 2, ext))
        self.assertEqual(sk.Malformed, [])
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.DoF, dof - 4)
        l = sk.Geometry[line]
        e = l.EndPoint
        self.assertAlmostEqual(math.hypot(e.x, e.y), 10, 7)
        self.assertAlmostEqual(e.z, 0, 7)
        radial = V(e.x, e.y, 0)
        d = l.EndPoint - l.StartPoint
        self.assertAlmostEqual(d.dot(radial) / d.Length / radial.Length, 0, 7)
        self.assertAlmostEqual(d.z, 0, 7)

    def testTangentToASplineModelEdge(self):
        # The same against a 3D spline edge, which the solver sees only through OCCT.
        bs = Part.BSplineCurve()
        bs.interpolate([V(0, 0, 0), V(10, 5, 3), V(20, 2, 8), V(30, 9, 6)])
        edge = self.modelEdge(bs)
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(edge, "Edge1")
        line = sk.addGeometry(Part.LineSegment(V(5, 15, 2), V(12, 6, 4)))
        sk.addConstraint(Sketcher.Constraint("Tangent", line, 2, ext))
        self.assertEqual(sk.Conflicting, [])
        l = sk.Geometry[line]
        u = bs.parameter(l.EndPoint)
        self.assertLess((bs.value(u) - l.EndPoint).Length, 1e-7)
        d = l.EndPoint - l.StartPoint
        self.assertLess(bs.tangent(u)[0].cross(d).Length, 1e-7 * d.Length)

    def testSmoothToAModelEdgeEnd(self):
        # A spline leaving a model spline edge's end smoothly: joined, tangent, the same
        # curvature (G2).
        bs = Part.BSplineCurve()
        bs.interpolate([V(0, 0, 0), V(10, 5, 3), V(20, 2, 8)])
        edge = self.modelEdge(bs)
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        ext = sk.addExternal(edge, "Edge1")
        mine = Part.BSplineCurve()
        mine.interpolate([V(21, 1, 9), V(28, -2, 12), V(34, 3, 15), V(40, 0, 14)])
        c = sk.addGeometry(mine)
        sk.addConstraint(Sketcher.Constraint("Coincident", c, 1, ext, 2))
        dof = sk.DoF
        sk.addConstraint(Sketcher.Constraint("Smooth", c, 1, ext, 2))
        self.assertEqual(sk.Malformed, [])
        self.assertEqual(sk.Conflicting, [])
        g = sk.Geometry[c]
        self.assertLess((g.StartPoint - bs.EndPoint).Length, 1e-7)
        self.assertLess(
            g.tangent(g.FirstParameter)[0].cross(bs.tangent(bs.LastParameter)[0]).Length, 1e-7
        )
        self.assertAlmostEqual(self.curvatureAt(g, 1), self.curvatureAt(bs, 2), 6)
        # the coincidence it repeats is implied: on its own Smooth takes 7
        sk.delConstraint(0)
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.DoF, dof + 3 - 7)

    def testSmoothBetweenSketchCurves(self):
        # A spline joined to an arc with the arc's curvature, 1 / r.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        arc = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 8), 0, 1.2))
        sk.addConstraint(Sketcher.Constraint("Block", arc))
        mine = Part.BSplineCurve()
        a = sk.Geometry[arc].EndPoint
        mine.interpolate([a + V(-1, 1, 0.5), a + V(-6, 4, 2), a + V(-12, 4, 5), a + V(-18, 1, 6)])
        c = sk.addGeometry(mine)
        sk.addConstraint(Sketcher.Constraint("Smooth", arc, 2, c, 1))
        self.assertEqual(sk.Malformed, [])
        self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.Redundant, [])
        g = sk.Geometry[c]
        self.assertLess((g.StartPoint - a).Length, 1e-7)
        self.assertAlmostEqual(self.curvatureAt(g, 1), 1 / 8, 6)

    def test2DSketchRefusesSmooth(self):
        sk = self.doc.addObject("Sketcher::SketchObject", "S2")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 0)))
        sk.addGeometry(Part.LineSegment(V(10, 1, 0), V(20, 5, 0)))
        with self.assertRaises(ValueError):
            sk.addConstraint(Sketcher.Constraint("Smooth", 0, 2, 1, 1))

    # -- S3c: corner fillet ------------------------------------------------------------

    def testFilletAtACorner(self):
        # Two lines meeting off every frame plane: the arc lies in their plane, tangent
        # to both, the lines trimmed to where it touches, the corner's coincidence
        # replaced by tangency at both ends; the radius is the one DOF it adds.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        corner = V(10, 5, 8)
        a = sk.addGeometry(Part.LineSegment(V(0, 0, 0), corner))
        b = sk.addGeometry(Part.LineSegment(corner, V(14, 20, 2)))
        sk.addConstraint(Sketcher.Constraint("Coincident", a, 2, b, 1))
        dof = sk.DoF
        arc = sk.fillet(a, 2, b, 1, 3.0)
        self.assertEqual(arc, 2)
        g = sk.Geometry[arc]
        self.assertEqual(type(g).__name__, "ArcOfCircle")
        self.assertAlmostEqual(g.Radius, 3.0, 7)
        la, lb = sk.Geometry[a], sk.Geometry[b]
        self.assertVector(la.EndPoint, g.StartPoint)
        self.assertVector(lb.StartPoint, g.EndPoint)
        normal = (corner - V(0, 0, 0)).cross(V(14, 20, 2) - corner)
        self.assertLess(g.Axis.cross(normal).Length, 1e-7 * normal.Length)
        da, db = la.EndPoint - la.StartPoint, lb.EndPoint - lb.StartPoint
        ta = g.tangent(g.FirstParameter)[0]
        tb = g.tangent(g.LastParameter)[0]
        self.assertLess(ta.cross(da).Length, 1e-7 * da.Length)
        self.assertLess(tb.cross(db).Length, 1e-7 * db.Length)
        types = [c.Type for c in sk.Constraints]
        self.assertEqual(types, ["Tangent", "Tangent"])
        self.assertEqual(sk.DoF, dof + 1)
        self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.Redundant, [])
        with self.assertRaises(ValueError):
            sk.fillet(a, 1, b, 2, 1.0)  # those ends do not meet

    def testFilletedPathSweeps(self):
        # The pipe route with both bends filleted and their radii fixed: fully
        # constrained again, and the pipe sweeps along it.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "Path")
        addPath(sk)
        self.assertEqual(sk.DoF, 0)
        for first, second in ((0, 1), (1, 2)):
            arc = sk.fillet(first, 2, second, 1, 2.0)
            sk.addConstraint(Sketcher.Constraint("Radius", arc, 2.0))
            self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.DoF, 0)
        self.assertEqual(sk.Redundant, [])
        self.doc.recompute()
        self.assertEqual(len(sk.Shape.Edges), 5)
        self.assertEqual(len(sk.Shape.Wires), 1)
        circle = self.doc.addObject("Part::Circle", "Profile")
        circle.Radius = 1
        circle.Placement = App.Placement(V(0, 0, 0), App.Rotation(V(0, 1, 0), 90))
        sweep = self.doc.addObject("Part::Sweep", "Sweep")
        sweep.Sections = [circle]
        sweep.Spine = (sk, ["Edge%d" % (i + 1) for i in range(5)])
        sweep.Solid = True
        self.doc.recompute()
        self.assertTrue(sweep.Shape.isValid())
        self.assertEqual(len(sweep.Shape.Solids), 1)

    # -- S3b: workplanes solved for (docs/Sketch3D.md section 6, v2) -------------------

    def planeOf(self, sk, wp):
        g = sk.Geometry[wp]
        return g.Position, g.Axis

    def testFreeWorkplaneFollowsItsConstraints(self):
        # A workplane without a Block is a frame of 6 DOF: put through a point whose
        # height is a dimension (3), its normal along a guide line (2), its X along the
        # frame's X (Horizontal of that axis on it, 1). It moves with the height and
        # carries a line held on it.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        wp = sk.addGeometry(Part.Plane())
        p = sk.addGeometry(Part.Point(V(0, 0, 10)))
        guide = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(0, -1, 1)))
        line = sk.addGeometry(Part.LineSegment(V(2, 1, 8), V(9, 3, 6)))
        sk.addConstraint(Sketcher.Constraint("Block", guide))
        sk.addConstraint(Sketcher.Constraint("DistanceX", p, 1, 0.0))
        sk.addConstraint(Sketcher.Constraint("DistanceY", p, 1, 0.0))
        h = sk.addConstraint(Sketcher.Constraint("DistanceZ", p, 1, 10.0))
        for c in [
            Sketcher.Constraint("Coincident", wp, 3, p, 1),
            Sketcher.Constraint("Perpendicular", guide, wp),
            Sketcher.Constraint("Horizontal", -1, wp),
            Sketcher.Constraint("PointOnObject", line, 1, wp),
            Sketcher.Constraint("PointOnObject", line, 2, wp),
        ]:
            sk.addConstraint(c)
            self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.Malformed, [])
        self.assertEqual(sk.DoF, 4)  # the line: its ends slide on the plane
        o, n = self.planeOf(sk, wp)
        self.assertVector(o, V(0, 0, 10))
        self.assertLess(n.cross(V(0, -1, 1)).Length, 1e-7)
        g = sk.Geometry[line]
        for q in (g.StartPoint, g.EndPoint):
            self.assertAlmostEqual((q - o).dot(n), 0, 7)
        # the height moves the plane, and the line with it
        sk.setDatum(h, 25.0)
        o, n = self.planeOf(sk, wp)
        self.assertVector(o, V(0, 0, 25))
        g = sk.Geometry[line]
        for q in (g.StartPoint, g.EndPoint):
            self.assertAlmostEqual((q - o).dot(n), 0, 7)
        self.assertLess(abs(sk.Geometry[wp].value(1, 0).sub(o).dot(V(0, 1, 0))), 1e-7)

    def testSymmetricAboutAPlane(self):
        # Mirrored in a plane: the midpoint on it and the two along its normal, 3 DOF.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        wp = sk.addGeometry(Part.Plane(V(0, 0, 5), V(0, 0, 1)))
        sk.addConstraint(Sketcher.Constraint("Block", wp))
        a = sk.addGeometry(Part.Point(V(1, 2, 9)))
        b = sk.addGeometry(Part.Point(V(4, 1, 0)))
        sk.addConstraint(Sketcher.Constraint("DistanceX", a, 1, 1.0))
        sk.addConstraint(Sketcher.Constraint("DistanceY", a, 1, 2.0))
        sk.addConstraint(Sketcher.Constraint("DistanceZ", a, 1, 9.0))
        self.assertEqual(sk.DoF, 3)
        sk.addConstraint(Sketcher.Constraint("Symmetric", a, 1, b, 1, wp))
        self.assertEqual(sk.DoF, 0)
        self.assertEqual(sk.Redundant, [])
        g = sk.Geometry[b]
        self.assertVector(V(g.X, g.Y, g.Z), V(1, 2, 1))

    def testHorizontalVerticalOnAWorkplane(self):
        # A rectangle on a tilted kept plane, its sides horizontal and vertical as seen
        # on the plane: one equation each, so with its corners held on the plane
        # nothing is redundant, and 4 DOF are left, as for a 2D rectangle.
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        plm = App.Placement(V(0, 0, 10), App.Rotation(V(1, 0, 0), 30))
        pl = Part.Plane()
        pl.transform(plm.toMatrix())
        wp = sk.addGeometry(pl)
        sk.addConstraint(Sketcher.Constraint("Block", wp))
        corners = [plm.multVec(V(x, y, 0)) for x, y in ((0, 0), (20, 1), (21, 9), (1, 8))]
        lines = [
            sk.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4])) for i in range(4)
        ]
        for i in range(4):
            sk.addConstraint(Sketcher.Constraint("Coincident", lines[i], 2, lines[(i + 1) % 4], 1))
            sk.addConstraint(Sketcher.Constraint("PointOnObject", lines[i], 1, wp))
        for i, kind in enumerate(("Horizontal", "Vertical", "Horizontal", "Vertical")):
            sk.addConstraint(Sketcher.Constraint(kind, lines[i], wp))
            self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.Malformed, [])
        self.assertEqual(sk.DoF, 4)
        x, y = plm.Rotation.multVec(V(1, 0, 0)), plm.Rotation.multVec(V(0, 1, 0))
        for i, axis in enumerate((x, y, x, y)):
            g = sk.Geometry[lines[i]]
            d = g.EndPoint - g.StartPoint
            self.assertLess(d.cross(axis).Length, 1e-7 * d.Length, (i, d))

    def testAngleBetweenWorkplanes(self):
        # A plane at 30 deg to a kept one, hinged on the frame's X: the angle of the
        # normals, and X along the plane (Parallel) and across none of it (Horizontal).
        sk = self.doc.addObject("Sketcher::Sketch3DObject", "S")
        base = sk.addGeometry(Part.Plane())
        sk.addConstraint(Sketcher.Constraint("Block", base))
        # Started near, its X along the hinge: the dot products these use have no
        # gradient where the plane would have to turn a quarter round its normal.
        pl = Part.Plane()
        pl.transform(App.Placement(V(0, 0, 0), App.Rotation(V(1, 0, 0), 10)).toMatrix())
        wp = sk.addGeometry(pl)
        for c in [
            Sketcher.Constraint("Coincident", wp, 3, -1, 1),
            Sketcher.Constraint("Parallel", -1, wp),
            Sketcher.Constraint("Horizontal", -1, wp),
            Sketcher.Constraint("Angle", base, wp, math.radians(30)),
        ]:
            sk.addConstraint(c)
            self.assertEqual(sk.Conflicting, [])
        self.assertEqual(sk.Redundant, [])
        self.assertEqual(sk.DoF, 0)
        o, n = self.planeOf(sk, wp)
        self.assertAlmostEqual(math.degrees(n.getAngle(V(0, 0, 1))), 30, 6)
        self.assertAlmostEqual(n.dot(V(1, 0, 0)), 0, 7)


if __name__ == "__main__":
    unittest.main()


class TestSketch3DStatusByWorker(unittest.TestCase):
    """A 3D sketch's solver status -- its degrees of freedom and its
    conflicting, redundant, partially redundant and malformed constraints --
    is the same after a recompute made by a worker as after one made here
    (register 314), a result in error (conflicting) as well as a valid one.
    Each change reaches the sketch only by the recompute (an expression on a
    length, the constraint list set as a whole), and each step's status
    differs from the one before, so a status left from before shows."""

    def setUp(self):
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")

    def make(self, name):
        doc = App.newDocument(name)
        self.addCleanup(App.closeDocument, doc.Name)
        var = doc.addObject("App::VarSet", "Vars")
        var.addProperty("App::PropertyFloat", "L")
        var.L = 10.0
        sk = doc.addObject("Sketcher::Sketch3DObject", "S")
        line = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 1, 2)))
        sk.addConstraint(Sketcher.Constraint("AlongX", line))
        sk.addConstraint(Sketcher.Constraint("DistanceX", line, 10.0))
        i = sk.addConstraint(Sketcher.Constraint("Distance", line, 10.0))
        cons = sk.Constraints
        cons[i].Name = "length"
        sk.Constraints = cons
        sk.setExpression("Constraints.length", "Vars.L")
        doc.recompute()
        return doc, var, sk, sk.Constraints

    @staticmethod
    def status(sk):
        return (
            sk.DoF,
            sorted(sk.Conflicting),
            sorted(sk.Redundant),
            sorted(sk.PartiallyRedundant),
            sorted(sk.Malformed),
        )

    def steps(self, name, recompute):
        doc, var, sk, cons = self.make(name)
        seen = [("made: the length redundant", self.status(sk))]
        for what, change in (
            ("the length along X taken away", lambda: setattr(sk, "Constraints", cons[::2])),
            ("put back, L = 12: in conflict", lambda: (setattr(sk, "Constraints", cons),
                                                      setattr(var, "L", 12.0))),
            ("L = 10: redundant again", lambda: setattr(var, "L", 10.0)),
        ):
            change()
            recompute(doc)
            seen.append((what, self.status(sk)))
        return seen

    def testByAWorkerAsHere(self):
        here = self.steps("Sketch3DHere", lambda doc: doc.recompute())
        for before, after in zip(here, here[1:]):
            self.assertNotEqual(before[1], after[1], "here: %s differs" % after[0])

        def byWorker(doc):
            pool = App.workerPool(doc)
            self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
            self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
            info = pool.recomputeInfo()
            self.assertEqual(info["ExecutedHere"], 0, info)
            self.assertGreaterEqual(info["Applied"], 1, info)

        worker = self.steps("Sketch3DByWorker", byWorker)
        for h, w in zip(here, worker):
            self.assertEqual(w, h, h[0])
