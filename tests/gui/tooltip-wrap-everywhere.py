"""Every plain-text tooltip is wrapped some 70 characters wide, whatever shows it.

Register 471. The user: the save dialog's tooltips read unnaturally, "there
is no Motion involved, use 'relative placement' instead. format the tooltip
with width limit." Wrapping was opt-in (Gui::wrapToolTip, for the tree, the
DAG view and the documentation tips); a long tip given anywhere else was one
line, as wide as the screen allows. Gui::installToolTipWrapping() now wraps
every plain-text tip at show time; the tip keeps its text.

Claims, in the running application:
  - the save dialog's Shape storage options read in plain words: "Repeated
    parts" names the relative placement and no motion, none of the three
    names motion or tables;
  - its tip, shown by the dialog's own help event, is wrapped: no wider than
    70 'x' of the tooltip font and its frame, three lines or more, the text
    as given;
  - a long tip on a tool bar action of the main window and on a tree item,
    shown by their own help events, likewise;
  - rich text is laid out by Qt as before: no wider than Qt's own size hint
    makes it;
  - the tip of a tree item, shown again at every mouse move within the item
    for a second, stays where it is and stays shown.
Placement at the screen's edges and the reuse of a shown tip are claimed by
ToolTipWrap_tests_run.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))

LONG = (
    "Saves one copy of a part that appears several times, such as the same bolt in "
    "twenty places, with each copy's relative placement, so models with many "
    "identical parts make smaller files that any version opens."
)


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


def limit():
    return 70 * QtGui.QFontMetrics(QtWidgets.QToolTip.font()).horizontalAdvance("x")


def shown_tip():
    for w in QtWidgets.QApplication.topLevelWidgets():
        if w.metaObject().className() == "QTipLabel" and w.isVisible():
            return w
    return None


def hide_tip():
    QtWidgets.QToolTip.hideText()
    end = time.monotonic() + 3
    while shown_tip() is not None and time.monotonic() < end:
        settle(0.05)


def help_at(widget, pos):
    """The widget's own tooltip help event at pos; the tip shown, or None"""
    hide_tip()
    event = QtGui.QHelpEvent(QtCore.QEvent.ToolTip, pos, widget.mapToGlobal(pos))
    QtWidgets.QApplication.sendEvent(widget, event)
    settle(0.3)
    return shown_tip()


def claim_wrapped(what, tip, text):
    if not check("%s: a tip is shown" % what, tip is not None):
        return
    lines = tip.heightForWidth(tip.width()) // max(1, tip.fontMetrics().lineSpacing())
    note("INFO %s: %d px wide (bound %d), %d px high" % (what, tip.width(), limit(), tip.height()))
    check("%s: the tip keeps its text" % what, tip.text() == text, tip.text()[:80])
    check("%s: wrapped" % what, tip.wordWrap())
    check("%s: no wider than the bound and its frame" % what, tip.width() <= limit() + 40,
          tip.width())
    check("%s: three lines or more, every one shown" % what,
          lines >= 3 and tip.height() >= tip.heightForWidth(tip.width()),
          (lines, tip.height(), tip.heightForWidth(tip.width())))


def claim_save_dialog():
    found = {}

    def inspect():
        dialog = None
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QFileDialog) and w.isVisible():
                dialog = w
        if dialog is None:
            found.setdefault("tries", 0)
            found["tries"] += 1
            if found["tries"] < 100:
                QtCore.QTimer.singleShot(100, inspect)
            return
        try:
            boxes = {b.text(): b for b in dialog.findChildren(QtWidgets.QCheckBox)}
            found["tips"] = {k: boxes[k].toolTip() for k in ("2D curves", "Repeated parts",
                                                             "Shared geometry") if k in boxes}
            box = boxes.get("Repeated parts")
            if box is not None:
                tip = help_at(box, box.rect().center())
                found["shown"] = None if tip is None else dict(
                    text=tip.text(), wrap=tip.wordWrap(), width=tip.width(),
                    height=tip.height(), need=tip.heightForWidth(tip.width()),
                    lines=tip.heightForWidth(tip.width())
                    // max(1, tip.fontMetrics().lineSpacing()))
                hide_tip()
        except Exception:
            found["error"] = traceback.format_exc()
        finally:
            dialog.reject()

    FreeCAD.newDocument("SaveTips")
    QtCore.QTimer.singleShot(300, inspect)
    FreeCADGui.runCommand("Std_SaveAs")
    end = time.monotonic() + 30
    while "tips" not in found and "error" not in found and time.monotonic() < end:
        settle(0.1)
    settle(0.5)
    FreeCAD.closeDocument("SaveTips")
    what = "the save dialog"
    if not check("%s: opened and read" % what, "tips" in found, found.get("error", found)):
        return
    tips = found["tips"]
    check("%s: the three Shape storage options are there" % what, len(tips) == 3, sorted(tips))
    check("%s: Repeated parts names the relative placement" % what,
          "relative placement" in tips.get("Repeated parts", ""), tips.get("Repeated parts"))
    plain = [k for k, v in tips.items() if "motion" in v.lower() or "table" in v.lower()]
    check("%s: no option speaks of motion or tables" % what, not plain, plain)
    shown = found.get("shown")
    if not check("%s: Repeated parts shows its tip" % what, shown is not None):
        return
    note("INFO %s: Repeated parts' tip %d px wide (bound %d), %d lines"
         % (what, shown["width"], limit(), shown["lines"]))
    check("%s: the tip keeps its text" % what, shown["text"] == tips.get("Repeated parts"))
    check("%s: the tip is wrapped" % what, shown["wrap"])
    check("%s: no wider than the bound and its frame" % what, shown["width"] <= limit() + 40,
          shown["width"])
    check("%s: three lines or more, every one shown" % what,
          shown["lines"] >= 3 and shown["height"] >= shown["need"], shown)


def claim_tool_bar():
    win = FreeCADGui.getMainWindow()
    bar = QtWidgets.QToolBar("TipTest", win)
    win.addToolBar(bar)
    action = bar.addAction("TipTest")
    action.setToolTip(LONG)
    bar.show()
    settle(0.3)
    try:
        button = bar.widgetForAction(action)
        claim_wrapped("a tool bar action", help_at(button, button.rect().center()), LONG)
    finally:
        hide_tip()
        win.removeToolBar(bar)
        bar.deleteLater()


def tree_with_tip(text):
    model = QtGui.QStandardItemModel()
    item = QtGui.QStandardItem("Repeated parts")
    item.setToolTip(text)
    model.appendRow(item)
    view = QtWidgets.QTreeView()
    view.setModel(model)
    view.setGeometry(200, 200, 400, 300)
    view.show()
    settle(0.5)
    return model, view, view.visualRect(model.index(0, 0))


def claim_tree_item():
    model, view, rect = tree_with_tip(LONG)
    try:
        claim_wrapped("a tree item", help_at(view.viewport(), rect.center()), LONG)
        # Shown again at every move within the item, for a second
        tip = shown_tip()
        if tip is None:
            check("a tree item shown again: a tip is shown", False)
            return
        first = tip.geometry()
        moved = []
        end = time.monotonic() + 1.0
        x = rect.left() + 2
        while time.monotonic() < end:
            x = rect.left() + 2 + (x - rect.left() + 3) % max(4, rect.width() - 4)
            pos = QtCore.QPoint(x, rect.center().y())
            QtWidgets.QApplication.sendEvent(
                view.viewport(),
                QtGui.QHelpEvent(QtCore.QEvent.ToolTip, pos, view.viewport().mapToGlobal(pos)))
            settle(0.05)
            now = shown_tip()
            if now is None or now.geometry() != first:
                moved.append(None if now is None else now.geometry().getRect())
        check("a tree item shown again for a second: the tip stays where it is and shown",
              not moved, moved[:3])
    finally:
        hide_tip()
        view.close()
        view.deleteLater()


def claim_rich_text():
    rich = "<b>Repeated parts</b> " + LONG + " " + LONG
    model, view, rect = tree_with_tip(rich)
    try:
        tip = help_at(view.viewport(), rect.center())
        if not check("rich text: a tip is shown", tip is not None):
            return
        check("rich text: the tip keeps its text", tip.text() == rich)
        check("rich text: laid out by Qt (its size hint, one pixel wider)",
              tip.width() == tip.sizeHint().width() + 1, (tip.width(), tip.sizeHint().width()))
    finally:
        hide_tip()
        view.close()
        view.deleteLater()


def main():
    for claim in (claim_save_dialog, claim_tool_bar, claim_tree_item, claim_rich_text):
        try:
            claim()
        except Exception:
            note("ABORT %s | %s" % (claim.__name__, traceback.format_exc().replace("\n", " | ")))


main()
note("DONE")
QtCore.QTimer.singleShot(500, FreeCADGui.getMainWindow().close)
