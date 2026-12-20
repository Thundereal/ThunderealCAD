"""An overlaid area's scroll bar stays at its edge while its own panel slides in.

Register 712: GuiOverlayItemOutlineAndHover failed now and then, the hover
bar missing ("the pointer on a row draws a bar there") or the tree's
overlaid scroll bar still shown with the pointer away. The trace showed the
tree's own vertical bar placed in the middle of its rows (x 148 of a
300-wide viewport, at x 63 in another run) while its overlay panel slid in,
and left there until the next layout: OverlayManager::dockRects() counted
the panel the tree sits in as a cover of the tree. At rest the panel spans
the viewport from side to side and the bar keeps its edge, but mid-slide the
viewport is shifted inside the panel, which then covers only its right part
-- a dock on the right, for OverlayScrollBars::place(), which put the bar
just left of it. The pointer coming near that stale place revealed the bar
under it, which took the hover from the rows, and kept it shown past the
test's settle.

Deterministic: the tree's panel is put mid-slide by its own animation
property (OverlayTabWidget::setAnimation, what the slide-in animates), the
tree is resized by a pixel so that the bars are placed again, and the
vertical bar is read. Claims, with every dock overlaid and the tree holding
more rows than it shows:
  - at rest the tree's vertical bar is at its viewport's right edge (the
    control);
  - with its panel half slid in, the same: an area is never covered by its
    own panel.
Covers from other panels still move a bar: GuiOverlayScrollBarsHover
("neither bar stands under a dock").
"""
# gui-test: offscreen-only
# (scripts/gui-test.cmd and gui-test.sh: it holds only on QT_QPA_PLATFORM=offscreen
# and says SKIP elsewhere, so both launchers run it there)
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
TREE = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/TreeView")
DOC = "OwnPanel"
THICK = 10  # OverlayScrollBars' Thickness


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def mw():
    return FreeCADGui.getMainWindow()


def cls(w):
    return w.metaObject().className()


def tree_view():
    for w in QtWidgets.QApplication.allWidgets():
        try:
            if cls(w) == "Gui::TreeWidget" and w.isVisible():
                return w
        except RuntimeError:
            pass
    return None


def overlay_of(w):
    while w is not None:
        if cls(w) == "Gui::OverlayTabWidget":
            return w
        w = w.parentWidget()
    return None


def laid_bar(tree):
    bars = [b for b in tree.findChildren(QtWidgets.QScrollBar)
            if b.objectName() == "OverlayScrollBarV" and b.parent() is tree]
    return bars[0] if bars else None


def placed(tree, bar):
    """Places the bars again (a resize of the area, as a layout does) and
    says where the vertical one is against where its edge is, in the area"""
    tree.resize(tree.width(), tree.height() - 1)
    vp = tree.viewport().geometry()
    edge = vp.left() + vp.width() - THICK
    return bar.geometry(), edge


def run():
    platform = QtGui.QGuiApplication.platformName()
    if platform != "offscreen":
        note("SKIP the platform is %r; this script runs only with QT_QPA_PLATFORM=offscreen"
             % platform)
        return
    TREE.SetBool("HideScrollBar", False)
    mw().showNormal()
    mw().resize(1500, 900)
    settle(500)
    doc = FreeCAD.newDocument(DOC)
    for i in range(1, 61):
        doc.addObject("Part::Box", "Box%02d" % i)
    doc.recompute()
    settle(800)
    tree = tree_view()
    tab = overlay_of(tree) if tree is not None else None
    if tab is None:
        FreeCADGui.runCommand("Std_DockOverlayAll")
        settle(2500)
        tree = tree_view()
        tab = overlay_of(tree) if tree is not None else None
    if not check("the tree view is shown in an overlay", tab is not None):
        return
    bar = laid_bar(tree)
    if not check("the tree has an overlaid vertical scroll bar, and rows to scroll",
                 bar is not None and tree.verticalScrollBar().maximum() > 0,
                 "range %d" % tree.verticalScrollBar().maximum()):
        return

    geo, edge = placed(tree, bar)
    check("at rest the vertical bar is at the viewport's right edge",
          not geo.isEmpty() and geo.x() == edge, "bar %s, edge at x %d" % (geo.getRect(), edge))

    if not check("the panel takes a slide position", tab.setProperty("animation", 0.5)):
        return
    try:
        vp = tree.viewport()
        shifted = vp.mapTo(tab, QtCore.QPoint(0, 0)).x()
        geo, edge = placed(tree, bar)
        check("with its own panel half slid in the vertical bar is still at the viewport's "
              "right edge",
              not geo.isEmpty() and geo.x() == edge,
              "bar %s, edge at x %d; the viewport at x %d in its panel"
              % (geo.getRect(), edge, shifted))
    finally:
        tab.setProperty("animation", 0.0)
        tree.resize(tree.width(), tree.height() + 2)
        settle(300)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    TREE.RemBool("HideScrollBar")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, main)
