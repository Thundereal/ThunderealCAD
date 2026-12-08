"""The private model scanner.FCStd opens and comes to its golden record.

docs/Testing.md, "Private models". The document is a user's: 686 objects,
saved by a program before the element names' migration, with bodies, links,
Python objects of addons the test profile does not have, and ten drawing
pages. It is not in the repository; a box that has it names its folder in
FC_PRIVATE_MODELS, and one that does not says SKIP.

Opened as File > Open does, on a copy, with the recompute kept in this
process (no worker): the migration's question answered Yes, the recompute and
the drawings waited for. Then the document's fingerprint -- per object its
type, whether it is in error, its shape's counts, box, length, area and
volume (tests/private_models.py) -- against the golden record kept beside the
model.

Two states, each with a record of its own, and the result says which ran:
  none    no addon in the run's Mod folder; the 37 Python objects stay as
          the file has them (scanner.golden.json)
  addons  the addons of tests/private-addons.txt at their commits, as the
          model's owner runs it (scanner.addons.golden.json): the drivers'
          GT_ADDONS names the folder scripts/fetch-private-models.sh filled
          (FC_PRIVATE_ADDONS; ctest takes it from the cache entry of that
          name)
Some of the addons, or one at another commit, is neither and fails.

FC_PRIVATE_MODELS_WRITE_GOLDEN=1 writes the golden record into GT_OUT in
place of comparing: how the record is made, by whoever has the model.
"""
import json
import os
import shutil
import sys
import time
import traceback

import FreeCAD
import FreeCADGui
from PySide import QtCore, QtWidgets

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import private_models  # noqa: E402

OUT = os.environ["GT_OUT"]
RESULT = os.environ.get("GT_RESULT", os.path.join(OUT, "result.txt"))
MODEL = "scanner.FCStd"
WRITE = os.environ.get("FC_PRIVATE_MODELS_WRITE_GOLDEN", "") == "1"
PARAM = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
WORKERS = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
# The differences listed in the result; the count is always said
LISTED = 40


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


class Boxes:
    """Answers Yes to the migration's question and closes every other box,
    counting them"""

    def __init__(self):
        self.asked = False
        self.others = []
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.look)
        self.timer.start(200)

    def look(self):
        for w in QtWidgets.QApplication.topLevelWidgets():
            if not isinstance(w, QtWidgets.QMessageBox) or not w.isVisible():
                continue
            if "migration" in w.text() and not self.asked:
                self.asked = True
                w.button(QtWidgets.QMessageBox.Yes).click()
            else:
                self.others.append(w.windowTitle())
                w.close()
            return

    def stop(self):
        self.timer.stop()


def waiting(doc):
    """The drawings still being made: a view's lines are found on a thread"""
    n = 0
    for obj in doc.Objects:
        ask = getattr(obj, "waitingForResult", None)
        if ask is not None and ask():
            n += 1
    return n


def settle(doc, seconds):
    end = time.time() + seconds
    quiet = 0
    while time.time() < end and quiet < 30:
        pump(10)
        quiet = 0 if (doc.Recomputing or waiting(doc)) else quiet + 1
    return quiet >= 30


def run():
    warn = PARAM.GetBool("WarnRecomputeOnRestore", True)
    boxes = None
    try:
        try:
            source = private_models.find(MODEL)
            state = private_models.addons_state(
                os.path.join(FreeCAD.getUserAppDataDir(), "Mod"))
            golden = None if WRITE else private_models.load_golden(MODEL, state)
        except private_models.NotFetched as e:
            note(str(e))
            return
        except private_models.WrongModel as e:
            check("the model, its record and the addons are the manifests'", False, e)
            return
        check("the model, its record and the addons are the manifests'", True)
        note("INFO state: %s (%s)" % (state, private_models.golden_name(MODEL, state)))

        path = os.path.join(OUT, MODEL)
        shutil.copyfile(source, path)
        PARAM.SetBool("WarnRecomputeOnRestore", True)
        WORKERS.SetBool("RecomputeCommand", False)

        boxes = Boxes()
        started = time.time()
        FreeCADGui.open(path)
        doc = FreeCAD.ActiveDocument
        if not check("opened", doc is not None and os.path.samefile(doc.FileName, path)):
            return
        settled = settle(doc, float(os.environ.get("GT_TIMEOUT", "900")) - 120)
        pump(100)
        boxes.stop()
        note("INFO opened and recomputed in %.0f s, %d objects, boxes closed: %s"
             % (time.time() - started, len(doc.Objects), sorted(set(boxes.others))))
        check("the migration was asked for and answered", boxes.asked)
        check("the recompute and the drawings ended", settled, "still waiting: %d" % waiting(doc))
        check("nothing is left to migrate",
              not [o.Name for o in doc.Objects if "MigrationPending" in o.State])
        if state == "addons":
            loaded = private_models.addons_loaded(
                doc, os.path.join(FreeCAD.getUserAppDataDir(), "Mod"))
            note("INFO addons loaded: %s" % sorted(loaded.items()))
            check("every addon of tests/private-addons.txt gives its objects their class",
                  all(count for count, _example in loaded.values()),
                  "not loaded: %s" % sorted(n for n, (c, _e) in loaded.items() if not c))

        got = private_models.fingerprint(doc)
        shapes = sum(1 for e in got.values() if "shape" in e)
        errors = sum(1 for e in got.values() if e["error"])
        note("INFO fingerprint: %d objects, %d with a shape, %d in error"
             % (len(got), shapes, errors))
        if WRITE:
            target = os.path.join(OUT, private_models.golden_name(MODEL, state))
            with open(target, "w", encoding="utf-8", newline="\n") as f:
                json.dump(got, f, indent=0, sort_keys=True)
                f.write("\n")
            note("INFO golden record written: %s sha256 %s"
                 % (target, private_models.sha256(target)))
            check("the golden record was written", os.path.getsize(target) > 0)
            return
        lines = private_models.compare(got, golden)
        for line in lines[:LISTED]:
            note("INFO differs: " + line)
        check("the document comes to its golden record", not lines,
              "%d differences of %d objects" % (len(lines), len(golden)))
    except Exception:
        note("ABORT " + traceback.format_exc().replace("\n", " | "))
    finally:
        if boxes:
            boxes.stop()
        WORKERS.RemBool("RecomputeCommand")
        PARAM.SetBool("WarnRecomputeOnRestore", warn)
        for name in list(FreeCAD.listDocuments().keys()):
            FreeCAD.closeDocument(name)
        note("DONE")
        QtCore.QTimer.singleShot(300, FreeCADGui.getMainWindow().close)


QtCore.QTimer.singleShot(3000, run)
