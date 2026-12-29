# SPDX-License-Identifier: LGPL-2.1-or-later
"""An object without its stored value says so, and nothing is made of it.

Register 1304, after LostFileSaveTest. A shape whose file is not in the document
reads as empty. The object was up to date after the open, and what was made from
it, made anew, took the empty shape for a value: a compound without that part, a
flipped mesh with no facet, both valid. The object is in error now from the open
on, with the reason; one that makes its shape itself is made again at the next
recompute; and a reader is in error with that reason and keeps what it had.

What it had is what the file has of it. A .TStd holds each geometry once: the
file of a compound names those of its parts for theirs, and without one of them
the compound's own shape cannot be read either (register 1394).
"""

import FreeCAD
import Part

from .LostFileSaveTest import FORMATS, LostFileSaveTest as _Base

SHAPE = "its stored shape is missing in the file"
MESH = "its stored mesh is missing in the file"
READ = "its stored shape cannot be read"


class _Reads:
    """A feature of a script: the number of faces of its Source. Careless, it
    takes what goes wrong for no face"""

    def __init__(self, obj, source, careless):
        obj.addProperty("App::PropertyLink", "Source")
        obj.addProperty("App::PropertyInteger", "Count")
        obj.addProperty("App::PropertyBool", "Careless")
        obj.Proxy = self
        obj.Source, obj.Careless = source, careless

    def execute(self, obj):
        try:
            count = len(obj.Source.Shape.Faces)
        except Exception:
            if not obj.Careless:
                raise
            count = 0
        obj.Count = count

    def dumps(self):
        return None

    def loads(self, _state):
        return None


class LostFileReadersTest(_Base):
    VALUES = (("Plain", "Shape"), ("Box", "Shape"), ("Net", "Mesh"))
    # By format, the readers whose shape is stored against Plain's
    AGAINST = {".TStd": ("Together", "ThroughLink"), ".FCStd": ()}
    scripted = ()

    def setUp(self):
        super().setUp()
        # With it a shape once read stays at hand under the hash of its file, for
        # a while after its document is closed: found there, a lost one was none
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
        had = "ImmutableShapeValues" in group.GetBools()
        kept = group.GetBool("ImmutableShapeValues", True)
        group.SetBool("ImmutableShapeValues", False)
        if had:
            self.addCleanup(group.SetBool, "ImmutableShapeValues", kept)
        else:
            self.addCleanup(group.RemBool, "ImmutableShapeValues")

    def fill(self, doc):
        """More of the document made(): what reads the values"""
        tool = doc.addObject("Part::Box", "Tool")
        tool.Length = tool.Width = tool.Height = 5
        for base in (doc.Plain, doc.Box):
            cut = doc.addObject("Part::Cut", base.Name + "Cut")
            cut.Base, cut.Tool = base, tool
        doc.addObject("Part::Compound", "Together").Links = [doc.Plain, tool]
        doc.addObject("Part::MultiFuse", "Fused").Shapes = [doc.Plain, tool]
        doc.addObject("Part::Mirroring", "Mirrored").Source = doc.Plain
        doc.Mirrored.Normal = FreeCAD.Vector(1, 0, 0)
        doc.addObject("App::Link", "Linked").LinkedObject = doc.Plain
        doc.addObject("Part::Compound", "ThroughLink").Links = [doc.Linked, tool]
        doc.addObject("Mesh::FlipNormals", "Flipped").Source = doc.Net
        doc.addObject("App::Part", "Holder").addObjects([doc.Net])
        for name, source, careless in self.scripted:
            source = doc.getObject(source)
            _Reads(doc.addObject("App::FeaturePython", name), source, careless)
        doc.addObject("Part::Box", "Sized").setExpression("Length", "Plain.Shape.Volume / 1 mm^2")
        doc.recompute()

    def values(self, doc):
        """What the readers have"""
        told = {}
        for obj in doc.Objects:
            if obj.isDerivedFrom("Part::Feature"):
                shape = obj.Shape
                told[obj.Name] = (0, 0) if shape.isNull() else (
                    len(shape.Faces), round(shape.Volume, 3))
            elif obj.isDerivedFrom("Mesh::Feature"):
                told[obj.Name] = (obj.Mesh.CountFacets, 0)
        return told

    def opened(self, ext):
        path = self.broken(ext)
        whole = FreeCAD.openDocument(self.path("whole" + ext))
        had = self.values(whole)
        FreeCAD.closeDocument(whole.Name)
        for name in self.AGAINST[ext]:
            self.assertNotEqual(had[name], (0, 0))
            had[name] = (0, 0)
        return FreeCAD.openDocument(path), had

    def assertSays(self, obj, text):
        self.assertFalse(obj.isValid(), obj.Name)
        self.assertIn(text, obj.getStatusString(), obj.Name)

    def testTheOpenPutsItInError(self):
        for ext in FORMATS:
            with self.subTest(ext):
                doc, had = self.opened(ext)
                for obj in (doc.Plain, doc.Box, doc.Linked):
                    self.assertSays(obj, SHAPE)
                self.assertSays(doc.Net, MESH)
                for name in ("Tool", "PlainCut", "Together", "Flipped", "Holder", "Blank"):
                    self.assertTrue(doc.getObject(name).isValid(), name)
                now = self.values(doc)
                for name in ("Tool", "PlainCut", "BoxCut", "Together", "Fused", "Flipped"):
                    self.assertEqual(now[name], had[name], name)
                for name in self.AGAINST[ext]:
                    self.assertSays(doc.getObject(name), name + ": " + READ)
                FreeCAD.closeDocument(doc.Name)

    def testARecomputeMakesWhatCanBeMade(self):
        for ext in FORMATS:
            with self.subTest(ext):
                doc, had = self.opened(ext)
                doc.recompute()
                self.assertTrue(doc.Box.isValid())
                self.assertEqual(self.values(doc)["Box"], had["Box"])
                self.assertTrue(doc.BoxCut.isValid())
                self.assertSays(doc.Plain, SHAPE)
                self.assertSays(doc.Net, MESH)
                doc.Plain.Shape = Part.makeCylinder(6, 11)
                doc.recompute()
                for obj in (doc.Plain, doc.PlainCut, doc.Together, doc.Linked, doc.ThroughLink):
                    self.assertTrue(obj.isValid(), obj.Name)
                FreeCAD.closeDocument(doc.Name)

    def testAReaderSaysItAndKeepsWhatItHad(self):
        shapes = ("PlainCut", "Together", "Fused", "Mirrored", "ThroughLink")
        for ext in FORMATS:
            with self.subTest(ext):
                doc, had = self.opened(ext)
                for name in shapes + ("Flipped", "Linked", "Holder", "Sized"):
                    doc.getObject(name).touch()
                doc.recompute()
                now = self.values(doc)
                for name in shapes:
                    self.assertSays(doc.getObject(name), SHAPE)
                    self.assertIn("Plain", doc.getObject(name).getStatusString(), name)
                    self.assertEqual(now[name], had[name], name)
                self.assertSays(doc.Sized, SHAPE)
                self.assertEqual(now["Sized"], had["Sized"], "sized by an expression")
                self.assertSays(doc.Flipped, MESH)
                self.assertEqual(now["Flipped"], had["Flipped"])
                self.assertSays(doc.Linked, SHAPE)
                self.assertTrue(doc.Holder.isValid(), "it holds the mesh and reads nothing")
                FreeCAD.closeDocument(doc.Name)

    def testAScriptsFeatureIsRefusedToo(self):
        """Whatever it makes of the exception; a script that only looks at the
        value is refused nothing"""
        self.scripted = (("Scripted", "Plain", False), ("Careless", "Plain", True))
        names = [each[0] for each in self.scripted]
        for ext in FORMATS:
            with self.subTest(ext):
                doc, _had = self.opened(ext)
                for name in names:
                    self.assertEqual(doc.getObject(name).Count, 3, name)
                    doc.getObject(name).touch()
                doc.recompute()
                for name in names:
                    self.assertSays(doc.getObject(name), "Plain: " + SHAPE)
                self.assertEqual(doc.Scripted.Count, 3)
                self.assertTrue(doc.Plain.Shape.isNull())
                FreeCAD.closeDocument(doc.Name)

    def testAWorkersReaderSaysItToo(self):
        """Made by a worker process, which reads a copy that lacks the same
        file: put in here with the same reason"""
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Workers")
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        readers = ("PlainCut", "Together", "Fused", "Mirrored", "ThroughLink")
        for ext in FORMATS:
            with self.subTest(ext):
                doc, had = self.opened(ext)
                for name in readers + ("Flipped", "Sized", "Holder"):
                    doc.getObject(name).touch()
                pool = FreeCAD.workerPool(doc)
                self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
                self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
                info = pool.recomputeInfo()
                self.assertEqual((info["Applied"], info["Failed"]), (1, 0), info)
                now = self.values(doc)
                self.assertTrue(doc.Box.isValid())
                self.assertEqual(now["Box"], had["Box"])
                for name in readers + ("Sized",):
                    self.assertSays(doc.getObject(name), "Plain: " + SHAPE)
                    self.assertEqual(now[name], had[name], name)
                self.assertSays(doc.Flipped, "Net: " + MESH)
                self.assertEqual(now["Flipped"], had["Flipped"])
                self.assertSays(doc.Plain, SHAPE)
                self.assertTrue(doc.Holder.isValid())
                FreeCAD.closeDocument(doc.Name)

    def testEmptyOnPurposeIsRead(self):
        """As it always was: an empty shape is a value for who takes one"""
        for ext in FORMATS:
            with self.subTest(ext):
                doc, _had = self.opened(ext)
                doc.Plain.Shape = Part.Shape()
                doc.recompute()
                self.assertTrue(doc.Plain.isValid())
                self.assertTrue(doc.Together.isValid())
                self.assertEqual(self.values(doc)["Together"], (6, 125.0))
                FreeCAD.closeDocument(doc.Name)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in LostFileReadersTest.__dict__:
        setattr(LostFileReadersTest, _name, None)
del _Base
