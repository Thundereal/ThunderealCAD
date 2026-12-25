# SPDX-License-Identifier: LGPL-2.1-or-later

"""The shape a container keeps is the shape of what is below it, as it stands.

Register 1079. Part.getShape() of a link, a group, a body -- whole, or by a
path into it -- keeps what it made (Part::PropertyShapeCache, on the
container). What was kept was dropped in one way only: by the container's own
execute, in the recompute that follows a change below it. An undo, a redo, a
version restored, a branch switched put values back and leave nothing to
recompute, so the container was not executed and went on giving the shape of
before: the object itself right, every container above it wrong, whoever
asked next.

Claimed here, headless: after each way a value is put back or written below
a container -- undo, redo, a transaction aborted, a version restored and that
undone, a branch made at an earlier version and switched, an undo of a step
no longer held in memory, a placement written and not yet recomputed, a
recompute made by a worker -- what Part.getShape() gives through every
container is the object's shape as it stands: through a link, a link to a
link, an element of a link array, an App::Part, a link to an App::Part, a
group and a body, whole and by a face, in one file and into another file;
through a feature made of the object; and for what the container is itself
(a link's target and scale, an array's count, a group's members). And that
dropping what is kept runs nothing and touches nothing, and that a drag tells
the containers once.

Run with FreeCADCmd -t KeptShapes.
"""

import os
import unittest

import FreeCAD as App
import Part

from TempFolders import TempFolders

V = App.Vector

_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove

DOCUMENT = "User parameter:BaseApp/Preferences/Document"


def top(shape):
    """How high a shape reaches: every change made here moves it"""
    return None if shape.isNull() else round(shape.BoundBox.ZMax, 6)


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


class Counter:
    """A Python feature that reads something and counts its executions"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLinkSub", "Target", "Base", "What it reads")
        obj.addProperty("App::PropertyInteger", "Runs", "Base", "Executions")
        obj.Proxy = self

    def execute(self, obj):
        obj.Runs = obj.Runs + 1

    def dumps(self):
        return None

    def loads(self, state):
        return None


class KeptShapesBase(unittest.TestCase):
    def setUp(self):
        self.docs = []

    def tearDown(self):
        for name in self.docs:
            if name in App.listDocuments():
                App.closeDocument(name)
        self.docs = []

    def document(self, name, saved=False):
        doc = App.newDocument(name)
        self.docs.append(doc.Name)
        doc.UndoMode = 1
        if saved:
            doc.saveAs(os.path.join(_temp.mkdtemp(prefix="fc-test-kept-"), name + ".FCStd"))
        return doc

    def scene(self, name="Kept", saved=False):
        """One file: three boxes, and every kind of container above them.
        Returns the document, the boxes, and the views: (what, the container,
        the path into it, the box it shows)."""
        doc = self.document(name)
        doc.openTransaction("Make")
        box = doc.addObject("Part::Box", "Box")
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = box
        link.LinkTransform = True
        link.Placement.Base = V(20, 0, 0)
        link2 = doc.addObject("App::Link", "Link2")
        link2.LinkedObject = link
        link2.LinkTransform = True
        link2.Placement.Base = V(40, 0, 0)
        array = doc.addObject("App::Link", "Array")
        array.LinkedObject = box
        array.LinkTransform = True
        array.ElementCount = 2
        array.Placement.Base = V(60, 0, 0)
        part = doc.addObject("App::Part", "Part")
        inner = doc.addObject("Part::Box", "Inner")
        part.addObject(inner)
        linkpart = doc.addObject("App::Link", "LinkPart")
        linkpart.LinkedObject = part
        linkpart.Placement.Base = V(80, 0, 0)
        group = doc.addObject("App::DocumentObjectGroup", "Group")
        gbox = doc.addObject("Part::Box", "GBox")
        group.addObject(gbox)
        nested = doc.addObject("App::Part", "Nested")
        nested.addObject(link2)
        doc.commitTransaction()
        doc.recompute()
        if saved:
            doc.saveAs(os.path.join(_temp.mkdtemp(prefix="fc-test-kept-"), name + ".FCStd"))
        views = [
            ("a link", link, None, box),
            ("a link, by a face", link, "Face6", box),
            ("a link to a link", link2, None, box),
            ("a link to a link, by a face", link2, "Face6", box),
            ("a link array", array, None, box),
            ("an element of a link array, by a face", array, "0.Face6", box),
            ("an App::Part", part, None, inner),
            ("an App::Part, by a face", part, "Inner.Face6", inner),
            ("a link to an App::Part", linkpart, None, inner),
            ("a link to an App::Part, by a face", linkpart, "Inner.Face6", inner),
            ("a group", group, None, gbox),
            ("an App::Part of a link to a link", nested, None, box),
            ("an App::Part of a link to a link, by a face", nested, "Link2.Face6", box),
        ]
        return doc, [box, inner, gbox], views

    def shown(self, views):
        """What each container gives, read now -- which also makes it keep it"""
        out = {}
        for what, container, path, _box in views:
            if path:
                shape = Part.getShape(container, path, needSubElement=True)
            else:
                shape = Part.getShape(container)
            out[what] = top(shape)
        return out

    def assertKept(self, where, views):
        """Through every container: the box's shape as the box stands"""
        got = self.shown(views)
        wrong = [
            "%s gives %s, the box stands at %s" % (what, got[what], top(box.Shape))
            for what, _container, _path, box in views
            if got[what] != top(box.Shape)
        ]
        with self.subTest(where=where):
            self.assertEqual(wrong, [], "%s: %d of %d" % (where, len(wrong), len(views)))

    def change(self, doc, boxes, what, to, recompute=True, name="Change"):
        """Each box higher by its shape, or up by its placement"""
        doc.openTransaction(name)
        for box in boxes:
            if what == "shape":
                box.Height = to
            else:
                box.Placement = App.Placement(V(0, 0, to - 10), App.Rotation())
        doc.commitTransaction()
        if recompute:
            doc.recompute()


class TestKeptShapes(KeptShapesBase):
    """One file"""

    def testUndoAndRedo(self):
        """An undo and a redo put the boxes back: every container follows,
        with and without a recompute after, and nothing waits for one"""
        for what in ("shape", "placement"):
            for recompute in (False, True):
                where = "%s, %s" % (what, "recomputed after" if recompute else "no recompute")
                doc, boxes, views = self.scene()
                self.assertKept(where + ", made", views)
                self.change(doc, boxes, what, 30)
                self.assertKept(where + ", changed", views)
                doc.undo()
                if recompute:
                    doc.recompute()
                self.assertKept(where + ", undone", views)
                with self.subTest(where=where, claim="the undo leaves nothing touched"):
                    self.assertEqual(touched(doc), [])
                doc.redo()
                if recompute:
                    doc.recompute()
                self.assertKept(where + ", redone", views)
                doc.undo()
                self.assertKept(where + ", undone again", views)
                self.tearDown()

    def testATransactionAborted(self):
        """The change of an open transaction is thrown away"""
        for what in ("shape", "placement"):
            doc, boxes, views = self.scene()
            self.shown(views)
            doc.openTransaction("Change")
            for box in boxes:
                if what == "shape":
                    box.Height = 50
                else:
                    box.Placement = App.Placement(V(0, 0, 40), App.Rotation())
            doc.recompute()
            self.assertKept(what + ", inside the transaction", views)
            doc.abortTransaction()
            self.assertKept(what + ", aborted", views)
            doc.recompute()
            self.assertKept(what + ", aborted and recomputed", views)
            self.tearDown()

    def testAPlacementWrittenAndNotRecomputed(self):
        """A placement is where the object is at once: a container shows it
        there before any recompute"""
        doc, boxes, views = self.scene()
        self.shown(views)
        self.change(doc, boxes, "placement", 30, recompute=False)
        self.assertKept("written, not recomputed", views)
        doc.recompute()
        self.assertKept("recomputed", views)
        self.tearDown()

    def testAVersionRestoredAndThatUndone(self):
        doc, boxes, views = self.scene(saved=True)
        first = int(doc.Version.split()[0])
        self.change(doc, boxes, "shape", 30)
        doc.save()
        self.assertKept("changed and saved", views)
        doc.restoreTransactionVersion(first)
        self.assertEqual(top(boxes[0].Shape), 10.0, "the restore did not put the box back")
        self.assertKept("the first version restored", views)
        doc.undo()
        self.assertEqual(top(boxes[0].Shape), 30.0, "the undo did not take the restore back")
        self.assertKept("the restore undone", views)
        doc.redo()
        self.assertKept("the restore redone", views)

    def testABranchMadeAndSwitched(self):
        doc, boxes, views = self.scene(saved=True)
        first = int(doc.Version.split()[0])
        self.change(doc, boxes, "shape", 30)
        doc.save()
        self.shown(views)
        doc.createTransactionBranch("other", first)
        self.assertEqual(top(boxes[0].Shape), 10.0, "the branch is not at the first version")
        self.assertKept("a branch made at the first version", views)
        doc.switchTransactionBranch("main")
        self.assertEqual(top(boxes[0].Shape), 30.0, "main is not where it was left")
        self.assertKept("switched to main", views)
        doc.switchTransactionBranch("other")
        self.assertKept("switched to the branch", views)

    def testAnUndoOfAStepNoLongerHeld(self):
        """The undo stack held to one step: the older step is taken back from
        the log"""
        group = App.ParamGet(DOCUMENT)
        group.SetInt("MaxUndoSize", 1)
        self.addCleanup(group.RemInt, "MaxUndoSize")
        doc, boxes, views = self.scene(saved=True)
        self.change(doc, boxes, "shape", 30, name="First")
        self.change(doc, boxes, "shape", 50, name="Second")
        self.shown(views)
        doc.undo()
        self.assertEqual(top(boxes[0].Shape), 30.0, "one undo")
        self.assertKept("one undo", views)
        doc.undo()
        self.assertEqual(top(boxes[0].Shape), 10.0, "two undos")
        self.assertKept("two undos", views)
        doc.redo()
        self.assertKept("one redo", views)

    def testWhatIsAddedInAStepUndone(self):
        """A box and a link to it added to an App::Part in one step, and the
        step undone: the Part shows what is left, and again with it redone"""
        doc, boxes, views = self.scene()
        part = doc.getObject("Part")
        self.shown(views)
        doc.openTransaction("Add")
        more = doc.addObject("Part::Box", "More")
        more.Height = 70
        part.addObject(more)
        again = doc.addObject("App::Link", "Again")
        again.LinkedObject = more
        again.LinkTransform = True
        part.addObject(again)
        doc.commitTransaction()
        doc.recompute()
        with self.subTest(claim="the Part shows what was added"):
            self.assertEqual(top(Part.getShape(part)), 70.0)
            self.assertEqual(top(Part.getShape(part, "Again.Face6", needSubElement=True)), 70.0)
        doc.undo()
        with self.subTest(claim="the Part shows what is left"):
            self.assertIsNone(doc.getObject("More"))
            self.assertEqual(top(Part.getShape(part)), 10.0)
        self.assertKept("the step that added undone", views)
        doc.redo()
        with self.subTest(claim="the Part shows it again"):
            self.assertEqual(top(Part.getShape(part)), 70.0)
            self.assertEqual(top(Part.getShape(part, "Again.Face6", needSubElement=True)), 70.0)
        doc.getObject("More").Placement = App.Placement(V(0, 0, 5), App.Rotation())
        with self.subTest(claim="and what was added back, moved"):
            self.assertEqual(top(Part.getShape(part)), 75.0)
            self.assertEqual(top(Part.getShape(part, "Again.Face6", needSubElement=True)), 75.0)

    def testAContainerReachedTwice(self):
        """Two ways up from one box to one container"""
        doc, boxes, views = self.scene()
        box = boxes[0]
        both = doc.addObject("App::Part", "Both")
        one = doc.addObject("App::Link", "One")
        one.LinkedObject = box
        one.LinkTransform = True
        two = doc.addObject("App::Link", "Two")
        two.LinkedObject = box
        two.LinkTransform = True
        two.Placement.Base = V(0, 30, 0)
        both.addObject(one)
        both.addObject(two)
        doc.recompute()
        views = views + [
            ("an App::Part of two links to one box", both, None, box),
            ("an App::Part of two links, by a face of the second", both, "Two.Face6", box),
        ]
        self.shown(views)
        self.change(doc, boxes, "shape", 30)
        self.assertKept("changed", views)
        doc.undo()
        self.assertKept("undone", views)
        doc.redo()
        self.assertKept("redone", views)

    def testALinkToTheContainerItIsIn(self):
        """A link in an App::Part that links the Part itself: where the
        program takes that, telling the containers above a box ends. (The
        shape of such a Part is not asked for here.)"""
        doc, boxes, views = self.scene()
        box = boxes[0]
        loop = doc.addObject("App::Part", "Loop")
        one = doc.addObject("App::Link", "One")
        one.LinkedObject = box
        one.LinkTransform = True
        loop.addObject(one)
        own = doc.addObject("App::Link", "Own")
        try:
            loop.addObject(own)
            own.LinkedObject = loop
        except Exception:
            pass
        doc.recompute()
        self.shown(views)
        self.change(doc, boxes, "shape", 30)
        self.assertKept("changed", views)
        doc.undo()
        self.assertKept("undone", views)
        doc.redo()
        self.assertKept("redone", views)

    def testAContainersOwnValuesPutBack(self):
        """What a container is itself -- a link's target and scale, an
        array's count, a group's members -- put back by an undo, a redo, an
        abort, or written and not recomputed: its own kept shape follows"""
        doc = self.document("KeptOwn")
        low = doc.addObject("Part::Box", "Low")
        high = doc.addObject("Part::Box", "High")
        high.Height = 20
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = low
        over = doc.addObject("App::Link", "Over")
        over.LinkedObject = link
        array = doc.addObject("App::Link", "Array")
        array.LinkedObject = low
        array.ElementCount = 2
        part = doc.addObject("App::Part", "Part")
        inner = doc.addObject("Part::Box", "Inner")
        part.addObject(inner)
        doc.recompute()

        def given():
            shapes = [Part.getShape(o) for o in (link, over, array, part)]
            return {
                "a link reaches": top(shapes[0]),
                "a link to it reaches": top(shapes[1]),
                "solids in a link array": len(shapes[2].Solids),
                "solids in an App::Part": len(shapes[3].Solids),
            }

        def stands():
            reach = round(top(link.LinkedObject.Shape) * link.ScaleVector.z, 6)
            return {
                "a link reaches": reach,
                "a link to it reaches": reach,
                "solids in a link array": array.ElementCount,
                "solids in an App::Part": len(part.Group),
            }

        def claim(where):
            with self.subTest(where=where):
                self.assertEqual(given(), stands(), where)

        claim("made")
        doc.openTransaction("Other values")
        link.LinkedObject = high
        link.Scale = 2.0
        array.ElementCount = 3
        part.addObject(doc.addObject("Part::Box", "Extra"))
        doc.recompute()
        doc.commitTransaction()
        claim("another target, scale, count and member")
        doc.undo()
        claim("undone")
        doc.redo()
        claim("redone")
        doc.undo()
        claim("undone again")
        doc.openTransaction("Written")
        link.LinkedObject = high
        claim("another target written, not recomputed")
        link.Scale = 3.0
        claim("another scale written, not recomputed")
        doc.abortTransaction()
        claim("aborted")
        doc.recompute()
        claim("aborted and recomputed")

    def testAFeatureBetween(self):
        """A feature made of the box stands between it and the containers:
        its shape is put back with the box, and the containers follow it"""
        doc = self.document("KeptBetween")
        one = doc.addObject("Part::Box", "One")
        two = doc.addObject("Part::Box", "Two")
        two.Placement.Base = V(5, 0, 0)
        fuse = doc.addObject("Part::MultiFuse", "Fuse")
        fuse.Shapes = [one, two]
        link = doc.addObject("App::Link", "Link")
        link.LinkedObject = fuse
        group = doc.addObject("App::DocumentObjectGroup", "Group")
        group.addObject(link)
        doc.recompute()
        views = [
            ("a link to a fuse", link, None, fuse),
            ("a group of a link to a fuse", group, None, fuse),
        ]
        self.assertKept("made", views)
        self.change(doc, [two], "shape", 30)
        self.assertEqual(top(fuse.Shape), 30.0, "the fuse did not follow its box")
        self.assertKept("changed", views)
        doc.undo()
        self.assertEqual(top(fuse.Shape), 10.0, "the undo did not put the fuse back")
        self.assertKept("undone", views)
        doc.redo()
        self.assertKept("redone", views)
        doc.undo()
        self.assertKept("undone again", views)

    def testADragTellsOnce(self):
        """One placement written many times with nothing read between -- a
        drag -- tells the containers above once; after a shape is read and
        kept again, the next write tells again"""
        counts = getattr(Part, "_keptShapeCounts", None)
        self.assertIsNotNone(counts, "nothing counts what the containers are told")
        doc, boxes, views = self.scene()
        box = boxes[0]
        mine = [view for view in views if view[3] is box]
        self.shown(views)
        before = counts()
        doc.openTransaction("Drag")
        for step in range(200):
            box.Placement = App.Placement(V(0, 0, 1 + step), App.Rotation())
        doc.commitTransaction()
        after = counts()
        with self.subTest(claim="200 writes, the containers told once"):
            self.assertEqual(after["walks"] - before["walks"], 1)
        with self.subTest(claim="no container told twice"):
            self.assertLessEqual(after["visited"] - before["visited"], len(doc.Objects))
        self.assertKept("dragged", mine)
        box.Placement = App.Placement(V(0, 0, 300), App.Rotation())
        with self.subTest(claim="read and kept again: the next write tells again"):
            self.assertEqual(counts()["walks"] - after["walks"], 1)
        self.assertKept("written once more", mine)
        for step in range(20):
            box.Placement = App.Placement(V(0, 0, 400 + step), App.Rotation())
            self.assertKept("written and read, %d" % step, mine)

    def testDroppingRunsNothing(self):
        """What is kept is dropped; nothing is made, touched or counted as a
        change for it"""
        doc, boxes, views = self.scene()
        link = doc.getObject("Link")
        reader = doc.addObject("App::FeaturePython", "Reader")
        Counter(reader)
        reader.Target = (link, ["Face6"])
        doc.recompute()
        self.shown(views)
        self.change(doc, boxes, "shape", 30)
        self.assertKept("changed", views)
        doc.undo()
        runs = reader.Runs
        revisions = {o.Name: o.Revision for o in doc.Objects if o not in boxes}
        self.assertKept("undone", views)
        with self.subTest(claim="nothing is touched by reading through the containers"):
            self.assertEqual(touched(doc), [])
        with self.subTest(claim="no container's revision moved by it"):
            self.assertEqual({o.Name: o.Revision for o in doc.Objects if o not in boxes}, revisions)
        doc.recompute()
        with self.subTest(claim="the reader did not run for it"):
            self.assertEqual(reader.Runs, runs)


class TestKeptShapesAcrossFiles(KeptShapesBase):
    """What a container keeps for a path into another file"""

    def files(self):
        lib = self.document("KeptLib")
        lib.openTransaction("Make")
        far = lib.addObject("Part::Box", "Far")
        held = lib.addObject("App::Part", "Held")
        inner = lib.addObject("Part::Box", "FarInner")
        held.addObject(inner)
        lib.commitTransaction()
        lib.recompute()
        lib.saveAs(os.path.join(_temp.mkdtemp(prefix="fc-test-kept-"), "KeptLib.FCStd"))
        main = self.document("KeptMain")
        link = main.addObject("App::Link", "Link")
        link.LinkedObject = far
        link.LinkTransform = True
        link2 = main.addObject("App::Link", "Link2")
        link2.LinkedObject = link
        link2.LinkTransform = True
        part = main.addObject("App::Part", "Part")
        part.addObject(link2)
        linkpart = main.addObject("App::Link", "LinkPart")
        linkpart.LinkedObject = held
        main.recompute()
        views = [
            ("a link into the other file", link, None, far),
            ("a link into the other file, by a face", link, "Face6", far),
            ("a link to that link", link2, None, far),
            ("an App::Part of it", part, None, far),
            ("an App::Part of it, by a face", part, "Link2.Face6", far),
            ("a link to an App::Part of the other file", linkpart, None, inner),
            (
                "a link to an App::Part of the other file, by a face",
                linkpart,
                "FarInner.Face6",
                inner,
            ),
        ]
        return lib, main, [far, inner], views

    def testUndoAndRedoInTheFileLinkedFrom(self):
        for what in ("shape", "placement"):
            lib, main, boxes, views = self.files()
            self.assertKept(what + ", made", views)
            self.change(lib, boxes, what, 30)
            main.recompute()
            self.assertKept(what + ", changed", views)
            lib.undo()
            self.assertKept(what + ", undone there", views)
            lib.redo()
            self.assertKept(what + ", redone there", views)
            self.tearDown()

    def testAPlacementWrittenInTheFileLinkedFrom(self):
        lib, main, boxes, views = self.files()
        self.shown(views)
        self.change(lib, boxes, "placement", 30, recompute=False)
        self.assertKept("written there, nothing recomputed", views)


class TestKeptShapesByWorker(KeptShapesBase):
    """A recompute a worker makes puts its values in: the containers follow"""

    def setUp(self):
        super().setUp()
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")

    def testAWorkersValuesPutIn(self):
        doc, boxes, views = self.scene()
        self.shown(views)
        self.change(doc, boxes, "shape", 30, recompute=False)
        pool = App.workerPool(doc)
        before = pool.recomputeInfo()["Applied"]
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        with self.subTest(claim="a worker made it"):
            self.assertEqual(pool.recomputeInfo()["Applied"] - before, 1)
        self.assertKept("made by a worker", views)
        doc.undo()
        self.assertKept("that undone", views)
