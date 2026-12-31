# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the program keeps, compares or sends is not in the user's language.

Register 1472. The error of an object whose stored value is lost is compared with the reason, and
not written into the file then (register 1341). A worker process says that reason too, and speaks
English whatever the program does. So the reason stays as it is; what is only shown is translated.

A language is made up for it: every text of the App's, in double angle brackets.
"""

import ctypes
import glob
import os
import re
import sys
import unittest
import zipfile

import FreeCAD
import Part
from PySide import QtCore

from .LostFileReadersTest import LostFileReadersTest as _Base

SHAPE = "its stored shape is missing in the file"
WORKERS = "User parameter:BaseApp/Preferences/Workers"


class _MadeUp(QtCore.QTranslator):
    def translate(self, context, text, _comment=None, _n=-1):
        return "<<" + text + ">>" if context == "App" else ""

    def isEmpty(self):
        return False


class OtherLanguageTest(_Base):
    def setUp(self):
        super().setUp()
        self.app = QtCore.QCoreApplication.instance() or QtCore.QCoreApplication([])
        self.language = _MadeUp()
        self.assertTrue(QtCore.QCoreApplication.installTranslator(self.language))
        self.addCleanup(QtCore.QCoreApplication.removeTranslator, self.language)

    def assertKeptApart(self, doc, name):
        """Its loss is the object's error, and no other error of it is in the file saved"""
        self.assertEqual(doc.getObject(name).getStatusString(), name + ": " + SHAPE)
        path = self.path("saved.TStd")
        doc.saveCopy(path)
        with zipfile.ZipFile(path) as file:
            text = file.read("Document.xml").decode("utf-8")
        for entry in re.findall(r'<Object [^>]*name="%s"[^>]*>' % name, text):
            self.assertNotIn("Error=", entry)
            self.assertNotIn("Invalid=", entry)

    def testTheLanguageIsThere(self):
        said = QtCore.QCoreApplication.translate("App", "Not saved: %1")
        self.assertEqual(said, "<<Not saved: %1>>")

    def testALossIsNoErrorOfTheFile(self):
        doc, _had = self.opened(".TStd")
        self.assertKeptApart(doc, "Plain")
        doc.recompute()
        self.assertKeptApart(doc, "Plain")

    def testNorWhereAWorkerSaysIt(self):
        """It speaks English, the program does not"""
        group = FreeCAD.ParamGet(WORKERS)
        group.SetInt("Workers", 1)
        self.addCleanup(group.RemInt, "Workers")
        doc, _had = self.opened(".TStd")
        for name in ("Plain", "PlainCut", "Flipped"):
            doc.getObject(name).touch()
        pool = FreeCAD.workerPool(doc)
        self.assertTrue(pool.recompute(), pool.recomputeInfo()["Reason"])
        self.assertTrue(pool.waitRecompute(120), pool.recomputeInfo())
        info = pool.recomputeInfo()
        self.assertEqual((info["Applied"], info["Failed"]), (1, 0), info)
        self.assertEqual(doc.PlainCut.getStatusString(), "Plain: " + SHAPE)
        self.assertKeptApart(doc, "Plain")


    @unittest.skipUnless(sys.platform == "win32", "no file can be kept from us here")
    def testAShapeThatCannotBeReadNowSaysSo(self):
        """An object's error too, and in English; the save it stops says it to the user"""
        made = FreeCAD.newDocument("Folder")
        self.addCleanup(self.closed, made.Name)
        made.addObject("Part::Feature", "Plain").Shape = Part.makeBox(1, 2, 3)
        made.recompute()
        folder = self.path("folder")
        os.makedirs(folder)
        made.saveCopy(folder)
        # It would hand its own shape over
        FreeCAD.closeDocument(made.Name)
        # The shape's own; the index of the files says that it is there
        handles = self.held(glob.glob(os.path.join(folder, "blobs", "*.brp"))
                            + glob.glob(os.path.join(folder, "blobs", "*.bin")))
        doc = FreeCAD.openDocument(folder)
        self.addCleanup(self.closed, doc.Name)
        try:
            said = str(doc.Plain.Shape.Volume)
        except Exception as error:
            said = str(error)
        said += " | " + doc.Plain.getStatusString()
        self.assertIn("cannot be read now: another program may have it open", said)
        self.assertNotIn("<<", said)
        # Into its own folder it needs no reading, elsewhere it does
        with self.assertRaises(Exception) as ctx:
            doc.saveCopy(self.path("elsewhere.TStd"))
        text = str(ctx.exception)
        self.assertIn("<<Not saved: ", text)
        self.assertNotRegex(text, "<<[^>]*<<", "one text made of two")
        for handle in handles:
            ctypes.windll.kernel32.CloseHandle(ctypes.c_void_p(handle))
        del handles[:]
        self.assertAlmostEqual(doc.Plain.Shape.Volume, 6)

    def closed(self, name):
        if name in FreeCAD.listDocuments():
            FreeCAD.closeDocument(name)

    def held(self, paths):
        """Opened with nothing shared: nobody else reads them"""
        kernel = ctypes.windll.kernel32
        kernel.CreateFileW.restype = ctypes.c_void_p
        handles = []
        for path in paths:
            read = ctypes.c_uint(0x80000000)
            handles.append(kernel.CreateFileW(path, read, 0, None, 3, 0x80, None))
        self.assertTrue(handles)
        self.assertNotIn(ctypes.c_void_p(-1).value, handles)
        self.addCleanup(lambda: [kernel.CloseHandle(ctypes.c_void_p(h)) for h in handles])
        return handles


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in OtherLanguageTest.__dict__:
        setattr(OtherLanguageTest, _name, None)
del _Base
