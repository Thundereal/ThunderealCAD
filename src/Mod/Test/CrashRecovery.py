# SPDX-License-Identifier: LGPL-2.1-or-later
"""A crashed session is recovered, or it is still there to recover.

Register 857. Run headless with:  FreeCADCmd -t CrashRecovery

What a crash leaves of a session -- its transaction log, and the files attached to its
document -- is in the transient directory it had, and nowhere else. The recovery used to
move them into the new document's own directory first and rebuild the document after. A
step that failed after the move closed that document, which deletes its directory: the
whole session went with one error, a full disk the likeliest. A copy that failed was
passed over, and the old directory deleted all the same.

The rule: the old directory stays whole until the document is rebuilt and its new
directory can be recovered from by itself, and goes last.

Each case makes a session in a console program of its own, saved once and edited after it,
with files attached before and after the save, that ends without closing anything. It is
recovered in another such program. FC_RECOVERY_TEST=fail:<step> makes the recovery throw
at that step, kill:<step> ends the process there. Claims:
  - a recovery that fails at any step leaves every file of the directory as it was, and
    raises an error that says nothing was lost and names the directory; a second try,
    nothing in the way, gives the whole session back;
  - a process killed at any step leaves at least one directory the next start offers, and
    each one it offers gives the whole session back;
  - a recovered document's directory, its process killed before anything is saved, gives
    the whole session back by itself, and the old directory is gone;
  - an attached file that cannot be read stops nothing: the rest is recovered, the file is
    named, and the old directory is kept;
  - so is one that only an undo would bring back;
  - where the file system makes no hard link the files are copied, read-only ones too;
  - the folder of the attached files emptied, or gone, is no folder without any: all of
    them are said missing, and the old directory is kept. One that cannot be looked into
    makes the recovery fail, nothing lost: what is in it may be all there;
  - a log another program holds, or that is damaged, is said to be that;
  - a session recovered whole whose directory cannot be taken away has a note that says
    so, for the next start that offers it;
  - the files attached are as they were in the recovered document, read-only where they
    were, the old directory gone;
  - the document recovered is saved in its place, its file holding a history or none, and
    touched or not; a file that another program saved meanwhile is not written over
    (register 1549);
  - a part of its file that could not be read is asked of that file again: its bytes are in
    what is saved after the recovery, as after any other session, and a sound copy of the
    file put in its place gives the part back. With the file gone the first save says which
    objects are without a part, once (register 1492);
  - that file held by another program while the session is recovered: the user is told so and
    the session is kept; let go in the middle, or recovered again after, all is there
    (register 1622);
  - on a volume that fills up, whatever the recovery says, no attached file is lost: this
    one needs a small volume of its own, FC_TEST_SMALL_VOLUME=<an empty folder on a volume
    of at most 200 MB>, which it fills; without it, skipped.

The children are given a FREECAD_USER_HOME of their own: they never touch the profile, or
the sessions, of whoever runs this.
"""
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import threading
import time
import sys
import tempfile
import unittest
import zipfile

import FreeCAD

LIMIT = 300


def hold(path):
    """No other program can read the file until what this gives is called, once or more"""
    if sys.platform == "win32":
        import ctypes

        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.CreateFileW.restype = ctypes.c_void_p
        kernel.CreateFileW.argtypes = [
            ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p,
            ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handles = [kernel.CreateFileW(path, 0x80000000, 0, None, 3, 0x80, None)]
        if handles[0] in (None, ctypes.c_void_p(-1).value):
            raise OSError(ctypes.get_last_error(), path)

        def release():
            while handles:
                kernel.CloseHandle(handles.pop())

        return release
    mode = os.stat(path).st_mode
    os.chmod(path, 0)
    return lambda: os.chmod(path, mode)


KILLED = 86
STEPS = ("blobs", "log", "taken", "restored", "replayed", "rebuilt", "durable", "retired")
# the steps with the old directory still in use, where a failure is one
FAILING = STEPS[:-1]

MAKE = r"""
import FreeCAD, hashlib, json, os, pathlib, random, sqlite3, time
where, count, size = os.environ["CR_WHERE"], int(os.environ["CR_COUNT"]), int(os.environ["CR_SIZE"])
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
doc = FreeCAD.newDocument("Session")
doc.UndoMode = 1
made = {}
rand = random.Random(857)
# A crash with every commit on the disk: a session killed before the last ones
# are written comes back as it was before them, which is another matter
# (register 929: 5 ms after a commit on an idle box, over 100 with a busy disk)
def written(name):
    log = pathlib.Path(doc.TransientDir, "history", "log.db").as_uri() + "?mode=ro"
    end = time.monotonic() + 120
    while time.monotonic() < end:
        db = sqlite3.connect(log, uri=True)
        try:
            if db.execute("SELECT 1 FROM txn WHERE name = ?", (name,)).fetchone():
                return
        except sqlite3.OperationalError:
            pass    # being written
        finally:
            db.close()
        time.sleep(0.05)
    print("NOT WRITTEN in 120 s: " + name)
def attach(i):
    path = os.path.join(where, "attached%d.bin" % i)
    data = rand.randbytes(size)
    with open(path, "wb") as f:
        f.write(data)
    doc.openTransaction("attach %d" % i)
    obj = doc.addObject("App::FeaturePython", "Holder%d" % i)
    obj.addProperty("App::PropertyFileIncluded", "File")
    obj.addProperty("App::PropertyString", "Note")
    obj.File = path
    obj.Note = "note %d" % i
    doc.commitTransaction()
    os.remove(path)
    made[obj.Name] = [hashlib.sha1(data).hexdigest(), obj.Note]
    if os.environ.get("CR_REPLACE"):
        # Each on the disk before the next: what waits is written in one go,
        # into one segment (register 1062)
        written("attach %d" % i)
def obj_name(i):
    return "Holder%d" % i
for i in range(count // 2):
    attach(i)
doc.saveAs(os.path.join(where, "Session.TStd"))
for i in range(count // 2, count):
    attach(i)
replaced = None
if os.environ.get("CR_REPLACE"):
    # the last one's file replaced: what it was, only an undo needs
    replaced = made[obj_name(count - 1)][0]
    path = os.path.join(where, "replaced.bin")
    data = rand.randbytes(size)
    with open(path, "wb") as f:
        f.write(data)
    doc.openTransaction("replace")
    doc.getObject(obj_name(count - 1)).File = path
    doc.commitTransaction()
    made[obj_name(count - 1)][0] = hashlib.sha1(data).hexdigest()
with open(os.path.join(where, "made.json"), "w") as f:
    json.dump({"made": made, "dir": doc.TransientDir, "replaced": replaced}, f)
written("replace" if replaced else "attach %d" % (count - 1))
time.sleep(2)
os._exit(0)
"""

RECOVER = r"""
import FreeCAD, hashlib, json, os
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
out = {"told": []}
# what the console tells its user, kept here: this program ends with no flush
def told(who, text, level):
    if level == "Warning":
        out["told"].append(text)
FreeCAD.Console.AttachObserver(told)
try:
    doc = FreeCAD.recoverDocument(os.environ["CR_DIR"])
    out["dir"] = doc.TransientDir
    blobs = os.path.join(doc.TransientDir, "blobs")
    out["writable"] = {}
    for n in sorted(os.listdir(blobs)):
        try:
            out["writable"][n] = bool(os.stat(os.path.join(blobs, n)).st_mode & 0o200)
        except FileNotFoundError:
            # Only a pack goes while the document is open, and only once another
            # one of its number has its files
            number = n.rsplit(".", 1)[0] + "."
            if not n.startswith("seg-") or not any(
                    o != n and o.startswith(number) for o in os.listdir(blobs)):
                raise
    out["found"] = {}
    for obj in doc.Objects:
        if not hasattr(obj, "File"):
            continue
        sha, path = None, obj.File
        if path and os.path.exists(path):
            with open(path, "rb") as f:
                sha = hashlib.sha1(f.read()).hexdigest()
        out["found"][obj.Name] = [sha, obj.Note]
except Exception as e:
    out["error"] = str(e)
with open(os.environ["CR_OUT"], "w") as f:
    json.dump(out, f)
os._exit(0)
"""


# A sheet whose texts would read as something else, changed after its save
SHEET = r"""
import FreeCAD, json, os, pathlib, sqlite3, time
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
doc = FreeCAD.newDocument("Sheets")
doc.UndoMode = 1
doc.saveAs(os.path.join(os.environ["CR_WHERE"], "sheets.TStd"))
doc.openTransaction("make")
sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
for cell, text in json.loads(os.environ["CR_TEXTS"]).items():
    sheet.set(cell, text)
doc.recompute()
doc.commitTransaction()
log = pathlib.Path(doc.TransientDir, "history", "log.db").as_uri() + "?mode=ro"
end = time.monotonic() + 120
while time.monotonic() < end:
    db = sqlite3.connect(log, uri=True)
    try:
        if db.execute("SELECT 1 FROM txn WHERE name = 'make'").fetchone():
            break
    except sqlite3.OperationalError:
        pass    # being written
    finally:
        db.close()
    time.sleep(0.05)
with open(os.path.join(os.environ["CR_WHERE"], "dir.txt"), "w") as f:
    f.write(doc.TransientDir)
os._exit(0)
"""

READ_SHEET = r"""
import FreeCAD, json, os
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
doc = FreeCAD.recoverDocument(os.environ["CR_DIR"])
with open(os.environ["CR_OUT"], "w") as f:
    json.dump({c: doc.Sheet.getContents(c) for c in json.loads(os.environ["CR_TEXTS"])}, f)
os._exit(0)
"""


# One step of a document of one box: made, changed and left without a save, recovered and saved
PLACE = r"""
import FreeCAD, json, os, pathlib, sqlite3, time
E = os.environ
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt(
    "TransactionLog", int(E["CR_LOG"]))
out = {}
path = E["CR_FILE"]
def written(doc, name):
    log = pathlib.Path(doc.TransientDir, "history", "log.db").as_uri() + "?mode=ro"
    end = time.monotonic() + 120
    while time.monotonic() < end:
        db = sqlite3.connect(log, uri=True)
        try:
            if db.execute("SELECT 1 FROM txn WHERE name = ?", (name,)).fetchone():
                return
        except sqlite3.OperationalError:
            pass    # being written
        finally:
            db.close()
        time.sleep(0.05)
    out["error"] = "NOT WRITTEN: " + name
def change(doc, name, length):
    doc.UndoMode = 1
    doc.openTransaction(name)
    doc.Box.Length = length
    doc.recompute()
    doc.commitTransaction()
try:
    if E["CR_DO"] == "make":
        doc = FreeCAD.newDocument("Place")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.saveAs(path)
    elif E["CR_DO"] == "crash":
        doc = FreeCAD.openDocument(path)
        if E["CR_SAVE"]:
            change(doc, "first", 22)
            doc.save()
        change(doc, "last", 33)
        written(doc, "last")
        time.sleep(1)
        out["dir"] = doc.TransientDir
    elif E["CR_DO"] == "other":
        doc = FreeCAD.openDocument(path)
        change(doc, "theirs", 44)
        doc.save()
    elif E["CR_DO"] == "recover":
        doc = FreeCAD.recoverDocument(E["CR_DIR"])
        out["recovered"] = doc.Box.Length.Value
        doc.save()
        out["file"] = doc.FileName
        # and once more: the file is this document's from here
        change(doc, "again", 55)
        doc.save()
    elif E["CR_DO"] == "read":
        out["length"] = FreeCAD.openDocument(path).Box.Length.Value
except Exception as e:
    out["error"] = str(e)
with open(E["CR_OUT"], "w") as f:
    json.dump(out, f)
os._exit(0)
"""


# The same with a part damaged: what each step told, and what became of the part
PART = r"""
import FreeCAD, json, os, pathlib, sqlite3, time
E = os.environ
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
out = {"steps": []}
told = []
def tell(who, text, level):
    if level in ("Warning", "Error"):
        told.append(text)
FreeCAD.Console.AttachObserver(tell)
def step(name, what):
    del told[:]
    what()
    out["steps"].append([name, list(told)])
def change(name, length):
    doc.UndoMode = 1
    doc.openTransaction(name)
    doc.Box.Length = length
    doc.recompute()
    doc.commitTransaction()
def state():
    return [len(doc.Many.Shape.Faces), doc.Many.getStatusString()]
path = E["CR_FILE"]
try:
    if E["CR_DO"] == "make":
        import Part
        doc = FreeCAD.newDocument("Place")
        doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Feature", "Many").Shape = Part.makeCompound(
            [Part.makeBox(1, 1, 1 + i / 10, FreeCAD.Vector(2 * i, 0, 0)) for i in range(40)])
        doc.recompute()
        doc.saveAs(path)
    elif E["CR_DO"] == "crash":
        doc = FreeCAD.openDocument(path)
        out["state"] = state()
        if E["CR_SAVE"]:
            change("first", 22)
            doc.save()
        change("last", 33)
        log = pathlib.Path(doc.TransientDir, "history", "log.db").as_uri() + "?mode=ro"
        end = time.monotonic() + 120
        found = None
        while not found and time.monotonic() < end:
            db = sqlite3.connect(log, uri=True)
            try:
                found = db.execute("SELECT 1 FROM txn WHERE name = 'last'").fetchone()
            except sqlite3.OperationalError:
                pass    # being written
            finally:
                db.close()
            time.sleep(0.05)
        time.sleep(1)
        out["dir"] = doc.TransientDir
    elif E["CR_DO"] == "recover":
        def recover():
            global doc
            doc = FreeCAD.recoverDocument(E["CR_DIR"])
        step("recover", recover)
        out["state"] = state()
        out["length"] = doc.Box.Length.Value
        step("first", lambda: doc.saveAs(E["CR_AS"]) if E["CR_AS"] else doc.save())
        change("again", 55)
        step("second", doc.save)
        out["file"] = doc.FileName
except Exception as e:
    out["error"] = str(e)
with open(E["CR_OUT"], "w") as f:
    json.dump(out, f)
os._exit(0)
"""


def part(path, put=None):
    """The bytes of the largest shape in the archive as they are stored; `put` in their place"""
    with zipfile.ZipFile(path) as z:
        shapes = [i for i in z.infolist() if i.filename.endswith(".brp")]
        big = max(shapes, key=lambda i: i.compress_size)
    with open(path, "r+b" if put else "rb") as f:
        f.seek(big.header_offset + 26)
        lengths = f.read(4)
        f.seek(big.header_offset + 30 + int.from_bytes(lengths[:2], "little")
               + int.from_bytes(lengths[2:], "little"))
        if put:
            f.write(put * big.compress_size)
            return put * big.compress_size
        return f.read(big.compress_size)


def consoleExe():
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


def contents(path):
    """The files under `path` that are the session's: relative name -> hash"""
    out = {}
    for root, _dirs, files in os.walk(path):
        for name in files:
            full = os.path.join(root, name)
            rel = os.path.relpath(full, path).replace(os.sep, "/")
            # SQLite's own: looking at the log to offer it folds the WAL in
            if rel.startswith("history/log.db"):
                continue
            with open(full, "rb") as f:
                out[rel] = hashlib.sha1(f.read()).hexdigest()
    return out


class CrashRecovery(unittest.TestCase):
    COUNT = 6
    SIZE = 300000

    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.skipTest("no FreeCADCmd beside this build")
        self.dir = tempfile.mkdtemp(prefix="fc-recovery-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.runs = 0

    def child(self, code, temp, **env):
        """`code` in a console program of its own, its temporary folder `temp`"""
        self.runs += 1
        home = os.path.join(self.dir, "home%d" % self.runs)
        os.makedirs(home)
        os.makedirs(temp, exist_ok=True)
        script = os.path.join(self.dir, "child%d_%d.py" % (os.getpid(), self.runs))
        with open(script, "w") as f:
            f.write(code)
        full = dict(os.environ, FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp, **env)
        for name in ("FREECAD_USER_DATA", "FC_RECOVERY_TEST"):
            if name not in env:
                full.pop(name, None)
        done = subprocess.run([self.exe, script], capture_output=True, timeout=LIMIT, env=full)
        self.said = (done.stdout + done.stderr).decode("utf-8", "replace")
        return done.returncode

    def session(self, count=None, size=None, **env):
        """A session that crashed: its transient directory and what it had"""
        where = os.path.join(self.dir, "work")
        os.makedirs(where, exist_ok=True)
        self.child(MAKE, os.path.join(self.dir, "crashtemp"), CR_WHERE=where,
                   CR_COUNT=str(count or self.COUNT), CR_SIZE=str(size or self.SIZE), **env)
        with open(os.path.join(where, "made.json")) as f:
            made = json.load(f)
        self.assertTrue(os.path.exists(os.path.join(made["dir"], "history", "log.db")), self.said)
        self.assertNotIn("NOT WRITTEN", self.said)
        self.replaced = made["replaced"]
        return made["dir"], made["made"]

    def copyOf(self, crashed, temp):
        """That directory again, under `temp`, as a crash there would have left it"""
        os.makedirs(temp, exist_ok=True)
        to = os.path.join(temp, os.path.basename(crashed))
        shutil.copytree(crashed, to)
        return to

    def recover(self, crashed, temp, test=None):
        out = os.path.join(self.dir, "out%d.json" % self.runs)
        env = {"CR_DIR": crashed, "CR_OUT": out}
        if test:
            env["FC_RECOVERY_TEST"] = test
        code = self.child(RECOVER, temp, **env)
        if not os.path.exists(out):
            return {"code": code}
        with open(out) as f:
            return dict(json.load(f), code=code)

    def offered(self, temp):
        """What the next start would offer: the directories with a log in them"""
        return sorted(os.path.join(temp, n) for n in os.listdir(temp)
                      if "_Doc_" in n and os.path.exists(os.path.join(temp, n, "history", "log.db")))

    def testASheetsTextsAreTheTextsTheyWere(self):
        """Register 1427: '123 came back as a number, '=1+1 as a formula"""
        texts = {"A1": "'123", "A2": "'=1+1", "A3": "words"}
        env = {"CR_WHERE": self.dir, "CR_TEXTS": json.dumps(texts)}
        self.child(SHEET, os.path.join(self.dir, "sheettemp"), **env)
        with open(os.path.join(self.dir, "dir.txt")) as f:
            crashed = f.read()
        out = os.path.join(self.dir, "sheet.json")
        self.child(READ_SHEET, os.path.join(self.dir, "readtemp"), CR_DIR=crashed, CR_OUT=out,
                   **env)
        self.assertTrue(os.path.exists(out), self.said)
        with open(out) as f:
            self.assertEqual(json.load(f), texts)

    def place(self, do, path, log, code=PLACE, **env):
        out = os.path.join(self.dir, "place%d.json" % self.runs)
        self.child(code, os.path.join(self.dir, "placetemp"), CR_DO=do, CR_FILE=path,
                   CR_LOG=str(log), CR_OUT=out, **env)
        self.assertTrue(os.path.exists(out), self.said)
        with open(out) as f:
            return json.load(f)

    def testTheDocumentIsSavedInItsPlace(self):
        """Register 1549: a file without a history was taken for one another process saved"""
        # The history's setting as the file is made, and as it is edited; a save before the crash
        for made, edited, saved in ((1, 1, ""), (1, 1, "1"), (2, 1, ""), (2, 1, "1"),
                                    (1, 2, ""), (2, 2, ""), (2, 2, "1")):
            for touched in (False, True):
                with self.subTest(made=made, edited=edited, saved=bool(saved), touched=touched):
                    path = os.path.join(self.dir, "p%d%d%s%d.TStd" % (made, edited, saved, touched))
                    self.assertNotIn("error", self.place("make", path, made))
                    left = self.place("crash", path, edited, CR_SAVE=saved)
                    self.assertNotIn("error", left)
                    if touched:
                        # as a program that copies it back, or syncs it, does
                        shutil.copyfile(path, path + ".new")
                        os.replace(path + ".new", path)
                    got = self.place("recover", path, edited, CR_DIR=left["dir"])
                    self.assertEqual(got.get("recovered"), 33)
                    self.assertNotIn("error", got)
                    self.assertTrue(os.path.samefile(got["file"], path))
                    self.assertEqual(self.place("read", path, edited), {"length": 55})

    def testAFileAnotherSavedMeanwhileIsNotWrittenOver(self):
        """The other half of register 1549"""
        for made, edited in ((1, 1), (2, 1), (1, 2), (2, 2)):
            with self.subTest(made=made, edited=edited):
                path = os.path.join(self.dir, "o%d%d.TStd" % (made, edited))
                self.assertNotIn("error", self.place("make", path, made))
                left = self.place("crash", path, edited, CR_SAVE="")
                self.assertNotIn("error", left)
                self.assertNotIn("error", self.place("other", path, edited))
                with open(path, "rb") as f:
                    theirs = f.read()
                got = self.place("recover", path, edited, CR_DIR=left["dir"])
                self.assertEqual(got.get("recovered"), 33)
                self.assertIn("conflict", got.get("error", ""))
                with open(path, "rb") as f:
                    self.assertEqual(f.read(), theirs)

    def damaged(self, name, saved=""):
        """A session on a file with a damaged part, crashed: the file, its directory, the bytes"""
        path = os.path.join(self.dir, name)
        self.assertNotIn("error", self.place("make", path, 2, PART))
        shutil.copyfile(path, path + ".sound")
        bad = part(path, b"\xff")
        left = self.place("crash", path, 2, PART, CR_SAVE=saved)
        self.assertNotIn("error", left)
        self.assertEqual(left["state"][0], 0)
        self.assertIn("cannot be read", left["state"][1])
        return path, left["dir"], bad

    def told(self, got, step):
        """What that step told of the object without its part"""
        return [t for name, lines in got["steps"] for t in lines
                if name == step and "Many" in t and "saved" in t]

    def testAPartThatCannotBeReadIsStillInTheFile(self):
        """Register 1492: the save after a recovery left it out without a word"""
        for name, saved, other in (("kept.TStd", "", ""), ("keptsaved.TStd", "1", ""),
                                   ("keptother.TStd", "", "other.TStd")):
            with self.subTest(name=name):
                path, left, bad = self.damaged(name, saved)
                other = other and os.path.join(self.dir, other)
                got = self.place("recover", path, 2, PART, CR_DIR=left, CR_AS=other)
                self.assertNotIn("error", got)
                self.assertEqual(got["length"], 33)
                self.assertTrue(part(got["file"]) == bad, "the part is not in the file saved")
                self.assertEqual(got["state"][0], 0)
                self.assertIn("cannot be read", got["state"][1])
                self.assertEqual(self.told(got, "first") + self.told(got, "second"), [])

    def testASoundCopyOfTheFileGivesThePartBack(self):
        """Register 1492: and was written over, without the part"""
        path, left, _ = self.damaged("sound.TStd")
        shutil.copyfile(path + ".sound", path)
        good = part(path)
        got = self.place("recover", path, 2, PART, CR_DIR=left, CR_AS="")
        self.assertNotIn("error", got)
        self.assertEqual((got["length"], got["state"][0]), (33, 240))
        self.assertEqual(len(part(got["file"])), len(good))
        self.assertEqual(self.told(got, "first"), [])

    def testAPartThatIsGoneIsToldAtTheFirstSave(self):
        """Register 1492: the file it was in is not there any more"""
        for name in ("gone.TStd", "gone.FCStd"):
            with self.subTest(name=name):
                path, left, _ = self.damaged(name)
                os.remove(path)
                got = self.place("recover", path, 2, PART, CR_DIR=left, CR_AS="")
                self.assertNotIn("error", got)
                self.assertEqual(got["state"][0], 0)
                self.assertEqual(len(self.told(got, "first")), 1, got)
                self.assertEqual(self.told(got, "second"), [])
                # nor a folder that is gone in a minute
                self.assertNotIn(os.path.basename(left).split("_")[0] + "_Doc_", got["state"][1])

    def testAFailureAtAnyStepLosesNothing(self):
        crashed, made = self.session()
        for step in FAILING:
            with self.subTest(step=step):
                temp = os.path.join(self.dir, "fail-" + step)
                old = self.copyOf(crashed, temp)
                before = contents(old)
                self.assertTrue(before)
                got = self.recover(old, temp, "fail:" + step)
                self.assertIn("error", got, "the recovery did not fail at " + step)
                left = contents(old) if os.path.isdir(old) else {}
                self.assertEqual(sorted(set(before) - set(left)), [], "gone after a failure at "
                                 + step)
                self.assertEqual(left, before)
                self.assertEqual(self.offered(temp), [old])
                self.assertIn("Nothing was lost", got["error"])
                self.assertIn(os.path.basename(old), got["error"])
                again = self.recover(old, temp)
                self.assertEqual(again.get("found"), made, again.get("error"))

    def testAProcessKilledAtAnyStepLosesNothing(self):
        crashed, made = self.session()
        for step in STEPS:
            with self.subTest(step=step):
                temp = os.path.join(self.dir, "kill-" + step)
                old = self.copyOf(crashed, temp)
                got = self.recover(old, temp, "kill:" + step)
                self.assertEqual(got, {"code": KILLED}, "not killed at " + step)
                offered = self.offered(temp)
                self.assertTrue(offered, "nothing to recover after a kill at " + step)
                for each in offered:
                    again = self.recover(each, temp)
                    self.assertEqual(again.get("found"), made,
                                     "%s: %s" % (os.path.basename(each), again.get("error")))

    def testARecoveredSessionIsRecoverableByItself(self):
        crashed, made = self.session()
        temp = os.path.join(self.dir, "again")
        old = self.copyOf(crashed, temp)
        got = self.recover(old, temp)
        self.assertEqual(got.get("found"), made, got.get("error"))
        self.assertFalse(os.path.exists(old))
        # that program ended as a crash does, the document open and unsaved
        self.assertEqual([os.path.realpath(d) for d in self.offered(temp)],
                         [os.path.realpath(got["dir"])])
        again = self.recover(self.offered(temp)[0], temp)
        self.assertEqual(again.get("found"), made, again.get("error"))

    @unittest.skipIf(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "needs a file its owner may not read")
    def testAnAttachedFileThatCannotBeReadIsNamed(self):
        crashed, made = self.session()

        def store(old, which):
            blobs = os.path.join(old, "blobs")
            return os.path.join(blobs, which((n for n in os.listdir(blobs)
                                              if n.startswith("seg-")),
                                             key=lambda n: int(n[4:].split(".")[0])))

        # What was saved is in the document's file as well, and comes from there (register 1492)
        temp = os.path.join(self.dir, "unreadable-saved")
        old = self.copyOf(crashed, temp)
        os.chmod(store(old, min), 0)
        got = self.recover(old, temp)
        self.assertEqual(got.get("found"), made, got.get("error"))
        self.assertEqual([t for t in got["told"] if "not all of it" in t], [])
        os.remove(os.path.join(self.dir, "work", "Session.TStd"))
        # the first holds what the save's version has, the last what came after
        for which in (min, max):
            with self.subTest(which=which.__name__):
                temp = os.path.join(self.dir, "unreadable-" + which.__name__)
                old = self.copyOf(crashed, temp)
                file = store(old, which)
                os.chmod(file, 0)
                if which is max:
                    # nor can the note of it be left there: no matter
                    os.chmod(old, 0o500)
                got = self.recover(old, temp)
                os.chmod(old, 0o700)
                self.assertNotIn("error", got)
                self.assertEqual(os.path.exists(os.path.join(old, "recovered-in-part.txt")),
                                 which is min)
                lost = sorted(n for n in made if got["found"].get(n, [None])[0] != made[n][0])
                self.assertTrue(lost, "the case did not arise")
                self.assertLess(len(lost), len(made))
                told = [t for t in got["told"] if "was recovered, but not all of it" in t]
                self.assertEqual(len(told), 1, got["told"])
                for name in lost:
                    self.assertIn(name, told[0])
                self.assertIn(os.path.basename(old), told[0])
                self.assertTrue(os.path.exists(file))
                os.chmod(file, 0o600)
                again = self.recover(old, temp)
                self.assertEqual(again.get("found"), made, again.get("error"))

    def testAnAttachedFileOnlyAnUndoNeedsIsSaidMissing(self):
        # 1.2 MB each: a segment of the blob store takes one of them
        crashed, made = self.session(4, 1200000, CR_REPLACE="1")
        # Uncut first: with the file the last commit gave, or what is cut below
        # is the file the document has, not one an undo needs
        temp = os.path.join(self.dir, "uncut")
        got = self.recover(self.copyOf(crashed, temp), temp)
        self.assertEqual(got.get("found"), made, got.get("error"))
        temp = os.path.join(self.dir, "undo")
        old = self.copyOf(crashed, temp)
        blobs = os.path.join(old, "blobs")
        cut = []
        for name in os.listdir(blobs):
            path = os.path.join(blobs, name)
            with open(path, "rb") as f:
                data = f.read()
            # in a segment under its hash, or a file of its own
            if self.replaced.encode() in data or hashlib.sha1(data).hexdigest() == self.replaced:
                # Of nothing the document has: cut with it, that is lost too,
                # and by the test
                self.assertEqual([n for n in made if made[n][0].encode() in data], [],
                                 "the case did not arise: more than the replaced file in " + name)
                os.chmod(path, 0o600)
                os.truncate(path, 1000)
                cut.append(name)
        self.assertTrue(cut, "the case did not arise")
        got = self.recover(old, temp)
        # the document is whole; its history is not
        self.assertEqual(got.get("found"), made, got.get("error"))
        told = [t for t in got["told"] if "was recovered, but not all of it" in t]
        self.assertEqual(len(told), 1, got["told"])
        self.assertIn("kept for undo", told[0])
        self.assertTrue(os.path.exists(os.path.join(old, "history", "log.db")))

    def testWhereNoHardLinkIsMadeTheFilesAreCopied(self):
        # large ones too: a file each in the store, and read-only
        for count, size in ((self.COUNT, self.SIZE), (2, 24000000)):
            with self.subTest(size=size):
                shutil.rmtree(os.path.join(self.dir, "work"), True)
                crashed, made = self.session(count, size)
                temp = os.path.join(self.dir, "copied%d" % size)
                old = self.copyOf(crashed, temp)
                blobs = os.path.join(old, "blobs")
                if size > self.SIZE:
                    self.assertTrue([n for n in os.listdir(blobs)
                                     if not os.access(os.path.join(blobs, n), os.W_OK)],
                                    "the case did not arise")
                got = self.recover(old, temp, "nolink")
                self.assertEqual(got.get("found"), made, got.get("error"))
                self.assertFalse(os.path.exists(old))

    def testALogThatCannotBeReadSaysWhy(self):
        crashed, made = self.session()
        temp = os.path.join(self.dir, "held")
        old = self.copyOf(crashed, temp)
        # held by this program, as a virus scanner or a backup would on Windows
        held = sqlite3.connect(os.path.join(old, "history", "log.db"), isolation_level=None)
        held.execute("PRAGMA locking_mode=EXCLUSIVE")
        held.execute("BEGIN IMMEDIATE")
        got = self.recover(old, temp)
        held.execute("ROLLBACK")
        held.close()
        self.assertIn("in use by another program", got.get("error", "recovered"))
        self.assertIn("Nothing was lost", got["error"])
        self.assertIn(os.path.basename(old), got["error"])
        again = self.recover(old, temp)
        self.assertEqual(again.get("found"), made, again.get("error"))

        temp = os.path.join(self.dir, "damaged")
        old = self.copyOf(crashed, temp)
        for name in os.listdir(os.path.join(old, "history")):
            os.remove(os.path.join(old, "history", name))   # its WAL alone repairs it
        with open(os.path.join(old, "history", "log.db"), "wb") as f:
            f.write(b"no database at all " * 1000)
        before = contents(old)
        got = self.recover(old, temp)
        self.assertIn("damaged", got.get("error", "recovered"))
        self.assertEqual(contents(old), before)

    @unittest.skipIf(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "needs a folder its owner may not write in")
    def testAWholeRecoveryNotedWhereTheFolderStays(self):
        crashed, made = self.session()
        temp = os.path.join(self.dir, "stays")
        old = self.copyOf(crashed, temp)
        history = os.path.join(old, "history")
        os.chmod(history, 0o500)
        got = self.recover(old, temp)
        os.chmod(history, 0o700)
        self.assertEqual(got.get("found"), made, got.get("error"))
        self.assertTrue(os.path.exists(os.path.join(history, "log.db")), "the case did not arise")
        self.assertTrue(os.path.exists(os.path.join(old, "recovered.txt")), os.listdir(old))

    def testTheAttachedFilesStayReadOnly(self):
        crashed, made = self.session(2, 24000000)
        for how in ("linked", "nolink"):
            with self.subTest(files=how):
                temp = os.path.join(self.dir, how)
                old = self.copyOf(crashed, temp)
                blobs = os.path.join(old, "blobs")
                was = [n for n in sorted(os.listdir(blobs))
                       if not os.stat(os.path.join(blobs, n)).st_mode & 0o200]
                self.assertTrue(was, "the case did not arise")
                got = self.recover(old, temp, None if how == "linked" else how)
                self.assertEqual(got.get("found"), made, got.get("error"))
                self.assertFalse(os.path.exists(old))
                # one the document has no use for may be gone from its store
                writable = got["writable"]
                self.assertTrue([n for n in was if n in writable], (was, writable))
                self.assertEqual([n for n in was if writable.get(n)], [], (was, writable))

    def testNoAttachedFilesAreNotAnEmptySession(self):
        crashed, made = self.session()
        saved = os.path.join(self.dir, "work", "Session.TStd")
        # With the document's file there, what was saved comes from it (register 1492)
        for how, there in (("emptied", True), ("emptied", False), ("gone", False)):
            with self.subTest(blobs=how, saved=there):
                if not there and os.path.exists(saved):
                    os.remove(saved)
                temp = os.path.join(self.dir, "%s%d" % (how, there))
                old = self.copyOf(crashed, temp)
                blobs = os.path.join(old, "blobs")
                for name in os.listdir(blobs):
                    # some are read-only, which Windows does not delete
                    os.chmod(os.path.join(blobs, name), 0o600)
                shutil.rmtree(blobs)
                if how == "emptied":
                    os.makedirs(os.path.join(old, "blobs"))
                got = self.recover(old, temp)
                self.assertNotIn("error", got)
                told = [t for t in got["told"] if "was recovered, but not all of it" in t]
                self.assertEqual(len(told), 1, got["told"])
                back = sorted(made)[:self.COUNT // 2] if there else []
                self.assertEqual([n for n in sorted(made) if got["found"][n] == made[n]], back)
                self.assertEqual([n for n in sorted(made) if n not in told[0]], back)
                self.assertTrue(os.path.exists(os.path.join(old, "history", "log.db")))

    @unittest.skipIf(sys.platform != "win32" and (not hasattr(os, "geteuid")
                                                  or os.geteuid() == 0),
                     "needs a file that cannot be read")
    def testTheFileIsHeldByAnotherProgram(self):
        crashed, made = self.session()
        saved = os.path.join(self.dir, "work", "Session.TStd")
        first = sorted(made)[:self.COUNT // 2]
        ways = ["held"] + (["let go"] if sys.platform == "win32" else [])
        for how in ways:
            with self.subTest(how=how):
                temp = os.path.join(self.dir, how.replace(" ", "-"))
                old = self.copyOf(crashed, temp)
                blobs = os.path.join(old, "blobs")
                for name in os.listdir(blobs):
                    os.chmod(os.path.join(blobs, name), 0o600)
                shutil.rmtree(blobs)
                os.makedirs(blobs)
                release = hold(saved)
                try:
                    if how == "let go":
                        # as soon as the recovery has begun, which waits for it
                        def wait():
                            end = time.monotonic() + LIMIT
                            while time.monotonic() < end and not any(
                                    d != os.path.basename(old)
                                    and os.path.exists(os.path.join(temp, d, "history", "log.db"))
                                    for d in os.listdir(temp)):
                                time.sleep(0.02)
                            release()

                        waiter = threading.Thread(target=wait)
                        waiter.start()
                        got = self.recover(old, temp)
                        waiter.join()
                    else:
                        got = self.recover(old, temp)
                finally:
                    release()
                self.assertNotIn("error", got)
                back = [n for n in sorted(made) if got["found"][n] == made[n]]
                told = [t for t in got["told"] if "was recovered, but not all of it" in t]
                self.assertEqual(len(told), 1, got["told"])
                if how == "let go":
                    self.assertEqual(back, first)
                    continue
                self.assertEqual(back, [])
                self.assertIn("another program may have it open", told[0])
                self.assertIn("Session.TStd", told[0])
                self.assertTrue(os.path.exists(os.path.join(old, "history", "log.db")))
                again = self.recover(old, temp)
                self.assertNotIn("error", again)
                self.assertEqual([n for n in sorted(made) if again["found"][n] == made[n]], first)

    @unittest.skipIf(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "needs a folder its owner may not look into")
    def testAFolderThatCannotBeListedIsNotAnEmptyOne(self):
        crashed, made = self.session()
        temp = os.path.join(self.dir, "unlistable")
        old = self.copyOf(crashed, temp)
        blobs = os.path.join(old, "blobs")
        os.chmod(blobs, 0)
        got = self.recover(old, temp)
        os.chmod(blobs, 0o700)
        self.assertIn("Nothing was lost", got.get("error", "recovered"))
        again = self.recover(old, temp)
        self.assertEqual(again.get("found"), made, again.get("error"))

    def testAFullDiskLosesNothing(self):
        volume = os.environ.get("FC_TEST_SMALL_VOLUME")
        if not volume:
            self.skipTest("FC_TEST_SMALL_VOLUME names no small volume to fill")
        if shutil.disk_usage(volume).total > 200 * 1000 * 1000:
            self.skipTest("FC_TEST_SMALL_VOLUME is over 200 MB: not filled")
        # as many as make the save's version one the recovery has to write out
        crashed, made = self.session(120, 65536)
        for left in (64, 200, 400, 1500, 4000):
            with self.subTest(kilobytesLeft=left):
                temp = os.path.join(volume, "temp%d" % left)
                filler = os.path.join(volume, "filler")
                try:
                    self.fullDisk(crashed, made, volume, temp, filler, left)
                finally:
                    if os.path.exists(filler):
                        os.remove(filler)
                    shutil.rmtree(temp, True)

    def fullDisk(self, crashed, made, volume, temp, filler, left):
        old = self.copyOf(crashed, temp)
        with open(filler, "wb", buffering=0) as f:
            for block in (1 << 20, 1 << 16, 1 << 12):
                while shutil.disk_usage(volume).free - block >= left * 1024:
                    f.write(b"x" * block)
        got = self.recover(old, temp)
        os.remove(filler)
        offered = self.offered(temp)
        self.assertTrue(offered, "the session is gone: " + got.get("error", "recovered"))
        for each in offered:
            again = self.recover(each, temp)
            self.assertEqual(again.get("found"), made, again.get("error"))
        if "error" in got:
            self.assertIn("Nothing was lost", got["error"])
            self.assertIn(os.path.basename(old), got["error"])
        elif got["found"] != made:
            self.assertIn("cannot be opened", "\n".join(got["told"]))


if __name__ == "__main__":
    unittest.main()
