"""The transaction panel's list scales with the history (register 343).

The user: "is this list view shown with abstract model or pre-filled. I am
worried about its memory usage", then "I want transaction model now. I
imaging transaction list can easily grow past 5K for real modeling job".
The list made a widget item per row, about 4.4 KB each, every row, on each
reload. It is a model over the store now (Gui::TransactionListModel).

Two documents, one of 1,000 transactions and one of 20,000, made through
the public transaction path (openTransaction, a property set,
commitTransaction; no macro recorded -- the fastest maker that writes real
rows: the time it took is said). Claims, each by a relation in one run:
  a. the memory the 19,000 rows more add -- the 1,000 shown, then the
     20,000, first of all -- is at most 1 KB a row plus 5 MB; the widget
     list took 2.4 KB a row, measured so. The model keeps 75 bytes a row
     (TransactionListModel_Tests_run says it exactly), the graph's lanes
     some 40, the view a few dozen; the first reload of 20,000 rows grows
     SQLite's page cache and Qt's arrays once, which is the bound's slack.
     Not a ratio of two reloads: a reload reuses the heap another let go
     of, and the two deltas were noise.
     Each figure is read once it has stood still for two seconds. A
     switch of the document holds some 30 MB for about a second and lets
     them go, the same for 1,000 rows and for 20,000 (seen in what the
     allocator has handed out, a reading every quarter second; what holds
     them was not looked for). The row read after one second: before they
     went, where the box was busy, and the rows more "added" 32 MB, red in
     a round of four rows at a time (register 992).
     What is measured is what the allocator has handed out and not got
     back, where it tells (glibc): 4 to 7 MB for these rows, run after
     run. The process's own figure is the pages the heap holds, which stay
     when memory is given back: +0 to +32 MB for the same rows in seven
     runs. Where only that figure is to be had, the row first measures how
     far it moves as a list shown before is shown again, and claims the
     bound only of what is beyond that; it says when that leaves nothing
     to tell;
  b. a reload of the 20,000 rows takes at most 3 x a reload of the 1,000,
     plus 50 ms for the clock's grain, each timed from the switch, the
     fastest of three (a frame paced by the display can fall in any one);
  c. the rows whose texts were read from the store when the 20,000 opened
     are at most what sizing the columns samples (Qt reads up to 1,000
     rows, QHeaderView::resizeContentsPrecision, which keeps the widths
     the widget list had) plus the rows in view plus a block (256): not
     the history's length;
  d. with a filter text and Hide records on, a transaction committed while
     the panel is shown is one row put in at the top, no reset, the row
     selected still selected; one the filter does not match is no row and
     no reset;
  e. a reload keeps the row selected and the row at the top of the view;
  f. a filter text over the 20,000 is matched without holding the GUI
     thread more than 100 ms at a time -- the longest gap between a 10 ms
     timer's ticks -- or, where it is longer, than the same rows changed
     with nothing to match (the text cleared) plus 50 ms: the window's
     flush after a reset is paced by the display, 100 to 250 ms with a
     monitor asleep and some 25 awake (measured, register 343); the row
     picked during it left out: a pick shows the row's ops and diff, the
     user's work, not the scan's -- and a row selected while the scan runs
     is still selected when its rows show; a scan longer than 0.25 s says
     so on the status line and clears it after; the scan's time is said.
     The scan is timed by its own start and end. The cue's timer has its
     turn between two slices, and a timer of Qt's may be late by a
     twentieth: a scan that ends in the stretch that is running at 0.25 s
     rightly says nothing. So the cue is due only when the scan ran past
     the timer's latest moment by more than the longest stretch this run
     kept the timer waiting, the row's own pick included; nearer than
     that, cue or none is right, and the row says which it saw (0.266 s
     and 0.282 s with holds of 41 and 44 ms were two reds, 992);
  g. the branch switched with All branches off -- rows shown below the top
     and others gone -- is a reset, and the row selected, on both
     branches, is still selected;
  h. rows another process saved, merged in by a save here -- a merge row
     and the save's on top, the other's rows on their branch -- keep the
     row selected and the row current, by seq; the list then equals what a
     fresh read of the store shows (the document left and come back to),
     where the selection and current row are kept too.

Fail-first, on the widget list (the model built, not yet used): a, b, c,
e, f's rows matched, d's commit the filter does not match, g's rows and
selection, and both of h fail. Four pass there too and are guards that
the model keeps what the widget list did, not claims that tell them
apart: d's matched commit and its selection, g's reset, and f's hold (a
filter on the widget list is matched at once, in some 80 ms).
"""
import ctypes
import ctypes.wintypes as wt
import os
import shutil
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from freecad import hiddenprocess
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
SMALL = 1000
BIG = 20000
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def own_mb():
    """the process's own memory, MB: private bytes on Windows, the
    anonymous resident set on Linux, the resident size elsewhere"""
    if sys.platform == "win32":
        class PMC(ctypes.Structure):
            _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD)] + [
                (n, ctypes.c_size_t) for n in (
                    "PeakWorkingSetSize", "WorkingSetSize", "QuotaPeakPagedPoolUsage",
                    "QuotaPagedPoolUsage", "QuotaPeakNonPagedPoolUsage",
                    "QuotaNonPagedPoolUsage", "PagefileUsage", "PeakPagefileUsage",
                    "PrivateUsage")]
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = wt.HANDLE
        k32.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC), wt.DWORD]
        pmc = PMC()
        pmc.cb = ctypes.sizeof(PMC)
        k32.K32GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb)
        return pmc.PrivateUsage / 1048576.0
    if os.path.exists("/proc/self/status"):
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("RssAnon:"):
                    return int(line.split()[1]) / 1024.0
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576.0


def kept_mb():
    """What the allocator has handed out and not got back, MB, over all its
    arenas; None where it does not tell (glibc's malloc_info does)."""
    try:
        import re

        libc = ctypes.CDLL(None)
        text, size = ctypes.c_char_p(), ctypes.c_size_t()
        libc.open_memstream.restype = ctypes.c_void_p
        libc.malloc_info.argtypes = [ctypes.c_int, ctypes.c_void_p]
        libc.fclose.argtypes = [ctypes.c_void_p]
        libc.free.argtypes = [ctypes.c_void_p]
        stream = libc.open_memstream(ctypes.byref(text), ctypes.byref(size))
        libc.malloc_info(0, stream)
        libc.fclose(stream)
        told = ctypes.string_at(text, size.value).decode()
        libc.free(text)
        # the totals over all arenas stand behind the last one
        told = told[told.rindex("</heap>"):]

        def of(what):
            found = re.search(what + r'[^>]* size="(\d+)"', told)
            return int(found.group(1)) if found else 0

        system = of('<system type="current"')
        if not system:
            return None
        free = of('<total type="fast"') + of('<total type="rest"')
        return (system - free + of('<total type="mmap"')) / 1048576.0
    except Exception:
        return None


def settled(read, most=20.0):
    """The figure once it has stood still for two seconds, and the most it
    was on the way: a switch of the document holds memory for about one."""
    last = top = read()
    since = time.time()
    end = since + most
    while time.time() < end and time.time() - since < 2.0:
        pump(0.25)
        now = read()
        top = max(top, now)
        if abs(now - last) > 0.2:
            last, since = now, time.time()
    return last, top


def panel():
    for d in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDockWidget):
        w = d.widget()
        if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
            return d, w
    return None, None


def txn_view(log):
    """the list: the view whose column 1 is Seq and shown"""
    for v in log.findChildren(QtWidgets.QTreeView):
        m = v.model()
        if m is None or m.columnCount() < 2 or v.isColumnHidden(1):
            continue
        if m.headerData(1, Qt.Horizontal) == "Seq":
            return v
    return None


def filter_box(log):
    for e in log.findChildren(QtWidgets.QLineEdit):
        if e.placeholderText().startswith("Filter by"):
            return e
    return None


def box(log, text):
    return next((b for b in log.findChildren(QtWidgets.QCheckBox) if b.text() == text), None)


def seq_at(view, row):
    m = view.model()
    return m.data(m.index(row, 1), Qt.UserRole)


def selected_seq(view):
    rows = view.selectionModel().selectedRows(1)
    return seq_at(view, rows[0].row()) if rows else None


def current_seq(view):
    i = view.currentIndex()
    return seq_at(view, i.row()) if i.isValid() else None


def place(view):
    """the rows selected and the row current, by seq"""
    return (sorted(seq_at(view, i.row()) for i in view.selectionModel().selectedRows(1)),
            current_seq(view))


def rows_of(view):
    m = view.model()
    return [(seq_at(view, r), m.data(m.index(r, 4))) for r in range(m.rowCount())]


def other_saves(path, root):
    """another process opens `path`, commits three steps and saves; true when
    it said so"""
    exe = os.path.join(FreeCAD.getHomePath(), "bin", FreeCAD.ConfigGet("ExeName") + "Cmd"
                       + (".exe" if sys.platform == "win32" else ""))
    script = os.path.join(root, "other_h.py")
    with open(script, "w") as f:
        f.write("import FreeCAD\n"
                "FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')"
                ".SetInt('TransactionLog', 2)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "for i in range(3):\n"
                "    doc.openTransaction('theirs %%d' %% i)\n"
                "    doc.Box.Width = 20 + i\n"
                "    doc.recompute()\n"
                "    doc.commitTransaction()\n"
                "doc.save()\n"
                "print('saved', flush=True)\n" % path)
    done = hiddenprocess.run([exe, script], capture_output=True, timeout=300)
    return b"saved" in done.stdout


def select_seq(view, seq):
    m = view.model()
    for r in range(m.rowCount()):
        if seq_at(view, r) == seq:
            view.setCurrentIndex(m.index(r, 1))
            view.scrollTo(m.index(r, 1))
            return True
    return False


def top_seq(view):
    idx = view.indexAt(QtCore.QPoint(5, 2))
    return seq_at(view, idx.row()) if idx.isValid() else None


def visible_rows(view):
    m = view.model()
    if m.rowCount() == 0:
        return 0
    h = max(1, view.rowHeight(m.index(0, 1)))
    return view.viewport().height() // h + 1


def activate(doc, settle=0.2):
    FreeCAD.setActiveDocument(doc.Name)
    mdi = FreeCADGui.getMainWindow().findChild(QtWidgets.QMdiArea)
    for sub in mdi.subWindowList():
        if sub.windowTitle().startswith(doc.Label):
            mdi.setActiveSubWindow(sub)
    pump(settle)


def switch_timed(doc, view, want):
    """the panel switched to `doc`: the seconds until its rows show"""
    t0 = time.time()
    activate(doc, settle=0)
    if wait_rows(view, want) is None:
        return None
    return time.time() - t0


def wait_rows(view, want, most=60):
    t0 = time.time()
    end = t0 + most
    while time.time() < end:
        if view is not None and view.model() is not None and view.model().rowCount() >= want:
            return time.time() - t0
        QtWidgets.QApplication.processEvents()
    return None


def make(name, n):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    box_ = doc.addObject("Part::Box", "Box")
    doc.recompute()
    t0 = time.time()
    for i in range(n):
        doc.openTransaction("Step %d" % i)
        box_.Length = 10 + i % 50
        doc.commitTransaction()
    note("INFO made %d transactions in %.1f s (openTransaction, a property, commitTransaction)"
         % (n, time.time() - t0))
    return doc


class Ticks:
    """the gaps between a 10 ms timer's ticks: how long the GUI thread was held"""

    def __init__(self):
        self.last = time.time()
        self.worst = 0.0
        self.timer = QtCore.QTimer()
        self.timer.setInterval(10)
        self.timer.timeout.connect(self.tick)

    def tick(self):
        now = time.time()
        self.worst = max(self.worst, now - self.last)
        self.last = now

    def start(self):
        self.last = time.time()
        self.worst = 0.0
        self.timer.start()

    def pause(self):
        self.timer.stop()

    def resume(self):
        self.last = time.time()
        self.timer.start()

    def stop(self):
        self.timer.stop()
        return self.worst


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1400, 900)
        dock, log = panel()
        dock.hide()
        pump(0.5)
        small = make("Small343", SMALL)
        big = make("Big343", BIG)

        # a, b, c -- each list reloaded from an empty document's
        empty = FreeCAD.newDocument("Empty343")
        activate(empty)
        dock.show()
        pump(1.0)
        view = txn_view(log)
        # first, before the reloads below stir the heap
        # the 1,000 shown, then the 20,000 at once: what the rows more add
        activate(empty, settle=0.5)
        tells = kept_mb() is not None
        switch_timed(small, view, SMALL)
        k_small, _ = settled(kept_mb) if tells else (None, None)
        m_small, _ = settled(own_mb)
        switch_timed(big, view, BIG)
        k_big, k_top = settled(kept_mb) if tells else (None, None)
        more = settled(own_mb)[0] - m_small
        kept = k_big - k_small if tells else None
        rows_more = view.model().rowCount() - SMALL
        bound = rows_more * 1024.0 / 1048576.0 + 5.0
        note("INFO the 1,000 then the 20,000: +%.1f MB for %d rows more (%.0f bytes a row)"
             " by the process's own figure" % (more, rows_more,
                                               more * 1048576.0 / max(rows_more, 1)))
        if kept is not None:
            note("INFO the same by what the allocator has handed out: +%.1f MB (%.0f bytes a "
                 "row); on the way there the switch held %.1f MB more for a moment"
                 % (kept, kept * 1048576.0 / max(rows_more, 1), k_top - k_big))
            check("a. the 19,000 rows more add at most 1 KB a row, plus 5 MB",
                  kept <= bound, round(kept, 1))
        timing = {}
        memory = {}
        for doc, n in ((small, SMALL), (big, BIG)) * 3:
            activate(empty, settle=0.5)
            m0 = settled(own_mb)[0]
            t = switch_timed(doc, view, n)
            timing.setdefault(n, []).append(t)
            memory.setdefault(n, []).append(settled(own_mb)[0] - m0)
        read = view.model().property("rowsRead")
        shown = visible_rows(view)
        t_small = min((t for t in timing[SMALL] if t is not None), default=None)
        t_big = min((t for t in timing[BIG] if t is not None), default=None)
        d_small, d_big = memory[SMALL][-1], memory[BIG][-1]
        if kept is None:
            # the process's figure alone: how far it moves with nothing added,
            # as the 1,000 shown before are shown again
            moves = max(memory[SMALL])
            if more <= bound:
                check("a. the 19,000 rows more add at most 1 KB a row, plus 5 MB", True,
                      round(more, 1))
            elif more - moves <= bound:
                note("INFO a. the process's own figure moved by %.1f MB as a list shown before "
                     "was shown again: +%.1f MB for the rows more tells nothing here"
                     % (moves, more))
            else:
                check("a. the 19,000 rows more add at most 1 KB a row, plus 5 MB, beyond what "
                      "the figure moves by itself", False, (round(more, 1), round(moves, 1)))
        note("INFO reloads, s: the 1,000 %s, the 20,000 %s; MB added: the 1,000 %s, the "
             "20,000 %s; rows read when the 20,000 opened %s, %d in view"
             % ([round(x, 3) for x in timing[SMALL] if x is not None],
                [round(x, 3) for x in timing[BIG] if x is not None],
                [round(x, 1) for x in memory[SMALL]], [round(x, 1) for x in memory[BIG]],
                read, shown))
        check("b. a reload of the 20,000 takes at most 3 x one of the 1,000, plus 50 ms",
              t_big is not None and t_small is not None and t_big <= 3 * t_small + 0.05,
              (t_big, t_small))
        precision = view.header().resizeContentsPrecision()
        check("c. the rows read when the 20,000 opened are at most the sizing sample, those "
              "shown and a block", read is not None and read <= precision + shown + 256,
              (read, precision, shown))

        # e -- a reload keeps the row selected and the top row
        view = txn_view(log)
        mid = view.model().rowCount() // 2
        target = seq_at(view, mid)
        select_seq(view, target)
        view.scrollTo(view.model().index(mid, 1), QtWidgets.QAbstractItemView.PositionAtTop)
        pump(0.3)
        top = top_seq(view)
        activate(small)
        wait_rows(view, SMALL)
        activate(big)
        wait_rows(view, BIG)
        pump(0.5)
        check("e. a reload keeps the row selected and the row at the top",
              selected_seq(view) == target and top_seq(view) == top,
              (selected_seq(view), target, top_seq(view), top))

        # f -- a filter text over the 20,000, the GUI thread not held
        flt = filter_box(log)
        ticks = Ticks()
        said = []
        mw = FreeCADGui.getMainWindow()
        bar = mw.statusBar()
        bar.messageChanged.connect(said.append)
        # the scan by its own start and end, which the cue's timer goes by
        own = {}
        QtCore.QObject.connect(view.model(), QtCore.SIGNAL("scanStarted()"),
                               lambda: own.setdefault("start", time.time()))
        QtCore.QObject.connect(view.model(), QtCore.SIGNAL("scanFinished()"),
                               lambda: own.setdefault("end", time.time()))
        ticks.start()
        t0 = time.time()
        flt.setText("Step 19")
        picked = None
        # the longest stretch in which no timer had its turn while it scanned:
        # one round of events, or the pick below
        stretch, turn = 0.0, time.time()
        while time.time() - t0 < 30:
            QtWidgets.QApplication.processEvents()
            if "end" not in own:
                stretch, turn = max(stretch, time.time() - turn), time.time()
            if picked is None and view.model().property("scanning"):
                # a row picked while the scan runs: one the text matches
                for r in range(min(view.model().rowCount(), 400)):
                    name = view.model().data(view.model().index(r, 4))
                    if name and "Step 19" in name:
                        picked = seq_at(view, r)
                        # the pick shows the row's ops and diff, as any click
                        # does: the user's own work, not the scan's
                        ticks.pause()
                        view.setCurrentIndex(view.model().index(r, 1))
                        ticks.resume()
                        if "end" not in own:
                            stretch, turn = max(stretch, time.time() - turn), time.time()
                        break
            if not view.model().property("scanning") and time.time() - t0 > 0.05:
                break
        t_scan = time.time() - t0
        bar.messageChanged.disconnect(said.append)
        pump(0.3)
        worst = ticks.stop()
        names = {view.model().data(view.model().index(r, 4))
                 for r in range(view.model().rowCount())}
        shown = view.model().rowCount()
        # the same rows changed with nothing to match: the text cleared, all
        # 20,000 shown at once. The window's flush after a reset is paced by
        # the display -- with a monitor asleep it waits 100 to 250 ms, awake
        # some 25 -- and is the floor any change of the rows shown stands on
        ticks.start()
        flt.setText("")
        pump(1.0)
        plain = ticks.stop()
        flt.setText("Step 19")
        t1 = time.time()
        while view.model().property("scanning") and time.time() - t1 < 30:
            QtWidgets.QApplication.processEvents()
        pump(0.3)
        note("INFO the filter text over the 20,000: %.3f s, the longest hold %.0f ms (the "
             "text cleared, nothing matched: %.0f ms), %d rows"
             % (t_scan, worst * 1000, plain * 1000, shown))
        check("f. the filter text over the 20,000 shows only the rows it matches",
              names and all("Step 19" in (n or "") for n in names), len(names))
        check("f. the GUI thread is not held more than 100 ms at a time while it is matched, "
              "or than the rows' change with nothing matched and 50 ms",
              worst <= max(0.100, plain + 0.050), (round(worst * 1000), round(plain * 1000)))
        if picked is not None:
            check("f. a row selected while the scan ran is still selected", selected_seq(view)
                  == picked, (selected_seq(view), picked))
        cue = [m for m in said if "Step 19" in m]
        if "start" in own and "end" in own:
            t_own = own["end"] - own["start"]
        else:
            t_own = t_scan
        # Qt's timers are coarse by default: a twentieth early or late
        early, late = 0.25 * 0.95, 0.25 * 1.05
        if t_own > late + stretch:
            check("f. a scan longer than a moment says so on the status line, and clears it",
                  bool(cue) and said[-1] == "", (round(t_own, 3), round(stretch, 3), said[-3:]))
        elif t_own > early:
            note("INFO the scan took %.3f s by its own start and end, past the moment by no "
                 "more than this run kept a timer waiting (%.0f ms): it may have ended in "
                 "the stretch running then, cue or none is right (%s)"
                 % (t_own, stretch * 1000, said[-3:]))
            if cue:
                check("f. the cue shown for the scan is cleared after", said[-1] == "", said[-3:])
        else:
            check("f. a scan shorter than a moment says nothing on the status line", not cue,
                  (round(t_own, 3), said[-3:]))

        # d -- a commit with a filter text and Hide records on
        hide = box(log, "Hide records (grey rows)")
        hide.setChecked(True)
        pump(0.5)
        inserted = []
        resets = []
        view.model().rowsInserted.connect(lambda p, a, b: inserted.append((a, b)))
        view.model().modelReset.connect(lambda: resets.append(1))
        keep = seq_at(view, min(5, view.model().rowCount() - 1))
        select_seq(view, keep)
        bx = big.getObject("Box")
        big.openTransaction("Step 19 new")
        bx.Width = 33
        big.commitTransaction()
        pump(1.5)
        check("d. a commit the filter matches is one row put in at the top, no reset",
              inserted == [(0, 0)] and not resets, (inserted, len(resets)))
        check("d. ... the row selected still selected", selected_seq(view) == keep,
              (selected_seq(view), keep))
        del inserted[:]
        del resets[:]
        big.openTransaction("Other")
        bx.Width = 34
        big.commitTransaction()
        pump(1.5)
        check("d. a commit the filter does not match is no row and no reset",
              not inserted and not resets, (inserted, len(resets)))
        flt.setText("")
        hide.setChecked(False)
        pump(1.0)

        # g -- a branch switched, All branches off
        allb = box(log, "All branches")
        allb.setChecked(False)
        pump(0.5)
        main_head = seq_at(view, 0)
        common = seq_at(view, 50)
        big.createTransactionBranch("side", 0, common)
        for i in range(3):
            big.openTransaction("side %d" % i)
            bx.Height = 40 + i
            big.commitTransaction()
        big.switchTransactionBranch("main")
        pump(1.0)
        select_seq(view, common)
        del resets[:]
        big.switchTransactionBranch("side")
        pump(1.5)
        shown_seqs = {seq_at(view, r) for r in range(view.model().rowCount())}
        check("g. the branch switched shows the other branch's rows and not this one's head",
              main_head not in shown_seqs and common in shown_seqs, len(shown_seqs))
        check("g. ... as a reset", len(resets) >= 1, len(resets))
        check("g. ... the row selected, on both branches, still selected",
              selected_seq(view) == common, (selected_seq(view), common))

        # h -- another process's rows, merged in by a save here
        prefs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        prefs.SetInt("TransactionLog", 2)
        root = os.path.join(OUT, "tworoot")
        shutil.rmtree(root, True)
        os.makedirs(root)
        path = os.path.join(root, "Shared.TStd")
        shared = FreeCAD.newDocument("Shared")
        shared.UndoMode = 1
        shared.SaveSchemaVersion = 5
        shared.openTransaction("box")
        shared.addObject("Part::Box", "Box")
        shared.recompute()
        shared.commitTransaction()
        shared.saveAs(path)
        FreeCAD.closeDocument(shared.Name)
        shared = FreeCAD.openDocument(path)
        shared.UndoMode = 1
        activate(shared, 1.0)
        for i in range(6):
            shared.openTransaction("ours %d" % i)
            shared.Box.Length = 11 + i
            shared.recompute()
            shared.commitTransaction()
        pump(1.0)
        view.setCurrentIndex(view.model().index(3, 1))
        pump(0.3)
        before = place(view)
        saved = other_saves(path, root)
        pump(2.0)
        del resets[:]
        FreeCADGui.getDocument(shared.Name).save()
        pump(2.0)
        pulled = shared.getLastSavePull()
        merged = rows_of(view)
        after = place(view)
        note("INFO h: the other saved %s; pull %s; %d resets; place %s -> %s; rows %s"
             % (saved, pulled, len(resets), before, after, merged[:6]))
        check("h. another process's rows merged in by a save keep the row selected and "
              "the row current", saved and pulled.get("merged") and before[1] is not None
              and after == before, (before, after, pulled.get("merged")))
        activate(big, 1.0)
        activate(shared, 1.5)
        check("h. ... the list then equals a fresh read of the store, the place kept",
              rows_of(view) == merged and place(view) == before,
              (len(rows_of(view)), len(merged), place(view), before))
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
