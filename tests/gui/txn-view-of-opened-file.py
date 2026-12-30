# SPDX-License-Identifier: LGPL-2.1-or-later
"""The transaction panel says where a step was made in words the user knows (958).

The user, verbatim: "remind me again what does 'another view' mean in transaction panel",
then "find out what could be 'another view' there. I don't have any views open other than the
3d and page". Three steps of their log said it: what a saved document wrote as it was opened,
with the Start page in front.

Files are opened by the Open button of the tool bar, its dialog answered. As the document's tab
comes up something is written to it with no step open, as an add-on's object may. Claims:
  1. opened with the Start page in front, and with another document's drawing page in front:
     that step is stored as made in no view, "all", and the panel says "every view";
  2. a step made by a tool bar's button with the Start page in front is stored "view:start" and
     the panel says "Start page"; one of an older log, "view", still says "another view";
  3. undo by view is as it was: of three steps in the opened document, made in its 3D view, on
     its page and in the 3D view again, Undo on the page takes back the page's and leaves the
     later one; Undo in the 3D view takes the newest, whatever view it was made in.
"""
import os
import sqlite3
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets
from PySide6.QtTest import QTest

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
Qt = QtCore.Qt


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def pump(ms):
    QTest.qWait(ms)


def mw():
    return FreeCADGui.getMainWindow()


class Writes:
    """Writes to the document `name` once, as it becomes the active one"""
    name = None

    def slotActivateDocument(self, doc):
        if self.name and doc.getObject("Box") and doc.Name.startswith(self.name):
            self.name = None
            doc.Box.Label2 = "written as it is opened"


writes = Writes()


def views(doc):
    """The log's rows: seq -> (kind, name, view), as stored"""
    pump(700)
    path = os.path.join(doc.TransientDir, "history", "log.db").replace(os.sep, "/")
    db = sqlite3.connect("file:%s?mode=ro" % path, uri=True)
    try:
        return {r[0]: r[1:] for r in db.execute("select seq, kind, name, view from txn")}
    finally:
        db.close()


def said(seq):
    """The panel's View cell of row `seq`"""
    pump(500)
    for t in mw().findChildren(QtWidgets.QTreeView):
        m = t.model()
        if m is None:
            continue
        heads = [str(m.headerData(c, Qt.Horizontal)) for c in range(m.columnCount())]
        if "Seq" in heads and "View" in heads:
            for r in range(m.rowCount()):
                if str(m.index(r, heads.index("Seq")).data()) == str(seq):
                    return m.index(r, heads.index("View")).data()
    return None


def tool(command):
    """The visible tool bar button of a command"""
    for b in mw().findChildren(QtWidgets.QToolButton):
        a = b.defaultAction()
        if a is not None and a.objectName() == command and b.isVisible():
            return b
    return None


def open_file(path):
    """By the Open button, its dialog answered"""
    def answer():
        d = QtWidgets.QApplication.activeModalWidget()
        if isinstance(d, QtWidgets.QFileDialog):
            d.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(path)
            d.accept()
        else:
            QtCore.QTimer.singleShot(200, answer)

    QtCore.QTimer.singleShot(500, answer)
    QTest.mouseClick(tool("Std_Open"), Qt.LeftButton)
    pump(2500)
    return FreeCAD.ActiveDocument


def front():
    top = mw().findChild(QtWidgets.QMdiArea).activeSubWindow()
    return top.windowTitle() if top is not None else None


def made(name):
    """A document of a box and a page, saved and closed: its file"""
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1
    doc.openTransaction("made")
    doc.addObject("Part::Box", "Box")
    page = doc.addObject("TechDraw::DrawPage", "Page")
    tmpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    tmpl.Template = os.path.join(FreeCAD.getHomePath(), "Mod", "TechDraw", "TDTest",
                                 "TestTemplate.svg")
    page.Template = tmpl
    doc.recompute()
    doc.commitTransaction()
    path = os.path.join(OUT, name + ".TStd")
    doc.saveAs(path)
    pump(500)
    FreeCAD.closeDocument(doc.Name)
    pump(500)
    return path


def opened(what, path):
    before = front()
    writes.name = os.path.splitext(os.path.basename(path))[0]
    doc = open_file(path)
    if not check("%s: the file is opened" % what, doc is not None
                 and os.path.samefile(doc.FileName, path), before):
        return None
    rows = views(doc)
    own = [(s, r) for s, r in sorted(rows.items()) if r[0] == "implicit"]
    note("INFO %s: in front %r; rows %s" % (what, before, rows))
    if check("%s: it wrote a step as it was opened" % what, len(own) >= 1, rows):
        check("1. %s: made in no view" % what, all(r[2] == "all" for _s, r in own), own)
        check("1. %s: the panel says 'every view'" % what, said(own[0][0]) == "every view",
              said(own[0][0]))
    return doc


def by_view(doc):
    """Undo on the page and in the 3D view"""
    gdoc = FreeCADGui.getDocument(doc.Name)
    doc.Page.ViewObject.show()
    pump(1500)
    page = gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")[0]
    three = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]

    def sizes():
        return (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value)

    def undo_in(view):
        mw().setActiveWindow(view)
        pump(600)
        FreeCADGui.runCommand("Std_Undo")
        pump(800)
        return sizes()

    was = sizes()
    for view, prop, value in ((three, "Length", 33), (page, "Width", 44), (three, "Height", 55)):
        mw().setActiveWindow(view)
        pump(600)
        writes_by_button(lambda p=prop, v=value: setattr(doc.Box, p, v), "Set " + prop, doc)
    rows = views(doc)
    last = [rows[s][2] for s in sorted(rows) if rows[s][0] == "user"][-3:]
    check("3. each is stored with its view", last == ["3d", "page:%d" % doc.Page.ID, "3d"], last)
    got = undo_in(page)
    check("3. Undo on the page takes back the page's and leaves the later one",
          got == (33, was[1], 55), got)
    got = undo_in(three)
    check("3. Undo in the 3D view takes the newest", got == (33, was[1], was[2]), got)
    got = undo_in(three)
    check("3. ... and the next before it", got == was, got)


class Step:
    """A command of the row's own on the tool bar: a step by a click"""
    todo = None

    def GetResources(self):
        return {"MenuText": "Row 958", "ToolTip": "Row 958"}

    def IsActive(self):
        return FreeCAD.ActiveDocument is not None

    def Activated(self):
        if self.todo:
            fn, name, doc = self.todo
            self.todo = None
            doc.openTransaction(name)
            fn()
            doc.commitTransaction()


step = Step()


def writes_by_button(fn, name, doc):
    step.todo = (fn, name, doc)
    b = tool("Row958_Step")
    if check("the row's button is there (%s)" % name, b is not None and b.isEnabled()):
        QTest.mouseClick(b, Qt.LeftButton)
        pump(600)


def add_button():
    FreeCADGui.addCommand("Row958_Step", step)

    class Bench(FreeCADGui.Workbench):
        MenuText = "Row 958"

        def Initialize(self):
            self.appendToolbar("Row 958", ["Row958_Step"])

        def GetClassName(self):
            return "Gui::PythonWorkbench"

    globals()["Row958Workbench"] = Bench
    FreeCADGui.addWorkbench(Bench())
    FreeCADGui.activateWorkbench("Bench")
    pump(800)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool(
            "DontUseNativeDialog", True)
        # the row's button is on a workbench of its own, clicked with the page in front too
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/TechDraw/General").SetBool(
            "PageActivatesWorkbench", False)
        for d in mw().findChildren(QtWidgets.QDockWidget):  # it reads the log only when shown
            w = d.widget()
            if w is not None and w.metaObject().className() == "Gui::DockWnd::TransactionLogView":
                d.show()
                d.raise_()
        first, second = made("OpenedFirst"), made("OpenedSecond")
        add_button()
        FreeCADGui.runCommand("Start_Start")
        pump(1500)
        FreeCAD.addDocumentObserver(writes)
        one = opened("the Start page in front", first)
        if one is None:
            return
        # with the Start page in front again, a step in that document
        FreeCADGui.runCommand("Start_Start")
        pump(1000)
        note("INFO in front %r, the active document %s" % (front(), FreeCAD.ActiveDocument.Name))
        writes_by_button(lambda: setattr(one.Box, "Height", 21), "From the Start page", one)
        rows = views(one)
        mine = [s for s in sorted(rows) if rows[s][1] == "From the Start page"]
        if check("2. the step is there", len(mine) == 1, rows):
            check("2. stored as the Start page's", rows[mine[0]][2] == "view:start", rows[mine[0]])
            check("2. the panel says so", said(mine[0]) == "Start page", said(mine[0]))
        one.Page.ViewObject.show()
        pump(1500)
        two = opened("another document's page in front", second)
        if two is not None:
            by_view(two)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        FreeCAD.removeDocumentObserver(writes)
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, mw().close)


QtCore.QTimer.singleShot(2500, run)
