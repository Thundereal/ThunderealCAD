# A link that stands in a container and links to that same container is a
# cycle: its shape is that of the container, which holds the link's. The link
# put in after it was made to link there was left out without a word; set once
# it was in, it was accepted, and the next Part.getShape() recursed until the
# program ended (register 1080). It is refused now, whoever makes it and in
# either order, with both named; and a file that holds one opens, with the
# link in error and showing nothing.

import os
import re
import shutil
import tempfile
import unittest

import FreeCAD as App
import Part

CONTAINERS = {
    "part": "App::Part",
    "group": "App::DocumentObjectGroup",
    "link group": "App::LinkGroup",
}


class LinkInItselfTest(unittest.TestCase):
    def setUp(self):
        self.fresh()
        self.dir = tempfile.mkdtemp(prefix="LinkInItself")

    def tearDown(self):
        for name in list(App.listDocuments()):
            if name.startswith("LinkInItself"):
                App.closeDocument(name)
        shutil.rmtree(self.dir, ignore_errors=True)

    def fresh(self):
        self.doc = App.newDocument("LinkInItself")
        self.doc.UndoMode = 1

    def list(self, holder):
        return "ElementList" if holder.isDerivedFrom("App::LinkGroup") else "Group"

    def content(self, holder):
        return [o.Name for o in getattr(holder, self.list(holder))]

    def put(self, holder, obj):
        setattr(holder, self.list(holder), getattr(holder, self.list(holder)) + [obj])

    def case(self, kind):
        """A container with a box, and a link beside it that links nothing"""
        holder = self.doc.addObject(CONTAINERS[kind], "Holder")
        holder.Label = "The holder"
        self.put(holder, self.doc.addObject("Part::Box", "Box"))
        link = self.doc.addObject("App::Link", "Link")
        link.Label = "The link"
        self.doc.recompute()
        return holder, link

    def refused(self, what, *names):
        with self.assertRaises(Exception) as caught:
            what()
        for name in names or ("The holder", "The link"):
            self.assertIn("'%s'" % name, str(caught.exception))
        return str(caught.exception)

    def solids(self, obj):
        return len(Part.getShape(obj).Solids)

    def testTheLinkIsInTheContainer(self):
        for kind in CONTAINERS:
            with self.subTest(kind=kind):
                self.fresh()
                holder, link = self.case(kind)
                self.put(holder, link)
                self.refused(lambda: setattr(link, "LinkedObject", holder))
                self.assertIsNone(link.LinkedObject)
                self.refused(lambda: link.setLink(holder))
                self.refused(lambda: link.setLink(holder, "Box."))
                self.assertIsNone(link.LinkedObject)
                # another object goes, and its shape is had
                link.LinkedObject = self.doc.getObject(self.content(holder)[0])
                self.doc.recompute()
                self.refused(lambda: setattr(link, "LinkedObject", holder))
                self.assertTrue(link.LinkedObject.Name.startswith("Box"))
                self.assertGreaterEqual(self.solids(holder), 1)

    def testTheLinkLinksTheContainer(self):
        for kind in CONTAINERS:
            with self.subTest(kind=kind):
                self.fresh()
                holder, link = self.case(kind)
                link.LinkedObject = holder
                self.doc.recompute()
                before = self.content(holder)
                self.refused(lambda: self.put(holder, link))
                self.assertEqual(self.content(holder), before)
                if kind != "link group":
                    self.refused(lambda: holder.addObject(link))
                    # nothing of what is asked for with it is put in either
                    other = self.doc.addObject("Part::Box", "Other")
                    self.refused(lambda: holder.addObjects([other, link]))
                    self.assertEqual(self.content(holder), before)
                    self.assertEqual(other.getParentGroup(), None)
                self.doc.recompute()
                self.assertEqual((self.solids(holder), self.solids(link)), (1, 1))

    def testAnArray(self):
        for showing in (True, False):
            with self.subTest(showing=showing):
                self.fresh()
                holder, link = self.case("part")
                link.ShowElement = showing
                link.ElementCount = 2
                holder.addObject(link)
                self.refused(lambda: setattr(link, "LinkedObject", holder))
                self.assertIsNone(link.LinkedObject)

    def testTwoStepsRound(self):
        holder, link = self.case("part")
        outer = self.doc.addObject("App::Part", "Outer")
        outer.Label = "The outer"
        outer.addObject(holder)
        holder.addObject(link)
        self.refused(lambda: setattr(link, "LinkedObject", outer), "The outer", "The link")
        # through a second link
        second = self.doc.addObject("App::Link", "Second")
        second.Label = "The second"
        second.LinkedObject = holder
        self.refused(lambda: setattr(link, "LinkedObject", second), "The second", "The link")
        self.assertIsNone(link.LinkedObject)
        # the holder last: it brings the link that links the outer one
        third, link = self.case("part")
        link.LinkedObject = outer
        third.addObject(link)
        self.refused(lambda: outer.addObject(third), "The outer", third.Label)
        self.refused(lambda: setattr(outer, "Group", outer.Group + [third]),
                     "The outer", third.Label)
        self.doc.recompute()
        self.assertEqual(self.solids(outer), 1)

    def testWhatIsThereStays(self):
        """Asked for again, an object already in is no cycle, and is not refused"""
        holder, link = self.case("part")
        link.LinkedObject = self.doc.Box
        holder.addObject(link)
        holder.addObject(link)
        holder.Group = holder.Group
        self.assertEqual(self.content(holder), ["Box", "Link"])

    def testUndoAndRedoGo(self):
        """A step takes the link out and links the container: undone and
        redone, the two are set one after the other"""
        doc = self.doc
        doc.openTransaction("make")
        holder, link = self.case("part")
        link.LinkedObject = doc.Box
        holder.addObject(link)
        doc.commitTransaction()
        doc.openTransaction("turn round")
        holder.removeObject(link)
        link.LinkedObject = holder
        doc.recompute()
        doc.commitTransaction()
        for _ in range(3):
            doc.undo()
            self.assertEqual((doc.Link.LinkedObject.Name, self.content(doc.Holder)),
                             ("Box", ["Box", "Link"]))
            doc.recompute()
            self.assertEqual(self.solids(doc.Link), 1)
            doc.redo()
            self.assertEqual((doc.Link.LinkedObject.Name, self.content(doc.Holder)),
                             ("Holder", ["Box"]))
            doc.recompute()
            self.assertEqual(self.solids(doc.Link), 1)

    def fileWithOne(self, kind):
        """A file as the program before made it: the link's target is set in it"""
        holder, link = self.case(kind)
        link.LinkedObject = self.doc.getObject(self.content(holder)[0])
        self.put(holder, link)
        self.doc.recompute()
        path = os.path.join(self.dir, "LinkInItselfFile" + kind.replace(" ", ""))
        os.makedirs(path)
        self.doc.saveCopy(path, False)
        name = os.path.join(path, link.Name + ".xml")
        with open(name, encoding="utf-8") as f:
            text = f.read()
        text, count = re.subn(
            r'(<Property name="LinkedObject"[^>]*>\s*<XLink [^>]*name=")%s"'
            % link.LinkedObject.Name,
            r'\g<1>%s"' % holder.Name, text)
        self.assertEqual(count, 1)
        with open(name, "w", encoding="utf-8") as f:
            f.write(text)
        return path, holder.Name, link.Name

    def testAVersionThatHoldsOneIsRestored(self):
        """What was is taken as it was: a step back to a version is a step
        like any, and no undo"""
        param = App.ParamGet("User parameter:BaseApp/Preferences/Document")
        log = param.GetInt("TransactionLog", 2)
        self.addCleanup(param.SetInt, "TransactionLog", log)
        param.SetInt("TransactionLog", 2)
        for kind in CONTAINERS:
            with self.subTest(kind=kind):
                self.fresh()
                path, *names = self.fileWithOne(kind)
                doc = App.openDocument(path)
                doc.UndoMode = 1
                holder, link = [doc.getObject(n) for n in names]
                box = self.content(holder)[0]
                version = doc.snapshotTransactionLog()
                self.assertTrue(version)
                doc.openTransaction("take out")
                setattr(holder, self.list(holder), [doc.getObject(box)])
                link.LinkedObject = doc.getObject(box)
                doc.recompute()
                doc.commitTransaction()
                self.assertEqual(self.solids(link), 1)
                self.assertTrue(doc.restoreTransactionVersion(version))
                holder, link = [doc.getObject(n) for n in names]
                self.assertEqual(link.LinkedObject, holder)
                self.assertEqual(self.content(holder), [box, link.Name])
                link.touch()
                doc.recompute()
                self.assertFalse(link.isValid())
                self.assertTrue(Part.getShape(link).isNull())
                App.closeDocument(doc.Name)

    def testAFileThatHoldsOneOpens(self):
        for kind in CONTAINERS:
            with self.subTest(kind=kind):
                self.fresh()
                path, *names = self.fileWithOne(kind)
                doc = App.openDocument(path)
                doc.UndoMode = 1
                holder, link = [doc.getObject(n) for n in names]
                self.assertEqual(link.LinkedObject, holder)
                self.assertEqual(self.solids(holder), 1)
                self.assertTrue(Part.getShape(link).isNull())
                link.touch()
                doc.recompute()
                self.assertFalse(link.isValid())
                for name in ("'The holder'", "'The link'"):
                    self.assertIn(name, link.getStatusString())
                self.assertEqual(self.solids(holder), 1)
                self.assertTrue(Part.getShape(link).isNull())
                # Linked to something else it is a link again
                doc.openTransaction("relink")
                link.LinkedObject = doc.getObject(self.content(holder)[0])
                doc.recompute()
                doc.commitTransaction()
                self.assertTrue(link.isValid(), link.getStatusString())
                self.assertEqual(self.solids(link), 1)
                self.assertGreaterEqual(self.solids(holder), 1)
                # and what it was once that is undone
                doc.undo()
                self.assertEqual(link.LinkedObject, holder)
                link.touch()
                doc.recompute()
                self.assertFalse(link.isValid())
                self.assertTrue(Part.getShape(link).isNull())
                App.closeDocument(doc.Name)
                # and so it is once it is out of the container
                doc = App.openDocument(path)
                doc.UndoMode = 1
                holder, link = [doc.getObject(n) for n in names]
                doc.openTransaction("take out")
                setattr(holder, self.list(holder),
                        [o for o in getattr(holder, self.list(holder)) if o != link])
                link.touch()
                doc.recompute()
                doc.commitTransaction()
                self.assertTrue(link.isValid(), link.getStatusString())
                self.assertEqual((self.solids(link), self.solids(holder)), (1, 1))
                doc.undo()
                self.assertIn(link.Name, self.content(holder))
                # not recomputed yet, the link has the shape it had
                self.assertGreaterEqual(self.solids(holder), 1)
                link.touch()
                doc.recompute()
                self.assertFalse(link.isValid())
                self.assertTrue(Part.getShape(link).isNull())
                App.closeDocument(doc.Name)
