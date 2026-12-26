# SPDX-License-Identifier: LGPL-2.1-or-later
"""Meshes made by a helper process (docs/WorkerProcess.md sec 65).

A shape meshed by a helper holds, bit for bit, the mesh the same mesher
leaves on it here: the faces' triangulations and the polygons of their
edges at every place a face is met, and the polygon of an edge on no face.
A helper that dies over a shape costs only itself: the shape is left
unmeshed, is not sent again, and the next shape is meshed by a new one.
"""

import os
import unittest

import FreeCAD as App
import Part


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

    def meshAndKillIt(self, shape, deflection, angle):
        """Mesh `shape` in the one helper there is, killed with SIGKILL as it
        makes it, as the system does when memory runs out; the answer"""
        import os
        import signal
        import threading
        import time

        self.setting("Int", "ServiceWorkersKept", 1)
        self.setting("Float", "ServiceIdleSeconds", 0.3)
        self.assertTrue(Part.meshShape(Part.makeBox(1, 1, 1), 0.1, 0.5, "worker"))
        self.assertEqual(self.idleDownTo(1), 1, Part.meshServiceInfo())
        pid = Part.meshServiceInfo()["Pids"][0]
        # stopped first: it is in the call for certain when it is killed
        os.kill(pid, signal.SIGSTOP)
        answers = []
        thread = threading.Thread(
            target=lambda: answers.append(Part.meshShape(shape, deflection, angle, "worker"))
        )
        thread.start()
        time.sleep(0.5)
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
        shape = Part.makeSphere(10)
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
        shape = Part.makeSphere(11)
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
        RESULT. After the prelude: a plate(holes), and peak(f), which gives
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
        return self.consoleRun(lines + body + end, env, timeout)[0]

    def testAMeshThatTakesTheFreeMemoryIsEnded(self):
        """A mesh that would go under the floor is ended with its helper: the
        helpers never held more than was free over it, and little more for the
        time it takes to see it. A coarser mesh of the shape is made; the same
        ask is refused at once, until there is half as much room again"""
        res = self.withRoom(
            "s = Part.makeSphere(10)\n"
            "ask = lambda: Part.meshShape(s, 0.0005, 0.1, 'worker')\n"
            "fine, most = peak(ask)\n"
            "none = triangles(s)\n"
            "coarse = Part.meshShape(s, 0.5, 0.5, 'worker')\n"
            "few = triangles(s)\n"
            "sent = Part.meshServiceInfo()['Sent']\n"
            "again = ask()\n"
            "info = Part.meshServiceInfo()\n"
            "os.environ['FC_TEST_HELPER_ROOM_MB'] = '3000'\n"
            "later = ask()\n"
            "print('RESULT ' + json.dumps({'fine': fine, 'most': most, 'none': none,\n"
            "    'coarse': coarse, 'few': few, 'again': again, 'later': later,\n"
            "    'sent': info['Sent'] - sent, 'many': triangles(s), 'here': info['Here'],\n"
            "    'died': info['Died'], 'ended': info.get('MemoryEnded')}), flush=True)\n",
            room=800,
        )
        self.assertFalse(res["fine"], res)
        # 288 MB over the floor; whole, it is some 750
        self.assertLess(res["most"], 560, res)
        self.assertEqual((res["none"], res["here"], res["died"]), (0, 0, 0), res)
        self.assertTrue(res["coarse"], res)
        self.assertGreater(res["few"], 0, res)
        self.assertFalse(res["again"], res)
        self.assertEqual(res["sent"], 0, res)
        self.assertEqual(res["ended"], 1, res)
        self.assertTrue(res["later"], res)
        self.assertGreater(res["many"], 100 * res["few"], res)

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

    def testTheApplicationsThreadDoesNotWaitForRoom(self):
        """A call from the main thread is not held for room: the window would
        stand for as long as another's mesh takes"""
        res = self.withRoom(
            "a, b = plate(194), plate(194)\n"
            "t = threading.Thread(target=lambda: Part.meshShape(a, 0.05, 0.1, 'worker'))\n"
            "t.start()\n"
            "time.sleep(1.5)\n"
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
            "fine, most = peak(lambda: Part.meshShape(s, 0.0005, 0.1, 'worker'))\n"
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
            "    'its': count(s), 'fresh': count(fresh)}), flush=True)\n",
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
