"""However the window saves, what another process saved meanwhile is kept (register 1379).

save-merges-another-process.py saves by a call; a user saves by a command, and a
command may not change a document that is still being filled in. The document the
merge reads the other's rows into is one of the program's own.

Claims, with the documents opened here, and one FreeCADCmd run that opens each
file too, changes a value, adds an object, deletes one and saves:
  - Save, Save All, a Python command, a macro, Save as the window closes and Save
    as the program quits each merge it: the document (still open) and the file
    have both sides, for a compact file, a standard file and a folder;
  - Save does so too in a document opened through a link to its file, or through a
    link to a link, where the other process saves the file by its own name (1382);
  - the same value changed on both sides: Save writes nothing, byte for byte;
  - a file this program cannot read whole: Save, Save All and Save on close write
    nothing, a box says why and offers another name, the document stays changed;
  - a command may open a version and a branch, make a branch and import a file.
"""
import json
import os
import re
import shutil
import sys
import traceback
import zipfile

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtGui, QtWidgets

from freecad import hiddenprocess

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
ROOT = os.path.join(OUT, "anothers")
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
FORMS = ("compact", "standard", "folder")
# opened through this many links, and saved by Save
LINKED = {"link": 1, "chain": 2}
WAYS = ("save", "python", "macro", "close", "all")
SUFFIX = {"compact": ".TStd", "standard": ".FCStd", "folder": ""}

files = {}  # key: path
seen = []  # the boxes answered: (title, text)
answer = {}


def note(msg):
    with open(RESULT, "a", encoding="utf-8") as f:
        f.write(str(msg) + "\n")


def check(name, cond, detail=""):
    note(("PASS " if cond else "FAIL ") + name + (" | " + str(detail) if detail != "" else ""))
    return cond


def settle(ms=0):
    t = QtCore.QElapsedTimer()
    t.start()
    while True:
        QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        if t.elapsed() >= ms and not FreeCADGui.isBuildingVisuals():
            break


def answerBoxes():
    """Save where that is asked, No to another name, Discard to a close that
    failed only where the case says so."""
    box = QtWidgets.QApplication.activeModalWidget()
    if box is None:
        return
    B = QtWidgets.QMessageBox
    if isinstance(box, B):
        seen.append((box.windowTitle(), box.text()))
        for button in (B.Save, answer.get("failed", B.Cancel), B.No, B.Cancel, B.Ok):
            found = box.button(button)
            if found is not None:
                found.click()
                return
    seen.append((box.metaObject().className(), box.windowTitle()))
    box.close()


def names(path):
    """The objects in the file, and the box's width in it"""
    if os.path.isdir(path):
        with open(os.path.join(path, "Document.xml"), encoding="utf-8") as f:
            text = f.read()
    else:
        with zipfile.ZipFile(path) as z:
            text = z.read("Document.xml").decode("utf-8")
    return {n for n in ("Box", "Goes", "FromElsewhere", "FromHere") if '"%s"' % n in text}


def content(path):
    if not os.path.isdir(path):
        with open(path, "rb") as f:
            return f.read()
    found = {}
    for folder, _, entries in os.walk(path):
        for entry in entries:
            with open(os.path.join(folder, entry), "rb") as f:
                found[os.path.relpath(os.path.join(folder, entry), path)] = f.read()
    return found


def linksOf(key, form):
    """The links to that file, the last one what is opened: of the file's own
    name, which is the document's too, each in a folder of its own"""
    count = LINKED.get(key.split("_")[0], 0)
    return [os.path.join(ROOT, "links%d" % i, key + SUFFIX[form]) for i in range(count)]


def made(key, form):
    path = os.path.join(ROOT, key + SUFFIX[form])
    if form == "folder":
        os.makedirs(path)
    doc = FreeCAD.newDocument(key)
    doc.UndoMode = 1
    doc.SaveSchemaVersion = 4 if form == "standard" else 5
    doc.BlobCompression = "Deflate"
    doc.openTransaction("make")
    doc.addObject("Part::Box", "Box")
    doc.addObject("App::FeaturePython", "Goes")
    doc.recompute()
    doc.commitTransaction()
    doc.saveAs(path)
    FreeCAD.closeDocument(doc.Name)
    way = path
    for to in linksOf(key, form):
        os.makedirs(os.path.dirname(to), exist_ok=True)
        os.symlink(way, to, target_is_directory=form == "folder")
        way = to
    doc = FreeCAD.openDocument(way)
    doc.UndoMode = 1
    doc.SaveSchemaVersion = 4 if form == "standard" else 5
    settle()
    # not modified by that setting: Save All saves what is
    FreeCADGui.getDocument(doc.Name).save()
    files[key] = path


def linksCanBeMade():
    """Windows lets only some users make them"""
    try:
        os.symlink(os.path.join(ROOT, "nothing"), os.path.join(ROOT, "probe"))
    except OSError as e:
        note("the links are left out, none can be made here: %s" % e)
        return False
    os.remove(os.path.join(ROOT, "probe"))
    return True


def theOther(keys):
    """One other process: opens each of these files, changes it and saves it"""
    exe = os.path.join(
        FreeCAD.getHomePath(),
        "bin",
        FreeCAD.ConfigGet("ExeName") + "Cmd" + (".exe" if sys.platform == "win32" else ""),
    )
    script = os.path.join(ROOT, "other_saves.py")
    with open(script, "w", encoding="utf-8") as f:
        f.write(
            "import FreeCAD, json\n"
            "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
            "p.SetInt('TransactionLog', 2)\n"
            "for key, path in json.loads(%r).items():\n"
            "    doc = FreeCAD.openDocument(path)\n"
            "    doc.UndoMode = 1\n"
            "    doc.SaveSchemaVersion = 4 if path.endswith('.FCStd') else 5\n"
            "    doc.openTransaction('theirs')\n"
            "    if key.startswith('conflict'):\n"
            "        doc.Box.Length = 7\n"
            "    doc.Box.Width = 30\n"
            "    doc.commitTransaction()\n"
            "    doc.openTransaction('theirs too')\n"
            "    doc.addObject('Part::Sphere', 'FromElsewhere')\n"
            "    doc.removeObject('Goes')\n"
            "    doc.recompute()\n"
            "    doc.commitTransaction()\n"
            "    doc.save()\n"
            "    FreeCAD.closeDocument(doc.Name)\n"
            "    print('saved', key, flush=True)\n" % json.dumps({k: files[k] for k in keys})
        )
    done = hiddenprocess.run([exe, script], capture_output=True, timeout=240)
    out = done.stdout.decode("utf-8", "replace")
    saved = set(re.findall(r"saved (\w+)", out))
    check("the other process saved every file", saved == set(keys), set(keys) - saved)


def cannotBeRead(key):
    """What the other added is of a kind this program does not know"""
    path = files[key]
    whole = path + ".whole"
    shutil.move(path, whole)
    with zipfile.ZipFile(whole) as z, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
        for name in z.namelist():
            data = z.read(name)
            if name == "Document.xml":
                data = data.replace(b"Part::Sphere", b"NoSuch::Kind")
            out.writestr(name, data)


def ours(key):
    doc = FreeCAD.getDocument(key)
    FreeCAD.setActiveDocument(key)
    FreeCADGui.setActiveDocument(key)
    for view in FreeCADGui.getDocument(key).mdiViewsOfType("Gui::View3DInventor"):
        FreeCADGui.getMainWindow().setActiveWindow(view)
    doc.openTransaction("ours")
    doc.Box.Length = 20
    doc.addObject("Part::Cylinder", "FromHere")
    doc.recompute()
    doc.commitTransaction()
    settle()
    return doc


class Saves:
    def GetResources(self):
        return {"MenuText": "Saves the active document"}

    def Activated(self):
        FreeCAD.ActiveDocument.save()


class Opens:
    """What a command may do with the program's own documents"""

    said = {}

    def GetResources(self):
        return {"MenuText": "Opens versions and branches"}

    def Activated(self):
        doc = FreeCAD.ActiveDocument
        version = max(v["num"] for v in doc.getTransactionVersions())
        for what, call in (
            ("a version is opened", lambda: doc.openTransactionVersion(version)),
            ("a branch is made and opened", lambda: doc.openTransactionBranch("aside")),
            ("a branch is opened by its name", lambda: FreeCAD.openDocument(doc.FileName + "@aside@")),
            ("a file is imported", lambda: doc.importTransactionFork(files["python_compact"])),
        ):
            try:
                got = call()
                self.said[what] = (
                    not got.get("stopped_at") if isinstance(got, dict) else got is not None,
                    got if isinstance(got, dict) else got.Name,
                )
            except BaseException as e:
                self.said[what] = (False, repr(e))


def action(name):
    t = QtCore.QElapsedTimer()
    t.start()
    while t.elapsed() < 10000:
        for a in FreeCADGui.getMainWindow().findChildren(QtGui.QAction):
            if a.objectName() == name and a.isEnabled():
                a.trigger()
                return
        settle(100)
    raise RuntimeError("no action to trigger: " + name)


def save(way):
    if way == "save" or way in LINKED:
        action("Std_Save")
    elif way == "all":
        action("Std_SaveAll")
    elif way == "python":
        FreeCADGui.runCommand("Probe_Saves")
    elif way == "macro":
        # from its editor, as F6 runs it
        FreeCADGui.open(os.path.join(ROOT, "saves.FCMacro"))
        settle(200)
        FreeCADGui.runCommand("Std_DlgMacroExecuteDirect")
    elif way == "close":
        FreeCADGui.runCommand("Std_CloseActiveWindow")
    settle(100)


def took(way, form):
    key = way + "_" + form
    doc = FreeCAD.listDocuments().get(key)
    if way in LINKED:
        links = linksOf(key, form)
        check(
            "%s, %s: it is open by a link, and each link is one still" % (way, form),
            all(map(os.path.islink, links))
            and doc is not None
            and os.path.normpath(doc.FileName) == os.path.normpath(links[-1]),
            (doc and doc.FileName, links),
        )
    if doc is not None:
        pull = doc.getLastSavePull()
        check(
            "%s, %s: it is merged here" % (way, form),
            pull["merged"]
            and pull["rows"] > 0
            and (doc.Box.Length.Value, doc.Box.Width.Value) == (20, 30)
            and {o.Name for o in doc.Objects} == {"Box", "FromElsewhere", "FromHere"}
            # (a save by a script that merges leaves the mark on, as ever)
            and (way in ("python", "macro") or not FreeCADGui.getDocument(key).Modified),
            (pull, [o.Name for o in doc.Objects], doc.Box.Width.Value),
        )
        FreeCAD.closeDocument(key)
    elif way != "close":
        check("%s, %s: the document is open" % (way, form), False)
    doc = FreeCAD.openDocument(files[key])
    got = (doc.Box.Length.Value, doc.Box.Width.Value, sorted(o.Name for o in doc.Objects))
    check(
        "%s, %s: the file has both sides" % (way, form),
        got == (20, 30, ["Box", "FromElsewhere", "FromHere"]),
        got,
    )
    FreeCAD.closeDocument(doc.Name)
    settle()


def refused(way, key):
    """A save that cannot take it all"""
    before = content(files[key])
    del seen[:]
    save(way)
    check("%s: nothing is written" % key, content(files[key]) == before)
    doc = FreeCAD.listDocuments().get(key)
    if not check("%s: the document is still open" % key, doc is not None):
        return
    check("%s: and still changed" % key, FreeCADGui.getDocument(key).Modified)
    pull = doc.getLastSavePull()
    check("%s: the save says it stopped" % key, pull.get("stopped") and not pull["merged"], pull)
    said = [text for _, text in seen if "Not saved" in text]
    check(
        "%s: a box says so, and what can be done" % key,
        len(said) == 1 and "save it under another name" in said[0] and "left as it is" in said[0],
        seen,
    )


def run():
    timer = QtCore.QTimer(FreeCADGui.getMainWindow())
    timer.timeout.connect(answerBoxes)
    timer.start(100)
    run.timer = timer
    try:
        PARAM.SetInt("TransactionLog", 2)
        shutil.rmtree(ROOT, True)
        os.makedirs(ROOT)
        macro = os.path.join(ROOT, "saves.FCMacro")
        with open(macro, "w", encoding="utf-8") as f:
            f.write("import FreeCAD\nFreeCAD.ActiveDocument.save()\n")
        FreeCADGui.addCommand("Probe_Saves", Saves())
        FreeCADGui.addCommand("Probe_Opens", Opens())
        # Save All saves every document open: one round after another
        linked = tuple(LINKED) if linksCanBeMade() else ()
        for way in WAYS + linked:
            for form in FORMS:
                made("%s_%s" % (way, form), form)
        settle(300)
        theOther(list(files))
        for way in ("save", "python", "macro", "close") + linked:
            for form in FORMS:
                ours(way + "_" + form)
                save(way)
                took(way, form)
        for form in FORMS:
            ours("all_" + form)
        save("all")
        for form in FORMS:
            took("all", form)

        cut = ("cut_save", "cut_close", "cut_all")
        made("conflict", "compact")
        for key in cut:
            made(key, "standard")
        theOther(("conflict",) + cut)
        for key in cut:
            cannotBeRead(key)
        ours("conflict")
        before = content(files["conflict"])
        shown = []

        def look():
            # the panel runs a loop of its own until it is closed
            for w in QtWidgets.QApplication.topLevelWidgets():
                if w.objectName() == "TransactionMergeDialog" and w.isVisible():
                    texts = [t.text() for t in w.findChildren(QtWidgets.QLabel) if t.isVisible()]
                    shown.append(texts)
                    w.close()

        QtCore.QTimer.singleShot(2000, look)
        save("save")
        settle(2500)
        pull = FreeCAD.getDocument("conflict").getLastSavePull()
        check(
            "conflict: nothing is written, and the merge waits",
            content(files["conflict"]) == before
            and pull["conflicts"] == ["Box.Length"]
            and pull["pending"]
            and not pull["merged"],
            pull,
        )
        check("conflict: the user sees it, to pick a side", len(shown) == 1, (shown, seen[-2:]))
        doc = FreeCAD.getDocument("conflict")
        check(
            "conflict: no side was picked for them",
            (doc.Box.Length.Value, doc.Box.Width.Value) == (20, 10)
            and FreeCADGui.getDocument("conflict").Modified,
            (doc.Box.Length.Value, doc.Box.Width.Value),
        )
        FreeCAD.closeDocument("conflict")
        settle(100)

        for way in ("save", "close", "all"):
            ours("cut_" + way)
            refused(way, "cut_" + way)
            if "cut_" + way in FreeCAD.listDocuments():
                FreeCAD.closeDocument("cut_" + way)
            settle(100)

        doc = FreeCAD.openDocument(files["save_compact"])
        doc.UndoMode = 1
        settle(100)
        FreeCADGui.runCommand("Probe_Opens")
        settle(300)
        for what, (ok, detail) in Opens.said.items():
            check("in a command, " + what, ok, detail)
        check("in a command, all four were tried", len(Opens.said) == 4)
        for name in list(FreeCAD.listDocuments()):
            if not name.startswith("quit_"):
                FreeCAD.closeDocument(name)
        settle(200)

        for form in FORMS:
            made("quit_" + form, form)
        theOther(["quit_" + form for form in FORMS])
        for form in FORMS:
            ours("quit_" + form)
        QtWidgets.QApplication.instance().aboutToQuit.connect(gone)
        QtCore.QTimer.singleShot(60000, lambda: (note("FAIL the program quits"), note("DONE")))
        QtCore.QTimer.singleShot(0, FreeCADGui.getMainWindow().close)
    except BaseException:
        note("FAIL run:\n" + traceback.format_exc())
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


def gone():
    for form in FORMS:
        got = names(files["quit_" + form])
        check(
            "quit, %s: the file has both sides" % form,
            got == {"Box", "FromElsewhere", "FromHere"},
            sorted(got),
        )
    note("DONE")


QtCore.QTimer.singleShot(1500, run)
