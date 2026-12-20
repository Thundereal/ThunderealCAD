"""Mesh > Export writes the format the typed file name names (register 773).

The export dialog opens with "Binary STL (*.stl)" selected. A user who typed
"bracket.obj" and kept that type got a file named .obj holding binary STL:
the command took the format from the selected filter over the typed
extension (upstream picks it from the filter alone and never reads the
name). Now a typed extension that names a known mesh format the selected
filter does not cover wins; one the filter covers keeps the filter's
format (ASCII STL selected and "x.stl" typed stays ASCII STL); an unknown
extension keeps the filter's.

What is done: a mesh made from a box, exported five times through
Mesh > Export with the dialog driven as a user drives it (the name typed
into the name field, the type chosen in its box, Save):
  - "a.obj", the default type (Binary STL): an OBJ;
  - "b.ply", the default type: a PLY;
  - "c.stl", "ASCII STL (*.stl)" chosen: an ASCII STL;
  - "d.foo", the default type: "d.foo.stl", a binary STL (the dialog adds
    the type's extension to one no type knows);
  - "e.stl", the default type: a binary STL.
Each file's first bytes say what it is.

Run through scripts/gui-test.sh. Before the change: a.obj and b.ply are
binary STL.
"""
import os
import time
import traceback

import FreeCAD
import FreeCADGui
import Mesh
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
KEEP = []


def note(msg):
    with open(RESULT, "a") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def on_modal(handler, timeout=15.0):
    state = {"done": False}
    t0 = time.monotonic()
    timer = QtCore.QTimer()
    timer.setInterval(50)

    def tick():
        w = QtWidgets.QApplication.activeModalWidget()
        if w is not None and not state["done"]:
            state["done"] = True
            timer.stop()
            try:
                handler(w)
            except Exception:
                note("ABORT in the dialog: " + traceback.format_exc().replace("\n", " | "))
                w.reject()
        elif time.monotonic() - t0 > timeout:
            timer.stop()

    timer.timeout.connect(tick)
    timer.start()
    KEEP.append(timer)
    return state


def export(obj, path, type_text=None):
    """Mesh > Export with the name typed and, when given, the type chosen
    by the text it starts with."""
    def h(w):
        fd = w if isinstance(w, QtWidgets.QFileDialog) else w.findChild(QtWidgets.QFileDialog)
        if type_text:
            combo = fd.findChild(QtWidgets.QComboBox, "fileTypeCombo")
            for i in range(combo.count()):
                if combo.itemText(i).startswith(type_text):
                    combo.setCurrentIndex(i)
                    combo.activated.emit(i)
                    break
            pump(0.2)
        note("INFO type selected: %s" % fd.selectedNameFilter())
        edit = fd.findChild(QtWidgets.QLineEdit, "fileNameEdit")
        edit.setText(path)
        pump(0.2)
        box = fd.findChild(QtWidgets.QDialogButtonBox)
        box.button(QtWidgets.QDialogButtonBox.Save).click()
    FreeCADGui.Selection.clearSelection()
    FreeCADGui.Selection.addSelection(obj)
    state = on_modal(h)
    FreeCADGui.runCommand("Mesh_Export", 0)
    pump(0.5)
    return state["done"]


def kind(path):
    """What the file is, by its first bytes."""
    if not os.path.exists(path):
        return "missing"
    with open(path, "rb") as f:
        head = f.read(200)
    if head.startswith(b"ply"):
        return "PLY"
    if head.startswith(b"solid"):
        return "ASCII STL"
    text = head.decode("latin-1")
    if text.startswith("#") or text.startswith("v ") or "\nv " in text:
        return "OBJ"
    size = os.path.getsize(path)
    if size >= 84:
        with open(path, "rb") as f:
            f.seek(80)
            n = int.from_bytes(f.read(4), "little")
        if 84 + 50 * n == size:
            return "binary STL"
    return "unknown (%r)" % head[:16]


def run():
    FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog").SetBool(
        "DontUseNativeFileDialog", True)
    doc = FreeCAD.newDocument("Export")
    obj = doc.addObject("Mesh::Feature", "Cube")
    obj.Mesh = Mesh.createBox(10, 10, 10)
    doc.recompute()
    pump(1.0)
    # (typed, type chosen, the file written, what it is): the dialog adds
    # the chosen type's extension to a name whose extension no type knows
    cases = (("a.obj", None, "a.obj", "OBJ"), ("b.ply", None, "b.ply", "PLY"),
             ("c.stl", "ASCII STL", "c.stl", "ASCII STL"),
             ("d.foo", None, "d.foo.stl", "binary STL"),
             ("e.stl", None, "e.stl", "binary STL"))
    for name, type_text, written, want in cases:
        path = os.path.join(OUT, name)
        # an earlier run's file would bring up the dialog's "replace it?"
        for old in {path, os.path.join(OUT, written)}:
            if os.path.exists(old):
                os.remove(old)
        shown = export(obj, path, type_text)
        got = kind(os.path.join(OUT, written))
        note("INFO %s: dialog %s, file %s" % (name, shown, got))
        check("'%s' typed, the type %s: %s is %s" % (
            name, ("'%s' chosen" % type_text) if type_text else "left at its default",
            written, want), got == want, got)


def main():
    try:
        run()
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, lambda: QtCore.QCoreApplication.exit(0))


QtCore.QTimer.singleShot(1500, main)
