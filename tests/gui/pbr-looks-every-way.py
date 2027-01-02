"""The PBR look of a part comes back by every way out of a document and in again.

Register 1665. A list of looks has a shading model, and a file of the .FCStd
format has no place for it in the list itself: a steel came back from there as
a light grey plastic.

A part is PBR as a whole, one face of it is Steel, held by its name; a link to
the part has a face in a colour of its own; a second part is painted by number.

Claims, what each object states and what is drawn being the same after each:
  - a .FCStd, a .TStd and a folder, saved, closed and opened;
  - the .FCStd opened, saved as .TStd, and back;
  - a document recovered from a crash;
  - copied and pasted, by the clipboard;
  - the change to PBR taken back out of the log, and that taken back;
  - a part in the Phong model stays in it, and its file says nothing of PBR;
  - a file whose PBR looks are damaged opens with the colours beside them, all
    else as it was, and a box names the parts where the window opened it, the
    report view where a script did.
"""
import os
import re
import shutil
import traceback
import zipfile

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore, QtWidgets

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
DOCS = App.ParamGet("User parameter:BaseApp/Preferences/Document")
NAMES = ("Cut", "Link", "Plain", "Painted")


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + ("" if cond else " | " + str(detail)))
    return cond


def settle(ms=300):
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(ms, loop.quit)
    loop.exec()


def ready(doc):
    still = 0
    for _ in range(200):
        settle(50)
        busy = (Gui.getDocument(doc.Name).ActiveView is None or doc.Restoring
                or Gui.isBuildingVisuals())
        still = 0 if busy else still + 1
        if still == 2:
            break
    settle(200)


def numbers(m):
    """A look as a file keeps it: a byte a colour's component"""
    def byte(c):
        return tuple(round(v * 255) for v in c)
    if m.PBR:
        return ("PBR", byte(m.DiffuseColor), round(m.Metallic * 255), round(m.Roughness, 4))
    return ("Phong", byte(m.DiffuseColor), byte(m.SpecularColor), round(m.Shininess, 4))


def content(doc, names=NAMES):
    """What is stated and what is drawn. A Link has no drawn list of its own."""
    out = {}
    for name in names:
        obj = doc.getObject(name)
        looks = obj.ElementAppearance
        out[name] = {
            "stated": sorted((n, looks.own(n), numbers(m)) for n, m in looks.items()),
            "drawn": [numbers(m) for m in obj.ViewObject.ShapeAppearance]
            if name != "Link" else None,
        }
    return out


def differences(want, got):
    return {n: (want[n], got.get(n)) for n in want if want[n] != got.get(n)}


def pbr(color, metallic, roughness):
    m = App.Material()
    m.PBR = True
    m.DiffuseColor = color
    m.Metallic, m.Roughness = metallic, roughness
    return m


def box(doc, name, x):
    obj = doc.addObject("Part::Box", name)
    obj.Placement.Base = App.Vector(x, 0, 0)
    return obj


def make():
    doc = App.newDocument("Looks")
    doc.UndoMode = 1
    cut = doc.addObject("Part::Cut", "Cut")
    cut.Base, cut.Tool = box(doc, "Block", 0), box(doc, "Tool", 5)
    plain, painted = box(doc, "Plain", 40), box(doc, "Painted", 60)
    link = doc.addObject("App::Link", "Link")
    link.LinkedObject = cut
    link.Placement.Base = App.Vector(0, 20, 0)
    doc.recompute()
    plain.ViewObject.ShapeColor = (0.2, 0.6, 0.2)
    doc.openTransaction("To PBR")
    steel = pbr((0.57, 0.573, 0.588), 0.96, 0.33)
    cut.ViewObject.setElementAppearances(
        {"Face": pbr((0.8, 0.2, 0.2), 0.0, 0.77), "Face2": steel})
    link.ElementAppearance.setLook("Face1", App.Material(
        DiffuseColor=(0.2, 0.2, 0.8), Shininess=0.25))
    painted.ViewObject.ShapeAppearance = [
        pbr((0.8, 0.6, 0.2), 1.0, 0.2 + i / 10) for i in range(6)]
    doc.commitTransaction()
    doc.recompute()
    ready(doc)
    return doc


def close(doc):
    App.closeDocument(doc.Name)
    settle(200)


def reopened(doc, path):
    if not os.path.splitext(path)[1]:
        os.makedirs(path)
    doc.saveAs(path)
    close(doc)
    doc = App.openDocument(path)
    ready(doc)
    return doc


def recovered(doc, number):
    doc.getTransactionLog(0, 1)   # waits until all is written
    crashed = os.path.join(App.getUserCachePath(), "FreeCAD_Doc_looks_abcdef_9999900%d" % number)
    os.makedirs(crashed)
    for sub in ("history", "blobs"):
        if os.path.isdir(os.path.join(doc.TransientDir, sub)):
            shutil.copytree(os.path.join(doc.TransientDir, sub), os.path.join(crashed, sub))
    close(doc)
    doc = App.recoverDocument(crashed)
    ready(doc)
    return doc


def pasted(doc):
    """Cut and what it is made of, and the painted box, in a new document"""
    Gui.Selection.clearSelection()
    for name in ("Cut", "Painted"):
        Gui.Selection.addSelection(doc.getObject(name))

    def accept():
        dialog = QtWidgets.QApplication.activeModalWidget()
        if dialog is not None:
            note("INFO a box at the copy or paste: %s" % dialog.objectName())
            dialog.accept()
            QtCore.QTimer.singleShot(300, accept)
    QtCore.QTimer.singleShot(400, accept)
    Gui.runCommand("Std_Copy")
    settle(500)
    other = App.newDocument("Other")
    settle(200)
    QtCore.QTimer.singleShot(400, accept)
    Gui.runCommand("Std_Paste")
    settle(1000)
    ready(other)
    return other


def xml_of(path):
    with zipfile.ZipFile(path) as z:
        return z.read("Document.xml").decode() + z.read("GuiDocument.xml").decode()


def damaged(path, want):
    """Every PBR look of the file is no number any more"""
    broken = os.path.join(OUT, "damaged.FCStd")
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(broken, "w", zipfile.ZIP_DEFLATED) as b:
        for entry in a.infolist():
            data = a.read(entry.filename)
            if entry.filename.endswith("ocument.xml"):
                data = re.sub(rb'(<PBRLooks [^>]*looks=")[^"]*"', rb'\1no number"', data)
            b.writestr(entry.filename, data)
    told, heard = [], []

    def hear(_notifier, message, level, *_rest):
        if str(level) == "Error" and "PBR looks" in message:
            heard.append(message.strip())

    def read_box():
        for w in QtWidgets.QApplication.topLevelWidgets():
            if isinstance(w, QtWidgets.QMessageBox) and w.isVisible():
                told.append(" ".join([w.text(), w.informativeText(), w.detailedText()]
                                     + [x.text() for x in w.findChildren(QtWidgets.QLabel)]))
                w.done(0)
    timer = QtCore.QTimer()
    timer.timeout.connect(read_box)
    timer.start(100)
    App.Console.AttachObserver(hear)
    doc = App.openDocument(broken)
    ready(doc)
    settle(1000)
    App.Console.DetachObserver(hear)
    check("opened by a script: the report view names them, and no box",
          not told and any("#Cut." in m for m in heard) and any("#Painted." in m for m in heard)
          and not any("#Plain." in m for m in heard), (told, heard))
    close(doc)
    Gui.open(broken)
    doc = App.ActiveDocument
    ready(doc)
    settle(1500)
    timer.stop()
    got = content(doc)
    check("damaged looks: the colours beside them are taken",
          "PBR" not in str(got) and [d[1] for d in got["Cut"]["drawn"]]
          == [d[1] for d in want["Cut"]["drawn"]], got)
    check("and the rest is as it was", all(got[n] == want[n] for n in ("Plain", "Link")), got)
    check("one box names the parts, and not the others",
          len(told) == 1 and "Cut" in told[0] and "Painted" in told[0]
          and "Plain" not in told[0], told)
    close(doc)


def run():
    DOCS.SetInt("TransactionLog", 2)
    doc = make()
    want = content(doc)
    note("INFO %s" % want)
    check("as made: the part is PBR and its face a steel",
          [n[2][0] for n in want["Cut"]["stated"]] == ["PBR"]
          and want["Cut"]["drawn"][1][2] == 245 and want["Cut"]["drawn"][0][2] == 0, want["Cut"])
    check("as made: the link's face, and the painted box by number",
          want["Link"]["stated"][0][2][1] == (51, 51, 204, 255)
          and len(set(want["Painted"]["drawn"])) == 6, want["Link"])
    check("as made: the plain box is not", want["Plain"]["drawn"][0][0] == "Phong")

    if doc.undoTransactionFromLog([r["seq"] for r in doc.getTransactionLog()
                                   if r.get("name") == "To PBR"][-1]):
        settle(300)
        check("taken back out of the log: nothing is PBR",
              "PBR" not in str(content(doc)), content(doc))
        doc.undo()
        settle(300)
        got = differences(want, content(doc))
        check("and that taken back: all of it is as it was", not got, got)
    else:
        check("the change can be taken back out of the log", False)

    other = pasted(doc)
    got = differences({n: want[n] for n in ("Cut", "Painted")},
                      content(other, ("Cut", "Painted")))
    check("copied and pasted", not got, got)
    close(other)

    for name in ("looks.FCStd", "looks.TStd", "again.FCStd", "looks"):
        path = os.path.join(OUT, name)
        doc = reopened(doc, path)
        got = differences(want, content(doc))
        check("saved as %s and opened" % (name if "." in name else "a folder"), not got, got)
        if name == "looks.FCStd":
            xml = xml_of(path)
            at = xml.index('name="Plain"', xml.index("<ObjectData"))
            stated = xml[at:xml.index("</Object>", at)]
            check("the file states PBR looks, and none for the box that has none",
                  "<PBRLooks" in xml and "ElementAppearance" in stated
                  and "PBRLooks" not in stated, stated[:400])
            damaged(path, want)
    for number, path in enumerate(("crash.FCStd", "crash.TStd")):
        doc = reopened(doc, os.path.join(OUT, path))
        doc.UndoMode = 1
        doc.openTransaction("New")
        doc.Cut.ElementAppearance.setLook("Face3", pbr((0.2, 0.6, 0.2), 0.4, 0.25))
        doc.commitTransaction()
        doc.recompute()
        settle(300)
        want = content(doc)
        doc = recovered(doc, number)
        got = differences(want, content(doc))
        check("recovered from a crash of %s" % path, not got, got)
    close(doc)


def go():
    try:
        run()
    except Exception:
        note("FAIL the script ended in an error | " + traceback.format_exc())
    finally:
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, Gui.getMainWindow().close)


QtCore.QTimer.singleShot(2500, go)
