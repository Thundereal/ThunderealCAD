# SPDX-License-Identifier: LGPL-2.1-or-later
"""A save that writes a model's IFC file too says which file (register 1351).

Saving a document writes the IFC file of its project 0.1 s later. The question before it names
the file, and is asked about one in another folder also when "Ask again next time" is off.

Real documents, saved by Std_Save, closed and opened again, and the real box. Claims:
  - the question switched off, the IFC file in another folder than the document: asked all the
    same, with the path in the text; on Cancel the file is as it was; the preference stays off;
  - on OK it is written, and the next save of this session asks no more;
  - the question switched off, the IFC file beside the document: nothing is asked, it is written;
  - the question switched on, beside the document: asked, with the path;
  - Save IFC File of a document that is itself the IFC project names a path elsewhere too.
"""
import hashlib
import os
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
IFC = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/NativeIFC")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")
        f.flush()


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail else ""))
    return cond


def settle(seconds=0.6):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        QtWidgets.QApplication.processEvents()
        time.sleep(0.01)


def digest(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


class Answer(QtCore.QObject):
    """Answers every box that comes up, and keeps its texts"""

    def __init__(self, accept):
        super().__init__()
        self.accept = accept
        self.asked = []
        self.timer = QtCore.QTimer(self)
        self.timer.timeout.connect(self.look)
        self.timer.start(50)

    def look(self):
        box = QtWidgets.QApplication.activeModalWidget()
        if box is None:
            return
        self.asked.append(" ".join(w.text() for w in box.findChildren(QtWidgets.QLabel)))
        box.accept() if self.accept else box.reject()


def during(action, accept):
    answer = Answer(accept)
    action()
    settle()
    answer.timer.stop()
    return answer.asked


def slashes(path):
    return path.replace("\\", "/")


def folder(name):
    path = os.path.join(OUT, name)
    os.makedirs(path, exist_ok=True)
    return path


def model(name, ifc, whole=False):
    """A document with an IFC project kept in the file given, saved, closed and opened again,
    then the project changed. The document and its project"""
    from nativeifc import ifc_tools

    ifc_tools.create_ifcfile().write(ifc)
    doc = FreeCAD.newDocument(name)
    if whole:
        ifc_tools.convert_document(doc, filename=ifc, strategy=3, silent=True)
    else:
        ifc_tools.create_document_object(doc, filename=ifc, strategy=3, silent=True)
    doc.recompute()
    settle()
    path = os.path.join(folder("documents"), name + ".TStd")
    during(lambda: doc.saveAs(path), True)
    FreeCAD.closeDocument(doc.Name)
    doc = FreeCAD.openDocument(path)
    settle()
    if whole:
        project = doc
    else:
        project = [o for o in doc.Objects if hasattr(o, "IfcFilePath")][0]
    ifc_tools.get_ifcfile(project)
    return doc, project


def change(project, text):
    from nativeifc import ifc_tools

    entity = ifc_tools.get_ifc_element(project)
    ifc_tools.set_attribute(ifc_tools.get_ifcfile(project), entity, "Description", text)
    project.Modified = True


def save(doc):
    FreeCAD.setActiveDocument(doc.Name)
    FreeCADGui.SendMsgToActiveView("Save")


def run():
    # the workbench is what looks at saves
    FreeCADGui.activateWorkbench("BIMWorkbench")
    settle()
    elsewhere = os.path.join(folder("elsewhere"), "house.ifc")
    IFC.SetBool("AskBeforeSaving", False)
    doc, project = model("Elsewhere", elsewhere)

    change(project, "one")
    before = digest(elsewhere)
    asked = during(lambda: save(doc), False)
    check("a file elsewhere is asked about with the question off", len(asked) == 1, asked)
    check("and is named", any("elsewhere/house.ifc" in slashes(t) for t in asked), asked)
    check("on Cancel it is as it was", digest(elsewhere) == before)
    check("the question stays off", not IFC.GetBool("AskBeforeSaving", True))

    asked = during(lambda: save(doc), True)
    check("after a Cancel the next save asks again", len(asked) == 1, asked)
    check("on OK it is written", digest(elsewhere) != before)
    change(project, "two")
    before = digest(elsewhere)
    asked = during(lambda: save(doc), True)
    check("once agreed to it is asked about no more", asked == [], asked)
    check("and it is written", digest(elsewhere) != before)
    FreeCAD.closeDocument(doc.Name)

    beside = os.path.join(folder("documents"), "beside.ifc")
    doc, project = model("Beside", beside)
    change(project, "one")
    before = digest(beside)
    asked = during(lambda: save(doc), True)
    check("a file beside the document is not asked about with the question off", asked == [], asked)
    check("and is written", digest(beside) != before)
    IFC.SetBool("AskBeforeSaving", True)
    change(project, "two")
    asked = during(lambda: save(doc), True)
    check("with the question on it is asked about, and named",
          len(asked) == 1 and "documents/beside.ifc" in slashes(asked[0]), asked)
    FreeCAD.closeDocument(doc.Name)

    IFC.SetBool("AskBeforeSaving", False)
    whole = os.path.join(folder("elsewhere"), "whole.ifc")
    doc, project = model("Whole", whole, True)
    change(doc, "one")
    before = digest(whole)
    asked = during(lambda: FreeCADGui.runCommand("IFC_Save"), False)
    check("Save IFC File names a file elsewhere",
          len(asked) == 1 and "elsewhere/whole.ifc" in slashes(asked[0]), asked)
    check("and on Cancel leaves it", digest(whole) == before)


def main():
    try:
        import ifcopenshell  # noqa: F401
    except ImportError:
        note("SKIP no ifcopenshell")
    else:
        try:
            run()
        except Exception:
            note("ABORT " + traceback.format_exc())
    IFC.RemBool("AskBeforeSaving")
    note("DONE")
    for name in list(FreeCAD.listDocuments()):
        FreeCAD.closeDocument(name)
    QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(1000, main)
