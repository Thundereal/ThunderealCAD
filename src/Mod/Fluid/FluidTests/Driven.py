# SPDX-License-Identifier: LGPL-2.1-or-later

# The fluid and an assembly, one way at a time (docs/FluidSimulation.md sec
# 14.37): what turns in the fluid takes its speed from a joint's motion, and
# what the fluid does to a part goes back to the assembly as a load. The
# paddle of FluidTests/Stirrer.py, hinged to its tank.

import math

import FreeCAD as App
import Part

import FluidPlayback
from FluidTests.DamBreak import backendNamed
from FluidTests.Stirrer import TANK, stirrerStudy

RATE = 2.0 * math.pi  # rad/s: 60 revolutions a minute


def faceNamed(part, wanted):
    """The name of the part's first face that `wanted` says yes to."""
    for i, face in enumerate(part.Shape.Faces):
        if wanted(face):
            return "Face%d" % (i + 1)
    raise ValueError("no such face")


def hingedStirrer(doc, backend="OpenFOAM", paddleFirst=False, formula="2*pi", control="Speed"):
    """The stirrer in an assembly: the tank held to the ground, the paddle
    hinged to it about the tank's axis, the hinge turned by a motion, and
    the study's turning region named the hinge instead of given
    revolutions. Returns the study, the region, the joint, the motion, the
    paddle and the monitors of the torque on the paddle and on the tank."""
    import JointObject

    assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
    study, turning, onPaddle, onTank, _deep = stirrerStudy(doc, backend, 0.5, 8.0, into=assembly)
    tank = doc.getObject("Tank")
    paddle = doc.getObject("Paddle")
    joints = assembly.getGroup("Joints", True)
    ground = joints.newObject("Assembly::GroundedJointPython", "GroundedTank")
    JointObject.GroundedJoint(ground, tank)
    doc.recompute()
    # the rim of the tank's bore and the paddle's end, both at y = 0 about
    # the axis: the paddle stays where it is when the assembly is solved
    rim = [
        "Edge%d" % (i + 1)
        for i, edge in enumerate(tank.Shape.Edges)
        if edge.Curve.TypeId == "Part::GeomCircle"
        and abs(edge.Curve.Radius - TANK) < 1e-6
        and abs(edge.BoundBox.YMin) < 1e-9
    ][0]
    onTank1 = (tank, rim)
    onPaddle1 = (
        paddle,
        faceNamed(
            paddle,
            lambda f: f.Surface.TypeId == "Part::GeomPlane"
            and f.BoundBox.YLength < 1e-9
            and abs(f.BoundBox.YMin) < 1e-9,
        ),
    )
    picks = (onPaddle1, onTank1) if paddleFirst else (onTank1, onPaddle1)
    joint = assembly.makeJoint("Revolute", *picks)
    sims = assembly.getGroup("Simulations", True)
    sim = sims.newObject("Assembly::Simulation", "Simulation")
    sim.AnalysisType = "Dynamic"
    sim.GravityEnabled = False
    sim.TimeEnd = 0.05
    sim.TimeStepOutput = 0.01
    motion = sim.newObject("Assembly::Motion", "Motion")
    motion.Joint = joint
    motion.MotionType = "Angular"
    motion.Control = control
    motion.Formula = formula
    turning.Revolutions = 0.0
    turning.Joint = joint
    doc.recompute()
    return study, turning, joint, motion, paddle, onPaddle, onTank


def turningOf(study):
    """rad/s, right-handed about +y: the tank's axis as the region's part
    has it."""
    return study.buildModel()["TurningRegions"][0]["Turning"]


class Driven:
    """A test class is this and unittest.TestCase, and sets BACKEND."""

    BACKEND = ""

    def setUp(self):
        try:
            import AssemblyApp  # noqa: F401
        except ImportError:
            self.skipTest("no Assembly module in this build")
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self.solveInCreation = self.params.GetBool("SolveInJointCreation", True)
        self.params.SetBool("SolveInJointCreation", False)
        self.doc = App.newDocument("FluidDriven")

    def tearDown(self):
        if hasattr(self, "doc"):
            self.params.SetBool("SolveInJointCreation", self.solveInCreation)
            App.closeDocument(self.doc.Name)

    def turned(self, paddle, assembly, sim):
        """How fast the assembly's own run turns the paddle about +y, rad/s."""
        import AssemblyApp

        if "Chrono" not in AssemblyApp.getAvailableSolvers():
            self.skipTest("the Chrono backend is not built")
        self.assertEqual(assembly.generateSimulation(sim), 0)
        last = assembly.numberOfFrames() - 1
        assembly.updateForFrame(0)
        start = paddle.Placement.Rotation
        assembly.updateForFrame(last)
        turn = paddle.Placement.Rotation * start.inverted()
        return turn.Axis.dot(App.Vector(0, 1, 0)) * turn.Angle / (last * sim.TimeStepOutput.Value)

    def test_the_region_turns_as_the_joint_does(self):
        """The region's speed is the motion's, 2 pi rad/s, and its way round
        the way the assembly's own run turns the paddle: with the tank the
        joint's first part, and with the paddle its first."""
        for paddleFirst in (False, True):
            with self.subTest(paddleFirst=paddleFirst):
                doc = App.newDocument("FluidDrivenWay")
                try:
                    study, _turning, joint, motion, paddle, _p, _t = hingedStirrer(
                        doc, self.BACKEND, paddleFirst
                    )
                    turning = turningOf(study)
                    self.assertAlmostEqual(abs(turning), RATE, delta=1e-9)
                    assembly = doc.getObject("Assembly")
                    ran = self.turned(paddle, assembly, motion.getParentGroup())
                    self.assertAlmostEqual(turning, ran, delta=1e-3 * RATE)
                    # the other way with the speed the other way
                    motion.Formula = "-2*pi"
                    doc.recompute()
                    self.assertAlmostEqual(turningOf(study), -turning, delta=1e-9)
                finally:
                    App.closeDocument(doc.Name)

    def test_the_motion_can_be_named_itself(self):
        """Two speed motions of one joint: the joint alone does not say
        which, the motion does."""
        study, turning, joint, motion, _paddle, _p, _t = hingedStirrer(self.doc, self.BACKEND)
        first = turningOf(study)
        other = motion.getParentGroup().newObject("Assembly::Motion", "Faster")
        other.Joint = joint
        other.MotionType = "Angular"
        other.Control = "Speed"
        other.Formula = "4*pi"
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "more than one motion"):
            study.buildModel()
        turning.Joint = other
        self.assertAlmostEqual(turningOf(study), 2.0 * first, delta=1e-9)
        turning.Joint = motion
        self.assertAlmostEqual(turningOf(study), first, delta=1e-9)

    def test_what_a_joint_cannot_give(self):
        """A speed that changes, an angle instead of a speed, no motion, no
        speed, a joint that is no hinge, a hinge on another line."""
        study, turning, joint, motion, paddle, _p, _t = hingedStirrer(self.doc, self.BACKEND)
        study.buildModel()
        motion.Formula = "2*pi*time"
        with self.assertRaisesRegex(ValueError, "changes in time"):
            study.buildModel()
        motion.Formula = "0"
        with self.assertRaisesRegex(ValueError, "gives no speed"):
            study.buildModel()
        motion.Formula = "2*pi*"
        with self.assertRaisesRegex(ValueError, "not valid"):
            study.buildModel()
        motion.Formula = "2*pi"
        motion.Control = "Position"
        with self.assertRaisesRegex(ValueError, "no motion giving its speed"):
            study.buildModel()
        turning.Joint = motion
        with self.assertRaisesRegex(ValueError, "gives no turning speed"):
            study.buildModel()
        motion.Control = "Speed"
        turning.Joint = paddle
        with self.assertRaisesRegex(ValueError, "no joint of an assembly"):
            study.buildModel()
        turning.Joint = joint
        study.buildModel()
        joint.JointType = "Cylindrical"
        with self.assertRaisesRegex(ValueError, "no Revolute joint"):
            study.buildModel()
        joint.JointType = "Revolute"
        swept = turning.Region
        swept.Shape = Part.makeCylinder(8.0, 1.5, App.Vector(0.5, 0, 0), App.Vector(0, 1, 0))
        with self.assertRaisesRegex(ValueError, "turns about another line"):
            study.buildModel()

    def test_a_face_that_turns_takes_a_joint_too(self):
        """The tank's round wall as a face that turns, named the hinge: its
        speed is the region's."""
        study, _turning, joint, _motion, _paddle, _p, _t = hingedStirrer(self.doc, self.BACKEND)
        tank = self.doc.getObject("Tank")
        bore = faceNamed(tank, lambda f: f.Surface.TypeId == "Part::GeomCylinder")
        wall = FluidPlayback.addTurningWall(study, tank, bore, 0.0)
        wall.Joint = joint
        self.doc.recompute()
        model = study.buildModel()
        self.assertAlmostEqual(
            model["MovingWalls"][0]["Turning"] * wall.Axis.dot(App.Vector(0, 1, 0)),
            model["TurningRegions"][0]["Turning"],
            delta=1e-9,
        )

    def test_the_torque_goes_back_as_a_load(self):
        """Run with the region turned by the joint, the paddle is held back
        as it is with the revolutions given (-2.601e-5 N m a metre of depth,
        FluidTests/Stirrer.py); the torque monitor's last value becomes an
        applied torque on the paddle in the assembly, about the same line
        the same way, and making it again changes that one load."""
        found = backendNamed(self.BACKEND)
        if found is None or not found["Available"] or not found["Steady"]:
            self.skipTest(f"no {self.BACKEND} running a steady flow on this machine")
        study, _turning, _joint, motion, paddle, onPaddle, onTank = hingedStirrer(
            self.doc, self.BACKEND
        )
        way = 1.0 if turningOf(study) > 0.0 else -1.0
        with self.assertRaisesRegex(ValueError, "has not run"):
            FluidPlayback.loadFromMonitor(onPaddle)
        self.assertEqual(study.run(), 0, study.Status)
        results = study.getResults()
        self.assertTrue(results["Settled"])
        value = {m["Object"]: m["Values"][-1] for m in results["Monitors"]}[onPaddle]
        # against its turning
        self.assertAlmostEqual(way * value / 1.5e-3, -2.60e-5, delta=0.05 * 2.60e-5)
        load = FluidPlayback.loadFromMonitor(onPaddle)
        self.assertTrue(load.isDerivedFrom("Assembly::AppliedLoad"))
        self.assertEqual(load.Kind, "Torque")
        self.assertEqual(load.Component, paddle)
        self.assertEqual(load.DirectionAxes, "Assembly")
        self.assertAlmostEqual(load.Magnitude.getValueAs("N*m").Value, abs(value), delta=1e-12)
        along = App.Vector(load.Direction)
        along.normalize()
        self.assertAlmostEqual(along.dot(App.Vector(0, 1, 0)) * abs(value), value, delta=1e-12)
        self.assertFalse(FluidPlayback.loadIsStale(load))
        loads = len(self.doc.findObjects("Assembly::AppliedLoad"))
        self.assertEqual(FluidPlayback.loadFromMonitor(onPaddle), load)
        self.assertEqual(len(self.doc.findObjects("Assembly::AppliedLoad")), loads)
        # the tank is held: its load is one more, on the tank
        other = FluidPlayback.loadFromMonitor(onTank)
        self.assertNotEqual(other, load)
        self.assertEqual(other.Component, self.doc.getObject("Tank"))
        # the assembly's own run now needs that torque of the motion to
        # keep the speed (its channel is in mN mm)
        import AssemblyApp

        if "Chrono" in AssemblyApp.getAvailableSolvers():
            assembly = self.doc.getObject("Assembly")
            sim = motion.getParentGroup()
            sim.Reactions = True
            self.assertEqual(assembly.generateSimulation(sim), 0)
            motor = [
                c["Values"][-1]
                for c in assembly.getSimulationResults()["Channels"]
                if c["Quantity"] == "MotorTorque"
            ]
            self.assertEqual(len(motor), 1)
            self.assertAlmostEqual(abs(motor[0]), abs(value) * 1e6, delta=1e-6 * abs(value) * 1e6)
            assembly.updateForFrame(0)
        # a load that says another value than the run is said so
        self.assertEqual(FluidPlayback.loadDoubts(study), [])
        load.FluidValue = 2.0 * value
        self.assertTrue(FluidPlayback.loadIsStale(load))
        said = FluidPlayback.loadDoubts(study)
        self.assertEqual(len(said), 1)
        self.assertIn(load.Label, said[0])
        self.assertNotIn(other.Label, said[0])
        FluidPlayback.loadFromMonitor(onPaddle)
        self.assertEqual(FluidPlayback.loadDoubts(study), [])
        # the study changed since: the load is the old run's
        study.Resolution = 0.6
        self.doc.recompute()
        self.assertTrue(FluidPlayback.loadIsStale(load))

    def test_what_cannot_go_back(self):
        """A monitor of no force, and a part that is in no assembly."""
        study, _turning, _joint, _motion, _paddle, _p, _t = hingedStirrer(self.doc, self.BACKEND)
        probe = FluidPlayback.addMonitor(study, "Pressure", App.Vector(0, 0.75, 9))
        with self.assertRaisesRegex(ValueError, "force or a torque"):
            FluidPlayback.loadFromMonitor(probe)
        loose = FluidPlayback.addTorqueMonitor(
            study, self.doc.getObject("Swept"), App.Vector(0, 1, 0)
        )
        with self.assertRaisesRegex(ValueError, "in no assembly"):
            FluidPlayback.loadFromMonitor(loose)
