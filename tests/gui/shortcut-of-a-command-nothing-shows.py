"""A command that no menu and no toolbar shows answers the key the user gave it.

Register 1247. A command had its action, which hears the key, from the menu or
toolbar that showed it. Customize > Keyboard and the omni search take a key for
any command, and the key did nothing for one that is shown nowhere.

Claims:
  - Std_SelectDependents, shown nowhere, answers a key given in an earlier
    session (this row's user.cfg) and, given another, that one and the first no
    more;
  - it still does in another workbench;
  - with the same key given to Std_SelectDependentsRecursive, shown nowhere
    too, the one given it last runs; with the order changed, the other; never
    both;
  - a key with a command that a toolbar shows goes by the same order;
  - cleared or reset, the key does nothing;
  - a workbench's command answers while its workbench is active and is silent
    in another one: there it could be in the way of that one's;
  - the omni search's editor and Customize > Keyboard say where a workbench's
    command works, in one line, and nothing for one of the program's own.
"""
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6.QtTest import QTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt
EARLIER, KEY = "Alt+Shift+F9", "Alt+Shift+F8"
DIRECT, ALL = "Std_SelectDependents", "Std_SelectDependentsRecursive"
RUNS = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


class Tool:
    def __init__(self, name):
        self.name = name

    def GetResources(self):
        return {"MenuText": self.name, "ToolTip": self.name}

    def IsActive(self):
        return True

    def Activated(self, *_args):
        RUNS.append(self.name)


class ProbeWorkbench(FreeCADGui.Workbench):
    MenuText = "Probing"
    ToolTip = "Probing"

    def Initialize(self):
        self.appendToolbar("Probing", ["Probe_Tool"])

    def GetClassName(self):
        return "Gui::PythonWorkbench"


def command(name):
    return FreeCADGui.Command.get(name)


def shown_nowhere(name):
    return not any(isinstance(o, QtWidgets.QWidget) and o is not FreeCADGui.getMainWindow()
                   for a in command(name).getAction() or [] for o in a.associatedObjects())


def press(sequence):
    """The key, with the outer cut selected: what is selected then, and what ran"""
    doc = FreeCAD.ActiveDocument
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(doc.getObject("Outer"))
    QTest.qWait(600)  # what can run now is seen to a moment after
    del RUNS[:]
    viewport = FreeCADGui.activeDocument().activeView().graphicsView()
    viewport.setFocus()
    combined = QtGui.QKeySequence(sequence)[0]
    QTest.keyClick(viewport, combined.key(), combined.keyboardModifiers())
    QTest.qWait(500)
    return sorted(s.Object.Name for s in FreeCADGui.Selection.getSelectionEx()), list(RUNS)


NOTHING = (["Outer"], [])
DIRECT_ONES = (["Ball", "Inner"], [])
ALL_ONES = (["Ball", "Box", "Hole", "Inner", "Outer"], [])


def hide(box):
    """On X11 the going of the window is heard a while later, and would hide
    a box shown again by then"""
    box.hide()
    QTest.qWait(600)


def said_in_the_search(name):
    """The editor's line on where `name` works; None without an editor"""
    named = {w.objectName(): w for w in QtWidgets.QApplication.allWidgets() if w.objectName()}
    if "OmniSearchBox" in named:
        hide(named["OmniSearchBox"])
    FreeCADGui.runCommand("Std_OmniSearch")
    QTest.qWait(600)
    named = {w.objectName(): w for w in QtWidgets.QApplication.allWidgets() if w.objectName()}
    edit = named["OmniSearchEdit"]
    edit.setText("/cmd " + name)
    edit.textEdited.emit("/cmd " + name)
    QTest.qWait(600)
    view = next(w for w in QtWidgets.QApplication.topLevelWidgets()
                if isinstance(w, QtWidgets.QAbstractItemView) and w.isVisible())
    r = view.visualRect(view.currentIndex())
    QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier,
                     QtCore.QPoint(r.right() - 12, r.center().y()))
    QTest.qWait(400)
    line = next((w for w in QtWidgets.QApplication.allWidgets()
                 if w.objectName() == "OmniShortcutPlace"), None)
    text = None if line is None else line.text() if line.isVisible() else ""
    if line is not None:
        line.window().grab().save(os.path.join(OUT, "search-%s.png" % name))
    hide(named["OmniSearchBox"])
    return text


def said_in_customize(names):
    FreeCADGui.runCommand("Std_DlgCustomize")
    QTest.qWait(1000)
    page = next(w for w in QtWidgets.QApplication.allWidgets()
                if w.metaObject().className() == "Gui::Dialog::DlgCustomKeyboardImp")
    next(w for w in QtWidgets.QApplication.allWidgets()
         if w.objectName() == "Gui__Dialog__TabWidget").setCurrentWidget(page)
    part = {w.objectName(): w for w in page.findChildren(QtWidgets.QWidget) if w.objectName()}
    combo, tree, line = part["categoryBox"], part["commandTreeWidget"], part.get("labelPlace")
    combo.setCurrentIndex(combo.count() - 1)  # All
    combo.activated.emit(combo.currentIndex())
    QTest.qWait(1500)
    said = []
    for name in names:
        for i in range(tree.topLevelItemCount()):
            if bytes(tree.topLevelItem(i).data(1, Qt.UserRole)).decode() == name:
                tree.setCurrentItem(tree.topLevelItem(i))
                QTest.qWait(300)
                said.append(None if line is None else line.text() if line.isVisible() else "")
                page.window().grab().save(os.path.join(OUT, "customize-%s.png" % name))
                break
        else:
            said.append("not listed")
    page.window().close()
    QTest.qWait(500)
    return said


def run():
    try:
        doc = FreeCAD.newDocument("Loose")
        for kind, name in (("Box", "Box"), ("Cylinder", "Hole"), ("Sphere", "Ball")):
            doc.addObject("Part::" + kind, name)
        inner = doc.addObject("Part::Cut", "Inner")
        inner.Base, inner.Tool = doc.Box, doc.Hole
        outer = doc.addObject("Part::Cut", "Outer")
        outer.Base, outer.Tool = inner, doc.Ball
        doc.recompute()
        FreeCADGui.activateWorkbench("PartWorkbench")
        QTest.qWait(800)
        check("no menu and no toolbar shows the two commands",
              shown_nowhere(DIRECT) and shown_nowhere(ALL))

        got = press(EARLIER)
        check("a key given in an earlier session runs the command", got == DIRECT_ONES, got)
        command(DIRECT).setShortcut(KEY)
        got = press(KEY)
        check("a key given now does", got == DIRECT_ONES, got)
        got = press(EARLIER)
        check("the key it had before does nothing more", got == NOTHING, got)

        command(ALL).setShortcut(KEY)
        got = press(KEY)
        check("two commands with the key: the one given it last runs, alone",
              got == ALL_ONES, got)
        command(DIRECT).setShortcut("")
        command(DIRECT).setShortcut(KEY)
        got = press(KEY)
        check("given it again, the other one runs, alone", got == DIRECT_ONES, got)
        command(ALL).setShortcut("")
        got = press(KEY)
        check("the key cleared for one: the other still has it", got == DIRECT_ONES, got)

        FreeCADGui.addCommand("Probe_Tool", Tool("Probe_Tool"))
        FreeCADGui.addWorkbench(ProbeWorkbench())
        FreeCADGui.activateWorkbench("ProbeWorkbench")
        QTest.qWait(800)
        got = press(KEY)
        check("in another workbench it runs too", got == DIRECT_ONES, got)
        command("Probe_Tool").setShortcut(KEY)
        got = press(KEY)
        check("a command a toolbar shows, given the key last, runs, alone",
              got == (["Outer"], ["Probe_Tool"]), got)
        command(DIRECT).setShortcut("")
        command(DIRECT).setShortcut(KEY)
        got = press(KEY)
        check("the one shown nowhere, given it last, runs before the toolbar's, alone",
              got == DIRECT_ONES, got)
        command(DIRECT).resetShortcut()
        got = press(KEY)
        check("reset, it leaves the key to the toolbar's", got == (["Outer"], ["Probe_Tool"]), got)

        FreeCADGui.activateWorkbench("PartWorkbench")
        QTest.qWait(800)
        got = press(KEY)
        check("a workbench's command is silent in another one", got == NOTHING, got)
        command(DIRECT).setShortcut(KEY)
        got = press(KEY)
        check("where a command of the program's own with the key runs", got == DIRECT_ONES, got)
        command(DIRECT).setShortcut("")
        got = press(KEY)
        check("cleared, the key does nothing", got == NOTHING, got)
        command("Probe_Tool").resetShortcut()

        text = said_in_the_search("Probe_Tool")
        check("the search's editor says where a workbench's command works",
              text is not None and "Probing" in text, text)
        text = said_in_the_search(DIRECT)
        check("and nothing for one of the program's own", text == "", text)
        said = said_in_customize(["Probe_Tool", DIRECT])
        check("Customize > Keyboard says the same", said[0] is not None and "Probing" in said[0]
              and said[1] == "", said)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
