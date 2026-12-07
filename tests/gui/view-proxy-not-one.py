"""A Python feature whose view provider has no Python proxy keeps Proxy None.

Gui::ViewProviderFeaturePython defers its attach until the view proxy is
set. A view provider that never gets one -- a Part::FeaturePython or an
App::FeaturePython made by a script, an Assembly joint made without
ViewProviderJoint -- was attached at the end of its restore by writing the
integer 1 into Proxy, whose change ran the deferred attach (upstream's trick
too). The 1 stayed: code that takes a set Proxy for the proxy object called
methods on it -- JointObject.py's `if proxy: proxy.redrawJointPlacements()`,
asm3's `obj.ViewObject.Proxy.onExecute()`: "'int' object has no attribute
...", 38 tracebacks in the Assembly workbench's GUI run. Now the template
attaches directly and Proxy stays None; a file saved with the 1 (by upstream
or by an older build of this fork) reads back as None.

Claims, case by case in one process (CASES, environment: a subset):
  reopen      -- a Part::FeaturePython and an App::FeaturePython with bare view
                 providers, saved and opened again, progressive load off and
                 on: Proxy is None and the view is attached (the Part one has
                 its display modes, and is visible);
  oldfile     -- the same with Proxy set to 1 (and to 0) before the save, as
                 the old trick and scripts left it: None after the open, attached;
  addobject   -- Document.addObject with an App proxy and no view class, with
                 and without the link attachment (Assembly3's assembly is made
                 so): the view Proxy is None and the view attached, also once
                 saved and opened again;
  assemblylink-- an assembly with a joint made by JointObject.Joint(joint, 0)
                 and no ViewProviderJoint, linked by an AssemblyLink and
                 recomputed: no joint's view Proxy is an int, and each joint's
                 redrawJointPlacements (what its execute ends with) runs;
  fixture     -- FEM's box_static.FCStd, saved by an older build with integer
                 view proxies: none is an int once open.
"""
import os
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
CASES = os.environ.get("CASES", "reopen,oldfile,addobject,assemblylink,fixture").split(",")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def loaded(doc):
    end = time.time() + 120
    while (doc.Restoring or doc.LiveImport) and time.time() < end:
        pump(0.05)
    return not doc.Restoring and not doc.LiveImport


def make(doc, proxy="unset"):
    import Part

    part = doc.addObject("Part::FeaturePython", "PartPy")
    part.Shape = Part.makeBox(1, 2, 3)
    plain = doc.addObject("App::FeaturePython", "AppPy")
    if proxy != "unset":
        part.ViewObject.Proxy = proxy
        plain.ViewObject.Proxy = proxy
    doc.recompute()
    return part, plain


def modes(vobj):
    try:
        return list(vobj.getEnumerationsOfProperty("DisplayMode") or [])
    except Exception:  # noqa
        return []


def reopened(path, progressive):
    render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
    render.SetBool("ProgressiveLoad", progressive)
    doc = FreeCAD.openDocument(path)
    check("open %s (progressive %s): loaded" % (os.path.basename(path), progressive), loaded(doc))
    pump(0.5)
    return doc


def claim_bare(label, doc):
    part = doc.getObject("PartPy")
    plain = doc.getObject("AppPy")
    for obj in (part, plain):
        p = obj.ViewObject.Proxy
        check("%s: %s's view Proxy is None" % (label, obj.Name), p is None,
              "%s %r" % (type(p).__name__, p))
    m = modes(part.ViewObject)
    check("%s: PartPy's view is attached (its display modes are there)" % label,
          "Flat Lines" in m and "Shaded" in m, m)
    check("%s: PartPy is shown" % label, part.ViewObject.Visibility)
    check("%s: AppPy's view can be shown" % label, plain.ViewObject is not None)


def case_reopen():
    for progressive in (False, True):
        doc = FreeCAD.newDocument("ProxyNotOne")
        make(doc)
        path = os.path.join(OUT, "bare.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(0.3)
        doc = reopened(path, progressive)
        claim_bare("reopen, progressive %s" % progressive, doc)
        check("reopen, progressive %s: the document is not left modified" % progressive,
              not FreeCADGui.getDocument(doc.Name).Modified)
        FreeCAD.closeDocument(doc.Name)
        pump(0.3)


def case_oldfile():
    for value in (1, 0):
        doc = FreeCAD.newDocument("ProxyNotOneOld")
        make(doc, value)
        path = os.path.join(OUT, "old%d.FCStd" % value)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        pump(0.3)
        for progressive in (False, True):
            doc = reopened(path, progressive)
            claim_bare("old file, Proxy %d saved, progressive %s" % (value, progressive), doc)
            FreeCAD.closeDocument(doc.Name)
            pump(0.3)


class Catch:
    """stderr tee, to see what a recompute reports about an int proxy"""

    def __init__(self, inner):
        self.inner, self.text = inner, []

    def write(self, s):
        self.text.append(s)
        return self.inner.write(s)

    def flush(self):
        return self.inner.flush()


def case_assemblylink():
    import JointObject

    doc = FreeCAD.newDocument("ProxyNotOneAsm")
    assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
    jointgroup = assembly.newObject("Assembly::JointGroup", "Joints")
    source = doc.addObject("Part::Box", "ArraySource")
    array = assembly.newObject("Part::LinkArrayLinear", "Array")
    array.LinkedObject = source
    array.Occurrences = 3
    array.ShowElement = True
    doc.recompute()
    joint = jointgroup.newObject("App::FeaturePython", "Joint")
    JointObject.Joint(joint, 0)
    joint.Reference1 = (array.ElementList[1], ["Face1"])
    joint.Reference2 = (array.ElementList[2], ["Face1"])
    parent = doc.addObject("Assembly::AssemblyObject", "ParentAssembly")
    instance = parent.newObject("Assembly::AssemblyLink", "Instance")
    instance.LinkedObject = assembly
    instance.Rigid = False
    out, err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = Catch(out), Catch(err)
    try:
        doc.recompute()
        pump(0.5)
        for o in doc.Objects:
            o.touch()
        doc.recompute()
        pump(0.5)
    finally:
        said = "".join(sys.stdout.text + sys.stderr.text)
        sys.stdout, sys.stderr = out, err
    joints = [o for o in doc.Objects if o.TypeId == "App::FeaturePython"]
    note("INFO assemblylink: %d joints: %s" % (len(joints), [o.FullName for o in joints]))
    check("assemblylink: there is a joint and its local copy", len(joints) >= 2, len(joints))
    for o in joints:
        p = o.ViewObject.Proxy
        check("assemblylink: %s's view Proxy is not an int" % o.FullName,
              not (isinstance(p, int) and not isinstance(p, bool)),
              "%s %r" % (type(p).__name__, p))
    note("INFO assemblylink: the recomputes said %d lines of an int object"
         % len([l for l in said.splitlines() if "'int' object" in l]))
    for o in joints:
        # what the joint's recompute calls at its end (JointObject.py, the
        # 38 tracebacks' first site); it raised AttributeError on an int
        try:
            o.Proxy.redrawJointPlacements(o)
            raised = None
        except Exception as e:  # noqa
            raised = "%s: %s" % (type(e).__name__, e)
        check("assemblylink: %s's redrawJointPlacements runs" % o.FullName, raised is None, raised)
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)


class AppProxy:
    """an App proxy with no view class of its own"""

    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, obj):
        import Part

        obj.Shape = Part.makeBox(1, 1, 1)

    def dumps(self):
        return None

    def loads(self, state):
        return None


def case_addobject():
    """Document.addObject(type, name, proxy, None, ...) set the view Proxy to 1"""
    doc = FreeCAD.newDocument("ProxyNotOneAdd")
    for attach in (False, True):
        name = "Added%d" % attach
        proxy = AppProxy.__new__(AppProxy)
        obj = doc.addObject("Part::FeaturePython", name, proxy, None, attach)
        doc.recompute()
        p = obj.ViewObject.Proxy
        label = "addObject(..., proxy, None, %s) on %s" % (attach, obj.ViewObject.TypeId)
        check("%s: the view Proxy is None" % label, p is None, "%s %r" % (type(p).__name__, p))
        m = modes(obj.ViewObject)
        check("%s: the view is attached (its display modes are there)" % label,
              "Flat Lines" in m, m)
    path = os.path.join(OUT, "added.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)
    doc = reopened(path, False)
    for attach in (False, True):
        obj = doc.getObject("Added%d" % attach)
        p = obj.ViewObject.Proxy
        check("addObject, reopened: Added%d's view Proxy is None" % attach, p is None,
              "%s %r" % (type(p).__name__, p))
        check("addObject, reopened: Added%d's view is attached" % attach,
              "Flat Lines" in modes(obj.ViewObject), modes(obj.ViewObject))
    FreeCAD.closeDocument(doc.Name)
    pump(0.3)


def case_fixture():
    """documents saved by older builds with the 1 (and 0) in their views"""
    import re
    import zipfile

    here = os.path.dirname(os.path.realpath(__file__))
    # Not ArchDetail.FCStd: its five integer view proxies are on
    # Drawing::FeatureViewPython objects this build does not load.
    files = [
        os.path.join(here, "..", "..", "src", "Mod", "Fem", "femtest", "data", "calculix",
                     "box_static.FCStd"),
    ]
    for path in files:
        path = os.path.realpath(path)
        rel = os.path.basename(path)
        if not os.path.exists(path):
            check("fixture %s is there" % rel, False, path)
            continue
        with zipfile.ZipFile(path) as z:
            gui = z.read("GuiDocument.xml").decode("utf-8", "replace")
        stored = len(re.findall(r'name="Proxy" type="App::PropertyPythonObject"[^>]*>\s*'
                                r'<Python value="(?:MQ==|MA==)"', gui))
        check("fixture %s: the file stores integer view proxies" % rel, stored > 0, stored)
        doc = FreeCAD.openDocument(path)
        check("fixture %s: loaded" % rel, loaded(doc))
        pump(1.0)
        ints, nones = [], 0
        for o in doc.Objects:
            vo = getattr(o, "ViewObject", None)
            if vo is None or "Proxy" not in vo.PropertiesList:
                continue
            p = vo.Proxy
            if isinstance(p, int) and not isinstance(p, bool):
                ints.append(o.Name)
            elif p is None:
                nones += 1
        note("INFO fixture %s: %d view proxies None" % (rel, nones))
        check("fixture %s: no view Proxy is an int after the open" % rel, not ints, ints[:8])
        FreeCAD.closeDocument(doc.Name)
        pump(0.3)


def dismiss():
    box = QtWidgets.QApplication.activeModalWidget()
    if box is not None:
        note("INFO dismissed a dialog: %s" % box.windowTitle())
        box.close()


def run():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
        "WarnRecomputeOnRestore", False)
    sweeper = QtCore.QTimer()
    sweeper.timeout.connect(dismiss)
    sweeper.start(500)
    try:
        for name in CASES:
            note("INFO case %s: begins" % name)
            {"reopen": case_reopen, "oldfile": case_oldfile,
             "addobject": case_addobject, "assemblylink": case_assemblylink,
             "fixture": case_fixture}[name]()
    except Exception:  # noqa
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        sweeper.stop()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
