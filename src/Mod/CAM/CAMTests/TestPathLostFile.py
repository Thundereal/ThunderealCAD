# SPDX-License-Identifier: LGPL-2.1-or-later
"""The path of a tool whose file is damaged is not taken for one, and is kept.

Register 1341, after parttests.LostListsTest. The commands that could be made of the file
were the path, and were saved in its place.
"""

import FreeCAD
import Path

from parttests.LostListsTest import FORMATS, WAYS, LostListsTest as _Base
from parttests.UnreadFileTest import stored


class TestPathLostFile(_Base):
    def fill(self, held):
        moves = [Path.Command("G1", {"X": i, "Y": 2 * i, "F": 10}) for i in range(40)]
        held.Document.addObject("Path::Feature", "Mill").Path = Path.Path(moves)
        mills = held.Document.addObject("Path::FeatureCompound", "Mills")
        mills.Group = [held.Document.Mill]

    def testAPathIsLostAndKept(self):
        for ext in FORMATS:
            for how in WAYS:
                with self.subTest(ext=ext, how=how):
                    path, entry = self.lost(ext, "Mill", "Path", how)
                    doc = FreeCAD.openDocument(path)
                    self.assertLost(doc.Mill, "Path")
                    self.assertEqual(doc.Mill.Path.Size, 0)
                    self.assertEqual(doc.Mills.Path.Size, 40)
                    doc.Mills.touch()
                    doc.recompute(None, True)
                    # Nothing is made of the empty path
                    self.assertEqual(doc.Mills.Path.Size, 40)
                    self.assertIn("Mill: its stored Path", doc.Mills.getStatusString())
                    again = self.path("again" + ext)
                    doc.saveAs(again)
                    self.close(doc)
                    if how == "content":
                        now = self.entry(again, "Mill", "Path")
                        self.assertEqual(stored(again, now), stored(path, entry))
                    doc = FreeCAD.openDocument(again)
                    if how == "content":
                        self.assertLost(doc.Mill, "Path")
                    else:
                        # Its data were whole, and have a sound header now
                        self.assertTrue(doc.Mill.isValid(), doc.Mill.getStatusString())
                        self.assertEqual(doc.Mill.Path.Size, 40)
                    doc.Mill.Path = Path.Path([Path.Command("G0", {"X": 1})] * 3)
                    doc.recompute(None, True)
                    self.assertTrue(doc.Mill.isValid())
                    self.assertEqual(doc.Mills.Path.Size, 3)
                    doc.save()
                    self.close(doc)
                    doc = FreeCAD.openDocument(again)
                    self.assertEqual(doc.Mill.Path.Size, 3)
                    self.close(doc)

    def testAWholePathIsNotLost(self):
        for ext in FORMATS:
            with self.subTest(ext=ext):
                doc = FreeCAD.openDocument(self.made(ext))
                self.assertTrue(doc.Mill.isValid())
                self.assertEqual(doc.Mill.Path.Size, 40)
                self.close(doc)


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in TestPathLostFile.__dict__:
        setattr(TestPathLostFile, _name, None)
del _Base
