# SPDX-License-Identifier: LGPL-2.1-or-later
"""A message shown right after a recompute is not taken away by the progress bar (747).

A recompute runs a progress sequence ("Recompute..."), and the bar's teardown comes a
grace period after the sequence stops (SequencerBar::finishAggregate). The teardown
cleared the status bar's message whatever it was, so a command that said what it had
done right after the recompute lost its message about 0.2 s later. It also cleared
pane 1, which the bar never sets, and that emptied the QStatusBar's own message -- a
Python command's statusBar().showMessage(), the console's text, a pane's info.

Twenty boxes, all touched and recomputed; right after the recompute returns, a message
is shown as a command shows one (MainWindow::showMessage, a long timeout so that its
own timer plays no part), and in a second round as a Python command shows one on the
QStatusBar itself (statusBar().showMessage). Claims:
  - the message is still on the status bar 1 s later;
  - the QStatusBar's message is still there 1 s later;
  - a message that only begins with the bar's own text ("Recompute... done ...") is
    still there 1 s later: the bar takes away its own message, not a look-alike;
  - control: a recompute with nothing shown after it leaves no "Recompute..." there;
  - control: the same message shown with no recompute before it is there 1 s later;
  - control: so is the QStatusBar's, with no recompute before it.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MESSAGE = "Made 20 boxes taller (747)"
BAR_MESSAGE = "Twenty boxes checked (747)"
LOOKALIKE = "Recompute... done, 20 boxes (747)"
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.time() + seconds
    while time.time() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.02)


def mw():
    return FreeCADGui.getMainWindow()


def label_text():
    """The status bar's message: actionLabel once the status bar items have it,
    SB_ActionLabel before"""
    lab = next((w for w in mw().findChildren(QtWidgets.QLabel)
                if w.objectName() in ("actionLabel", "SB_ActionLabel")), None)
    return lab.text() if lab is not None else None


def show(text):
    QtCore.QMetaObject.invokeMethod(mw(), "showMessage", QtCore.Qt.DirectConnection,
                                    QtCore.Q_ARG(str, text), QtCore.Q_ARG(int, 20000))


def bar_text():
    return mw().statusBar().currentMessage()


def recompute(doc, boxes, height):
    for b in boxes:
        b.Height = height
    doc.recompute()


def run():
    try:
        if label_text() is None:
            note("SKIP no status bar message label (actionLabel / SB_ActionLabel)")
            return
        doc = FreeCAD.newDocument("Msg747")
        boxes = [doc.addObject("Part::Box", "Box%d" % i) for i in range(20)]
        doc.recompute()
        settle(1.0)

        # control: the message alone stays
        show(MESSAGE)
        settle(1.0)
        check("control: a message shown with no recompute is there 1 s later",
              label_text() == MESSAGE, repr(label_text()))
        show("")
        settle(0.5)

        # control: the bar's own message goes
        recompute(doc, boxes, 12)
        settle(1.0)
        check("control: a recompute with nothing shown after it leaves no Recompute... there",
              "Recompute" not in (label_text() or ""), repr(label_text()))

        # the claim
        recompute(doc, boxes, 14)
        show(MESSAGE)
        right_after = label_text()
        settle(1.0)
        check("a message shown right after a recompute is there 1 s later",
              label_text() == MESSAGE, "right after %r, 1 s later %r" % (right_after,
                                                                        label_text()))
        show("")
        settle(0.5)

        # a message beginning with the bar's own text is still not the bar's
        recompute(doc, boxes, 15)
        show(LOOKALIKE)
        right_after = label_text()
        settle(1.0)
        check("a message beginning with the bar's text, shown right after a recompute,"
              " is there 1 s later", label_text() == LOOKALIKE,
              "right after %r, 1 s later %r" % (right_after, label_text()))
        show("")
        settle(0.5)

        # the QStatusBar's own message: control, then right after a recompute
        mw().statusBar().showMessage(BAR_MESSAGE, 20000)
        settle(1.0)
        check("control: a QStatusBar message shown with no recompute is there 1 s later",
              bar_text() == BAR_MESSAGE, repr(bar_text()))
        mw().statusBar().clearMessage()
        settle(0.5)
        recompute(doc, boxes, 16)
        mw().statusBar().showMessage(BAR_MESSAGE, 20000)
        right_after = bar_text()
        settle(1.0)
        check("a QStatusBar message shown right after a recompute is there 1 s later",
              bar_text() == BAR_MESSAGE, "right after %r, 1 s later %r" % (right_after,
                                                                          bar_text()))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(3000, run)
