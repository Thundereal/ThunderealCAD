"""Every 3D view of a document holds the document's objects in one order: the
document's own (doc.Objects).

A view open while the objects are made adds each one as it is made, so it
holds them in the document's order. A view made later was given them by a
walk of Gui::Document's view provider map, which is keyed by the object's
address -- the allocator's order, a different one for every view made after
the objects (measured 2026-12-05: twelve objects, the second view
O03 O05 O09 O12 O06 O04 O08 O10 O02 O11 O07 O01). Where two hits of a pick
tie in depth the pick takes the one the scene holds first, so the same click
could pick differently in two views of one document, and in the browser,
whose served root was attached by the same walk. Every view made later is
now given them in the document's order (Document::getViewProvidersInOrder).

So that the old order cannot pass by luck -- a fresh heap may well hand out
rising addresses, the document's order exactly -- each document has objects
deleted and new ones made before its later views: the new ones reuse the
freed memory, so by address they sit amid the old ones, while the document
lists them last. Three documents, made interleaved, about thirty objects
each.

Claims, per document:
  - the first view (open while the objects were made) holds them in the
    document's order;
  - a second view (Std_ViewCreate) holds them as the first does;
  - a split of it (Std_ViewSplitRight, a clone of the view) holds them as
    the first does;
  - after an object is deleted and brought back by an undo, and two more
    are made: the first view and a view made then hold them alike;
  - the file saved with its views and opened again, eagerly
    (ProgressiveLoad off) and progressively: every view the open restores
    holds them as the first does;
  - a view's getViewProvidersOfType() lists them in the document's order
    (what a script is handed; it walked the map as well);
  - saved twice, split and whole, the same GuiDocument.xml, its view
    provider records in the document's order -- and saved split, the
    archive's per-object view entries in that order too (they were written
    in the map's order, so the same document saved in two runs differed).
Measured and printed, not claimed (INFO): after doc.reorderObjects, the
first view's order, the document's, and a view made then.
"""
import os
import re
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
RENDER = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/View/Render")
S = {}

KINDS = ["Part::Box", "Part::Cylinder", "Part::DatumPoint", "Part::Sphere",
         "Part::DatumLine", "Part::Cone", "Part::Torus", "Part::Plane",
         "Part::Ellipsoid", "Part::Prism", "Part::Wedge", "Part::Helix"]
DOCS = 3
OBJECTS = 30


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(turns=30):
    for _ in range(turns):
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def views(doc):
    return list(FreeCADGui.getDocument(doc.Name).mdiViewsOfType("Gui::View3DInventor"))


def held(doc, view):
    """The document's objects by their roots' child index under the view's
    scene root (those not a direct child left out)."""
    root = view.getSceneGraph()
    found = []
    for obj in doc.Objects:
        vobj = obj.ViewObject
        idx = root.findChild(vobj.RootNode) if vobj and vobj.RootNode else -1
        if idx >= 0:
            found.append((idx, obj.Name))
    return [name for idx, name in sorted(found)]


def names(doc):
    return [o.Name for o in doc.Objects]


def make(doc, kind, name):
    doc.addObject(kind, name)


def activate(doc):
    """The document active, and one of its 3D views the active window --
    which the commands below act on."""
    FreeCADGui.setActiveDocument(doc.Name)
    pump(10)


def new_view(doc, command):
    before = views(doc)
    activate(doc)
    FreeCADGui.runCommand(command)
    pump(60)
    fresh = [v for v in views(doc) if all(v is not b for b in before)]
    return fresh[0] if len(fresh) == 1 else None


def start():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("AutoSaveTimeout", 0)
    mw = FreeCADGui.getMainWindow()
    mw.showNormal()
    mw.setGeometry(QtCore.QRect(40, 40, 1200, 800))
    pump(30)
    S["docs"] = []
    for d in range(DOCS):
        doc = FreeCAD.newDocument("Order%d" % d)
        doc.UndoMode = 1
        S["docs"].append(doc)
        pump(20)
    # interleaved, so that one document's objects lie amid another's
    for i in range(OBJECTS):
        for d, doc in enumerate(S["docs"]):
            make(doc, KINDS[(i + d) % len(KINDS)], "O%02d" % (i + 1))
    for doc in S["docs"]:
        doc.recompute()
    pump(30)
    # freed memory for the next ones to take
    for doc in S["docs"]:
        for i in range(3, OBJECTS + 1, 4):
            doc.removeObject("O%02d" % i)
    pump(10)
    for i in range(6):
        for d, doc in enumerate(S["docs"]):
            make(doc, KINDS[(i + 2 * d) % len(KINDS)], "N%02d" % (i + 1))
    for doc in S["docs"]:
        doc.recompute()
    pump(30)
    for doc in S["docs"]:
        first = views(doc)
        S[doc.Name] = first[0] if first else None
        check("%s: the first view holds the objects in the document's order" % doc.Name,
              S[doc.Name] is not None and held(doc, S[doc.Name]) == names(doc),
              "view %s, doc %s" % (held(doc, S[doc.Name]) if S[doc.Name] else None, names(doc)))


def second_views():
    for doc in S["docs"]:
        first = S[doc.Name]
        view = new_view(doc, "Std_ViewCreate")
        ok = view is not None and view is not first
        check("%s: Std_ViewCreate made a second view" % doc.Name, ok, len(views(doc)))
        if not ok:
            continue
        check("%s: the second view holds them as the first does" % doc.Name,
              held(doc, view) == held(doc, first),
              "second %s, first %s" % (held(doc, view), held(doc, first)))
        S[doc.Name + ".second"] = view


def clones():
    for doc in S["docs"]:
        first = S[doc.Name]
        view = new_view(doc, "Std_ViewSplitRight")
        ok = view is not None and view is not first
        check("%s: Std_ViewSplitRight made a view (a clone)" % doc.Name, ok, len(views(doc)))
        if not ok:
            continue
        check("%s: the split's view holds them as the first does" % doc.Name,
              held(doc, view) == held(doc, first),
              "split %s, first %s" % (held(doc, view), held(doc, first)))


def undo_and_make():
    for d, doc in enumerate(S["docs"]):
        doc.openTransaction("delete")
        doc.removeObject("O05")
        doc.commitTransaction()
        pump(10)
        doc.undo()
        pump(10)
        for i in range(2):
            make(doc, KINDS[(i + d) % len(KINDS)], "M%02d" % (i + 1))
        doc.recompute()
        pump(20)
    for doc in S["docs"]:
        first = S[doc.Name]
        note("INFO %s after the undo: doc %s, first view %s"
             % (doc.Name, names(doc), held(doc, first)))
        check("%s: O05 is back" % doc.Name, doc.getObject("O05") is not None)
        view = new_view(doc, "Std_ViewCreate")
        check("%s: after a delete, its undo and two more objects, a view made then holds "
              "them as the first does" % doc.Name,
              view is not None and held(doc, view) == held(doc, first),
              "new %s, first %s" % (held(doc, view) if view else None, held(doc, first)))


def reopen(progressive):
    doc = S["docs"][0]
    path = os.path.join(OUT, "order.FCStd")
    if not S.get("saved"):
        doc.saveAs(path)
        S["saved"] = True
        S["saved views"] = len(views(doc))
    FreeCAD.closeDocument(doc.Name)
    pump(30)
    RENDER.SetBool("ProgressiveLoad", progressive)
    doc = FreeCAD.openDocument(path)
    for _ in range(100):
        pump(10)
    S["docs"][0] = doc
    vs = views(doc)
    tag = "%s opened again, ProgressiveLoad %s" % (doc.Name, "on" if progressive else "off")
    note("INFO %s: %d views (saved with %d), doc %s" % (tag, len(vs), S["saved views"], names(doc)))
    check(tag + ": the open restores more than one view", len(vs) > 1, len(vs))
    for i, v in enumerate(vs[1:]):
        check(tag + ": restored view %d holds them as the first does" % (i + 2),
              held(doc, v) == held(doc, vs[0]),
              "view %d %s, first %s" % (i + 2, held(doc, v), held(doc, vs[0])))
    check(tag + ": the first view holds them in the document's order",
          held(doc, vs[0]) == names(doc), "first %s, doc %s" % (held(doc, vs[0]), names(doc)))


def reopen_eager():
    reopen(False)


def reopen_progressive():
    reopen(True)


def scripts_list():
    for doc in S["docs"]:
        vps = S[doc.Name].getViewProvidersOfType("Gui::ViewProviderDocumentObject")
        got = [vp.Object.Name for vp in vps]
        check("%s: a view's getViewProvidersOfType() lists them in the document's order"
              % doc.Name, got == names(doc), "listed %s, doc %s" % (got, names(doc)))


def gui_xml(path):
    with zipfile.ZipFile(path) as z:
        return z.read("GuiDocument.xml"), z.namelist()


def saves():
    """The same document saved twice gives the same GuiDocument.xml, its
    view provider records in the document's order -- and, saved split, the
    archive's per-object view entries in that order too."""
    doc = S["docs"][2]
    for split in (True, False):
        doc.SplitXML = split
        form = "split" if split else "whole"
        paths = [os.path.join(OUT, "same-%s-%s.FCStd" % (form, n)) for n in "ab"]
        for path in paths:
            doc.saveCopy(path)
        pump(10)
        (xml_a, list_a), (xml_b, list_b) = gui_xml(paths[0]), gui_xml(paths[1])
        check("%s saved twice (%s): the same GuiDocument.xml" % (doc.Name, form),
              xml_a == xml_b, "%d and %d bytes" % (len(xml_a), len(xml_b)))
        text = xml_a.decode("utf-8")
        if split:
            records = re.findall(r'<File obj="([^"]+)"', text)
            entries = [n[:-len(".Gui.xml")] for n in list_a if n.endswith(".Gui.xml")]
            check("%s saved split: the archive's view entries in the document's order"
                  % doc.Name, entries == names(doc), "entries %s, doc %s" % (entries, names(doc)))
        else:
            records = re.findall(r'<ViewProvider name="([^"]+)"', text)
        check("%s saved (%s): GuiDocument.xml lists the view providers in the document's "
              "order" % (doc.Name, form), records == names(doc),
              "file %s, doc %s" % (records, names(doc)))
    doc.SplitXML = True


def reorder():
    doc = S["docs"][1]
    first = S[doc.Name]
    doc.reorderObjects([doc.getObject("N03"), doc.getObject("O20")], doc.getObject("O02"))
    pump(20)
    note("INFO %s after reorderObjects([N03, O20], O02): doc %s" % (doc.Name, names(doc)))
    note("INFO %s after the reorder: the first view %s (%s)"
         % (doc.Name, held(doc, first),
            "the document's order" if held(doc, first) == names(doc)
            else "NOT the document's order"))
    view = new_view(doc, "Std_ViewCreate")
    if view is not None:
        note("INFO %s after the reorder: a view made then %s (%s)"
             % (doc.Name, held(doc, view),
                "the document's order" if held(doc, view) == names(doc)
                else "NOT the document's order"))


def finish():
    RENDER.RemBool("ProgressiveLoad")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


STEPS = [start, second_views, clones, scripts_list, undo_and_make, saves, reorder,
         reopen_eager, reopen_progressive]


def advance():
    if not STEPS:
        finish()
        return
    step = STEPS.pop(0)
    try:
        step()
    except Exception:
        note("ABORT in %s: %s" % (step.__name__, traceback.format_exc().replace("\n", " | ")))
    QtCore.QTimer.singleShot(500, advance)


QtCore.QTimer.singleShot(2500, advance)
