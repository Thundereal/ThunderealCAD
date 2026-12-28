# SPDX-License-Identifier: LGPL-2.1-or-later
"""Save As in the standard format asks about lost content only where there is some (register 1263).

Every solid carries a material, the library's "Default" one unless told otherwise. The standard
format names a card by its id alone, and the program's own library is on every computer that has
the program, so with one of its cards nothing is lost. It was asked about all the same: "File
content will be dropped", for any solid.
Claims, with the program's own commands and dialogs:
  1. a box with a card of the program's library is saved as x.FCStd with no question, and has its
     card when opened again;
     The same with the card gone through a .TStd file (one without a history) and back;
  2. so is one whose card is an older version of such a card, looking otherwise and the same in its
     name and its physical values;
  3. asked about are a texture image on a look, a card of the user's own library (the file is for
     another computer), a card in no library, and a card of the program's with a value changed;
     Cancel writes no file, and the text names what is lost and the .TStd that keeps it;
  4. with "Save anyway" the file is written.
"""
import os
import time
import traceback
import zipfile

import FreeCAD
import FreeCADGui
import Materials
from PySide import QtCore, QtGui, QtWidgets

OUT = os.path.realpath(os.environ["GT_OUT"])
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
STEEL = "92589471-a6cb-4bbc-b748-d425a17dea7d"
DEFAULT = "7f9fd73b-50c9-41d8-b7b2-575a030c1eeb"
dialogs = []
names = []    # what the file dialog is to be answered with
answers = []  # the button to press in the question


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))


def settle(seconds=0.5):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtCore.QCoreApplication.processEvents()
        time.sleep(0.01)


def answer():
    box = QtWidgets.QApplication.activeModalWidget()
    if isinstance(box, QtWidgets.QFileDialog):
        if names:
            box.findChild(QtWidgets.QLineEdit, "fileNameEdit").setText(names.pop())
            box.accept()
        else:
            box.reject()
        return
    if not isinstance(box, QtWidgets.QMessageBox):
        return
    dialogs.append(box.windowTitle() + " | " + box.text() + " | " + box.informativeText())
    want = answers.pop() if answers else "Cancel"
    for button in box.buttons():
        if button.text().replace("&", "") == want:
            button.click()
            return
    box.reject()


def saveAs(name, *presses):
    """Std_SaveAs under `name`; the questions it brought"""
    dialogs.clear()
    names[:] = [os.path.join(OUT, name)]
    answers[:] = list(presses)
    FreeCADGui.runCommand("Std_SaveAs")
    settle(1.0)
    return list(dialogs)


def standard(name):
    path = os.path.join(OUT, name)
    if not os.path.isfile(path):
        return False
    with zipfile.ZipFile(path) as archive:
        return b"<Document " in archive.read("Document.xml")[:1000]


def box(name, material=None):
    doc = FreeCAD.newDocument(name)
    doc.SaveSchemaVersion = 4
    obj = doc.addObject("Part::Box", "Box")
    if material:
        obj.ShapeMaterial = material
    doc.recompute()
    settle()
    return doc


def own(density, uuid=None):
    """A card with a density, a new one or a changed copy of the library's"""
    manager = Materials.MaterialManager()
    card = manager.getMaterial(uuid) if uuid else Materials.Material()
    if not uuid:
        card.Name = "Own"
        card.addPhysicalModel(Materials.UUIDs().Density)
    card.setPhysicalValue("Density", density)
    return card


def silent(name, material, through=False):
    doc = box(name, material)
    if through:
        path = os.path.join(OUT, name.lower() + "-through.TStd")
        doc.SaveSchemaVersion = 5
        doc.saveCopy(path, False)
        FreeCAD.closeDocument(doc.Name)
        with zipfile.ZipFile(path) as archive:
            check("%s: the instrument: a .TStd file" % name,
                  b"<FCDocument " in archive.read("Document.xml")[:1000])
        doc = FreeCAD.openDocument(path)
        doc.SaveSchemaVersion = 4
        settle()
    card = doc.Box.ShapeMaterial.Name
    asked = saveAs(name.lower() + ".FCStd", "Save anyway")
    check("%s: saved as a standard file" % name, standard(name.lower() + ".FCStd"))
    check("%s: with no question" % name, not asked, asked)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(os.path.join(OUT, name.lower() + ".FCStd"))
    check("%s: opened, it has its card" % name,
          bool(card) and doc.Box.ShapeMaterial.Name == card, card)
    FreeCAD.closeDocument(doc.Name)


def asked(name, material=None, texture=None):
    doc = box(name, material)
    if texture:
        doc.Box.ViewObject.ShapeAppearance.setTextureFile("basecolor", texture)
        settle()
    said = saveAs(name.lower() + ".FCStd", "Cancel")
    check("3 %s: asked about" % name, len(said) == 1 and "dropped" in said[0], said)
    text = said[0].lower() if said else ""
    check("3 %s: the text names images, materials and .TStd" % name,
          "image" in text and "material" in text and ".tstd" in text)
    check("3 %s: Cancel writes no file" % name,
          not os.path.exists(os.path.join(OUT, name.lower() + ".FCStd")))
    said = saveAs(name.lower() + ".FCStd", "Save anyway")
    check("4 %s: Save anyway writes it" % name,
          len(said) == 1 and standard(name.lower() + ".FCStd"), said)
    FreeCAD.closeDocument(doc.Name)


def run():
    timer = QtCore.QTimer()
    timer.timeout.connect(answer)
    timer.start(100)
    general = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Dialog")
    had = general.GetBool("DontUseNativeDialog", True)
    general.SetBool("DontUseNativeDialog", True)
    manager = Materials.MaterialManager()
    try:
        silent("Plain", None)
        silent("Steel", manager.getMaterial(STEEL))
        silent("Through", manager.getMaterial(STEEL), through=True)
        older = manager.getMaterial(DEFAULT)
        older.setAppearanceValue("Shininess", "0.9000")
        check("2 the instrument: an older card has another content",
              older.ContentHash != manager.getMaterial(DEFAULT).ContentHash)
        silent("Older", older, through=True)

        image = QtGui.QImage(8, 8, QtGui.QImage.Format_RGB32)
        image.fill(QtGui.QColor(200, 40, 40))
        image.save(os.path.join(OUT, "look.png"))
        asked("Texture", texture=os.path.join(OUT, "look.png"))
        manager.save("User", own("7001 kg/m^3"), "Test1263/Own.FCMat", overwrite=True)
        manager.refresh()
        mine = manager.getMaterialByPath("Test1263/Own.FCMat", "User")
        check("3 the instrument: the library has the user's card",
              manager.getMaterial(mine.UUID).ContentHash == mine.ContentHash)
        asked("Library", mine)
        asked("Nowhere", own("7002 kg/m^3"))
        asked("Changed", own("12345 kg/m^3", STEEL))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        general.SetBool("DontUseNativeDialog", had)
        timer.stop()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
