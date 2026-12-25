# SPDX-License-Identifier: LGPL-2.1-or-later

"""What reads an object of another file waits for a recompute when the object
is put back.

Register 1078. A recompute enters an object that is touched, or that was
marked when something it reads was made in a recompute; only then is it asked
whether what it reads changed. An undo, a redo, a version restored, a branch
switched put values back and leave nothing touched in their own file, so
nothing is made there and no reader in ANOTHER file was ever marked: the box
back at its old height, and the assembly that links it "Up-to-date" on the
new one, through any number of recomputes. In one file it does not show: the
readers are put back by the same step.

Claimed here, headless, with two files and with three: after each way a value
is put back or written in the file read, its readers in the other file are
touched at once, are made at that file's next recompute and then show the
object as it stands. And what the mark must not do: start a recompute, open a
step, refuse an undo or a redo of the other file, mark a frozen reader, mark
anything for a write of the same value, of a label or of visibility, at an
opening, or twice.

Register 1088, the other side: the reading file's own older step taken back
after the file read has moved. Its readers come back as they were made of
that file as it was, by the same rows that say they were clean. Claimed in
TestReadersAcrossFilesPutBack: they wait and are made anew, those that name
the other file and those that read it through a link alike; where the file
read has not moved nothing runs; and what is kept for it is bounded.

Run with FreeCADCmd -t ReadersAcrossFiles.
"""

import os
import unittest

import FreeCAD as App
import Part

from TempFolders import TempFolders

V = App.Vector

_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove


def top(shape):
    return None if shape.isNull() else round(shape.BoundBox.ZMax, 6)


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


class Counter:
    """A Python feature that reads something and counts its executions"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyXLinkSub", "Target", "Base", "What it reads")
        obj.addProperty("App::PropertyInteger", "Runs", "Base", "Executions")
        obj.Proxy = self

    def execute(self, obj):
        obj.Runs = obj.Runs + 1

    def dumps(self):
        return None

    def loads(self, state):
        return None


class Recomputes:
    """Counts the recomputes of documents, whoever starts them"""

    def __init__(self):
        self.documents = []

    def slotBeforeRecomputeDocument(self, doc):
        self.documents.append(doc.Name)


class ReadersAcrossFilesBase(unittest.TestCase):
    def setUp(self):
        self.docs = []
        self.recomputes = Recomputes()
        App.addDocumentObserver(self.recomputes)
        self.addCleanup(App.removeDocumentObserver, self.recomputes)

    def tearDown(self):
        for name in self.docs:
            if name in App.listDocuments():
                App.closeDocument(name)
        self.docs = []

    def document(self, name):
        doc = App.newDocument(name)
        self.docs.append(doc.Name)
        doc.UndoMode = 1
        return doc

    def files(self):
        """A box in one file; in the other a link to it with readers on the
        link, and readers straight on the box. Both saved."""
        folder = _temp.mkdtemp(prefix="fc-test-across-")
        lib = self.document("AcrossLib")
        lib.openTransaction("Make")
        far = lib.addObject("Part::Box", "Far")
        lib.commitTransaction()
        lib.recompute()
        lib.saveAs(os.path.join(folder, "AcrossLib.FCStd"))
        main = self.document("AcrossMain")
        main.openTransaction("Make")
        link = main.addObject("App::Link", "Link")
        link.LinkedObject = far
        link.LinkTransform = True
        element = main.addObject("Part::Element", "Element")
        element.Target = (link, ["Face6"])
        offset = main.addObject("Part::Offset", "Offset")
        offset.Source = link
        offset.Value = 1
        binder = main.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(far, ("Face6",))]
        counter = main.addObject("App::FeaturePython", "Counter")
        Counter(counter)
        counter.Target = (far, ["Face6"])
        own = main.addObject("Part::Box", "Own")
        main.commitTransaction()
        main.recompute()
        main.saveAs(os.path.join(folder, "AcrossMain.FCStd"))
        return lib, main, far

    def read(self, main):
        """What each reader shows of the box: how high it reaches"""
        return {
            "the link": top(Part.getShape(main.Link)),
            "an element on the link": top(main.Element.Shape),
            "an offset of the link": top(main.Offset.Shape) - 1,
            "a binder on the box": top(main.Binder.Shape),
        }

    def assertFollow(self, where, lib, main, far, direct=("Binder", "Counter", "Link")):
        """After a value was put back or written in the file read: its
        readers wait, nothing ran by itself, and a recompute of the reading
        file makes them"""
        runs = main.Counter.Runs
        started = list(self.recomputes.documents)
        with self.subTest(where=where, claim="the readers in the other file are touched at once"):
            waiting = touched(main)
            self.assertEqual([n for n in direct if n not in waiting], [], waiting)
        with self.subTest(where=where, claim="what reads nothing of it is not"):
            self.assertNotIn("Own", touched(main))
        with self.subTest(where=where, claim="no recompute started by itself"):
            self.assertEqual(self.recomputes.documents, started)
            self.assertEqual(main.Counter.Runs, runs)
        main.recompute()
        want = top(far.Shape)
        got = self.read(main)
        with self.subTest(where=where, claim="made at the next recompute of the reading file"):
            self.assertEqual(
                {k: v for k, v in got.items() if v != want}, {}, "the box at %s" % want
            )
            self.assertEqual(main.Counter.Runs, runs + 1)
        with self.subTest(where=where, claim="nothing is left touched"):
            self.assertEqual(touched(main), [])
            self.assertEqual(touched(lib), [])

    def change(self, lib, far, what, to, recompute=True):
        lib.openTransaction("Change")
        if what == "shape":
            far.Height = to
        else:
            far.Placement = App.Placement(V(0, 0, to - 10), App.Rotation())
        lib.commitTransaction()
        if recompute:
            lib.recompute()


class TestReadersAcrossFiles(ReadersAcrossFilesBase):
    def testUndoAndRedo(self):
        for what in ("shape", "placement"):
            lib, main, far = self.files()
            self.change(lib, far, what, 30)
            self.assertFollow(what + ", changed and recomputed there", lib, main, far)
            lib.undo()
            self.assertEqual(top(far.Shape), 10.0, "the undo did not put the box back")
            self.assertFollow(what + ", undone there", lib, main, far)
            lib.redo()
            self.assertEqual(top(far.Shape), 30.0, "the redo did not change the box")
            self.assertFollow(what + ", redone there", lib, main, far)
            lib.undo()
            lib.recompute()
            self.assertFollow(what + ", undone and that file recomputed", lib, main, far)
            self.tearDown()

    def testATransactionAborted(self):
        lib, main, far = self.files()
        lib.openTransaction("Change")
        far.Height = 50
        lib.recompute()
        main.recompute()
        self.assertEqual(self.read(main)["an element on the link"], 50.0)
        lib.abortTransaction()
        lib.recompute()
        self.assertEqual(top(far.Shape), 10.0, "the abort did not put the box back")
        self.assertFollow("aborted there", lib, main, far)

    def testAVersionRestoredAndABranchSwitched(self):
        lib, main, far = self.files()
        first = int(lib.Version.split()[0])
        self.change(lib, far, "shape", 30)
        lib.save()
        main.recompute()
        lib.restoreTransactionVersion(first)
        self.assertEqual(top(far.Shape), 10.0, "the restore did not put the box back")
        self.assertFollow("the first version restored there", lib, main, far)
        lib.undo()
        self.assertEqual(top(far.Shape), 30.0, "the undo did not take the restore back")
        self.assertFollow("the restore undone", lib, main, far)
        lib.createTransactionBranch("other", first)
        self.assertEqual(top(far.Shape), 10.0, "the branch is not at the first version")
        self.assertFollow("a branch made at the first version", lib, main, far)
        lib.switchTransactionBranch("main")
        self.assertEqual(top(far.Shape), 30.0, "main is not where it was left")
        self.assertFollow("switched to main", lib, main, far)

    def testAPlacementWrittenAndNotRecomputed(self):
        """As after a recompute of the file read: its readers wait"""
        lib, main, far = self.files()
        self.change(lib, far, "placement", 30, recompute=False)
        with self.subTest(claim="the readers in the other file are touched at once"):
            waiting = touched(main)
            self.assertEqual([n for n in ("Binder", "Counter", "Link") if n not in waiting], [])
        lib.recompute()
        main.recompute()
        self.assertEqual({k: v for k, v in self.read(main).items() if v != 30.0}, {})
        self.assertEqual(touched(main), [])

    def testAFeatureBetweenInTheFileRead(self):
        """What is read is a feature made of the box, in the box's file: an
        undo there puts the feature's shape back, and its readers wait"""
        folder = _temp.mkdtemp(prefix="fc-test-across-")
        lib = self.document("AcrossLib")
        one = lib.addObject("Part::Box", "One")
        two = lib.addObject("Part::Box", "Two")
        two.Placement.Base = V(5, 0, 0)
        fuse = lib.addObject("Part::MultiFuse", "Fuse")
        fuse.Shapes = [one, two]
        lib.recompute()
        lib.saveAs(os.path.join(folder, "AcrossLib.FCStd"))
        main = self.document("AcrossMain")
        link = main.addObject("App::Link", "Link")
        link.LinkedObject = fuse
        offset = main.addObject("Part::Offset", "Offset")
        offset.Source = link
        offset.Value = 1
        binder = main.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(fuse, ("",))]
        main.recompute()
        main.saveAs(os.path.join(folder, "AcrossMain.FCStd"))

        def follow(where):
            with self.subTest(where=where, claim="the readers of the feature wait"):
                waiting = touched(main)
                self.assertEqual([n for n in ("Binder", "Link") if n not in waiting], [], waiting)
            main.recompute()
            want = top(fuse.Shape)
            got = {
                "the link": top(Part.getShape(link)),
                "an offset of the link": top(offset.Shape) - 1,
                "a binder on the feature": top(binder.Shape),
            }
            with self.subTest(where=where, claim="made at the next recompute"):
                self.assertEqual({k: v for k, v in got.items() if v != want}, {}, want)
                self.assertEqual(touched(main), [])

        lib.openTransaction("Change")
        two.Height = 30
        lib.commitTransaction()
        lib.recompute()
        self.assertEqual(top(fuse.Shape), 30.0, "the feature did not follow its box")
        follow("changed and recomputed there")
        lib.undo()
        self.assertEqual(top(fuse.Shape), 10.0, "the undo did not put the feature back")
        follow("undone there")
        lib.redo()
        self.assertEqual(top(fuse.Shape), 30.0, "the redo did not change the feature")
        follow("redone there")

    def testTheMarkIsNoChangeOfTheOtherFile(self):
        """It opens no step there, and an undo and a redo of that file are
        taken as before"""
        lib, main, far = self.files()
        main.openTransaction("Own")
        main.Own.Height = 20
        main.commitTransaction()
        main.recompute()
        self.change(lib, far, "shape", 30)
        main.recompute()
        names = list(main.UndoNames)
        count = main.UndoCount
        version = main.Version
        lib.undo()
        with self.subTest(claim="the readers wait"):
            self.assertIn("Link", touched(main))
        with self.subTest(claim="no step opened or added in the reading file"):
            self.assertFalse(main.HasPendingTransaction)
            self.assertEqual(list(main.UndoNames), names)
            self.assertEqual(main.UndoCount, count)
            self.assertEqual(main.Version, version)
        with self.subTest(claim="an undo of the reading file is not refused"):
            self.assertEqual(main.UndoRefusal, "")
            main.undo()
            self.assertEqual(main.UndoRefusal, "")
            self.assertEqual(main.UndoCount, count - 1)
        with self.subTest(claim="nor its redo"):
            main.redo()
            self.assertEqual(main.UndoCount, count)

    def scenes(self):
        """The reading file with a step of its own whose recompute made the
        readers at the box's height of 30; then the box put back to 10 by an
        undo in its own file"""
        lib, main, far = self.files()
        self.change(lib, far, "shape", 30)
        main.openTransaction("Own")
        main.Own.Height = 20
        main.commitTransaction()
        main.recompute()
        self.assertEqual({k: v for k, v in self.read(main).items() if v != 30.0}, {})
        return lib, main, far

    def testAnUndoOfTheReadingFileKeepsTheWait(self):
        """The file read has moved; the reading file then takes its own step
        back: what it puts back was made of the box as it was, and is made
        again"""
        lib, main, far = self.scenes()
        lib.undo()
        self.assertEqual(top(far.Shape), 10.0, "the undo did not put the box back")
        main.undo()
        with self.subTest(claim="the readers still wait"):
            waiting = touched(main)
            self.assertEqual([n for n in ("Binder", "Counter", "Link") if n not in waiting], [])
        main.recompute()
        with self.subTest(claim="and are made of the box as it stands"):
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 10.0}, {})
            self.assertEqual(touched(main), [])

    def testAnUndoAndARedoOfTheReadingFileKeepTheWait(self):
        """... and takes it back and does it again: the redo puts the readers
        back as they were made of the box at 30, and they are made again"""
        lib, main, far = self.scenes()
        lib.undo()
        main.undo()
        main.redo()
        with self.subTest(claim="the readers still wait"):
            waiting = touched(main)
            self.assertEqual([n for n in ("Binder", "Counter", "Link") if n not in waiting], [])
        main.recompute()
        with self.subTest(claim="and are made of the box as it stands"):
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 10.0}, {})
            self.assertEqual(touched(main), [])
        with self.subTest(claim="an undo after it is not refused"):
            main.undo()
            self.assertEqual(main.UndoRefusal, "")

    def testAnUndoAndARedoWithTheFileReadWhereItWas(self):
        """The file read has NOT moved: an undo and a redo of the reading
        file leave what the rows record, and nothing runs for it"""
        lib, main, far = self.scenes()
        runs = main.Counter.Runs
        main.undo()
        main.redo()
        with self.subTest(claim="nothing waits after the redo"):
            self.assertEqual(touched(main), [])
        main.recompute()
        with self.subTest(claim="no reader ran"):
            self.assertEqual(main.Counter.Runs, runs)
        with self.subTest(claim="and they show the box as it stands"):
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 30.0}, {})

    def testAFileClosedWhoseBinderCopies(self):
        """A binder that copies what it binds lets go of the copies as its
        file is closed: a write made while the file's objects are destroyed,
        some of its readers gone already. Nothing is marked for it and
        nothing of an object gone is read (a guard: found by the binder's own
        tests, which crashed on it)"""
        lib, main, far = self.files()
        binder = main.Binder
        binder.BindCopyOnChange = "Mutated"
        # a dozen readers in its own file: objects are destroyed in no order
        # of anybody's choosing, and some of these go before the binder
        for i in range(12):
            reader = main.addObject("App::Link", "Reader%d" % i)
            reader.LinkedObject = binder
        main.recompute()
        copied = binder.getPropertyByName("_CopiedLink")
        if not copied:
            self.skipTest("the binder made no copy here")
        marks = getattr(App, "_readersMarkedAcrossFiles", None)
        before = marks() if marks else 0
        App.closeDocument(main.Name)
        with self.subTest(claim="the file read is as it was"):
            self.assertIn(lib.Name, App.listDocuments())
            self.assertEqual(touched(lib), [])
            self.assertEqual(top(far.Shape), 10.0)
        with self.subTest(claim="nothing was marked by the closing"):
            self.assertEqual((marks() if marks else 0) - before, 0)

    def testWhatMarksNothing(self):
        """A write of the same value, a label, visibility; a reader that is
        frozen"""
        lib, main, far = self.files()
        far.Height = far.Height
        far.Placement = far.Placement
        with self.subTest(claim="the same value written"):
            self.assertEqual(touched(main), [])
        far.Label = "Another"
        with self.subTest(claim="a label"):
            self.assertEqual(touched(main), [])
        far.Visibility = False
        far.Visibility = True
        with self.subTest(claim="visibility"):
            self.assertEqual(touched(main), [])
        lib.recompute()
        main.recompute()
        self.assertEqual(main.Counter.Runs, 1)
        main.Binder.Frozen = True
        self.assertEqual(touched(main), [])
        self.change(lib, far, "shape", 30)
        main.recompute()
        lib.undo()
        with self.subTest(claim="a frozen reader is not marked"):
            self.assertNotIn("Binder", touched(main))
            self.assertIn("Link", touched(main))
        main.recompute()
        with self.subTest(claim="and stays as it is"):
            self.assertEqual(top(main.Binder.Shape), 10.0)
            self.assertEqual(self.read(main)["an element on the link"], 10.0)

    def testAPartMovedManyTimes(self):
        """The drag of a part in its own file with the file that reads it
        open beside: its readers are marked, and nothing is made"""
        lib, main, far = self.files()
        runs = main.Counter.Runs
        started = list(self.recomputes.documents)
        for i in range(200):
            far.Placement = App.Placement(V(0, 0, 0.1 * (i + 1)), App.Rotation())
        with self.subTest(claim="the readers wait"):
            waiting = touched(main)
            self.assertEqual([n for n in ("Binder", "Counter", "Link") if n not in waiting], [])
        with self.subTest(claim="no recompute started by itself"):
            self.assertEqual(self.recomputes.documents, started)
            self.assertEqual(main.Counter.Runs, runs)
        marks = getattr(App, "_readersMarkedAcrossFiles", None)
        if marks is not None:
            before = marks()
            for i in range(200):
                far.Placement = App.Placement(V(0, 0, 30 + 0.1 * i), App.Rotation())
            with self.subTest(claim="readers that wait already are not marked again"):
                self.assertEqual(marks() - before, 0)
        lib.recompute()
        main.recompute()
        with self.subTest(claim="one recompute makes them once"):
            self.assertEqual(main.Counter.Runs, runs + 1)
            self.assertEqual(touched(main), [])


class TestReadersAcrossFilesAtAnOpening(ReadersAcrossFilesBase):
    def reopen(self, lib, main, only=None):
        paths = [main.FileName, lib.FileName]
        # the file read first: one saved after the file that reads it is
        # newer than what that file saw, and its readers wait at the opening
        for doc in (lib, main):
            doc.save()
        for name in (main.Name, lib.Name):
            App.closeDocument(name)
        return paths

    def testNothingIsMarkedAtAnOpening(self):
        lib, main, far = self.files()
        self.change(lib, far, "shape", 30)
        main.recompute()
        mainPath, libPath = self.reopen(lib, main)
        main = App.openDocument(mainPath)
        self.docs = list(App.listDocuments())
        with self.subTest(claim="nothing waits after the opening"):
            for doc in App.listDocuments().values():
                self.assertEqual(touched(doc), [], doc.Name)
        runs = main.Counter.Runs
        main.recompute()
        with self.subTest(claim="and nothing runs at the first recompute"):
            self.assertEqual(main.Counter.Runs, runs)

    def testAFileOpenOnlyBecauseItIsLinked(self):
        """Three files in a row; the middle one open only because the top one
        links into it, partly loaded: its reader of the box is marked like
        any, and nothing more of it is loaded for that"""
        lib, main, far = self.files()
        above = self.document("AcrossTop")
        up = above.addObject("App::Link", "Up")
        up.LinkedObject = main.Link
        above.recompute()
        above.saveAs(os.path.join(os.path.dirname(main.FileName), "AcrossTop.FCStd"))
        topPath, libPath = above.FileName, lib.FileName
        for doc in (lib, main, above):
            doc.save()
        for name in (above.Name, main.Name, lib.Name):
            App.closeDocument(name)
        above = App.openDocument(topPath)
        self.docs = list(App.listDocuments())
        middle = App.getDocument("AcrossMain")
        lib = App.openDocument(libPath)
        lib.UndoMode = 1
        far = lib.Far
        loaded = sorted(o.Name for o in middle.Objects)
        if not middle.Partial:
            self.skipTest("the middle file is loaded whole here")
        self.change(lib, far, "shape", 30)
        above.recompute()
        with self.subTest(claim="the top file follows a change"):
            self.assertEqual(top(Part.getShape(above.Up)), 30.0)
        lib.undo()
        with self.subTest(claim="the reader in the partly loaded file is touched"):
            self.assertIn("Link", touched(middle))
        with self.subTest(claim="nothing more of that file is loaded"):
            self.assertEqual(sorted(o.Name for o in middle.Objects), loaded)
            self.assertTrue(middle.Partial)
        above.recompute()
        with self.subTest(claim="the top file follows the undo"):
            self.assertEqual(top(Part.getShape(above.Up)), 10.0)


class TestReadersAcrossFilesPutBack(ReadersAcrossFilesBase):
    """Register 1088. The file read has moved and the reading file was
    updated; then the reading file takes an OLDER step of its own back. Its
    values come back as they were made of the file read as it was, and the
    rows say they were clean: a recompute passed over them, "Up-to-date" on a
    box that is no longer there."""

    READERS = ("Binder", "Counter", "Link")
    # What names nothing of the other file and is made of it all the same
    THROUGH = ("Element", "Offset")

    def older(self, lib, main, far, to=30):
        """An older step of the reading file's own; then the box changed in
        its file, and the reading file updated"""
        main.openTransaction("Older")
        main.Own.Height = 20
        main.commitTransaction()
        main.recompute()
        if to is not None:
            self.change(lib, far, "shape", to)
            main.recompute()
            self.assertEqual({k: v for k, v in self.read(main).items() if v != to}, {})
        self.assertEqual(touched(main), [])
        self.assertEqual(touched(lib), [])

    def back(self, main):
        """Undone until the older step is taken back; how many undos"""
        count = 0
        while main.Own.Height.Value != 10.0 and count < 4:
            main.undo()
            count += 1
        self.assertEqual(main.Own.Height.Value, 10.0, "the older step is not taken back")
        return count

    def forth(self, main, count):
        for _ in range(count):
            main.redo()
        self.assertEqual(main.Own.Height.Value, 20.0, "the older step is not done again")

    def assertMadeAnew(self, where, main, far):
        waiting = touched(main)
        with self.subTest(where=where, claim="the readers wait"):
            self.assertEqual([n for n in self.READERS if n not in waiting], [], waiting)
        with self.subTest(where=where, claim="and what reads the box through the link"):
            self.assertEqual([n for n in self.THROUGH if n not in waiting], [], waiting)
        with self.subTest(where=where, claim="what reads nothing of the other file does not"):
            self.assertNotIn("Own", waiting)
        runs = main.Counter.Runs
        main.recompute()
        want = top(far.Shape)
        with self.subTest(where=where, claim="and are made of the box as it stands"):
            self.assertEqual(
                {k: v for k, v in self.read(main).items() if v != want}, {}, "the box at %s" % want
            )
            self.assertEqual(main.Counter.Runs, runs + 1)
        with self.subTest(where=where, claim="nothing is left touched"):
            self.assertEqual(touched(main), [])

    def assertAsItWas(self, where, main, far):
        runs = main.Counter.Runs
        with self.subTest(where=where, claim="nothing waits"):
            self.assertEqual(touched(main), [])
        main.recompute()
        want = top(far.Shape)
        with self.subTest(where=where, claim="no reader runs"):
            self.assertEqual(main.Counter.Runs, runs)
        with self.subTest(where=where, claim="and they show the box as it stands"):
            self.assertEqual(
                {k: v for k, v in self.read(main).items() if v != want}, {}, "the box at %s" % want
            )

    def testAnOlderStepUndone(self):
        lib, main, far = self.files()
        self.older(lib, main, far)
        self.back(main)
        self.assertMadeAnew("the older step undone", main, far)

    def testAnOlderStepThatSetOnlyWhatReadsThroughTheLink(self):
        """The older step sets the offset of the link and nothing else: an
        object that names the link, of its own file, and nothing of the
        other. Put back, it is the offset of the box as it was."""
        lib, main, far = self.files()
        main.openTransaction("Older")
        main.Offset.Value = 2
        main.commitTransaction()
        main.recompute()
        self.change(lib, far, "shape", 30)
        main.recompute()
        self.assertEqual(top(main.Offset.Shape), 32.0)
        self.assertEqual(touched(main), [])
        count = 0
        while main.Offset.Value != 1.0 and count < 4:
            main.undo()
            count += 1
        self.assertEqual(main.Offset.Value, 1.0, "the older step is not taken back")
        waiting = touched(main)
        with self.subTest(claim="the offset waits"):
            self.assertIn("Offset", waiting)
        with self.subTest(claim="what reads nothing of the other file does not"):
            self.assertNotIn("Own", waiting)
        main.recompute()
        with self.subTest(claim="and is made of the box as it stands"):
            self.assertEqual(top(main.Offset.Shape), 31.0)
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 30.0}, {})
        with self.subTest(claim="nothing is left touched"):
            self.assertEqual(touched(main), [])

    def testUndoneDoneAgainAndUndone(self):
        """The redo goes to the state the readers were made in of the box as
        it stands: nothing runs there. The undo after it waits again."""
        lib, main, far = self.files()
        self.older(lib, main, far)
        count = self.back(main)
        self.forth(main, count)
        self.assertAsItWas("undone and done again", main, far)
        self.back(main)
        self.assertMadeAnew("and undone", main, far)

    def testUndoneAndMadeThenDoneAgain(self):
        """Made anew after the undo, the redo still leads to what the readers
        were of the same box"""
        lib, main, far = self.files()
        self.older(lib, main, far)
        count = self.back(main)
        self.assertMadeAnew("the older step undone", main, far)
        if not main.RedoNames:
            self.skipTest("the recompute after the undo left no redo")
        self.forth(main, count)
        self.assertAsItWas("done again", main, far)

    def testTwoPartsAndOneMoved(self):
        """Only the readers of the part that moved wait"""
        lib, main, far = self.files()
        lib.openTransaction("Near")
        near = lib.addObject("Part::Box", "Near")
        lib.commitTransaction()
        lib.recompute()
        lib.save()
        main.openTransaction("More")
        still = main.addObject("App::FeaturePython", "Still")
        Counter(still)
        still.Target = (near, ["Face6"])
        beside = main.addObject("App::Link", "Beside")
        beside.LinkedObject = near
        beside.LinkTransform = True
        on = main.addObject("Part::Element", "OnBeside")
        on.Target = (beside, ["Face6"])
        main.commitTransaction()
        main.recompute()
        self.older(lib, main, far)
        self.back(main)
        waiting = touched(main)
        with self.subTest(claim="the readers of the part that moved wait"):
            self.assertEqual(
                [n for n in self.READERS + self.THROUGH if n not in waiting], [], waiting
            )
        with self.subTest(claim="those of the other part do not"):
            self.assertEqual([n for n in ("Still", "Beside", "OnBeside") if n in waiting], [])
        runs = main.Counter.Runs, main.Still.Runs
        main.recompute()
        with self.subTest(claim="and only the first run"):
            self.assertEqual((main.Counter.Runs, main.Still.Runs), (runs[0] + 1, runs[1]))
        with self.subTest(claim="made of the box as it stands"):
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 30.0}, {})

    def testThePartMovedAndMovedBack(self):
        """The part changed and put back by an undo of its own, the reading
        file updated; then the older step undone. The box is what it was, but
        its revision does not come back: the readers run once. Once for each
        undo: what an undo puts back is the step's, made of the box before it
        moved, and no revision says that it moved back. The redo between goes
        to what was made of the box as it stands, and runs nothing."""
        lib, main, far = self.files()
        self.older(lib, main, far, to=None)
        self.change(lib, far, "shape", 30)
        lib.undo()
        self.assertEqual(top(far.Shape), 10.0)
        main.recompute()
        self.assertEqual(touched(main), [])
        count = self.back(main)
        runs = main.Counter.Runs
        main.recompute()
        with self.subTest(claim="at most one run for the undo"):
            self.assertLessEqual(main.Counter.Runs - runs, 1)
        with self.subTest(claim="they show the box as it stands"):
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 10.0}, {})
            self.assertEqual(touched(main), [])
        if not main.RedoNames:
            self.skipTest("the recompute after the undo left no redo")
        self.forth(main, count)
        self.assertAsItWas("done again", main, far)
        self.back(main)
        runs = main.Counter.Runs
        main.recompute()
        with self.subTest(claim="at most one run for the second undo"):
            self.assertLessEqual(main.Counter.Runs - runs, 1)
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 10.0}, {})
            self.assertEqual(touched(main), [])

    def testTheFileReadWhereItWas(self):
        """A guard: the file read has not moved, and an undo and a redo of
        the reading file run nothing"""
        lib, main, far = self.files()
        self.older(lib, main, far, to=None)
        count = self.back(main)
        self.assertAsItWas("undone", main, far)
        self.forth(main, count)
        self.assertAsItWas("done again", main, far)

    def testAfterAnOpening(self):
        """A guard: both files opened, a step made and undone: back in the
        state the file was opened in, and nothing runs"""
        lib, main, far = self.files()
        paths = [main.FileName, lib.FileName]
        for doc in (lib, main):
            doc.save()
        for name in (main.Name, lib.Name):
            App.closeDocument(name)
        main = App.openDocument(paths[0])
        self.docs = list(App.listDocuments())
        lib = App.getDocument("AcrossLib")
        far = lib.Far
        main.UndoMode = 1
        self.assertEqual(touched(main), [])
        self.older(lib, main, far, to=None)
        self.back(main)
        self.assertAsItWas("undone, back as opened", main, far)

    def testTheFileReadClosedAndOpenedAgain(self):
        """What was kept of a file goes when it is closed: the reading file's
        undo after that makes its readers once more, and they are right"""
        lib, main, far = self.files()
        self.older(lib, main, far)
        path = lib.FileName
        lib.save()
        main.save()
        App.closeDocument(lib.Name)
        lib = App.openDocument(path)
        self.docs = list(App.listDocuments())
        far = lib.Far
        main.recompute()
        self.back(main)
        main.recompute()
        with self.subTest(claim="the readers show the box as it stands"):
            self.assertEqual({k: v for k, v in self.read(main).items() if v != 30.0}, {})
            self.assertEqual(touched(main), [])

    def testWhatIsKeptGoesWithTheSteps(self):
        """What is kept is one record while the readers read the same, a
        state forgotten when no step leads to it, and all of it gone with the
        document"""
        kept = getattr(App, "_seenAcrossFiles", None)
        self.assertIsNotNone(kept, "nothing is kept of what the readers read, by the state")
        before = kept()
        lib, main, far = self.files()
        base = kept()
        made = base["made"]
        for i in range(200):
            main.openTransaction("Step")
            main.Own.Height = 20 + i
            main.commitTransaction()
            main.recompute()
        now = kept()
        steps = len(main.UndoNames) + len(main.RedoNames)
        with self.subTest(claim="200 steps with the file read standing still: no record more"):
            self.assertEqual(now["made"] - made, 0)
        with self.subTest(claim="states kept: no more than the steps lead to"):
            self.assertLessEqual(now["states"] - before["states"], 2 * steps + 17)
            self.assertLessEqual(now["states"] - before["states"], steps + 17)
        with self.subTest(claim="they share the record there was, of the box in the other file"):
            self.assertEqual((now["records"], now["objects"]), (base["records"], base["objects"]))
            self.assertGreaterEqual(base["objects"] - before["objects"], 1)
        App.closeDocument(main.Name)
        with self.subTest(claim="gone with the document"):
            self.assertEqual(kept()["states"], before["states"])
