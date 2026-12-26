"""An object deleted while its own edit ends (register 1157).

A CAM operation just made, its panel open: Cancel took it back, the edit's end without it (Shift+Esc then)
crashed the program. An edit mode that takes its object back as the edit ends
deletes it inside unsetEdit(), and the ending edit went on with the view
provider that was gone: the document was off the application's list of
documents in edit by then, which is where the deletion looked for it.

Claims:
  - a CAM Profile just made, its edit ended without OK or Cancel, by "Finish editing"
    in the tree's menu and by closing the document: the program goes on, the
    operation is gone as after Cancel, no panel is left, and the next one can
    be made;
  - any object whose unsetEdit() deletes it, with undo on and off, ended in the
    same three ways: nothing is said to be out of edit that is not there any
    more (slotResetEdit), and the document is out of edit;
  - the same where the object is another document's, edited through a link;
  - the link the edit went through deleted as the edit ends: the edit's
    description (InEditInfo) names no deleted link;
  - an assembly's edit, which asks to come back after the one that interrupts
    it: it comes back, and does not where that one deletes the assembly;
  - the other document closed as the edit of its object ends;
  - an object just made and in edit, the step that made it taken back, as Cancel
    does: the next edit, of another object, ends as any does (register 1170).

GT_ONLY names the scenarios to run, by a part of their names.
"""

import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ONLY = [s for s in os.environ.get("GT_ONLY", "").split(",") if s]
WAYS = ("the edit's end", "the tree's menu", "closing the document")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


class Heard:
    """What the edits' ends say: the object, whether it is in a document, and
    the edit's own description at that moment"""

    def __init__(self):
        self.ended = []

    def slotResetEdit(self, vobj):
        try:
            name = vobj.Object.Name
            there = vobj.Object.Document.getObject(name) is not None
        except Exception:  # deleted already: it has no name to give
            name, there = None, False
        infos = []
        for each in list(FreeCAD.listDocuments()):
            info = FreeCADGui.getDocument(each).InEditInfo
            if info:
                infos.append(info[0].Name)
        self.ended.append((name, there, infos))


class Data:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, _obj):
        pass

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class Look:
    """An edit mode with no panel; LEAVE[object's name] is done as it ends"""

    def __init__(self, vobj):
        vobj.Proxy = self

    def setEdit(self, _vobj, _mode=0):
        return True

    def unsetEdit(self, vobj, _mode=0):
        act = LEAVE.pop(vobj.Object.Name, None)
        if act:
            act()
        return True

    def dumps(self):
        return None

    def loads(self, _state):
        return None


LEAVE = {}


def new_document(name, undo=True):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1 if undo else 0
    return doc


def new_object(doc, name):
    obj = doc.addObject("App::FeaturePython", name)
    Data(obj)
    Look(obj.ViewObject)
    return obj


def in_edit(doc):
    vp = FreeCADGui.getDocument(doc.Name).getInEdit()
    if vp is None:
        return None
    # an assembly's view provider names no object
    return vp.Object.Name if hasattr(vp, "Object") else "an assembly"


def finish_from_tree(obj):
    """The tree's own menu on the object's row, "Finish editing" picked"""
    picked = []
    seen = []

    def pick():
        menu = QtWidgets.QApplication.activePopupWidget()
        if menu is None:
            return
        seen.extend(a.text() for a in menu.actions())
        for action in menu.actions():
            if action.text() == "Finish editing" and action.isEnabled():
                picked.append(action.text())
                menu.setActiveAction(action)
                QtWidgets.QApplication.sendEvent(
                    menu,
                    QtGui.QKeyEvent(
                        QtCore.QEvent.KeyPress, QtCore.Qt.Key_Return, QtCore.Qt.NoModifier
                    ),
                )
                return
        menu.close()

    for tree in FreeCADGui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if not tree.isVisible():
            continue
        for item in tree.findItems(obj.Label, QtCore.Qt.MatchExactly | QtCore.Qt.MatchRecursive, 0):
            # its own entries are for a selected row
            FreeCADGui.Selection.clearSelection()
            FreeCADGui.Selection.addSelection(obj)
            tree.scrollToItem(item)
            settle(0.4)
            at = tree.visualItemRect(item).center()
            QtCore.QTimer.singleShot(400, pick)
            QtWidgets.QApplication.sendEvent(
                tree.viewport(),
                QtGui.QContextMenuEvent(
                    QtGui.QContextMenuEvent.Mouse, at, tree.viewport().mapToGlobal(at)
                ),
            )
            settle(0.6)
            if picked:
                return True
    return seen


def end_edit(way, doc, obj):
    if way == "the edit's end":
        FreeCADGui.getDocument(doc.Name).resetEdit()
    elif way == "the tree's menu":
        seen = finish_from_tree(obj)
        if seen is not True:
            check("the tree's menu has Finish editing", False, seen)
    else:
        FreeCAD.closeDocument(doc.Name)
    settle(0.5)


def is_open(name):
    return name in FreeCAD.listDocuments()


def close(*names):
    LEAVE.clear()
    for name in names:
        if is_open(name):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
    settle(0.2)


def press_cancel():
    for box in FreeCADGui.getMainWindow().findChildren(QtWidgets.QDialogButtonBox):
        button = box.button(QtWidgets.QDialogButtonBox.Cancel)
        if button is not None and button.isVisible():
            button.click()
            break
    settle(0.5)


def cam_operation():
    import Path.Main.Gui.Job as PathJobGui
    import Path.Main.Job as PathJob

    FreeCADGui.activateWorkbench("CAMWorkbench")
    settle(1)
    for way in ("Cancel",) + WAYS:
        doc = new_document("Cam")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        job = PathJob.Create("Job", [box], None)
        job.ViewObject.Proxy = PathJobGui.ViewProvider(job.ViewObject)
        doc.recompute()
        settle(0.3)
        FreeCADGui.runCommand("CAM_Profile", 0)
        settle(1)
        name = "a new CAM Profile, %s" % way
        if not check(
            name + ": in edit with its panel first",
            in_edit(doc) == "Profile" and bool(FreeCADGui.Control.activeDialog()),
            in_edit(doc),
        ):
            close("Cam")
            continue
        note("INFO now " + name)
        if way == "Cancel":
            press_cancel()
        else:
            end_edit(way, doc, doc.getObject("Profile"))
        check(name + ": no panel is left", not FreeCADGui.Control.activeDialog())
        if way == WAYS[2]:
            check(name + ": it is closed", not is_open("Cam"))
        else:
            check(
                name + ": it is gone and nothing is in edit",
                doc.getObject("Profile") is None and in_edit(doc) is None,
                (doc.getObject("Profile"), in_edit(doc)),
            )
            FreeCADGui.runCommand("CAM_Profile", 0)
            settle(1)
            made = in_edit(doc)
            check(name + ": the next one is made", bool(made) and "Profile" in made, made)
            press_cancel()
        close("Cam")


def deletes_itself(undo):
    for way in WAYS:
        doc = new_document("Own", undo)
        obj = new_object(doc, "Thing")
        doc.recompute()
        settle(0.2)
        name = "an object that deletes itself, undo %s, %s" % ("on" if undo else "off", way)
        FreeCADGui.getDocument("Own").setEdit(obj, 0)
        if not check(name + ": in edit first", in_edit(doc) == "Thing", in_edit(doc)):
            close("Own")
            continue
        LEAVE["Thing"] = lambda: FreeCAD.getDocument("Own").removeObject("Thing")
        HEARD.ended = []
        note("INFO now " + name)
        end_edit(way, doc, obj)
        check(
            name + ": no end is said of an object that is gone",
            all(there for _n, there, _i in HEARD.ended),
            HEARD.ended,
        )
        if way == WAYS[2]:
            check(name + ": it is closed", not is_open("Own"))
        else:
            check(
                name + ": it is gone and nothing is in edit",
                doc.getObject("Thing") is None and in_edit(doc) is None,
                in_edit(doc),
            )
        close("Own")


def through_a_link(undo):
    """The edit is the document's with the link, the object another's"""
    for way in WAYS:
        far = new_document("Far", undo)
        obj = new_object(far, "Thing")
        near = new_document("Near", undo)
        link = near.addObject("App::Link", "Link")
        link.LinkedObject = obj
        # a link into a document never saved outlives its object with undo off
        for doc in (far, near):
            doc.saveAs(os.path.join(OUT, doc.Name + ".FCStd"))
        near.recompute()
        settle(0.2)
        name = "another document's object through a link, undo %s, %s" % (
            "on" if undo else "off",
            way,
        )
        FreeCADGui.getDocument("Near").setEdit(link, 0)
        if not check(name + ": in edit first", in_edit(near) == "Thing", in_edit(near)):
            close("Near", "Far")
            continue
        LEAVE["Thing"] = lambda: FreeCAD.getDocument("Far").removeObject("Thing")
        HEARD.ended = []
        note("INFO now " + name)
        # the tree offers it on the row of the object, not on the link's
        end_edit(way, near, obj)
        check(
            name + ": no end is said of an object that is gone",
            all(there for _n, there, _i in HEARD.ended),
            HEARD.ended,
        )
        check(name + ": it is gone", far.getObject("Thing") is None)
        if way == WAYS[2]:
            check(name + ": it is closed", not is_open("Near"))
        else:
            check(name + ": nothing is in edit", in_edit(near) is None, in_edit(near))
        close("Near", "Far")


def the_link_goes(undo):
    """The edited object stays, the link the edit went through does not"""
    doc = new_document("Way", undo)
    obj = new_object(doc, "Thing")
    link = doc.addObject("App::Link", "Link")
    link.LinkedObject = obj
    doc.recompute()
    settle(0.2)
    name = "the link the edit goes through, undo %s" % ("on" if undo else "off")
    FreeCADGui.getDocument("Way").setEdit(link, 0)
    info = FreeCADGui.getDocument("Way").InEditInfo
    if check(name + ": in edit first", bool(info) and info[0].Name == "Link", info):
        LEAVE["Thing"] = lambda: FreeCAD.getDocument("Way").removeObject("Link")
        HEARD.ended = []
        note("INFO now " + name)
        end_edit(WAYS[0], doc, obj)
        check(
            name + ": the end is said once, of the object, by no deleted link",
            len(HEARD.ended) == 1
            and HEARD.ended[0][0] == "Thing"
            and "Link" not in HEARD.ended[0][2],
            HEARD.ended,
        )
        check(
            name + ": nothing is in edit",
            in_edit(doc) is None and doc.getObject("Link") is None,
            in_edit(doc),
        )
    close("Way")


def comes_back(undo):
    """An assembly's edit asks to come back once the one that interrupts it is over"""
    import AssemblyApp  # noqa: F401
    import AssemblyGui  # noqa: F401

    for deleted in (False, True):
        doc = new_document("Back", undo)
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        asm.Type = "Assembly"
        second = new_object(doc, "Second")
        doc.recompute()
        settle(0.2)
        gdoc = FreeCADGui.getDocument("Back")
        name = "an assembly's edit to come back, undo %s, %s" % (
            "on" if undo else "off",
            "deleted by the one between" if deleted else "the assembly there",
        )
        gdoc.setEdit(asm, 0)
        settle(0.2)
        check(name + ": in edit first", in_edit(doc) == "an assembly", in_edit(doc))
        gdoc.setEdit(second, 0)
        settle(0.2)
        if check(name + ": interrupted", in_edit(doc) == "Second", in_edit(doc)):
            if deleted:
                LEAVE["Second"] = lambda: FreeCAD.getDocument("Back").removeObject("Assembly")
            note("INFO now " + name)
            end_edit(WAYS[0], doc, second)
            if deleted:
                check(
                    name + ": it does not",
                    in_edit(doc) is None and doc.getObject("Assembly") is None,
                    in_edit(doc),
                )
            else:
                check(name + ": it does", in_edit(doc) == "an assembly", in_edit(doc))
        close("Back")


def the_other_document_closed():
    far = new_document("Far")
    obj = new_object(far, "Thing")
    near = new_document("Near")
    link = near.addObject("App::Link", "Link")
    link.LinkedObject = obj
    near.recompute()
    settle(0.2)
    name = "the object's document closed as the edit ends"
    FreeCADGui.getDocument("Near").setEdit(link, 0)
    if check(name + ": in edit first", in_edit(near) == "Thing", in_edit(near)):
        LEAVE["Thing"] = lambda: FreeCAD.closeDocument("Far")
        note("INFO now " + name)
        end_edit(WAYS[0], near, link)
        check(
            name + ": the program goes on, nothing in edit",
            not is_open("Far") and in_edit(near) is None,
            in_edit(near),
        )
    close("Near", "Far")


def then_the_next_one():
    # What was read then was memory given back: most often it still looks right,
    # so many times over
    doc = new_document("Next")
    kept = new_object(doc, "Kept")
    doc.recompute()
    gui = FreeCADGui.getDocument("Next")
    wrong = []
    for i in range(20):
        doc.openTransaction("Make")
        obj = new_object(doc, "Thing")
        gone = obj.Name
        gui.setEdit(obj, 0)
        doc.abortTransaction()
        del obj
        # over what was given back, for whoever still reads it
        junk = [b"\xee" * n for n in range(520, 6000, 8) for _ in range(4)]
        settle(0.02)
        if doc.getObject(gone) is not None or in_edit(doc) is not None:
            wrong.append((i, "not gone, or in edit", in_edit(doc)))
        gui.setEdit(kept, 0)
        first = in_edit(doc)
        try:
            gui.resetEdit()
        except Exception as e:
            wrong.append((i, str(e)))
            break
        del junk
        settle(0.02)
        if first != "Kept" or in_edit(doc) is not None:
            wrong.append((i, first, in_edit(doc)))
    check("an object gone with its step while in edit: the next edit ends as any does",
          not wrong, (len(wrong), wrong[:3]))
    close("Next")


HEARD = Heard()
SCENARIOS = (
    ("own-undo", lambda: deletes_itself(True)),
    ("link-undo", lambda: through_a_link(True)),
    ("parent-undo", lambda: the_link_goes(True)),
    ("back-undo", lambda: comes_back(True)),
    ("cam", cam_operation),
    ("own-plain", lambda: deletes_itself(False)),
    ("link-plain", lambda: through_a_link(False)),
    ("parent-plain", lambda: the_link_goes(False)),
    ("back-plain", lambda: comes_back(False)),
    ("other-closed", the_other_document_closed),
    ("next", then_the_next_one),
)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        FreeCADGui.addDocumentObserver(HEARD)
        for name, scenario in SCENARIOS:
            if ONLY and name not in ONLY:
                continue
            try:
                scenario()
            except Exception:
                check(name + ": ran to its end", False, traceback.format_exc())
                close(*list(FreeCAD.listDocuments()))
        FreeCADGui.removeDocumentObserver(HEARD)
        check("all scenarios done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
