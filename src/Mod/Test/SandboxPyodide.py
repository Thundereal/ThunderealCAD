# SPDX-License-Identifier: LGPL-2.1-or-later
# ***************************************************************************
# *   Copyright (c) 2026 FreeCAD Project Association                        *
# *                                                                         *
# *   This file is part of FreeCAD.                                         *
# *                                                                         *
# *   FreeCAD is free software: you can redistribute it and/or modify it    *
# *   under the terms of the GNU Lesser General Public License as           *
# *   published by the Free Software Foundation, either version 2.1 of the  *
# *   License, or (at your option) any later version.                       *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful, but        *
# *   WITHOUT ANY WARRANTY; without even the implied warranty of            *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
# *   Lesser General Public License for more details.                       *
# *                                                                         *
# *   You should have received a copy of the GNU Lesser General Public      *
# *   License along with FreeCAD. If not, see                               *
# *   <https://www.gnu.org/licenses/>.                                      *
# *                                                                         *
# ***************************************************************************

"""The pyodide bootstrap (freecad.pyodide, docs/PyodideHost.md sec 12),
exercised without any network: the runtime is installed from a LOCAL
source -- the pinned distribution a dev tree stages under
<datadir>/Pyodide, or the core tarball named by FCX_PYODIDE_CORE_TARBALL
-- into a scratch user directory, and a package from a local mirror
(the same staged directory holds the numpy wheel the lock names).  Then
the sandbox boots from that install and a python-mode evaluation imports
the package.  Skips on a build without the pyodide host or a box without
the staged runtime."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

import FreeCAD

PARAMS = "User parameter:BaseApp/Preferences/Expression/Sandbox"


class PrefGuard:
    """Set string/bool preferences for the test, put them back after.
    These are GLOBAL preferences: a left-behind override would send the
    real sandbox to a deleted scratch directory."""

    def __init__(self):
        self._undo = []

    def set_string(self, key, value):
        params = FreeCAD.ParamGet(PARAMS)
        had = key in params.GetStrings()
        prior = params.GetString(key, "") if had else None
        self._undo.append((key, "string", had, prior))
        params.SetString(key, value)

    def set_bool(self, key, value):
        params = FreeCAD.ParamGet(PARAMS)
        had = key in params.GetBools()
        prior = params.GetBool(key, False) if had else None
        self._undo.append((key, "bool", had, prior))
        params.SetBool(key, value)

    def restore(self):
        params = FreeCAD.ParamGet(PARAMS)
        for key, kind, had, prior in reversed(self._undo):
            if kind == "string":
                if had:
                    params.SetString(key, prior)
                else:
                    params.RemString(key)
            else:
                if had:
                    params.SetBool(key, prior)
                else:
                    params.RemBool(key)
        self._undo = []


def _pyodide_host():
    info = FreeCAD.ExpressionSandbox.imageInfo()
    return info["host"] and info["runtime"] == "pyodide"


class SandboxPyodideTest(unittest.TestCase):
    def setUp(self):
        if not _pyodide_host():
            self.skipTest("this build has no pyodide host, or another runtime is selected")
        import freecad.pyodide as p

        self.p = p
        self.prefs = PrefGuard()
        self.scratch = tempfile.mkdtemp(prefix="fc-pyodide-")
        # the scratch user dir; packages default to <user dir>/packages
        self.prefs.set_string("PyodideUserDir", os.path.join(self.scratch, "Pyodide"))
        self.prefs.set_string("PyodidePackages", "")
        self.prefs.set_string("PyodideDir", "")
        self.prefs.set_string("PyodideWheel", "")
        FreeCAD.ExpressionSandbox.reset()
        self.env_dir = os.environ.pop("FCX_PYODIDE", None)
        self.env_pk = os.environ.pop("FCX_PYODIDE_PACKAGES", None)
        self.env_user = os.environ.pop("FCX_PYODIDE_USER", None)

    def tearDown(self):
        FreeCAD.ExpressionSandbox.reset()
        self.prefs.restore()
        for name, value in (
            ("FCX_PYODIDE", self.env_dir),
            ("FCX_PYODIDE_PACKAGES", self.env_pk),
            ("FCX_PYODIDE_USER", self.env_user),
        ):
            if value is not None:
                os.environ[name] = value
        shutil.rmtree(self.scratch, ignore_errors=True)
        FreeCAD.ExpressionSandbox.reset()

    def _staged_runtime(self):
        """The pinned distribution on this box, or None."""
        info = FreeCAD.ExpressionSandbox.imageInfo()
        stdlib = info["stdlib"]
        if not os.path.isfile(os.path.join(stdlib, "pyodide.asm.wasm")):
            return None
        if FreeCAD.ExpressionSandbox.pyodideVerify(stdlib):
            return None
        return stdlib

    def test_releases_and_layout(self):
        rel = self.p.releases()
        self.assertTrue(rel, "no pinned pyodide release")
        v = self.p.default_version()
        self.assertIn(v, rel)
        self.assertEqual(len(rel[v]["files"]), 6)
        for name, digest in rel[v]["files"].items():
            self.assertEqual(len(digest), 64, name)
        lay = self.p.layout()
        self.assertEqual(lay["user_dir"], os.path.join(self.scratch, "Pyodide"))
        self.assertEqual(lay["packages"], os.path.join(self.scratch, "Pyodide", "packages"))
        self.assertEqual(lay["installed"], [])
        self.assertEqual(lay["current"], "")
        with self.assertRaises(self.p.RuntimeUnsupported):
            self.p.install_runtime("0.0.1", source=self.scratch)

    def _with_guest_of(self, changed):
        """What the Report view says as formulas run with the guest whose
        module has the texts of `changed` replaced; and whether they ran in
        it."""
        mirror = self._staged_runtime()
        if not mirror:
            self.skipTest("no pinned pyodide distribution on this box")
        wheel = FreeCAD.ExpressionSandbox.imageInfo()["image"]
        name = os.path.join(self.scratch, os.path.basename(wheel))
        with zipfile.ZipFile(wheel) as old, zipfile.ZipFile(name, "w") as new:
            for item in old.infolist():
                data = old.read(item)
                if item.filename.endswith(".so"):
                    for was, now in changed.items():
                        self.assertEqual(data.count(was.encode()), 1, was)
                        data = data.replace(was.encode(), now.encode())
                if not item.filename.endswith("RECORD"):
                    new.writestr(item, data, zipfile.ZIP_DEFLATED)
        self.prefs.set_bool("Evaluate", True)
        return self._formulas_run({"PyodideDir": mirror, "PyodideWheel": name})

    def _formulas_run(self, settings):
        """In a process of its own: each thing is said once in a session."""
        script = os.path.join(self.scratch, "formulas.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "import FreeCAD as App\n"
                "p = App.ParamGet(%r)\n"
                "p.SetBool('Evaluate', True)\n"
                "for k, v in %r.items():\n"
                "    p.SetInt(k, v) if isinstance(v, int) else p.SetString(k, v)\n"
                "d = App.newDocument('Formulas')\n"
                "o = d.addObject('App::FeaturePython', 'Owner')\n"
                "for i in range(3):\n"
                "    print('ANSWER', App.ExpressionSandbox.evaluate(o, '%%d + 1' %% i))\n"
                "print('ROUTED', App.ExpressionSandbox.routed())\n" % (PARAMS, settings)
            )
        home = tempfile.mkdtemp(prefix="home-", dir=self.scratch)
        env = dict(os.environ, FREECAD_USER_HOME=home)
        for key in ("FCX_PYODIDE", "FCX_PYODIDE_WHEEL", "FCX_PYODIDE_USER"):
            env.pop(key, None)
        # named after the program; Windows has no link by FreeCAD's name beside it
        end = ".exe" if sys.platform == "win32" else ""
        for name in (FreeCAD.ConfigGet("ExeName"), "FreeCAD"):
            exe = os.path.join(FreeCAD.getHomePath(), "bin", name + "Cmd" + end)
            if os.path.isfile(exe):
                break
        else:
            self.skipTest("no command program beside this one")
        run = subprocess.run(
            [exe, script],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            env=env,
            timeout=120,
        )
        said = run.stdout.decode("utf-8", "replace")
        self.assertEqual(said.count("ANSWER"), 3, said)
        return said, "ROUTED True" in said

    def test_a_guest_of_these_sources_says_nothing(self):
        said, routed = self._with_guest_of({})
        self.assertTrue(routed, said)
        self.assertNotIn("Formulas", said)

    def test_a_guest_of_other_sources_is_told(self):
        stamp = FreeCAD.ExpressionSandbox.surfaceVersion()["sources"]
        said, routed = self._with_guest_of({stamp: "0" * 64})
        self.assertTrue(routed, said)
        self.assertEqual(said.count("Formulas may give other results"), 1, said)
        self.assertNotIn("without the sandbox", said)

    def test_a_guest_with_other_members_is_refused(self):
        members = FreeCAD.ExpressionSandbox.surfaceVersion()["hash"]
        said, routed = self._with_guest_of({members: "0" * 64})
        self.assertFalse(routed, said)
        self.assertEqual(said.count("Formulas run without the sandbox"), 1, said)
        self.assertIn("belongs to another version", said)

    # What a guest that is held does when asked which version it is: the
    # real module is loaded, and its answer waits. As the package of the
    # module's name, which an import takes before the module beside it.
    HELD = (
        "import importlib.util, os, sys, time\n"
        "_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n"
        "_so = [n for n in os.listdir(_dir) if n.startswith('_fcx_image.') and n.endswith('.so')]\n"
        "_spec = importlib.util.spec_from_file_location('_fcx_image', os.path.join(_dir, _so[0]))\n"
        "_real = importlib.util.module_from_spec(_spec)\n"
        "_spec.loader.exec_module(_real)\n"
        "sys.modules['_fcx_image'] = _real\n"
        "_fcx = __import__('_fcx')\n"
        "_surface = _fcx.surface\n"
        "def _held():\n"
        "    end = time.monotonic() + %d\n"
        "    while time.monotonic() < end:\n"
        "        pass\n"
        "    return _surface()\n"
        "_fcx.surface = _held\n"
    )

    def _with_guest_held(self, seconds):
        """What the Report view says as formulas run with the guest that
        waits so long before it says which version it is, given 300 ms and
        300 more; and whether they ran in it."""
        mirror = self._staged_runtime()
        if not mirror:
            self.skipTest("no pinned pyodide distribution on this box")
        wheel = FreeCAD.ExpressionSandbox.imageInfo()["image"]
        name = os.path.join(self.scratch, "held-%d" % seconds, os.path.basename(wheel))
        os.makedirs(os.path.dirname(name))
        with zipfile.ZipFile(wheel) as old, zipfile.ZipFile(name, "w") as new:
            for item in old.infolist():
                if not item.filename.endswith("RECORD"):
                    new.writestr(item, old.read(item), zipfile.ZIP_DEFLATED)
            new.writestr("_fcx_image/__init__.py", self.HELD % seconds)
        return self._formulas_run(
            {"PyodideDir": mirror, "PyodideWheel": name, "BudgetMs": 300, "GraceMs": 300}
        )

    def test_a_guest_that_gives_no_answer_did_not_start(self):
        # A guest that is held before it says which version it is, far
        # longer than the time it is given: that is a sandbox that did not
        # start, and no part of another version of the program. The guest
        # is MADE to wait: that it needs more than a millisecond by itself
        # is nothing a fast box keeps to (register 1056).
        # The same guest not held answers, and the formulas run in it: so
        # it is the wait that the other one fails by
        said, routed = self._with_guest_held(0)
        self.assertTrue(routed, said)
        self.assertNotIn("Formulas run without the sandbox", said)
        said, routed = self._with_guest_held(60)
        self.assertFalse(routed, said)
        self.assertEqual(said.count("Formulas run without the sandbox"), 1, said)
        self.assertIn("it did not start, see the lines before", said)
        self.assertNotIn("belongs to another version", said)
        before = said[: said.index("Formulas run without the sandbox")]
        self.assertIn("gave no answer", before)

    def test_no_runtime_is_told(self):
        nothing = os.path.join(self.scratch, "nothing")
        said, routed = self._formulas_run({"PyodideDir": nothing})
        self.assertFalse(routed, said)
        self.assertEqual(said.count("Formulas run without the sandbox"), 1, said)
        self.assertIn("not installed", said)

    def test_install_runtime_locally_then_a_package(self):
        source = os.environ.get("FCX_PYODIDE_CORE_TARBALL") or self._staged_runtime()
        if not source:
            self.skipTest("no pinned pyodide distribution on this box")
        mirror = self._staged_runtime()
        version = self.p.default_version()

        # a wrong-hash source is refused before anything moves into place
        bad = os.path.join(self.scratch, "bad-source")
        shutil.copytree(mirror or os.path.dirname(source), bad)
        with open(os.path.join(bad, "pyodide-lock.json"), "ab") as f:
            f.write(b"\n")
        with self.assertRaises(self.p.VerificationError):
            self.p.install_runtime(version, source=bad)
        self.assertEqual(self.p.layout()["installed"], [])

        target = self.p.install_runtime(version, source=source)
        self.assertEqual(target, os.path.join(self.scratch, "Pyodide", version))
        self.assertEqual(FreeCAD.ExpressionSandbox.pyodideVerify(target), "")
        installed, current = self.p.list_runtimes()
        self.assertEqual(installed, [version])
        self.assertEqual(current, version)
        # the host now resolves the installed runtime FIRST
        info = FreeCAD.ExpressionSandbox.imageInfo()
        self.assertEqual(info["stdlib"], target)
        self.assertTrue(FreeCAD.ExpressionSandbox.available(), "the installed runtime did not boot")

        if not mirror:
            self.skipTest("no local package mirror on this box")
        lock = json.load(open(os.path.join(target, "pyodide-lock.json"), "rb"))
        numpy_file = lock["packages"]["numpy"]["file_name"]
        if not os.path.isfile(os.path.join(mirror, numpy_file)):
            self.skipTest("no numpy wheel in the mirror")

        doc = FreeCAD.newDocument("SandboxPyodide")
        try:
            obj = doc.addObject("App::FeaturePython", "Owner")
            self.prefs.set_bool("Evaluate", True)
            opts = (
                FreeCAD.ExpressionSandbox.OptionCallFrame
                | FreeCAD.ExpressionSandbox.OptionPythonMode
            )
            src = "import numpy; float(numpy.sqrt(4.0))"
            # before: the offer, as a ModuleNotFoundError naming the install
            with self.assertRaises(Exception) as cm:
                FreeCAD.ExpressionSandbox.evaluate(obj, src, opts)
            self.assertIn("can install numpy", str(cm.exception))
            pending = [
                r
                for r in FreeCAD.ExpressionSecurity.pending()
                if r["permission"] == "pkg.install" and r["target"] == "numpy"
            ]
            self.assertEqual(len(pending), 1, pending)
            self.assertEqual(pending[0]["object"], "Owner")

            # the install, from the mirror
            order = self.p.install_package("numpy", source=mirror)
            self.assertEqual(order, ["numpy"])
            self.assertEqual(self.p.list_packages(), {"numpy": lock["packages"]["numpy"]["version"]})
            self.assertTrue(
                os.path.isfile(os.path.join(self.p.layout()["packages"], numpy_file))
            )
            m = self.p.manifest()
            self.assertEqual(m["load_order"], ["numpy"])
            self.assertEqual(m["abi"], FreeCAD.ExpressionSandbox.pyodideAbi(target))
            # the install satisfied the request
            self.assertFalse(
                [
                    r
                    for r in FreeCAD.ExpressionSecurity.pending()
                    if r["permission"] == "pkg.install" and r["target"] == "numpy"
                ]
            )
            # already there: nothing more to do
            self.assertEqual(self.p.install_package("numpy", source=mirror), [])

            # after: the value, from a guest that booted with the package
            value = FreeCAD.ExpressionSandbox.evaluate(obj, src, opts)
            self.assertAlmostEqual(float(value), 2.0)

            self.p.remove_package("numpy")
            self.assertEqual(self.p.list_packages(), {})
        finally:
            for r in FreeCAD.ExpressionSecurity.pending():
                if r["permission"] == "pkg.install":
                    FreeCAD.ExpressionSecurity.clearPending(
                        r["principal"], "pkg.install", r["target"]
                    )
            FreeCAD.closeDocument(doc.Name)

        self.p.remove_runtime(version)
        self.assertEqual(self.p.list_runtimes(), ([], ""))
