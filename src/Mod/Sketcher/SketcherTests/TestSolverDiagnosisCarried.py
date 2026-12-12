# SPDX-License-Identifier: LGPL-2.1-or-later
"""A sketch's per-element solver diagnosis is carried by SolverDependent
(register 314): which parameters of which elements the last solve left
free -- what the fully-constrained colour and "select elements with degrees
of freedom" read off each element. Made again on the elements from it when
a worker's recompute puts it in, whatever that recompute ended with, and
when a script writes the solver state; a solve here sets the elements
itself and makes nothing again (an undo or redo solves here).

For each kind of element the solver marks -- a point, a line, an arc, a
circle, an ellipse, a B-spline, a construction line -- partly constrained:
  - what is stored is what is on the elements;
  - a recompute here makes nothing again;
  - by a worker, from a state here that differs (the element blocked), the
    diagnosis is made again once and reads back what the solve here
    stored, index for index.
A write of SolverStatus from a script makes it again once; external
geometry has none. By a worker (a line, an arc): what the elements say
after its recompute is what a recompute here says.
"""
import unittest

import FreeCAD
import Part
import Sketcher

V = FreeCAD.Vector


def line(sk):
    g = sk.addGeometry(Part.LineSegment(V(1, 1, 0), V(5, 3, 0)), False)
    sk.addConstraint(Sketcher.Constraint("DistanceX", g, 1, 1.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", g, 1, 1.0))


def point(sk):
    g = sk.addGeometry(Part.Point(V(2, 3, 0)), False)
    sk.addConstraint(Sketcher.Constraint("DistanceX", g, 1, 2.0))


def arc(sk):
    g = sk.addGeometry(Part.ArcOfCircle(Part.Circle(V(0, 0, 0), V(0, 0, 1), 4.0), 0.2, 2.0), False)
    sk.addConstraint(Sketcher.Constraint("DistanceX", g, 3, 0.0))
    sk.addConstraint(Sketcher.Constraint("DistanceY", g, 3, 0.0))


def circle(sk):
    g = sk.addGeometry(Part.Circle(V(1, 2, 0), V(0, 0, 1), 3.0), False)
    sk.addConstraint(Sketcher.Constraint("DistanceX", g, 3, 1.0))


def ellipse(sk):
    sk.addGeometry(Part.Ellipse(V(0, 0, 0), 6.0, 3.0), False)


def bspline(sk):
    curve = Part.BSplineCurve()
    curve.buildFromPoles([V(0, 0, 0), V(2, 4, 0), V(5, 4, 0), V(7, 0, 0)])
    sk.addGeometry(curve, False)


def construction(sk):
    g = sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(3, 0, 0)), True)
    sk.addConstraint(Sketcher.Constraint("DistanceX", g, 1, 0.0))


KINDS = (("point", point), ("line", line), ("arc", arc), ("circle", circle),
         ("ellipse", ellipse), ("B-spline", bspline), ("construction line", construction))

# One more constraint on element 0 per kind: a state here with less free
# (a Block leaves an ellipse's diagnosis as it was)
PINS = {
    "point": ("DistanceY", 1, 3.0),
    "line": ("DistanceX", 2, 5.0),
    "arc": ("DistanceX", 1, 1.0),
    "circle": ("DistanceY", 3, 2.0),
    "ellipse": ("DistanceX", 3, 0.0),
    "B-spline": ("DistanceX", 1, 0.0),
    "construction line": ("DistanceY", 1, 0.0),
}


class TestSolverDiagnosisCarried(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("SolverDiagnosis")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def sketch(self, make):
        sk = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        make(sk)
        self.doc.recompute()
        return sk

    def workers(self):
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        return FreeCAD.workerPool(self.doc)

    def byWorker(self, pool):
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertGreaterEqual(info["Applied"], 1, info)
        return info

    def testEachKindReadsBackTheSame(self):
        pool = self.workers()
        for name, make in KINDS:
            with self.subTest(kind=name):
                sk = self.sketch(make)
                stored = list(sk.SolverDependent)
                self.assertTrue(stored, "%s: partly constrained, something is free" % name)
                self.assertEqual(Sketcher._solverDiagnosis(sk), stored, name)
                self.assertTrue(all(g >= 0 for g in stored[0::3]), name)
                dependents = sorted(sk.getGeometryWithDependentParameters())
                n = Sketcher._solverDiagnosisRebuilds()
                sk.touch()
                self.doc.recompute()
                self.assertEqual(Sketcher._solverDiagnosisRebuilds(), n,
                                 "%s: a recompute here makes nothing again" % name)
                # here, one more constraint: another diagnosis
                kind, pos, value = PINS[name]
                pin = sk.addConstraint(Sketcher.Constraint(kind, 0, pos, value))
                self.doc.recompute()
                self.assertNotEqual(list(sk.SolverDependent), stored,
                                    "%s: pinned, the state here differs" % name)
                # by a worker, the pin taken away: its diagnosis put in
                sk.delConstraint(pin)
                n = Sketcher._solverDiagnosisRebuilds()
                self.byWorker(pool)
                self.assertEqual(Sketcher._solverDiagnosisRebuilds(), n + 1,
                                 "%s: made again once by the put-in" % name)
                self.assertEqual(list(sk.SolverDependent), stored, name)
                self.assertEqual(Sketcher._solverDiagnosis(sk), stored,
                                 "%s: made again, index for index" % name)
                self.assertEqual(sorted(sk.getGeometryWithDependentParameters()), dependents,
                                 name)
                self.doc.removeObject(sk.Name)

    def testAScriptWriteMakesItAgainOnce(self):
        sk = self.sketch(arc)
        stored = list(sk.SolverDependent)
        dependents = sorted(sk.getGeometryWithDependentParameters())
        status = sk.SolverStatus
        n = Sketcher._solverDiagnosisRebuilds()
        # SolverStatus written from outside a recompute, a solve or an undo
        Sketcher._putInSolverStatus(sk, status + 1)
        self.assertEqual(Sketcher._solverDiagnosisRebuilds(), n + 1)
        self.assertEqual(Sketcher._solverDiagnosis(sk), stored)
        self.assertEqual(sorted(sk.getGeometryWithDependentParameters()), dependents)
        Sketcher._putInSolverStatus(sk, status)
        self.assertEqual(Sketcher._solverDiagnosisRebuilds(), n + 2)

    def testExternalGeometryHasNone(self):
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        sk = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addExternal("Box", "Edge1")
        line(sk)
        self.doc.recompute()
        stored = list(sk.SolverDependent)
        self.assertTrue(stored)
        self.assertTrue(all(g >= 0 for g in stored[0::3]), stored)
        Sketcher._putInSolverStatus(sk, sk.SolverStatus + 1)
        self.assertEqual(Sketcher._solverDiagnosis(sk), stored)
        self.assertIsNotNone(box)

    def testByAWorkerAsHere(self):
        pool = self.workers()
        for name, make in (("line", line), ("arc", arc)):
            with self.subTest(kind=name):
                sk = self.sketch(make)
                # one constraint taken away: here, then by a worker
                cs = sk.Constraints
                sk.Constraints = cs[:1]
                self.doc.recompute()
                here = (sorted(sk.getGeometryWithDependentParameters()),
                        Sketcher._solverDiagnosis(sk))
                sk.Constraints = cs
                self.doc.recompute()
                sk.Constraints = cs[:1]
                self.byWorker(pool)
                worker = (sorted(sk.getGeometryWithDependentParameters()),
                          Sketcher._solverDiagnosis(sk))
                self.assertEqual(worker, here, name)
                self.doc.removeObject(sk.Name)
