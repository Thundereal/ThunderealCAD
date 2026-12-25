"""A document is not read again in place while it is being read, still
loading, or snapshotted (report 293, restore-inside-snapshot-crash).

Found by a script (dwin, 2026-12-09, the 287 repro): an idle commit took a
log snapshot; the snapshot's GUI save flushed the view providers the load
had not restored yet; that drain's progress bar let events through, and a
queued call ran Document.restore() of the same document inside it -- every
object deleted under the drain, which crashed on the next one
(App::DocumentObject::getNameInDocument in Gui::Document::handleChildren3D).

A file of 2500 boxes, made here (the drain long enough that its progress
bar lets events through: it does every 200 ms), the transaction log on. Claims:
  - right after the open, the view providers not restored yet,
    Document.restore() is refused with a RuntimeError that says it is still
    loading, and the document keeps its objects;
  - once loaded, Document.restore() reads it again;
  - a restore queued (QTimer 0 ms) before a snapshot taken while the drain
    is still pending runs INSIDE the snapshot -- the scenario is reached --
    and is refused, saying a snapshot is being taken; the snapshot is
    taken; the document keeps its objects; the program goes on.
  - the same for what else re-enters the document there (report 293,
    commit 2): recompute(), undo(), redo(), save(), saveCopy(), saveAs()
    queued before such a snapshot each run inside it and are refused with
    "Cannot <verb> the document now: <why>, try again", and run once it is
    over; a closeDocument() queued there closes it after the snapshot ends,
    nothing crashing;
  - a version due by the cadence is not taken at a commit while the
    document is still loading, and is taken at a commit after the load
    (commit 3).
The restore is last: on the build before the guard the program crashes
there, and what was claimed before it stays in the result. GT_VARIANT=
snapshot runs it alone, GT_VARIANT=verbs the re-entries alone, GT_VARIANT=cadence
the cadence alone (the fail-first runs).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
COUNT = 2500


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


def loaded(doc, limit=60):
    """Until the document has loaded: by what it says, not by the clock. A slow
    box took 4.4 s of the 5 this gave once"""
    start = time.time()
    while doc.Loading and time.time() - start < limit:
        pump(0.05)
    note("INFO loaded %.1f s after the open" % (time.time() - start))


def make(path):
    doc = FreeCAD.newDocument("MidRead")
    for i in range(COUNT):
        box = doc.addObject("Part::Box", "Box%03d" % i)
        box.Placement.Base = FreeCAD.Vector(12 * (i % 50), 12 * (i // 50), 0)
    doc.recompute()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(0.5)


def tryRestore(doc):
    try:
        doc.restore()
        return None
    except RuntimeError as e:
        return str(e)
    except Exception as e:
        return "other: %r" % (e,)


def loadingAndLoaded(path):
    # Right after the open: the drain has not run (it is the event loop's
    # next turn)
    doc = FreeCAD.openDocument(path)
    # The user's File > Revert while it loads: refused by the command gate
    # (it alters the document), by name, untouched by commit 6
    box = doc.getObject("Box000")
    box.Length = 99
    seen = {"box": 0}

    def sweepRevert():
        w = QtWidgets.QApplication.activeModalWidget()
        if isinstance(w, QtWidgets.QMessageBox) and "discard" in w.text():
            seen["box"] += 1
            w.button(QtWidgets.QMessageBox.Yes).click()

    sweeper = QtCore.QTimer()
    sweeper.timeout.connect(sweepRevert)
    sweeper.start(50)
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.setActiveDocument(doc.Name)
    FreeCADGui.runCommand("Std_Revert")
    sweeper.stop()
    check("right after the open, the user's File > Revert is refused by the command gate: "
          "no question, nothing reverted",
          seen["box"] == 0 and abs(doc.getObject("Box000").Length.Value - 99) < 1e-6,
          (seen, doc.getObject("Box000").Length.Value))
    loading = doc.Loading
    said = tryRestore(doc)
    check("right after the open, still loading, a restore reads it again (commit 6: not "
          "refused while it merely loads)",
          loading is True and said is None and len(doc.Objects) == COUNT,
          (loading, said, len(doc.Objects)))
    loaded(doc)
    FreeCAD.closeDocument(doc.Name)
    pump(1)

    # Once loaded: read again
    doc = FreeCAD.openDocument(path)
    loaded(doc)
    loading = doc.Loading
    said = tryRestore(doc)
    check("once loaded, Document.Loading is False and a restore reads it again",
          loading is False and said is None and len(doc.Objects) == COUNT,
          (loading, said, len(doc.Objects)))
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def inSnapshot(path):
    # A restore queued before a snapshot whose GUI save flushes the pending
    # drain
    doc = FreeCAD.openDocument(path)
    state = {"inside": False, "ranInside": None, "said": "not run"}

    def queued():
        state["ranInside"] = state["inside"]
        state["said"] = tryRestore(doc)

    QtCore.QTimer.singleShot(0, queued)
    note("INFO the snapshot with a restore queued: a crash here is the defect")
    state["inside"] = True
    num = doc.snapshotTransactionLog()
    state["inside"] = False
    pump(2)
    check("the queued restore ran inside the snapshot (the scenario reached)",
          state["ranInside"] is True, state)
    check("... and was refused, saying a snapshot is being taken",
          state["said"] is not None and "snapshot" in state["said"], state["said"])
    check("the snapshot was taken and the document keeps its objects",
          num > 0 and len(doc.Objects) == COUNT, (num, len(doc.Objects)))


def verbInSnapshot(path, verb, call, ok):
    """`call(doc)` queued before a snapshot with the drain pending: it runs
    inside the snapshot and is refused saying so; called again once the
    snapshot is over, it runs (`ok(result)`)"""
    doc = FreeCAD.openDocument(path)
    state = {"inside": False, "ranInside": None, "said": "not run"}

    def queued():
        state["ranInside"] = state["inside"]
        try:
            call(doc)
            state["said"] = None
        except RuntimeError as e:
            state["said"] = str(e)
        except Exception as e:
            state["said"] = "other: %r" % (e,)

    QtCore.QTimer.singleShot(0, queued)
    state["inside"] = True
    num = doc.snapshotTransactionLog()
    state["inside"] = False
    pump(1)
    check("%s queued before a snapshot runs inside it and is refused, saying why" % verb,
          state["ranInside"] is True and state["said"] is not None
          and state["said"].startswith("Cannot ") and "snapshot" in state["said"],
          (state, num))
    try:
        result = call(doc)
        good = ok(result)
        said = result
    except Exception as e:
        good = False
        said = "raised %r" % (e,)
    check("... and runs once the snapshot is over", good, said)
    FreeCAD.closeDocument(doc.Name)
    pump(1)


def closeInSnapshot(path):
    """A close queued before a snapshot with the drain pending: the document
    goes, the snapshot ends first, nothing crashes"""
    doc = FreeCAD.openDocument(path)
    name = doc.Name
    state = {"inside": False, "ranInside": None, "closed": None}

    def queued():
        state["ranInside"] = state["inside"]
        FreeCAD.closeDocument(name)
        state["closed"] = name not in FreeCAD.listDocuments()

    QtCore.QTimer.singleShot(0, queued)
    state["inside"] = True
    num = doc.snapshotTransactionLog()
    state["inside"] = False
    pump(2)
    check("a close queued before a snapshot runs inside it, the snapshot is taken, the "
          "document is gone after it",
          state["ranInside"] is True and num > 0 and name not in FreeCAD.listDocuments(),
          (state, num))


def cadenceWhileLoading(path):
    """A version due by the cadence (every commit here) is not taken while
    the document is still loading -- its GUI save would flush the drain and
    pump -- and is taken at a commit after the load (report 293, commit 3).
    The first commit after the open takes the open's own version, so the
    cadence is judged at the second; that it is still loading then is
    checked, not assumed"""
    PARAM.SetInt("TransactionLogSnapshotTransactions", 1)
    try:
        doc = FreeCAD.openDocument(path)
        doc.UndoMode = 1
        box = doc.getObject("Box000")

        def commit(value):
            doc.openTransaction("edit")
            box.Length = value
            doc.commitTransaction()
            return len(doc.getTransactionVersions())

        first = commit(11)
        # Still loading, read from Document.Loading: since commit 6 a restore
        # here would read the file again, not tell
        loading = doc.Loading
        second = commit(12)
        check("a cadence version is not taken while the document is still loading",
              loading is True and second == first, (loading, first, second))
        pump(8)
        third = commit(13)
        check("... and is taken at a commit after the load", third == second + 1,
              (second, third))
        FreeCAD.closeDocument(doc.Name)
        pump(1)
    finally:
        PARAM.RemInt("TransactionLogSnapshotTransactions")


def closeThenRecompute(path):
    """A close queued inside a snapshot is put off; a recompute of the
    document started at once, whose own sequencer pumps, outlives it: the
    document is deleted only once the recompute is over, and closes once
    (dell's reading of commit 2, commit 4).

    The put-off delete is due after 50 ms, and runs when the recompute's
    progress bar lets events through, every 200 ms: the case is there only if
    that happens before the recompute ends. A bound on how long it took said
    so before, 0.3 s, which a fast machine does not need (0.22 s on a Mac
    mini, 868). Asked for itself now: a timer due 10 ms after the delete ran
    inside the recompute. And made to be so on any machine: the recompute
    stops for 0.1 s at four of its objects"""
    doc = FreeCAD.openDocument(path)
    name = doc.Name
    state = {"inside": False, "ranInside": None}

    def queued():
        state["ranInside"] = state["inside"]
        FreeCAD.closeDocument(name)

    QtCore.QTimer.singleShot(0, queued)
    state["inside"] = True
    doc.snapshotTransactionLog()
    state["inside"] = False

    class Slow:
        seen = 0

        def slotRecomputedObject(self, _obj):
            self.seen += 1
            if self.seen % (COUNT // 5) == 0 and self.seen < COUNT:
                time.sleep(0.1)

    slow = Slow()
    state["recomputing"], state["dueInside"] = False, None

    def due():
        state["dueInside"] = state["recomputing"]

    # No pump: the put-off delete is due in 50 ms, inside the recompute
    for o in doc.Objects:
        o.touch()
    FreeCAD.addDocumentObserver(slow)
    QtCore.QTimer.singleShot(60, due)
    began = time.time()
    state["recomputing"] = True
    made = doc.recompute()
    state["recomputing"] = False
    took = time.time() - began
    FreeCAD.removeDocumentObserver(slow)
    pump(2)
    check("a close put off by a snapshot waits for a recompute begun after it: the "
          "recompute ends, then the document is gone (the delete came due inside it)",
          state["ranInside"] is True and state["dueInside"] is True and made == COUNT
          and name not in FreeCAD.listDocuments(),
          (state, made, round(took, 2), name in FreeCAD.listDocuments()))


def verbs(path):
    out = os.path.join(OUT, "saved-as.FCStd")
    copy = os.path.join(OUT, "copy.FCStd")
    verbInSnapshot(path, "recompute", lambda d: d.recompute(), lambda r: r is not None)
    verbInSnapshot(path, "undo", lambda d: d.undo(), lambda r: True)
    verbInSnapshot(path, "redo", lambda d: d.redo(), lambda r: True)
    verbInSnapshot(path, "save", lambda d: d.save(), lambda r: True)
    verbInSnapshot(path, "saveCopy", lambda d: d.saveCopy(copy),
                   lambda r: os.path.exists(copy))
    # Last of the saves: it moves the document to another file
    verbInSnapshot(path, "saveAs", lambda d: d.saveAs(out), lambda r: os.path.exists(out))
    closeInSnapshot(path)
    closeThenRecompute(path)


def run():
    log = PARAM.GetInt("TransactionLog", -1)
    try:
        PARAM.SetInt("TransactionLog", 2)
        path = os.path.join(OUT, "midread.FCStd")
        make(path)
        variant = os.environ.get("GT_VARIANT", "")
        if variant not in ("snapshot", "verbs", "cadence"):
            loadingAndLoaded(path)
        if variant in ("", "cadence"):
            cadenceWhileLoading(path)
        if variant not in ("snapshot", "cadence"):
            verbs(path)
        if variant not in ("verbs", "cadence"):
            inSnapshot(path)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if log < 0:
            PARAM.RemInt("TransactionLog")
        else:
            PARAM.SetInt("TransactionLog", log)
        for n in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(n)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
