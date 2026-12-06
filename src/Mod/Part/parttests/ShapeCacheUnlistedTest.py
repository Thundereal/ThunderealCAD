# Part's shape cache (_Part_ShapeCache, Part::PropertyShapeCache) is the
# object's private keeping, not a value of it: a dynamic property added on
# the first shape asked with a subname -- a selection does it -- and never
# saved. Listed in PropertiesList, a loop copying every property of one object
# onto another met it: a fresh object has none (AttributeError), and when it
# had one, the getter gave what the setter refuses (TypeError). BIM_Unclone
# stopped midway on it. It is now left out of PropertiesList and Python may
# not assign it (App::Property::isUnlisted); C++ and getPropertyByName() see
# it, and reading it works as before.

import unittest

import FreeCAD as App
import Part

CACHE = "_Part_ShapeCache"


class ShapeCacheUnlistedTest(unittest.TestCase):
    def setUp(self):
        self.doc = App.newDocument("ShapeCacheUnlisted")
        self.params = App.ParamGet("User parameter:BaseApp/Preferences/Mod/Part")
        self.disabled = self.params.GetBool("DisableShapeCache", False)
        self.params.SetBool("DisableShapeCache", False)

    def tearDown(self):
        self.params.SetBool("DisableShapeCache", self.disabled)
        App.closeDocument(self.doc.Name)

    def cached_box(self, name):
        box = self.doc.addObject("Part::Box", name)
        self.doc.recompute()
        Part.getShape(box, "Face1")
        self.assertEqual(box.getTypeIdOfProperty(CACHE), "Part::PropertyShapeCache",
                         "a shape asked with a subname makes the cache")
        return box

    def testNotListedNorSet(self):
        box = self.cached_box("Box")
        self.assertNotIn(CACHE, box.PropertiesList)
        self.assertIn("Length", box.PropertiesList)
        self.assertIsNotNone(getattr(box, CACHE), "it still reads")
        with self.assertRaises(AttributeError):
            setattr(box, CACHE, [])
        with self.assertRaises(AttributeError):
            setattr(box, CACHE, getattr(box, CACHE))
        # what it holds is untouched by the refusals
        self.assertEqual(box.getTypeIdOfProperty(CACHE), "Part::PropertyShapeCache")

    def testCopyLoopsPass(self):
        # BIM_Unclone's loop: every listed property, no presence check. A box
        # has read-only properties a wall has not (RuntimeError), passed over
        # as CAM's copyTC does; what the cache gave was AttributeError (a
        # fresh target has none) and TypeError (its getter's value refused)
        def copy(src, dst, skip, present):
            for prop in src.PropertiesList:
                if prop in skip or (present and prop not in dst.PropertiesList):
                    continue
                try:
                    setattr(dst, prop, getattr(src, prop))
                except RuntimeError:
                    pass

        src = self.cached_box("Source")
        src.Length = 7
        fresh = self.doc.addObject("Part::Box", "Fresh")
        copy(src, fresh, ("Placement", "Proxy", "Shape", "ExpressionEngine", "Label"), False)
        # ArchCommands.copyProperties' loop, the target holding a cache too
        other = self.cached_box("Other")
        copy(src, other, ("Proxy", "Shape"), True)
        self.assertEqual(other.Length, src.Length)
        self.assertEqual(fresh.Length, src.Length)


if __name__ == "__main__":
    unittest.main()
