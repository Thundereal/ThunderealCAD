"""A DXF opened and imported in the window, by File > Open and File > Import (register 1480).

importDXF.py asked the window for two functions it has not, before anything else: no DXF came in.
The suites read by Import.readDXF, without the window, and were green. Claims, for plain names and
for names with an umlaut and with a Chinese letter (register 1468):
  - Open and Import show the dialog, which says how many objects the file has and takes a click;
    the cursor over it is the arrow, and none that was set for it stays behind;
  - both layers are there by their names, each with its line, in the colour of the layer;
  - the layer that is off in the file is hidden, the other shown;
  - Cancel leaves no document at Open, nothing in the document at Import, and no cursor;
  - with the dialog switched off both bring the file in without it;
  - of a file too long to count in a second the dialog says "more than", and of one with nothing it
    counts it says nothing; neither takes long.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets
from PySide6 import QtTest

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DRAFT = "User parameter:BaseApp/Preferences/Mod/Draft"
RED = (1.0, 0.0, 0.0)
BLUE = (0.0, 0.0, 1.0)
NAMES = {"plain": ("Kitchen", "Notes"), "letters": ("K\u00fcche", "\u0394 \u94a2")}
OK = QtWidgets.QDialogButtonBox.Ok
CANCEL = QtWidgets.QDialogButtonBox.Cancel
met = []


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + ascii(detail) if detail != "" else ""))
    return cond


def layer(name, colour):
    return [(0, b"LAYER"), (2, name), (70, b"0"), (62, colour), (6, b"CONTINUOUS")]


def line(name, y):
    ends = [(10, b"0"), (20, y), (30, b"0"), (11, b"9"), (21, y), (31, b"0")]
    return [(0, b"LINE"), (8, name)] + ends


def drawing(kind):
    """A DXF of two layers with a line each, one red, the other blue and off: its path"""
    shown, off = (name.encode() for name in NAMES[kind])
    records = [(0, b"SECTION"), (2, b"HEADER"), (9, b"$ACADVER"), (1, b"AC1021"), (0, b"ENDSEC")]
    records += [(0, b"SECTION"), (2, b"TABLES"), (0, b"TABLE"), (2, b"LAYER"), (70, b"2")]
    records += layer(shown, b"1") + layer(off, b"-5")
    records += [(0, b"ENDTAB"), (0, b"ENDSEC"), (0, b"SECTION"), (2, b"ENTITIES")]
    records += line(shown, b"0") + line(off, b"5") + [(0, b"ENDSEC"), (0, b"EOF")]
    path = os.path.join(OUT, kind + ".dxf").replace("\\", "/")
    with open(path, "wb") as f:
        f.write(b"".join(b"%3d\r\n%s\r\n" % record for record in records))
    return path


def by_the_window(command, path, button=None):
    """Runs File > Open or Import: the file typed into its dialog, the import's dialog answered"""
    del met[:]

    def look():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if isinstance(dialog, QtWidgets.QFileDialog):
            dialog.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(path)
            dialog.accept()
            return
        label = dialog.findChild(QtWidgets.QLabel, "label_Summary") if dialog else None
        if label is None:
            return
        cursor = QtGui.QGuiApplication.overrideCursor()
        arrow = cursor is None or cursor.shape() == QtCore.Qt.ArrowCursor
        met.append((label.text() if label.isVisible() else "", arrow))
        box = dialog.findChild(QtWidgets.QDialogButtonBox)
        QtTest.QTest.mouseClick(box.button(button or OK), QtCore.Qt.LeftButton)

    timer = QtCore.QTimer()
    timer.timeout.connect(look)
    timer.start(200)
    FreeCADGui.runCommand(command)
    timer.stop()
    # the wait cursor of the reading goes a moment after its end
    end = time.monotonic() + 15
    while QtGui.QGuiApplication.overrideCursor() is not None and time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)
    check(command + ": no cursor stays behind", QtGui.QGuiApplication.overrideCursor() is None)
    return met[0] if met else (None, None)


def judge(what, kind, doc):
    shown, off = NAMES[kind]
    layers = {
        o.Label: o
        for o in doc.Objects
        if getattr(getattr(o, "Proxy", None), "Type", "") == "Layer"
    }
    names = sorted(layers)
    if not check(what + ": both layers by their names", names == sorted((shown, off)), names):
        return
    for name, colour, visible in ((shown, RED, True), (off, BLUE, False)):
        lines = [o for o in layers[name].Group if hasattr(o, "Shape")]
        held = [o.Label for o in layers[name].Group]
        if not check(what + ": the layer has its line", len(lines) == 1, held):
            continue
        view = lines[0].ViewObject
        near = all(abs(a - b) < 0.01 for a, b in zip(view.LineColor, colour))
        check(what + ": in the layer's colour", near, view.LineColor)
        seen = (layers[name].ViewObject.Visibility, view.Visibility)
        told = ": shown" if visible else ": hidden, as it is off"
        check(what + told, seen == (visible, visible), seen)


def close():
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)


def main():
    options = FreeCAD.ParamGet(DRAFT)
    options.SetBool("dxfUseDraftVisGroups", True)
    options.SetBool("dxfGetOriginalColors", True)
    # Qt's own file dialog, which can be typed into from here
    dialogs = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    dialogs.SetBool("DontUseNativeDialog", True)
    close()
    for shown in (True, False):
        options.SetBool("dxfShowDialog", shown)
        for kind in NAMES:
            path = drawing(kind)
            for command in ("Std_Open", "Std_Import"):
                what = "%s, %s%s" % (command, kind, "" if shown else ", no dialog")
                into = FreeCAD.newDocument("Into") if command == "Std_Import" else None
                said, arrow = by_the_window(command, path)
                if shown:
                    check(what + ": the dialog counts the objects", " 2 " in (said or ""), said)
                    check(what + ": the arrow over it", arrow)
                else:
                    check(what + ": none came", not met, met)
                docs = list(FreeCAD.listDocuments().values())
                if check(what + ": one document", len(docs) == 1, len(docs)):
                    judge(what, kind, into or docs[0])
                close()

    options.SetBool("dxfShowDialog", True)
    path = drawing("plain")
    said, arrow = by_the_window("Std_Open", path, CANCEL)
    check("Open cancelled: no document", said and not FreeCAD.listDocuments(), said)
    doc = FreeCAD.newDocument("Into")
    said, arrow = by_the_window("Std_Import", path, CANCEL)
    check("Import cancelled: nothing in the document", said and not doc.Objects, said)

    with open(path, "rb") as f:
        head, last = f.read().split(b"  0\r\nENDSEC\r\n  0\r\nEOF\r\n")
    one = b"  0\r\nLINE\r\n  8\r\nNotes\r\n 10\r\n0\r\n" + b"999\r\nwords\r\n" * 5
    long = os.path.join(OUT, "long.dxf").replace("\\", "/")
    with open(long, "wb") as f:
        f.write(head)
        for _ in range(100):
            f.write(one * 25000)
    began = time.monotonic()
    import importDXF

    counts, whole = importDXF._count_entities(long)
    took = time.monotonic() - began
    os.remove(long)
    check("a long file: counted for a second at most", took < 2, "%.1f s" % took)
    check("... and in part", not whole and counts.get("LINE", 0) > 1000, counts)
    from DxfImportDialog import DxfImportDialog

    said = DxfImportDialog(counts, whole).dialog.label_Summary.text()
    check("... said so", "more than" in said, said)
    label = DxfImportDialog({}).dialog.label_Summary
    check("nothing counted: nothing said", label.isHidden(), label.text())
    close()


def run():
    try:
        main()
    except Exception:
        note("FAIL exception\n" + traceback.format_exc())
    note("DONE")
    os._exit(0)


QtCore.QTimer.singleShot(1500, run)
