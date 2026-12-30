# SPDX-License-Identifier: LGPL-2.1-or-later
#
# DO NOT RUN THIS AGAINST A PROGRAM OLDER THAN THE FIX IT TESTS (getCustomPaths
# making a missing FREECAD_USER_HOME, 2026-11-30). Such a program falls back
# to the default profile, and on the mini one run of this file's first
# version rewrote the account's real user.cfg and system.cfg. The guards
# below are meant to hold even then; they are not to be tested that way.
"""FREECAD_USER_HOME, _DATA and _TEMP never fall back to the default profile
(App/Application.cpp, getCustomPaths). A variable that is set and names a
folder that does not exist was cleared without a word, and the run read and
wrote the real profile; now the folder is made, and one that cannot be made
ends the start with an error naming the variable and the path.

Run headless with:  FreeCADCmd -t UserPaths

Each case starts a console program of its own, and is written so that the
old fallback -- or a program that regressed to it -- cannot write the settings
of whoever runs it:
  - a child that might fall back is given its parameter files by name
    (-u, -s) in the scratch root, so whatever folders it ends up with, its
    user.cfg and system.cfg are not the default ones. NOT ENOUGH ALONE was
    the first version's os._exit(0): run against the program before the fix
    on the mini (2026-11-30), the two falling-back children rewrote the
    account's own ~/Library/Preferences/Thundereal/user.cfg and system.cfg
    though they ended by os._exit -- a console start writes them too;
  - it ends with os._exit(0) and says which folders it was given; only when
    they are proven to be under the scratch root does a second child, given
    no -u, end normally and write its user.cfg in the home;
  - on Linux and Windows the default profile is also pointed into the
    scratch root (HOME and XDG_*, APPDATA / LOCALAPPDATA) where the platform
    honours them; on macOS Qt finds it from the account, not from HOME;
  - the default user.cfg, as Qt finds it, is looked at (time and size)
    before and after each case, and a change fails the case.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import FreeCAD

from Document import consoleExe

REPORT = (
    "import FreeCAD, json, os\n"
    "with open(%r, 'w') as f:\n"
    "    json.dump({'config': FreeCAD.getUserConfigDir(),\n"
    "               'data': FreeCAD.getUserAppDataDir(),\n"
    "               'temp': FreeCAD.getTempPath()}, f)\n"
    "os._exit(0)\n"
)


def realDefaults():
    """The default user.cfg and system.cfg of this account, as the program
    finds them with no variable set -- read, never written"""
    from PySide import QtCore

    loc = QtCore.QStandardPaths.writableLocation(
        QtCore.QStandardPaths.StandardLocation.GenericConfigLocation
    )
    vendor = FreeCAD.ConfigGet("ExeVendor")
    name = FreeCAD.ConfigGet("ExeName")
    found = []
    for sub in (os.path.join(vendor, name), name, vendor):
        for cfg in ("user.cfg", "system.cfg"):
            path = os.path.join(loc, sub, cfg)
            if os.path.isfile(path) and path not in found:
                found.append(path)
    return found


def stamp(path):
    """sha256, size and time of `path`; None when there is none"""
    import hashlib

    if not os.path.isfile(path):
        return None
    with open(path, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    st = os.stat(path)
    return (digest, st.st_size, st.st_mtime_ns)


def inside(path, root):
    path = os.path.normcase(os.path.realpath(path))
    root = os.path.normcase(os.path.realpath(root))
    return path == root or path.startswith(root + os.sep)


class UserPathCases(unittest.TestCase):
    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.fail("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="fc-userpaths-")
        self.real = realDefaults()
        self.realBefore = [stamp(p) for p in self.real]
        # The default profile moved into the scratch root where the platform
        # lets an environment variable move it.
        fake = os.path.join(self.root, "default-home")
        os.makedirs(fake)
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP")
        }
        self.env.update(
            HOME=fake,
            XDG_CONFIG_HOME=os.path.join(fake, "config"),
            XDG_DATA_HOME=os.path.join(fake, "data"),
            XDG_CACHE_HOME=os.path.join(fake, "cache"),
        )
        if sys.platform == "win32":
            self.env.update(
                APPDATA=os.path.join(fake, "AppData", "Roaming"),
                LOCALAPPDATA=os.path.join(fake, "AppData", "Local"),
            )
        self.fake = fake

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        self.assertEqual(
            [stamp(p) for p in self.real],
            self.realBefore,
            "THE ACCOUNT'S OWN DEFAULT PROFILE WAS WRITTEN: %s" % self.real,
        )

    def start(self, code, guard=True, **variables):
        """the console program on `code`; `guard` names its parameter files
        in the scratch root (-u, -s), for a child that may fall back"""
        env = dict(self.env)
        env.update(variables)
        args = [self.exe]
        if guard:
            n = len(os.listdir(self.root))
            args += [
                "-u",
                os.path.join(self.root, "guard-user-%d.cfg" % n),
                "-s",
                os.path.join(self.root, "guard-system-%d.cfg" % n),
            ]
        return subprocess.run(
            args + ["-c", code],
            env=env,
            capture_output=True,
            timeout=300,
        )

    def report(self, **variables):
        out = os.path.join(self.root, "paths-%d.json" % len(os.listdir(self.root)))
        done = self.start(REPORT % out, **variables)
        self.assertEqual(done.returncode, 0, (done.stdout[-2000:], done.stderr[-2000:]))
        with open(out) as f:
            return json.load(f)

    def testNamesOfAnyLettersOnTheCommandLine(self):
        """Files, options and code with letters of one code page, and such as no code page of
        Windows has together (register 1460)"""
        for name in ("M\u00fcller", "\u0394\u94a2"):
            with self.subTest(ascii(name)):
                folder = os.path.join(self.root, name)
                os.mkdir(folder)
                out = os.path.join(folder, "said.json")
                script = os.path.join(folder, name + ".py")
                with open(script, "w", encoding="utf-8") as f:
                    f.write("import json, sys\njson.dump(%r, open(%r, 'w'))\n" % (name, out))
                user = os.path.join(folder, "user.cfg")
                done = subprocess.run(
                    [self.exe, "-u", user, "-s", os.path.join(folder, "system.cfg"), script],
                    env=self.env,
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=300,
                )
                said = (done.stdout + done.stderr).decode("utf-8", "replace")
                self.assertTrue(os.path.isfile(out), said[-2000:])
                with open(out) as f:
                    self.assertEqual(json.load(f), name)
                self.assertTrue(os.path.isfile(user), said[-2000:])

                out = os.path.join(folder, "code.json")
                self.start("import json; json.dump('%s', open(%r, 'w'))" % (name, out))
                with open(out) as f:
                    self.assertEqual(json.load(f), name)

    def testAHomeNotMadeYetIsMadeAndHoldsTheSettings(self):
        home = os.path.join(self.root, "not", "made", "yet")
        self.assertFalse(os.path.exists(home))
        paths = self.report(FREECAD_USER_HOME=home)
        self.assertTrue(os.path.isdir(home), "FREECAD_USER_HOME was not made: %s" % home)
        for key in ("config", "data", "temp"):
            self.assertTrue(
                inside(paths[key], home),
                "the %s folder %s is not under FREECAD_USER_HOME %s" % (key, paths[key], home),
            )
        # Proven isolated: now a run that ends normally, and writes its
        # settings back.
        done = self.start("import FreeCAD\n", guard=False, FREECAD_USER_HOME=home)
        self.assertEqual(done.returncode, 0, (done.stdout[-2000:], done.stderr[-2000:]))
        self.assertTrue(
            os.path.isfile(os.path.join(paths["config"], "user.cfg")),
            "no user.cfg in %s: %r" % (paths["config"], os.listdir(paths["config"])),
        )
        written = [
            os.path.join(d, f) for d, _, fs in os.walk(self.fake) for f in fs if f == "user.cfg"
        ]
        self.assertEqual(written, [], "a user.cfg was written in the default profile")

    def testADataAndTempNotMadeYetAreMade(self):
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        data = os.path.join(self.root, "data", "not", "made")
        temp = os.path.join(self.root, "temp", "not", "made")
        paths = self.report(FREECAD_USER_HOME=home, FREECAD_USER_DATA=data, FREECAD_USER_TEMP=temp)
        self.assertTrue(inside(paths["data"], data), (paths["data"], data))
        self.assertTrue(inside(paths["temp"], temp), (paths["temp"], temp))

    def testAHomeThatCannotBeMadeEndsTheStartNamingIt(self):
        blocked = os.path.join(self.root, "a-file")
        with open(blocked, "w") as f:
            f.write("in the way\n")
        home = os.path.join(blocked, "home")
        out = os.path.join(self.root, "reached.json")
        # Made first: a program that clears a folder that does not exist
        # would otherwise fall back for these too.
        for name in ("guard-data", "guard-temp"):
            os.makedirs(os.path.join(self.root, name))
        done = self.start(
            REPORT % out,
            FREECAD_USER_HOME=home,
            FREECAD_USER_DATA=os.path.join(self.root, "guard-data"),
            FREECAD_USER_TEMP=os.path.join(self.root, "guard-temp"),
        )
        said = (done.stdout + done.stderr).decode("utf-8", "replace")
        self.assertNotEqual(done.returncode, 0, said[-2000:])
        self.assertFalse(os.path.exists(out), "the program started on another profile: " + said)
        self.assertIn("FREECAD_USER_HOME", said)
        self.assertIn(os.path.normcase(home), os.path.normcase(said))

    def testAnEmptyVariableIsNotSet(self):
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        paths = self.report(FREECAD_USER_HOME=home, FREECAD_USER_DATA="")
        self.assertTrue(inside(paths["data"], home), (paths["data"], home))


OWN = (
    "import FreeCAD, hashlib, json, os\n"
    "def stamp(p):\n"
    "    with open(p, 'rb') as f:\n"
    "        return [hashlib.sha256(f.read()).hexdigest(), os.stat(p).st_mtime_ns]\n"
    "with open(%r, 'w') as f:\n"
    "    json.dump([stamp(FreeCAD.ConfigGet('UserParameter')),\n"
    "               stamp(FreeCAD.ConfigGet('SystemParameter'))], f)\n"
    "os._exit(0)\n"
)


class ParameterFileCases(unittest.TestCase):
    """A start reads its parameter files and does not write them; a normal
    end still saves (App/Application.cpp, the constructor's
    RefreshParameterSet(false), 2026-11-30). On scratch files named by -u and
    -s, with DATA and TEMP of the scratch root: no default profile."""

    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.fail("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="fc-paramfiles-")
        home = os.path.join(self.root, "home")
        os.makedirs(home)
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP")
        }
        self.env["FREECAD_USER_HOME"] = home
        self.user = os.path.join(self.root, "user.cfg")
        self.system = os.path.join(self.root, "system.cfg")
        self.real = realDefaults()
        self.realBefore = [stamp(p) for p in self.real]
        # Made by a normal end, which saves them
        done = self.start("import FreeCAD\n")
        self.assertEqual(done.returncode, 0, (done.stdout[-2000:], done.stderr[-2000:]))
        self.assertTrue(os.path.isfile(self.user) and os.path.isfile(self.system))

    def tearDown(self):
        for path in (self.user, self.system):
            if os.path.exists(path):
                os.chmod(path, 0o644)
        shutil.rmtree(self.root, ignore_errors=True)
        self.assertEqual(
            [stamp(p) for p in self.real],
            self.realBefore,
            "THE ACCOUNT'S OWN DEFAULT PROFILE WAS WRITTEN: %s" % self.real,
        )

    def start(self, code):
        return subprocess.run(
            [self.exe, "-u", self.user, "-s", self.system, "-c", code],
            env=self.env,
            capture_output=True,
            timeout=300,
        )

    def files(self):
        out = []
        for path in (self.user, self.system):
            with open(path, "rb") as f:
                import hashlib

                out.append([hashlib.sha256(f.read()).hexdigest(), os.stat(path).st_mtime_ns])
        return out

    def testAStartDoesNotWriteItsParameterFiles(self):
        before = self.files()
        seen = os.path.join(self.root, "seen.json")
        done = self.start(OWN % seen)
        self.assertEqual(done.returncode, 0, (done.stdout[-2000:], done.stderr[-2000:]))
        with open(seen) as f:
            inside = json.load(f)
        self.assertEqual(inside, before, "the files changed during the start")
        self.assertEqual(self.files(), before, "the files changed by the time the start ended")

    def testANormalEndStillSaves(self):
        before = self.files()
        done = self.start(
            "import FreeCAD\nFreeCAD.ParamGet('User parameter:Test').SetInt('X', 3)\n"
        )
        self.assertEqual(done.returncode, 0, (done.stdout[-2000:], done.stderr[-2000:]))
        after = self.files()
        self.assertNotEqual(after[0], before[0], "the user parameters were not saved at the end")
        with open(self.user, "rb") as f:
            self.assertIn(b'Name="X"', f.read())

    def testAStartOnReadOnlyFilesSaysNothing(self):
        for path in (self.user, self.system):
            os.chmod(path, 0o444)
        done = self.start("import os\nos._exit(0)\n")
        said = (done.stdout + done.stderr).decode("utf-8", "replace")
        self.assertEqual(done.returncode, 0, said[-2000:])
        self.assertNotIn("parameter file", said.lower(), said[-2000:])
        self.assertNotIn("error", said.lower(), said[-2000:])


TINY = (
    "import json, os, subprocess, unittest\n"
    "import FreeCAD\n"
    "from freecad import worker\n"
    "def where(doc, inputs, out):\n"
    "    return {'config': FreeCAD.getUserConfigDir(), 'pid': os.getpid()}\n"
    "worker.register('testrun.where', where)\n"
    "class Tiny(unittest.TestCase):\n"
    "    def testWhereItRuns(self):\n"
    "        child = subprocess.run([%r, '-c', %r], capture_output=True, timeout=300)\n"
    "        doc = FreeCAD.newDocument('TestRunHome')\n"
    "        group = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Workers')\n"
    "        group.SetInt('Workers', 1)\n"
    "        pool = FreeCAD.workerPool(doc)\n"
    "        found = {}\n"
    "        if pool.start():\n"
    "            job = pool.submit('testrun.where', {}, module=__name__)\n"
    "            if job > 0 and pool.wait(120):\n"
    "                found = pool.result(job).get('Output') or {}\n"
    "        found.setdefault('reason', pool.info().get('Reason', ''))\n"
    "        FreeCAD.closeDocument(doc.Name)\n"
    "        with open(%r, 'w') as f:\n"
    "            json.dump({'config': FreeCAD.getUserConfigDir(),\n"
    "                       'home': os.environ.get('FREECAD_USER_HOME', ''),\n"
    "                       'own': os.environ.get('FC_TEST_OWN_HOME', ''),\n"
    "                       'child': child.returncode,\n"
    "                       'worker': found, 'pid': os.getpid()}, f)\n"
)

CHILD = (
    "import FreeCAD, json\n"
    "with open(%r, 'w') as f:\n"
    "    json.dump({'config': FreeCAD.getUserConfigDir()}, f)\n"
)


class TestRunCases(unittest.TestCase):
    """A Python suite run (-t) given no profile of its own -- no
    FREECAD_USER_HOME, not both -u and -s -- makes a home of its own and
    removes it at the end; before, it read and wrote the account's own
    user.cfg and system.cfg (register 320, the mini 2026-12-10). The default
    profile is pointed into the scratch root where the platform lets an
    environment variable move it: XDG_CONFIG_HOME on Linux, and on macOS
    CFFIXED_USER_HOME, which moves Qt's standard locations (not the CF
    preferences, which a console run does not write). Windows finds
    %APPDATA% by the shell's folder, which no variable moves: there the
    account's own files are guarded by their stamps alone, and a change
    fails the case aloud."""

    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.fail("no console program beside this build")
        self.root = tempfile.mkdtemp(prefix="fc-testrun-")
        self.real = realDefaults()
        self.realBefore = [stamp(p) for p in self.real]
        fake = os.path.join(self.root, "account")
        tmp = os.path.join(self.root, "tmp")
        os.makedirs(fake)
        os.makedirs(tmp)
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in ("FREECAD_USER_HOME", "FREECAD_USER_DATA", "FREECAD_USER_TEMP", "FC_TEST_OWN_HOME")
        }
        self.env.update(
            HOME=fake,
            XDG_CONFIG_HOME=os.path.join(fake, "config"),
            XDG_DATA_HOME=os.path.join(fake, "data"),
            XDG_CACHE_HOME=os.path.join(fake, "cache"),
            TMPDIR=tmp,
            PYTHONPATH=os.pathsep.join([self.root] + [os.environ.get("PYTHONPATH", "")]),
        )
        if sys.platform == "darwin":
            self.env["CFFIXED_USER_HOME"] = fake
        if sys.platform == "win32":
            self.env.update(TEMP=tmp, TMP=tmp)
        self.fake = fake
        self.tmp = tmp

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        self.assertEqual(
            [stamp(p) for p in self.real],
            self.realBefore,
            "THE ACCOUNT'S OWN DEFAULT PROFILE WAS WRITTEN: %s" % self.real,
        )

    @unittest.skipIf(
        sys.platform == "win32",
        "the account's config folder cannot be faked on Windows; a regressed fix would write"
        " the real profile",
    )
    def testASuiteRunGivenNoHomeMakesItsOwn(self):
        # A module name of its own: one named like an installed module would
        # be that module
        name = "fc_testrun_tiny_%d" % os.getpid()
        out = os.path.join(self.root, "where.json")
        grandchild = os.path.join(self.root, "grandchild.json")
        with open(os.path.join(self.root, name + ".py"), "w") as f:
            f.write(TINY % (self.exe, CHILD % grandchild, out))
        done = subprocess.run(
            [self.exe, "-t", name], env=self.env, capture_output=True, timeout=600
        )
        said = (done.stdout + done.stderr).decode("utf-8", "replace")
        self.assertEqual(done.returncode, 0, said[-3000:])
        self.assertIn("Ran 1 test", said, said[-3000:])
        with open(out) as f:
            where = json.load(f)

        home = where["home"]
        self.assertTrue(
            home and inside(home, self.tmp) and os.path.basename(home).startswith("fc-home-"),
            "the run had no home of its own in its temporary folder: %r (%s)" % (where, said[-1500:]),
        )
        self.assertEqual(where["own"], "1", where)
        self.assertTrue(inside(where["config"], home), "its settings: %r" % where)
        self.assertIn(os.path.normcase(home), os.path.normcase(said), "not said: " + said[-1500:])
        self.assertFalse(os.path.exists(home), "the made home was left behind: %s" % home)

        # what the suite starts inherits the made home
        self.assertEqual(where["child"], 0, where)
        with open(grandchild) as f:
            child = json.load(f)
        self.assertTrue(inside(child["config"], home), "a program it started: %r" % child)
        # and a worker it starts: its settings under the made home
        found = where["worker"]
        self.assertTrue(
            found.get("config") and found.get("pid") != where["pid"]
            and inside(found["config"], home),
            "a worker it started: %r" % where,
        )

        # and nothing of the account's: no settings file in the (fake) default
        written = [
            os.path.join(d, f)
            for d, _, fs in os.walk(self.fake)
            for f in fs
            if f in ("user.cfg", "system.cfg")
        ]
        self.assertEqual(written, [], "the default profile was written")
