"""A recompute made by workers shows on the status bar's progress bar, and
each worker in its hover display (docs/WorkerProcess.md sec 104).

The bar is fed by a progress source the bar's own poll reads: no sequencer
runs for the workers and nothing pumps the event loop for them. This script
drives itself from timers too -- it never runs the event loop itself -- so
what it measures of the GUI's turns is the GUI's.

A chain of forty Python features (TestWorkerPool._Counted, which a worker
imports), each sleeping 0.25 s, recomputed by Std_Refresh; the worker's
first "ready" delayed 3 s (Workers/DelayFirstReadySeconds, a test's), so
that the wait before anything is made is long enough to be seen, and its
hello 1.5 s (Workers/DelayHelloSeconds, a test's), so that the pool sees it
starting -- nothing counted -- for that long whatever the box: on a fast
one the start alone is over before the bar's first poll. Claims:
  - the recompute is handed to a worker (the precondition);
  - the bar shows within 3 s of the hand-over; while a worker starts it is
    busy, the stage and its seconds named in the status text -- no number
    it does not have;
  - while the worker opens its copy the bar counts the open, the restore's
    own steps as the worker counts them;
  - while the worker makes the chain it counts: a range of the chain's
    length, a value that never goes back, ending at or near its total;
  - its hover display has the document's row and a row for the worker,
    which names the object in hand -- another object a moment later;
  - the GUI's turns go on while the workers work: no gap over 0.5 s
    between a 50 ms timer's ticks before the put-in;
  - the bar goes within 0.6 s of the end, and the result is put in;
  - two documents handed over at once: a row each, the bar's range the sum;
  - one dropped by an edit: the bar goes with it.
On a build without the progress source no stage is named and nothing is
counted while the workers work: those claims fail.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

import TestWorkerPool

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
CHAIN = 40
SLEEP = 0.25


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def theBar():
    mw = FreeCADGui.getMainWindow()
    for bar in mw.findChildren(QtWidgets.QProgressBar):
        if bar.metaObject().className() == "Gui::ProgressBar":
            return bar
    return None


def popupRows():
    """The hover display's rows, as (text, value, maximum)"""
    mw = FreeCADGui.getMainWindow()
    for w in mw.findChildren(QtWidgets.QWidget):
        if not w.isWindow() or not w.isVisible() or w is mw:
            continue
        if not (w.windowFlags() & QtCore.Qt.ToolTip):
            continue
        labels = [c for c in w.children() if isinstance(c, QtWidgets.QLabel)]
        bars = [c for c in w.children() if isinstance(c, QtWidgets.QProgressBar)]
        if labels and len(labels) == len(bars):
            return [(lab.text(), b.value(), b.maximum()) for lab, b in zip(labels, bars)]
    return []


def hover(bar, enter):
    kind = QtCore.QEvent.HoverEnter if enter else QtCore.QEvent.HoverLeave
    p = QtCore.QPointF(5, 5)
    try:
        ev = QtGui.QHoverEvent(kind, p, p, QtCore.QPointF(-1, -1))
    except TypeError:
        ev = QtGui.QHoverEvent(kind, p, QtCore.QPointF(-1, -1))
    QtWidgets.QApplication.sendEvent(bar, ev)


def statusText():
    mw = FreeCADGui.getMainWindow()
    texts = []
    for lab in mw.statusBar().findChildren(QtWidgets.QLabel):
        if lab.isVisible() and lab.text():
            texts.append(lab.text())
    return texts


def chain(doc, n, sleep):
    objs = []
    for i in range(n):
        obj = doc.addObject("App::FeaturePython", "Step%03d" % i)
        TestWorkerPool._Counted(obj)
        obj.Input = 1
        if objs:
            # Read from the one before (a chain: made one after the other),
            # its Input, not its Result: a Result doubled forty times is past
            # an integer property
            obj.setExpression("Input", objs[-1].Name + ".Input")
        objs.append(obj)
    doc.recompute()
    for obj in objs:
        obj.Sleep = sleep
    return objs


def progressOf(pool):
    """The pool's recomputeProgress(); on a build without it, what it can
    say -- running or not, no workers -- so that the claims fail rather than
    the script"""
    get = getattr(pool, "recomputeProgress", None)
    if get:
        return get()
    return {"Running": pool.recomputing(), "Applying": False, "Parts": 0, "Results": 0,
            "Seconds": 0.0, "Workers": []}


def refresh(doc):
    """Std_Refresh on `doc`: made the active document first"""
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.setActiveDocument(doc.Name)
    FreeCADGui.runCommand("Std_Refresh")


class Run:
    def __init__(self):
        self.phase = self.start
        self.timer = QtCore.QTimer()
        self.timer.setInterval(100)
        self.timer.timeout.connect(self.tick)
        self.ticks = []
        self.ticker = QtCore.QTimer()
        self.ticker.setInterval(50)
        self.ticker.timeout.connect(lambda: self.ticks.append(time.time()))
        self.samples = []
        self.until = 0

    def go(self):
        self.timer.start()
        self.ticker.start()

    def tick(self):
        try:
            nxt = self.phase()
            if nxt is not None:
                self.phase = nxt
        except Exception:
            note("ABORT " + traceback.format_exc().replace("\n", " | "))
            self.phase = self.finish

    def sample(self, pools):
        bar = theBar()
        s = {"t": time.time(), "visible": bool(bar and bar.isVisible()),
             "min": bar.minimum() if bar else 0, "max": bar.maximum() if bar else 0,
             "value": bar.value() if bar else 0, "status": statusText(),
             "progress": [progressOf(p) for p in pools]}
        self.samples.append(s)
        return s

    # -- one document, the whole of it
    def start(self):
        WORKERS.RemBool("RecomputeCommand")
        WORKERS.SetFloat("DelayFirstReadySeconds", 3.0)
        WORKERS.SetFloat("DelayHelloSeconds", 1.5)
        self.doc = FreeCAD.newDocument("ProgressChain")
        self.doc.Label = "Progress chain"
        self.objs = chain(self.doc, CHAIN, SLEEP)
        self.pool = FreeCAD.workerPool(self.doc)
        self.settled = time.time()
        return self.settle

    def settle(self):
        """The chain's own recompute here had the bar: gone first, so that
        what shows next is the workers'"""
        bar = theBar()
        if bar and bar.isVisible() and time.time() - self.settled < 10:
            return None
        check("the setup's own bar is gone before the hand-over",
              not (bar and bar.isVisible()), round(time.time() - self.settled, 2))
        self.t0 = time.time()
        refresh(self.doc)
        check("Std_Refresh hands it to a worker", self.pool.recomputing(),
              self.pool.recomputeInfo())
        self.hovers = []
        self.hoverAt = 0
        self.ended = 0
        return self.watch

    def watch(self):
        s = self.sample([self.pool])
        p = s["progress"][0]
        making = [w for w in p["Workers"] if w["Stage"] == "Making" and w["At"]]
        bar = theBar()
        if making and making[0]["Done"] >= 3 and len(self.hovers) < 2 \
                and time.time() - self.hoverAt > 2.0 and bar and bar.isVisible():
            hover(bar, True)
            self.hoverAt = time.time()
            self.pendingHover = True
            return None
        if getattr(self, "pendingHover", False):
            self.hovers.append(popupRows())
            hover(theBar(), False)
            self.pendingHover = False
            return None
        if p["Applying"] and not getattr(self, "applyAt", 0):
            self.applyAt = time.time()
        if not self.pool.recomputing():
            if not self.ended:
                self.ended = time.time()
            if not s["visible"] or time.time() - self.ended > 3.0:
                self.goneAt = time.time()
                return self.judgeOne
        if time.time() - self.t0 > 180:
            note("ABORT the recompute did not end in 180 s")
            return self.finish
        return None

    def judgeOne(self):
        S = self.samples
        import json
        with open(os.path.join(OUT, "samples-one.json"), "w", encoding="utf-8") as f:
            json.dump([dict(s, t=round(s["t"] - self.t0, 2)) for s in S], f, indent=0)
        shown = [s for s in S if s["visible"]]
        first = shown[0]["t"] - self.t0 if shown else None
        check("the bar shows within 3 s of the hand-over",
              first is not None and first <= 3.0, first)

        def stage(s):
            w = s["progress"][0]["Workers"]
            return sorted(set(x["Stage"] for x in w))

        def counted(s):
            return any(x["Stage"] in ("Making", "Opening") and x["Of"] > 0
                       for x in s["progress"][0]["Workers"])

        # The bar is set at its own poll (200 ms), the samples read the pool
        # every 100 ms: a sample is judged by the poll that set the bar, which
        # the status text names -- the bar's range and its text are set
        # together, shown or not yet shown
        def said(s, words):
            return any(t.startswith("Progress chain:") and words in t and " s" in t
                       for t in s["status"])

        def opener(s):
            w = [x for x in s["progress"][0]["Workers"] if x["Stage"] == "Opening"]
            return w[0] if w else None

        S1 = [s for s in S if s["t"] - self.t0 > 0.3 and s["progress"][0]["Running"]]
        # ... and the pool still where that poll saw it: a job sent since
        # (Making, nothing said yet) is the next poll's
        waiting = [s for s in S1 if (said(s, "starting a worker") or said(s, "waiting for a worker")
                                     or said(s, "opening its copy")) and not counted(s)
                   and not any(x["Stage"] == "Making" for x in s["progress"][0]["Workers"])]
        # The worker's hello held 1.5 s: the samples from 0.3 s to about
        # 1.5 s are in the window on any box. Said when it fails: the
        # samples judged, or the first ones there were when none was
        check("... busy while nothing is counted yet, the stage named with its seconds",
              len(waiting) >= 3 and all(s["max"] == 0 for s in waiting),
              (len(waiting),
               [(round(s["t"] - self.t0, 1), s["max"], s["status"][:1], stage(s))
                for s in (waiting or S1)[:4]]))
        opening = [s for s in S1 if said(s, "opening its copy") and opener(s)
                   and opener(s)["Of"] > 0]
        check("while the worker opens its copy the bar counts the open: its restore's "
              "steps, named with its seconds",
              opening and all(s["max"] in (0, opener(s)["Of"]) for s in opening)
              and any(s["max"] == opener(s)["Of"] and 0 <= s["value"] <= opener(s)["Done"]
                      for s in opening),
              [(round(s["t"] - self.t0, 1), s["value"], s["max"], opener(s)["Done"],
                opener(s)["Of"], s["status"][:1]) for s in opening[:3]])

        def making(s):
            return sum(x["Of"] for x in s["progress"][0]["Workers"] if x["Stage"] == "Making")

        counting = [s for s in S1 if said(s, "recomputing in")]
        same = [s for s in counting if making(s) > 0 and s["max"] == making(s)]
        values = [s["value"] for s in same]
        check("while the worker makes the chain the bar counts: the chain's length, "
              "never going back, ending at or near the total",
              same and len(same) >= len(counting) - 2 and same[-1]["max"] >= CHAIN
              and values == sorted(values) and values[-1] >= 0.8 * same[-1]["max"],
              (len(counting), len(same), sorted(set(s["max"] for s in counting)),
               values[:3], values[-3:]))
        rows = [r for r in self.hovers if r]
        objs = []
        for r in rows:
            for text, value, maximum in r:
                if text.startswith("worker ") and "Step" in text:
                    objs.append(text.split(":")[1].split("--")[0].strip())
        check("the hover display: the document's row and the worker's, naming the "
              "object in hand -- another a moment later",
              len(rows) == 2 and all(any(t.startswith("Progress chain:") for t, _, _ in r)
                                     for r in rows)
              and all(any(t.startswith("worker ") for t, _, _ in r) for r in rows)
              and len(objs) == 2 and objs[0] != objs[1],
              rows)
        end = getattr(self, "applyAt", 0) or self.ended
        gaps = [b - a for a, b in zip(self.ticks, self.ticks[1:]) if self.t0 < a < end]
        check("the GUI's turns go on while the worker works: no gap over 0.5 s",
              gaps and max(gaps) < 0.5, round(max(gaps), 3) if gaps else gaps)
        gone = self.goneAt - self.ended if self.ended else None
        info = self.pool.recomputeInfo()
        check("the bar goes within 0.6 s of the end, the result put in",
              gone is not None and gone <= 0.6 and not theBar().isVisible()
              and info["Applied"] == 1
              and not [o for o in self.doc.Objects if "Touched" in o.State
                       or "Invalid" in o.State],
              (gone, theBar().isVisible(), info["Applied"], info["Reason"],
               [o.Name for o in self.doc.Objects if "Touched" in o.State
                or "Invalid" in o.State][:5]))
        WORKERS.RemFloat("DelayFirstReadySeconds")
        WORKERS.RemFloat("DelayHelloSeconds")
        return self.startTwo

    # -- two documents at once
    def startTwo(self):
        self.samples = []
        self.docB = FreeCAD.newDocument("ProgressOther")
        self.docB.Label = "Progress other"
        chain(self.docB, 12, SLEEP)
        for obj in self.doc.Objects:
            obj.Sleep = SLEEP * 1.01
        self.poolB = FreeCAD.workerPool(self.docB)
        self.t0 = time.time()
        refresh(self.doc)
        refresh(self.docB)
        check("two documents handed over at once",
              self.pool.recomputing() and self.poolB.recomputing(),
              (self.pool.recomputeInfo()["Reason"], self.poolB.recomputeInfo()["Reason"]))
        self.twoRows = []
        self.twoRanges = []
        return self.watchTwo

    def watchTwo(self):
        s = self.sample([self.pool, self.poolB])
        both = all(any(w["Stage"] == "Making" and w["Of"] > 0 for w in p["Workers"])
                   for p in s["progress"])
        if both:
            # The bar is set at its own poll: some sample while both count
            # has the range of their sum
            of = sum(w["Of"] for p in s["progress"] for w in p["Workers"]
                     if w["Stage"] == "Making")
            self.twoRanges.append((theBar().maximum(), of))
        if both and not self.twoRows and theBar().isVisible():
            hover(theBar(), True)
            self.twoRows = [None]
            return None
        if self.twoRows == [None]:
            self.twoRows = popupRows()
            hover(theBar(), False)
            return None
        if not self.pool.recomputing() and not self.poolB.recomputing():
            check("... a row each, the bar's range their sum",
                  sum(1 for t, _, _ in self.twoRows if t.startswith("Progress chain:")) == 1
                  and sum(1 for t, _, _ in self.twoRows if t.startswith("Progress other:")) == 1
                  and any(m == of and of >= CHAIN + 12 for m, of in self.twoRanges)
                  and any(t == "Total" and m == CHAIN + 12 for t, _, m in self.twoRows),
                  (sorted(set(self.twoRanges))[-3:], self.twoRows))
            return self.startDrop
        if time.time() - self.t0 > 180:
            note("ABORT two documents did not end in 180 s")
            return self.finish
        return None

    # -- one dropped by an edit
    def startDrop(self):
        for obj in self.doc.Objects:
            obj.Sleep = SLEEP * 1.02
        self.t0 = time.time()
        refresh(self.doc)
        self.edited = 0
        self.ended = 0
        return self.watchDrop

    def watchDrop(self):
        p = progressOf(self.pool)
        making = any(w["Stage"] == "Making" and w["Done"] >= 3 for w in p["Workers"])
        if not hasattr(self.pool, "recomputeProgress"):
            making = time.time() - self.t0 > 3.0  # a build without it: by time
        if not self.edited and making:
            self.objs[0].Input = 5
            self.edited = time.time()
            return None
        if self.edited and not self.pool.recomputing():
            if not self.ended:
                self.ended = time.time()
            if not theBar().isVisible() or time.time() - self.ended > 3.0:
                info = self.pool.recomputeInfo()
                check("one dropped by an edit: the bar goes with it",
                      not theBar().isVisible() and time.time() - self.ended <= 0.6
                      and info["Cancelled"] >= 1,
                      (round(time.time() - self.ended, 2), info["Cancelled"], info["Reason"]))
                return self.finish
        if time.time() - self.t0 > 180:
            note("ABORT the dropped one did not end in 180 s")
            return self.finish
        return None

    def finish(self):
        self.timer.stop()
        self.ticker.stop()
        WORKERS.RemFloat("DelayFirstReadySeconds")
        WORKERS.RemFloat("DelayHelloSeconds")
        WORKERS.RemBool("RecomputeCommand")
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)
        return None


_run = Run()
QtCore.QTimer.singleShot(3000, _run.go)
