"""An edit ended while it still starts, and a document closed by an edit's end
(register 1171).

An edit mode may end its own edit in setEdit() -- a panel that has nothing to
show, a macro's view provider that did its work at once. The edit's record was
freed then, and the start of the edit went on with it: it wrote the view
provider into the freed record and asked it what is in edit. And where one
deletion or one closing ended several edits, a document an edit mode closed on
its way out was still gone through after it was freed.

Claims, with undo on and off:
  - an edit mode that ends its edit in setEdit(): from there on, and after, the
    document has nothing in edit; another object can be edited next;
  - one that ends its edit and asks for another object's at once: that is
    refused while the first still starts, nothing is in edit, and it can be
    edited after;
  - one that ends its edit and deletes its object: both are gone;
  - an edit ended by the deletion of the object its path begins with, whose
    edit mode closes another open document: the program goes on;
  - two documents' edits ended by the closing of the document their object is
    of, the first closing the second's document: the program goes on, nothing
    is in edit; the same with neither closing any, and by File, Close All.

The row overwrites freed memory (glibc's MALLOC_PERTURB_): what is read after
it was freed fails it, where it could pass on what the memory still holds.

GT_ONLY names the scenarios to run.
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


class Data:
    def __init__(self, obj):
        obj.Proxy = self

    def execute(self, _obj):
        pass

    def dumps(self):
        return None

    def loads(self, _state):
        return None


# done by an object's edit mode as it starts and as it ends, by the object's name
ENTER = {}
LEAVE = {}


class Look:
    def __init__(self, vobj):
        vobj.Proxy = self

    def setEdit(self, vobj, _mode=0):
        act = ENTER.pop(vobj.Object.Name, None)
        if act:
            act()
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


def new_document(name, undo):
    doc = FreeCAD.newDocument(name)
    doc.UndoMode = 1 if undo else 0
    return doc


def new_object(doc, name):
    obj = doc.addObject("App::FeaturePython", name)
    Data(obj)
    Look(obj.ViewObject)
    return obj


def in_edit(name):
    vp = FreeCADGui.getDocument(name).getInEdit()
    return vp.Object.Name if vp else None


def is_open(name):
    return name in FreeCAD.listDocuments()


def close(*names):
    ENTER.clear()
    LEAVE.clear()
    for name in names:
        if is_open(name):
            FreeCADGui.getDocument(name).resetEdit()
            FreeCAD.closeDocument(name)
    settle(0.2)


def said(undo):
    return "undo on" if undo else "undo off"


def ends_itself(undo):
    name = "an edit that ends as it starts, %s" % said(undo)
    doc = new_document("Own", undo)
    obj = new_object(doc, "Thing")
    new_object(doc, "Second")
    doc.recompute()
    settle(0.2)
    gdoc = FreeCADGui.getDocument("Own")
    during = []

    def end():
        gdoc.resetEdit()
        during.append((in_edit("Own"), gdoc.InEditInfo))

    ENTER["Thing"] = end
    note("INFO now " + name)
    gdoc.setEdit(obj, 0)
    check(name + ": nothing is in edit from there on", during == [(None, None)], during)
    settle(0.3)
    check(name + ": nothing is in edit after", in_edit("Own") is None, in_edit("Own"))
    gdoc.setEdit(doc.getObject("Second"), 0)
    check(name + ": another is edited next", in_edit("Own") == "Second", in_edit("Own"))
    gdoc.resetEdit()
    gdoc.setEdit(obj, 0)
    check(name + ": and itself, once it stays", in_edit("Own") == "Thing", in_edit("Own"))
    gdoc.resetEdit()
    doc.removeObject("Thing")
    check(name + ": it can be deleted", doc.getObject("Thing") is None)
    close("Own")


def another_instead(undo):
    name = "an edit that asks for another in its place, %s" % said(undo)
    doc = new_document("Own", undo)
    obj = new_object(doc, "Thing")
    second = new_object(doc, "Second")
    doc.recompute()
    settle(0.2)
    gdoc = FreeCADGui.getDocument("Own")
    during = []

    def instead():
        gdoc.resetEdit()
        during.append((gdoc.setEdit(second, 0), in_edit("Own")))

    ENTER["Thing"] = instead
    note("INFO now " + name)
    gdoc.setEdit(obj, 0)
    check(name + ": refused, nothing is in edit", during == [(False, None)], during)
    settle(0.3)
    check(name + ": nothing is in edit after", in_edit("Own") is None, in_edit("Own"))
    ended = []
    LEAVE["Second"] = lambda: ended.append("Second")
    LEAVE["Thing"] = lambda: ended.append("Thing")
    gdoc.setEdit(second, 0)
    check(name + ": it is edited after", in_edit("Own") == "Second", in_edit("Own"))
    gdoc.resetEdit()
    check(name + ": and it alone ends", ended == ["Second"], ended)
    close("Own")


def deletes_itself(undo):
    name = "an edit that deletes its object as it starts, %s" % said(undo)
    doc = new_document("Own", undo)
    obj = new_object(doc, "Thing")
    doc.recompute()
    settle(0.2)
    gdoc = FreeCADGui.getDocument("Own")

    def delete():
        gdoc.resetEdit()
        doc.removeObject("Thing")

    ENTER["Thing"] = delete
    note("INFO now " + name)
    gdoc.setEdit(obj, 0)
    settle(0.3)
    check(
        name + ": it is gone and nothing is in edit",
        doc.getObject("Thing") is None and in_edit("Own") is None,
        in_edit("Own"),
    )
    close("Own")


def way_deleted(undo):
    """The group the edited path begins with is deleted, which ends the edit"""
    name = "an edit ended by a deletion closes another document, %s" % said(undo)
    # opened after and before the one in edit: gone through in some order
    new_document("Before", undo)
    doc = new_document("Own", undo)
    new_document("After", undo)
    obj = new_object(doc, "Thing")
    group = doc.addObject("App::Part", "Holder")
    group.addObject(obj)
    doc.recompute()
    settle(0.2)
    FreeCADGui.getDocument("Own").setEdit(group, 0, "Thing.")
    info = FreeCADGui.getDocument("Own").InEditInfo
    if check(name + ": in edit first", bool(info) and info[0].Name == "Holder", info):

        def others():
            FreeCAD.closeDocument("Before")
            FreeCAD.closeDocument("After")

        LEAVE["Thing"] = others
        note("INFO now " + name)
        doc.removeObject("Holder")
        settle(0.3)
        check(
            name + ": the program goes on, nothing in edit",
            in_edit("Own") is None and doc.getObject("Holder") is None,
            in_edit("Own"),
        )
        check(name + ": they are closed", not is_open("Before") and not is_open("After"))
    close("Before", "Own", "After")


def linked_pair(undo):
    """Two documents, each with a link into a third, both in edit through it"""
    far = new_document("Far", undo)
    for each in ("One", "Two"):
        new_object(far, each)
    far.saveAs(os.path.join(OUT, "Far.FCStd"))
    for each in ("One", "Two"):
        near = new_document("Near" + each, undo)
        link = near.addObject("App::Link", "Link")
        link.LinkedObject = far.getObject(each)
        near.saveAs(os.path.join(OUT, near.Name + ".FCStd"))
        near.recompute()
    settle(0.2)
    for each in ("One", "Two"):
        gdoc = FreeCADGui.getDocument("Near" + each)
        gdoc.setEdit(gdoc.Document.getObject("Link"), 0)
    return [in_edit("NearOne"), in_edit("NearTwo")]


def ordinary_closings(undo):
    """No edit mode does anything of its own as it ends"""
    name = "two edits through links, their document closed, %s" % said(undo)
    both = linked_pair(undo)
    if check(name + ": both in edit first", both == ["One", "Two"], both):
        note("INFO now " + name)
        FreeCAD.closeDocument("Far")
        settle(0.3)
        both = [in_edit("NearOne"), in_edit("NearTwo")]
        check(name + ": nothing is in edit", both == [None, None], both)
    close("NearOne", "NearTwo", "Far")
    name = "two edits through links, all closed, %s" % said(undo)
    both = linked_pair(undo)
    if check(name + ": both in edit first", both == ["One", "Two"], both):
        note("INFO now " + name)
        for each in FreeCAD.listDocuments():
            # nothing to be asked about
            FreeCAD.getDocument(each).save()
        FreeCADGui.runCommand("Std_CloseAllWindows", 0)
        settle(0.5)
        check(name + ": all are closed", not FreeCAD.listDocuments(), list(FreeCAD.listDocuments()))
    close("NearOne", "NearTwo", "Far")


def two_edits_ended(undo):
    """Both edit an object of the document that closes, each through a link"""
    name = "two edits ended by a closing, one closes the other's document, %s" % said(undo)
    both = linked_pair(undo)
    if check(name + ": both in edit first", both == ["One", "Two"], both):
        LEAVE["One"] = lambda: FreeCAD.closeDocument("NearTwo")
        note("INFO now " + name)
        FreeCAD.closeDocument("Far")
        settle(0.3)
        check(name + ": both are closed", not is_open("Far") and not is_open("NearTwo"))
        check(name + ": nothing is in edit", in_edit("NearOne") is None, in_edit("NearOne"))
    close("NearOne", "NearTwo", "Far")


SCENARIOS = tuple(
    (name + ("-undo" if undo else "-plain"), lambda scenario=scenario, undo=undo: scenario(undo))
    for undo in (True, False)
    for name, scenario in (
        ("ends", ends_itself),
        ("another", another_instead),
        ("deletes", deletes_itself),
        ("way", way_deleted),
        ("two", two_edits_ended),
        ("closed", ordinary_closings),
    )
)


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
        for name, scenario in SCENARIOS:
            if ONLY and name not in ONLY:
                continue
            try:
                scenario()
            except Exception:
                check(name + ": ran to its end", False, traceback.format_exc())
                close(*list(FreeCAD.listDocuments()))
        check("all scenarios done", True)
    except Exception:
        check("ran", False, traceback.format_exc())
    finally:
        note("DONE")
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1500, run)
