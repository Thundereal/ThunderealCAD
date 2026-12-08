"""GuiRefreshGreyWhenBlocked -- the Refresh button is grey exactly when
Std_Refresh cannot recompute, and follows each change of that at once
(docs/WorkerProcess.md sec 103).

What can be recomputed is worked out here from what Python sees of the
Gui active document -- Restoring, LiveImport, Recomputing, Transacting,
Partial, mustExecute() -- not asked of the command. A timer of 0 ms
samples the button throughout, inside a load's own pumps too, and the
button is also read straight after each step, with no event pumped in
between: no sample may be lit while a press would be refused, or grey
while it could recompute.

  - a ready document: grey with nothing touched, lit at an edit, grey
    after its recompute;
  - inside a recompute (a Python feature's execute) and inside an undo (its
    onChanged as the value goes back): grey;
  - an import writing into it (Gui.setLiveImport): grey, a press refused
    and said; lit again as it ends;
  - a large document saved with an edit pending, opened: grey while it
    loads, the active document switched to a ready one and back while it
    does, lit as the load ends;
  - a touch in a document the active one links to: lit, the active one's
    recompute reaching it;
  - a partial document (one linked object of it loaded): grey, a press
    refused and said;
  - no document: grey, a press said.

A pinned version (FrozenVersion) is not reached here: it needs the
transaction log's versions; refreshBlock() reads its bit as it reads
Partial's.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Part  # noqa: F401
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
BIG = 3000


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


def report():
    view = FreeCADGui.getMainWindow().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


def action():
    return FreeCADGui.Command.get("Std_Refresh").getAction()[0]


def truth():
    """(able, what blocks it) of the Gui active document, from Python"""
    gd = FreeCADGui.activeDocument()
    doc = gd.Document if gd else None
    if doc is None:
        return False, "no document"
    for attr in ("Restoring", "LiveImport", "Recomputing", "Transacting", "Partial"):
        if getattr(doc, attr):
            return False, attr
    return bool(doc.mustExecute()), None


class Sampler:
    def __init__(self):
        self.samples = 0
        self.loading = 0
        self.bad = []
        self.litIdle = 0
        self.timer = QtCore.QTimer()
        self.timer.setInterval(0)
        self.timer.timeout.connect(lambda: self.sample("timer"))

    def sample(self, where):
        lit = action().isEnabled()
        able, why = truth()
        self.samples += 1
        if where == "timer" and any(d.Restoring or d.LiveImport
                                    for d in FreeCAD.listDocuments().values()):
            self.loading += 1
        if lit and why:
            self.bad.append((where, "lit, refused: " + why))
        elif not lit and able:
            self.bad.append((where, "grey, able"))
        elif lit and not able:
            self.litIdle += 1
        return lit, able, why


SAMPLER = Sampler()


def now(name, want):
    """The button straight after a step, no event pumped: as `want`, and as
    worked out here"""
    lit, able, why = SAMPLER.sample(name)
    return check(name, lit == want and able == want, (lit, able, why))


def agrees(name):
    """The button straight after a step, no event pumped: as worked out
    here, whichever it is"""
    lit, able, why = SAMPLER.sample(name)
    return check(name, lit == able, (lit, able, why))


def refused(name, said):
    """A press by runCommand() refused and said"""
    before = len(report())
    FreeCADGui.runCommand("Std_Refresh")
    pump(0.3)
    text = report()[before:]
    return check(name, "Std_Refresh was not run" in text and said in text, text[-300:])


class Probe:
    """Samples the button from inside a recompute and an undo"""

    seen = []

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Value")
        obj.Proxy = self

    def execute(self, obj):
        Probe.seen.append(("execute",) + SAMPLER.sample("execute"))

    def onChanged(self, obj, prop):
        if prop == "Value" and obj.Document.Transacting:
            Probe.seen.append(("undo",) + SAMPLER.sample("undo"))

    def dumps(self):
        return None

    def loads(self, state):
        return None


def ready_phase():
    doc = FreeCAD.newDocument("Ready")
    box = doc.addObject("Part::Box", "Box")
    doc.recompute()
    pump(0.5)
    now("a ready document, nothing touched: grey", False)
    box.Length = 7
    now("... an edit: lit at once", True)
    doc.recompute()
    now("... recomputed: grey at once", False)

    probe = doc.addObject("App::FeaturePython", "Probe")
    Probe(probe)
    doc.recompute()
    Probe.seen = []
    probe.touch()
    now("... a feature touched: lit", True)
    doc.recompute()
    inside = [s for s in Probe.seen if s[0] == "execute"]
    check("inside a recompute: grey, as worked out here",
          inside and all(not s[1] and not s[2] for s in inside), inside)
    now("... after it: grey", False)

    doc.UndoMode = 1
    doc.openTransaction("value")
    probe.Value = 3
    doc.commitTransaction()
    Probe.seen = []
    now("... a value set, not recomputed: lit", True)
    doc.undo()
    inside = [s for s in Probe.seen if s[0] == "undo"]
    check("inside an undo: grey, as worked out here",
          inside and all(not s[1] and not s[2] and s[3] == "Transacting" for s in inside),
          inside)
    agrees("... after it: as worked out here")

    box.Length = 9
    now("an edit pending: lit", True)

    FreeCADGui.setLiveImport(doc, True)
    try:
        now("an import writing into it: grey at once", False)
        before = len(report())
        action().trigger()
        pump(0.3)
        check("... the button's own trigger does nothing",
              "Std_Refresh was not run" not in report()[before:]
              and "Touched" in box.State, box.State)
        refused("... a press by a script refused and said", "imported into")
    finally:
        FreeCADGui.setLiveImport(doc, False)
    now("... the import over: lit at once", True)
    return doc


def big_file():
    doc = FreeCAD.newDocument("Big")
    for i in range(BIG):
        b = doc.addObject("Part::Box", "B%d" % i)
        b.Placement.Base = FreeCAD.Vector((i % 60) * 12, (i // 60) * 12, 0)
    doc.recompute()
    doc.B0.Length = 5  # pending in the file
    path = os.path.join(OUT, "Big.FCStd")
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)
    return path


def big_phase(ready, path):
    FreeCADGui.setActiveDocument(ready.Name)
    pump(0.3)
    now("the ready one active, an edit pending: lit", True)
    SAMPLER.timer.start()
    t0 = time.time()
    big = FreeCAD.openDocument(path)
    t_open = time.time() - t0
    loading = big.Restoring or big.LiveImport
    note("INFO opened in %.1f s; still loading as it returned: %s; samples so far %d"
         % (t_open, loading, SAMPLER.samples))
    if loading:
        FreeCADGui.setActiveDocument(big.Name)
        now("a large document still loading, active: grey", False)
        FreeCADGui.setActiveDocument(ready.Name)
        now("... the ready one made active while it loads: lit at once", True)
        FreeCADGui.setActiveDocument(big.Name)
        now("... the loading one made active again: grey at once", False)
    else:
        check("the large document still loading when the open returns (the "
              "switch is tried there)", False, t_open)
    end = time.time() + 120
    while (big.Restoring or big.LiveImport) and time.time() < end:
        QtWidgets.QApplication.processEvents()
    now("... its load over, its edit pending: lit at once", True)
    pump(0.5)
    SAMPLER.timer.stop()
    note("INFO load over in %.1f s" % (time.time() - t0))
    FreeCAD.closeDocument(big.Name)
    pump(0.3)


def partial_phase():
    lib = FreeCAD.newDocument("Lib")
    lib.addObject("Part::Box", "X")
    lib.addObject("Part::Box", "Y")
    lib.recompute()
    libPath = os.path.join(OUT, "Lib.FCStd")
    lib.saveAs(libPath)
    asm = FreeCAD.newDocument("Asm")
    link = asm.addObject("App::Link", "L")
    link.LinkedObject = lib.X
    asm.recompute()
    asmPath = os.path.join(OUT, "Asm.FCStd")
    asm.saveAs(asmPath)
    FreeCAD.closeDocument(asm.Name)
    FreeCAD.closeDocument(lib.Name)
    pump(0.5)
    asm = FreeCAD.openDocument(asmPath)
    pump(1.0)
    lib = asm.L.LinkedObject.Document if asm.L.LinkedObject else None
    if not check("a document linked to is opened in part", lib is not None and lib.Partial,
                 (lib and lib.Name, lib and lib.Partial)):
        return
    FreeCADGui.setActiveDocument(asm.Name)
    pump(0.3)
    agrees("the linking document active: as worked out here")
    lib.X.touch()
    now("... an object it links to, in the other document, touched: lit at once", True)
    # A document opened for a link has no view: made active as the tree
    # makes one, by the App call the Gui follows
    FreeCAD.setActiveDocument(lib.Name)
    gd = FreeCADGui.activeDocument()
    check("the partial document made active", gd is not None and gd.Document.Name == lib.Name,
          gd and gd.Document.Name)
    now("a partial document, touched, active: grey at once", False)
    refused("... a press by a script refused and said", "partially loaded")
    FreeCAD.setActiveDocument(asm.Name)
    now("... the linking one active again: lit at once", True)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        ready = ready_phase()
        path = big_file()
        big_phase(ready, path)
        partial_phase()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        pump(0.5)
        now("no document: grey", False)
        refused("... a press by a script said", "no active document")
        # How many the timer takes turns on how often the load pumps: the
        # claim is that it sampled inside one, and that no sample was wrong
        check("sampled throughout, inside a load's pumps too: never lit while refused, "
              "never grey while able", SAMPLER.loading > 0 and not SAMPLER.bad,
              (SAMPLER.samples, SAMPLER.loading, len(SAMPLER.bad), SAMPLER.bad[:8]))
        note("INFO samples %d, %d of them while a document loaded; lit with nothing touched %d"
             % (SAMPLER.samples, SAMPLER.loading, SAMPLER.litIdle))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        SAMPLER.timer.stop()
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
