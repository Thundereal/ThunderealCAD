"""A Qt warning in a logging category of its own is not a notification.

Qt and the libraries under it log what concerns their own internals in named
categories -- qt.qpa.wayland, qt.text.font.db, qt.svg and the like -- and
FreeCAD's Qt message handler (Gui/Application.cpp, messageHandler) passed
every warning and critical on to Console().Warning() and Error(), which the
notification area shows the user as if FreeCAD had something to say. A
categorized message now goes out as a developer warning or error: the Report
view and the log still have it, word for word, and the notification area
leaves it out unless the developer subscriptions in its preferences are on.
A plain qWarning() or qCritical(), in the "default" category, is still a
warning or an error for the user.

Claims, with the developer subscriptions off as they are by default:
  - a plain qWarning() and a plain qCritical() are in the notification area;
  - a qCWarning() and a qCCritical() of a category of their own are not;
  - all four are in the Report view, the categorized two after their
    category in parentheses, as before;
  - with the developer warning subscription on, a categorized warning is in
    the notification area after all.

The notification area keeps its items in a list it moves into its tree only
when its menu is about to show; the test emits that signal, reads the tree,
and emits the one for the menu hiding, as a click and a click away would.
"""
import os
import traceback
import uuid

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
AREA = "User parameter:BaseApp/Preferences/NotificationArea"
STEPS = []
S = {}
TAG = uuid.uuid4().hex[:8]
# QLoggingCategory keeps the char pointer it is given, and PySide gives it
# the str's own bytes (it takes no bytes): the str is held for the process,
# or a freed one leaves the category named by whatever string reuses its
# memory -- "()" and "(incrementalencoder)" on the mini
CAT_NAME = "gt.test.category"
CAT = QtCore.QLoggingCategory(CAT_NAME)


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def mw():
    return FreeCADGui.getMainWindow()


def area():
    return mw().findChild(QtWidgets.QPushButton, "notificationArea")


def report():
    view = mw().findChild(QtWidgets.QTextEdit, "Report view")
    return view.toPlainText() if view else ""


def notified():
    """The messages in the notification area, as its menu would show them."""
    menu = area().menu()
    menu.aboutToShow.emit()
    tree = menu.findChild(QtWidgets.QTreeWidget)
    texts = []
    for i in range(tree.topLevelItemCount() if tree else 0):
        texts.append(tree.topLevelItem(i).text(2))
    menu.aboutToHide.emit()
    return texts


def text(name):
    return "Gt%s %s" % (name, TAG)


def start():
    assert FreeCAD.getUserConfigDir().startswith(os.environ["FREECAD_USER_HOME"])
    group = FreeCAD.ParamGet(AREA)
    subs = (group.GetBool("DeveloperWarningSubscriptionEnabled", False),
            group.GetBool("DeveloperErrorSubscriptionEnabled", False))
    check("the developer subscriptions are off", subs == (False, False), subs)
    check("the notification area is there", area() is not None)
    # strings made and held across the messages: the memory of any string
    # freed since the category was made is in use when its name is read
    S["churn"] = [("identifier%05d" % i) for i in range(50000)]
    QtCore.qWarning(text("PlainWarning"))
    QtCore.qCritical(text("PlainCritical"))
    QtCore.qCWarning(CAT, text("CategorizedWarning"))
    QtCore.qCCritical(CAT, text("CategorizedCritical"))


def read():
    got = notified()
    mine = [t for t in got if TAG in t]
    note("INFO this test's notifications: %s" % mine)
    for name in ("PlainWarning", "PlainCritical"):
        check("a %s is in the notification area" % name,
              any(text(name) in t for t in mine))
    for name in ("CategorizedWarning", "CategorizedCritical"):
        check("a %s is not in the notification area" % name,
              not any(text(name) in t for t in mine))
    rep = report()
    S.pop("churn", None)
    check("all four are in the Report view, the categorized ones after their category",
          text("PlainWarning") in rep and text("PlainCritical") in rep
          and "(gt.test.category) " + text("CategorizedWarning") in rep
          and "(gt.test.category) " + text("CategorizedCritical") in rep,
          [l for l in rep.splitlines() if TAG in l])
    FreeCAD.ParamGet(AREA).SetBool("DeveloperWarningSubscriptionEnabled", True)
    QtCore.qCWarning(CAT, text("SubscribedWarning"))


def subscribed():
    try:
        check("with the developer warning subscription on, a categorized warning is notified",
              any(text("SubscribedWarning") in t for t in notified()))
    finally:
        FreeCAD.ParamGet(AREA).RemBool("DeveloperWarningSubscriptionEnabled")


def finish():
    note("DONE")
    QtCore.QTimer.singleShot(300, mw().close)


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
        STEPS[:] = []
    # the area takes a message on a later pass of the event loop, and shows
    # it when its inhibit timer runs out
    QtCore.QTimer.singleShot(2000, advance)


STEPS[:] = [start, read, subscribed]
QtCore.QTimer.singleShot(3000, advance)
