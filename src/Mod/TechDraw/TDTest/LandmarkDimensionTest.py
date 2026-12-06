import unittest

import FreeCAD


class LandmarkDimensionTest(unittest.TestCase):
    """A landmark dimension that has no view part is removed without a
    crash. unsetupObject() asked its view part to drop its reference
    vertexes with no check that there was one: removing a bare
    LandmarkDimension dereferenced a null pointer (upstream has the same
    code)."""

    def setUp(self):
        import TechDraw  # noqa: F401  (registers the TechDraw types)

        self.doc = FreeCAD.newDocument("TDLandmarkRemove")

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def testABareLandmarkIsRemoved(self):
        dim = self.doc.addObject("TechDraw::LandmarkDimension", "Landmark")
        name = dim.Name
        self.doc.removeObject(name)
        self.assertIsNone(self.doc.getObject(name))


if __name__ == "__main__":
    unittest.main()
