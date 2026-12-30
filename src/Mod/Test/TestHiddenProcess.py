# SPDX-License-Identifier: LGPL-2.1-or-later
"""freecad.hiddenprocess: the programs FreeCAD starts get no console window
of their own on Windows (CREATE_NO_WINDOW), where FreeCAD itself has none.

Headless: subprocess.Popen is replaced by a recorder, so nothing is started,
and the system (Windows or not, a console or not) is stood in for, so every
case runs on every system.
  - the helper's rule;
  - each converted site, run as far as its program's start, with the flags it
    passed;
  - the files converted, read: none of them starts a program past the helper.
"""

import ast
import io
import os
import subprocess
import tempfile
import unittest

from freecad import hiddenprocess

NO_WINDOW = hiddenprocess.CREATE_NO_WINDOW


class _Recorder:
    """Stands in for subprocess.Popen: records the call, starts nothing."""

    calls = []

    def __init__(self, args, **kwargs):
        _Recorder.calls.append((args, kwargs))
        self.args = args
        self.pid = 0
        self.returncode = 0
        text = any(kwargs.get(k) for k in ("text", "universal_newlines", "encoding", "errors"))
        self._empty = "" if text else b""
        self.stdin = None
        self.stdout = io.StringIO() if text else io.BytesIO()
        self.stderr = io.StringIO() if text else io.BytesIO()

    def communicate(self, input=None, timeout=None):
        return (self._empty, self._empty)

    def wait(self, timeout=None):
        return 0

    def poll(self):
        return 0

    def kill(self):
        pass

    terminate = kill

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


class _Quiet:
    """Stands in for FreeCAD.Console in a module that reports as it goes."""

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class _System:
    """Stands in for the system: Windows or not, a console or not."""

    def __init__(self, windows, console=False):
        self.windows = windows
        self.console = console

    def __enter__(self):
        self.saved = (hiddenprocess._windows, hiddenprocess._hasConsole, subprocess.Popen)
        hiddenprocess._windows = self.windows
        hiddenprocess._hasConsole = lambda: self.console
        subprocess.Popen = _Recorder
        _Recorder.calls = []
        return _Recorder.calls

    def __exit__(self, *args):
        hiddenprocess._windows, hiddenprocess._hasConsole, subprocess.Popen = self.saved
        return False


def _flags(calls):
    return [kwargs.get("creationflags", 0) or 0 for _args, kwargs in calls]


class TheRule(unittest.TestCase):
    def testWithoutAConsoleOnWindowsNoWindow(self):
        for start in (hiddenprocess.run, hiddenprocess.call, hiddenprocess.check_output):
            with _System(windows=True) as calls:
                start(["prog"])
            self.assertEqual(_flags(calls), [NO_WINDOW], start.__name__)
        with _System(windows=True) as calls:
            hiddenprocess.Popen(["prog"])
        self.assertEqual(_flags(calls), [NO_WINDOW])

    def testTheCallersFlagsAreKept(self):
        below = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200)
        with _System(windows=True) as calls:
            hiddenprocess.run(["prog"], creationflags=below)
        self.assertEqual(_flags(calls), [below | NO_WINDOW])

    def testAConsoleAskedForIsLeftAlone(self):
        for asked in (0x10, 0x08):  # CREATE_NEW_CONSOLE, DETACHED_PROCESS
            with _System(windows=True) as calls:
                hiddenprocess.run(["prog"], creationflags=asked)
            self.assertEqual(_flags(calls), [asked])

    def testWithAConsoleItIsShared(self):
        with _System(windows=True, console=True) as calls:
            hiddenprocess.run(["prog"])
        self.assertEqual(calls[0][1].get("creationflags"), None)

    def testElsewhereAStraightPassThrough(self):
        with _System(windows=False) as calls:
            hiddenprocess.run(["prog"], cwd="/x", env={"A": "1"})
        self.assertEqual(calls[0][0], ["prog"])
        self.assertNotIn("creationflags", calls[0][1])
        self.assertEqual(calls[0][1]["cwd"], "/x")

    def testTheGivenArgumentsAreNotChanged(self):
        given = {"cwd": "/x"}
        saved = hiddenprocess._windows, hiddenprocess._hasConsole
        try:
            hiddenprocess._windows, hiddenprocess._hasConsole = True, lambda: True
            self.assertNotIn("creationflags", hiddenprocess.hidden(given))
            hiddenprocess._hasConsole = lambda: False
            self.assertEqual(hiddenprocess.hidden(given)["creationflags"], NO_WINDOW)
        finally:
            hiddenprocess._windows, hiddenprocess._hasConsole = saved
        self.assertEqual(given, {"cwd": "/x"})


class TheSites(unittest.TestCase):
    """Each converted site, run up to its program's start, on a stood-in
    Windows without a console (the flag) and elsewhere (none)."""

    def check(self, label, start, count=1):
        for windows, want in ((True, NO_WINDOW), (False, 0)):
            with _System(windows=windows) as calls:
                start()
            self.assertEqual(len(calls), count, "%s: programs started" % label)
            self.assertEqual(_flags(calls), [want] * count, "%s, windows=%s" % (label, windows))

    def testVideoExport(self):
        from freecad import videoexport

        saved = videoexport._ffmpeg, videoexport._ffmpegEncoders
        videoexport._ffmpeg = lambda: "ffmpeg"
        try:

            def probe():
                videoexport._ffmpegEncoders = None
                videoexport._ffmpegHas("libx264")

            self.check("videoexport, the encoder probe", probe)
            self.check(
                "videoexport, the encode",
                lambda: videoexport._encodeFfmpeg("out.mp4", "f_%05d.png", 10, "libx264"),
            )
        finally:
            videoexport._ffmpeg, videoexport._ffmpegEncoders = saved

    def testVideoExportNeverReadsInput(self):
        """Every ffmpeg the video export starts is told -nostdin and given
        no input, on Windows as elsewhere: one that takes the terminal stops
        when FreeCAD is a background job of it, and FreeCAD waits for ever
        (843)."""
        from freecad import videoexport

        saved = videoexport._ffmpeg, videoexport._ffmpegEncoders
        videoexport._ffmpeg = lambda: "ffmpeg"
        try:

            def probe():
                videoexport._ffmpegEncoders = None
                videoexport._ffmpegHas("libx264")

            starts = [
                ("the encoder probe", probe),
                (
                    "an mp4",
                    lambda: videoexport._encodeFfmpeg("o.mp4", "f_%05d.png", 10, "libopenh264"),
                ),
                (
                    "a webm",
                    lambda: videoexport._encodeFfmpeg("o.webm", "f_%05d.png", 10, "libsvtav1"),
                ),
                (
                    "a gif",
                    lambda: videoexport._encodeFfmpeg("o.gif", "f_%05d.png", 10, None, gif=True),
                ),
            ]
            for label, start in starts:
                for windows in (True, False):
                    with _System(windows=windows) as calls:
                        start()
                    self.assertEqual(len(calls), 1, label)
                    args, kwargs = calls[0]
                    what = "%s, windows=%s: %s" % (label, windows, args)
                    self.assertEqual(args[:2], ["ffmpeg", "-nostdin"], what)
                    self.assertIs(kwargs.get("stdin"), subprocess.DEVNULL, what)
        finally:
            videoexport._ffmpeg, videoexport._ffmpegEncoders = saved

    def testMystran(self):
        try:
            from femsolver.mystran import tasks
        except ImportError as e:
            self.skipTest("no FEM: %s" % e)

        class Settings:
            @staticmethod
            def get_binary(name):
                return "mystran"

        saved = tasks.settings, getattr(tasks, "_inputFileName", None)
        tasks.settings = Settings
        tasks._inputFileName = "model"
        try:

            def solve():
                task = tasks.Solve()
                task.directory = tempfile.gettempdir()
                task.pushStatus = lambda *args: None
                task.run()

            self.check("mystran", solve)
        finally:
            tasks.settings, tasks._inputFileName = saved

    def testDwg(self):
        try:
            import importDWG
        except ImportError as e:
            self.skipTest("no Draft: %s" % e)

        class Params:
            conv = 1

            @classmethod
            def get_param(cls, name, *args, **kwargs):
                return cls.conv

        saved = (
            importDWG.params,
            importDWG.FCC,
            importDWG.get_libredwg_converter,
            importDWG.get_qcad_converter,
        )
        importDWG.params = Params
        importDWG.FCC = _Quiet()
        importDWG.get_libredwg_converter = lambda typ: "C:/LibreDWG/" + typ + ".exe"
        importDWG.get_qcad_converter = lambda: "C:/QCAD/dwg2dwg.bat"
        # the conversion's folders made under one of the test's own
        mkdtemp = tempfile.mkdtemp
        base = tempfile.TemporaryDirectory()
        tempfile.mkdtemp = lambda *args, **kwargs: mkdtemp(dir=base.name)
        try:
            for conv, name in ((1, "LibreDWG"), (3, "QCAD")):
                Params.conv = conv
                self.check(name + ", DWG to DXF", lambda: importDWG.convertToDxf("C:/in/a.dwg"))
                self.check(
                    name + ", DXF to DWG",
                    lambda: importDWG.convertToDwg("C:/in/a.dxf", "C:/out/a.dwg"),
                )
        finally:
            tempfile.mkdtemp = mkdtemp
            base.cleanup()
            (
                importDWG.params,
                importDWG.FCC,
                importDWG.get_libredwg_converter,
                importDWG.get_qcad_converter,
            ) = saved

    def testDrawingPatterns(self):
        try:
            import DrawingPatterns
        except ImportError as e:
            self.skipTest("no Drawing: %s" % e)
        import shutil

        name = sorted(DrawingPatterns.getPatternNames())[0]
        asked = []
        saved = shutil.which

        def which(program, *args, **kwargs):
            asked.append(program)
            return "C:/ImageMagick/" + program + ".exe"

        shutil.which = which
        made = []
        try:

            def swatch():
                path = DrawingPatterns.buildFileSwatch(name, png=True)
                made.append(os.path.splitext(path)[0] + ".svg")

            self.check("DrawingPatterns", swatch)
        finally:
            shutil.which = saved
            for path in made:
                if os.path.isfile(path):
                    os.remove(path)
        # ImageMagick's own program; on Windows never a bare "convert"
        self.assertEqual(asked[0], "magick")
        if os.name == "nt":
            self.assertNotIn("convert", asked)


# The files whose program starts go through the helper, as the repository
# names them; "tests/gui" stands for every script there.
CONVERTED = [
    "src/Ext/freecad/videoexport.py",
    "src/Mod/Fem/femsolver/mystran/tasks.py",
    "src/Mod/Draft/importDWG.py",
    "src/Mod/AddonManager/addonmanager_devmode.py",
    "src/Mod/Drawing/DrawingPatterns.py",
    "scripts/sandbox-gui-gate.py",
    "scripts/transaction-log-guide-shots.py",
    "scripts/wasm-viewer-source.py",
    "tests/gui",
]

DIRECT = {
    ("subprocess", "Popen"),
    ("subprocess", "run"),
    ("subprocess", "call"),
    ("subprocess", "check_call"),
    ("subprocess", "check_output"),
    ("subprocess", "getoutput"),
    ("subprocess", "getstatusoutput"),
    ("os", "system"),
    ("os", "popen"),
}


def _sourceRoot():
    """The source tree this build came from, found upwards from the build's
    copy of this file (absent in an installed program)."""
    folder = os.path.dirname(os.path.abspath(__file__))
    for _ in range(8):
        folder = os.path.dirname(folder)
        if os.path.isfile(os.path.join(folder, "src", "Ext", "freecad", "hiddenprocess.py")):
            return folder
    return None


class TheFiles(unittest.TestCase):
    def testNoStartPastTheHelper(self):
        root = _sourceRoot()
        if root is None:
            self.skipTest("no source tree beside this build")
        files = []
        for rel in CONVERTED:
            path = os.path.join(root, *rel.split("/"))
            if os.path.isdir(path):
                names = sorted(f for f in os.listdir(path) if f.endswith(".py"))
                files += [os.path.join(path, f) for f in names]
            else:
                files.append(path)
        found = []
        for path in files:
            with open(path, encoding="utf-8") as f:
                tree = ast.parse(f.read(), path)
            for node in ast.walk(tree):
                func = getattr(node, "func", None)
                if (
                    isinstance(node, ast.Call)
                    and isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and (func.value.id, func.attr) in DIRECT
                ):
                    found.append(
                        "%s:%d %s.%s"
                        % (os.path.relpath(path, root), node.lineno, func.value.id, func.attr)
                    )
        self.assertEqual(found, [], "programs started past freecad.hiddenprocess")
