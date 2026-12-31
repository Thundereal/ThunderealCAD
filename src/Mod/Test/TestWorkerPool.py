# SPDX-License-Identifier: LGPL-2.1-or-later
"""App::WorkerPool on its own (docs/WorkerProcess.md): its lifecycle, a job
handed back exactly once, a worker that dies, a handler that fails or is
unfit, an edit of the design dropping the jobs it reaches and moving the
workers along the log to the next copy.

The kinds below are registered when this module is imported, which a
worker does before its first job of one (module="TestWorkerPool").
"""

import importlib
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile

import FreeCAD as App
from freecad import worker

import ArchiveMembers
from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove

MODULE = "TestWorkerPool"


def _consoleExe():
    """The console program beside this build: named after the running one,
    which a branded build renames (ThunderealCmd), else FreeCADCmd"""
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(App.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


def _echo(doc, inputs, out):
    return {"Echo": inputs, "Pid": os.getpid(), "Document": doc.Name if doc else ""}


def _stay(inputs, seconds):
    """Stays in the job for its "Seconds", or until the file "Until" is there, a minute at most"""
    if "Until" not in inputs:
        time.sleep(inputs.get("Seconds", seconds))
        return
    end = time.time() + 60
    while not os.path.exists(inputs["Until"]) and time.time() < end:
        time.sleep(0.02)


def _sleep(doc, inputs, out):
    _stay(inputs, 0.2)
    return {"Pid": os.getpid()}


def _big(doc, inputs, out):
    return {"Big": "x" * inputs.get("Bytes", 0), "Pid": os.getpid()}


def _fail(doc, inputs, out):
    raise ValueError("asked to fail")


def _unfit(doc, inputs, out):
    raise worker.Unfit("not here")


def _dieOnce(doc, inputs, out):
    """Dies the first time, as a worker can for a reason not the job's"""
    marker = inputs["Marker"]
    if not os.path.exists(marker):
        with open(marker, "w") as f:
            f.write(str(os.getpid()))
        os._exit(3)
    return {"Pid": os.getpid()}


def _crash():
    """Reads memory at 0: a crash in native code, as one in a kernel would be.
    On Windows ctypes runs a call under its own exception handler and raises
    instead; faulthandler's read is not guarded"""
    if os.name == "nt":
        import faulthandler

        faulthandler._read_null()
    import ctypes

    ctypes.string_at(0)


def _alive(pid):
    """Whether process `pid` still runs. On Windows os.kill(pid, 0) is not a
    probe: signal 0 there is CTRL_C_EVENT, sent to the console"""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        try:
            code = wintypes.DWORD()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and (
                code.value == 259  # STILL_ACTIVE
            )
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _fault(doc, inputs, out):
    _crash()


def _read(doc, inputs, out):
    obj = doc.getObject(inputs["Object"])
    return {"Value": getattr(obj, inputs["Property"])}


def _sleepRead(doc, inputs, out):
    _stay(inputs, 0.2)
    return _read(doc, inputs, out)


def _say(doc, inputs, out):
    """Says through the Console what it is given, at the levels given, and
    from another thread if asked"""
    for level, text in inputs.get("Say", []):
        getattr(App.Console, "Print" + level)(text + "\n")
    if inputs.get("Thread"):
        thread = threading.Thread(target=App.Console.PrintWarning, args=(inputs["Thread"] + "\n",))
        thread.start()
        thread.join()
    if inputs.get("Unfit"):
        raise worker.Unfit("not here")
    _stay(inputs, 0)
    return {}


def _volume(doc, inputs, out):
    return {"Volume": doc.getObject(inputs["Object"]).Shape.Volume}


def _names(doc, inputs, out):
    return {"Names": sorted(o.Name for o in doc.Objects), "Pid": os.getpid()}


def _indexed(doc, inputs, out):
    return {"Indexed": doc.Hasher.IndexedNames}


def _guest(doc, inputs, out):
    """How long the worker's sandbox guest took to be there: booted while
    the worker waited for work, or by this (docs/WorkerProcess.md sec 67)"""
    began = time.time()
    up = App.ExpressionSandbox.available()
    return {"Up": up, "Waited": time.time() - began,
            "Boots": App.ExpressionSandbox.bootCount()}


def _param(doc, inputs, out):
    """A parameter as the worker has it: None for one it lacks"""
    group = App.ParamGet(inputs["Group"])
    name = inputs["Name"]
    return {"Pid": os.getpid(),
            "Value": group.GetString(name) if name in group.GetStrings() else None}


def _threadAltStack():
    """The size of the alternate signal stack a thread started now has, 0
    for none (stack_t as each system lays it out: macOS has ss_size before
    ss_flags and SS_DISABLE 4, Linux ss_flags first and SS_DISABLE 2). On
    Windows the room its stack keeps back for the handler, its stack
    guarantee"""
    import ctypes

    if sys.platform == "win32":
        got = []

        def guarantee():
            size = ctypes.c_ulong(0)
            # 0 asks what it is and changes nothing
            ctypes.windll.kernel32.SetThreadStackGuarantee(ctypes.byref(size))
            got.append(size.value)

        thread = threading.Thread(target=guarantee)
        thread.start()
        thread.join()
        return got[0]

    if sys.platform.startswith("linux"):
        disable = 2

        class Stack(ctypes.Structure):
            _fields_ = [("sp", ctypes.c_void_p), ("flags", ctypes.c_int), ("size", ctypes.c_size_t)]

    else:
        disable = 4

        class Stack(ctypes.Structure):
            _fields_ = [("sp", ctypes.c_void_p), ("size", ctypes.c_size_t), ("flags", ctypes.c_int)]

    libc = ctypes.CDLL(None)
    got = []

    def look():
        stack = Stack()
        libc.sigaltstack(None, ctypes.byref(stack))
        got.append(0 if stack.flags & disable else stack.size)

    thread = threading.Thread(target=look)
    thread.start()
    thread.join()
    return got[0]


def _altStack(doc, inputs, out):
    return {"Pid": os.getpid(), "Size": _threadAltStack()}


def _table(doc, inputs, out):
    """The strings of the worker's table spelled inputs["Spelled"], by that
    spelling: None for one it lacks"""
    h = doc.Hasher
    got = {}
    for spelled in inputs["Spelled"]:
        sid = h.getIDBySpelling(spelled)
        got[str(spelled)] = sid.Data if sid else None
    return {"Size": h.Size, "Strings": got}


def _edges(doc, inputs, out):
    return {n: len(doc.getObject(n).Edges) for n in inputs["Objects"]}


def _write(doc, inputs, out):
    with open(out, "w") as f:
        f.write(inputs["Text"])
    return {}


# What each process executed of the Python features below, by name: a
# recompute a worker made leaves this process's count as it was
_executions = {}


class _Counted:
    """A Python feature: its execute() counts where it runs, says which
    process ran it, sleeps when asked, and makes an object when asked"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Input")
        obj.addProperty("App::PropertyInteger", "Result")
        obj.addProperty("App::PropertyInteger", "MadeBy")
        obj.addProperty("App::PropertyFloat", "Sleep")
        obj.addProperty("App::PropertyBool", "MakeOne")
        obj.addProperty("App::PropertyBool", "AddOne")
        obj.Proxy = self

    def execute(self, obj):
        _executions[obj.Name] = _executions.get(obj.Name, 0) + 1
        if obj.Sleep:
            time.sleep(obj.Sleep)
        if obj.MakeOne:
            obj.Document.addObject("App::FeatureTest", "Made")
        if obj.AddOne and "Added" not in obj.PropertiesList:
            obj.addProperty("App::PropertyInteger", "Added", "Extra", "added by execute()")
        if obj.AddOne:
            obj.Added = obj.Input + 7
        obj.Result = obj.Input * 2
        obj.MadeBy = os.getpid()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


class _MadeAtOpen(_Counted):
    """One whose result is made as its document is restored too, and written
    only where it differs, as a view of a page that is kept up to date;
    `Aside`, at the open, is put to 1 and by execute() to 0 again"""

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyString", "Drawn")
        obj.addProperty("App::PropertyInteger", "Aside")

    def make(self, obj):
        drawn = "<%d>" % obj.Input
        if obj.Drawn != drawn:
            obj.Drawn = drawn

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self.make(obj)
        obj.Aside = 1

    def execute(self, obj):
        if obj.Sleep:
            time.sleep(obj.Sleep)
        if obj.Input < 0:
            raise ValueError("less than none")
        self.make(obj)
        obj.Aside = 0


class _CountedShape(_Counted):
    """A _Counted of Part's with a shape, a box as long as its Input, made at
    each execute(). A copy of it is pasted with a shape that has no names of
    its elements yet, which is what makes the paste recompute it (register
    1003): a copy of a _Counted comes whole and waits for nothing"""

    def execute(self, obj):
        super().execute(obj)
        import Part

        obj.Shape = Part.makeBox(max(obj.Input, 1), 1, 1)


class _KeptShape:
    """A Part::FeaturePython whose execute() leaves its Shape alone, after
    sleeping Sleep seconds (docs/WorkerProcess.md sec 107)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyFloat", "Sleep")
        obj.Proxy = self

    def execute(self, obj):
        if obj.Sleep:
            time.sleep(obj.Sleep)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


if not getattr(sys.modules.get("FreeCADGui"), "_worker_stand_in", False):

    class _OnlyHere(_Counted):
        """A Python feature whose class a worker has not got: this module
        has it only where FreeCADGui is not the worker's stand-in -- an
        addon whose import fails in a worker (docs/WorkerProcess.md sec 72)"""


class _Marking:
    """A Python feature whose execute() draws a cosmetic line on the TechDraw
    view it names: the view gives the line its id (371)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLink", "View")
        obj.addProperty("App::PropertyInteger", "Input")
        obj.addProperty("App::PropertyInteger", "MadeBy")
        obj.Proxy = self

    def execute(self, obj):
        if obj.View:
            obj.View.makeCosmeticLine(App.Vector(-5, obj.Input, 0), App.Vector(5, obj.Input, 0))
        obj.MadeBy = os.getpid()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


class _Polygon:
    """A Part Python feature: a face of Sides sides"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Sides")
        obj.addProperty("App::PropertyInteger", "MadeBy")
        obj.Sides = 4
        obj.Proxy = self

    def execute(self, obj):
        import math

        import Part

        n = obj.Sides
        points = [App.Vector(10 * math.cos(2 * math.pi * i / n),
                             10 * math.sin(2 * math.pi * i / n), 0) for i in range(n)]
        obj.Shape = Part.Face(Part.makePolygon(points + points[:1]))
        obj.MadeBy = os.getpid()

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def __getstate__(self):
        return None

    def __setstate__(self, state):
        return None


class _Adding:
    """Puts what it is given in its Part when executed (register 1286)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLinkGlobal", "Part")
        obj.addProperty("App::PropertyLinkGlobal", "Member")
        obj.addProperty("App::PropertyInteger", "Input")
        obj.Proxy = self

    def dumps(self):
        return None

    def loads(self, state):
        return None

    def execute(self, obj):
        if obj.Input and obj.Member not in obj.Part.Group:
            obj.Part.addObject(obj.Member)


class _Follower(_Counted):
    """A _Counted whose Result follows its Source's, read through a link the
    recompute does not follow (NoRecompute): a change of the Source alone is
    no reason to recompute it here (DocumentParams OptimizeRecompute), as a
    TechDraw dimension is none when only its view's projection changed"""

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyLink", "Source")
        obj.setPropertyStatus("Source", "NoRecompute")

    def execute(self, obj):
        super().execute(obj)
        if obj.Source:
            obj.Result = obj.Source.Result + 1


class _Enforcer(_Counted):
    """A _Counted whose execute() forces what reads it to be recomputed, as
    a TechDraw view does with the dimensions it leaves to the recompute"""

    def execute(self, obj):
        super().execute(obj)
        for reader in obj.InList:
            reader.enforceRecompute()


class _Dropping(_Counted):
    """A _Counted whose execute() removes a property of its own, Scratch,
    and makes another again of another type, Retyped: an integer as added,
    a string once executed"""

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyInteger", "Scratch")
        obj.addProperty("App::PropertyInteger", "Retyped")

    def execute(self, obj):
        super().execute(obj)
        if "Scratch" in obj.PropertiesList:
            obj.removeProperty("Scratch")
        if obj.getTypeIdOfProperty("Retyped") != "App::PropertyString":
            obj.removeProperty("Retyped")
            obj.addProperty("App::PropertyString", "Retyped")
        obj.Retyped = "made of %d" % obj.Input


class _Quiet:
    """A Python feature whose execute() writes only an output (Echo): what
    links to it sees a change of its Input only as the link's -- its target's
    revision moved -- and nothing its recompute writes moves it again
    (register 437)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Input")
        obj.addProperty("App::PropertyInteger", "Echo", "", "", 8)  # output
        obj.Proxy = self

    def execute(self, obj):
        obj.Echo = obj.Input

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Asking:
    """A Python feature that is due by no dependency: its execute() counts
    (Count, an output), and asks for the one named Next, as an observer that
    has a drawing made again does"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Input")
        obj.addProperty("App::PropertyString", "Next")
        obj.addProperty("App::PropertyInteger", "Count", "", "", 8)
        obj.Proxy = self

    def execute(self, obj):
        obj.Count += 1
        if obj.Next:
            obj.Document.getObject(obj.Next).enforceRecompute()

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Showing:
    """A Python feature whose execute() writes, of its Input, an output that
    is saved (Made), two that are not, by attribute (Shown) and by status
    (Marked), a cache (Cache), and one it adds itself (Extra)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Input")
        obj.addProperty("App::PropertyInteger", "Made", "", "", 8)
        obj.addProperty("App::PropertyInteger", "Shown", "", "", 8 | 2)
        obj.addProperty("App::PropertyInteger", "Marked", "", "", 8)
        obj.setPropertyStatus("Marked", "Transient")
        obj.addProperty("App::PropertyInteger", "Cache", "", "", 8 | 32)
        obj.Input = 1
        obj.Proxy = self

    def execute(self, obj):
        for name in ("Made", "Shown", "Marked"):
            setattr(obj, name, obj.Input)
        if "Cache" in obj.PropertiesList:
            obj.Cache = obj.Input
        if obj.Input > 1 and "Extra" not in obj.PropertiesList:
            obj.addProperty("App::PropertyInteger", "Extra", "", "", 8 | 2)
            obj.Extra = obj.Input

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Gathering:
    """A Python feature holding others by a link list (Items): its execute()
    sums their Input into an output and says which process ran it -- a
    container that sees its parts only through the link (register 437)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLinkList", "Items")
        obj.addProperty("App::PropertyInteger", "Gathered", "", "", 8)  # output
        obj.addProperty("App::PropertyInteger", "MadeBy", "", "", 8)  # output
        obj.Proxy = self

    def execute(self, obj):
        _executions[obj.Name] = _executions.get(obj.Name, 0) + 1
        obj.Gathered = sum(o.Input for o in obj.Items)
        obj.MadeBy = os.getpid()

    def dumps(self):
        return None

    def loads(self, state):
        return None


class _Killing(_Counted):
    """A _Counted that, once its Trigger is set, takes down any process but
    the one it was made in (Home) as that process ends a recompute: a
    worker dies of it in the middle of its job and in no object's
    execute()"""

    _watching = False

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyBool", "Trigger")
        obj.addProperty("App::PropertyInteger", "Home")
        obj.Home = os.getpid()

    def onChanged(self, obj, prop):
        if prop != "Trigger" or "Home" not in obj.PropertiesList or not obj.Home \
                or os.getpid() == obj.Home:
            return
        if obj.Trigger and not _Killing._watching:
            _Killing._watching = True

            class Ender:
                def slotRecomputedDocument(self, doc):
                    os._exit(3)

            _Killing._ender = Ender()
            App.addDocumentObserver(_Killing._ender)


class _Crashing(_Counted):
    """A _Counted that takes its process down when its Crash is set and it
    runs in any process but the one it was made in (Home): a feature whose
    execute() crashes. Run in that process, it raises instead, which the
    tests take for its having been run there"""

    def __init__(self, obj):
        super().__init__(obj)
        obj.addProperty("App::PropertyBool", "Crash")
        obj.addProperty("App::PropertyInteger", "Home")
        obj.Home = os.getpid()
        obj.Crash = True

    def execute(self, obj):
        if obj.Crash:
            if os.getpid() == obj.Home:
                _executions["crashed here"] = _executions.get("crashed here", 0) + 1
                raise RuntimeError("a crashing execute() ran in the test's own process")
            if os.name == "nt":
                _crash()  # a signal there is TerminateProcess, not a crash
            import signal

            os.kill(os.getpid(), signal.SIGSEGV)
        super().execute(obj)


def _guiRegistry(doc, inputs, out):
    """What an addon calls of FreeCADGui at import, real in a worker
    (freecad.worker_gui, docs/WorkerProcess.md sec 72)"""
    import FreeCADGui as Gui

    class _Cmd:
        def GetResources(self):
            return {"MenuText": "x"}

    Gui.addCommand("TestWorkerPool_Cmd", _Cmd())
    Gui.addIconPath(os.path.dirname(__file__))
    Gui.addLanguagePath(os.path.dirname(__file__))
    Gui.updateLocale()
    Gui.updateGui()
    return {"Commands": Gui.listCommands(), "Translated": Gui.translate("ctx", "text"),
            "Selection": len(Gui.Selection.getSelectionEx()),
            "Dialog": Gui.Control.activeDialog(), "Standing": Gui._worker_stand_in}


def _guiFake(doc, inputs, out):
    """What a worker only stands in for: the main window"""
    import FreeCADGui as Gui

    Gui.getMainWindow().statusBar().showMessage("from a worker")
    return {}


for _kind, _handler in (
    ("test.guiregistry", _guiRegistry),
    ("test.guifake", _guiFake),
    ("test.echo", _echo),
    ("test.sleep", _sleep),
    ("test.fail", _fail),
    ("test.big", _big),
    ("test.unfit", _unfit),
    ("test.dieonce", _dieOnce),
    ("test.fault", _fault),
    ("test.read", _read),
    ("test.sleepread", _sleepRead),
    ("test.say", _say),
    ("test.write", _write),
    ("test.volume", _volume),
    ("test.edges", _edges),
    ("test.names", _names),
    ("test.indexed", _indexed),
    ("test.table", _table),
    ("test.guest", _guest),
    ("test.param", _param),
    ("test.altstack", _altStack),
):
    worker.register(_kind, _handler)


class TestWorkerViewObject(unittest.TestCase):
    """A worker's view object (freecad.worker_gui.view_object): what a view
    provider has of its object's is written to the object as the view
    provider writes it, the rest is a fake (docs/WorkerProcess.md sec 72).
    Made here: it needs no worker"""

    def setUp(self):
        self.doc = App.newDocument("WorkerViewObject")
        self.box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        from freecad import worker_gui

        self.gui = worker_gui
        self.view = worker_gui.view_object(self.box)

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def same(self, a, b):
        return all(abs(x - y) < 1e-3 for x, y in zip(a[:3], b[:3]))

    def testALookIsTheObjects(self):
        before = self.gui.faked()
        self.view.LineColor = (1.0, 0.0, 0.0)
        self.view.ShapeColor = (0.0, 0.5, 0.0)
        self.view.PointColor = (0.0, 0.0, 1.0)
        self.view.Transparency = 40
        self.assertTrue(self.same(self.box.LineColor, (1.0, 0.0, 0.0)), self.box.LineColor)
        self.assertTrue(self.same(self.box.ShapeColor, (0.0, 0.5, 0.0)), self.box.ShapeColor)
        self.assertTrue(self.same(self.box.PointColor, (0.0, 0.0, 1.0)), self.box.PointColor)
        self.assertEqual(self.box.Transparency, 40)
        # read back from the object
        self.assertTrue(self.same(self.view.LineColor, (1.0, 0.0, 0.0)))
        self.view.MapFaceColor = not self.box.MapFaceColor
        self.assertEqual(self.view.MapFaceColor, self.box.MapFaceColor)
        self.assertIs(self.view.Object, self.box)
        self.view.hide()
        self.assertFalse(self.box.Visibility)
        self.view.show()
        self.assertTrue(self.box.Visibility and self.view.isVisible())
        self.assertEqual(self.gui.faked(), before)

    def testALookWithNoNameOnTheObjectIsWrittenAsTheViewWritesIt(self):
        before = self.gui.faked()
        self.view.LineMaterial = App.Material(DiffuseColor=(0.0, 0.0, 1.0))
        self.assertTrue(self.same(self.box.ElementAppearance.Edge.DiffuseColor, (0.0, 0.0, 1.0)),
                        self.box.ElementAppearance.Edge.DiffuseColor)
        self.view.PointMaterial = App.Material(DiffuseColor=(1.0, 1.0, 0.0))
        self.assertTrue(self.same(self.box.ElementAppearance.Vertex.DiffuseColor, (1.0, 1.0, 0.0)))
        self.view.LineColorArray = [(0.0, 1.0, 0.0)]
        self.assertTrue(self.same(self.box.LineColor, (0.0, 1.0, 0.0)), self.box.LineColor)
        self.assertEqual(self.gui.faked(), before)

    def testAViewWithNoProxyIsAskedNothing(self):
        """What a worker's execute asked of a view's proxy is asked of it here:
        not of a view with none, as the execute would not have either, and
        that is not said. A proxy that fails is (register 1281)"""
        import json
        from types import SimpleNamespace
        from unittest import mock

        asked, said = [], []

        class Proxy:
            def redraw(self, *args):
                asked.append(args)

            def fails(self):
                raise RuntimeError("asked to fail")

        objects = {
            name: SimpleNamespace(FullName=name, ViewObject=SimpleNamespace(Proxy=proxy))
            for name, proxy in (("Bare", None), ("Whole", Proxy()))
        }
        doc = SimpleNamespace(getObject=objects.get)

        def listen(notifier, message, level):
            if "what a worker did to its view" in message:
                said.append(message)

        App.Console.AttachObserver(listen)
        self.addCleanup(App.Console.DetachObserver, listen)

        def replay(name, *calls):
            ops = [{"op": "proxy", "name": call, "args": args} for call, args in calls]
            with mock.patch.object(App, "getDocument", return_value=doc):
                self.gui.replay("Any", json.dumps([{"object": name, "ops": ops}]))

        replay("Whole", ("redraw", [1]))
        self.assertEqual((asked, said), ([(1,)], []))
        replay("Bare", ("redraw", [2]))
        self.assertEqual((asked, said), ([(1,)], []))
        replay("Whole", ("fails", []), ("missing", []), ("redraw", [3]))
        self.assertEqual(asked, [(1,), (3,)])
        self.assertEqual(len(said), 2, said)
        self.assertIn("asked to fail", said[0])
        self.assertIn("missing", said[1])

    def testWhatIsTheViewsOwnIsAFake(self):
        before = self.gui.faked()
        self.view.LineWidth = 3.0
        self.assertFalse(self.view.DisplayMode)
        self.view.DiffuseColor = [(1.0, 0.0, 0.0)]
        self.assertEqual(self.gui.faked(), before + 3)
        feature = self.doc.addObject("App::FeaturePython", "Plain")
        view = self.gui.view_object(feature)
        view.LineColor = (1.0, 0.0, 0.0)  # not a Part::Feature: none of its own
        self.assertEqual(self.gui.faked(), before + 4)
        self.assertTrue(view)


class TestWorkerPool(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("WorkerPool")
        self.obj = self.doc.addObject("App::FeatureTest", "Feature")
        self.obj.Integer = 42
        self.doc.recompute()
        self.settings(2)
        self.pool = App.workerPool(self.doc)

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def settings(self, workers, idle=None):
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", workers)
        self.addCleanup(group.RemInt, "Workers")
        if idle is not None:
            group.SetFloat("IdleSeconds", idle)
            self.addCleanup(group.RemFloat, "IdleSeconds")

    def submit(self, kind, inputs=None, tag=""):
        job = self.pool.submit(kind, inputs or {}, module=MODULE, tag=tag)
        self.assertGreater(job, 0, self.pool.info()["Reason"])
        return job

    def held(self, **inputs):
        """What a job that stays running until it is let go is given, and what lets it go: one of
        half a second can be over, on a busy box, before the test has seen it running and does
        what it is about (register 1479)"""
        gate = os.path.join(_temp.mkdtemp(prefix="fc-held-"), "go")
        return dict(inputs, Until=gate), lambda: open(gate, "w").close()

    def waitFor(self, condition, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            if condition():
                return True
            self.pool.poll(50)
        return condition()

    @unittest.skipUnless(sys.platform in ("darwin", "win32") or sys.platform.startswith("linux"),
                         "a thread is given the handler's stack on macOS, Linux and Windows"
                         " only (secs 77, 78, 82)")
    def testAThreadAWorkerStartsHasTheCrashHandlersStack(self):
        """A thread a worker starts has a stack for the crash handler of its
        own -- on Windows, room kept back on its stack: one that runs out of
        stack is reported, not taken down again in the handler. A process
        that is no worker gives none (docs/WorkerProcess.md secs 77, 78, 82)"""
        want = 64 * 1024 if sys.platform == "win32" else 256 * 1024
        if sys.platform == "win32":
            # what Windows keeps back of its own is not said to be none
            self.assertLess(_threadAltStack(), want)
        else:
            self.assertEqual(_threadAltStack(), 0)
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.altstack")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        out = self.pool.result(job)["Output"]
        self.assertNotEqual(out["Pid"], os.getpid())
        self.assertEqual(out["Size"], want, out)

    def testAWorkerWaitingForWorkHasItsGuestUp(self):
        """With a sandbox runtime installed a worker boots its guest as it
        starts, while it waits for work: its first job finds it up. With
        Workers/BootSandbox off the first job boots it (docs/WorkerProcess.md
        sec 67)"""
        if not App.ExpressionSandbox.available():
            self.skipTest("no sandbox guest in this build or profile")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemBool, "BootSandbox")
        waited = {}
        # Booted for its job first: what a boot takes on this box now, under
        # whatever else it is doing
        for boot in (False, True):
            group.SetBool("BootSandbox", boot)
            self.pool.stop("the next one starts with the setting")
            self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
            # it waits for work meanwhile: long enough for that boot, twice
            # over. A fixed 4 s was not, under load (an Intel Mac and dell's
            # Linux in a full run: a boot of 3.9 to 6.2 s, and the guest not
            # up when its job came)
            self.assertFalse(self.waitFor(lambda: False, self.bootRoom(waited.get(False))))
            job = self.submit("test.guest")
            self.assertTrue(self.pool.wait(120), self.pool.info())
            out = self.pool.result(job)["Output"]
            self.assertTrue(out["Up"], out)
            self.assertEqual(out["Boots"], 1, out)
            waited[boot] = out["Waited"]
        # The relation that matters, not a clock's: the guest already up is
        # much quicker to its first job than one booted for it -- a third of
        # the boot at most. On a box where every file open is slow an
        # absolute 0.3 s failed (dwin, Windows, the runtime profile:
        # {True: 0.359, False: 2.350}); the boot taking longer than that is
        # the premise, and a slow box only adds to it
        self.assertGreater(waited[False], 0.3, waited)
        self.assertLess(waited[True], waited[False] / 3.0, waited)

    @staticmethod
    def bootRoom(boot):
        """How long a worker is given to boot its guest while it waits for
        work: twice a boot measured on this box just before, and a second,
        at least the 4 s these tests gave it before (the pool says nothing
        of a guest being up; a boot under load took up to 6.2 s)"""
        return max(4.0, 2.0 * boot + 1.0) if boot else 4.0

    def standing(self, guest=False, boot=None):
        """The standing worker (docs/WorkerProcess.md sec 69), once it said
        who it is -- and, with `guest`, has had the seconds its guest takes
        to boot (bootRoom(boot))"""
        self.assertTrue(self.waitFor(lambda: self.pool.standby()["Connected"], 30),
                        self.pool.standby())
        if guest:
            self.assertFalse(self.waitFor(lambda: False, self.bootRoom(boot)))
        return self.pool.standby()

    def coldGuestBoot(self):
        """What a first job waits for a guest booted for it: a new worker
        with Workers/BootSandbox off, the setting put back after"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemBool, "BootSandbox")
        group.SetBool("BootSandbox", False)
        self.pool.stop("a worker that boots its guest for its job")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.guest")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        out = self.pool.result(job)["Output"]
        group.RemBool("BootSandbox")
        self.assertTrue(out["Up"], out)
        return out["Waited"]

    def newWorker(self):
        """The pool's workers ended: the next job meets a new one"""
        self.pool.stop("a new worker for the next job")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])

    def testWorkersComeUpUnderATemporaryFolderTooLongForASocket(self):
        """The pool's workers, its standing worker and a mesh helper all
        come up in a process whose TMPDIR is 120 characters deep, past what
        a socket's path holds (sun_path, 108 bytes on Linux): their sockets
        are made in a folder of their own, never the temporary folder
        (docs/WorkerProcess.md sec 89). Before, every listen failed there
        ("QLocalServer::listen: Name error"), the work was done in the
        process, and nothing said so -- what a GUI test under ctest's deep
        output folders met. A process of its own, for a TMPDIR of its own
        from the start"""
        import json
        import shutil
        import subprocess

        exe = _consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        base = tempfile.mkdtemp(prefix="fc-deep-")
        self.addCleanup(shutil.rmtree, base, True)
        deep = os.path.join(base, "d" * max(1, 120 - len(base) - 1))
        os.makedirs(deep)
        script = os.path.join(base, "deep.py")
        with open(script, "w") as f:
            f.write(
                "import json, os, tempfile, time\n"
                "import FreeCAD as App\n"
                "import Part\n"
                "out = {'Temp': tempfile.gettempdir()}\n"
                "doc = App.newDocument('DeepTemp')\n"
                "doc.addObject('App::FeatureTest', 'Feature')\n"
                "doc.recompute()\n"
                "pool = App.workerPool(doc)\n"
                "out['Started'] = pool.start()\n"
                "out['Echo'] = None\n"
                "if out['Started']:\n"
                "    job = pool.submit('test.echo', {'x': 1}, module='TestWorkerPool')\n"
                "    if job > 0 and pool.wait(120):\n"
                "        out['Echo'] = pool.result(job)['Output']\n"
                "end = time.time() + 30\n"
                "while time.time() < end and not pool.standby()['Connected']:\n"
                "    pool.poll(50)\n"
                "out['Standby'] = pool.standby()['Connected']\n"
                "info = pool.info()\n"
                "out['Reason'] = info['Reason']\n"
                "out['Available'] = info.get('Available')\n"
                "before = Part.meshServiceInfo()['Worker']\n"
                "Part.meshShape(Part.makeBox(1, 2, 3), 0.1, 0.5, 'worker')\n"
                "out['Meshed'] = Part.meshServiceInfo()['Worker'] - before\n"
                "print('RESULT ' + json.dumps(out), flush=True)\n"
                "pool.stop('done')\n"
                "App.closeDocument(doc.Name)\n"
            )
        env = dict(os.environ, TMPDIR=deep, FREECAD_USER_TEMP=deep)
        done = subprocess.run([exe, script], capture_output=True, timeout=600, env=env)
        text = done.stdout.decode("utf-8", "replace")
        lines = [l for l in text.splitlines() if l.startswith("RESULT ")]
        self.assertTrue(lines, (done.returncode, text[-2000:], done.stderr[-2000:]))
        out = json.loads(lines[-1][len("RESULT ") :])
        # the process did run under the deep folder
        self.assertEqual(os.path.realpath(out["Temp"]), os.path.realpath(deep), out)
        self.assertGreater(len(out["Temp"]), 107, out)
        self.assertTrue(out["Started"], out)
        self.assertEqual(out["Echo"]["Echo"], {"x": 1}, out)
        self.assertNotEqual(out["Echo"]["Pid"], os.getpid(), out)
        self.assertTrue(out["Standby"], out)
        self.assertEqual(out["Meshed"], 1, out)
        self.assertNotIn("Name error", out["Reason"], out)
        # and none of their sockets is in it
        left = [n for n in os.listdir(deep) if n.startswith("thundereal-")]
        self.assertEqual(left, [], left)

    def testAConsolesFirstPoolStartFromAThreadMakesNoApplicationThere(self):
        """A console process's first worker pool start made on a thread of
        its own: it makes no Qt application there -- made there, it was the
        thread's, and when the thread ended its event dispatcher went with
        it, and no timer of the pool's fired again (register 318). The start
        fails saying how to have workers, the work is made here, and once
        the application is the main thread's the same pool starts. A process
        of its own, for one with no application yet"""
        import json
        import shutil
        import subprocess

        exe = _consoleExe()
        self.assertIsNotNone(exe, "no console program beside this build in %s" % App.getHomePath())
        base = tempfile.mkdtemp(prefix="fc-core-")
        self.addCleanup(shutil.rmtree, base, True)
        script = os.path.join(base, "pool_on_a_thread.py")
        with open(script, "w") as f:
            f.write(
                "import json, threading\n"
                "import FreeCAD as App\n"
                "from PySide import QtCore\n"
                "doc = App.newDocument('CoreOnAThread')\n"
                "pool = App.workerPool(doc)\n"
                "out = {}\n"
                "def start():\n"
                "    out['Started'] = pool.start()\n"
                "    out['Reason'] = pool.info()['Reason']\n"
                "t = threading.Thread(target=start)\n"
                "t.start()\n"
                "t.join(120)\n"
                "app = QtCore.QCoreApplication.instance()\n"
                "out['App'] = app is not None\n"
                "out['Main'] = app is not None and app.thread() == QtCore.QThread.currentThread()\n"
                "out['Made'] = App.ensureCoreApplication()\n"
                "out['StartedAfter'] = pool.start()\n"
                "pool.stop('done')\n"
                "print('RESULT ' + json.dumps(out), flush=True)\n"
                "App.closeDocument(doc.Name)\n"
            )
        done = subprocess.run([exe, script], capture_output=True, timeout=600)
        text = done.stdout.decode("utf-8", "replace") + done.stderr.decode("utf-8", "replace")
        lines = [l for l in text.splitlines() if l.startswith("RESULT ")]
        self.assertTrue(lines, (done.returncode, text[-3000:]))
        out = json.loads(lines[-1][len("RESULT ") :])
        if out["App"]:
            self.assertTrue(out["Main"], "the application is the starting thread's: %s" % out)
        self.assertFalse(out["App"], "an application was made off the main thread: %s" % out)
        self.assertFalse(out["Started"], out)
        self.assertIn("FreeCAD.ensureCoreApplication()", out["Reason"], out)
        self.assertTrue(out["Made"], out)
        self.assertTrue(out["StartedAfter"], out)
        self.assertNotIn("event dispatcher has already been destroyed", text)

    def testAPoolThatCannotHaveWorkersSaysSoAndWhy(self):
        """A pool with no workers to be had reports itself unavailable, with
        the reason, rather than being simply absent: Available False in its
        info, the reason in Reason (docs/WorkerProcess.md sec 89). Workers
        off in the preferences is one such reason; no socket to meet them
        at, no process started are the others. A document's own refusal --
        no copy to be had of it -- leaves the pool available"""
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.assertTrue(self.pool.info()["Available"], self.pool.info())
        self.pool.stop("off next")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 0)
        self.assertFalse(self.pool.start())
        info = self.pool.info()
        self.assertFalse(info["Available"], info)
        self.assertIn("workers are off", info["Reason"], info)
        # back on: available again at the next start
        group.SetInt("Workers", 2)
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.assertTrue(self.pool.info()["Available"], self.pool.info())

    def testSwitchedOffNoneAvailable(self):
        """The workers' master switch (Workers/Enabled, the status bar's
        worker button, docs/WorkerProcess.md sec 106): off, none is to be
        had, whatever the pool size says, and the reason says so; on, the
        next start has them again"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemBool, "Enabled")
        group.SetBool("Enabled", False)
        self.assertFalse(self.pool.start())
        info = self.pool.info()
        self.assertFalse(info["Available"], info)
        self.assertIn("switched off", info["Reason"], info)
        self.assertEqual(info["Workers"], 0, info)
        group.SetBool("Enabled", True)
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.assertTrue(self.pool.info()["Available"], self.pool.info())

    def testSwitchedOffLetsWorkersAndCopyGo(self):
        """Switched off, the pool lets its idle workers go at once, a kept
        one with them, drops its copy, and no worker stands by: nothing is
        left copying for a worker (docs/WorkerProcess.md sec 106)"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemBool, "Enabled")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        info = self.pool.info()
        self.assertGreaterEqual(info["Workers"], 1, info)
        self.assertTrue(info["Copy"], info)
        group.SetBool("Enabled", False)
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 0
                                     and not self.pool.info()["Pids"], 10), self.pool.info())
        self.assertFalse(self.pool.info()["Copy"], self.pool.info())
        self.assertFalse(self.waitFor(lambda: self.pool.standby()["Pid"] > 0, 2),
                         self.pool.standby())

    def testSwitchedOffKeepsTheCopyUntilItsWorkersEnded(self):
        """Switched off, the pool tells its workers to quit, and each clears
        its own folder in the pool's copy as it closes: the copy goes once
        they have ended, never beside them -- the two deletes met, and the
        pool's threw out of a socket's read and ended the program
        (docs/WorkerProcess.md sec 108). Over and over in one process, the
        worker idle and in the middle of a job: the copy stands as long as
        its worker does, and is gone after"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemBool, "Enabled")
        rounds = 6
        for working in (False, True):
            for n in range(rounds):
                where = (working, n)
                group.SetBool("Enabled", True)
                self.assertTrue(self.pool.start(), (where, self.pool.info()["Reason"]))
                self.submit("test.echo")
                self.assertTrue(self.pool.wait(120), (where, self.pool.info()))
                copy = self.pool.info()["Copy"]
                self.assertTrue(copy and os.path.isdir(copy), (where, self.pool.info()))
                if working:
                    self.submit("test.sleep", {"Seconds": 1.0})
                    self.assertTrue(
                        self.waitFor(lambda: self.pool.info()["Busy"] >= 1, 30),
                        (where, self.pool.info()),
                    )
                self.assertTrue(self.pool.info()["Pids"], (where, self.pool.info()))
                group.SetBool("Enabled", False)
                # No event loop since: no worker of it can have been reaped
                self.assertTrue(os.path.isdir(copy), (where, copy))
                if working:
                    self.assertTrue(self.pool.wait(120), (where, self.pool.info()))
                # The moment the copy goes, no worker is left on it: the one
                # that made the job included, which the old order dropped the
                # copy beside as its result came in
                left = None
                end = time.time() + 20
                while time.time() < end:
                    if not os.path.exists(copy):
                        left = self.pool.info()["Pids"]
                        break
                    self.pool.poll(10)
                self.assertEqual(left, [], (where, copy))
                self.assertFalse(self.pool.info()["Copy"], (where, self.pool.info()))
                # and nothing stands by: the switch's other listeners ran too
                self.assertEqual(self.pool.standby()["Pid"], 0, (where, self.pool.standby()))

    def testAFailingSwitchListenerLeavesTheStandbyRetired(self):
        """The pool's listener of the switch failing -- made to throw once it
        has let its workers go (Workers/SwitchOffFault) -- keeps no other
        listener from running: the standing worker is retired all the same.
        A throw out of it once ended the signal's call there, and the standby
        stood on, switched off (docs/WorkerProcess.md sec 108)"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemBool, "Enabled")
        self.addCleanup(group.RemBool, "SwitchOffFault")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        before = self.standing()
        self.assertGreater(before["Pid"], 0, before)
        group.SetBool("SwitchOffFault", True)
        group.SetBool("Enabled", False)
        after = self.pool.standby()
        self.assertEqual(after["Pid"], 0, after)
        self.assertEqual(after["Retired"], before["Retired"] + 1, (before, after))
        self.assertTrue(self.waitFor(lambda: not self.pool.info()["Pids"], 20), self.pool.info())

    def testAStandingWorkerIsTakenForTheNextJob(self):
        """Once a pool's worker is up another is started, standing for the
        next worker any pool needs: that one is taken, and has its guest up
        for a job that comes at once (docs/WorkerProcess.md sec 69)"""
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        guest = App.ExpressionSandbox.available()
        # The first worker's first job asks for its guest, booting since it
        # started: about what the standing one's boot takes on this box now
        first = self.submit("test.guest" if guest else "test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        boot = self.pool.result(first)["Output"].get("Waited") if guest else None
        standing = self.standing(guest, boot)
        self.assertGreater(standing["Pid"], 0)
        self.assertNotIn(standing["Pid"], self.pool.info()["Pids"])
        before = self.pool.info()["Adopted"]
        self.newWorker()
        jobs = [self.submit("test.echo"), self.submit("test.guest")]
        self.assertTrue(self.pool.wait(120), self.pool.info())
        echo, booted = (self.pool.result(job) for job in jobs)
        self.assertEqual(echo["Status"], "Done", echo)
        self.assertEqual(echo["Output"]["Pid"], standing["Pid"])
        self.assertEqual(self.pool.info()["Adopted"], before + 1)
        self.assertEqual(self.pool.standby()["HandedOver"], standing["HandedOver"] + 1)
        if guest:
            self.assertTrue(booted["Output"]["Up"], booted)
        # and another stands for the one after
        self.assertNotEqual(self.standing()["Pid"], standing["Pid"])
        if guest:
            # Its guest was up: much quicker to the job than one booted for
            # it, measured here on this box -- a third of a cold boot at
            # most. Not an absolute 0.3 s, wrong twice on a box where every
            # file open is slow (dwin, Windows; notes' call, 2026-11-29).
            # Measured last, so that no worker started without its guest
            # can be the one standing above
            cold = self.coldGuestBoot()
            self.assertGreater(cold, 0.3, cold)
            self.assertLess(booted["Output"]["Waited"], cold / 3.0, (booted, cold))

    def testATakenWorkerHasThePoolsSettings(self):
        """Started before them, it has the settings the pool's copy was
        taken with: one set since is there, one removed since is not"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/WorkerPoolTest")
        self.addCleanup(App.ParamGet("User parameter:BaseApp/Preferences").RemGroup,
                        "WorkerPoolTest")
        group.SetString("Removed", "before")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        standing = self.standing()
        group.SetString("Set", "after")
        group.RemString("Removed")
        self.newWorker()
        path = "User parameter:BaseApp/Preferences/WorkerPoolTest"
        jobs = [self.submit("test.param", {"Group": path, "Name": n}) for n in ("Set", "Removed")]
        self.assertTrue(self.pool.wait(120), self.pool.info())
        set, removed = (self.pool.result(job)["Output"] for job in jobs)
        self.assertEqual(set["Pid"], standing["Pid"])
        self.assertEqual(set["Value"], "after")
        self.assertIsNone(removed["Value"])

    def testAStandingWorkerIsRetiredByWhatAWorkerReadsAsItStarts(self):
        """Preferences/Workers changed after it started -- BootSandbox, read
        as a worker starts -- it is not taken, and one is started anew"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        self.addCleanup(group.RemFloat, "StandbyTest")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        standing = self.standing()
        group.SetFloat("StandbyTest", 1.0)
        self.newWorker()
        job = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertNotEqual(self.pool.result(job)["Output"]["Pid"], standing["Pid"])
        self.assertEqual(self.pool.standby()["HandedOver"], standing["HandedOver"])
        self.assertGreater(self.pool.standby()["Retired"], standing["Retired"])
        self.assertNotEqual(self.standing()["Pid"], standing["Pid"])

    def testNoWorkerStandsWithStandbyOff(self):
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("Standby", False)
        self.addCleanup(group.RemBool, "Standby")
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertFalse(self.waitFor(lambda: self.pool.standby()["Pid"] > 0, 2))
        before = self.pool.info()["Adopted"]
        self.newWorker()
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertEqual(self.pool.info()["Adopted"], before)

    def keepOpen(self, use=100.0, pressure=0, check=0.1):
        """Workers/KeepOpen's judging (docs/WorkerProcess.md sec 70): kept
        while the memory in use is below `use` percent and the system's
        pressure below `pressure` (0 not asked); looked at every `check` s"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("KeepOpenMemoryUse", use)
        group.SetInt("KeepOpenPressure", pressure)
        group.SetFloat("KeepOpenCheckSeconds", check)
        self.addCleanup(group.RemFloat, "KeepOpenMemoryUse")
        self.addCleanup(group.RemInt, "KeepOpenPressure")
        self.addCleanup(group.RemFloat, "KeepOpenCheckSeconds")

    def testTheLastIdleWorkerIsKeptWithItsCopyOpen(self):
        """Idle past IdleSeconds, the pool's last worker stays, its copy
        open: the next job is made on it, with nothing opened again"""
        self.settings(1, idle=0.3)
        self.keepOpen()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        pid = self.pool.result(job)["Output"]["Pid"]
        self.assertTrue(self.waitFor(lambda: self.pool.info()["KeptOpen"] == 1, 30),
                        self.pool.info())
        self.assertFalse(self.waitFor(lambda: self.pool.info()["Workers"] != 1, 1.0))
        self.obj.Integer = 43  # the copy stale: the kept worker moves to the next
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Output"]["Value"], 43, result)
        info = self.pool.info()
        self.assertEqual(info["Pids"], [pid], info)
        self.assertEqual(info["Spawned"], 1, info)
        self.assertGreaterEqual(info["KeptOpenTimes"], 1, info)
        self.assertEqual(info["LetGo"], 0, info)

    def testAKeptWorkerIsLetGoOfWhenMemoryIsShort(self):
        """The memory in use reaching KeepOpenMemoryUse lets the kept worker
        go; and with it there, none is kept"""
        self.settings(1, idle=0.3)
        self.keepOpen()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertTrue(self.waitFor(lambda: self.pool.info()["KeptOpen"] == 1, 30),
                        self.pool.info())
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("KeepOpenMemoryUse", 0.0)
        memory = self.pool.memory()
        self.assertFalse(memory["KeepOpen"], memory)
        self.assertIn("KeepOpenMemoryUse", memory["Why"])
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 0, 30),
                        self.pool.info())
        self.assertEqual(self.pool.info()["LetGo"], 1)
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 0, 30),
                        self.pool.info())
        self.assertEqual(self.pool.info()["KeptOpenTimes"], 1)

    def testAKeptWorkerIsLetGoOfWhenNoneIdleIsAskedFor(self):
        """IdleSeconds set to 0 while a worker is kept: none idle is asked
        for, and the kept one goes at the next look"""
        self.settings(1, idle=0.3)
        self.keepOpen()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertTrue(self.waitFor(lambda: self.pool.info()["KeptOpen"] == 1, 30),
                        self.pool.info())
        App.ParamGet("User parameter:BaseApp/Preferences/Workers").SetFloat("IdleSeconds", 0.0)
        memory = self.pool.memory()
        self.assertFalse(memory["KeepOpen"], memory)
        self.assertEqual(memory["Why"], "IdleSeconds is 0")
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 0, 30),
                        self.pool.info())
        self.assertEqual(self.pool.info()["LetGo"], 1)

    def testAWorkerNotReadyInTimeIsEnded(self):
        """A worker that does not say it is ready within ReadySeconds is
        ended, where the queue stood behind it with no end; one after the
        other, the pool stops and its jobs are told (sec 75)"""
        self.settings(1)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("ReadySeconds", 0.001)
        self.addCleanup(group.RemFloat, "ReadySeconds")
        self.pool.start()
        job = self.pool.submit("test.echo", {}, module=MODULE)
        self.assertTrue(self.pool.wait(120), self.pool.info())
        info = self.pool.info()
        self.assertGreaterEqual(info["Stalled"], 1, info)
        self.assertEqual(info["Workers"], 0, info)
        if job:
            result = self.pool.result(job)
            self.assertIsNotNone(result, info)
            self.assertEqual(result["Status"], "Cancelled", result)
            self.assertEqual(result["Error"], "the workers exited", result)

    def testThePoolsDirectoryIsItsOwn(self):
        """What the workers are given and write is in a directory made for
        this pool, under a name not to be told beforehand, the user's alone
        (docs/WorkerProcess.md sec 76)"""
        import re

        self.settings(1)
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        where = self.pool.info()["Directory"]
        self.assertTrue(os.path.isdir(where), where)
        self.assertRegex(os.path.basename(where),
                         r"^Workers-%d-\d+-[0-9a-f]{8}$" % os.getpid())
        if os.name != "nt":
            self.assertEqual(os.stat(where).st_mode & 0o777, 0o700)
        self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())

    def testOnlyTheLastIdleWorkerIsKept(self):
        self.settings(2, idle=0.3)
        self.keepOpen()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        jobs = [self.submit("test.sleep", {"Seconds": 0.5}) for _ in range(6)]
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 2, 60),
                        self.pool.info())
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 1, 30),
                        self.pool.info())
        self.assertFalse(self.waitFor(lambda: self.pool.info()["Workers"] != 1, 1.0))
        self.assertEqual(self.pool.info()["KeptOpen"], 1, self.pool.info())
        self.assertEqual(len(jobs), 6)

    def testTheMemoryAsJudged(self):
        memory = self.pool.memory()
        self.assertGreater(memory["Use"], 0.0, memory)
        self.assertLess(memory["Use"], 100.0, memory)
        self.assertIn(memory["Pressure"], (0, 1, 2), memory)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("KeepOpen", False)
        self.addCleanup(group.RemBool, "KeepOpen")
        memory = self.pool.memory()
        self.assertFalse(memory["KeepOpen"])
        self.assertEqual(memory["Why"], "KeepOpen is off")

    def testJobsComeBackOnce(self):
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.assertTrue(self.pool.info()["Started"])
        jobs = [self.submit("test.echo", {"N": n}) for n in range(6)]
        self.assertTrue(self.pool.wait(120), self.pool.info())
        pids = set()
        for n, job in enumerate(jobs):
            result = self.pool.result(job)
            self.assertIsNotNone(result, job)
            self.assertEqual(result["Status"], "Done", result)
            self.assertEqual(result["Output"]["Echo"], {"N": n})
            self.assertNotEqual(result["Output"]["Pid"], os.getpid())
            self.assertTrue(result["Output"]["Document"])
            pids.add(result["Output"]["Pid"])
            self.assertIsNone(self.pool.result(job))  # handed over once
            self.assertEqual(self.pool.state(job), "Unknown")
        info = self.pool.info()
        self.assertEqual(info["Done"], 6)
        self.assertEqual(info["Failed"], 0)
        self.assertLessEqual(len(pids), 2)
        self.assertLessEqual(info["Spawned"], 2)

    def testTheCopyIsTheDocument(self):
        self.assertTrue(self.pool.start())
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)

    def testAKilledWorkerLeavesNothingInTheCache(self):
        """A worker's copy of the document and its reader of this process's
        store each have a transient directory, named after its pid. Ended
        by the pool -- stopped, or its document closed -- it is killed, and
        removes neither: the pool does once it is gone (docs/WorkerProcess.md
        sec 48)"""
        cache = App.getUserCachePath()

        def left(pids):
            return sorted(
                n for n in os.listdir(cache) for pid in pids
                if n.endswith("_%d" % pid) and ("_Doc_" in n or "_Reader_" in n))

        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)
        self.assertTrue(self.pool.info()["ReadStore"])
        pids = list(self.pool.info()["Pids"])
        self.assertTrue(pids)
        # what they made: the copy's directory and the reader's
        self.assertTrue(left(pids))
        self.pool.stop("the test is over")
        self.assertEqual(left(pids), [])
        # and by a close of the document
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        pids = list(self.pool.info()["Pids"])
        self.assertTrue(left(pids))
        App.closeDocument(self.doc.Name)
        self.doc = App.newDocument("WorkerPool")
        self.assertEqual(left(pids), [])

    def testAFirstSaveEndsTheWorkersReadingTheStore(self):
        """A first save renames the transient directory, which Windows will
        not do while a worker has the store in it open: the workers reading
        it are ended first, and the next job's copy is read from where the
        store went (docs/WorkerProcess.md sec 45)"""
        import shutil

        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)
        info = self.pool.info()
        self.assertTrue(info["ReadStore"], info)
        before = set(info["Pids"])
        self.assertTrue(before, info)
        was = self.doc.TransientDir
        folder = _temp.mkdtemp(prefix="fc-firstsave-")
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "first.TStd"))
        self.assertNotEqual(self.doc.TransientDir, was)
        self.assertFalse(os.path.exists(was))
        info = self.pool.info()
        self.assertFalse(before & set(info["Pids"]), info)
        self.assertTrue(info["Stale"], info)
        self.obj.Integer = 43
        self.doc.recompute()
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        self.assertEqual(result["Output"]["Value"], 43)
        self.assertTrue(self.pool.info()["ReadStore"])

    def testAFirstSaveDoesNotWaitForAReadersGuest(self):
        """A reader with nothing to make is ended at once by a first save,
        not told to quit and waited for: one told to quit joins its sandbox
        guest's boot first, and saveAs waited for the rest of it -- 5.04 s
        on an Intel Mac, whose cold boot is 5.7 s, against 0.06 s with
        Workers/BootSandbox off (docs/WorkerProcess.md sec 90). Killed in the
        middle of that boot it leaves nothing: no crash log, nothing in the
        cache, no failure counted"""
        import glob
        import shutil

        if not App.ExpressionSandbox.available():
            self.skipTest("no sandbox guest in this build or profile")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("BootSandbox", True)
        self.addCleanup(group.RemBool, "BootSandbox")
        cache = App.getUserCachePath()
        crashes = os.path.join(App.getUserAppDataDir(), "crash-*.log")

        def left(pids):
            return sorted(
                n for n in os.listdir(cache) for pid in pids
                if n.endswith("_%d" % pid) and ("_Doc_" in n or "_Reader_" in n))

        def counts(info):
            return {k: info[k] for k in ("Failed", "Stalled", "Spoiled", "Ended")}

        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)
        info = self.pool.info()
        self.assertTrue(info["ReadStore"], info)
        pids = set(info["Pids"])
        self.assertTrue(pids, info)
        before = counts(info)
        logs = set(glob.glob(crashes))
        folder = _temp.mkdtemp(prefix="fc-firstsave-")
        self.addCleanup(shutil.rmtree, folder, True)
        began = time.monotonic()
        self.doc.saveAs(os.path.join(folder, "first.TStd"))
        took = time.monotonic() - began
        # Not the boot's remainder: seconds wherever it was measured (1.7 s
        # the whole boot on the mini, 5.7 s on the Intel Mac), where the save
        # itself took a tenth of one. Room for a slow box's save
        self.assertLess(took, 2.0, took)
        info = self.pool.info()
        self.assertFalse(pids & set(info["Pids"]), info)
        self.assertTrue(info["Stale"], info)
        if sys.platform != "win32":  # os.kill() there is TerminateProcess
            for pid in pids:
                with self.assertRaises(ProcessLookupError):
                    os.kill(pid, 0)
        self.assertEqual(left(pids), [])
        self.assertEqual(set(glob.glob(crashes)), logs)
        self.assertEqual(counts(info), before, info)

    def testTheCopyIsAVersionNothingChangedSince(self):
        """The newest version of the branch that nothing since changed the
        document from -- a save's here, an open's mostly -- is the copy:
        no snapshot is taken for it. After an edit, one is
        (docs/WorkerProcess.md sec 21)"""
        import shutil

        folder = _temp.mkdtemp(prefix="fc-reuse-")
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "reuse.TStd"))
        versions = len(self.doc.getTransactionVersions())
        self.assertGreater(versions, 0)
        self.assertTrue(self.pool.start())
        self.assertEqual(len(self.doc.getTransactionVersions()), versions)
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)
        self.pool.stop()

        self.obj.Integer = 43
        self.assertTrue(self.pool.start())
        self.assertEqual(len(self.doc.getTransactionVersions()), versions + 1)
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 43)

    def testTheCopysOwnVersionIsMarkedWorkers(self):
        """A version taken for the workers' copy was not asked for by the
        user: it is marked, and says the workers took it (register 655)"""
        before = {v["num"] for v in self.doc.getTransactionVersions()}
        self.obj.Integer = 44
        self.assertTrue(self.pool.start())
        taken = [(v.get("cause"), v.get("auto")) for v in self.doc.getTransactionVersions()
                 if v["num"] not in before]
        self.assertEqual(taken, [("workers", True)])

    def testTheCopyIsAVersionOfTheLog(self):
        """Without the store read by the workers, the version written out
        here as an unpacked project: the fallback (sec 3)"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("ReadStore", False)
        self.addCleanup(group.RemBool, "ReadStore")
        versions = len(self.doc.getTransactionVersions())
        self.assertTrue(self.pool.start())
        info = self.pool.info()
        self.assertGreater(info["Version"], 0)
        self.assertFalse(info["ReadStore"])
        self.assertTrue(os.path.isdir(os.path.join(info["Copy"], "version")))
        self.assertEqual(len(self.doc.getTransactionVersions()), versions + 1)
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)

    def testTheWorkersReadTheStore(self):
        """The version is read by the workers from this process's store:
        nothing is written out here but the blobs it keeps in files, once
        each, which a second copy after an edit shares"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cylinder")
        cyl.Placement.Base = App.Vector(30, 0, 0)
        self.doc.recompute()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        info = self.pool.info()
        self.assertGreater(info["Version"], 0)
        self.assertTrue(info["ReadStore"])
        self.assertFalse(os.path.exists(os.path.join(info["Copy"], "version")))
        first = set(os.listdir(info["Blobs"]))
        self.assertGreaterEqual(len(first), 2)  # each shape's
        job = self.submit("test.volume", {"Object": "Box"})
        self.assertTrue(self.pool.wait(120))
        self.assertAlmostEqual(self.pool.result(job)["Output"]["Volume"], 1000.0)
        box.Height = 20  # a new copy: only the box's shape is new
        self.doc.recompute()
        self.assertTrue(self.pool.info()["Started"])
        self.assertTrue(self.pool.info()["Stale"])
        self.assertTrue(self.pool.start())
        second = set(os.listdir(self.pool.info()["Blobs"]))
        self.assertTrue(first <= second)
        self.assertLessEqual(len(second - first), 2, second - first)
        jobs = [self.submit("test.volume", {"Object": n}) for n in ("Box", "Cylinder")]
        self.assertTrue(self.pool.wait(120))
        self.assertAlmostEqual(self.pool.result(jobs[0])["Output"]["Volume"], 2000.0)
        self.assertAlmostEqual(self.pool.result(jobs[1])["Output"]["Volume"], cyl.Shape.Volume)

    def testTheFilesOfAValueTheLogHolds(self):
        """A value the log holds is not saved again in its version: its
        files are its attachments in the log -- two fillets' edge lists,
        each its own (log sec 23.3)"""
        import Part  # noqa: F401

        fillets = []
        for i, count in enumerate((12, 4)):
            box = self.doc.addObject("Part::Box", "Box")
            box.Placement.Base = App.Vector(20 * i, 0, 0)
            self.doc.recompute()
            fillet = self.doc.addObject("Part::Fillet", "Fillet")
            fillet.Base = box
            fillet.Edges = [(e + 1, 1.0, 1.0) for e in range(count)]
            fillets.append(fillet.Name)
        self.doc.recompute()
        self.doc.openTransaction("Edit")
        self.doc.getObject(fillets[1]).Edges = [(e + 1, 0.5, 0.5) for e in range(3)]
        self.doc.commitTransaction()
        self.doc.recompute()
        for store in (True, False):
            group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
            group.SetBool("ReadStore", store)
            self.addCleanup(group.RemBool, "ReadStore")
            self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
            job = self.submit("test.edges", {"Objects": fillets})
            self.assertTrue(self.pool.wait(120))
            result = self.pool.result(job)
            self.assertEqual(result["Status"], "Done", result)
            self.assertEqual(result["Output"], {fillets[0]: 12, fillets[1]: 3}, store)
            self.pool.stop()

    def testAFileASaveWroteGoesWithItsValue(self):
        """A save stores each value as a part of its version, and the log
        holds it from there: the file a list wrote beside it -- a fillet's
        `Fillet.Edges.bin` -- is its attachment, or a version after the
        save, which claims the value, names a file it does not carry"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        fillet = self.doc.addObject("Part::Fillet", "Fillet")
        fillet.Base = box
        fillet.Edges = [(e + 1, 1.0, 1.0) for e in range(12)]
        self.doc.recompute()
        path = os.path.join(tempfile.gettempdir(), "TestWorkerPool-%d.TStd" % os.getpid())
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        self.doc.saveCopy(path)
        for store in (True, False):
            group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
            group.SetBool("ReadStore", store)
            self.addCleanup(group.RemBool, "ReadStore")
            self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
            self.assertGreater(self.pool.info()["Version"], 0)
            job = self.submit("test.edges", {"Objects": ["Fillet"]})
            self.assertTrue(self.pool.wait(120))
            result = self.pool.result(job)
            self.assertEqual(result["Output"], {"Fillet": 12}, (store, result))
            self.pool.stop()

    def testTheVersionIsHeldWhileTheWorkersHoldIt(self):
        """Retention lets an unnamed version go past the number kept, but
        not one the pool's copy is: a worker started later reads it"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetInt("TransactionLogKeepVersions", 2)
        self.addCleanup(group.RemInt, "TransactionLogKeepVersions")
        self.settings(1, idle=0)
        self.assertTrue(self.pool.start())
        held = self.pool.info()["Version"]
        for _ in range(4):
            self.doc.snapshotTransactionLog()
        nums = [v["num"] for v in self.doc.getTransactionVersions()]
        self.assertIn(held, nums)
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 0, 30))
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)
        self.pool.stop()
        self.doc.snapshotTransactionLog()
        nums = [v["num"] for v in self.doc.getTransactionVersions()]
        self.assertNotIn(held, nums)

    def testATransactionOpenTakesASavedCopy(self):
        self.doc.openTransaction("Open")
        self.obj.Integer = 43  # the transaction is open from its first write
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.assertEqual(self.pool.info()["Version"], 0)
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 43)
        self.doc.abortTransaction()

    def testClaimTakesBackWhatIsQueuedAndWaitsForWhatRuns(self):
        self.settings(1)
        self.assertTrue(self.pool.start())
        jobs = [self.submit("test.sleep", {"Seconds": 0.3}) for _ in range(4)]
        self.assertTrue(self.waitFor(lambda: self.pool.state(jobs[0]) == "Running"))
        self.assertEqual(self.pool.state(jobs[-1]), "Queued")
        self.assertEqual(self.pool.claim(jobs[-1]), "Yours")
        self.assertEqual(self.pool.state(jobs[-1]), "Unknown")
        self.assertEqual(self.pool.claim(jobs[0]), "Done")
        self.assertEqual(self.pool.result(jobs[0])["Status"], "Done")
        self.assertEqual(self.pool.claim(jobs[0]), "Unknown")
        self.assertTrue(self.pool.wait(120))
        self.assertIsNone(self.pool.result(jobs[-1]))  # the client's, never a worker's
        for job in jobs[1:-1]:
            self.assertEqual(self.pool.result(job)["Status"], "Done")

    def testAWorkerThatDiesHasItsJobDoneAgain(self):
        marker = os.path.join(tempfile.gettempdir(), "TestWorkerPool-%d.died" % os.getpid())
        if os.path.exists(marker):
            os.remove(marker)
        self.addCleanup(lambda: os.path.exists(marker) and os.remove(marker))
        self.assertTrue(self.pool.start())
        job = self.submit("test.dieonce", {"Marker": marker})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        with open(marker) as f:
            died = int(f.read())
        self.assertNotEqual(result["Output"]["Pid"], died)
        self.assertGreaterEqual(self.pool.info()["Spawned"], 2)

    def testAWorkerKilledMidJob(self):
        self.assertTrue(self.pool.start())
        job = self.submit("test.sleep", {"Seconds": 2.0})
        self.assertTrue(self.waitFor(lambda: self.pool.state(job) == "Running"))
        pids = self.pool.info()["Pids"]
        self.assertTrue(pids)
        import signal

        for pid in pids:
            os.kill(pid, signal.SIGKILL if hasattr(signal, "SIGKILL") else signal.SIGTERM)
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        self.assertNotIn(result["Output"]["Pid"], pids)

    def testABusyWorkerEndsWithItsProgram(self):
        """A worker in a job of minutes as its program is killed ends with it
        (registers 1182, 1197). It read from the pipe between them that the
        program was gone, and read it between two jobs only"""
        import subprocess

        exe = _consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        fd, script = tempfile.mkstemp(suffix=".py")
        self.addCleanup(os.remove, script)
        with os.fdopen(fd, "w") as f:
            f.write(
                "import os, signal, sys, time\n"
                "import FreeCAD as App\n"
                "App.ParamGet('User parameter:BaseApp/Preferences/Workers').SetInt('Workers', 1)\n"
                "doc = App.newDocument('Killed')\n"
                "pool = App.workerPool(doc)\n"
                "assert pool.start()\n"
                "job = pool.submit('test.sleep', {'Seconds': 120.0}, module=%r)\n"
                "end = time.time() + 120\n"
                "while pool.state(job) != 'Running' and time.time() < end:\n"
                "    pool.poll(50)\n"
                "time.sleep(1)\n"
                "print('workers', pool.state(job), *pool.info()['Pids'], flush=True)\n"
                "os.kill(os.getpid(), getattr(signal, 'SIGKILL', signal.SIGTERM))\n" % MODULE)
        # Into a file: a pipe a worker holds too would be read until it ends
        with tempfile.TemporaryFile() as out:
            subprocess.run([exe, script], stdin=subprocess.DEVNULL, stdout=out,
                           stderr=subprocess.STDOUT, timeout=300)
            out.seek(0)
            text = out.read().decode("utf-8", "replace")
        said = [line for line in text.splitlines() if "workers " in line]
        self.assertTrue(said, text[-600:])
        words = said[-1][said[-1].index("workers "):].split()
        self.assertEqual(words[1], "Running", said)
        pids = [int(word) for word in words[2:]]
        self.assertTrue(pids, said)
        try:
            end = time.time() + 5
            while any(_alive(pid) for pid in pids) and time.time() < end:
                time.sleep(0.1)
            self.assertEqual([pid for pid in pids if _alive(pid)], [],
                             "still there five seconds after its program")
        finally:
            import signal

            for pid in pids:
                if _alive(pid):
                    os.kill(pid, getattr(signal, "SIGKILL", signal.SIGTERM))

    def testFailedAndUnfit(self):
        self.assertTrue(self.pool.start())
        failed = self.submit("test.fail")
        unfit = self.submit("test.unfit")
        unknown = self.pool.submit("test.nosuchkind", {})
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(failed)
        self.assertEqual(result["Status"], "Failed")
        self.assertIn("asked to fail", result["Error"])
        result = self.pool.result(unfit)
        self.assertEqual(result["Status"], "Unfit")
        self.assertIn("not here", result["Error"])
        self.assertEqual(self.pool.result(unknown)["Status"], "Unfit")
        # Still there for the next
        job = self.submit("test.echo", {"After": True})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Status"], "Done")

    def messageMost(self, most):
        """Messages past `most` bytes refused, for this test: the seam of
        WorkerPool::messageMost() (docs/WorkerProcess.md sec 80), which a
        worker reads from its environment -- so no standing worker, which
        was started before it was set, and the pool's workers ended"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("Standby", False)
        self.addCleanup(group.RemBool, "Standby")
        os.environ["FC_WORKER_MESSAGE_MOST"] = str(most)
        self.addCleanup(os.environ.pop, "FC_WORKER_MESSAGE_MOST", None)
        self.newWorker()

    def testAJobTooBigToSendFailsAndKeepsItsWorker(self):
        """A job past what a message carries is not sent: it fails saying
        so, and the worker it was for is kept. Sent, the length cut short,
        the worker read the rest as messages and was ended for it, the job
        went to another to end that one too, and it failed as a death
        (docs/WorkerProcess.md secs 77, 80)"""
        self.messageMost(64 * 1024)
        first = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        pid = self.pool.result(first)["Output"]["Pid"]
        spawned = self.pool.info()["Spawned"]
        big = self.submit("test.echo", {"Text": "x" * (128 * 1024)})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(big)
        self.assertEqual(result["Status"], "Failed", result)
        self.assertIn("more than a message carries", result["Error"])
        self.assertFalse(result["Died"], result)
        # the same worker makes the next one
        after = self.submit("test.echo", {"After": True})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(after)
        self.assertEqual(result["Status"], "Done", result)
        self.assertEqual(result["Output"]["Pid"], pid)
        self.assertEqual(self.pool.info()["Spawned"], spawned)

    def testAResultTooBigToSendFailsAndKeepsItsWorker(self):
        """A worker's result past what a message carries is answered as a
        failure saying so, and the worker goes on to the next job. Before,
        its send failed, the worker ended, and the job went to another to
        end that one too: a death over nothing it did (sec 80)"""
        self.messageMost(64 * 1024)
        first = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        pid = self.pool.result(first)["Output"]["Pid"]
        spawned = self.pool.info()["Spawned"]
        big = self.submit("test.big", {"Bytes": 128 * 1024})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(big)
        self.assertEqual(result["Status"], "Failed", result)
        self.assertIn("its result is", result["Error"])
        self.assertIn("more than a message carries", result["Error"])
        self.assertFalse(result["Died"], result)
        # under the size it is sent
        small = self.submit("test.big", {"Bytes": 1024})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(small)
        self.assertEqual(result["Status"], "Done", result)
        self.assertEqual(len(result["Output"]["Big"]), 1024)
        self.assertEqual(result["Output"]["Pid"], pid)
        self.assertEqual(self.pool.info()["Spawned"], spawned)

    def testAnAddonsGuiCallsAreThereInAWorker(self):
        """An addon's module calls FreeCADGui at import: in a worker the
        registry is real and nothing raises (docs/WorkerProcess.md sec 72)"""
        self.assertTrue(self.pool.start())
        job = self.submit("test.guiregistry")
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        out = result["Output"]
        self.assertIn("TestWorkerPool_Cmd", out["Commands"])
        self.assertEqual((out["Translated"], out["Selection"], out["Dialog"], out["Standing"]),
                         ("text", 0, False, True))

    def testAJobThatUsedAStandInIsUnfit(self):
        """A job of a Python kind that used what a worker only stands in for
        is unfit, done by the client (sec 72)"""
        self.assertTrue(self.pool.start())
        job = self.submit("test.guifake")
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Unfit", result)
        self.assertIn("FreeCADGui", result["Error"])

    def testAFileWritten(self):
        self.assertTrue(self.pool.start())
        job = self.submit("test.write", {"Text": "made there"})
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done")
        self.assertTrue(result["File"].startswith(self.pool.info()["Directory"]))
        with open(result["File"]) as f:
            self.assertEqual(f.read(), "made there")

    def testCancel(self):
        self.settings(1)
        self.assertTrue(self.pool.start())
        first = self.submit("test.sleep", {"Seconds": 0.3}, tag="a")
        others = [self.submit("test.echo", {}, tag="b") for _ in range(3)]
        self.assertEqual(self.pool.cancel("b"), 3)
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(first)["Status"], "Done")
        for job in others:
            self.assertIsNone(self.pool.result(job))
        self.assertEqual(self.pool.info()["Done"], 1)

    def readyWorker(self):
        """A worker standing, its start measured: the pid"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        job = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Status"], "Done")
        self.assertGreater(self.pool.info()["StartSeconds"], 0)
        return self.pool.info()["Pids"][0]

    def longJobRunning(self, kind="test.sleep", **submit):
        """A job of a minute, run past EndAfter"""
        inputs = {"Seconds": 60.0, "Object": "Feature", "Property": "Integer"}
        job = self.pool.submit(kind, inputs, module=MODULE, **submit)
        self.assertGreater(job, 0)
        self.assertTrue(self.waitFor(lambda: self.pool.state(job) == "Running"))
        after = self.pool.info()["EndAfter"]
        self.assertGreaterEqual(after, self.pool.info()["StartSeconds"])
        began = time.time()
        self.waitFor(lambda: time.time() - began > after + 0.2, after + 10)
        return job

    def gone(self, pid):
        return not _alive(pid)

    def testACancelledLongJobEndsItsWorker(self):
        """A running job cancelled after it ran past EndAfter -- longer than a
        worker takes to start, and 2 s -- ends its worker (docs/WorkerProcess.md sec 26): the minute it would
        go on making is not spent, and the next job has a new worker"""
        pid = self.readyWorker()
        job = self.longJobRunning(tag="long")
        began = time.time()
        self.assertEqual(self.pool.cancel("long"), 1)
        info = self.pool.info()
        self.assertEqual(info["Ended"], 1, info)
        self.assertEqual((info["Busy"], info["Failed"]), (0, 0), info)
        self.assertNotIn(pid, info["Pids"])
        self.assertTrue(self.gone(pid))
        self.assertEqual(self.pool.state(job), "Unknown")
        after = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(after)
        self.assertEqual(result["Status"], "Done", result)
        self.assertNotEqual(result["Output"]["Pid"], pid)
        self.assertLess(time.time() - began, 30)
        self.assertIsNone(self.pool.result(job))  # cancelled: no one is told
        self.assertTrue(self.pool.info()["Started"])

    def testAJobCancelledSoonLetsItsWorkerFinish(self):
        """Cancelled before it ran past EndAfter: the worker finishes it, and
        is there for the next"""
        pid = self.readyWorker()
        inputs, letGo = self.held()
        job = self.submit("test.sleep", inputs, tag="short")
        self.assertTrue(self.waitFor(lambda: self.pool.state(job) == "Running"))
        self.assertEqual(self.pool.cancel("short"), 1)
        self.assertEqual(self.pool.info()["Ended"], 0)
        self.assertEqual(self.pool.info()["Busy"], 1)
        letGo()
        after = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(after)["Output"]["Pid"], pid)
        self.assertEqual(self.pool.info()["Spawned"], 1)

    def testALongJobAnEditDropsEndsItsWorker(self):
        """The same for a job an edit of what it reads drops: handed back
        Cancelled, its worker ended"""
        pid = self.readyWorker()
        job = self.longJobRunning("test.sleepread", reads=["Feature"])
        self.doc.openTransaction("Edit")
        self.obj.Integer = 7
        self.doc.commitTransaction()
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Cancelled", result)
        self.assertFalse(result["Died"])
        info = self.pool.info()
        self.assertEqual(info["Ended"], 1, info)
        self.assertNotIn(pid, info["Pids"])
        after = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120), self.pool.info())
        self.assertEqual(self.pool.result(after)["Output"]["Value"], 7)

    def testEndDroppedOffLetsTheWorkerFinish(self):
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("EndDropped", False)
        self.addCleanup(group.RemBool, "EndDropped")
        pid = self.readyWorker()
        self.longJobRunning(tag="t")
        self.assertEqual(self.pool.cancel("t"), 1)
        info = self.pool.info()
        self.assertEqual((info["Ended"], info["Busy"], info["Pids"]), (0, 1, [pid]), info)
        self.pool.stop()

    def listen(self, everyone=False):
        """What this process's Console says from now: (notifier, text,
        level), a worker's only unless `everyone`"""
        heard = []

        def observer(notifier, message, level):
            if everyone or notifier.startswith("worker ") or "(worker " in notifier:
                heard.append((notifier, message, level))

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)
        return heard

    def testWhatAWorkerSaysIsSaidHereWithItsResult(self):
        """What a job's worker says through its Console comes with the
        result, and is said here, the worker its notifier
        (docs/WorkerProcess.md sec 27): a log line only if asked for, what
        another thread said before the result"""
        heard = self.listen()
        self.assertTrue(self.pool.start())
        job = self.submit("test.say", {"Say": [["Warning", "careful"], ["Message", "made"],
                                               ["Log", "in detail"], ["Error", "wrong"]],
                                       "Thread": "from a thread"})
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        said = [(m["Level"], m["Text"]) for m in result["Messages"]]
        self.assertEqual(said, [("Warning", "careful\n"), ("Message", "made\n"),
                                ("Error", "wrong\n"), ("Warning", "from a thread\n")])
        name = "worker %d" % result["Messages"][0]["Worker"]
        self.assertEqual(heard, [(name, text, level) for level, text in said])

    def testALogLineIsSaidWhenAskedFor(self):
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("RelayLog", True)
        self.addCleanup(group.RemBool, "RelayLog")
        heard = self.listen()
        self.assertTrue(self.pool.start())
        job = self.submit("test.say", {"Say": [["Log", "in detail"]]})
        self.assertTrue(self.pool.wait(120))
        said = [(m["Level"], m["Text"]) for m in self.pool.result(job)["Messages"]]
        self.assertEqual(said, [("Log", "in detail\n")])
        # With what it logged opening its copy, said at once
        self.assertIn(("in detail\n", "Log"), [h[1:] for h in heard])

    def testAnUnfitJobsWordsAreNotSaidHere(self):
        """Unfit, the job is done here, which says its own"""
        heard = self.listen()
        self.assertTrue(self.pool.start())
        job = self.submit("test.say", {"Say": [["Warning", "careful"]], "Unfit": True})
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Unfit")
        self.assertEqual([m["Text"] for m in result["Messages"]], ["careful\n"])
        self.assertEqual(heard, [])

    def testADroppedJobsWordsAreNotSaid(self):
        heard = self.listen()
        self.settings(1)
        self.assertTrue(self.pool.start())
        inputs, letGo = self.held(Say=[["Warning", "careful"]])
        job = self.submit("test.say", inputs, tag="t")
        self.assertTrue(self.waitFor(lambda: self.pool.state(job) == "Running"))
        self.pool.poll(200)  # what it said came
        self.assertEqual(self.pool.cancel("t"), 1)
        letGo()
        self.assertTrue(self.pool.wait(120))
        self.assertIsNone(self.pool.result(job))
        self.assertEqual(self.pool.info()["Ended"], 0)
        self.assertEqual(heard, [])

    def droppedBy(self, change):
        """What a running job that says nothing of what it reads is dropped
        with when `change` is made to the document"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        inputs, letGo = self.held()
        job = self.submit("test.sleep", inputs)
        self.assertTrue(self.waitFor(lambda: self.pool.state(job) == "Running"))
        change()
        result = self.pool.result(job)
        letGo()
        self.assertTrue(self.pool.wait(120))
        return result["Status"], result["Error"]

    def testADroppedJobNamesAnObjectAdded(self):
        """A drop names what changed, where it is shown with no log on: an
        object added -- by its first write, the Label addObject() gives it
        before the document says it is added; a job that says nothing of what
        it reads is dropped by that (docs/WorkerProcess.md sec 109)"""
        got = self.droppedBy(lambda: self.doc.addObject("App::FeatureTest", "Added"))
        self.assertEqual(got, ("Cancelled", "the design changed: Added.Label written"))

    def testADroppedJobNamesAnObjectDeleted(self):
        """... an object deleted"""
        self.doc.addObject("App::FeatureTest", "Gone")
        self.doc.recompute()
        got = self.droppedBy(lambda: self.doc.removeObject("Gone"))
        self.assertEqual(got, ("Cancelled", "the design changed: Gone deleted"))

    def testADroppedJobNamesAPropertyAddedAndRemoved(self):
        """... a property added to an object, and one removed"""
        got = self.droppedBy(lambda: self.obj.addProperty("App::PropertyInteger", "Extra"))
        self.assertEqual(got, ("Cancelled", "the design changed: Feature.Extra added"))
        got = self.droppedBy(lambda: self.obj.removeProperty("Extra"))
        self.assertEqual(got, ("Cancelled", "the design changed: Feature.Extra removed"))

    def testAPropertyThatIsNotSavedDropsNoJob(self):
        """... but one that no save writes, added or removed, is no change of
        the design: a shape's cache is one, which the program gives an object
        the first time a shape is asked of it (register 1266)"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        for what, change in (
                ("added", lambda: self.obj.addProperty(
                    "App::PropertyInteger", "Kept", "", "", App.PropertyType.Prop_NoPersist)),
                ("removed", lambda: self.obj.removeProperty("Kept"))):
            with self.subTest(what):
                inputs, letGo = self.held()
                job = self.submit("test.sleep", inputs)
                self.assertTrue(self.waitFor(lambda: self.pool.state(job) == "Running"))
                change()
                self.assertEqual(self.pool.state(job), "Running")
                letGo()
                self.assertTrue(self.pool.wait(120))
                result = self.pool.result(job)
                self.assertEqual((result["Status"], result["Error"]), ("Done", ""))

    def testAnEditDropsTheJobsAndMovesTheWorkers(self):
        """An edit drops the jobs that say nothing of what they read; the
        workers stay, and move to the next copy along the log's rows
        (docs/WorkerProcess.md sec 4)"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        pids = self.pool.info()["Pids"]
        copy = self.pool.info()["Copy"]
        self.assertTrue(os.path.isdir(copy))
        inputs, letGo = self.held()
        jobs = [self.submit("test.sleep", inputs) for _ in range(3)]
        self.assertTrue(self.waitFor(lambda: self.pool.state(jobs[0]) == "Running"))
        self.doc.openTransaction("Edit")
        self.obj.Integer = 7  # the design changed
        self.doc.commitTransaction()
        letGo()
        info = self.pool.info()
        self.assertTrue(info["Started"])
        self.assertTrue(info["Stale"])
        self.assertEqual(info["Workers"], 1)
        for job in jobs:
            result = self.pool.result(job)
            self.assertEqual(result["Status"], "Cancelled")
            self.assertEqual(result["Error"], "the design changed: Feature.Integer written")
        # The next job is made on the design as it is now, by the same
        # worker, moved there
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertFalse(self.pool.info()["Stale"])
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(job)
        self.assertEqual(result["Output"]["Value"], 7, result)
        info = self.pool.info()
        self.assertEqual(info["Pids"], pids)
        self.assertEqual(info["Spawned"], 1)
        self.assertEqual((info["Moves"], info["Reopens"]), (1, 0), info)
        self.assertNotEqual(info["Copy"], copy)
        self.assertFalse(os.path.exists(copy))  # no worker is on it

    def testAJobAnEditDoesNotReachRuns(self):
        """A job that says what it reads is dropped only by an edit of one
        of them, or of what they depend on"""
        self.settings(1)
        other = self.doc.addObject("App::FeatureTest", "Other")
        user = self.doc.addObject("App::FeatureTest", "User")
        user.setExpression("Integer", "Other.Integer + 1")
        self.doc.recompute()
        self.assertTrue(self.pool.start())
        first = self.pool.submit("test.sleep", {"Seconds": 0.3}, module=MODULE, reads=["Feature"])
        kept = self.pool.submit("test.read", {"Object": "Feature", "Property": "Integer"},
                                module=MODULE, reads=[self.obj])
        dropped = self.pool.submit("test.read", {"Object": "User", "Property": "Integer"},
                                   module=MODULE, reads=[user])
        self.assertTrue(first and kept and dropped)
        self.doc.openTransaction("Edit")
        other.Integer = 5  # what User depends on: not what Feature does
        self.doc.commitTransaction()
        self.assertEqual(self.pool.result(dropped)["Status"], "Cancelled")
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(first)["Status"], "Done")
        self.assertEqual(self.pool.result(kept)["Output"]["Value"], 42)
        self.assertTrue(self.pool.info()["Stale"])

    def testAPinnedJobIsMadeOnItsCopy(self):
        """A pinned job is made on the copy standing when it was submitted
        (docs/WorkerProcess.md sec 24): an edit does not drop it, and the
        copy it runs on goes only after it is done"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        copy = self.pool.info()["Copy"]
        inputs, letGo = self.held(Object="Feature", Property="Integer")
        pinned = self.pool.submit("test.sleepread", inputs, module=MODULE, pinned=True)
        self.assertGreater(pinned, 0)
        self.assertTrue(self.waitFor(lambda: self.pool.state(pinned) == "Running"))
        self.doc.openTransaction("Edit")
        self.obj.Integer = 7
        self.doc.commitTransaction()
        self.assertEqual(self.pool.state(pinned), "Running")
        # The next job takes a newer copy; the worker moves to it after
        after = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertNotEqual(self.pool.info()["Copy"], copy)
        self.assertTrue(os.path.isdir(copy))  # the pinned job is made there
        letGo()
        self.assertTrue(self.pool.wait(120))
        result = self.pool.result(pinned)
        self.assertEqual(result["Status"], "Done", result)
        self.assertEqual(result["Output"]["Value"], 42)
        self.assertEqual(self.pool.result(after)["Output"]["Value"], 7)
        self.assertFalse(os.path.exists(copy))
        self.assertEqual(self.pool.info()["Spawned"], 1)

    def testAPinnedJobNoWorkerTookIsCancelledByANewerCopy(self):
        """Queued behind another when the design moved on: no worker is left
        on its copy, and it comes back Cancelled"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        busy = self.submit("test.sleep", {"Seconds": 0.5})
        pinned = self.pool.submit("test.read", {"Object": "Feature", "Property": "Integer"},
                                  module=MODULE, pinned=True)
        self.assertTrue(self.waitFor(lambda: self.pool.state(busy) == "Running"))
        self.assertEqual(self.pool.state(pinned), "Queued")
        self.doc.openTransaction("Edit")
        self.obj.Integer = 7
        self.doc.commitTransaction()
        self.assertEqual(self.pool.result(busy)["Status"], "Cancelled")
        self.assertEqual(self.pool.state(pinned), "Queued")  # an edit alone keeps it
        after = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        result = self.pool.result(pinned)
        self.assertEqual(result["Status"], "Cancelled", result)
        self.assertIn("before a worker", result["Error"])
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(after)["Output"]["Value"], 7)

    def testMovesAlongTheLog(self):
        """Shapes changed, an object added and one removed: the worker's
        copy follows the rows, and is the design"""
        import Part  # noqa: F401

        self.settings(1)
        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cylinder")
        cyl.Placement.Base = App.Vector(5, 5, -1)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = cyl
        gone = self.doc.addObject("App::FeatureTest", "Gone")
        self.doc.recompute()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.submit("test.volume", {"Object": "Cut"})
        self.assertTrue(self.pool.wait(120))
        self.assertAlmostEqual(self.pool.result(job)["Output"]["Volume"], cut.Shape.Volume)
        pids = self.pool.info()["Pids"]
        for step in range(3):
            self.doc.openTransaction("Edit %d" % step)
            box.Height = 12 + step
            cyl.Radius = 2 + step * 0.5
            if step == 1:
                self.doc.addObject("App::FeatureTest", "Added")
                self.doc.removeObject(gone.Name)
            self.doc.commitTransaction()
            self.doc.recompute()
            jobs = [self.submit("test.volume", {"Object": "Cut"}), self.submit("test.names")]
            self.assertTrue(self.pool.wait(120))
            volume, names = (self.pool.result(j) for j in jobs)
            self.assertEqual(volume["Status"], "Done", volume)
            self.assertAlmostEqual(volume["Output"]["Volume"], cut.Shape.Volume, 6)
            self.assertEqual(names["Output"]["Names"], sorted(o.Name for o in self.doc.Objects))
        info = self.pool.info()
        self.assertEqual(info["Pids"], pids)
        self.assertEqual((info["Moves"], info["Reopens"]), (3, 0), info)

    def testTheCopySpellsNamesAsThisTable(self):
        """A copy opened from the log took the new-document mode of naming
        an element's index; an older file's table spells them whole, and
        every name the worker made then differed from this process's
        (docs/WorkerProcess.md sec 20)"""
        self.settings(1)
        for indexed in (not self.doc.Hasher.IndexedNames, self.doc.Hasher.IndexedNames):
            self.doc.Hasher.IndexedNames = indexed
            self.pool.stop()
            self.assertTrue(self.pool.start())
            job = self.submit("test.indexed")
            self.assertTrue(self.pool.wait(120))
            result = self.pool.result(job)
            self.assertEqual(result["Status"], "Done", result)
            self.assertEqual(result["Output"]["Indexed"], indexed)

    def testAnObjectAddedOrRemovedAlone(self):
        """No value of the design changes, and the copy is stale all the
        same"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        job = self.submit("test.names")
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Names"], ["Feature"])
        for step in range(2):
            self.doc.openTransaction("Step")
            if step == 0:
                self.doc.addObject("App::FeatureTest", "Alone")
            else:
                self.doc.removeObject("Alone")
            self.doc.commitTransaction()
            self.assertTrue(self.pool.info()["Stale"])
            job = self.submit("test.names")
            self.assertTrue(self.pool.wait(120))
            want = sorted(o.Name for o in self.doc.Objects)
            self.assertEqual(self.pool.result(job)["Output"]["Names"], want)
        self.assertEqual(self.pool.info()["Moves"], 2, self.pool.info())

    def testAnEditWithUndoOffMoves(self):
        """With undo off the log still records each write, in a transaction
        of its own that the next copy commits, as a save does: the workers
        move along its row"""
        self.settings(1)
        self.assertTrue(self.pool.start())
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 42)
        undo = self.doc.UndoMode
        self.doc.UndoMode = 0
        self.obj.Integer = 8
        job = self.submit("test.read", {"Object": "Feature", "Property": "Integer"})
        self.assertTrue(self.pool.wait(120))
        self.doc.UndoMode = undo
        self.assertEqual(self.pool.result(job)["Output"]["Value"], 8)
        info = self.pool.info()
        self.assertEqual((info["Moves"], info["Reopens"]), (1, 0), info)

    def testFromASavedCopyTheWorkersReopen(self):
        """A worker on a copy saved with a transaction open has no version
        to move from: it opens the next copy whole -- a fillet whose edge
        list the save wrote among them"""
        import Part  # noqa: F401

        self.settings(1)
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        fillet = self.doc.addObject("Part::Fillet", "Fillet")
        fillet.Base = box
        fillet.Edges = [(e + 1, 1.0, 1.0) for e in range(12)]
        self.doc.recompute()
        self.doc.openTransaction("Open")
        self.obj.Integer = 43
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.assertEqual(self.pool.info()["Version"], 0)
        job = self.submit("test.edges", {"Objects": ["Fillet"]})
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Output"], {"Fillet": 12})
        self.doc.commitTransaction()
        self.doc.openTransaction("Edit")
        box.Height = 20
        self.doc.commitTransaction()
        self.doc.recompute()
        jobs = [self.submit("test.edges", {"Objects": ["Fillet"]}),
                self.submit("test.volume", {"Object": "Fillet"})]
        self.assertTrue(self.pool.wait(120))
        self.assertGreater(self.pool.info()["Version"], 0)
        self.assertEqual(self.pool.result(jobs[0])["Output"], {"Fillet": 12})
        self.assertAlmostEqual(self.pool.result(jobs[1])["Output"]["Volume"],
                               fillet.Shape.Volume, 6)
        info = self.pool.info()
        self.assertEqual((info["Moves"], info["Reopens"]), (0, 1), info)

    def testIdleWorkersGo(self):
        self.settings(1, idle=0.5)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("KeepOpen", False)  # the last is kept otherwise (sec 70)
        self.addCleanup(group.RemBool, "KeepOpen")
        self.assertTrue(self.pool.start())
        job = self.submit("test.echo")
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Status"], "Done")
        self.assertTrue(self.waitFor(lambda: self.pool.info()["Workers"] == 0, 30))
        self.assertTrue(self.pool.info()["Started"])  # the copy stands
        job = self.submit("test.echo")  # a worker again, on it
        self.assertTrue(self.pool.wait(120))
        self.assertEqual(self.pool.result(job)["Status"], "Done")
        self.assertEqual(self.pool.info()["Spawned"], 2)

    def testOff(self):
        self.settings(0)
        self.assertFalse(self.pool.start())
        self.assertIn("workers are off", self.pool.info()["Reason"])
        self.assertEqual(self.pool.submit("test.echo", {}), 0)

    def testTheDocumentClosingEndsThem(self):
        self.assertTrue(self.pool.start())
        directory = self.pool.info()["Directory"]
        pids = self.pool.info()["Pids"]
        other = App.newDocument("WorkerPoolOther")
        App.closeDocument(other.Name)
        self.assertTrue(os.path.isdir(directory))
        App.closeDocument(self.doc.Name)
        self.assertFalse(os.path.exists(directory))
        for pid in pids:
            gone = False
            for _ in range(100):
                if not _alive(pid):
                    gone = True
                    break
                time.sleep(0.02)
            self.assertTrue(gone, pid)
        self.doc = App.newDocument("WorkerPool")  # for tearDown

    def testAWorkerStartedWhileAFileIsOpenHoldsNoHandleToIt(self):
        """A worker or a service helper started while this process has a file
        open holds no handle to it: a child is given its own pipes and
        nothing else. On Windows a child started with handle inheritance on
        took every inheritable handle open at that moment -- a save's
        temporary file among them, which the C runtime opens inheritable --
        and held it while it lived, so the save's rename onto the project
        file was refused for as long (register 547). The file is opened the
        way the C runtime opens one, inheritable"""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "held.bin")
        handle = _openInheritable(path)
        try:
            spawned = self.pool.info()["Spawned"]
            self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
            job = self.submit("test.echo")
            self.assertTrue(self.pool.wait(120), self.pool.info())
            pid = self.pool.result(job)["Output"]["Pid"]
            # the instrument: a worker was started while the file was open
            self.assertGreater(self.pool.info()["Spawned"], spawned, self.pool.info())
            try:
                import Part

                # a service helper, started now if none is running
                Part.meshShape(Part.makeBox(1, 1, 1), 0.1, 0.5)
            except ImportError:
                pass
            holders = _holdersOf(path, pid)
            if holders is None:
                self.skipTest("nothing here says which processes hold a file: no Restart "
                              "Manager, no /proc, no lsof")
            self.assertEqual(holders, [], "children holding the file: %s" % holders)
        finally:
            _closeInheritable(handle)
        moved = path + ".moved"
        os.rename(path, moved)
        self.assertTrue(os.path.exists(moved))


def _openInheritable(path):
    """A file open for writing, inheritable by a child started now: what the
    C runtime hands a save (Windows), or a descriptor without close-on-exec
    (elsewhere)"""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        class SecurityAttributes(ctypes.Structure):
            _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p),
                        ("bInheritHandle", wintypes.BOOL)]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateFileW.restype = ctypes.c_void_p
        sa = SecurityAttributes(ctypes.sizeof(SecurityAttributes), None, True)
        # GENERIC_WRITE, shared for reading, CREATE_ALWAYS, normal
        handle = kernel32.CreateFileW(path, 0x40000000, 1, ctypes.byref(sa), 2, 0x80, None)
        if handle in (None, ctypes.c_void_p(-1).value):
            raise OSError(ctypes.get_last_error(), "CreateFileW", path)
        return handle
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    os.set_inheritable(fd, True)
    return fd


def _closeInheritable(handle):
    if sys.platform == "win32":
        import ctypes

        ctypes.WinDLL("kernel32").CloseHandle(ctypes.c_void_p(handle))
    else:
        os.close(handle)


def _holdersOf(path, pid):
    """The processes other than this one holding `path` open: every one the
    Restart Manager names on Windows; elsewhere, `pid` if one of its
    descriptors is the file -- read from /proc on Linux, from lsof on
    macOS. None where there is no way to tell, which is no answer: the test
    skips rather than pass on nothing looked at"""
    if sys.platform == "win32":
        import ctypes
        from ctypes import wintypes

        rm = ctypes.WinDLL("rstrtmgr")

        class UniqueProcess(ctypes.Structure):
            _fields_ = [("pid", wintypes.DWORD), ("start", wintypes.FILETIME)]

        class ProcessInfo(ctypes.Structure):
            _fields_ = [("process", UniqueProcess), ("app", ctypes.c_wchar * 256),
                        ("service", ctypes.c_wchar * 64), ("type", ctypes.c_int),
                        ("status", wintypes.ULONG), ("session", wintypes.DWORD),
                        ("restartable", wintypes.BOOL)]

        session = wintypes.DWORD()
        key = ctypes.create_unicode_buffer(64)
        if rm.RmStartSession(ctypes.byref(session), 0, key):
            raise OSError("RmStartSession")
        try:
            files = (ctypes.c_wchar_p * 1)(path)
            if rm.RmRegisterResources(session, 1, files, 0, None, 0, None):
                raise OSError("RmRegisterResources")
            needed = wintypes.UINT(0)
            count = wintypes.UINT(32)
            infos = (ProcessInfo * 32)()
            reasons = wintypes.DWORD()
            if rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(count), infos,
                            ctypes.byref(reasons)):
                raise OSError("RmGetList")
            return sorted(infos[i].process.pid for i in range(count.value)
                          if infos[i].process.pid != os.getpid())
        finally:
            rm.RmEndSession(session)
    real = os.path.realpath(path)
    fds = "/proc/%d/fd" % pid
    if os.path.isdir(fds):
        for fd in os.listdir(fds):
            try:
                if os.path.realpath(os.path.join(fds, fd)) == real:
                    return [pid]
            except OSError:
                pass
        return []
    lsof = shutil.which("lsof") or ("/usr/sbin/lsof" if os.path.exists("/usr/sbin/lsof") else None)
    if lsof:
        import subprocess

        # -Fn: one "n<name>" line per open file of the process
        out = subprocess.run([lsof, "-n", "-P", "-p", str(pid), "-Fn"], capture_output=True,
                             text=True).stdout
        for line in out.splitlines():
            if line.startswith("n") and os.path.realpath(line[1:]) == real:
                return [pid]
        return []
    return None


class TestWorkerRecompute(unittest.TestCase):
    """A recompute made by a worker, the pool's second client
    (docs/WorkerProcess.md sec 19)"""

    def setUp(self):
        # Expressions evaluated natively, here and in the workers (which take
        # this setting with the copy of the configuration their pool writes):
        # with a Pyodide runtime installed they are routed to the sandbox,
        # and a worker's first routed one boots its guest, 1.7 s on the mini
        # -- what the splits' timings would then measure (WorkerProcess.md
        # sec 66)
        sandbox = App.ParamGet("User parameter:BaseApp/Preferences/Expression/Sandbox")
        if "Evaluate" in sandbox.GetBools():
            self.addCleanup(sandbox.SetBool, "Evaluate", sandbox.GetBool("Evaluate"))
        else:
            self.addCleanup(sandbox.RemBool, "Evaluate")
        sandbox.SetBool("Evaluate", False)
        self.doc = App.newDocument("WorkerRecompute")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        self.pool = App.workerPool(self.doc)

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def counted(self, name, **values):
        obj = self.doc.addObject("App::FeaturePython", name)
        _Counted(obj)
        for key, value in values.items():
            setattr(obj, key, value)
        return obj

    def touched(self):
        return sorted(o.Name for o in self.doc.Objects if "Touched" in o.State)

    def byWorker(self):
        info = self.pool.recomputeInfo()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.recomputing())
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        self.assertFalse(self.pool.recomputing())
        return self.pool.recomputeInfo()

    def splitChains(self):
        """Base read by two slow branches, Left (2.0 s) and Right (1.5 s, a
        _Crashing not set to crash),
        each read by a tail: made once here, its times known; two workers
        allowed (this class allows one)"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 2)
        # The default (2 s) is past what these save (1.5 s): the tests' own
        group.SetFloat("SplitSeconds", 1.0)
        self.addCleanup(group.RemFloat, "SplitSeconds")
        self.pool.expectedRecompute()  # notes what each takes from now
        base = self.counted("Base", Input=1)
        left = self.counted("Left", Sleep=2.0)
        left.setExpression("Input", "Base.Result")
        right = self.doc.addObject("App::FeaturePython", "Right")
        _Crashing(right)
        right.Crash = False
        right.Sleep = 1.5
        right.setExpression("Input", "Base.Result")
        tails = []
        for name, reads in (("LeftTail", "Left"), ("RightTail", "Right")):
            tail = self.counted(name)
            tail.setExpression("Input", reads + ".Result")
            tails.append(tail)
        warm = self.counted("Warm")
        self.doc.recompute()
        # A worker that has made a job: the pool grows by one that has
        warm.Input = 1
        self.byWorker()
        self.standing(2)
        return base, left, right, tails

    def standing(self, n):
        """`n` workers standing, each having made a job: what a split test
        measures is the split, not a worker's start (docs/WorkerProcess.md
        sec 83). Jobs long enough that each new worker is up in time to
        take one. The pool grows by one at a time, once each worker has
        made a job, so it goes round until n have. It starts none while the
        machine's free memory is under its reserve either, which passes on
        one with other work: a minute for it"""
        deadline = time.time() + 60
        while True:
            jobs = [self.pool.submit("test.sleep", {"Seconds": 1.5}, module=MODULE)
                    for _ in range(n)]
            self.assertTrue(all(j > 0 for j in jobs), self.pool.info()["Reason"])
            self.assertTrue(self.pool.wait(120), self.pool.info())
            pids = {self.pool.result(j)["Output"]["Pid"] for j in jobs}
            if len(pids) == n or time.time() > deadline:
                break
        self.assertEqual(len(pids), n, self.pool.info())
        self.assertGreaterEqual(self.pool.info()["Workers"], n, self.pool.info())

    def partWithAMeasure(self):
        """An App::Part of a box and of an object that links the box without
        claiming it, its list as the window makes it -- which alone knows that
        from the view providers -- and a compound of the Part"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        measure = self.doc.addObject("App::FeaturePython", "Measure")
        measure.addProperty("App::PropertyLink", "Of")
        measure.Of = box
        part = self.doc.addObject("App::Part", "Whole")
        part.Group = [box, measure]
        self.doc.recompute()
        part._ExportChildren = [box, measure]
        compound = self.doc.addObject("Part::Compound", "All")
        compound.Links = [part]
        self.doc.recompute([compound])
        self.assertEqual(len(compound.Shape.Solids), 1)
        return part, box, measure, compound

    def testAWorkerKeepsThePartsListItWasSent(self):
        """What of an App::Part is in its shape is said by the list the window
        made. The worker, with no view providers, made its own by the links: a
        solid with a Draft dimension on it was out, and a compound, a cut or a
        drawing of the Part came back without it, unsaid (register 1286)"""
        part, box, measure, compound = self.partWithAMeasure()
        for time_, change in (
            ("on a new copy", lambda: compound.touch()),
            ("on one moved along", lambda: setattr(box, "Length", 12)),
            ("the Part recomputed too", lambda: (part.touch(), compound.touch())),
        ):
            with self.subTest(time_):
                change()
                info = self.byWorker()
                self.assertEqual(info["ExecutedHere"], 0, info)
                self.assertEqual(len(compound.Shape.Solids), 1)
                self.assertAlmostEqual(compound.Shape.Volume, box.Shape.Volume)
                self.assertEqual([o.Name for o in part._ExportChildren], ["Box", "Measure"])

    def testAMemberAWorkerAddsJoinsTheListItWasSent(self):
        """An execute() run in the worker puts a member in: that one is judged
        there, the others stay as they were sent (register 1286)"""
        part, box, measure, compound = self.partWithAMeasure()
        adding = self.doc.addObject("App::FeaturePython", "Adding")
        _Adding(adding)
        adding.Part = part
        # There already: a recompute that makes objects is not a worker's
        adding.Member = self.doc.addObject("Part::Box", "Late")
        adding.Member.Length = 33  # not the other box over again: that counts as one
        self.doc.recompute([adding.Member, adding])
        # Made after what adds the member
        compound.addProperty("App::PropertyLinkGlobal", "After")
        compound.After = adding
        adding.Input = 1
        compound.touch()
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["ExecutedHere"]), (0, 0), info)
        self.assertEqual([o.Name for o in part.Group], ["Box", "Measure", "Late"])
        # By the worker's list: this process has no view providers either, and
        # makes its own as the member comes in
        self.assertEqual([round(s.Volume) for s in compound.Shape.Solids], [1000, 3300])

    def testAWorkerReadsTheShapesThisProcessHas(self):
        """A given shape read by a feature a worker makes, the document's
        files text and binary: a shape's file may be the bytes of an
        attachment the log has already, a compound with nothing in it always
        (register 1280). The result is what this process makes of it"""
        import Part

        def described(shape):
            if shape.isNull():
                return "null"
            return (
                shape.ShapeType,
                len(shape.Vertexes),
                len(shape.Edges),
                len(shape.Faces),
                round(shape.Volume, 6),
            )

        said = []

        def listen(notifier, message, level):
            if "is missing from the document" in message:
                said.append(message)

        App.Console.AttachObserver(listen)
        self.addCleanup(App.Console.DetachObserver, listen)
        given = {
            "box": lambda: Part.makeBox(1, 2, 3),
            "line": lambda: Part.makeLine((0, 0, 0), (1, 2, 3)),
            "empty": lambda: Part.makeCompound([]),
        }
        readers = {
            "Compound": lambda obj, one, other: setattr(obj, "Links", [one]),
            "MultiFuse": lambda obj, one, other: setattr(obj, "Shapes", [other, one]),
            "Cut": lambda obj, one, other: (setattr(obj, "Base", other), setattr(obj, "Tool", one)),
        }
        for binary in (False, True):
            for kind, shape in given.items():
                App.closeDocument(self.doc.Name)
                self.doc = App.newDocument("WorkerRecompute")
                self.doc.PreferBinary = binary
                self.pool = App.workerPool(self.doc)
                one = self.doc.addObject("Part::Feature", "Given")
                one.Shape = shape()
                other = self.doc.addObject("Part::Feature", "Other")
                other.Shape = Part.makeBox(3, 3, 3)
                made = []
                for name, link in readers.items():
                    if kind == "line" and name != "Compound":
                        continue
                    obj = self.doc.addObject("Part::" + name, name)
                    link(obj, one, other)
                    made.append(obj)
                del said[:]
                info = self.byWorker()
                by_worker = {o.Name: (described(o.Shape), o.getStatusString()) for o in made}
                with self.subTest(binary=binary, given=kind, claim="a worker made it"):
                    self.assertEqual(info["ExecutedHereNames"], [], info)
                with self.subTest(binary=binary, given=kind, claim="its copy lacks no file"):
                    self.assertEqual(said, [])
                for obj in made:
                    obj.touch()
                self.doc.recompute()
                here = {o.Name: (described(o.Shape), o.getStatusString()) for o in made}
                with self.subTest(binary=binary, given=kind, claim="the same as here"):
                    self.assertEqual(by_worker, here)
                    self.assertEqual({state for _, state in here.values()}, {"Valid"})

    def withoutTheFileOf(self, path, name):
        """The archive at `path` without the files of property `name`"""
        members = ArchiveMembers.members(path)
        left = [m for m in members if not m[0].filename.startswith("blobs/" + name)]
        self.assertLess(len(left), len(members), [m[0].filename for m in members])
        with zipfile.ZipFile(path, "w") as archive:
            for member, data in left:
                archive.writestr(member, data)

    def testACopyLackingAFileOfTheDocumentIsNotWorkedOn(self):
        """What a worker makes from a property its copy left with nothing is
        not what the document gives: the recompute is done here, and the
        property named (register 1280)"""
        import Part

        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("FromLog", False)  # the copy a file, to take one out of
        self.addCleanup(group.RemBool, "FromLog")
        given = self.doc.addObject("Part::Feature", "Given")
        given.Shape = Part.makeBox(1, 2, 3)
        reads = self.doc.addObject("Part::Compound", "Reads")
        reads.Links = [given]
        said = []

        def listen(notifier, message, level):
            if "lacks the file" in message:
                said.append(message)

        App.Console.AttachObserver(listen)
        self.addCleanup(App.Console.DetachObserver, listen)
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        folder = self.pool.info()["Copy"]
        copies = [n for n in os.listdir(folder) if n.startswith(self.doc.Name + ".")]
        self.assertEqual(len(copies), 1, os.listdir(folder))
        self.withoutTheFileOf(os.path.join(folder, copies[0]), "Given.Shape")
        before = self.pool.recomputeInfo()["Applied"]
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Unfit"], info["Applied"]), (1, before), info)
        self.assertIn("Given.Shape", info["Reason"])
        self.assertEqual(len(said), 1, said)
        self.assertIn("Given.Shape", said[0])
        self.assertTrue(reads.Shape.isNull(), "nothing of it is put in")
        self.doc.recompute()
        self.assertAlmostEqual(reads.Shape.Volume, 6.0)

    def testAFileTheDocumentLacksTooLeavesTheWorkersResult(self):
        """Neither has the content: both work from the same nothing, and a
        worker makes it as any other (register 1280)"""
        import Part

        path = os.path.join(_temp.mkdtemp(), "lacking.TStd")
        given = self.doc.addObject("Part::Feature", "Given")
        given.Shape = Part.makeBox(1, 2, 3)
        whole = self.doc.addObject("Part::Feature", "Whole")
        whole.Shape = Part.makeBox(1, 1, 5)
        reads = self.doc.addObject("Part::Compound", "Reads")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.withoutTheFileOf(path, "Given.Shape")
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        self.assertTrue(self.doc.Given.Shape.isNull())
        self.doc.Reads.Links = [self.doc.Whole]
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertAlmostEqual(self.doc.Reads.Shape.Volume, 5.0)

    def testAPreviewStaysHere(self):
        """What a tool shows (addObject(..., preview=True), register 1232) is
        in no copy a worker is given: a recompute goes to the worker with one
        there, due too, and is put in; a preview made, changed or removed
        while the worker is at it keeps nothing from being put in"""
        real = self.counted("Real", Input=1)
        self.doc.recompute()
        shown = self.doc.addObject("App::FeaturePython", "Shown", preview=True)
        _Counted(shown)
        shown.Input = 5
        real.Input = 2
        applied = self.byWorker()["Applied"]
        self.assertEqual(real.Result, 4)
        self.assertEqual(shown.Result, 0)  # not made there

        real.Sleep = 1.0
        real.Input = 3
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        shown.Input = 6
        other = self.doc.addObject("App::FeatureTest", "Other", preview=True)
        other.Integer = 7
        self.doc.removeObject("Shown")
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Applied"], info["Cancelled"], info["Unfit"]), (applied + 1, 0, 0),
                         info)
        self.assertEqual(real.Result, 6)
        self.assertEqual(other.Integer, 7)

    def testWhatReadsAPreviewIsMadeHere(self):
        """A real object linked to a preview: the worker's copy has no such
        link, so the recompute is made here, and the reason names both"""
        real = self.counted("Real", Input=1)
        real.addProperty("App::PropertyLink", "Reads")
        self.doc.recompute()
        shown = self.doc.addObject("App::FeatureTest", "Shown", preview=True)
        real.Reads = shown
        real.Input = 2
        self.assertFalse(self.pool.recompute())
        reason = self.pool.recomputeInfo()["Reason"]
        self.assertIn("Real", reason)
        self.assertIn("Shown", reason)
        self.doc.recompute()
        self.assertEqual(real.Result, 4)

    def testAClassAWorkerCannotRestoreMakesTheRecomputeUnfit(self):
        """The copy's restore could not make a Python object: the copy is
        not worked on, the recompute answered unfit -- not cancelled, which
        left a recompute asked in the GUI undone -- naming the class and
        why (docs/WorkerProcess.md sec 72)"""
        obj = self.doc.addObject("App::FeaturePython", "OnlyHere")
        _OnlyHere(obj)
        obj.Input = 2
        self.doc.recompute()
        obj.Input = 3
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Unfit"], info["Cancelled"], info["Applied"]), (1, 0, 0), info)
        self.assertIn("TestWorkerPool._OnlyHere", info["Reason"])
        self.assertIn("cannot be restored in a worker", info["Reason"])

    def testAClassThisProcessCannotMakeIsHandedOverAllTheSame(self):
        """A document opened here without the module of one of its Python
        objects (an addon not installed): made by its base class here, and
        so in a worker, whose copy fails the same import. The pool tells the
        worker which objects it could not make itself, so that copy is not
        unfit: the recompute goes to a worker and is put in, with the result
        the same as made here (docs/WorkerProcess.md sec 93 as amended,
        report 294 -- one such object had sent every recompute here)"""
        folder = _temp.mkdtemp(prefix="fc-unmade-")
        self.addCleanup(shutil.rmtree, folder, True)
        module = "fc_unmade_%d" % os.getpid()
        source = os.path.join(folder, module + ".py")
        with open(source, "w", encoding="utf-8") as f:
            f.write(
                "class Kept:\n"
                "    def __init__(self, obj):\n"
                "        obj.addProperty('App::PropertyInteger', 'Input')\n"
                "        obj.Proxy = self\n"
                "    def execute(self, obj):\n"
                "        pass\n"
                "    def dumps(self):\n"
                "        return None\n"
                "    def loads(self, state):\n"
                "        return None\n"
            )
        sys.path.insert(0, folder)
        try:
            kept = __import__(module)
            gone = self.doc.addObject("App::FeaturePython", "Gone")
            kept.Kept(gone)
            self.counted("Plain", Input=2)
            self.doc.recompute()
            path = os.path.join(folder, "unmade.TStd")
            self.doc.saveAs(path)
            App.closeDocument(self.doc.Name)
        finally:
            sys.path.remove(folder)
            sys.modules.pop(module, None)
        # The module gone, as an addon that is not installed
        os.remove(source)
        shutil.rmtree(os.path.join(folder, "__pycache__"), True)
        importlib.invalidate_caches()
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        self.assertIsNone(self.doc.getObject("Gone").Proxy)

        self.doc.getObject("Plain").Input = 3
        before = self.pool.recomputeInfo()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Started"], before["Started"] + 1, info)
        self.assertEqual((info["Applied"] - before["Applied"], info["Unfit"] - before["Unfit"],
                          info["Failed"]), (1, 0, 0), info)
        self.assertNotIn("nor in a worker", info["Reason"])
        self.assertEqual(self.doc.getObject("Plain").Result, 6)
        self.assertEqual(self.touched(), [])
        # The same edit made in this process gives the same state: the object
        # without its class is made by its base class here as there
        byWorker = {o.Name: (o.State, o.isValid()) for o in self.doc.Objects}
        self.doc.getObject("Plain").Input = 4
        self.doc.recompute()
        self.doc.getObject("Plain").Input = 3
        self.doc.recompute()
        self.assertEqual({o.Name: (o.State, o.isValid()) for o in self.doc.Objects}, byWorker)
        self.assertEqual(self.doc.getObject("Plain").Result, 6)

    _KEPT = (
        "class Kept:\n"
        "    def __init__(self, obj):\n"
        "        obj.addProperty('App::PropertyInteger', 'Input')\n"
        "        obj.Proxy = self\n"
        "    def execute(self, obj):\n"
        "        pass\n"
        "    def dumps(self):\n"
        "        return None\n"
        "    def loads(self, state):\n"
        "        return None\n"
    )

    def reopenedWith(self, text, tag):
        """A document saved with a Python object whose module lies under a Mod
        root (the user's, so the module rule lets its import be tried), opened
        again with the module's text replaced by `text`. The module's name"""
        root = os.path.join(App.getUserAppDataDir(), "Mod", "fc_worker_%s_%d" % (tag, os.getpid()))
        os.makedirs(root, exist_ok=True)
        self.addCleanup(shutil.rmtree, root, True)
        module = "fc_import_%s_%d" % (tag, os.getpid())
        source = os.path.join(root, module + ".py")
        with open(source, "w", encoding="utf-8") as f:
            f.write(self._KEPT)
        sys.path.insert(0, root)
        self.addCleanup(lambda: root in sys.path and sys.path.remove(root))
        kept = __import__(module)
        obj = self.doc.addObject("App::FeaturePython", "Imported")
        kept.Kept(obj)
        self.counted("Plain", Input=2)
        self.doc.recompute()
        folder = _temp.mkdtemp(prefix="fc-import-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "imported.TStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        sys.modules.pop(module, None)
        with open(source, "w", encoding="utf-8") as f:
            f.write(text)
        shutil.rmtree(os.path.join(root, "__pycache__"), True)
        importlib.invalidate_caches()
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        self.assertIsNone(self.doc.getObject("Imported").Proxy)
        return module

    def handedOverAnyway(self):
        """Not refused here: handed to a worker, which answers for itself --
        put in, or unfit and made here -- and nothing fails"""
        self.doc.getObject("Plain").Input = 3
        before = self.pool.recomputeInfo()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Started"], before["Started"] + 1, info)
        self.assertEqual(info["Failed"], 0, info)
        self.assertNotIn("cannot be made in this process", info["Reason"])
        if self.touched():
            self.doc.recompute()
        self.assertEqual(self.doc.getObject("Plain").Result, 6)

    def testAClassWhoseImportRaisesHereIsHandedOver(self):
        """The class's module is there and its import raises -- an addon that
        calls FreeCADGui at import, in a console with no GUI: not refused, as
        a worker has what this process lacks (its FreeCADGui stand-in) and
        answers for itself (docs/WorkerProcess.md sec 98)"""
        self.reopenedWith("raise AttributeError('not in this process')\n", "raises")
        self.handedOverAnyway()

    def testAClassMissingOnlyWhatAWorkerStandsInForIsHandedOver(self):
        """The class's module imports FreeCADGui, which this process has not
        got (ModuleNotFoundError naming it): a worker stands in for it, so
        it is handed over all the same (sec 98)"""
        held = sys.modules.get("FreeCADGui", False)

        def put_back():
            if held is False:
                sys.modules.pop("FreeCADGui", None)
            else:
                sys.modules["FreeCADGui"] = held

        self.addCleanup(put_back)
        # None in sys.modules: "import FreeCADGui" raises ModuleNotFoundError
        sys.modules["FreeCADGui"] = None
        self.reopenedWith("import FreeCADGui\n" + self._KEPT, "standin")
        put_back()
        self.handedOverAnyway()

    def testAClassMadeHereIsHandedOver(self):
        """The same document with its module where it is: handed over as
        any other, the refusal of sec 93 is for a class this process could
        not make, not for a Python object as such"""
        self.counted("Plain", Input=2)
        self.doc.recompute()
        self.doc.getObject("Plain").Input = 3
        info = self.byWorker()
        self.assertEqual((info["Applied"], info["Unfit"]), (1, 0), info)
        self.assertEqual(self.doc.getObject("Plain").Result, 6)

    def testTheGuestsBootIsNotTheObjectsUseOfGuiUp(self):
        """A worker boots its sandbox guest on a thread of its own while it
        waits for work (sec 67), and the boot reads FreeCAD.GuiUp to tell
        the guest. Under Workers/NoteGuiUp that read was charged to the
        object the worker was executing when the boot got to it -- on a
        loaded box a first job's, a C++ Sketch's in the sweep of sec 73,
        with no file:line: a built-in object made here for what it never
        did. Here the first job sleeps through the boot"""
        if not App.ExpressionSandbox.available():
            self.skipTest("no sandbox guest in this build or profile")
        sandbox = App.ParamGet("User parameter:BaseApp/Preferences/Expression/Sandbox")
        sandbox.SetBool("Evaluate", True)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        for name, value in (("NoteGuiUp", True), ("BootSandbox", True)):
            group.SetBool(name, value)
            self.addCleanup(group.RemBool, name)
        slow = self.counted("Slow", Input=2)
        self.doc.recompute()
        self.pool.stop("a new worker, its guest not up")
        slow.Sleep = 8.0
        slow.Input = 3
        info = self.byWorker()
        self.assertEqual(info["Faked"], [], info)
        self.assertEqual(info["ExecutedHereNames"], [], info)
        self.assertEqual(slow.Result, 6)
        self.assertNotEqual(slow.MadeBy, os.getpid())

    def testASuppressedFeaturesShapeIsKeptWhenPutIn(self):
        """A suppressed PartDesign feature shows what it would make,
        SuppressedShape, which its recompute() makes after the execute from
        the shape the execute made. Put in from a worker, the main process
        made it again from the shape put in -- already the base shape -- and
        wrote nothing over the worker's (scanner.TStd's suppressed pockets,
        null after every worker recompute)"""
        import Part
        import Sketcher  # noqa: F401

        body = self.doc.addObject("PartDesign::Body", "Body")
        pad_sketch = body.newObject("Sketcher::SketchObject", "PadSketch")
        corners = [App.Vector(0, 0, 0), App.Vector(20, 0, 0), App.Vector(20, 10, 0),
                   App.Vector(0, 10, 0)]
        for i in range(4):
            pad_sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = pad_sketch
        pad.Length = 5
        hole = body.newObject("Sketcher::SketchObject", "HoleSketch")
        hole.addGeometry(Part.Circle(App.Vector(10, 5, 0), App.Vector(0, 0, 1), 2))
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = hole
        pocket.Type = "ThroughAll"
        pocket.Reversed = True
        self.doc.recompute()
        pocket.Suppress = True
        self.doc.recompute()
        made_here = pocket.SuppressedShape
        self.assertFalse(made_here.isNull(), "the suppressed pocket shows its faces here")
        pad.Length = 6
        info = self.byWorker()
        self.assertEqual(info["ExecutedHereNames"], [], info)
        self.assertGreater(info["Applied"], 0, info)
        by_worker = pocket.SuppressedShape
        self.assertFalse(by_worker.isNull(), "the worker's suppressed shape was lost")
        for o in self.doc.Objects:
            o.touch()
        self.doc.recompute()
        self.assertEqual(len(by_worker.Faces), len(pocket.SuppressedShape.Faces))
        self.assertAlmostEqual(by_worker.Area, pocket.SuppressedShape.Area, places=6)

    def testWhatAnExecuteRemovedIsRemovedWhereItIsPutIn(self):
        """A property an execute() removes is removed where its values are
        put in, and one it adds again in its place is the one added: the
        removal took the whole job back (docs/WorkerProcess.md sec 84)"""
        obj = self.doc.addObject("App::FeaturePython", "Dropping")
        _Dropping(obj)
        obj.Input = 3
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertGreater(info["Applied"], 0, info)
        self.assertNotEqual(obj.MadeBy, os.getpid(), "made here")
        self.assertNotIn("Scratch", obj.PropertiesList)
        self.assertEqual(obj.getTypeIdOfProperty("Retyped"), "App::PropertyString")
        self.assertEqual(obj.Retyped, "made of 3")
        self.assertEqual(self.touched(), [])
        # The worker's copy is where this one is: the next is put in too
        obj.Input = 4
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertEqual(obj.Retyped, "made of 4")

    def testARetainedShapeLetGoIsLetGoWhereItIsPutIn(self):
        """Part keeps a shape a reference is missing from, as _BaseShape<N>,
        and lets it go once the recompute that finds the element again is
        over. Let go in a worker, the removal took the whole job back (the
        smoke corpus, 2026-11-27: servant, pipe and others, each removing
        _BaseShape1). It is removed here as well (docs/WorkerProcess.md
        sec 84)"""
        import shutil

        def kept(obj):
            return sorted(p for p in obj.PropertiesList if p.startswith("_BaseShape"))

        box = self.doc.addObject("Part::Box", "Box")
        notch = self.doc.addObject("Part::Box", "Notch")
        notch.Length = notch.Width = notch.Height = 4
        notch.Placement.Base = App.Vector(8, 0, 0)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, notch
        ref = self.doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSub", "S")
        self.doc.recompute()
        floor = [i for i, f in enumerate(cut.Shape.Faces)
                 if abs(f.BoundBox.ZMin - 4) < 1e-6 and abs(f.BoundBox.ZMax - 4) < 1e-6]
        self.assertEqual(len(floor), 1)
        name = "Face%d" % (floor[0] + 1)
        ref.S = (cut, [name])
        self.doc.recompute()
        notch.Placement.Base = App.Vector(20, 0, 0)  # the notch's floor goes
        self.doc.recompute()
        self.assertEqual(ref.S[1], ["?" + name])
        # Kept for the reference: written out by a save
        folder = _temp.mkdtemp(prefix="retained")
        self.addCleanup(shutil.rmtree, folder, True)
        self.doc.saveAs(os.path.join(folder, "retained.TStd"))
        self.assertEqual(kept(cut), ["_BaseShape1", "_BaseShapeRefs"])
        notch.Placement.Base = App.Vector(8, 0, 0)  # and comes back
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["Reason"]), (0, ""), info)
        self.assertEqual(info["ExecutedHereNames"], [], info)
        self.assertGreater(info["Applied"], 0, info)
        self.assertEqual(ref.S[1], [name])
        self.assertEqual(kept(cut), [])
        self.assertEqual(self.touched(), [])

    def olderCountedFile(self, sleep=0.0):
        """Document.py's TransactionBranchCases.olderCountedFile(): a file of
        the naming before and of string ids counted, whose plain feature and
        Python feature keep their shapes in the migration recompute"""
        import re
        import zipfile

        folder = _temp.mkdtemp(prefix="checked")
        self.addCleanup(shutil.rmtree, folder, True)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ContentStringIds", False)
        try:
            doc = App.newDocument("Checked")
        finally:
            group.RemBool("ContentStringIds")
        doc.BlobCompression = "Deflate"  # entries Python's zipfile reads
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        plain = doc.addObject("Part::Feature", "Plain")
        plain.Shape = box.Shape
        kept = doc.addObject("Part::FeaturePython", "Kept")
        _KeptShape(kept)
        kept.Shape = box.Shape
        bound = doc.addObject("Part::Box", "Bound")
        binder = doc.addObject("Part::SubShapeBinder", "Binder")
        binder.Support = [(bound, "")]
        doc.recompute()
        kept.Sleep = sleep
        path = os.path.join(folder, "checked.TStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        older = os.path.join(folder, "checked-older.TStd")
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(older, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "Document.xml":
                    data, count = re.subn(
                        rb'ElementMap="([01])\.\d+\.', rb'ElementMap="\1.15.', data
                    )
                    self.assertEqual(count, 5)
                dst.writestr(item, data)
        return older

    def openedAgain(self, doc, path):
        """doc saved to path, closed, and opened again: the document, and how
        many shapes the file says are checked"""
        import re
        import zipfile

        doc.saveAs(path)
        App.closeDocument(doc.Name)
        with zipfile.ZipFile(path) as z:
            checked = len(re.findall(rb'<Part [^>]*ElementMapChecked="', z.read("Document.xml")))
        doc = App.openDocument(path)
        self.addCleanup(lambda name=doc.Name: name in App.listDocuments()
                        and App.closeDocument(name))
        return doc, checked

    @staticmethod
    def migrationPending(doc):
        return sorted(o.Name for o in doc.Objects if "MigrationPending" in o.State)

    def testAMigrationAWorkerMadeIsCheckedOnce(self):
        """The migration recompute made by a worker: the shapes it kept, of
        another version than this build's, are checked as an inline one
        leaves them, and the open after asks nothing (docs/WorkerProcess.md
        sec 107)"""
        older = self.olderCountedFile()
        doc = App.openDocument(older)
        self.addCleanup(lambda name=doc.Name: name in App.listDocuments()
                        and App.closeDocument(name))
        self.assertEqual(self.migrationPending(doc), ["Binder", "Bound", "Box", "Kept", "Plain"])
        self.assertGreater(doc.spellNamesByContent(), 0)
        pool = App.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertGreater(info["Applied"], 0, info)
        self.assertEqual(self.migrationPending(doc), [])
        doc, checked = self.openedAgain(doc, older.replace("-older", "-again"))
        self.assertEqual(checked, 2)
        self.assertEqual(self.migrationPending(doc), [])

    def testACancelledMigrationChecksNothing(self):
        """The migration recompute handed to a worker and cancelled before
        it is put in: nothing ran here, nothing is checked, and the open
        after asks again (docs/WorkerProcess.md sec 107)"""
        older = self.olderCountedFile(sleep=3.0)
        doc = App.openDocument(older)
        self.addCleanup(lambda name=doc.Name: name in App.listDocuments()
                        and App.closeDocument(name))
        doc.spellNamesByContent()
        pool = App.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while pool.info()["Busy"] < 1 and time.time() < deadline:
            pool.wait(0.02)
        self.assertEqual(pool.info()["Busy"], 1, pool.info())
        pool.cancelRecompute("the test's")
        self.assertFalse(pool.recomputing(), pool.recomputeInfo())
        self.assertIn("Plain", self.migrationPending(doc))
        self.assertIn("Kept", self.migrationPending(doc))
        doc, checked = self.openedAgain(doc, older.replace("-older", "-cancelled"))
        self.assertEqual(checked, 0)
        self.assertIn("Plain", self.migrationPending(doc))
        self.assertIn("Kept", self.migrationPending(doc))

    def testAWorkerSpellsNamesAsTheDocumentDoes(self):
        """An old file counts its string ids until its user accepts the
        migration recompute, which switches its table to spelling digests
        (Document.spellNamesByContent(), docs/StringTableContentIds.md sec
        12) just before the recompute is asked for. The worker's copy,
        taken before, went on counting, and the names put in were spelt
        so: 93 of scanner.TStd's, different from what this process makes
        (docs/WorkerProcess.md sec 85)"""
        import shutil

        group = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ContentStringIds", False)
        try:
            doc = App.newDocument("Counted")
        finally:
            group.RemBool("ContentStringIds")
        a = doc.addObject("Part::Box", "A")
        b = doc.addObject("Part::Box", "B")
        b.Placement.Base = App.Vector(5, 5, 5)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = a, b
        doc.recompute()
        folder = _temp.mkdtemp(prefix="counted")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "counted.TStd")
        doc.saveAs(path)
        App.closeDocument(doc.Name)
        doc = App.openDocument(path)
        self.addCleanup(App.closeDocument, doc.Name)
        self.assertFalse(doc.Hasher.ContentIds)
        pool = App.workerPool(doc)
        # The worker's copy stands, counting, before the switch
        doc.getObject("A").Length = 11
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        cut = doc.getObject("Cut")
        self.assertGreater(pool.recomputeInfo()["Applied"], 0, pool.recomputeInfo())
        self.assertEqual(doc.spellNamesByContent(), 1)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertGreater(info["Applied"], 0, info)
        by_worker = dict(cut.Shape.ElementMap)
        cut.touch()
        doc.recompute()
        self.assertEqual(by_worker, dict(cut.Shape.ElementMap))

    def testAGenerationAWorkerKeptIsTheOnlyOneWherePutIn(self):
        """A PartDesign feature whose face a sketch is attached to, the face
        gone in a worker's recompute: the worker keeps the shape before as
        _BaseShape1, and that, with _BaseShapeRefs, is put in as values.
        Putting the shape in ran this process's own reconcile as well, once
        for each write of the shape, and the main made _BaseShape1 and
        _BaseShape2 of its own, the references on 2 (the shelf file of the
        smoke corpus, 2026-11-28; docs/WorkerProcess.md sec 87)"""
        import Part
        import Sketcher  # noqa: F401

        def kept(obj):
            return sorted(p for p in obj.PropertiesList if p.startswith("_BaseShape"))

        body = self.doc.addObject("PartDesign::Body", "Body")
        pad_sketch = body.newObject("Sketcher::SketchObject", "PadSketch")
        corners = [App.Vector(0, 0, 0), App.Vector(20, 0, 0), App.Vector(20, 20, 0),
                   App.Vector(0, 20, 0)]
        for i in range(4):
            pad_sketch.addGeometry(Part.LineSegment(corners[i], corners[(i + 1) % 4]))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = pad_sketch
        pad.Length = 10
        hole = body.newObject("Sketcher::SketchObject", "HoleSketch")
        hole.AttachmentSupport = [(pad, "Face6")]
        hole.MapMode = "FlatFace"
        hole.addGeometry(Part.Circle(App.Vector(10, 10, 0), App.Vector(0, 0, 1), 4))
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = hole
        pocket.Length = 4
        self.doc.recompute()
        floors = [i for i, f in enumerate(pocket.Shape.Faces)
                  if abs(f.BoundBox.ZMin - 6) < 1e-6 and abs(f.BoundBox.ZMax - 6) < 1e-6]
        self.assertEqual(len(floors), 1, [f.BoundBox for f in pocket.Shape.Faces])
        floor = "Face%d" % (floors[0] + 1)
        on_floor = body.newObject("Sketcher::SketchObject", "OnFloor")
        on_floor.AttachmentSupport = [(pocket, floor)]
        on_floor.MapMode = "FlatFace"
        on_floor.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 1))
        self.doc.recompute()
        self.assertEqual(kept(pocket), [])
        pocket.Type = "ThroughAll"  # the floor goes
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertGreater(info["Applied"], 0, info)
        self.assertEqual(on_floor.AttachmentSupport[0][1], ("?" + floor,))
        self.assertEqual(kept(pocket), ["_BaseShape1", "_BaseShapeRefs"])
        self.assertEqual(set(pocket._BaseShapeRefs.values()), {"_BaseShape1"})
        # Outside a put-in the reconcile is as before: the floor back, the
        # generation is let go by this process's own recompute
        pocket.Type = "Length"
        self.doc.recompute()
        self.assertEqual(kept(pocket), [])

    @staticmethod
    def putInValue(obj, name):
        """A property's value as plain data to compare: links by name"""
        value = obj.getPropertyByName(name)

        def plain(v):
            if isinstance(v, App.DocumentObject):
                return v.Name
            if isinstance(v, (list, tuple)):
                return [plain(x) for x in v]
            if hasattr(v, "isNull") and hasattr(v, "ShapeType"):
                if v.isNull():
                    return "null"
                bb = v.BoundBox
                return [v.ShapeType, len(v.Faces), len(v.Edges), round(v.Area, 6),
                        [round(x, 6) for x in (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax)]]
            if isinstance(v, float):
                return round(v, 9)
            return v

        return plain(value)

    def byWorkerAndAlone(self, change, names):
        """`names` (object, property) after `change` is made to self.doc and
        recomputed by a worker, and after it is made to a copy of the
        document as it is now and recomputed by this process alone"""
        import shutil

        folder = _temp.mkdtemp(prefix="fc-twin-")
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "twin.TStd")
        self.doc.saveAs(path)
        alone_path = os.path.join(folder, "alone.TStd")
        shutil.copyfile(path, alone_path)
        change(self.doc)
        info = self.byWorker()
        self.assertEqual((info["Unfit"], info["ExecutedHereNames"]), (0, []), info)
        self.assertGreater(info["Applied"], 0, info)
        worker = {(o, n): self.putInValue(self.doc.getObject(o), n) for o, n in names}
        alone = App.openDocument(alone_path)
        self.addCleanup(App.closeDocument, alone.Name)
        change(alone)
        alone.recompute()
        here = {(o, n): self.putInValue(alone.getObject(o), n) for o, n in names}
        return worker, here

    def notchedCut(self):
        """A box cut by a notch at its corner: moved to the middle of its
        side, four of the cut's faces are numbered otherwise (Face6 becomes
        Face11) and two are gone"""
        box = self.doc.addObject("Part::Box", "Box")
        box.Length = box.Width = box.Height = 10
        tool = self.doc.addObject("Part::Box", "Tool")
        tool.Length = tool.Width = tool.Height = 4
        tool.Placement.Base = App.Vector(8, 0, 0)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, tool
        self.doc.recompute()
        return cut

    @staticmethod
    def notchToMiddle(doc):
        doc.getObject("Tool").Placement = App.Placement(App.Vector(8, 3, 3), App.Rotation())

    def testAReferenceReResolvedIsTheWorkersWherePutIn(self):
        """GeoFeature::onChanged(Shape) re-resolves the references into an
        object, writing the referrers' links, also while a worker's result
        is put in (docs/WorkerProcess.md sec 88)"""
        cut = self.notchedCut()
        ref = self.doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSubList", "All")
        faces = ["Face%d" % (i + 1) for i in range(len(cut.Shape.Faces))]
        ref.All = [(cut, faces)]
        self.doc.recompute()
        worker, here = self.byWorkerAndAlone(self.notchToMiddle, [("Ref", "All")])
        self.assertNotEqual(here[("Ref", "All")], [["Cut", faces]], "nothing re-resolved")
        self.assertEqual(worker, here)

    def testALinkRenumberedThereKeepsNoReferenceAsMovedWherePutIn(self):
        """A link whose element is renumbered as its target recomputes, in a
        worker: the renumbered value comes with the target's result, the
        first object that wrote it, and is put in with the target's shape.
        The target's update of the references on it then met the link in the
        new numbering, read the new number as the old one, said "the
        reference goes by the name; check it" and kept it as moved off its
        element (register 459: a body's top face, Face6, is Face4 once a
        bottom edge is chamfered, and the box's old Face4 is the new Face6).
        Put in, it keeps none and says nothing, as here"""
        body = self.doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        self.doc.recompute()
        top = next("Face%d" % (i + 1) for i, f in enumerate(body.Shape.Faces)
                   if abs(f.CenterOfMass.z - 10) < 1e-9)
        ref = self.doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSub", "S")
        ref.S = (body, [top])
        self.doc.recompute()
        edge = next("Edge%d" % (i + 1) for i, e in enumerate(box.Shape.Edges)
                    if all(abs(v.Point.z) < 1e-9 and abs(v.Point.y) < 1e-9 for v in e.Vertexes))
        heard = []

        def observer(notifier, message, level):
            if "the reference goes by the name" in message:
                heard.append(message)

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)

        def chamfer(doc):
            feature = doc.getObject("Body").newObject("PartDesign::Chamfer", "Chamfer")
            feature.Base = (doc.getObject("Box"), [edge])
            feature.Size = 2

        worker, here = self.byWorkerAndAlone(chamfer, [("Ref", "S")])
        alone = [d for d in App.listDocuments().values()
                 if d.Name != self.doc.Name and d.getObject("Ref") is not None][0]
        now = next("Face%d" % (i + 1) for i, f in enumerate(body.Shape.Faces)
                   if abs(f.CenterOfMass.z - 10) < 1e-9 and abs(f.normalAt(0, 0).z - 1) < 1e-9)
        self.assertNotEqual(now, top, "the top face is renumbered")
        self.assertEqual(here[("Ref", "S")], ["Body", [now]])
        self.assertEqual(worker, here)
        kept = {"worker": self.doc.getObject("Ref").getReferencesElsewhere(),
                "here": alone.getObject("Ref").getReferencesElsewhere()}
        self.assertEqual(kept, {"worker": [], "here": []})
        self.assertEqual(heard, [])

    def testALinkPutInByARecomputeThatThrewIsUpdatedByOneObjectsRecompute(self):
        """A recompute that borrowed a worker's result and threw after the
        put-in (the user's abort, here Workers/PutInFault) never said it was
        over, so what put the result in stays installed until the next
        recompute of the document. A link it put in, renumbered there, is
        passed by only inside that recompute: one object recomputed by
        itself after it (a task panel's preview, Tool.recompute()) updates
        it as here. Ref.S, Cut's Face6, is Face11 with the notch in the
        middle; the notch back in the corner, Face6 again (register 459,
        opwin's probe)"""
        cut = self.notchedCut()
        ref = self.doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSub", "S")
        ref.S = (cut, ["Face6"])
        # Keeps the worker busy past the wait below: a worker already up
        # makes the notch alone before the first poll (in the whole suite)
        slow = self.counted("Slow", Sleep=1.5)
        self.doc.recompute()
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetString("PutInFault", "Cut")
        self.addCleanup(group.RemString, "PutInFault")
        self.notchToMiddle(self.doc)
        slow.Input = 1
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        end = time.time() + 60
        while time.time() < end and self.pool.info()["Busy"] == 0:
            self.pool.poll(20)
        self.assertEqual(self.pool.info()["Busy"], 1, self.pool.info())
        # Waits for the worker, takes its result and throws after Cut's
        # put-in. Claimed: a recompute that ended would reset what put it
        # in, and the row would pass with the guard or without it
        with self.assertRaises(Exception) as caught:
            self.doc.recompute()
        self.assertIn("PutInFault", str(caught.exception))
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Borrowed"], 1, info)
        self.assertEqual(ref.S, (cut, ["Face11"]))
        group.RemString("PutInFault")
        tool = self.doc.getObject("Tool")
        tool.Placement = App.Placement(App.Vector(8, 0, 0), App.Rotation())
        tool.recompute()
        cut.recompute()
        self.assertEqual(ref.S, (cut, ["Face6"]))

    def testABindersShapeIsTheWorkersWherePutIn(self):
        """SubShapeBinder::onChanged(Support) rebuilds a binder's copy from
        what it binds, also while a worker's result is put in: its Support
        re-resolved, Face6 to Face11 (docs/WorkerProcess.md sec 88)"""
        cut = self.notchedCut()
        binder = self.doc.addObject("Part::SubShapeBinder", "Binder")
        binder.Support = [(cut, ("Face6",))]
        self.doc.recompute()
        names = [("Binder", "Shape"), ("Binder", "Support")]
        worker, here = self.byWorkerAndAlone(self.notchToMiddle, names)
        self.assertEqual(here[("Binder", "Support")], [["Cut", ["Face11"]]])
        self.assertEqual(worker, here)

    def testTheRuleAnOffsetIsFoundToHaveComesBack(self):
        """An offset of two outlines from an older file (_OffsetRule 0) is made
        both ways by its execute(), which writes the rule it finds: -1 where one
        outline grew and the other shrank, 1 where both ways are the same. Found
        by a worker, it is the document's, with the shape made by it, and the
        next recompute goes by it (register 1326)"""
        import Part

        def rectangle(x, back=False):
            at = [App.Vector(x + u, v, 0) for u, v in ((0, 0), (30, 0), (30, 20), (0, 20))]
            if back:
                at.reverse()
            return Part.makePolygon(at + at[:1])

        def widths(name):
            wires = self.doc.getObject(name).Shape.Wires
            return sorted(round(w.BoundBox.XLength, 3) for w in wires)

        for name, back in (("Apart", True), ("Alike", False)):
            source = self.doc.addObject("Part::Feature", name + "Source")
            source.Shape = Part.makeCompound([rectangle(0), rectangle(60, back)])
            offset = self.doc.addObject("Part::Offset2D", name)
            offset.Source = source
            offset.Value = -2
            offset.Intersection = True
            offset._OffsetRule = 0
        self.byWorker()
        apart, alike = self.doc.Apart, self.doc.Alike
        self.assertEqual((widths("Apart"), widths("Alike")), ([26, 34], [26, 26]))
        self.assertEqual((apart._OffsetRule, alike._OffsetRule), (-1, 1))
        self.assertEqual(self.touched(), [])
        # and from -1 to 1: a spline comes in
        curve = Part.BSplineCurve()
        points = [App.Vector(120 + u, v, 0) for u, v in ((0, 10), (12, 2), (24, 10), (12, 18))]
        curve.interpolate(points, PeriodicFlag=True)
        self.doc.ApartSource.Shape = Part.makeCompound(
            [rectangle(0), rectangle(60, True), Part.Wire(curve.toShape())]
        )
        self.byWorker()
        self.assertEqual(apart._OffsetRule, 1)
        self.assertEqual(widths("Apart")[1:], [26, 26])
        self.assertEqual(self.touched(), [])

    def testABinderOnASplitsSolidIsMadeFromTheSolidTheSplitMade(self):
        """A PartDesign::Split writes its solids' shapes in its own execute()
        (Split::execute(), child->Shape.setValue()), and a binder on one of
        them reads it: recomputed by a worker, the binder is made from the
        solid as the Split made it in that recompute, not from the shape the
        solid had before. Here the split plane moves, so the stale solid and
        the fresh one differ in volume (40 against 60): on scanner-migrate a
        worker ran the Split after the binder (docs/WorkerProcess.md sec 88)"""
        import Part  # noqa: F401

        body = self.doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Block")
        box.Length = box.Width = box.Height = 10
        plane = self.doc.addObject("Part::Plane", "Cutter")
        plane.Length = plane.Width = 20
        # the YZ plane at x = 4
        plane.Placement = App.Placement(App.Vector(4, -5, 15), App.Rotation(App.Vector(0, 1, 0), 90))
        self.doc.recompute()
        # a tool of the body's own (Tools takes nothing from outside it)
        tool = body.newObject("PartDesign::SubShapeBinder", "CutterBinder")
        tool.Support = [(plane, "")]
        self.doc.recompute()
        split = body.newObject("PartDesign::Split", "Split")
        split.Mode = "Split"
        split.Tools = [tool]
        self.doc.recompute()
        solids = split.Solids
        self.assertEqual(len(solids), 2, solids)
        piece = solids[1]
        other = self.doc.addObject("PartDesign::Body", "Other")
        binder = other.newObject("PartDesign::SubShapeBinder", "Ref")
        binder.Support = [(piece, "")]
        self.doc.recompute()
        before = piece.Shape.Volume
        self.assertAlmostEqual(binder.Shape.Volume, before, places=6)

        def move(doc):
            cutter = doc.getObject("Cutter")
            cutter.Placement = App.Placement(App.Vector(6, -5, 15), cutter.Placement.Rotation)
            # a placement alone moves the plane without a recompute; its
            # binder and the Split are to be made again
            cutter.touch()

        names = [(piece.Name, "Shape"), ("Ref", "Shape")]
        worker, here = self.byWorkerAndAlone(move, names)
        made = self.doc.getObject(piece.Name).Shape.Volume
        self.assertNotAlmostEqual(made, before, places=3, msg="the split did not move")
        self.assertAlmostEqual(self.doc.getObject("Ref").Shape.Volume, made, places=6,
                               msg="the binder was made from the solid before the split ran")
        alone = [d for d in App.listDocuments().values() if d is not self.doc
                 and d.getObject("Ref") is not None][-1]
        self.assertAlmostEqual(self.doc.getObject("Ref").Shape.Volume,
                               alone.getObject("Ref").Shape.Volume, places=6)

    def testAFilletsEdgeLinksAreTheWorkersWherePutIn(self):
        """FilletBase::onChanged(Edges/Base) makes EdgeLinks again from
        Edges, also while a worker's result is put in
        (docs/WorkerProcess.md sec 88)"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        tool = self.doc.addObject("Part::Box", "Tool")
        tool.Length = tool.Width = tool.Height = 3
        tool.Placement.Base = App.Vector(8, 8, 0)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, tool
        self.doc.recompute()
        fillet = self.doc.addObject("Part::Fillet", "Fillet")
        fillet.Base = cut
        fillet.Edges = [(1, 1.0, 1.0), (3, 1.0, 1.0)]
        self.doc.recompute()

        def change(doc):
            doc.getObject("Tool").Placement.Base = App.Vector(-1, -1, 0)

        names = [("Fillet", "Edges"), ("Fillet", "EdgeLinks"), ("Fillet", "Shape")]
        worker, here = self.byWorkerAndAlone(change, names)
        self.assertEqual(worker, here)

    def testAHatchsFaceIsTheWorkersWherePutIn(self):
        """DrawHatch::onChanged(Source) records its faces' names and
        geometry from its view, also while a worker's result is put in --
        before the view's own result is (docs/WorkerProcess.md sec 86, 88)"""
        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        other = self.doc.addObject("Part::Box", "Other")
        other.Length = other.Width = other.Height = 4
        other.Placement.Base = App.Vector(40, 0, 0)
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        group = self.doc.addObject("TechDraw::DrawProjGroup", "Group")
        page.addView(group)
        group.Source = [box, other]
        view = group.addProjection("Front")
        self.doc.recompute()
        hatch = self.doc.addObject("TechDraw::DrawHatch", "Hatch")
        hatch.Source = (view, ["Face0"])
        self.doc.recompute()

        def change(doc):
            doc.getObject("Group").Source = [doc.getObject("Other"), doc.getObject("Box")]

        names = [("Hatch", "Source"), ("Hatch", "SavedNames"), ("Hatch", "SavedGeometry")]
        worker, here = self.byWorkerAndAlone(change, names)
        self.assertEqual(worker, here)

    def testAHatchFollowsAnUnchangedFaceWherePutIn(self):
        """A hatch re-pointed by its face's geometry when the view's centre
        moves (TDTest.ReferenceCentreTest, case A) is the worker's where its
        result is put in. DrawHatch::onChanged(Source) reads its view, another
        object, so it derives nothing while a result is put in (sec 88); the
        names, the geometry and its centre tag arrive as the worker made them.
        Unlike testAHatchsFaceIsTheWorkersWherePutIn, the hatch is re-pointed
        here, so the comparison is not of two unchanged values"""
        import TechDraw  # noqa: F401

        small = self.doc.addObject("Part::Box", "Small")
        small.Length = small.Width = 10
        small.Height = 5
        big = self.doc.addObject("Part::Box", "Big")
        big.Length = big.Width = 20
        big.Height = 5
        big.Placement.Base = App.Vector(40, 0, 0)
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [small, big]
        view.Direction = App.Vector(0, 0, 1)
        self.doc.recompute()
        hatch = self.doc.addObject("TechDraw::DrawHatch", "Hatch")
        hatch.Source = (view, ["Face1"])  # by area: the small box's face
        self.doc.recompute()
        self.assertIn(" @ ", hatch.SavedGeometry[0])

        def change(doc):
            big = doc.getObject("Big")
            big.Length = big.Width = 5

        names = [("Hatch", "Source"), ("Hatch", "SavedNames"), ("Hatch", "SavedGeometry")]
        worker, here = self.byWorkerAndAlone(change, names)
        self.assertEqual(worker, here)
        self.assertEqual(list(self.doc.getObject("Hatch").Source[1]), ["Face0"],
                         "re-pointed by the worker")
        self.assertIn(" @ ", self.doc.getObject("Hatch").SavedGeometry[0])

    def testAConsolesCopyHasNoViewObjectInAWorker(self):
        """A console session saves no views, and every obj.ViewObject there
        is None: in a worker, made from such a copy, it is None too, and an
        execute takes the console's path. Draft's WorkingPlaneProxy sizes
        its plane by ViewObject.DisplaySize when it has a view, 1 without:
        the worker answered a fake for the size, a built-in object's use of
        a view this process has not got (docs/WorkerProcess.md sec 73)"""
        import Draft

        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("NoteGuiUp", True)
        self.addCleanup(group.RemBool, "NoteGuiUp")
        App.setActiveDocument(self.doc.Name)
        wp = Draft.make_workingplaneproxy(App.Placement())
        self.assertIsNone(wp.ViewObject)
        self.doc.recompute()
        self.assertAlmostEqual(wp.Shape.Area, 1.0)
        # What this process makes of it, moved: the measure of the worker's
        wp.Placement = App.Placement(App.Vector(5, 0, 0), App.Rotation())
        self.doc.recompute()
        here = wp.Shape.BoundBox
        wp.Placement = App.Placement(App.Vector(7, 0, 0), App.Rotation())
        info = self.byWorker()
        self.assertEqual(info["Faked"], [], info)
        self.assertEqual(info["ExecutedHereNames"], [], info)
        self.assertGreater(info["Applied"], 0, info)
        self.assertAlmostEqual(wp.Shape.Area, 1.0)
        self.assertAlmostEqual(wp.Shape.BoundBox.XMin, here.XMin + 2.0)
        self.assertAlmostEqual(wp.Shape.BoundBox.XLength, here.XLength)

    def testAGuestsBootDoesNotAskAStandInForGuiUp(self):
        """A guest booted again inside a job -- after a budget stopped one
        -- is booted on the recompute's thread, and its host reads
        FreeCAD.GuiUp to tell it: an int, as the App and the Gui set it. A
        stand-in, the worker's Workers/NoteGuiUp diagnostic, is not asked,
        or the reading is told as the executing object's use of it"""
        if not App.ExpressionSandbox.available():
            self.skipTest("no sandbox guest in this build or profile")
        asked = []

        class StandIn:
            def __bool__(self):
                asked.append("bool")
                return False

            def __index__(self):
                asked.append("index")
                return 0

        had = App.GuiUp
        boots = App.ExpressionSandbox.bootCount()
        App.GuiUp = StandIn()
        try:
            App.ExpressionSandbox.reset()
            self.assertTrue(App.ExpressionSandbox.available())
        finally:
            App.GuiUp = had
        self.assertGreater(App.ExpressionSandbox.bootCount(), boots)
        self.assertEqual(asked, [])

    def testARecomputeIsSplitOverTwoWorkers(self):
        """Two branches that take long, under what both read: split over two
        workers, each half made at once by its own, put in as one recompute
        -- what both read made by both, taken from the first
        (docs/WorkerProcess.md sec 42)"""
        base, left, right, tails = self.splitChains()
        base.Input = 2
        began = time.time()
        info = self.byWorker()
        took = time.time() - began
        self.assertEqual(info["Split"], 1, info)
        self.assertGreaterEqual(info["SplitSaving"], 1.4, info)
        self.assertEqual(info["Applied"], 2, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertGreater(info["SuppliedSecond"], 0, info)
        self.assertEqual(self.touched(), [])
        self.assertEqual((left.Result, right.Result), (8, 8))
        self.assertEqual([t.Result for t in tails], [16, 16])
        # Each slow branch by a worker of its own, neither here
        self.assertNotIn(os.getpid(), (left.MadeBy, right.MadeBy))
        self.assertNotEqual(left.MadeBy, right.MadeBy)
        self.assertEqual(base.MadeBy, left.MadeBy)  # the first half's
        # Side by side: the worker's time the longer half's, and the whole
        # less than both one after the other
        self.assertLess(info["WorkerSeconds"], 2.0 + 1.0, info)
        self.assertLess(took, 2.0 + 1.5, info)

    def testASplitWithNoWorkerStandingIsNotSplit(self):
        """With no worker standing, a recompute that would save by a split
        is not split: one worker can run now, and the split made by the
        pool's limit ran its halves one after the other on that one -- the
        second waiting for the first's worker, slower than whole, and
        counted as a split (docs/WorkerProcess.md sec 79)"""
        base, left, right, tails = self.splitChains()
        split = self.pool.recomputeInfo()["Split"]
        self.pool.stop("no worker standing")
        base.Input = 2
        info = self.byWorker()
        self.assertEqual(info["SplitWorkers"], 1, info)
        self.assertEqual(info["Split"], split, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual((left.Result, right.Result), (8, 8))
        self.assertEqual([t.Result for t in tails], [16, 16])
        # one job, made by one worker, not here
        self.assertEqual(left.MadeBy, right.MadeBy)
        self.assertNotEqual(left.MadeBy, os.getpid())

    def testASplitTakesOnlyTheWorkersFreeNow(self):
        """Two workers, one of them busy with another job: the recompute
        runs whole on the free one, not split into a half for each and
        the second half left waiting for the busy worker or for the
        first half's (docs/WorkerProcess.md sec 79).  The two of them
        free, it splits as before"""
        base, left, right, tails = self.splitChains()
        base.Input = 2
        info = self.byWorker()
        self.assertEqual(info["Split"], 1, info)
        self.assertEqual(info["SplitWorkers"], 2, info)
        self.assertNotEqual(left.MadeBy, right.MadeBy)
        split = info["Split"]
        busy = self.pool.submit("test.sleep", {"Seconds": 6.0}, module=MODULE)
        self.assertGreater(busy, 0, self.pool.info()["Reason"])
        deadline = time.time() + 30
        while self.pool.info()["Busy"] < 1 and time.time() < deadline:
            self.pool.poll(20)
        sleeping = time.time()
        pool = self.pool.info()
        self.assertEqual((pool["Workers"], pool["Busy"]), (2, 1), pool)
        self.assertEqual(pool["SideBySide"], 1, pool)
        base.Input = 3
        info = self.byWorker()
        self.assertEqual(info["SplitWorkers"], 1, info)
        self.assertEqual(info["Split"], split, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual((left.Result, right.Result), (12, 12))
        self.assertEqual([t.Result for t in tails], [24, 24])
        self.assertEqual(left.MadeBy, right.MadeBy)
        self.assertNotEqual(left.MadeBy, os.getpid())
        # made whole, in less than the 6 s the other worker was busy for:
        # not waiting for it
        self.assertLess(time.time() - sleeping, 6.0, info)
        self.assertTrue(self.pool.wait(30), self.pool.info())

    def testASplitThatWouldWaitForAWorkersStartIsWeighed(self):
        """A split whose second part needs a worker not yet standing is
        made only when what it saves, less the start the pool has measured
        for its workers, still clears Workers/SplitSeconds: that worker
        runs nothing before it is up, and a split must not be slower than
        the recompute whole (docs/WorkerProcess.md sec 83).

        Both ways are tried with a start given (Workers/WeighStartSeconds, a
        test's) rather than the one this box measured: a loaded box's later
        starts ran past a margin read from its first, and the verdict
        flipped (dwin, the runtime profile, "Split 1 != 2"). And by margins
        no box's timing reaches: the saving the split weighs is what the
        pool estimates at that recompute, from the objects' measured times,
        not the one measured first, and a loaded box's longer times move it
        past a margin of a share of the first. Not paid: a start of 1e6 s.
        Paid: a start
        of 1e-3 s against a saving of at least the shorter chain's 1.5 s
        sleep. What is asserted of the paid one is the split decided and a
        worker started for it -- not that the worker came up in time, a real
        start against a real 2 s job (dwin, b8: "Split 1 != 2", the parts
        run one after the other). That the split weighs the measured start
        when none is given is checked last."""
        base, left, right, tails = self.splitChains()
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        # what the split saves, measured with two standing
        base.Input = 2
        info = self.byWorker()
        self.assertEqual((info["Split"], info["SplitWorkers"]), (1, 2), info)
        self.assertEqual(info["SplitStartWeighed"], 0.0, info)
        # the premise of the margins below: the shorter chain's sleep saved
        self.assertGreater(info["SplitSaving"], 1.0, info)
        split = info["Split"]

        def one_standing(value):
            # one worker standing, room for another, whose start is measured:
            # the whole recompute of `value`, no split, on the one started
            self.pool.stop("one worker standing")
            group.SetFloat("SplitSeconds", 1e6)
            base.Input = value
            self.byWorker()
            self.assertGreater(self.pool.info()["StartSeconds"], 0.0, self.pool.info())

        self.addCleanup(group.RemFloat, "SplitSeconds")
        self.addCleanup(group.RemFloat, "WeighStartSeconds")
        one_standing(3)
        # it saves enough to split, not enough to pay a worker's start: one
        # no saving pays
        start = 1e6
        group.SetFloat("WeighStartSeconds", start)
        group.SetFloat("SplitSeconds", 0.05)
        base.Input = 4
        info = self.byWorker()
        self.assertEqual(info["SplitWorkers"], 1, info)
        self.assertEqual(info["Split"], split, info)
        self.assertAlmostEqual(info["SplitStartWeighed"], start, places=6, msg=info)
        self.assertEqual(left.MadeBy, right.MadeBy)
        self.assertEqual((left.Result, right.Result), (16, 16))
        # it saves enough to pay it: split, the pool growing for it -- a
        # start any saving pays (the chains sleep 2.0 and 1.5 s)
        start = 1e-3
        group.SetFloat("WeighStartSeconds", start)
        spawned = self.pool.info()["Spawned"]
        base.Input = 5
        info = self.byWorker()
        self.assertGreater(info["SplitSaving"], 1.0, info)
        self.assertAlmostEqual(info["SplitStartWeighed"], start, places=6, msg=info)
        # The verdict: split over a second worker, and one started for it
        self.assertEqual(info["SplitWorkers"], 2, info)
        self.assertEqual(len(info["SplitObjects"]), 2, info)
        self.assertGreater(self.pool.info()["Spawned"], spawned, self.pool.info())
        self.assertEqual((left.Result, right.Result), (20, 20))
        # Whether that worker came up before the first part's 2 s were done
        # is this box's: late, the first part's worker took the second part
        # after it, the parts ran one after the other, and the split is not
        # counted (WorkerRecompute, "ran one part after another") -- dwin,
        # b8, a loaded run: SplitWorkers 2, the second part queued 2.07 s,
        # Split not counted. Asserted only where they ran side by side.
        if info["Split"] == split + 1:
            self.assertNotEqual(left.MadeBy, right.MadeBy)
        else:
            self.assertEqual(info["Split"], split, info)
            print("the started worker came up after the first part was done: the parts "
                  "ran one after the other, the split not counted (this box's timing)")
        # none given: the start weighed is the one the pool measured (the
        # verdict not asserted -- it is this box's)
        group.RemFloat("WeighStartSeconds")
        one_standing(6)
        measured = self.pool.info()["StartSeconds"]
        group.SetFloat("SplitSeconds", 0.05)
        base.Input = 7
        info = self.byWorker()
        self.assertAlmostEqual(info["SplitStartWeighed"], measured, places=6, msg=info)
        self.assertEqual((left.Result, right.Result), (28, 28))

    def lateSplit(self):
        """splitChains, set for the late start: the next split pays for a
        worker to be started, and that worker's first ready is delayed past
        the first part's 2 s job (Workers/DelayFirstReadySeconds, a test's,
        read by the worker from its own copy of the settings), so the first
        part's worker takes the second part after its own. The settings go
        again in the cleanup. Returns splitChains' objects and the split
        count before"""
        base, left, right, tails = self.splitChains()
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        base.Input = 2
        info = self.byWorker()
        self.assertEqual((info["Split"], info["SplitWorkers"]), (1, 2), info)
        split = info["Split"]
        self.addCleanup(group.RemFloat, "SplitSeconds")
        self.addCleanup(group.RemFloat, "WeighStartSeconds")
        self.addCleanup(group.RemFloat, "DelayFirstReadySeconds")
        # one standing, room for another
        self.pool.stop("one worker standing")
        group.SetFloat("SplitSeconds", 1e6)
        base.Input = 3
        self.byWorker()
        # a split that pays for a start (given, as the other test's), and
        # the started worker up only after the first part is done
        group.SetFloat("WeighStartSeconds", 1e-3)
        group.SetFloat("SplitSeconds", 0.05)
        group.SetFloat("DelayFirstReadySeconds", 4.0)
        return base, left, right, tails, split

    def testASplitWhoseWorkerComesUpLateIsNotCounted(self):
        """The late start, on purpose (lateSplit): the split is decided over
        two workers and a worker is started for it; the first part's worker
        takes the second part after its own, the parts run one after the
        other, and the split is not counted (WorkerRecompute, "ran one part
        after another"); the results right. Met before only on a loaded box
        (dwin, b8), never in a test. The suite is run with a
        FREECAD_USER_HOME of its own, as every setting a test makes would be
        saved into the user's otherwise. Base, in both parts, is made once
        there: the second part's copy holds it as the first part made it,
        nothing between (register 444)"""
        base, left, right, tails, split = self.lateSplit()
        spawned = self.pool.info()["Spawned"]
        base.Input = 5
        info = self.byWorker()
        self.assertEqual(info["SplitWorkers"], 2, info)
        self.assertEqual(len(info["SplitObjects"]), 2, info)
        self.assertGreater(self.pool.info()["Spawned"], spawned, self.pool.info())
        self.assertEqual(info["Split"], split, info)
        self.assertEqual(left.MadeBy, right.MadeBy)
        self.assertEqual((left.Result, right.Result), (20, 20))
        self.assertEqual(info["WouldRunHere"].count("Base"), 2, info)
        self.assertEqual(info["WouldRunThere"].count("Base"), 1, "made once there")

    def testARowBeforeTheSecondPartOnOneWorkerMakesItAgain(self):
        """The late start (lateSplit), and Base's input changed -- a row of
        the log -- while the first part, which made Base, is with its
        worker, before the second part reaches it. A row of what the parts
        read drops them both: the second part never reaches the worker in
        that recompute (and a row of what they do not read is not brought to
        the copy before it). The next recompute makes Base there again from
        the new input, not held as the dropped part made it; the results
        are the new input's, nothing left touched (register 444)"""
        base, left, right, tails, split = self.lateSplit()
        base.Input = 5
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while self.pool.info()["Busy"] < 1 and time.time() < deadline:
            self.pool.wait(0.02)
        self.assertEqual(self.pool.info()["Busy"], 1, self.pool.info())
        # Base made, Left (2 s) under way
        settle = time.time() + 1.0
        while time.time() < settle:
            self.pool.wait(0.02)
        cancelled = self.pool.recomputeInfo()["Cancelled"]
        base.Input = 6
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], cancelled + 2, "both parts dropped")
        self.assertIn("Base", self.touched())
        self.assertEqual((left.Result, right.Result), (12, 12), "as the input before")
        info = self.byWorker()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertIn("Base", info["WouldRunThere"], info)
        self.assertNotEqual(base.MadeBy, os.getpid())
        self.assertEqual(base.Result, 12)
        self.assertEqual((left.Result, right.Result), (24, 24))
        self.assertEqual([t.Result for t in tails], [48, 48])
        self.assertEqual(self.touched(), [])

    def testAHalfAnEditDropsIsNotMadeHere(self):
        """An edit of Right while both halves are with their workers drops
        the second half's job: the first half is put in, and Right and its
        tail are left to the next recompute, as an edit leaves what it
        drops -- not executed here as the first half is put in
        (docs/WorkerProcess.md sec 77)"""
        base, left, right, tails = self.splitChains()
        made = right.MadeBy
        base.Input = 2
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while self.pool.info()["Busy"] < 2 and time.time() < deadline:
            self.pool.wait(0.02)
        self.assertEqual(self.pool.info()["Busy"], 2, self.pool.info())
        cancelled = self.pool.recomputeInfo()["Cancelled"]
        right.Sleep = 1.4
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Split"], 1, info)
        self.assertEqual(info["Applied"], 2, info)
        self.assertEqual(info["Cancelled"], cancelled + 1, info)
        self.assertEqual(info["LeftOut"], 2, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertTrue(info["Reason"].startswith("part of it was dropped"), info)
        self.assertEqual((left.Result, tails[0].Result), (8, 16))
        self.assertNotEqual(left.MadeBy, os.getpid())
        # Right as the edit left it; its tail as it was, made from nothing
        self.assertEqual(self.touched(), ["Right"])
        self.assertEqual((right.MadeBy, right.Result, tails[1].Result), (made, 4, 8))
        self.doc.recompute()
        self.assertEqual((right.Result, tails[1].Result), (8, 16))
        self.assertEqual(self.touched(), [])

    def testACrashInOneHalfIsPutDownToItsObject(self):
        """The worker of the second half dies in Right, twice: the first half
        is put in, Right is left in its error and not run here, what reads
        it is not made from it (sec 34, 42)"""
        base, left, right, tails = self.splitChains()
        right.Crash = True
        base.Input = 2
        _executions.pop("crashed here", None)
        info = self.byWorker()
        self.assertEqual(info["Split"], 1, info)
        self.assertEqual(info["Crashed"], ["Right"], info)
        self.assertEqual(info["Applied"], 2, info)
        self.assertEqual((left.Result, tails[0].Result), (8, 16))
        self.assertNotEqual(left.MadeBy, os.getpid())
        self.assertNotIn("crashed here", _executions)
        self.assertIn("Invalid", right.State)
        self.assertNotEqual(tails[1].Result, 16)

    def testAnEditOfASpreadsheetIsMadeFromByAWorker(self):
        """A spreadsheet's values are not saved, so a worker's result has
        none: the worker makes the sheet for what reads it, and this process
        makes it again as the result is put in. Before, what read it was
        made from the value before the edit, one edit behind
        (docs/WorkerProcess.md sec 44)"""
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Spreadsheet")
        sheet.set("C9", "=5.5 mm")
        sheet.set("B9", "=.C9")
        sheet.setAlias("B9", "radius")
        reader = self.counted("Reader")
        reader.setExpression("Input", "Spreadsheet.radius * 10 / 1 mm")
        self.doc.recompute()
        self.assertEqual(reader.Result, 110)
        for value in (5.6, 5.7):
            sheet.set("C9", "=%g mm" % value)
            info = self.byWorker()
            self.assertEqual(info["ExecutedHere"], 0, info)
            self.assertEqual(sheet.get("radius").Value, value)
            self.assertEqual(reader.Result, 2 * round(value * 10), value)
            self.assertNotEqual(reader.MadeBy, os.getpid())
            self.assertEqual(self.touched(), [])
        # and after a recompute here, the next edit a worker's again
        sheet.set("C9", "=5.8 mm")
        self.doc.recompute()
        sheet.set("C9", "=5.9 mm")
        self.byWorker()
        self.assertEqual(reader.Result, 118)

    def testALinkGroupsShapeFollowsAWorkersResult(self):
        """A link group's shape is made of its members' and kept: a worker's
        result put in makes the group again, so the shape kept goes. Before,
        the group kept the shape of the edit before (docs/WorkerProcess.md
        sec 44)"""
        import Part

        box = self.doc.addObject("Part::Box", "Box")
        group = self.doc.addObject("App::LinkGroup", "Group")
        group.ElementList = [box]
        self.doc.recompute()
        self.assertAlmostEqual(Part.getShape(group).Volume, 1000.0)
        for length in (20.0, 30.0):
            box.Length = length
            self.byWorker()
            self.assertAlmostEqual(box.Shape.Volume, 100.0 * length)
            self.assertAlmostEqual(Part.getShape(group).Volume, 100.0 * length, msg=length)

    def testARecomputeIsSplitOverThreeWorkers(self):
        """Three branches of 2 s each under what all read, three workers
        allowed: three parts, each branch by a worker of its own, put in as
        one recompute (docs/WorkerProcess.md sec 44). Three workers stand
        first: a recompute is split into as many parts as can run side by
        side (sec 79), and one that would wait for a worker to start is
        weighed against its start (sec 83) -- what is timed here is the
        split"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 3)
        group.SetFloat("SplitSeconds", 1.0)
        self.addCleanup(group.RemFloat, "SplitSeconds")
        self.pool.expectedRecompute()
        base = self.counted("Base", Input=1)
        branches = []
        for name in ("Left", "Middle", "Right"):
            branch = self.counted(name, Sleep=2.0)
            branch.setExpression("Input", "Base.Result")
            branches.append(branch)
        warm = self.counted("Warm")
        self.doc.recompute()
        warm.Input = 1
        self.byWorker()
        self.standing(3)
        base.Input = 4
        began = time.time()
        info = self.byWorker()
        took = time.time() - began
        self.assertEqual(info["Split"], 1, info)
        self.assertEqual(info["SplitWorkers"], 3, info)
        self.assertEqual(len(info["SplitObjects"]), 3, info)
        self.assertGreaterEqual(info["SplitSaving"], 3.5, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(self.touched(), [])
        self.assertEqual([b.Result for b in branches], [16, 16, 16])
        made = [b.MadeBy for b in branches]
        self.assertNotIn(os.getpid(), made)
        self.assertEqual(len(set(made)), 3, made)
        # Side by side: less than two of them one after the other
        self.assertLess(took, 2 * 2.0, info)

    def testARecomputeThatSavesLittleIsNotSplit(self):
        """Below Workers/SplitSeconds -- its default, 2 s, or one set -- or
        with it 0: one worker"""
        base, left, right, tails = self.splitChains()
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        for value in (None, 3.0, 0.0):
            if value is None:
                group.RemFloat("SplitSeconds")  # the default: 2 s
            else:
                group.SetFloat("SplitSeconds", value)
            base.Input += 1
            info = self.byWorker()
            self.assertEqual(info["Split"], 0, (value, info))
            self.assertEqual(left.MadeBy, right.MadeBy, value)
            self.assertEqual((left.Result, right.Result), (4 * base.Input,) * 2, value)

    def testACheapJoinIsMadeHereSoWhatItGathersSplits(self):
        """An assembly's kind of object -- cheap, reading both slow branches --
        put the whole recompute in one part: the part holding it holds all
        it reads. Left out of the parts with the cheap objects before it
        that only it reads, and made here as the parts are put in, the two
        branches split; with Workers/JoinSeconds 0 they do not
        (docs/WorkerProcess.md sec 59)"""
        base, left, right, tails = self.splitChains()
        join = self.counted("Join")
        join.setExpression("Input", "LeftTail.Result + RightTail.Result")
        self.doc.recompute()  # its time known
        self.assertEqual(join.Result, 32)
        base.Input = 2
        began = time.time()
        info = self.byWorker()
        took = time.time() - began
        self.assertEqual(info["Split"], 1, info)
        self.assertEqual(info["SplitJoins"], 3, info)  # Join and the tails
        self.assertEqual(info["JoinedHere"], 3, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertGreaterEqual(info["SplitSaving"], 1.4, info)
        self.assertEqual(self.touched(), [])
        self.assertEqual((left.Result, right.Result), (8, 8))
        self.assertEqual([t.Result for t in tails], [16, 16])
        self.assertEqual(join.Result, 64)
        self.assertNotIn(os.getpid(), (left.MadeBy, right.MadeBy))
        self.assertNotEqual(left.MadeBy, right.MadeBy)
        self.assertEqual([t.MadeBy for t in tails] + [join.MadeBy], [os.getpid()] * 3)
        self.assertLess(took, 2.0 + 1.5, info)
        # No joins: one part, as before
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("JoinSeconds", 0.0)
        self.addCleanup(group.RemFloat, "JoinSeconds")
        base.Input = 3
        info = self.byWorker()
        self.assertEqual(info["Split"], 1, info)  # still the one before
        self.assertEqual(left.MadeBy, right.MadeBy)
        self.assertEqual(join.Result, 96)
        self.assertNotEqual(join.MadeBy, os.getpid())

    def testATechDrawViewIsMadeByAWorker(self):
        """A TechDraw view is made by a worker -- inline, a console process --
        and put in from its stored projection: the same edges as made here,
        and not executed here (docs/WorkerProcess.md sec 39)"""
        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = App.Vector(1, 1, 1)
        self.doc.recompute()

        def edges():
            return sorted(round(e.Length, 6) for e in view.getVisibleEdges())

        # Made here, inline: a console recompute makes a view at once
        self.assertEqual(len(edges()), 9, edges())
        box.Length = 25
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["MadeHere"], 0, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(self.touched(), [])
        made = edges()
        self.assertEqual(len(made), 9, made)
        # The same as this process makes of it
        view.touch()
        self.doc.recompute()
        self.assertEqual(edges(), made)
        # Not stored, it cannot come in values: made here
        group = App.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General")
        group.SetBool("StoreProjectedGeometry", False)
        self.addCleanup(group.RemBool, "StoreProjectedGeometry")
        box.Length = 30
        info = self.byWorker()
        self.assertEqual(info["MadeHere"], 1, info)
        self.assertEqual(len(edges()), 9)

    def aPage(self):
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        return page

    def sameByWorker(self, obj, prop, changes):
        """Each of `changes`, a function, then a recompute by a worker: `prop`
        of `obj` is what a recompute here makes of it, and it changed"""
        for change in changes:
            before = getattr(obj, prop)
            change()
            applied = self.pool.recomputeInfo()["Applied"]
            info = self.byWorker()
            self.assertEqual(info["Applied"], applied + 1, info)
            self.assertEqual(info["ExecutedHere"], 0, info)
            self.assertEqual(self.touched(), [])
            made = getattr(obj, prop)
            obj.touch()
            self.doc.recompute()
            self.assertEqual(made, getattr(obj, prop))
            self.assertNotEqual(made, before)

    def testAViewsOwnSettingChangesItsDrawing(self):
        """A page kept up to date draws its views as the worker's copy opens:
        what the recompute draws then is no change there, and comes back all
        the same (docs/WorkerProcess.md sec 133)"""
        import Draft
        import TechDraw  # noqa: F401

        page = self.aPage()
        line = Draft.make_line(App.Vector(0, 0, 0), App.Vector(10, 5, 0))
        view = self.doc.addObject("TechDraw::DrawViewDraft", "View")
        view.Source = line
        page.addView(view)
        self.doc.recompute()
        self.sameByWorker(view, "Symbol", [
            lambda: setattr(view, "LineWidth", 3),
            # by the same copy, moved along
            lambda: setattr(view, "LineWidth", 1),
            lambda: setattr(line, "End", App.Vector(30, 5, 0)),
        ])

    def testASheetsViewIsDrawnAnew(self):
        """The same of a spreadsheet's view"""
        import Spreadsheet  # noqa: F401
        import TechDraw  # noqa: F401

        page = self.aPage()
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "one")
        view = self.doc.addObject("TechDraw::DrawViewSpreadsheet", "View")
        view.Source = sheet
        view.CellStart = "A1"
        view.CellEnd = "B2"
        page.addView(view)
        self.doc.recompute()
        self.sameByWorker(view, "Symbol", [
            lambda: setattr(view, "TextSize", 20),
            lambda: setattr(view, "LineWidth", 2),
        ])

    def testWhatAnOpenMadeAlreadyComesBack(self):
        """An object whose result is made as its document is restored, written
        only where it differs: the worker's recompute writes nothing, and the
        value comes back (docs/WorkerProcess.md sec 133). What the open wrote
        and the recompute put back is not sent; one in error sends no more
        than its execute() wrote; and a change made here meanwhile stands"""
        obj = self.doc.addObject("App::FeaturePython", "Drawn")
        _MadeAtOpen(obj)
        obj.Input = 1
        self.doc.recompute()
        self.assertEqual((obj.Drawn, obj.Aside), ("<1>", 0))
        written = []

        class Watch:
            def slotChangedObject(self, changed, prop):
                if changed == obj:
                    written.append(prop)

        watch = Watch()
        App.addDocumentObserver(watch)
        self.addCleanup(App.removeDocumentObserver, watch)
        for value in (2, 3):
            obj.Input = value
            del written[:]
            applied = self.pool.recomputeInfo()["Applied"]
            info = self.byWorker()
            self.assertEqual(info["Applied"], applied + 1, info)
            self.assertEqual((obj.Drawn, obj.Aside), ("<%d>" % value, 0))
            self.assertIn("Drawn", written)
            self.assertNotIn("Input", written)
            self.assertNotIn("Proxy", written)
        # one in error
        obj.Input = -1
        self.byWorker()
        self.assertEqual(obj.Drawn, "<3>")
        self.assertIn("Invalid", obj.State)
        # the later act wins
        obj.Input = 5
        obj.Sleep = 1.0
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        obj.Input = 6
        self.pool.waitRecompute(120)
        self.assertNotEqual(obj.Drawn, "<5>")
        self.doc.recompute()
        self.assertEqual(obj.Drawn, "<6>")

    def testTheDrawingThatComesBackIsInTheRecomputesStep(self):
        """Undone with the recompute, and there again with a redo"""
        obj = self.doc.addObject("App::FeaturePython", "Drawn")
        _MadeAtOpen(obj)
        obj.Input = 1
        self.doc.recompute()
        self.doc.UndoMode = 1
        self.doc.openTransaction("two")
        obj.Input = 2
        self.byWorker()
        self.doc.commitTransaction()
        self.assertEqual(obj.Drawn, "<2>")
        self.doc.undo()
        self.assertEqual((obj.Input, obj.Drawn), (1, "<1>"))
        self.doc.redo()
        self.assertEqual((obj.Input, obj.Drawn), (2, "<2>"))

    def testAViewsLateWarningsComeBackWithIt(self):
        """What a view's making said of it beside its error -- its late
        warnings: a section whose origin is outside its part -- comes back
        with a worker's values, valid or in error: the same as made here, and
        gone with it once the origin is in the part (docs/WorkerProcess.md
        sec 101)"""
        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = App.Vector(0, 0, 1)
        section = self.doc.addObject("TechDraw::DrawViewSection", "Section")
        page.addView(section)
        section.BaseView = view
        section.Source = [box]
        section.SectionNormal = App.Vector(1, 0, 0)
        section.Direction = App.Vector(1, 0, 0)
        # its plane through the box, the point on it outside: cut, and said
        section.SectionOrigin = App.Vector(5, 50, 5)
        self.doc.recompute()
        said = "The section origin is outside the part"
        here = section.getLateWarnings()
        self.assertIn(said, here)
        self.assertNotIn("Invalid", section.State)
        self.assertTrue(section.getVisibleEdges())

        box.Height = 12
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["MadeHere"], 0, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotIn("Invalid", section.State)
        self.assertEqual(section.getLateWarnings(), here)
        # the same as this process makes of it
        section.touch()
        self.doc.recompute()
        self.assertEqual(section.getLateWarnings(), here)

        # its plane behind the box: in error, the warning beside it
        section.SectionOrigin = App.Vector(-5, 5, 5)
        info = self.byWorker()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertIn("Invalid", section.State)
        by_worker = (section.getStatusString(), section.getLateWarnings())
        self.assertIn(said, by_worker[1])
        section.touch()
        self.doc.recompute()
        self.assertEqual((section.getStatusString(), section.getLateWarnings()), by_worker)

        # the origin in the part: nothing said, and nothing kept from before
        section.SectionOrigin = App.Vector(5, 5, 5)
        info = self.byWorker()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotIn("Invalid", section.State)
        self.assertEqual(section.getLateWarnings(), "")

    def testAViewsLateWarningsAreAProperty(self):
        """What a view's making said of it is its LateWarnings, a property
        like any other (312): made here and by a worker the same, put in with
        the worker's values; saved, so a file opens showing it; a reader that
        does not know the property opens the file all the same; cleared as
        the view's next recompute starts, and said again if it still holds"""
        import shutil
        import zipfile

        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = App.Vector(0, 0, 1)
        section = self.doc.addObject("TechDraw::DrawViewSection", "Section")
        page.addView(section)
        section.BaseView = view
        section.Source = [box]
        section.SectionNormal = App.Vector(1, 0, 0)
        section.Direction = App.Vector(1, 0, 0)
        section.SectionOrigin = App.Vector(5, 50, 5)
        self.doc.recompute()
        said = "The section origin is outside the part"
        here = list(section.LateWarnings)
        self.assertTrue(any(said in w for w in here), here)
        self.assertEqual(section.getLateWarnings(), "\n".join(here))

        # by a worker: the same, put in as the property's value
        box.Height = 12
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(list(section.LateWarnings), here)

        # saved, and opened again: shown before anything is recomputed
        folder = _temp.mkdtemp(prefix="fc-late-")
        path = os.path.join(folder, "late.TStd")
        # deflate, which zipfile reads, for the copy made from it below
        self.doc.BlobCompression = "Deflate"
        # a copy: opening the file saved as itself would give this document
        self.doc.saveCopy(path)
        other = App.openDocument(path)
        try:
            self.assertEqual(list(other.getObject("Section").LateWarnings), here)
            # cleared as its next recompute starts, said again as it holds
            other.getObject("Section").touch()
            other.recompute()
            self.assertEqual(list(other.getObject("Section").LateWarnings), here)
            other.getObject("Section").SectionOrigin = App.Vector(5, 5, 5)
            other.recompute()
            self.assertEqual(list(other.getObject("Section").LateWarnings), [])
        finally:
            App.closeDocument(other.Name)

        # a reader that does not know the property: the same file with it
        # under a name no build has opens, the view as it was, none shown
        unknown = os.path.join(folder, "unknown.TStd")
        with zipfile.ZipFile(path) as zin, zipfile.ZipFile(unknown, "w") as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "Document.xml":
                    data = data.replace(b'name="LateWarnings"', b'name="LateWarningsOfAFutureBuild"')
                zout.writestr(item, data)
        other = App.openDocument(unknown)
        try:
            section2 = other.getObject("Section")
            self.assertIsNotNone(section2)
            self.assertEqual(list(section2.LateWarnings), [])
            self.assertEqual(section2.SectionOrigin, App.Vector(5, 50, 5))
        finally:
            App.closeDocument(other.Name)
            shutil.rmtree(folder, ignore_errors=True)

    def testAViewsDimensionsComeBackWithIt(self):
        """A TechDraw view recomputes its dimensions, and a dimension finds
        its references again when the projection numbers its elements
        otherwise. A worker makes the view inline, and a dimension still in
        that recompute's queue is left to it, made once, as an entry of its
        own (docs/TechDrawErrors.md, "Said once"); one asked from inside the
        view's execute() comes back with the view's (Inner, sec 46). Either
        way it is put in here from what the worker made of it, not executed
        here: renamed, measuring the view as it is now. Found again by the
        geometry it saved, read by the worker from a version of the
        document, whose files are named by content too (docs/WorkerProcess.md
        sec 46)"""
        import shutil

        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        # Made by the worker and not sent, read by the model (sec 44): its
        # entry is left out of what comes back, and the places counted past
        # it are counted again
        sheet = self.doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "10")
        sheet.setAlias("A1", "size")
        box.setExpression("Length", "Sheet.size")
        other = self.doc.addObject("Part::Box", "Other")
        other.Length = other.Width = other.Height = 4
        other.Placement.Base = App.Vector(40, 0, 0)
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        # A view of a projection group: the group's execute() recomputes it,
        # and it its dimensions
        group = self.doc.addObject("TechDraw::DrawProjGroup", "Group")
        page.addView(group)
        group.Source = [box, other]
        view = group.addProjection("Front")
        # Drawn first, as in the GUI: a dimension made with its view saves
        # its references before there is anything to save
        self.doc.recompute()
        dim = self.doc.addObject("TechDraw::DrawViewDimension", "Dim")
        dim.Type = "DistanceX"
        dim.References2D = [(view, ("Vertex0", "Edge1"))]
        page.addView(dim)
        self.doc.recompute()
        self.assertAlmostEqual(dim.getRawValue(), 10.0)
        # Found by geometry alone, not by the names its elements carry
        dim.SavedNames = ["", ""]
        # Read from a file, as a worker reads the files of a version
        path = os.path.join(_temp.mkdtemp(prefix="fc-dims-"), "dims.TStd")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        self.doc.saveAs(path)
        name = self.doc.Name
        App.closeDocument(name)
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        group = self.doc.getObject("Group")
        dim = self.doc.getObject("Dim")
        box, other = self.doc.getObject("Box"), self.doc.getObject("Other")
        self.assertEqual(dim.References2D[0][1], ("Vertex0", "Edge1"))
        # The same outline, numbered otherwise: the other box's first
        group.Source = [other, box]
        self.doc.getObject("Sheet").touch()
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(info["Unused"], 0, info)
        # Which route brought it back is the worker's business: what holds
        # is that it came back from the worker, renamed, with the value
        self.assertEqual(info["ExecutedHereNames"], [], info)
        self.assertNotEqual(dim.References2D[0][1], ("Vertex0", "Edge1"))
        self.assertAlmostEqual(dim.getRawValue(), 10.0)
        self.assertEqual(self.touched(), [])

    def dimensionRenumbered(self, names):
        """A dimension on a view whose projection numbers its elements
        otherwise once its sources swap, saved with `names` as its
        SavedNames (None: as recorded), reopened, and recomputed by a
        worker. The dimension, and its SavedNames before the worker"""
        import shutil

        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        other = self.doc.addObject("Part::Box", "Other")
        other.Length = other.Width = other.Height = 4
        other.Placement.Base = App.Vector(40, 0, 0)
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        group = self.doc.addObject("TechDraw::DrawProjGroup", "Group")
        page.addView(group)
        group.Source = [box, other]
        view = group.addProjection("Front")
        self.doc.recompute()
        dim = self.doc.addObject("TechDraw::DrawViewDimension", "Dim")
        dim.Type = "DistanceX"
        dim.References2D = [(view, ("Vertex0", "Edge1"))]
        page.addView(dim)
        self.doc.recompute()
        self.assertAlmostEqual(dim.getRawValue(), 10.0)
        if names is not None:
            dim.SavedNames = names
        path = os.path.join(_temp.mkdtemp(prefix="fc-dimnames-"), "dims.TStd")
        self.addCleanup(shutil.rmtree, os.path.dirname(path), True)
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        dim = self.doc.getObject("Dim")
        before = list(dim.SavedNames)
        self.doc.getObject("Group").Source = [self.doc.getObject("Other"),
                                              self.doc.getObject("Box")]
        info = self.byWorker()
        self.assertEqual((info["Applied"], info["ExecutedHere"]), (1, 0), info)
        self.assertNotEqual(dim.References2D[0][1], ("Vertex0", "Edge1"))
        return dim, before

    @staticmethod
    def namesDerived(dim):
        """What the dimension records of its references from its view as it
        is now: an edit of them outside a put-in"""
        dim.References2D = [(o, tuple(s)) for o, s in dim.References2D]
        return list(dim.SavedNames)

    def testADimensionsNamesAreTheWorkersWherePutIn(self):
        """The names a dimension records of its references are what the
        worker made. Its References2D put in, this process's
        DrawViewDimension::onChanged() made them again from the view --
        before the view's own result was in, so from the projection before
        the change: scanner.TStd's migrated dimensions recorded names of
        elements of the old projection (19 of its SavedNames, 2026-11-28;
        docs/WorkerProcess.md sec 86)"""
        dim, before = self.dimensionRenumbered(["", ""])
        put_in = list(dim.SavedNames)
        self.assertTrue(all(put_in), put_in)
        # An edit outside a put-in still records them from the view
        dim.SavedNames = ["junk", "junk"]
        self.assertEqual(self.namesDerived(dim), put_in)

    def testADimensionsNamesTheWorkerKeptAreKeptWherePutIn(self):
        """The same with the names the file recorded: the worker finds the
        references again by them, and what it leaves of them is what this
        process keeps, nothing made again from the view before its result
        is in (docs/WorkerProcess.md sec 86)"""
        dim, before = self.dimensionRenumbered(None)
        self.assertTrue(all(before), before)
        put_in = list(dim.SavedNames)
        self.assertEqual(self.namesDerived(dim), put_in)

    def polygonSketch(self):
        """A sketch projecting the face of a _Polygon, made here"""
        import Sketcher  # noqa: F401

        poly = self.doc.addObject("Part::FeaturePython", "Poly")
        _Polygon(poly)
        self.doc.recompute()
        sketch = self.doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addExternal("Poly", "Face1")
        self.doc.recompute()
        return poly, sketch

    @staticmethod
    def externalIds(sketch):
        import Sketcher

        return [Sketcher.ExternalGeometryFacade(g).Id for g in sketch.ExternalGeo[2:]]

    def testASketchsNewGeometryIdsAreTakenFromAWorker(self):
        """A sketch whose projection comes out in more pieces gives the new
        ones new ids: a worker gives them from what this process had given,
        and this process takes them, and counts on from them
        (docs/WorkerProcess.md sec 36)"""
        import Part

        poly, sketch = self.polygonSketch()
        before = self.externalIds(sketch)
        self.assertEqual(len(before), 4, before)
        poly.Sides = 6
        info = self.byWorker()
        self.assertEqual(info["Unfit"], 0, info)
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotEqual(poly.MadeBy, os.getpid())
        after = self.externalIds(sketch)
        self.assertEqual(len(after), 6, after)
        self.assertEqual(len(set(after)), 6, after)
        given = sorted(set(after) - set(before))
        self.assertEqual(len(given), 2, (before, after))
        self.assertGreater(min(given), max(before), (before, after))
        self.assertNotIn("Touched", sketch.State)
        # This process counts on from what the worker gave
        sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(1, 1, 0)))
        self.assertGreater(sketch.getGeometryId(0), max(after), (sketch.getGeometryId(0), after))

    def testAWorkerCountsOnFromIdsGivenHereAndUndone(self):
        """A worker gives no id this process gave, even to pieces since
        undone, which a document saved before does not know of: it counts on
        from what this process tells it (sec 36)"""
        self.doc.UndoMode = 1
        poly, sketch = self.polygonSketch()
        held = self.externalIds(sketch)
        self.doc.openTransaction("here")
        poly.Sides = 6
        self.doc.recompute()
        here = self.externalIds(sketch)
        self.doc.commitTransaction()
        self.assertEqual(len(here), 6, here)
        self.doc.undo()
        self.doc.recompute()
        self.assertEqual(self.externalIds(sketch), held)
        poly.Sides = 6
        info = self.byWorker()
        self.assertEqual(info["Unfit"], 0, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotEqual(poly.MadeBy, os.getpid())
        there = self.externalIds(sketch)
        self.assertEqual(len(there), 6, there)
        self.assertGreater(min(set(there) - set(held)), max(here), (held, here, there))

    def testCosmeticIdsAWorkerGivesAreNotGivenAgain(self):
        """A TechDraw view gives each cosmetic record an id of its own, from
        one count for all its kinds (Document::nextObjectCount). Lines a
        worker's recompute draws on it -- two, by two features -- come back
        with the ids the worker gave, none twice, and the next one given
        here counts on above them (371)"""
        import TechDraw  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        page = self.doc.addObject("TechDraw::DrawPage", "Page")
        template = self.doc.addObject("TechDraw::DrawSVGTemplate", "Template")
        template.Template = os.path.join(
            App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg")
        page.Template = template
        view = self.doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.Direction = App.Vector(0, 0, 1)
        self.doc.recompute()
        first = view.makeCosmeticLine(App.Vector(-5, -5, 0), App.Vector(5, 5, 0))
        centre = view.makeCenterLine(["Face0"], 0)
        self.assertNotEqual(first, centre)
        for name, at in (("MarkA", 1), ("MarkB", 2)):
            mark = self.doc.addObject("App::FeaturePython", name)
            _Marking(mark)
            mark.View = view
            mark.Input = at
        info = self.byWorker()
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotEqual(self.doc.getObject("MarkA").MadeBy, os.getpid())
        # each feature's line written to the view touches the view, and the
        # features after it run again: some lines are drawn twice -- each
        # with an id of its own
        ids = [e.Tag for e in view.CosmeticEdges] + [c.Tag for c in view.CenterLines]
        self.assertGreaterEqual(len(ids), 4, ids)
        self.assertEqual(len(set(ids)), len(ids), ids)
        here = view.makeCosmeticLine(App.Vector(-5, 9, 0), App.Vector(5, 9, 0))
        self.assertNotIn(here, ids)
        self.assertGreater(int(here), max(int(i) for i in ids), (ids, here))

    def testAQuietDocumentsWorkersMoveBeforeTheNextJob(self):
        """A recompute made here leaves the workers' copy behind. Once the
        document is quiet for Workers/MoveWhenIdleSeconds, the newer copy is
        made and the workers moved to it, before a job waits for both: on
        scanner that move was 1.17 s of the next job (docs/WorkerProcess.md
        sec 57). Only where an event loop runs, as in the GUI: pumped here"""
        from PySide import QtCore

        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("MoveWhenIdleSeconds", 0.3)
        self.addCleanup(group.RemFloat, "MoveWhenIdleSeconds")
        first = self.counted("First", Input=1)
        second = self.counted("Second")
        second.setExpression("Input", "First.Result")
        self.doc.recompute()
        first.Input = 2
        self.byWorker()  # a worker up, on the copy of then
        self.assertEqual(second.Result, 8)
        info = self.pool.info()
        copies, moves = info["IdleCopies"], info["Moves"]

        def pump(until, seconds=10):
            end = time.time() + seconds
            while time.time() < end and not until():
                QtCore.QCoreApplication.processEvents()
                self.pool.poll(20)
            return until()

        # Not while a transaction is open: it is a command's
        self.doc.UndoMode = 1
        self.doc.openTransaction("an edit")
        first.Input = 3
        self.doc.recompute()  # made here
        self.assertFalse(pump(lambda: self.pool.info()["IdleCopies"] > copies, 1.0))
        self.doc.commitTransaction()
        self.assertTrue(pump(lambda: self.pool.info()["IdleCopies"] > copies), self.pool.info())
        self.assertEqual(self.pool.info()["IdleCopies"], copies + 1)
        # the worker told, and there
        self.assertTrue(pump(lambda: self.pool.info()["Moves"] > moves), self.pool.info())
        # quiet and the copy current: nothing more is made
        self.assertFalse(pump(lambda: self.pool.info()["IdleCopies"] > copies + 1, 1.0))
        # the next job is made on it, and right
        first.Input = 4
        info = self.byWorker()
        self.assertEqual(info["Applied"], 2, info)
        self.assertEqual(second.Result, 16)
        self.assertEqual(self.touched(), [])

    def testACopyMadeInTheBackgroundStandsBeingCutShort(self):
        """The copy a quiet document's workers move to is made in the
        background (Workers/CopyInBackground, docs/WorkerProcess.md sec 105):
        the wait for the log's thread and the blobs put out run off this
        thread. Cut short in every way, round after round -- a job that needs
        the copy at once, another edit while it is made, its thread slowed
        (Workers/CopyDelaySeconds, a test's), the document busy -- it never
        hangs, a copy let go of is never put in place, and every job is made
        on the design as it is. FC_STRESS_LOOPS sets the rounds (40 by
        default; a few hundred for a stress run)"""
        import random

        from PySide import QtCore

        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("MoveWhenIdleSeconds", 0.05)
        self.addCleanup(group.RemFloat, "MoveWhenIdleSeconds")
        self.addCleanup(group.RemFloat, "CopyDelaySeconds")
        first = self.counted("First", Input=1)
        second = self.counted("Second")
        second.setExpression("Input", "First.Result")
        self.doc.recompute()
        first.Input = 2
        self.byWorker()  # a worker up
        self.assertEqual(second.Result, 8)

        def pump(until, seconds=20):
            end = time.time() + seconds
            while time.time() < end and not until():
                QtCore.QCoreApplication.processEvents()
                self.pool.poll(5)
            return until()

        def info():
            return self.pool.info()

        def job(where):
            # Started and Applied count this document's: each job one more
            # of each, the whole chain made from the worker's values
            before = self.pool.recomputeInfo()
            result = self.byWorker()
            detail = (where, before, result)
            self.assertEqual(result["Started"], before["Started"] + 1, detail)
            self.assertEqual(result["Applied"], before["Applied"] + 1, detail)
            self.assertEqual((result["Objects"], result["Supplied"]), (2, 2), detail)
            self.assertEqual(second.Result, 4 * value, detail)
            return result

        rounds = int(os.environ.get("FC_STRESS_LOOPS", "40"))
        rng = random.Random(105)
        value = 2
        ways = {}
        for n in range(rounds):
            group.SetFloat("CopyDelaySeconds", rng.choice((0.0, 0.0, 0.01, 0.05, 0.2)))
            value += 1
            first.Input = value
            self.doc.recompute()  # made here: the copy behind
            before = info()
            way = rng.randrange(5)
            ways[way] = ways.get(way, 0) + 1
            where = (n, way, before)
            if way == 0:
                # made and put in place
                self.assertTrue(pump(lambda: info()["BackgroundCopies"] > before["BackgroundCopies"]
                                     and not info()["CopyPending"]), (where, info()))
                self.assertFalse(info()["Stale"], (where, info()))
            elif way == 1:
                # a job while it is made: it is let go of, the copy made here
                pump(lambda: info()["CopyPending"], 2)
                pending = info()["CopyPending"]
                value += 1
                first.Input = value
                job(where)
                if pending:
                    self.assertGreater(info()["AbandonedCopies"], before["AbandonedCopies"],
                                       (where, info()))
            elif way == 2:
                # another edit while it is made: put in place stale, then
                # made again
                pump(lambda: info()["CopyPending"], 2)
                value += 1
                first.Input = value
                self.doc.recompute()
                self.assertTrue(pump(lambda: not info()["CopyPending"] and not info()["Stale"]),
                                (where, info()))
            elif way == 3:
                # the document busy as its version would be taken: not taken
                pump(lambda: info()["CopyPending"], 2)
                self.doc.UndoMode = 1
                self.doc.openTransaction("busy")
                pump(lambda: not info()["CopyPending"], 1)
                self.doc.commitTransaction()
                self.assertTrue(pump(lambda: not info()["CopyPending"] and not info()["Stale"]),
                                (where, info()))
            else:
                # a job at once
                value += 1
                first.Input = value
                job(where)
            # what is made is the design as it is
            if rng.randrange(3) == 0 or n == rounds - 1:
                self.assertTrue(pump(lambda: not info()["CopyPending"]), (where, info()))
                value += 1
                first.Input = value
                job(where)
                self.assertEqual(self.touched(), [], where)
        end = info()
        App.Console.PrintLog("background copy rounds %d ways %s: %d put in place, %d let go of\n"
                             % (rounds, ways, end["BackgroundCopies"], end["AbandonedCopies"]))
        self.assertGreater(end["BackgroundCopies"], 0, end)
        self.assertGreater(end["AbandonedCopies"], 0, end)

    def testACopyMadeInTheBackgroundIsLetGoOfAsItsDocumentCloses(self):
        """Closed while its blobs are being put out, held mid-copy
        (CopyDelaySeconds 10 s): nothing is put in place, the hold is not
        waited out, and the pool's directory is gone with it, nothing left
        writing in it (docs/WorkerProcess.md sec 105)"""
        from PySide import QtCore

        hold = 10.0
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("MoveWhenIdleSeconds", 0.05)
        self.addCleanup(group.RemFloat, "MoveWhenIdleSeconds")
        group.SetFloat("CopyDelaySeconds", hold)
        self.addCleanup(group.RemFloat, "CopyDelaySeconds")
        first = self.counted("First", Input=1)
        second = self.counted("Second")
        second.setExpression("Input", "First.Result")
        self.doc.recompute()
        first.Input = 2
        self.byWorker()
        first.Input = 3
        self.doc.recompute()
        end = time.time() + 10
        while time.time() < end and not self.pool.info()["CopyPending"]:
            QtCore.QCoreApplication.processEvents()
            self.pool.poll(5)
        self.assertTrue(self.pool.info()["CopyPending"], self.pool.info())
        # its version taken, its thread in the hold
        end = time.time() + 1.5
        while time.time() < end:
            QtCore.QCoreApplication.processEvents()
            self.pool.poll(5)
        root = self.pool.info()["Directory"]
        began = time.time()
        name = self.doc.Name
        App.closeDocument(name)
        self.doc = App.newDocument("WorkerRecompute")  # for tearDown
        self.pool = App.workerPool(self.doc)
        self.assertLess(time.time() - began, hold / 2)
        self.assertFalse(os.path.exists(root), root)
        # the copy thread wakes, finds it let go of, and writes nothing
        end = time.time() + 1
        while time.time() < end:
            QtCore.QCoreApplication.processEvents()
            time.sleep(0.05)
        self.assertFalse(os.path.exists(root), root)

    def testSwitchedOffWithAJobRunningLetsACopyBeingMadeGo(self):
        """Workers switched off while a job runs and a copy is being made in
        the background: the copy is let go of at once, never put in place,
        and its folder goes -- no worker is moved to it or reads it
        (docs/WorkerProcess.md sec 105, 106). Not reachable without the
        test's hold (Workers/MoveBesideJobs): a job started on a stale copy
        lets a copy being made go first, and the quiet move waits for a job
        running. Before, the switch-off let it go only with no job running,
        and it was put in place, the workers told to move, switched off"""
        from PySide import QtCore

        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        for name, value in (("MoveWhenIdleSeconds", 0.05), ("CopyDelaySeconds", 10.0)):
            group.SetFloat(name, value)
            self.addCleanup(group.RemFloat, name)
        group.SetBool("MoveBesideJobs", True)
        self.addCleanup(group.RemBool, "MoveBesideJobs")
        self.addCleanup(group.RemBool, "Enabled")
        first = self.counted("First", Input=1)
        second = self.counted("Second")
        second.setExpression("Input", "First.Result")
        self.doc.recompute()
        first.Input = 2
        self.byWorker()  # a worker up, the copy standing

        def pump(seconds, until=lambda: False):
            end = time.time() + seconds
            while time.time() < end and not until():
                QtCore.QCoreApplication.processEvents()
                self.pool.poll(5)
            return until()

        info = self.pool.info
        job = self.pool.submit("test.sleep", {"Seconds": 6.0}, module=MODULE)
        self.assertGreater(job, 0, info()["Reason"])
        self.assertTrue(pump(30, lambda: info()["Busy"] >= 1), info())
        root = info()["Directory"]
        copies = set(n for n in os.listdir(root) if n.startswith("copy-"))
        first.Input = 3
        self.doc.recompute()  # made here: the copy behind
        self.assertTrue(pump(10, lambda: info()["CopyPending"]), info())
        pump(1.5)  # its version taken, its thread in the hold
        made = [n for n in os.listdir(root) if n.startswith("copy-") and n not in copies]
        self.assertEqual(len(made), 1, (made, copies))
        pending = os.path.join(root, made[0])
        before = info()
        self.assertGreaterEqual(before["Busy"], 1, before)
        group.SetBool("Enabled", False)
        after = info()
        self.assertFalse(after["CopyPending"], after)
        self.assertEqual(after["AbandonedCopies"], before["AbandonedCopies"] + 1, (before, after))
        self.assertFalse(os.path.exists(pending), pending)
        # the job finishes and is put in; nothing of the copy comes back
        self.assertTrue(self.pool.wait(120), info())
        pump(3)
        end = info()
        self.assertEqual(end["BackgroundCopies"], before["BackgroundCopies"], end)
        self.assertEqual(end["IdleCopies"], before["IdleCopies"], end)
        self.assertEqual(end["Moves"], before["Moves"], end)
        self.assertFalse(os.path.exists(pending), pending)

    def testAQuitMidCopyEndsAtOnceAndLeavesNoCopyBehind(self):
        """A program quit while a copy made in the background is held
        mid-copy (Workers/CopyDelaySeconds 30 s, a test's, its first blob
        put out) ends without waiting the hold out: the copy thread is told,
        the pool's end waits for a blob at most. And nothing of the copy is
        left for a later start to read: the pool's directory, its blobs and
        any part file with it, is gone (docs/WorkerProcess.md sec 105). A
        process of its own, with a home and a temporary folder of its own,
        quit as a script's end quits it"""
        import json
        import shutil
        import subprocess

        exe = _consoleExe()
        self.assertTrue(exe, "no console program in " + os.path.join(App.getHomePath(), "bin"))
        base = tempfile.mkdtemp(prefix="fc-quit-")
        self.addCleanup(shutil.rmtree, base, True)
        home = os.path.join(base, "home")
        temp = os.path.join(base, "temp")
        os.makedirs(home)
        os.makedirs(temp)
        hold = 30.0
        script = os.path.join(base, "quit.py")
        with open(script, "w") as f:
            f.write(
                "import json, time\n"
                "import FreeCAD as App\n"
                "from PySide import QtCore\n"
                "import TestWorkerPool as T\n"
                "g = App.ParamGet('User parameter:BaseApp/Preferences/Workers')\n"
                "g.SetInt('Workers', 1)\n"
                "g.SetFloat('MoveWhenIdleSeconds', 0.05)\n"
                "doc = App.newDocument('QuitMidCopy')\n"
                "first = doc.addObject('App::FeaturePython', 'First')\n"
                "T._Counted(first)\n"
                "first.Input = 1\n"
                "second = doc.addObject('App::FeaturePython', 'Second')\n"
                "T._Counted(second)\n"
                "second.setExpression('Input', 'First.Result')\n"
                "doc.recompute()\n"
                "pool = App.workerPool(doc)\n"
                "first.Input = 2\n"
                "made = pool.recompute() and pool.waitRecompute(120)\n"
                "g.SetFloat('CopyDelaySeconds', %r)\n"
                "first.Input = 3\n"
                "doc.recompute()\n"
                "def pump(seconds, until=lambda: False):\n"
                "    end = time.time() + seconds\n"
                "    while time.time() < end and not until():\n"
                "        QtCore.QCoreApplication.processEvents()\n"
                "        pool.poll(5)\n"
                "pump(30, lambda: pool.info()['CopyPending'])\n"
                "pump(1.5)  # its version taken, its thread in the hold\n"
                "info = pool.info()\n"
                "print('RESULT ' + json.dumps({'Made': bool(made), 'Pending': info['CopyPending'],\n"
                "      'Directory': info['Directory'], 'Quit': time.time()}), flush=True)\n" % hold
            )
        env = dict(os.environ, FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp, TMPDIR=temp)
        done = subprocess.run([exe, script], capture_output=True, timeout=600, env=env)
        ended = time.time()
        text = done.stdout.decode("utf-8", "replace")
        lines = [l for l in text.splitlines() if l.startswith("RESULT ")]
        self.assertTrue(lines, (done.returncode, text[-2000:], done.stderr[-2000:]))
        out = json.loads(lines[-1][len("RESULT ") :])
        self.assertTrue(out["Made"], out)
        self.assertTrue(out["Pending"], out)
        # Not the hold waited out: well under it
        self.assertLess(ended - out["Quit"], hold / 2, out)
        self.assertEqual(done.returncode, 0, (text[-2000:], done.stderr[-2000:]))
        self.assertTrue(out["Directory"], out)
        self.assertFalse(os.path.exists(out["Directory"]), out)
        left = []
        for where, dirs, files in os.walk(temp):
            left += [os.path.join(where, n) for n in files if ".part-" in n]
            left += [os.path.join(where, n) for n in dirs if n.startswith("Workers-")]
        self.assertEqual(left, [], left)

    def testAPartChainMadeByAWorker(self):
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        tool = self.doc.addObject("Part::Cylinder", "Tool")
        tool.Radius = 2
        tool.Height = 30
        tool.Placement.Base = App.Vector(5, 5, -5)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = tool
        tool2 = self.doc.addObject("Part::Cylinder", "Tool2")
        tool2.Radius = 1
        tool2.Height = 30
        tool2.Placement.Base = App.Vector(2, 2, -5)
        cut2 = self.doc.addObject("Part::Cut", "Cut2")
        cut2.Base = cut
        cut2.Tool = tool2
        counted = self.counted("Counted")
        counted.setExpression("Input", "Box.Length")
        self.doc.recompute()
        ran = _executions.get("Counted", 0)
        box.Length = 14
        self.assertEqual(self.touched(), ["Box"])
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(info["Unused"], 0, info)
        # Box, Cut, Cut2 and Counted, the tools untouched
        self.assertEqual(info["Supplied"], 4, info)
        self.assertTrue(info["ById"], info)
        self.assertGreater(info["WorkerSeconds"], 0)
        # Where its time went (docs/WorkerProcess.md sec 53): each part on
        # this process's clock, adding up to the whole
        times = info["Times"]
        self.assertTrue(all(v >= 0 for v in times.values()), times)
        self.assertGreater(times["Job"], 0, times)
        self.assertLessEqual(times["Job"], times["Returned"] + 0.05, times)
        self.assertLessEqual(times["Setup"], times["Queued"] + 0.05, times)
        parts = sum(times[k] for k in ("Start", "Queued", "Returned", "Held", "Read", "Apply"))
        self.assertAlmostEqual(times["Total"], parts, delta=0.05)
        self.assertEqual(self.touched(), [])
        self.assertTrue(all(o.isValid() for o in self.doc.Objects))
        # Made there, not here, and its value here
        self.assertEqual(_executions.get("Counted", 0), ran)
        self.assertNotEqual(counted.MadeBy, os.getpid())
        self.assertEqual(counted.Result, 28)
        self.assertEqual(self.doc.recompute(), 0)  # nothing left to do
        made = (cut2.Shape.Volume, len(cut2.Shape.Faces), sorted(cut2.Shape.ElementMap.items()))
        self.assertAlmostEqual(made[0], 14 * 10 * 10 - 3.141592653589793 * (4 + 1) * 10, 6)
        # The same made here
        box.Length = 15
        self.doc.recompute()
        box.Length = 14
        self.doc.recompute()
        self.assertEqual(counted.MadeBy, os.getpid())
        here = (cut2.Shape.Volume, len(cut2.Shape.Faces), sorted(cut2.Shape.ElementMap.items()))
        self.assertAlmostEqual(made[0], here[0], 9)
        self.assertEqual(made[1], here[1])
        self.assertEqual(made[2], here[2])

    def testAnErrorComesWithItsMessage(self):
        feature = self.doc.addObject("App::FeatureTest", "Failing")
        after = self.doc.addObject("App::FeatureTest", "After")
        after.Link = feature
        self.doc.recompute()
        count = feature.ExecCount
        afterCount = after.ExecCount
        feature.ExceptionType = 2
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertFalse(feature.isValid())
        self.assertIn("Invalid", feature.State)
        message = feature.getStatusString()
        self.assertIn("Testexception", message)
        self.assertEqual(feature.ExecCount, count)
        # Not reached past the error, there nor here
        self.assertEqual(after.ExecCount, afterCount)
        states = (feature.State, after.State)
        # As a recompute here leaves it
        feature.touch()
        self.doc.recompute()
        self.assertFalse(feature.isValid())
        self.assertEqual(feature.getStatusString(), message)
        self.assertEqual(after.ExecCount, afterCount)
        self.assertEqual((feature.State, after.State), states)

    def failingAndChains(self):
        """Failing (in error), After reading it, and three counted objects
        that depend on neither: all to recompute"""
        failing = self.doc.addObject("App::FeatureTest", "Failing")
        after = self.doc.addObject("App::FeatureTest", "After")
        after.Link = failing
        counted = [self.counted("Chain%d" % k, Input=1) for k in range(3)]
        self.doc.recompute()
        failing.ExceptionType = 2
        for obj in counted:
            obj.Input = 4
        return failing, after, counted

    def testAnObjectsOwnRecomputeOutputDoesNotDropTheJob(self):
        """One object recomputed alone in this process while a worker makes
        the document's recompute -- a drawing's dimensions made as its
        projection ends -- writes its own output: no edit of the design.
        The job stands, its result is put in, nothing is left touched, and
        the failed object is in its error (docs/WorkerProcess.md sec 92)"""
        failing, after, counted = self.failingAndChains()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        counted[0].recompute()
        self.assertEqual(counted[0].MadeBy, os.getpid())
        self.assertTrue(self.pool.recomputing(), self.pool.recomputeInfo())
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Applied"], info["Cancelled"], info["Failed"]), (1, 0, 0), info)
        self.assertEqual([obj.Result for obj in counted], [8, 8, 8])
        self.assertNotEqual(counted[1].MadeBy, os.getpid())
        self.assertEqual(self.touched(), ["Failing"])
        self.assertIn("Invalid", failing.State)
        self.assertIn("Testexception", failing.getStatusString())

    def testADropThatIsNoEditIsHandedOverAgain(self):
        """A value the program keeps by itself (no undo step: NoModify)
        changes under the job: dropped, and handed over again without the
        client asking; the request ends recomputed, the failed object in
        its error (sec 92)"""
        failing, after, counted = self.failingAndChains()
        counted[0].setPropertyStatus("Input", "NoModify")
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        started = self.pool.recomputeInfo()["Started"]
        counted[0].Input = 5
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 1, info)
        self.assertIn("by no edit", info["Reason"], info)
        self.assertTrue(self.pool.recomputing(), info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Failed"]),
                         (started + 1, 1, 0), info)
        self.assertEqual([obj.Result for obj in counted], [10, 8, 8])
        self.assertEqual(self.touched(), ["Failing"])
        self.assertIn("Invalid", failing.State)
        self.assertIn("Testexception", failing.getStatusString())

    def testADropThatIsNoEditTwiceFails(self):
        """Dropped so again after it was handed over again: failed, which
        its client -- the GUI's command -- makes in process (sec 92)"""
        failing, after, counted = self.failingAndChains()
        counted[0].setPropertyStatus("Input", "NoModify")
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        counted[0].Input = 5
        self.assertFalse(self.pool.waitRecompute(0))  # handed over again
        self.assertEqual(self.pool.recomputeInfo()["Started"], 2, self.pool.recomputeInfo())
        counted[0].Input = 6
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Cancelled"], info["Failed"]),
                         (2, 0, 2, 1), info)
        self.assertIn("twice", info["Reason"], info)
        # The client's part: in process, to the same end
        self.doc.recompute()
        self.assertEqual([obj.Result for obj in counted], [12, 8, 8])
        self.assertEqual(self.touched(), ["Failing"])
        self.assertIn("Testexception", failing.getStatusString())

    def fittedPlane(self):
        """Plane (App::FeatureTest) with an output, Fitted -- a datum's display
        size its view fits to the model -- and OnPlane reading Plane by a
        link: both to recompute"""
        plane = self.doc.addObject("App::FeatureTest", "Plane")
        plane.addProperty("App::PropertyFloat", "Fitted", "Base", "", 8)  # Prop_Output
        plane.Fitted = 20.0
        on = self.doc.addObject("App::FeatureTest", "OnPlane")
        on.Link = plane
        self.doc.recompute()
        plane.Integer = 5
        return plane, on

    def testAViewFitOfAnOutputNothingReadsKeepsTheJob(self):
        """A datum's view fits its Length to the model while a worker makes
        the recompute (WriteCause::ViewFit, scanner's DatumPlane): no execute
        reads an output of its own object, and nothing else reads this one.
        The job is not dropped, is put in, and the fitted value is the one
        left (docs/WorkerProcess.md sec 95)"""
        plane, on = self.fittedPlane()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        App._writeFitted(plane, "Fitted", 35.0)
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 0, info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Cancelled"], info["Failed"]),
                         (1, 1, 0, 0), info)
        self.assertEqual(plane.Fitted, 35.0)
        self.assertEqual(self.touched(), [])
        self.assertTrue(plane.isValid() and on.isValid())

    def testAViewFitOfAnOutputAnExpressionReadsDropsTheJob(self):
        """The same write, with an expression naming the output: what reads
        it may change, so the job is dropped -- as no edit, handed over
        again -- and the end is the fitted value read (sec 95)"""
        plane, on = self.fittedPlane()
        reader = self.doc.addObject("App::FeatureTest", "Reader")
        reader.setExpression("Float", "Plane.Fitted")
        self.doc.recompute()
        plane.Integer = 6
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        App._writeFitted(plane, "Fitted", 35.0)
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 1, info)
        self.assertIn("by no edit", info["Reason"], info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Failed"]), (2, 1, 0), info)
        self.assertEqual(plane.Fitted, 35.0)
        self.assertEqual(reader.Float, 35.0)
        self.assertEqual(self.touched(), [])

    def testAFitOfAPropertyThatIsNoOutputStillReaches(self):
        """Under ViewFit, a property that is not an output -- one its own
        execute may read -- reaches its object and what depends on it, as
        before: the job is dropped (sec 95)"""
        plane, on = self.fittedPlane()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        App._writeFitted(plane, "Integer", 7)
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 1, info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        self.assertEqual(self.touched(), [])

    def groupRead(self, childType):
        """Group (a plain group) holding Child, read by Reader through a link;
        Reader to recompute"""
        group = self.doc.addObject("App::DocumentObjectGroup", "Group")
        child = self.doc.addObject(childType, "Child")
        group.addObject(child)
        reader = self.doc.addObject("App::FeatureTest", "Reader")
        reader.Link = group
        self.doc.recompute()
        reader.Integer = 5
        return group, child, reader

    def testAChildThatGivesNoShapeShownInAGroupKeepsTheJob(self):
        """A drawing page shown in a plain group of pages while a worker makes
        the recompute (scanner's Page009 in Group): the group's relay of it
        reaches what reads the group only where a shape gather could take a
        shape from the child -- this one gives none. Not dropped
        (docs/WorkerProcess.md sec 96)"""
        group, child, reader = self.groupRead("App::FeatureTest")
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        child.Visibility = False
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 0, info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Cancelled"]), (1, 1, 0), info)
        self.assertFalse(child.Visibility)
        self.assertEqual(self.touched(), [])

    def testAChildWithAShapeHiddenInAGroupDropsTheJob(self):
        """The same with a child a shape gather takes, a Part::Box: the group's
        shape changes, so what reads the group is reached and the job dropped,
        as before -- as no edit, the group's mirror of the hide being written
        quietly (sec 94), and handed over again to the end the hide asks
        (sec 96)"""
        group, child, reader = self.groupRead("Part::Box")
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        child.Visibility = False
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 1, info)
        self.assertIn("by no edit", info["Reason"], info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Cancelled"]), (2, 1, 1), info)
        self.assertEqual(self.touched(), [])

    def testAGroupHiddenUnderADroppedJobRunsWhereHereWould(self):
        """The hide above, the job handed over again: the job the worker then
        makes runs what a recompute here would -- the group among it, its
        child's showing changed under the first job -- and leaves nothing
        for a recompute here to run. The group is due by its _GroupTouched,
        touched by the hide: a transient property, in no file and no row of
        the log, beside the mirror written quietly (sec 94). The job names it
        among the group's touched properties, and the worker's copy, holding
        it clean, did not hold the group as due: it ran nowhere until the
        next recompute here (register 444). Marked in the copy, the mark
        alone, it is no write the worker's result carries back"""
        group, child, reader = self.groupRead("Part::Box")
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        child.Visibility = False
        self.assertEqual(self.pool.recomputeInfo()["Cancelled"], 1)

        class Seen:
            changed = []
            ran = []

            def slotChangedObject(self, obj, prop):
                if obj.Name == "Group":
                    self.changed.append(prop)

            def slotRecomputedObject(self, obj):
                self.ran.append(obj.Name)

        seen = Seen()
        App.addDocumentObserver(seen)
        try:
            self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
            put_in = list(seen.changed)
            info = self.pool.recomputeInfo()
            self.assertEqual((info["Started"], info["Applied"], info["Cancelled"]), (2, 1, 1),
                             info)
            self.assertEqual(sorted(info["WouldRunThere"]), sorted(info["WouldRunHere"]),
                             "what the worker's copy would run")
            self.assertIn("Group", info["WouldRunHere"], info)
            self.assertNotIn("_GroupTouched", put_in, "the put-in's writes on the group")
            self.assertEqual(self.touched(), [])
            del seen.ran[:]
            self.doc.recompute()
        finally:
            App.removeDocumentObserver(seen)
        self.assertEqual(seen.ran, [], "left for a recompute here")

    def testAGroupMadeByADroppedJobRunsWhenTheRecomputeIsHandedOverAgain(self):
        """A job makes Group on its worker and is dropped; a child is then
        shown -- a quiet write, no row of the log -- and the recompute is
        handed over again. The worker's copy holds Group's _GroupTouched
        clean, as the dropped job made it: what a job of another recompute
        made is no reason to pass over it. Group runs there, as here
        (register 444)"""
        group = self.doc.addObject("App::DocumentObjectGroup", "Group")
        child = self.doc.addObject("Part::Box", "Child")
        group.addObject(child)
        reader = self.counted("Reader", Sleep=2.0)
        reader.addProperty("App::PropertyLink", "Link")
        reader.Link = group
        self.doc.recompute()
        # a worker holding a copy
        reader.Input = 1
        self.byWorker()
        # Group to run, then Reader (2 s)
        child.Visibility = False
        self.assertIn("Group", self.touched())
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        started = self.pool.recomputeInfo()["Started"]
        deadline = time.time() + 60
        while self.pool.info()["Busy"] < 1 and time.time() < deadline:
            self.pool.wait(0.02)
        self.assertEqual(self.pool.info()["Busy"], 1, self.pool.info())
        settle = time.time() + 1.0
        while time.time() < settle:
            self.pool.wait(0.02)
        cancelled = self.pool.recomputeInfo()["Cancelled"]
        child.Visibility = True
        self.assertEqual(self.pool.recomputeInfo()["Cancelled"], cancelled + 1)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Started"], started + 1, info)
        self.assertIn("Group", info["WouldRunHere"], info)
        self.assertEqual(info["WouldRunThere"].count("Group"),
                         info["WouldRunHere"].count("Group"), info)
        self.assertEqual(self.touched(), [])
        ran = []

        class Seen:
            def slotRecomputedObject(self, obj):
                ran.append(obj.Name)

        seen = Seen()
        App.addDocumentObserver(seen)
        try:
            self.doc.recompute()
        finally:
            App.removeDocumentObserver(seen)
        self.assertEqual(ran, [], "left for a recompute here")

    def movedAndRead(self):
        """Far, a box, and what reads it without asking for a recompute of
        its own accord: none of them has a mustExecute() that looks at its
        link. The readers by name, each a function of what it shows of
        Far's place"""
        import Part

        far = self.doc.addObject("Part::Box", "Far")
        zMax = lambda o: round(o.Shape.BoundBox.ZMax, 6)
        reads = {}
        element = self.doc.addObject("Part::Element", "Element")
        element.Target = (far, ["Face6"])
        reads["Element"] = lambda: zMax(element)
        python = self.counted("Python")
        python.addProperty("App::PropertyLinkSub", "Target")
        python.Target = (far, ["Face6"])
        reads["Python"] = lambda: python.MadeBy
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = far
        link.LinkTransform = True
        reads["Link"] = lambda: round(Part.getShape(link).BoundBox.ZMax, 6)
        length = self.doc.addObject("Part::Box", "Length")
        length.setExpression("Height", "Far.Placement.Base.z + 1 mm")
        reads["Length"] = lambda: zMax(length)
        place = self.doc.addObject("Part::Box", "Place")
        place.setExpression("Placement.Base.z", "Far.Placement.Base.z + 5 mm")
        reads["Place"] = lambda: zMax(place)
        # one further on, read through one of these
        after = self.doc.addObject("Part::Offset", "After")
        after.Source = element
        after.Value = 1
        reads["After"] = lambda: zMax(after)
        return far, reads

    def testWhatReadsAMovedObjectIsMadeByTheWorker(self):
        """An object only moved is touched and not to be recomputed itself;
        what reads it is, by a worker as here. The worker was handed what
        must be recomputed and what depends on that, so a reader that did
        not ask for itself was left on the old place, touched, once another
        one's recompute was put in, and with none asking there was nothing
        to recompute at all (register 1075, docs/WorkerProcess.md sec 118)"""
        far, reads = self.movedAndRead()
        self.doc.recompute()
        me = os.getpid()
        shown = lambda: {name: read() for name, read in reads.items() if name != "Python"}
        self.assertEqual(
            shown(), {"Element": 10, "Link": 10, "Length": 1, "Place": 15, "After": 11}
        )
        # by a copy opened from a file, then by the same one moved along the
        # log's rows, and the last by a recompute here, for the record
        for z in (20, 40, 60):
            far.Placement.Base = App.Vector(0, 0, z)
            self.assertIn("Far", self.touched())
            if z < 60:
                info = self.byWorker()
                self.assertEqual(
                    (info["Applied"], info["Failed"], info["Unfit"]),
                    (1 if z == 20 else 2, 0, 0),
                    info,
                )
                self.assertEqual(info["ExecutedHere"], 0, info)
                self.assertNotEqual(reads["Python"](), me, "made by the worker")
                # the readers and no more: a box moved is not made for it
                self.assertEqual((info["Supplied"], info["Unused"]), (len(reads), 0), info)
            else:
                self.doc.recompute()
                self.assertEqual(reads["Python"](), me)
            self.assertEqual(
                shown(),
                {
                    "Element": z + 10,
                    "Link": z + 10,
                    "Length": z + 1,
                    "Place": z + 15,
                    "After": z + 11,
                },
                z,
            )
            self.assertEqual(self.touched(), [], z)

    def testAMovedObjectsReadersAreMadeWithThoseThatAsk(self):
        """The mixed case: an Offset asks for itself when what it reads
        moved, an Element beside it does not. Both made, neither left"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        offset = self.doc.addObject("Part::Offset", "Offset")
        offset.Source = box
        offset.Value = 1
        element = self.doc.addObject("Part::Element", "Element")
        element.Target = (box, ["Face6"])
        self.doc.recompute()
        box.Placement.Base = App.Vector(0, 0, 20)
        self.assertTrue(offset.MustExecute)
        self.assertFalse(element.MustExecute)
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertAlmostEqual(offset.Shape.BoundBox.ZMax, 31, 5)
        self.assertAlmostEqual(element.Shape.BoundBox.ZMax, 30, 5)
        self.assertEqual(self.touched(), [])

    def testWhatMovesNothingIsNothingToRecompute(self):
        """A name, a look, a frozen object moved: no recompute here comes of
        them, and no job"""
        far, reads = self.movedAndRead()
        self.doc.recompute()

        def nothing(why):
            self.assertFalse(self.pool.recompute(), why)
            self.assertEqual(self.pool.recomputeInfo()["Reason"], "nothing to recompute", why)

        nothing("nothing changed")
        far.Label = "Another name"
        nothing("a name")
        far.Visibility = not far.Visibility
        nothing("a look")
        far.Frozen = True
        far.Placement.Base = App.Vector(0, 0, 20)
        nothing("a frozen one moved")
        self.doc.recompute()
        self.assertEqual(reads["Element"](), 10)
        far.Frozen = False
        self.byWorker()
        self.assertEqual(reads["Element"](), 30)

    def testAMovesRecomputeTakesWhatWaitsAsHereAndNoMore(self):
        """A document opened with its recompute put off, then one object
        moved: the edit's recompute by a worker makes what a recompute here
        makes, those that waited among them, and nothing else"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        self.doc.addObject("Part::Box", "Still")
        for name, target in (
            ("Reads", box),
            ("Waits", None),
            ("Above", "Waits"),
            ("Idle", self.doc.Still),
        ):
            obj = self.counted(name)
            obj.addProperty("App::PropertyLink", "Target")
            obj.Target = self.doc.getObject(target) if isinstance(target, str) else target
        self.doc.recompute()
        self.doc.Waits.touch()
        path = os.path.join(_temp.mkdtemp(prefix="fc-moved-"), "put-off.TStd")
        self.doc.saveCopy(path)
        made = {}
        for by in ("here", "worker"):
            doc = App.openDocument(path)
            try:
                touched = [o.Name for o in doc.Objects if "Touched" in o.State]
                self.assertEqual(touched, ["Waits"], by)
                _executions.clear()
                doc.Box.Placement.Base = App.Vector(0, 0, 20)
                if by == "here":
                    doc.recompute()
                    made[by] = set(_executions)
                else:
                    pool = App.workerPool(doc)
                    self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
                    self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
                    self.assertEqual(_executions, {}, "nothing made here")
                    made[by] = {
                        o.Name
                        for o in doc.Objects
                        if getattr(o, "MadeBy", 0) not in (0, os.getpid())
                    }
                self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [], by)
            finally:
                App.closeDocument(doc.Name)
        self.assertEqual(made["here"], {"Reads", "Waits", "Above"})
        self.assertEqual(made["worker"], made["here"])

    def testWhatReadsAMovedObjectIsCountedInTheTimeExpected(self):
        """The recompute of an edit is a worker's where it is expected to
        take long: a move's is what reads the object moved"""
        import Part  # noqa: F401

        self.pool.expectedRecompute()  # noting from now
        box = self.doc.addObject("Part::Box", "Box")
        slow = self.counted("Slow", Sleep=0.3)
        slow.addProperty("App::PropertyLink", "Target")
        slow.Target = box
        self.doc.recompute()
        self.assertEqual(self.pool.expectedRecompute(), (0, 0))
        box.Placement.Base = App.Vector(0, 0, 20)
        seconds, unknown = self.pool.expectedRecompute()
        self.assertEqual(unknown, 0)
        self.assertGreaterEqual(seconds, 0.3)

    def costlyHere(self, count=3, each=0.3, after=False):
        """Objects whose execute() takes no time in a worker and whose
        recompute here takes `each` seconds all the same, as an object's
        views cost here and not in a worker: an observer of this process
        sleeps as the Result of each is written -- inside its execute(),
        where a view is brought up to date -- or, with `after`, as each is
        recomputed, after its execute(). Made once here, their times
        noted"""
        self.pool.expectedRecompute()  # noting from now

        class Views:
            def slotChangedObject(self, obj, prop):
                if not after and prop == "Result" and obj.Name.startswith("Costly"):
                    time.sleep(each)

            def slotRecomputedObject(self, obj):
                if after and obj.Name.startswith("Costly"):
                    time.sleep(each)

        views = Views()
        App.addDocumentObserver(views)
        self.addCleanup(App.removeDocumentObserver, views)
        objs = [self.counted("Costly%d" % i, Input=1) for i in range(count)]
        self.doc.recompute()
        return objs

    def testWhatAWorkerMadeIsExpectedToTakeHereWhatItTookHere(self):
        """What a recompute is expected to take says whether an edit is a
        worker's (sec 28): it is what the recompute would take HERE. A
        worker's result put in wrote the worker's seconds for execute()
        over what the objects had taken here, views and all: three objects
        that take 0.9 s here and nothing in execute() were expected to take
        nothing after a worker had made them, so the next edit was made
        here, the window waiting, and the one after it was a worker's again
        (register 1086)"""
        self.stayExpected(self.costlyHere())

    def stayExpected(self, objs):
        here = self.pool.expectedRecompute(objs)[0]
        self.assertGreaterEqual(here, 0.9)
        for k in range(2):
            for obj in objs:
                obj.Input = 2 + k
            info = self.byWorker()
            self.assertEqual((info["Applied"], info["Supplied"]), (k + 1, 3), info)
            self.assertNotEqual(objs[0].MadeBy, os.getpid())
            after = self.pool.expectedRecompute(objs)[0]
            self.assertGreaterEqual(after, 0.8, "after a worker made them %d time(s)" % (k + 1))
            self.assertLess(after, 2 * here)

    def testWhatCostsHereAfterExecuteIsExpectedToTakeHereWhatItTookHere(self):
        """The same where this process's part comes after execute(), as the
        object is recomputed, and not inside it"""
        self.stayExpected(self.costlyHere(after=True))

    def testWhatGotFastInAWorkerIsExpectedToBeFastHere(self):
        """An object that took 1 s here, changed so that a worker made it in
        no time: it is expected to take no time here either, and comes back
        from the workers. Kept at what it took here when last made here, it
        would be a worker's for ever, never measured here again"""
        self.pool.expectedRecompute()
        slow = self.counted("Slow", Input=1, Sleep=1.0)
        self.doc.recompute()
        self.assertGreaterEqual(self.pool.expectedRecompute([slow])[0], 1.0)
        slow.Sleep = 0
        slow.Input = 2
        self.byWorker()
        self.assertNotEqual(slow.MadeBy, os.getpid())
        self.assertLess(self.pool.expectedRecompute([slow])[0], 0.3)

    def testWhatGotSlowInAWorkerIsExpectedToBeSlowHere(self):
        """An object that took no time here, changed so that a worker took
        1 s over it: expected to take as long here"""
        self.pool.expectedRecompute()
        quick = self.counted("Quick", Input=1)
        self.doc.recompute()
        self.assertLess(self.pool.expectedRecompute([quick])[0], 0.3)
        quick.Sleep = 1.0
        quick.Input = 2
        self.byWorker()
        self.assertNotEqual(quick.MadeBy, os.getpid())
        self.assertGreaterEqual(self.pool.expectedRecompute([quick])[0], 1.0)

    def testWhatCostsHereAndGotSlowInAWorkerIsExpectedToTakeBoth(self):
        """Its views cost 0.3 s here, and a worker took 1 s over its
        execute(): here it would take both"""
        (obj,) = self.costlyHere(count=1)
        obj.Sleep = 1.0
        obj.Input = 2
        self.byWorker()
        self.assertNotEqual(obj.MadeBy, os.getpid())
        self.assertGreaterEqual(self.pool.expectedRecompute([obj])[0], 1.25)

    def testAMoveReachingWhatCrashedIsAWorkersFirst(self):
        """An object that crashed a worker and was tried again is a worker's
        first in a recompute asked of this process (sec 37): in one a move
        alone calls for too. Made here, a crash again would have taken this
        process with it"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        crash = self.doc.addObject("App::FeaturePython", "Crash")
        _Crashing(crash)
        crash.addProperty("App::PropertyLink", "Target")
        crash.Target = box
        _executions.pop("crashed here", None)
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        crash.Crash = False
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Risky"], ["Crash"])
        self.assertEqual(self.touched(), [])
        # moved, and it would crash again: a worker's to die of
        handed = self.pool.recomputeInfo()["HandedOver"]
        made = crash.MadeBy
        box.Placement.Base = App.Vector(0, 0, 20)
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertNotEqual(crash.MadeBy, os.getpid(), "made here")
        self.assertEqual(crash.MadeBy, made)
        self.assertEqual(self.touched(), [])

    @staticmethod
    def linkByFullPath(path, file):
        """The document at `path`, closed: its link to `file` made to name it
        by its full path, as the property editor's "Absolute" has it. True
        where there was one"""
        parts = ArchiveMembers.members(path)
        full = file.replace(os.sep, "/")
        changed = 0
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for info, data in parts:
                if info.filename == "Document.xml":
                    text, changed = re.subn(
                        r'(<XLink file=")[^"]*linked-parts\.TStd("[^>]*? name="[^"]*")',
                        lambda m: m.group(1) + full + m.group(2) + ' resolve="Absolute"',
                        data.decode("utf-8"),
                    )
                    data = text.encode("utf-8")
                z.writestr(info, data)
        return changed > 0

    def linkedFileNotOpen(self, below, mode, gone, byWorker, full=False):
        """A document whose link's file is closed, or gone, and holds a box
        higher than the document's readers were made on; `full`, the link
        names it by its full path. What they show and say after a recompute
        of them, and what they show once the file is open again and all is
        recomputed"""
        import Part  # noqa: F401

        document = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        log = document.GetInt("TransactionLog", 2)
        self.addCleanup(document.SetInt, "TransactionLog", log)
        document.SetInt("TransactionLog", 0 if mode == "log off" else log)
        folder = _temp.mkdtemp(prefix="fc-linked-")
        there = os.path.join(folder, below, "linked-parts.TStd")
        os.makedirs(os.path.dirname(there), exist_ok=True)
        opened = []
        try:
            parts = App.newDocument("LinkedParts")
            opened.append(parts.Name)
            far = parts.addObject("Part::Box", "Far")
            parts.recompute()
            parts.saveAs(there)
            doc = App.newDocument("LinksAFile")
            opened.append(doc.Name)
            doc.UndoMode = 1
            doc.saveAs(os.path.join(folder, "links-a-file.TStd"))
            link = doc.addObject("App::Link", "Link")
            link.LinkedObject = far
            link.LinkTransform = True
            element = doc.addObject("Part::Element", "Element")
            element.Target = (link, ["Face6"])
            offset = doc.addObject("Part::Offset", "Offset")
            offset.Source = link
            offset.Value = 1
            doc.recompute()
            far.Height = 30
            parts.recompute()
            parts.save()
            if full:
                path = doc.FileName
                doc.save()
                App.closeDocument(doc.Name)
                App.closeDocument(parts.Name)
                self.assertTrue(self.linkByFullPath(path, there))
                doc = App.openDocument(path)
                opened.append(doc.Name)
                doc.UndoMode = 1
                element, offset = doc.Element, doc.Offset
                parts = doc.Link.LinkedObject.Document
                doc.purgeTouched()
            App.closeDocument(parts.Name)
            if gone:
                os.rename(there, there + ".away")
            if mode == "step open":
                doc.openTransaction("a step")
            element.touch()
            offset.touch()
            if byWorker:
                pool = App.workerPool(doc)
                self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
                self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
                self.assertEqual(pool.recomputeInfo()["Applied"], 1, pool.recomputeInfo())
            else:
                doc.recompute()
            if mode == "step open":
                doc.commitTransaction()
            zMax = lambda o: round(o.Shape.BoundBox.ZMax, 6)
            said = {o.Name: (sorted(o.State), o.getStatusString()) for o in doc.Objects}
            closed = (zMax(element), zMax(offset), said)
            if gone:
                os.rename(there + ".away", there)
            opened.append(App.openDocument(there).Name)
            if byWorker:
                self.assertFalse(pool.recompute(), "a file linked to and open is no worker's")
            doc.recompute()
            return closed, (zMax(element), zMax(offset), self.touchedIn(doc))
        finally:
            for name in opened:
                if name in App.listDocuments():
                    App.closeDocument(name)

    @staticmethod
    def touchedIn(doc):
        return sorted(o.Name for o in doc.Objects if "Touched" in o.State)

    def testAWorkerOpensNoFileTheDocumentLinksTo(self):
        """A link whose file is not open here is broken here, whatever lies on
        the disk: by a worker the readers show and say the same, the file
        named as the document names it. A worker whose copy is a saved one --
        the log off, or a step open -- opened the file itself, and what reads
        the link was put in made of a file not open, with no error; and where
        it was gone the error named it by a way from the worker's own folder.
        Opened again, all is right (register 1083, docs/WorkerProcess.md sec
        119)"""
        for below in ("", "below"):
            for mode in ("log on", "log off", "step open"):
                for gone in (False, True):
                    with self.subTest(below=bool(below), mode=mode, gone=gone):
                        here = self.linkedFileNotOpen(below, mode, gone, False)
                        there = self.linkedFileNotOpen(below, mode, gone, True)
                        self.assertEqual(here[0][:2], (10, 11))
                        self.assertIn(
                            "File: " + ("below/" if below else "") + "linked-parts.TStd",
                            here[0][2]["Link"][1],
                        )
                        self.assertEqual(there[0], here[0])
                        self.assertEqual(here[1], (30, 31, []))
                        self.assertEqual(there[1], here[1])
        for mode in ("log on", "log off", "step open"):
            with self.subTest(way="by its full path", mode=mode):
                here = self.linkedFileNotOpen("", mode, False, False, True)
                there = self.linkedFileNotOpen("", mode, False, True, True)
                self.assertEqual(here[0][:2], (10, 11))
                # each run's own folder in it
                said = [run[0][2].pop("Link") for run in (here, there)]
                for state, text in said:
                    self.assertEqual(state, ["Invalid", "Touched"])
                    self.assertRegex(text, r"Object: Far\nFile: (/|[A-Z]:).*/linked-parts\.TStd$")
                    self.assertNotIn("Workers-", text)
                self.assertEqual(there[0], here[0])
                self.assertEqual(here[1], (30, 31, []))
                self.assertEqual(there[1], here[1])

    def linkApart(self, changed):
        """A document that links to a box in a file that is closed, and that
        file. What reads the link was made of a box 10 high, and what comes
        after it takes its time. `changed`: the file is of another time by now
        than the one linked to, and the box in it 30 high"""
        import Part  # noqa: F401

        folder = _temp.mkdtemp(prefix="fc-found-")
        there = os.path.join(folder, "found-parts.TStd")
        parts = App.newDocument("FoundParts")
        self.addCleanup(self.closeAll, [parts.Name])
        far = parts.addObject("Part::Box", "Far")
        parts.recompute()
        parts.saveAs(there)
        doc = App.newDocument("FindsAFile")
        self.addCleanup(self.closeAll, [doc.Name])
        doc.UndoMode = 1
        doc.saveAs(os.path.join(folder, "finds-a-file.TStd"))
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = far
        element = doc.addObject("Part::Element", "Element")
        element.Target = (link, ["Face6"])
        slow = doc.addObject("App::FeaturePython", "Slow")
        _Counted(slow)
        slow.addProperty("App::PropertyLink", "After")
        slow.After = element
        slow.Sleep = 1.5
        # Some 1.5 s: a file saved after it has a time of its own
        doc.recompute()
        if changed:
            far.Height = 30
            parts.recompute()
            parts.save()
        App.closeDocument(parts.Name)
        return doc, there

    @staticmethod
    def closeAll(names):
        for name in names:
            if name in App.listDocuments():
                App.closeDocument(name)

    def testAFileFoundDropsTheJobMadeWithoutIt(self):
        """A worker is at it with a link whose file is closed, and the file is
        opened: what it makes is of a link that was broken, and is not put in.
        Of the file as it was linked to that is no edit either, and in no undo
        step. Closed once more, and opened between two recomputes, a worker's
        answer is the program's, or there is none (register 1400,
        docs/WorkerProcess.md sec 132)"""
        document = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        log = document.GetInt("TransactionLog", 2)
        self.addCleanup(document.SetInt, "TransactionLog", log)
        refused = "a file linked to and open is no worker's"
        high = lambda doc: round(doc.Element.Shape.BoundBox.ZMax, 6)
        made = lambda doc: (high(doc), doc.Element.getStatusString(), self.touchedIn(doc))
        for changed in (False, True):
            for mode in ("log on", "log off", "step open"):
                with self.subTest(changed=changed, mode=mode):
                    document.SetInt("TransactionLog", 0 if mode == "log off" else log)
                    right = ((30 if changed else 10), "Valid", [])
                    doc, there = self.linkApart(changed)
                    if mode == "step open":
                        doc.openTransaction("a step")
                    doc.Element.touch()
                    pool = App.workerPool(doc)
                    self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
                    steps = list(doc.UndoNames)
                    name = App.openDocument(there).Name
                    self.assertEqual(pool.recomputeInfo()["Applied"], 0, "over too early to say")
                    pool.waitRecompute(120)
                    info = pool.recomputeInfo()
                    self.assertEqual(info["Applied"], 0, info)
                    self.assertFalse(info["Running"], info)
                    if not changed:
                        self.assertEqual(list(doc.UndoNames), steps)
                    if mode == "step open":
                        doc.commitTransaction()
                    self.assertEqual(high(doc), 10)
                    self.assertFalse(pool.recompute(), refused)
                    doc.recompute()
                    self.assertEqual(made(doc), right)

                    doc.Slow.Sleep = 0
                    doc.recompute()
                    App.closeDocument(name)
                    said = []
                    for by_worker in (True, False):
                        doc.Element.touch()
                        if by_worker:
                            self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
                            self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
                        else:
                            doc.recompute()
                        said.append((high(doc), doc.Element.getStatusString()))
                    self.assertEqual(said[0], said[1])
                    self.assertNotEqual(said[0][1], "Valid")
                    name = App.openDocument(there).Name
                    doc.Element.touch()
                    self.assertFalse(pool.recompute(), refused)
                    doc.recompute()
                    self.assertEqual(made(doc), right)
                    self.closeAll([name, doc.Name])

    def crashedOnce(self):
        """Crash, an object whose recompute crashed a worker: refused here
        since"""
        crash = self.doc.addObject("App::FeaturePython", "Crash")
        _Crashing(crash)
        _executions.pop("crashed here", None)
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        return crash

    def testACopyOfWhatCrashedAWorkerIsRefusedAsItIs(self):
        """A copy of an object that crashed a worker reads what it read: it
        takes what is kept of the crash with it, and is not executed in this
        process either (register 1089, docs/WorkerProcess.md sec 121). The
        record was by the original's name alone, and a script's recompute
        after Document.copyObject ran the copy here"""
        crash = self.crashedOnce()
        copy = self.doc.copyObject(crash)
        handed = self.pool.recomputeInfo()["HandedOver"]
        self.doc.recompute()
        self.assertNotIn("crashed here", _executions, "the copy was executed in this process")
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed, "refused: no worker")
        self.assertEqual(sorted(self.pool.recomputeInfo()["Crashed"]),
                         sorted(["Crash", copy.Name]))
        self.assertIn("Invalid", copy.State)
        self.assertIn("copy of an object whose recompute crashed a worker",
                      copy.getStatusString())
        # changed by hand it is tried again, as its original is: by a worker
        # first, which makes it
        copy.Crash = False
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        self.assertIn(copy.Name, self.pool.recomputeInfo()["Risky"])
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertNotIn(copy.MadeBy, (0, os.getpid()), "made here")
        self.assertNotIn("Invalid", copy.State)
        self.assertNotIn("crashed here", _executions)

    def testACopyOfWhatIsTriedAgainIsAWorkersFirstUntilMadeWell(self):
        """A copy of an object that crashed a worker and was changed since:
        a recompute reaching the copy is a worker's first, as one reaching
        the original is, until a worker has made the copy
        Workers/RiskyClearAfter times with no crash (register 1089; sec 37,
        56)"""
        crash = self.crashedOnce()
        crash.Crash = False
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Risky"], ["Crash"])
        copy = self.doc.copyObject(crash)
        handed = self.pool.recomputeInfo()["HandedOver"]
        for k in range(3):
            copy.Input = 10 + k
            self.doc.recompute()
            self.assertEqual(copy.Result, 2 * (10 + k))
            self.assertNotEqual(copy.MadeBy, os.getpid(), "the copy was made in this process")
            info = self.pool.recomputeInfo()
            self.assertEqual(info["HandedOver"], handed + k + 1, info)
            if k < 2:
                self.assertEqual(sorted(info["Risky"]), sorted(["Crash", copy.Name]), k)
            self.assertEqual(info["Crashed"], [])
        self.assertNotIn(copy.Name, self.pool.recomputeInfo()["Risky"])
        copy.Input = 20
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed + 3)
        self.assertEqual(copy.MadeBy, os.getpid())
        self.assertNotIn("crashed here", _executions)

    def testACopyInAnotherDocumentTakesTheCrashWithIt(self):
        """Copied into another document, the copy is refused there (register
        1089): what is kept of a crash is kept by document"""
        crash = self.crashedOnce()
        other = App.newDocument("WorkerRecomputeOther")
        self.addCleanup(App.closeDocument, other.Name)
        copy = other.copyObject(crash)
        pool = App.workerPool(other)
        other.recompute()
        self.assertNotIn("crashed here", _executions, "the copy was executed in this process")
        self.assertEqual(pool.recomputeInfo()["Crashed"], [copy.Name])
        self.assertIn("Invalid", copy.State)
        # the original's is its own
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])

    def testWhatCrashedComesBackFromADeleteAsItWas(self):
        """An object that crashed a worker, deleted, and brought back by an
        undo: it is the same object under its own id, and what is kept of
        its crash is kept with it (register 1089). The record was dropped
        with the delete, and the next recompute executed it here"""
        self.doc.UndoMode = 1
        crash = self.crashedOnce()
        self.doc.openTransaction("Delete")
        self.doc.removeObject("Crash")
        self.doc.commitTransaction()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        self.doc.undo()
        crash = self.doc.getObject("Crash")
        self.assertIsNotNone(crash)
        if "Touched" not in crash.State:
            crash.touch()
        self.doc.recompute()
        self.assertNotIn("crashed here", _executions, "executed in this process")
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        self.assertIn("Invalid", crash.State)
        # and gone again by the redo, with what was kept
        self.doc.redo()
        self.assertIsNone(self.doc.getObject("Crash"))
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])

    def testACopyLeavesItsOriginalRefused(self):
        """Copying an object writes the id it is known by onto it: the
        document's bookkeeping, no change of the object. It lifted the
        refusal of the original all the same, which the next recompute then
        tried again (register 1089)"""
        crash = self.crashedOnce()
        self.doc.copyObject(crash)
        self.assertIn("Crash", self.pool.recomputeInfo()["Crashed"])
        self.assertIn("Invalid", crash.State)
        handed = self.pool.recomputeInfo()["HandedOver"]
        failed = self.pool.info()["Failed"]
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed, "tried again")
        self.assertEqual(self.pool.info()["Failed"], failed, "a worker died of it again")
        self.assertNotIn("crashed here", _executions)

    def testTwoThatCrashedTriedAgainTogetherAreBothAWorkersFirst(self):
        """Two objects that crashed a worker, both to be tried again by one
        change of what they read: the recompute asked here is handed over,
        its worker dies in the first, and the second, which no worker had
        tried, is not executed here for that (sec 37)"""
        base = self.counted("Base", Input=2)
        both = []
        for name in ("First", "Second"):
            obj = self.doc.addObject("App::FeaturePython", name)
            _Crashing(obj)
            obj.setExpression("Input", "Base.Result")
            both.append(obj)
        _executions.pop("crashed here", None)
        # each crashes a worker in its turn, and is refused
        for k in range(3):
            if sorted(self.pool.recomputeInfo()["Crashed"]) == ["First", "Second"]:
                break
            self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
            self.assertTrue(self.pool.waitRecompute(180), self.pool.recomputeInfo())
        self.assertEqual(sorted(self.pool.recomputeInfo()["Crashed"]), ["First", "Second"])
        # what both read changes: both are to be tried again
        base.Input = 3
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        self.doc.recompute()
        self.assertNotIn("crashed here", _executions, "one was executed in this process")
        info = self.pool.recomputeInfo()
        self.assertEqual(sorted(info["Crashed"]), ["First", "Second"], info)
        self.assertEqual(base.Result, 6)

    def testADeathAtNoObjectLeavesWhatCrashedBeforeUnmadeHere(self):
        """A recompute asked here that reaches an object which crashed a
        worker before is a worker's first. That worker dies, and at no
        object that is known: the object is not executed here for that --
        the one moment this process should not make the set itself. It
        stays to be recomputed, in an error that says why; what else was
        asked is made here; the next recompute is a worker's to try
        (register 1089, docs/WorkerProcess.md sec 37)"""
        crash = self.crashedOnce()
        crash.Crash = False
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Risky"], ["Crash"])
        made = crash.MadeBy
        self.assertNotIn(made, (0, os.getpid()))
        killer = self.doc.addObject("App::FeaturePython", "Killer")
        _Killing(killer)
        plain = self.counted("Plain", Input=1)
        self.doc.recompute()
        self.assertEqual((plain.Result, plain.MadeBy), (2, os.getpid()))
        # the worker dies as it takes Trigger into its copy
        crash.Input = 5
        plain.Input = 4
        killer.Trigger = True
        failed = self.pool.recomputeInfo()["Failed"]
        handed = self.pool.recomputeInfo()["HandedOver"]
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual((info["HandedOver"], info["Failed"]), (handed + 1, failed + 1), info)
        self.assertEqual(info["Crashed"], [], "nothing is known to have crashed it")
        self.assertEqual(crash.MadeBy, made, "executed in this process")
        self.assertNotEqual(crash.Result, 10)
        self.assertIn("Touched", crash.State)
        self.assertIn("Invalid", crash.State)
        self.assertIn("at which of them is not known", crash.getStatusString())
        self.assertEqual((plain.Result, plain.MadeBy), (8, os.getpid()), "the rest is made here")
        # recomputed again: a worker's to try, and it makes it
        killer.Trigger = False
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 2, info)
        self.assertEqual(crash.Result, 10)
        self.assertNotIn(crash.MadeBy, (0, os.getpid()))
        self.assertNotIn("Invalid", crash.State)
        self.assertNotIn("crashed here", _executions)

    def testTheChangeThatCrashedUndoneIsTriedAgain(self):
        """A refusal is lifted by a change by hand of the object or of what
        it reads, and an undo is one: the change that made it crash, undone,
        and it is a worker's first again. A guard: the document's own
        bookkeeping lifts none (register 1089), an undo's write is in a
        step and still does"""
        self.doc.UndoMode = 1
        crash = self.doc.addObject("App::FeaturePython", "Crash")
        _Crashing(crash)
        crash.Crash = False
        _executions.pop("crashed here", None)
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        self.doc.openTransaction("Break")
        crash.Crash = True
        self.doc.commitTransaction()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        self.doc.undo()
        self.assertFalse(crash.Crash)
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Crashed"], info["Risky"]), ([], ["Crash"]), info)
        handed = info["HandedOver"]
        crash.Input = 5
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertEqual(crash.Result, 10)
        self.assertNotIn(crash.MadeBy, (0, os.getpid()))
        self.assertNotIn("Invalid", crash.State)
        self.assertNotIn("crashed here", _executions)

    def testWhatIsLeftUntriedWhenAHandOverTakesTooLongIsNotMadeHere(self):
        """A recompute handed over for two objects to be tried again, whose
        worker does not end in one of them: past its bound the job is ended
        and that object left in the error that says so (sec 37). The other
        never came back from the worker, made there or not: it is not known
        to have crashed again, and is not executed here for that either --
        it stays to be recomputed, in an error that says why, as after a
        death at no object; recomputed again, it is a worker's to try
        (register 1089)"""
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("ReadySeconds", 20.0)
        self.addCleanup(group.RemFloat, "ReadySeconds")
        both = []
        for name in ("First", "Second"):
            obj = self.doc.addObject("App::FeaturePython", name)
            _Crashing(obj)
            both.append(obj)
        first, second = both
        _executions.pop("crashed here", None)
        for k in range(3):
            if sorted(self.pool.recomputeInfo()["Crashed"]) == ["First", "Second"]:
                break
            self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
            self.assertTrue(self.pool.waitRecompute(180), self.pool.recomputeInfo())
        self.assertEqual(sorted(self.pool.recomputeInfo()["Crashed"]), ["First", "Second"])
        # both changed, neither crashes now: the first does not end, the
        # second would be made in no time -- whichever the worker takes
        # first, the second does not come back
        first.Crash = False
        first.Sleep = 200.0
        second.Crash = False
        second.Input = 1
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        _executions.pop("Second", None)
        began = time.time()
        self.doc.recompute()
        waited = time.time() - began
        self.assertLess(waited, 120, "the recompute took %.0f s" % waited)
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Crashed"], ["First"], info)
        self.assertIn("took longer than expected", first.getStatusString())
        self.assertNotIn("Second", _executions, "the other was executed in this process")
        self.assertNotEqual(second.MadeBy, os.getpid())
        self.assertIn("Invalid", second.State)
        self.assertIn("Touched", second.State)
        self.assertIn("the time for it was up", second.getStatusString())
        # recomputed again, the first as it was: the second is a worker's
        # to try, and it makes it
        handed = info["HandedOver"]
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertEqual(second.Result, 2)
        self.assertNotIn(second.MadeBy, (0, os.getpid()))
        self.assertNotIn("Invalid", second.State)
        self.assertNotIn("Second", _executions)
        self.assertNotIn("crashed here", _executions)

    def testWhatNeverCrashedIsCopiedWithNoRecord(self):
        """A copy of an object nothing is kept of is one nothing is kept of"""
        crash = self.crashedOnce()
        plain = self.counted("Plain", Input=3)
        copy = self.doc.copyObject(plain)
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Crashed"], info["Risky"]), (["Crash"], ["Crash"]), info)
        copy.Input = 4
        self.doc.recompute()
        self.assertEqual((copy.Result, copy.MadeBy), (8, os.getpid()))

    def testWhatTheSkipRuleWouldPassOverHereIsNotMadeByTheWorker(self):
        """A worker recomputes what the asking process would have, no more:
        an object only marked because what it depends on changed -- none of
        its own properties did, and the recompute's skip rule passes over it
        -- is marked so in the worker's copy, and passed over there too.
        Forced there, the worker made it, and its value, put in, differed
        from a recompute here (docs/WorkerProcess.md sec 111)"""
        base = self.counted("Base", Input=1)
        follower = self.doc.addObject("App::FeaturePython", "Follower")
        _Follower(follower)
        follower.Source = base
        self.doc.recompute()
        self.assertEqual(follower.Result, 3)
        here = follower.MadeBy
        # its source recomputed alone: the follower is marked
        # (ObjectStatus::Enforce), not forced, nothing of its own changed
        base.Input = 5
        self.doc.recompute([base])
        self.assertIn("Follower", self.touched())
        info = self.byWorker()
        self.assertEqual((info["Applied"], info["Failed"]), (1, 0), info)
        self.assertEqual(follower.MadeBy, here, "the follower is not made by the worker")
        self.assertEqual(follower.Result, 3, "as a recompute here leaves it")
        self.assertEqual(self.touched(), [])
        # the same here, for the record
        base.Input = 6
        self.doc.recompute([base])
        self.doc.recompute()
        self.assertEqual((follower.Result, follower.MadeBy), (3, here))

    def testWhatTheWorkersExecuteForcedIsPutIn(self):
        """What an execute() there forced to be recomputed -- a TechDraw
        view leaving its dimensions to the recompute -- is made there, and
        put in here, though nothing marked it here: the put-in does not
        execute, and the recompute's skip rule would pass over it. Skipped,
        the worker's values were lost (docs/WorkerProcess.md sec 111)"""
        source = self.doc.addObject("App::FeaturePython", "Source")
        _Enforcer(source)
        source.Input = 1
        follower = self.doc.addObject("App::FeaturePython", "Follower")
        _Follower(follower)
        follower.Source = source
        self.doc.recompute()
        self.assertEqual(follower.Result, 3)
        source.Input = 5
        info = self.byWorker()
        self.assertEqual((info["Applied"], info["Failed"]), (1, 0), info)
        self.assertNotEqual(source.MadeBy, os.getpid(), "the source made by the worker")
        self.assertEqual(follower.MadeBy, source.MadeBy, "the follower made by the worker")
        self.assertEqual(follower.Result, 11, "its value put in")
        self.assertEqual(self.touched(), [])

    def testAnEditDropsItForTheEditsOwnRecompute(self):
        """An edit under the job drops it, said as an edit's; it is not
        handed over again behind the user's back. The edit's own recompute
        makes what was left with the rest, to the same end (sec 92)"""
        failing, after, counted = self.failingAndChains()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        counted[0].Input = 5
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual((info["Started"], info["Applied"], info["Cancelled"], info["Failed"]),
                         (1, 0, 1, 0), info)
        self.assertTrue(info["Reason"].startswith("the design changed"), info)
        self.assertEqual(self.touched(), ["Chain0", "Chain1", "Chain2", "Failing"])
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual([obj.Result for obj in counted], [10, 8, 8])
        self.assertEqual(self.touched(), ["Failing"])
        self.assertIn("Testexception", failing.getStatusString())

    def testAWorkerKeepsWhatItMadeAsItMovesAcrossIt(self):
        """The next move of a worker crosses the rows its own result was put
        in as: what it sent it keeps as it holds it, not read back as this
        process wrote it again (docs/WorkerProcess.md sec 29). The edit
        after it is still taken, and what it makes next is what a recompute
        here makes"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        tool = self.doc.addObject("Part::Cylinder", "Tool")
        tool.Radius = 2
        tool.Height = 30
        tool.Placement = App.Placement(App.Vector(6, 3, -5), App.Rotation(App.Vector(0, 0, 1), 37))
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = tool
        counted = self.counted("Counted")
        counted.setExpression("Input", "Box.Height")
        self.doc.recompute()
        box.Length = 14
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(self.pool.info()["Kept"], 0)
        made = []
        for height in (12, 9):
            box.Height = height  # an edit of what the worker made
            info = self.byWorker()
            self.assertEqual(info["Applied"], len(made) + 2, info)
            self.assertEqual(info["ExecutedHere"], 0, info)
            self.assertEqual(counted.Result, 2 * height)
            made.append((cut.Shape.Volume, len(cut.Shape.Faces),
                         sorted(cut.Shape.ElementMap.items())))
            self.assertAlmostEqual(made[-1][0], 14 * 10 * height - 3.141592653589793 * 4 * height,
                                   6)
        pool = self.pool.info()
        self.assertGreaterEqual(pool["Moves"], 2, pool)
        self.assertGreater(pool["Kept"], 0, pool)
        # The same made here
        box.Height = 10
        self.doc.recompute()
        box.Height = 9
        self.doc.recompute()
        self.assertEqual((cut.Shape.Volume, len(cut.Shape.Faces),
                          sorted(cut.Shape.ElementMap.items())), made[-1])

    def testARecomputeIsExpectedToTakeWhatItsObjectsTookLast(self):
        """What a recompute of what is touched would take: what each object
        it reaches took when last made, here or by a worker
        (docs/WorkerProcess.md sec 28)"""
        self.pool.expectedRecompute()  # noting from now
        slow = self.counted("Slow", Sleep=0.3, Input=1)
        after = self.counted("After")
        after.setExpression("Input", "Slow.Result")
        quick = self.counted("Quick")
        self.assertEqual(self.pool.expectedRecompute()[1], 3)  # never made
        self.doc.recompute()
        slow.Input = 2  # reaches After
        seconds, unknown = self.pool.expectedRecompute()
        self.assertEqual(unknown, 0)
        self.assertGreaterEqual(seconds, 0.3)
        self.assertLess(seconds, 0.6)
        self.doc.recompute()
        quick.Input = 5
        self.assertLess(self.pool.expectedRecompute()[0], 0.1)
        self.doc.recompute()
        # Made by a worker: its times
        slow.Sleep = 0.8
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        slow.Input = 3
        seconds, unknown = self.pool.expectedRecompute()
        self.assertEqual(unknown, 0)
        self.assertGreaterEqual(seconds, 0.8)
        self.assertLess(seconds, 1.2)

    def testAnOpenKnowsWhatARecomputeTookFromTheLog(self):
        """After an open, an object not made since is expected to take what
        the log's recompute records say it took (docs/WorkerProcess.md
        sec 30)"""
        import shutil

        folder = _temp.mkdtemp(prefix="fc-times-")
        self.addCleanup(shutil.rmtree, folder, True)
        slow = self.counted("Slow", Sleep=0.4, Input=1)
        after = self.counted("After")
        after.setExpression("Input", "Slow.Result")
        self.doc.recompute()
        slow.Input = 2
        self.doc.recompute()
        path = os.path.join(folder, "times.TStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        slow = self.doc.getObject("Slow")
        slow.Input = 3  # nothing made since the open
        seconds, unknown = self.pool.expectedRecompute()
        self.assertEqual(unknown, 0)
        self.assertGreaterEqual(seconds, 0.4)
        self.assertLess(seconds, 0.8)

    def testTheRecordsAreReadWithoutWaitingForTheLog(self):
        """What a worker recompute's start reads of the log's recompute
        records is history: read through a reader of its own, it does not
        wait for the log's writes still queued, which took about 1 s on a
        large document at the start of a worker recompute, on the GUI's
        thread (docs/WorkerProcess.md sec 30). The estimate is the same"""
        import shutil

        folder = _temp.mkdtemp(prefix="fc-times-")
        self.addCleanup(shutil.rmtree, folder, True)
        slow = self.counted("Slow", Sleep=0.4, Input=1)
        after = self.counted("After")
        after.setExpression("Input", "Slow.Result")
        self.doc.recompute()
        slow.Input = 2
        self.doc.recompute()
        path = os.path.join(folder, "times.TStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        slow = self.doc.getObject("Slow")
        # A change, its row's write held back
        App.transactionLogTestSeam(hold=True, reset=True)
        self.addCleanup(App.transactionLogTestSeam, hold=False)
        self.doc.openTransaction("change")
        slow.Input = 3
        self.doc.commitTransaction()
        seconds, unknown = self.pool.expectedRecompute()
        seam = App.transactionLogTestSeam(hold=False)
        self.assertEqual(seam["flushesWhileHeld"], 0, seam)
        self.assertEqual(unknown, 0)
        self.assertGreaterEqual(seconds, 0.4)
        self.assertLess(seconds, 0.8)

    def testWhatIsMarkedHereIsMadeThere(self):
        """An object marked here to be recomputed (enforceRecompute), which
        nothing in the log says, is recomputed by the worker too
        (docs/WorkerProcess.md sec 31)"""
        marked = self.counted("Marked", Input=3)
        self.doc.recompute()
        marked.enforceRecompute()
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["Supplied"], 1, info)
        self.assertNotEqual(marked.MadeBy, os.getpid())
        self.assertEqual(marked.Result, 6)

    def testAWorkersLaterStringsAreSavedAndReadBack(self):
        """A worker gives its strings ids of a range leased it at its first
        job. Strings made here since have ids above that range; what the
        worker builds on them at a later job takes ids above them too, of
        a new range -- a string of an id below what it refers to is one a
        saved table was not read back with (docs/WorkerProcess.md sec 32)"""
        import re

        import Part  # noqa: F401

        def fillet(name, size, at):
            box = self.doc.addObject("Part::Box", name)
            box.Length = box.Width = size
            box.Height = 20
            box.Placement.Base = App.Vector(at, at, -5 if at else 0)
            made = self.doc.addObject("Part::Fillet", name + "Fillet")
            made.Base = box
            made.Edges = [(1, 1.0, 1.0), (5, 1.0, 1.0)]
            return made

        first = fillet("Box", 10, 0)
        self.doc.recompute()
        first.touch()
        self.assertEqual(self.byWorker()["Applied"], 1)  # the worker has its ids
        second = fillet("Tool", 4, 3)
        self.doc.recompute()  # made here: ids above the worker's
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = first
        cut.Tool = second
        info = self.byWorker()
        self.assertEqual(info["Applied"], 2, info)
        self.assertTrue(info["ById"], info)
        self.assertTrue(cut.Shape.isValid())
        hasher = self.doc.Hasher
        table = hasher.Table
        self.assertGreater(len(table), 60)
        forward = []
        for sid in sorted(table):
            related = [r if isinstance(r, int) else r.Value for r in hasher.getID(sid).Related]
            if [r for r in related if r > sid]:
                forward.append((sid, related))
        self.assertEqual(forward, [])
        names = dict(cut.Shape.ElementMap)
        path = os.path.join(tempfile.gettempdir(), "TestWorkerLaterStrings.TStd")
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        self.pool = App.workerPool(self.doc)
        cut = self.doc.getObject("Cut")
        self.assertEqual(dict(cut.Shape.ElementMap), names)
        hasher = self.doc.Hasher
        spelled = set(m for name in names for m in re.findall(r"#([0-9a-f]+)", name))
        self.assertGreater(len(spelled), 5)
        self.assertEqual([s for s in spelled if not hasher.getIDBySpelling(int(s, 16))], [])

    def crashingChain(self):
        """Before -> Crash -> After: Crash's execute() takes a worker down"""
        before = self.counted("Before", Input=2)
        crash = self.doc.addObject("App::FeaturePython", "Crash")
        _Crashing(crash)
        crash.setExpression("Input", "Before.Result")
        after = self.counted("After")
        after.setExpression("Input", "Crash.Result")
        _executions.pop("crashed here", None)
        return before, crash, after

    def testACrashInAWorkerIsPutDownToItsObject(self):
        """A worker that dies in an object's execute() names it: the object
        is left in an error that says so, and a recompute here does not run
        it (docs/WorkerProcess.md sec 34)"""
        before, crash, after = self.crashingChain()
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Failed"], 1, info)
        self.assertEqual(info["Crashed"], ["Crash"], info)
        self.assertIn("at Crash", info["Reason"])
        self.assertIn("crashed", info["Reason"])
        self.assertIn("Invalid", crash.State)
        self.assertIn("crashed a worker process", crash.getStatusString())
        self.assertIn("What was on the worker's stack is in ", crash.getStatusString())
        # Here: what comes before is made, the crashing one is not run, and
        # what reads it is not made from it
        self.doc.recompute()
        self.assertNotIn("crashed here", _executions)
        self.assertEqual(before.Result, 4)
        self.assertEqual(before.MadeBy, os.getpid())
        self.assertIn("Invalid", crash.State)
        self.assertEqual(after.Result, 0)
        # Its own recompute is refused as well
        crash.recompute()
        self.assertNotIn("crashed here", _executions)
        # Given to a worker again, as it is: not run there either -- no
        # worker dies, and it comes back in the same error
        crash.touch()
        failed = self.pool.info()["Failed"]
        pids = set(self.pool.info()["Pids"])
        info = self.byWorker()
        self.assertEqual(info["Failed"], 1, info)
        self.assertGreaterEqual(info["Applied"], 1, info)
        self.assertIn("Invalid", crash.State)
        self.assertIn("crashed a worker process twice (0xc0000005" if os.name == "nt"
                      else "crashed a worker process twice (signal 11", crash.getStatusString())
        self.assertEqual(self.pool.info()["Failed"], failed)
        self.assertTrue(pids <= set(self.pool.info()["Pids"]), self.pool.info()["Pids"])

    def testAWorkersDeathUnderARecomputeHereIsPutDownToItsObject(self):
        """A recompute here takes the one a worker is making and waits for
        it; the worker dies in an object's execute() meanwhile. The object is
        refused as after any crash, not executed here next
        (docs/WorkerProcess.md sec 74)"""
        warm = self.counted("Warm")
        self.doc.recompute()
        warm.Input = 1
        self.byWorker()  # a worker standing, its copy open
        before, crash, after = self.crashingChain()
        before.Sleep = 1.5  # the worker is in the job when this claims it
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while self.pool.info()["Busy"] == 0 and time.time() < deadline:
            self.pool.wait(0.02)
        self.assertEqual(self.pool.info()["Busy"], 1, self.pool.info())
        self.doc.recompute()
        self.assertNotIn("crashed here", _executions)
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Crashed"], ["Crash"], info)
        self.assertIn("Invalid", crash.State)
        self.assertIn("crashed a worker process", crash.getStatusString())
        self.assertEqual(before.Result, 4)
        self.assertEqual(before.MadeBy, os.getpid())
        self.assertEqual(after.Result, 0)
        # No other worker was started on what the recompute here took
        self.assertEqual(self.pool.info()["Busy"], 0, self.pool.info())

    def testARecomputeOfPartHereHandsTheRestOverAgain(self):
        """A recompute of one object run here while the document's is with a
        worker takes the worker's result and uses none of it: what the
        result was made for is handed over again, not left touched with the
        result spent (docs/WorkerProcess.md sec 75)"""
        slow = self.counted("Slow", Input=2, Sleep=1.0)
        tail = self.counted("Tail")
        tail.setExpression("Input", "Slow.Result")
        other = self.counted("Other", Input=5)
        self.doc.recompute()
        warm = self.counted("Warm")
        self.doc.recompute()
        warm.Input = 1
        self.byWorker()
        slow.Input = 3
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while self.pool.info()["Busy"] == 0 and time.time() < deadline:
            self.pool.wait(0.02)
        started = self.pool.recomputeInfo()["Started"]
        self.doc.recompute([other], True)
        info = self.pool.recomputeInfo()
        self.assertTrue(self.pool.recomputing(), info)
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Started"], started + 1, info)
        self.assertEqual(self.touched(), [])
        self.assertEqual((slow.Result, tail.Result), (6, 12))
        self.assertNotEqual(slow.MadeBy, os.getpid())

    def testAResultNotPutInIsNotBuiltOn(self):
        """A worker's recompute made and then dropped leaves its copy where
        the result would have brought the document: what the next recompute
        makes the same there is not written again, and would not come back.
        Its worker is let go, and the next is made on a copy of the document
        as it is (docs/WorkerProcess.md sec 75)"""
        slow = self.counted("Slow", Input=2, Sleep=0.3)
        tail = self.counted("Tail")
        tail.setExpression("Input", "Slow.Result")
        self.doc.recompute()
        slow.Input = 3
        self.byWorker()
        self.assertEqual((slow.Result, tail.Result), (6, 12))
        slow.Input = 7
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while self.pool.info()["Done"] < 2 and time.time() < deadline:
            self.pool.wait(0.02)
        self.assertEqual(self.pool.info()["Done"], 2, self.pool.info())
        pids = self.pool.info()["Pids"]
        self.pool.cancelRecompute("the test's")
        self.assertEqual(self.pool.info()["Spoiled"], 1, self.pool.info())
        self.assertEqual(slow.Result, 6)
        self.byWorker()
        self.assertEqual((slow.Result, tail.Result), (14, 28))
        self.assertEqual(self.touched(), [])
        self.assertNotIn(slow.MadeBy, pids + [os.getpid()])

    def testAResultOfAnotherBuildIsRefused(self):
        """A worker's result in the format before -- a worker of another
        build, put there by the test's Workers/PutInFault "<older format>"
        -- is refused with both formats said, never read as this build's:
        Failed, nothing put in, the edited object left touched for the
        client to recompute here (docs/WorkerProcess.md sec 101)"""
        first = self.counted("First", Input=2)
        second = self.counted("Second")
        second.setExpression("Input", "First.Result")
        self.doc.recompute()
        self.assertEqual(second.Result, 8)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetString("PutInFault", "<older format>")
        self.addCleanup(group.RemString, "PutInFault")
        before = self.pool.recomputeInfo()
        first.Input = 3
        info = self.byWorker()
        self.assertEqual(info["Failed"], before["Failed"] + 1, info)
        self.assertEqual(info["Applied"], before["Applied"], info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(
            info["Reason"],
            "a worker's recompute not put in: made by a worker of another build: its "
            "result is FCWRCP04, this build reads FCWRCP05", info)
        self.assertEqual((first.Result, second.Result), (4, 8))
        self.assertIn("First", self.touched())
        # the client recomputes here
        group.RemString("PutInFault")
        self.doc.recompute()
        self.assertEqual((first.Result, second.Result), (6, 12))
        self.assertEqual(self.touched(), [])

    def testAPutInThatThrowsIsAFailure(self):
        """A put-in that throws, not the user's abort: a std::exception out
        of the recompute's own code between two objects (a bad_alloc, a
        JSON error), put there by the test's Workers/PutInFault. Counted
        Failed with what it threw, not put in; the worker's copy, ahead of
        the document, let go; the object it stopped at left touched, for
        the client to recompute here; the next made by another worker
        (docs/WorkerProcess.md secs 77, 81)"""
        first = self.counted("First", Input=2)
        second = self.counted("Second")
        second.setExpression("Input", "First.Result")
        third = self.counted("Third")
        third.setExpression("Input", "Second.Result")
        self.doc.recompute()
        self.assertEqual(third.Result, 16)
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetString("PutInFault", "Second")
        self.addCleanup(group.RemString, "PutInFault")
        before = self.pool.recomputeInfo()
        first.Input = 3
        info = self.byWorker()
        self.assertEqual(info["Failed"], before["Failed"] + 1, info)
        self.assertEqual(info["Cancelled"], before["Cancelled"], info)
        self.assertTrue(info["Reason"].startswith("putting it in threw"), info)
        self.assertIn("PutInFault", info["Reason"])
        self.assertEqual(info["Applied"], before["Applied"], info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(self.pool.info()["Spoiled"], 1, self.pool.info())
        # stopped after Second: it is left touched, and Third, not come
        # to, as it was -- untouched, as an edit leaves what reads the
        # object edited, and made by the next recompute through Second
        self.assertEqual(self.touched(), ["Second"])
        self.assertEqual(third.Result, 16)
        pids = self.pool.info()["Pids"]
        # the client recomputes here
        group.RemString("PutInFault")
        self.doc.recompute()
        self.assertEqual((first.Result, second.Result, third.Result), (6, 12, 24))
        self.assertEqual(self.touched(), [])
        # and the next is a worker's again, not the one let go
        first.Input = 4
        info = self.byWorker()
        self.assertEqual(info["Applied"], before["Applied"] + 1, info)
        self.assertEqual((first.Result, second.Result, third.Result), (8, 16, 32))
        self.assertEqual(self.touched(), [])
        self.assertNotIn(third.MadeBy, pids + [os.getpid()])

    def testADocumentThatSkipsRecomputesIsHandedOverOnlyForced(self):
        """A document that skips recomputes: not handed over unless forced,
        as its own recompute() makes nothing unless forced; forced, the
        worker's result is put in (docs/WorkerProcess.md sec 74)"""
        one = self.counted("One", Input=3)
        self.doc.RecomputesFrozen = True
        self.assertFalse(self.pool.recompute())
        self.assertEqual(self.pool.recomputeInfo()["Reason"], "the document skips recomputes")
        self.assertEqual(one.Result, 0)
        self.assertTrue(self.pool.recompute(None, True), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120), self.pool.recomputeInfo())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(one.Result, 6)
        self.assertNotEqual(one.MadeBy, os.getpid())
        self.assertEqual(self.touched(), [])

    @staticmethod
    def systemCrashReports():
        """The system's crash reports of this build's processes: macOS's, and
        Windows Error Reporting's reports and dumps (sec 41)"""
        import glob
        import sys

        if sys.platform == "win32":
            found = set()
            for root in (os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramData", "")):
                if not root:
                    continue
                for where in (
                    "Microsoft/Windows/WER/ReportArchive",
                    "Microsoft/Windows/WER/ReportQueue",
                ):
                    found.update(glob.glob(os.path.join(root, where, "*Thundereal*")))
            found.update(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""),
                                                "CrashDumps", "Thundereal*")))
            return found
        if sys.platform != "darwin":
            return set()
        return set(glob.glob(os.path.expanduser("~/Library/Logs/DiagnosticReports/Thundereal*")))

    def testACrashSaysWhatWasOnItsStack(self):
        """A worker that crashes says what was on its stack -- the signal, the
        frames of the thread that crashed, Python's traceback -- which the
        result has and the crash log keeps, then with the frames' lines; no
        system crash report is made of it (docs/WorkerProcess.md sec 35)"""
        import shutil
        import sys

        reports = self.systemCrashReports()
        self.assertTrue(self.pool.start())
        job = self.pool.submit("test.fault", {}, module=MODULE)
        self.assertGreater(job, 0, self.pool.info()["Reason"])
        self.assertTrue(self.pool.wait(120), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Failed", result)
        self.assertTrue(result["Died"], result)
        if sys.platform == "win32":
            # Told by the exception's code, as Windows tells it (sec 41)
            self.assertEqual(result["How"], "crashed (0xc0000005)", result)
        else:
            self.assertRegex(result["How"], r"^crashed \(signal (11|10): ", result)
        stack = result["Stack"]
        self.assertIn("at address 0x0", stack)
        # Python's traceback, and the native frames from the fault down. On
        # Windows the worker names a frame only by an export near it, and
        # FreeCADApp.dll exports few: its frames are named from the PDB, in
        # the lines' entry below (sec 41)
        self.assertIn("in _fault", stack)
        if sys.platform == "win32":
            self.assertIn("(FreeCADApp.dll +0x", stack)
        else:
            self.assertIn("App::WorkerPool::serve()", stack)
        log = result["CrashLog"]
        self.assertTrue(log and os.path.exists(log), result)
        self.assertIn(log, result["Error"])
        title = "crashed making job %d (test.fault)" % job
        with open(log, errors="replace") as f:
            self.assertIn(title, f.read())
        if sys.platform == "darwin":
            tool = any(os.path.exists(p) for p in (
                "/Library/Developer/CommandLineTools/usr/bin/atos",
                "/Applications/Xcode.app/Contents/Developer/usr/bin/atos"))
        elif sys.platform == "win32":
            # dbghelp, with the PDBs of a build that has them
            tool = os.path.exists(os.path.join(App.getHomePath(), "bin", "FreeCADApp.pdb"))
        else:
            tool = shutil.which("addr2line") is not None
        if tool:
            def lines():
                with open(log, errors="replace") as f:
                    text = f.read()
                at = text.find(title + ", the frames with their lines")
                return (at >= 0 and "WorkerPool.cpp:" in text[at:]
                        and "App::WorkerPool::serve" in text[at:])
            end = time.time() + 60
            while not lines() and time.time() < end:
                time.sleep(0.2)
            self.assertTrue(lines(), log)
        time.sleep(2)  # the system's reports are written after the process goes
        self.assertEqual(self.systemCrashReports(), reports)

    def testAChangeToWhatItReadsHasItTriedAgainByAWorker(self):
        """A change to the crashed object, or to what it reads, lifts the
        refusal; it is then tried in a worker first (sec 34)"""
        before, crash, after = self.crashingChain()
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        self.doc.recompute()
        # A change that reaches nothing of it does not lift it
        other = self.counted("Other", Input=1)
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        # What it reads changed: tried again -- and made, the crash fixed
        crash.Crash = False
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        self.assertTrue(crash.isValid())
        before.Input = 3
        info = self.byWorker()
        self.assertGreaterEqual(info["Applied"], 1, info)
        self.assertEqual(crash.Result, 12)
        self.assertNotEqual(crash.MadeBy, os.getpid())
        self.assertEqual(after.Result, 24)
        self.assertNotIn("crashed here", _executions)
        self.assertEqual(other.Result, 2)

    def testWhatCrashedIsTrustedAgainAfterCleanRuns(self):
        """An object that crashed a worker and was tried again is handed to a
        worker at each recompute reaching it -- until a worker has made it
        Workers/RiskyClearAfter times, 3 by default, with no crash: then it is
        made here as any other object (docs/WorkerProcess.md sec 56)"""
        before, crash, after = self.crashingChain()
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        crash.Crash = False
        handed = self.pool.recomputeInfo()["HandedOver"]
        for k in range(3):
            self.assertEqual(self.pool.recomputeInfo()["Risky"], ["Crash"], k)
            before.Input = 10 + k
            self.doc.recompute()
            info = self.pool.recomputeInfo()
            self.assertEqual(info["HandedOver"], handed + k + 1, info)
            self.assertNotEqual(crash.MadeBy, os.getpid())
        self.assertEqual(self.pool.recomputeInfo()["Risky"], [])
        before.Input = 20
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed + 3)
        self.assertEqual(crash.MadeBy, os.getpid())
        self.assertEqual(crash.Result, 80)
        self.assertNotIn("crashed here", _executions)

    def testAScriptsRecomputeOfWhatCrashedIsAWorkersFirst(self):
        """A recompute a script asks of this process, reaching an object that
        crashed a worker and was changed since, is made by a worker first:
        a crash again costs a worker, not this process; fixed, it is made
        there, and what is left here (docs/WorkerProcess.md sec 37)"""
        before, crash, after = self.crashingChain()
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        handed = self.pool.recomputeInfo()["HandedOver"]
        # Still refused: not handed over, nothing runs it
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed)
        # Changed, not fixed: the script's recompute goes to a worker, which
        # dies in it once -- not tried on a second worker: it crashed one
        # before, and this process waits (sec 37) -- and it is refused again
        crash.Sleep = 0.01
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        failed = self.pool.info()["Failed"]
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertEqual(info["Crashed"], ["Crash"], info)
        self.assertEqual(self.pool.info()["Failed"], failed + 1, self.pool.info())
        self.assertIn("crashed a worker process", crash.getStatusString())
        self.assertNotIn("twice", crash.getStatusString())
        self.assertNotIn("crashed here", _executions)
        self.assertIn("Invalid", crash.State)
        self.assertEqual(before.Result, 4)
        # Fixed: made by a worker, and what reads it with it
        crash.Crash = False
        before.Input = 3
        self.doc.recompute()
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 2, info)
        self.assertEqual(crash.Result, 12)
        self.assertNotEqual(crash.MadeBy, os.getpid())
        self.assertEqual(after.Result, 24)
        self.assertNotIn("crashed here", _executions)
        self.assertEqual(self.touched(), [])
        # Off: made here, as before
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("HandOverRisky", False)
        self.addCleanup(group.RemBool, "HandOverRisky")
        before.Input = 4
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed + 2)
        self.assertEqual(crash.MadeBy, os.getpid())

    def testOneObjectsRecomputeOfWhatCrashedIsAWorkersFirst(self):
        """The recompute of one object -- a task dialog's preview, a script's
        obj.recompute() -- of one that crashed a worker and was changed since
        is made by a worker first too; one still refused is not run anywhere
        (docs/WorkerProcess.md sec 37)"""
        before, crash, after = self.crashingChain()
        self.byWorker()
        handed = self.pool.recomputeInfo()["HandedOver"]
        self.assertFalse(crash.recompute())
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed)
        self.assertNotIn("crashed here", _executions)
        # Changed, not fixed: a worker dies in it, once, it is refused again
        crash.Sleep = 0.01
        failed = self.pool.info()["Failed"]
        self.assertFalse(crash.recompute())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertEqual(info["Crashed"], ["Crash"], info)
        self.assertEqual(self.pool.info()["Failed"], failed + 1, self.pool.info())
        self.assertNotIn("twice", crash.getStatusString())
        self.assertNotIn("crashed here", _executions)
        # Fixed: made by a worker
        crash.Crash = False
        self.assertTrue(crash.recompute())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 2, info)
        self.assertEqual(crash.Result, 8)
        self.assertNotEqual(crash.MadeBy, os.getpid())
        self.assertNotIn("crashed here", _executions)
        # Off: made here
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetBool("HandOverRisky", False)
        self.addCleanup(group.RemBool, "HandOverRisky")
        crash.Sleep = 0.02
        self.assertTrue(crash.recompute())
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed + 2)
        self.assertEqual(crash.MadeBy, os.getpid())

    def testAHandedOverRecomputeThatHangsEndsInItsBound(self):
        """A recompute handed to a worker for what crashed one before is
        waited for by this process's thread, which a hang in the worker held
        for ever. It is waited for so long only: ReadySeconds and the job's
        time, four times what it reaches took when last made, at least 60 s.
        Past that the job is ended, the object left in an error that says it
        took longer than expected in a worker, not run here, and that is
        said once (docs/WorkerProcess.md sec 37)"""
        before, crash, after = self.crashingChain()
        self.byWorker()
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], ["Crash"])
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetFloat("ReadySeconds", 20.0)
        self.addCleanup(group.RemFloat, "ReadySeconds")
        heard = []

        # Its warning, said once; the document's own "in error" line for an
        # invalid object comes with every recompute of it, as for any other
        def observer(notifier, message, level):
            if level == "Warning" and "took longer than expected" in message:
                heard.append((level, message))

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)
        # Changed: no crash now, but it does not end (in a worker; here it
        # would raise). The bound: 20 s + 60 s, nothing of it timed
        crash.Crash = False
        crash.Sleep = 200.0
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        handed = self.pool.recomputeInfo()["HandedOver"]
        began = time.time()
        self.doc.recompute()
        waited = time.time() - began
        info = self.pool.recomputeInfo()
        self.assertEqual(info["HandedOver"], handed + 1, info)
        self.assertLess(waited, 120, "the recompute took %.0f s" % waited)
        self.assertGreaterEqual(waited, 75, "the recompute took %.0f s" % waited)
        self.assertEqual(info["Crashed"], ["Crash"], info)
        self.assertIn("Invalid", crash.State)
        self.assertIn("took longer than expected", crash.getStatusString())
        self.assertNotIn("crashed here", _executions)
        self.assertNotEqual(crash.MadeBy, os.getpid())
        # Again: refused, not handed over, not said again
        self.doc.recompute()
        self.assertEqual(self.pool.recomputeInfo()["HandedOver"], handed + 1)
        self.assertEqual(len(heard), 1, heard)

    def testACrashAgainAfterAChangeIsRefusedAgain(self):
        """Tried again on a change that does not fix it: it crashes the
        worker again, and is refused here again"""
        before, crash, after = self.crashingChain()
        self.byWorker()
        before.Input = 5
        self.assertEqual(self.pool.recomputeInfo()["Crashed"], [])
        info = self.byWorker()
        self.assertEqual(info["Crashed"], ["Crash"], info)
        self.doc.recompute()
        self.assertNotIn("crashed here", _executions)
        self.assertEqual(before.Result, 10)

    def testADeathThatDoesNotComeAgainRefusesNothing(self):
        """A worker ended from outside in an object's execute() -- for want of
        memory, say -- and the job made the second time: nothing is refused,
        it was not the object's"""
        before = self.counted("Before", Input=2, Sleep=3.0)
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        # Killed while it sleeps in Before's execute(): that is in an object.
        # Wait for it to be in it, then take the worker down from outside
        deadline = time.time() + 30
        while self.pool.info()["Busy"] == 0 and time.time() < deadline:
            self.pool.poll(50)
        time.sleep(0.5)
        for pid in self.pool.info()["Pids"]:
            os.kill(pid, 9)
        self.pool.waitRecompute(60)
        info = self.pool.recomputeInfo()
        # Retried once, made the second time
        self.assertEqual(info["Crashed"], [], info)
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(before.Result, 4)

    def testAWorkersValueIsToldOnce(self):
        """A value a worker's recompute puts in is told to its owner, and so
        to every view of it, once -- as a recompute here tells it (register
        412: the put-in told each one twice)"""
        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()

        class Counter:
            n = 0

            def slotChangedObject(self, obj, prop):
                if obj.Name == "Box" and prop == "Shape":
                    Counter.n += 1

        counter = Counter()
        App.addDocumentObserver(counter)
        self.addCleanup(App.removeDocumentObserver, counter)
        # counted from the recompute on: the edit itself says Shape too
        box.Height = 12
        Counter.n = 0
        self.doc.recompute()
        self.assertEqual(Counter.n, 1)  # here
        box.Height = 14
        Counter.n = 0
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual(box.Shape.BoundBox.ZLength, 14)
        self.assertEqual(Counter.n, 1)

    # -- what execute() leaves beside the design (Prop_WorkerResult, sec 114)

    def keptBeside(self, value=2):
        """An object whose execute() writes Result (Input times two, a saved
        output) and Solved (Input times three, a worker result), made here"""
        obj = self.doc.addObject("App::FeatureTestWorkerResult", "Kept")
        obj.Input = value
        self.doc.recompute()
        self.assertEqual((obj.Result, obj.Solved), (value * 2, value * 3))
        return obj

    def testAWorkerResultComesBackWithTheRecompute(self):
        """A value execute() leaves beside the design comes back with a
        worker's recompute, as the outputs it saves do"""
        obj = self.keptBeside()
        obj.Input = 5
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertEqual((obj.Result, obj.Solved), (10, 15))

    def testWhatExecuteShowsAndNoSaveWritesComesBack(self):
        """A value execute() writes that a file leaves out (Prop_Transient, by
        its attribute or its status) is the worker's, as it would be this
        process's; a cache (Prop_NoPersist) is not sent; and one that
        execute() adds itself stands in nobody's way (sec 124)"""
        obj = self.doc.addObject("App::FeaturePython", "Showing")
        _Showing(obj)
        self.doc.recompute()
        self.assertEqual((obj.Made, obj.Shown, obj.Marked), (1, 1, 1))
        for value in (2, 3):
            obj.Input = value
            info = self.byWorker()
            self.assertEqual(info["ExecutedHere"], 0, info)
            self.assertEqual((obj.Made, obj.Shown, obj.Marked), (value, value, value))
            self.assertEqual(obj.Cache, 1)

    def testTheEdgesAChamferFailedAtComeBack(self):
        """One edge of two left out for its size: which, and its faces as last
        made, are what a recompute here says (sec 124)"""
        try:
            import PartDesign  # noqa: F401
        except ImportError:
            self.skipTest("no PartDesign")
        body = self.doc.addObject("PartDesign::Body", "Body")
        box = body.newObject("PartDesign::AdditiveBox", "Box")
        box.Length = box.Width = 10
        box.Height = 2
        self.doc.recompute()
        chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
        edges = [i + 1 for i, e in enumerate(box.Shape.Edges)
                 if abs(e.Length - 2) < 1e-9 or all(abs(v.Z - 2) < 1e-9 for v in e.Vertexes)
                 and all(abs(v.X) < 1e-9 for v in e.Vertexes)]
        chamfer.Base = (box, ["Edge%d" % i for i in edges])
        chamfer.Size = 0.5
        self.doc.recompute()
        self.assertEqual(list(chamfer.FailedEdges), [])
        said = {}
        for size in (3, 0.5, 4):
            chamfer.Size = size
            self.byWorker()
            by_worker = (list(chamfer.FailedEdges), len(chamfer.FailedShape.Faces)
                         if not chamfer.FailedShape.isNull() else 0, "Invalid" in chamfer.State)
            chamfer.touch()
            self.doc.recompute()
            said[size] = (list(chamfer.FailedEdges), len(chamfer.FailedShape.Faces)
                          if not chamfer.FailedShape.isNull() else 0, "Invalid" in chamfer.State)
            self.assertEqual(by_worker, said[size], size)
        self.assertTrue(said[3][0] and said[4][0], said)
        self.assertEqual(said[0.5], ([], 0, False))

    def testABooleansToolsComeBack(self):
        """What the preview of a boolean shows (ToolShape) is the tools as
        they are now (sec 124)"""
        try:
            import PartDesign  # noqa: F401
        except ImportError:
            self.skipTest("no PartDesign")
        bodies = []
        for name in ("Body", "Tool"):
            body = self.doc.addObject("PartDesign::Body", name)
            box = body.newObject("PartDesign::AdditiveBox", name + "Box")
            box.Length = box.Width = box.Height = 10 if name == "Body" else 6
            bodies.append(body)
        boolean = bodies[0].newObject("PartDesign::Boolean", "Boolean")
        boolean.setObjects([bodies[1]])
        boolean.Type = 1
        self.doc.recompute()
        self.assertAlmostEqual(boolean.ToolShape.Volume, 216)
        self.doc.ToolBox.Length = 5
        self.byWorker()
        self.assertAlmostEqual(boolean.ToolShape.Volume, 180)

    def testAnArrayOfLinksHasItsNewShape(self):
        """Draft's array by links: its Shape is not saved, and is its base's
        as it is now (sec 124)"""
        try:
            import Draft
        except ImportError:
            self.skipTest("no Draft")
        box = self.doc.addObject("Part::Box", "Box")
        array = Draft.make_ortho_array(box, v_x=App.Vector(20, 0, 0), v_y=App.Vector(0, 20, 0),
                                       v_z=App.Vector(0, 0, 20), n_x=3, n_y=1, n_z=1,
                                       use_link=True)
        self.doc.recompute()
        self.assertIn("Transient", array.getPropertyStatus("Shape"))
        self.assertAlmostEqual(array.Shape.Volume, 3000)
        # Read here later on, by a feature the worker did not make: saved
        tool = self.doc.addObject("Part::Box", "Tool")
        tool.Length = tool.Width = tool.Height = 1
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = array, tool
        self.doc.recompute()
        self.assertAlmostEqual(cut.Shape.Volume, 2999)
        box.Length = 5
        self.byWorker()
        self.assertAlmostEqual(array.Shape.Volume, 1500)
        self.assertAlmostEqual(cut.Shape.Volume, 1499)
        tool.Length = 2
        self.doc.recompute()
        self.assertAlmostEqual(cut.Shape.Volume, 1498)
        # And by what Part exports: File, Export for BREP and IGES
        import Part

        folder = _temp.mkdtemp(prefix="fc-array-")
        for ext in ("step", "brep", "iges"):
            path = os.path.join(folder, "array." + ext)
            Part.export([array], path)
            back = Part.Shape()
            back.read(path)
            self.assertAlmostEqual(back.BoundBox.XMax, 45, places=4, msg=ext)

    def asking(self, name, following=""):
        obj = self.doc.addObject("App::FeaturePython", name)
        _Asking(obj)
        obj.Next = following
        return obj

    def testWhatAPutInLeavesDueIsMadeAfterItOnce(self):
        """First asks for Second, which depends on nothing of it: both are made
        of one recompute handed over. Two that ask for each other are not made
        for ever: once more, and what is due then is marked (sec 125)"""
        first, second = self.asking("First", "Second"), self.asking("Second")
        self.doc.recompute()
        self.assertEqual(self.touched(), [])
        was = (first.Count, second.Count)
        before = self.pool.recomputeInfo()["Applied"]
        first.Input = 1
        info = self.byWorker()
        self.assertEqual(info["Applied"], before + 2, info)
        self.assertEqual((first.Count, second.Count), (was[0] + 1, was[1] + 1))
        self.assertEqual(self.touched(), [])
        second.Next = "First"
        before = info["Applied"]
        info = self.byWorker()
        self.assertEqual(info["Applied"], before + 2, info)
        self.assertEqual(self.touched(), ["Second"])
        self.assertFalse(self.pool.recomputing())
        time.sleep(0.3)
        self.pool.poll(50)
        self.assertEqual(self.pool.recomputeInfo()["Applied"], before + 2)

    def testWhatIsMadeAfterAPutInGoesWhereAnyResultGoes(self):
        """The user goes on with a step of their own while what the put-in
        left due is with the worker: it comes into that step, as any worker's
        result that comes then. Undone, what it made is as before and marked,
        so that a recompute makes it (sec 125)"""
        self.doc.UndoMode = 1
        first, second = self.asking("First", "Second"), self.asking("Second")
        note = self.doc.addObject("App::FeaturePython", "Note")
        note.addProperty("App::PropertyInteger", "Input")
        self.doc.recompute()
        self.doc.clearUndos()
        self.doc.openTransaction("Change")
        first.Input = 1
        self.doc.commitTransaction()
        counts = (first.Count, second.Count)
        before = self.pool.recomputeInfo()["Applied"]
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 60
        while self.pool.recomputeInfo()["Applied"] == before and time.time() < deadline:
            self.pool.waitRecompute(0.01)
        self.assertEqual(self.pool.recomputeInfo()["Applied"], before + 1)
        self.assertTrue(self.pool.recomputing())
        self.doc.openTransaction("Mine")
        note.Input = 7
        self.assertTrue(self.pool.waitRecompute(120))
        self.doc.commitTransaction()
        made = (first.Count, second.Count)
        self.assertEqual(made, (counts[0] + 1, counts[1] + 1))
        self.assertEqual(self.doc.UndoNames, ["Mine", "Change"])
        self.assertEqual(self.touched(), ["Note"])
        self.doc.undo()
        self.assertEqual((note.Input, first.Input), (0, 1))
        self.assertEqual((first.Count, second.Count), (made[0], counts[1]))
        self.assertIn("Second", self.touched())
        self.doc.recompute()
        self.assertEqual((first.Count, second.Count), made)
        self.doc.undo()
        self.assertEqual((first.Input, first.Count), (0, counts[0]))

    def testAWorkerResultComesBackFromARetriedJob(self):
        """A worker ended from outside during the job, the job made the
        second time: the value comes back from that one"""
        before = self.counted("Before", Input=2, Sleep=3.0)
        obj = self.keptBeside()
        obj.setExpression("Input", "Before.Result")
        self.doc.recompute()
        self.assertEqual(obj.Solved, 12)
        before.Input = 3
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        deadline = time.time() + 30
        while self.pool.info()["Busy"] == 0 and time.time() < deadline:
            self.pool.poll(50)
        time.sleep(0.5)
        for pid in self.pool.info()["Pids"]:
            os.kill(pid, 9)
        self.pool.waitRecompute(60)
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Crashed"], [], info)
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual((obj.Result, obj.Solved), (12, 18))

    def savedXml(self):
        import zipfile

        path = os.path.join(_temp.mkdtemp(prefix="fc-workerresult-"), "kept.TStd")
        self.doc.saveAs(path)
        with zipfile.ZipFile(path) as z:
            return path, z.read("Document.xml").decode("utf-8")

    def testAWorkerResultIsNeverInAFile(self):
        """Saved: the object's Result is in the file, Solved is not -- no
        element, not even its name"""
        self.keptBeside()
        path, xml = self.savedXml()
        self.assertIn('name="Result"', xml)
        self.assertNotIn('name="Solved"', xml)

    def testAWorkerResultInAFileIsNotRead(self):
        """A file that has an element by its name -- an older build's, or
        another program's -- opens with it unread, and without a word"""
        import zipfile

        # deflate, which zipfile reads and writes (zstd it does not)
        params = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        if "BlobCompression" in params.GetInts():
            self.addCleanup(params.SetInt, "BlobCompression", params.GetInt("BlobCompression"))
        else:
            self.addCleanup(params.RemInt, "BlobCompression")
        params.SetInt("BlobCompression", 1)
        mine = App.newDocument("WorkerResultFile")
        try:
            obj = mine.addObject("App::FeatureTestWorkerResult", "Kept")
            obj.Input = 2
            mine.recompute()
            path = os.path.join(_temp.mkdtemp(prefix="fc-workerresult-"), "kept.TStd")
            mine.saveAs(path)
        finally:
            App.closeDocument(mine.Name)
        with zipfile.ZipFile(path) as z:
            xml = z.read("Document.xml").decode("utf-8")
        start = xml.index('<Object name="Kept"')
        props = xml.index("<Properties Count=", start)
        end = xml.index(">", props)
        head = xml[props:end]
        count = int(head.split('Count="')[1].split('"')[0])
        element = ('<Property name="Solved" type="App::PropertyInteger" status="0">'
                   '<Integer value="99"/></Property>')
        xml = (xml[:props] + head.replace('Count="%d"' % count, 'Count="%d"' % (count + 1))
               + ">" + element + xml[end + 1:])
        foreign = path.replace("kept.TStd", "foreign.TStd")
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(foreign, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "Document.xml":
                    data = xml.encode("utf-8")
                dst.writestr(item, data)
        heard = []

        def observer(notifier, message, level):
            if level in ("Warning", "Error") and "Solved" in message:
                heard.append(message)

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)
        other = App.openDocument(foreign)
        try:
            kept = other.getObject("Kept")
            self.assertEqual(kept.Result, 4)
            self.assertEqual(kept.Solved, 0)
            self.assertEqual(heard, [])
        finally:
            App.closeDocument(other.Name)

    def testAWorkerResultMakesNoUndoStep(self):
        """Put in by a worker's recompute: no undo step of its own, nothing
        left open"""
        self.doc.UndoMode = 1
        obj = self.keptBeside()
        self.doc.openTransaction("Edit")
        obj.Input = 4
        self.doc.commitTransaction()
        names = self.doc.UndoNames
        self.byWorker()
        self.assertEqual(obj.Solved, 12)
        self.assertEqual(self.doc.UndoNames, names)
        self.assertFalse(self.doc.HasPendingTransaction)

    def testAFailureTheWorkerSawIsSaidOnce(self):
        """The worker's "Failed to recompute" is not said here: the put-in
        says it, as a recompute here does (docs/WorkerProcess.md sec 27)"""
        feature = self.doc.addObject("App::FeatureTest", "Failing")
        self.doc.recompute()
        feature.ExceptionType = 2
        heard = []

        def observer(notifier, message, level):
            if level == "Error" and "Failed to recompute" in message:
                heard.append((notifier, message))

        App.Console.AttachObserver(observer)
        self.addCleanup(App.Console.DetachObserver, observer)
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(len(heard), 1, heard)
        self.assertNotIn("worker", heard[0][0])

    def testAMutatedBinderLeavesTheTableWhole(self):
        """A binder that copies what it binds (BindCopyOnChange 2) exports
        it, and an export numbers the string tables afresh: the document's
        came out new, index 0, its strings to go with the value. The worker
        captured the cut after that, and the put-in read the strings it
        carried -- those marked in the worker -- into this document's table,
        which its restore clears first: scanner.TStd's table went from
        51,683 strings to 34, and every name spelled ids it did not hold
        (docs/StringTableContentIds.md sec 14)"""
        import re

        import Part  # noqa: F401

        box = self.doc.addObject("Part::Box", "Box")
        tool = self.doc.addObject("Part::Cylinder", "Tool")
        tool.Radius = 2
        tool.Height = 30
        tool.Placement.Base = App.Vector(5, 5, -5)
        cut = self.doc.addObject("Part::Cut", "Cut")
        cut.Base = box
        cut.Tool = tool
        binder = self.doc.addObject("Part::SubShapeBinder", "Binder")
        binder.Support = [(cut, "")]
        binder.BindCopyOnChange = 2
        self.doc.recompute()
        size = self.doc.Hasher.Size
        box.Length = 14
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertTrue(info["ById"], info)
        self.assertGreaterEqual(self.doc.Hasher.Size, size)
        for obj in (cut, binder):
            spelled = {int(x, 16) for k in obj.Shape.ElementMap for x in re.findall(r"#([0-9a-f]+)", k)}
            self.assertTrue(spelled, obj.Name)
            missing = [s for s in spelled if not self.doc.Hasher.getIDBySpelling(s)]
            self.assertEqual(missing, [], obj.Name)

    def held(self):
        """A recompute by a worker whose result came and is not put in: with
        no event loop the put-in, a timer's, waits for one"""
        counted = self.counted("Slow", Sleep=0.2)
        self.doc.recompute()
        counted.Input = 3
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        end = time.time() + 120
        while self.pool.recomputeProgress()["Results"] < 1 and time.time() < end:
            self.pool.poll(20)
        self.assertEqual(self.pool.recomputeProgress()["Results"], 1, self.pool.recomputeProgress())
        self.assertEqual(self.pool.recomputeInfo()["Cancelled"], 0)
        return counted

    def testAHeldResultDroppedNamesTheWrite(self):
        """A result held and dropped names what changed: a value written
        (docs/WorkerProcess.md sec 109)"""
        counted = self.held()
        counted.Input = 4
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Cancelled"], 1, info)
        self.assertEqual(info["Reason"], "the design changed: Slow.Input written")

    def testAHeldResultDroppedNamesAnObjectAddedOrDeleted(self):
        """... an object added; another time, one deleted"""
        self.held()
        self.doc.addObject("App::FeaturePython", "Added")
        info = self.pool.recomputeInfo()
        self.assertEqual(
            (info["Cancelled"], info["Reason"]), (1, "the design changed: Added added"), info
        )
        self.assertTrue(self.pool.waitRecompute(0))
        self.doc.recompute()
        self.doc.getObject("Slow").Input = 5
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        end = time.time() + 120
        while self.pool.recomputeProgress()["Results"] < 1 and time.time() < end:
            self.pool.poll(20)
        self.doc.removeObject("Added")
        info = self.pool.recomputeInfo()
        self.assertEqual(
            (info["Cancelled"], info["Reason"]), (2, "the design changed: Added deleted"), info
        )

    def testAnEditDropsIt(self):
        counted = self.counted("Slow", Sleep=1.5)
        self.doc.recompute()
        ran = _executions["Slow"]
        counted.Input = 3
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        counted.Input = 4  # what the job reads
        info = self.pool.recomputeInfo()
        self.assertFalse(info["Running"], info)
        self.assertEqual(info["Cancelled"], 1, info)
        self.assertIn("the design changed", info["Reason"])
        self.assertTrue(self.pool.waitRecompute(0))
        self.assertEqual(self.touched(), ["Slow"])
        self.doc.recompute()
        self.assertEqual(_executions["Slow"], ran + 1)
        self.assertEqual(counted.Result, 8)
        self.assertEqual(self.pool.recomputeInfo()["Applied"], 0)

    def testARecomputeHereTakesTheWorkers(self):
        counted = self.counted("Taken", Sleep=1.0)
        self.doc.recompute()
        ran = _executions["Taken"]
        counted.Input = 5
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        # Being made: the worker has it
        end = time.time() + 60
        while time.time() < end and self.pool.info()["Busy"] == 0:
            self.pool.poll(20)
        self.assertEqual(self.pool.info()["Busy"], 1, self.pool.info())
        self.doc.recompute()  # waits for the worker and takes its result
        self.assertEqual(_executions["Taken"], ran)
        self.assertEqual(counted.Result, 10)
        self.assertNotEqual(counted.MadeBy, os.getpid())
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Borrowed"], 1, info)
        self.assertEqual(info["Supplied"], 1, info)
        self.assertFalse(info["Running"], info)
        self.assertEqual(self.touched(), [])
        self.pool.waitRecompute(5)
        self.assertEqual(self.pool.recomputeInfo()["Applied"], 0)

    def testAWorkerDecidesPermissionsAsHere(self):
        """An expression's permissions are decided in the worker as here
        (docs/WorkerProcess.md sec 23): a session grant here, which no
        grants.json holds, lets the worker make it; once taken back, the
        worker refuses, the object is left to be made here, and here the
        user is asked."""
        security = App.ExpressionSecurity
        counted = self.counted("Asker")
        # An app.query call both engines answer alike: the native one, and
        # the sandbox's image where a runtime is installed. A worker's copy
        # has the document's name
        counted.setExpression("Input", "_app.getDocument(<<%s>>).Name.__len__()" % self.doc.Name)
        principal = security.principalOf(self.doc.Name)
        self.addCleanup(security.revoke, principal, "app.query", "*")
        self.addCleanup(security.clearPending, principal, "app.query", "*")
        # An answer the profile keeps for this principal -- every new empty
        # document has the same one -- goes first: the test grants its own
        security.revoke(principal, "app.query", "*")
        security.grant(principal, "app.query", "*", True, "session")
        self.doc.recompute()
        expected = 2 * len(self.doc.Name)
        self.assertEqual(counted.Result, expected)

        # A write the expression overrides: evaluated again there (a touch
        # alone evaluates no expression)
        counted.Input = 0
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotEqual(counted.MadeBy, os.getpid())
        self.assertEqual(counted.Result, expected)
        self.assertEqual(self.touched(), [])

        security.revoke(principal, "app.query", "*")
        counted.Input = 0
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120))
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Unfit"], 1, info)
        self.assertIn("permission", info["Reason"])
        self.assertEqual(self.touched(), ["Asker"])
        self.assertEqual([p for p in security.pending() if p["principal"] == principal], [])
        self.doc.recompute()  # here: refused, and asked
        self.assertIn("Invalid", counted.State)
        self.assertEqual(
            [p["permission"] for p in security.pending() if p["principal"] == principal],
            ["app.query"],
        )

    def testOneThatMakesAnObjectIsUnfit(self):
        counted = self.counted("Maker")
        self.doc.recompute()
        counted.MakeOne = True
        self.assertTrue(self.pool.recompute(), self.pool.recomputeInfo()["Reason"])
        self.assertTrue(self.pool.waitRecompute(120))
        info = self.pool.recomputeInfo()
        self.assertEqual(info["Unfit"], 1, info)
        self.assertIn("made or removed", info["Reason"])
        self.assertEqual(self.touched(), ["Maker"])
        self.assertIsNone(self.doc.getObject("Made"))
        self.doc.recompute()  # made here
        self.assertIsNotNone(self.doc.getObject("Made"))

    def testAPropertyTheRecomputeAddsIsAddedHere(self):
        counted = self.counted("Adder")
        self.doc.recompute()
        counted.AddOne = True
        counted.Input = 2
        info = self.byWorker()
        self.assertEqual(info["Applied"], 1, info)
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertNotEqual(counted.MadeBy, os.getpid())
        self.assertIn("Added", counted.PropertiesList)
        self.assertEqual(counted.Added, 9)
        self.assertEqual(counted.getGroupOfProperty("Added"), "Extra")
        self.assertEqual(counted.getDocumentationOfProperty("Added"), "added by execute()")
        self.assertEqual(self.touched(), [])

    def testNothingToRecompute(self):
        self.counted("Idle")
        self.doc.recompute()
        self.assertFalse(self.pool.recompute())
        self.assertIn("nothing to recompute", self.pool.recomputeInfo()["Reason"])

    def quietContainer(self):
        """Part, a _Quiet, held by Box, a _Gathering: Box sees a change of
        Part's Input only through its link (register 437)"""
        part = self.doc.addObject("App::FeaturePython", "Part")
        _Quiet(part)
        part.Input = 1
        box = self.doc.addObject("App::FeaturePython", "Box")
        _Gathering(box)
        box.Items = [part]
        self.doc.recompute()
        self.assertEqual(box.Gathered, 1)
        return part, box

    def assertContainerByWorker(self, box, value, info):
        """What the worker's copy would run is what a recompute here would --
        Box among it -- and Box is the worker's, made from the change"""
        self.assertEqual(info["ExecutedHere"], 0, info)
        self.assertIn("Box", info["WouldRunHere"], (value, info["WouldRunHere"]))
        self.assertEqual(
            sorted(info["WouldRunThere"]),
            sorted(info["WouldRunHere"]),
            "Part.Input = %d: what the worker's copy would run" % value,
        )
        self.assertEqual(box.Gathered, value, "Part.Input = %d" % value)
        self.assertNotEqual(box.MadeBy, os.getpid(), value)

    def testAContainerOfAQuietChangeRunsByAWorkersFirstJob(self):
        """A worker that holds no copy yet opens the job's version whole. No
        file keeps a link's target moved since its owner last ran, so Box,
        which would run here only by its link, was written clean, restored
        clean and skipped: its value stayed (register 437). The workers'
        copy writes such an object as touched"""
        part, box = self.quietContainer()
        part.Input = 2
        self.assertContainerByWorker(box, 2, self.byWorker())

    def testAContainerOfAQuietChangeRunsByAWorkerThatWalks(self):
        """A worker that holds a copy brings it to the row of the change
        (Document::moveAlongLogQuietly). The row before it, the last put-in,
        records Box clean, and the walk took that record after the change,
        purging the link with Part's new revision taken as seen -- so Box was
        skipped and its value stayed (register 437)"""
        part, box = self.quietContainer()
        part.Input = 100
        self.byWorker()  # the worker's copy made: what follows walks
        for value in (2, 3, 4):
            part.Input = value
            self.assertContainerByWorker(box, value, self.byWorker())

    def testASaveOfAQuietChangeIsAsBefore(self):
        """The workers' copy alone writes an object that would run only by a
        link as touched: a user's save of the same state, before and after
        that copy is taken, writes its objects as a save always has -- Part
        touched, Box not"""
        import re
        import zipfile

        part, box = self.quietContainer()
        part.Input = 2
        folder = _temp.mkdtemp(prefix="fc-quietsave-")
        path = os.path.join(folder, "quiet.TStd")

        def objects():
            self.doc.saveAs(path)
            with zipfile.ZipFile(path) as z:
                xml = z.read("Document.xml").decode("utf-8")
            return re.findall(r"<Object [^>]*>", xml[: xml.index("</Objects>")])

        before = objects()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        after = objects()
        self.assertEqual(after, before)
        entry = {re.search(r'name="(\w+)"', e).group(1): e for e in before}
        self.assertIn('Touched="1"', entry["Part"])
        self.assertNotIn("Touched", entry["Box"])

def _stepData(path):
    """A STEP file's DATA section: the header names the time it was written.
    A colour to the 8 bits a document file keeps of it: one not on a 1/255
    step (the default material's 0.9) is written otherwise after a save and
    an open, here as much as in a worker's copy"""
    import re

    with open(path, encoding="latin-1") as f:
        text = f.read()
    text = text[text.index("DATA;"):]

    def colour(match):
        values = [round(float(v) * 255) for v in match.group(2).split(",")]
        return match.group(1) + ",".join(str(v) for v in values) + ")"

    text = re.sub(r"(COLOUR_RGB\('[^']*',)([^)]*)\)", colour, text)
    # A count of the writer's process, not of the file
    return re.sub(r"NEXT_ASSEMBLY_USAGE_OCCURRENCE\('\d+'", "NEXT_ASSEMBLY_USAGE_OCCURRENCE('n'", text)


def _stepGeometry(path):
    """What comes before the colours: OCCT writes those (one presentation
    per shape) in the order of a map hashed by the shapes' addresses
    (STEPCAFControl_Writer, myMapCompMDGPR), which two processes can differ
    in, here as much as in a worker"""
    text = _stepData(path)
    at = text.find("MECHANICAL_DESIGN_GEOMETRIC_PRESENTATION_REPRESENTATION")
    return text if at < 0 else text[:text.rfind("\n", 0, at)]


def _stepLooks(path):
    """The colours read back: each object's label and its faces' colours"""
    import Import

    doc = App.newDocument("WorkerExportRead")
    try:
        Import.insert(path, doc.Name)
        doc.recompute()
        looks = []
        for obj in doc.Objects:
            if obj.isDerivedFrom("Part::Feature") and obj.Shape.Faces:
                colours = [tuple(round(c * 255) for c in m.DiffuseColor[:3])
                           for m in obj.ShapeAppearance]
                looks.append((obj.Label, len(obj.Shape.Faces), tuple(colours)))
        return sorted(looks)
    finally:
        App.closeDocument(doc.Name)


class TestWorkerExport(unittest.TestCase):
    """Kind "export" (docs/WorkerProcess.md sec 24): Module.export() on the
    worker's copy, the file the same as one written here"""

    def setUp(self):
        import Import  # noqa: F401
        import Part  # noqa: F401

        self.doc = App.newDocument("WorkerExport")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        self.pool = App.workerPool(self.doc)
        self.dir = _temp.mkdtemp(prefix="fc-wexport-")

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def reopened(self):
        """The document saved and opened again here. What a worker writes is
        made from its copy, which is that: the shapes read back share
        their equal geometry, and the writer meets it in another order --
        the same model, a zero's sign moved between two directions"""
        path = os.path.join(self.dir, self.doc.Name + ".TStd")
        self.doc.saveAs(path)
        App.closeDocument(self.doc.Name)
        self.doc = App.openDocument(path)
        return self.doc

    def export(self, objs, name, settings=""):
        path = os.path.join(self.dir, name)
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        job = self.pool.submit("export", {"module": "Import", "objects": [o.Name for o in objs],
                                          "file": path, "options": None, "settings": settings},
                               tag="export", pinned=True)
        self.assertGreater(job, 0, self.pool.info()["Reason"])
        return job, path

    def testTheFileIsTheOneMadeHere(self):
        import Import

        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cyl.Placement.Base = App.Vector(30, 0, 0)
        link = self.doc.addObject("App::Link", "Link")
        link.LinkedObject = box
        link.Placement.Base = App.Vector(0, 30, 0)
        self.doc.recompute()
        box.ShapeColor = (1.0, 0.0, 0.0)
        faces = box.ShapeAppearance.copy()
        faces.setSize(6)
        look = faces[2]
        look.DiffuseColor = (0.0, 0.0, 1.0, 1.0)
        faces[2] = look
        box.ShapeAppearance = faces
        cyl.ShapeColor = (0.0, 1.0, 0.0)
        link.OverrideMaterial = True
        base = link.ShapeAppearance.Base
        base.DiffuseColor = (0.0, 1.0, 0.0, 1.0)
        link.ShapeAppearance.Base = base
        self.doc.recompute()
        objs = [box, cyl, link]
        job, there = self.export(objs, "there.step")
        self.assertTrue(self.pool.wait(180), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        self.assertEqual(result["Output"]["file"], there)
        doc = self.reopened()
        here = os.path.join(self.dir, "here.step")
        Import.export([doc.getObject(o) for o in ("Box", "Cyl", "Link")], here)
        self.assertEqual(_stepGeometry(there), _stepGeometry(here))
        looks = _stepLooks(there)
        self.assertEqual(looks, _stepLooks(here))
        self.assertIn((255, 0, 0), looks[0][2] + looks[-1][2])
        self.assertTrue(any((0, 0, 255) in look[2] for look in looks), looks)

    def testTheDesignAsItWasAskedFor(self):
        """An edit after it was asked for, a recompute and a newer copy for
        the workers: the file is the design as it was"""
        import Import

        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.doc = self.reopened()
        box = self.doc.getObject("Box")
        self.pool = App.workerPool(self.doc)
        here = os.path.join(self.dir, "here.step")
        Import.export([box], here)
        # A worker ready on the copy: the export is handed to it at once
        self.assertTrue(self.pool.start())
        ready = self.pool.submit("test.echo", {}, module=MODULE)
        self.assertTrue(ready and self.pool.wait(180), self.pool.info())
        job, there = self.export([box], "there.step")
        self.assertEqual(self.pool.state(job), "Running")
        self.doc.openTransaction("Edit")
        box.Length = 25
        self.doc.commitTransaction()
        self.doc.recompute()
        self.assertTrue(self.pool.start())  # a newer copy, the worker moved after
        self.assertTrue(self.pool.wait(180), self.pool.info())
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Done", result)
        self.assertEqual(_stepData(there), _stepData(here))

    def testAPreferenceSetSinceTheWorkerStarted(self):
        """The preferences an exporter reads go with the job: the worker's
        own are from when it was started"""
        box = self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.assertTrue(self.pool.start())
        step = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Part/STEP")
        self.assertEqual(step.GetString("Company", ""), "")
        self.addCleanup(step.RemString, "Company")
        step.SetString("Company", "WorkerExportCompany")
        settings = os.path.join(self.dir, "settings.cfg")
        App.ParamGet("User parameter:BaseApp/Preferences").Export(settings)
        job, there = self.export([box], "there.step", settings)
        self.assertTrue(self.pool.wait(180), self.pool.info())
        self.assertEqual(self.pool.result(job)["Status"], "Done")
        with open(there, encoding="latin-1") as f:
            self.assertIn("WorkerExportCompany", f.read())

    def testMeshAndPartFilesAreTheOnesMadeHere(self):
        """The other modules a worker exports for (ExportModules): Mesh's
        formats and Part's, each the file the reopened document gives here"""
        import Mesh
        import Part

        box = self.doc.addObject("Part::Box", "Box")
        cyl = self.doc.addObject("Part::Cylinder", "Cyl")
        cyl.Placement.Base = App.Vector(30, 0, 0)
        self.doc.recompute()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        formats = [("Mesh", "stl"), ("Mesh", "obj"), ("Mesh", "3mf"), ("Mesh", "off"),
                   ("Part", "brep"), ("Part", "igs")]
        jobs = []
        for module, ext in formats:
            path = os.path.join(self.dir, "there-%s.%s" % (module, ext))
            jobs.append((self.pool.submit("export", {"module": module,
                                                     "objects": ["Box", "Cyl"],
                                                     "file": path}, pinned=True), path))
        self.assertTrue(self.pool.wait(180), self.pool.info())
        for job, _ in jobs:
            result = self.pool.result(job)
            self.assertEqual(result["Status"], "Done", result)
        doc = self.reopened()
        objs = [doc.getObject("Box"), doc.getObject("Cyl")]
        modules = {"Mesh": Mesh, "Part": Part}
        for (module, ext), (_, there) in zip(formats, jobs):
            here = os.path.join(self.dir, "here-%s.%s" % (module, ext))
            modules[module].export(objs, here)
            with open(there, "rb") as f:
                made = f.read()
            with open(here, "rb") as f:
                want = f.read()
            if ext == "igs":
                # The global section names the time it was written
                made, want = (b"\n".join(l for l in t.split(b"\n") if l[72:73] != b"G")
                              for t in (made, want))
            if ext == "3mf":
                import zipfile

                made, want = (sorted((i.filename, zipfile.ZipFile(p).read(i))
                                     for i in zipfile.ZipFile(p).infolist())
                              for p in (there, here))
            self.assertEqual(made, want, "%s %s" % (module, ext))

    def testAnObjectTheCopyHasNotIsUnfit(self):
        self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()
        self.assertTrue(self.pool.start())
        job = self.pool.submit("export", {"module": "Import", "objects": ["Nothing"],
                                          "file": os.path.join(self.dir, "x.step")},
                               pinned=True)
        self.assertTrue(self.pool.wait(180))
        result = self.pool.result(job)
        self.assertEqual(result["Status"], "Unfit", result)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "x.step")))

    @staticmethod
    def childrenOf(pid):
        """The processes `pid` started that still run"""
        import subprocess

        out = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,stat=,comm="], capture_output=True,
                             text=True, check=True).stdout
        rows = [line.split(None, 3) for line in out.splitlines()]
        return [int(r[0]) for r in rows if int(r[1]) == pid and not r[2].startswith("Z")
                and len(r) > 3 and not r[3].strip().endswith("ps")]

    def exportBall(self, tolerance):
        """The export of a sphere there is not the memory for at 0.002 mm"""
        path = os.path.join(self.dir, "ball-%s.stl" % tolerance)
        job = self.pool.submit("export", {"module": "Mesh", "objects": ["Ball"], "file": path,
                                          "keywords": {"tolerance": tolerance}},
                               tag="export", pinned=True)
        self.assertGreater(job, 0, self.pool.info()["Reason"])
        return job, path

    def ball(self):
        import Part

        ball = self.doc.addObject("Part::Feature", "Ball")
        ball.Label = "The ball"
        ball.Shape = Part.makeSphere(10)
        self.doc.recompute()

    def testAnExportTooFineForTheMemoryIsAnErrorInWords(self):
        """What File > Export has a worker write is as fine as asked or an
        error in words, as an export here (sec 127); the worker lives, and its
        helper is gone when the job is over"""
        os.environ["FC_TEST_HELPER_ROOM_MB"] = "700"
        self.addCleanup(os.environ.pop, "FC_TEST_HELPER_ROOM_MB", None)
        self.ball()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        for tolerance, status in ((0.01, "Done"), (0.002, "Failed"), (0.01, "Done")):
            with self.subTest(tolerance=tolerance, status=status):
                job, path = self.exportBall(tolerance)
                self.assertTrue(self.pool.wait(180), self.pool.info())
                result = self.pool.result(job)
                self.assertEqual(result["Status"], status, result)
                self.assertFalse(result["Died"], result)
                self.assertEqual(os.path.exists(path), status == "Done")
                if status == "Failed":
                    self.assertIn("'The ball'", result["Error"])
                    self.assertIn("Not enough memory to mesh", result["Error"])
                if os.name == "posix":
                    workers = self.childrenOf(os.getpid())
                    self.assertTrue(workers)
                    self.assertEqual([self.childrenOf(w) for w in workers], [[]] * len(workers))

    def testAnExportIsTheSameAfterAFinerOne(self):
        """A worker keeps its copy between two exports: the triangles of a fine
        one stayed on it, and were what the next gave (register 1218)"""
        self.ball()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        made = []
        for tolerance in (0.05, 0.01, 0.05):
            job, path = self.exportBall(tolerance)
            self.assertTrue(self.pool.wait(180), self.pool.info())
            self.assertEqual(self.pool.result(job)["Status"], "Done", self.pool.result(job))
            with open(path, "rb") as f:
                made.append(f.read())
            os.remove(path)
        self.assertGreater(len(made[1]), len(made[0]))
        self.assertEqual(len(made[2]), len(made[0]))
        self.assertEqual(made[2], made[0])

    @unittest.skipUnless(os.name == "posix", "it sees its parent go on Linux and macOS")
    def testAnExportsHelperGoesWithItsWorker(self):
        """The worker killed in the middle of an export: its helper is gone
        within two seconds, not when its mesh is made"""
        import signal

        self.ball()
        self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
        self.exportBall(0.002)
        pair = None
        end = time.time() + 30
        while not pair and time.time() < end:
            self.pool.poll(50)
            for worker in self.childrenOf(os.getpid()):
                for helper in self.childrenOf(worker):
                    pair = worker, helper
        self.assertIsNotNone(pair, "the export's mesh is made by no helper")
        time.sleep(1)  # in its mesh, which takes some 15 s
        os.kill(pair[0], signal.SIGKILL)
        began = time.monotonic()
        while time.monotonic() - began < 60:
            try:
                os.kill(pair[1], 0)
            except ProcessLookupError:
                break
            time.sleep(0.05)
        self.assertLess(time.monotonic() - began, 2)
        self.pool.stop("the test is over")


class TestWorkerCheck(unittest.TestCase):
    """Kind "part.check" (docs/WorkerProcess.md sec 25): Part_CheckGeometry's
    checks made by a worker, its findings those made here"""

    def setUp(self):
        import Part

        self.doc = App.newDocument("WorkerCheck")
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        self.pool = App.workerPool(self.doc)
        V = App.Vector
        bow = self.doc.addObject("Part::Feature", "Bow")
        bow.Shape = Part.Face(Part.makePolygon([V(0, 0, 0), V(10, 10, 0), V(10, 0, 0),
                                                V(0, 10, 0), V(0, 0, 0)]))
        overlap = self.doc.addObject("Part::Feature", "Overlap")
        overlap.Shape = Part.makeCompound([Part.makeBox(10, 10, 10),
                                           Part.makeBox(10, 10, 10, V(5, 5, 5))])
        self.doc.addObject("Part::Box", "Box")
        self.doc.recompute()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def testTheFindingsAreTheOnesMadeHere(self):
        import Part

        items = [{"object": "Bow", "sub": ""}, {"object": "Overlap", "sub": ""},
                 {"object": "Box", "sub": "Face1"}]
        for options in ({"bop": False}, {"bop": True}):
            self.assertTrue(self.pool.start(), self.pool.info()["Reason"])
            job = self.pool.submit("part.check", {"items": items, "options": options},
                                   reads=[i["object"] for i in items])
            self.assertGreater(job, 0)
            self.assertTrue(self.pool.wait(180), self.pool.info())
            result = self.pool.result(job)
            self.assertEqual(result["Status"], "Done", result)
            there = [[tuple(f) for f in r["findings"]] for r in result["Output"]["results"]]
            here = [Part.checkGeometry(Part.getShape(self.doc.getObject(i["object"]), i["sub"],
                                                     needSubElement=True), options)
                    for i in items]
            self.assertEqual(there, here, options)
            self.assertTrue(here[0], "the bow tie is invalid")
            self.assertEqual(bool(here[1]), options["bop"], "the overlap, to the BOP check")
            self.assertFalse(here[2])

    def testAnEditOfWhatItChecksDropsIt(self):
        self.assertTrue(self.pool.start())
        ready = self.pool.submit("test.sleep", {"Seconds": 0.5}, module=MODULE)
        job = self.pool.submit("part.check", {"items": [{"object": "Box", "sub": ""}],
                                              "options": {"bop": True}}, reads=["Box"])
        self.doc.openTransaction("Edit")
        self.doc.Box.Length = 20
        self.doc.commitTransaction()
        self.assertEqual(self.pool.result(job)["Status"], "Cancelled")
        self.assertTrue(ready)
