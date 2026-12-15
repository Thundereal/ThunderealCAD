# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Start page shows a .TStd document's thumbnail as it shows an .FCStd's.

Register 473. The Start page read a recent file's details and its thumbnail only for a
name ending in .FCStd (DisplayedFilesModel), so a document saved in this fork's own
format, .TStd, showed the generic icon and no details.

Two documents saved with thumbnails, one as .TStd and one as .FCStd, the recent files
list naming both, the Start page open. Claims: each file carries a thumbnail; the Start
page lists both; each row's image is the thumbnail, a PNG read whole.

The same check stood in Assembly's Insert Link, whose "open a document to take parts
from" offered and opened .FCStd files only. Its file dialog answered with the .TStd file:
the dialog offered .TStd files, and the document is opened.
"""
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
state = {"done": False}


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


def run():
    try:
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetBool(
            "SaveThumbnail", True)
        FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
            "AutoSaveTimeout", 0)
        paths = []
        for i, ext in enumerate(("TStd", "FCStd")):
            doc = FreeCAD.newDocument("Thumb%s" % ext)
            box = doc.addObject("Part::Box", "Box")
            box.Length = 10 + 5 * i
            doc.recompute()
            FreeCADGui.SendMsgToActiveView("ViewFit")
            pump(20)
            path = os.path.join(OUT, "thumb.%s" % ext)
            doc.saveAs(path)
            paths.append(path)
            FreeCAD.closeDocument(doc.Name)
            pump(10)
        carried = [os.path.basename(p) for p in paths if os.path.exists(p)
                   and "thumbnails/Thumbnail.png" in zipfile.ZipFile(p).namelist()]
        check("both files carry a thumbnail", len(carried) == 2, carried)
        recent = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
        recent.SetInt("RecentFiles", 0)
        for i, p in enumerate(paths):
            recent.SetString("MRU%d" % i, p)
        recent.SetInt("RecentFiles", len(paths))
        FreeCADGui.runCommand("Start_Start", 0)
        pump(150)
        # DisplayedFilesModelRoles: baseName Qt::UserRole + 1, image Qt::UserRole + 2
        name_role = int(QtCore.Qt.UserRole) + 1
        image_role = int(QtCore.Qt.UserRole) + 2
        rows = None
        for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QListView):
            model = view.model()
            if model is None or model.rowCount() < len(paths):
                continue
            rows = {}
            for row in range(model.rowCount()):
                index = model.index(row, 0)
                name = model.data(index, name_role) or ""
                data = model.data(index, image_role)
                raw = bytes(data) if data is not None else b""
                rows[str(name)] = raw[:8] == b"\x89PNG\r\n\x1a\n" and len(raw) > 100
            break
        note("INFO the Start page's rows: %s" % rows)
        if not check("the Start page lists both files", rows is not None and len(rows) >= 2,
                     rows):
            return
        for ext in ("TStd", "FCStd"):
            shown = [ok for name, ok in rows.items() if name.endswith("." + ext)]
            check("the .%s file's row shows its thumbnail" % ext, shown == [True], rows)
        insert_link(paths[0])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        finish()


def insert_link(tstd):
    """Insert Link's open button, its file dialog answering with the .TStd file"""
    import CommandInsertLink

    offered = []

    def answer(parent, caption, folder, filters, *rest):
        offered.append(filters)
        return [tstd], ""

    dialog = CommandInsertLink.QtGui.QFileDialog
    keep = dialog.getOpenFileNames
    host = FreeCAD.newDocument("Host")

    class Task:
        doc = host

        def buildPartList(self):
            pass

    dialog.getOpenFileNames = staticmethod(answer)
    try:
        CommandInsertLink.TaskAssemblyInsertLink.openFiles(Task())
    finally:
        dialog.getOpenFileNames = keep
    pump(20)
    check("Insert Link's file dialog offers .TStd documents",
          offered and "*.TStd" in offered[0], offered)
    opened = [d.FileName for d in FreeCAD.listDocuments().values()]
    check("... and the .TStd file picked is opened",
          any(os.path.realpath(f) == os.path.realpath(tstd) for f in opened if f), opened)


def finish():
    if state["done"]:
        return
    state["done"] = True
    for name in list(FreeCAD.listDocuments().keys()):
        FreeCAD.closeDocument(name)
    note("DONE")
    QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
