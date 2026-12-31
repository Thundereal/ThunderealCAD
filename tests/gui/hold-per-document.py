"""While one document loads, the active view's document goes on refining; and
of two documents filling in at once, the one in front is filled in first.

A load gives every object its first picture before it refines any
(docs/DocumentLoad.md sec 18.11). The question "is a load still building
visuals" was asked of the application, so ANY document's load held EVERY
document's refinements, and the visual drain split each slice evenly
between the documents filling in. The user's ruling (sec 18.15): priority
goes to the active view's document, and to the later opened document's
first pictures ahead of an earlier load's.

- A refinement waits while ITS document has visuals left to build; one of
  a document that is not the active view's waits for any document's as
  well. So what the user is working in refines while another loads behind
  it.
- The drain serves the documents in order -- the active view's first, then
  the later opened -- and each takes what it can use of the slice. One that
  got nothing for a second builds one visual, and stays visibly alive.

What is done, with Render/LevelTolerance at 0.01 so that every solid asks
for its exact mesh, six times over:

  1. `Old` (40 solids of 992 faces) is opened; as its drain ends `New` (80)
     is opened and Old's view made the active one again. Old's refinements
     are landing while New fills in.
  2. The same, New's view left active: Old's refinements wait, as before.
  3. New (here the file `More`, 160: enough of it is left to build when the other
     one is open) is opened and `Small` (20) right after it, Small's view active:
     both fill in at once, Small the later opened.
  4. The same, and New's view made the active one: the active document
     goes ahead of the later opened.
  5. As 2 with `Many` (300) for Old, New opened in the turn after Many's
     first refinement is rebuilt: most others have landed by then, or are
     about to, and what is left of them is their rebuild -- more than get
     through before New builds. A shape of 500 faces or more leaves that to a
     later turn (Render/VisualFillMinFaces). It was held by nothing, and
     Many's went on among New's first pictures (register 938).
  6. The same, and Many is closed while its rebuilds wait.

What is asserted:
  1. the case arose (Old had refinements still to land when New was
     opened, and Old's view was the active one); half or more of those
     left landed while New was loading; none of New's own did;
  2. with New's view active 5 of Old's at most landed while New built its
     visuals (a landing or two get in before the load has parked its
     first visual; counted from New's first, as a file read that takes
     long lets more in before it);
  3. Small was through first, and no later than in case 4 -- where it
     fills in behind New -- with a margin of a quarter or 0.3 s, whichever
     is more. Until register 840 this said that New built few visuals
     while Small filled in (a quarter of Small's 20 at most). That held
     because New could not build: every climb of a 992-face prism, whose
     coarse mesh is its exact mesh (planar faces, straight edges), went to
     a worker to be meshed again, and those re-meshes stood on the same
     pool as New's pre-mesh. With the climb taking the resident mesh, New
     is through at 2.1 to 2.2 s where it took 6.4, and builds in the slices
     Small cannot use -- its visuals waiting for their pre-mesh -- which is
     the drain's rule (sec 18.16); Small is through at 1.6 s where it took
     2.2 to 2.3. What the ruling asks is that the document being filled in
     comes first, and that is what is asserted now. Small's visuals come of
     its pre-meshes, and a helper's call waits where there is no memory for it
     beside the others (docs/WorkerProcess.md sec 126): with most of the 20
     waiting, what is measured is the machine's memory. So the free memory
     and the waits are printed, and with more than WAITS_MOST of them this
     case is not judged, and says so;
  4. with New's view active, New was through first, and Small was not
     yet built when it was. Small does build while New fills in: what the
     document in front cannot use of a slice -- its visuals all waiting
     for a pre-mesh -- is the next one's, and one visual a second keeps
     it alive besides. It built 4 of its 20 in that time while a slice
     was still charged for the frame drawn inside it, which mostly left
     nothing to hand on, and builds 14 or 15 since (docs/DocumentLoad.md
     sec 18.16): New through after 9.8 to 10.7 s where it took 9.7 to
     10.0, Small after 10.5 to 11.7 s where it took 13.0 to 13.3;
  5. where 10 or more of Many's had landed and were not rebuilt when New
     built its first visual, 5 at most were while New built (SKIP where a box
     rebuilds as fast as it lands, so that none wait); every one that landed
     is rebuilt, by itself; and with Many's view shown again all 300 are
     refined, those the plan had taken back meanwhile too. By name: with a GPU
     budget the plan asks for some, takes the asks back and makes them again;
  6. none of Many's was rebuilt after its close, and New refined as ever.

Run through scripts/gui-test.sh (xvfb, isolated configuration, external
timeout). Scored against the tree before the change: see the commit
message.
"""
import ctypes
import math
import os
import re
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
import Part
from PySide import QtCore

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
FILES = {"Old": ("A", 40), "New": ("B", 80), "Small": ("C", 20), "Many": ("D", 300),
         "More": ("E", 160)}
# Each file's solids its own: identical geometry is held once across
# documents (one TShape, docs/DocumentLoad.md sec 18.19), so Small's 20
# were New's first 20 and were meshed as New's -- what the order sequences
# measured was then not the order at all
RADIUS = {"A": 30.0, "B": 31.0, "C": 32.0, "D": 33.0, "E": 34.0}
QUIET = 4.0
# Of the refinements of the document behind, or in front, left as New is opened
# or builds its first visual: twice what may be rebuilt while it builds
LEFT = 10
# Of Small's 20 pre-meshes, the most that may wait for memory with case 3 judged:
# on a Mac of 8 GB with 2.0 to 2.3 GB free 11 to 16 did, and Small was through
# first by 0.3 s or more, six times of six
WAITS_MOST = 16
# Visuals New builds with its view the active one: fewer, and the order shows nothing
BUILT_LEAST = 30

VISUAL = re.compile(r"progressive load (\S+): (\d+) of (\d+) visuals in (\d+) slices")
BUILD = re.compile(r"slow visual build: \S+#([A-Z])\d+\.ViewObject .* drain (\d) pump (\d)")

LEFTOVER = re.compile(r"level rebuild (left for later|run|given up): \S+#(D\d+)\.ViewObject"
                      r"(?: \((.*)\))?")

state = {"done": False, "events": [], "leftover": [], "t0": 0.0, "results": {}}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def path(name):
    return os.path.join(OUT, name + ".FCStd")


def observe(notifier, msg, level):
    now = time.monotonic() - state["t0"]
    m = BUILD.search(msg)
    if m:
        kind = "landing" if m.group(3) == "1" else ("build" if m.group(2) == "1" else None)
        if kind:
            state["events"].append((now, kind, m.group(1)))
        return
    m = VISUAL.search(msg)
    if m:
        state["events"].append((now, "drained", m.group(1)))
        return
    m = LEFTOVER.search(msg)
    if m:
        state["leftover"].append((now, m.group(1), m.group(2), m.group(3)))


def count(kind, letter, t_from, t_to):
    return len([1 for t, k, n in state["events"]
                if k == kind and n == letter and t_from <= t < t_to])


def owed(until):
    """The solids of Many whose refinement has landed by then and whose
    rebuild, left for a later turn, has neither run nor given way to a newer
    one: by name, as a plan may take an ask back and make it again."""
    names = set()
    for t, what, name, why in state["leftover"]:
        if t > until:
            break
        if what == "left for later":
            names.add(name)
        elif what == "run" or why == "a newer rebuild":
            names.discard(name)
    return names


def drained(doc):
    for t, k, n in state["events"]:
        if k == "drained" and n == doc:
            return t
    return None


def last_event():
    return state["events"][-1][0] if state["events"] else 0.0


def now():
    return time.monotonic() - state["t0"]


def wait(cond, then, limit=90.0):
    """Call `then` once cond() is true; give the sequence up after `limit` s."""
    deadline = time.monotonic() + limit

    def tick():
        if state["done"]:
            return
        try:
            if cond():
                then()
                return
            if time.monotonic() > deadline:
                note("ABORT waited %.0f s for %s"
                     % (limit, getattr(cond, "__name__", "a condition")))
                finish()
                return
        except Exception:
            note("ABORT:\n" + traceback.format_exc())
            finish()
            return
        QtCore.QTimer.singleShot(20, tick)

    QtCore.QTimer.singleShot(20, tick)


def activate(doc):
    views = FreeCADGui.getDocument(doc).mdiViewsOfType("Gui::View3DInventor")
    FreeCADGui.getMainWindow().setActiveWindow(views[0])
    QtCore.QCoreApplication.processEvents()


def active_doc():
    return FreeCADGui.ActiveDocument.Document.Name if FreeCADGui.ActiveDocument else None


def start_sequence():
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    QtCore.QCoreApplication.processEvents()
    state["events"] = []
    state["leftover"] = []
    state["t0"] = time.monotonic()


def refine_sequence(key, old_active, then, tries=4, older="Old"):
    """Old settles its drain, New is opened; who refines while New fills in.
    Done again as left_over_sequence is, where a busy box opened New so late
    that most of Old's had landed; then with the file More for Old, which has
    four times as many to land."""
    start_sequence()
    old = FreeCAD.openDocument(path(older)).Name
    letter = FILES[older][0]
    run = {}

    def old_drained():
        return drained(old) is not None

    def open_new():
        run["landed_before"] = count("landing", letter, 0.0, 1e9)
        run["t_new"] = now()
        run["new"] = FreeCAD.openDocument(path("New")).Name
        if old_active:
            activate(old)
        run["active"] = active_doc()
        wait(new_drained, settle)

    def new_drained():
        return drained(run["new"]) is not None

    def settle():
        run["t_new_drained"] = drained(run["new"])
        wait(lambda: now() - last_event() > QUIET, record)

    def record():
        # While New was loading: from its open to its drain's closing
        # line. A landing or two get in at the head of that even where a
        # load holds them, before the load has parked its first visual.
        t0, t1 = run["t_new"], run["t_new_drained"]
        run["t_fill"] = min([t for t, k, n in state["events"] if k == "build" and n == "B"]
                            or [0.0])
        run["old_during"] = count("landing", letter, t0, t1)
        # From New's first visual on: before it New has none left to build,
        # and nothing holds Old -- a file read that takes 3 s (the Windows
        # box) lets Old land several there, all before New built a thing.
        run["old_filling"] = count("landing", letter, run["t_fill"] or t0, t1)
        run["old_after"] = count("landing", letter, t1, 1e9)
        run["new_during"] = count("landing", "B", t0, t1)
        run["new_after"] = count("landing", "B", t1, 1e9)
        run["old_is_active"] = run["active"] == old
        state["results"][key] = run
        note("INFO %s: New opened %.2f s, built visuals from %.2f to %.2f s, active view's "
             "document %s | Old's refinements (%d solids) landed: %d before New was opened, "
             "%d while New loaded, %d after | New's: %d while it loaded, %d after"
             % (key, t0, run["t_fill"], t1, "Old" if run["old_is_active"] else "New",
                FILES[older][1], run["landed_before"],
                run["old_during"], run["old_after"], run["new_during"], run["new_after"]))
        if run["old_during"] + run["old_after"] < LEFT and tries > 1:
            refine_sequence(key, old_active, then, tries - 1, "More")
        else:
            then()

    wait(old_drained, open_new)


def left_over_sequence(key, close_it, then, tries=4):
    """New is opened as Many's refinements land; what is left of them waits.
    Done again, `tries` times in all, where too few were left: how far they
    get before New has its first visual parked is the box's."""
    start_sequence()
    many = FreeCAD.openDocument(path("Many")).Name
    run = {"t_closed": None}

    def first_landed():
        return count("landing", "D", 0.0, 1e9) > 0

    def open_new():
        run["new"] = FreeCAD.openDocument(path("New")).Name
        run["active"] = active_doc()
        wait(new_filling, close if close_it else fill)

    def new_filling():
        return count("build", "B", 0.0, 1e9) > 0

    def close():
        run["before_close"] = count("landing", "D", 0.0, 1e9)
        FreeCAD.closeDocument(many)
        run["t_closed"] = now()
        fill()

    def fill():
        wait(lambda: drained(run["new"]) is not None, settle)

    def settle():
        wait(lambda: now() - last_event() > QUIET, record)

    def record():
        t1 = drained(run["new"])
        run["t_fill"] = min(t for t, k, n in state["events"] if k == "build" and n == "B")
        run["before"] = count("landing", "D", 0.0, run["t_fill"])
        run["filling"] = count("landing", "D", run["t_fill"], t1)
        run["after"] = count("landing", "D", t1, 1e9)
        run["after_close"] = (count("landing", "D", run["t_closed"], 1e9) if close_it else None)
        run["new_after"] = count("landing", "B", t1, 1e9)
        run["owed"] = len(owed(run["t_closed"] if close_it else run["t_fill"]))
        run["lost"] = sorted(owed(1e9))
        run["why"] = sorted({why for _t, _w, _n, why in state["leftover"] if why})
        run["many_is_active"] = run["active"] == many
        state["results"][key] = run
        note("INFO %s: New built visuals from %.2f to %.2f s | Many's rebuilds: %d before, "
             "%d while New built, %d after%s | landed and not rebuilt: %d %s, %d in the "
             "end%s | New's after: %d"
             % (key, run["t_fill"], t1, run["before"], run["filling"], run["after"],
                ", %d after its close" % run["after_close"] if close_it else "",
                run["owed"], "at its close" if close_it else "as New began", len(run["lost"]),
                " (given up: %s)" % ", ".join(run["why"]) if run["why"] else "",
                run["new_after"]))
        if run["owed"] < LEFT and tries > 1:
            left_over_sequence(key, close_it, then, tries - 1)
        elif close_it:
            then()
        else:
            # Gone back to: what the plan took back meanwhile is asked for again
            run["t_shown"] = now()
            activate(many)
            # quiet since the switch: the last event before it is old already
            wait(lambda: now() - max(run["t_shown"], last_event()) > QUIET, shown_again)

    def shown_again():
        run["refined"] = len({n for _t, w, n, _why in state["leftover"] if w == "run"})
        run["lost"] = sorted(owed(1e9))
        since = [t - run["t_shown"] for t, w, _n, _why in state["leftover"]
                 if w == "run" and t >= run["t_shown"]]
        run["took"] = max(since, default=0.0)
        note("INFO %s: Many shown again: %d of its %d solids refined, %d of them after the "
             "switch, the first %.2f s and the last %.2f s after it"
             % (key, run["refined"], FILES["Many"][1], len(since),
                min(since, default=0.0), run["took"]))
        then()

    wait(first_landed, open_new)


def free_mb():
    """What the helpers' calls find free (Base::availableMemory()), in MB; 0: not told"""
    try:
        if sys.platform.startswith("linux"):
            with open("/proc/meminfo", encoding="utf-8") as f:
                return next(int(l.split()[1]) for l in f if l.startswith("MemAvailable")) >> 10
        if sys.platform == "darwin":
            # free, active, inactive, wired; nine counts of 64 bits; purgeable
            lib = ctypes.CDLL(None)
            pages, n = (ctypes.c_uint32 * 64)(), ctypes.c_uint32(38)
            if lib.host_statistics64(lib.mach_host_self(), 4, pages, ctypes.byref(n)):
                return 0
            return (pages[0] + pages[2] + pages[22]) * lib.getpagesize() >> 20
        status = (ctypes.c_uint64 * 8)()
        ctypes.cast(status, ctypes.POINTER(ctypes.c_uint32))[0] = ctypes.sizeof(status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(status)
        return status[2] >> 20
    except Exception:
        return 0


def order_sequence(key, new_active, then, tries=3):
    """New and Small fill in at once; whose visuals are built first. Done again where
    New had built most of its visuals before its view was the active one. New is the file
    More here: Small's open took 5 to 10 s on a busy machine, and 28 to 63 of 80 visuals
    were built in it."""
    start_sequence()
    waited = Part.meshServiceInfo()["Waited"]
    free = [free_mb()]
    new = FreeCAD.openDocument(path("More")).Name
    small = FreeCAD.openDocument(path("Small")).Name
    if new_active:
        activate(new)
    run = {"active": active_doc(), "t_active": now()}

    def both_drained():
        free.append(free_mb())
        return drained(new) is not None and drained(small) is not None

    def record():
        t_new, t_small = drained(new), drained(small)
        first_small = min([t for t, k, n in state["events"] if k == "build" and n == "C"] or [0.0])
        run["t_new"], run["t_small"] = t_new, t_small
        # While Small was filling in, from its first visual to its last
        run["new_while_small"] = count("build", "E", first_small, t_small)
        run["small_built"] = count("build", "C", 0.0, 1e9)
        # While New was filling in, from the moment its view was the active one
        run["small_while_new"] = count("build", "C", run["t_active"], t_new)
        run["new_while_new"] = count("build", "E", run["t_active"], t_new)
        run["new_is_active"] = run["active"] == new
        run["waited"] = Part.meshServiceInfo()["Waited"] - waited
        if new_active and run["new_while_new"] < BUILT_LEAST and tries > 1:
            note("INFO %s: again, New had only %d visuals left to build with its view active"
                 % (key, run["new_while_new"]))
            order_sequence(key, new_active, then, tries - 1)
            return
        state["results"][key] = run
        note("INFO %s: %d MB free at the start, %d at the least; %d calls waited for memory"
             % (key, free[0], min(free), run["waited"]))
        note("INFO %s: active view's document %s | Small filled in by %.2f s, New by %.2f s | "
             "while Small filled in New built %d (Small %d) | while New filled in Small built %d "
             "(New %d)"
             % (key, "New" if run["new_is_active"] else "Small", t_small, t_new,
                run["new_while_small"], run["small_built"], run["small_while_new"],
                run["new_while_new"]))
        then()

    wait(both_drained, lambda: wait(lambda: now() - last_event() > QUIET, record))


def verdict():
    try:
        res = state["results"]
        r = res["1"]
        check("1 the case arose: Old's view is the active one and Old had refinements to land",
              r["old_is_active"] and r["old_during"] + r["old_after"] >= LEFT,
              "%d landed before New was opened, %d after" % (r["landed_before"],
                                                             r["old_during"] + r["old_after"]))
        check("1 the active view's document refines while another document loads",
              r["old_during"] >= 0.5 * (r["old_during"] + r["old_after"]),
              "%d of Old's refinements landed while New loaded, %d after"
              % (r["old_during"], r["old_after"]))
        check("1 the loading document's own refinements wait for its visuals",
              r["new_during"] == 0,
              "%d while it filled in, %d after" % (r["new_during"], r["new_after"]))
        r = res["2"]
        check("2 the case arose: New's view is the active one and Old had refinements to land",
              not r["old_is_active"] and r["old_during"] + r["old_after"] >= LEFT,
              "%d after New was opened" % (r["old_during"] + r["old_after"]))
        check("2 a document in the background waits for the load in front of it",
              r["old_filling"] <= 5, "%d of Old's refinements landed while New built its "
              "visuals, %d from its open" % (r["old_filling"], r["old_during"]))
        r = res["3"]
        check("3 the case arose: Small's view is the active one, and all of Small was built",
              not r["new_is_active"] and r["small_built"] == FILES["Small"][1], r["small_built"])
        alone = res["4"]["t_small"]
        margin = max(0.25 * alone, 0.3)
        first = ("Small filled in by %.2f s, New by %.2f s; New built %d visuals while Small "
                 "built its %d" % (r["t_small"], r["t_new"], r["new_while_small"],
                                   r["small_built"]))
        later = ("Small filled in by %.2f s, by %.2f s behind New in case 4; bound %.2f s"
                 % (r["t_small"], alone, alone + margin))
        if r["waited"] > WAITS_MOST:
            note("INFO 3 not judged: %d of the pre-meshes waited for memory, more than %d; %s; %s"
                 % (r["waited"], WAITS_MOST, first, later))
        else:
            check("3 the later opened document is filled in first",
                  r["t_small"] < r["t_new"], first)
            check("3 the document filled in first is no later for the other one's builds",
                  r["t_small"] <= alone + margin, later)
        r = res["4"]
        check("4 the case arose: New's view is the active one, and it built visuals as such",
              r["new_is_active"] and r["new_while_new"] >= BUILT_LEAST, r["new_while_new"])
        check("4 the active view's document goes ahead of the later opened one",
              r["t_new"] < r["t_small"] and r["small_while_new"] < FILES["Small"][1],
              "Small built %d of its %d visuals while New built its %d; New filled in by %.2f s, "
              "Small by %.2f s" % (r["small_while_new"], r["small_built"], r["new_while_new"],
                                   r["t_new"], r["t_small"]))
        r = res["5"]
        check("5 New's view is the active one", not r["many_is_active"])
        arose = r["owed"] >= LEFT
        if arose:
            check("5 what the landings left to do waits for the load in front",
                  r["filling"] <= 5,
                  "%d waiting as New began, %d of Many's rebuilt while New built its visuals"
                  % (r["owed"], r["filling"]))
        else:
            note("SKIP 5 whether what the landings left to do waits: %d were waiting as New "
                 "began, %d are needed to tell (a box that rebuilds as fast as it lands)"
                 % (r["owed"], LEFT))
        check("5 every landing gets its rebuild, by itself", not r["lost"],
              "%d never came %s" % (len(r["lost"]), r["lost"][:5]))
        check("5 and gone back to, the document refines whole",
              r["refined"] == FILES["Many"][1], "%d of %d" % (r["refined"], FILES["Many"][1]))
        r = res["6"]
        check("6 a document closed meanwhile leaves none behind", r["after_close"] == 0,
              "%d waited at the close, %d rebuilt after" % (r["owed"], r["after_close"]))
        check("6 and the one that loaded refines as ever", r["new_after"] >= FILES["New"][1],
              r["new_after"])
    except Exception:
        note("ABORT verdict:\n" + traceback.format_exc())
    finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


def prism(sides, radius, height):
    """A solid of sides + 2 planar faces: slow to turn into a picture."""
    points = []
    for k in range(sides):
        a = 2 * math.pi * k / sides
        r = radius * (1.0 + 0.2 * math.sin(7 * a))
        points.append(FreeCAD.Vector(r * math.cos(a), r * math.sin(a), 0))
    points.append(points[0])
    return Part.Face(Part.makePolygon(points)).extrude(FreeCAD.Vector(0, 0, height))


def build():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        view = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View")
        view.SetBool("ShowNaviCube", False)
        view.SetBool("UseNavigationAnimations", False)
        render = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
        render.SetBool("ProgressiveLoad", True)
        # Every source asks for its exact mesh, as with the camera close
        render.SetFloat("LevelTolerance", 0.01)
        # The lines that name each rebuild and what ran it
        render.SetBool("LevelDebug", True)
        render.SetInt("LevelSlowBuildMS", 1)
        FreeCAD.setLogLevel("Part", "Log")
        for name, (letter, n) in FILES.items():
            doc = FreeCAD.newDocument(name)
            for i in range(n):
                obj = doc.addObject("Part::Feature", "%s%d" % (letter, i))
                obj.Shape = prism(990, RADIUS[letter] + 0.01 * i, 10)
                obj.Placement.Base = FreeCAD.Vector(90 * (i % 10), 90 * (i // 10), 0)
            doc.recompute()
            FreeCADGui.SendMsgToActiveView("ViewFit")
            QtCore.QCoreApplication.processEvents()
            doc.saveAs(path(name))
            FreeCAD.closeDocument(doc.Name)
        FreeCAD.Console.AttachObserver(observe)
        note("INFO saved: " + ", ".join("%s %d solids" % (k, v[1]) for k, v in FILES.items()))
        # One sequence thrown away: nothing is read off a first open
        refine_sequence("warm", True, lambda: refine_sequence(
            "1", True, lambda: refine_sequence(
                "2", False, lambda: order_sequence(
                    "3", False, lambda: order_sequence(
                        "4", True, lambda: left_over_sequence(
                            "5", False, lambda: left_over_sequence("6", True, verdict)))))))
    except Exception:
        note("ABORT build:\n" + traceback.format_exc())
        finish()


QtCore.QTimer.singleShot(1500, build)
