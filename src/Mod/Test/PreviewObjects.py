# SPDX-License-Identifier: LGPL-2.1-or-later
"""An object made as a preview is seen, and is nowhere else (register 1232).

A tool that shows what it is about to make puts an object into the document for it and
removes it when it is done. A crash before that left the object in the recovered session,
and in the file from the next save on, not in the tree: nothing the user made, and hard to
find. addObject(type, name, preview=True) makes one that belongs to nobody but the tool.
Run headless with:  FreeCADCmd -t PreviewObjects

Claims:
  - the object says it is a preview, an ordinary one that it is not;
  - its making, its changes and its removal are in no undo step and open none, with the
    transaction log on and off, in a transaction and out of one;
  - what is undone and redone around it leaves it as it is: made before the step, in it
    or after it;
  - an undo that brings back a link to one removed since leaves the link empty;
  - no row of the transaction log is for it alone, and a session that crashed with one
    there comes back without it, and with the rest;
  - a file, and a copy of it saved, have none, and the rest whole;
  - it is not copied, alone or with what it is in;
  - a real object that links to one is saved without the link, and the Report view names
    both; the link of an object that links to a real one too keeps that;
  - a recompute runs, and a job for a worker is made, with one there.
"""
import json
import os
import re
import shutil
import tempfile
import unittest
import zipfile

import FreeCAD
from CrashRecovery import consoleExe

SESSION = r"""
import FreeCAD, json, os, pathlib, sqlite3, time
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
doc = FreeCAD.newDocument("Session")
doc.UndoMode = 1
def step(name, change):
    doc.openTransaction(name)
    change()
    doc.commitTransaction()
step("first", lambda: doc.addObject("App::FeatureTest", "First"))
if int(os.environ["PO_PREVIEW"]):
    shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
    shown.Label = "shown"
    shown.Integer = 7
step("last", lambda: doc.addObject("App::FeatureTest", "Last"))
if int(os.environ["PO_PREVIEW"]):
    shown.Integer = 8
log = pathlib.Path(doc.TransientDir, "history", "log.db").as_uri() + "?mode=ro"
end = time.monotonic() + 120
while time.monotonic() < end:
    db = sqlite3.connect(log, uri=True)
    try:
        if db.execute("SELECT 1 FROM txn WHERE name = 'last'").fetchone():
            break
    except sqlite3.OperationalError:
        pass
    finally:
        db.close()
    time.sleep(0.05)
time.sleep(1)
with open(os.environ["PO_OUT"], "w") as f:
    json.dump({"dir": doc.TransientDir, "objects": [o.Name for o in doc.Objects]}, f)
os._exit(0)
"""

BACK = r"""
import FreeCAD, json, os
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
try:
    doc = FreeCAD.recoverDocument(os.environ["PO_DIR"])
    out = {"objects": sorted(o.Name for o in doc.Objects)}
except Exception as e:
    out = {"error": str(e)}
with open(os.environ["PO_OUT"], "w") as f:
    json.dump(out, f)
os._exit(0)
"""


class PreviewObjects(unittest.TestCase):
    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.addCleanup(self.param.SetInt, "TransactionLog", self.mode)
        self.dir = tempfile.mkdtemp(prefix="fc-preview-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.docs = []
        self.addCleanup(self.closeAll)

    def closeAll(self):
        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)

    def new(self, log=2, name="Preview"):
        self.param.SetInt("TransactionLog", log)
        doc = FreeCAD.newDocument(name)
        self.docs.append(doc.Name)
        doc.UndoMode = 1
        return doc

    def opened(self, path):
        doc = FreeCAD.openDocument(path)
        self.docs.append(doc.Name)
        return doc

    def add(self, doc, name, step):
        doc.openTransaction(step)
        obj = doc.addObject("App::FeatureTest", name)
        doc.commitTransaction()
        return obj

    def names(self, doc):
        return sorted(o.Name for o in doc.Objects)

    def told(self, action):
        """What the console says as `action` runs"""
        said = []

        def hear(_who, text, _level):
            said.append(text)

        FreeCAD.Console.AttachObserver(hear)
        try:
            action()
        finally:
            FreeCAD.Console.DetachObserver(hear)
        return "".join(said)

    def testItSaysSo(self):
        doc = self.new()
        self.assertTrue(doc.addObject("App::FeatureTest", "Shown", preview=True).Preview)
        self.assertFalse(doc.addObject("App::FeatureTest", "Real").Preview)
        self.assertFalse(doc.addObject("App::FeatureTest", "Real", preview=False).Preview)

    def testItIsNoStep(self):
        for log in (2, 0):
            with self.subTest(log=log):
                doc = self.new(log)
                self.add(doc, "Real", "real")
                rows = len(doc.getTransactionLog()) if log else 0
                shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
                shown.Integer = 5
                shown.Label = "something"
                shown.addProperty("App::PropertyString", "Mine")
                shown.Mine = "x"
                doc.removeObject(shown.Name)
                self.assertEqual(doc.UndoNames, ["real"])
                if log:
                    self.assertEqual(len(doc.getTransactionLog()), rows)
                self.assertEqual(self.names(doc), ["Real"])

    def testInATransactionItIsNoPartOfIt(self):
        for log in (2, 0):
            with self.subTest(log=log):
                doc = self.new(log)
                self.add(doc, "Real", "real")
                doc.openTransaction("only a preview")
                shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
                shown.Integer = 5
                doc.commitTransaction()
                self.assertEqual(doc.UndoNames, ["real"])
                doc.openTransaction("both")
                shown.Integer = 6
                doc.Real.Integer = 9
                doc.commitTransaction()
                self.assertEqual(doc.UndoNames, ["both", "real"])
                doc.undo()
                self.assertEqual((doc.Real.Integer, shown.Integer), (4711, 6))
                doc.openTransaction("cancelled")
                shown.Integer = 7
                doc.Real.Integer = 10
                doc.abortTransaction()
                self.assertEqual((doc.Real.Integer, shown.Integer), (4711, 7))

    def testUndoLeavesItAsItIs(self):
        for log in (2, 0):
            with self.subTest(log=log):
                doc = self.new(log)
                before = doc.addObject("App::FeatureTest", "Before", preview=True)
                doc.openTransaction("step")
                doc.addObject("App::FeatureTest", "Real")
                during = doc.addObject("App::FeatureTest", "During", preview=True)
                doc.Real.Integer = 3
                doc.commitTransaction()
                after = doc.addObject("App::FeatureTest", "After", preview=True)
                previews = (before, during, after)
                for i, obj in enumerate(previews):
                    obj.Integer = i
                for _ in range(2):
                    doc.undo()
                    self.assertEqual(self.names(doc), ["After", "Before", "During"])
                    doc.redo()
                    self.assertEqual(self.names(doc), ["After", "Before", "During", "Real"])
                    self.assertEqual(doc.Real.Integer, 3)
                    self.assertEqual([o.Integer for o in previews], [0, 1, 2])
                # gone in the middle, the steps are as they were
                for obj in previews:
                    doc.removeObject(obj.Name)
                doc.undo()
                self.assertEqual(self.names(doc), [])
                doc.redo()
                self.assertEqual(self.names(doc), ["Real"])
                self.assertEqual(doc.UndoNames, ["step"])

    def testAnUndoneLinkToOneGoneIsNone(self):
        """A step may hold a link to a preview that was removed since

        Not claimed of an App::Link's own link (PropertyXLink), which finds its
        object by name: with none of that name it keeps the later value.
        """
        for log in (2, 0):
            with self.subTest(log=log):
                doc = self.new(log)
                real = self.add(doc, "Real", "real")
                kept = self.add(doc, "Kept", "kept")
                shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
                for target in (shown, kept):
                    doc.openTransaction("link to " + target.Name)
                    real.Link = target
                    real.LinkList = [target, kept]
                    real.LinkSub = (target, ["Part"])
                    real.LinkSubList = [(target, "One"), (kept, "Two")]
                    doc.commitTransaction()
                doc.removeObject("Shown")
                self.assertEqual(real.Link, kept)
                doc.undo()
                self.assertIsNone(real.Link)
                self.assertEqual([o.Name for o in real.LinkList], ["Kept"])
                self.assertIsNone(real.LinkSub)
                self.assertEqual([o.Name for o, _ in real.LinkSubList], ["Kept"])
                doc.undo()
                self.assertIsNone(real.Link)
                doc.redo()
                self.assertIsNone(real.Link)
                doc.redo()
                self.assertEqual(real.Link, kept)
                doc.recompute()
                self.assertEqual(self.names(doc), ["Kept", "Real"])

    def testAFileHasNone(self):
        doc = self.new()
        real = self.add(doc, "Real", "real")
        group = doc.addObject("App::DocumentObjectGroup", "Group")
        group.addObject(real)
        doc.addObject("App::FeatureTest", "Shown", preview=True)
        self.add(doc, "Later", "later")
        files = (("saveAs", "saved.FCStd"), ("saveCopy", "copy.FCStd"),
                 ("saveAs", "saved.TStd"), ("saveCopy", "copy.TStd"))
        for how, path in files:
            path = os.path.join(self.dir, path)
            getattr(doc, how)(path)
            with zipfile.ZipFile(path) as z:
                texts = {n: z.read(n).decode("utf-8", "replace") for n in z.namelist()
                         if n.endswith(".xml")}
            self.assertEqual([n for n, text in texts.items() if re.search(r'"Shown"', text)], [], how)
            self.assertIsNotNone(doc.getObject("Shown"), how)
        FreeCAD.closeDocument(doc.Name)
        for _, path in files:
            back = self.opened(os.path.join(self.dir, path))
            self.assertEqual(self.names(back), ["Group", "Later", "Real"], path)
            self.assertEqual([o.Name for o in back.Group.Group], ["Real"], path)
            FreeCAD.closeDocument(back.Name)

    def testItIsNotCopied(self):
        doc = self.new()
        real = self.add(doc, "Real", "real")
        shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
        real.Link = shown
        other = self.new(name="Other")
        other.copyObject([real, shown], False)
        self.assertEqual(self.names(other), ["Real"])
        other.copyObject(real, True)
        self.assertEqual(self.names(other), ["Real", "Real001"])
        self.assertIsNone(other.Real.Link)

    def testALinkToOneIsSaidAndNotSaved(self):
        doc = self.new()
        real = self.add(doc, "Real", "real")
        kept = self.add(doc, "Kept", "kept")
        shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
        shown.Label = "What is shown"
        real.Link = shown
        real.LinkList = [kept, shown]
        path = os.path.join(self.dir, "linked.FCStd")
        said = self.told(lambda: doc.saveAs(path))
        for word in ("Real", "What is shown"):
            self.assertIn(word, said)
        self.assertNotIn("Kept", said)
        # what was saved without it is not changed itself
        self.assertEqual(real.Link, shown)
        FreeCAD.closeDocument(doc.Name)
        back = self.opened(path)
        self.assertEqual(self.names(back), ["Kept", "Real"])
        self.assertIsNone(back.Real.Link)
        self.assertEqual([o.Name for o in back.Real.LinkList if o], ["Kept"])

    def testARecomputeRuns(self):
        doc = self.new()
        real = self.add(doc, "Real", "real")
        shown = doc.addObject("App::FeatureTest", "Shown", preview=True)
        real.touch()
        doc.recompute()
        self.assertEqual(real.ExecCount, 1)
        self.assertTrue(real.isValid())
        self.assertTrue(shown.isValid())
        self.assertEqual(doc.UndoNames[-1], "real")

    def testACrashLeavesNone(self):
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")

        def child(code, tag, **env):
            home, temp = (os.path.join(self.dir, tag + end) for end in ("-home", "-temp"))
            os.makedirs(home)
            os.makedirs(temp)
            script = os.path.join(self.dir, tag + "_child.py")
            out = os.path.join(self.dir, tag + ".json")
            with open(script, "w") as f:
                f.write(code)
            full = dict(os.environ, FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp, PO_OUT=out,
                        **env)
            full.pop("FREECAD_USER_DATA", None)
            done = subprocess.run([exe, script], capture_output=True, timeout=300, env=full)
            said = (done.stdout + done.stderr).decode("utf-8", "replace")
            self.assertTrue(os.path.exists(out), said)
            with open(out) as f:
                return json.load(f)

        # the control: that this session comes back at all
        for preview in (0, 1):
            made = child(SESSION, "made%d" % preview, PO_PREVIEW=str(preview))
            self.assertEqual("Shown" in made["objects"], bool(preview))
            back = child(BACK, "back%d" % preview, PO_DIR=made["dir"])
            self.assertEqual(back, {"objects": ["First", "Last"]}, "preview %d" % preview)
