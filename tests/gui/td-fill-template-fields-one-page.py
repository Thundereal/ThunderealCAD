"""Update Template Fields and Insert Dimension take the page as every page
command does: the one picked, the only one, the one in front, else they wait
for one (register 656, on 648's page wait).

Update Template Fields (TechDraw_FillTemplateFields, a Python command) went
through every page of the document, its dialog shown for each in turn;
Insert Dimension (TechDraw_Dimension) said "No page" unless a page's window
was the active one. Both now ask DrawGuiUtil::findPage -- the Python
command through TechDrawGui.findPage().

A box; pages P1 and P2, each with a view of it at 1:2, on a template with
editable texts (A4_LandscapeTD), each in a window of its own; the 3D window
in front. A timer answers each window a command opens: a message box is
read and closed, a fill dialog read and confirmed with OK.
Claims, Update Template Fields:
  - nothing picked, the 3D window in front: no dialog, no box, the page
    wait's hint;
  - a click in P2's window: P2's dialog, and no other; OK writes the
    document's author into P2's template, P1's left as it was;
  - P1 picked in the tree: P1's dialog only;
  - P2's window in front, nothing picked: P2's dialog only;
  - both picked: both dialogs, one after the other (register 527's walk over
    the pages picked).
Claims, Insert Dimension (where the command is there -- the smart dimension
tool, register 541):
  - nothing picked, the 3D window in front: no box, the hint;
  - P1's tab clicked (its window brought to the front): the tool starts
    there, its cursor on P1's page;
  - P1's window closed, P1 picked: the window opens, the tool starts in it,
    no undo step.
"""
import glob
import os
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

try:
    from PySide6 import QtTest
except ImportError:
    from PySide2 import QtTest

Qt = QtCore.Qt
OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOC = "FillTemplateOnePage"
FILL = "TechDraw_FillTemplateFields"
DIM = "TechDraw_Dimension"
AUTHOR = "Tester 656"
HINT = "click a drawing page"
OPEN_VIEW = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/OpenView")
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
    "AutoSaveEnabled", False)
SEEN = []
STATE = {"done": False}


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name
         + (" | " + str(detail) if detail else ""))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()
    for _ in range(5):
        QtCore.QCoreApplication.processEvents()


def mw():
    return FreeCADGui.getMainWindow()


def open_window():
    """the visible message box or fill dialog a command has open, if any"""
    w = QtWidgets.QApplication.activeModalWidget()
    if w is not None:
        return w
    for w in QtWidgets.QApplication.topLevelWidgets():
        if not w.isVisible():
            continue
        if isinstance(w, QtWidgets.QMessageBox):
            return w
        if isinstance(w, QtWidgets.QDialog) and w.windowTitle().startswith("Fill Template"):
            return w
    return None


def answer():
    """read and answer the window a command has open, if any; a fill dialog
    is confirmed with OK, anything else closed"""
    try:
        w = open_window()
        if w is None or any(w is a for a in STATE.setdefault("answered", [])):
            return
        STATE["answered"].append(w)
        if isinstance(w, QtWidgets.QMessageBox):
            SEEN.append(("box", w.windowTitle(), w.text()))
            note("INFO a message box: %s | %s" % (w.windowTitle(), w.text()))
            w.done(0)
            return
        title = w.windowTitle()
        if not title.startswith("Fill Template"):
            SEEN.append(("other", title, w.metaObject().className()))
            note("INFO another window: %s %s" % (title, w.metaObject().className()))
            if isinstance(w, QtWidgets.QDialog):
                w.reject()
            else:
                w.close()
            return
        SEEN.append(("dialog", title, ""))
        note("INFO a dialog: %s" % title)
        for box in w.findChildren(QtWidgets.QDialogButtonBox):
            ok = box.button(QtWidgets.QDialogButtonBox.Ok)
            if ok is not None and ok.isEnabled():
                ok.click()
                return
        w.reject()
    except Exception:
        note("ABORT in answer: " + traceback.format_exc().replace("\n", " | "))


def dialogs():
    """the pages a fill dialog was shown for, in order"""
    return [title.split()[-1] for kind, title, _ in SEEN if kind == "dialog"]


def windows():
    return [(kind, title, text) for kind, title, text in SEEN if kind != "dialog"]


def hint():
    """what the status bar's labels show: MainWindow::showMessage writes its
    action label, not QStatusBar's own message"""
    return " | ".join(w.text() for w in mw().statusBar().findChildren(QtWidgets.QLabel)
                      if w.text())


def page_widget(name):
    """page `name`'s window: a visible one first -- a closed one may linger,
    its delete deferred"""
    found = [w for w in mw().findChildren(QtWidgets.QWidget, name)
             if w.metaObject().className() == "TechDrawGui::MDIViewPage"]
    shown = [w for w in found if w.isVisible()]
    return (shown or found or [None])[0]


def viewport(name):
    w = page_widget(name)
    views = w.findChildren(QtWidgets.QGraphicsView) if w else []
    return views[0].viewport() if views else None


def front():
    """the active view, the focus widget's class and its page window, for a check's detail"""
    f = QtWidgets.QApplication.focusWidget()
    page = f
    while page is not None and page.metaObject().className() != "TechDrawGui::MDIViewPage":
        page = page.parentWidget()
    return (str(FreeCADGui.activeView())[:40], f.metaObject().className() if f else None,
            page.objectName() if page is not None else None)


def click_page(name):
    """a left click on an empty corner of page `name`'s window"""
    vp = viewport(name)
    if vp is None:
        return False
    QtTest.QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, QtCore.QPoint(8, 8))
    settle(1500)
    return True


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(150)
    STATE["timer"] = timer
    try:
        OPEN_VIEW.SetString("DocViewTarget", "Tab")
        FreeCADGui.activateWorkbench("TechDrawWorkbench")
        doc = FreeCAD.newDocument(DOC)
        doc.CreatedBy = AUTHOR
        box = doc.addObject("Part::Box", "Box")
        templates = glob.glob(os.path.join(FreeCAD.getResourceDir(), "Mod", "TechDraw",
                                           "Templates", "**", "A4_LandscapeTD.svg"),
                              recursive=True)
        for name in ("P1", "P2"):
            page = doc.addObject("TechDraw::DrawPage", name)
            template = doc.addObject("TechDraw::DrawSVGTemplate", name + "Template")
            if templates:
                template.Template = templates[0]
            page.Template = template
            view = doc.addObject("TechDraw::DrawViewPart", name + "View")
            page.addView(view)
            view.Source = [box]
            view.ScaleType = "Custom"
            view.Scale = 0.5
        doc.recompute()
        settle(1000)
        gdoc = FreeCADGui.getDocument(DOC)
        v3d = gdoc.mdiViewsOfType("Gui::View3DInventor")[0]
        doc.getObject("P1").ViewObject.doubleClicked()
        settle(1500)
        pv1 = gdoc.activeView()
        doc.getObject("P2").ViewObject.doubleClicked()
        settle(1500)
        pv2 = gdoc.activeView()
        if len(gdoc.mdiViewsOfType("TechDrawGui::MDIViewPage")) != 2 or pv1 == pv2:
            note("ABORT the page windows are not both open")
            return
        blank = {n: dict(doc.getObject(n + "Template").EditableTexts) for n in ("P1", "P2")}

        def start(command, front=v3d, picks=()):
            del SEEN[:]
            mw().setActiveWindow(front)
            settle(300)
            FreeCADGui.Selection.clearSelection()
            for n in picks:
                FreeCADGui.Selection.addSelection(DOC, n)
            FreeCADGui.runCommand(command)
            settle(1500)

        # Update Template Fields: nothing picked, the 3D window in front
        start(FILL)
        check("Update Template Fields, nothing picked, the 3D window in front: no dialog, "
              "no box", not SEEN, SEEN)
        check("it waits: the page wait's hint", HINT in hint(), hint())
        check("P2's window clicked", click_page("P2"), front())
        settle(1500)
        check("P2's dialog, and no other", dialogs() == ["P2"] and not windows(), SEEN)
        texts = {n: dict(doc.getObject(n + "Template").EditableTexts) for n in ("P1", "P2")}
        check("OK writes the document's author into P2's template",
              texts["P2"].get("Designed_by_Name") == AUTHOR, texts["P2"].get("Designed_by_Name"))
        check("P1's template is left as it was", texts["P1"] == blank["P1"], texts["P1"])
        check("the hint is gone", HINT not in hint(), hint())

        # P1 picked in the tree
        start(FILL, picks=("P1",))
        check("P1 picked: P1's dialog only", dialogs() == ["P1"] and not windows(), SEEN)

        # P2's window in front, nothing picked
        start(FILL, front=pv2)
        check("P2's window in front: P2's dialog only", dialogs() == ["P2"] and not windows(),
              SEEN)

        # both picked: each in turn
        start(FILL, picks=("P1", "P2"))
        check("both picked: both dialogs, one after the other",
              sorted(dialogs()) == ["P1", "P2"] and not windows(), SEEN)
        check("and no wait", HINT not in hint(), hint())

        # Insert Dimension, where it is there
        if FreeCADGui.Command.get(DIM) is None:
            note("SKIP Insert Dimension: no %s command in this build" % DIM)
        else:
            vp = viewport("P1")
            before = vp.cursor().shape() if vp is not None else None
            start(DIM)
            check("Insert Dimension, nothing picked, the 3D window in front: no box",
                  not SEEN, SEEN)
            check("it waits: the page wait's hint", HINT in hint(), hint())
            # with the 3D window in front, P1's page is behind it: the user
            # clicks P1's tab, which brings its window to the front
            hidden = page_widget("P1") is not None and not page_widget("P1").isVisible()
            mw().setActiveWindow(pv1)
            settle(1500)
            check("P1's tab clicked: P1's window in front", page_widget("P1") is not None
                  and page_widget("P1").isVisible(), (hidden, front()))
            vp = viewport("P1")
            now = vp.cursor().shape() if vp is not None else None
            check("the tool starts on P1: its cursor on P1's page",
                  now is not None and now != before, (before, now, hint()[:120], front()))
            check("no box at any point", not windows(), SEEN)
            QtTest.QTest.keyClick(vp, Qt.Key_Escape)
            settle(500)

            # P1's window closed, P1 picked in the tree: the tool opens it
            # and starts in it, and leaves no undo step
            page_widget("P1").close()
            settle(1500)
            closed = page_widget("P1") is None or not page_widget("P1").isVisible()
            steps = list(doc.UndoNames)
            start(DIM, picks=("P1",))
            vp = viewport("P1")
            now = vp.cursor().shape() if vp is not None else None
            check("P1's window closed, P1 picked: Insert Dimension opens P1's window",
                  closed and vp is not None and page_widget("P1").isVisible(),
                  (closed, front()))
            check("... the tool starts in it: its cursor on P1's page",
                  now is not None and now != before, (before, now, hint()[:120]))
            check("... no undo step, no box", list(doc.UndoNames) == steps and not windows(),
                  (steps, list(doc.UndoNames), SEEN))
            if vp is not None:
                QtTest.QTest.keyClick(vp, Qt.Key_Escape)
                settle(500)
    except Exception:
        note("ABORT:\n" + traceback.format_exc())
    finish()


def finish():
    if STATE["done"]:
        return
    STATE["done"] = True
    if "timer" in STATE:
        STATE["timer"].stop()
    OPEN_VIEW.RemString("DocViewTarget")
    try:
        FreeCADGui.Control.closeDialog()
    except Exception:
        pass
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, QtCore.QCoreApplication.quit)


QtCore.QTimer.singleShot(1500, run)
