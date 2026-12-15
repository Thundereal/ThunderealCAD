"""A drag in the tree aborts on Esc or another button (register 545, docs/DragAbort.md).

The tree's drag is its own, not a Qt drag: TreeWidget::startDrag installs an
application filter and the drop is made at the left button's release. Esc
ended it; another button's press was swallowed and did not, so the left
release that followed still dropped.

Driven by mouse events sent to the tree's viewport (the drag is ours, so
they reach it as real ones would): a press on an item, moves past the drag
distance, moves over the target, then the gesture under test.

Claims:
  - control: a Part box dragged onto a group and released goes in, one
    undo step;
  - Esc during that drag, then more moves and the left release over the
    group: the group, the selection and the undo list are as at the press;
  - a right press during it (the context menu its release brings, more
    moves, the left release over the group): the same;
  - a middle press during it: the same;
  - a TechDraw view dragged onto a clip, then a right press and the left
    release over the clip: the clip, the page, the view's X/Y and the undo
    list are as at the press.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    tail = (" | %s" % (detail,)) if detail != "" else ""
    note("%s %s%s" % ("PASS" if cond else "FAIL", name, tail))
    return cond


def settle(seconds=0.3):
    end = time.monotonic() + seconds
    while True:
        QtCore.QCoreApplication.processEvents()
        if time.monotonic() >= end:
            break
        time.sleep(0.005)


def the_tree():
    for w in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if w.metaObject().className() == "Gui::TreeWidget" and w.isVisible():
            return w
    raise RuntimeError("no visible tree")


def at(tree, label):
    """the middle of the row labelled so, in the viewport; the item is looked up
    afresh each time and not kept (a kept QTreeWidgetItem wrapper can outlive
    its item)"""
    hits = tree.findItems(label, Qt.MatchExactly | Qt.MatchRecursive, 0)
    if not hits:
        raise RuntimeError("no tree item %r" % label)
    return tree.visualItemRect(hits[0]).center()


def mouse(tree, kind, pos, button, buttons):
    vp = tree.viewport()
    local = QtCore.QPointF(pos)
    glob = QtCore.QPointF(vp.mapToGlobal(pos))
    ev = QtGui.QMouseEvent(kind, local, glob, button, buttons, Qt.NoModifier)
    QtWidgets.QApplication.sendEvent(vp, ev)


def key(widget, k):
    for kind in (QtCore.QEvent.ShortcutOverride, QtCore.QEvent.KeyPress,
                 QtCore.QEvent.KeyRelease):
        QtWidgets.QApplication.sendEvent(widget, QtGui.QKeyEvent(kind, k, Qt.NoModifier))


def walk_to(tree, a, b, buttons, steps=8):
    for i in range(1, steps + 1):
        p = QtCore.QPoint(a.x() + (b.x() - a.x()) * i // steps,
                          a.y() + (b.y() - a.y()) * i // steps)
        mouse(tree, QtCore.QEvent.MouseMove, p, Qt.NoButton, buttons)
        settle(0.02)


def drag(tree, src, dst, abort=None):
    """press on the row src, drag over the row dst, then abort ("esc", "right",
    "middle") or not, more moves, and the left release over dst"""
    FreeCADGui.Selection.clearSelection()
    tree.clearSelection()
    settle(0.2)
    MENUS[0] = 0
    a, b = at(tree, src), at(tree, dst)
    mouse(tree, QtCore.QEvent.MouseButtonPress, a, Qt.LeftButton, Qt.LeftButton)
    settle(0.05)
    far = QtCore.QPoint(a.x() + 3 * QtWidgets.QApplication.startDragDistance(), a.y())
    walk_to(tree, a, far, Qt.LeftButton)
    walk_to(tree, far, b, Qt.LeftButton)
    held = Qt.LeftButton
    if abort == "esc":
        key(QtWidgets.QApplication.focusWidget() or tree, Qt.Key_Escape)
    elif abort in ("right", "middle"):
        other = Qt.RightButton if abort == "right" else Qt.MiddleButton
        held = Qt.LeftButton | other
        mouse(tree, QtCore.QEvent.MouseButtonPress, b, other, held)
        if abort == "right":
            # a menu the event opens runs its own loop: close it from a timer,
            # and say so (an aborted drag's menu should not open at all)
            def close_menus():
                for m in QtWidgets.QApplication.topLevelWidgets():
                    if isinstance(m, QtWidgets.QMenu) and m.isVisible():
                        MENUS[0] += 1
                        m.close()
            QtCore.QTimer.singleShot(300, close_menus)
            QtCore.QTimer.singleShot(1500, close_menus)
            QtWidgets.QApplication.sendEvent(
                tree.viewport(), QtGui.QContextMenuEvent(
                    QtGui.QContextMenuEvent.Mouse, b, tree.viewport().mapToGlobal(b)))
    settle(0.1)
    walk_to(tree, b, QtCore.QPoint(b.x(), b.y() + 2), held, steps=2)
    walk_to(tree, QtCore.QPoint(b.x(), b.y() + 2), b, held, steps=2)
    held = held & ~Qt.LeftButton if abort in ("right", "middle") else Qt.NoButton
    mouse(tree, QtCore.QEvent.MouseButtonRelease, b, Qt.LeftButton, held)
    if abort in ("right", "middle"):
        other = Qt.RightButton if abort == "right" else Qt.MiddleButton
        mouse(tree, QtCore.QEvent.MouseButtonRelease, b, other, Qt.NoButton)
    settle(0.8)
    for m in QtWidgets.QApplication.topLevelWidgets():
        if isinstance(m, QtWidgets.QMenu) and m.isVisible():
            note("  a menu was open after the gesture: closed")
            m.close()


MENUS = [0]


def selected():
    return sorted(o.Name for o in FreeCADGui.Selection.getSelection())


def run():
    try:
        mw = FreeCADGui.getMainWindow()
        mw.showNormal()
        mw.resize(1500, 950)
        settle(0.5)
        doc = FreeCAD.newDocument("TreeDragAbort")
        doc.UndoMode = 1
        doc.openTransaction("Setup")
        box = doc.addObject("Part::Box", "Box")
        grp = doc.addObject("App::DocumentObjectGroup", "Group")
        doc.commitTransaction()
        doc.recompute()
        settle(1.0)
        tree = the_tree()
        tree.expandAll()
        settle(0.3)

        for how in ("esc", "right", "middle"):
            undo0 = list(doc.UndoNames)
            drag(tree, "Box", "Group", how)
            check("Part box onto a group, %s during the drag: the group is as at the press" % how,
                  not grp.Group, [o.Name for o in grp.Group])
            check("  and the undo list", list(doc.UndoNames) == undo0,
                  (doc.UndoNames, undo0))
            sel = selected()
            check("  and the selection is the press's (the box)", sel == ["Box"], sel)
            check("  and no context menu opened", MENUS[0] == 0, MENUS[0])
            if grp.Group:
                FreeCADGui.runCommand("Std_Undo")
                settle(0.5)

        undo0 = len(doc.UndoNames)
        drag(tree, "Box", "Group")
        check("control: released over the group, the box goes in",
              [o.Name for o in grp.Group] == ["Box"], [o.Name for o in grp.Group])
        check("  as one undo step", len(doc.UndoNames) == undo0 + 1, doc.UndoNames)

        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        FreeCADGui.runCommand("TechDraw_PageDefault")
        settle(1.0)
        page = [o for o in doc.Objects if o.TypeId == "TechDraw::DrawPage"][0]
        doc.openTransaction("Setup TD")
        view = doc.addObject("TechDraw::DrawViewPart", "View")
        page.addView(view)
        view.Source = [box]
        view.X, view.Y = 60, 60
        clip = doc.addObject("TechDraw::DrawViewClip", "Clip")
        page.addView(clip)
        doc.commitTransaction()
        doc.recompute()
        settle(1.0)
        tree = the_tree()
        tree.expandAll()
        settle(0.3)
        undo0 = list(doc.UndoNames)
        pviews = [o.Name for o in page.Views]
        drag(tree, "View", "Clip", "right")
        check("TechDraw view onto a clip, right press during the drag: the clip is as at the press",
              not clip.Views, [o.Name for o in clip.Views])
        check("  the page too", [o.Name for o in page.Views] == pviews,
              ([o.Name for o in page.Views], pviews))
        check("  the view's X/Y", (view.X.Value, view.Y.Value) == (60.0, 60.0),
              (view.X.Value, view.Y.Value))
        check("  and the undo list", list(doc.UndoNames) == undo0, (doc.UndoNames, undo0))
        check("  and no context menu opened", MENUS[0] == 0, MENUS[0])
        note("DONE")
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2000, run)
