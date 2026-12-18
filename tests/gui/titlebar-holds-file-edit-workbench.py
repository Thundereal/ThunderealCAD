"""The custom title bar holds the File, Edit and workbench toolbars, and
Classic puts them back where a toolbar starts out (register 353).

The user, 2026-12-10: "I want the default dark and light theme include the
File and Edit toolbar, then the workbench expanded as in my live session now.
And when switch back to classic, those toolbars back to the default
positions". Every theme with the custom title bar gets the same three (the
user: "all of them is fine").

Before: the title bar took one toolbar, the workbench selector, and on the
way out put it back into a slot recorded when it went in
(MainWindow/ToolBars/WorkbenchReturn) -- a start that began with it parked had
no slot, and it landed at the end of the dock.

Claims, state only (no screen grab, no pointer):
  - Dark: File, Edit and Workbench in the title bar's left area, in that
    order, MainWindow/MenuBarLeft saying so, the workbench tab bar shown, all
    three shown;
  - Classic: the three docked at the top, on the first row, in the
    workbench's own order (File before Edit before Workbench), shown, and
    nothing written into MainWindow/ToolBars as switched off;
  - Dark at a width worked out to be under what the three need (File,
    Edit, every workbench tab, the rest of the title bar): no File
    or Edit button in the overflow, the workbench tab bar shows its scroll
    arrows; at 800 px every part of the title bar, the window controls' end
    too, is still inside the window (on Linux the kit hands that end to
    the platform and draws no buttons of its own; where it draws them, the
    same claim covers them);
  - Classic gives File and Edit their size policy back;
  - Dark, Classic, Dark, Classic: the second Classic is the first one;
  - a start with the three already parked (the user's own configuration),
    then Classic: the same default places;
  - a profile from before, with only the workbench toolbar parked: its next
    start moves File and Edit in, in front of it;
  - File dragged out of the title bar after that: it stays out across a
    start and across applying the theme again.

The starts are second programs on made folders of this run (Linux only, as
qt_settings_child.py has it); each is given its own copy of a user.cfg.
"""

import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from freecad import hiddenprocess

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
NAMES = ("File", "Edit", "Workbench")
state = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


# What a start reports, and what this program checks of itself: the same code,
# handed to the second programs as their script.
PROBE = r"""
import FreeCAD, FreeCADGui
from PySide import QtWidgets

def probe():
    mw = FreeCADGui.getMainWindow()
    bars = {}
    for tb in mw.findChildren(QtWidgets.QToolBar):
        name = tb.objectName()
        if name not in ("File", "Edit", "Workbench"):
            continue
        # the real one: a recorded toolbar is pre-created empty, so take the
        # one with buttons if there are two
        if name in bars and not tb.actions():
            continue
        parent = tb.parentWidget()
        area = None
        if parent is mw:
            area = str(mw.toolBarArea(tb)).split(".")[-1]
        index = -1
        if parent is not None and parent.layout() is not None:
            index = parent.layout().indexOf(tb)
        pos = tb.mapTo(mw, tb.rect().topLeft()) if parent is not None else None
        crowded = [a.objectName() or a.text() for a in tb.actions()
                   if a.isVisible() and not a.isSeparator()
                   and (tb.widgetForAction(a) is None or not tb.widgetForAction(a).isVisible())]
        arrows = 0
        for bar in tb.findChildren(QtWidgets.QTabBar):
            arrows += len([b for b in bar.findChildren(QtWidgets.QToolButton) if b.isVisible()])
        bars[name] = {
            "overflow": crowded,
            "tabArrows": arrows,
            "hpolicy": str(tb.sizePolicy().horizontalPolicy()).split(".")[-1],
            "width": tb.width(),
            "parent": parent.objectName() if parent is not None else None,
            "dockArea": area,
            "floating": tb.isFloating(),
            "hidden": tb.isHidden(),
            "index": index,
            # "is not None", not truthiness: QPoint(0, 0) is false in PySide,
            # and a toolbar docked at the window's corner is there -- on macOS,
            # where the menu bar is not in the window, File is.
            "x": pos.x() if pos is not None else None,
            "y": pos.y() if pos is not None else None,
            "break": bool(parent is mw and mw.toolBarBreak(tb)),
        }
    top = []
    for tb in mw.findChildren(QtWidgets.QToolBar):
        if tb.parentWidget() is mw and not tb.isHidden() and not tb.isFloating() \
                and str(mw.toolBarArea(tb)).endswith("TopToolBarArea"):
            p = tb.mapTo(mw, tb.rect().topLeft())
            top.append((p.y(), p.x(), tb.objectName()))
    top.sort()
    left = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/MenuBarLeft")
    off = FreeCAD.ParamGet("User parameter:BaseApp/MainWindow/ToolBars")
    main = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/MainWindow")
    wbs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workbenches")
    # Every shown part of the title bar -- the window buttons where the kit
    # draws its own, the platform's controls where it hands that end over --
    # and whether it lies inside the window.
    buttons = {}
    for bar in mw.findChildren(QtWidgets.QWidget):
        if not bar.metaObject().className().endswith("TitleBarWidget") or not bar.isVisible():
            continue
        for part in bar.children():
            if not isinstance(part, QtWidgets.QWidget) or not part.isVisible() \
                    or part.width() <= 0 or part.height() <= 0:
                continue  # an empty spacer has no place to be in or out
            r = part.rect()
            tl = part.mapTo(mw, r.topLeft())
            br = part.mapTo(mw, r.bottomRight())
            key = "%s:%s@%d" % (part.metaObject().className(), part.objectName(), br.x())
            buttons[key] = mw.rect().contains(tl) and mw.rect().contains(br)
    return {
        "window": [mw.width(), mw.height()],
        "buttons": buttons,
        "bars": bars,
        "top": top,
        "menuBarLeft": {n: left.GetInt(n, -1) for n in ("File", "Edit", "Workbench")},
        "writtenOff": [n for n in ("File", "Edit", "Workbench")
                       if not off.GetBool(n, True)],
        "marker": main.GetBool("TitleBarHoldsFileEdit", False),
        "customTitleBar": main.GetBool("CustomTitleBar", False),
        "tabBar": wbs.GetBool("ShowTabBar", False),
    }
"""
exec(PROBE)  # defines probe() here as well


def in_title_order(report, names=NAMES):
    bars = report["bars"]
    if any(bars.get(n, {}).get("parent") != "MenuBarLeftArea" for n in names):
        return False
    return [bars[n]["index"] for n in names] == sorted(bars[n]["index"] for n in names)


def title_claims(tag, report):
    bars = report["bars"]
    where = {n: (bars.get(n, {}).get("parent"), bars.get(n, {}).get("index")) for n in NAMES}
    check(
        "%s: File, Edit and Workbench in the title bar, in that order" % tag,
        in_title_order(report),
        where,
    )
    check(
        "%s: MenuBarLeft says File, Edit, Workbench" % tag,
        [report["menuBarLeft"][n] for n in NAMES] == sorted(report["menuBarLeft"][n] for n in NAMES)
        and min(report["menuBarLeft"].values()) >= 0,
        report["menuBarLeft"],
    )
    check("%s: the workbench tab bar is shown" % tag, report["tabBar"])
    check(
        "%s: all three shown" % tag,
        all(not bars.get(n, {}).get("hidden", True) for n in NAMES),
        {n: bars.get(n, {}).get("hidden") for n in NAMES},
    )


def first_row(report):
    top = report["top"]
    if not top:
        return set()
    y0 = top[0][0]
    return {name for y, x, name in top if y == y0}


def dock_claims(tag, report):
    bars = report["bars"]
    docked = all(
        str(bars.get(n, {}).get("dockArea")).endswith("TopToolBarArea")
        and not bars.get(n, {}).get("floating")
        for n in NAMES
    )
    where = {n: (bars.get(n, {}).get("parent"), bars.get(n, {}).get("dockArea")) for n in NAMES}
    check("%s: the three docked at the top" % tag, docked, where)
    row = first_row(report)
    check(
        "%s: on the first row" % tag,
        all(n in row for n in NAMES),
        {"first row": sorted(row), "rows": report["top"]},
    )
    xs = [bars.get(n, {}).get("x") for n in NAMES]
    check(
        "%s: in the workbench's order (File, Edit, Workbench)" % tag,
        None not in xs and xs == sorted(xs),
        dict(zip(NAMES, xs)),
    )
    check(
        "%s: all three shown" % tag,
        all(not bars.get(n, {}).get("hidden", True) for n in NAMES),
        {n: bars.get(n, {}).get("hidden") for n in NAMES},
    )
    check(
        "%s: nothing written to MainWindow/ToolBars as off" % tag,
        not report["writtenOff"],
        report["writtenOff"],
    )
    check(
        "%s: MenuBarLeft holds none of them" % tag,
        all(v < 0 for v in report["menuBarLeft"].values()),
        report["menuBarLeft"],
    )


def crowded_width(mw, margin=60):
    """A window width under what the title bar needs to show File, Edit and
    every workbench tab: File and Edit as they are, the tab bar's own
    sizeHint (all its tabs), the rest of the title bar -- the window
    controls, and the menu bar where the kit puts it there -- and the
    window's frame, less a margin. Returns (width, the parts)."""
    bar = next((w for w in mw.findChildren(QtWidgets.QWidget)
                if w.metaObject().className().endswith("TitleBarWidget") and w.isVisible()),
               None)
    left = mw.findChild(QtWidgets.QWidget, "MenuBarLeftArea")
    tbs = {tb.objectName(): tb for tb in mw.findChildren(QtWidgets.QToolBar)
           if tb.objectName() in NAMES and tb.actions()}
    tabs = tbs["Workbench"].findChildren(QtWidgets.QTabBar) if "Workbench" in tbs else []
    parts = {
        "File": tbs["File"].width() if "File" in tbs else 0,
        "Edit": tbs["Edit"].width() if "Edit" in tbs else 0,
        "tabs": max((t.sizeHint().width() for t in tabs), default=0),
        "rest": 0,
        "frame": mw.width() - bar.width() if bar is not None else 0,
    }
    if bar is not None:
        for w in bar.children():
            if isinstance(w, QtWidgets.QWidget) and w.isVisible() and w is not left \
                    and not (left is not None and w.isAncestorOf(left)):
                parts["rest"] += w.width()
    need = sum(parts.values())
    parts["need"] = need
    return max(400, need - margin), parts


def apply(theme):
    ok = FreeCADGui.applyTheme(theme)
    settle(2.0)
    return ok


def layout_of(report):
    """What a second Classic has to repeat: the rows and the order in them"""
    return [(name, y) for y, x, name in report["top"]]


# ---------------------------------------------------------------- the starts

CHILD = PROBE + r"""
import json, os
from PySide import QtCore

STEPS = os.environ["T353_STEPS"].split(",")
REPORT = os.environ["T353_REPORT"]
out = {}

def step(i=0):
    if i >= len(STEPS):
        with open(REPORT, "w", encoding="utf-8") as f:
            json.dump(out, f)
        QtCore.QTimer.singleShot(500, FreeCADGui.getMainWindow().close)
        return
    s = STEPS[i]
    if s != "start":
        FreeCADGui.applyTheme(s)
    QtCore.QTimer.singleShot(2000, lambda: (out.__setitem__(s + str(i), probe()), step(i + 1)))

QtCore.QTimer.singleShot(3000, step)
"""


def program():
    name = FreeCAD.ConfigGet("ExeName")
    for n in (name, "FreeCAD"):
        path = os.path.join(FreeCAD.getHomePath(), "bin", n)
        if os.path.isfile(path):
            return path
    return None


def may_start():
    if sys.platform != "linux":
        return "a second start is made on Linux only (made XDG folders), here " + sys.platform
    if not program():
        return "no program found beside this one"
    return None


def start(label, cfg, steps):
    """A second program on made folders, its user.cfg the given copy.
    Returns {step: report} or {"error": ...}."""
    base = os.path.join(OUT, "start-" + label)
    shutil.rmtree(base, ignore_errors=True)
    made = {}
    for key in ("config", "data", "cache", "home", "user"):
        made[key] = os.path.join(base, key)
        os.makedirs(made[key])
    mine = os.path.join(base, "user.cfg")
    shutil.copy(cfg, mine)
    script = os.path.join(base, "child.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(CHILD)
    report = os.path.join(base, "report.json")
    env = dict(os.environ)
    for key in ("FREECAD_USER_DATA", "FREECAD_USER_TEMP"):
        env.pop(key, None)
    env.update(
        FREECAD_USER_HOME=made["user"],
        XDG_CONFIG_HOME=made["config"],
        XDG_DATA_HOME=made["data"],
        XDG_CACHE_HOME=made["cache"],
        HOME=made["home"],
        T353_STEPS=",".join(steps),
        T353_REPORT=report,
    )
    try:
        done = hiddenprocess.run(
            [program(), "--user-cfg", mine, script],
            env=env,
            capture_output=True,
            text=True,
            timeout=240,
        )
    except subprocess.TimeoutExpired:
        return {"error": "the start did not end in 240 s"}, mine
    try:
        with open(report, encoding="utf-8") as f:
            return json.load(f), mine
    except (OSError, ValueError):
        return {
            "error": "exit %s: %s" % (done.returncode, (done.stderr or done.stdout or "")[-400:])
        }, mine


def group(root, path, make=False):
    """The FCParamGroup at a path of names under Root, in a user.cfg tree."""
    node = root.find("FCParamGroup[@Name='Root']")
    for name in path:
        nxt = node.find("FCParamGroup[@Name='%s']" % name)
        if nxt is None:
            if not make:
                return None
            nxt = ET.SubElement(node, "FCParamGroup", Name=name)
        node = nxt
    return node


def edit_cfg(src, dst, left=None, drop_marker=False):
    """A copy of a user.cfg with MenuBarLeft replaced by `left` (name -> index),
    and the start-up marker taken out."""
    tree = ET.parse(src)
    root = tree.getroot()
    if left is not None:
        g = group(root, ("BaseApp", "MainWindow", "MenuBarLeft"), make=True)
        for e in list(g):
            if e.tag == "FCInt":
                g.remove(e)
        for name, idx in left.items():
            ET.SubElement(g, "FCInt", Name=name, Value=str(idx))
    if drop_marker:
        g = group(root, ("BaseApp", "Preferences", "MainWindow"))
        if g is not None:
            for e in list(g):
                if e.get("Name") == "TitleBarHoldsFileEdit":
                    g.remove(e)
    tree.write(dst, encoding="utf-8", xml_declaration=True)


def saved_cfg(label):
    FreeCAD.saveParameter()
    dst = os.path.join(OUT, "seed-%s.cfg" % label)
    shutil.copy(FreeCAD.ConfigGet("UserParameter"), dst)
    return dst


# ------------------------------------------------------------------ the run


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showMaximized()
        FreeCADGui.activateWorkbench("PartDesignWorkbench")
        settle(1.0)

        docked = probe()["bars"]
        check("Dark applies", apply("Dark"))
        # A width where the three are wider than the title bar gives them,
        # worked out from what they need rather than fixed: 1280 was xvfb's
        # screen, and on the Mac the three fit in 1280 (157 + 195 + 843).
        crowd, parts = crowded_width(mw)
        note("INFO the crowded width: %d px from %s" % (crowd, parts))
        mw.showNormal()
        settle(0.5)
        mw.resize(crowd, mw.height())
        settle(1.5)
        dark = probe()
        title_claims("Dark", dark)

        # There the workbench tab bar gives up the room, and File and Edit
        # keep theirs.
        bars = dark["bars"]
        check(
            "Dark at %d px: no File or Edit button in the overflow" % dark["window"][0],
            not bars.get("File", {}).get("overflow", ["?"])
            and not bars.get("Edit", {}).get("overflow", ["?"]),
            {n: bars.get(n, {}).get("overflow") for n in ("File", "Edit")},
        )
        check(
            "Dark at %d px: the workbench tab bar shows its scroll arrows" % dark["window"][0],
            bars.get("Workbench", {}).get("tabArrows", 0) > 0,
            {n: bars.get(n, {}).get("width") for n in NAMES},
        )

        # The narrow end: File and Edit overflow as any toolbar does rather
        # than push the window buttons out.
        mw.showNormal()
        settle(0.5)
        mw.resize(800, 700)
        settle(1.5)
        narrow = probe()
        check(
            "Dark at %d px: the title bar, its window controls' end too, is inside the window"
            % narrow["window"][0],
            narrow["buttons"] and all(narrow["buttons"].values()),
            narrow["buttons"],
        )
        note(
            "INFO at %d px: %s"
            % (
                narrow["window"][0],
                {
                    n: (
                        narrow["bars"].get(n, {}).get("width"),
                        narrow["bars"].get(n, {}).get("overflow"),
                    )
                    for n in NAMES
                },
            )
        )
        mw.showMaximized()
        settle(1.5)

        check("Classic applies", apply("Classic"))
        first = probe()
        dock_claims("Classic", first)
        check(
            "Classic: File and Edit have their size policy back",
            all(
                first["bars"].get(n, {}).get("hpolicy") == docked.get(n, {}).get("hpolicy")
                for n in ("File", "Edit")
            ),
            {
                n: (docked.get(n, {}).get("hpolicy"), first["bars"].get(n, {}).get("hpolicy"))
                for n in ("File", "Edit")
            },
        )

        apply("Dark")
        apply("Classic")
        second = probe()
        dock_claims("Dark, Classic, Dark, Classic", second)
        check(
            "the second Classic is the first",
            layout_of(second) == layout_of(first),
            {"first": layout_of(first), "second": layout_of(second)},
        )

        why = may_start()
        if why:
            note("SKIP the starts: " + why)
            return
        apply("Dark")
        parked = saved_cfg("parked")

        rep, _ = start("parked", parked, ["start", "Classic"])
        if check("a start with the three parked reports", "error" not in rep, rep.get("error")):
            title_claims("a start with the three parked", rep["start0"])
            dock_claims("that start, then Classic", rep["Classic1"])

        # A profile from before: only the workbench toolbar in the title bar,
        # no marker.
        older = os.path.join(OUT, "seed-older.cfg")
        edit_cfg(parked, older, left={"Workbench": 0}, drop_marker=True)
        rep, after = start("older", older, ["start"])
        if check("an older profile's start reports", "error" not in rep, rep.get("error")):
            title_claims("an older profile's next start", rep["start0"])
            check("that start marks it done", rep["start0"]["marker"])

            # File dragged out of the title bar, in that profile
            out_cfg = os.path.join(OUT, "seed-dragged-out.cfg")
            edit_cfg(after, out_cfg, left={"Edit": 0, "Workbench": 1})
            rep2, _ = start("dragged-out", out_cfg, ["start", "Dark"])
            if check("a start after a drag-out reports", "error" not in rep2, rep2.get("error")):
                for key, tag in (
                    ("start0", "a start after File was dragged out"),
                    ("Dark1", "then Dark applied again"),
                ):
                    bars = rep2[key]["bars"]
                    check(
                        "%s: File stays out of the title bar" % tag,
                        bars.get("File", {}).get("parent") != "MenuBarLeftArea",
                        bars.get("File"),
                    )
                    check(
                        "%s: Edit and Workbench stay in" % tag,
                        in_title_order(rep2[key], ("Edit", "Workbench")),
                        {n: bars.get(n) for n in ("Edit", "Workbench")},
                    )
    except Exception:
        note("FAIL exception | " + traceback.format_exc().replace("\n", " / "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
