# SPDX-License-Identifier: LGPL-2.1-or-later
"""A document just opened is not changed by the views of what it links to.

Register 1400. The views of a document are made after its open has ended, and those of
another file it links to as well. The link's own mark, by which it tells that what it
shows is another, was an edit of the document it is in: closed, it asked to be saved with
nothing done, and opened again it was taken for one that somebody had changed.

Claims, in both formats: a document with a box, with a link in itself, with a link into a
file that is open whole and into one that is open in part is not changed once all is shown.
One that is open in part itself, with a link into a third file, is not either, and is whole
once it is opened. Nor is one whose link comes apart as the linked file is closed, and is
whole again as that is opened; it is where that file was changed in between. An edit of what
is linked to is still no silence: the view follows it.
"""
import os
import shutil
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))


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


def close_all():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    settle(0.2)


def changed():
    return [name for name in FreeCAD.listDocuments() if FreeCADGui.getDocument(name).Modified]


def saved(name, ext, target=None, more=False):
    """A document of this name with a link to `target`, or with a box; `more` than is
    linked to, for it to be open in part"""
    doc = FreeCAD.newDocument(name)
    if target is None:
        res = doc.addObject("Part::Box", "Target")
        res.ViewObject.ShapeColor = (1.0, 0.0, 0.0)
    else:
        res = doc.addObject("App::Link", "Link")
        res.LinkedObject = target
    if more:
        doc.addObject("Part::Box", "Other")
    doc.recompute()
    doc.saveAs(os.path.join(OUT, name + ext[1] + ext))
    return res


def opened(path):
    close_all()
    FreeCADGui.open(path)
    settle(1.5)
    return FreeCAD.ActiveDocument


def of_the_format(ext):
    def path(name):
        return os.path.join(OUT, name + ext[1] + ext)

    saved("Box", ext)
    opened(path("Box"))
    check(ext + ": a box", not changed(), changed())
    close_all()

    doc = saved("Inside", ext).Document
    doc.addObject("App::Link", "Link").LinkedObject = doc.Target
    doc.recompute()
    doc.save()
    opened(path("Inside"))
    check(ext + ": a link in itself", not changed(), changed())
    close_all()

    for more in (False, True):
        what = "%s: a link into a file open %s" % (ext, "in part" if more else "whole")
        saved("Host", ext, saved("Far", ext, more=more))
        host = opened(path("Host"))
        far = host.Link.LinkedObject.Document
        check(what + ", as it should be", far.Partial == more)
        check(what, not changed(), changed())
        close_all()

    saved("Host", ext, saved("Middle", ext, saved("Far", ext, more=True), more=True))
    host = opened(path("Host"))
    middle = host.Link.LinkedObject.Document
    check(ext + ": the file between is open in part", middle.Partial, middle.Name)
    check(ext + ": none of the three is changed", not changed(), changed())
    middle = FreeCAD.openDocument(path("Middle"))
    settle(1.0)
    check(ext + ": the one between, opened, is whole",
          not middle.Partial and middle.getObject("Other") is not None,
          [o.Name for o in middle.Objects])
    check(ext + ": and none is changed by that", not changed(), changed())
    close_all()

    saved("Host", ext, saved("Far", ext))
    close_all()
    now, later = path("Far"), path("Later")
    shutil.copyfile(now, now + ".was")
    far = opened(now)
    far.Target.Length = 40
    far.recompute()
    far.save()
    close_all()
    shutil.move(now, later)
    shutil.move(now + ".was", now)
    host = opened(path("Host"))
    FreeCAD.closeDocument(host.Link.LinkedObject.Document.Name)
    settle(0.5)
    check(ext + ": what is linked to closed", host.Link.LinkedObject is None)
    check(ext + ": and none is changed by a link apart", not changed(), changed())
    FreeCAD.openDocument(now)
    settle(1.0)
    check(ext + ": opened again, it is linked to", host.Link.LinkedObject is not None)
    check(ext + ": and none is changed by a link found", not changed(), changed())
    FreeCAD.closeDocument(host.Link.LinkedObject.Document.Name)
    shutil.copyfile(later, now)
    FreeCAD.openDocument(now)
    settle(1.0)
    check(ext + ": changed in between, it is linked to",
          host.Link.LinkedObject is not None and host.Link.LinkedObject.Length.Value == 40)
    check(ext + ": and that is a change", changed() == [host.Name], changed())
    close_all()

    # What is no part of an open is an edit as ever
    saved("Host", ext, saved("Far", ext))
    host = opened(path("Host"))
    far = host.Link.LinkedObject.Document
    before = host.Link.ViewObject.getBoundingBox().XLength
    far.Target.Length = 40
    far.recompute()
    settle(0.5)
    check(ext + ": an edit of what is linked to is one", far.Name in changed(), changed())
    after = host.Link.ViewObject.getBoundingBox().XLength
    check(ext + ": and the link shows it", abs(before - 10) < 0.01 and abs(after - 40) < 0.01,
          (before, after))
    close_all()


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        for ext in (".TStd", ".FCStd"):
            of_the_format(ext)
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        close_all()
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
