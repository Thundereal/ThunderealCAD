"""An overlay panel's stored Sizes: all 0 is read as tabs, a split that names a
size is kept (register 484, part 1).

An overlay panel holding more than one dock window keeps, in its group under
BaseApp/MainWindow/DockWindows, the size each dock has along the panel
(Sizes). A profile whose Sizes were all 0 -- g1pro found "0,0,0,0" for the
bottom panel on a fresh home -- showed every one of its docks at once, the
splitter sharing the room among them ([449,589,398,74] in a 210 px panel),
where a panel shows one dock at a time, its tabs choosing which. And the
panel saved Sizes while it had no room laid out, which is how the zeros got
there.

GT_KIND=zero (GuiOverlaySizesAllZero, seed overlay-sizes-all-zero.user.cfg):
a bottom panel of four docks, Sizes 0,0,0,0.
  - laid out, the panel shows one dock, its current tab's: one dock has room
    along the panel and the others none;
  - what it stores then names that one dock's size: not all 0, one size
    above 0;
  - another tab picked: that dock has the room, and Sizes says so;
    the tab clicked is the current one.
GT_KIND=preset (GuiOverlaySizesPreset, seed overlay-sizes-preset.user.cfg):
the Overlay preset's left (220,220) and bottom (652,652,0) panels. A split
that names a size is the user's own (docs/HandsOnQueue.md entry 183):
  - the bottom panel shows the report view and the Python console side by
    side, within a tenth of each other, the selection view folded;
  - the left panel shows the tree over the property view, both with room;
  - what each stores keeps that split: two sizes above 0 at the bottom, the
    third 0; both above 0 on the left;
  - the preset's Sizes written again while the panel shows one dock alone
    (its group changed, as a theme that names the preset does) put the
    split back.
GT_KIND=order (GuiOverlaySizesOrder, seed overlay-sizes-order.user.cfg):
Widgets name the docks in another order than the main window makes them --
the Python console first -- with 700, 300, 0. Sizes go to the docks by
name, in Widgets' order; by the splitter's index they went to other docks
(a dock named there and made later joins the splitter at its end):
  - the console has the most room, the report view less, about 7 to 3,
    the selection view folded;
  - what is stored says the same, by name.
GT_KIND=runtime (GuiOverlaySizesAtRunTime, no seed): a fresh made home and
Std_DockOverlayAll at run time, as g1pro's manual profile did when it found
"0,0,0,0" (on Windows):
  - no overlay holding more than one dock stores sizes that are all 0
    (nothing stored is fine: the next start shows one dock at a time).
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KIND = os.environ.get("GT_KIND", "zero")
GROUP = "User parameter:BaseApp/MainWindow/DockWindows/"
STEPS = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def settle(ms=600):
    end = time.monotonic() + ms / 1000.0
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def overlay(name):
    for w in mw().findChildren(QtWidgets.QWidget):
        if w.metaObject().className() == "Gui::OverlayTabWidget" and w.objectName() == name:
            return w
    return None


def splitter(name):
    tab = overlay(name)
    for w in (tab.findChildren(QtWidgets.QSplitter) if tab else []):
        return w
    return None


def members(name):
    sp = splitter(name)
    if sp is None:
        return []
    return [sp.widget(i).objectName() for i in range(sp.count())]


def sizes(name):
    sp = splitter(name)
    return list(sp.sizes()) if sp is not None else []


def stored(name):
    text = FreeCAD.ParamGet(GROUP + name).GetString("Sizes")
    return [int(s) for s in text.split(",") if s.strip()]


def positive(values):
    return [i for i, v in enumerate(values) if v > 0]


def wait_settled(name, limit=10.0):
    """Until two looks at the panel's sizes 200 ms apart are the same"""
    begun = time.monotonic()
    last = sizes(name)
    while time.monotonic() - begun < limit:
        settle(200)
        now = sizes(name)
        if now == last:
            return now
        last = now
    return last


def describe(name):
    tab = overlay(name)
    sp = splitter(name)
    return "%s: shown %s, %s, splitter %s, members %r, sizes %r, current %s, stored %r" % (
        name, tab.isVisible() if tab else None,
        tab.geometry().getRect() if tab else None,
        sp.geometry().getRect() if sp else None, members(name), sizes(name),
        tab.currentIndex() if tab else None, stored(name))


def start():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    mw().showNormal()
    mw().resize(1600, 1000)
    settle(1500)
    for name in ("OverlayLeft", "OverlayBottom"):
        wait_settled(name)
        note("INFO " + describe(name))


def zero():
    want = ["Report view", "Python console", "Selection view", "Transaction log"]
    # in whatever order the main window registered them
    if not check("the bottom panel holds the four docks",
                 sorted(members("OverlayBottom")) == sorted(want), members("OverlayBottom")):
        return
    tab = overlay("OverlayBottom")
    now = wait_settled("OverlayBottom")
    check("laid out, the bottom panel shows one dock, its current tab's",
          positive(now) == [tab.currentIndex()], (now, tab.currentIndex()))
    kept = stored("OverlayBottom")
    check("what it stores names that dock's size: not all 0, one above 0",
          len(positive(kept)) == 1, kept)

    other = 2 if tab.currentIndex() != 2 else 1
    # a tab is picked by a click: the overlay lays its docks out on the tab
    # bar's click (tabBarClicked), not on setCurrentIndex()
    bar = tab.tabBar()
    QtTest.QTest.mouseClick(bar, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                            bar.tabRect(other).center())
    now = wait_settled("OverlayBottom")
    kept = stored("OverlayBottom")
    check("another tab picked: that dock has the room, and Sizes says so",
          positive(now) == [other] and positive(kept) == [other], (other, now, kept))
    check("... and the tab clicked is the current one", tab.currentIndex() == other,
          (other, tab.currentIndex()))


def preset():
    now = wait_settled("OverlayBottom")
    want = ["Report view", "Python console", "Selection view"]
    names = members("OverlayBottom")
    if not check("the bottom panel holds the preset's three docks",
                 sorted(names) == sorted(want), names):
        return
    # by name: the splitter's order is the main window's, Sizes follow it
    by = dict(zip(names, now))
    halves = by["Report view"] > 0 and by["Python console"] > 0 \
        and by["Selection view"] == 0 \
        and abs(by["Report view"] - by["Python console"]) \
        <= max(by["Report view"], by["Python console"]) / 10.0
    check("the bottom panel shows the report view and the Python console side by side, "
          "the selection view folded", halves, now)
    left = wait_settled("OverlayLeft")
    check("the left panel shows the tree over the property view, both with room",
          sorted(members("OverlayLeft")) == ["Property view", "Tree view"]
          and positive(left) == [0, 1], (members("OverlayLeft"), left))
    kept = stored("OverlayBottom")
    check("the bottom panel stores its split: two sizes above 0, the third 0",
          len(kept) == 3 and sorted(names[i] for i in positive(kept))
          == ["Python console", "Report view"], (names, kept))
    kept = stored("OverlayLeft")
    check("the left panel stores both sizes above 0", positive(kept) == [0, 1], kept)

    # one dock alone, then the preset written again
    tab = overlay("OverlayBottom")
    bar = tab.tabBar()
    for i in (1, 0):
        QtTest.QTest.mouseClick(bar, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier,
                                bar.tabRect(i).center())
        settle(300)
    alone = wait_settled("OverlayBottom")
    note("INFO a tab picked: sizes %r, stored %r" % (alone, stored("OverlayBottom")))
    # as a theme that names the preset writes it: the dock list and the sizes
    # in that list's order
    grp = FreeCAD.ParamGet(GROUP + "OverlayBottom")
    grp.SetString("Widgets", "Report view,Python console,Selection view,")
    grp.SetString("Sizes", "652,652,0")
    settle(1500)
    now = wait_settled("OverlayBottom")
    names = members("OverlayBottom")
    note("INFO after the preset's Sizes written again: " + describe("OverlayBottom"))
    check("the preset's Sizes written again put the split back",
          len(now) == 3 and sorted(names[i] for i in positive(now))
          == ["Python console", "Report view"]
          and abs(now[names.index("Report view")] - now[names.index("Python console")])
          <= max(now) / 10.0, (alone, names, now))


def order():
    now = wait_settled("OverlayBottom")
    names = members("OverlayBottom")
    if not check("the bottom panel holds the three docks",
                 sorted(names) == ["Python console", "Report view", "Selection view"], names):
        return
    by = dict(zip(names, now))
    note("INFO splitter order %r sizes %r, Widgets %r" % (
        names, now, FreeCAD.ParamGet(GROUP + "OverlayBottom").GetString("Widgets")))
    console, report, selection = by["Python console"], by["Report view"], by["Selection view"]
    check("each size went to the dock named with it: the console 7 to the report "
          "view's 3, the selection view folded",
          selection == 0 and report > 0 and 1.8 < console / float(report) < 3.2, by)
    grp = FreeCAD.ParamGet(GROUP + "OverlayBottom")
    stored_names = [n for n in grp.GetString("Widgets").split(",") if n]
    kept = dict(zip(stored_names, stored("OverlayBottom")))
    check("what is stored says the same, by name",
          kept.get("Selection view") == 0 and kept.get("Report view", 0) > 0
          and 1.8 < kept.get("Python console", 0) / float(kept["Report view"]) < 3.2, kept)


def runtime():
    FreeCADGui.runCommand("Std_DockOverlayAll")
    settle(2500)
    names = ("OverlayLeft", "OverlayRight", "OverlayTop", "OverlayBottom")
    for name in names:
        wait_settled(name)
        note("INFO " + describe(name))
    many = [n for n in names if len(members(n)) > 1]
    if not check("Std_DockOverlayAll put more than one dock in an overlay", bool(many),
                 [(n, members(n)) for n in names]):
        return
    # nothing stored yet is no layout of the user's either, and the next start
    # shows one dock at a time; a list of zeros showed them all at once
    zero = [(n, stored(n)) for n in many if stored(n) and not positive(stored(n))]
    check("no overlay of several docks stores sizes that are all 0", not zero,
          zero or [(n, stored(n)) for n in many])


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def run():
    try:
        while STEPS:
            STEPS.pop(0)()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finish()


STEPS[:] = [start, {"zero": zero, "preset": preset, "order": order,
                   "runtime": runtime}[KIND]]
QtCore.QTimer.singleShot(2500, run)
