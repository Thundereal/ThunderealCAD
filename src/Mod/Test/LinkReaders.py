# SPDX-License-Identifier: LGPL-2.1-or-later

"""What reads through an App::Link runs when what the link shows changes.

Register 1070. A reader whose direct target is a link -- a Boolean with the
link as its tool, an offset, a shape binder, an element, a pad up to a face of
it, a joint on it -- was not executed when the linked object changed: the
recompute skips an object none of whose link properties reads as changed, a
link property goes by the revision of the object it names, and a link's
revision did not move when what it shows was made anew. The reader stayed
"Up-to-date" on the old shape, in one file as across files.

Claimed here, headless: each reader's result after the linked object's shape
or placement changed and the files were recomputed; through one link, a link
to a link, a link to a Part and an element of a link array; in one file and in
two, in either order of the recomputes; over undo and redo; after the linked
file changed on disk. And what must not run: nothing with nothing changed,
nothing for a change of visibility only, nothing at an opening, and no reader
of a link whose own target did not change.

Run with FreeCADCmd -t LinkReaders.
"""

import os
import time
import unittest

import FreeCAD as App
import Part

from TempFolders import TempFolders

V = App.Vector

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-test-")
tearDownModule = _temp.remove


class Counter:
    """A Python feature that reads a link and counts its executions"""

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


def height_of_mass(shape):
    """The z of the centre of mass of a shape's solids: it tells a tool that
    grew from one that moved, where a volume does not"""
    solids = shape.Solids
    return sum(s.Volume * s.CenterOfMass.z for s in solids) / sum(s.Volume for s in solids)


def same_file(a, b):
    """Whether two names are of one file: on Windows a document that was
    opened says its file with slashes, one that was saved as it was given"""
    return bool(a and b) and os.path.normcase(os.path.realpath(a)) == os.path.normcase(
        os.path.realpath(b)
    )


def touched(doc):
    return sorted(o.Name for o in doc.Objects if "Touched" in o.State)


class LinkReadersBase(unittest.TestCase):
    def setUp(self):
        self.docs = []
        self._folder = None

    def tearDown(self):
        for name in self.docs:
            if name in App.listDocuments():
                App.closeDocument(name)

    def new(self, name):
        doc = App.newDocument(name)
        self.docs.append(doc.Name)
        return doc

    def path(self, name):
        if self._folder is None:
            self._folder = _temp.mkdtemp()
        return os.path.join(self._folder, name)

    def scene(self, files=1, chain=1):
        """A box Far, a link Third to it that takes its placement with it, and
        -- chain 2 -- a link Outer to that link. Far is in the same file, or
        in a saved file of its own"""
        main = self.new("LinkReadersMain")
        other = self.new("LinkReadersFar") if files == 2 else main
        far = other.addObject("Part::Box", "Far")
        other.recompute()
        if files == 2:
            other.saveAs(self.path("LinkReadersFar.FCStd"))
        link = main.addObject("App::Link", "Third")
        link.LinkedObject = far
        link.LinkTransform = True
        target = link
        if chain == 2:
            outer = main.addObject("App::Link", "Outer")
            outer.LinkedObject = link
            outer.LinkTransform = True
            target = outer
        main.recompute()
        return main, other, far, target

    def readers(self, main, target, sub="Face6", prefix="", whole=True):
        """Each kind of reader with the link as its direct target: its name,
        and how its result is read. \a prefix is the path to the solid below
        the target, for a link to a Part or an element of an array; \a whole
        is whether those that read the whole of the target are made as well"""
        out = {}

        element = main.addObject("Part::Element", "Element")
        element.Target = (target, [prefix + sub])
        out["Part::Element"] = lambda: element.Shape.BoundBox.ZMax

        binder = main.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(target, (prefix + sub,))]
        out["SubShapeBinder"] = lambda: binder.Shape.BoundBox.ZMax

        counter = main.addObject("App::FeaturePython", "Counter")
        Counter(counter)
        counter.Target = (target, [prefix + sub])
        out["a Python feature, by its count of executions"] = lambda: counter.Runs

        if whole:
            base = main.addObject("Part::Box", "CutBase")
            base.Length = base.Width = 20
            base.Height = 50
            cut = main.addObject("Part::Cut", "Cut")
            cut.Base = base
            cut.Tool = target
            out["Part::Cut, the link its tool"] = lambda: height_of_mass(cut.Shape)

            plate = main.addObject("Part::Box", "FuseBase")
            plate.Length = plate.Width = 20
            plate.Height = 1
            plate.Placement.Base = V(0, 0, -1)
            fuse = main.addObject("Part::Fuse", "Fuse")
            fuse.Base = plate
            fuse.Tool = target
            out["Part::Fuse, the link its tool"] = lambda: fuse.Shape.BoundBox.ZMax

            offset = main.addObject("Part::Offset", "Offset")
            offset.Source = target
            offset.Value = 1
            out["Part::Offset"] = lambda: offset.Shape.BoundBox.ZMax

            sheet = main.addObject("Spreadsheet::Sheet", "Sheet")
            sheet.set("A1", "=%s._shape.Volume" % target.Name)
            out["a spreadsheet cell with the linked body's volume"] = lambda: sheet.get("A1")

            body = main.addObject("PartDesign::Body", "Body")
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            sketch.Placement = App.Placement(V(30, 0, 0), App.Rotation())
            sketch.addGeometry(Part.Circle(V(0, 0, 0), V(0, 0, 1), 2), False)
            pad = body.newObject("PartDesign::Pad", "Pad")
            pad.Profile = sketch
            pad.Type = "UpToFace"
            pad.UpToFace = (target, [prefix + sub])
            out["a Pad up to a face of the link"] = lambda: pad.Shape.BoundBox.ZMax
        main.recompute()
        return out

    def read(self, readers):
        out = {}
        for name, get in readers.items():
            try:
                out[name] = round(float(get()), 4)
            except Exception as e:  # noqa: BLE001 - the value is the report
                out[name] = "error: %s" % e
        return out

    def expected(self, readers, far_shape, before):
        """What each reader shows once it has read \a far_shape, worked out
        here from the shape and not by running the reader"""
        box = far_shape.BoundBox
        want = {}
        for name in readers:
            if name in ("Part::Element", "SubShapeBinder", "a Pad up to a face of the link"):
                want[name] = round(box.ZMax, 4)
            elif name.startswith("Part::Cut"):
                want[name] = round(height_of_mass(Part.makeBox(20, 20, 50).cut(far_shape)), 4)
            elif name.startswith("Part::Fuse"):
                want[name] = round(max(box.ZMax, 0.0), 4)
            elif name == "Part::Offset":
                want[name] = round(box.ZMax + 1, 4)
            elif name.startswith("a spreadsheet"):
                want[name] = round(far_shape.Volume, 4)
            else:
                want[name] = before[name] + 1
        return want

    def change(self, far, what):
        if what == "shape":
            far.Height = 30
        else:
            far.Placement = App.Placement(V(0, 0, 20), App.Rotation())

    def assertFollow(self, where, readers, far, before):
        got = self.read(readers)
        want = self.expected(readers, far.Shape, before)
        for name in readers:
            with self.subTest(where=where, reader=name):
                self.assertEqual(got[name], want[name], "it had %s before" % before[name])


class TestLinkReaders(LinkReadersBase):
    def testReadersFollowWhatTheLinkShows(self):
        """Each reader, the linked object's shape and its placement, one link
        and a link to a link, one file and two"""
        for files in (1, 2):
            for what in ("shape", "placement"):
                for chain in (1, 2):
                    where = "%d file%s, the %s changed, %s" % (
                        files,
                        "s" if files > 1 else "",
                        what,
                        "a link to a link" if chain == 2 else "one link",
                    )
                    main, other, far, target = self.scene(files, chain)
                    readers = self.readers(main, target)
                    before = self.read(readers)
                    self.change(far, what)
                    other.recompute()
                    main.recompute()
                    self.assertFollow(where, readers, far, before)
                    with self.subTest(where=where, claim="nothing is left touched"):
                        self.assertEqual(touched(main), [])
                    self.tearDown()

    def testOneRecomputeOfTheReadersFile(self):
        """Two files, and only the readers' file is told to recompute: it
        makes what it depends on in the other file first"""
        main, other, far, target = self.scene(2, 1)
        readers = self.readers(main, target)
        before = self.read(readers)
        self.change(far, "shape")
        main.recompute()
        self.assertFollow("two files, one recompute of the readers' file", readers, far, before)

    def testLinkToAPart(self):
        """The link shows an App::Part; the reader names a face of the solid
        in it through the link"""
        main = self.new("LinkReadersMain")
        part = main.addObject("App::Part", "Holder")
        far = part.newObject("Part::Box", "Far")
        link = main.addObject("App::Link", "Third")
        link.LinkedObject = part
        main.recompute()
        readers = self.readers(main, link, prefix="Far.")
        before = self.read(readers)
        self.change(far, "shape")
        main.recompute()
        self.assertFollow("a link to a Part, a solid in it changed", readers, far, before)

    def testElementOfALinkArray(self):
        """A link shown as two elements; the reader names a face of the second"""
        main = self.new("LinkReadersMain")
        far = main.addObject("Part::Box", "Far")
        link = main.addObject("App::Link", "Third")
        link.LinkedObject = far
        link.LinkTransform = True
        link.ElementCount = 2
        main.recompute()
        readers = self.readers(main, link, prefix="1.", whole=False)
        before = self.read(readers)
        self.change(far, "shape")
        main.recompute()
        self.assertFollow("an element of a link array", readers, far, before)

    def testUndoAndRedo(self):
        main, other, far, target = self.scene(1, 1)
        main.UndoMode = 1
        readers = self.readers(main, target)
        # its count is a property, which the undo takes back as well
        del readers["a Python feature, by its count of executions"]
        first = self.read(readers)
        main.openTransaction("Higher")
        self.change(far, "shape")
        main.commitTransaction()
        main.recompute()
        self.assertFollow("the change", readers, far, first)
        second = self.read(readers)
        main.undo()
        main.recompute()
        self.assertFollow("the undo of the change", readers, far, second)
        third = self.read(readers)
        main.redo()
        main.recompute()
        self.assertFollow("the redo of the change", readers, far, third)

    def testLinkedFileChangedOnDisk(self):
        """The linked file is changed and saved with the readers' file closed;
        the readers' file opened again and recomputed"""
        main, other, far, target = self.scene(2, 1)
        readers = self.readers(main, target)
        before = self.read(readers)
        main_path = self.path("LinkReadersMain.FCStd")
        main.saveAs(main_path)
        far_path = other.FileName
        App.closeDocument(main.Name)
        self.change(far, "shape")
        other.recompute()
        # a file's stamp, by which the link knows it changed, counts seconds
        time.sleep(1.1)
        other.save()
        App.closeDocument(other.Name)
        main = App.openDocument(main_path)
        self.docs.append(main.Name)
        for name, doc in App.listDocuments().items():
            if same_file(doc.FileName, far_path):
                self.docs.append(name)
                far = doc.getObject("Far")
        main.recompute()
        again = {
            "Part::Element": lambda: main.Element.Shape.BoundBox.ZMax,
            "SubShapeBinder": lambda: main.Binder.Shape.BoundBox.ZMax,
            "Part::Cut, the link its tool": lambda: height_of_mass(main.Cut.Shape),
            "Part::Fuse, the link its tool": lambda: main.Fuse.Shape.BoundBox.ZMax,
            "Part::Offset": lambda: main.Offset.Shape.BoundBox.ZMax,
            "a Pad up to a face of the link": lambda: main.Pad.Shape.BoundBox.ZMax,
        }
        self.assertFollow("the linked file changed on disk", again, far, before)


class TestLinkReadersOfAVersion(LinkReadersBase):
    """A link pinned to a version of a file, and a link to the editable
    instance of a version, which follows its branch
    (docs/TransactionLogJournal.md sec 16.5, 27)"""

    def setUp(self):
        super().setUp()
        param = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        if "TransactionLog" in param.GetInts():
            self.addCleanup(param.SetInt, "TransactionLog", param.GetInt("TransactionLog"))
        else:
            self.addCleanup(param.RemInt, "TransactionLog")
        param.SetInt("TransactionLog", 2)  # the history kept in the file

    def tearDown(self):
        # the versions' documents as well
        for name in list(App.listDocuments()):
            App.closeDocument(name)

    def files(self):
        part = self.new("LinkReadersPart")
        part.UndoMode = 1
        part.openTransaction("create")
        far = part.addObject("Part::Box", "Far")
        part.commitTransaction()
        part.recompute()
        part.saveAs(self.path("LinkReadersPart.FCStd"))
        main = self.new("LinkReadersMain")
        main.UndoMode = 1
        link = main.addObject("App::Link", "Third")
        link.LinkedObject = far
        link.LinkTransform = True
        element = main.addObject("Part::Element", "Element")
        element.Target = (link, ["Face6"])
        offset = main.addObject("Part::Offset", "Offset")
        offset.Source = link
        offset.Value = 1
        counter = main.addObject("App::FeaturePython", "Counter")
        Counter(counter)
        counter.Target = (link, ["Face6"])
        main.recompute()
        main.saveAs(self.path("LinkReadersMain.FCStd"))
        self.main, self.runs = main, counter.Runs
        return part, far, main, link

    def higher(self, doc, height):
        doc.openTransaction("higher")
        doc.getObject("Far").Height = height
        doc.commitTransaction()
        doc.recompute()

    def claim(self, where, height, ran):
        """Every document recomputed: what the readers show, and whether
        they ran for it"""
        main = self.main
        for doc in App.listDocuments().values():
            if doc is not main:
                doc.recompute()
        main.recompute()
        runs = main.Counter.Runs
        more, self.runs = runs - self.runs, runs
        with self.subTest(where=where):
            self.assertEqual(
                (
                    round(main.Element.Shape.BoundBox.ZMax, 6),
                    round(main.Offset.Shape.BoundBox.ZMax - 1, 6),
                    more,
                    touched(main),
                ),
                (height, height, 1 if ran else 0, []),
            )

    def testAPinnedVersion(self):
        part, far, main, link = self.files()
        first = int(part.Version.split()[0])
        main.openTransaction("pin")
        self.assertEqual(link.pinLink("LinkedObject"), first)
        main.commitTransaction()
        self.claim("a new pin, to the version on disk", 10.0, True)
        self.higher(part, 30)
        part.save()
        second = int(part.Version.split()[0])
        self.claim("pinned, the file goes on and is saved", 10.0, False)
        main.openTransaction("pin")
        link.pinLink("LinkedObject", second)
        main.commitTransaction()
        self.claim("a new pin, to the later version", 30.0, True)
        self.higher(part, 40)
        part.save()
        self.claim("pinned to the later version, the file goes on", 30.0, False)
        main.openTransaction("unpin")
        link.unpinLink("LinkedObject")
        main.commitTransaction()
        self.claim("unpinned: the file as it is", 40.0, True)
        self.higher(part, 45)
        self.claim("not pinned, the file changed", 45.0, True)

    def testALiveBranch(self):
        part, far, main, link = self.files()
        first = int(part.Version.split()[0])
        self.higher(part, 30)
        part.save()
        side = part.openTransactionVersion(first, False)
        main.openTransaction("to the branch")
        link.LinkedObject = side.getObject("Far")
        main.commitTransaction()
        self.claim("linked to the editable instance of the first version", 10.0, True)
        side.UndoMode = 1
        self.higher(side, 50)
        self.claim("the branch's object changed", 50.0, True)
        side.saveVersionAsFile()
        self.claim("the branch saved, nothing changed", 50.0, False)
        self.higher(side, 55)
        side.saveVersionAsFile()
        self.claim("the branch changed and saved anew", 55.0, True)
        # the readers' file closed while the branch goes on
        main.save()
        path = main.FileName
        App.closeDocument(main.Name)
        self.higher(side, 60)
        # a file's stamp, by which the link knows it changed, counts seconds
        time.sleep(1.1)
        side.saveVersionAsFile()
        for name in list(App.listDocuments()):
            App.closeDocument(name)
        self.main = main = App.openDocument(path)
        self.runs = main.Counter.Runs
        self.claim("opened again after the branch was saved anew", 60.0, True)


class TestLinkReadersOnAPage(LinkReadersBase):
    """A page's view of the link, and a dimension on the view"""

    def setUp(self):
        super().setUp()
        try:
            import TechDraw  # noqa: F401, the page's types
        except ImportError:
            self.skipTest("built without TechDraw")

    def settle(self, view):
        """Until the view's hidden line removal has ended, where it runs
        beside the program"""
        from PySide import QtCore

        end = time.time() + 30
        while view.waitingForResult() and time.time() < end:
            QtCore.QCoreApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        self.assertFalse(view.waitingForResult(), "the view's lines were not made in 30 s")

    def upright(self, view):
        """The number of an edge the front view draws upright, and its length"""
        for n in range(len(view.getVisibleEdges())):
            ends = view.getEdgeByIndex(n).Vertexes
            a, b = ends[0].Point, ends[-1].Point
            if abs(b.x - a.x) < 1e-6 and abs(b.y - a.y) > 1e-6:
                return n, abs(b.y - a.y)
        self.fail("the view draws no upright edge")

    def testAViewAndItsDimension(self):
        for chain in (1, 2):
            where = "a link to a link" if chain == 2 else "one link"
            main, other, far, target = self.scene(1, chain)
            page = main.addObject("TechDraw::DrawPage", "Page")
            template = main.addObject("TechDraw::DrawSVGTemplate", "Template")
            template.Template = os.path.join(
                App.getHomePath(), "Mod", "TechDraw", "TDTest", "TestTemplate.svg"
            )
            page.Template = template
            view = main.addObject("TechDraw::DrawViewPart", "View")
            page.addView(view)
            view.Source = [target]
            view.Direction = V(0, -1, 0)
            main.recompute()
            self.settle(view)
            edge, length = self.upright(view)
            self.assertAlmostEqual(length, 10.0, 6)
            dim = main.addObject("TechDraw::DrawViewDimension", "Dim")
            dim.Type = "Distance"
            dim.References2D = [(view, ("Edge%d" % edge,))]
            page.addView(dim)
            main.recompute()
            self.assertAlmostEqual(dim.getRawValue(), 10.0, 6)
            self.change(far, "shape")
            main.recompute()
            self.settle(view)
            main.recompute()
            with self.subTest(where=where, reader="a page's view"):
                self.assertAlmostEqual(self.upright(view)[1], 30.0, 6)
            with self.subTest(where=where, reader="a dimension on the view"):
                self.assertAlmostEqual(dim.getRawValue(), 30.0, 6)
            self.tearDown()


class TestLinkReadersByWorker(LinkReadersBase):
    """The same by a recompute a worker makes (docs/WorkerProcess.md sec 19)"""

    def setUp(self):
        super().setUp()
        group = App.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")

    def byWorker(self, doc):
        """Recomputed by a worker; how many recomputes more the pool put in,
        and what it says of the last"""
        pool = App.workerPool(doc)
        before = pool.recomputeInfo()["Applied"]
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        return info["Applied"] - before, info

    def testReadersFollowByAWorker(self):
        """The linked object's shape changed, or its placement alone, which a
        worker's recompute passes for what reads it (register 1075)"""
        for chain in (1, 2):
            for what in ("shape", "placement"):
                where = "by a worker, %s, the %s" % (
                    "a link to a link" if chain == 2 else "one link",
                    what,
                )
                main, other, far, target = self.scene(1, chain)
                readers = self.readers(main, target)
                before = self.read(readers)
                self.change(far, what)
                applied, info = self.byWorker(main)
                with self.subTest(where=where, claim="a worker made it"):
                    self.assertEqual(applied, 1, info)
                self.assertFollow(where, readers, far, before)
                with self.subTest(where=where, claim="nothing is left touched"):
                    self.assertEqual(touched(main), [])
                self.tearDown()


class TestLinkReadersAtRest(LinkReadersBase):
    """What must not run"""

    def testNothingChangedRunsNothing(self):
        main, other, far, target = self.scene(1, 2)
        readers = self.readers(main, target)
        main.recompute()
        before = self.read(readers)
        self.assertEqual(main.recompute(), 0)
        self.assertEqual(self.read(readers), before)

    def testVisibilityAloneRunsNoReader(self):
        """The linked object hidden and shown, the link hidden and shown"""
        main, other, far, target = self.scene(1, 2)
        readers = self.readers(main, target)
        main.recompute()
        before = self.read(readers)
        for obj in (far, main.Third, target):
            obj.Visibility = False
            main.recompute()
            obj.Visibility = True
            main.recompute()
        self.assertEqual(self.read(readers), before)

    def testALookAloneRunsNoReader(self):
        """The linked object's colour and the link's own: no reader runs, as
        none of the linked object itself does"""
        main, other, far, target = self.scene(1, 2)
        readers = self.readers(main, target)
        direct = main.addObject("App::FeaturePython", "Direct")
        Counter(direct)
        direct.Target = (far, ["Face6"])
        main.recompute()
        before = self.read(readers)
        direct_before = direct.Runs
        for obj in (far, main.Third, target):
            if "ShapeColor" in obj.PropertiesList:
                obj.ShapeColor = (1.0, 0.0, 0.0)
                main.recompute()
            if "Transparency" in obj.PropertiesList:
                obj.Transparency = 40
                main.recompute()
        self.assertEqual(direct.Runs, direct_before, "a reader of the object itself ran")
        self.assertEqual(self.read(readers), before)

    def testOnlyTheChangedLinksReadersRun(self):
        """Five parts, four links to each, a reader on every link: one part
        changed runs the four readers of its links, once each"""
        main = self.new("LinkReadersMain")
        counters = {}
        parts = []
        for p in range(5):
            part = main.addObject("Part::Box", "Part%d" % p)
            parts.append(part)
            for k in range(4):
                link = main.addObject("App::Link", "Link%d_%d" % (p, k))
                link.LinkedObject = part
                link.Placement.Base = V(20 * p, 20 * k, 0)
                counter = main.addObject("App::FeaturePython", "Counter%d_%d" % (p, k))
                Counter(counter)
                counter.Target = (link, ["Face6"])
                counters[(p, k)] = counter
        main.recompute()
        before = {key: c.Runs for key, c in counters.items()}
        parts[2].Height = 30
        ran = main.recompute()
        more = {key: c.Runs - before[key] for key, c in counters.items()}
        want = {key: (1 if key[0] == 2 else 0) for key in counters}
        self.assertEqual(more, want)
        # the part, its four links and their four readers
        self.assertEqual(ran, 9)
        # one link moved: its own reader, and nothing else
        main.Link3_1.Placement.Base = V(0, 0, 5)
        before = {key: c.Runs for key, c in counters.items()}
        main.recompute()
        more = {key: c.Runs - before[key] for key, c in counters.items()}
        self.assertEqual(more, {key: (1 if key == (3, 1) else 0) for key in counters})

    def testAFileOfLinksOpensClean(self):
        """The August symptom (ef26d6a4d3): opening left links touched"""
        main, other, far, target = self.scene(2, 2)
        self.readers(main, target)
        main_path = self.path("LinkReadersMain.FCStd")
        main.saveAs(main_path)
        # the linked file is on disk as the links read it: saved again, its
        # stamp would say it changed
        far_path = other.FileName
        App.closeDocument(main.Name)
        App.closeDocument(other.Name)
        main = App.openDocument(main_path)
        self.docs.append(main.Name)
        for name, doc in App.listDocuments().items():
            if same_file(doc.FileName, far_path):
                self.docs.append(name)
                other = doc
        self.assertEqual(touched(main), [])
        self.assertEqual(touched(other), [])
        self.assertEqual(main.recompute(), 0)
