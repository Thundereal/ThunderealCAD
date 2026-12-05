# SPDX-License-Identifier: LGPL-2.1-or-later
"""Contact (docs/AssemblyDynamics.md sec 7, phase D2): contact sets between
the components' solids, as the primitives they are, their convex hulls or
their closed meshes, by the impact law and friction, against the closed
forms."""

import math
import unittest

import FreeCAD as App
import JointObject

G = 9806.65  # mm/s^2
DENSITY = 2.7e-6  # kg/mm^3, the default aluminium
BALL = 4.0 / 3.0 * math.pi * 125 * DENSITY  # a ball of radius 5, kg
ALUMINUM = "9bf060e9-1663-44a2-88e2-2ff6ee858efe"  # Aluminum Generic's card
# The soft card's Young's modulus (MPa) and Poisson's ratio: the sinks of
# Hertz's law hundredths of a millimetre
SOFT_E, SOFT_NU = 10.0, 0.3


class TestContact(unittest.TestCase):
    def setUp(self):
        import AssemblyApp

        if "Chrono" not in AssemblyApp.getAvailableSolvers():
            self.skipTest("the Chrono backend is not built")
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Assembly")
        self._solveInCreation = self.params.GetBool("SolveInJointCreation", True)
        self.params.SetBool("SolveInJointCreation", False)
        self.doc = App.newDocument("TestContact")
        self.assembly = self.doc.addObject("Assembly::AssemblyObject", "Assembly")
        self.joints = self.assembly.getGroup("Joints", True)
        self.sets = []

    def tearDown(self):
        self.params.SetBool("SolveInJointCreation", self._solveInCreation)
        App.closeDocument(self.doc.Name)

    def plate(self):
        """A grounded plate 50 x 50 x 10 under the origin's column, its top
        at z = 10"""
        plate = self.assembly.newObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 50, 50, 10
        plate.Placement.Base = App.Vector(-25, -25, 0)
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedPlate")
        JointObject.GroundedJoint(ground, plate)
        return plate

    def ball(self, z):
        ball = self.assembly.newObject("Part::Sphere", "Ball")
        ball.Radius = 5
        ball.Placement.Base = App.Vector(0, 0, z)
        return ball

    def contact(self, a, b, **law):
        import CommandCreateContact

        self.doc.recompute()
        contact = CommandCreateContact.newContactSet(self.assembly, a, b)
        # A stiffness, a damping or a friction given is the one to run with:
        # not the materials' or the restitution's
        if "Stiffness" in law:
            contact.StiffnessFrom = "Value"
        if "MaxDamping" in law:
            contact.DampingFrom = "Value"
        if "StaticFriction" in law or "DynamicFriction" in law:
            contact.FrictionFrom = "Value"
        for name, value in law.items():
            setattr(contact, name, value)
        self.doc.recompute()
        self.sets.append(contact)
        return contact

    def simulate(self, end, step, analysis="Dynamic", sensors=(), **props):
        """sensors: each a dict of newSensor()'s arguments but the study"""
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        sim.AnalysisType = analysis
        sim.TimeEnd = end
        sim.TimeStepOutput = step
        sim.Elements = self.sets
        for name, value in props.items():
            setattr(sim, name, value)
        if sensors:
            import CommandCreateSimulation

            for sensor in sensors:
                CommandCreateSimulation.newSensor(sim, **sensor)
        self.doc.recompute()
        return sim, self.assembly.generateSimulation(sim)

    def test_sensor_stops_on_landing(self):
        """A sensor on a set's contact force rising above none stops the run
        where the ball lands, dropped a millimetre: at sqrt(2 h / g), the
        time located, the ball just touching (CATIA's stop on collision;
        docs/AssemblyDynamics.md sec 5.2's Sensor)."""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate])
        _, result = self.simulate(
            0.05,
            1e-3,
            sensors=[{"source": contact, "quantity": "ContactForce", "threshold": 0.0}],
        )
        self.assertEqual(result, 0)
        results = self.assembly.getSimulationResults()
        events = [e for e in results["Events"] if e["Kind"] == "Sensor"]
        self.assertEqual(len(events), 1, events)
        self.assertTrue(events[0]["Stopped"])
        landing = math.sqrt(2 * 1.0 / 9806.65)
        self.assertAlmostEqual(events[0]["Time"], landing, delta=1e-6)
        self.assertAlmostEqual(results["Times"][-1], events[0]["Time"], delta=1e-12)
        self.assertAlmostEqual(self.heights(ball)[-1], 15.0, delta=1e-5)

    def test_contact_events(self):
        """A ball dropped a millimetre bounces, restitution 0.8: its
        contact events (docs/AssemblyDynamics.md sec 8.4) alternate, made
        and let go. The first is made at sqrt(2 h / g) (1e-6 s), coming in
        at sqrt(2 g h) (1e-5 of it); each lets go at r times the speed it
        came in at (2%), and is made again 2 v / g later (1e-6 s), v the
        speed it left at (1e-4 of it), as it comes back in. Each names the
        set and the pair, the ball first, its side of the set; a sensor's
        event is among them in time order."""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        contact.Restitution = 0.8
        self.doc.recompute()
        _, result = self.simulate(
            0.06,
            1e-3,
            sensors=[
                {
                    "source": contact,
                    "quantity": "ContactForce",
                    "threshold": 0.0,
                    "action": "Mark",
                }
            ],
        )
        self.assertEqual(result, 0)
        events = self.assembly.getSimulationResults()["Events"]
        times = [e["Time"] for e in events]
        self.assertEqual(times, sorted(times))
        sensors = [e for e in events if e["Kind"] == "Sensor"]
        self.assertGreaterEqual(len(sensors), 1, events)
        contacts = [e for e in events if e["Kind"] != "Sensor"]
        self.assertGreaterEqual(len(contacts), 5, contacts)
        for i, event in enumerate(contacts):
            self.assertEqual(event["Kind"], "ContactEnd" if i % 2 else "ContactBegin")
            self.assertEqual(event["Object"], contact)
            self.assertEqual(event["Bodies"], (ball, plate))
            self.assertFalse(event["Stopped"])
        v0 = math.sqrt(2 * G * 1.0)
        self.assertAlmostEqual(contacts[0]["Time"], math.sqrt(2 * 1.0 / G), delta=1e-6)
        self.assertAlmostEqual(contacts[0]["Value"], v0, delta=v0 * 1e-5)
        # The sensor's mark with the first contact: the force rises from it
        self.assertAlmostEqual(sensors[0]["Time"], contacts[0]["Time"], delta=1e-6)
        for made, left, again in zip(contacts[0::2], contacts[1::2], contacts[2::2]):
            self.assertAlmostEqual(left["Value"], 0.8 * made["Value"], delta=made["Value"] * 0.02)
            self.assertAlmostEqual(again["Time"] - left["Time"], 2 * left["Value"] / G, delta=1e-6)
            self.assertAlmostEqual(again["Value"], left["Value"], delta=left["Value"] * 1e-4)

    def test_sensors_on_contact_events(self):
        """A sensor on a set's contact events: marking each contact made
        slower than 100 mm/s, the ball bouncing at restitution 0.8 -- the
        third landing, at about 90 mm/s, the first two faster -- with the
        contact's time and speed; stopping on the first let go, the run's
        last frame there (1e-8 s), the ball just leaving, at the speed the
        contact's event has; stopping on the first contact made slower than
        100 mm/s, the third landing, the ball just touching"""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        contact.Restitution = 0.8
        self.doc.recompute()

        start = ball.Placement

        def run(**sensor):
            # heights() leaves the ball at the last frame
            ball.Placement = start
            _, result = self.simulate(0.06, 1e-3, sensors=[dict(source=contact, **sensor)])
            self.assertEqual(result, 0)
            results = self.assembly.getSimulationResults()
            events = results["Events"]
            return (
                results,
                [e for e in events if e["Kind"] == "Sensor"],
                [e for e in events if e["Kind"] != "Sensor"],
            )

        # Marking the slow landings
        results, marks, contacts = run(
            quantity="ContactBegin", threshold=100.0, compare="Below", action="Mark"
        )
        made = [e for e in contacts if e["Kind"] == "ContactBegin"]
        self.assertEqual(len(made), 3, contacts)
        self.assertEqual(len(marks), 1, marks)
        self.assertGreater(made[1]["Value"], 100.0)
        self.assertLess(made[2]["Value"], 100.0)
        self.assertEqual(marks[0]["Time"], made[2]["Time"])
        self.assertEqual(marks[0]["Value"], made[2]["Value"])
        self.assertFalse(marks[0]["Stopped"])
        self.assertAlmostEqual(results["Times"][-1], 0.06, delta=1e-12)

        # Stopping on the first let go
        results, stops, contacts = run(quantity="ContactEnd", threshold=0.0)
        self.assertEqual([e["Kind"] for e in contacts], ["ContactBegin", "ContactEnd"])
        self.assertEqual(len(stops), 1, stops)
        self.assertTrue(stops[0]["Stopped"])
        self.assertEqual(stops[0]["Time"], contacts[1]["Time"])
        self.assertEqual(stops[0]["Value"], contacts[1]["Value"])
        self.assertAlmostEqual(results["Times"][-1], contacts[1]["Time"], delta=1e-8)
        v0 = math.sqrt(2 * G * 1.0)
        self.assertAlmostEqual(stops[0]["Value"], 0.8 * v0, delta=0.02 * v0)
        self.assertAlmostEqual(self.heights(ball)[-1], 15.0, delta=1e-5)

        # Stopping on the first slow landing
        results, stops, contacts = run(quantity="ContactBegin", threshold=100.0, compare="Below")
        self.assertEqual(len(stops), 1, stops)
        self.assertEqual(len([e for e in contacts if e["Kind"] == "ContactBegin"]), 3)
        self.assertEqual(stops[0]["Time"], contacts[-1]["Time"])
        self.assertLess(stops[0]["Value"], 100.0)
        self.assertAlmostEqual(results["Times"][-1], contacts[-1]["Time"], delta=1e-8)
        self.assertAlmostEqual(self.heights(ball)[-1], 15.0, delta=1e-5)

    def test_sensor_repeats(self):
        """A sensor that marks with Repeat acts on every Count'th trip: on
        the bouncing ball, every second contact made, the second, the
        fourth and the sixth, at their times; the contact force crossing
        none, every second crossing, each let go; one that stops does not
        look at it, stopping at the second contact made"""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        contact.Restitution = 0.8
        self.doc.recompute()
        start = ball.Placement

        def run(**sensor):
            ball.Placement = start
            _, result = self.simulate(0.1, 1e-3, sensors=[dict(source=contact, **sensor)])
            self.assertEqual(result, 0)
            events = self.assembly.getSimulationResults()["Events"]
            return (
                [e for e in events if e["Kind"] == "Sensor"],
                [e for e in events if e["Kind"] != "Sensor"],
            )

        marks, contacts = run(
            quantity="ContactBegin", threshold=0.0, action="Mark", count=2, repeat=True
        )
        made = [e for e in contacts if e["Kind"] == "ContactBegin"]
        self.assertGreaterEqual(len(made), 6, contacts)
        self.assertEqual(len(marks), len(made) // 2, (marks, made))
        for mark, event in zip(marks, made[1::2]):
            self.assertAlmostEqual(mark["Time"], event["Time"], delta=1e-8)
        self.assertFalse(any(m["Stopped"] for m in marks))

        marks, contacts = run(
            quantity="ContactForce",
            threshold=0.0,
            compare="Crosses",
            action="Mark",
            count=2,
            repeat=True,
        )
        let_go = [e for e in contacts if e["Kind"] == "ContactEnd"]
        self.assertGreaterEqual(len(let_go), 5, contacts)
        self.assertEqual(len(marks), len(let_go), (marks, let_go))
        for mark, event in zip(marks, let_go):
            self.assertAlmostEqual(mark["Time"], event["Time"], delta=1e-6)
            self.assertLess(mark["Value"], 1e-9)

        stops, contacts = run(quantity="ContactBegin", threshold=0.0, count=2, repeat=True)
        self.assertEqual(len(stops), 1, stops)
        self.assertTrue(stops[0]["Stopped"])
        made = [e for e in contacts if e["Kind"] == "ContactBegin"]
        self.assertEqual(len(made), 2, contacts)
        self.assertAlmostEqual(stops[0]["Time"], made[1]["Time"], delta=1e-8)

    def test_sensor_counts(self):
        """A sensor acts on the trip its Count says, those before let by:
        stopping on the third contact made, the ball just touching there;
        marking each contact made from the second; the contact force
        crossing none either way, marked at each contact made and let go,
        and stopping at its fourth crossing, the second let go"""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        contact.Restitution = 0.8
        self.doc.recompute()
        start = ball.Placement

        def run(**sensor):
            ball.Placement = start
            _, result = self.simulate(0.06, 1e-3, sensors=[dict(source=contact, **sensor)])
            self.assertEqual(result, 0)
            results = self.assembly.getSimulationResults()
            events = results["Events"]
            return (
                results,
                [e for e in events if e["Kind"] == "Sensor"],
                [e for e in events if e["Kind"] != "Sensor"],
            )

        # All the contacts, made and let go, for the times
        _, _, contacts = run(quantity="ContactBegin", threshold=0.0, action="Mark")
        made = [e for e in contacts if e["Kind"] == "ContactBegin"]
        self.assertEqual(len(made), 3, contacts)

        results, stops, seen = run(quantity="ContactBegin", threshold=0.0, count=3)
        self.assertEqual(len(stops), 1, stops)
        self.assertTrue(stops[0]["Stopped"])
        self.assertAlmostEqual(stops[0]["Time"], made[2]["Time"], delta=1e-8)
        self.assertEqual(len([e for e in seen if e["Kind"] == "ContactBegin"]), 3)
        self.assertAlmostEqual(results["Times"][-1], stops[0]["Time"], delta=1e-8)
        self.assertAlmostEqual(self.heights(ball)[-1], 15.0, delta=1e-5)

        _, marks, _ = run(quantity="ContactBegin", threshold=0.0, action="Mark", count=2)
        self.assertEqual([m["Time"] for m in marks], [m["Time"] for m in made[1:]])

        # The force crossing none: up at each landing, down at each let go,
        # the third landing's too, an impact over within one of the watched
        # pieces as they were cut before. Against the contacts of the same
        # run: a sensor's bisection takes steps of its own, and the third
        # landing moves by some tens of microseconds from run to run.
        _, marks, contacts = run(
            quantity="ContactForce", threshold=0.0, compare="Crosses", action="Mark"
        )
        self.assertEqual(len(contacts), 6, contacts)
        self.assertEqual(len(marks), len(contacts), (marks, contacts))
        for mark, event in zip(marks, contacts):
            self.assertAlmostEqual(mark["Time"], event["Time"], delta=1e-6)
            self.assertEqual(mark["Value"] > 0.0, event["Kind"] == "ContactBegin")
        results, stops, contacts = run(
            quantity="ContactForce", threshold=0.0, compare="Crosses", count=4
        )
        self.assertEqual(len(stops), 1, stops)
        self.assertEqual([e["Kind"] for e in contacts], ["ContactBegin", "ContactEnd"] * 2)
        self.assertAlmostEqual(stops[0]["Time"], contacts[3]["Time"], delta=1e-6)
        self.assertAlmostEqual(results["Times"][-1], stops[0]["Time"], delta=1e-8)

    def test_sensor_on_a_pair(self):
        """A sensor on a set's contacts made, given a pair: two balls on the
        plate, in one set, the second dropped from higher and landing after
        the first's first landing -- on that second ball, or on it and the
        plate, it stops where the second lands; on the two balls, which
        never touch, it never trips. The second contact made of any pair is
        the same landing."""
        plate = self.plate()
        first = self.ball(16)
        second = self.ball(18)
        first.Placement.Base.x = -15
        second.Placement.Base.x = 15
        contact = self.contact(
            [first, second], [plate], StaticFriction=0.0, DynamicFriction=0.0
        )
        contact.Restitution = 0.8
        self.doc.recompute()
        starts = first.Placement, second.Placement
        landing = math.sqrt(2 * 3.0 / G)

        def run(**sensor):
            first.Placement, second.Placement = starts
            _, result = self.simulate(0.05, 1e-3, sensors=[dict(source=contact, **sensor)])
            self.assertEqual(result, 0)
            results = self.assembly.getSimulationResults()
            stops = [e for e in results["Events"] if e["Kind"] == "Sensor"]
            made = [e for e in results["Events"] if e["Kind"] == "ContactBegin"]
            return results, stops, made

        for pair in ([second], [second, plate], [plate, second]):
            results, stops, made = run(quantity="ContactBegin", threshold=0.0, pair=pair)
            self.assertEqual(len(stops), 1, (pair, stops))
            self.assertAlmostEqual(stops[0]["Time"], landing, delta=1e-6)
            self.assertEqual(made[-1]["Bodies"], (second, plate))
            self.assertEqual(stops[0]["Time"], made[-1]["Time"])
            self.assertAlmostEqual(results["Times"][-1], landing, delta=1e-6)
        # The first's landing came before
        self.assertEqual(made[0]["Bodies"], (first, plate))

        results, stops, made = run(quantity="ContactBegin", threshold=0.0, pair=[first, second])
        self.assertEqual(stops, [])
        self.assertAlmostEqual(results["Times"][-1], 0.05, delta=1e-12)
        self.assertGreaterEqual(len(made), 3)

        results, stops, made = run(quantity="ContactBegin", threshold=0.0, count=2)
        self.assertAlmostEqual(stops[0]["Time"], landing, delta=1e-6)

    def test_events_name_the_parts_that_touched(self):
        """A rigid group's contact events name the part of it that touched,
        and a part placed on the ground the part: a ball fixed under a
        holder (the group, the holder its first part) dropped a millimetre
        onto a pad fixed to the grounded plate lands as (ball, pad), not as
        the group's first part and the ground; and a sensor on that pair
        stops the run there."""
        plate = self.plate()
        pad = self.assembly.newObject("Part::Box", "Pad")
        pad.Length, pad.Width, pad.Height = 10, 10, 2
        pad.Placement.Base = App.Vector(-5, -5, 10)
        holder = self.assembly.newObject("Part::Box", "Holder")
        holder.Length, holder.Width, holder.Height = 20, 20, 4
        holder.Placement.Base = App.Vector(-10, -10, 25)
        ball = self.ball(18)

        def fixed(a, b, at):
            j = self.joints.newObject("App::FeaturePython", "Fixed")
            JointObject.Joint(j, JointObject.JointTypes.index("Fixed"))
            j.Detach1 = True
            j.Detach2 = True
            j.Reference1 = (a, ["Face1"])
            j.Reference2 = (b, ["Face1"])
            j.Placement1 = App.Placement(at - a.Placement.Base, App.Rotation())
            j.Placement2 = App.Placement(at - b.Placement.Base, App.Rotation())

        fixed(plate, pad, App.Vector(0, 0, 10))
        fixed(holder, ball, App.Vector(0, 0, 25))
        contact = self.contact([holder, ball], [plate, pad], StaticFriction=0.0)
        contact.DynamicFriction = 0.0
        starts = holder.Placement, ball.Placement
        landing = math.sqrt(2 * 1.0 / G)

        def run(*sensors):
            holder.Placement, ball.Placement = starts
            _, result = self.simulate(0.03, 1e-3, sensors=sensors)
            self.assertEqual(result, 0)
            return self.assembly.getSimulationResults()["Events"]

        made = [e for e in run() if e["Kind"] == "ContactBegin"]
        self.assertGreaterEqual(len(made), 1)
        self.assertAlmostEqual(made[0]["Time"], landing, delta=1e-6)
        self.assertEqual(made[0]["Bodies"], (ball, pad))
        # The ball held under its holder through the landing: their joint,
        # though nothing joins them to the ground, is the run's
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        apart = ball.Placement.Base - holder.Placement.Base
        self.assertLess((apart - (starts[1].Base - starts[0].Base)).Length, 1e-6)
        sensor = dict(source=contact, quantity="ContactBegin", threshold=0.0, pair=[ball, pad])
        stops = [e for e in run(sensor) if e["Kind"] == "Sensor"]
        self.assertEqual(len(stops), 1, stops)
        self.assertAlmostEqual(stops[0]["Time"], landing, delta=1e-6)

    def test_no_events_at_rest(self):
        """A box resting on the plate from the start, sunk by the allowed
        penetration, makes no contact event: the contacts pressing at the
        start are made already"""
        plate = self.plate()
        box = self.assembly.newObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 20, 20, 10
        box.Placement.Base = App.Vector(-10, -10, 10 - 0.005)
        contact = self.contact([box], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        contact.StiffnessFrom = "Penetration"
        contact.AllowedPenetration = 0.005
        self.doc.recompute()
        _, result = self.simulate(0.1, 1e-3)
        self.assertEqual(result, 0)
        self.assertLess(abs(self.heights(box)[-1] - self.heights(box)[0]), 1e-3)
        self.assertEqual(self.assembly.getSimulationResults()["Events"], [])

    def heights(self, part):
        out = []
        for i in range(self.assembly.numberOfFrames()):
            self.assembly.updateForFrame(i)
            out.append(part.Placement.Base.z)
        return out

    def tilt(self, part):
        """How far the part's own z is turned off the vertical at the last
        frame, rad"""
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        up = App.Vector(0, 0, 1)
        return part.Placement.Rotation.multVec(up).getAngle(up)

    def cylinder(self, height, placement):
        cylinder = self.assembly.newObject("Part::Cylinder", "Cylinder")
        cylinder.Radius = 5
        cylinder.Height = height
        cylinder.Placement = placement
        return cylinder

    def force(self, quantity="ContactForce"):
        """The contact set's channel: its force on group A's bodies, by
        default"""
        channels = self.assembly.getSimulationResults()["Channels"]
        found = [c for c in channels if c["Quantity"] == quantity]
        self.assertEqual(len(found), 1, channels)
        return found[0]["Values"]

    # The law for the closed forms: soft enough to sink measurably, a little
    # damping to settle, no friction
    SOFT = dict(Stiffness=1.0, MaxDamping=1e-4, StaticFriction=0.0, DynamicFriction=0.0)

    def sink(self, mass, stiffness=1.0, exponent=1.5):
        """How far a mass sinks into the impact law's spring, mm"""
        return (mass * G * 1e-3 / stiffness) ** (1.0 / exponent)

    def test_ball_rests(self):
        """A ball dropped on the plate comes to rest sunk by (m g / k)^(1/e),
        held by its weight; its contact force is the weight, up"""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], **self.SOFT)
        self.assertEqual(contact.GroupA, [ball])
        _, result = self.simulate(1.0, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(ball)[-1], 15 - self.sink(BALL), delta=1e-5)
        force = self.force()[-1]
        self.assertAlmostEqual(force.z, BALL * G, delta=BALL * G * 1e-5)
        self.assertLess(abs(force.x) + abs(force.y), 1e-9)

    def test_contact_channels(self):
        """A set reports its force's normal and friction parts, and its
        deepest point: the ball at rest pressed by its weight, sunk by the
        law's closed form, with no friction; and before it lands, nothing"""
        plate = self.plate()
        ball = self.ball(16)
        self.contact([ball], [plate], **self.SOFT)
        _, result = self.simulate(1.0, 1e-3)
        self.assertEqual(result, 0)
        total = self.force()
        normal = self.force("ContactNormalForce")
        friction = self.force("ContactFrictionForce")
        depth = self.force("ContactPenetration")
        for k in range(len(total)):
            parts = normal[k] + friction[k]
            self.assertLess((parts - total[k]).Length, 1e-9 * max(1.0, total[k].Length))
        self.assertAlmostEqual(normal[-1].z, BALL * G, delta=BALL * G * 1e-5)
        self.assertLess(friction[-1].Length, 1e-9)
        self.assertAlmostEqual(depth[-1], self.sink(BALL), delta=1e-5)
        # Falling the millimetre: sqrt(2 h / g), 14 ms
        self.assertEqual(depth[5], 0.0)
        self.assertEqual(total[5].Length, 0.0)

    def partChannels(self, quantity):
        """The set's channels of the quantity on each of its parts, by the
        part's name"""
        channels = self.assembly.getSimulationResults()["Channels"]
        return {c["On"].Name: c["Values"] for c in channels if c["Quantity"] == quantity}

    def test_part_contact_channels(self):
        """A set reports its force on each of its parts, at the centre of
        its points there, and the torque about it (D4a, loads to FEM): the
        ball at rest pressed up by its weight at its lowest point, sunk into
        the plate, the plate the opposite at the same place; before it
        lands, nothing, at the origin."""
        plate = self.plate()
        ball = self.ball(16)
        self.contact([ball], [plate], **self.SOFT)
        _, result = self.simulate(1.0, 1e-3)
        self.assertEqual(result, 0)
        total = self.force()
        forces = self.partChannels("PartContactForce")
        points = self.partChannels("PartContactPoint")
        torques = self.partChannels("PartContactTorque")
        self.assertEqual(sorted(forces), ["Ball", "Plate"])
        for k in range(len(total)):
            # The ball is group A, whose force the set's is
            scale = 1e-9 * max(1.0, total[k].Length)
            self.assertLess((forces["Ball"][k] - total[k]).Length, scale)
            self.assertLess((forces["Plate"][k] + total[k]).Length, scale)
        weight = BALL * G
        sink = self.sink(BALL)
        for name, z in (("Ball", 10 - sink), ("Plate", 10.0)):
            self.assertLess((points[name][-1] - App.Vector(0, 0, z)).Length, 1e-4, name)
            self.assertLess(torques[name][-1].Length, 1e-9 * weight, name)
        self.assertEqual(forces["Ball"][5].Length, 0.0)
        self.assertEqual(points["Ball"][5].Length, 0.0)

    def balanced(self, part, frames, force, length, places=4):
        """The free body of part at each of frames balances within 1e-6 of
        force, and of force times length about its centre, a contact set's
        load at each of its places in it, the most pressed first; the free
        bodies"""
        import MotionLoads

        bodies = []
        for frame in frames:
            body = MotionLoads.loadsOn(self.assembly, part, frame)
            residual, moment = body["Residual"]
            self.assertLess(residual.Length, 1e-6 * force, frame)
            self.assertLess(moment.Length, 1e-6 * force * length, frame)
            self.assertEqual(body["Missing"], [])
            self.assertEqual([l["Kind"] for l in body["Loads"]].count("Contact"), places)
            bodies.append(body)
        return bodies

    def test_loads_on_ball(self):
        """The ball's free body, falling and landing and at rest: the set's
        force on it at its lowest point, which balances its weight and its
        inertia; the plate's, grounded, the opposite"""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], **self.SOFT)
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        weight = BALL * G
        depths = self.force("ContactPenetration")
        pressed = [k for k, d in enumerate(depths) if d > 0.0]
        self.assertGreater(len(pressed), 10)
        import MotionLoads

        frames = [0, 5, pressed[0], pressed[len(pressed) // 2], len(depths) - 1]
        for body in self.balanced(ball, frames, 10 * weight, 5.0):
            load = [l for l in body["Loads"] if l["Kind"] == "Contact"][0]
            self.assertTrue(load["Source"] == contact)
            if load["Force"].Length > 0.0:
                # Its lowest point, in its own coordinates
                self.assertLess((load["Point"] - App.Vector(0, 0, -5)).Length, 0.05)
            # The grounded plate's, the opposite: what holds the plate is
            # the ground, not in its loads
            other = MotionLoads.loadsOn(self.assembly, plate, body["Frame"])
            on = [l["Force"] for l in other["Loads"] if l["Kind"] == "Contact"]
            mine = [l["Force"] for l in body["Loads"] if l["Kind"] == "Contact"]
            total = sum(on, App.Vector()) + sum(mine, App.Vector())
            self.assertLess(total.Length, 1e-9 * weight)
            # One place, the ball's bottom on the plate
            pressing = sum(1 for f in mine if f.Length > 0.0)
            self.assertEqual(pressing, 1 if load["Force"].Length else 0)
            self.assertEqual(other["Acceleration"].Length, 0.0)

    def test_loads_on_sliding_cube(self):
        """A cube sliding down the tipping plate, pressed on its face's
        corners: its free body, the set's force at the centre of its points
        and the torque about it, balances; and the plate's, its hinge's
        reaction with it, the motion turning it"""
        import MotionLoads

        cube = self.assembly.newObject("Part::Box", "Cube")
        cube.Length = cube.Width = cube.Height = 10
        cube.Placement.Base = App.Vector(-5, -5, 0)
        self.tipping(cube, 0.3, StaticFriction=0.0, DynamicFriction=0.0)
        plate = self.doc.getObject("Plate")
        weight = MotionLoads.loadsOn(self.assembly, cube, 0)["Mass"] * G
        frames = range(20, 301, 40)
        for body in self.balanced(cube, frames, weight, 10.0):
            load = [l for l in body["Loads"] if l["Kind"] == "Contact"][0]
            # On its bottom face, z = 0 in its own coordinates
            self.assertAlmostEqual(load["Point"].z, 0.0, delta=0.05)
            self.assertGreater(load["Force"].Length, 0.5 * weight)
        bodies = [MotionLoads.loadsOn(self.assembly, plate, f) for f in frames]
        mass = bodies[0]["Mass"]
        for body in bodies:
            residual, moment = body["Residual"]
            self.assertLess(residual.Length, 1e-6 * mass * G, body["Frame"])
            self.assertLess(moment.Length, 1e-6 * mass * G * 200.0, body["Frame"])
            self.assertEqual(body["Missing"], [])

    def test_loads_to_fem_contact(self):
        """A lever 100 x 10 x 10 hinged at one end to a grounded block, its
        far end on a grounded post, solved by CalculiX at frames of its run
        (MotionLoads.solveFrames): the post's push through a distributing
        coupling at the contact's point, on the lever's underside; what
        holds it at the hinge in the analysis is the run's reaction there,
        as TestDynamics' test_loads_to_fem_frames checks."""
        import MotionLoads

        if not MotionLoads.ccxBinary():
            self.skipTest("no CalculiX binary")
        base = self.assembly.newObject("Part::Box", "Base")
        base.Length = base.Width = base.Height = 10
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBase")
        JointObject.GroundedJoint(ground, base)
        post = self.assembly.newObject("Part::Box", "Post")
        post.Length = post.Width = post.Height = 10
        post.Placement.Base = App.Vector(90, 0, -10)
        grounded = self.joints.newObject("Assembly::GroundedJointPython", "GroundedPost")
        JointObject.GroundedJoint(grounded, post)
        lever = self.assembly.newObject("Part::Box", "Lever")
        lever.Length, lever.Width, lever.Height = 100, 10, 10
        lever.Placement.Base = App.Vector(10, 0, 0)
        self.doc.recompute()
        along = App.Rotation(App.Vector(1, 0, 0), -90)
        hinge = self.joints.newObject("App::FeaturePython", "Revolute")
        JointObject.Joint(hinge, JointObject.JointTypes.index("Revolute"))
        hinge.Detach1 = True
        hinge.Detach2 = True
        hinge.Reference1 = (base, ["Face2"])
        hinge.Reference2 = (lever, ["Face1"])
        hinge.Placement1 = App.Placement(App.Vector(10, 5, 5), along)
        hinge.Placement2 = App.Placement(App.Vector(0, 5, 5), along)
        contact = self.contact([lever], [post], **self.SOFT)
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        frames = [100, 200, 300]
        series = MotionLoads.solveFrames(self.assembly, lever, frames, maxSize=4.0)
        self.assertTrue(series.Held == hinge)
        analysis = [o for o in series.InList if o.isDerivedFrom("Fem::FemAnalysis")][0]
        couplings = [o for o in analysis.Group if o.TypeId == "Fem::ConstraintRigidBody"]
        # A coupling for each of the set's four places, one pressed
        self.assertEqual(
            sorted(c.Coupling for c in couplings), ["Distributing"] * 4 + ["Rigid"]
        )
        (push,) = [
            c for c in couplings if c.Coupling == "Distributing" and c.ForceZ.Value != 0.0
        ]
        # On the underside, Face5, over the post: x 90 to 100; on a patch of
        # it a mesh size round the contact's point, not along all of it
        self.assertEqual(push.References[0][1], ("Face5",))
        body = MotionLoads.loadsOn(self.assembly, lever, frames[-1])
        load = [l for l in body["Loads"] if l["Kind"] == "Contact"][0]
        # The post's top all pressed: its corners about 5 sqrt(2) from the
        # centre the forces weight, the lever tilted; and a mesh size round
        self.assertTrue(5.0 <= load["Radius"] <= 10 * 2**0.5, load["Radius"])
        self.assertAlmostEqual(push.CouplingRadius.Value, load["Radius"] + 4.0, delta=1e-6)
        for whole, away in zip(series.VonMises, series.VonMisesAway):
            self.assertLessEqual(away, whole + 1e-12)
        self.assertTrue(90 - 1e-3 <= push.ReferenceNode.x <= 100 + 1e-3, push.ReferenceNode)
        self.assertAlmostEqual(push.ReferenceNode.z, 0.0, delta=0.1)
        self.assertTrue(load["Source"] == contact)
        weight = body["Mass"] * G * 1e-3
        self.assertGreater(load["Force"].Length * 1e-3, 0.3 * weight)
        for k, frame in enumerate(frames):
            run, fem = series.HeldForce[k], series.FemHeldForce[k]
            self.assertLess((fem - run).Length, 5e-3 * run.Length + 1e-2 * weight, frame)
            scale = (run.Length + weight) * 100.0
            self.assertLess(
                (series.FemHeldTorque[k] - series.HeldTorque[k]).Length, 5e-3 * scale, frame
            )

    def lever(self):
        """A lever 100 x 10 x 10 from x = 10, hinged at its end to a grounded
        block, level at z 0 to 10"""
        base = self.assembly.newObject("Part::Box", "Base")
        base.Length = base.Width = base.Height = 10
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBase")
        JointObject.GroundedJoint(ground, base)
        lever = self.assembly.newObject("Part::Box", "Lever")
        lever.Length, lever.Width, lever.Height = 100, 10, 10
        lever.Placement.Base = App.Vector(10, 0, 0)
        self.doc.recompute()
        along = App.Rotation(App.Vector(1, 0, 0), -90)
        hinge = self.joints.newObject("App::FeaturePython", "Revolute")
        JointObject.Joint(hinge, JointObject.JointTypes.index("Revolute"))
        hinge.Detach1 = True
        hinge.Detach2 = True
        hinge.Reference1 = (base, ["Face2"])
        hinge.Reference2 = (lever, ["Face1"])
        hinge.Placement1 = App.Placement(App.Vector(10, 5, 5), along)
        hinge.Placement2 = App.Placement(App.Vector(0, 5, 5), along)
        return lever, hinge

    def post(self, name, x):
        """A grounded post 10 x 10 x 10 from x, its top at z = 0"""
        post = self.assembly.newObject("Part::Box", name)
        post.Length = post.Width = post.Height = 10
        post.Placement.Base = App.Vector(x, 0, -10)
        ground = self.joints.newObject("Assembly::GroundedJointPython", "Grounded" + name)
        JointObject.GroundedJoint(ground, post)
        return post

    def test_impact_frames_balance(self):
        """A block dropped onto the lever across its posts, the run with
        frames through the impacts: the lever's free body balances at each,
        its moment too. A frame where the forces set off was kept with its
        values on the line between its neighbours': its contact point and
        force each so, but not their moment, and a lever's free body was out
        by 0.95% of its largest hinge torque there."""
        import MotionLoads

        lever, hinge = self.lever()
        near = self.post("Near", 50)
        far = self.post("Far", 90)
        block = self.assembly.newObject("Part::Box", "Block")
        block.Length, block.Width, block.Height = 20, 10, 10
        block.Placement.Base = App.Vector(60, 0, 15)
        self.contact([lever], [near, far])
        self.contact([block], [lever])
        _, result = self.simulate(0.05, 2.5e-3, ImpactFrames=True)
        self.assertEqual(result, 0)
        times = self.assembly.getSimulationResults()["Times"]
        through = [
            k for k, t in enumerate(times) if abs(t / 2.5e-3 - round(t / 2.5e-3)) > 1e-6
        ]
        self.assertGreater(len(through), 5)
        bodies = [MotionLoads.loadsOn(self.assembly, lever, k) for k in through]
        largest = max(
            sum((l["Force"] for l in b["Loads"] if l["Kind"] == "Contact"), App.Vector()).Length
            for b in bodies
        )
        self.assertGreater(largest, 0.0)
        for body in bodies:
            residual, moment = body["Residual"]
            self.assertLess(residual.Length, 1e-6 * largest, body["Time"])
            self.assertLess(moment.Length, 1e-6 * largest * 100.0, body["Time"])

    def test_part_contact_places(self):
        """A lever resting on two posts of one contact set: the set presses
        it at two places, each reported apart -- its force at its post, the
        torque about it, how far its points reach -- the two summing to the
        set's resultant on it, the other two places none. Its free body has
        a contact load at each, and solved, a coupling on each place's own
        patch, not one at their middle."""
        import MotionLoads

        lever, hinge = self.lever()
        near = self.post("Near", 50)
        far = self.post("Far", 90)
        contact = self.contact([lever], [near, far], **self.SOFT)
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        channels = self.assembly.getSimulationResults()["Channels"]
        mine = {
            c["Quantity"]: c["Values"][-1]
            for c in channels
            if c.get("On") is not None and c["On"].Name == "Lever"
        }
        row = mine["PartContactPlaces"]
        self.assertEqual(len(row), 40)
        places = [
            (App.Vector(*row[k : k + 3]), App.Vector(*row[k + 3 : k + 6]),
             App.Vector(*row[k + 6 : k + 9]), row[k + 9])
            for k in range(0, 40, 10)
        ]
        weight = MotionLoads.loadsOn(self.assembly, lever, 0)["Mass"] * G
        self.assertGreater(places[0][0].Length, 0.1 * weight)
        self.assertGreater(places[1][0].Length, 0.1 * weight)
        for force, at, torque, reach in places[2:]:
            self.assertEqual(force.Length, 0.0)
        xs = sorted(at.x for _, at, _, _ in places[:2])
        self.assertTrue(50 <= xs[0] <= 60 and 90 <= xs[1] <= 100, xs)
        # Its points the corners of the post's top, from a centre weighted
        # by their forces, the lever tilted: within the square
        for _, _, _, reach in places[:2]:
            self.assertTrue(5.0 <= reach <= 10 * 2**0.5, reach)
        total = sum((f for f, _, _, _ in places), App.Vector())
        self.assertLess((total - mine["PartContactForce"]).Length, 1e-9 * weight)
        moment = sum((t + at.cross(f) for f, at, t, _ in places), App.Vector())
        whole = mine["PartContactTorque"] + mine["PartContactPoint"].cross(total)
        self.assertLess((moment - whole).Length, 1e-9 * weight * 100)

        frame = self.assembly.numberOfFrames() - 1
        (body,) = self.balanced(lever, [frame], weight, 100.0, places=4)
        if not MotionLoads.ccxBinary():
            return
        series = MotionLoads.solveFrames(self.assembly, lever, [frame], maxSize=4.0)
        self.assertTrue(series.Held == hinge)
        analysis = [o for o in series.InList if o.isDerivedFrom("Fem::FemAnalysis")][0]
        couplings = [o for o in analysis.Group if o.TypeId == "Fem::ConstraintRigidBody"]
        # The two places pressed, the other two left out
        pressed = [c for c in couplings if c.Coupling == "Distributing" and not c.Suppressed]
        self.assertEqual(len(pressed), 2)
        xs = sorted(c.ReferenceNode.x for c in pressed)
        self.assertTrue(50 <= xs[0] <= 60 and 90 <= xs[1] <= 100, xs)
        run, fem = series.HeldForce[0], series.FemHeldForce[0]
        self.assertLess((fem - run).Length, 5e-3 * run.Length + 1e-2 * weight * 1e-3)
        # And where nothing presses yet, the start: none of the places in
        # it -- on the face nearest the origin, the held one, they put the
        # hold off by a twentieth of the weight
        start = MotionLoads.solveFrames(self.assembly, lever, [0], maxSize=4.0)
        run, fem = start.HeldForce[0], start.FemHeldForce[0]
        self.assertLess((fem - run).Length, 5e-3 * run.Length + 1e-2 * weight * 1e-3)

    def test_impact_frames(self):
        """A ball dropped 5 mm onto the plate by the materials' law, the run
        reporting every 5 ms: its impacts, some tens of microseconds each,
        fall between the frames. With impact frames, frames through each:
        the first impact at the landing, sqrt(2 h / g) = 31.9 ms, off the
        output times, drawn by several frames -- from just before the ball
        presses, up to its peak at many times its weight, and down again;
        the output times all still there, every time after the one before.
        Without, the output times only."""
        plate = self.plate()
        ball = self.ball(20)
        self.contact([ball], [plate])
        sim, result = self.simulate(0.05, 5e-3, ImpactFrames=True)
        self.assertEqual(result, 0)
        times = self.assembly.getSimulationResults()["Times"]
        forces = self.force()
        grid = [k * 5e-3 for k in range(11)]
        for t in grid:
            self.assertTrue(any(abs(t - u) < 1e-9 for u in times), t)
        self.assertTrue(all(b > a for a, b in zip(times, times[1:])))
        extra = [k for k, t in enumerate(times) if all(abs(t - g) > 1e-9 for g in grid)]
        self.assertGreater(len(extra), 0)
        landing = (2 * 5.0 / G) ** 0.5
        impact = [k for k in extra if abs(times[k] - landing) < 1e-3]
        self.assertGreaterEqual(len(impact), 5)
        peak = max(impact, key=lambda k: forces[k].Length)
        first = peak
        self.assertAlmostEqual(times[peak], landing, delta=2e-4)
        weight = BALL * G
        self.assertGreater(forces[peak].Length, 50 * weight)
        # From before it presses, up and down again
        self.assertLess(forces[impact[0]].Length, 0.05 * forces[peak].Length)
        self.assertLess(forces[impact[-1]].Length, 0.5 * forces[peak].Length)
        self.assertGreater(len([k for k in impact if k < peak]), 1)
        self.assertGreater(len([k for k in impact if k > peak]), 1)
        # The same run without: the output times alone, the landing unseen.
        # The frames through the impacts only watch: at the output times the
        # same run, the same poses
        onGrid = [
            next(k for k, u in enumerate(times) if abs(t - u) < 1e-9) for t in grid
        ]
        withFrames = []
        for k in onGrid:
            self.assembly.updateForFrame(k)
            withFrames.append(ball.Placement)
        # From where it started
        self.assembly.updateForFrame(0)
        sim.ImpactFrames = False
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        times = self.assembly.getSimulationResults()["Times"]
        self.assertEqual(len(times), 11)
        for k, before in enumerate(withFrames):
            self.assembly.updateForFrame(k)
            self.assertTrue(ball.Placement.isSame(before, 1e-12), (k, ball.Placement, before))
        self.assertLess(max(f.Length for f in self.force()), forces[first].Length)

    def test_start_with_contact(self):
        """The lever let go across two posts, by the materials' own law:
        its free body balances at the start too, and it turns there as one
        with nothing under it. The start's reactions and accelerations were
        taken back from the smallest steps, in which the posts began to
        push; the contact's force, none at the start, was not -- a steel
        lever's free body 5% of its weight out there, its turn's rate 131
        rad/s^2 for the 122 of one with nothing under it. Then the
        accelerations were the start's forces with the reactions taken
        back, the posts' first push still in those: 3.6% under. Now the
        reactions are solved at the start."""
        import MotionLoads

        lever, hinge = self.lever()
        near = self.post("Near", 50)
        far = self.post("Far", 90)
        self.contact([lever], [near, far])
        _, result = self.simulate(0.01, 2.5e-3)
        self.assertEqual(result, 0)
        weight = MotionLoads.loadsOn(self.assembly, lever, 0)["Mass"] * G
        (body,) = self.balanced(lever, [0], weight, 100.0)
        for load in body["Loads"]:
            if load["Kind"] == "Contact":
                self.assertEqual(load["Force"].Length, 0.0)
        # As let go with nothing under it: m g (L/2) / I about the hinge,
        # I = m ((L^2 + h^2) / 12 + (L/2)^2), 147 rad/s^2
        free = G * 50.0 / ((100.0**2 + 10.0**2) / 12.0 + 50.0**2)
        self.assertAlmostEqual(body["AngularAcceleration"].Length, free, delta=1e-6 * free)
        self.assertNoBeginAtStart()

    def assertNoBeginAtStart(self):
        """The run just made reports no ContactBegin before its first
        output frame: a part that starts on another, or within the study's
        tolerance of it, was there, and its contact did not begin
        (docs/AssemblyDynamics.md, the contact events). Parts placed on a
        surface start at a depth of none to rounding -- the lever's posts
        at -5.2e-18 m, a ball on its plate at -1.7e-18 m, a roller at
        -5.1e-13 m (measured 2026-12-05) -- and those under none reported
        one in the first instant"""
        sim = self.assembly.getGroup("Simulations").Group[-1]
        events = self.assembly.getSimulationResults()["Events"]
        early = [
            e
            for e in events
            if e["Kind"] == "ContactBegin" and e["Time"] < sim.TimeStepOutput.Value
        ]
        self.assertEqual(early, [])

    def test_lever_on_fast_cam(self):
        """A steel lever on a steel eccentric disc turned at 2 rev/s, by the
        steel's own law (a line contact, about 2e8 N/m at its load), held on
        by a torsion spring at its hinge and 3 N at its tip: the run goes
        through, where it stopped at 0.14 s, "the contact's integration
        diverged" -- a substep whose Newton iterations ran off left HHT's
        reactions not finite in the system, and each substep taken again
        from the state before it started from them. Then the spring, Chrono's
        own, counted a turn more from the states of that substep, and threw
        the lever off. The lever stays on the disc, sunk by under a
        micrometre, the spring's torque its turn's, and its free body
        balances."""
        import CommandCreateLoad
        import Materials
        import MotionLoads

        steel = Materials.MaterialManager().getMaterial("90bbd8ef-8623-4d78-b3bf-e0bdb9b74dd3")

        def box(name, size, at):
            b = self.assembly.newObject("Part::Box", name)
            b.Length, b.Width, b.Height = size
            b.Placement.Base = App.Vector(*at)
            b.ShapeMaterial = steel
            return b

        def hinge(ref1, p1, ref2, p2):
            j = self.joints.newObject("App::FeaturePython", "Revolute")
            JointObject.Joint(j, JointObject.JointTypes.index("Revolute"))
            j.Detach1 = True
            j.Detach2 = True
            j.Reference1 = ref1
            j.Reference2 = ref2
            j.Placement1 = p1
            j.Placement2 = p2
            return j

        along = App.Rotation(App.Vector(1, 0, 0), -90)
        pivot = box("Pivot", (10, 10, 10), (0, 0, 0))
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedPivot")
        JointObject.GroundedJoint(ground, pivot)
        lever = box("Lever", (120, 10, 8), (10, 0, 1))
        axle = box("Axle", (10, 10, 10), (85, 10, -14))
        grounded = self.joints.newObject("Assembly::GroundedJointPython", "GroundedAxle")
        JointObject.GroundedJoint(grounded, axle)
        disc = self.assembly.newObject("Part::Cylinder", "Disc")
        disc.Radius, disc.Height = 20, 10
        disc.Placement = App.Placement(App.Vector(90, 0, -19), along)
        disc.ShapeMaterial = steel
        self.doc.recompute()
        pin = hinge(
            (pivot, ["Face2"]),
            App.Placement(App.Vector(10, 5, 5), along),
            (lever, ["Face1"]),
            App.Placement(App.Vector(0, 5, 4), along),
        )
        shaft = hinge(
            (axle, ["Face3"]),
            App.Placement(App.Vector(5, 0, 5), along),
            (disc, ["Face2"]),
            App.Placement(App.Vector(0, -10, 10), App.Rotation()),
        )
        self.doc.recompute()
        self.assertEqual(self.assembly.solve(), 0)
        contact = self.contact([lever], [disc])
        self.assertEqual(contact.StiffnessFrom, "Materials")
        load = CommandCreateLoad.makeLoad(
            self.assembly,
            (lever, App.Placement(App.Vector(120, 5, 8), App.Rotation())),
            magnitude="3 N",
            direction=App.Vector(0, 0, -1),
        )
        load.DirectionAxes = "Assembly"
        physics = self.assembly.getGroup("Physics", True)
        spring = physics.newObject("Assembly::TorsionSpring", "TorsionSpring")
        spring.Joint = pin
        spring.Stiffness = 1e6  # mN mm / rad
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        sim.AnalysisType = "Dynamic"
        sim.TimeEnd = 0.5
        sim.TimeStepOutput = 5e-3
        sim.Elements = [contact, load, spring]
        motion = sim.newObject("Assembly::Motion", "Motion")
        motion.Joint = shaft
        motion.MotionType = "Angular"
        motion.Formula = "4*pi*time"
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        self.assertEqual(self.assembly.numberOfFrames(), 101)
        forces = self.force()
        depths = self.force("ContactPenetration")
        least = min(f.Length for f in forces[1:])
        self.assertGreater(least, 1000.0)
        self.assertLess(max(depths), 1e-3)
        # The spring's torque what the lever's turn makes it, the turn at most
        # the disc's 20 mm lift over 80 mm -- not a whole turn more, as
        # Chrono's own spring counted after the substep that ran off
        channels = self.assembly.getSimulationResults()["Channels"]
        torques = [c["Values"] for c in channels if c["Quantity"] == "SpringTorque"][0]
        angles = [c["Values"] for c in channels if c["Quantity"] == "SpringAngle"][0]
        for torque, angle in zip(torques, angles):
            self.assertAlmostEqual(torque, -1e6 * (angle - angles[0]), delta=1.0)
        self.assertLess(max(abs(a - angles[0]) for a in angles), 0.3)
        for frame in (20, 28, 60, 100):
            body = MotionLoads.loadsOn(self.assembly, lever, frame)
            residual, moment = body["Residual"]
            self.assertLess(residual.Length, 1e-6 * 1e4, frame)
            self.assertLess(moment.Length, 1e-6 * 1e4 * 120.0, frame)

    def test_ball_rests_static(self):
        """A Static study finds the same rest"""
        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate], **self.SOFT)
        _, result = self.simulate(0.0, 1e-2, "Static", Elements=[contact])
        self.assertEqual(result, 0)
        self.assembly.updateForFrame(0)
        self.assertAlmostEqual(ball.Placement.Base.z, 15 - self.sink(BALL), delta=1e-5)

    def test_elastic_bounce(self):
        """Without damping the ball bounces back to the height it fell
        from, the energy kept to 1e-4"""
        plate = self.plate()
        ball = self.ball(20)
        self.contact([ball], [plate], Stiffness=1.0, MaxDamping=0.0, StaticFriction=0.0)
        _, result = self.simulate(0.12, 1e-4)
        self.assertEqual(result, 0)
        z = self.heights(ball)
        low = z.index(min(z))
        self.assertLess(min(z), 15)
        self.assertAlmostEqual(max(z[low:]), 20, delta=5 * 1e-4)

    def test_cancel_within_a_frame(self):
        """A run on the worker thread is stopped inside a frame, not at its
        next one: the ball bouncing for 1000 s, the one frame at its end,
        cancelled half a second in, is done within seconds. A contact's
        substeps can take minutes a frame, and Cancel did nothing until it
        was given"""
        import time

        plate = self.plate()
        ball = self.ball(20)
        self.contact([ball], [plate], Stiffness=1.0, MaxDamping=0.0, StaticFriction=0.0)
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        sim.AnalysisType = "Dynamic"
        sim.TimeEnd = 1000
        sim.TimeStepOutput = 1000
        sim.Elements = self.sets
        self.doc.recompute()
        self.assertEqual(self.assembly.startSimulation(sim), 0)
        time.sleep(0.5)
        progress = self.assembly.getSimulationProgress()
        self.assertFalse(progress["Done"], progress)
        start = time.monotonic()
        self.assembly.cancelSimulation()
        while not self.assembly.getSimulationProgress()["Done"]:
            self.assertLess(time.monotonic() - start, 5.0)
            time.sleep(0.01)
        self.assertEqual(self.assembly.finishSimulation(), -7)
        self.assertEqual(self.assembly.numberOfFrames(), 0)

    def test_sliding_friction(self):
        """A block sent sliding along the plate slows at mu g, mu the
        dynamic friction while it slides faster than the friction velocity"""
        plate = self.plate()
        block = self.assembly.newObject("Part::Box", "Block")
        block.Length = block.Width = block.Height = 10
        block.Placement.Base = App.Vector(-15, -5, 10)
        self.contact([block], [plate])
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        import CommandCreateSimulation

        CommandCreateSimulation.newInitialCondition(
            sim, component=block, linear=App.Vector(200, 0, 0)
        )
        sim.AnalysisType = "Dynamic"
        sim.Elements = self.sets
        sim.TimeEnd = 0.05
        sim.TimeStepOutput = 1e-3
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        a = 0.25 * G
        for k in range(self.assembly.numberOfFrames()):
            t = k * 1e-3
            self.assembly.updateForFrame(k)
            # While it slides fast: v0 - a t above 10.16 mm/s, after the
            # settling of the first steps
            if 0.005 <= t and 200 - a * t > 20:
                x = block.Placement.Base.x
                self.assertAlmostEqual(x, -15 + 200 * t - a * t * t / 2, delta=0.05, msg=t)
        # It stops, not past where the dynamic friction alone stops it by
        # more than the slow end's slip
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        self.assertLess(block.Placement.Base.x, -15 + 200 * 200 / (2 * a) + 0.5)
        # The friction channel: mu of the normal force, against the slide
        weight = 1000 * DENSITY * G
        normal = self.force("ContactNormalForce")
        friction = self.force("ContactFrictionForce")
        for k in range(len(normal)):
            t = k * 1e-3
            if 0.005 <= t and 200 - a * t > 20:
                self.assertAlmostEqual(normal[k].z, weight, delta=weight * 1e-3, msg=t)
                self.assertAlmostEqual(
                    friction[k].x, -0.25 * normal[k].z, delta=weight * 1e-3, msg=t
                )
                self.assertLess(abs(friction[k].y) + abs(friction[k].z), weight * 1e-6, msg=t)

    def slideOn(self, block, plate, **law):
        """The block of material card 'block' sent sliding at 200 mm/s along
        a plate of 'plate': its friction over its normal force while it
        slides faster than the friction velocity, each frame's from 5 ms"""
        import CommandCreateSimulation
        import Materials

        manager = Materials.MaterialManager()
        bed = self.plate()
        bed.ShapeMaterial = manager.getMaterial(plate)
        part = self.assembly.newObject("Part::Box", "Block")
        part.Length = part.Width = part.Height = 10
        part.Placement.Base = App.Vector(-15, -5, 10)
        part.ShapeMaterial = manager.getMaterial(block)
        self.contact([part], [bed], **law)
        sim = self.assembly.getGroup("Simulations", True).newObject(
            "Assembly::Simulation", "Simulation"
        )
        sim.ImpactFrames = False  # the output frames alone
        CommandCreateSimulation.newInitialCondition(
            sim, component=part, linear=App.Vector(200, 0, 0)
        )
        sim.AnalysisType = "Dynamic"
        sim.Elements = self.sets
        sim.TimeEnd = 0.02
        sim.TimeStepOutput = 1e-3
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        normal = self.force("ContactNormalForce")
        friction = self.force("ContactFrictionForce")
        return [-friction[k].x / normal[k].z for k in range(5, len(normal))]

    def test_friction_from_materials(self):
        """A set's friction by the pair of its components' materials
        (FrictionFrom Materials, a new set's; ContactFriction.json): a PTFE
        block sliding on a steel plate at the table's 0.04, a steel's at
        0.42, a red brass's (Copper-230, a brass by its tags) at 0.44, a
        nylon's (PA6-Generic) at 0.33; wood on steel, which the table has
        not, at the set's own 0.25, as is PTFE with FrictionFrom Value"""
        steel = "90bbd8ef-8623-4d78-b3bf-e0bdb9b74dd3"
        cases = [
            ("8ce226db-43ef-4471-93f1-07e7276aa276", {}, 0.04),
            (steel, {}, 0.42),
            ("0bcac89d-ba24-4fca-a1bd-a3c52ff09e26", {}, 0.44),
            # Its name is its file's, PA6-Generic, not the Polyamide 6 in it
            ("9d59dc3b-ce66-4bec-82c9-b962082e7c9e", {}, 0.33),
            ("b588224e-e8d6-47ad-ba1f-a058333fd1c6", {}, 0.25),
            ("8ce226db-43ef-4471-93f1-07e7276aa276", {"FrictionFrom": "Value"}, 0.25),
        ]
        for block, law, mu in cases:
            with self.subTest(block=block, law=law):
                # Each in a document of its own, as setUp() makes one
                App.closeDocument(self.doc.Name)
                self.doc = App.newDocument("TestContact")
                self.assembly = self.doc.addObject("Assembly::AssemblyObject", "Assembly")
                self.joints = self.assembly.getGroup("Joints", True)
                self.sets = []
                ratios = self.slideOn(block, steel, **law)
                self.assertTrue(ratios)
                for ratio in ratios:
                    self.assertAlmostEqual(ratio, mu, delta=1e-3)

    def roll(self, kind, end, slope=10.0, speed=0.0):
        """A ball of radius 5, or a roller of radius 5 and 20 long on its
        side, on a grounded plate 200 long, friction 0.5, gravity tipped by
        'slope' deg along x; sent rolling at 'speed' mm/s with its matching
        spin. Its acceleration along x: of a parabola through its x."""
        import CommandCreateSimulation

        plate = self.assembly.newObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 200, 50, 10
        plate.Placement.Base = App.Vector(-100, -25, 0)
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedPlate")
        JointObject.GroundedJoint(ground, plate)
        if kind == "ball":
            body = self.ball(15)
            body.Placement = App.Placement(App.Vector(-80, 0, 15), App.Rotation())
        else:
            body = self.assembly.newObject("Part::Cylinder", "Roller")
            body.Radius, body.Height = 5, 20
            body.Placement = App.Placement(
                App.Vector(-80, -10, 15), App.Rotation(App.Vector(1, 0, 0), -90)
            )
        self.contact([body], [plate], StaticFriction=0.5, DynamicFriction=0.5)
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        if speed:
            CommandCreateSimulation.newInitialCondition(
                sim,
                component=body,
                linear=App.Vector(speed, 0, 0),
                angular=App.Vector(0, math.degrees(speed / 5.0), 0),
            )
        sim.AnalysisType = "Dynamic"
        sim.Elements = self.sets
        sim.TimeEnd = end
        sim.TimeStepOutput = 1e-3
        alpha = math.radians(slope)
        sim.Gravity = App.Vector(G * math.sin(alpha), 0, -G * math.cos(alpha))
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        n = self.assembly.numberOfFrames()
        xs = []
        for k in range(n):
            self.assembly.updateForFrame(k)
            xs.append(body.Placement.Base.x)
        # x = c + v t + a t^2 / 2 by least squares, t about the middle
        ts = [(k - (n - 1) / 2) * 1e-3 for k in range(n)]
        s0, s2, s4 = n, sum(t * t for t in ts), sum(t**4 for t in ts)
        y0, y2 = sum(xs), sum(x * t * t for x, t in zip(xs, ts))
        return 2 * (s0 * y2 - s2 * y0) / (s0 * s4 - s2 * s2)

    def test_ball_rolls_down(self):
        """A ball on friction of 0.5 rolling down a slope of 10 deg: 5/7 g
        sin 10 deg, to 1e-5 over 0.2 s (2e-9 measured) -- by a slip of
        0.02 mm/s, the friction's stiction, that holds it the whole way.
        Its point where the ball meets the plate at each state (rollAlong());
        fixed on the ball through a substep it read 7e-4 high."""
        accel = self.roll("ball", 0.2)
        closed = 5 / 7 * G * math.sin(math.radians(10))
        self.assertAlmostEqual(accel / closed, 1.0, delta=1e-5)
        App.Console.PrintMessage(
            "Ball rolling down: %.4f mm/s^2, %.3g off 5/7 g sin\n" % (accel, accel / closed - 1)
        )

    def test_roller_rolls_down(self):
        """A roller on its side rolling down the slope: 2/3 g sin 10 deg,
        to 1e-5 over 0.1 s (1e-8 measured)."""
        accel = self.roll("roller", 0.1)
        closed = 2 / 3 * G * math.sin(math.radians(10))
        self.assertAlmostEqual(accel / closed, 1.0, delta=1e-5)
        App.Console.PrintMessage(
            "Roller rolling down: %.4f mm/s^2, %.3g off 2/3 g sin\n" % (accel, accel / closed - 1)
        )
        self.assertNoBeginAtStart()

    def test_ball_rolls_on_level(self):
        """A ball sent rolling at 1 m/s on a level plate keeps its speed.
        With its point fixed on the ball through each substep it gained 5.7
        mm/s^2: the ball turned under it, carrying it v h / 2 behind the
        centre, and the normal force there turned the ball on
        (docs/AssemblyDynamics.md). To 5e-3 (7e-12 measured)."""
        accel = self.roll("ball", 0.15, slope=0.0, speed=1000.0)
        App.Console.PrintMessage("Ball rolling on level: %.3g mm/s^2\n" % accel)
        self.assertLess(abs(accel), 5e-3)
        self.assertNoBeginAtStart()

    def test_roller_rolls_on_level(self):
        """A roller sent rolling at 1 m/s on its side keeps its speed: it
        gained 0.92 mm/s^2 with its points fixed on it; to 5e-3 (4e-4
        measured)."""
        accel = self.roll("roller", 0.15, slope=0.0, speed=1000.0)
        App.Console.PrintMessage("Roller rolling on level: %.3g mm/s^2\n" % accel)
        self.assertLess(abs(accel), 5e-3)

    def rollRound(self, shape, end, slope=10.0, speed=0.0, step=1e-3):
        """'shape', round about the y axis through (-80, 0, 15), a part on a
        grounded plate 200 long whose top is at z = 10, friction 0.5,
        gravity tipped 'slope' deg along x; sent at 'speed' mm/s along x
        with its rolling spin. Its acceleration along x (a parabola through
        that point's x), g sin / (1 + k^2/r^2) for radius 5, k its own, and
        how far that point went above and below z = 15."""
        import CommandCreateSimulation

        plate = self.assembly.newObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 200, 50, 10
        plate.Placement.Base = App.Vector(-100, -25, 0)
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedPlate")
        JointObject.GroundedJoint(ground, plate)
        centre = App.Vector(-80, 0, 15)
        part = self.assembly.newObject("Part::Feature", "Round")
        part.Shape = shape
        self.contact([part], [plate], StaticFriction=0.5, DynamicFriction=0.5)
        solid = part.Shape.Solids[0]
        k2 = solid.MatrixOfInertia.A[5] / solid.Volume
        local = part.Placement.inverse().multVec(centre)
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        if speed:
            # Its origin's velocity, the spin about y through the centre
            spin = App.Vector(0, speed / 5, 0)
            CommandCreateSimulation.newInitialCondition(
                sim,
                component=part,
                linear=App.Vector(speed, 0, 0) + spin.cross(part.Placement.Base - centre),
                angular=App.Vector(0, math.degrees(speed / 5), 0),
            )
        alpha = math.radians(slope)
        sim.AnalysisType = "Dynamic"
        sim.Elements = self.sets
        sim.TimeEnd = end
        sim.TimeStepOutput = step
        sim.Gravity = App.Vector(G * math.sin(alpha), 0, -G * math.cos(alpha))
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        n = self.assembly.numberOfFrames()
        xs = []
        above = below = 0.0
        for k in range(n):
            self.assembly.updateForFrame(k)
            point = part.Placement.multVec(local)
            xs.append(point.x)
            above = max(above, point.z - 15)
            below = max(below, 15 - point.z)
        ts = [(k - (n - 1) / 2) * step for k in range(n)]
        s0, s2, s4 = n, sum(t * t for t in ts), sum(t**4 for t in ts)
        y0, y2 = sum(xs), sum(x * t * t for x, t in zip(xs, ts))
        accel = 2 * (s0 * y2 - s2 * y0) / (s0 * s4 - s2 * s2)
        return accel, G * math.sin(alpha) / (1 + k2 / 25), above, below

    @staticmethod
    def roller(at=App.Vector(-80, 0, 15)):
        """A cylinder of radius 5 and 20 long about y through 'at'"""
        import Part

        return Part.makeCylinder(5, 20, at + App.Vector(0, -10, 0), App.Vector(0, 1, 0))

    def test_hull_roller_rolls_down(self):
        """A roller of radius 5 and 20 long, its rims chamfered 0.5: no
        cylinder, the hull of its mesh, 50 facets round. Down the slope of
        10 deg it rolls as a cylinder does, g sin / (1 + k^2/r^2), k its
        own: to 1e-4 (3e-9 measured), never off the plate. Its round face
        is its cylinder (ContactShape::rounds), its point found on it at
        each state as a primitive's: on the facets it rolled 2.1% slow,
        knocking at each edge. And before its curvature was the solid's own
        (ContactShape::surfaces) it was read off the mesh's fit at the
        hull's point farthest out, which a facet face down ties at its
        corners: 1/7.7 mm one way, 1/3.9 and 1/12 another, its law a line's
        and then a ball's, 150 times the force at one depth -- it leapt
        0.89 mm, 12% slow."""
        shape = self.roller()
        rims = [e for e in shape.Edges if e.Curve.TypeId == "Part::GeomCircle"]
        accel, closed, above, _ = self.rollRound(shape.makeChamfer(0.5, rims), 0.1)
        App.Console.PrintMessage(
            "Hull roller rolling down: %.3g off, %.3g mm above\n" % (accel / closed - 1, above)
        )
        self.assertAlmostEqual(accel / closed, 1.0, delta=1e-4)
        self.assertLess(above, 1e-4)

    def test_mesh_ring_rolls_on_level(self):
        """A ring of radius 5, a bore of 2 through it: not convex, a mesh,
        its outside its round face. Sent rolling at 1 m/s on the level it
        keeps its speed, to 5e-3 mm/s^2 (2e-7 measured), never off the
        plate: on its facets a hull roller lost 64 mm/s^2, hopping 0.38 mm."""
        import Part

        ring = self.roller().cut(
            Part.makeCylinder(2, 30, App.Vector(-80, -15, 15), App.Vector(0, 1, 0))
        )
        accel, _, above, _ = self.rollRound(ring, 0.15, slope=0.0, speed=1000.0)
        App.Console.PrintMessage(
            "Mesh ring on level: %.3g mm/s^2, %.3g mm above\n" % (accel, above)
        )
        self.assertLess(abs(accel), 5e-3)
        self.assertLess(above, 1e-4)

    def test_d_shaft_rests_on_its_flat(self):
        """A roller with a flat 0.5 deep along it, resting on the flat: its
        round face is a part of the cylinder only, and a point on the flat
        is no round's -- it stays on the flat, its axis 4.5 above the plate,
        within 2 um; taken as the whole cylinder it would be thrown 0.5 mm
        up. It rests 0.97 um low: 39 nm the law's sink, the rest its hull
        lying inside the flat -- the same with the rounds taken out, not
        explained yet (docs/AssemblyDynamics.md)."""
        import Part

        # Its axis 4.5 above the plate's top, at z = 14.5: the point followed,
        # (-80, 0, 15) at the start, is 0.5 above the axis
        shaft = self.roller(App.Vector(-80, 0, 14.5)).cut(
            Part.makeBox(20, 30, 20, App.Vector(-90, -15, 14.5 - 4.5 - 20))
        )
        _, _, above, below = self.rollRound(shaft, 0.05, slope=0.0)
        App.Console.PrintMessage("D shaft on its flat: %.3g up, %.3g down\n" % (above, below))
        self.assertLess(above, 2e-3)
        self.assertLess(below, 2e-3)

    def swingInBore(self, inner, friction, end=0.6):
        """'inner' -- "pin", a cylinder of radius 4 and 10 long, "roller", that
        with its rims chamfered 0.3 (a hull), or "ball", of radius 4 -- in a
        bore of radius 10 along y through a grounded block (not convex: a
        mesh), let go 10 deg off the bottom, touching the bore, on
        'friction'. Its centre swings about the bore's axis as a
        pendulum of length (10 - 4)(1 + k^2/r^2) rolling, 6 sliding: the
        periods between its downward crossings of the bottom, the closed
        form's, 4 sqrt(l / g) K(sin 5 deg), and how far its centre strayed
        from 6 off the axis."""
        import Part

        axis = App.Vector(0, 0, 20)
        block = self.assembly.newObject("Part::Feature", "Block")
        box = Part.makeBox(40, 20, 40, App.Vector(-20, -10, 0))
        block.Shape = box.cut(
            Part.makeCylinder(10, 30, axis + App.Vector(0, -15, 0), App.Vector(0, 1, 0))
        )
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBlock")
        JointObject.GroundedJoint(ground, block)
        angle = math.radians(10)
        centre = axis + App.Vector(math.sin(angle), 0, -math.cos(angle)) * 6
        part = self.assembly.newObject("Part::Feature", "Inner")
        if inner == "ball":
            part.Shape = Part.makeSphere(4, centre)
        else:
            part.Shape = Part.makeCylinder(
                4, 10, centre + App.Vector(0, -5, 0), App.Vector(0, 1, 0)
            )
        if inner == "roller":
            rims = [e for e in part.Shape.Edges if e.Curve.TypeId == "Part::GeomCircle"]
            part.Shape = part.Shape.makeChamfer(0.3, rims)
        self.contact([part], [block], StaticFriction=friction, DynamicFriction=friction)
        solid = part.Shape.Solids[0]
        k2 = solid.MatrixOfInertia.A[5] / solid.Volume / 16
        local = part.Placement.inverse().multVec(centre)
        _, result = self.simulate(end, 1e-3, Gravity=App.Vector(0, 0, -G))
        self.assertEqual(result, 0)
        angles = []
        stray = 0.0
        for k in range(self.assembly.numberOfFrames()):
            self.assembly.updateForFrame(k)
            c = part.Placement.multVec(local) - axis
            angles.append(math.atan2(c.x, -c.z))
            stray = max(stray, abs(math.hypot(c.x, c.z) - 6))
        crossings = [
            (k - 1 + angles[k - 1] / (angles[k - 1] - angles[k])) * 1e-3
            for k in range(1, len(angles))
            if angles[k - 1] > 0 >= angles[k]
        ]
        a, b = 1.0, math.cos(angle / 2)  # K(m) by the arithmetic-geometric mean
        while abs(a - b) > 1e-15:
            a, b = (a + b) / 2, math.sqrt(a * b)
        length = 6 * (1 + k2 if friction else 1)
        closed = 4 * math.sqrt(length / G) * math.pi / (2 * a)
        return [y - x for x, y in zip(crossings, crossings[1:])], closed, stray

    def test_pin_rolls_in_bore(self):
        """A pin rolling in a bore -- its cylinder in the bore's, a hollow
        round face of a mesh (ContactShape::rounds) -- swings with the
        rolling pendulum's period to 2e-4 (3.8e-5 measured), its centre on
        the bore's radius less its own. The contact is the two rounds' own
        (hollowPoints()): on the bore's facets, which lie up to the mesh's
        deflection inside its true surface, a pin set touching the bore
        started 10 um deep and was thrown out at a kilometre a second, and
        one set clear was pushed out of the hole along its axis by the
        facets' normals."""
        periods, closed, stray = self.swingInBore("pin", 0.5)
        App.Console.PrintMessage(
            "Pin rolling in a bore: %s against %.6f, strayed %.3g mm\n"
            % (" ".join("%.6f" % p for p in periods), closed, stray)
        )
        self.assertGreaterEqual(len(periods), 2)
        for period in periods:
            self.assertAlmostEqual(period / closed, 1.0, delta=2e-4)
        self.assertLess(stray, 1e-3)

    def test_pin_slides_in_bore(self):
        """Frictionless, the pin slides round the bore without turning: the
        simple pendulum's period, length 6, to 2e-4 (5e-5 measured)."""
        periods, closed, stray = self.swingInBore("pin", 0.0)
        self.assertGreaterEqual(len(periods), 2)
        for period in periods:
            self.assertAlmostEqual(period / closed, 1.0, delta=2e-4)
        self.assertLess(stray, 1e-3)

    def test_roller_rolls_in_bore(self):
        """A chamfered roller rolling in a bore: its hull's round face in the
        bore's, to 2e-4 (3.5e-5 measured). Bullet leaves the hull against
        the bore's triangles out (ContactCollisionSystem::inner), the
        rounds' own points taking their place: clipping them was four fifths
        of the run's time, 7.8 s for a second where now 1.1."""
        periods, closed, stray = self.swingInBore("roller", 0.5)
        self.assertGreaterEqual(len(periods), 2)
        for period in periods:
            self.assertAlmostEqual(period / closed, 1.0, delta=2e-4)
        self.assertLess(stray, 1e-3)

    def test_pin_hangs_out_of_bore(self):
        """A pin of radius 9.9 and 40 long, 10 of it in a bore of radius 10
        through a block 20 thick, the rest out: it droops until it rests on
        the mouth's bottom edge and its inner end's top rim on the bore's
        top -- each its own way (hollowWay()): the rim's along the bore's
        radius, the edge's square to the pin. Its tilt against the exact
        one, for where its inner end ended, to 1e-3 (4e-4 measured); each
        within 1 um of touching (0.05 measured). Before, the inner end's
        point was turned onto the pin's underside and the pin fell through
        the bore's wall; then, on the bore's radius at the mouth, it rested
        4.4 um into the edge, 2.2% too steep."""
        import Part

        axis = App.Vector(0, 0, 20)
        block = self.assembly.newObject("Part::Feature", "Block")
        box = Part.makeBox(40, 20, 40, App.Vector(-20, -10, 0))
        block.Shape = box.cut(
            Part.makeCylinder(10, 30, axis + App.Vector(0, -15, 0), App.Vector(0, 1, 0))
        )
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBlock")
        JointObject.GroundedJoint(ground, block)
        start = axis  # its inner end's centre, 10 behind the mouth at y = 10
        pin = self.assembly.newObject("Part::Feature", "Pin")
        pin.Shape = Part.makeCylinder(9.9, 40, start, App.Vector(0, 1, 0))
        self.contact([pin], [block], StaticFriction=0.5, DynamicFriction=0.5)
        inner = pin.Placement.inverse().multVec(start)
        far = pin.Placement.inverse().multVec(start + App.Vector(0, 40, 0))
        _, result = self.simulate(0.2, 1e-3, Gravity=App.Vector(0, 0, -G))
        self.assertEqual(result, 0)
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        c = pin.Placement.multVec(inner)
        u = pin.Placement.multVec(far) - c
        u.normalize()
        tilt = math.asin(-u.z)
        # The mouth's bottom edge from the pin's axis, the inner top rim from
        # the bore's, less the radii
        e = axis + App.Vector(0, 10, -10) - c
        edge = (e - u * (e * u)).Length - 9.9
        up = App.Vector(0, 0, 1) - u * u.z
        up.normalize()
        top = c + up * 9.9 - axis
        rim = math.hypot(top.x, top.z) - 10
        # Exact: (10 + h) cos t = 9.9 on the edge, h the axis's height at the
        # mouth; the rim, s behind it, h + s tan t + 9.9 cos t = 10
        s = 10 - c.y
        lo, hi = 0.0, 0.2
        for _ in range(60):
            t = (lo + hi) / 2
            if 9.9 / math.cos(t) - 10 + s * math.tan(t) + 9.9 * math.cos(t) < 10:
                lo = t
            else:
                hi = t
        App.Console.PrintMessage(
            "Pin hanging out of a bore: tilt %.5f deg against %.5f, edge %.3g mm, rim %.3g mm\n"
            % (math.degrees(tilt), math.degrees(lo), edge, rim)
        )
        self.assertAlmostEqual(tilt / lo, 1.0, delta=1e-3)
        self.assertLess(abs(edge), 1e-3)
        self.assertLess(abs(rim), 1e-3)

    def test_ball_sits_on_hole(self):
        """A ball of radius 6 dropped 1 mm off the axis of a hole of radius 4
        through a block, a check valve's seat: it rolls onto the rim all
        round and rests centred, its centre sqrt(6^2 - 4^2) over the top,
        within 1e-4 mm (63 nm under it measured, its sink). Its points are
        the rim's own circle's (seatAt()): Bullet's on the facets, the rim's
        polygon, held it 4.4 um high. Too big for the hole, it is no round
        inside a hollow one (fitsIn()): as one, its points against the bore
        were dropped, it had none of its own, and it fell through the
        block."""
        import Part

        block = self.assembly.newObject("Part::Feature", "Block")
        box = Part.makeBox(40, 40, 20, App.Vector(-20, -20, 0))
        block.Shape = box.cut(Part.makeCylinder(4, 30, App.Vector(0, 0, -5)))
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBlock")
        JointObject.GroundedJoint(ground, block)
        rest = 20 + math.sqrt(20)
        centre = App.Vector(1, 0, rest + 1)
        ball = self.assembly.newObject("Part::Feature", "Ball")
        ball.Shape = Part.makeSphere(6, centre)
        self.contact([ball], [block], StaticFriction=0.5, DynamicFriction=0.5)
        local = ball.Placement.inverse().multVec(centre)
        _, result = self.simulate(0.2, 1e-3, Gravity=App.Vector(0, 0, -G))
        self.assertEqual(result, 0)
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        c = ball.Placement.multVec(local)
        self.assertAlmostEqual(c.z, rest, delta=1e-4)
        self.assertLess(math.hypot(c.x, c.y), 1e-4)

    def stillFrom(self, frame, height):
        """How far height() strays over the frames from 'frame' on, mm"""
        heights = []
        for k in range(frame, self.assembly.numberOfFrames()):
            self.assembly.updateForFrame(k)
            heights.append(height())
        return max(heights) - min(heights)

    def test_pin_lies_across_bore(self):
        """A pin of radius 2 and 6 long dropped 0.5 mm across a bore of radius
        10 rests on its rims, its centre 2 - sqrt(10^2 - 3^2) from the axis,
        to 1e-4 mm (5e-8 measured at 0.1 s, the rims' sink). Across the bore
        its points are its rims' farthest out (rimFarthest()), not Bullet's:
        Bullet's, on the facets, all went while the rims pressed, and the pin
        was thrown off at kilometres a second. At rest from 0.06 s it stays
        within 1e-8 mm: the steps over its rest start from its mean
        accelerations, where it rattled in and out of rest by up to 5e-5 mm,
        in substeps of 0.3 us (meanAccelerations())."""
        import Part

        axis = App.Vector(0, 0, 20)
        block = self.assembly.newObject("Part::Feature", "Block")
        box = Part.makeBox(40, 20, 40, App.Vector(-20, -10, 0))
        block.Shape = box.cut(
            Part.makeCylinder(10, 30, axis + App.Vector(0, -15, 0), App.Vector(0, 1, 0))
        )
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBlock")
        JointObject.GroundedJoint(ground, block)
        rest = 2 - math.sqrt(91)
        centre = axis + App.Vector(0, 0, rest + 0.5)
        pin = self.assembly.newObject("Part::Feature", "Pin")
        pin.Shape = Part.makeCylinder(2, 6, centre + App.Vector(-3, 0, 0), App.Vector(1, 0, 0))
        self.contact([pin], [block], StaticFriction=0.5, DynamicFriction=0.5)
        local = pin.Placement.inverse().multVec(centre)
        _, result = self.simulate(0.1, 1e-3, Gravity=App.Vector(0, 0, -G))
        self.assertEqual(result, 0)
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        c = pin.Placement.multVec(local) - axis
        self.assertAlmostEqual(c.z, rest, delta=1e-4)
        self.assertLess(abs(c.x), 0.01)
        self.assertLess(self.stillFrom(60, lambda: pin.Placement.multVec(local).z), 1e-8)

    def test_pin_lies_down_on_mesh(self):
        """A pin of radius 2 and 6 long let go tipped 10 deg on the flat top
        of an L-shaped block (not convex: a mesh) lands on its rim and lies
        down on its side, its centre 2 over the face to 1e-4 mm and its axis
        level to 0.01 deg. Its points on each triangle are its cap's rim or
        its side's segment clipped to the triangle (cylinderTrianglePoints()):
        Bullet's GJK gave it one point on a triangle, at one end, and a pin
        dropped flat rocked on it and was thrown off. At rest from 0.06 s it
        stays within 1e-8 mm, as the pin across a bore does."""
        import Part

        block = self.assembly.newObject("Part::Feature", "Block")
        block.Shape = Part.makeBox(40, 40, 20, App.Vector(-20, -20, 0)).cut(
            Part.makeBox(20, 40, 10, App.Vector(0, -20, 10))
        )
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBlock")
        JointObject.GroundedJoint(ground, block)
        pin = self.assembly.newObject("Part::Feature", "Pin")
        pin.Shape = Part.makeCylinder(2, 6, App.Vector(-3, 0, 0), App.Vector(1, 0, 0))
        pin.Placement = App.Placement(
            App.Vector(-10, 0, 22.5 + 3 * math.sin(math.radians(10))),
            App.Rotation(App.Vector(0, 1, 0), 10),
        )
        self.contact([pin], [block], StaticFriction=0.5, DynamicFriction=0.5)
        _, result = self.simulate(0.1, 1e-3, Gravity=App.Vector(0, 0, -G))
        self.assertEqual(result, 0)
        self.assembly.updateForFrame(self.assembly.numberOfFrames() - 1)
        self.assertAlmostEqual(pin.Placement.Base.z, 22, delta=1e-4)
        along = pin.Placement.Rotation.multVec(App.Vector(1, 0, 0))
        self.assertLess(abs(math.degrees(math.asin(along.z))), 0.01)
        self.assertLess(self.stillFrom(60, lambda: pin.Placement.Base.z), 1e-8)

    def test_ball_rolls_in_bore(self):
        """A ball rolling across a bore: its sphere in the bore's cylinder,
        k^2/r^2 = 2/5, to 5e-4 (1.4e-4 measured)."""
        periods, closed, stray = self.swingInBore("ball", 0.5)
        self.assertGreaterEqual(len(periods), 2)
        for period in periods:
            self.assertAlmostEqual(period / closed, 1.0, delta=5e-4)
        self.assertLess(stray, 1e-3)

    def tipping(self, part, end, **law):
        """'part' on a plate 400 x 50 turned at 1 rad/s about the y axis, in
        its top face at z = 0, the plate's x end going down; 'part' starting
        turning with it. Each frame's time, and the point (0, 0, 5) of
        'part' in the plate's axes: along it down the slope, and above it."""
        import CommandCreateSimulation

        base = self.assembly.newObject("Part::Box", "Base")
        base.Length = base.Width = base.Height = 10
        base.Placement.Base = App.Vector(-5, 30, -10)
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedBase")
        JointObject.GroundedJoint(ground, base)
        plate = self.assembly.newObject("Part::Box", "Plate")
        plate.Length, plate.Width, plate.Height = 400, 50, 10
        plate.Placement.Base = App.Vector(-200, -25, -10)
        self.doc.recompute()
        # The hinge along y through the origin, in the plate's top face
        along = App.Rotation(App.Vector(1, 0, 0), -90)
        hinge = self.joints.newObject("App::FeaturePython", "Revolute")
        JointObject.Joint(hinge, JointObject.JointTypes.index("Revolute"))
        hinge.Detach1 = True
        hinge.Detach2 = True
        hinge.Reference1 = (base, ["Face6"])
        hinge.Reference2 = (plate, ["Face6"])
        hinge.Placement1 = App.Placement(App.Vector(5, 0, 10), along)
        hinge.Placement2 = App.Placement(App.Vector(200, 55, 10), along)
        self.contact([part], [plate], **law)
        sims = self.assembly.getGroup("Simulations", True)
        sim = sims.newObject("Assembly::Simulation", "Simulation")
        sim.ImpactFrames = False  # the output frames alone
        # Turning with the plate, 1 rad/s about y: its origin's velocity
        spin = App.Vector(0, 1, 0)
        CommandCreateSimulation.newInitialCondition(
            sim,
            component=part,
            linear=spin.cross(part.Placement.Base),
            angular=App.Vector(0, math.degrees(1), 0),
        )
        motion = sim.newObject("Assembly::Motion", "Motion")
        motion.Joint = hinge
        motion.MotionType = "Angular"
        motion.Formula = "time"
        sim.AnalysisType = "Dynamic"
        sim.Elements = self.sets
        sim.TimeEnd = end
        sim.TimeStepOutput = 1e-3
        sim.Gravity = App.Vector(0, 0, -G)
        self.doc.recompute()
        local = part.Placement.inverse().multVec(App.Vector(0, 0, 5))
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        out = []
        for i in range(self.assembly.numberOfFrames()):
            t = i * 1e-3
            self.assembly.updateForFrame(i)
            down = plate.Placement.Rotation.multVec(App.Vector(1, 0, 0))
            up = plate.Placement.Rotation.multVec(App.Vector(0, 0, 1))
            self.assertAlmostEqual(math.atan2(-down.z, down.x), t, delta=1e-9)
            point = part.Placement.multVec(local)
            point.y = 0
            out.append((t, point.dot(down), point.dot(up)))
        return out

    def test_ball_on_tipping_plate(self):
        """A ball on the tipping plate, starting on the axis, rolls down it
        as s = 5 g / 12 (sinh(k t) / k - sin t), k = sqrt(5/7): to 0.015 mm
        over 0.5 s (5.9e-3 measured, 3.6e-3 of it the friction's slip by
        the exact model with it) -- its point found again on the ball and
        the normal turned with the plate at each state (rollAlong()). And it
        stays on the plate: Bullet's manifold kept the ball's older points,
        their normals as they were found, and it rode up to 4 um off."""
        frames = self.tipping(self.ball(5), 0.5, StaticFriction=0.5, DynamicFriction=0.5)
        k = math.sqrt(5 / 7)
        worst = highest = 0.0
        for t, along, above in frames:
            exact = 5 * G / 12 * (k * math.sinh(k * t) * 7 / 5 - math.sin(t))
            worst = max(worst, abs(along - exact))
            highest = max(highest, above - 5)
        App.Console.PrintMessage(
            "Ball on a tipping plate: %.3g mm off, %.3g mm above\n" % (worst, highest)
        )
        self.assertGreater(exact, 140)
        self.assertLess(worst, 0.015)
        self.assertLess(highest, 1e-4)

    def test_cube_on_tipping_plate(self):
        """A cube of 10 on the tipping plate, frictionless, its centre over
        the axis, slides down it as s = g / 2 (sinh t - sin t): to 0.01 mm
        over 0.4 s (2.3e-3 measured) -- the face's normal turned with the
        plate at each state (rollAlong()); fixed in space through each
        substep it lagged the plate and read 3.8e-2 short."""
        cube = self.assembly.newObject("Part::Box", "Cube")
        cube.Length = cube.Width = cube.Height = 10
        cube.Placement.Base = App.Vector(-5, -5, 0)
        frames = self.tipping(cube, 0.4, StaticFriction=0.0, DynamicFriction=0.0)
        worst = 0.0
        for t, along, above in frames:
            exact = G / 2 * (math.sinh(t) - math.sin(t))
            worst = max(worst, abs(along - exact))
        App.Console.PrintMessage("Cube on a tipping plate: %.3g mm off\n" % worst)
        self.assertGreater(exact, 100)
        self.assertLess(worst, 0.01)

    def test_hull_rests(self):
        """A hexagonal prism, no primitive but convex, rests on its hull"""
        plate = self.plate()
        prism = self.assembly.newObject("Part::Prism", "Prism")
        prism.Polygon = 6
        prism.Circumradius = 5
        prism.Height = 5
        prism.Placement.Base = App.Vector(0, 0, 11)
        self.contact([prism], [plate], **self.SOFT)
        _, result = self.simulate(1.0, 1e-3)
        self.assertEqual(result, 0)
        mass = 6 * (math.sqrt(3) / 4 * 25) * 5 * DENSITY
        # On its whole base, its six corners one patch: the law's sink, as
        # the ball's one point
        self.assertAlmostEqual(self.heights(prism)[-1], 10 - self.sink(mass), delta=1e-5)

    def test_hull_lands_flat(self):
        """The prism landing flat under the default, stiff law rests level:
        its base is clipped against the plate face to face, all its corners
        at once, not one a query"""
        plate = self.plate()
        prism = self.assembly.newObject("Part::Prism", "Prism")
        prism.Polygon = 6
        prism.Circumradius = 5
        prism.Height = 5
        prism.Placement.Base = App.Vector(0, 0, 11)
        self.contact([prism], [plate])
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(prism)[-1], 10, delta=1e-4)
        self.assertLess(self.tilt(prism), 1e-4)

    def test_hull_on_hull(self):
        """A hexagonal prism landing flat on a grounded, larger one rests
        level on its top face: two hulls, the separating axis by the
        backend's own search"""
        under = self.assembly.newObject("Part::Prism", "Under")
        under.Polygon = 6
        under.Circumradius = 10
        under.Height = 10
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedUnder")
        JointObject.GroundedJoint(ground, under)
        prism = self.assembly.newObject("Part::Prism", "Prism")
        prism.Polygon = 6
        prism.Circumradius = 5
        prism.Height = 5
        prism.Placement.Base = App.Vector(0, 0, 11)
        self.contact([prism], [under])
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(prism)[-1], 10, delta=1e-4)
        self.assertLess(self.tilt(prism), 1e-4)

    def test_curved_convex(self):
        """A convex solid with curved faces is its hull, and comes to rest on
        its lowest point: an ellipsoid on the plate. Its mesh's long thin
        triangles at the poles once had it refused as not convex"""
        plate = self.plate()
        egg = self.assembly.newObject("Part::Ellipsoid", "Egg")
        egg.Radius1, egg.Radius2, egg.Radius3 = 3, 6, 6
        egg.Placement.Base = App.Vector(0, 0, 14)
        self.contact([egg], [plate])
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        # Resting on its pole, within the hull's deflection
        self.assertAlmostEqual(self.heights(egg)[-1], 13, delta=0.01)
        self.assertLess(self.tilt(egg), 1e-2)

    def test_torus_rests(self):
        """A torus, curved and not convex, touches as its mesh: lying flat
        it comes to rest on its tube, its centre the tube's radius above the
        plate, within the mesh's deflection. Its ring of points is one
        patch, a line contact 62.8 mm long. Of the soft material: of
        aluminium it bounces some twenty-five times before it rests, and
        0.1 s takes half a minute"""
        plate = self.plate()
        plate.ShapeMaterial = self.soft()
        torus = self.assembly.newObject("Part::Torus", "Torus")
        torus.Radius1, torus.Radius2 = 10, 2
        torus.Placement.Base = App.Vector(0, 0, 13)
        torus.ShapeMaterial = self.soft()
        self.contact([torus], [plate])
        _, result = self.simulate(0.1, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(torus)[-1], 12, delta=0.01)
        self.assertLess(self.tilt(torus), 1e-3)

    def test_cylinder_on_its_cap(self):
        """A cylinder landing on its cap rests level on it: the cap's rim
        clipped against the plate"""
        plate = self.plate()
        cylinder = self.cylinder(5, App.Placement(App.Vector(0, 0, 11), App.Rotation()))
        self.contact([cylinder], [plate])
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(cylinder)[-1], 10, delta=1e-4)
        self.assertLess(self.tilt(cylinder), 1e-4)

    def test_cylinder_tips_onto_its_cap(self):
        """A tall cylinder landing tilted on its rim tips onto its cap and
        rests there, upright"""
        plate = self.plate()
        cylinder = self.cylinder(
            20, App.Placement(App.Vector(0, 10, 16), App.Rotation(App.Vector(1, 0, 0), 20))
        )
        self.contact([cylinder], [plate])
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(cylinder)[-1], 10, delta=1e-4)
        self.assertLess(self.tilt(cylinder), 1e-4)

    def test_cylinder_on_its_side(self):
        """A cylinder landing on its side rests on the line along it, its
        axis a radius above the plate, and stays where it landed"""
        plate = self.plate()
        cylinder = self.cylinder(
            20, App.Placement(App.Vector(0, 10, 16), App.Rotation(App.Vector(1, 0, 0), 90))
        )
        self.contact([cylinder], [plate])
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        # Its placement is on its axis, at a cap's centre
        self.assertAlmostEqual(self.heights(cylinder)[-1], 15, delta=1e-4)
        self.assertAlmostEqual(self.tilt(cylinder), math.pi / 2, delta=1e-4)
        self.assertLess(abs(cylinder.Placement.Base.x), 0.01)

    def notch(self, z):
        """A cube of 10 with a cube of 6 cut from its top corner: no
        primitive and not convex, its base whole"""
        import Part

        notch = self.assembly.newObject("Part::Feature", "Notch")
        notch.Shape = Part.makeBox(10, 10, 10).cut(Part.makeBox(6, 6, 6, App.Vector(4, 4, 4)))
        notch.Placement.Base = App.Vector(-5, -5, z)
        return notch

    def channel(self):
        """A grounded block 30 x 30 x 10 with a slot 10 wide and 5 deep along
        y through its top: its top at z = 10, the slot's floor at 5, between
        x = -5 and 5"""
        import Part

        channel = self.assembly.newObject("Part::Feature", "Channel")
        channel.Shape = Part.makeBox(30, 30, 10).cut(
            Part.makeBox(10, 30, 5, App.Vector(10, 0, 5))
        )
        channel.Placement.Base = App.Vector(-15, -15, 0)
        ground = self.joints.newObject("Assembly::GroundedJointPython", "GroundedChannel")
        JointObject.GroundedJoint(ground, channel)
        return channel

    def test_mesh_lands_flat(self):
        """A solid neither a primitive nor convex touches as its mesh: the
        notched cube landing on its base rests level on it, its triangles
        clipped against the plate face to face"""
        plate = self.plate()
        notch = self.notch(12)
        self.contact([notch], [plate])
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(notch)[-1], 10, delta=1e-4)
        self.assertLess(self.tilt(notch), 1e-4)

    def test_concave_contact(self):
        """A box dropped into the channel's slot rests on the slot's floor,
        not on the channel's hull 5 mm above it"""
        channel = self.channel()
        box = self.assembly.newObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 6, 6, 4
        box.Placement.Base = App.Vector(-3, -3, 7)
        self.contact([box], [channel])
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(box)[-1], 5, delta=1e-4)
        self.assertLess(self.tilt(box), 1e-4)

    def test_mesh_on_mesh(self):
        """The notched cube landing on the channel's top, beside the slot,
        rests level there: mesh against mesh, triangle against triangle"""
        channel = self.channel()
        notch = self.notch(12)
        notch.Placement.Base = App.Vector(5, -5, 12)
        self.contact([notch], [channel])
        _, result = self.simulate(0.2, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(notch)[-1], 10, delta=1e-4)
        self.assertLess(self.tilt(notch), 1e-4)

    def test_patch_law(self):
        """The law is a patch's: a cube with a hole through it, its base a
        fan of triangles around the hole, sinks the law's sink for its
        weight as the ball does on its one point; the channel upside down,
        on its two legs, sinks each leg's for half its weight. A soft law,
        so that the sinks are tenths of a millimetre"""
        import Part

        plate = self.plate()
        holed = self.assembly.newObject("Part::Feature", "Holed")
        holed.Shape = Part.makeBox(10, 10, 10).cut(Part.makeCylinder(3, 10, App.Vector(5, 5, 0)))
        holed.Placement.Base = App.Vector(-5, 35, 11)
        bridge = self.assembly.newObject("Part::Feature", "Bridge")
        bridge.Shape = Part.makeBox(30, 30, 10).cut(Part.makeBox(10, 30, 5, App.Vector(10, 0, 0)))
        bridge.Placement.Base = App.Vector(-15, -15, 11)
        plate.Length, plate.Width = 100, 80
        law = dict(self.SOFT, MaxDamping=1e-3)
        self.contact([holed, bridge], [plate], **law)
        _, result = self.simulate(1.0, 1e-3)
        self.assertEqual(result, 0)
        mass = holed.Shape.Volume * DENSITY
        self.assertAlmostEqual(self.heights(holed)[-1], 10 - self.sink(mass), delta=1e-5)
        self.assertLess(self.tilt(holed), 1e-4)
        mass = (9000 - 1500) * DENSITY
        self.assertAlmostEqual(self.heights(bridge)[-1], 10 - self.sink(mass / 2), delta=1e-5)
        self.assertLess(self.tilt(bridge), 1e-4)

    def soft(self):
        """A material card of aluminium's density, as soft as a foam"""
        import Materials

        material = Materials.MaterialManager().getMaterial(ALUMINUM)
        material.Name = "Soft aluminium"
        material.setPhysicalValue("YoungsModulus", "%g MPa" % SOFT_E)
        material.setPhysicalValue("PoissonRatio", str(SOFT_NU))
        return material

    def hertz(self, radius):
        """Hertz's stiffness of two soft parts touching at the radius,
        N/mm^1.5: 4/3 E* R^0.5"""
        modulus = SOFT_E / (1 - SOFT_NU**2) / 2
        return 4.0 / 3.0 * modulus * math.sqrt(radius)

    def johnson(self, length, radius, mass, modulus=None):
        """Johnson's line contact of two soft parts along a length, the
        contact's radius across it (johnsonLine()): the sink under the
        mass's weight, mm, and the power law tangent to it there, its
        stiffness and exponent. Explicit for a load: d = P / (pi E*)
        (2 ln(4R/a) - 1), a = sqrt(4 P R / (pi E*)), P the load a mm"""
        if modulus is None:
            modulus = SOFT_E / (1 - SOFT_NU**2) / 2
        load = mass * G * 1e-3 / length
        half = math.sqrt(4 * load * radius / (math.pi * modulus))
        log = math.log(4 * radius / half)
        sink = load / (math.pi * modulus) * (2 * log - 1)
        exponent = (2 * log - 1) / (2 * log - 2)
        return sink, length * load / sink**exponent, exponent

    def sizeOf(self, part):
        """The radius of the ball of the part's volume"""
        return (3 * part.Shape.Volume / (4 * math.pi)) ** (1.0 / 3.0)

    def test_hertz_ball(self):
        """The stiffness from the materials: Hertz's law. A ball on the plate,
        both soft, sinks by Hertz's closed form, its contact radius its own
        where they touch, or by the parts' sizes, 1/R = 1/RA + 1/RB"""
        plate = self.plate()
        plate.ShapeMaterial = self.soft()
        ball = self.ball(16)
        ball.ShapeMaterial = self.soft()
        contact = self.contact(
            [ball], [plate], MaxDamping=1e-3, StaticFriction=0.0, DynamicFriction=0.0
        )
        self.assertEqual(contact.StiffnessFrom, "Materials")
        self.assertEqual(contact.RadiusFrom, "Patch")
        sim, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(
            self.heights(ball)[-1], 15 - self.sink(BALL, self.hertz(5.0)), delta=1e-6
        )
        contact.RadiusFrom = "Part"
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        radius = 1.0 / (1.0 / self.sizeOf(ball) + 1.0 / self.sizeOf(plate))
        self.assertAlmostEqual(
            self.heights(ball)[-1], 15 - self.sink(BALL, self.hertz(radius)), delta=1e-6
        )

    def test_hertz_flat(self):
        """Two flat faces have no curvature: the prism's base on the plate
        takes the patch's extent, its corners' distance from their centre, for
        its radius -- 5 mm, its corners grown by the envelope 5.02 -- or the
        parts' sizes"""
        plate = self.plate()
        plate.ShapeMaterial = self.soft()
        prism = self.assembly.newObject("Part::Prism", "Prism")
        prism.Polygon = 6
        prism.Circumradius = 5
        prism.Height = 5
        prism.Placement.Base = App.Vector(0, 0, 11)
        prism.ShapeMaterial = self.soft()
        contact = self.contact(
            [prism], [plate], MaxDamping=1e-3, StaticFriction=0.0, DynamicFriction=0.0
        )
        sim, result = self.simulate(0.5, 1e-3)
        self.assertEqual(result, 0)
        mass = prism.Shape.Volume * DENSITY
        self.assertAlmostEqual(
            self.heights(prism)[-1], 10 - self.sink(mass, self.hertz(5.0)), delta=2e-5
        )
        contact.RadiusFrom = "Part"
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        radius = 1.0 / (1.0 / self.sizeOf(prism) + 1.0 / self.sizeOf(plate))
        self.assertAlmostEqual(
            self.heights(prism)[-1], 10 - self.sink(mass, self.hertz(radius)), delta=1e-6
        )

    def test_hertz_line(self):
        """A line contact: the cylinder lying on its side, one curvature
        across it and none along, sinks by Johnson's line contact, L its
        length, R its radius. Fully damped from 1e-4 mm: its sink is a
        hundredth of the default's"""
        plate = self.plate()
        plate.ShapeMaterial = self.soft()
        turned = App.Rotation(App.Vector(0, 1, 0), 90)
        cylinder = self.cylinder(20, App.Placement(App.Vector(-10, 0, 16), turned))
        cylinder.ShapeMaterial = self.soft()
        self.contact(
            [cylinder],
            [plate],
            MaxDamping=0.01,
            Penetration=1e-4,
            StaticFriction=0.0,
            DynamicFriction=0.0,
        )
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        mass = cylinder.Shape.Volume * DENSITY
        sink, _, _ = self.johnson(20.0, 5.0, mass)
        self.assertAlmostEqual(self.heights(cylinder)[-1], 15 - sink, delta=1e-6)

    def test_metal_line(self):
        """Of aluminium, the default, a line contact is stiff: the cylinder on
        its side sinks Johnson's 3.3e-7 mm, resting on it in steps longer
        than its period of 36 us, where a fiftieth of it took 68 s for
        0.3 s"""
        plate = self.plate()
        turned = App.Rotation(App.Vector(0, 1, 0), 90)
        cylinder = self.cylinder(20, App.Placement(App.Vector(-10, 0, 16), turned))
        self.contact([cylinder], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        mass = cylinder.Shape.Volume * DENSITY
        sink, _, _ = self.johnson(20.0, 5.0, mass, modulus=70000.0 / (1 - 0.35**2) / 2)
        self.assertAlmostEqual(self.heights(cylinder)[-1], 15 - sink, delta=1e-8)

    def test_hertz_curvature(self):
        """A mesh's and a hull's curvature, read off their meshes where they
        touch: the torus lying flat touches along its ring, a line contact
        2 pi 10 mm long across its tube of R 2, and a hemisphere on its
        dome, R 5; each rests as it does on the stiffness Johnson's law, at
        its sink, or Hertz's gives those -- what their meshes' facets do to
        the rest, both runs share"""
        import Part

        plate = self.plate()
        plate.ShapeMaterial = self.soft()
        torus = self.assembly.newObject("Part::Torus", "Torus")
        torus.Radius1, torus.Radius2 = 10, 2
        torus.Placement.Base = App.Vector(0, 0, 13)
        torus.ShapeMaterial = self.soft()
        dome = self.assembly.newObject("Part::Feature", "Dome")
        dome.Shape = Part.makeSphere(5).common(Part.makeBox(20, 20, 10, App.Vector(-10, -10, -10)))
        dome.Placement.Base = App.Vector(18, 0, 16)
        dome.ShapeMaterial = self.soft()
        law = dict(MaxDamping=0.01, Penetration=1e-4, StaticFriction=0.0, DynamicFriction=0.0)
        _, stiffness, exponent = self.johnson(
            2 * math.pi * 10, 2.0, 2 * math.pi**2 * 10 * 2**2 * DENSITY
        )
        sets = {
            torus: (self.contact([torus], [plate], **law), stiffness, exponent),
            dome: (self.contact([dome], [plate], **law), self.hertz(5.0), 1.5),
        }
        start = {part: part.Placement for part in sets}
        sim, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        fromMaterials = {part: self.heights(part)[-1] for part in sets}
        # From where they started: the hemisphere still rocks at 0.3 s
        for part, placement in start.items():
            part.Placement = placement
        for contact, stiffness, exponent in sets.values():
            contact.StiffnessFrom = "Value"
            contact.Stiffness = stiffness
            contact.Exponent = exponent
        self.doc.recompute()
        self.assertEqual(self.assembly.generateSimulation(sim), 0)
        for part in sets:
            self.assertAlmostEqual(fromMaterials[part], self.heights(part)[-1], delta=5e-5)

    def test_restitution(self):
        """Damped by its coefficient of restitution, a ball dropped a
        millimetre onto the plate rebounds to r^2 of it, within 2% at r 0.8
        and 0.3 -- Hunt and Crossley's damping, its factor r's exactly; the
        damping scaling with the stiffness, from the materials here.
        Flores et al.'s factor, the first try, rebounded 0.065 for 0.09"""
        plate = self.plate()
        ball = self.ball(16)
        start = ball.Placement
        contact = self.contact([ball], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        self.assertEqual(contact.DampingFrom, "Restitution")
        sim = None
        for r in (0.8, 0.3):
            ball.Placement = start
            contact.Restitution = r
            self.doc.recompute()
            if sim is None:
                sim, result = self.simulate(0.06, 1e-4)
            else:
                result = self.assembly.generateSimulation(sim)
            self.assertEqual(result, 0)
            z = self.heights(ball)
            landed = next(i for i, h in enumerate(z) if h < 15.0)
            left = next(i for i in range(landed, len(z)) if z[i] > 15.0)
            again = next((i for i in range(left, len(z)) if z[i] < 15.0), len(z))
            self.assertAlmostEqual(max(z[left:again]) - 15.0, r * r, delta=r * r * 0.02)

    def test_allowed_penetration(self):
        """The stiffness by an allowed penetration (Drake's allowance): each
        pair's lighter part sinks it under its weight, whatever its mass --
        the ball of 1.4 g and the box of 10.8 g alike, 5e-3 mm (1e-6)"""
        plate = self.plate()
        ball = self.ball(16)
        box = self.assembly.newObject("Part::Box", "Box")
        box.Length, box.Width, box.Height = 20, 20, 10
        box.Placement.Base = App.Vector(5, 5, 11)
        contact = self.contact([ball, box], [plate], StaticFriction=0.0, DynamicFriction=0.0)
        contact.StiffnessFrom = "Penetration"
        contact.AllowedPenetration = 0.005
        self.doc.recompute()
        _, result = self.simulate(0.3, 1e-3)
        self.assertEqual(result, 0)
        self.assertAlmostEqual(self.heights(ball)[-1], 15 - 0.005, delta=1e-6)
        self.assertAlmostEqual(self.heights(box)[-1], 10 - 0.005, delta=1e-6)
        self.assertLess(self.tilt(box), 1e-4)

    def test_old_set_keeps_its_stiffness(self):
        """A contact set saved before StiffnessFrom and DampingFrom ran with
        its Stiffness and its MaxDamping: restored, it still does"""
        import io
        import re
        import zipfile

        plate = self.plate()
        ball = self.ball(16)
        contact = self.contact([ball], [plate])
        self.assertEqual(contact.StiffnessFrom, "Materials")
        self.assertEqual(contact.DampingFrom, "Restitution")
        data = bytes(contact.dumpContent(Compression=0))
        with zipfile.ZipFile(io.BytesIO(data)) as zipped:
            name = zipped.namelist()[0]
            xml = zipped.read(name).decode("utf-8")
        older, removed = re.subn(
            r'<Property name="(StiffnessFrom|DampingFrom)".*?</Property>\s*', "", xml, flags=re.S
        )
        self.assertEqual(removed, 2)
        count = int(re.search(r'<Properties Count="(\d+)"', older).group(1))
        older = older.replace(
            '<Properties Count="%d"' % count, '<Properties Count="%d"' % (count - 2)
        )
        out = io.BytesIO()
        with zipfile.ZipFile(out, "w") as zipped:
            zipped.writestr(name, older)
        contact.restoreContent(out.getvalue())
        self.assertEqual(contact.StiffnessFrom, "Value")
        self.assertEqual(contact.DampingFrom, "Value")

    def test_mesh_in_pieces_refused(self):
        """A solid whose mesh is in pieces -- a cube with a hollow in it, two
        shells -- is refused, by name"""
        import Part

        plate = self.plate()
        hollow = self.assembly.newObject("Part::Feature", "Hollow")
        hollow.Shape = Part.makeBox(10, 10, 10).cut(Part.makeSphere(2, App.Vector(5, 5, 5)))
        hollow.Placement.Base = App.Vector(-5, -5, 12)
        self.contact([hollow], [plate])
        _, result = self.simulate(0.01, 1e-3)
        self.assertEqual(result, -1)

    def test_outside_the_set(self):
        """A set touches only its own pairs: a ball whose set pairs it with
        another ball, far off, falls through the plate"""
        plate = self.plate()
        ball = self.ball(16)
        other = self.ball(16)
        other.Placement.Base.x = 100
        self.contact([ball, other], [], **self.SOFT)
        _, result = self.simulate(0.2, 1e-2)
        self.assertEqual(result, 0)
        self.assertLess(self.heights(ball)[-1], 0)
