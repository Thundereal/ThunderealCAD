"""A PartDesign handle's tip does not come up behind a menu (339; the user:
"Part design on view edit, when right click the handle and the menu is
shown, the tooltip of the handle shows a bit later behind the menu. so the
fix, cancel tooltip timer with any mouse click").

A handle's tip shows once the pointer has rested on it for the style's
delay (Gizmo::restTip(), SH_ToolTip_WakeUpDelay). The wait was cancelled by
another rest or by the pointer leaving the handle, not by a click: a right
click opened the handle's menu while the pointer still rested, and the tip
came up behind it. Now any press -- and a context menu event -- cancels it
(HandleTipFilter, Gizmo::cancelTip()).

A 10 mm PartDesign box, a fillet on Edge1, in edit; an arrow found by
picking the scene and driven through the window, as a hand would. Claims,
state only (the tip label's visibility; the screen is never read):
  - resting on the arrow: no tip at once, a tip after the delay;
  - resting, then a right press before the delay: the menu comes up, and
    no tip shows while it is up, sampled well past the delay;
  - resting, then a left click before the delay: no tip after the delay.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide.QtCore import Qt

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "HandleTipPress"

state = {"done": False, "doc": DOC}
seen_paths = []


def tip_label():
    """The handle's tip: Gui::ToolTip's rounded label (entry 246), shown"""
    for w in QtWidgets.QApplication.allWidgets():
        if w.objectName() == "fc_overlay_tiplabel" and w.isVisible():
            return w
    return None


def tip_shown():
    """A tip up: the handle's rounded label, or Qt's"""
    return tip_label() is not None or QtWidgets.QToolTip.isVisible()


def tip_text():
    w = tip_label()
    if w is not None:
        labels = w.findChildren(QtWidgets.QLabel)
        return labels[0].text() if labels else w.text()
    return QtWidgets.QToolTip.text() if QtWidgets.QToolTip.isVisible() else ""


def tip_hide():
    w = tip_label()
    if w is not None:
        w.hide()
    QtWidgets.QToolTip.hideText()


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
        time.sleep(0.01)


def mw():
    return FreeCADGui.getMainWindow()


def view():
    return FreeCADGui.getDocument(state["doc"]).ActiveView


def viewer_widget():
    return view().graphicsView()


def pick_kind(x, y):
    """What a ray at viewport pixel (x, y) hits first: 'arrow', 'button',
    'other' or None"""
    from pivy import coin

    viewer = view().getViewer()
    region = viewer.getSoRenderManager().getViewportRegion()
    action = coin.SoRayPickAction(region)
    action.setPoint(coin.SbVec2s(int(x), int(y)))
    action.setRadius(1)
    action.apply(viewer.getSoRenderManager().getSceneGraph())
    picked = action.getPickedPoint()
    if picked is None:
        return None
    path = picked.getPath()
    names = [path.getNode(i).getTypeId().getName().getString() for i in range(path.getLength())]
    if len(seen_paths) < 6 and names[-3:] not in [s[-3:] for s in seen_paths]:
        seen_paths.append(names)
    # Coin's own types go without "So": a sphere is "Sphere"
    if any("LinearDragger" in n for n in names):
        return "arrow"
    if names and names[-1] in ("Sphere", "SoSphere"):
        return "button"
    return "other"


def find_pixels(center, reach=70, step=2):
    """Viewport pixels of an arrow and of a root button near `center`"""
    cx, cy = center
    found = {}
    arrows = []
    for r in range(0, reach, step):
        for dx in range(-r, r + 1, step):
            for dy in (-r, r) if abs(dx) != r else range(-r, r + 1, step):
                kind = pick_kind(cx + dx, cy + dy)
                if kind == "button" and kind not in found:
                    found[kind] = (cx + dx, cy + dy)
                elif kind == "arrow":
                    arrows.append((cx + dx, cy + dy))
    # The arrow is a pixel or two wide: the pixel with the most of the arrow
    # around it, so that a click a pixel off is still on it
    best = -1
    for x, y in arrows:
        score = sum(pick_kind(x + i, y + j) == "arrow" for i in (-2, -1, 0, 1, 2)
                    for j in (-2, -1, 0, 1, 2))
        if score > best:
            best = score
            found["arrow"] = (x, y)
    if arrows:
        note("INFO arrow pixels %d, the best with %d of 25 around it" % (len(arrows), best))
    return found


def to_window(x, y):
    """A viewport pixel as a point of the main window"""
    width, height = view().getSize()
    w = viewer_widget()
    local = QtCore.QPoint(int(x), int(height - 1 - y))
    g = w.viewport().mapToGlobal(local) if hasattr(w, "viewport") else w.mapToGlobal(local)
    return mw().mapFromGlobal(g)


def move_to(x, y):
    QtTest.QTest.mouseMove(mw().windowHandle(), to_window(x, y))
    pump(20)


def make(name, edges):
    doc = FreeCAD.newDocument(name)
    body = doc.addObject("PartDesign::Body", "Body")
    box = body.newObject("PartDesign::AdditiveBox", "Box")
    box.Length = box.Width = box.Height = 10
    doc.recompute()
    fillet = body.newObject("PartDesign::Fillet", "Fillet")
    fillet.Base = (box, edges)
    fillet.Radius = 1
    doc.recompute()
    state["doc"] = name
    FreeCADGui.SendMsgToActiveView("ViewFit")
    FreeCADGui.activeDocument().activeView().viewIsometric()
    pump()
    return doc, box, fillet


def away(found):
    """the pointer off the arrow, and no tip left up"""
    x, y = found["arrow"]
    move_to(x + 120, y + 120)
    wait(0.6)
    tip_hide()
    wait(0.2)


def wait(seconds):
    end = time.time() + seconds
    while time.time() < end:
        pump(1)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        mw().activateWindow()
        doc, box, fillet = make(DOC, ["Edge1"])
        gdoc = FreeCADGui.getDocument(DOC)
        gdoc.setEdit(fillet, 0)
        pump(80)
        if not check("the fillet is in edit", gdoc.getInEdit() is not None):
            return
        edge = box.Shape.getElement("Edge1")
        middle = edge.valueAt((edge.FirstParameter + edge.LastParameter) / 2)
        found = find_pixels(view().getPointOnViewport(middle))
        if not check("an arrow is found by picking", "arrow" in found, found):
            return
        delay = QtWidgets.QApplication.style().styleHint(QtWidgets.QStyle.SH_ToolTip_WakeUpDelay)
        note("INFO the style's tip delay: %d ms" % delay)
        win = mw().windowHandle()
        at = to_window(*found["arrow"])

        # resting: the tip comes after the delay
        away(found)
        QtTest.QTest.mouseMove(win, at)
        pump(3)
        early = tip_shown()
        wait(delay / 1000.0 + 0.8)
        check("resting on the arrow: no tip at once, a tip after the delay",
              not early and tip_shown(), (early, tip_shown(), tip_text()))

        # resting, a right press before the delay: no tip behind the menu
        away(found)
        seen = {"menu": False, "tips": [], "ticks": 0}

        def sample():
            menus = [w for w in QtWidgets.QApplication.topLevelWidgets()
                     if isinstance(w, QtWidgets.QMenu) and w.isVisible()]
            if menus:
                seen["menu"] = True
                seen["tips"].append(tip_shown())
            seen["ticks"] += 1
            # well past the delay since the rest began, then the menu goes
            if seen["ticks"] * 100 < delay + 1200:
                QtCore.QTimer.singleShot(100, sample)
            else:
                for m in menus:
                    m.close()

        QtTest.QTest.mouseMove(win, at)
        pump(3)
        QtCore.QTimer.singleShot(100, sample)
        QtTest.QTest.mousePress(win, Qt.RightButton, Qt.NoModifier, at)
        pump(3)
        QtTest.QTest.mouseRelease(win, Qt.RightButton, Qt.NoModifier, at)
        wait(delay / 1000.0 + 1.6)
        note("INFO with the menu up, the tip every 100 ms: %s" % seen["tips"])
        check("a right press before the delay: the handle's menu comes up", seen["menu"])
        check("a right press before the delay: no tip while the menu is up",
              seen["menu"] and not any(seen["tips"]), seen["tips"])

        # resting, a left click before the delay: no tip after it
        away(found)
        QtTest.QTest.mouseMove(win, at)
        pump(3)
        QtTest.QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, at)
        pump(3)
        QtTest.QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, at)
        wait(delay / 1000.0 + 0.8)
        check("a left click before the delay: no tip after it", not tip_shown(), tip_text())
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        try:
            FreeCADGui.getDocument(name).resetEdit()
        except Exception:
            pass
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
