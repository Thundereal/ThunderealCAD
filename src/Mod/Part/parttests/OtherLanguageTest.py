# SPDX-License-Identifier: LGPL-2.1-or-later
"""What the program keeps, compares or sends is not in the user's language.

Register 1472. The error of an object whose stored value is lost is compared with the reason, and
not written into the file then (register 1341). A worker process says that reason too, and speaks
English whatever the program does. So the reason stays as it is; what is only shown is translated.

A language is made up for it: every text of the App's, in double angle brackets.
"""

import re
import zipfile

import FreeCAD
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


# The cases of the class it is made from run there
for _name in [n for n in dir(_Base) if n.startswith("test")]:
    if _name not in OtherLanguageTest.__dict__:
        setattr(OtherLanguageTest, _name, None)
del _Base
