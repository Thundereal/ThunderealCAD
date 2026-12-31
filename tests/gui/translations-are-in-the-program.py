# SPDX-License-Identifier: LGPL-2.1-or-later
"""The translations of App, Base and Inspection come out of the program (register 1499).

App's and Base's language files were built into nothing, so their texts were English in every
language. Inspection kept built files in the source tree. With German chosen, for each of the
three: every finished translation of its German file in the source tree is what the program gives
for the text; and with English chosen again, the text itself. The modules that have an English file
only are asked for that they load at all: PMI, Surface, Import, Fluid.

What a file or a script holds stays as it is written in the program: in German a new document's
name, its unit system by its English text, and the list of those in the file it is saved to. Its
label is the user's, and is translated.
"""
import os
import time
import traceback
import zipfile
import xml.etree.ElementTree as ET

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
HERE = os.path.dirname(os.path.abspath(os.environ.get("GT_SCRIPT") or __file__))
SRC = os.path.join(HERE, "..", "..", "src")
FILES = {
    "App": "App/Resources/translations/App_de.ts",
    "Base": "Base/Resources/translations/Base_de.ts",
    "Inspection": "Mod/Inspection/Gui/Resources/translations/Inspection_de.ts",
}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    detail = str(detail).encode("ascii", "backslashreplace").decode()
    note(("PASS " if cond else "FAIL ") + name + (" | " + detail if detail else ""))
    return cond


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.005)


def finished(path):
    """(context, text, comment, translation) of each finished one that is another text"""
    found = []
    for context in ET.parse(path).getroot().findall("context"):
        for message in context.findall("message"):
            text, to = message.findtext("source"), message.find("translation")
            if to is not None and to.get("type") is None and to.text and to.text != text:
                found.append((context.findtext("name"), text, message.findtext("comment"), to.text))
    return found


def given(context, text, comment):
    return QtCore.QCoreApplication.translate(context, text, comment)


def choose(language):
    FreeCADGui.setLocale(language)
    settle(1.5)


def run():
    try:
        for module in ("InspectionGui", "PMIGui", "SurfaceGui", "ImportGui"):
            __import__(module)
        FreeCADGui.activateWorkbench("FluidWorkbench")
        check("the modules with new translation folders load", True)
        choose("German")
        for name, path in FILES.items():
            texts = finished(os.path.join(SRC, path))
            wrong = [(t, given(c, t, k)) for c, t, k, to in texts if given(c, t, k) != to]
            check("%s: its German comes out, %d texts" % (name, len(texts)),
                  texts and not wrong, wrong[:3])
        doc = FreeCAD.newDocument()
        check("in German a new document has a German label and the name it always had",
              doc.Name == "Unnamed" and doc.Label == "Unbenannt", (doc.Name, doc.Label))
        plain = "MKS (m, kg, s, degree)"
        doc.UnitSystem = plain
        shown = FreeCAD.Units.listSchemas(1)
        check("its unit system is set and read by the English text, shown in German",
              doc.UnitSystem == plain and shown == "MKS (m, kg, s, Grad)", (doc.UnitSystem, shown))
        path = os.path.join(OUT, "german.FCStd").replace("\\", "/")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("Document.xml").decode("utf-8")
        check("and so it is in the file", plain in xml and "Grad" not in xml)
        doc = FreeCAD.openDocument(path)
        check("opened again it has it", doc.UnitSystem == plain, doc.UnitSystem)
        FreeCAD.closeDocument(doc.Name)
        choose("English")
        for name, path in FILES.items():
            texts = finished(os.path.join(SRC, path))
            wrong = [t for c, t, k, _to in texts if given(c, t, k) != t]
            check("%s: in English the texts are as written" % name, not wrong, wrong[:3])
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, run)
