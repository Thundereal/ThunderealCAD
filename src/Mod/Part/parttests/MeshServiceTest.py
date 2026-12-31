# SPDX-License-Identifier: LGPL-2.1-or-later
"""Meshes made by a helper process (docs/WorkerProcess.md sec 65).

A shape meshed by a helper holds, bit for bit, the mesh the same mesher
leaves on it here: the faces' triangulations and the polygons of their
edges at every place a face is met, and the polygon of an edge on no face.
What somebody asked for, an export's or a tessellation's, is that or an error.
A helper that dies over a shape costs only itself: the shape is left
unmeshed, is not sent again, and the next shape is meshed by a new one.
"""

import inspect
import math
import os
import shutil
import sys
import tempfile
import unittest

import FreeCAD as App
import Part


def slowFace():
    """A face whose mesh takes seconds and little memory, whichever kernel makes
    it: a point of it is a rational polynomial of the 25th degree both ways. At
    0.05 mm and 0.1 rad 4 s, and 64 MB, 160 MB before register 1366 (Windows)"""
    count, degree = 32, 25
    poles = [
        [
            App.Vector(i * 100.0 / (count - 1), j * 100.0 / (count - 1),
                       6 * math.sin(1.3 * i) * math.cos(1.1 * j))
            for j in range(count)
        ]
        for i in range(count)
    ]
    weights = [[1.0 + 0.2 * ((i + j) % 2) for j in range(count)] for i in range(count)]
    knots = [float(k) for k in range(count - degree + 1)]
    mults = [degree + 1] + [1] * (len(knots) - 2) + [degree + 1]
    surface = Part.BSplineSurface()
    surface.buildFromPolesMultsKnots(
        poles, mults, mults, knots, knots, False, False, degree, degree, weights
    )
    return surface.toShape()


def shapes():
    """Shapes whose meshes go every way the reply has to carry them"""
    cylinder = Part.makeCylinder(5, 12)  # a seam: polygons on a closed face
    res = {
        "box": Part.makeBox(10, 20, 30),
        "cylinder": cylinder,
        "sphere": Part.makeSphere(7),  # a seam and two poles
        "torus": Part.makeTorus(10, 2),
        "fused": Part.makeBox(10, 20, 30).fuse(
            Part.makeCylinder(4, 40, App.Vector(5, 10, -5))
        ),
        # one solid met at two places: a face record, two locations
        "twice": Part.Compound([cylinder, cylinder.translated(App.Vector(30, 0, 0))]),
        # an edge on no face: its own polygon
        "free edge": Part.Compound([Part.makeBox(2, 2, 2), Part.makeCircle(3)]),
    }
    # placed by a rotation, which BinTools reads back an ulp or so away
    # unless the transformation goes along as it is
    turned = Part.makeCylinder(3, 8)
    turned.Placement = App.Placement(App.Vector(1, 2, 3), App.Rotation(App.Vector(1, 2, 3), 33))
    res["turned"] = Part.Compound([turned, Part.makeBox(1, 1, 1)])
    return res


class MeshServiceTest(unittest.TestCase):
    def setUp(self):
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        # The user's setting as it was, set or not
        if "MeshInWorker" in self.params.GetBools():
            self.addCleanup(self.params.SetBool, "MeshInWorker",
                            self.params.GetBool("MeshInWorker"))
        else:
            self.addCleanup(self.params.RemBool, "MeshInWorker")

    def testItIsOnByDefault(self):
        self.params.RemBool("MeshInWorker")
        before = Part.meshServiceInfo()
        self.assertTrue(Part.meshShape(Part.makeBox(1, 1, 1), 0.1, 0.5))
        self.assertEqual(Part.meshServiceInfo()["Worker"], before["Worker"] + 1)

    def meshBoth(self, shape, steps):
        """A copy meshed here and one by a helper, through the same steps"""
        here = shape.copy()
        there = shape.copy()
        for deflection, angle in steps:
            self.assertTrue(Part.meshShape(here, deflection, angle, "here"))
            self.assertTrue(Part.meshShape(there, deflection, angle, "worker"))
        return Part.meshDigest(here), Part.meshDigest(there)

    def testAHelpersMeshIsTheMeshMadeHere(self):
        twice = shapes()["twice"].childShapes()
        self.assertTrue(twice[0].isPartner(twice[1]))  # one solid, two places
        before = Part.meshServiceInfo()
        for name, shape in shapes().items():
            here, there = self.meshBoth(shape, [(0.1, 0.5)])
            self.assertEqual(here, there, name)
            self.assertFalse(here.startswith("faces 0 "), name)
        after = Part.meshServiceInfo()
        self.assertEqual(after["Worker"] - before["Worker"], len(shapes()))
        self.assertEqual(after["Died"], before["Died"])
        self.assertEqual(after["FellBack"], before["FellBack"])

    def testAMeshMadeAgainOverOneItHolds(self):
        # finer, then coarser over it (the quality decrease a view allows),
        # each over the mesh the step before left
        steps = [(0.5, 0.5), (0.05, 0.3), (1.0, 0.8)]
        for name in ("sphere", "fused", "twice"):
            here, there = self.meshBoth(shapes()[name], steps)
            self.assertEqual(here, there, name)
        # a mesh made here, then one asked of a helper over it
        shape = shapes()["fused"]
        here = shape.copy()
        there = shape.copy()
        for s in (here, there):
            Part.meshShape(s, 0.5, 0.5, "here")
        Part.meshShape(here, 0.05, 0.3, "here")
        Part.meshShape(there, 0.05, 0.3, "worker")
        self.assertEqual(Part.meshDigest(here), Part.meshDigest(there))

    def testTheSettingSendsItToAHelper(self):
        self.params.SetBool("MeshInWorker", True)
        before = Part.meshServiceInfo()
        shape = Part.makeBox(3, 4, 5)
        self.assertTrue(Part.meshShape(shape, 0.1, 0.5))
        after = Part.meshServiceInfo()
        self.assertEqual(after["Worker"], before["Worker"] + 1)
        self.params.SetBool("MeshInWorker", False)
        self.assertTrue(Part.meshShape(Part.makeBox(3, 4, 5), 0.1, 0.5))
        self.assertEqual(Part.meshServiceInfo()["Here"], after["Here"] + 1)

    def testAShapeThatKillsItsHelperCostsOnlyTheHelper(self):
        before = Part.meshServiceInfo()
        killer = Part.makeBox(1, 2, 3)
        self.assertFalse(Part.meshShape(killer, 0.1, 0.5, "worker", True))
        self.assertTrue(Part.meshDigest(killer).startswith("faces 0 "))
        info = Part.meshServiceInfo()
        self.assertEqual(info["Died"], before["Died"] + 1)
        # not sent again, not meshed here either
        self.assertFalse(Part.meshShape(killer, 0.1, 0.5, "worker"))
        self.assertTrue(Part.meshDigest(killer).startswith("faces 0 "))
        self.assertEqual(Part.meshServiceInfo()["Refused"], info["Refused"] + 1)
        # the next shape meshed by a helper started for it
        shape = Part.makeCylinder(2, 3)
        self.assertTrue(Part.meshShape(shape, 0.1, 0.5, "worker"))
        self.assertFalse(Part.meshDigest(shape).startswith("faces 0 "))
        self.assertGreater(Part.meshServiceInfo()["Spawned"], info["Spawned"])

    def longSphere(self):
        """A shape whose mesh at 0.01 takes seconds: 200000 triangles, 4 s on
        an M2"""
        return Part.makeSphere(200)

    def meshAndKillIt(self, shape, deflection, angle):
        """Mesh `shape` in the one helper there is, killed with SIGKILL as it
        makes it, as the system does when memory runs out; the answer. The
        mesh asked for is one of seconds, see longSphere()"""
        import os
        import signal
        import sys
        import threading
        import time

        self.setting("Int", "ServiceWorkersKept", 1)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertTrue(Part.meshShape(Part.makeBox(1, 1, 1), 0.1, 0.5, "worker"))
        self.assertEqual(self.idleDownTo(1), 1, Part.meshServiceInfo())
        pid = Part.meshServiceInfo()["Pids"][0]
        # stopped first: it is in the call for certain when it is killed. Not
        # on macOS: QProcess (Qt 6.11) never sees the end of a child that was
        # stopped once, and the pool counted it and waited for it
        if sys.platform != "darwin":
            os.kill(pid, signal.SIGSTOP)
        answers = []
        thread = threading.Thread(
            target=lambda: answers.append(Part.meshShape(shape, deflection, angle, "worker"))
        )
        thread.start()
        time.sleep(0.5)
        self.assertEqual(answers, [], "the mesh was made before its helper was killed")
        os.kill(pid, signal.SIGKILL)
        thread.join(60)
        self.assertEqual(len(answers), 1, "the call did not end")
        return answers[0]

    @unittest.skipIf(os.name == "nt", "the system ends no process for memory there")
    def testAShapeWhoseHelperRanOutOfMemoryIsMadeCoarser(self):
        """A helper killed by the system for its memory says nothing against
        the shape: a coarser mesh of it is made. It was taken for a shape
        that crashes the mesher, refused at every deviation for the rest of
        the session"""
        shape = self.longSphere()
        before = Part.meshServiceInfo()
        self.assertFalse(self.meshAndKillIt(shape, 0.01, 0.2))
        info = Part.meshServiceInfo()
        self.assertTrue(Part.meshDigest(shape).startswith("faces 0 "))
        self.assertEqual(info["Here"], before["Here"], "meshed in this process instead")
        self.assertTrue(Part.meshShape(shape, 0.5, 0.5, "worker"), "coarser, and refused")
        self.assertFalse(Part.meshDigest(shape).startswith("faces 0 "))
        self.assertEqual(info["Died"], before["Died"])
        self.assertEqual(info["NoMemory"], before["NoMemory"] + 1)

    @unittest.skipIf(os.name == "nt", "the system ends no process for memory there")
    def testTheSameAskIsNotMadeAgainAfterItRanOutOfMemory(self):
        """The ask there was not the memory for, or a finer one, is refused
        at once: no helper is sent it, and it is not made here"""
        shape = self.longSphere()
        self.assertFalse(self.meshAndKillIt(shape, 0.01, 0.2))
        before = Part.meshServiceInfo()
        for deflection, angle in ((0.01, 0.2), (0.005, 0.2), (0.01, 0.1)):
            self.assertFalse(Part.meshShape(shape, deflection, angle, "worker"))
        info = Part.meshServiceInfo()
        self.assertEqual(info["Sent"], before["Sent"])
        self.assertEqual(info["Here"], before["Here"])
        self.assertEqual(info["TooFine"], before["TooFine"] + 3)
        # another shape is not held to it
        self.assertTrue(Part.meshShape(Part.makeSphere(11), 0.01, 0.2, "worker"))

    def withRoom(self, body, room, floor=512, timeout=300):
        """`body` run by a console process whose helpers live as in a machine
        with `room` MB free, `floor` of them to be left; what it prints as
        RESULT. After the prelude: a plate(holes), slowFace(), and peak(f), which gives
        f() and the most the helpers held together over it, in MB"""
        lines = (
            "import math, os, sys, time\n"
            "App.ensureCoreApplication()\n"
            "render = App.ParamGet('User parameter:BaseApp/Preferences/View/Render')\n"
            "render.SetInt('LevelMemoryFloorMB', %d)\n"
            "def plate(holes, pitch=10.0):\n"
            "    V = App.Vector\n"
            "    side = int(math.ceil(math.sqrt(holes)))\n"
            "    size = pitch * (side + 1)\n"
            "    wires = [Part.makePolygon([V(0, 0, 0), V(size, 0, 0), V(size, size, 0),\n"
            "                               V(0, size, 0), V(0, 0, 0)])]\n"
            "    for k in range(holes):\n"
            "        at = V(pitch * (k %% side + 1), pitch * (k // side + 1), 0)\n"
            "        hole = Part.Wire([Part.Circle(at, V(0, 0, 1), pitch * 0.3).toShape()])\n"
            "        hole.reverse()\n"
            "        wires.append(hole)\n"
            "    return Part.Face(wires).extrude(V(0, 0, 2))\n"
            "def held():\n"
            "    if not sys.platform.startswith('linux'):\n"
            "        return Part.meshServiceInfo()['Most'] / 1024.0\n"
            "    kb = 0\n"
            "    for pid in Part.meshServiceInfo()['Pids']:\n"
            "        try:\n"
            "            with open('/proc/%%d/status' %% pid) as f:\n"
            "                kb += sum(int(l.split()[1]) for l in f\n"
            "                          if l.startswith(('RssAnon', 'VmSwap')))\n"
            "        except OSError:\n"
            "            pass\n"
            "    return kb / 1024.0\n"
            "def peak(f):\n"
            "    out, most = [], [0]\n"
            "    t = threading.Thread(target=lambda: out.append(f()))\n"
            "    t.start()\n"
            "    while t.is_alive():\n"
            "        most[0] = max(most[0], held())\n"
            "        time.sleep(0.02)\n"
            "    return out[0], most[0]\n"
            "def triangles(shape):\n"
            "    return int(Part.meshDigest(shape).split()[3])\n"
            "try:\n" % floor
        )
        body = "".join("    " + l + "\n" for l in body.splitlines())
        end = "finally:\n    render.RemInt('LevelMemoryFloorMB')\n"
        env = {"FC_TEST_HELPER_ROOM_MB": str(room)}
        lines = inspect.getsource(slowFace) + lines
        res, self.said = self.consoleRun(lines + body + end, env, timeout)
        return res

    # The deviation at which the mesh of a sphere of 10 mm takes more than the
    # tests below leave it, whichever kernel makes it: 625 MB where the mesher
    # keeps little (register 1366), 2766 MB before that. At 0.0005, as it was, it
    # is 210 MB and 699 MB, and the first of them went through (Windows)
    LARGE = 0.0002

    def testAMeshThatTakesTheFreeMemoryIsEnded(self):
        """A mesh that would go under the floor is ended with its helper: the
        helpers never held more than was free over it, and little more for the
        time it takes to see it. A coarser mesh of the shape is made; the same
        ask is refused at once, until there is half as much room again. The
        log says that the helper was ended, and at how much: it said nothing
        of it, and counted the helper as one that died"""
        res = self.withRoom(
            "App.setLogLevel('Part', 'Log')\n"
            "App.Console.SetStatus('Console', 'Log', True)\n"
            "s = Part.makeSphere(10)\n"
            "ask = lambda: Part.meshShape(s, %g, 0.1, 'worker')\n"
            "fine, most = peak(ask)\n"
            "none = triangles(s)\n"
            "coarse = Part.meshShape(s, 0.5, 0.5, 'worker')\n"
            "few = triangles(s)\n"
            "sent = Part.meshServiceInfo()['Sent']\n"
            "again = ask()\n"
            "info = Part.meshServiceInfo()\n"
            "os.environ['FC_TEST_HELPER_ROOM_MB'] = '4000'\n"
            "later = ask()\n"
            "print('RESULT ' + json.dumps({'fine': fine, 'most': most, 'none': none,\n"
            "    'coarse': coarse, 'few': few, 'again': again, 'later': later,\n"
            "    'sent': info['Sent'] - sent, 'many': triangles(s), 'here': info['Here'],\n"
            "    'died': info['Died'], 'ended': info.get('MemoryEnded')}), flush=True)\n"
            % self.LARGE,
            room=800,
        )
        self.assertFalse(res["fine"], res)
        # 288 MB over the floor; whole, it is more on each kernel (LARGE)
        self.assertLess(res["most"], 560, res)
        self.assertEqual((res["none"], res["here"], res["died"]), (0, 0, 0), res)
        self.assertTrue(res["coarse"], res)
        self.assertGreater(res["few"], 0, res)
        self.assertFalse(res["again"], res)
        self.assertEqual(res["sent"], 0, res)
        self.assertEqual(res["ended"], 1, res)
        self.assertTrue(res["later"], res)
        self.assertGreater(res["many"], 100 * res["few"], res)
        self.assertRegex(
            self.said,
            r"of 1 faces to \S+ mm and 0\.1 rad: the helper was ended at \d+ MB, making part\.mesh",
        )

    def testLargeMeshesWaitForRoomBesideEachOther(self):
        """Two shapes of many faces asked for at once where there is room for
        one: the second waits for the first, and both are made. Side by side
        one of them would be ended"""
        res = self.withRoom(
            "work = [plate(194), plate(194)]\n"
            "def both():\n"
            "    done = []\n"
            "    mesh = lambda s: done.append(Part.meshShape(s, 0.05, 0.1, 'worker'))\n"
            "    ts = [threading.Thread(target=mesh, args=(s,)) for s in work]\n"
            "    [t.start() for t in ts]\n"
            "    [t.join() for t in ts]\n"
            "    return done\n"
            "done, most = peak(both)\n"
            "info = Part.meshServiceInfo()\n"
            "print('RESULT ' + json.dumps({'done': done, 'most': most,\n"
            "    'ended': info.get('MemoryEnded'), 'waited': info.get('Waited')}), flush=True)\n",
            room=1212,
        )
        self.assertEqual(res["done"], [True, True], res)
        self.assertLess(res["most"], 600, res)
        self.assertEqual(res["ended"], 0, res)
        self.assertGreaterEqual(res["waited"], 1, res)

    def twoFlatSolids(self, room):
        """Two solids of 992 flat faces asked for at once in a machine with
        `room` MB free"""
        return self.withRoom(
            "def prism(n):\n"
            "    at = [2 * math.pi * k / n for k in range(n)]\n"
            "    pts = [App.Vector(30 * math.cos(a), 30 * math.sin(a), 0) for a in at]\n"
            "    return Part.Face(Part.makePolygon(pts + pts[:1])).extrude(App.Vector(0, 0, 10))\n"
            "work = [prism(990), prism(990)]\n"
            "def both():\n"
            "    done = []\n"
            "    mesh = lambda s: done.append(Part.meshShape(s, 0.05, 0.1, 'worker'))\n"
            "    ts = [threading.Thread(target=mesh, args=(s,)) for s in work]\n"
            "    [t.start() for t in ts]\n"
            "    [t.join() for t in ts]\n"
            "    return done\n"
            "done, most = peak(both)\n"
            "info = Part.meshServiceInfo()\n"
            "print('RESULT ' + json.dumps({'done': done, 'most': most, 'sent': info['Sent'],\n"
            "    'ended': info.get('MemoryEnded'), 'waited': info.get('Waited')}), flush=True)\n",
            room=room,
        )

    def testFlatShapesGoBesideEachOther(self):
        """Two solids of flat faces, 313 MB reckoned for each (register 1310),
        go out together in 888 MB, where two at 512 MB would not"""
        res = self.twoFlatSolids(room=1400)
        self.assertGreater(res["sent"], 2 * 64 * 1024, "small requests: %s" % res)
        self.assertEqual(res["done"], [True, True], res)
        self.assertEqual(res["ended"], 0, res)
        self.assertEqual(res["waited"], 0, res)

    def testFlatShapesWaitWhereThereIsNoRoomForBoth(self):
        """The same two in 488 MB: the second waits for the first"""
        res = self.twoFlatSolids(room=1000)
        self.assertEqual(res["done"], [True, True], res)
        self.assertEqual(res["ended"], 0, res)
        self.assertGreaterEqual(res["waited"], 1, res)

    def testWhatAMeshIsReckonedToTake(self):
        """Told of flat faces with straight edges alone, by the edges and the
        face with the most of them; any other shape is reckoned at the 512 MB
        nothing is known of (docs/WorkerProcess.md sec 126.1)"""

        def polygon(points):
            pts = [App.Vector(*p) for p in points]
            return Part.Face(Part.makePolygon(pts + pts[:1]))

        def prism(n):
            at = [2 * math.pi * k / n for k in range(n)]
            face = polygon([(30 * math.cos(a), 30 * math.sin(a), 0) for a in at])
            return face.extrude(App.Vector(0, 0, 10))

        def of(edges, widest):
            return 1.25 * 42 * 1024 * edges + 172 * widest * widest

        mb = 1 << 20
        box = Part.makeBox(5, 5, 5)
        flat = prism(990)
        needles = polygon([(0.001 * k, 1000 * (k % 2), 0) for k in range(990)])
        for name, shape, want in (
            ("a box: the least", box, 64 * mb),
            ("a flat solid", flat, of(2970, 990)),
            ("a face of needles", needles, of(990, 990)),
            ("many flat solids: the most",
             Part.makeCompound([prism(500) for _ in range(20)]), 512 * mb),
            ("one flat solid many times, which is meshed once",
             Part.makeCompound([prism(500)] * 20), of(1500, 500)),
            ("a cylinder", Part.makeCylinder(3, 10), 512 * mb),
            ("a flat solid with a cylinder beside it",
             Part.makeCompound([flat, Part.makeCylinder(3, 10)]), 512 * mb),
            ("a flat solid with a round edge beside it",
             Part.makeCompound([flat, Part.makeCircle(3)]), 512 * mb),
            ("a flat face with a round hole",
             polygon([(0, 0, 0), (9, 0, 0), (9, 9, 0), (0, 9, 0)]).cut(
                 Part.makeCylinder(1, 2, App.Vector(4, 4, -1))), 512 * mb),
            ("a face of a surface that is flat, not a plane",
             Part.BSplineSurface().toShape(), 512 * mb),
        ):
            with self.subTest(name):
                self.assertAlmostEqual(Part.meshReserve(shape) / mb, want / mb, delta=0.01)
        self.assertAlmostEqual(Part.meshReserve(flat) / mb, 313, delta=1)
        self.assertAlmostEqual(Part.meshReserve(needles) / mb, 212, delta=1)

    def testTheApplicationsThreadDoesNotWaitForRoom(self):
        """A call from the main thread is not held for room: the window would
        stand for as long as another's mesh takes"""
        res = self.withRoom(
            "a, b = Part.makeCompound([plate(194), slowFace()]), plate(194)\n"
            "t = threading.Thread(target=lambda: Part.meshShape(a, 0.05, 0.1, 'worker'))\n"
            "t.start()\n"
            # on its way, and far from done: the plate alone may take half a second
            "time.sleep(0.5)\n"
            "out = t.is_alive()\n"
            "made = Part.meshShape(b, 5.0, 1.0, 'worker')\n"
            "still = t.is_alive()\n"
            "t.join()\n"
            "info = Part.meshServiceInfo()\n"
            "print('RESULT ' + json.dumps({'out': out, 'still': still, 'made': made,\n"
            "    'waited': info.get('Waited')}), flush=True)\n",
            room=1100,
        )
        self.assertTrue(res["out"], "the case did not arise: %s" % res)
        self.assertTrue(res["still"], "it waited for the other's mesh: %s" % res)
        self.assertTrue(res["made"], res)
        self.assertEqual(res["waited"], 0, res)

    def testASmallMachineDrawsOrdinaryParts(self):
        """With 2 GB free in all, a part of 200 faces is meshed whole at the
        display's own deviation, and so are eight of them asked for at once"""
        res = self.withRoom(
            "work = [plate(194) for i in range(9)]\n"
            "size = work[0].BoundBox\n"
            "d = (size.XLength + size.YLength + size.ZLength) / 300.0 * 0.5\n"
            "mesh = lambda s: Part.meshShape(s, d, math.radians(28.5), 'worker')\n"
            "one = mesh(work[0])\n"
            "done = []\n"
            "ts = [threading.Thread(target=lambda s=s: done.append(mesh(s))) for s in work[1:]]\n"
            "[t.start() for t in ts]\n"
            "[t.join() for t in ts]\n"
            "faces = [int(Part.meshDigest(s).split()[1]) for s in work]\n"
            "info = Part.meshServiceInfo()\n"
            "print('RESULT ' + json.dumps({'one': one, 'done': done, 'faces': faces,\n"
            "    'ended': info.get('MemoryEnded')}), flush=True)\n",
            room=2048,
        )
        self.assertTrue(res["one"], res)
        self.assertEqual(res["done"], [True] * 8, res)
        self.assertEqual(res["faces"], [200] * 9, res)
        self.assertEqual(res["ended"], 0, res)

    def testWhatIsNoPictureIsNeverCoarser(self):
        """A shape shown in less detail for want of memory is still exported,
        tessellated and meshed as fine as it is asked for: only a picture may
        be coarser than asked"""
        res = self.withRoom(
            "import Mesh, MeshPart, tempfile\n"
            "s, fresh = Part.makeSphere(10), Part.makeSphere(10)\n"
            "fine, most = peak(lambda: Part.meshShape(s, %g, 0.1, 'worker'))\n"
            "coarse = Part.meshShape(s, 0.5, 0.5, 'worker')\n"
            "def stl(shape):\n"
            "    path = os.path.join(tempfile.mkdtemp(), 'x.stl')\n"
            "    shape.exportStl(path, 0.01)\n"
            "    return Mesh.Mesh(path).CountFacets\n"
            "def count(shape):\n"
            "    c = shape.copy(True, True)\n"
            "    mesh = MeshPart.meshFromShape(Shape=c, LinearDeflection=0.01,\n"
            "                                  AngularDeflection=0.5)\n"
            "    return [stl(shape.copy(True, True)),\n"
            "            len(shape.copy(True, True).tessellate(0.01)[1]), mesh.CountFacets]\n"
            "print('RESULT ' + json.dumps({'fine': fine, 'coarse': coarse, 'few': triangles(s),\n"
            "    'its': count(s), 'fresh': count(fresh)}), flush=True)\n"
            % self.LARGE,
            room=800,
        )
        self.assertEqual((res["fine"], res["coarse"]), (False, True), res)
        self.assertEqual(res["its"], res["fresh"], res)
        self.assertGreater(min(res["its"]), 10 * res["few"], res)

    @unittest.skipUnless(os.name == "posix", "it sees its parent go on Linux and macOS")
    def testAHelperInALongMeshGoesWithItsProgram(self):
        """A program killed while its helper makes a long mesh: the helper is
        gone within two seconds, not when its mesh is made"""
        import time

        res = self.consoleRun(
            "import os, signal, time\n"
            "App.ensureCoreApplication()\n"
            "Part.meshShape(Part.makeBox(1, 1, 1), 0.1, 0.5, 'worker')\n"
            "pid = Part.meshServiceInfo()['Pids'][0]\n"
            "s = Part.makeSphere(10)\n"
            "t = threading.Thread(target=lambda: Part.meshShape(s, 0.002, 0.015, 'worker'))\n"
            "t.start()\n"
            "time.sleep(2)\n"
            "print('RESULT ' + json.dumps({'pid': pid, 'under': t.is_alive()}), flush=True)\n"
            "os.kill(os.getpid(), signal.SIGKILL)\n"
        )[0]
        self.assertTrue(res["under"], "the case did not arise")
        began = time.monotonic()
        while time.monotonic() - began < 60:
            try:
                os.kill(res["pid"], 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        self.assertLess(time.monotonic() - began, 2)

    # --- a mesh somebody asked for: that one, or an error (sec 127)

    def everyWay(self, shape):
        """What an export, a tessellation and a mesh made of `shape` hold"""
        import tempfile

        import MeshPart

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "x.stl")
            shape.exportStl(path, 0.05)
            with open(path, "rb") as f:
                stl = f.read()
        points, facets = shape.tessellate(0.03)
        mesh = MeshPart.meshFromShape(Shape=shape, LinearDeflection=0.02, AngularDeflection=0.3)
        return {
            "stl": stl,
            "points": [tuple(p) for p in points],
            "facets": facets,
            "mesh": mesh.Topology,
            "inventor": shape.writeInventor(2, 0.01),
            "digest": Part.meshDigest(shape),
        }

    def testWhatIsAskedForIsMadeByAHelperToTheLastTriangle(self):
        """An export, a tessellation, a mesh made of a shape and its Inventor
        text are what the mesher here makes, bit for bit, on a bare shape and
        on one that holds a coarser mesh; a helper makes them"""
        for coarse in (False, True):
            for name, shape in shapes().items():
                with self.subTest(shape=name, coarse=coarse):
                    if coarse:
                        self.assertTrue(Part.meshShape(shape, 1.0, 1.0, "here"))
                    first, second = shape.copy(True, coarse), shape.copy(True, coarse)
                    self.params.SetBool("MeshInWorker", False)
                    here = self.everyWay(first)
                    self.params.SetBool("MeshInWorker", True)
                    before = Part.meshServiceInfo()
                    there = self.everyWay(second)
                    info = Part.meshServiceInfo()
                    for way in here:
                        self.assertTrue(here[way] == there[way], way)
                    flat = name in ("box", "free edge")
                    self.assertEqual(info["Worker"] > before["Worker"], not flat, info)
                    self.assertEqual(info["FellBack"], before["FellBack"])

    def testFlatShapesOfStraightEdgesAreMeshedHere(self):
        """Their triangles are of their corners, whatever is asked: no helper
        is given one. But a face of thousands of corners takes a lot itself"""
        def star(n):
            at = [App.Vector((50 if i % 2 else 100) * math.cos(2 * math.pi * i / n),
                             (50 if i % 2 else 100) * math.sin(2 * math.pi * i / n), 0)
                  for i in range(n)]
            return Part.Face(Part.makePolygon(at + at[:1]))

        self.params.SetBool("MeshInWorker", True)
        turned = Part.makeBox(1, 2, 3)
        turned.Placement = App.Placement(App.Vector(1, 2, 3), App.Rotation(10, 20, 30))
        # by helpers: one curved face, one curved edge, one of many corners
        for name, shape, helped in (
            ("box", turned, False), ("face", Part.makeBox(1, 1, 1).Faces[0], False),
            ("few corners", star(500), False), ("an edge", Part.makeCircle(3), False),
            ("many corners", star(3000), True), ("cylinder", Part.makeCylinder(1, 1), True),
            ("disk", Part.makeCylinder(1, 1).Faces[1], True),
        ):
            with self.subTest(shape=name):
                before = Part.meshServiceInfo()["Worker"]
                shape.tessellate(0.1)
                self.assertEqual(Part.meshServiceInfo()["Worker"] - before, int(helped))

    # What the console runs below share: what this process held at the most
    # so far, in MB; what `f` raised, its kind and its words
    ASKED = (
        "import Mesh, MeshPart, tempfile\n"
        "def own():\n"
        "    if not sys.platform.startswith('linux'):\n"
        "        return 0\n"
        "    with open('/proc/self/status') as f:\n"
        "        return next(int(l.split()[1]) for l in f if l.startswith('VmHWM')) / 1024.0\n"
        "def fails(f):\n"
        "    try:\n"
        "        f()\n"
        "    except BaseException as e:\n"
        "        return [type(e).__name__, str(e)]\n"
        "    return ['nothing', '']\n"
        "tmp = tempfile.mkdtemp()\n"
    )

    def testAnAskTooFineForTheMemoryIsAnErrorInWords(self):
        """A tessellation, an export and a mesh there is not the memory for
        end with an error that says so, never coarser; this process does not
        grow by it. A larger deviation is made; so is the same one asked for
        again, once there is the memory"""
        res = self.withRoom(
            self.ASKED +
            "s = Part.makeSphere(10)\n"
            "s.tessellate(0.5)\n"
            "stl = os.path.join(tmp, 'x.stl')\n"
            "had = own()\n"
            "said = {'tessellate': fails(lambda: s.copy().tessellate(0.002)),\n"
            "        'exportStl': fails(lambda: s.copy().exportStl(stl, 0.002)),\n"
            "        'writeInventor': fails(lambda: s.copy().writeInventor(2, 0.0002)),\n"
            "        'MeshPart': fails(lambda: MeshPart.meshFromShape(Shape=s.copy(),\n"
            "                              LinearDeflection=0.002, AngularDeflection=0.015))}\n"
            "grown = own() - had\n"
            "larger = len(s.tessellate(0.01)[1])\n"
            "tried = Part.meshServiceInfo()['NoMemory']\n"
            "again = fails(lambda: s.tessellate(0.002))\n"
            "tried = Part.meshServiceInfo()['NoMemory'] - tried\n"
            "print('RESULT ' + json.dumps({'said': said, 'grown': grown, 'larger': larger,\n"
            "    'again': again, 'tried': tried, 'file': os.path.exists(stl)}), flush=True)\n",
            room=700,
        )
        for way, (kind, words) in res["said"].items():
            with self.subTest(way=way):
                self.assertNotEqual(kind, "nothing", res)
                self.assertIn("Not enough memory to mesh", words)
                self.assertIn("larger deviation", words)
        self.assertLess(res["grown"], 100, res)
        self.assertGreater(res["larger"], 1000, res)
        self.assertFalse(res["file"], res)
        # asked for by somebody: tried, not refused for the last time
        self.assertNotEqual(res["again"][0], "nothing", res)
        self.assertEqual(res["tried"], 1, res)

    def testAnExportOfManyOneTooFineWritesNothingAndNamesIt(self):
        """Three objects exported, one of them past the memory: the file that
        was there stays as it was, and the error names the object"""
        res = self.withRoom(
            self.ASKED +
            "doc = App.newDocument('Exported')\n"
            "for label, shape in (('Small', Part.makeCylinder(0.01, 0.01)),\n"
            "                     ('The ball', Part.makeSphere(10)),\n"
            "                     ('Other', Part.makeCylinder(0.01, 0.02))):\n"
            "    o = doc.addObject('Part::Feature', 'F')\n"
            "    o.Label, o.Shape = label, shape\n"
            "said, kept, left = {}, {}, {}\n"
            "for ext in ('stl', '3mf', 'amf', 'obj'):\n"
            "    path = os.path.join(tmp, 'x.' + ext)\n"
            "    with open(path, 'wb') as f:\n"
            "        f.write(b'as it was')\n"
            "    said[ext] = fails(lambda: Mesh.export(doc.Objects, path, tolerance=0.002))\n"
            "    with open(path, 'rb') as f:\n"
            "        kept[ext] = f.read(20) == b'as it was'\n"
            "print('\\nRESULT ' + json.dumps({'said': said, 'kept': kept,\n"
            "    'left': sorted(os.listdir(tmp))}), flush=True)\n",
            room=700,
        )
        for ext, (kind, words) in res["said"].items():
            with self.subTest(ext=ext):
                self.assertNotEqual(kind, "nothing", res)
                self.assertIn("'The ball'", words)
                self.assertIn("Not enough memory to mesh", words)
                self.assertTrue(res["kept"][ext], res)
        self.assertEqual(res["left"], ["x.3mf", "x.amf", "x.obj", "x.stl"], res)

    def testOneEndedBesideAnotherIsMadeOnceMoreByItself(self):
        """A tessellation whose helper was ended while a view's mesh took the
        memory too is made again when it has it to itself"""
        # Plates of as many holes as one of them has room, and two at a time have
        # not, of the 588 MB there are below. How many that are is the kernel's
        # affair, and looked for: 194 holes take 385 MB before register 1366, and
        # 69 MB with it, where 1000 take 470 MB (Windows).
        # The second try is made by the helper that made the view's mesh, which
        # keeps some of what that took, so it takes up to 100 MB more than a new
        # one would: what is looked for is the most of the second of two
        holes, tried = 194, []
        for _ in range(6):
            # a helper keeps what it took: each in a process of its own
            most = self.withRoom(
                "def two():\n"
                "    for i in range(2):\n"
                "        Part.meshShape(plate(%d), 0.02, 0.1, 'worker')\n"
                "print('RESULT ' + json.dumps(peak(two)[1]), flush=True)\n" % holes,
                # looked at every half a second, where 'Most' is all there is
                room=3000,
            )
            tried.append((holes, round(most)))
            if 420 < most < 520:
                break
            # it grows a little faster than the holes do
            holes = max(20, int(holes * (470.0 / max(most, 10.0)) ** 0.75))
        else:
            self.fail("no such plate was found, by holes and MB: %s" % tried)
        # Of two the one that has grown most is ended, which is the one asked for
        # where both get along alike, begun first. On a busy box the view's can
        # be ahead: that one is given up and nothing is made again (register
        # 1479), so both are begun once more
        body = (
            self.ASKED +
            "asked, view = plate(%d), plate(%d)\n" % (holes, holes) +
            "out = []\n"
            "t = threading.Thread(target=lambda: out.append(fails(\n"
            "    lambda: out.append(len(asked.tessellate(0.02)[1])))))\n"
            "t.start()\n"
            "time.sleep(0.5)\n"
            "beside = t.is_alive()\n"
            "made = bool(Part.meshShape(view, 0.02, 0.1, 'worker'))\n"
            "t.join()\n"
            "info = Part.meshServiceInfo()\n"
            "print('RESULT ' + json.dumps({'beside': beside, 'out': out, 'view': made,\n"
            "    'ended': info['MemoryEnded'], 'again': info.get('Again')}), flush=True)\n"
        )
        for _ in range(4):
            res = self.withRoom(body, room=1100)
            if res["beside"] and res["view"]:
                break
            # Not the case, and no fault: the one asked for is there all the same
            self.assertEqual(res["out"][-1], ["nothing", ""], res)
        self.assertTrue(res["beside"] and res["view"], "the case did not arise: %s" % res)
        self.assertGreaterEqual(res["ended"], 1, res)
        self.assertEqual(res["again"], 1, res)
        self.assertEqual(res["out"][-1], ["nothing", ""], res)
        self.assertGreater(res["out"][0], 1000, res)

    def testItIsNotGivenUpForTheTimeItTakes(self):
        """A view's mesh is given up after MeshTimeout; one asked for is not"""
        self.setting("Float", "MeshTimeout", 0.5)
        self.params.SetBool("MeshInWorker", True)
        shape = slowFace()
        self.assertFalse(Part.meshShape(shape.copy(), 0.05, 0.1, "worker"),
                         "the case did not arise: made within the time")
        before = Part.meshServiceInfo()
        self.assertGreater(len(shape.tessellate(0.05)[1]), 1000)
        self.assertEqual(Part.meshServiceInfo()["Worker"], before["Worker"] + 1)

    def testACrashInTheMesherIsAnError(self):
        """What is asked for of a shape that crashes the mesher is an error in
        words, and the next is made"""
        with self.assertRaises(Exception) as caught:
            Part.meshShape(Part.makeSphere(3), 0.1, 0.5, "exact", True)
        self.assertIn("cannot be meshed", str(caught.exception))
        self.assertTrue(Part.meshShape(Part.makeSphere(3), 0.1, 0.5, "exact"))

    def testTheObjectGoesWhileItIsMeshed(self):
        """Python's lock is let go while a helper meshes: another thread
        removes the very objects, and closes their document, in between. What
        was asked for comes whole. A mesh made before the change was over says
        nothing of it: asked for again of new objects, finer, which takes about
        six times as long each time"""
        res = self.consoleRun(
            "import math, os, sys, time\n"
            "App.ensureCoreApplication()\n" + self.ASKED +
            "def doc():\n"
            "    d = App.newDocument('Going')\n"
            "    for i in range(3):\n"
            "        d.addObject('Part::Feature', 'F').Shape = Part.makeSphere(10 + i)\n"
            "    g = d.addObject('App::DocumentObjectGroup', 'G')\n"
            "    g.Group = d.Objects[:2]\n"
            "    return d\n"
            "def during(f, change):\n"
            "    # what f gives, and whether `change` was over before it was\n"
            "    out, done = [], []\n"
            "    def go():\n"
            "        out.append(f())\n"
            "        done.append('made')\n"
            "    calls = sum(Part.meshServiceInfo()['Calls'].values())\n"
            "    t = threading.Thread(target=go)\n"
            "    t.start()\n"
            "    end = time.time() + 60\n"
            "    while (sum(Part.meshServiceInfo()['Calls'].values()) == calls\n"
            "           and t.is_alive() and time.time() < end):\n"
            "        time.sleep(0.001)\n"
            "    change()\n"
            "    done.append('changed')\n"
            "    t.join()\n"
            "    return out[0] if out else None, done\n"
            "def close():\n"
            "    for name in list(App.listDocuments()):\n"
            "        App.closeDocument(name)\n"
            "def case(make, ask, change):\n"
            "    # ask(what make() gives, deviation) with change() of it under way,\n"
            "    # and the same with nothing changed\n"
            "    tried = []\n"
            "    for deviation in (0.01, 0.005, 0.0025):\n"
            "        it = make()\n"
            "        made, order = during(lambda: ask(it, deviation), lambda: change(it))\n"
            "        close()\n"
            "        tried.append([deviation, order])\n"
            "        if order != ['made', 'changed']:\n"
            "            break\n"
            "    whole = ask(make(), deviation)\n"
            "    close()\n"
            "    return made, whole, tried\n"
            "def asked():\n"
            "    d = doc()\n"
            "    return d, [d.G, d.F002]\n"
            "def export(it, deviation):\n"
            "    path = os.path.join(tmp, 'x.stl')\n"
            "    Mesh.export(it[1], path, tolerance=deviation)\n"
            "    return Mesh.Mesh(path).CountFacets\n"
            "def tessellate(o, deviation):\n"
            "    return len(o.Shape.tessellate(deviation)[1])\n"
            "def remove(it):\n"
            "    it[0].UndoMode = 0\n"
            "    for n in ('G', 'F', 'F001', 'F002'):\n"
            "        it[0].removeObject(n)\n"
            "def other(s):\n"
            "    s.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation())\n"
            "    s.importBrepFromString(Part.makeBox(1, 1, 1).exportBrepToString())\n"
            "res = {\n"
            "    'removed': case(asked, export, remove),\n"
            "    'closed': case(asked, export, lambda it: close()),\n"
            "    'one': case(lambda: doc().F, tessellate, lambda o: close()),\n"
            "    'shape': case(lambda: Part.makeSphere(10),\n"
            "                  lambda s, deviation: len(s.tessellate(deviation)[1]), other),\n"
            "}\n"
            "print('\\nRESULT ' + json.dumps(res), flush=True)\n"
        )[0]
        for name in ("removed", "closed", "one", "shape"):
            with self.subTest(case=name):
                made, whole, tried = res[name]
                self.assertEqual(tried[-1][1], ["changed", "made"],
                                 "the case did not arise: %s" % tried)
                self.assertGreater(whole, 1000)
                self.assertEqual(made, whole, tried)

    def testAProgramThatIsClosingDoesNotMeshOnHere(self):
        """The helpers stopped, as the application leaves: what was under way
        ends with an error at once, and is not made here instead"""
        res = self.consoleRun(
            "import math, os, sys, time\n"
            "App.ensureCoreApplication()\n" + self.ASKED +
            "app = QtCore.QCoreApplication.instance()\n"
            "Part.meshShape(Part.makeSphere(1), 0.1, 0.5, 'worker')\n"
            "s, out = Part.makeSphere(10), []\n"
            "t = threading.Thread(target=lambda: out.append(fails(lambda: s.tessellate(0.002))))\n"
            "t.start()\n"
            "QtCore.QTimer.singleShot(1500, app.quit)\n"
            "app.exec()\n"
            "began = time.monotonic()\n"
            "under = t.is_alive() or bool(out and out[0][0] != 'nothing')\n"
            "t.join()\n"
            "print('RESULT ' + json.dumps({'under': under, 'out': out,\n"
            "    'after': time.monotonic() - began,\n"
            "    'here': Part.meshServiceInfo()['Here']}), flush=True)\n"
        )[0]
        self.assertTrue(res["under"], "the case did not arise: %s" % res)
        self.assertNotEqual(res["out"][0][0], "nothing", res)
        self.assertIn("closing", res["out"][0][1])
        self.assertLess(res["after"], 5, res)
        self.assertEqual(res["here"], 0, res)

    def testWithTheHelpersOffItIsMadeHereAsBefore(self):
        """MeshInWorker off by the user: meshed here, with no word about
        memory and no helper started"""
        res = self.withRoom(
            self.ASKED +
            "workers = App.ParamGet('User parameter:BaseApp/Preferences/Workers')\n"
            "workers.SetBool('MeshInWorker', False)\n"
            "s = Part.makeSphere(10)\n"
            "try:\n"
            "    said = fails(lambda: s.tessellate(0.002))\n"
            "finally:\n"
            "    workers.RemBool('MeshInWorker')\n"
            "info = Part.meshServiceInfo()\n"
            "print('RESULT ' + json.dumps({'said': said, 'many': triangles(s),\n"
            "    'spawned': info['Spawned'], 'fell': info['FellBack']}), flush=True)\n",
            room=600,
        )
        self.assertEqual(res["said"], ["nothing", ""], res)
        self.assertGreater(res["many"], 10000, res)
        self.assertEqual((res["spawned"], res["fell"]), (0, 0), res)

    def testAConsoleWithNoApplicationMeshesHereAndMakesNone(self):
        """A plain console process asks for no Qt application by a
        tessellation: one made then would be in the way of the script's own"""
        res, out = self.consoleRun(
            "many = len(Part.makeSphere(10).tessellate(0.01)[1])\n"
            "print('RESULT ' + json.dumps({'many': many, 'state': state(), 'info': info()}),\n"
            "      flush=True)\n"
        )
        self.assertGreater(res["many"], 1000, res)
        self.assertEqual(res["state"], {"app": False}, res)
        self.assertEqual((res["info"]["Worker"], res["info"]["FellBack"]), (0, 0), res)
        self.assertNotIn("helper", out)

    def testARecomputeWorkerStartsNoHelpers(self):
        """A process that is a worker itself meshes what it is asked for"""
        res = self.consoleRun(
            "App.ensureCoreApplication()\n"
            "many = len(Part.makeSphere(10).tessellate(0.01)[1])\n"
            "print('RESULT ' + json.dumps({'many': many,\n"
            "    'spawned': Part.meshServiceInfo()['Spawned'], 'info': info()}), flush=True)\n",
            {"THUNDEREAL_WORKER_SERVER": "none"},
        )[0]
        self.assertGreater(res["many"], 1000, res)
        self.assertEqual((res["spawned"], res["info"]["Worker"]), (0, 0), res)

    def testALargeReplysRoomIsNotKept(self):
        """The receive buffer a helper's reply came in keeps no more than
        HeldMost once the reply is taken: erase() kept the room of the
        largest, 19.4 MB here after a big model's compounds were meshed
        (docs/WorkerProcess.md sec 91)"""
        before = Part.meshServiceInfo()
        most = before["HeldMost"]
        sphere = Part.makeSphere(10)
        self.assertTrue(Part.meshShape(sphere, 0.0005, 0.1, "worker"))
        after = Part.meshServiceInfo()
        # a reply past the most, else this claims nothing
        self.assertGreater(after["Received"] - before["Received"], 2 * most)
        self.assertLessEqual(after["Held"], most * after["Helpers"], after)
        # and a small one after it is still met
        self.assertTrue(Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, "worker"))
        self.assertLessEqual(Part.meshServiceInfo()["Held"], most * after["Helpers"])

    def setting(self, kind, name, value):
        """A setting of Preferences/Workers for this test only"""
        getattr(self.params, "Set" + kind)(name, value)
        self.addCleanup(getattr(self.params, "Rem" + kind), name)

    def testTheHelpersAreOneAThreadByDefault(self):
        """As many helpers as the machine runs threads at once, 2 at least:
        a load's pre-mesh posts to that many threads, and each blocks in
        the call for a helper (docs/WorkerProcess.md sec 71)"""
        import os

        if "ServiceWorkers" in self.params.GetInts():
            self.addCleanup(self.params.SetInt, "ServiceWorkers",
                            self.params.GetInt("ServiceWorkers"))
        self.params.RemInt("ServiceWorkers")
        self.assertEqual(Part.meshServiceInfo()["Limit"], max(2, os.cpu_count()))
        self.setting("Int", "ServiceWorkers", 3)
        self.assertEqual(Part.meshServiceInfo()["Limit"], 3)

    def testAHelperPastThoseKeptEndsOnceIdle(self):
        """One past ServiceWorkersKept ends its process once idle for
        ServiceIdleSeconds, and the next call starts one again"""
        import time

        self.setting("Int", "ServiceWorkersKept", 0)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertTrue(Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, "worker"))
        before = Part.meshServiceInfo()
        end = time.time() + 20
        while Part.meshServiceInfo()["Helpers"] and time.time() < end:
            time.sleep(0.05)
        info = Part.meshServiceInfo()
        self.assertEqual(info["Helpers"], 0, info)
        self.assertGreater(info["IdleEnded"], before["IdleEnded"], info)
        shape = Part.makeCylinder(2, 3)
        self.assertTrue(Part.meshShape(shape, 0.1, 0.5, "worker"))
        self.assertFalse(Part.meshDigest(shape).startswith("faces 0 "))
        self.assertGreater(Part.meshServiceInfo()["Spawned"], info["Spawned"])

    def burst(self, n, deflection=0.002):
        """n calls side by side, each from a thread of its own, on shapes of
        their own; True where every one was meshed"""
        import threading

        done = []
        work = [Part.makeSphere(3 + i) for i in range(n)]

        def mesh(shape):
            done.append(Part.meshShape(shape, deflection, 0.1, "worker"))

        threads = [threading.Thread(target=mesh, args=(s,)) for s in work]
        for t in threads:
            t.start()
        for t in threads:
            t.join(120)
        return len(done) == n and all(done)

    def idleDownTo(self, kept, most=60):
        """Wait until only the helpers kept are running"""
        import time

        end = time.time() + most
        while Part.meshServiceInfo()["Helpers"] > kept and time.time() < end:
            time.sleep(0.05)
        return Part.meshServiceInfo()["Helpers"]

    def testCallsOneAtATimeAfterAnIdleSpellStartNoHelper(self):
        """After the helpers past those kept ended idle, calls one at a time
        are taken by the one still running: none is started. Every helper
        thread was woken for a call and the first awake took it, most of
        them ones whose helper had ended: a worker's put-in started 22
        helpers for 114 calls one at a time, 37 of its 40 s
        (docs/WorkerProcess.md sec 100)"""
        self.setting("Int", "ServiceWorkers", 4)
        self.setting("Int", "ServiceWorkersKept", 1)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertTrue(self.burst(4))
        self.assertEqual(self.idleDownTo(1), 1, Part.meshServiceInfo())
        before = Part.meshServiceInfo()
        for i in range(12):
            self.assertTrue(Part.meshShape(Part.makeCylinder(2, 3 + i), 0.1, 0.5, "worker"))
        info = Part.meshServiceInfo()
        self.assertEqual(info["Worker"], before["Worker"] + 12, info)
        self.assertEqual(info["Spawned"], before["Spawned"], (before, info))

    def testCallsSideBySideStillStartHelpers(self):
        """With the one running busy, a call side by side starts a helper at
        once, as before: no call waits for a busy one (sec 100)"""
        self.setting("Int", "ServiceWorkers", 4)
        self.setting("Int", "ServiceWorkersKept", 1)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertTrue(self.burst(4))
        self.assertEqual(self.idleDownTo(1), 1, Part.meshServiceInfo())
        before = Part.meshServiceInfo()
        self.assertTrue(self.burst(4))
        info = Part.meshServiceInfo()
        self.assertGreater(info["Spawned"], before["Spawned"], (before, info))

    @unittest.skipUnless(sys.platform.startswith("linux"), "counted by Linux's own figures")
    def testACallWakesOneHelpersThread(self):
        """With 12 helpers idle, a call one at a time wakes the thread of one,
        not of all: 41 switches a call with 20 idle, 3 now (sec 131)"""
        res = self.consoleRun(
            "import resource\n"
            "App.ensureCoreApplication()\n"
            "p = App.ParamGet('User parameter:BaseApp/Preferences/Workers')\n"
            "p.SetInt('ServiceWorkers', 12)\n"
            "p.SetInt('ServiceWorkersKept', 12)\n"
            "mesh = lambda r: Part.meshShape(Part.makeSphere(r), 0.01, 0.1, 'worker')\n"
            "for k in range(20):\n"
            "    ts = [threading.Thread(target=mesh, args=(20 + i,)) for i in range(16)]\n"
            "    [t.start() for t in ts]\n"
            "    [t.join() for t in ts]\n"
            "    if Part.meshServiceInfo()['Helpers'] == 12:\n"
            "        break\n"
            "before = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw\n"
            "done = [Part.meshShape(Part.makeBox(1, 1, 1 + i), 0.1, 0.5, 'worker')\n"
            "        for i in range(200)]\n"
            "after = resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw\n"
            "p.RemInt('ServiceWorkers')\n"
            "p.RemInt('ServiceWorkersKept')\n"
            "print('RESULT ' + json.dumps({'helpers': Part.meshServiceInfo()['Helpers'],\n"
            "    'done': sum(done), 'switches': (after - before) / 200.0}), flush=True)\n"
        )[0]
        self.assertEqual((res["helpers"], res["done"]), (12, 200), res)
        self.assertLess(res["switches"], 10, res)

    def testASettingReachesTheHelpersThatAreIdle(self):
        """How long an idle helper stands is taken up by those idle already,
        without a call: before, the next call woke them all and they took it
        up then (sec 131)"""
        self.setting("Int", "ServiceWorkers", 4)
        self.setting("Int", "ServiceWorkersKept", 1)
        self.setting("Float", "ServiceIdleSeconds", 600.0)
        # the first on this thread, which makes the Qt application
        self.assertTrue(Part.meshShape(Part.makeBox(1, 1, 1), 0.1, 0.5, "worker"))
        self.assertTrue(self.burst(4))
        self.assertGreater(Part.meshServiceInfo()["Helpers"], 1)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertEqual(self.idleDownTo(1, 20), 1, Part.meshServiceInfo())

    def testACallIsAnsweredAsItsHelperEndsIdle(self):
        """A call that comes as the idle helpers end is taken by a thread
        whose helper is started again; none is left without one (sec 131)"""
        res = self.consoleRun(
            "import random, time\n"
            "App.ensureCoreApplication()\n"
            "p = App.ParamGet('User parameter:BaseApp/Preferences/Workers')\n"
            "p.SetInt('ServiceWorkersKept', 0)\n"
            "p.SetFloat('ServiceIdleSeconds', 0.02)\n"
            "done = []\n"
            "def go(n):\n"
            "    pick = random.Random(n)\n"
            "    for i in range(12):\n"
            "        time.sleep(pick.random() * 0.08)\n"
            "        box = Part.makeBox(1, n + 1, i + 1)\n"
            "        done.append(Part.meshShape(box, 0.1, 0.5, 'worker'))\n"
            "ts = [threading.Thread(target=go, args=(n,), daemon=True) for n in range(5)]\n"
            "[t.start() for t in ts]\n"
            # one time for all of them, and a long one: a helper's start takes
            # seconds on a busy machine, and 25 or more are started here. A
            # call that nobody takes never ends.
            "until = time.monotonic() + 240\n"
            "[t.join(max(0, until - time.monotonic())) for t in ts]\n"
            "hung = sum(t.is_alive() for t in ts)\n"
            "print('RESULT ' + json.dumps({'done': sum(done), 'hung': hung,\n"
            "    'ended': Part.meshServiceInfo()['IdleEnded']}), flush=True)\n"
            "p.RemInt('ServiceWorkersKept')\n"
            "p.RemFloat('ServiceIdleSeconds')\n",
            timeout=400,
        )[0]
        self.assertEqual((res["done"], res["hung"]), (60, 0), res)
        self.assertGreater(res["ended"], 0, res)

    def consoleRun(self, body, env=None, timeout=300):
        """`body` run by a console process of its own, after a prelude that
        defines state() -- where the Qt application is -- and info() -- the
        mesh service's counts; returns what it printed as RESULT, and all it
        printed. Its own process: one this suite already holds an
        application in answers nothing about a first call. `env`: variables
        added to its environment; past `timeout` seconds it is ended and the
        test fails saying so."""
        import json
        import os
        import subprocess
        import sys
        import tempfile

        ext = ".exe" if sys.platform == "win32" else ""
        base = os.path.splitext(os.path.basename(sys.executable))[0]
        names = [base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"]
        tried = [os.path.join(App.getHomePath(), "bin", n + ext) for n in names]
        exe = next((p for p in tried if os.path.isfile(p)), None)
        self.assertIsNotNone(exe, "no console program at %s" % tried)
        prelude = (
            "import json, threading\n"
            "import FreeCAD as App\n"
            "import Part\n"
            "from PySide import QtCore\n"
            "def state():\n"
            "    app = QtCore.QCoreApplication.instance()\n"
            "    if app is None:\n"
            "        return {'app': False}\n"
            "    d = QtCore.QAbstractEventDispatcher.instance(app.thread())\n"
            "    return {'app': True, 'main': app.thread() == QtCore.QThread.currentThread(),\n"
            "            'alive': d is not None}\n"
            "def info():\n"
            "    i = Part.meshServiceInfo()\n"
            "    return {k: i[k] for k in ('Here', 'Worker', 'FellBack')}\n"
            "def onAThread(f):\n"
            "    out = []\n"
            "    t = threading.Thread(target=lambda: out.append(f()))\n"
            "    t.start()\n"
            "    t.join(120)\n"
            "    return out\n"
            "def mesh():\n"
            "    return Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, 'worker')\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "console_run.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(prelude + body)
            try:
                run = subprocess.run(
                    [exe, path],
                    capture_output=True,
                    text=True,
                    errors="replace",
                    timeout=timeout,
                    env=dict(os.environ, **(env or {})),
                )
            except subprocess.TimeoutExpired as e:
                def text(b):
                    return b.decode(errors="replace") if isinstance(b, bytes) else (b or "")

                self.fail("the console process hung: no end within %d s; it printed: %s"
                          % (timeout, (text(e.stdout) + text(e.stderr))[-2000:]))
        out = run.stdout + run.stderr
        line = next((l for l in out.splitlines() if l.startswith("RESULT ")), None)
        self.assertIsNotNone(line, out[-2000:])
        return json.loads(line[len("RESULT ") :]), out

    def testAConsolesFirstCallFromAThreadMakesNoApplicationThere(self):
        """A console process's first helper call made on a thread of its
        own: no Qt application is made on that thread -- made there, it was
        the thread's, and when the thread ended its event dispatcher went
        with it: every timer after warned "current thread's event dispatcher
        has already been destroyed" and never fired (register 318). The call
        is met all the same, meshed here, and says how to have helpers."""
        res, out = self.consoleRun(
            "before = info()\n"
            "met = onAThread(mesh)\n"
            "after = info()\n"
            "print('RESULT ' + json.dumps({'met': met, 'state': state(),\n"
            "      'fellBack': after['FellBack'] - before['FellBack']}), flush=True)\n"
        )
        self.assertEqual(res["met"], [True], res)
        state = res["state"]
        if state["app"]:
            self.assertTrue(state["main"], "the application is the call thread's: %s" % res)
            self.assertTrue(state["alive"], "the application's dispatcher is gone: %s" % res)
        self.assertFalse(state["app"], "an application was made off the main thread: %s" % res)
        self.assertEqual(res["fellBack"], 1, res)
        self.assertIn("FreeCAD.ensureCoreApplication()", out)
        self.assertNotIn("event dispatcher has already been destroyed", out)

    def testAConsoleThatEnsuresItsApplicationFirstHasHelpersOnAThread(self):
        """The remedy the message names: FreeCAD.ensureCoreApplication() on
        the main thread first, and a helper call from a thread is a helper's,
        the application the main thread's (register 318)."""
        res, out = self.consoleRun(
            "made = App.ensureCoreApplication()\n"
            "before = info()\n"
            "met = onAThread(mesh)\n"
            "after = info()\n"
            "print('RESULT ' + json.dumps({'made': made, 'met': met, 'state': state(),\n"
            "      'worker': after['Worker'] - before['Worker']}), flush=True)\n"
        )
        self.assertTrue(res["made"], res)
        self.assertEqual(res["met"], [True], res)
        self.assertEqual(res["state"], {"app": True, "main": True, "alive": True}, res)
        self.assertEqual(res["worker"], 1, res)
        self.assertNotIn("event dispatcher has already been destroyed", out)

    def testAnOwnersLinesAreHeardOnTheMainThreadInOrder(self):
        """What a helper's owner thread says while the call that started it
        waits reaches a Python console observer on the main thread, each line
        once, the owner's in the order said and before the caller's said
        after them. The observer was called on the owner thread, taking the
        GIL there; where the waiting call held the GIL -- a recompute meshing
        its views -- the two waited for each other for good (register 839;
        on Linux an XDG_RUNTIME_DIR Qt cannot make was enough to have the
        owner warn; the hang itself is GuiServiceOwnerWarningNoHang's: this
        call, Part.meshShape, lets the GIL go while it waits).
        FC_SERVICE_TEST_OWNER_WARNING has the owner warn, and the caller once
        its call is met."""
        res, out = self.consoleRun(
            "App.ensureCoreApplication()\n"
            "main = threading.get_ident()\n"
            "heard = []\n"
            "def observer(notifier, msg, level):\n"
            "    if 'ServiceWorkers test hook' in msg:\n"
            "        heard.append([msg.strip(), level, threading.get_ident() == main])\n"
            "App.Console.AttachObserver(observer)\n"
            "met = mesh()\n"
            "App.Console.DetachObserver(observer)\n"
            "print('RESULT ' + json.dumps({'met': met, 'heard': heard}), flush=True)\n",
            env={"FC_SERVICE_TEST_OWNER_WARNING": "1"},
            timeout=60,
        )
        self.assertTrue(res["met"], res)
        self.assertEqual(
            res["heard"],
            [
                ["ServiceWorkers test hook: the owner's warning 1 of 2", "Warning", True],
                ["ServiceWorkers test hook: the owner's warning 2 of 2", "Warning", True],
                ["ServiceWorkers test hook: the caller's warning, its call met", "Warning", True],
            ],
            out[-2000:],
        )

    def testASuiteRunsWithTheApplicationOnTheMainThread(self):
        """A test run (-t) has the Qt application from the start, the main
        thread's: no test's helper call from a thread decides where it is
        (register 318). The GUI's is the GUI's own."""
        from PySide import QtCore

        app = QtCore.QCoreApplication.instance()
        self.assertIsNotNone(app)
        self.assertEqual(app.thread(), QtCore.QThread.currentThread())
        self.assertTrue(App.ensureCoreApplication())
        self.assertIs(QtCore.QCoreApplication.instance(), app)

    def testACallIsMetWhenTheFreeHelperDiedIdle(self):
        """The helper that is running and free has died while idle: it still
        counts as running, its thread takes the call and starts it again --
        the call is met (sec 100)"""
        import os
        import signal
        import time

        self.setting("Int", "ServiceWorkers", 4)
        self.setting("Int", "ServiceWorkersKept", 1)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertTrue(self.burst(4))
        self.assertEqual(self.idleDownTo(1), 1, Part.meshServiceInfo())
        pids = list(Part.meshServiceInfo()["Pids"])
        self.assertEqual(len(pids), 1, pids)
        os.kill(pids[0], signal.SIGTERM)
        time.sleep(0.5)
        shape = Part.makeCylinder(2, 5)
        self.assertTrue(Part.meshShape(shape, 0.1, 0.5, "worker"))
        self.assertFalse(Part.meshDigest(shape).startswith("faces 0 "))

    def testCallsAsHelpersEndIdleAreAllMet(self):
        """Calls spaced at the idle time, each meeting a helper as it ends
        idle or just after: every one is met (sec 100)"""
        import time

        self.setting("Int", "ServiceWorkers", 3)
        self.setting("Int", "ServiceWorkersKept", 0)
        self.setting("Float", "ServiceIdleSeconds", 0.2)
        self.assertTrue(Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, "worker"))
        for i in range(15):
            time.sleep(0.15 + 0.01 * i)
            self.assertTrue(Part.meshShape(Part.makeCylinder(1, 2 + i), 0.1, 0.5, "worker"))

    def testAMessageTooBigForAHelperIsMeshedHere(self):
        """A request, or a helper's reply, past what a message carries is
        not sent: the call ends saying why, the shape is meshed here, and
        the helper goes on (docs/WorkerProcess.md secs 77, 80). The size is
        lowered by the test's seam, FC_WORKER_MESSAGE_MOST, which a helper
        reads from its environment: so the helpers standing end first, and
        the one the call starts has it"""
        import os
        import time

        self.setting("Int", "ServiceWorkersKept", 0)
        self.setting("Float", "ServiceIdleSeconds", 0.3)

        def most(n):
            # a call under these settings first: a helper left idle before
            # them ends by the settings it went idle under
            os.environ.pop("FC_WORKER_MESSAGE_MOST", None)
            self.assertTrue(Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, "worker"))
            os.environ["FC_WORKER_MESSAGE_MOST"] = str(n)
            end = time.time() + 20
            while Part.meshServiceInfo()["Helpers"] and time.time() < end:
                time.sleep(0.05)
            self.assertEqual(Part.meshServiceInfo()["Helpers"], 0)

        self.addCleanup(os.environ.pop, "FC_WORKER_MESSAGE_MOST", None)

        def meshed(shape, deflection):
            here = shape.copy()
            there = shape.copy()
            self.assertTrue(Part.meshShape(here, deflection, 0.5, "here"))
            self.assertTrue(Part.meshShape(there, deflection, 0.5, "worker"))
            return Part.meshDigest(here), Part.meshDigest(there)

        # the request: a box's is some 4.5 KB
        most(2000)
        before = Part.meshServiceInfo()
        here, there = meshed(Part.makeBox(10, 20, 30), 0.1)
        info = Part.meshServiceInfo()
        self.assertEqual(here, there)
        self.assertEqual(info["FellBack"], before["FellBack"] + 1, info)
        self.assertEqual(info["Died"], before["Died"], info)
        self.assertEqual(info["Worker"], before["Worker"], info)
        # the reply: a fine sphere's is some 220 KB, its request 1 KB
        most(64 * 1024)
        before = Part.meshServiceInfo()
        here, there = meshed(Part.makeSphere(7), 0.01)
        info = Part.meshServiceInfo()
        self.assertEqual(here, there)
        self.assertEqual(info["FellBack"], before["FellBack"] + 1, info)
        self.assertEqual(info["Died"], before["Died"], info)
        self.assertEqual(info["Spawned"], before["Spawned"] + 1, info)
        # the helper that refused it meshes the next
        pids = info["Pids"]
        shape = Part.makeBox(1, 2, 3)
        self.assertTrue(Part.meshShape(shape, 0.1, 0.5, "worker"))
        after = Part.meshServiceInfo()
        self.assertEqual(after["Worker"], info["Worker"] + 1, after)
        self.assertEqual(after["Spawned"], info["Spawned"], after)
        self.assertEqual(after["Pids"], pids)

    # An export and a mesh made of a shape are of the shape alone, whatever
    # meshes it had before (register 1218, sec 128)
    ROUND = {"ball": lambda: Part.makeSphere(10),
             "block": lambda: (lambda b: b.makeFillet(3, b.Edges))(Part.makeBox(30, 20, 10))}

    def exportWays(self):
        """What gives a file or a mesh of a shape, each at 0.05 mm: its
        facets, as text"""
        import Mesh
        import MeshPart

        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        doc = App.newDocument("SameExport")
        self.addCleanup(App.closeDocument, doc.Name)

        def written(write, ext):
            path = os.path.join(folder, "x." + ext)
            write(path)
            return Mesh.Mesh(path)

        def export(shape, ext):
            o = doc.addObject("Part::Feature", "F")
            o.Shape = shape
            return written(lambda path: Mesh.export([o], path, tolerance=0.05), ext)

        return {
            "Mesh.export stl": lambda s: export(s, "stl"),
            "Mesh.export obj": lambda s: export(s, "obj"),
            "exportStl": lambda s: written(lambda path: s.exportStl(path, 0.05), "stl"),
            "MeshPart": lambda s: MeshPart.meshFromShape(
                Shape=s, LinearDeflection=0.05, AngularDeflection=0.1),
        }

    @staticmethod
    def facets(mesh):
        return [f.Points for f in mesh.Facets]

    def testAnExportIsTheSameWhateverWasMeshedBefore(self):
        """The mesh a view, or an earlier export, left on the shape is not the
        export's: the same triangles as of a shape never meshed. Nor does an
        export change what the shape holds"""
        before = {"a view's": (0.05, 0.2), "a finer view's": (0.02, 0.08),
                  "a finer export's": (0.01, 0.055)}
        for helpers in (True, False):
            self.params.SetBool("MeshInWorker", helpers)
            ways = self.exportWays()
            for shape, make in self.ROUND.items():
                for way, made in ways.items():
                    want = self.facets(made(make()))
                    self.assertGreater(len(want), 1000)
                    for left, (deflection, angle) in before.items():
                        with self.subTest(helpers=helpers, shape=shape, way=way, before=left):
                            s = make()
                            self.assertTrue(Part.meshShape(s, deflection, angle, "here"))
                            had = Part.meshDigest(s)
                            got = self.facets(made(s))
                            self.assertEqual(len(got), len(want))
                            self.assertEqual(got, want)
                            self.assertEqual(Part.meshDigest(s), had, "the shape's own mesh")

    def testAnExportLeavesNoMeshOnTheShape(self):
        """A fine export's triangles went into the document, and into what the
        view showed next"""
        for way, made in self.exportWays().items():
            with self.subTest(way=way):
                s = Part.makeSphere(10)
                had = Part.meshDigest(s)
                made(s)
                self.assertEqual(Part.meshDigest(s), had)

    def testAnExportIsWithinItsDeviation(self):
        """Of a view's mesh kept, a ball's triangles were 0.08 mm off its
        surface where 0.05 was asked for"""
        for way, made in self.exportWays().items():
            with self.subTest(way=way):
                s = Part.makeSphere(10)
                self.assertTrue(Part.meshShape(s, 0.05, 0.2, "here"))
                off = max(10 - (App.Vector(*a) + App.Vector(*b) + App.Vector(*c)).Length / 3
                          for a, b, c in self.facets(made(s)))
                self.assertLess(off, 0.05)

    def testTwoLinksToOnePartAreMeshedOnce(self):
        import Mesh

        self.params.SetBool("MeshInWorker", True)
        doc = App.newDocument("TwoLinks")
        self.addCleanup(App.closeDocument, doc.Name)
        part = doc.addObject("Part::Feature", "Part")
        part.Shape = Part.makeSphere(10)
        links = []
        for i in range(2):
            link = doc.addObject("App::Link", "Link")
            link.LinkedObject = part
            link.Placement.Base = App.Vector(30 * i, 0, 0)
            links.append(link)
        doc.recompute()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "x.stl")
        before = Part.meshServiceInfo()["Worker"]
        Mesh.export(links, path, tolerance=0.05)
        self.assertEqual(Part.meshServiceInfo()["Worker"], before + 1)
        made = Mesh.Mesh(path)
        self.assertEqual(made.countComponents(), 2)
        self.assertAlmostEqual(made.BoundBox.XLength, 50, 1)

    def testTheGroupsOfFacesAreTheShapesFaces(self):
        """Segments and group colors of a mesh go by the shape's faces, in
        their order"""
        import MeshPart

        shape = self.ROUND["block"]()
        shape.Placement = App.Placement(App.Vector(5, 6, 7), App.Rotation(10, 20, 30))
        self.assertTrue(Part.meshShape(shape, 0.5, 0.3, "here"))
        asked = {"Shape": shape, "LinearDeflection": 0.05, "AngularDeflection": 0.1}
        mesh = MeshPart.meshFromShape(Segments=True, **asked)
        faces = shape.Faces
        self.assertEqual(mesh.countSegments(), len(faces))

        def ofFace(segment, face):
            facet = mesh.Facets[segment[len(segment) // 2]]
            corners = [Part.Vertex(App.Vector(*p)) for p in facet.Points]
            self.assertLess(max(c.distToShape(face)[0] for c in corners), 1e-4)

        for i, face in enumerate(faces):
            with self.subTest(face=i + 1):
                ofFace(mesh.getSegment(i), face)
        colors = [(1.0, 0.0, 0.0) if i == 3 else (0.0, 0.0, 1.0) for i in range(len(faces))]
        mesh = MeshPart.meshFromShape(GroupColors=colors, **asked)
        self.assertEqual(mesh.countSegments(), 2)
        one = min((mesh.getSegment(i) for i in range(2)), key=len)
        ofFace(one, faces[3])

    def testAHelpersMeetingSocketGoesOnceItIsMet(self):
        # The socket a helper is met at is a file in the sockets' own folder
        # on macOS and Linux (docs/WorkerProcess.md sec 89; a named pipe on
        # Windows, nothing to find). It goes as soon as the helper is met and
        # known, so a crash or a kill later leaves none -- and the connection
        # made through it outlives it: every call below is answered over a
        # connection whose server has closed.
        import glob
        import os

        folder, why = App._socketDirectory()
        if os.name != "nt":
            self.assertTrue(folder, why)
        mine = os.path.join(folder, "thundereal-service-%d-*" % os.getpid())
        self.assertTrue(Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, "worker"))
        met = Part.meshServiceInfo()
        self.assertGreaterEqual(met["Helpers"], 1, met)
        self.assertEqual(glob.glob(mine), [], met)
        for i in range(4):
            self.assertTrue(Part.meshShape(Part.makeCylinder(2, 3 + i), 0.1, 0.5, "worker"))
        after = Part.meshServiceInfo()
        self.assertEqual(after["Worker"], met["Worker"] + 4, after)
        self.assertEqual(after["Died"], met["Died"], after)
        # the helpers that answered the first call are still the ones running
        self.assertTrue(set(met["Pids"]) <= set(after["Pids"]), (met["Pids"], after["Pids"]))
        self.assertEqual(glob.glob(mine), [], after)
