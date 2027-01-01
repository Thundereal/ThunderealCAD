#***************************************************************************
#*   Copyright (c) 2011 Juergen Riegel <FreeCAD@juergen-riegel.net>        *
#*                                                                         *
#*   This program is free software; you can redistribute it and/or modify  *
#*   it under the terms of the GNU Lesser General Public License (LGPL)    *
#*   as published by the Free Software Foundation; either version 2 of     *
#*   the License, or (at your option) any later version.                   *
#*   for detail see the LICENCE text file.                                 *
#*                                                                         *
#*   This program is distributed in the hope that it will be useful,       *
#*   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
#*   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
#*   GNU Library General Public License for more details.                  *
#*                                                                         *
#*   You should have received a copy of the GNU Library General Public     *
#*   License along with this program; if not, write to the Free Software   *
#*   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
#*   USA                                                                   *
#*                                                                         *
#***************************************************************************

import os
import ArchiveMembers
import unittest

import FreeCAD

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-pdtest-")
tearDownModule = _temp.remove

class TestChamfer(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestChamfer")

    def testChamferCubeToOctahedron(self):
        self.Body = self.Doc.addObject('PartDesign::Body','Body')
        self.Box = self.Doc.addObject('PartDesign::AdditiveBox','Box')
        self.Body.addObject(self.Box)
        self.Box.Length=10.00
        self.Box.Width=10.00
        self.Box.Height=10.00
        self.Doc.recompute()
        self.Chamfer = self.Doc.addObject("PartDesign::Chamfer","Chamfer")
        self.Chamfer.Base = (self.Box, ['Face'+str(i+1) for i in range(6)])
        self.Chamfer.Size = 4.999999
        self.Body.addObject(self.Chamfer)
        self.Doc.recompute()
        self.MajorFaces = [face for face in self.Chamfer.Shape.Faces if face.Area > 1e-3]
        self.assertEqual(len(self.MajorFaces), 8)
        #test UseAllEdges property
        self.Chamfer.UseAllEdges = True
        self.Chamfer.Base = (self.Box, ['']) # no subobjects, should still work
        self.Doc.recompute()
        self.MajorFaces = [face for face in self.Chamfer.Shape.Faces if face.Area > 1e-3]
        self.assertEqual(len(self.MajorFaces), 8)
        self.Chamfer.Base = (self.Box, ['Face50']) # non-existent face, test topo naming resilience
        self.Doc.recompute()
        self.MajorFaces = [face for face in self.Chamfer.Shape.Faces if face.Area > 1e-3]
        self.assertEqual(len(self.MajorFaces), 8)
        self.Chamfer.UseAllEdges = False
        self.Chamfer.Base = (self.Box, ['Face1'])
        self.Doc.recompute()
        self.MajorFaces = [face for face in self.Chamfer.Shape.Faces if face.Area > 1e-3]
        self.assertEqual(len(self.MajorFaces), 9)

    def testUpstream021FaceRule(self):
        """A two-distance chamfer made on a face by upstream before 1.0 keeps
        its sizes (upstream 4d712f44c2, done per edge). 0.21 measured Size on
        the selected face, on the edge's other face when flipped; the fork
        measures on the edge's first face, its last when flipped. On a
        cube's Face6, the last face of all its edges, the sizes came out
        swapped; on Face1, the first, they did not, and upstream's
        migration, which flips every such chamfer, would swap those."""
        import os
        import re
        import tempfile
        import zipfile

        def upstream_021(src, dst):
            # what upstream 0.21 writes: its version, no string hasher, and
            # none of the fork's ChamferInfo
            with zipfile.ZipFile(src) as zin, \
                    zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
                for item, data in ArchiveMembers.members(src):
                    if item.filename == "Document.xml":
                        text = data.decode("utf-8")
                        text = re.sub(r'ProgramVersion="[^"]*"',
                                      'ProgramVersion="0.21R33771 (Git)"', text, count=1)
                        text = text.replace(' StringHasher="1"', "", 1)
                        text = re.sub(r"<StringHasher[^>]*/>\s*", "", text, count=1)
                        text = re.sub(r"<StringHasher2.*?</StringHasher2>\s*", "", text,
                                      count=1, flags=re.S)
                        m = re.search(r'<Property name="ChamferInfo".*?</Property>\s*', text,
                                      flags=re.S)
                        head = text[:m.start()]
                        k = head.rfind('<Properties Count="')
                        count = int(re.match(r'<Properties Count="(\d+)"', head[k:]).group(1))
                        head = head[:k] + head[k:].replace(
                            'Count="%d"' % count, 'Count="%d"' % (count - 1), 1)
                        data = (head + text[m.end():]).encode("utf-8")
                    zout.writestr(item, data)

        tmp = _temp.mkdtemp()
        path = os.path.join(tmp, "chamfer.FCStd")
        old = os.path.join(tmp, "chamfer021.FCStd")
        for face in (1, 6):
            for flip in (False, True):
                doc = FreeCAD.newDocument("PartDesignTestChamfer021")
                body = doc.addObject("PartDesign::Body", "Body")
                box = body.newObject("PartDesign::AdditiveBox", "Box")
                box.Length = box.Width = box.Height = 10
                doc.recompute()
                selected = box.Shape.Faces[face - 1]
                normal = selected.normalAt(0, 0)
                center = selected.CenterOfMass
                chamfer = body.newObject("PartDesign::Chamfer", "Chamfer")
                chamfer.Base = (box, ["Face%d" % face])
                chamfer.ChamferType = "Two distances"
                chamfer.Size = 1
                chamfer.Size2 = 3
                chamfer.FlipDirection = flip
                doc.recompute()
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                upstream_021(path, old)
                doc = FreeCAD.openDocument(old)
                try:
                    chamfer = doc.getObject("Chamfer")
                    chamfer.touch()
                    doc.recompute()
                    area = max(f.Area for f in chamfer.Shape.Faces
                               if (f.normalAt(0, 0) - normal).Length < 1e-9
                               and abs((f.CenterOfMass - center).dot(normal)) < 1e-9)
                    # Size (1) off each side of the selected face, Size2 (3)
                    # when flipped
                    self.assertAlmostEqual(area, 64 if not flip else 16,
                                           msg="Face%d flip %s" % (face, flip))
                finally:
                    FreeCAD.closeDocument(doc.Name)

    def testV021ChamferKeepsItsEdges(self):
        # A chamfer from a 0.21 file names its edges by the element map of
        # then; a recompute here must chamfer the same edges (upstream
        # e5b1d05813, its fixture)
        path = os.path.join(os.path.dirname(__file__), 'Fixtures', 'ModelFromV021.FCStd')
        doc = FreeCAD.openDocument(path)
        try:
            chamfer = doc.getObject('Chamfer')

            def points(names):
                shape = chamfer.BaseFeature.Shape
                return [[tuple(round(c, 9) for c in v.Point)
                         for v in shape.getElement(n).Vertexes] for n in names]

            before = points(chamfer.Base[1])
            self.assertEqual(len(before), 4)
            doc.recompute()
            self.assertNotIn('Invalid', chamfer.State)
            self.assertEqual(points(chamfer.Base[1]), before)
        finally:
            FreeCAD.closeDocument(doc.Name)

    def testFailedEdgesLeftOut(self):
        # docs/HandsOnQueue.md entry 143, the chamfer as the fillet: an edge
        # whose chamfer fails is left out, the result holds the others', the
        # feature is in error still, the failed one's faces as last made kept
        body = self.Doc.addObject('PartDesign::Body', 'PartialBody')
        box = body.newObject('PartDesign::AdditiveBox', 'PartialBox')
        box.Length = box.Width = 10.0
        box.Height = 2.0
        self.Doc.recompute()
        shape = box.Shape
        # a vertical edge, 2 long, between faces 10 wide; and an edge on the
        # top away from it, its side 2 high
        vertical = top = None
        for i, e in enumerate(shape.Edges):
            d = e.Vertexes[1].Point - e.Vertexes[0].Point
            if abs(d.z) > 1e-7:
                vertical = vertical or (i + 1, e)
        for i, e in enumerate(shape.Edges):
            d = e.Vertexes[1].Point - e.Vertexes[0].Point
            if abs(d.z) < 1e-7 and all(abs(v.Point.z - 2.0) < 1e-7 for v in e.Vertexes) \
                    and not any(v.isSame(w) for v in e.Vertexes for w in vertical[1].Vertexes):
                top = top or (i + 1, e)
        self.assertTrue(vertical and top)
        vertical, top = 'Edge%d' % vertical[0], 'Edge%d' % top[0]
        chamfer = body.newObject('PartDesign::Chamfer', 'PartialChamfer')
        chamfer.Base = (box, [vertical, top])
        chamfer.Size = 0.5
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertEqual(list(chamfer.FailedEdges), [])
        whole = chamfer.Shape.Volume

        chamfer.Size = 3.0
        self.Doc.recompute()
        self.assertFalse(chamfer.isValid())
        self.assertEqual(list(chamfer.FailedEdges), [top])
        self.assertTrue(chamfer.Shape.isValid())
        # the vertical chamfer made, the top one not: a 3 by 3 corner off,
        # 2 high
        self.assertAlmostEqual(chamfer.Shape.Volume, 200.0 - 4.5 * 2.0, places=3)
        self.assertGreater(len(chamfer.FailedShape.Faces), 0)

        chamfer.Size = 0.5
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertEqual(list(chamfer.FailedEdges), [])
        self.assertTrue(chamfer.FailedShape.isNull())
        self.assertAlmostEqual(chamfer.Shape.Volume, whole, places=6)

    def testChamfersRefusedOnlyTogether(self):
        # Edges whose chamfers can each be made and not all together said
        # "BRep_API: command not done". It is said in words; an edge that
        # fails alone beside them is named, and no edge of the recompute
        # before is left in FailedEdges.
        body = self.Doc.addObject('PartDesign::Body', 'TogetherBody')
        box = body.newObject('PartDesign::AdditiveBox', 'TogetherBox')
        box.Length, box.Width, box.Height = 10.0, 20.0, 10.0
        # a plate 2 high beside it
        plate = body.newObject('PartDesign::AdditiveBox', 'TogetherPlate')
        plate.Length, plate.Width, plate.Height = 30.0, 20.0, 2.0
        self.Doc.recompute()

        def edge(x, z):
            # the edge along y at x and z
            return ['Edge%d' % (i + 1) for i, e in enumerate(plate.Shape.Edges)
                    if all(abs(v.Point.x - x) < 1e-7 and abs(v.Point.z - z) < 1e-7
                           for v in e.Vertexes)][0]

        left, right, low = edge(0.0, 10.0), edge(10.0, 10.0), edge(30.0, 2.0)
        together = 'Each of these chamfers can be made alone, but not all of them together.'
        chamfer = body.newObject('PartDesign::Chamfer', 'TogetherChamfer')
        chamfer.Size = 6.0
        # 6 and 6 on a top 10 wide: each alone is made
        for name in (left, right):
            chamfer.Base = (plate, [name])
            self.Doc.recompute()
            self.assertTrue(chamfer.isValid(), chamfer.getStatusString())
        # and 6 on the plate 2 high is not
        chamfer.Base = (plate, [left, low])
        self.Doc.recompute()
        self.assertEqual(chamfer.getStatusString(), 'Chamfer failed on ' + low)
        self.assertEqual(list(chamfer.FailedEdges), [low])

        chamfer.Base = (plate, [left, right])
        self.Doc.recompute()
        self.assertFalse(chamfer.isValid())
        self.assertTrue(chamfer.getStatusString().startswith(together), chamfer.getStatusString())
        self.assertEqual(list(chamfer.FailedEdges), [])
        self.assertTrue(chamfer.FailedShape.isNull())

        # with the one that fails alone, that one is named
        chamfer.Base = (plate, [left, right, low])
        self.Doc.recompute()
        self.assertFalse(chamfer.isValid())
        self.assertEqual(chamfer.getStatusString(), 'Chamfer failed on ' + low)
        self.assertEqual(list(chamfer.FailedEdges), [low])

        # a size that fits both
        chamfer.Base = (plate, [left, right])
        chamfer.Size = 4.0
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid(), chamfer.getStatusString())
        self.assertEqual(list(chamfer.FailedEdges), [])

    def testTheFirstSizeStaysOnItsFace(self):
        # A chamfer of two sizes measures the first on the edge's first face,
        # and which of an edge's two faces comes first is the order the
        # kernel lists the shape's faces in, which a rebuild does not keep
        # (realthunder/FreeCAD#580: OCCT 8.0.1 lists a pad's faces in another
        # order than 7.x did, and a chamfer of 5 and 2 was made again with
        # the 5 where it does not fit). The face is kept by name, in
        # _FirstFaces: put on record the first time an edge is chamfered, for
        # a chamfer of version 1, and made of the file's own shape as the
        # file is opened for one from before, which gets nothing added after.
        import tempfile

        body = self.Doc.addObject('PartDesign::Body', 'FaceBody')
        box = body.newObject('PartDesign::AdditiveBox', 'FaceBox')
        box.Length = box.Width = box.Height = 10.0
        self.Doc.recompute()
        shape = box.Shape
        # an edge of the top, along x, and its two faces
        index = [i for i, e in enumerate(shape.Edges)
                 if all(abs(v.Point.z - 10.0) < 1e-7 and abs(v.Point.y) < 1e-7
                        for v in e.Vertexes)][0]
        edge = shape.Edges[index]
        faces = [i for i, f in enumerate(shape.Faces) if any(e.isSame(edge) for e in f.Edges)]
        self.assertEqual(len(faces), 2)
        names = shape.ElementReverseMap
        edgeName = names['Edge%d' % (index + 1)]
        faceNames = [names['Face%d' % (i + 1)] for i in faces]
        chamfer = body.newObject('PartDesign::Chamfer', 'FaceChamfer')
        chamfer.Base = (box, ['Edge%d' % (index + 1)])
        chamfer.ChamferType = 'Two distances'
        chamfer.Size = 3.0
        chamfer.Size2 = 1.0
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertEqual(chamfer._Version, 1)
        self.assertAlmostEqual(chamfer.Shape.Volume, 1000.0 - 15.0, places=6)
        record = dict(chamfer._FirstFaces)
        self.assertEqual(list(record), [edgeName])
        self.assertIn(record[edgeName], faceNames)
        other = [name for name in faceNames if name != record[edgeName]][0]
        made = chamfer.Shape.CenterOfMass

        # the other face on record, as when the faces come the other way
        # round: the sizes change faces, and the record stays
        chamfer._FirstFaces = {edgeName: other}
        chamfer.touch()
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertAlmostEqual(chamfer.Shape.Volume, 1000.0 - 15.0, places=6)
        self.assertGreater((chamfer.Shape.CenterOfMass - made).Length, 1e-3)
        self.assertEqual(dict(chamfer._FirstFaces), {edgeName: other})

        # flipped, the first size is on the edge's other face: where it was
        chamfer.FlipDirection = True
        self.Doc.recompute()
        self.assertLess((chamfer.Shape.CenterOfMass - made).Length, 1e-7)
        self.assertEqual(dict(chamfer._FirstFaces), {edgeName: other})

        # a face on record that is neither of the edge's is an error naming
        # the edge, not a chamfer measured from whichever face comes first
        # (where both sizes fit, that is the chamfer the other way round
        # without a word); the record is left for the user to see
        chamfer.FlipDirection = False
        chamfer._FirstFaces = {edgeName: 'no such face'}
        self.Doc.recompute()
        self.assertFalse(chamfer.isValid())
        self.assertIn('Edge%d' % (index + 1), self.Doc.getObject('FaceChamfer').getStatusString())
        self.assertEqual(dict(chamfer._FirstFaces), {edgeName: 'no such face'})
        chamfer._FirstFaces = record
        chamfer.touch()
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertLess((chamfer.Shape.CenterOfMass - made).Length, 1e-7)

        # a file from before has no record and no version: the record is
        # made of the file's own shape as the file is opened, before anything
        # is made again
        chamfer._FirstFaces = {}
        chamfer._Version = 0
        path = os.path.join(_temp.folder(), 'PartDesignTestChamfer.FCStd')
        self.Doc.saveAs(path)
        FreeCAD.closeDocument(self.Doc.Name)
        self.Doc = FreeCAD.openDocument(path)
        try:
            self.assertEqual(self.Doc.Name, 'PartDesignTestChamfer')
            chamfer = self.Doc.getObject('FaceChamfer')
            self.assertEqual(chamfer._Version, 0)
            self.assertEqual(dict(chamfer._FirstFaces), record)

            # and it stays as it was: nothing is put on record after, an
            # edge not on it measures from its first face each time
            chamfer._FirstFaces = {}
            chamfer.touch()
            self.Doc.recompute()
            self.assertTrue(chamfer.isValid())
            self.assertEqual(dict(chamfer._FirstFaces), {})
            self.assertLess((chamfer.Shape.CenterOfMass - made).Length, 1e-7)
            # what is on record still holds
            chamfer._FirstFaces = {edgeName: other}
            chamfer.touch()
            self.Doc.recompute()
            self.assertGreater((chamfer.Shape.CenterOfMass - made).Length, 1e-3)
            # and a face that is neither of the edge's is not replaced: the
            # same error as at version 1
            chamfer._FirstFaces = {edgeName: 'no such face'}
            chamfer.touch()
            self.Doc.recompute()
            self.assertFalse(chamfer.isValid())
            self.assertIn('Edge%d' % (index + 1), chamfer.getStatusString())
            self.assertEqual(dict(chamfer._FirstFaces), {edgeName: 'no such face'})
        finally:
            os.remove(path)

    def testAnEdgeTakenOutTakesItsRecord(self):
        # An edge taken out of Base takes its entry of _FirstFaces with it,
        # so that taken out and put back it is chamfered as a new one; and
        # from Python, clearing the record is the way out of a lost face
        # (the panel's OK is the GUI's: tests/gui/chamfer-lost-first-face-retaken.py)
        body = self.Doc.addObject('PartDesign::Body', 'TakeBody')
        box = body.newObject('PartDesign::AdditiveBox', 'TakeBox')
        box.Length = box.Width = box.Height = 10.0
        self.Doc.recompute()
        shape = box.Shape
        top = [i + 1 for i, e in enumerate(shape.Edges)
               if all(abs(v.Point.z - 10.0) < 1e-7 for v in e.Vertexes)][:2]
        subs = ['Edge%d' % i for i in top]
        names = shape.ElementReverseMap
        keys = [names[s] for s in subs]
        chamfer = body.newObject('PartDesign::Chamfer', 'TakeChamfer')
        chamfer.Base = (box, subs)
        chamfer.ChamferType = 'Two distances'
        chamfer.Size = 2.0
        chamfer.Size2 = 1.0
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertEqual(sorted(chamfer._FirstFaces), sorted(keys))

        chamfer.Base = (box, subs[:1])
        self.assertEqual(list(chamfer._FirstFaces), keys[:1])
        chamfer.Base = (box, subs)
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertEqual(sorted(chamfer._FirstFaces), sorted(keys))

        # a lost face, cleared from Python
        chamfer._FirstFaces = {keys[0]: 'no such face', keys[1]: chamfer._FirstFaces[keys[1]]}
        chamfer.touch()
        self.Doc.recompute()
        self.assertFalse(chamfer.isValid())
        self.assertIn('edit the chamfer and confirm it', chamfer.getStatusString())
        chamfer._FirstFaces = {}
        chamfer.touch()
        self.Doc.recompute()
        self.assertTrue(chamfer.isValid())
        self.assertEqual(sorted(chamfer._FirstFaces), sorted(keys))

    def tearDown(self):
        #closing doc
        FreeCAD.closeDocument("PartDesignTestChamfer")
        # print ("omit closing document for debugging")



class TestChamferGroups(unittest.TestCase):
    """Edge groups of a chamfer's own values (docs/OnViewValueEditing.md 6.5):
    an id per customised edge, a change to the sizes or the angle of one
    member mirrored to the others while each keeps its own flip, ids saved
    and restored, an older file giving each edge a group of its own. And the
    Python form of the property, whose angle read back as a boolean and whose
    setter refused the four and five items its own message names."""

    def setUp(self):
        self.Doc = FreeCAD.newDocument("PartDesignTestChamferGroups")
        self.Body = self.Doc.addObject('PartDesign::Body', 'Body')
        self.Box = self.Body.newObject('PartDesign::AdditiveBox', 'Box')
        self.Box.Length = self.Box.Width = self.Box.Height = 10
        self.Chamfer = self.Body.newObject('PartDesign::Chamfer', 'Chamfer')
        self.Chamfer.Base = (self.Box, ['Edge1', 'Edge2', 'Edge3'])
        self.Chamfer.Size = 1
        self.Doc.recompute()

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            if name.startswith("PartDesignTestChamferGroups"):
                FreeCAD.closeDocument(name)

    def group(self, edge, obj=None):
        return (obj or self.Chamfer).evalExpression('ChamferInfo.%s.Group' % edge)

    def info(self, edge, obj=None):
        size, size2, angle, flip = (obj or self.Chamfer).evalExpression('ChamferInfo.%s' % edge)
        return (round(float(size), 6), round(float(size2), 6), round(float(angle), 6), bool(flip))

    def testOwnGroupEach(self):
        # each edge leaving the defaults gets a group of its own
        self.Chamfer.ChamferInfo = [('Edge1', 2.0), ('Edge2', 1.5)]
        self.assertEqual((self.group('Edge1'), self.group('Edge2')), (1, 2))

    def testJoinTakesValuesNotFlip(self):
        self.Chamfer.ChamferInfo = [('Edge1', 2.0, 1.0, 0.0, False),
                                    ('Edge2', 1.5, 0.0, 0.0, True)]
        self.Chamfer.setExpression('.ChamferInfo.Edge2.Group', '1')
        self.Doc.recompute()
        self.assertEqual(self.group('Edge2'), 1)
        # the group's sizes, its own flip
        self.assertEqual(self.info('Edge2'), (2.0, 1.0, 0.0, True))
        # a change to one member, an expression's too, reaches the other
        self.Chamfer.setExpression('.ChamferInfo.Edge1.Size', '0.5 mm')
        self.Doc.recompute()
        self.assertEqual(self.info('Edge2'), (0.5, 1.0, 0.0, True))
        self.assertTrue(self.Chamfer.isValid())

    def testAngleMirroredFlipNot(self):
        self.Chamfer.ChamferInfo = [('Edge1', 1.0, 0.0, 45.0, False, 1),
                                    ('Edge2', 1.0, 0.0, 45.0, False, 1)]
        self.Chamfer.setExpression('.ChamferInfo.Edge1.Angle', '30')
        self.Chamfer.setExpression('.ChamferInfo.Edge1.Flip', '1')
        self.Doc.recompute()
        self.assertEqual(self.info('Edge1'), (1.0, 0.0, 30.0, True))
        self.assertEqual(self.info('Edge2'), (1.0, 0.0, 30.0, False))
        self.assertTrue(self.Chamfer.isValid())

    def testDefaultLeavesGroup(self):
        self.Chamfer.ChamferInfo = [('Edge1', 2.0, 0.0, 0.0, False, 1),
                                    ('Edge2', 2.0, 0.0, 0.0, False, 1)]
        self.Chamfer.ChamferInfo = [('Edge1', 2.0)]
        self.assertEqual(self.group('Edge1'), 1)
        with self.assertRaises(Exception):
            self.group('Edge2')
        # the next to leave the defaults takes the lowest free id
        self.Chamfer.ChamferInfo = [('Edge1', 2.0), ('Edge3', 1.0)]
        self.assertEqual(self.group('Edge3'), 2)

    def testPythonForm(self):
        self.Chamfer.ChamferInfo = [('Edge1', 1.0, 0.0, 30.0, True, 4)]
        value = self.Chamfer.ChamferInfo
        self.assertEqual(len(value), 1)
        edge, size, size2, angle, flip, group = value[0]
        self.assertEqual((edge, size, size2, angle, flip, group),
                         ('Edge1', 1.0, 0.0, 30.0, True, 4))
        # what it gives, it takes back unchanged
        self.Chamfer.ChamferInfo = value
        self.assertEqual(self.Chamfer.ChamferInfo, value)

    def saveAndOpen(self, strip=False):
        import re
        import tempfile
        import zipfile
        path = os.path.join(_temp.mkdtemp(), 'groups.FCStd')
        self.Doc.saveAs(path)
        name = self.Doc.Name
        if strip:
            # as a build without groups wrote it; through ArchiveMembers: the
            # blob members may be zstd
            rewritten = path + '.tmp'
            with zipfile.ZipFile(rewritten, 'w', zipfile.ZIP_DEFLATED) as dst:
                for item, data in ArchiveMembers.members(path):
                    if item.filename == 'Document.xml':
                        data = re.sub(rb'" group="\d+"', b'"', data)
                    dst.writestr(item, data)
            ArchiveMembers.putBack(rewritten, path)
        FreeCAD.closeDocument(name)
        self.Doc = FreeCAD.openDocument(path)
        return self.Doc.getObject('Chamfer')

    def testSavedAndRestored(self):
        self.Chamfer.ChamferInfo = [('Edge1', 1.0, 2.0, 0.0, False, 3),
                                    ('Edge2', 1.0, 2.0, 0.0, True, 3),
                                    ('Edge3', 1.5, 0.0, 0.0, False, 5)]
        chamfer = self.saveAndOpen()
        self.assertEqual([self.group(e, chamfer) for e in ('Edge1', 'Edge2', 'Edge3')],
                         [3, 3, 5])
        self.assertEqual(self.info('Edge2', chamfer), (1.0, 2.0, 0.0, True))
        self.assertEqual(self.info('Edge3', chamfer), (1.5, 0.0, 0.0, False))

    def testOlderFileGroupsOfTheirOwn(self):
        self.Chamfer.ChamferInfo = [('Edge1', 2.0, 0.0, 0.0, False, 1),
                                    ('Edge2', 2.0, 0.0, 0.0, False, 1)]
        chamfer = self.saveAndOpen(strip=True)
        groups = [self.group(e, chamfer) for e in ('Edge1', 'Edge2')]
        self.assertEqual(len(set(groups)), 2, groups)
        self.assertEqual(self.info('Edge2', chamfer), (2.0, 0.0, 0.0, False))


class TestChamferRenamedFirstFace(unittest.TestCase):
    """realthunder/FreeCAD#580's file: a two-size chamfer (5 up the side of
    a pad, 2 on its base) whose first faces are on record by name
    (_FirstFaces), and a naming version (17) that renames those faces -- a
    face a fuse makes again as it was keeps its own name, '#1b;:M;FUS;:H6ee:7,F'
    is now '#1b;:H6ee,F'. The record is matched by the face's tag then, the
    chamfer is the file's, and the record is put at the faces' names now, so
    that the file, saved, carries it."""

    FIXTURE = os.path.join(os.path.dirname(__file__), 'Fixtures', 'Chamfer580_map-1-15-70200.FCStd')

    def setUp(self):
        self.docs = []

    def tearDown(self):
        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)

    def open(self, path):
        doc = FreeCAD.openDocument(path)
        self.docs.append(doc.Name)
        return doc

    def remake(self, doc):
        for obj in doc.Objects:
            obj.touch()
        doc.recompute()

    def assertTheFilesChamfers(self, doc):
        chamfer = doc.getObject('Chamfer')
        self.assertTrue(chamfer.isValid(), chamfer.getStatusString())
        self.assertAlmostEqual(chamfer.Shape.Volume, 476.2935, places=3)
        second = doc.getObject('Chamfer001')
        self.assertTrue(second.isValid(), second.getStatusString())
        self.assertAlmostEqual(second.Shape.Volume, 463.9305, places=3)
        body = doc.getObject('Body')
        self.assertTrue(body.Shape.isValid())
        self.assertEqual(len(body.Shape.Solids), 1)
        self.assertAlmostEqual(body.Shape.Volume, 1205.7309, places=3)

    def testTheFilesChamferIsMadeAgain(self):
        doc = self.open(self.FIXTURE)
        chamfer = doc.getObject('Chamfer')
        before = dict(chamfer._FirstFaces)
        self.assertEqual(len(before), 3)
        self.assertTrue(all(';:M;FUS;' in face for face in before.values()), before)
        self.remake(doc)
        self.assertTheFilesChamfers(doc)
        # healed: the same edges, each at its face's name now
        after = dict(chamfer._FirstFaces)
        self.assertEqual(sorted(after), sorted(before))
        pad = doc.getObject('Pad001').Shape
        current = set(pad.ElementMap)  # the mapped names it has now
        for edge, face in after.items():
            self.assertNotIn(';:M;FUS;', face)
            self.assertEqual(face.split(';')[0], before[edge].split(';')[0])
            self.assertIn(face, current, face)

    def testTheHealedRecordIsSavedAndHolds(self):
        doc = self.open(self.FIXTURE)
        self.remake(doc)
        healed = dict(doc.getObject('Chamfer')._FirstFaces)
        path = os.path.join(_temp.mkdtemp(), 'chamfer580.FCStd')
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.open(path)
        chamfer = doc.getObject('Chamfer')
        self.assertEqual(dict(chamfer._FirstFaces), healed)
        self.remake(doc)
        self.assertTheFilesChamfers(doc)
        self.assertEqual(dict(chamfer._FirstFaces), healed)
