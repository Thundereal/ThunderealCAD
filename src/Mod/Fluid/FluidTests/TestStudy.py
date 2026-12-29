# SPDX-License-Identifier: LGPL-2.1-or-later

# The fluid workbench's frame (docs/FluidSimulation.md sec 12, S1): the study,
# the model a backend is given, the run and its kept results, on the backend
# of test data -- every particle in free fall, so each frame has a closed form.

import array
import os
import platform
import shutil
import tempfile
import time
import unittest

import FreeCAD as App
import Part

import FluidApp
import FluidPlayback

G = 9.80665  # m/s^2


def box(doc, name, size, at):
    obj = doc.addObject("Part::Box", name)
    obj.Length, obj.Width, obj.Height = size
    obj.Placement.Base = App.Vector(*at)
    return obj


def pointsOf(frame):
    values = array.array("f")
    values.frombytes(frame["Points"])
    return [tuple(values[i : i + 3]) for i in range(0, len(values), 3)]


class FluidCase(unittest.TestCase):
    """A tank floor 400 x 200 at z 0 and a block of water 100 x 100 x 200
    standing 300 above it, at a resolution of 20 mm."""

    def setUp(self):
        self.doc = App.newDocument("FluidTest")
        self.floor = box(self.doc, "Floor", (400, 200, 10), (0, 0, -10))
        self.water = box(self.doc, "Water", (100, 100, 200), (0, 50, 300))
        self.study = self.doc.addObject("Fluid::Study", "Study")
        self.study.Walls = [self.floor]
        self.fluid = self.doc.addObject("Fluid::InitialFluid", "Fluid")
        self.fluid.Volume = self.water
        self.height = self.doc.addObject("Fluid::Monitor", "Height")
        self.height.Point = App.Vector(50, 100, 0)
        self.pressure = self.doc.addObject("Fluid::Monitor", "Pressure")
        self.pressure.Kind = "Pressure"
        self.pressure.Point = App.Vector(50, 100, 0)
        self.study.Group = [self.fluid, self.height, self.pressure]
        self.study.Resolution = 20
        self.study.TimeEnd = 0.4
        self.study.OutputInterval = 0.05
        self.study.Backend = "FreeFall"
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)


class TestBackends(unittest.TestCase):
    def test_openfoam_is_listed_first(self):
        backends = FluidApp.getBackends()
        self.assertEqual(backends[0]["Name"], "OpenFOAM")
        foam = backends[0]
        self.assertFalse(foam["TestData"])
        self.assertFalse(foam["InProcess"])
        self.assertEqual(foam["Results"], "Surface")
        self.assertTrue(foam["FreeSurface"])
        if foam["Available"]:
            self.assertTrue(foam["Version"])
        elif platform.system() == "Darwin":
            # no OpenFOAM on macOS this release: nothing is looked for, and
            # the reason says so (OpenFoamBackend.cpp, search(); sec 14.58)
            self.assertIn("not supported on macOS in this release", foam["Reason"])
        else:
            # it says where it looked; on Windows that is ESI's install folder
            # (OpenFoamBackend.cpp, search())
            self.assertIn("OpenFoamPath", foam["Reason"])
            if platform.system() == "Windows":
                self.assertIn("Keysight\\OpenFOAM", foam["Reason"])
                self.assertIn("Keysight-OpenCFD", foam["Reason"])

    @staticmethod
    def pretended(folder, along, across):
        """A folder that passes for an OpenFOAM: its simpleFoam writes what a
        duct's flow lost, one figure for a duct along x and one for the rest."""
        os.makedirs(os.path.join(folder, "bin"))
        os.makedirs(os.path.join(folder, "etc"))
        with open(os.path.join(folder, "etc", "bashrc"), "w") as out:
            out.write('export PATH="%s/bin:$PATH"\n' % folder)
        solver = (
            "#!/bin/bash\n"
            "mkdir -p postProcessing/pressure/0\n"
            "if grep -q 'probeLocations ((0.04 0 0)' system/controlDict; "
            "then loss=%r; else loss=%r; fi\n"
            "printf '# Time 0 1\\n1 %%s 0\\n' \"$loss\" > postProcessing/pressure/0/p\n"
        ) % (along, across)
        for name, text in (("blockMesh", "#!/bin/bash\nexit 0\n"), ("simpleFoam", solver)):
            path = os.path.join(folder, "bin", name)
            with open(path, "w") as out:
                out.write(text)
            os.chmod(path, 0o755)

    @unittest.skipIf(
        os.name == "nt",
        "the stand-in OpenFOAMs are bash scripts in a temporary folder; on Windows the "
        "backend runs a folder's OpenFOAM only by the MSYS2 bash of ESI's build above it",
    )
    def test_an_openfoam_is_put_to_the_duct(self):
        folder = tempfile.mkdtemp()
        try:
            wrong = os.path.join(folder, "wrong")
            self.pretended(wrong, 0.1695, 0.1371)
            fault = FluidApp.checkOpenFoam(wrong)
            self.assertIn("computes viscous flow wrongly", fault)
            self.assertIn("23.6% more pressure laid along x", fault)
            right = os.path.join(folder, "right")
            self.pretended(right, 0.13707, 0.13712)
            self.assertEqual(FluidApp.checkOpenFoam(right), "")
            # what could not be run is not refused, and nothing is nothing
            broken = os.path.join(folder, "broken")
            self.pretended(broken, 0.0, 0.0)
            self.assertEqual(FluidApp.checkOpenFoam(broken), "")
            self.assertEqual(FluidApp.checkOpenFoam(os.path.join(folder, "none")), "")
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_a_faulty_openfoam_is_not_used(self):
        named = os.environ.get("FLUID_OPENFOAM_PATH")
        if not named or FluidApp.checkOpenFoam(named) == "":
            self.skipTest("no OpenFOAM with the fault is named on this machine")
        foam = {b["Name"]: b for b in FluidApp.getBackends()}["OpenFOAM"]
        if platform.system() == "Darwin":
            # the search looks at nothing on macOS (sec 14.58)
            self.assertFalse(foam["Available"])
            self.assertIn("not supported on macOS in this release", foam["Reason"])
            return
        if foam["Available"]:
            # another one was found, and that one is right
            return
        self.assertIn("is not used", foam["Reason"])
        self.assertIn("computes viscous flow wrongly", foam["Reason"])
        self.assertIn(named, foam["Reason"])

    @staticmethod
    def builtForMsMpi(folder, imports=True):
        """A folder laid out as ESI's Windows OpenFOAM, files only: its
        etc/bashrc and, in platforms/<type>/bin, a libPstream.dll and the
        libPstream.dll-dummy shipped beside it (sec 14.59)."""
        os.makedirs(os.path.join(folder, "etc"))
        with open(os.path.join(folder, "etc", "bashrc"), "w") as out:
            out.write("export FOAM_API=2606\n")
        bin = os.path.join(folder, "platforms", "win64MingwDPInt32Opt", "bin")
        os.makedirs(bin)
        with open(os.path.join(bin, "libPstream.dll"), "wb") as out:
            out.write(b"MZ" + (b"msmpi.dll\0" if imports else b"") + b"x" * 200)
        with open(os.path.join(bin, "libPstream.dll-dummy"), "wb") as out:
            out.write(b"MZ" + b"y" * 40)
        return bin

    @staticmethod
    def msMpiAbsent(case):
        """Microsoft MPI absent for the rest of `case`: a state the test
        makes, not one it hopes the box is in. The check looks for msmpi.dll
        beside the programs and in SystemRoot and its System32
        (OpenFoamBackend.cpp, mpiMissingAt()), so SystemRoot names an empty
        folder of the test's until the case ends -- a box with Microsoft MPI
        installed is refused the same as one without. The backends are
        searched again after, with the real SystemRoot. Returns the faked
        System32, for a test to put Microsoft MPI there itself."""
        root = tempfile.mkdtemp()
        system = os.path.join(root, "System32")
        os.makedirs(system)
        old = os.environ.get("SystemRoot")

        def restore():
            if old is None:
                os.environ.pop("SystemRoot", None)
            else:
                os.environ["SystemRoot"] = old
            shutil.rmtree(root, ignore_errors=True)

        # cleanups run last-in first-out: the search runs after the restore
        case.addCleanup(FluidApp.refreshBackends)
        case.addCleanup(restore)
        os.environ["SystemRoot"] = root
        return system

    def test_an_openfoam_built_for_ms_mpi_is_refused(self):
        """Without Microsoft MPI the as-shipped Windows build's programs do
        not start (measured on Windows, sec 14.59): it is refused, with the
        two ways out and the folder named. Files only: nothing is run."""
        system = self.msMpiAbsent(self)
        folder = tempfile.mkdtemp()
        try:
            bin = self.builtForMsMpi(os.path.join(folder, "foam"))
            why = FluidApp.checkOpenFoam(os.path.join(folder, "foam"))
            self.assertIn("built for Microsoft MPI", why)
            self.assertIn("the stand-in library that OpenFOAM ships beside it", why)
            self.assertIn("administrator", why)
            self.assertIn("libPstream.dll-dummy", why)
            self.assertIn(bin, why)
            # so is the same folder found by the search -- except on macOS,
            # where the search looks at nothing (OpenFoamBackend.cpp, search();
            # sec 14.58) and says why whatever is named
            named = os.environ.get("FLUID_OPENFOAM_PATH")
            os.environ["FLUID_OPENFOAM_PATH"] = os.path.join(folder, "foam")
            try:
                FluidApp.refreshBackends()
                foam = {b["Name"]: b for b in FluidApp.getBackends()}["OpenFOAM"]
                if platform.system() == "Darwin":
                    self.assertFalse(foam["Available"])
                    self.assertIn("not supported on macOS in this release", foam["Reason"])
                    self.assertNotIn("Microsoft MPI", foam["Reason"])
                elif not foam["Available"]:
                    self.assertIn("built for Microsoft MPI", foam["Reason"])
                    # the preference is offered for another install, not this one
                    self.assertIn(
                        "If another OpenFOAM is installed elsewhere, set the preference",
                        foam["Reason"],
                    )
            finally:
                if named is None:
                    del os.environ["FLUID_OPENFOAM_PATH"]
                else:
                    os.environ["FLUID_OPENFOAM_PATH"] = named
                FluidApp.refreshBackends()
            # Microsoft MPI installed, in the system folder: not refused for it
            installed = os.path.join(system, "msmpi.dll")
            with open(installed, "wb") as out:
                out.write(b"MZ")
            where = os.path.join(folder, "foam")
            self.assertNotIn("Microsoft MPI", FluidApp.checkOpenFoam(where))
            os.remove(installed)
            self.assertIn("built for Microsoft MPI", FluidApp.checkOpenFoam(where))
            # Microsoft MPI beside the programs: not refused for it
            with open(os.path.join(bin, "msmpi.dll"), "wb") as out:
                out.write(b"MZ")
            self.assertNotIn("Microsoft MPI", FluidApp.checkOpenFoam(os.path.join(folder, "foam")))
            # the stand-in copied over it: not refused for it either
            other = os.path.join(folder, "copied")
            bin = self.builtForMsMpi(other)
            shutil.copyfile(
                os.path.join(bin, "libPstream.dll-dummy"), os.path.join(bin, "libPstream.dll")
            )
            self.assertNotIn("Microsoft MPI", FluidApp.checkOpenFoam(other))
            # a library that does not ask for msmpi.dll is not taken for one
            self.builtForMsMpi(os.path.join(folder, "plain"), imports=False)
            self.assertNotIn("Microsoft MPI", FluidApp.checkOpenFoam(os.path.join(folder, "plain")))
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @unittest.skipIf(
        os.name == "nt",
        "the stand-in OpenFOAMs are bash scripts in a temporary folder; on Windows the "
        "backend runs a folder's OpenFOAM only by the MSYS2 bash of ESI's build above it",
    )
    def test_programs_that_do_not_load_are_refused(self):
        """A program that cannot be loaded is a refusal, not 'nothing seen':
        the check does not pass an install none of whose programs start."""
        folder = tempfile.mkdtemp()
        try:
            broken = os.path.join(folder, "broken")
            self.pretended(broken, 0.1, 0.1)
            with open(os.path.join(broken, "bin", "blockMesh"), "w") as out:
                out.write(
                    "#!/bin/bash\n"
                    "echo 'blockMesh: error while loading shared libraries: libfoo.so: "
                    "cannot open shared object file: No such file or directory' >&2\n"
                    "exit 127\n"
                )
            why = FluidApp.checkOpenFoam(broken)
            self.assertIn("do not start", why)
            self.assertIn("error while loading shared libraries: libfoo.so", why)
            # a program that is missing is still 'could not be run', not refused
            os.remove(os.path.join(broken, "bin", "blockMesh"))
            self.assertEqual(FluidApp.checkOpenFoam(broken), "")
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_free_fall_is_listed_as_test_data(self):
        backends = {b["Name"]: b for b in FluidApp.getBackends()}
        self.assertIn("FreeFall", backends)
        free = backends["FreeFall"]
        self.assertTrue(free["TestData"])
        self.assertTrue(free["Available"])
        self.assertEqual(free["Results"], "Particles")
        self.assertTrue(free["Repeatable"])


class TestStudy(FluidCase):
    def test_model_in_si(self):
        model = self.study.buildModel()
        self.assertEqual(model["Walls"], 1)
        self.assertEqual(model["Fluids"], 1)
        self.assertEqual(model["Monitors"], 2)
        # two boxes, twelve triangles each
        self.assertEqual(model["Triangles"], 24)
        self.assertAlmostEqual(model["Resolution"], 0.02, places=12)
        for got, want in zip(model["SpaceMin"], (0.0, 0.0, -0.01)):
            self.assertAlmostEqual(got, want, places=12)
        for got, want in zip(model["SpaceMax"], (0.4, 0.2, 0.5)):
            self.assertAlmostEqual(got, want, places=12)
        self.assertAlmostEqual(model["Gravity"][2], -G, places=9)
        self.assertAlmostEqual(model["TimeEnd"], 0.4, places=12)
        # the run ends at its end unless a longest time is given (sec 14.26)
        self.assertEqual(model["TimeMost"], 0.0)
        signature = model["Signature"]
        self.study.TimeMost = 1.5
        model = self.study.buildModel()
        self.assertAlmostEqual(model["TimeMost"], 1.5, places=12)
        self.assertNotEqual(model["Signature"], signature)
        self.study.TimeMost = 0.0
        model = self.study.buildModel()

    def test_resolution_left_to_the_study(self):
        self.study.Resolution = 0
        # a twentieth of the water's smallest side, 100 mm
        self.assertAlmostEqual(self.study.buildModel()["Resolution"], 0.005, places=12)

    def test_wall_follows_its_placement(self):
        before = self.study.buildModel()
        self.floor.Placement.Base = App.Vector(0, 0, -60)
        self.doc.recompute()
        after = self.study.buildModel()
        self.assertAlmostEqual(after["SpaceMin"][2], -0.06, places=12)
        self.assertNotEqual(before["Signature"], after["Signature"])

    def test_link_as_a_wall(self):
        link = self.doc.addObject("App::Link", "Lid")
        link.LinkedObject = self.floor
        link.Placement.Base = App.Vector(0, 0, 700)
        self.study.Walls = [self.floor, link]
        self.doc.recompute()
        model = self.study.buildModel()
        self.assertEqual(model["Walls"], 2)
        # the copy stands where the Link puts it, 700 to 710
        self.assertAlmostEqual(model["SpaceMax"][2], 0.71, places=12)

    def test_a_volume_that_is_no_solid_is_named(self):
        face = self.doc.addObject("Part::Plane", "Sheet")
        self.fluid.Volume = face
        self.doc.recompute()
        with self.assertRaises(ValueError) as caught:
            self.study.buildModel()
        self.assertIn("Sheet", str(caught.exception))

    def test_no_backend_named_and_none_to_run(self):
        # the test data is never chosen by itself: without a solver on this
        # machine there is none to run
        if not any(b["Available"] and not b["TestData"] for b in FluidApp.getBackends()):
            self.study.Backend = ""
            self.assertEqual(self.study.run(), -3)
            self.assertIn("no solver", self.study.Status)
        self.study.Backend = "Nobody"
        self.assertEqual(self.study.run(), -3)
        self.assertIn("Nobody", self.study.Status)
        self.assertIsNone(self.study.getResults())

    def test_no_fluid(self):
        self.study.Group = [self.height]
        self.assertEqual(self.study.run(), -4)
        self.assertIsNone(self.study.getResults())


class TestResults(FluidCase):
    def test_frames_in_free_fall(self):
        self.assertEqual(self.study.run(), 0)
        self.assertEqual(self.study.Status, "Done")
        results = self.study.getResults()
        self.assertEqual(results["Backend"], "FreeFall")
        self.assertEqual(results["Kind"], "Particles")
        # 0 to 0.4 s, a frame each 0.05
        self.assertEqual(results["Frames"], 9)
        for got, want in zip(results["Times"], [0.05 * k for k in range(9)]):
            self.assertAlmostEqual(got, want, places=12)

        first = self.study.getFrame(0)
        # 100 x 100 x 200 at 20: 5 x 5 x 10
        self.assertEqual(first["Count"], 250)
        start = pointsOf(first)
        self.assertAlmostEqual(min(p[2] for p in start), 310.0, places=3)
        self.assertAlmostEqual(max(p[2] for p in start), 490.0, places=3)
        self.assertAlmostEqual(min(p[0] for p in start), 10.0, places=3)
        self.assertAlmostEqual(max(p[1] for p in start), 140.0, places=3)

        # at 0.2 s every particle is 196.133 mm lower, none at the floor yet
        frame = self.study.getFrame(4)
        self.assertAlmostEqual(frame["Time"], 0.2, places=12)
        drop = 0.5 * G * 0.2**2 * 1000.0
        for was, now in zip(start, pointsOf(frame)):
            self.assertAlmostEqual(now[0], was[0], places=3)
            self.assertAlmostEqual(now[1], was[1], places=3)
            self.assertAlmostEqual(now[2], was[2] - drop, delta=2e-3)

        # at 0.4 s, 784.5 mm of fall: all on the space's floor, the bottom
        # of the wall, half a spacing above it
        last = pointsOf(self.study.getFrame(8))
        self.assertEqual(len(last), 250)
        for p in last:
            self.assertAlmostEqual(p[2], 0.0, places=3)

        with self.assertRaises(IndexError):
            self.study.getFrame(9)

    def test_monitors(self):
        self.assertEqual(self.study.run(), 0)
        results = self.study.getResults()
        monitors = results["Monitors"]
        # the test data's monitors are at the frames' times
        self.assertEqual(results["MonitorTimes"], results["Times"])
        self.assertEqual([m["Kind"] for m in monitors], ["Height", "Pressure"])
        self.assertEqual([m["Unit"] for m in monitors], ["mm", "Pa"])
        self.assertEqual(monitors[0]["Object"], self.height)
        self.assertEqual(monitors[1]["Object"], self.pressure)
        # the water's top above the point, z 0: 500 mm less the fall
        for k, got in enumerate(monitors[0]["Values"]):
            fall = 0.5 * G * (0.05 * k) ** 2 * 1000.0
            want = max(500.0 - fall, 10.0)
            self.assertAlmostEqual(got, want, delta=1e-6, msg=f"frame {k}")
        # test data: the weight of that height, 998.2 kg/m^3
        for height, got in zip(monitors[0]["Values"], monitors[1]["Values"]):
            self.assertAlmostEqual(got, 998.2 * G * height * 1e-3, delta=1e-6)

    def test_run_in_its_thread(self):
        self.assertEqual(self.study.start(), 0)
        progress = self.study.getProgress()
        self.assertTrue(progress["Running"])
        # a second run is refused while the first is on
        self.assertEqual(self.study.start(), -1)
        deadline = time.time() + 30.0
        while not self.study.getProgress()["Done"] and time.time() < deadline:
            time.sleep(0.01)
        progress = self.study.getProgress()
        self.assertTrue(progress["Done"])
        self.assertEqual(progress["Frames"], 9)
        self.assertAlmostEqual(progress["Time"], 0.4, places=12)
        self.assertEqual(self.study.finish(), 0)
        self.assertFalse(self.study.getProgress()["Running"])
        self.assertEqual(self.study.getResults()["Frames"], 9)

    def test_cancelled_keeps_the_results_before(self):
        self.assertEqual(self.study.run(), 0)
        self.study.Resolution = 2
        self.study.OutputInterval = 0.0005
        self.assertEqual(self.study.start(), 0)
        self.study.cancel()
        self.assertEqual(self.study.finish(), -7)
        self.assertIn("Cancelled", self.study.Status)
        self.assertEqual(self.study.getResults()["Frames"], 9)

    def test_stale_when_the_model_changes(self):
        self.assertEqual(self.study.run(), 0)
        self.assertFalse(self.study.isStale())
        self.water.Height = 150
        self.doc.recompute()
        self.assertTrue(self.study.isStale())
        self.water.Height = 200
        self.doc.recompute()
        self.assertFalse(self.study.isStale())
        self.study.TimeEnd = 0.5
        self.assertTrue(self.study.isStale())

    def test_kept_in_the_document(self):
        self.assertEqual(self.study.run(), 0)
        before = pointsOf(self.study.getFrame(4))
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "FluidKept.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        study = self.doc.getObject("Study")
        results = study.getResults()
        self.assertEqual(results["Frames"], 9)
        self.assertEqual(results["Monitors"][0]["Object"], self.doc.getObject("Height"))
        self.assertEqual(pointsOf(study.getFrame(4)), before)
        self.assertFalse(study.isStale())

    def test_opened_in_a_fresh_session(self):
        # Opening a file loads a type's module by the type's prefix: Fluid,
        # not FluidApp. With no module of that name, a session that had not
        # imported FluidApp itself lost every Fluid object in the file
        import subprocess

        from Document import consoleExe

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "FluidFresh.FCStd")
        self.doc.saveAs(path)
        found = os.path.join(folder, "types.txt")
        script = os.path.join(folder, "open.py")
        with open(script, "w") as f:
            f.write(
                "import FreeCAD\n"
                f"doc = FreeCAD.openDocument({path!r})\n"
                f"with open({found!r}, 'w') as out:\n"
                "    out.write(' '.join(sorted({o.TypeId for o in doc.Objects})))\n"
            )
        subprocess.run([exe, script], capture_output=True, timeout=300)
        with open(found) as f:
            types = f.read().split()
        self.assertIn("Fluid::Study", types)
        self.assertIn("Fluid::InitialFluid", types)

    def test_archive_reads_as_numpy(self):
        try:
            import numpy
        except ImportError:
            self.skipTest("numpy is not installed")
        import io
        import json
        import zipfile

        self.assertEqual(self.study.run(), 0)
        with zipfile.ZipFile(self.study.Results) as archive:
            index = json.loads(archive.read("index.json"))
            times = numpy.load(io.BytesIO(archive.read("times.npy")))
            samples = numpy.load(io.BytesIO(archive.read("samples.npy")))
            monitors = numpy.load(io.BytesIO(archive.read("monitors.npy")))
            points = numpy.load(io.BytesIO(archive.read("frames/000004.points.npy")))
        self.assertEqual(index["format"], "ThunderealCAD fluid results")
        self.assertEqual(index["frames"], 9)
        self.assertEqual(index["units"]["length"], "mm")
        self.assertEqual(times.shape, (9,))
        self.assertEqual(index["samples"], 9)
        self.assertEqual(samples.shape, (9,))
        self.assertEqual(monitors.shape, (9, 2))
        self.assertEqual(points.shape, (250, 3))
        self.assertEqual(points.dtype, numpy.float32)


class TestBodies(FluidCase):
    """The case with a block 50 x 50 x 50 of 600 kg/m^3 standing 100 above
    the floor, for the fluid to move (docs/FluidSimulation.md sec 12, S4).
    The space is the parts' box: its floor is the floor's underside, 110
    under the block."""

    def setUp(self):
        super().setUp()
        self.block = box(self.doc, "Block", (50, 50, 50), (200, 75, 100))
        self.body = self.doc.addObject("Fluid::FreeBody", "Body")
        self.body.Part = self.block
        self.body.Density = "600 kg/m^3"
        self.study.Group = self.study.Group + [self.body]
        self.doc.recompute()

    def test_a_part_moved_is_in_the_model(self):
        model = self.study.buildModel()
        # a wall to the fluid, as the floor is
        self.assertEqual(model["Walls"], 2)
        (body,) = model["Bodies"]
        self.assertEqual(body["Source"], "Block")
        mass = 600.0 * 0.05**3
        self.assertAlmostEqual(body["Mass"], mass, delta=1e-12)
        for got, want in zip(body["Centre"], (0.225, 0.1, 0.125)):
            self.assertAlmostEqual(got, want, delta=1e-12)
        # a cube's, about its middle: m a^2 / 6 each way and no products
        for got, want in zip(body["Inertia"], [mass * 0.05**2 / 6.0] * 3 + [0.0] * 3):
            self.assertAlmostEqual(got, want, delta=1e-12)
        self.assertAlmostEqual(model["SpaceMin"][2], -0.01, delta=1e-12)

    def test_what_it_weighs_is_of_the_model(self):
        self.assertEqual(self.study.run(), 0)
        self.assertFalse(self.study.isStale())
        self.body.Density = "700 kg/m^3"
        self.assertTrue(self.study.isStale())

    def test_what_cannot_be_moved_is_named(self):
        self.body.Density = 0
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("Body", str(raised.exception))
        self.assertIn("density", str(raised.exception))
        self.body.Density = "600 kg/m^3"
        # held and moved at once
        self.study.Walls = [self.floor, self.block]
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("Block", str(raised.exception))
        self.study.Walls = [self.floor]
        self.body.Part = None
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("no part", str(raised.exception))

    def test_where_it_is_at_each_frame(self):
        self.assertEqual(self.study.run(), 0, self.study.Status)
        results = self.study.getResults()
        (body,) = results["Bodies"]
        self.assertEqual(body["Object"], self.block)
        self.assertEqual(body["Source"], "Block")
        for index, time in enumerate(results["Times"]):
            fall = min(0.5 * G * time**2 * 1000.0, 110.0)
            for motions in (
                self.study.getFrame(index)["Bodies"],
                self.study.getSurface(index)["Bodies"],
                self.study.getBodies(index),
            ):
                (motion,) = motions
                self.assertAlmostEqual(motion.Base.z, -fall, delta=1e-9)
                self.assertAlmostEqual(motion.Base.x, 0.0, delta=1e-9)
                self.assertAlmostEqual(motion.Rotation.Angle, 0.0, delta=1e-12)
        with self.assertRaises(IndexError):
            self.study.getBodies(len(results["Times"]))

    def test_kept_with_the_document(self):
        self.assertEqual(self.study.run(), 0)
        before = self.study.getBodies(2)[0].Base.z
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "FluidBodies.FCStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        study = self.doc.getObject("Study")
        self.assertEqual(study.getResults()["Bodies"][0]["Object"], self.doc.getObject("Block"))
        self.assertEqual(study.getBodies(2)[0].Base.z, before)
        self.assertFalse(study.isStale())

    def test_a_backend_that_moves_none_says_so(self):
        foam = [b for b in FluidApp.getBackends() if b["Name"] == "OpenFOAM"][0]
        self.assertFalse(foam["FreeBodies"])
        self.assertTrue(
            [b for b in FluidApp.getBackends() if b["Name"] == "FreeFall"][0]["FreeBodies"]
        )
        if not foam["Available"]:
            self.skipTest("no OpenFOAM on this machine")
        self.study.Backend = "OpenFOAM"
        self.assertEqual(self.study.run(), -2)
        self.assertIn("cannot move a part", self.study.Status)
        self.assertIsNone(self.study.getResults())

    def test_results_without_one_have_none(self):
        self.study.Group = [o for o in self.study.Group if o != self.body]
        self.assertEqual(self.study.buildModel()["Bodies"], [])
        self.assertEqual(self.study.run(), 0)
        self.assertEqual(self.study.getResults()["Bodies"], [])
        self.assertEqual(self.study.getBodies(1), [])
        self.assertEqual(self.study.getFrame(1)["Bodies"], [])


class TestInlets(unittest.TestCase):
    """A nozzle 40 x 40 across, its face at x 0 looking along +x, and a
    plate 200 on; no gravity, the space open all round; the fluid comes in
    at 2 m/s; a resolution of 10 mm."""

    def setUp(self):
        self.doc = App.newDocument("FluidInlet")
        self.nozzle = box(self.doc, "Nozzle", (20, 40, 40), (-20, -20, -20))
        self.plate = box(self.doc, "Plate", (10, 200, 200), (200, -100, -100))
        self.study = self.doc.addObject("Fluid::Study", "Study")
        self.study.Walls = [self.nozzle, self.plate]
        self.study.Gravity = App.Vector(0, 0, 0)
        self.study.OpenSides = True
        self.inlet = self.doc.addObject("Fluid::Inlet", "Inlet")
        # a box's second face looks along +x
        self.inlet.Face = (self.nozzle, ["Face2"])
        self.inlet.Velocity = 2000
        self.force = self.doc.addObject("Fluid::Monitor", "Force")
        self.force.Kind = "Force"
        self.force.Part = self.plate
        self.force.Direction = App.Vector(2, 0, 0)
        self.study.Group = [self.inlet, self.force]
        self.study.Resolution = 10
        self.study.TimeEnd = 0.1
        self.study.OutputInterval = 0.01
        self.study.Backend = "FreeFall"
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def test_an_inlet_is_in_the_model(self):
        model = self.study.buildModel()
        self.assertEqual(model["Fluids"], 0)
        (inlet,) = model["Inlets"]
        self.assertEqual(inlet["Source"], "Inlet")
        # out of the nozzle's solid, in SI
        for got, want in zip(inlet["Direction"], (1.0, 0.0, 0.0)):
            self.assertAlmostEqual(got, want, places=12)
        self.assertAlmostEqual(inlet["Speed"], 2.0, places=12)
        self.assertAlmostEqual(inlet["Area"], 0.0016, places=12)
        for got, want in zip(inlet["Middle"], (0.0, 0.0, 0.0)):
            self.assertAlmostEqual(got, want, places=12)
        self.assertEqual((inlet["Start"], inlet["End"]), (0.0, 0.0))
        # the space is the walls' box, open all round: no gravity, no top
        self.assertEqual(model["SpaceMin"], (-0.02, -0.1, -0.1))
        self.assertEqual(model["SpaceMax"], (0.21, 0.1, 0.1))
        self.assertEqual(model["Open"], (True,) * 6)
        self.assertEqual(model["Monitors"], 1)

    def test_the_sides_of_the_space(self):
        self.study.OpenSides = False
        self.assertEqual(self.study.buildModel()["Open"], (False,) * 6)
        # with gravity one side is the top, and the others follow OpenSides
        self.study.Gravity = App.Vector(0, 0, -9806.65)
        self.assertEqual(self.study.buildModel()["Open"], (False,) * 5 + (True,))
        self.study.OpenSides = True
        self.assertEqual(self.study.buildModel()["Open"], (True,) * 6)
        self.study.OpenTop = False
        self.assertEqual(self.study.buildModel()["Open"], (True,) * 5 + (False,))

    def test_reversed_and_timed(self):
        before = self.study.buildModel()["Signature"]
        self.inlet.Reversed = True
        self.inlet.StartTime = 0.02
        self.inlet.EndTime = 0.05
        model = self.study.buildModel()
        (inlet,) = model["Inlets"]
        self.assertAlmostEqual(inlet["Direction"][0], -1.0, places=12)
        self.assertEqual((inlet["Start"], inlet["End"]), (0.02, 0.05))
        self.assertNotEqual(model["Signature"], before)

    def test_what_cannot_be_an_inlet_is_named(self):
        self.inlet.Face = None
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("no face", str(raised.exception))
        self.inlet.Face = (self.nozzle, ["Edge1"])
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("not a face", str(raised.exception))
        self.inlet.Face = (self.nozzle, ["Face2"])
        self.inlet.Velocity = 0
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("no speed", str(raised.exception))
        self.inlet.Velocity = 2000
        # a cylinder's side is no flat face
        pipe = self.doc.addObject("Part::Cylinder", "Pipe")
        self.doc.recompute()
        self.inlet.Face = (pipe, ["Face1"])
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("not flat", str(raised.exception))
        # its end is one
        self.inlet.Face = (pipe, ["Face2"])
        (inlet,) = self.study.buildModel()["Inlets"]
        self.assertAlmostEqual(abs(inlet["Direction"][2]), 1.0, places=9)

    def test_what_cannot_be_a_force_is_named(self):
        self.force.Part = None
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("no part", str(raised.exception))
        other = box(self.doc, "Other", (10, 10, 10), (50, 50, 50))
        self.doc.recompute()
        self.force.Part = other
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("not one of the study's walls", str(raised.exception))
        self.force.Part = self.plate
        self.force.Direction = App.Vector(0, 0, 0)
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("no direction", str(raised.exception))
        # a torque is of a fluid that fills its space (sec 14.35)
        self.force.Direction = App.Vector(1, 0, 0)
        self.force.Kind = "Torque"
        with self.assertRaises(ValueError) as raised:
            self.study.buildModel()
        self.assertIn("reports a torque", str(raised.exception))

    def test_the_fluid_is_all_the_inlets(self):
        self.assertEqual(self.study.run(), 0, self.study.Status)
        results = self.study.getResults()
        self.assertEqual(results["Frames"], 11)
        (monitor,) = results["Monitors"]
        self.assertEqual((monitor["Kind"], monitor["Unit"]), ("Force", "N"))
        self.assertEqual(monitor["Object"], self.force)
        # the test data's force: the momentum a second, 998.2 x 0.0016 x 2 x 2
        for value in monitor["Values"]:
            self.assertAlmostEqual(value, 998.2 * 0.0016 * 4.0, places=9)
        # a layer of 4 x 4 at the start and each 5 ms after
        for k in range(results["Frames"]):
            frame = self.study.getFrame(k)
            self.assertEqual(frame["Count"], 16 * (2 * k + 1))
            front = max(p[0] for p in pointsOf(frame))
            self.assertAlmostEqual(front, max(20.0 * k, 0.0), delta=1e-3)
        self.assertFalse(self.study.isStale())
        self.inlet.Velocity = 1000
        self.assertTrue(self.study.isStale())

    def test_kept_with_the_document(self):
        self.assertEqual(self.study.run(), 0, self.study.Status)
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "inlet.FCStd")
            self.doc.saveAs(path)
            App.closeDocument(self.doc.Name)
            self.doc = App.openDocument(path)
            study = self.doc.getObject("Study")
            self.assertFalse(study.isStale())
            self.assertEqual(study.getResults()["Monitors"][0]["Kind"], "Force")
            self.assertEqual(study.getFrame(2)["Count"], 80)
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def test_a_backend_that_has_none_says_so(self):
        backends = {b["Name"]: b for b in FluidApp.getBackends()}
        self.assertFalse(backends["OpenFOAM"]["Inlets"])
        # of a fluid filling its space only: under a free surface the
        # case is refused
        self.assertTrue(backends["OpenFOAM"]["Forces"])
        self.assertTrue(backends["FreeFall"]["Inlets"])
        self.assertTrue(backends["FreeFall"]["Forces"])
        if not backends["OpenFOAM"]["Available"]:
            self.skipTest("no OpenFOAM on this machine")
        self.study.Backend = "OpenFOAM"
        self.assertEqual(self.study.run(), -2)
        self.assertIn("cannot run an inlet", self.study.Status)
        # and a force alone, with water at the start in the inlet's place
        water = box(self.doc, "Water", (40, 40, 40), (20, -20, -20))
        fluid = self.doc.addObject("Fluid::InitialFluid", "Fluid")
        fluid.Volume = water
        self.study.Group = [fluid, self.force]
        self.doc.recompute()
        self.assertEqual(self.study.run(), -2)
        self.assertIn("is not reported of a fluid under a free surface", self.study.Status)


class TestSteady(unittest.TestCase):
    """A tube along x, 10 mm inside and 14 outside, 100 long, closed at each
    end by a lid 2 thick: the fluid comes in through the face of the lid at
    x 0 at 0.1 m/s and leaves through the face of the lid at x 100."""

    def setUp(self):
        self.doc = App.newDocument("FluidSteady")
        along = App.Vector(1, 0, 0)
        tube = Part.makeCylinder(7, 100, App.Vector(0, 0, 0), along).cut(
            Part.makeCylinder(5, 100, App.Vector(0, 0, 0), along)
        )
        self.tube = self.doc.addObject("Part::Feature", "Tube")
        self.tube.Shape = tube
        self.first = self.doc.addObject("Part::Feature", "First")
        self.first.Shape = Part.makeCylinder(7, 2, App.Vector(-2, 0, 0), along)
        self.last = self.doc.addObject("Part::Feature", "Last")
        self.last.Shape = Part.makeCylinder(7, 2, App.Vector(100, 0, 0), along)
        self.study = self.doc.addObject("Fluid::Study", "Study")
        self.study.Analysis = "Steady flow"
        self.study.Walls = [self.tube, self.first, self.last]
        self.inlet = self.doc.addObject("Fluid::Inlet", "Inlet")
        self.inlet.Face = (self.first, [self.faceAt(self.first, 0)])
        self.inlet.Velocity = 100
        self.outlet = self.doc.addObject("Fluid::Outlet", "Outlet")
        self.outlet.Face = (self.last, [self.faceAt(self.last, 100)])
        self.study.Group = [self.inlet, self.outlet]
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    @staticmethod
    def faceAt(obj, x):
        """The name of the object's flat face at that x."""
        for i, face in enumerate(obj.Shape.Faces):
            box = face.BoundBox
            if abs(box.XMin - x) < 1e-9 and abs(box.XMax - x) < 1e-9:
                return "Face%d" % (i + 1)
        raise AssertionError("no face at x %g" % x)

    @staticmethod
    def rimAt(obj, x, radius):
        """The name of the object's round edge of that radius at that x."""
        for i, edge in enumerate(obj.Shape.Edges):
            curve = edge.Curve
            if (
                curve.TypeId == "Part::GeomCircle"
                and abs(curve.Radius - radius) < 1e-9
                and abs(curve.Center.x - x) < 1e-9
            ):
                return "Edge%d" % (i + 1)
        raise AssertionError("no round edge of %g at x %g" % (radius, x))

    def test_an_opening_picked_by_its_rim_is_closed_by_a_lid_the_study_makes(self):
        """docs/FluidSimulation.md sec 14.19: the tube with no lids drawn,
        its inlet and its outlet the bore's round edges at either end --
        the same space, the same faces and the same way in as with the
        lids drawn; the outlet's face now the bore's alone."""
        import math

        drawn = self.study.buildModel()
        self.study.Walls = [self.tube]
        self.inlet.Face = (self.tube, [self.rimAt(self.tube, 0, 5)])
        self.outlet.Face = (self.tube, [self.rimAt(self.tube, 100, 5)])
        self.doc.recompute()
        found = self.study.buildModel()
        self.assertAlmostEqual(
            found["Domain"]["Volume"] / drawn["Domain"]["Volume"], 1.0, delta=1e-3
        )
        for got, want in zip(found["Domain"]["Areas"], drawn["Domain"]["Areas"]):
            self.assertAlmostEqual(got / want, 1.0, delta=1e-3)
        for key in ("SpaceMin", "SpaceMax"):
            for got, want in zip(found[key], drawn[key]):
                self.assertAlmostEqual(got, want, places=9)
        (fed,) = found["Inlets"]
        for got, want in zip(fed["Direction"], (1.0, 0.0, 0.0)):
            self.assertAlmostEqual(got, want, places=12)
        (out,) = found["Outlets"]
        self.assertAlmostEqual(out["Area"] / (math.pi * 25e-6), 1.0, delta=3e-3)
        # the lids are walls of the model besides the tube
        self.assertEqual(found["Walls"], 3)
        # as the panel's commands add them: the rim's edges, named in the label
        rim = self.rimAt(self.tube, 0, 5)
        added = FluidPlayback.addInlet(self.study, self.tube, [rim], 100.0)
        self.assertEqual(list(added.Face[1]), [rim])
        self.assertIn("rim " + rim, added.Label)

    def test_a_rim_that_is_no_closed_flat_loop_is_refused(self):
        self.study.Walls = [self.tube]
        self.outlet.Face = (self.tube, [self.rimAt(self.tube, 100, 5)])
        # the tube's seam, a straight edge along it
        seam = next(
            "Edge%d" % (i + 1)
            for i, edge in enumerate(self.tube.Shape.Edges)
            if edge.Curve.TypeId == "Part::GeomLine"
        )
        self.inlet.Face = (self.tube, [seam])
        with self.assertRaisesRegex(ValueError, "closed flat loop"):
            self.study.buildModel()
        # both round edges at the end: two loops, not one
        self.inlet.Face = (self.tube, [self.rimAt(self.tube, 0, 5), self.rimAt(self.tube, 0, 7)])
        with self.assertRaisesRegex(ValueError, "one closed flat loop"):
            self.study.buildModel()
        # a free surface's inlet is a face: no lid is made for it
        self.inlet.Face = (self.tube, [self.rimAt(self.tube, 0, 5)])
        self.study.Analysis = "Free surface"
        self.study.Group = [self.inlet]
        with self.assertRaisesRegex(ValueError, "is not a face"):
            self.study.buildModel()

    def test_a_study_is_of_a_free_surface_unless_told(self):
        study = self.doc.addObject("Fluid::Study", "Other")
        self.assertEqual(study.Analysis, "Free surface")
        self.assertEqual(study.buildModel()["Analysis"], "FreeSurface")
        self.assertNotIn("Domain", study.buildModel())

    def test_the_fluid_fills_the_space_inside_the_walls(self):
        model = self.study.buildModel()
        self.assertEqual(model["Analysis"], "Steady")
        self.assertEqual(model["Iterations"], 2000)
        domain = model["Domain"]
        import math

        # the tube's bore, a cylinder 10 across and 100 long, in SI; the
        # round is of flat pieces a hundredth of the resolution off it
        self.assertAlmostEqual(domain["Volume"] / (math.pi * 25e-6 * 0.1), 1.0, delta=3e-3)
        walls, inlet, outlet = domain["Areas"]
        self.assertAlmostEqual(inlet / (math.pi * 25e-6), 1.0, delta=3e-3)
        self.assertAlmostEqual(outlet / (math.pi * 25e-6), 1.0, delta=3e-3)
        self.assertAlmostEqual(walls / (math.pi * 0.01 * 0.1), 1.0, delta=3e-3)
        # the space is the fluid's box
        for got, want in zip(model["SpaceMin"], (0.0, -0.005, -0.005)):
            self.assertAlmostEqual(got, want, places=9)
        for got, want in zip(model["SpaceMax"], (0.1, 0.005, 0.005)):
            self.assertAlmostEqual(got, want, places=9)
        # a twentieth of its smallest side
        self.assertAlmostEqual(model["Resolution"], 0.0005, places=12)
        (fed,) = model["Inlets"]
        for got, want in zip(fed["Direction"], (1.0, 0.0, 0.0)):
            self.assertAlmostEqual(got, want, places=12)
        self.assertAlmostEqual(fed["Speed"], 0.1, places=12)
        (out,) = model["Outlets"]
        self.assertEqual(out["Source"], "Outlet")
        self.assertEqual(out["Pressure"], 0.0)
        self.assertAlmostEqual(out["Area"] / (math.pi * 49e-6), 1.0, delta=3e-3)

    def test_the_outlets_pressure_is_in_pascal(self):
        self.outlet.Pressure = "2 kPa"
        self.assertAlmostEqual(self.study.buildModel()["Outlets"][0]["Pressure"], 2000.0, places=9)

    def test_the_signature_follows_the_outlet_and_the_iterations(self):
        base = self.study.buildModel()["Signature"]
        self.assertEqual(base, self.study.buildModel()["Signature"])
        self.outlet.Pressure = "1 kPa"
        other = self.study.buildModel()["Signature"]
        self.assertNotEqual(base, other)
        self.study.Iterations = 500
        self.assertNotEqual(other, self.study.buildModel()["Signature"])

    def test_the_signature_is_not_of_how_finely_a_wall_was_drawn(self):
        # the 3D view keeps triangles on a part's faces, as fine as it
        # draws them: the model's own are of the shape alone, or results
        # just kept would read as of another study
        base = self.study.buildModel()
        for wall in self.study.Walls:
            wall.Shape.tessellate(0.001)
        fine = self.study.buildModel()
        self.assertEqual(fine["Triangles"], base["Triangles"])
        self.assertEqual(fine["Signature"], base["Signature"])

    def test_the_signature_is_not_of_a_rounding(self):
        # as much as a .FCStd's text takes from a zero, and at half a nanometre
        # too, where a plain rounding would go either way. Not more: a disc's
        # triangles are one choice of many as good, and a larger shift can make
        # it another, which is another model
        wall = self.study.Walls[0]
        for off in (0.0, 0.0000005, 0.0000015, 0.0000025):
            seen = set()
            for noise in (0.0, 1e-17, -1e-17):
                wall.Placement.Base = App.Vector(0, off + noise, 0)
                self.doc.recompute()
                seen.add(self.study.buildModel()["Signature"])
            self.assertEqual(len(seen), 1, off)

    def test_what_a_steady_flow_needs(self):
        self.study.Group = [self.inlet]
        with self.assertRaisesRegex(ValueError, "needs an outlet"):
            self.study.buildModel()
        self.study.Group = [self.outlet]
        with self.assertRaisesRegex(ValueError, "needs an inlet"):
            self.study.buildModel()
        self.study.Group = [self.inlet, self.outlet]
        # an edge is a rim the study closes (test_an_opening_picked_by_its_rim_...);
        # a vertex is nothing an opening can be
        self.outlet.Face = (self.last, ["Vertex1"])
        with self.assertRaisesRegex(ValueError, "is not a face"):
            self.study.buildModel()
        self.outlet.Face = None
        with self.assertRaisesRegex(ValueError, "has no face"):
            self.study.buildModel()
        # a round face is no way out
        self.outlet.Face = (self.tube, [self.roundFace(self.tube, 5)])
        with self.assertRaisesRegex(ValueError, "is not flat"):
            self.study.buildModel()

    def test_an_inlet_by_its_flow_rate_or_its_pressure(self):
        """docs/FluidSimulation.md sec 14.18: each kind needs its own value
        over nothing; a pressure is a filled space's alone."""
        self.study.Group = [self.inlet, self.outlet]
        self.inlet.Given = "Flow rate"
        with self.assertRaisesRegex(ValueError, "has no flow rate"):
            self.study.buildModel()
        self.inlet.FlowRate = App.Units.Quantity(1000.0, "mm^3/s")
        (fed,) = self.study.buildModel()["Inlets"]
        self.assertEqual(fed["Given"], "FlowRate")
        self.assertAlmostEqual(fed["FlowRate"], 1e-6, delta=1e-18)
        self.inlet.Given = "Pressure"
        with self.assertRaisesRegex(ValueError, "has no pressure"):
            self.study.buildModel()
        self.inlet.Pressure = App.Units.Quantity(200.0, "Pa")
        (fed,) = self.study.buildModel()["Inlets"]
        self.assertEqual((fed["Given"], fed["Pressure"]), ("Pressure", 200.0))
        self.study.Analysis = "Free surface"
        self.study.Group = [self.inlet]
        with self.assertRaisesRegex(ValueError, "fills its space"):
            self.study.buildModel()
        # one of the three, given once
        with self.assertRaisesRegex(ValueError, "one of"):
            FluidPlayback.addInlet(self.study, self.first, "Face1", 10.0, flowRate=5.0)
        with self.assertRaisesRegex(ValueError, "one of"):
            FluidPlayback.addInlet(self.study, self.first, "Face1")

    @staticmethod
    def roundFace(obj, radius):
        for i, face in enumerate(obj.Shape.Faces):
            if (
                face.Surface.TypeId == "Part::GeomCylinder"
                and abs(face.Surface.Radius - radius) < 1e-9
            ):
                return "Face%d" % (i + 1)
        raise AssertionError("no round face")

    def test_an_opening_without_a_lid_lets_the_space_out(self):
        self.study.Walls = [self.tube, self.first]
        with self.assertRaisesRegex(ValueError, "does not open onto a closed space"):
            self.study.buildModel()

    def test_fluid_at_the_start_is_of_another_analysis(self):
        water = box(self.doc, "Water", (10, 10, 10), (0, 0, 0))
        fluid = self.doc.addObject("Fluid::InitialFluid", "Fluid")
        fluid.Volume = water
        self.study.Group = [self.inlet, self.outlet, fluid]
        with self.assertRaisesRegex(ValueError, "fills the space"):
            self.study.buildModel()

    def test_two_spaces_are_not_one_flow(self):
        # a wall across the middle of the bore
        plug = self.doc.addObject("Part::Feature", "Plug")
        plug.Shape = Part.makeCylinder(5, 4, App.Vector(48, 0, 0), App.Vector(1, 0, 0))
        self.study.Walls = [self.tube, self.first, self.last, plug]
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "do not open onto the same space"):
            self.study.buildModel()

    def test_one_fluid_fills_the_space(self):
        # the tube's bore turning in itself, of the inlet's fluid
        bore = next(
            "Face%d" % (i + 1)
            for i, face in enumerate(self.tube.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder" and abs(face.Surface.Radius - 5) < 1e-9
        )
        self.inlet.Viscosity = App.Units.Quantity(0.005, "Pa*s")
        belt = FluidPlayback.addTurningWall(self.study, self.tube, bore, 60.0)
        # made in the study, it takes the fluid already said there
        self.assertEqual(belt.Viscosity, self.inlet.Viscosity)
        self.assertEqual(belt.Density, self.inlet.Density)
        self.doc.recompute()
        self.study.buildModel()
        # what gives the fluid twice gives one fluid: the first would be
        # taken and the other's left unsaid
        belt.Viscosity = App.Units.Quantity(0.01, "Pa*s")
        with self.assertRaisesRegex(ValueError, "one fluid fills the space"):
            self.study.buildModel()
        belt.Viscosity = self.inlet.Viscosity
        belt.Density = App.Units.Quantity(800, "kg/m^3")
        with self.assertRaisesRegex(ValueError, "one fluid fills the space"):
            self.study.buildModel()
        belt.Density = self.inlet.Density
        self.study.buildModel()

    def test_who_runs_one(self):
        steady = {backend["Name"] for backend in FluidApp.getBackends() if backend["Steady"]}
        self.assertEqual(steady, {"OpenFOAM"})
        self.study.Backend = "FreeFall"
        self.assertEqual(self.study.run(), -2)
        self.assertIn("cannot run a steady flow", self.study.Status)

    def test_it_is_kept_with_the_document(self):
        folder = tempfile.mkdtemp()
        try:
            before = self.study.buildModel()["Signature"]
            # a .FCStd writes its shapes as text: a zero that is a rounding off
            # comes back with fewer digits (1264)
            for ending in (".TStd", ".FCStd"):
                path = os.path.join(folder, "steady" + ending)
                self.doc.saveAs(path)
                App.closeDocument(self.doc.Name)
                self.doc = App.openDocument(path)
                self.study = self.doc.getObject("Study")
                self.assertEqual(self.study.Analysis, "Steady flow")
                self.assertEqual(self.study.buildModel()["Signature"], before, ending)
        finally:
            shutil.rmtree(folder, ignore_errors=True)


class TestHeat(unittest.TestCase):
    """The pipe of Pipe.py with the fluid's heat followed (sec 14.27): what
    the model has of it, and what is refused."""

    def setUp(self):
        from FluidTests.Pipe import pipeStudy

        self.doc = App.newDocument("FluidHeat")
        self.study, self.inlet, self.outlet = pipeStudy(self.doc)
        self.tube = self.doc.getObject("Tube")
        self.inner = [
            "Face%d" % (i + 1)
            for i, face in enumerate(self.tube.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder" and abs(face.Surface.Radius - 5.0) < 1e-6
        ]

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def test_a_solid_part_the_heat_goes_through(self):
        """Sec 14.55: one of the walls as a part that conducts. The faces
        the fluid touches it by are the space's and the part's both; a
        heated wall of the part is of its other faces."""
        import math

        outer = [
            "Face%d" % (i + 1)
            for i, face in enumerate(self.tube.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder" and abs(face.Surface.Radius - 7.0) < 1e-6
        ]
        self.study.Heat = True
        before = self.study.buildModel()
        self.assertEqual(before["Solids"], [])
        solid = FluidPlayback.addSolidPart(self.study, self.tube, 16.0)
        FluidPlayback.addHeatedWall(self.study, self.tube, outer, temperature=310.0)
        self.doc.recompute()
        model = self.study.buildModel()
        self.assertNotEqual(model["Signature"], before["Signature"])
        (part,) = model["Solids"]
        self.assertEqual(part["Object"], solid)
        self.assertAlmostEqual(part["Conductivity"], 16.0, places=9)
        # the tube's bore, 10 mm across and 100 long; its wall, 5 to 7 mm
        self.assertAlmostEqual(part["Area"] / (math.pi * 10.0 * 100.0 * 1e-6), 1.0, delta=0.002)
        self.assertAlmostEqual(
            part["Volume"] / (math.pi * (49.0 - 25.0) * 100.0 * 1e-9), 1.0, delta=0.002
        )
        (wall,) = model["HeatedWalls"]
        self.assertEqual(wall["Solid"], 0)
        self.assertAlmostEqual(wall["Area"] / (math.pi * 14.0 * 100.0 * 1e-6), 1.0, delta=0.002)
        # what it conducts is of the model
        solid.Conductivity = App.Units.Quantity(17.0, "W/m/K")
        self.assertNotEqual(self.study.buildModel()["Signature"], model["Signature"])
        # refused: no conductivity; the same part twice; a part that is no
        # wall of the study; a study that does not follow heat
        solid.Conductivity = 0.0
        with self.assertRaisesRegex(Exception, "conducts no heat"):
            self.study.buildModel()
        solid.Conductivity = App.Units.Quantity(16.0, "W/m/K")
        again = FluidPlayback.addSolidPart(self.study, self.tube, 16.0)
        with self.assertRaisesRegex(Exception, "are of the same part"):
            self.study.buildModel()
        other = self.doc.addObject("Part::Feature", "Other")
        other.Shape = self.tube.Shape.copy()
        again.Part = other
        with self.assertRaisesRegex(Exception, "not one of the study's walls"):
            self.study.buildModel()
        self.doc.removeObject(again.Name)
        self.study.Heat = False
        with self.assertRaisesRegex(Exception, "follows the fluid's"):
            self.study.buildModel()

    def test_the_heat_of_a_fluid_that_fills_its_space(self):
        import math
    def test_the_heat_of_a_fluid_that_fills_its_space(self):
        import math

        # not followed: the model says so and nothing more, and is the same
        # model whatever the study's temperature
        model = self.study.buildModel()
        self.assertFalse(model["Heat"])
        self.assertNotIn("Temperature", model)
        signature = model["Signature"]
        self.study.Temperature = 350.0
        self.assertEqual(self.study.buildModel()["Signature"], signature)

        # followed: water's at 20 C unless said, the fluid 350 K at the
        # start and coming in at the inlet's
        self.study.Heat = True
        self.inlet.Temperature = 320.0
        model = self.study.buildModel()
        self.assertTrue(model["Heat"])
        self.assertNotEqual(model["Signature"], signature)
        self.assertAlmostEqual(model["Temperature"], 350.0, places=9)
        self.assertAlmostEqual(model["Conductivity"], 0.598, places=9)
        self.assertAlmostEqual(model["SpecificHeat"], 4182.0, places=6)
        self.assertAlmostEqual(model["Diffusivity"], 0.598 / (1000.0 * 4182.0), delta=1e-15)
        self.assertAlmostEqual(model["Inlets"][0]["Temperature"], 320.0, places=9)
        self.assertEqual(model["HeatedWalls"], [])
        self.study.Conductivity = App.Units.Quantity(40.0, "W/m/K")
        self.study.SpecificHeat = App.Units.Quantity(4000.0, "J/kg/K")
        model = self.study.buildModel()
        self.assertAlmostEqual(model["Diffusivity"], 1.0e-5, delta=1e-15)

        # a heated wall by its faces: the pipe's inner face, held at 310 K
        wall = FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=310.0)
        self.assertEqual(wall.Given, "Temperature")
        model = self.study.buildModel()
        (heated,) = model["HeatedWalls"]
        self.assertEqual(heated["Source"], wall.Name)
        self.assertEqual(heated["Given"], "Temperature")
        self.assertAlmostEqual(heated["Temperature"], 310.0, places=9)
        inside = 2.0 * math.pi * 5.0e-3 * 0.1
        self.assertAlmostEqual(heated["Area"] / inside, 1.0, delta=0.005)
        held = model["Signature"]
        # or giving heat, W/m^2
        wall.Given = "Heat flux"
        wall.HeatFlux = App.Units.Quantity(50.0, "W/m^2")
        model = self.study.buildModel()
        self.assertEqual(model["HeatedWalls"][0]["Given"], "Heat flux")
        self.assertAlmostEqual(model["HeatedWalls"][0]["HeatFlux"], 50.0, places=9)
        self.assertNotEqual(model["Signature"], held)
        # with no face named, all of the part the fluid touches: the same
        wall.Faces = (self.tube, [])
        model = self.study.buildModel()
        self.assertAlmostEqual(model["HeatedWalls"][0]["Area"] / inside, 1.0, delta=0.005)
        # a temperature at a point is a monitor
        monitor = FluidPlayback.addMonitor(self.study, "Temperature", App.Vector(50, 0, 0))
        self.assertEqual(self.study.buildModel()["Monitors"], 1)
        self.assertEqual(monitor.Kind, "Temperature")

    def test_what_heat_cannot_be(self):
        wall = FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=310.0)
        self.assertTrue(self.study.Heat)
        # a heated wall, or a temperature, of a study that does not follow heat
        self.study.Heat = False
        with self.assertRaisesRegex(ValueError, "follows the fluid's heat"):
            self.study.buildModel()
        self.study.Group = [o for o in self.study.Group if o != wall]
        monitor = FluidPlayback.addMonitor(self.study, "Temperature", App.Vector(50, 0, 0))
        with self.assertRaisesRegex(ValueError, "reports a temperature"):
            self.study.buildModel()
        self.study.Heat = True
        self.study.buildModel()
        self.study.Group = [o for o in self.study.Group if o != monitor] + [wall]
        self.study.buildModel()
        # a part that is no wall of the study
        other = self.doc.addObject("Part::Feature", "Other")
        other.Shape = Part.makeBox(1, 1, 1, App.Vector(0, 50, 0))
        wall.Faces = (other, ["Face1"])
        with self.assertRaisesRegex(ValueError, "not one of the study's walls"):
            self.study.buildModel()
        wall.Faces = (self.tube, self.inner)
        # held at nothing
        wall.Temperature = 0.0
        with self.assertRaisesRegex(ValueError, "has no temperature"):
            self.study.buildModel()
        wall.Temperature = 310.0
        # a force asked on the heated part: the fluid touches the tube by
        # its heated faces alone, which stay the heated wall's
        heatedArea = self.study.buildModel()["HeatedWalls"][0]["Area"]
        FluidPlayback.addForceMonitor(self.study, self.tube, App.Vector(1, 0, 0))
        model = self.study.buildModel()
        self.assertEqual(len(model["Domain"]["Forced"]), 1)
        self.assertAlmostEqual(model["Domain"]["Forced"][0], 0.0, delta=1e-12)
        self.assertAlmostEqual(model["HeatedWalls"][0]["Area"], heatedArea, delta=1e-12)

    def test_a_face_heated_twice_is_refused(self):
        # the first would be taken and the other's left unsaid
        FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=310.0)
        other = FluidPlayback.addHeatedWall(self.study, self.tube, self.inner, temperature=330.0)
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "heat the same face"):
            self.study.buildModel()
        # all of the part and one of its faces
        other.Faces = (self.tube, [])
        with self.assertRaisesRegex(ValueError, "heat the same face"):
            self.study.buildModel()
        # another part's is another face
        other.Faces = (self.doc.getObject("Tube"), [self.inner[0]])
        with self.assertRaisesRegex(ValueError, "heat the same face"):
            self.study.buildModel()
        self.doc.removeObject(other.Name)
        self.study.buildModel()



class TestBuoyancy(unittest.TestCase):
    """The heated square of HeatedSquare.py (sec 14.30): what the model has
    of a fluid moved by its warmth, and what is refused."""

    def setUp(self):
        self.doc = App.newDocument("FluidBuoyancy")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def test_a_fluid_moved_by_its_warmth_alone(self):
        from FluidTests import HeatedSquare

        study, warm, cool, deep = HeatedSquare.heatedSquare(self.doc)
        model = study.buildModel()
        self.assertTrue(model["Heat"])
        self.assertTrue(model["Buoyancy"])
        # the fluid is the study's own, with neither an inlet nor a moving wall
        self.assertEqual(model["Inlets"], [])
        self.assertAlmostEqual(model["Density"], HeatedSquare.DENSITY, places=9)
        self.assertAlmostEqual(model["Viscosity"] / HeatedSquare.VISCOSITY, 1.0, places=9)
        self.assertAlmostEqual(model["Expansion"] / HeatedSquare.EXPANSION, 1.0, places=9)
        self.assertAlmostEqual(
            model["Conductivity"] / HeatedSquare.CONDUCTIVITY, 1.0, places=9
        )
        half = 0.5 * HeatedSquare.between(1.0e5)
        first, second = model["HeatedWalls"]
        self.assertAlmostEqual(first["Temperature"], HeatedSquare.STARTS_AT + half, places=9)
        self.assertAlmostEqual(second["Temperature"], HeatedSquare.STARTS_AT - half, places=9)
        # each wall a side of the square, as deep as the fluid is
        for wall in (first, second):
            self.assertAlmostEqual(
                wall["Area"] / (HeatedSquare.SIDE * deep * 1e-6), 1.0, delta=1e-6
            )
        # its expansion is a part of the model; without its warmth changing
        # its weight it is not, and nothing moves the fluid
        signature = model["Signature"]
        study.Expansion = App.Units.Quantity(2.0 * HeatedSquare.EXPANSION, "1/K")
        self.assertNotEqual(study.buildModel()["Signature"], signature)
        study.Buoyancy = False
        with self.assertRaisesRegex(ValueError, "needs an inlet or a moving wall"):
            study.buildModel()
        study.Buoyancy = True
        self.doc.removeObject(warm.Name)
        self.doc.removeObject(cool.Name)
        self.doc.recompute()
        with self.assertRaisesRegex(ValueError, "moved by its warmth alone needs a heated wall"):
            study.buildModel()

class TestFreeStream(unittest.TestCase):
    """A sphere 10 mm across in a free stream along x at 2 mm/s
    (docs/FluidSimulation.md sec 14.20): the study makes the box around it,
    the stream in at the box's upstream face and out at its downstream one,
    sliding along its sides."""

    def setUp(self):
        self.doc = App.newDocument("FluidFreeStream")
        self.ball = self.doc.addObject("Part::Feature", "Ball")
        self.ball.Shape = Part.makeSphere(5)
        self.study = self.doc.addObject("Fluid::Study", "Study")
        self.study.Analysis = "Steady flow"
        self.study.Walls = [self.ball]
        self.stream = FluidPlayback.addFreeStream(self.study, 2.0, App.Vector(1, 0, 0))
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def test_the_box_around_the_parts(self):
        import math

        model = self.study.buildModel()
        # 5 sizes of the parts upstream, 15 down, 5 to each side
        for got, want in zip(model["SpaceMin"], (-0.055, -0.055, -0.055)):
            self.assertAlmostEqual(got, want, places=9)
        for got, want in zip(model["SpaceMax"], (0.155, 0.055, 0.055)):
            self.assertAlmostEqual(got, want, places=9)
        box = 0.21 * 0.11 * 0.11
        ball = 4.0 / 3.0 * math.pi * 0.005**3
        self.assertAlmostEqual(model["Domain"]["Volume"] / (box - ball), 1.0, delta=1e-3)
        (fed,) = model["Inlets"]
        self.assertEqual(fed["Source"], "FreeStream")
        for got, want in zip(fed["Direction"], (1.0, 0.0, 0.0)):
            self.assertAlmostEqual(got, want, places=12)
        self.assertAlmostEqual(fed["Speed"], 0.002, places=12)
        (out,) = model["Outlets"]
        self.assertEqual(out["Source"], "FreeStream")
        walls, inlet, outlet = model["Domain"]["Areas"]
        sides = model["Domain"]["Slides"]
        self.assertAlmostEqual(inlet / 0.11**2, 1.0, delta=1e-6)
        self.assertAlmostEqual(outlet / 0.11**2, 1.0, delta=1e-6)
        self.assertAlmostEqual(sides / (4 * 0.21 * 0.11), 1.0, delta=1e-6)
        self.assertAlmostEqual(walls / (math.pi * 0.01**2), 1.0, delta=5e-3)
        # the ball's cells a twentieth of its size, the far ones eight times
        self.assertAlmostEqual(model["Resolution"], 0.0005, places=12)
        self.assertAlmostEqual(model["FarResolution"], 0.004, places=12)
        self.stream.FarCell = 2.0
        self.assertAlmostEqual(self.study.buildModel()["FarResolution"], 0.002, places=12)
        # the Reynolds number is the stream's over the parts' size
        self.assertAlmostEqual(fed["Reynolds"], 998.2 * 0.002 * 0.01 / 1.002e-3, delta=1e-6)

    def test_a_forces_coefficient_in_a_stream(self):
        """The force a coefficient is 1 at: half the stream's density by its
        speed squared by the part's area as the stream sees it, or by the
        area given."""
        import math

        self.assertEqual(self.study.buildModel()["References"], [])
        drag = FluidPlayback.addForceMonitor(self.study, self.ball, App.Vector(1, 0, 0))
        lift = FluidPlayback.addForceMonitor(self.study, self.ball, App.Vector(0, 0, 1))
        head = 0.5 * 998.2 * 0.002**2
        seen = math.pi * 0.005**2
        for reference in self.study.buildModel()["References"]:
            self.assertAlmostEqual(reference / (head * seen), 1.0, delta=1e-3)
        drag.Area = App.Units.Quantity(50.0, "mm^2")
        of, across = self.study.buildModel()["References"]
        self.assertAlmostEqual(of / (head * 50.0e-6), 1.0, delta=1e-12)
        self.assertAlmostEqual(across / (head * seen), 1.0, delta=1e-3)
        self.assertEqual(lift.Area.Value, 0.0)

    def test_a_stream_in_a_plane(self):
        """Flat along y: the box as thick as the cylinder is long, the
        sizes the cylinder's across, its shadow its width by its length."""
        import math

        rod = self.doc.addObject("Part::Feature", "Rod")
        rod.Shape = Part.makeCylinder(5, 4, App.Vector(0, -1, 0), App.Vector(0, 1, 0))
        self.study.Walls = [rod]
        self.study.Resolution = 1.0
        self.stream.Flat = "Y"
        drag = FluidPlayback.addForceMonitor(self.study, rod, App.Vector(1, 0, 0))
        model = self.study.buildModel()
        self.assertAlmostEqual(model["SpaceMin"][1], -0.001, places=9)
        self.assertAlmostEqual(model["SpaceMax"][1], 0.003, places=9)
        self.assertAlmostEqual(model["SpaceMin"][0], -0.055, places=9)
        self.assertAlmostEqual(model["SpaceMax"][0], 0.155, places=9)
        self.assertAlmostEqual(model["SpaceMin"][2], -0.055, places=9)
        domain = model["Domain"]
        box = 0.21 * 0.11 * 0.004
        self.assertAlmostEqual(
            domain["Volume"] / (box - math.pi * 0.005**2 * 0.004), 1.0, delta=1e-3
        )
        # the four sides, the two flat ones less the cylinder's ends
        sides = 2 * 0.21 * 0.004 + 2 * (0.21 * 0.11 - math.pi * 0.005**2)
        self.assertAlmostEqual(domain["Slides"] / sides, 1.0, delta=1e-3)
        into = domain["Areas"][1]
        self.assertAlmostEqual(into / (0.11 * 0.004), 1.0, delta=1e-6)
        head = 0.5 * 998.2 * 0.002**2
        (reference,) = model["References"]
        self.assertAlmostEqual(reference / (head * 0.010 * 0.004), 1.0, delta=1e-3)
        self.assertAlmostEqual(
            model["Inlets"][0]["Reynolds"], 998.2 * 0.002 * 0.01 / 1.002e-3, delta=1e-6
        )
        self.assertEqual(drag.Area.Value, 0.0)
        # the cells far off: as large as leave the box three thick, up to
        # eight of the resolution; given larger, refused
        self.assertAlmostEqual(model["FarResolution"], 0.001, places=12)
        self.study.Resolution = 0.25
        self.assertAlmostEqual(self.study.buildModel()["FarResolution"], 0.001, places=12)
        self.study.Resolution = 0.125
        self.assertAlmostEqual(self.study.buildModel()["FarResolution"], 0.001, places=12)
        self.stream.FarCell = 2.0
        with self.assertRaisesRegex(ValueError, "under three of the cells far"):
            self.study.buildModel()
        self.stream.FarCell = 0.0
        self.stream.Flat = "X"
        with self.assertRaisesRegex(ValueError, "flat along the way it streams"):
            self.study.buildModel()

    def test_a_streams_wake(self):
        """Wake: the box the cells stay finer in -- the walls' own, half
        their size wider all round and so many sizes on downstream, inside
        the stream's box."""
        rod = self.doc.addObject("Part::Feature", "Rod")
        rod.Shape = Part.makeCylinder(5, 4, App.Vector(0, -1, 0), App.Vector(0, 1, 0))
        self.study.Walls = [rod]
        self.study.Resolution = 1.0
        self.assertEqual(self.study.buildModel()["Finer"], [])
        self.stream.Wake = 3
        ((low, high, cell),) = self.study.buildModel()["Finer"]
        for got, wanted in zip(low + high, (-0.010, -0.006, -0.010, 0.035, 0.008, 0.010)):
            self.assertAlmostEqual(got, wanted, places=9)
        self.assertAlmostEqual(cell, 0.002, places=12)
        # of a flow in a plane all the box's thickness, and no more
        self.stream.Flat = "Y"
        self.stream.WakeCell = 0.5
        ((low, high, cell),) = self.study.buildModel()["Finer"]
        for got, wanted in zip(low + high, (-0.010, -0.001, -0.010, 0.035, 0.003, 0.010)):
            self.assertAlmostEqual(got, wanted, places=9)
        self.assertAlmostEqual(cell, 0.0005, places=12)
        # downstream is the way it streams
        self.stream.Direction = App.Vector(0, 0, -1)
        ((low, high, cell),) = self.study.buildModel()["Finer"]
        for got, wanted in zip(low + high, (-0.010, -0.001, -0.035, 0.010, 0.003, 0.010)):
            self.assertAlmostEqual(got, wanted, places=9)

    def test_a_stream_leaning_across_its_box(self):
        """Along x mostly and up z: in by the box's face upstream and by
        its lower one, out by the two opposite, sliding along the two left;
        the fluid comes in the stream's way at each (sec 14.25)."""
        self.stream.Direction = App.Vector(4, 0, 3)
        model = self.study.buildModel()
        # the box as of a stream along x
        for got, want in zip(model["SpaceMin"], (-0.055, -0.055, -0.055)):
            self.assertAlmostEqual(got, want, places=9)
        for got, want in zip(model["SpaceMax"], (0.155, 0.055, 0.055)):
            self.assertAlmostEqual(got, want, places=9)
        first, second = model["Inlets"]
        for fed in (first, second):
            for got, want in zip(fed["Direction"], (0.8, 0.0, 0.6)):
                self.assertAlmostEqual(got, want, places=12)
            self.assertAlmostEqual(fed["Speed"], 0.002, places=12)
        self.assertAlmostEqual(first["Area"], 0.11 * 0.11, places=9)
        self.assertAlmostEqual(first["Middle"][0], -0.055, places=9)
        self.assertAlmostEqual(second["Area"], 0.21 * 0.11, places=9)
        self.assertAlmostEqual(second["Middle"][2], -0.055, places=9)
        self.assertEqual(len(model["Outlets"]), 2)
        self.assertAlmostEqual(model["Domain"]["Slides"] / (2 * 0.21 * 0.11), 1.0, delta=1e-6)
        # down z: in by the upper face
        self.stream.Direction = App.Vector(4, 0, -3)
        _first, second = self.study.buildModel()["Inlets"]
        self.assertAlmostEqual(second["Middle"][2], 0.055, places=9)
        # the wake's cells follow the stream: the ball's box and half a size
        # about it, a size further down the stream each time
        self.stream.Direction = App.Vector(4, 0, 3)
        self.study.Resolution = 1.0
        self.stream.Wake = 2
        boxes = self.study.buildModel()["Finer"]
        self.assertEqual(len(boxes), 3)
        for k, (low, high, _cell) in enumerate(boxes):
            for got, want in zip(low, (-0.010 + 0.008 * k, -0.010, -0.010 + 0.006 * k)):
                self.assertAlmostEqual(got, want, places=9)
            for got, want in zip(high, (0.010 + 0.008 * k, 0.010, 0.010 + 0.006 * k)):
                self.assertAlmostEqual(got, want, places=9)
        # a flow in a plane leans in its plane only
        self.stream.Wake = 0
        self.stream.Flat = "Z"
        with self.assertRaisesRegex(ValueError, "flat along the way it streams"):
            self.study.buildModel()
        self.stream.Flat = "Y"
        self.assertEqual(len(self.study.buildModel()["Inlets"]), 2)

    def test_what_a_free_stream_cannot_be(self):
        self.stream.Direction = App.Vector(0, 0, -1)
        model = self.study.buildModel()
        self.assertAlmostEqual(model["Inlets"][0]["Direction"][2], -1.0, places=12)
        # the box reaches further downstream: down z here
        self.assertAlmostEqual(model["SpaceMin"][2], -0.155, places=9)
        self.stream.Speed = 0
        with self.assertRaisesRegex(ValueError, "has no speed"):
            self.study.buildModel()
        self.stream.Speed = 2
        # the stream's openings are the box's: no others
        outlet = self.doc.addObject("Fluid::Outlet", "Outlet")
        outlet.Face = (self.ball, ["Face1"])
        self.study.Group = self.study.Group + [outlet]
        with self.assertRaisesRegex(ValueError, "openings of its own"):
            self.study.buildModel()
        self.study.Group = [self.stream]
        self.study.Analysis = "Free surface"
        with self.assertRaisesRegex(ValueError, "fills its space"):
            self.study.buildModel()
