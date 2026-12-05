#!/usr/bin/env python
# -*- coding: utf-8 -*-

# test to check color per face when after restore

import FreeCAD as App
import Part
import os
import tempfile
import unittest
from pivy import coin

from TempFolders import TempFolders

# What the tests save goes into folders of this module's own, removed after
# its tests (the temp census, 2026-11-28; Mod/Test/TempFolders.py)
_temp = TempFolders("fc-parttest-")
tearDownModule = _temp.remove

class ColorPerFaceTest(unittest.TestCase):
    def setUp(self):
        TempPath = _temp.folder()
        self.fileName = TempPath + os.sep + "ColorPerFaceTest.FCStd"
        self.doc = App.newDocument()

    def tearDown(self):
        App.closeDocument(self.doc.Name)

    def faceMaterial(self, obj):
        """The material of the faces, once the view has it.

        Two things read here are this fork's, not upstream's. A restored
        document's visuals are built after the load, by the event loop
        (52db9d9350, docs/DocumentLoad.md): until FreeCADGui says it is no
        longer building them, the faces' material holds the one colour it
        was made with. And the faces' material is the one under the faces'
        root (FlatRoot), not the third one found: the third was the faces'
        in upstream's scene, and is the points' here. Either way the test
        read "1 != 6" while the box drew its six colours (g1pro,
        2026-12-06)."""
        import FreeCADGui
        from PySide import QtCore, QtWidgets

        deadline = QtCore.QDeadlineTimer(30000)
        while FreeCADGui.isBuildingVisuals() and not deadline.hasExpired():
            QtWidgets.QApplication.processEvents(QtCore.QEventLoop.AllEvents, 50)
        self.assertFalse(FreeCADGui.isBuildingVisuals(), "the visuals not built in 30 s")
        QtWidgets.QApplication.processEvents()
        sa = coin.SoSearchAction()
        sa.setType(coin.SoMaterial.getClassTypeId())
        sa.setInterest(coin.SoSearchAction.ALL)
        sa.apply(obj.ViewObject.RootNode)
        paths = sa.getPaths()
        for i in range(paths.getLength()):
            path = paths.get(i)
            for j in range(path.getLength()):
                if path.getNode(j).getName().getString() == "FlatRoot":
                    return path.getTail()
        self.fail("no material under FlatRoot in %s's scene" % obj.Name)

    def testBox(self):
        box = self.doc.addObject("Part::Box","Box")
        self.doc.recompute()

        box.ViewObject.DiffuseColor = [(1.,0.,0.,0.),
                                       (1.,0.,0.,0.),
                                       (1.,0.,0.,0.),
                                       (1.,0.,0.,0.),
                                       (1.,1.,0.,0.),
                                       (1.,1.,0.,0.)]

        box.Visibility = False
        self.doc.recompute()

        self.doc.saveAs(self.fileName)
        App.closeDocument(self.doc.Name)

        self.doc = App.openDocument(self.fileName)
        box = self.doc.Box
        box.Visibility = True
        self.assertEqual(len(box.ViewObject.DiffuseColor), 6)

        mat = self.faceMaterial(box)
        self.assertEqual(mat.diffuseColor.getNum(), 6)

    def testBoxAndLink(self):
        box = self.doc.addObject("Part::Box","Box")
        self.doc.recompute()

        box.ViewObject.DiffuseColor = [(1.,0.,0.,0.),
                                       (1.,0.,0.,0.),
                                       (1.,0.,0.,0.),
                                       (1.,0.,0.,0.),
                                       (1.,1.,0.,0.),
                                       (1.,1.,0.,0.)]

        link = self.doc.addObject('App::Link','Link')
        link.setLink(box)
        box.Visibility = False
        self.doc.recompute()

        self.doc.saveAs(self.fileName)
        App.closeDocument(self.doc.Name)

        self.doc = App.openDocument(self.fileName)
        box = self.doc.Box
        box.Visibility = True
        self.assertEqual(len(box.ViewObject.DiffuseColor), 6)

        mat = self.faceMaterial(box)
        self.assertEqual(mat.diffuseColor.getNum(), 6)
