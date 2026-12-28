# SPDX-License-Identifier: LGPL-2.1-or-later
"""The Start page lists damaged documents, and shows the others as ever.

Register 1342. The Start page reads the picture and the details of each recent file. A
document whose picture or whose Document.xml is damaged is one of them.

Three documents in each format, one whole, one with a damaged picture, one with a damaged
Document.xml, in the list of recent files with the damaged ones first. Claims: the Start
page opens, within ten seconds; it lists all of them; the whole ones have their pictures,
the damaged pictures show none.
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
STATE = {"done": False}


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


def damaged(path, name, entry):
    with zipfile.ZipFile(path) as archive:
        info = archive.getinfo(entry)
    with open(path, "rb") as file:
        data = bytearray(file.read())
    at = info.header_offset + 26
    start = info.header_offset + 30
    start += int.from_bytes(data[at : at + 2], "little")
    start += int.from_bytes(data[at + 2 : at + 4], "little")
    data[start : start + info.compress_size] = b"\xff" * info.compress_size
    out = os.path.join(OUT, name + os.path.splitext(path)[1])
    with open(out, "wb") as file:
        file.write(data)
    return out


def make(ext):
    doc = FreeCAD.newDocument("Whole")
    doc.addObject("Part::Box", "Box")
    doc.recompute()
    FreeCADGui.SendMsgToActiveView("ViewFit")
    pump(20)
    path = os.path.join(OUT, "whole" + ext)
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    pump(10)
    return path


def rows_shown(count):
    # DisplayedFilesModelRoles: baseName Qt::UserRole + 1, image Qt::UserRole + 2
    name_role, image_role = int(QtCore.Qt.UserRole) + 1, int(QtCore.Qt.UserRole) + 2
    for view in FreeCADGui.getMainWindow().findChildren(QtWidgets.QListView):
        model = view.model()
        if model is None or model.rowCount() < count:
            continue
        rows = {}
        for row in range(model.rowCount()):
            index = model.index(row, 0)
            data = model.data(index, image_role)
            raw = bytes(data) if data is not None else b""
            rows[str(model.data(index, name_role) or "")] = raw[:8] == b"\x89PNG\r\n\x1a\n"
        return rows
    return None


def run():
    try:
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("SaveThumbnail", True)
        group.SetInt("AutoSaveTimeout", 0)
        whole = [make(ext) for ext in (".TStd", ".FCStd")]
        paths = []
        for path in whole:
            paths.append(damaged(path, "picture", "thumbnails/Thumbnail.png"))
            paths.append(damaged(path, "document", "Document.xml"))
        paths += whole
        recent = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/RecentFiles")
        recent.SetInt("RecentFiles", 0)
        for i, path in enumerate(paths):
            recent.SetString("MRU%d" % i, path)
        recent.SetInt("RecentFiles", len(paths))
        began = time.time()
        FreeCADGui.runCommand("Start_Start", 0)
        pump(150)
        took = time.time() - began
        check("the Start page opens in time", took < 10, "%.1f s" % took)
        rows = rows_shown(len(paths))
        note("INFO the Start page's rows: %s" % rows)
        names = [os.path.basename(path) for path in paths]
        if check("it lists every one", rows is not None and set(names) <= set(rows), rows):
            for name in names:
                if name.startswith("whole"):
                    check(name + " has its picture", rows[name])
                elif name.startswith("picture"):
                    check(name + " has none", not rows[name])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        STATE["done"] = True
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
