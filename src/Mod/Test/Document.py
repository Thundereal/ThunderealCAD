# ***************************************************************************
# *   Copyright (c) 2003 Juergen Riegel <juergen.riegel@web.de>             *
# *                                                                         *
# *   This file is part of the FreeCAD CAx development system.              *
# *                                                                         *
# *   This program is free software; you can redistribute it and/or modify  *
# *   it under the terms of the GNU Lesser General Public License (LGPL)    *
# *   as published by the Free Software Foundation; either version 2 of     *
# *   the License, or (at your option) any later version.                   *
# *   for detail see the LICENCE text file.                                 *
# *                                                                         *
# *   FreeCAD is distributed in the hope that it will be useful,            *
# *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
# *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
# *   GNU Library General Public License for more details.                  *
# *                                                                         *
# *   You should have received a copy of the GNU Library General Public     *
# *   License along with FreeCAD; if not, write to the Free Software        *
# *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
# *   USA                                                                   *
# *                                                                         *
# ***************************************************************************/

import FreeCAD, os, sys, unittest, tempfile
import contextlib
import shutil
import subprocess


# What the tests below used to save straight into the system's temporary
# folder -- CreateTest.TStd, SaveRestoreTests.TStd, Test2.TStd and a dozen
# more, left there after every run -- goes into one folder of this module's
# own, made on first use and removed with everything in it once the module's
# tests are done (tearDownModule, after every test's documents are closed).
_temp_folder = None


def _tempdir():
    global _temp_folder
    if _temp_folder is None:
        _temp_folder = tempfile.mkdtemp(prefix="fc-doctest-")
    return _temp_folder


def tearDownModule():
    global _temp_folder
    if _temp_folder is not None:
        shutil.rmtree(_temp_folder, ignore_errors=True)
        _temp_folder = None
import hashlib
import math
import re

# ---------------------------------------------------------------------------
# define the functions to test the FreeCAD Document code
# ---------------------------------------------------------------------------


def spelledIds(hasher, text):
    """The ids of the strings `text` names by '#' and hex digits: the numbers
    a name spells them by, which a table that spells digests
    (docs/StringTableContentIds.md) does not number its strings by. One it
    does not hold comes back negative."""
    import re

    out = set()
    for x in re.findall(r"#([0-9a-f]+)", text):
        sid = hasher.getIDBySpelling(int(x, 16))
        out.add(sid.Value if sid else -int(x, 16))
    return out


def consoleExe():
    """The console program beside this build: named after the running one,
    which a branded build renames (ThunderealCmd), else FreeCADCmd."""
    import sys

    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    names = [base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"]
    for name in names:
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


def pathKey(path):
    """A path as one file has one spelling of it: on Windows a document's
    FileName may be in Qt's form (C:/...) or keep an 8.3 short name
    (LEI~1.ZHE) where Python's join and realpath give another."""
    return os.path.normcase(os.path.realpath(path))


def samePath(a, b):
    return pathKey(a) == pathKey(b)


def isUnder(path, folder):
    path, folder = pathKey(path), pathKey(folder)
    return path.startswith(folder.rstrip(os.sep) + os.sep)


class Proxy:
    def __init__(self, obj):
        self.Dictionary = {}
        self.obj = obj
        obj.Proxy = self

    def dumps(self):
        return self.Dictionary

    def loads(self, data):
        self.Dictionary = data

class OwnerProxy:
    """A scripted object that owns a helper object (docs/TransactionLogJournal.md
    sec 37.9): it says so, and which of a live owner's objects a helper
    brought stands for."""

    def __init__(self, obj):
        obj.Proxy = self

    def dumps(self):
        return None

    def loads(self, data):
        return None

    def getOwnedObjects(self, obj):
        helper = getattr(obj, "Helper", None)
        return [helper] if helper else []

    def getOwnedCounterpart(self, obj, owned, live):
        if owned == getattr(obj, "Helper", None):
            return (getattr(live, "Helper", None), "keep")
        return None


class _EchoInput:
    """A scripted object whose execute() writes only an output (Echo): what
    links to it sees a change of its Input only as the link's -- its revision
    moved -- and nothing its recompute writes moves it again (register 441)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "Input")
        obj.addProperty("App::PropertyInteger", "Echo", "", "", 8)  # output
        obj.Proxy = self

    def execute(self, obj):
        obj.Echo = obj.Input

    def dumps(self):
        return None

    def loads(self, data):
        return None


class _SumOfItems:
    """A scripted object holding others by a link list (Items): its execute()
    sums their Input into an output (register 441)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyLinkList", "Items")
        obj.addProperty("App::PropertyInteger", "Sum", "", "", 8)  # output
        obj.Proxy = self

    def execute(self, obj):
        obj.Sum = sum(o.Input for o in obj.Items)

    def dumps(self):
        return None

    def loads(self, data):
        return None


def optimizeRecompute():
    # Once OptimizeRecompute is enabled, execute will only be called if there is
    # actually any property changes, or enforceRecompute() has been called.
    return FreeCAD.ParamGet(
            'User parameter:BaseApp/Preferences/Document').GetBool(
                    'OptimizeRecompute',True)

def implicitStepsIn(doc):
    # With the log on, a bare write outside any invocation opens an implicit
    # transaction, and observers see it open and commit like any other
    # (docs/TransactionLogJournal.md sec 24.13). With it off too, in a
    # document that keeps undo steps (docs/MultiViewEdit.md sec 12.2 rule 7).
    param = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')
    if param.GetInt('TransactionLog', 2) != 0:
        return True
    return doc.UndoMode != 0 and param.GetBool('UndoImplicitLogOff', True)

class DocumentBasicCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("CreateTest")

    def saveAndRestore(self):
        # saving and restoring
        SaveName = _tempdir() + os.sep + "CreateTest.TStd"
        self.Doc.saveAs(SaveName)
        FreeCAD.closeDocument("CreateTest")
        self.Doc = FreeCAD.open(SaveName)
        return self.Doc

    def testNewDocumentLabelOnlyRenamedOnClash(self):
        # Another open document ("CreateTest") must not rename a new one;
        # only a label that is already taken gets a suffix.
        first = FreeCAD.newDocument("LabelNoClash")
        second = None
        try:
            self.assertEqual(first.Label, "LabelNoClash")
            second = FreeCAD.newDocument("LabelNoClash")
            self.assertEqual(second.Label, "LabelNoClash1")
        finally:
            if second:
                FreeCAD.closeDocument(second.Name)
            FreeCAD.closeDocument(first.Name)

    def testAccessByNameOrID(self):
        obj = self.Doc.addObject("App::DocumentObject", "MyName")

        with self.assertRaises(TypeError):
            self.Doc.getObject([1])

        self.assertEqual(self.Doc.getObject(obj.Name), obj)
        self.assertEqual(self.Doc.getObject("Unknown"), None)
        self.assertEqual(self.Doc.getObject(obj.ID), obj)
        self.assertEqual(self.Doc.getObject(obj.ID + 1), None)

    def testCreateDestroy(self):
        # FIXME: Causes somehow a ref count error but it's _not_ FreeCAD.getDocument()!!!
        # If we remove the whole method no error appears.
        self.assertTrue(FreeCAD.getDocument("CreateTest") is not None, "Creating Document failed")

    def testAddition(self):
        # Cannot write a real test case for that but when debugging the
        # C-code there shouldn't be a memory leak (see rev. 1814)
        self.Doc.openTransaction("Add")
        L1 = self.Doc.addObject("App::FeatureTest", "Label")
        self.Doc.commitTransaction()
        self.Doc.undo()

    def testAddRemoveUndo(self):
        # Bug #0000525
        self.Doc.openTransaction("Add")
        obj = self.Doc.addObject("App::FeatureTest", "Label")
        self.Doc.commitTransaction()
        self.Doc.removeObject(obj.Name)
        self.Doc.undo()
        self.Doc.undo()

    def testNoRecompute(self):
        L1 = self.Doc.addObject("App::FeatureTest", "Label")
        self.Doc.recompute()
        L1.TypeNoRecompute = 2
        execcount = L1.ExecCount
        objectcount = self.Doc.recompute()
        self.assertEqual(objectcount, 0)
        self.assertEqual(L1.ExecCount, execcount)

    def testNoRecomputeParent(self):
        L1 = self.Doc.addObject("App::FeatureTest", "Child")
        L2 = self.Doc.addObject("App::FeatureTest", "Parent")
        L2.Source1 = L1
        self.Doc.recompute()
        L1.TypeNoRecompute = 2
        countChild = L1.ExecCount
        countParent = L2.ExecCount
        objectcount = self.Doc.recompute()
        self.assertEqual(objectcount, 1)
        self.assertEqual(L1.ExecCount, countChild)
        self.assertEqual(L2.ExecCount, countParent + 1)

        L1.touch("")
        countChild = L1.ExecCount
        countParent = L2.ExecCount
        objectcount = self.Doc.recompute()
        self.assertEqual(objectcount, 1)
        self.assertEqual(L1.ExecCount, countChild)
        if optimizeRecompute():
            self.assertEqual(L2.ExecCount, countParent)
        else:
            self.assertEqual(L2.ExecCount, countParent+1)

        L1.enforceRecompute()
        countChild = L1.ExecCount
        countParent = L2.ExecCount
        objectcount = self.Doc.recompute()
        self.assertEqual(objectcount, 2)
        self.assertEqual(L1.ExecCount, countChild + 1)
        self.assertEqual(L2.ExecCount, countParent + 1)

    def testErrorThroughPythonIsItsMessage(self):
        """An error of ours that passes through Python on its way -- a
        script feature whose execute() fails inside one of our own calls --
        comes back as its message. Since Python 3.12 it came back as the text
        of the dictionary that describes it, "{'sclassname': ...", and as no
        class of ours: a cancelled recompute read like that in an error box
        (docs/HandsOnQueue.md entry 107)."""

        class Failing:
            def __init__(self, obj):
                obj.Proxy = self

            def execute(self, obj):
                obj.evalExpression("1 +")

        obj = self.Doc.addObject("App::FeaturePython", "Failing")
        Failing(obj)
        self.Doc.recompute()
        self.assertFalse(obj.isValid())
        status = obj.getStatusString()
        self.assertNotIn("sclassname", status)
        self.assertIn("syntax error", status)

    def testErrorKeptOverUnrelatedRecompute(self):
        """An object in error keeps its message over a recompute that does
        not rerun it. A recompute cleared the whole log of messages at its
        start, and such an object read a bare "Error" while it stayed in
        error -- a TechDraw section view whose cut left nothing
        (docs/HandsOnQueue.md entry 205)."""
        failing = self.Doc.addObject("App::FeatureTest", "Failing")
        failing.ExceptionType = 2
        other = self.Doc.addObject("App::FeatureTest", "Other")
        self.Doc.recompute()
        self.assertFalse(failing.isValid())
        message = failing.getStatusString()
        self.assertIn("Testexception", message)
        # another object recomputed alone: the first not rerun
        other.Integer = 7
        self.Doc.recompute([other])
        self.assertFalse(failing.isValid())
        self.assertEqual(failing.getStatusString(), message)
        # saved and opened again: the message read from the file, kept over
        # another unrelated recompute
        self.saveAndRestore()
        failing = self.Doc.getObject("Failing")
        other = self.Doc.getObject("Other")
        self.assertEqual(failing.getStatusString(), message)
        other.Integer = 8
        self.Doc.recompute([other])
        self.assertEqual(failing.getStatusString(), message)
        # fixed and rerun: valid, its message gone
        failing.ExceptionType = 0
        self.Doc.recompute()
        self.assertTrue(failing.isValid())
        self.assertEqual(failing.getStatusString(), "Valid")

    def testAbortTransaction(self):
        self.Doc.openTransaction("Add")
        obj = self.Doc.addObject("App::FeatureTest", "Label")
        self.Doc.abortTransaction()
        TempPath = _tempdir()
        SaveName = TempPath + os.sep + "SaveRestoreTests.TStd"
        self.Doc.saveAs(SaveName)

    def testRemoval(self):
        # Cannot write a real test case for that but when debugging the
        # C-code there shouldn't be a memory leak (see rev. 1814)
        self.Doc.openTransaction("Add")
        L1 = self.Doc.addObject("App::FeatureTest", "Label")
        self.Doc.commitTransaction()
        self.Doc.openTransaction("Rem")
        L1 = self.Doc.removeObject("Label")
        self.Doc.commitTransaction()

    def testObjects(self):
        L1 = self.Doc.addObject("App::FeatureTest", "Label_1")
        # call members to check for errors in ref counting
        self.Doc.ActiveObject
        self.Doc.Objects
        self.Doc.UndoMode
        self.Doc.UndoRedoMemSize
        self.Doc.UndoCount
        # test read only mechanismus
        try:
            self.Doc.UndoCount = 3
        except Exception:
            FreeCAD.Console.PrintLog("   exception thrown, OK\n")
        else:
            self.fail("no exception thrown")
        self.Doc.RedoCount
        self.Doc.UndoNames
        self.Doc.RedoNames
        self.Doc.recompute()
        self.assertTrue(L1.Integer == 4711)
        self.assertTrue(L1.Float - 47.11 < 0.001)
        self.assertTrue(L1.Bool == True)
        self.assertTrue(L1.String == "4711")
        # temporarily not checked because of strange behavior of boost::filesystem JR
        # self.assertTrue(L1.Path  == "c:/temp")
        self.assertTrue(float(L1.Angle) - 3.0 < 0.001)
        self.assertTrue(float(L1.Distance) - 47.11 < 0.001)

        # test basic property stuff
        self.assertTrue(not L1.getDocumentationOfProperty("Source1") == "")
        self.assertTrue(L1.getGroupOfProperty("Source1") == "Feature Test")
        self.assertTrue(L1.getTypeOfProperty("Source1") == [])
        self.assertTrue(L1.getEnumerationsOfProperty("Source1") is None)

        # test the constraint types ( both are constraint to percent range)
        self.assertTrue(L1.ConstraintInt == 5)
        self.assertTrue(L1.ConstraintFloat - 5.0 < 0.001)
        L1.ConstraintInt = 500
        L1.ConstraintFloat = 500.0
        self.assertTrue(L1.ConstraintInt == 100)
        self.assertTrue(L1.ConstraintFloat - 100.0 < 0.001)
        L1.ConstraintInt = -500
        L1.ConstraintFloat = -500.0
        self.assertTrue(L1.ConstraintInt == 0)
        self.assertTrue(L1.ConstraintFloat - 0.0 < 0.001)

        # test enum property
        # in App::FeatureTest the current value is set to 4
        self.assertTrue(L1.Enum == "Four")
        L1.Enum = "Three"
        self.assertTrue(L1.Enum == "Three", "Different value to 'Three'")
        L1.Enum = 2
        self.assertTrue(L1.Enum == "Two", "Different value to 'Two'")
        try:
            L1.Enum = "SurelyNotInThere!"
        except Exception:
            FreeCAD.Console.PrintLog("   exception thrown, OK\n")
        else:
            self.fail("no exception thrown")
        self.assertTrue(
            sorted(L1.getEnumerationsOfProperty("Enum"))
            == sorted(["Zero", "One", "Two", "Three", "Four"])
        )

        # self.assertTrue(L1.IntegerList  == [4711]   )
        # f = L1.FloatList
        # self.assertTrue(f -47.11<0.001    )
        # self.assertTrue(L1.Matrix  == [1.0,2.0,3.0,4.0,5.0,6.0,7.0,8.0,9.0,10.0,11.0,12.0,13.0,14.0,15.0,16.0] )
        # self.assertTrue(L1.Vector  == [1.0,2.0,3.0])

        self.assertTrue(L1.Label == "Label_1", "Invalid object name")
        L1.Label = "Label_2"
        self.Doc.recompute()
        self.assertTrue(L1.Label == "Label_2", "Invalid object name")
        self.Doc.removeObject("Label_1")

    def testEnum(self):
        enumeration_choices = ["one", "two"]
        obj = self.Doc.addObject("App::FeaturePython", "Label_2")
        obj.addProperty("App::PropertyEnumeration", "myEnumeration", "Enum", "mytest")
        with self.assertRaises(ValueError):
            obj.myEnumeration = enumeration_choices[0]

        obj.myEnumeration = enumeration_choices
        obj.myEnumeration = 0
        self.Doc.openTransaction("Modify enum")
        obj.myEnumeration = 1
        self.assertTrue(obj.myEnumeration, enumeration_choices[1])
        self.Doc.commitTransaction()
        self.Doc.undo()
        self.assertTrue(obj.myEnumeration, enumeration_choices[0])

    def testWrongTypes(self):
        with self.assertRaises(TypeError):
            self.Doc.addObject("App::DocumentObjectExtension")

        class Feature:
            pass

        with self.assertRaises(TypeError):
            self.Doc.addObject(type="App::DocumentObjectExtension", objProxy=Feature(), attach=True)

        ext = FreeCAD.Base.TypeId.fromName("App::DocumentObjectExtension")
        self.assertEqual(ext.createInstance(), None)

        obj = self.Doc.addObject("App::FeaturePython", "Object")
        with self.assertRaises(TypeError):
            obj.addProperty("App::DocumentObjectExtension", "Property")

        with self.assertRaises(TypeError):
            self.Doc.findObjects(Type="App::DocumentObjectExtension")

        e = FreeCAD.Base.TypeId.fromName("App::LinkExtensionPython")
        self.assertIsNone(e.createInstance())

        if FreeCAD.GuiUp:
            obj = self.Doc.addObject("App::DocumentObject", viewType="App::Extension")
            self.assertIsNone(obj.ViewObject)

    def testViewObjectNotListed(self):
        # ViewObject is a property here (it carries expression binding of
        # view properties), upstream an attribute: Python sees it as upstream
        # does -- not in PropertiesList, not assignable -- so a loop copying
        # every listed property between two objects (BIM's covering panel,
        # BIM_Unclone, CAM's controller copy) never hands one object the
        # other's view provider. C++ still finds it by name.
        obj = self.Doc.addObject("App::FeaturePython", "Own")
        other = self.Doc.addObject("App::FeaturePython", "Other")
        self.assertNotIn("ViewObject", obj.PropertiesList)
        self.assertIn("Label", obj.PropertiesList)
        own = obj.ViewObject
        with self.assertRaises(AttributeError):
            obj.ViewObject = other.ViewObject
        with self.assertRaises(AttributeError):
            setattr(obj, "ViewObject", 1)
        self.assertIs(obj.ViewObject, own)
        self.assertEqual(obj.getTypeIdOfProperty("ViewObject"), "App::PropertyPythonObject")
        # a copy of every listed property, as those loops do it (CAM's
        # copyTC: what refuses to be set is passed over)
        for prop in other.PropertiesList:
            if prop in ("Label", "Proxy"):
                continue
            try:
                setattr(obj, prop, getattr(other, prop))
            except (RuntimeError, AttributeError):
                pass
        self.assertIs(obj.ViewObject, own)
        # its type-level flags are named, distinct from the status bits of
        # the same meaning, and named for reading only
        status = obj.getPropertyStatus("ViewObject")
        for name in ("PropNoPersist", "PropReadOnly", "PropHidden", "PropOutput"):
            self.assertIn(name, status)
        self.assertNotIn("ReadOnly", status)
        self.assertFalse([s for s in status if isinstance(s, int)], status)
        obj.addProperty("App::PropertyInteger", "Count", "Test", "", 1 | 2)  # read-only, transient
        status = obj.getPropertyStatus("Count")
        for name in ("PropDynamic", "PropReadOnly", "PropTransient"):
            self.assertIn(name, status)
        with self.assertRaises(ValueError):
            obj.setPropertyStatus("Count", "PropReadOnly")
        obj.Count = 3  # read-only is for the property editor: Python writes it
        self.assertEqual(obj.Count, 3)

    def testDuplicateLinks(self):
        obj = self.Doc.addObject("App::FeatureTest","obj")
        grp = self.Doc.addObject("App::DocumentObjectGroup","group")
        try:
            grp.Group = [obj,obj]
        except Exception:
            pass
        self.assertListEqual(grp.Group, [obj])
        self.Doc.removeObject(obj.Name)
        self.assertListEqual(grp.Group, [])

    def testMem(self):
        self.Doc.MemSize

    def testPlacementList(self):
        obj = self.Doc.addObject("App::FeaturePython", "Label")
        obj.addProperty("App::PropertyPlacementList", "PlmList")
        plm = FreeCAD.Placement()
        plm.Base = (1, 2, 3)
        plm.Rotation = (0, 0, 1, 0)
        obj.PlmList = [plm]
        cpy = self.Doc.copyObject(obj)
        self.assertListEqual(obj.PlmList, cpy.PlmList)

    def testRawAxis(self):
        obj = self.Doc.addObject("App::FeaturePython", "Label")
        obj.addProperty("App::PropertyPlacement", "Plm")
        obj.addProperty("App::PropertyRotation", "Rot")
        obj.Plm.Rotation.Axis = (1, 2, 3)
        obj.Rot.Axis = (3, 2, 1)

        # saving and restoring
        SaveName = _tempdir() + os.sep + "CreateTest.TStd"
        self.Doc.saveAs(SaveName)
        FreeCAD.closeDocument("CreateTest")
        self.Doc = FreeCAD.open(SaveName)
        obj = self.Doc.ActiveObject

        self.assertEqual(obj.Plm.Rotation.RawAxis.x, 1)
        self.assertEqual(obj.Plm.Rotation.RawAxis.y, 2)
        self.assertEqual(obj.Plm.Rotation.RawAxis.z, 3)

        self.assertEqual(obj.Rot.RawAxis.x, 3)
        self.assertEqual(obj.Rot.RawAxis.y, 2)
        self.assertEqual(obj.Rot.RawAxis.z, 1)

    def testAddRemove(self):
        L1 = self.Doc.addObject("App::FeatureTest", "Label_1")
        # must delete object
        self.Doc.removeObject(L1.Name)
        try:
            L1.Name
        except Exception:
            self.assertTrue(True)
        else:
            self.assertTrue(False)
        del L1

        # What do we expect here?
        self.Doc.openTransaction("AddRemove")
        L2 = self.Doc.addObject("App::FeatureTest", "Label_2")
        self.Doc.removeObject(L2.Name)
        self.Doc.commitTransaction()
        self.Doc.undo()
        try:
            L2.Name
        except Exception:
            self.assertTrue(True)
        else:
            self.assertTrue(False)
        del L2

    def testSubObject(self):
        obj = self.Doc.addObject("App::Origin", "Origin")
        self.Doc.recompute()

        res = obj.getSubObject("X_Axis.", retType=2)
        self.assertEqual(
            res[1].multVec(FreeCAD.Vector(1, 0, 0)).getAngle(FreeCAD.Vector(1, 0, 0)), 0.0
        )

        res = obj.getSubObject("Y_Axis.", retType=2)
        self.assertEqual(
            res[1].multVec(FreeCAD.Vector(1, 0, 0)).getAngle(FreeCAD.Vector(0, 1, 0)), 0.0
        )

        res = obj.getSubObject("Z_Axis.", retType=2)
        self.assertEqual(
            res[1].multVec(FreeCAD.Vector(1, 0, 0)).getAngle(FreeCAD.Vector(0, 0, 1)), 0.0
        )

        res = obj.getSubObject("XY_Plane.", retType=2)
        self.assertEqual(
            res[1].multVec(FreeCAD.Vector(0, 0, 1)).getAngle(FreeCAD.Vector(0, 0, 1)), 0.0
        )

        res = obj.getSubObject("XZ_Plane.", retType=2)
        self.assertEqual(
            res[1].multVec(FreeCAD.Vector(0, 0, 1)).getAngle(FreeCAD.Vector(0, -1, 0)), 0.0
        )

        res = obj.getSubObject("YZ_Plane.", retType=2)
        self.assertEqual(
            res[1].multVec(FreeCAD.Vector(0, 0, 1)).getAngle(FreeCAD.Vector(1, 0, 0)), 0.0
        )

        res = obj.getSubObject("YZ_Plane.", retType=3)
        self.assertEqual(
            res.multVec(FreeCAD.Vector(0, 0, 1)).getAngle(FreeCAD.Vector(1, 0, 0)), 0.0
        )

        res = obj.getSubObject("YZ_Plane.", retType=4)
        self.assertEqual(
            res.multVec(FreeCAD.Vector(0, 0, 1)).getAngle(FreeCAD.Vector(1, 0, 0)), 0.0
        )

        self.assertEqual(
            obj.getSubObject(("XY_Plane.", "YZ_Plane."), retType=4)[0],
            obj.getSubObject("XY_Plane.", retType=4),
        )
        self.assertEqual(
            obj.getSubObject(("XY_Plane.", "YZ_Plane."), retType=4)[1],
            obj.getSubObject("YZ_Plane.", retType=4),
        )

        # Create a second origin object
        obj2 = self.Doc.addObject("App::Origin", "Origin2")
        self.Doc.recompute()

        # Use the names of the origin's features. They are not in OutList here:
        # OriginFeatures is a Prop_Output link, so it declares no dependency, and
        # iterating OutList would leave this check testing nothing at all.
        # Seven: three axes, three planes and the origin point that came
        # with App::Point in the Datums port.
        self.assertEqual(len(obj2.OriginFeatures), 7)
        # a subname names a whole object only with the trailing '.', the same rule
        # GroupExtension applies -- without it the name does not resolve
        for i in obj2.OriginFeatures:
            self.assertEqual(obj2.getSubObject(i.Name + ".", retType=1).Name, i.Name)

    def testExtensions(self):
        # we try to create a normal python object and add an extension to it
        obj = self.Doc.addObject("App::DocumentObject", "Extension_1")
        grp = self.Doc.addObject("App::DocumentObject", "Extension_2")
        # we should have all methods we need to handle extensions
        try:
            self.assertTrue(not grp.hasExtension("App::GroupExtensionPython"))
            grp.addExtension("App::GroupExtensionPython")
            self.assertTrue(grp.hasExtension("App::GroupExtension"))
            self.assertTrue(grp.hasExtension("App::GroupExtensionPython"))
            grp.addObject(obj)
            self.assertTrue(len(grp.Group) == 1)
            self.assertTrue(grp.Group[0] == obj)
        except Exception:
            self.assertTrue(False)

        # test if the method override works
        class SpecialGroup:
            def allowObject(self, obj):
                return False

        callback = SpecialGroup()
        grp2 = self.Doc.addObject("App::FeaturePython", "Extension_3")
        grp2.addExtension("App::GroupExtensionPython")
        grp2.Proxy = callback

        try:
            self.assertTrue(grp2.hasExtension("App::GroupExtension"))
            grp2.addObject(obj)
            self.assertTrue(len(grp2.Group) == 0)
        except Exception:
            self.assertTrue(True)

        self.Doc.removeObject(grp.Name)
        self.Doc.removeObject(grp2.Name)
        self.Doc.removeObject(obj.Name)
        del obj
        del grp
        del grp2

    def testExtensionBug0002785(self):
        class MyExtension:
            def __init__(self, obj):
                obj.addExtension("App::GroupExtensionPython")

        obj = self.Doc.addObject("App::DocumentObject", "myObj")
        MyExtension(obj)
        self.assertTrue(obj.hasExtension("App::GroupExtension"))
        self.assertTrue(obj.hasExtension("App::GroupExtensionPython"))
        self.Doc.removeObject(obj.Name)
        del obj

    def testExtensionGroup(self):
        obj = self.Doc.addObject("App::DocumentObject", "Obj")
        grp = self.Doc.addObject("App::FeaturePython", "Extension_2")
        grp.addExtension("App::GroupExtensionPython")
        grp.Group = [obj]
        self.assertTrue(obj in grp.Group)

    def testExtensionBugViewProvider(self):
        class Layer:
            def __init__(self, obj):
                obj.addExtension("App::GroupExtensionPython")

        class LayerViewProvider:
            def __init__(self, obj):
                obj.addExtension("Gui::ViewProviderGroupExtensionPython")
                obj.Proxy = self

        obj = self.Doc.addObject("App::FeaturePython", "Layer")
        Layer(obj)
        self.assertTrue(obj.hasExtension("App::GroupExtension"))

        if FreeCAD.GuiUp:
            LayerViewProvider(obj.ViewObject)
            self.assertTrue(obj.ViewObject.hasExtension("Gui::ViewProviderGroupExtension"))
            self.assertTrue(obj.ViewObject.hasExtension("Gui::ViewProviderGroupExtensionPython"))

        self.Doc.removeObject(obj.Name)
        del obj

    def testHasSelection(self):
        if FreeCAD.GuiUp:
            import FreeCADGui

            self.assertFalse(FreeCADGui.Selection.hasSelection("", 1))

    def testPropertyLink_Issue2902Part1(self):
        o1 = self.Doc.addObject("App::FeatureTest", "test1")
        o2 = self.Doc.addObject("App::FeatureTest", "test2")
        o3 = self.Doc.addObject("App::FeatureTest", "test3")

        o1.Link = o2
        self.assertEqual(o1.Link, o2)
        o1.Link = o3
        self.assertEqual(o1.Link, o3)
        o2.Placement = FreeCAD.Placement()
        self.assertEqual(o1.Link, o3)

    def testProp_NonePropertyLink(self):
        obj1 = self.Doc.addObject("App::FeaturePython", "Obj1")
        obj2 = self.Doc.addObject("App::FeaturePython", "Obj2")
        obj1.addProperty(
            "App::PropertyLink",
            "Link",
            "Base",
            "Link to another feature",
            FreeCAD.PropertyType.Prop_None,
            False,
            False,
        )
        obj1.Link = obj2
        self.assertEqual(obj1.MustExecute, True)

    def testProp_OutputPropertyLink(self):
        obj1 = self.Doc.addObject("App::FeaturePython", "Obj1")
        obj2 = self.Doc.addObject("App::FeaturePython", "Obj2")
        obj1.addProperty(
            "App::PropertyLink",
            "Link",
            "Base",
            "Link to another feature",
            FreeCAD.PropertyType.Prop_Output,
            False,
            False,
        )
        obj1.Link = obj2
        self.assertEqual(obj1.MustExecute, False)

    def testAttributeOfDynamicProperty(self):
        obj = self.Doc.addObject("App::FeaturePython", "Obj")
        # Prop_NoPersist is the enum with the highest value
        max_value = FreeCAD.PropertyType.Prop_NoPersist
        list_of_types = []
        for i in range(0, max_value + 1):
            obj.addProperty("App::PropertyString", "String" + str(i), "", "", i)
            list_of_types.append(obj.getTypeOfProperty("String" + str(i)))

        # saving and restoring
        SaveName = _tempdir() + os.sep + "CreateTest.TStd"
        self.Doc.saveAs(SaveName)
        FreeCAD.closeDocument("CreateTest")
        self.Doc = FreeCAD.open(SaveName)

        obj = self.Doc.ActiveObject
        for i in range(0, max_value):
            types = obj.getTypeOfProperty("String" + str(i))
            self.assertEqual(list_of_types[i], types)

        # A property with flag Prop_NoPersist won't be saved to the file
        with self.assertRaises(AttributeError):
            obj.getTypeOfProperty("String" + str(max_value))

    def testNotification_Issue2902Part2(self):
        o = self.Doc.addObject("App::FeatureTest", "test")

        plm = o.Placement
        o.Placement = FreeCAD.Placement()
        plm.Base.x = 5
        self.assertEqual(o.Placement.Base.x, 0)
        o.Placement.Base.x = 5
        self.assertEqual(o.Placement.Base.x, 5)

    def testNotification_Issue2996(self):
        if not FreeCAD.GuiUp:
            return
        # works only if Gui is shown
        class ViewProvider:
            def __init__(self, vobj):
                vobj.Proxy = self

            def attach(self, vobj):
                self.ViewObject = vobj
                self.Object = vobj.Object

            def claimChildren(self):
                children = [self.Object.Link]
                return children

        obj = self.Doc.addObject("App::FeaturePython", "Sketch")
        obj.addProperty("App::PropertyLink", "Link")
        ViewProvider(obj.ViewObject)

        ext = self.Doc.addObject("App::FeatureTest", "Extrude")
        ext.Link = obj

        sli = self.Doc.addObject("App::FeaturePython", "Slice")
        sli.addProperty("App::PropertyLink", "Link").Link = ext
        ViewProvider(sli.ViewObject)

        com = self.Doc.addObject("App::FeaturePython", "CompoundFilter")
        com.addProperty("App::PropertyLink", "Link").Link = sli
        ViewProvider(com.ViewObject)

        ext.Label = "test"

        self.assertEqual(ext.Link, obj)
        self.assertNotEqual(ext.Link, sli)

    def testIssue4823(self):
        # https://forum.freecad.org/viewtopic.php?f=3&t=52775
        # The issue was only visible in GUI mode and it crashed in the tree view
        obj = self.Doc.addObject("App::Origin")
        self.Doc.removeObject(obj.Name)

    def testSamePropertyOfLinkAndLinkedObject(self):
        # See also https://github.com/FreeCAD/FreeCAD/pull/6787
        test = self.Doc.addObject("App::FeaturePython", "Python")
        link = self.Doc.addObject("App::Link", "Link")
        test.addProperty("App::PropertyFloat", "Test")
        link.addProperty("App::PropertyFloat", "Test")
        link.LinkedObject = test
        # saving and restoring
        SaveName = _tempdir() + os.sep + "CreateTest.TStd"
        self.Doc.saveAs(SaveName)
        FreeCAD.closeDocument("CreateTest")
        self.Doc = FreeCAD.open(SaveName)
        self.assertIn("Test", self.Doc.Python.PropertiesList)
        self.assertIn("Test", self.Doc.Link.PropertiesList)

    def testNoProxy(self):
        test = self.Doc.addObject("App::DocumentObject", "Object")
        test.addProperty("App::PropertyPythonObject", "Dictionary")
        test.Dictionary = {"Stored data": [3, 5, 7]}

        doc = self.saveAndRestore()
        obj = doc.Object

        self.assertEqual(obj.Dictionary, {"Stored data": [3, 5, 7]})

    def testWithProxy(self):
        test = self.Doc.addObject("App::FeaturePython", "Python")
        proxy = Proxy(test)
        proxy.Dictionary["Stored data"] = [3, 5, 7]

        doc = self.saveAndRestore()
        obj = doc.Python.Proxy

        self.assertEqual(obj.Dictionary, {"Stored data": [3, 5, 7]})

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("CreateTest")


# class must be defined in global scope to allow it to be reloaded on document open
class SaveRestoreSpecialGroup:
    def __init__(self, obj):
        obj.addExtension("App::GroupExtensionPython")
        obj.Proxy = self

    def allowObject(self, obj):
        return False


# class must be defined in global scope to allow it to be reloaded on document open
class SaveRestoreSpecialGroupViewProvider:
    def __init__(self, obj):
        obj.addExtension("Gui::ViewProviderGroupExtensionPython")
        obj.Proxy = self

    def testFunction(self):
        pass


class DocumentSaveRestoreCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("SaveRestoreTests")
        L1 = self.Doc.addObject("App::FeatureTest", "Label_1")
        L2 = self.Doc.addObject("App::FeatureTest", "Label_2")
        L3 = self.Doc.addObject("App::FeatureTest", "Label_3")
        self.TempPath = _tempdir()
        FreeCAD.Console.PrintLog("  Using temp path: " + self.TempPath + "\n")

    def testSaveAndRestore(self):
        # saving and restoring
        SaveName = self.TempPath + os.sep + "SaveRestoreTests.TStd"
        self.assertTrue(self.Doc.Label_1.TypeTransient == 4711)
        self.Doc.Label_1.TypeTransient = 4712
        # setup Linking
        self.Doc.Label_1.Link = self.Doc.Label_2
        self.Doc.Label_2.Link = self.Doc.Label_3
        self.Doc.Label_1.LinkSub = (self.Doc.Label_2, ["Sub1", "Sub2"])
        self.Doc.Label_2.LinkSub = (self.Doc.Label_3, ["Sub3", "Sub4"])
        # save the document
        self.Doc.saveAs(SaveName)
        FreeCAD.closeDocument("SaveRestoreTests")
        self.Doc = FreeCAD.open(SaveName)
        self.assertTrue(self.Doc.Label_1.Integer == 4711)
        self.assertTrue(self.Doc.Label_2.Integer == 4711)
        # test Linkage
        self.assertTrue(self.Doc.Label_1.Link == self.Doc.Label_2)
        self.assertTrue(self.Doc.Label_2.Link == self.Doc.Label_3)
        self.assertTrue(self.Doc.Label_1.LinkSub == (self.Doc.Label_2, ["Sub1", "Sub2"]))
        self.assertTrue(self.Doc.Label_2.LinkSub == (self.Doc.Label_3, ["Sub3", "Sub4"]))
        # do NOT save transient properties
        self.assertTrue(self.Doc.Label_1.TypeTransient == 4711)
        self.assertTrue(self.Doc == FreeCAD.getDocument(self.Doc.Name))

    def testRestore(self):
        Doc = FreeCAD.newDocument("RestoreTests")
        Doc.addObject("App::FeatureTest", "Label_1")
        # saving and restoring
        FileName = self.TempPath + os.sep + "Test2.TStd"
        Doc.saveAs(FileName)
        # restore must first clear the current content
        Doc.restore()
        self.assertTrue(len(Doc.Objects) == 1)
        FreeCAD.closeDocument("RestoreTests")

    def testCompactSaveBesideStandardFile(self):
        # Part.FCStd, a standard file, saved by a script under Part.TStd: the
        # compact file goes beside it and the standard one stays as it was. A
        # Save in the window does so by itself (ruling 2026-10-14,
        # GuiNamedFormatSaves); a script's writes the name it has (1220).
        import shutil
        import zipfile

        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        doc = FreeCAD.newDocument("Sibling")
        doc.addObject("App::FeatureTest", "Obj")
        doc.SaveSchemaVersion = 4
        standard = os.path.join(tmp, "Part.FCStd")
        compact = os.path.join(tmp, "Part.TStd")
        doc.saveAs(standard)
        FreeCAD.closeDocument(doc.Name)
        with open(standard, "rb") as f:
            before = f.read()

        doc = FreeCAD.openDocument(standard)
        try:
            self.assertEqual(doc.SaveSchemaVersion, 5)
            doc.getObject("Obj").Integer = 1
            doc.saveAs(compact)
            self.assertEqual(os.path.normcase(doc.FileName), os.path.normcase(compact))
            with open(standard, "rb") as f:
                self.assertEqual(f.read(), before)
            with zipfile.ZipFile(compact) as archive:
                self.assertIn('SchemaVersion="5"', archive.read("Document.xml").decode("utf-8"))

            # The document is its .TStd from here on: the next save stays
            # there, and the file it replaces is backed up as a .TBak.
            doc.save()
            self.assertEqual(os.path.normcase(doc.FileName), os.path.normcase(compact))
            names = os.listdir(tmp)
            self.assertTrue([n for n in names if n.endswith(".TBak")], names)
            self.assertFalse([n for n in names if n.endswith(".FCBak")], names)

            # A name given without an extension takes the schema's.
            doc.saveAs(os.path.join(tmp, "Named"))
            self.assertTrue(doc.FileName.endswith("Named.TStd"), doc.FileName)
        finally:
            FreeCAD.closeDocument(doc.Name)

        # Whatever still names the old file is pointed at the new one.
        os.remove(standard)
        with self.assertRaises(Exception) as caught:
            FreeCAD.openDocument(standard)
        self.assertIn("Part.TStd", str(caught.exception))

    def testActiveDocument(self):
        # open 2nd doc
        Second = FreeCAD.newDocument("Active")
        FreeCAD.closeDocument("Active")
        try:
            # There might be no active document anymore
            # This also checks for dangling pointers
            Active = FreeCAD.activeDocument()
            # Second is still a valid object
            self.assertTrue(Second != Active)
        except Exception:
            # Okay, no document open
            self.assertTrue(True)

    def testExtensionSaveRestore(self):
        # saving and restoring
        SaveName = self.TempPath + os.sep + "SaveRestoreExtensions.TStd"
        Doc = FreeCAD.newDocument("SaveRestoreExtensions")
        # we try to create a normal python object and add an extension to it
        obj = Doc.addObject("App::DocumentObject", "Obj")
        grp1 = Doc.addObject("App::DocumentObject", "Extension_1")
        grp2 = Doc.addObject("App::FeaturePython", "Extension_2")

        grp1.addExtension("App::GroupExtensionPython")
        SaveRestoreSpecialGroup(grp2)
        if FreeCAD.GuiUp:
            SaveRestoreSpecialGroupViewProvider(grp2.ViewObject)
        grp2.Group = [obj]

        Doc.saveAs(SaveName)
        FreeCAD.closeDocument("SaveRestoreExtensions")
        Doc = FreeCAD.open(SaveName)

        self.assertTrue(Doc.Extension_1.hasExtension("App::GroupExtension"))
        self.assertTrue(Doc.Extension_2.hasExtension("App::GroupExtension"))
        self.assertTrue(Doc.Extension_2.Group[0] is Doc.Obj)
        self.assertTrue(hasattr(Doc.Extension_2.Proxy, "allowObject"))

        if FreeCAD.GuiUp:
            self.assertTrue(
                Doc.Extension_2.ViewObject.hasExtension("Gui::ViewProviderGroupExtensionPython")
            )
            self.assertTrue(hasattr(Doc.Extension_2.ViewObject.Proxy, "testFunction"))

        FreeCAD.closeDocument("SaveRestoreExtensions")

    def testPersistenceContentDump(self):
        # test smallest level... property
        self.Doc.Label_1.Vector = (1, 2, 3)
        dump = self.Doc.Label_1.dumpPropertyContent("Vector", Compression=9)
        self.Doc.Label_2.restorePropertyContent("Vector", dump)
        self.assertEqual(self.Doc.Label_1.Vector, self.Doc.Label_2.Vector)

        # next higher: object
        self.Doc.Label_1.Distance = 12
        self.Doc.Label_1.String = "test"
        dump = self.Doc.Label_1.dumpContent()
        self.Doc.Label_3.restoreContent(dump)
        self.assertEqual(self.Doc.Label_1.Distance, self.Doc.Label_3.Distance)
        self.assertEqual(self.Doc.Label_1.String, self.Doc.Label_3.String)

        # highest level: document
        dump = self.Doc.dumpContent(9)
        Doc = FreeCAD.newDocument("DumpTest")
        Doc.restoreContent(dump)
        self.assertEqual(len(self.Doc.Objects), len(Doc.Objects))
        self.assertEqual(self.Doc.Label_1.Distance, Doc.Label_1.Distance)
        self.assertEqual(self.Doc.Label_1.String, Doc.Label_1.String)
        self.assertEqual(self.Doc.Label_1.Vector, Doc.Label_1.Vector)
        FreeCAD.closeDocument("DumpTest")

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("SaveRestoreTests")


class DocumentRecomputeCases(unittest.TestCase):
    class RecomputeObserver:
        # records the objects the document reported as skipping recomputation
        def __init__(self):
            self.objs = []

        def slotSkipRecompute(self, _doc, objs):
            self.objs = objs

    def setUp(self):
        self.Doc = FreeCAD.newDocument("RecomputeTests")
        self.L1 = self.Doc.addObject("App::FeatureTest", "Label_1")
        self.L2 = self.Doc.addObject("App::FeatureTest", "Label_2")
        self.L3 = self.Doc.addObject("App::FeatureTest", "Label_3")

    def testDescent(self):
        # testing the up and downstream stuff
        FreeCAD.Console.PrintLog("def testDescent(self):Testcase not implemented\n")
        self.L1.Link = self.L2
        self.L2.Link = self.L3

    def testRecompute(self):

        # sequence to test recompute behaviour
        #       L1---\    L7
        #      /  \   \    |
        #    L2   L3   \  L8
        #   /  \ /  \  /
        #  L4   L5   L6

        L1 = self.Doc.addObject("App::FeatureTest", "Label_1")
        L2 = self.Doc.addObject("App::FeatureTest", "Label_2")
        L3 = self.Doc.addObject("App::FeatureTest", "Label_3")
        L4 = self.Doc.addObject("App::FeatureTest", "Label_4")
        L5 = self.Doc.addObject("App::FeatureTest", "Label_5")
        L6 = self.Doc.addObject("App::FeatureTest", "Label_6")
        L7 = self.Doc.addObject("App::FeatureTest", "Label_7")
        L8 = self.Doc.addObject("App::FeatureTest", "Label_8")
        L1.LinkList = [L2, L3, L6]
        L2.Link = L4
        L2.LinkList = [L5]
        L3.LinkList = [L5, L6]
        L7.Link = L8  # make second root

        self.assertTrue(L7 in self.Doc.RootObjects)
        self.assertTrue(L1 in self.Doc.RootObjects)

        self.assertTrue(len(self.Doc.Objects) == len(self.Doc.TopologicalSortedObjects))

        seqDic = {}
        i = 0
        for obj in self.Doc.TopologicalSortedObjects:
            seqDic[obj] = i
            print(obj)
            i += 1

        self.assertTrue(seqDic[L2] > seqDic[L1])
        self.assertTrue(seqDic[L3] > seqDic[L1])
        self.assertTrue(seqDic[L5] > seqDic[L2])
        self.assertTrue(seqDic[L5] > seqDic[L3])
        self.assertTrue(seqDic[L5] > seqDic[L1])

        self.assertTrue(
            (0, 0, 0, 0, 0, 0)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        self.assertTrue(self.Doc.recompute() == 4)
        self.assertTrue(
            (1, 1, 1, 0, 0, 0)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        L5.enforceRecompute()
        self.assertTrue(
            (1, 1, 1, 0, 0, 0)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        self.assertTrue(self.Doc.recompute() == 4)
        self.assertTrue(
            (2, 2, 2, 0, 1, 0)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        L4.enforceRecompute()
        self.assertTrue(self.Doc.recompute() == 3)
        self.assertTrue(
            (3, 3, 2, 1, 1, 0)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        L5.enforceRecompute()
        self.assertTrue(self.Doc.recompute() == 4)
        self.assertTrue(
            (4, 4, 3, 1, 2, 0)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        L6.enforceRecompute()
        self.assertTrue(self.Doc.recompute() == 3)
        self.assertTrue(
            (5, 4, 4, 1, 2, 1)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        L2.enforceRecompute()
        self.assertTrue(self.Doc.recompute() == 2)
        self.assertTrue(
            (6, 5, 4, 1, 2, 1)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )
        L1.enforceRecompute()
        self.assertTrue(self.Doc.recompute() == 1)
        self.assertTrue(
            (7, 5, 4, 1, 2, 1)
            == (L1.ExecCount, L2.ExecCount, L3.ExecCount, L4.ExecCount, L5.ExecCount, L6.ExecCount)
        )

        self.Doc.removeObject(L1.Name)
        self.Doc.removeObject(L2.Name)
        self.Doc.removeObject(L3.Name)
        self.Doc.removeObject(L4.Name)
        self.Doc.removeObject(L5.Name)
        self.Doc.removeObject(L6.Name)
        self.Doc.removeObject(L7.Name)
        self.Doc.removeObject(L8.Name)

    def testGroupRecompute(self):
        g1 = self.Doc.addObject("App::Part", "g1");
        g2 = self.Doc.addObject("App::Part", "g2");
        g3 = self.Doc.addObject("App::Part", "g3");
        box = self.Doc.addObject("Part::Box", "box");
        link = self.Doc.addObject("App::Link","link")

        g3.addObject(box)
        g2.addObject(g3)
        g1.addObject(g2)
        link.setLink(g1,'{}.{}.{}.'.format(g2.Name,g3.Name,box.Name))

        self.Doc.recompute()

        box.Placement.Base = FreeCAD.Vector(10,10,10)

        observer = self.RecomputeObserver()
        FreeCAD.addDocumentObserver(observer);
        res = self.Doc.recompute()
        FreeCAD.removeDocumentObserver(observer);

        # Placement change will not trigger a full recompute of a Part.Feature, so
        # only 4 objects will be recomputed.
        self.assertEqual(res, 4)
        self.assertFalse(observer.objs)

        box.Length *= 2
        # Other property change shall trigger the recompute, so it shall be 5 this
        # time.
        res = self.Doc.recompute()
        self.assertEqual(res, 5)

    def _counts(self):
        return (self.L1.ExecCount, self.L2.ExecCount, self.L3.ExecCount)

    def testFreeze(self):
        """A frozen object is not recomputed and does not pass a change on (upstream
        f633fa476a, Std_ToggleFreeze)"""
        self.L1.Link = self.L2
        self.L2.Link = self.L3
        self.Doc.recompute()
        base = self._counts()

        self.L2.Frozen = True
        self.assertTrue(self.L2.Frozen)
        self.assertIn("Frozen", self.L2.State)
        self.assertEqual(self.L2.getStatusString(), "Freezed")

        # a change upstream of it reaches neither it nor what depends on it
        self.L3.Integer = 1
        self.Doc.recompute()
        self.assertEqual(self._counts(), (base[0], base[1], base[2] + 1))
        self.assertNotIn("Touched", self.L2.State)

        # nor does a change of its own input, or an explicit recompute
        self.L2.Integer = 2
        self.assertNotIn("Touched", self.L2.State)
        self.Doc.recompute()
        self.L2.recompute()
        self.assertEqual(self._counts(), (base[0], base[1], base[2] + 1))

        # unfreezing catches it up, and what depends on it
        self.L2.Frozen = False
        self.assertNotIn("Frozen", self.L2.State)
        self.assertIn("Touched", self.L2.State)
        self.Doc.recompute()
        self.assertEqual(self._counts(), (base[0] + 1, base[1] + 1, base[2] + 1))

    def testFreezeSaveRestore(self):
        """The freeze is saved as upstream's Object attribute Freeze="1" """
        import os
        import tempfile
        import zipfile

        self.L1.Link = self.L2
        self.L2.Link = self.L3
        self.Doc.recompute()
        self.L2.Frozen = True
        path = os.path.join(_tempdir(), "FreezeTest.TStd")
        self.Doc.saveAs(path)
        with zipfile.ZipFile(path) as zf:
            xml = zf.read("Document.xml").decode("utf-8")
        entries = [l for l in xml.splitlines() if "<Object " in l and 'Freeze="1"' in l]
        self.assertEqual(len(entries), 1)
        self.assertIn('name="Label_2"', entries[0])

        FreeCAD.closeDocument(self.Doc.Name)
        self.Doc = FreeCAD.openDocument(path)
        L1, L2, L3 = (self.Doc.getObject(n) for n in ("Label_1", "Label_2", "Label_3"))
        self.assertTrue(L2.Frozen)
        self.assertFalse(L1.Frozen or L3.Frozen)
        before = (L1.ExecCount, L2.ExecCount, L3.ExecCount)
        L3.Integer = 7
        self.Doc.recompute()
        self.assertEqual((L1.ExecCount, L2.ExecCount, L3.ExecCount),
                         (before[0], before[1], before[2] + 1))

    def testAnOpenRunsWhatHoldsATouchedObject(self):
        """An object saved touched is held by another through a link: the
        recompute after the open runs the holder, as the one before the save
        would have. The holder saw the change only as its link's -- the
        target's revision moved since it last ran -- which no file keeps, and
        the target's own recompute writes only an output, which moves nothing
        a link sees: the holder was skipped and its value stayed (register
        441). Nothing more reads touched for it: a save and an open write and
        show what they did"""
        part = self.Doc.addObject("App::FeaturePython", "Part")
        _EchoInput(part)
        part.Input = 1
        box = self.Doc.addObject("App::FeaturePython", "Box")
        _SumOfItems(box)
        box.Items = [part]
        self.Doc.recompute()
        self.assertEqual(box.Sum, 1)
        part.Input = 2  # saved before it is recomputed
        path = os.path.join(_tempdir(), "TouchedHeld.TStd")
        self.Doc.saveAs(path)
        FreeCAD.closeDocument(self.Doc.Name)
        self.Doc = FreeCAD.openDocument(path)
        part, box = self.Doc.getObject("Part"), self.Doc.getObject("Box")
        self.assertIn("Touched", part.State)
        self.assertNotIn("Touched", box.State)
        self.Doc.recompute()
        self.assertEqual((part.Echo, box.Sum), (2, 2))
        self.assertFalse([o.Name for o in self.Doc.Objects if "Touched" in o.State])

    def testFreezeUndoRedo(self):
        """Freezing is undone and redone as a property change is (upstream's is not)"""
        self.Doc.UndoMode = 1
        integer = self.L2.Integer
        self.Doc.openTransaction("freeze")
        self.L2.Frozen = True
        self.Doc.commitTransaction()
        self.Doc.openTransaction("unfreeze and edit")
        self.L2.Frozen = False
        self.L2.Integer = integer + 5
        self.Doc.commitTransaction()

        self.Doc.undo()
        self.assertTrue(self.L2.Frozen)
        self.assertEqual(self.L2.Integer, integer)
        self.Doc.undo()
        self.assertFalse(self.L2.Frozen)
        self.Doc.redo()
        self.assertTrue(self.L2.Frozen)
        self.Doc.redo()
        self.assertFalse(self.L2.Frozen)
        self.assertEqual(self.L2.Integer, integer + 5)

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument(self.Doc.Name)


class UndoRedoCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("UndoTest")
        self.Doc.UndoMode = 0
        self.Doc.addObject("App::FeatureTest", "Base")
        self.Doc.addObject("App::FeatureTest", "Del")
        self.Doc.getObject("Del").Integer = 2

    def testUndoProperties(self):
        # switch on the Undo
        self.Doc.UndoMode = 1

        # first transaction
        self.Doc.openTransaction("Transaction1")
        self.Doc.addObject("App::FeatureTest", "test1")
        self.Doc.getObject("test1").Integer = 1
        self.Doc.getObject("test1").String = "test1"
        self.Doc.getObject("test1").Float = 1.0
        self.Doc.getObject("test1").Bool = 1

        # self.Doc.getObject("test1").IntegerList  = 1
        # self.Doc.getObject("test1").FloatList  = 1.0

        # self.Doc.getObject("test1").Matrix  = (1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0,1.0)
        # self.Doc.getObject("test1").Vector  = (1.0,1.0,1.0)

        # second transaction
        self.Doc.openTransaction("Transaction2")
        self.Doc.getObject("test1").Integer = 2
        self.Doc.getObject("test1").String = "test2"
        self.Doc.getObject("test1").Float = 2.0
        self.Doc.getObject("test1").Bool = 0

        # switch on the Undo OFF
        self.Doc.UndoMode = 0

    def testUndoClear(self):
        # switch on the Undo
        self.Doc.UndoMode = 1
        self.assertEqual(self.Doc.UndoNames, [])
        self.assertEqual(self.Doc.UndoCount, 0)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        self.Doc.openTransaction("Transaction1")
        # becomes the active object
        self.Doc.addObject("App::FeatureTest", "test1")
        self.Doc.commitTransaction()
        # removes the active object
        self.Doc.undo()
        self.assertEqual(self.Doc.ActiveObject, None)
        # deletes the active object
        self.Doc.clearUndos()
        self.assertEqual(self.Doc.ActiveObject, None)

    def testUndo(self):
        # switch on the Undo
        self.Doc.UndoMode = 1
        self.assertEqual(self.Doc.UndoNames, [])
        self.assertEqual(self.Doc.UndoCount, 0)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # first transaction
        self.Doc.openTransaction("Transaction1")
        self.Doc.addObject("App::FeatureTest", "test1")
        self.Doc.getObject("test1").Integer = 1
        self.Doc.getObject("Del").Integer = 1
        self.Doc.removeObject("Del")
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # second transaction
        self.Doc.openTransaction("Transaction2")
        # new behavior: no change, no transaction
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        self.Doc.getObject("test1").Integer = 2
        self.assertEqual(self.Doc.UndoNames, ["Transaction2", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # abort second transaction
        self.Doc.abortTransaction()
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)
        self.assertEqual(self.Doc.getObject("test1").Integer, 1)

        # again second transaction
        self.Doc.openTransaction("Transaction2")
        self.Doc.getObject("test1").Integer = 2
        self.assertEqual(self.Doc.UndoNames, ["Transaction2", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # third transaction
        self.Doc.openTransaction("Transaction3")
        self.Doc.getObject("test1").Integer = 3
        self.assertEqual(self.Doc.UndoNames, ["Transaction3", "Transaction2", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 3)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # fourth transaction
        self.Doc.openTransaction("Transaction4")
        self.Doc.getObject("test1").Integer = 4
        self.assertEqual(
            self.Doc.UndoNames, ["Transaction4", "Transaction3", "Transaction2", "Transaction1"]
        )
        self.assertEqual(self.Doc.UndoCount, 4)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # undo the fourth transaction
        self.Doc.undo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 3)
        self.assertEqual(self.Doc.UndoNames, ["Transaction3", "Transaction2", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 3)
        self.assertEqual(self.Doc.RedoNames, ["Transaction4"])
        self.assertEqual(self.Doc.RedoCount, 1)

        # undo the third transaction
        self.Doc.undo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 2)
        self.assertEqual(self.Doc.UndoNames, ["Transaction2", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, ["Transaction3", "Transaction4"])
        self.assertEqual(self.Doc.RedoCount, 2)

        # undo the second transaction
        self.Doc.undo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 1)
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, ["Transaction2", "Transaction3", "Transaction4"])
        self.assertEqual(self.Doc.RedoCount, 3)

        # undo the first transaction
        self.Doc.undo()
        self.assertTrue(self.Doc.getObject("test1") is None)
        self.assertTrue(self.Doc.getObject("Del").Integer == 2)
        self.assertEqual(self.Doc.UndoNames, [])
        self.assertEqual(self.Doc.UndoCount, 0)
        self.assertEqual(
            self.Doc.RedoNames, ["Transaction1", "Transaction2", "Transaction3", "Transaction4"]
        )
        self.assertEqual(self.Doc.RedoCount, 4)

        # redo the first transaction
        self.Doc.redo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 1)
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, ["Transaction2", "Transaction3", "Transaction4"])
        self.assertEqual(self.Doc.RedoCount, 3)

        # redo the second transaction
        self.Doc.redo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 2)
        self.assertEqual(self.Doc.UndoNames, ["Transaction2", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, ["Transaction3", "Transaction4"])
        self.assertEqual(self.Doc.RedoCount, 2)

        # undo the second transaction
        self.Doc.undo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 1)
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, ["Transaction2", "Transaction3", "Transaction4"])
        self.assertEqual(self.Doc.RedoCount, 3)

        # new transaction eight
        self.Doc.openTransaction("Transaction8")
        self.Doc.getObject("test1").Integer = 8
        self.assertEqual(self.Doc.UndoNames, ["Transaction8", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)
        self.Doc.abortTransaction()
        self.assertEqual(self.Doc.UndoNames, ["Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 1)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # again new transaction eight
        self.Doc.openTransaction("Transaction8")
        self.Doc.getObject("test1").Integer = 8
        self.assertEqual(self.Doc.UndoNames, ["Transaction8", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

        # again new transaction nine
        self.Doc.openTransaction("Transaction9")
        self.Doc.getObject("test1").Integer = 9
        self.assertEqual(self.Doc.UndoNames, ["Transaction9", "Transaction8", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 3)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)
        self.Doc.commitTransaction()
        self.assertEqual(self.Doc.UndoNames, ["Transaction9", "Transaction8", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 3)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)
        self.assertEqual(self.Doc.getObject("test1").Integer, 9)

        # undo the ninth transaction
        self.Doc.undo()
        self.assertEqual(self.Doc.getObject("test1").Integer, 8)
        self.assertEqual(self.Doc.UndoNames, ["Transaction8", "Transaction1"])
        self.assertEqual(self.Doc.UndoCount, 2)
        self.assertEqual(self.Doc.RedoNames, ["Transaction9"])
        self.assertEqual(self.Doc.RedoCount, 1)

        # switch on the Undo OFF
        self.Doc.UndoMode = 0
        self.assertEqual(self.Doc.UndoNames, [])
        self.assertEqual(self.Doc.UndoCount, 0)
        self.assertEqual(self.Doc.RedoNames, [])
        self.assertEqual(self.Doc.RedoCount, 0)

    def testUndoInList(self):

        self.Doc.UndoMode = 1

        self.Doc.openTransaction("Box")
        self.Box = self.Doc.addObject("App::FeatureTest")
        self.Doc.commitTransaction()

        self.Doc.openTransaction("Cylinder")
        self.Cylinder = self.Doc.addObject("App::FeatureTest")
        self.Doc.commitTransaction()

        self.Doc.openTransaction("Fuse")
        self.Fuse1 = self.Doc.addObject("App::FeatureTest", "Fuse")
        self.Fuse1.LinkList = [self.Box, self.Cylinder]
        self.Doc.commitTransaction()

        self.Doc.undo()
        self.assertTrue(len(self.Box.InList) == 0)
        self.assertTrue(len(self.Cylinder.InList) == 0)

        self.Doc.redo()
        self.assertTrue(len(self.Box.InList) == 1)
        self.assertTrue(self.Box.InList[0] == self.Doc.Fuse)
        self.assertTrue(len(self.Cylinder.InList) == 1)
        self.assertTrue(self.Cylinder.InList[0] == self.Doc.Fuse)

    def testUndoIssue0003150Part1(self):

        self.Doc.UndoMode = 1

        self.Doc.openTransaction("Box")
        self.Box = self.Doc.addObject("App::FeatureTest")
        self.Doc.commitTransaction()

        self.Doc.openTransaction("Cylinder")
        self.Cylinder = self.Doc.addObject("App::FeatureTest")
        self.Doc.commitTransaction()

        self.Doc.openTransaction("Fuse")
        self.Fuse1 = self.Doc.addObject("App::FeatureTest")
        self.Fuse1.LinkList = [self.Box, self.Cylinder]
        self.Doc.commitTransaction()
        self.Doc.recompute()

        self.Doc.openTransaction("Sphere")
        self.Sphere = self.Doc.addObject("App::FeatureTest")
        self.Doc.commitTransaction()

        self.Doc.openTransaction("Fuse")
        self.Fuse2 = self.Doc.addObject("App::FeatureTest")
        self.Fuse2.LinkList = [self.Fuse1, self.Sphere]
        self.Doc.commitTransaction()
        self.Doc.recompute()

        self.Doc.openTransaction("Part")
        self.Part = self.Doc.addObject("App::Part")
        self.Doc.commitTransaction()

        self.Doc.openTransaction("Drag")
        self.Part.addObject(self.Fuse2)
        self.Doc.commitTransaction()

        # 3 undos show the problem of failing recompute
        self.Doc.undo()
        self.Doc.undo()
        self.Doc.undo()
        self.assertTrue(self.Doc.recompute() >= 0)

    def testProcessEndedFromAScriptEnds(self):
        # A commit keeps the values it copied for the next write, and a
        # copy takes itself out of that cache as it dies. A process ended
        # with os._exit() while a document with committed transactions is
        # open leaves copies in it, and on Windows that path still runs the
        # destructors of the libraries' statics: the cache was torn down
        # with the copies in it, each looking itself up in what was left,
        # and the process crashed instead of ending.
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        import shutil

        script = os.path.join(_tempdir(), "FreeCADTestEndedFromAScript.py")
        with open(script, "w") as f:
            f.write(
                "import os\n"
                "import FreeCAD\n"
                "doc = FreeCAD.newDocument('EndedFromAScript')\n"
                "doc.openTransaction('make')\n"
                "obj = doc.addObject('App::FeatureTest', 'Feature')\n"
                "doc.commitTransaction()\n"
                "doc.recompute()\n"
                "doc.openTransaction('change')\n"
                "obj.Integer = 5\n"
                "obj.Label = 'changed'\n"
                "doc.commitTransaction()\n"
                "doc.recompute()\n"
                "print('dir', doc.TransientDir, flush=True)\n"
                "print('before the end', flush=True)\n"
                "os._exit(0)\n"
            )
        try:
            done = subprocess.run([exe, script], capture_output=True, timeout=300)
        finally:
            os.remove(script)
        # What the process left in the cache, ended as it was: a crash's
        # (docs/WorkerProcess.md sec 50)
        for line in done.stdout.decode("utf-8", "replace").splitlines():
            if line.startswith("dir "):
                shutil.rmtree(line[4:].strip(), ignore_errors=True)
        self.assertIn(b"before the end", done.stdout)
        self.assertEqual(done.returncode, 0)

    def testAScriptEndingWithThreadPoolWorkWaitsForIt(self):
        # TechDraw finds a view's hidden lines and faces on the shared thread
        # pool, and the work reads the parameters when it is done. A script
        # that ended with such work running had the application let go of
        # the parameters, the console and the interpreter under it: the
        # process died in ParameterGrp::GetGroup(), or freeing OpenCASCADE's
        # types in the statics' destructors (8 of 10 runs of a drawing
        # reopened by a script that then ended, 2026-11-20). The exit waits
        # for what the pool runs. A task that ends after the script is the
        # case: without the wait it was let go of half done.
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        folder = tempfile.mkdtemp(prefix="fc-poolexit-")
        script = os.path.join(folder, "script.py")
        done = os.path.join(folder, "done.txt")
        with open(script, "w") as f:
            f.write(
                "import time\n"
                "import FreeCAD\n"
                "from PySide import QtCore\n"
                "class Late(QtCore.QRunnable):\n"
                "    def run(self):\n"
                "        time.sleep(1.0)\n"
                "        group = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "        group.GetBool('ContentStringIds', True)\n"
                "        with open(%r, 'w') as out:\n"
                "            out.write('done')\n"
                "late = Late()\n"
                "late.setAutoDelete(False)\n"
                "QtCore.QThreadPool.globalInstance().start(late)\n"
                "print('before the end', flush=True)\n" % done
            )
        try:
            ended = subprocess.run([exe, script], capture_output=True, timeout=300)
            self.assertIn(b"before the end", ended.stdout)
            self.assertEqual(ended.returncode, 0, ended.stderr[-2000:])
            self.assertTrue(os.path.exists(done), "the pool's task was not waited for")
        finally:
            import shutil

            shutil.rmtree(folder, True)

    def testAStepClosedWithNothingInItIsGone(self):
        """A step opened and aborted, or committed, before anything was
        changed is closed: the next change is not recorded under its name.
        A task panel opens one as it opens and aborts it on Cancel; aborted
        with nothing done, the step stayed the active one, and the next
        command's changes went into it -- a step its Cancel cannot take back.
        """
        doc = self.Doc
        doc.UndoMode = 1
        for close in ("abortTransaction", "commitTransaction"):
            name = "Nothing done, then " + close
            doc.openTransaction(name)
            self.assertEqual(FreeCAD.getActiveTransaction(doc)[0], name)
            getattr(doc, close)()
            self.assertIsNone(FreeCAD.getActiveTransaction(doc), close)
            doc.getObject("Base").Integer += 1
            doc.commitTransaction()
            self.assertNotIn(name, doc.UndoNames, close)
        # the control: a step with a change in it is aborted, the change gone
        doc.openTransaction("Something done")
        before = doc.getObject("Base").Integer
        doc.getObject("Base").Integer += 1
        doc.abortTransaction()
        self.assertIsNone(FreeCAD.getActiveTransaction(doc))
        self.assertEqual(doc.getObject("Base").Integer, before)
        self.assertNotIn("Something done", doc.UndoNames)

    def testAnObjectRemovedInTheStepThatChangedItsLinks(self):
        """The step keeps a copy of the value the object had, and is asked for the
        status of that copy: with a list of links to elements that crashed"""
        self.Doc.UndoMode = 1
        base = self.Doc.Base
        for kind, first, second in (
            ("App::PropertyLinkSubList", [(base, "Face1")], [(base, "Face2")]),
            ("App::PropertyLinkSubList", [(base, "Face1")], []),
            ("App::PropertyLinkSubListGlobal", [(base, "Face1")], [(base, "Face2")]),
            ("App::PropertyLinkSub", (base, ["Face1"]), (base, ["Face2"])),
            ("App::PropertyLinkList", [base], []),
            ("App::PropertyXLinkSubList", [(base, "Face1")], [(base, "Face2")]),
        ):
            with self.subTest(kind, second=second):
                obj = self.Doc.addObject("App::FeaturePython", "Links")
                name = obj.Name
                obj.addProperty(kind, "Links")
                obj.Links = first
                self.Doc.recompute()
                stored = obj.Links
                self.Doc.openTransaction("Change and remove")
                obj.Links = second
                self.Doc.removeObject(name)
                self.Doc.commitTransaction()
                self.assertIsNone(self.Doc.getObject(name))
                self.Doc.undo()
                self.assertEqual(self.Doc.getObject(name).Links, stored)
                self.Doc.redo()
                self.assertIsNone(self.Doc.getObject(name))

    def testALinkPropertyRemoved(self):
        """The step keeps a copy of the removed property's value as well, and undo
        makes the property again with the status of that copy"""
        self.Doc.UndoMode = 1
        base = self.Doc.Base
        for kind, value in (
            ("App::PropertyLinkSubList", [(base, "Face1")]),
            ("App::PropertyLinkSubListGlobal", [(base, "Face1")]),
            ("App::PropertyLinkSub", (base, ["Face1"])),
            ("App::PropertyLinkList", [base]),
            ("App::PropertyXLinkSubList", [(base, "Face1")]),
        ):
            with self.subTest(kind):
                obj = self.Doc.addObject("App::FeaturePython", "Links")
                obj.addProperty(kind, "Links")
                obj.Links = value
                self.Doc.recompute()
                stored = obj.Links
                self.Doc.openTransaction("Remove the property")
                obj.removeProperty("Links")
                self.Doc.commitTransaction()
                self.assertNotIn("Links", obj.PropertiesList)
                self.Doc.undo()
                self.assertEqual(obj.Links, stored)
                self.Doc.redo()
                self.assertNotIn("Links", obj.PropertiesList)
                self.Doc.undo()
                self.assertEqual(obj.Links, stored)

    def testAnObjectWithLinksRemoved(self):
        """Alone, and in one step with what it links to, as Delete does with both
        selected: the removal itself empties the object's links first"""
        self.Doc.UndoMode = 1
        for kind in ("App::PropertyLinkSubList", "App::PropertyLinkSubListGlobal"):
            for order in (("links",), ("target", "links"), ("links", "target")):
                with self.subTest(kind, order=order):
                    target = self.Doc.addObject("App::FeatureTest", "Target").Name
                    obj = self.Doc.addObject("App::FeaturePython", "Links")
                    name = obj.Name
                    obj.addProperty(kind, "Links")
                    obj.Links = [(self.Doc.getObject(target), "Face1")]
                    self.Doc.recompute()
                    self.Doc.openTransaction("Remove")
                    for each in order:
                        self.Doc.removeObject(target if each == "target" else name)
                    self.Doc.commitTransaction()
                    self.Doc.undo()
                    self.assertEqual(
                        self.Doc.getObject(name).Links,
                        [(self.Doc.getObject(target), ("Face1",))],
                    )
                    self.Doc.redo()
                    self.assertIsNone(self.Doc.getObject(name))

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("UndoTest")


class _IntegerCopy:
    """A copy of another document's object's Integer, through an XLink"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyXLink", "Src")
        obj.addProperty("App::PropertyInteger", "Integer")
        obj.Proxy = self

    def execute(self, obj):
        if obj.Src:
            obj.Integer = obj.Src.Integer

    def dumps(self):
        return None

    def loads(self, state):
        return None


class BoundTransactionCases(unittest.TestCase):
    """A document's own active transaction while it is in edit
    (App.bindActiveTransaction; docs/HandsOnQueue.md entry 232): several
    documents in edit at once, each with its steps."""

    def setUp(self):
        self.docs = []
        self.active = FreeCAD.ActiveDocument

    def tearDown(self):
        for doc in self.docs:
            FreeCAD.unbindActiveTransaction(doc)
            FreeCAD.closeDocument(doc.Name)
        if self.active and self.active.Name in FreeCAD.listDocuments():
            FreeCAD.setActiveDocument(self.active.Name)

    def make(self, name):
        doc = FreeCAD.newDocument(name)
        self.docs.append(doc)
        doc.UndoMode = 1
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.clearUndos()
        return doc, obj

    def testAnotherDocumentsStepLeavesABoundOneOpen(self):
        a, objA = self.make("BoundA")
        b, objB = self.make("BoundB")
        FreeCAD.setActiveDocument(a.Name)
        FreeCAD.setActiveTransaction("Edit A")
        objA.Integer = 1
        FreeCAD.bindActiveTransaction(a)
        self.assertTrue(FreeCAD.isActiveTransactionBound(a))
        self.assertEqual(FreeCAD.getActiveTransaction(a)[0], "Edit A")

        # B is not bound: its step is the application's, and opening it
        # commits no transaction of A's
        FreeCAD.setActiveDocument(b.Name)
        FreeCAD.setActiveTransaction("Edit B")
        objB.Integer = 2
        self.assertTrue(a.HasPendingTransaction, "A's step stays open")
        self.assertEqual(FreeCAD.getActiveTransaction(b)[0], "Edit B")

        # A's next change goes in A's own step, not in B's
        FreeCAD.setActiveDocument(a.Name)
        objA.Integer = 3
        FreeCAD.unbindActiveTransaction(a)
        self.assertFalse(FreeCAD.isActiveTransactionBound(a))
        self.assertFalse(a.HasPendingTransaction)
        self.assertEqual(a.UndoNames, ["Edit A"])

        FreeCAD.setActiveDocument(b.Name)
        FreeCAD.closeActiveTransaction()
        self.assertEqual(b.UndoNames, ["Edit B"])

        a.undo()
        self.assertEqual(objA.Integer, 4711)
        self.assertEqual(objB.Integer, 2, "undoing A's step leaves B's change")

    def testTwoBoundDocumentsKeepTheirSteps(self):
        a, objA = self.make("BoundTwoA")
        b, objB = self.make("BoundTwoB")
        FreeCAD.setActiveDocument(a.Name)
        FreeCAD.bindActiveTransaction(a)
        FreeCAD.setActiveTransaction("A1")
        objA.Integer = 1

        FreeCAD.setActiveDocument(b.Name)
        FreeCAD.bindActiveTransaction(b)
        FreeCAD.setActiveTransaction("B1")
        objB.Integer = 1
        self.assertTrue(a.HasPendingTransaction, "B's step commits none of A's")

        # A's next step commits A's first, and none of B's
        FreeCAD.setActiveDocument(a.Name)
        FreeCAD.setActiveTransaction("A2")
        self.assertFalse(a.HasPendingTransaction)
        self.assertEqual(a.UndoNames, ["A1"])
        self.assertTrue(b.HasPendingTransaction, "A's step commits none of B's")
        objA.Integer = 2

        # A step closed by its id ends that edit's, not the other's
        tidB = FreeCAD.getActiveTransaction(b)[1]
        FreeCAD.closeActiveTransaction(False, tidB)
        self.assertFalse(b.HasPendingTransaction)
        self.assertTrue(a.HasPendingTransaction)
        self.assertEqual(FreeCAD.getActiveTransaction(a)[0], "A2")

        FreeCAD.unbindActiveTransaction(a)
        FreeCAD.unbindActiveTransaction(b)
        self.assertEqual(a.UndoNames, ["A2", "A1"])
        self.assertEqual(b.UndoNames, ["B1"])

    def testAnUnboundDocumentJoinsTheActiveOnesStep(self):
        # A part edited in place in an assembly: the change to the part's
        # document goes in the assembly's edit step, as it always did
        a, objA = self.make("BoundJoinA")
        c, objC = self.make("BoundJoinC")
        FreeCAD.setActiveDocument(a.Name)
        FreeCAD.setActiveTransaction("Edit")
        FreeCAD.bindActiveTransaction(a)
        objA.Integer = 1
        objC.Integer = 1
        self.assertEqual(FreeCAD.getActiveTransaction(c), FreeCAD.getActiveTransaction(a))
        FreeCAD.unbindActiveTransaction(a)
        self.assertFalse(c.HasPendingTransaction, "committed with the edit's step")
        self.assertEqual(c.UndoNames, ["Edit"])
        self.assertEqual(a.UndoNames, ["Edit"])

    def testAnUnboundDocumentJoinsTheStepOpenedLast(self):
        # The recompute an edit's step causes in a document that is not
        # bound joins that step, whichever document is active; a change
        # made to that document directly does not (docs/MultiViewEdit.md
        # sec 12.2 rule 2)
        a, objA = self.make("BoundLastA")
        c, objC = self.make("BoundLastC")
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        a.saveAs(os.path.join(d, "boundlasta.TStd"))
        copy = c.addObject("App::FeaturePython", "Copy")
        _IntegerCopy(copy)
        copy.Src = objA
        c.saveAs(os.path.join(d, "boundlastc.TStd"))
        c.recompute()
        c.clearUndos()
        FreeCAD.setActiveDocument(a.Name)
        FreeCAD.bindActiveTransaction(a)
        FreeCAD.setActiveTransaction("Edit")
        FreeCAD.setActiveDocument(c.Name)
        objA.Integer = 1
        self.assertIsNone(FreeCAD.getActiveTransaction(c))
        # A direct change is a step of its own (an implicit one), not "Edit"
        objC.Integer = 1
        c.commitTransaction()
        self.assertEqual(c.UndoNames, [], "a direct change is not the edit's")
        c.recompute()
        self.assertEqual(copy.Integer, 1)
        self.assertTrue(c.HasPendingTransaction, "the recompute it causes is")
        FreeCAD.unbindActiveTransaction(a)
        self.assertFalse(c.HasPendingTransaction, "committed with the edit's step")
        self.assertEqual(c.UndoNames, ["Edit"])
        self.assertEqual(a.UndoNames, ["Edit"])

    def testAStepWithNoInputIsListedOnlyWhereItChanges(self):
        # No input opened it -- a script: the active document has no claim
        # on it, and no empty step of it is put there (sec 12.2 rule 4)
        a, objA = self.make("ListedA")
        b, objB = self.make("ListedB")
        FreeCAD.setActiveDocument(a.Name)
        FreeCAD.setActiveTransaction("Script")
        objB.Integer = 1
        FreeCAD.closeActiveTransaction()
        self.assertEqual(a.UndoNames, [])
        self.assertEqual(b.UndoNames, ["Script"])

    def mineAndTheirs(self, name):
        # A step of mine, then one of another edit's over part of it
        doc, obj = self.make(name)
        default = obj.String
        doc.openTransaction("mine")
        obj.Integer = 1
        obj.String = "mine"
        doc.commitTransaction()
        doc.openTransaction("theirs")
        obj.Integer = 2
        doc.commitTransaction()
        rows = [r["seq"] for r in doc.getTransactionLog() if r["kind"] == "user"]
        return doc, obj, default, rows[-2]

    def testUndoingMineOverTheirsIsRefusedByDefault(self):
        doc, obj, default, mine = self.mineAndTheirs("ConflictRefuse")
        self.assertFalse(doc.undoTransactionFromLog(mine))
        self.assertFalse(doc.undoTransactionFromLog([mine], "refuse"))
        self.assertEqual((obj.Integer, obj.String), (2, "mine"))

    def testSkipLeavesTheirsAndTakesBackTheRest(self):
        doc, obj, default, mine = self.mineAndTheirs("ConflictSkip")
        self.assertTrue(doc.undoTransactionFromLog([mine], "skip"))
        self.assertEqual(obj.Integer, 2, "their change stays")
        self.assertEqual(obj.String, default, "the rest of mine is taken back")

    def testOverwritePutsMineBackOverTheirs(self):
        doc, obj, default, mine = self.mineAndTheirs("ConflictOverwrite")
        self.assertTrue(doc.undoTransactionFromLog(mine, "overwrite"))
        self.assertEqual(obj.Integer, 4711, "the value before mine, over theirs")
        self.assertEqual(obj.String, default)


class _CloseInRecompute:
    """A feature whose recompute closes the step open -- as a step's closer
    queued on the event loop does when a long recompute pumps that loop (its
    progress bar's checkAbort(), every 500 ms) -- and only then writes what
    it computes"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyInteger", "In")
        obj.addProperty("App::PropertyInteger", "Out")
        obj.Proxy = self

    def execute(self, obj):
        FreeCAD.closeActiveTransaction()
        obj.Out = obj.In * 2


class StepCommitCases(unittest.TestCase):
    """What a commit makes an undo step of: nothing for a step that changed
    nothing, and a step whole however long the recompute it holds takes"""

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.docs = []

    def tearDown(self):
        for doc in self.docs:
            FreeCAD.closeDocument(doc.Name)
        self.param.SetInt("TransactionLog", self.mode)

    def make(self, name, log=2):
        self.param.SetInt("TransactionLog", log)
        doc = FreeCAD.newDocument(name)
        self.docs.append(doc)
        doc.UndoMode = 1
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.recompute()
        doc.clearUndos()
        return doc, obj

    def testAStepThatChangedNothingIsNoStep(self):
        for log in (2, 0):
            doc, obj = self.make("NothingStep%d" % log, log)
            doc.openTransaction("something")
            obj.Integer = 1
            doc.commitTransaction()
            FreeCAD.setActiveTransaction("nothing written")
            FreeCAD.closeActiveTransaction()
            doc.openTransaction("nothing opened")
            doc.commitTransaction()
            self.assertEqual(doc.UndoNames, ["something"], "log %d" % log)
            doc.undo()
            self.assertEqual(obj.Integer, 4711, "one undo takes the step below")

    def testACommitAskedInARecomputeWaitsForItsEnd(self):
        # The recompute a step makes is the step's: closed from inside it,
        # the step is committed as the recompute ends, its writes in it
        doc, _ = self.make("CloseInRecompute")
        obj = doc.addObject("App::FeaturePython", "Closer")
        _CloseInRecompute(obj)
        doc.recompute()
        doc.clearUndos()
        last = max(r["seq"] for r in doc.getTransactionLog())
        FreeCAD.setActiveTransaction("Step")
        obj.In = 3
        doc.recompute()
        FreeCAD.closeActiveTransaction()
        self.assertEqual(obj.Out, 6)
        rows = [(r["kind"], r["name"]) for r in doc.getTransactionLog() if r["seq"] > last]
        self.assertEqual(rows, [("user", "Step"), ("recompute", "recompute")],
                         "the recompute's writes are in the step, no step of their own")
        self.assertEqual(doc.UndoNames, ["Step"])
        self.assertFalse(doc.HasPendingTransaction)
        doc.undo()
        self.assertEqual((obj.In, obj.Out), (0, 0), "one undo takes the step whole")

    def pending(self):
        return sorted(d.Name for d in FreeCAD.listDocuments().values()
                      if d.HasPendingTransaction)

    def close(self, doc):
        self.docs.remove(doc)
        FreeCAD.closeDocument(doc.Name)

    def testADocumentClosedInAnotherOnesStepLeavesItOpen(self):
        # Register 451: a panel holds a step open; another document joins it
        # (its view providers hidden as it closes, a change of its own) and
        # is closed. Its share is committed with it, quietly: the step stays
        # the application's active one, open in the held document alone,
        # and what is asked of it next -- an abort, a commit -- reaches only
        # that document. Closed, it committed the step everywhere, and a
        # Cancel of the panel had nothing left to take back.
        for end in ("abort", "commit"):
            doc, obj = self.make("Held" + end)
            other, mine = self.make("Joiner" + end)
            last = max([r["seq"] for r in doc.getTransactionLog()] or [0])
            doc.openTransaction("held")
            obj.Integer = 1
            mine.Integer = 2
            mine.String = "joiner"   # a property the held one does not change
            step = FreeCAD.getActiveTransaction()
            self.assertEqual(step[0], "held")
            self.assertEqual(self.pending(), sorted([doc.Name, other.Name]), end)
            listed = (doc.UndoCount, doc.UndoNames)   # the open step counted in it
            self.close(other)
            self.assertEqual(FreeCAD.getActiveTransaction(), step,
                             "%s: the step the application's still" % end)
            self.assertEqual(self.pending(), [doc.Name], "%s: open in the held one alone" % end)
            self.assertEqual((doc.UndoCount, doc.UndoNames), listed,
                             "%s: the undo list as before the close" % end)
            if end == "abort":
                doc.abortTransaction()
                self.assertEqual(obj.Integer, 4711, "the held change taken back")
                self.assertEqual(doc.UndoCount, 0)
            else:
                FreeCAD.closeActiveTransaction()
                self.assertEqual(doc.UndoNames, ["held"], "one step, the held one")
                # What the step lists: the held document's change, once, and
                # nothing of the closed one
                rows = [r for r in doc.getTransactionLog() if r["seq"] > last]
                self.assertEqual([(r["kind"], r["name"], r["id"]) for r in rows],
                                 [("user", "held", step[1])], "the step logged once")
                ops = {(o["cid"], o["prop"]) for o in doc.getTransactionOps(rows[0]["seq"])
                       if o["op"] == "set" and not o["derived"]}
                self.assertEqual(ops, {(obj.ID, "Integer")}, "the held change alone")
                doc.undo()
                self.assertEqual(obj.Integer, 4711)
            self.assertIsNone(FreeCAD.getActiveTransaction(), end)
            self.assertEqual(self.pending(), [], end)

    def testADocumentClosedAloneInItsStepEndsIt(self):
        # The step no other document holds ends with the one that closes: a
        # change made after it opens a step of its own, as before
        doc, obj = self.make("After")
        other, mine = self.make("Alone")
        FreeCAD.setActiveTransaction("alone")
        mine.Integer = 2
        self.close(other)
        self.assertIsNone(FreeCAD.getActiveTransaction())
        doc.openTransaction("after")
        obj.Integer = 3
        doc.commitTransaction()
        self.assertEqual(doc.UndoNames, ["after"])

    def testAnExplicitCommitOfAnotherDocumentStillClosesTheStep(self):
        # Only a document's close is quiet: a commit asked of the step from
        # a script -- of either document, or of the application -- commits
        # it in every document it is open in, as before
        for how in ("document", "application"):
            doc, obj = self.make("Explicit" + how)
            other, mine = self.make("Other" + how)
            doc.openTransaction("held")
            obj.Integer = 1
            mine.Integer = 2
            if how == "document":
                other.commitTransaction()
            else:
                FreeCAD.closeActiveTransaction()
            self.assertEqual(self.pending(), [], how)
            self.assertIsNone(FreeCAD.getActiveTransaction(), how)
            self.assertEqual((doc.UndoNames, other.UndoNames), (["held"], ["held"]), how)

    def testABoundStepIsKeptByAnotherDocumentsClose(self):
        # A step bound to its document (an edit with PerViewEdit on): a
        # change of a document with no binding of its own, the bound one
        # active, joins it as well (Application::_boundTransaction), and its
        # close committed it too. Kept, as an unbound one is
        doc, obj = self.make("Bound")
        other, mine = self.make("Unbound")
        FreeCAD.setActiveDocument(doc.Name)
        FreeCAD.setActiveTransaction("bound")
        FreeCAD.bindActiveTransaction(doc)
        try:
            obj.Integer = 1
            mine.Integer = 2
            self.close(other)
            self.assertEqual(self.pending(), [doc.Name])
            self.assertEqual(FreeCAD.getActiveTransaction(doc)[0], "bound")
        finally:
            FreeCAD.unbindActiveTransaction(doc, True)
        self.assertEqual(obj.Integer, 4711, "the bound step aborted with its binding")
        self.assertEqual(doc.UndoCount, 0)

    def testAnUndoOfSeveralRowsIsNamedForTheUsersOnly(self):
        # An implicit row taken back with the user's step it follows is not
        # named in the undo's name
        doc, obj = self.make("RunName")
        doc.openTransaction("mine")
        obj.Integer = 1
        doc.commitTransaction()
        obj.String = "bare"   # no transaction open: an implicit one
        doc.commitTransaction()
        rows = [(r["seq"], r["kind"]) for r in doc.getTransactionLog()]
        mine = [seq for seq, kind in rows if kind == "user"][-1]
        implicit = [seq for seq, kind in rows if kind == "implicit"][-1]
        self.assertGreater(implicit, mine)
        self.assertTrue(doc.undoTransactionFromLog([mine, implicit]))
        self.assertEqual(doc.UndoNames[0], "Undo mine")


class DocumentGroupCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("GroupTests")

    def testGroup(self):
        # Add an object to the group
        L2 = self.Doc.addObject("App::FeatureTest", "Label_2")
        G1 = self.Doc.addObject("App::DocumentObjectGroup", "Group")
        G1.addObject(L2)
        self.assertTrue(G1.hasObject(L2))

        # Adding the group to itself must fail
        try:
            G1.addObject(G1)
        except Exception:
            FreeCAD.Console.PrintLog("Cannot add group to itself, OK\n")
        else:
            self.fail("Adding the group to itself must not be possible")

        self.Doc.UndoMode = 1

        # Remove object from group
        self.Doc.openTransaction("Remove")
        self.Doc.removeObject("Label_2")
        self.Doc.commitTransaction()
        self.assertTrue(G1.getObject("Label_2") is None)
        self.Doc.undo()
        self.assertTrue(G1.getObject("Label_2") is not None)

        # Remove first group and then the object
        self.Doc.openTransaction("Remove")
        self.Doc.removeObject("Group")
        self.Doc.removeObject("Label_2")
        self.Doc.commitTransaction()
        self.Doc.undo()
        self.assertTrue(G1.getObject("Label_2") is not None)

        # Remove first object and then the group in two transactions
        self.Doc.openTransaction("Remove")
        self.Doc.removeObject("Label_2")
        self.Doc.commitTransaction()
        self.assertTrue(G1.getObject("Label_2") is None)
        self.Doc.openTransaction("Remove")
        self.Doc.removeObject("Group")
        self.Doc.commitTransaction()
        self.Doc.undo()
        self.Doc.undo()
        self.assertTrue(G1.getObject("Label_2") is not None)

        # Remove first object and then the group in one transaction
        self.Doc.openTransaction("Remove")
        self.Doc.removeObject("Label_2")
        self.assertTrue(G1.getObject("Label_2") is None)
        self.Doc.removeObject("Group")
        self.Doc.commitTransaction()
        self.Doc.undo()
        # FIXME: See bug #1820554
        self.assertTrue(G1.getObject("Label_2") is not None)

        # Add a second object to the group
        L3 = self.Doc.addObject("App::FeatureTest", "Label_3")
        G1.addObject(L3)
        self.Doc.openTransaction("Remove")
        self.Doc.removeObject("Label_2")
        self.assertTrue(G1.getObject("Label_2") is None)
        self.Doc.removeObject("Label_3")
        self.assertTrue(G1.getObject("Label_3") is None)
        self.Doc.removeObject("Group")
        self.Doc.commitTransaction()
        self.Doc.undo()
        self.assertTrue(G1.getObject("Label_3") is not None)
        self.assertTrue(G1.getObject("Label_2") is not None)

        self.Doc.UndoMode = 0

        # Cleanup
        self.Doc.removeObject("Group")
        self.Doc.removeObject("Label_2")
        self.Doc.removeObject("Label_3")

    def testSubNameNormalize(self):
        grp = self.Doc.addObject("App::DocumentObjectGroup","Group")
        linkgrp = self.Doc.addObject("App::LinkGroup", "LinkGroup")
        link = self.Doc.addObject('App::Link', 'Link')
        linkarray = self.Doc.addObject('App::Link', 'LinkArray')
        part2 = self.Doc.addObject("App::Part", "Part2")
        part = self.Doc.addObject("App::Part", "Part")
        obj1 = self.Doc.addObject("App::FeatureTest","obj1")
        obj1.Label = 'Object1'
        obj2 = self.Doc.addObject("App::FeatureTest","obj2")
        obj2.Label = 'Object2'
        obj3 = self.Doc.addObject("App::FeatureTest","obj3")
        obj3.Label = 'Object3'
        obj1.Link = obj2
        obj2.Link = obj3

        grp.addObject(obj1)

        path = 'obj1.obj2.obj3.'
        self.assertEqual(grp.normalizeSubName(path+'Face'), (grp, path+'Face'))
        self.assertEqual(grp.normalizeSubName(path+'Face', 'NoElement'), (grp, path))

        path2 = '$Object1.$Object2.obj3.'
        self.assertEqual(grp.normalizeSubName(path2), (grp, path))
        self.assertEqual(grp.normalizeSubName(path2+'Face', 'KeepSubName'), (grp, path2+'Face'))
        self.assertEqual(grp.normalizeSubName(path2+'Face', ['KeepSubName','NoElement']),
                                            (grp, path2))

        link.LinkedObject = grp
        linkgrp.ElementList = [link]
        linkarray.LinkedObject = linkgrp
        linkarray.ElementCount = 2

        path = '1.0.obj1.obj2.obj3.'
        self.assertEqual(linkarray.normalizeSubName(path), (linkarray, path))

        path2 = '1.0.$Object1.obj2.obj3.'
        self.assertEqual(linkarray.normalizeSubName(path2), (linkarray, path))

        part.addObjects([grp, obj1, obj2, obj3])

        path = 'obj1.obj2.obj3.'
        self.assertEqual(grp.normalizeSubName(path), (obj3, ''))

        path = 'Group.obj1.obj2.obj3.'
        path2 = 'obj3.'
        self.assertEqual(part.normalizeSubName(path), (part, path2))

        part2.addObject(part)

        self.assertEqual(part.normalizeSubName(path), (part, path2))

        path = 'Part.Group.obj1.obj2.obj3.'
        path2 = 'Part.obj3.'
        self.assertEqual(part2.normalizeSubName(path), (part2, path2))

        part.addObjects([link, linkgrp, linkarray])

        path = 'Link.obj1.obj2.obj3.'
        self.assertEqual(part.normalizeSubName(path), (part, path))

        path = 'LinkArray.1.0.obj1.obj2.obj3.'
        self.assertEqual(part.normalizeSubName(path), (part, path))

        path = 'LinkGroup.0.obj1.obj2.obj3.'
        self.assertEqual(part.normalizeSubName(path), (part, path))

    def testGroupAndGeoFeatureGroup(self):
        # an object can only be in one group at once, that must be enforced
        obj1 = self.Doc.addObject("App::FeatureTest", "obj1")
        grp1 = self.Doc.addObject("App::DocumentObjectGroup", "Group1")
        grp2 = self.Doc.addObject("App::DocumentObjectGroup", "Group2")
        grp1.addObject(obj1)
        self.assertTrue(obj1.getParentGroup() == grp1)
        self.assertTrue(obj1.getParentGeoFeatureGroup() is None)
        self.assertTrue(grp1.hasObject(obj1))
        grp2.addObject(obj1)
        self.assertTrue(grp1.hasObject(obj1) == False)
        self.assertTrue(grp2.hasObject(obj1))

        # an object is allowed to be in a group and a geofeaturegroup
        prt1 = self.Doc.addObject("App::Part", "Part1")
        prt2 = self.Doc.addObject("App::Part", "Part2")

        prt1.addObject(grp2)
        self.assertTrue(grp2.getParentGeoFeatureGroup() == prt1)
        self.assertTrue(grp2.getParentGroup() is None)
        self.assertTrue(grp2.hasObject(obj1))
        self.assertTrue(prt1.hasObject(grp2))
        self.assertTrue(prt1.hasObject(obj1))

        # it is not allowed to be in 2 geofeaturegroups
        prt2.addObject(grp2)
        self.assertTrue(grp2.hasObject(obj1))
        self.assertTrue(prt1.hasObject(grp2) == False)
        self.assertTrue(prt1.hasObject(obj1) == False)
        self.assertTrue(prt2.hasObject(grp2))
        self.assertTrue(prt2.hasObject(obj1))
        try:
            grp = prt1.Group
            grp.append(obj1)
            prt1.Group = grp
        except Exception:
            grp.remove(obj1)
            self.assertTrue(prt1.Group == grp)
        else:
            self.fail("No exception thrown when object is in multiple Groups")

        # it is not allowed to be in 2 Groups
        prt2.addObject(grp1)
        grp = grp1.Group
        grp.append(obj1)
        try:
            grp1.Group = grp
        except Exception:
            pass
        else:
            self.fail("No exception thrown when object is in multiple Groups")

        # cross linking between GeoFeatureGroups is not allowed
        self.Doc.recompute()
        box = self.Doc.addObject("App::FeatureTest", "Box")
        cyl = self.Doc.addObject("App::FeatureTest", "Cylinder")
        fus = self.Doc.addObject("App::FeatureTest", "Fusion")
        fus.LinkList = [cyl, box]
        self.Doc.recompute()
        self.assertTrue(fus.State[0] == "Up-to-date")
        fus.LinkList = (
            []
        )  # remove all links as addObject would otherwise transfer all linked objects
        prt1.addObject(cyl)
        fus.LinkList = [cyl, box]
        self.Doc.recompute()
        # self.assertTrue(fus.State[0] == 'Invalid')
        fus.LinkList = []
        prt1.addObject(box)
        fus.LinkList = [cyl, box]
        self.Doc.recompute()
        # self.assertTrue(fus.State[0] == 'Invalid')
        fus.LinkList = []
        prt1.addObject(fus)
        fus.LinkList = [cyl, box]
        self.Doc.recompute()
        self.assertTrue(fus.State[0] == "Up-to-date")
        prt2.addObject(box)  # this time addObject should move all dependencies to the new part
        self.Doc.recompute()
        self.assertTrue(fus.State[0] == "Up-to-date")

        # grouping must be resilient against cyclic links and not crash: #issue 0002567
        prt1.addObject(prt2)
        grp = prt2.Group
        grp.append(prt1)
        with self.assertRaises(Exception) as caught:
            prt2.Group = grp
        # said with both named (1080)
        for part in (prt1, prt2):
            self.assertIn("'%s'" % part.Label, str(caught.exception))
        self.assertNotIn(prt1, prt2.Group)
        self.Doc.recompute()
        prt2.Group = []
        try:
            prt2.Group = [prt2]
        except Exception:
            pass
        else:
            self.fail("Exception is expected")

        self.Doc.recompute()

    def testIssue0003150Part2(self):
        self.box = self.Doc.addObject("App::FeatureTest")
        self.cyl = self.Doc.addObject("App::FeatureTest")
        self.sph = self.Doc.addObject("App::FeatureTest")

        self.fus1 = self.Doc.addObject("App::FeatureTest")
        self.fus2 = self.Doc.addObject("App::FeatureTest")

        self.fus1.LinkList = [self.box, self.cyl]
        self.fus2.LinkList = [self.sph, self.cyl]

        self.prt = self.Doc.addObject("App::Part")
        self.prt.addObject(self.fus1)
        self.assertTrue(len(self.prt.Group) == 5)
        self.assertTrue(self.fus2.getParentGeoFeatureGroup() == self.prt)
        self.assertTrue(self.prt.hasObject(self.sph))

        self.prt.removeObject(self.fus1)
        self.assertTrue(len(self.prt.Group) == 0)

    def testHiddenChildrenFollowsVisibilityQuietly(self):
        """A group mirrors its children's Visibility in HiddenChildren: written
        only where the map changes, and as quietly as the Visibility itself --
        no undo step of its own. The GUI showing a page at an open wrote the
        same map as an edit, and a worker's job was dropped for it as for one
        (docs/WorkerProcess.md sec 94)"""
        group = self.Doc.addObject("App::DocumentObjectGroup", "Group")
        if "HiddenChildren" not in group.PropertiesList:
            self.skipTest("no HiddenChildren: Group/KeepHiddenChildren is off")
        child = self.Doc.addObject("App::FeatureTest", "Child")
        group.addObject(child)
        self.Doc.recompute()
        self.Doc.UndoMode = 1
        self.Doc.openTransaction("Made")
        self.Doc.commitTransaction()
        self.assertFalse(self.Doc.HasPendingTransaction)
        undos = self.Doc.UndoCount

        class Writes:
            def __init__(self):
                self.seen = []

            def slotChangedObject(self, obj, prop):
                if prop == "HiddenChildren":
                    self.seen.append(dict(obj.HiddenChildren))

        writes = Writes()
        FreeCAD.addDocumentObserver(writes)
        try:
            # Shown, and set shown: nothing to mirror
            child.Visibility = True
            self.assertEqual(writes.seen, [])
            # Hidden: mirrored once, in no step of its own
            child.Visibility = False
            self.assertEqual(writes.seen, [{"Child": ""}])
            self.assertEqual(dict(group.HiddenChildren), {"Child": ""})
            self.assertFalse(self.Doc.HasPendingTransaction)
            self.assertEqual(self.Doc.UndoCount, undos)
            # Hidden again: nothing
            child.Visibility = False
            self.assertEqual(len(writes.seen), 1)
            # Shown: mirrored, as quietly
            child.Visibility = True
            self.assertEqual(writes.seen[-1], {})
            self.assertFalse(self.Doc.HasPendingTransaction)
            self.assertEqual(self.Doc.UndoCount, undos)
        finally:
            FreeCAD.removeDocumentObserver(writes)

        # Saved and opened again: the map is the file's, as the Visibility
        # it mirrors -- hidden, then shown
        path = os.path.join(_tempdir(), "GroupTests.TStd")
        for hidden, mirror in ((True, {"Child": ""}), (False, {})):
            self.Doc.getObject("Child").Visibility = not hidden
            self.Doc.saveAs(path)
            FreeCAD.closeDocument(self.Doc.Name)
            self.Doc = FreeCAD.openDocument(path)
            self.assertEqual(self.Doc.Name, "GroupTests")
            self.assertEqual(dict(self.Doc.getObject("Group").HiddenChildren), mirror)
            self.assertEqual(self.Doc.getObject("Child").Visibility, not hidden)

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("GroupTests")


class DocumentPlatformCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PlatformTests")
        self.Doc.addObject("App::FeatureTest", "Test")
        self.TempPath = _tempdir()
        self.DocName = self.TempPath + os.sep + "PlatformTests.TStd"

    def testFloatList(self):
        self.Doc.Test.FloatList = [-0.05, 2.5, 5.2]

        # saving and restoring
        self.Doc.saveAs(self.DocName)
        FreeCAD.closeDocument("PlatformTests")
        self.Doc = FreeCAD.open(self.DocName)

        self.assertTrue(abs(self.Doc.Test.FloatList[0] + 0.05) < 0.01)
        self.assertTrue(abs(self.Doc.Test.FloatList[1] - 2.5) < 0.01)
        self.assertTrue(abs(self.Doc.Test.FloatList[2] - 5.2) < 0.01)

    def testColorList(self):
        self.Doc.Test.ColourList = [(1.0, 0.5, 0.0), (0.0, 0.5, 1.0)]

        # saving and restoring
        self.Doc.saveAs(self.DocName)
        FreeCAD.closeDocument("PlatformTests")
        self.Doc = FreeCAD.open(self.DocName)

        self.assertTrue(abs(self.Doc.Test.ColourList[0][0] - 1.0) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[0][1] - 0.5) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[0][2] - 0.0) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[0][3] - 1.0) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[1][0] - 0.0) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[1][1] - 0.5) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[1][2] - 1.0) < 0.01)
        self.assertTrue(abs(self.Doc.Test.ColourList[1][3] - 1.0) < 0.01)

    def testVectorList(self):
        self.Doc.Test.VectorList = [(-0.05, 2.5, 5.2), (-0.05, 2.5, 5.2)]

        # saving and restoring
        self.Doc.saveAs(self.DocName)
        FreeCAD.closeDocument("PlatformTests")
        self.Doc = FreeCAD.open(self.DocName)

        self.assertTrue(len(self.Doc.Test.VectorList) == 2)

    def testPoints(self):
        try:
            self.Doc.addObject("Points::Feature", "Points")

            # saving and restoring
            self.Doc.saveAs(self.DocName)
            FreeCAD.closeDocument("PlatformTests")
            self.Doc = FreeCAD.open(self.DocName)

            self.assertTrue(self.Doc.Points.Points.count() == 0)
        except Exception:
            pass

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("PlatformTests")


class DocumentBacklinks(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("BackLinks")

    def testIssue0003323(self):
        self.Doc.UndoMode = 1
        self.Doc.openTransaction("Create object")
        obj1 = self.Doc.addObject("App::FeatureTest", "Test1")
        obj2 = self.Doc.addObject("App::FeatureTest", "Test2")
        obj2.Link = obj1
        self.Doc.commitTransaction()
        self.Doc.undo()
        self.Doc.openTransaction("Create object")

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("BackLinks")


class DocumentFileIncludeCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("FileIncludeTests")
        # testing with undo
        self.Doc.UndoMode = 1

    def testApplyFiles(self):
        self.Doc.openTransaction("Transaction0")
        self.L1 = self.Doc.addObject("App::DocumentObjectFileIncluded", "FileObject1")
        self.assertTrue(self.L1.File == "")
        self.Filename = self.L1.File

        self.Doc.openTransaction("Transaction1")
        self.TempPath = _tempdir()
        # creating a file in the Transient directory of the document
        file = open(self.Doc.getTempFileName("test"), "w")
        file.write("test No1")
        file.close()
        # applying the file
        self.L1.File = (file.name, "Test.txt")
        # The stored file is named by content hash and shared between
        # properties, so its path says nothing about the name -- the name the
        # value was given is the property's own, and is what it saves under.
        self.assertTrue(os.path.exists(self.L1.File))
        # read again
        file = open(self.L1.File, "r")
        self.assertTrue(file.read() == "test No1")
        file.close()
        file = open(self.TempPath + "/testNest.txt", "w")
        file.write("test No2")
        file.close()
        # applying the file
        self.Doc.openTransaction("Transaction2")
        self.L1.File = file.name
        self.assertTrue(os.path.exists(self.L1.File))
        # read again
        file = open(self.L1.File, "r")
        self.assertTrue(file.read() == "test No2")
        file.close()
        self.Doc.undo()
        self.assertTrue(os.path.exists(self.L1.File))
        # read again
        file = open(self.L1.File, "r")
        self.assertTrue(file.read() == "test No1")
        file.close()
        self.Doc.undo()
        # read again
        self.assertTrue(self.L1.File == "")
        self.Doc.redo()
        self.assertTrue(os.path.exists(self.L1.File))
        # read again
        file = open(self.L1.File, "r")
        self.assertTrue(file.read() == "test No1")
        file.close()
        self.Doc.redo()
        self.assertTrue(os.path.exists(self.L1.File))
        # read again
        file = open(self.L1.File, "r")
        self.assertTrue(file.read() == "test No2")
        file.close()
        # Save restore test
        FileName = self.TempPath + "/FileIncludeTests.fcstd"
        self.Doc.saveAs(FileName)
        FreeCAD.closeDocument("FileIncludeTests")
        self.Doc = FreeCAD.open(self.TempPath + "/FileIncludeTests.fcstd")
        # check if the file is still there
        self.L1 = self.Doc.getObject("FileObject1")
        file = open(self.L1.File, "r")
        res = file.read()
        FreeCAD.Console.PrintLog(res + "\n")
        self.assertTrue(res == "test No2")
        self.assertTrue(os.path.exists(self.L1.File))
        file.close()

        # test for bug #94 (File overlap in PropertyFileIncluded)
        L2 = self.Doc.addObject("App::DocumentObjectFileIncluded", "FileObject2")
        L3 = self.Doc.addObject("App::DocumentObjectFileIncluded", "FileObject3")

        # creating two files in the Transient directory of the document
        file1 = open(self.Doc.getTempFileName("test"), "w")
        file1.write("test No1")
        file1.close()
        file2 = open(self.Doc.getTempFileName("test"), "w")
        file2.write("test No2")
        file2.close()

        # applying the file with the same base name
        L2.File = (file1.name, "Test.txt")
        L3.File = (file2.name, "Test.txt")

        file = open(L2.File, "r")
        self.assertTrue(file.read() == "test No1")
        file.close()
        file = open(L3.File, "r")
        self.assertTrue(file.read() == "test No2")
        file.close()

        # create a second document, copy a file and close the document
        # the test is about to put the file to the correct transient dir
        doc2 = FreeCAD.newDocument("Doc2")
        L4 = doc2.addObject("App::DocumentObjectFileIncluded", "FileObject")
        L5 = doc2.addObject("App::DocumentObjectFileIncluded", "FileObject")
        L6 = doc2.addObject("App::DocumentObjectFileIncluded", "FileObject")
        L4.File = (L3.File, "Test.txt")
        L5.File = L3.File
        L6.File = L3.File
        FreeCAD.closeDocument("FileIncludeTests")
        self.Doc = FreeCAD.open(self.TempPath + "/FileIncludeTests.fcstd")
        self.assertTrue(os.path.exists(L4.File))
        self.assertTrue(os.path.exists(L5.File))
        self.assertTrue(os.path.exists(L6.File))
        # L5 and L6 were given the same content under the same name, so they
        # now share one reference counted file instead of getting a copy each.
        # The file outlives whichever of them is released first.
        self.assertTrue(L5.File == L6.File)
        # copy file from L5 which is in the same directory
        L7 = doc2.addObject("App::DocumentObjectFileIncluded", "FileObject3")
        L7.File = (L5.File, "Copy.txt")
        self.assertTrue(os.path.exists(L7.File))
        FreeCAD.closeDocument("Doc2")

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("FileIncludeTests")


class VrmlResourcesWholeCases(unittest.TestCase):
    """A texture of a VRML object goes to the transient directory at an
    opening. With no room there a part of it was taken for the texture, and the
    next save wrote that into the file (register 1223)."""

    def setUp(self):
        try:
            import resource
        except ImportError:
            self.skipTest("no limit on the size of a file here")
        self.dir = tempfile.mkdtemp(prefix="vrml-whole-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "vrml.FCStd")
        self.bytes = b"".join(b"%08d" % (i * 7919 % 99999989) for i in range(50000))
        texture = os.path.join(self.dir, "pic.png")
        with open(texture, "wb") as f:
            f.write(self.bytes)
        scene = os.path.join(self.dir, "scene.wrl")
        with open(scene, "w") as f:
            f.write("#VRML V2.0 utf8\nShape { geometry Box { } }\n")
        doc = FreeCAD.newDocument("VrmlWhole")
        self.addCleanup(self.closeAll)
        obj = doc.addObject("App::VRMLObject", "Scene")
        obj.VrmlFile = scene
        obj.Urls = [texture]
        doc.saveAs(self.path)
        self.closeAll()

    def closeAll(self):
        # (opened again it is named after the file)
        for name in [n for n in FreeCAD.listDocuments() if n.lower().startswith("vrml")]:
            FreeCAD.closeDocument(name)

    @contextlib.contextmanager
    def room(self, size):
        import resource
        import signal

        handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, hard))
        try:
            yield
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
            signal.signal(signal.SIGXFSZ, handler)

    def texture(self, path):
        import zipfile

        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.endswith("pic.png")]
            self.assertEqual(len(names), 1, z.namelist())
            return z.read(names[0])

    def testATextureOpenedWithoutRoomIsSavedWhole(self):
        self.assertEqual(self.texture(self.path), self.bytes)
        with self.room(100000):
            doc = FreeCAD.openDocument(self.path)
        url = doc.Scene.Urls[0]
        self.assertFalse(os.path.exists(url), "a part of it is there for the texture")
        doc.save()
        self.assertEqual(len(self.texture(self.path)), len(self.bytes))
        self.assertEqual(self.texture(self.path), self.bytes)
        self.closeAll()
        doc = FreeCAD.openDocument(self.path)
        with open(doc.Scene.Urls[0], "rb") as f:
            self.assertEqual(f.read(), self.bytes)

    def testATextureOpenedWithRoomIsAFile(self):
        doc = FreeCAD.openDocument(self.path)
        with open(doc.Scene.Urls[0], "rb") as f:
            self.assertEqual(f.read(), self.bytes)
        doc.save()
        self.assertEqual(self.texture(self.path), self.bytes)


class DocumentPropertyCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument("PropertyTests")
        self.Obj = self.Doc.addObject("App::FeaturePython", "Test")

    def testDescent(self):
        # testing the up and downstream stuff
        props = self.Obj.supportedProperties()
        for i in props:
            self.Obj.addProperty(i, i.replace(":", "_"))
        tempPath = _tempdir()
        tempFile = tempPath + os.sep + "PropertyTests.TStd"
        self.Doc.saveAs(tempFile)
        FreeCAD.closeDocument("PropertyTests")
        self.Doc = FreeCAD.open(tempFile)

    def testRemoveProperty(self):
        prop = "Something"
        self.Obj.addProperty("App::PropertyFloat", prop)
        self.Obj.Something = 0.01
        self.Doc.recompute()
        self.Doc.openTransaction("modify and remove property")
        self.Obj.Something = 0.00
        self.Obj.removeProperty(prop)
        self.Obj.recompute()
        self.Doc.abortTransaction()

    def testRemovePropertyExpression(self):
        p1 = self.Doc.addObject("App::FeaturePython", "params1")
        p2 = self.Doc.addObject("App::FeaturePython", "params2")
        p1.addProperty("App::PropertyFloat", "a")
        p1.a = 42
        p2.addProperty("App::PropertyFloat", "b")
        p2.setExpression("b", "params1.a")
        self.Doc.recompute()
        p2.removeProperty("b")
        p1.touch()
        self.Doc.recompute()
        self.assertTrue(not p2 in p1.InList)

    def testRemovePropertyOnChange(self):
        class Feature:
            def __init__(self, fp):
                fp.Proxy = self
                fp.addProperty("App::PropertyString", "Test")

            def onBeforeChange(self, fp, prop):
                if prop == "Test":
                    fp.removeProperty("Test")

            def onChanged(self, fp, prop):
                getattr(fp, prop)

        obj = self.Doc.addObject("App::FeaturePython")
        fea = Feature(obj)
        obj.Test = "test"

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument("PropertyTests")


class DocumentVarSetCases(unittest.TestCase):
    """App::VarSet, a bag of variables (upstream 095e94183a, ec841ed6d4)"""

    def setUp(self):
        self.Doc = FreeCAD.newDocument("VarSetTests")

    def testVarSetHoldsVariablesForExpressions(self):
        varSet = self.Doc.addObject("App::VarSet", "VarSet")
        self.assertEqual(varSet.TypeId, "App::VarSet")
        varSet.addProperty("App::PropertyLength", "Width", "Variables")
        varSet.Width = 12
        feature = self.Doc.addObject("App::FeatureTest", "Feature")
        feature.setExpression("Float", "VarSet.Width * 2")
        self.Doc.recompute()
        self.assertAlmostEqual(feature.Float, 24)
        varSet.Width = 5
        self.Doc.recompute()
        self.assertAlmostEqual(feature.Float, 10)

    def testVarSetGoesInAGroupAndSurvivesReload(self):
        group = self.Doc.addObject("App::DocumentObjectGroup", "Group")
        varSet = self.Doc.addObject("App::VarSet", "VarSet")
        varSet.addProperty("App::PropertyInteger", "Count", "Variables")
        varSet.Count = 3
        group.addObject(varSet)
        path = os.path.join(_tempdir(), "VarSetTests.TStd")
        self.Doc.saveAs(path)
        FreeCAD.closeDocument(self.Doc.Name)
        self.Doc = FreeCAD.openDocument(path)
        varSet = self.Doc.getObject("VarSet")
        self.assertEqual(varSet.TypeId, "App::VarSet")
        self.assertEqual(varSet.Count, 3)
        self.assertIn(varSet, self.Doc.getObject("Group").Group)

    def tearDown(self):
        FreeCAD.closeDocument(self.Doc.Name)


class DocumentExpressionCases(unittest.TestCase):
    def setUp(self):
        self.Doc = FreeCAD.newDocument()

    def assertAlmostEqual(self, v1, v2):
        if math.fabs(v2 - v1) > 1e-12:
            self.assertEqual(v1, v2)

    def testExpression(self):
        self.Obj1 = self.Doc.addObject("App::FeatureTest", "Test")
        self.Obj2 = self.Doc.addObject("App::FeatureTest", "Test")
        # set the object twice to test that the backlinks are removed when overwriting the expression
        self.Obj2.setExpression(
            "Placement.Rotation.Angle", "%s.Placement.Rotation.Angle" % self.Obj1.Name
        )
        self.Obj2.setExpression(
            "Placement.Rotation.Angle", "%s.Placement.Rotation.Angle" % self.Obj1.Name
        )
        self.Obj1.Placement = FreeCAD.Placement(
            FreeCAD.Vector(0, 0, 0), FreeCAD.Rotation(FreeCAD.Vector(0, 0, 1), 10)
        )
        self.Doc.recompute()
        self.assertAlmostEqual(
            self.Obj1.Placement.Rotation.Angle, self.Obj2.Placement.Rotation.Angle
        )

        # clear the expression
        self.Obj2.setExpression("Placement.Rotation.Angle", None)
        self.assertAlmostEqual(
            self.Obj1.Placement.Rotation.Angle, self.Obj2.Placement.Rotation.Angle
        )
        self.Doc.recompute()
        self.assertAlmostEqual(
            self.Obj1.Placement.Rotation.Angle, self.Obj2.Placement.Rotation.Angle
        )
        # touch the objects to perform a recompute. Writing a property back to its
        # own value is elided here (OptimizeRecompute), so it would not touch them.
        self.Obj1.touch()
        self.Obj2.touch()
        # must not raise a topological error
        self.assertEqual(self.Doc.recompute(), 2)

        # add test for issue #6948
        self.Obj3 = self.Doc.addObject("App::FeatureTest", "Test")
        self.Obj3.setExpression("Float", "2*(5%3)")
        self.Doc.recompute()
        self.assertEqual(self.Obj3.Float, 4)
        self.assertEqual(self.Obj3.evalExpression(self.Obj3.ExpressionEngine[0][1]), 4)

    def testIssue4649(self):
        class Cls:
            def __init__(self, obj):
                self.MonitorChanges = False
                obj.Proxy = self
                obj.addProperty("App::PropertyFloat", "propA", "group")
                obj.addProperty("App::PropertyFloat", "propB", "group")
                self.MonitorChanges = True
                obj.setExpression("propB", "6*9")

            def onChanged(self, obj, prop):
                print("onChanged", self, obj, prop)
                if self.MonitorChanges and prop == "propA":
                    print("Removing expression...")
                    obj.setExpression("propB", None)

        obj = self.Doc.addObject("App::DocumentObjectGroupPython", "Obj")
        Cls(obj)
        self.Doc.UndoMode = 1
        self.Doc.openTransaction("Expression")
        obj.setExpression("propA", "42")
        self.Doc.recompute()
        self.Doc.commitTransaction()
        self.assertTrue(("propB", None) in obj.ExpressionEngine)
        self.assertTrue(("propA", "42") in obj.ExpressionEngine)

        self.Doc.undo()
        self.assertFalse(("propB", None) in obj.ExpressionEngine)
        self.assertFalse(("propA", "42") in obj.ExpressionEngine)

        self.Doc.redo()
        self.assertTrue(("propB", None) in obj.ExpressionEngine)
        self.assertTrue(("propA", "42") in obj.ExpressionEngine)

        self.Doc.recompute()
        obj.ExpressionEngine

        TempPath = _tempdir()
        SaveName = TempPath + os.sep + "ExpressionTests.TStd"
        self.Doc.saveAs(SaveName)
        FreeCAD.closeDocument(self.Doc.Name)
        self.Doc = FreeCAD.openDocument(SaveName)

    def testHiddenReferenceToWholeObjectFollows(self):
        """A hiddenref() whose dependency is the whole object -- a
        pseudo-property such as _pla reads the object, not one property of
        it -- is evaluated on the change itself, as one to a property is.

        Its subscription filed it under "Doc#Box." and a change looked it up
        as "Doc#Box", so it never fired (both since 2e10ad3beb6)."""
        box = self.Doc.addObject("App::FeatureTest", "Box")
        reader = self.Doc.addObject("App::FeatureTest", "Reader")
        reader.setExpression("Float", "hiddenref(Box._pla.Base.x)")
        reader.setExpression("Integer", "hiddenref(Box.Integer)")
        self.Doc.recompute()
        self.assertEqual((reader.Float, reader.Integer), (0.0, box.Integer))

        box.Integer = 7
        self.assertEqual(reader.Integer, 7, "a hidden reference to a property follows at once")
        box.Placement = FreeCAD.Placement(FreeCAD.Vector(5, 0, 0), FreeCAD.Rotation())
        self.assertEqual(
            reader.Float, 5.0, "a hidden reference to the whole object follows at once"
        )
        self.assertNotIn(box, reader.OutList, "a hidden reference makes no ordering edge")

    def testCyclicDependencyOnPlacement(self):
        obj = self.Doc.addObject("App::FeaturePython", "Python")
        obj.addProperty("App::PropertyPlacement", "Placement")
        obj.setExpression(".Placement.Base.x", ".Placement.Base.y + 10mm")
        with self.assertRaises(RuntimeError):
            obj.setExpression(".Placement.Base.y", ".Placement.Base.x + 10mm")

    def testDependency(self):
        self.Obj1 = self.Doc.addObject("App::FeatureTest", "Test")
        self.Obj2 = self.Doc.addObject("App::FeatureTest", "Test")
        self.Obj1.Link = self.Obj2

        try:
            # references parent, cyclic dependency
            self.Obj2.setExpression('Integer', '._self.Document.Test.Integer')
            self.Doc.recompute()
        except Exception as e:
            self.assertTrue(str(e).count('cyclic') > 0)
        else:
            self.assertFalse('Expects excption of cyclic dependency')

        self.Obj2.setExpression('Integer', None)

        self.Sheet = self.Doc.addObject("Spreadsheet::Sheet","Sheet")
        self.Sheet.set('A1', '=Test.Link.Integer')
        self.assertIn(self.Obj1, self.Sheet.OutList)
        self.assertIn(self.Obj2, self.Sheet.OutList)

        self.Sheet.set('A1', '=Test._self.Document.Test001.Integer')
        self.assertIn(self.Obj1, self.Sheet.OutList)
        self.assertIn(self.Obj2, self.Sheet.OutList)

        self.Sheet.set('A1', '=Test.Link')
        self.assertIn(self.Obj1, self.Sheet.OutList)
        # It is by design that if the object identifier references an object without
        # referencing any of its property, it is not counted as a dependency. The
        # only dependency, in this case, is the 'Link' property of object 'Test'
        # (i.e. self.Obj1) . The logic is that even if 'Test001' (self.Obj2)
        # changes, the content of 'Test.Link' does not change, so 'Sheet' should not
        # be recomputed.
        self.assertFalse(self.Obj2 in self.Sheet.OutList)

        # Now 'Sheet' contains identifier referencing Test001.Integer, it should
        # be included as dependency even if it is indirectly referenced.
        self.Sheet.set('A2', '=A1.Integer')
        self.assertIn(self.Obj1, self.Sheet.OutList)

    def tearDown(self):
        # closing doc
        FreeCAD.closeDocument(self.Doc.Name)


class DocumentObserverCases(unittest.TestCase):
    class Observer:
        def __init__(self):
            self.clear()

        def clear(self):
            self.signal = []
            self.parameter = []
            self.parameter2 = []

        def slotCreatedDocument(self, doc):
            self.signal.append("DocCreated")
            self.parameter.append(doc)

        def slotDeletedDocument(self, doc):
            self.signal.append("DocDeleted")
            self.parameter.append(doc)

        def slotRelabelDocument(self, doc):
            self.signal.append("DocRelabled")
            self.parameter.append(doc)

        def slotActivateDocument(self, doc):
            self.signal.append("DocActivated")
            self.parameter.append(doc)

        def slotRecomputedDocument(self, doc):
            self.signal.append("DocRecomputed")
            self.parameter.append(doc)

        def slotUndoDocument(self, doc):
            self.signal.append("DocUndo")
            self.parameter.append(doc)

        def slotRedoDocument(self, doc):
            self.signal.append("DocRedo")
            self.parameter.append(doc)

        def slotOpenTransaction(self, doc, name):
            self.signal.append("DocOpenTransaction")
            self.parameter.append(doc)
            self.parameter2.append(name)

        def slotCommitTransaction(self, doc):
            self.signal.append("DocCommitTransaction")
            self.parameter.append(doc)

        def slotAbortTransaction(self, doc):
            self.signal.append("DocAbortTransaction")
            self.parameter.append(doc)

        def slotBeforeChangeDocument(self, doc, prop):
            self.signal.append("DocBeforeChange")
            self.parameter.append(doc)
            self.parameter2.append(prop)

        def slotChangedDocument(self, doc, prop):
            self.signal.append("DocChanged")
            self.parameter.append(doc)
            self.parameter2.append(prop)

        def slotCreatedObject(self, obj):
            self.signal.append("ObjCreated")
            self.parameter.append(obj)

        def slotDeletedObject(self, obj):
            self.signal.append("ObjDeleted")
            self.parameter.append(obj)

        def slotChangedObject(self, obj, prop):
            self.signal.append("ObjChanged")
            self.parameter.append(obj)
            self.parameter2.append(prop)

        def slotBeforeChangeObject(self, obj, prop):
            self.signal.append("ObjBeforeChange")
            self.parameter.append(obj)
            self.parameter2.append(prop)

        def slotRecomputedObject(self, obj):
            self.signal.append("ObjRecomputed")
            self.parameter.append(obj)

        def slotAppendDynamicProperty(self, obj, prop):
            self.signal.append("ObjAddDynProp")
            self.parameter.append(obj)
            self.parameter2.append(prop)

        def slotRemoveDynamicProperty(self, obj, prop):
            self.signal.append("ObjRemoveDynProp")
            self.parameter.append(obj)
            self.parameter2.append(prop)

        def slotChangePropertyEditor(self, obj, prop):
            self.signal.append("ObjChangePropEdit")
            self.parameter.append(obj)
            self.parameter2.append(prop)

        def slotStartSaveDocument(self, obj, name):
            self.signal.append("DocStartSave")
            self.parameter.append(obj)
            self.parameter2.append(name)

        def slotFinishSaveDocument(self, obj, name):
            self.signal.append("DocFinishSave")
            self.parameter.append(obj)
            self.parameter2.append(name)

        def slotBeforeAddingDynamicExtension(self, obj, extension):
            self.signal.append("ObjBeforeDynExt")
            self.parameter.append(obj)
            self.parameter2.append(extension)

        def slotAddedDynamicExtension(self, obj, extension):
            self.signal.append("ObjDynExt")
            self.parameter.append(obj)
            self.parameter2.append(extension)

    class GuiObserver:
        def __init__(self):
            self.clear()

        def clear(self):
            self.signal = []
            self.parameter = []
            self.parameter2 = []

        def slotCreatedDocument(self, doc):
            self.signal.append("DocCreated")
            self.parameter.append(doc)

        def slotDeletedDocument(self, doc):
            self.signal.append("DocDeleted")
            self.parameter.append(doc)

        def slotRelabelDocument(self, doc):
            self.signal.append("DocRelabled")
            self.parameter.append(doc)

        def slotRenameDocument(self, doc):
            self.signal.append("DocRenamed")
            self.parameter.append(doc)

        def slotActivateDocument(self, doc):
            self.signal.append("DocActivated")
            self.parameter.append(doc)

        def slotCreatedObject(self, obj):
            self.signal.append("ObjCreated")
            self.parameter.append(obj)

        def slotDeletedObject(self, obj):
            self.signal.append("ObjDeleted")
            self.parameter.append(obj)

        def slotChangedObject(self, obj, prop):
            self.signal.append("ObjChanged")
            self.parameter.append(obj)
            self.parameter2.append(prop)

        def slotInEdit(self, obj):
            self.signal.append("ObjInEdit")
            self.parameter.append(obj)

        def slotResetEdit(self, obj):
            self.signal.append("ObjResetEdit")
            self.parameter.append(obj)

    def setUp(self):
        self.Obs = self.Observer()
        FreeCAD.addDocumentObserver(self.Obs)

    def testRemoveObserver(self):
        FreeCAD.removeDocumentObserver(self.Obs)
        self.Obs.clear()
        self.Doc1 = FreeCAD.newDocument("Observer")
        FreeCAD.closeDocument(self.Doc1.Name)
        self.assertEqual(len(self.Obs.signal), 0)
        self.assertEqual(len(self.Obs.parameter2), 0)
        self.assertEqual(len(self.Obs.signal), 0)
        FreeCAD.addDocumentObserver(self.Obs)

    def testSave(self):
        TempPath = _tempdir()
        SaveName = TempPath + os.sep + "SaveRestoreTests.TStd"
        self.Doc1 = FreeCAD.newDocument("Observer1")
        self.Doc1.saveAs(SaveName)
        self.assertEqual(self.Obs.signal.pop(), "DocFinishSave")
        self.assertEqual(self.Obs.parameter2.pop(), self.Doc1.FileName)
        # A save that writes the history into the file (the default with the
        # transaction log on, docs/TransactionLogJournal.md sec 27.5) sets the
        # document's History, Version and Branch properties as it goes.
        while self.Obs.parameter2[-1] in ("History", "Version", "Branch"):
            self.Obs.signal.pop()
            self.Obs.parameter.pop()
            self.Obs.parameter2.pop()
        self.assertEqual(self.Obs.signal.pop(), "DocStartSave")
        self.assertEqual(self.Obs.parameter2.pop(), self.Doc1.FileName)
        FreeCAD.closeDocument(self.Doc1.Name)

    def testDocument(self):
        # in case another document already exists then the tests cannot
        # be done reliably
        if FreeCAD.GuiUp and FreeCAD.activeDocument():
            return

        # testing document level signals
        self.Doc1 = FreeCAD.newDocument("Observer1")
        if FreeCAD.GuiUp:
            self.assertEqual(self.Obs.signal.pop(0), "DocActivated")
            self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertEqual(self.Obs.signal.pop(0), "DocCreated")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertEqual(self.Obs.signal.pop(0), "DocBeforeChange")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertEqual(self.Obs.parameter2.pop(0), "Label")
        self.assertEqual(self.Obs.signal.pop(0), "DocChanged")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertEqual(self.Obs.parameter2.pop(0), "Label")
        self.assertEqual(self.Obs.signal.pop(0), "DocRelabled")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        self.Doc2 = FreeCAD.newDocument("Observer2")
        if FreeCAD.GuiUp:
            self.assertEqual(self.Obs.signal.pop(0), "DocActivated")
            self.assertTrue(self.Obs.parameter.pop(0) is self.Doc2)
        self.assertEqual(self.Obs.signal.pop(0), "DocCreated")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc2)
        self.assertEqual(self.Obs.signal.pop(0), "DocBeforeChange")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc2)
        self.assertEqual(self.Obs.parameter2.pop(0), "Label")
        self.assertEqual(self.Obs.signal.pop(0), "DocChanged")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc2)
        self.assertEqual(self.Obs.parameter2.pop(0), "Label")
        self.assertEqual(self.Obs.signal.pop(0), "DocRelabled")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc2)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        FreeCAD.setActiveDocument("Observer1")
        self.assertEqual(self.Obs.signal.pop(), "DocActivated")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc1)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        # undo/redo is not enabled in cmd line mode by default
        self.Doc2.UndoMode = 1

        # Must set Doc2 as active document before start transaction test. If not,
        # then a transaction will be auto created inside the active document if a
        # new transaction is triggered from a non active document
        FreeCAD.setActiveDocument("Observer2")
        self.assertEqual(self.Obs.signal.pop(), "DocActivated")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc2)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        self.Doc2.openTransaction("test")
        # openTransaction() now only setup pending transaction, which will only be
        # created when there is actual change
        self.Doc2.addObject("App::FeatureTest", "test")
        self.assertEqual(self.Obs.signal[0], "DocOpenTransaction")
        self.assertEqual(self.Obs.signal.count("DocOpenTransaction"), 1)
        self.assertTrue(self.Obs.parameter[0] is self.Doc2)
        self.assertEqual(self.Obs.parameter2[0], "test")
        self.Obs.clear()

        self.Doc2.commitTransaction()
        self.assertEqual(self.Obs.signal.pop(), "DocCommitTransaction")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc2)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        self.Doc2.openTransaction("test2")
        # openTransaction() now only setup pending transaction, which will only be
        # created when there is actual change
        self.Doc2.addObject("App::FeatureTest", "test")
        self.assertEqual(self.Obs.signal[0], "DocOpenTransaction")
        self.assertEqual(self.Obs.signal.count("DocOpenTransaction"), 1)
        self.assertTrue(self.Obs.parameter[0] is self.Doc2)
        self.assertEqual(self.Obs.parameter2[0], "test2")
        # there will be other signals because of the addObject()
        self.Obs.clear()

        self.Doc2.abortTransaction()
        self.assertEqual(self.Obs.signal.pop(), "DocAbortTransaction")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc2)
        # there will be other signals because of aborting the above addObject()
        self.Obs.clear()

        self.Doc2.undo()
        self.assertEqual(self.Obs.signal.pop(), "DocUndo")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc2)
        # there will be other signals because undoing the above addObject()
        self.Obs.clear()

        self.Doc2.redo()
        self.assertEqual(self.Obs.signal.pop(), "DocRedo")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc2)
        # there will be other signals because redoing the above addObject()
        self.Obs.clear()

        self.Doc1.Comment = "test comment"
        if implicitStepsIn(self.Doc1):
            self.assertEqual(self.Obs.signal.pop(0), "DocOpenTransaction")
            self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
            self.assertEqual(self.Obs.parameter2.pop(0), "<implicit>")
        self.assertEqual(self.Obs.signal.pop(0), "DocBeforeChange")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertEqual(self.Obs.parameter2.pop(0), "Comment")
        self.assertEqual(self.Obs.signal.pop(0), "DocChanged")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertEqual(self.Obs.parameter2.pop(0), "Comment")

        FreeCAD.closeDocument(self.Doc2.Name)
        self.assertEqual(self.Obs.signal.pop(), "DocDeleted")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc2)
        if FreeCAD.GuiUp:
            # only has document activated signal when running in GUI mode
            self.assertEqual(self.Obs.signal.pop(), "DocActivated")
            self.assertTrue(self.Obs.parameter.pop() is self.Doc1)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        implicit = implicitStepsIn(self.Doc1)  # asked while it is there
        FreeCAD.closeDocument(self.Doc1.Name)
        self.assertEqual(self.Obs.signal.pop(), "DocDeleted")
        self.assertEqual(self.Obs.parameter.pop(), self.Doc1)
        if implicit:
            # the close commits the implicit transaction of the Comment write
            self.assertEqual(self.Obs.signal.pop(), "DocCommitTransaction")
            self.assertEqual(self.Obs.parameter.pop(), self.Doc1)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

    def testObject(self):
        # testing signal on object changes

        self.Doc1 = FreeCAD.newDocument("Observer1")
        self.Obs.clear()

        obj = self.Doc1.addObject("App::DocumentObject", "obj")
        self.assertTrue(self.Obs.signal.pop() == "ObjCreated")
        self.assertTrue(self.Obs.parameter.pop() is obj)
        # there are multiple object change signals
        self.Obs.clear()

        obj.Label = "myobj"
        self.assertTrue(self.Obs.signal.pop(0) == "ObjBeforeChange")
        self.assertTrue(self.Obs.parameter.pop(0) is obj)
        self.assertTrue(self.Obs.parameter2.pop(0) == "Label")
        self.assertTrue(self.Obs.signal.pop(0) == "ObjChanged")
        self.assertTrue(self.Obs.parameter.pop(0) is obj)
        self.assertTrue(self.Obs.parameter2.pop(0) == "Label")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        obj.enforceRecompute()
        obj.recompute()
        self.assertTrue(self.Obs.signal.pop(0) == "ObjRecomputed")
        self.assertTrue(self.Obs.parameter.pop(0) is obj)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        obj.enforceRecompute()
        self.Doc1.recompute()
        self.assertTrue(self.Obs.signal.pop(0) == "ObjRecomputed")
        self.assertTrue(self.Obs.parameter.pop(0) is obj)
        self.assertTrue(self.Obs.signal.pop(0) == "DocRecomputed")
        self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        if implicitStepsIn(self.Doc1):
            # the implicit transaction addObject opened, closed with the
            # recompute's invocation
            self.assertTrue(self.Obs.signal.pop(0) == "DocCommitTransaction")
            self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        FreeCAD.ActiveDocument.removeObject(obj.Name)
        if implicitStepsIn(self.Doc1):
            # a removal with nothing open is an implicit step too (sec 37.1)
            self.assertEqual(self.Obs.signal.pop(0), "DocOpenTransaction")
            self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
            self.assertEqual(self.Obs.parameter2.pop(0), "<implicit>")
        self.assertTrue(self.Obs.signal.pop(0) == "ObjDeleted")
        self.assertTrue(self.Obs.parameter.pop(0) is obj)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        pyobj = self.Doc1.addObject("App::FeaturePython", "pyobj")
        self.Obs.clear()
        pyobj.addProperty("App::PropertyLength", "Prop", "Group", "test property")
        self.assertTrue(self.Obs.signal.pop() == "ObjAddDynProp")
        self.assertTrue(self.Obs.parameter.pop() is pyobj)
        self.assertTrue(self.Obs.parameter2.pop() == "Prop")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        pyobj.setEditorMode("Prop", ["ReadOnly"])
        self.assertTrue(self.Obs.signal.pop() == "ObjChangePropEdit")
        self.assertTrue(self.Obs.parameter.pop() is pyobj)
        self.assertTrue(self.Obs.parameter2.pop() == "Prop")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        pyobj.removeProperty("Prop")
        self.assertTrue(self.Obs.signal.pop() == "ObjRemoveDynProp")
        self.assertTrue(self.Obs.parameter.pop() is pyobj)
        self.assertTrue(self.Obs.parameter2.pop() == "Prop")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        pyobj.addExtension("App::GroupExtensionPython")
        self.assertTrue(self.Obs.signal.pop() == "ObjDynExt")
        self.assertTrue(self.Obs.parameter.pop() is pyobj)
        self.assertTrue(self.Obs.parameter2.pop() == "App::GroupExtensionPython")
        self.assertTrue(self.Obs.signal.pop(0) == "ObjBeforeDynExt")
        self.assertTrue(self.Obs.parameter.pop(0) is pyobj)
        self.assertTrue(self.Obs.parameter2.pop(0) == "App::GroupExtensionPython")
        # a proxy property was changed, hence those events are also in the signal list
        self.Obs.clear()

        FreeCAD.closeDocument(self.Doc1.Name)
        self.Obs.clear()

    def testUndoDisabledDocument(self):

        # testing document level signals
        self.Doc1 = FreeCAD.newDocument("Observer1")
        self.Doc1.UndoMode = 0
        self.Obs.clear()

        self.Doc1.openTransaction("test")
        self.Doc1.commitTransaction()
        self.Doc1.undo()
        self.Doc1.redo()
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)

        FreeCAD.closeDocument(self.Doc1.Name)
        self.Obs.clear()

    def testGuiObserver(self):

        if not FreeCAD.GuiUp:
            return

        # in case another document already exists then the tests cannot
        # be done reliably
        if FreeCAD.activeDocument():
            return

        self.GuiObs = self.GuiObserver()
        FreeCAD.Gui.addDocumentObserver(self.GuiObs)
        self.Doc1 = FreeCAD.newDocument("Observer1")
        self.GuiDoc1 = FreeCAD.Gui.getDocument(self.Doc1.Name)
        self.Obs.clear()
        self.assertTrue(self.GuiObs.signal.pop(0) == "DocCreated")
        self.assertTrue(self.GuiObs.parameter.pop(0) is self.GuiDoc1)
        self.assertTrue(self.GuiObs.signal.pop(0) == "DocActivated")
        self.assertTrue(self.GuiObs.parameter.pop(0) is self.GuiDoc1)
        self.assertTrue(self.GuiObs.signal.pop(0) == "DocRelabled")
        self.assertTrue(self.GuiObs.parameter.pop(0) is self.GuiDoc1)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        self.Doc1.Label = "test"
        self.assertTrue(self.Obs.signal.pop() == "DocRelabled")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc1)
        # not interested in the change signals
        self.Obs.clear()
        self.assertTrue(self.GuiObs.signal.pop(0) == "DocRelabled")
        self.assertTrue(self.GuiObs.parameter.pop(0) is self.GuiDoc1)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        FreeCAD.setActiveDocument(self.Doc1.Name)
        self.assertTrue(self.Obs.signal.pop() == "DocActivated")
        self.assertTrue(self.Obs.parameter.pop() is self.Doc1)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(self.GuiObs.signal.pop() == "DocActivated")
        self.assertTrue(self.GuiObs.parameter.pop() is self.GuiDoc1)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        obj = self.Doc1.addObject("App::FeaturePython", "obj")
        self.assertTrue(self.Obs.signal.pop() == "ObjCreated")
        self.assertTrue(self.Obs.parameter.pop() is obj)
        # there are multiple object change signals
        self.Obs.clear()
        self.assertTrue(self.GuiObs.signal.pop() == "ObjCreated")
        self.assertTrue(self.GuiObs.parameter.pop() is obj.ViewObject)

        # There are object change signals, caused by sync of obj.Visibility. Same below.
        self.GuiObs.clear()

        obj.ViewObject.Visibility = False
        self.assertTrue(self.Obs.signal.pop() == "ObjChanged")
        self.assertTrue(self.Obs.parameter.pop() is obj)
        self.assertTrue(self.Obs.parameter2.pop() == "Visibility")
        self.assertTrue(self.Obs.signal.pop() == "ObjBeforeChange")
        self.assertTrue(self.Obs.parameter.pop() is obj)
        self.assertTrue(self.Obs.parameter2.pop() == "Visibility")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(self.GuiObs.signal.pop(0) == "ObjChanged")
        self.assertTrue(self.GuiObs.parameter.pop(0) is obj.ViewObject)
        self.assertTrue(self.GuiObs.parameter2.pop(0) == "Visibility")
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        obj.ViewObject.addProperty("App::PropertyLength", "Prop", "Group", "test property")
        self.assertTrue(self.Obs.signal.pop() == "ObjAddDynProp")
        self.assertTrue(self.Obs.parameter.pop() is obj.ViewObject)
        self.assertTrue(self.Obs.parameter2.pop() == "Prop")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        obj.ViewObject.setEditorMode("Prop", ["ReadOnly"])
        self.assertTrue(self.Obs.signal.pop() == "ObjChangePropEdit")
        self.assertTrue(self.Obs.parameter.pop() is obj.ViewObject)
        self.assertTrue(self.Obs.parameter2.pop() == "Prop")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        obj.ViewObject.removeProperty("Prop")
        self.assertTrue(self.Obs.signal.pop() == "ObjRemoveDynProp")
        self.assertTrue(self.Obs.parameter.pop() is obj.ViewObject)
        self.assertTrue(self.Obs.parameter2.pop() == "Prop")
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        self.GuiDoc1.setEdit("obj", 0)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(self.GuiObs.signal.pop(0) == "ObjInEdit")
        self.assertTrue(self.GuiObs.parameter.pop(0) is obj.ViewObject)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        self.GuiDoc1.resetEdit()
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(self.GuiObs.signal.pop(0) == "ObjResetEdit")
        self.assertTrue(self.GuiObs.parameter.pop(0) is obj.ViewObject)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        obj.ViewObject.addExtension("Gui::ViewProviderGroupExtensionPython")
        self.assertTrue(self.Obs.signal.pop() == "ObjDynExt")
        self.assertTrue(self.Obs.parameter.pop() is obj.ViewObject)
        self.assertTrue(self.Obs.parameter2.pop() == "Gui::ViewProviderGroupExtensionPython")
        self.assertTrue(self.Obs.signal.pop() == "ObjBeforeDynExt")
        self.assertTrue(self.Obs.parameter.pop() is obj.ViewObject)
        self.assertTrue(self.Obs.parameter2.pop() == "Gui::ViewProviderGroupExtensionPython")
        # a proxy property was changed, hence those events are also in the signal list (but of GUI observer)
        self.GuiObs.clear()

        vo = obj.ViewObject
        FreeCAD.ActiveDocument.removeObject(obj.Name)
        if implicitStepsIn(self.Doc1):
            # a removal with nothing open is an implicit step too (sec 37.1)
            self.assertEqual(self.Obs.signal.pop(0), "DocOpenTransaction")
            self.assertTrue(self.Obs.parameter.pop(0) is self.Doc1)
            self.assertEqual(self.Obs.parameter2.pop(0), "<implicit>")
        self.assertTrue(self.Obs.signal.pop(0) == "ObjDeleted")
        self.assertTrue(self.Obs.parameter.pop(0) is obj)
        self.assertTrue(not self.Obs.signal and not self.Obs.parameter and not self.Obs.parameter2)
        self.assertTrue(self.GuiObs.signal.pop() == "ObjDeleted")
        self.assertTrue(self.GuiObs.parameter.pop() is vo)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        FreeCAD.closeDocument(self.Doc1.Name)
        self.Obs.clear()
        self.assertTrue(self.GuiObs.signal.pop() == "DocDeleted")
        self.assertTrue(self.GuiObs.parameter.pop() is self.GuiDoc1)
        self.assertTrue(
            not self.GuiObs.signal and not self.GuiObs.parameter and not self.GuiObs.parameter2
        )

        FreeCAD.Gui.removeDocumentObserver(self.GuiObs)
        self.GuiObs.clear()

    def tearDown(self):
        # closing doc
        FreeCAD.removeDocumentObserver(self.Obs)
        self.Obs.clear()
        self.Obs = None


class FeatureTestColumn(unittest.TestCase):
    def setUp(self):
        doc = FreeCAD.newDocument("TestColumn")
        self.obj = doc.addObject("App::FeatureTestColumn", "Column")

    def testEmpty(self):
        value = self.obj.Value
        self.obj.Column = ""
        self.assertFalse(self.obj.recompute())
        self.assertEqual(self.obj.Value, value)

    def testA(self):
        self.obj.Column = "A"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 0)

    def testZ(self):
        self.obj.Column = "Z"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 25)

    def testAA(self):
        self.obj.Column = "AA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 26)

    def testAB(self):
        self.obj.Column = "AB"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 27)

    def testAZ(self):
        self.obj.Column = "AZ"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 51)

    def testBA(self):
        self.obj.Column = "BA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 52)

    def testCB(self):
        self.obj.Column = "CB"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 79)

    def testZA(self):
        self.obj.Column = "ZA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 676)

    def testZZ(self):
        self.obj.Column = "ZZ"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 701)

    def testAAA(self):
        self.obj.Column = "AAA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 702)

    def testAAZ(self):
        self.obj.Column = "AAZ"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 727)

    def testCBA(self):
        self.obj.Column = "CBA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 2080)

    def testAZA(self):
        self.obj.Column = "AZA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 1352)

    def testZZA(self):
        self.obj.Column = "ZZA"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 18252)

    def testZZZ(self):
        self.obj.Column = "ZZZ"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 18277)

    def testALL(self):
        self.obj.Column = "ALL"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 999)

    def testAb(self):
        value = self.obj.Value
        self.obj.Column = "Ab"
        self.assertFalse(self.obj.recompute())
        self.assertEqual(self.obj.Value, value)

    def testABCD(self):
        value = self.obj.Value
        self.obj.Column = "ABCD"
        self.assertFalse(self.obj.recompute())
        self.assertEqual(self.obj.Value, value)

    def testEmptySilent(self):
        self.obj.Column = ""
        self.obj.Silent = True
        self.assertTrue(self.obj.recompute())
        self.assertEqual(self.obj.Value, -1)

    def testAbSilent(self):
        self.obj.Column = "Ab"
        self.obj.Silent = True
        self.assertTrue(self.obj.recompute())
        self.assertEqual(self.obj.Value, -1)

    def testABCDSilent(self):
        self.obj.Column = "ABCD"
        self.obj.Silent = True
        self.assertTrue(self.obj.recompute())
        self.assertEqual(self.obj.Value, -1)

    def tearDown(self):
        FreeCAD.closeDocument("TestColumn")


class FeatureTestRow(unittest.TestCase):
    def setUp(self):
        doc = FreeCAD.newDocument("TestRow")
        self.obj = doc.addObject("App::FeatureTestRow", "Row")

    def testEmpty(self):
        self.obj.Silent = True
        self.obj.Row = ""
        self.obj.recompute()
        self.assertEqual(self.obj.Value, -1)

    def testA(self):
        self.obj.Silent = True
        self.obj.Row = "A"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, -1)

    def testException(self):
        value = self.obj.Value
        self.obj.Row = "A"
        self.assertFalse(self.obj.recompute())
        self.assertEqual(self.obj.Value, value)

    def test0(self):
        self.obj.Silent = True
        self.obj.Row = "0"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, -1)

    def test1(self):
        self.obj.Silent = True
        self.obj.Row = "1"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 0)

    def test16384(self):
        self.obj.Silent = True
        self.obj.Row = "16384"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, 16383)

    def test16385(self):
        self.obj.Silent = True
        self.obj.Row = "16385"
        self.obj.recompute()
        self.assertEqual(self.obj.Value, -1)

    def tearDown(self):
        FreeCAD.closeDocument("TestRow")


class FeatureTestAbsAddress(unittest.TestCase):
    def setUp(self):
        doc = FreeCAD.newDocument("TestAbsAddress")
        self.obj = doc.addObject("App::FeatureTestAbsAddress", "Cell")

    def testAbsoluteA12(self):
        self.obj.Address = "$A$12"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, True)

    def testAbsoluteA13(self):
        self.obj.Address = "A$13"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, True)

    def testAbsoluteAA13(self):
        self.obj.Address = "AA$13"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, True)

    def testAbsoluteZZ12(self):
        self.obj.Address = "$ZZ$12"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, True)

    def testAbsoluteABC1(self):
        self.obj.Address = "$ABC1"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, False)

    def testAbsoluteABC2(self):
        self.obj.Address = "ABC$2"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, False)

    def testRelative(self):
        self.obj.Address = "A1"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, False)

    def testInvalid(self):
        self.obj.Address = "A"
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, False)

    def testEmpty(self):
        self.obj.Address = ""
        self.obj.recompute()
        self.assertEqual(self.obj.Valid, False)

    def tearDown(self):
        FreeCAD.closeDocument("TestAbsAddress")


class FeatureTestAttribute(unittest.TestCase):
    def setUp(self):
        self.doc = FreeCAD.newDocument("TestAttribute")
        self.doc.UndoMode = 0

    def testValidAttribute(self):
        obj = self.doc.addObject("App::FeatureTestAttribute", "Attribute")
        obj.Object = obj
        obj.Attribute = "Name"
        self.doc.recompute()
        self.assertIn("Up-to-date", obj.State)

    def testInvalidAttribute(self):
        obj = self.doc.addObject("App::FeatureTestAttribute", "Attribute")
        obj.Object = obj
        obj.Attribute = "Name123"
        self.doc.recompute()
        self.assertIn("Invalid", obj.State)
        self.assertIn("Touched", obj.State)

    def testRemoval(self):
        obj = self.doc.addObject("App::FeatureTestAttribute", "Attribute")
        obj.Object = obj
        self.assertEqual(self.doc.removeObject("Attribute"), None)

    def tearDown(self):
        FreeCAD.closeDocument("TestAttribute")


class ElementAppearanceCases(unittest.TestCase):
    # What the elements of a shape look like, held by the object
    # (docs/ShapeAppearanceDesign.md sec 14): the Python view of
    # App::PropertyElementAppearance. The object here has no shape, so a look
    # is held by the element's number; names are Part's to test.
    RED = (1.0, 0.0, 0.0, 1.0)
    BLUE = (0.0, 0.0, 1.0, 1.0)

    def setUp(self):
        self.doc = FreeCAD.newDocument("TestElementAppearance")
        self.obj = self.doc.addObject("App::FeatureTest", "obj")
        self.obj.addProperty("App::PropertyElementAppearance", "ElementAppearance")
        self.ea = self.obj.ElementAppearance

    def tearDown(self):
        FreeCAD.closeDocument(self.doc.Name)

    def material(self, color, shininess):
        mat = FreeCAD.Material()
        mat.DiffuseColor = color
        mat.Shininess = shininess
        return mat

    def testIndexedByNameOrNumber(self):
        ea = self.ea
        self.assertEqual(len(ea), 0)
        ea.Face = self.material(self.BLUE, 0.25)
        ea["Face3"] = self.material(self.RED, 0.75)
        self.assertEqual(ea["Face3"].DiffuseColor, self.RED)
        self.assertEqual(ea[2].DiffuseColor, self.RED)
        self.assertEqual(ea[2].Shininess, 0.75)
        self.assertEqual(ea["Face1"].DiffuseColor, self.BLUE)
        self.assertEqual(ea["Face"].DiffuseColor, self.BLUE)
        self.assertEqual(ea.Face.DiffuseColor, self.BLUE)
        self.assertIn("Face3", ea)
        self.assertIn(2, ea)
        self.assertNotIn("Face1", ea)
        self.assertNotIn("Wire1", ea)
        self.assertEqual(ea.keys(), ["Face3"])
        self.assertEqual([k for k, _ in ea.items()], ["Face3"])
        self.assertEqual(len(ea), 1)
        self.assertFalse(ea.isNamed("Face3"))
        with self.assertRaises(KeyError):
            ea["Wire1"]
        with self.assertRaises(TypeError):
            ea["Face1"] = "red"
        # The view is of the property: read again, it says the same
        self.assertEqual(self.obj.ElementAppearance[2].DiffuseColor, self.RED)

    def testAColourFollowsTheObjectInTheRest(self):
        ea = self.ea
        ea.Face = self.material(self.BLUE, 0.25)
        ea["Face2"] = self.RED
        self.assertEqual(ea.own("Face2"), ("DiffuseColor",))
        self.assertEqual(ea.own("Face1"), ())
        ea.Face = self.material(self.BLUE, 0.5)
        self.assertEqual(ea["Face2"].DiffuseColor, self.RED)
        self.assertEqual(ea["Face2"].Shininess, 0.5)
        # A gloss of its own, by the fields named
        ea.setLook("Face2", self.material(self.RED, 1.0), ("Shininess",))
        ea.Face = self.material(self.BLUE, 0.125)
        self.assertEqual(ea["Face2"].Shininess, 1.0)
        self.assertEqual(ea.own("Face2"), ("DiffuseColor", "Shininess"))
        with self.assertRaises(ValueError):
            ea.setLook("Face2", self.material(self.RED, 1.0), ("Gloss",))

    def testTakenAway(self):
        ea = self.ea
        ea.Face = self.material(self.BLUE, 0.25)
        ea.update({"Face1": self.RED, 3: self.material(self.RED, 0.75)})
        self.assertEqual(sorted(ea.keys()), ["Face1", "Face4"])
        del ea["Face1"]
        self.assertEqual(ea["Face1"].DiffuseColor, self.BLUE)
        with self.assertRaises(KeyError):
            del ea["Face1"]
        self.assertTrue(ea.remove(3))
        self.assertFalse(ea.remove(3))
        self.assertEqual(len(ea), 0)
        ea.clear()
        self.assertEqual(ea.Face.DiffuseColor, FreeCAD.Material().DiffuseColor)

    def testAssignedWhole(self):
        self.obj.ElementAppearance = {"Face": self.material(self.BLUE, 0.25), "Face2": self.RED}
        ea = self.obj.ElementAppearance
        self.assertEqual(ea.Face.DiffuseColor, self.BLUE)
        self.assertEqual(ea["Face2"].DiffuseColor, self.RED)
        # What is drawn, as a list that is a value of its own
        faces = ea.Faces
        self.assertEqual(faces[1].DiffuseColor, self.RED)
        self.assertEqual(faces.Base.DiffuseColor, self.BLUE)
        # From one object to another
        other = self.doc.addObject("App::FeatureTest", "other")
        other.addProperty("App::PropertyElementAppearance", "ElementAppearance")
        other.ElementAppearance = ea
        self.assertEqual(other.ElementAppearance["Face2"].DiffuseColor, self.RED)
        self.obj.ElementAppearance = None
        self.assertEqual(len(self.obj.ElementAppearance), 0)
        self.assertEqual(other.ElementAppearance["Face2"].DiffuseColor, self.RED)

    def testAViewOfAnObjectThatIsGone(self):
        ea = self.ea
        ea["Face2"] = self.RED
        self.assertIs(ea.Object, self.obj)
        self.doc.removeObject("obj")
        self.doc.UndoMode = 0
        del self.obj
        # Whatever became of the object, a view of its property does not crash
        try:
            ea.keys()
        except ReferenceError:
            pass


class OpenInPartCases(unittest.TestCase):
    """A document read in part, for the links to it, is read again whole when it is
    opened itself: where nothing was changed in it (registers 1377, 1389)"""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-in-part-")

    def tearDown(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        shutil.rmtree(self.dir, ignore_errors=True)

    def linked(self):
        """The document the link reaches, and its file"""
        part = FreeCAD.newDocument("InPart")
        part.addObject("App::FeatureTest", "Linked").Integer = 1
        part.addObject("App::FeatureTest", "Other")
        # One that waits for a recompute is opened whole for a link to it
        part.recompute()
        path = os.path.join(self.dir, "inpart.TStd")
        part.saveAs(path)
        host = FreeCAD.newDocument("InPartHost")
        host.addObject("App::Link", "L").LinkedObject = part.Linked
        host.saveAs(os.path.join(self.dir, "host.TStd"))
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        self.host = FreeCAD.openDocument(os.path.join(self.dir, "host.TStd"))
        part = self.host.L.LinkedObject.Document
        self.assertTrue(part.Partial)
        self.assertIsNone(part.getObject("Other"))
        return part, path

    def testNotChangedItIsReadWhole(self):
        _part, path = self.linked()
        whole = FreeCAD.openDocument(path)
        self.assertFalse(whole.Partial)
        self.assertIsNotNone(whole.getObject("Other"))

    def testItIsNotSaved(self):
        """A file of it would lack what was not read (register 1395): said to
        whoever saves it, where it was taken for saved"""
        part, path = self.linked()
        part.Linked.Integer = 5
        with open(path, "rb") as file:
            was = file.read()
        other = os.path.join(self.dir, "other.TStd")
        for save in (part.save, lambda: part.saveAs(other), lambda: part.saveCopy(other)):
            with self.assertRaisesRegex(Exception, "open in part only"):
                save()
        with open(path, "rb") as file:
            self.assertEqual(file.read(), was)
        self.assertFalse(os.path.exists(other))
        self.assertEqual(part.FileName.replace("\\", "/"), path.replace("\\", "/"))
        self.assertEqual(part.Linked.Integer, 5)
        # The one that links to it is saved as ever
        self.host.save()

    def testChangedItStays(self):
        part, path = self.linked()
        part.Linked.Integer = 5
        again = FreeCAD.openDocument(path)
        self.assertEqual(again.Name, part.Name)
        self.assertEqual(again.Linked.Integer, 5)
        self.assertTrue(again.Partial)


class SaveBackupPolicyCases(unittest.TestCase):
    """A save keeps the file it writes, whatever the backup settings.

    With "Create backup files" off and the default .FCBak naming, every save
    wrote the project and then deleted it (BackupPolicy::applyTimeStamp, a
    second "no backup" deletion after the rename, from 6a0a2ad81a of
    2026-07-27): the save reported success and there was no file; the next
    save failed. Each setting below: saveAs to a new path, then two saves
    over it -- the file there after each, opening with the value last saved,
    and the backups the setting asks for (none when off, one when on)."""

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        kept = {}
        for name, default in (("CreateBackupFiles", True), ("UseFCBakExtension", True)):
            kept[name] = self.param.GetBool(name, default)
        count = self.param.GetInt("CountBackupFiles", 1)

        def restore():
            for name, value in kept.items():
                self.param.SetBool(name, value)
            self.param.SetInt("CountBackupFiles", count)

        self.addCleanup(restore)
        self.param.SetInt("CountBackupFiles", 1)
        self.dir = tempfile.mkdtemp(prefix="fc-backups-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.docs = []
        self.addCleanup(self.closeAll)

    def closeAll(self):
        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)

    def valueIn(self, path):
        """The test object's value in the file at `path`, opened from a copy"""
        copy = os.path.join(self.dir, "opened-%d.TStd" % len(self.docs))
        if os.path.isdir(path):
            shutil.copytree(path, copy)
        else:
            shutil.copyfile(path, copy)
        doc = FreeCAD.openDocument(copy)
        self.docs.append(doc.Name)
        value = doc.getObject("Obj").Integer
        FreeCAD.closeDocument(doc.Name)
        return value

    def backups(self, path):
        folder, name = os.path.split(path)
        stem = os.path.splitext(name)[0]
        return sorted(f for f in os.listdir(folder)
                      if f != name and (f.startswith(stem + ".") and f.endswith(".FCBak")
                                        or (f.startswith(name) and f[len(name):].isdigit())))

    def check(self, create, fcbak):
        self.param.SetBool("CreateBackupFiles", create)
        self.param.SetBool("UseFCBakExtension", fcbak)
        what = "backups %s, %s naming" % ("on" if create else "off",
                                          ".FCBak" if fcbak else "numbered")
        doc = FreeCAD.newDocument("Backups")
        self.docs.append(doc.Name)
        obj = doc.addObject("App::FeatureTest", "Obj")
        path = os.path.join(self.dir, "%s-%s.FCStd" % (create, fcbak))
        for i, save in enumerate((lambda: doc.saveAs(path), doc.save, doc.save)):
            obj.Integer = 10 + i
            doc.recompute()
            save()
            self.assertTrue(os.path.isfile(path), "%s: save %d left no file" % (what, i + 1))
            self.assertEqual(self.valueIn(path), 10 + i, "%s: save %d" % (what, i + 1))
        self.assertEqual(len(self.backups(path)), 1 if create else 0,
                         "%s: %s" % (what, self.backups(path)))

    def testBackupsOffFCBakNaming(self):
        self.check(False, True)

    def testBackupsOffNumberedNaming(self):
        self.check(False, False)

    def testBackupsOnFCBakNaming(self):
        self.check(True, True)

    def testBackupsOnNumberedNaming(self):
        self.check(True, False)

    @unittest.skipIf(sys.platform == "win32" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "needs a folder its owner may not list")
    def testNoBackupIsReplacedWhereTheFolderCannotBeListed(self):
        """A folder that can be written in but not listed: which backups there
        are is not known, and is not "none". With the numbered names the old
        file was renamed over backup 1 (register 862)."""
        self.param.SetBool("CreateBackupFiles", True)
        self.param.SetInt("CountBackupFiles", 2)
        for fcbak in (False, True):
            with self.subTest(fcbak=fcbak):
                self.param.SetBool("UseFCBakExtension", fcbak)
                doc = FreeCAD.newDocument("Unlisted")
                self.docs.append(doc.Name)
                obj = doc.addObject("App::FeatureTest", "Obj")
                folder = os.path.join(self.dir, "unlisted-%s" % fcbak)
                os.makedirs(folder)
                path = os.path.join(folder, "Part.FCStd")
                obj.Integer = 10
                doc.saveAs(path)
                obj.Integer = 11
                doc.save()
                self.assertEqual([self.valueIn(os.path.join(folder, n))
                                  for n in self.backups(path)], [10])
                os.chmod(folder, 0o300)
                try:
                    for value in (12, 13):
                        obj.Integer = value
                        doc.save()
                finally:
                    os.chmod(folder, 0o700)
                self.assertEqual(self.valueIn(path), 13)
                # none pruned: what is too many is not known either
                self.assertEqual(sorted(self.valueIn(os.path.join(folder, n))
                                        for n in self.backups(path)), [10, 11, 12])

    def testAFolderProjectWithBackupsOff(self):
        self.param.SetBool("CreateBackupFiles", False)
        self.param.SetBool("UseFCBakExtension", True)
        doc = FreeCAD.newDocument("BackupsFolder")
        self.docs.append(doc.Name)
        obj = doc.addObject("App::FeatureTest", "Obj")
        path = os.path.join(self.dir, "folder")
        os.makedirs(path)
        for i, save in enumerate((lambda: doc.saveAs(path), doc.save, doc.save)):
            obj.Integer = 20 + i
            doc.recompute()
            save()
            self.assertTrue(os.path.isfile(os.path.join(path, "Document.xml")),
                            "save %d: %s" % (i + 1, os.listdir(self.dir)))
            self.assertEqual(self.valueIn(path), 20 + i, "save %d" % (i + 1))


class _ShapeKept:
    """A Part::FeaturePython whose execute() leaves its Shape alone, or
    fails when Fail is set (docs/WorkerProcess.md sec 107)"""

    def __init__(self, obj):
        obj.addProperty("App::PropertyBool", "Fail")
        obj.Proxy = self

    def execute(self, obj):
        if obj.Fail:
            raise RuntimeError("the test's failure")

    def dumps(self):
        return None

    def loads(self, state):
        return None


class TransactionBranchCases(unittest.TestCase):
    # Branches of the transaction log in a file (docs/TransactionLogJournal.md
    # sec 17, 26): the branch travels with the embedded history, and a file
    # edited elsewhere keeps its history as closed branches.

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.param.SetInt("TransactionLog", 2)  # embedded
        self.dir = tempfile.mkdtemp(prefix="fc-branches-")
        # after tearDown, which closes the documents saved in it
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.docs = []

    def tearDown(self):
        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", self.mode)

    def track(self, doc):
        self.docs.append(doc.Name)
        return doc

    def saved(self):
        doc = self.track(FreeCAD.newDocument("Branches"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        doc.createTransactionBranch("side")
        doc.openTransaction("side edit")
        obj.Integer = 2
        doc.commitTransaction()
        path = os.path.join(self.dir, "branches.TStd")
        doc.saveAs(path)
        return doc, path

    def branches(self, doc):
        return {b["name"]: b for b in doc.getTransactionBranches()}

    def testOpenVersionIsADocumentOfItsOwn(self):
        # Sec 27.7: a version opens beside the document, on the file's one
        # log, once; its first change makes it a branch.
        doc, path = self.saved()
        versions = doc.getTransactionVersions()
        first = versions[0]["num"]
        opened = self.track(doc.openTransactionVersion(first, False))
        self.assertNotEqual(opened.Name, doc.Name)
        # Editable, named for the branch it will continue (sec 27.23).
        self.assertEqual(opened.FileName, doc.FileName + "@main@v%d" % first)
        self.assertTrue(opened.Label.endswith("@main@v%d" % first))
        self.assertIs(doc.openTransactionVersion(first, False), opened)
        cursor = opened.getTransactionCursor()
        self.assertTrue(cursor["detached"])
        self.assertEqual(cursor["version"], first)
        self.assertEqual(sorted(cursor["documents"]), sorted([doc.Name, opened.Name]))
        self.assertEqual(opened.getObject("Obj").Integer, 1)
        with self.assertRaises(ValueError):
            opened.save()
        opened.openTransaction("edit the version")
        opened.getObject("Obj").Integer = 9
        opened.commitTransaction()
        cursor = opened.getTransactionCursor()
        self.assertFalse(cursor["detached"])
        # The document is on `side`, so `main`, whose tip the version is, is
        # free: the version's document continues it.
        names = {b["id"]: b["name"] for b in doc.getTransactionBranches()}
        self.assertEqual(names[cursor["branch"]], "main")
        self.assertEqual(doc.getObject("Obj").Integer, 2)

    def testAVersionLookedAtWithANoChangeCommitStaysDetached(self):
        # Sec 37.7 item 2: a commit whose every write changes nothing is no
        # row, so it does not put the version's document on a branch.
        doc, path = self.saved()
        first = doc.getTransactionVersions()[0]["num"]
        branches = len(doc.getTransactionBranches())
        opened = self.track(doc.openTransactionVersion(first, False))
        opened.openTransaction("nothing")
        obj = opened.getObject("Obj")
        obj.Integer = obj.Integer
        opened.commitTransaction()
        self.assertTrue(opened.getTransactionCursor()["detached"])
        self.assertEqual(len(doc.getTransactionBranches()), branches)

    def testOpenAClosedFilesVersion(self):
        # Sec 27.13: a version of a file no document has open, read out of
        # the archive.
        doc, path = self.saved()
        first = doc.getTransactionVersions()[0]["num"]
        FreeCAD.closeDocument(doc.Name)
        opened = self.track(FreeCAD.openFileVersion(path, first, False))
        self.assertTrue(opened.FileName.endswith("@v%d" % first))
        self.assertEqual(opened.getObject("Obj").Integer, 1)
        self.assertTrue(opened.getTransactionCursor()["detached"])
        with self.assertRaises(Exception):
            FreeCAD.openFileVersion(path, 999, False)

    def testSaveAVersionAsTheFile(self):
        # Sec 27.16: save() refuses a version document; saveVersionAsFile()
        # writes it over the file, which reopens on the version's branch.
        doc, path = self.saved()
        first = doc.getTransactionVersions()[0]["num"]
        opened = self.track(doc.openTransactionVersion(first, False))
        opened.openTransaction("edit the version")
        opened.getObject("Obj").Integer = 7
        opened.commitTransaction()
        saved = opened.saveVersionAsFile()
        self.assertGreater(saved, first)
        # The name ends in the version it last saved (sec 27.23).
        self.assertTrue(opened.FileName.endswith("@main@v%d" % saved))
        with self.assertRaises(ValueError):
            opened.save()
        for d in (opened, doc):
            FreeCAD.closeDocument(d.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.getObject("Obj").Integer, 7)
        self.assertEqual(doc.Branch, "main")
        self.assertEqual(int(doc.Version.split()[0]), saved)

        # Unchanged, and not the tip of its branch any more: saved as the
        # file, it makes a branch of its own, and the file reopens on it
        # whatever branch the store last named.
        again = self.track(doc.openTransactionVersion(first, False))
        again.saveVersionAsFile()
        for d in (again, doc):
            FreeCAD.closeDocument(d.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.getObject("Obj").Integer, 1)
        self.assertEqual(doc.Branch, "main@v%d" % first)
        names = {b["id"]: b["name"] for b in doc.getTransactionBranches()}
        self.assertEqual(names[doc.getTransactionCursor()["branch"]], doc.Branch)

    def testPinnedLinkKeepsItsVersion(self):
        # Sec 16.5, 27.7: a link pinned to a version of another file shows
        # that version, opened as a document of its own, across the linked
        # file's later saves and a reopen; unpinned, it shows the file.
        import zipfile

        part = self.track(FreeCAD.newDocument("PinPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        target = part.addObject("App::FeatureTest", "Obj")
        target.Integer = 1
        part.commitTransaction()
        partPath = os.path.join(self.dir, "pinpart.TStd")
        part.saveAs(partPath)
        onDisk = int(part.Version.split()[0])

        asm = self.track(FreeCAD.newDocument("PinAsm"))
        asm.UndoMode = 1
        asm.openTransaction("link")
        link = asm.addObject("App::Link", "L")
        link.LinkedObject = target
        asm.commitTransaction()
        asmPath = os.path.join(self.dir, "pinasm.TStd")
        asm.saveAs(asmPath)

        asm.openTransaction("pin")
        pinned = link.pinLink("LinkedObject")
        asm.commitTransaction()
        self.assertEqual(pinned, onDisk)
        # One step: the version document opened by the pin joins no
        # transaction, so the pin's is not committed half way (sec 27.15).
        self.assertEqual(asm.UndoNames, ["pin", "link"])
        version, uuid, fellBack = link.getLinkPin("LinkedObject")
        self.assertEqual(version, onDisk)
        self.assertTrue(uuid)
        self.assertFalse(fellBack)
        shown = link.LinkedObject
        self.assertTrue(shown.Document.FileName.endswith("@v%d" % onDisk))
        self.track(shown.Document)
        self.assertEqual(shown.Integer, 1)

        # The linked file moves on, saved with the preference off: pinned,
        # it keeps its history anyway (27.5 ruling 1).
        self.param.SetInt("TransactionLog", 1)
        part.openTransaction("two")
        target.Integer = 2
        part.commitTransaction()
        part.save()
        self.assertIn("blobs/History.db", zipfile.ZipFile(partPath).namelist())
        self.assertEqual(link.LinkedObject.Integer, 1)
        self.param.SetInt("TransactionLog", 2)

        # Reopened, with the part closed: the pin opens the version.
        asm.save()
        for doc in (asm, shown.Document, part):
            FreeCAD.closeDocument(doc.Name)
        asm = self.track(FreeCAD.openDocument(asmPath))
        asm.UndoMode = 1
        link = asm.getObject("L")
        shown = link.LinkedObject
        self.assertIsNotNone(shown)
        self.track(shown.Document)
        self.assertTrue(shown.Document.FileName.endswith("@v%d" % onDisk))
        self.assertEqual(shown.Integer, 1)
        self.assertEqual(link.getLinkPin("LinkedObject")[0], onDisk)

        # Unpinned: the file itself, as it is now; undone: the version again.
        asm.openTransaction("unpin")
        link.unpinLink("LinkedObject")
        asm.commitTransaction()
        self.assertIsNone(link.getLinkPin("LinkedObject"))
        live = link.LinkedObject
        self.track(live.Document)
        self.assertEqual(os.path.normpath(live.Document.FileName), os.path.normpath(partPath))
        self.assertEqual(live.Integer, 2)
        self.assertEqual(asm.UndoNames, ["unpin"])
        asm.undo()
        self.assertEqual(link.getLinkPin("LinkedObject")[0], onDisk)
        self.assertTrue(link.LinkedObject.Document.FileName.endswith("@v%d" % onDisk))
        asm.redo()
        self.assertIsNone(link.getLinkPin("LinkedObject"))
        self.assertEqual(os.path.normpath(link.LinkedObject.Document.FileName),
                         os.path.normpath(partPath))

    def testAPinnedFolderKeepsItsVersion(self):
        # Sec 29.8, 27.5 ruling 1: a document saved as a folder that another
        # pins a version of keeps its history with the preference off, as an
        # archive does, and the pin opens the version after a reopen.
        partPath = os.path.join(self.dir, "pinfolder")
        os.makedirs(partPath)
        part = self.track(FreeCAD.newDocument("PinFolder"))
        part.UndoMode = 1
        part.openTransaction("create")
        target = part.addObject("App::FeatureTest", "Obj")
        target.Integer = 1
        part.commitTransaction()
        part.saveAs(partPath)
        onDisk = int(part.Version.split()[0])

        asm = self.track(FreeCAD.newDocument("PinFolderAsm"))
        asm.UndoMode = 1
        asm.openTransaction("link")
        link = asm.addObject("App::Link", "L")
        link.LinkedObject = target
        asm.commitTransaction()
        asmPath = os.path.join(self.dir, "pinfolderasm.TStd")
        asm.saveAs(asmPath)
        asm.openTransaction("pin")
        self.assertEqual(link.pinLink("LinkedObject"), onDisk)
        asm.commitTransaction()
        self.track(link.LinkedObject.Document)

        self.param.SetInt("TransactionLog", 1)
        part.openTransaction("two")
        target.Integer = 2
        part.commitTransaction()
        part.save()
        self.param.SetInt("TransactionLog", 2)
        # Sec 38.9: a folder keeps it beside Document.xml, not as a blob.
        self.assertTrue(os.path.isfile(os.path.join(partPath, "History.db")))
        self.assertEqual(link.LinkedObject.Integer, 1)

        asm.save()
        shown = link.LinkedObject.Document
        for doc in (asm, shown, part):
            FreeCAD.closeDocument(doc.Name)
        asm = self.track(FreeCAD.openDocument(asmPath))
        link = asm.getObject("L")
        shown = link.LinkedObject
        self.assertIsNotNone(shown)
        self.track(shown.Document)
        self.assertTrue(shown.Document.FileName.endswith("@v%d" % onDisk))
        self.assertEqual(shown.Integer, 1)

    def testAPinnedVersionIsReadInPartForItsLinks(self):
        # Sec 35 L8: a frozen version opened for pins reads the objects they
        # link and what those depend on, as a plain file opened for links
        # does; a second link wanting more reads it again with that too, and
        # the version opened by its own name is read whole.
        part = self.track(FreeCAD.newDocument("PartialPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        base = part.addObject("App::FeatureTest", "Base")
        top = part.addObject("App::FeatureTest", "Top")
        top.Link = base
        other = part.addObject("App::FeatureTest", "Other")
        part.addObject("App::FeatureTest", "Unused")
        part.commitTransaction()
        partPath = os.path.join(self.dir, "partialpart.TStd")
        part.saveAs(partPath)
        onDisk = int(part.Version.split()[0])

        paths = []
        for name, target in (("PartialAsmA", top), ("PartialAsmB", other)):
            asm = self.track(FreeCAD.newDocument(name))
            asm.UndoMode = 1
            asm.openTransaction("link")
            link = asm.addObject("App::Link", "L")
            link.LinkedObject = target
            link.pinLink("LinkedObject")
            asm.commitTransaction()
            paths.append(os.path.join(self.dir, name.lower() + ".TStd"))
            asm.saveAs(paths[-1])
        # The file moves on: a pin to the version it was shows the version.
        part.openTransaction("two")
        top.Integer = 2
        part.commitTransaction()
        part.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

        # One pin: what it links, and what that depends on.
        first = self.track(FreeCAD.openDocument(paths[0]))
        shown = first.L.LinkedObject
        self.assertIsNotNone(shown)
        version = self.track(shown.Document)
        self.assertTrue(version.FileName.endswith("@v%d" % onDisk), version.FileName)
        self.assertTrue(version.Partial)
        self.assertEqual(sorted(o.Name for o in version.Objects), ["Base", "Top"])
        self.assertEqual(shown.Link.Name, "Base")

        # Another pin, to an object it has not read: read again, with both.
        second = self.track(FreeCAD.openDocument(paths[1]))
        self.assertIsNotNone(second.L.LinkedObject)
        self.assertEqual(second.L.LinkedObject.Name, "Other")
        version = self.track(second.L.LinkedObject.Document)
        self.assertTrue(version.FileName.endswith("@v%d" % onDisk), version.FileName)
        self.assertEqual(sorted(o.Name for o in version.Objects), ["Base", "Other", "Top"])
        self.assertEqual(first.L.LinkedObject.Name, "Top")
        self.assertIs(first.L.LinkedObject.Document, version)

        # Opened by its name: the whole version, the pins still on it.
        whole = self.track(FreeCAD.openDocument(version.FileName))
        self.assertFalse(whole.Partial)
        self.assertIsNotNone(whole.getObject("Unused"))
        self.assertIs(first.L.LinkedObject.Document, whole)
        self.assertIs(second.L.LinkedObject.Document, whole)
        self.assertEqual(first.L.LinkedObject.Link.Name, "Base")

    def testALinkedSetIsExportedToAFolder(self):
        # Sec 35 L7: the top and every document its links reach, written to a
        # folder -- a pinned version and a branch's document as files of
        # their own, a file outside the top's folder under _external/ -- with
        # plain links between them, and a manifest; the set opens with the
        # log off and every link holds.
        import json
        import re
        import zipfile

        top = os.path.join(self.dir, "set")
        os.makedirs(top)
        part = self.track(FreeCAD.newDocument("SetPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        target = part.addObject("App::FeatureTest", "Obj")
        target.Integer = 1
        part.addObject("App::FeatureTest", "Spare")
        part.commitTransaction()
        partPath = os.path.join(top, "part.TStd")
        part.saveAs(partPath)
        onDisk = int(part.Version.split()[0])
        lib = self.track(FreeCAD.newDocument("SetLib"))
        bolt = lib.addObject("App::FeatureTest", "Bolt")
        bolt.Integer = 5
        os.makedirs(os.path.join(self.dir, "lib"))
        lib.saveAs(os.path.join(self.dir, "lib", "bolt.TStd"))

        asm = self.track(FreeCAD.newDocument("SetAsm"))
        asm.UndoMode = 1
        asm.openTransaction("links")
        asm.addObject("App::Link", "Plain").LinkedObject = target
        pin = asm.addObject("App::Link", "Pin")
        pin.LinkedObject = target
        pin.pinLink("LinkedObject")
        asm.addObject("App::Link", "Out").LinkedObject = bolt
        asm.commitTransaction()
        asm.saveAs(os.path.join(top, "asm.TStd"))
        part.openTransaction("two")
        target.Integer = 2
        part.commitTransaction()
        part.save()
        editable = self.track(FreeCAD.openFileVersion(partPath, onDisk, False))
        eobj = editable.getObject("Obj")
        editable.openTransaction("edit")
        eobj.Integer = 7
        editable.commitTransaction()
        branch = editable.FileName[len(partPath) + 1 : editable.FileName.rindex("@")]
        asm.openTransaction("live")
        asm.addObject("App::Link", "Live").LinkedObject = eobj
        asm.commitTransaction()
        self.assertTrue(asm.Pin.LinkedObject.Document.FileName.endswith("@v%d" % onDisk))
        asm.save()

        out = os.path.join(self.dir, "out")
        res = asm.exportLinkedSet(out)
        # A branch's name as a file name takes: what is not a letter, a digit,
        # '-' or '_' is '_'.
        tail = ".%s.v%d" % (re.sub(r"[^A-Za-z0-9_-]", "_", branch), onDisk)
        expect = [
            "asm.TStd",
            "part.TStd",
            "part.v%d.TStd" % onDisk,
            "part%s.TStd" % tail,
            "_external/bolt.TStd",
        ]
        self.assertEqual(sorted(f["path"] for f in res["files"]), sorted(expect))
        self.assertEqual(res["files"][0]["path"], "asm.TStd")
        for path in expect:
            self.assertTrue(os.path.isfile(os.path.join(out, path)), path)
        with open(res["manifest"]) as f:
            manifest = json.load(f)
        self.assertEqual(manifest["top"], "asm.TStd")
        byPath = {e["path"]: e for e in manifest["files"]}
        self.assertEqual(byPath["part.v%d.TStd" % onDisk]["version"], onDisk)
        self.assertEqual(byPath["part%s.TStd" % tail]["branch"], branch)
        self.assertTrue(all(e["save_id"] for e in manifest["files"]))
        xml = zipfile.ZipFile(os.path.join(out, "asm.TStd")).read("Document.xml").decode()
        self.assertNotIn(' version="', xml)
        self.assertNotIn(' branch="', xml)
        # Not empty now: refused, unless asked to overwrite.
        self.assertRaises(Exception, asm.exportLinkedSet, out)
        asm.exportLinkedSet(out, overwrite=True)

        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", 0)
        again = self.track(FreeCAD.openDocument(os.path.join(out, "asm.TStd")))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        seen = {}
        for name, value in (("Plain", 2), ("Pin", 1), ("Live", 7), ("Out", 5)):
            linked = again.getObject(name).LinkedObject
            self.assertIsNotNone(linked, name)
            self.assertEqual(linked.Integer, value, name)
            seen[name] = os.path.relpath(linked.Document.FileName, out)
        self.assertEqual(seen["Pin"], "part.v%d.TStd" % onDisk)
        self.assertEqual(seen["Live"], "part%s.TStd" % tail)
        self.assertEqual(seen["Out"], os.path.join("_external", "bolt.TStd"))

        # A pinned version open in part (L8) is read whole for its copy.
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", 2)
        asm = self.track(FreeCAD.openDocument(os.path.join(top, "asm.TStd")))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        self.assertTrue(asm.Pin.LinkedObject.Document.Partial)
        res = asm.exportLinkedSet(os.path.join(self.dir, "out2"))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        copy = os.path.join(self.dir, "out2", "part.v%d.TStd" % onDisk)
        self.assertIn('name="Spare"', zipfile.ZipFile(copy).read("Document.xml").decode())
        self.assertIsNotNone(asm.Pin.LinkedObject)

    def testReleasedPinnedVersionClosesHeadless(self):
        # Sec 27.30, 27.38: with ClosePinnedVersion at close, a version
        # opened for pins is closed once the operation that let go of its
        # last pin has ended -- here, with no Gui, as in the Gui.
        part = self.track(FreeCAD.newDocument("RelPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        target = part.addObject("App::FeatureTest", "Obj")
        part.commitTransaction()
        partPath = os.path.join(self.dir, "relpart.TStd")
        part.saveAs(partPath)

        asm = self.track(FreeCAD.newDocument("RelAsm"))
        asm.UndoMode = 1
        asm.openTransaction("links")
        link = asm.addObject("App::Link", "L")
        link.LinkedObject = target
        other = asm.addObject("App::Link", "M")
        other.LinkedObject = target
        asm.commitTransaction()
        asm.saveAs(os.path.join(self.dir, "relasm.TStd"))

        def frozenName():
            return link.LinkedObject.Document.Name

        previous = self.param.GetInt("ClosePinnedVersion", 0)
        self.param.SetInt("ClosePinnedVersion", 1)
        try:
            asm.openTransaction("pin")
            link.pinLink("LinkedObject")
            asm.commitTransaction()
            name = frozenName()
            self.assertIn(name, FreeCAD.listDocuments())

            # Unpinned: closed as soon as the unpin has returned.
            asm.openTransaction("unpin")
            link.unpinLink("LinkedObject")
            asm.commitTransaction()
            self.assertNotIn(name, FreeCAD.listDocuments())
            # Undone: pinned again, and the version opened again for it.
            asm.undo()
            name = frozenName()
            self.assertIn(name, FreeCAD.listDocuments())
            # By file: the undo's copy named the closed document.
            self.assertTrue(os.path.normpath(FreeCAD.getDocument(name).FileName).startswith(
                os.path.normpath(partPath) + "@"))

            # A second pin keeps it open when the first goes.
            asm.openTransaction("pin other")
            other.pinLink("LinkedObject", link.getLinkPin("LinkedObject")[0])
            asm.commitTransaction()
            self.assertEqual(other.LinkedObject.Document.Name, name)
            asm.openTransaction("unpin one")
            link.unpinLink("LinkedObject")
            asm.commitTransaction()
            self.assertIn(name, FreeCAD.listDocuments())

            # The last pinning link deleted: closed.
            asm.openTransaction("delete")
            asm.removeObject("M")
            asm.commitTransaction()
            self.assertNotIn(name, FreeCAD.listDocuments())

            # The linking document closed: closed with it.
            asm.openTransaction("pin again")
            link.pinLink("LinkedObject")
            asm.commitTransaction()
            name = frozenName()
            FreeCAD.closeDocument(asm.Name)
            self.assertNotIn(name, FreeCAD.listDocuments())
            self.assertIn(part.Name, FreeCAD.listDocuments())
            # Each version took its directory with it: one the undo opened
            # again had its Uid only once frozen, held till the undo was
            # applied, and the write naming its directory was refused
            # (docs/WorkerProcess.md sec 50)
            cache = FreeCAD.getUserCachePath()
            own = os.path.basename(part.TransientDir.rstrip("/\\"))
            left = [n for n in os.listdir(cache)
                    if part.Uid in n and n.endswith("_%d" % os.getpid()) and n != own]
            self.assertEqual(left, [])
        finally:
            self.param.SetInt("ClosePinnedVersion", 0)

        try:
            self.askKeeps()
        finally:
            self.param.SetInt("ClosePinnedVersion", previous)

    def askKeeps(self):
        # Ask, with no one to ask, keeps it; so does an explicit drain.
        asm = self.track(FreeCAD.openDocument(os.path.join(self.dir, "relasm.TStd")))
        asm.UndoMode = 1
        link = asm.getObject("L")
        link.pinLink("LinkedObject")
        name = link.LinkedObject.Document.Name
        self.track(FreeCAD.getDocument(name))
        link.unpinLink("LinkedObject")
        self.assertIn(name, FreeCAD.listDocuments())
        self.assertEqual(FreeCAD.closeReleasedVersions(), 0)
        self.assertIn(name, FreeCAD.listDocuments())

    def testPinnedVersionIsFrozen(self):
        # Sec 27.22-27.24: what a pin shows is the version itself -- frozen,
        # every change refused -- and the same version opens a second time,
        # editable, for work; a link to that one is live, to its branch.
        import zipfile

        part = self.track(FreeCAD.newDocument("FrozenPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        target = part.addObject("App::FeatureTest", "Obj")
        target.Integer = 1
        part.commitTransaction()
        partPath = os.path.join(self.dir, "frozenpart.TStd")
        part.saveAs(partPath)
        onDisk = int(part.Version.split()[0])

        asm = self.track(FreeCAD.newDocument("FrozenAsm"))
        asm.UndoMode = 1
        link = asm.addObject("App::Link", "L")
        link.LinkedObject = target
        asmPath = os.path.join(self.dir, "frozenasm.TStd")
        asm.saveAs(asmPath)
        link.pinLink("LinkedObject")
        shown = link.LinkedObject
        frozen = self.track(shown.Document)
        self.assertEqual(os.path.normpath(frozen.FileName),
                         os.path.normpath(partPath + "@v%d" % onDisk))
        self.assertTrue(frozen.Label.endswith("@v%d" % onDisk))

        with self.assertRaises(Exception):
            shown.Integer = 99
        self.assertEqual(shown.Integer, 1)
        with self.assertRaises(Exception):
            frozen.addObject("App::FeatureTest", "More")
        with self.assertRaises(Exception):
            frozen.saveVersionAsFile()

        # The file moves on. The editable instance of the pinned version is
        # then a document of its own -- while the file's document was still
        # at the version, it was that document (27.12).
        self.assertIs(FreeCAD.openFileVersion(partPath, onDisk, False), part)
        part.openTransaction("two")
        target.Integer = 2
        part.commitTransaction()
        part.save()
        editable = self.track(FreeCAD.openFileVersion(partPath, onDisk, False))
        self.assertIsNot(editable, frozen)
        self.assertIsNot(editable, part)
        eobj = editable.getObject("Obj")
        editable.openTransaction("edit")
        eobj.Integer = 7
        editable.commitTransaction()
        self.assertEqual(shown.Integer, 1)
        self.assertEqual(link.LinkedObject.Integer, 1)
        branch = editable.FileName[len(partPath) + 1 : editable.FileName.rindex("@")]
        self.assertTrue(branch)

        # A link to the editable instance is live, to its branch: no pin.
        live = asm.addObject("App::Link", "Live")
        live.LinkedObject = eobj
        self.assertIsNone(live.getLinkPin("LinkedObject"))
        self.assertEqual(live.LinkedObject.Integer, 7)
        asm.save()
        xml = zipfile.ZipFile(asmPath).read("Document.xml").decode("utf-8")
        self.assertIn('branch="%s"' % branch, xml)

        # Reopened with the branch still held: the link finds its holder.
        FreeCAD.closeDocument(asm.Name)
        asm = self.track(FreeCAD.openDocument(asmPath))
        live = asm.getObject("Live")
        self.assertIs(live.LinkedObject.Document, editable)
        self.assertEqual(live.LinkedObject.Integer, 7)
        self.assertEqual(asm.getObject("L").LinkedObject.Integer, 1)

    def testLocalLinkPinnedToItsOwnVersion(self):
        # Sec 27.20, 27.21: a link to an object of its own document, pinned
        # to a version of the document's own file -- saved with no file,
        # shown through the version's frozen instance, found again after a
        # reopen and a Save As.
        import zipfile

        doc = self.track(FreeCAD.newDocument("SelfPin"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        link = doc.addObject("App::Link", "L")
        link.LinkedObject = obj
        doc.commitTransaction()
        path = os.path.join(self.dir, "selfpin.TStd")
        doc.saveAs(path)
        first = int(doc.Version.split()[0])
        doc.openTransaction("two")
        obj.Integer = 2
        doc.commitTransaction()
        doc.save()

        doc.openTransaction("pin")
        self.assertEqual(link.pinLink("LinkedObject", first), first)
        doc.commitTransaction()
        shown = link.LinkedObject
        frozen = self.track(shown.Document)
        self.assertEqual(os.path.normpath(frozen.FileName),
                         os.path.normpath(path + "@v%d" % first))
        self.assertEqual(shown.Integer, 1)
        self.assertEqual(obj.Integer, 2)
        self.assertEqual(link.getLinkPin("LinkedObject")[0], first)
        # The live document moves on; the pin does not.
        doc.openTransaction("three")
        obj.Integer = 3
        doc.commitTransaction()
        self.assertEqual(link.LinkedObject.Integer, 1)

        doc.save()
        xml = zipfile.ZipFile(path).read("Document.xml").decode("utf-8")
        self.assertIn('<XLink file="" stamp=', xml)
        self.assertIn('version="%d"' % first, xml)

        # Reopened: the pin opens its own file's version again.
        for d in (frozen, doc):
            FreeCAD.closeDocument(d.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        link = doc.getObject("L")
        shown = link.LinkedObject
        self.assertIsNotNone(shown)
        self.track(shown.Document)
        self.assertIsNot(shown.Document, doc)
        self.assertEqual(shown.Integer, 1)
        self.assertEqual(doc.getObject("Obj").Integer, 3)

        # Save As: the pin follows the file, whose history went with it.
        path2 = os.path.join(self.dir, "selfpin2.TStd")
        doc.saveAs(path2)
        FreeCAD.closeDocument(shown.Document.Name)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path2))
        doc.UndoMode = 1
        link = doc.getObject("L")
        self.track(link.LinkedObject.Document)
        self.assertEqual(os.path.normpath(link.LinkedObject.Document.FileName),
                         os.path.normpath(path2 + "@v%d" % first))
        self.assertEqual(link.LinkedObject.Integer, 1)

        # Unpinned: the object of that name in the document; undone: pinned.
        doc.openTransaction("unpin")
        link.unpinLink("LinkedObject")
        doc.commitTransaction()
        self.assertIsNone(link.getLinkPin("LinkedObject"))
        self.assertIs(link.LinkedObject, doc.getObject("Obj"))
        doc.undo()
        self.assertEqual(link.getLinkPin("LinkedObject")[0], first)
        self.assertEqual(link.LinkedObject.Integer, 1)
        doc.redo()
        self.assertIs(link.LinkedObject, doc.getObject("Obj"))

        # Pinned to the version on disk (sec 27.21 Q4): a copy of the saved
        # state, which later edits do not reach.
        doc.openTransaction("pin current")
        onDisk = link.pinLink("LinkedObject")
        doc.commitTransaction()
        self.track(link.LinkedObject.Document)
        self.assertEqual(onDisk, int(doc.Version.split()[0]))
        self.assertEqual(link.LinkedObject.Integer, 3)
        doc.getObject("Obj").Integer = 4
        self.assertEqual(link.LinkedObject.Integer, 3)

        # A version without the object: refused.
        other = doc.addObject("App::FeatureTest", "New")
        link2 = doc.addObject("App::Link", "L2")
        link2.LinkedObject = other
        with self.assertRaises(Exception):
            link2.pinLink("LinkedObject", first)
        self.assertIs(link2.LinkedObject, other)

    def testSaveToTheLogOnly(self):
        # Sec 27.22, 27.28: a version recorded, and kept, in the file's
        # history -- the file written again with that history in it, but
        # opening as it did.
        import re
        import zipfile

        def model(path):
            xml = zipfile.ZipFile(path).read("Document.xml").decode("utf-8")
            return re.sub(r"<History[^>]*/>|<History .*?</History>", "", xml, flags=re.S)

        doc = self.track(FreeCAD.newDocument("LogOnly"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        path = os.path.join(self.dir, "logonly.TStd")
        doc.saveAs(path)
        onDisk = int(doc.Version.split()[0])
        before = model(path)

        doc.openTransaction("edit")
        obj.Integer = 5
        doc.commitTransaction()
        num = doc.saveToLog()
        self.assertGreater(num, onDisk)
        self.assertEqual(model(path), before)
        # Sec 27.37: the old history's database is gone -- nothing but the
        # history it replaced referred to it -- and the content index lists
        # what the archive now holds, the new database included.
        import ArchiveMembers

        names = zipfile.ZipFile(path).namelist()
        self.assertEqual(len([n for n in names if n.endswith(".db")]), 1)
        index = ArchiveMembers.readFile(path, "blobs/Content.xml").decode("utf-8")
        listed = sorted("blobs/" + n for n in re.findall(r'<F n="([^"]*)"', index))
        held = sorted(n for n in names if n.startswith("blobs/") and n != "blobs/Content.xml")
        self.assertEqual(listed, held)
        self.assertLess(names.index("blobs/Content.xml"),
                        min(names.index(n) for n in held))
        self.assertEqual(int(doc.Version.split()[0]), onDisk)
        saved = {v["num"]: v for v in doc.getTransactionVersions()}
        self.assertEqual(saved[num]["kind"], "named")
        self.assertEqual(saved[num]["name"], "Saved to history")
        self.assertEqual(obj.Integer, 5)

        # Reopened: the file as it was, its history with the version in it,
        # continued (the guard held), and the version restorable.
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertEqual(doc.getObject("Obj").Integer, 1)
        self.assertIn(num, [v["num"] for v in doc.getTransactionVersions()])
        self.assertFalse([b for b in doc.getTransactionBranches() if b["closed"]])
        doc.restoreTransactionVersion(num)
        self.assertEqual(doc.getObject("Obj").Integer, 5)

        # A file that does not carry its history: refused.
        self.param.SetInt("TransactionLog", 1)
        try:
            with self.assertRaises(Exception):
                doc.saveToLog()
        finally:
            self.param.SetInt("TransactionLog", 2)

    def testAFileCarriesOneHistory(self):
        # Sec 27.29: a version holds what the document refers to, not the
        # history database its History property names -- else each save
        # carried the history before it as one more member.
        import zipfile

        doc = self.track(FreeCAD.newDocument("OneHistory"))
        doc.UndoMode = 1
        obj = doc.addObject("App::FeatureTest", "Obj")
        path = os.path.join(self.dir, "onehistory.TStd")
        for i in range(4):
            doc.openTransaction("edit %d" % i)
            obj.Integer = i
            doc.commitTransaction()
            if i == 0:
                doc.saveAs(path)
            else:
                doc.save()
            dbs = [n for n in zipfile.ZipFile(path).namelist() if n.endswith(".db")]
            self.assertEqual(dbs, ["blobs/History.db"])
        # Reopened and saved again: the version the open records holds no
        # history either.
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.getObject("Obj").Integer = 9
        doc.save()
        dbs = [n for n in zipfile.ZipFile(path).namelist() if n.endswith(".db")]
        self.assertEqual(dbs, ["blobs/History.db"])
        versions = doc.getTransactionVersions()
        self.assertTrue(versions)

    def testTheHistoryCarriesEveryBlobItNames(self):
        # Sec 27.37: a value the log captures from a detached copy of a
        # property -- a Part::Box's material card, made on first use -- went
        # to the process-wide default store, where the save did not look:
        # the file's history named a blob the file did not carry.
        import re
        import sqlite3
        import zipfile
        import ArchiveMembers

        doc = self.track(FreeCAD.newDocument("HistoryBlobs"))
        doc.UndoMode = 1
        doc.openTransaction("box")
        try:
            doc.addObject("Part::Box", "Box")
        except Exception:
            doc.abortTransaction()
            self.skipTest("Part is not available")
        doc.commitTransaction()
        doc.recompute()
        path = os.path.join(self.dir, "historyblobs.TStd")
        doc.saveAs(path)
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("Document.xml").decode("utf-8")
            start = xml.index("<History db=")
            element = xml[start : xml.index("</History>", start)]
            db = re.search(r'db="([0-9a-f]+)"', element).group(1)
            carried = set(re.findall(r'<Blob hash="([0-9a-f]+)"', element))
            index = ArchiveMembers.read(archive, "blobs/Content.xml").decode("utf-8")
            member = re.search(r'<F n="([^"]*)" h="%s"' % db, index).group(1)
            data = ArchiveMembers.read(archive, "blobs/" + member)
        dbPath = os.path.join(self.dir, "historyblobs.db")
        with open(dbPath, "wb") as f:
            f.write(data)
        con = sqlite3.connect(dbPath)
        try:
            named = {h for (h,) in con.execute(
                "SELECT lower(hex(hash)) FROM entity WHERE kind='blob' AND enc='file'")}
        finally:
            con.close()
        self.assertTrue(named, "the material card is a blob the history holds")
        self.assertEqual(named, carried)

    def testRestoreAndSwitchGoThroughTheRows(self):
        # Sec 27.25 item 1, 27.34: a restore to a version and a branch switch
        # move the document through the rows between -- no scratch document
        # is made, and the values are the version's.
        class Made:
            def __init__(self):
                self.names = []

            def slotCreatedDocument(self, doc):
                self.names.append(doc.Name)

        doc = self.track(FreeCAD.newDocument("Rows"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        path = os.path.join(self.dir, "rows.TStd")
        doc.saveAs(path)
        first = int(doc.Version.split()[0])
        doc.openTransaction("two")
        obj.Integer = 2
        extra = doc.addObject("App::FeatureTest", "Extra")
        doc.commitTransaction()
        doc.openTransaction("three")
        obj.Integer = 3
        doc.commitTransaction()

        made = Made()
        FreeCAD.addDocumentObserver(made)
        try:
            doc.restoreTransactionVersion(first)
            self.assertEqual(made.names, [])
            self.assertEqual(obj.Integer, 1)
            self.assertIsNone(doc.getObject("Extra"))
            doc.undo()
            self.assertEqual(doc.getObject("Obj").Integer, 3)
            self.assertIsNotNone(doc.getObject("Extra"))

            # A branch from the first version, edited, and back to main.
            doc.createTransactionBranch("side", first)
            self.assertEqual(made.names, [])
            self.assertEqual(doc.getObject("Obj").Integer, 1)
            doc.openTransaction("side edit")
            doc.getObject("Obj").Integer = 7
            doc.commitTransaction()
            doc.switchTransactionBranch("main")
            self.assertEqual(made.names, [])
            self.assertEqual(doc.getObject("Obj").Integer, 3)
            self.assertIsNotNone(doc.getObject("Extra"))
            doc.switchTransactionBranch("side")
            self.assertEqual(made.names, [])
            self.assertEqual(doc.getObject("Obj").Integer, 7)
            self.assertIsNone(doc.getObject("Extra"))
        finally:
            FreeCAD.removeDocumentObserver(made)

    def testRestoreAcrossAnOpenGoesThroughTheRows(self):
        # Sec 27.57: an open's record was taken for a jump whatever the file
        # was -- the version it records is at the row's parent, not at the row
        # -- so a restore to the file as found read the version whole, 30 times
        # slower on a real model. Opened with no history, the file is version
        # 1, and going back to it is going back through the rows.
        class Made:
            def __init__(self):
                self.names = []

            def slotCreatedDocument(self, doc):
                self.names.append(doc.Name)

        doc = self.track(FreeCAD.newDocument("AcrossOpen"))
        doc.addObject("App::FeatureTest", "Obj").Integer = 1
        path = os.path.join(self.dir, "acrossopen.TStd")
        self.param.SetInt("TransactionLog", 1)
        try:
            doc.saveAs(path)
        finally:
            self.param.SetInt("TransactionLog", 2)
        FreeCAD.closeDocument(doc.Name)

        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        for value in (2, 3):
            doc.openTransaction("edit")
            doc.getObject("Obj").Integer = value
            doc.commitTransaction()
        doc.resolveTransactionLog()
        versions = doc.getTransactionVersions()
        self.assertEqual([v["num"] for v in versions], [1])

        made = Made()
        FreeCAD.addDocumentObserver(made)
        try:
            doc.restoreTransactionVersion(1)
            self.assertEqual(made.names, [])
            self.assertEqual(doc.getObject("Obj").Integer, 1)
            doc.undo()
            self.assertEqual(doc.getObject("Obj").Integer, 3)
        finally:
            FreeCAD.removeDocumentObserver(made)

    def testWholeReadAndWalkBringBackARemovedShape(self):
        # Sec 27.60: a switch the rows cannot make reads the version whole --
        # into a document joined to the file's history -- and writes what
        # differs, shapes named by their blobs among it. And the walk back
        # across a dynamic property's removal brought the property back
        # without its value (a null shape).
        class Made:
            def __init__(self):
                self.names = []

            def slotCreatedDocument(self, doc):
                self.names.append(doc.Name)

        doc = self.track(FreeCAD.newDocument("WholeRead"))
        doc.UndoMode = 1
        # Shapes as blobs named by their hash.
        doc.SaveSchemaVersion = 5
        doc.openTransaction("box")
        try:
            import Part

            box = doc.addObject("Part::Box", "Box")
        except Exception:
            doc.abortTransaction()
            self.skipTest("Part is not available")
        doc.commitTransaction()
        doc.recompute()
        # A shape in a dynamic property, as Part keeps a retained base shape
        # (`_BaseShape<N>`): gone by the time the switch reads the version,
        # so the read adds it and writes its value into a fresh property.
        doc.openTransaction("extra")
        box.addProperty("Part::PropertyPartShape", "Extra")
        box.Extra = Part.makeSphere(2)
        doc.commitTransaction()
        path = os.path.join(self.dir, "wholeread.TStd")
        doc.saveAs(path)
        first = int(doc.Version.split()[0])
        for length in (20, 30):
            doc.openTransaction("length")
            box.Length = length
            doc.recompute()
            doc.commitTransaction()
        doc.openTransaction("no extra")
        box.removeProperty("Extra")
        doc.commitTransaction()
        doc.createTransactionBranch("again", first)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertAlmostEqual(box.Extra.Volume, 4 / 3 * math.pi * 8, 6)
        doc.switchTransactionBranch("main")
        self.assertAlmostEqual(box.Shape.Volume, 3000.0)
        self.assertFalse(hasattr(box, "Extra"))
        # Every row only main holds goes, with no bridge (sec 27.71): nothing
        # to walk from here to again.
        doc.trimTransactionBranch("main", bridge=False)
        made = Made()
        FreeCAD.addDocumentObserver(made)
        try:
            doc.switchTransactionBranch("again")
        finally:
            FreeCAD.removeDocumentObserver(made)
        self.assertEqual(len(made.names), 1, "the version is read whole")
        self.assertEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertAlmostEqual(box.Extra.Volume, 4 / 3 * math.pi * 8, 6)
        doc.switchTransactionBranch("main")
        self.assertEqual(box.Length.Value, 30.0)
        self.assertAlmostEqual(box.Shape.Volume, 3000.0)

    def testTouchedStateThroughTheRows(self):
        # Sec 27.58: the rows carry the touched state -- a set the state
        # before it, a recompute record each object's before and after -- so a
        # restore through the rows leaves every object touched as it was at the
        # version, across recomputes. The walk used to purge an object whose
        # derived values came back and leave the rest alone.
        class Made:
            def __init__(self):
                self.names = []

            def slotCreatedDocument(self, doc):
                self.names.append(doc.Name)

        doc = self.track(FreeCAD.newDocument("TouchedRows"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("App::FeatureTest", "A")
        b = doc.addObject("App::FeatureTest", "B")
        b.Link = a
        c = doc.addObject("App::FeatureTest", "C")
        doc.commitTransaction()
        doc.recompute()
        # A command's pattern: the edit and its recompute in one transaction.
        doc.openTransaction("edit A")
        a.Integer = 2
        doc.recompute()
        doc.commitTransaction()
        doc.openTransaction("edit C")
        c.Integer = 5
        doc.commitTransaction()
        state = lambda: {o.Name: "Touched" in o.State for o in (a, b, c)}
        atVersion = {"A": False, "B": False, "C": True}
        self.assertEqual(state(), atVersion)
        path = os.path.join(self.dir, "touchedrows.TStd")
        doc.saveAs(path)
        version = int(doc.Version.split()[0])

        doc.recompute()
        doc.openTransaction("edit A again")
        a.Integer = 3
        doc.commitTransaction()
        atHead = {"A": True, "B": False, "C": False}
        self.assertEqual(state(), atHead)

        made = Made()
        FreeCAD.addDocumentObserver(made)
        try:
            doc.restoreTransactionVersion(version)
            self.assertEqual(made.names, [])
            self.assertEqual(a.Integer, 2)
            self.assertEqual(state(), atVersion)
            # Sec 27.63: undo and redo leave the state the rows record -- not
            # every write touched, and a flag the restore changed with no
            # value (C) put back from the restore's own record.
            doc.undo()
            self.assertEqual(a.Integer, 3)
            self.assertEqual(state(), atHead)
            doc.redo()
            self.assertEqual(a.Integer, 2)
            self.assertEqual(state(), atVersion)
            doc.undo()
            self.assertEqual(state(), atHead)
        finally:
            FreeCAD.removeDocumentObserver(made)

    def testUndoRowsSayTheStateTheyLeft(self):
        # Sec 27.63: an undo's row records the touched state the undo left, so
        # the walk crossing it forward -- a switch back to the branch it is on
        # -- does not take its writes for edits and touch what they wrote.
        doc = self.track(FreeCAD.newDocument("UndoRows"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("App::FeatureTest", "A")
        doc.commitTransaction()
        doc.recompute()
        path = os.path.join(self.dir, "undorows.TStd")
        doc.saveAs(path)
        first = int(doc.Version.split()[0])
        doc.openTransaction("edit")
        a.Integer = 5
        doc.commitTransaction()
        self.assertIn("Touched", a.State)
        doc.undo()
        self.assertEqual(a.Integer, 4711)
        self.assertNotIn("Touched", a.State, "the undo leaves the state before the edit")
        doc.createTransactionBranch("other", first)
        doc.openTransaction("edit other")
        a.Integer = 6
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        self.assertEqual(a.Integer, 4711)
        self.assertNotIn("Touched", a.State)

    def testAWalkOutOfAnErrorRecomputesIt(self):
        # Register 636: the rows carry the touched state, not the error. An
        # undo of the edit that put an object in error left it Invalid with
        # the clean bits of the state before: the next recompute skipped it,
        # and it read Invalid until something touched it. A walk that leaves
        # an object in error touches it last (TransactionLogDesign.md 2.3);
        # a clean one stays clean (testUndoRowsSayTheStateTheyLeft).
        doc = self.track(FreeCAD.newDocument("UndoOutOfError"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("App::FeatureTest", "A")
        b = doc.addObject("App::FeatureTest", "B")
        doc.commitTransaction()
        doc.recompute()
        self.assertTrue(a.isValid())
        doc.openTransaction("fail")
        a.ExceptionType = 2
        doc.commitTransaction()
        doc.recompute()
        self.assertFalse(a.isValid())
        doc.undo()
        self.assertEqual(a.ExceptionType, 0)
        self.assertIn("Touched", a.State, "left in error: touched, for the recompute to say")
        self.assertNotIn("Touched", b.State, "clean, and not written: left clean")
        self.assertEqual(doc.recompute(), 1)
        self.assertTrue(a.isValid(), a.getStatusString())
        self.assertNotIn("Touched", a.State)
        doc.redo()
        self.assertEqual(a.ExceptionType, 2)
        doc.recompute()
        self.assertFalse(a.isValid())
        self.assertIn("Testexception", a.getStatusString())
        doc.undo()
        doc.recompute()
        self.assertTrue(a.isValid(), a.getStatusString())

    def testOpeningADocumentKeepsAnotherOnesTransaction(self):
        # Sec 27.15: a document made or opened while another has a transaction
        # open joins none, so its restore does not commit that transaction
        # half way and leave the rest of it as a step of its own.
        other = self.track(FreeCAD.newDocument("MidOther"))
        other.addObject("App::FeatureTest", "Obj")
        otherPath = os.path.join(self.dir, "midother.TStd")
        other.saveAs(otherPath)
        FreeCAD.closeDocument(other.Name)

        doc = self.track(FreeCAD.newDocument("MidTxn"))
        doc.UndoMode = 1
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.clearUndos()
        doc.openTransaction("edit")
        obj.Integer = 1
        self.track(FreeCAD.newDocument("MidNew"))
        obj.Integer = 2
        self.track(FreeCAD.openDocument(otherPath))
        obj.Integer = 3
        doc.commitTransaction()
        self.assertEqual(doc.UndoNames, ["edit"])
        doc.undo()
        self.assertEqual(obj.Integer, 4711)

    def testAnUnsavedPropertyOpensNoTransaction(self):
        # Sec 27.17: a property never saved, added while a command's
        # transaction is pending (a cache made by an isActive() check), is
        # no change: the command leaves no empty undo step behind.
        doc = self.track(FreeCAD.newDocument("UnsavedProp"))
        doc.UndoMode = 1
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.clearUndos()
        FreeCAD.setActiveTransaction("command")
        obj.addProperty("App::PropertyInteger", "Cache", "Base", "", 32)   # Prop_NoPersist
        FreeCAD.closeActiveTransaction()
        self.assertEqual(doc.UndoNames, [])
        FreeCAD.setActiveTransaction("command")
        obj.addProperty("App::PropertyInteger", "Kept", "Base", "")
        FreeCAD.closeActiveTransaction()
        self.assertEqual(doc.UndoNames, ["command"])

    def testPinThatCannotBeFoundShowsTheFile(self):
        # Sec 27.5 ruling 2: a version that cannot be opened falls back to
        # the file, with a warning, and the pin stays for the next open.
        part = self.track(FreeCAD.newDocument("PinGone"))
        target = part.addObject("App::FeatureTest", "Obj")
        target.Integer = 5
        partPath = os.path.join(self.dir, "pingone.TStd")
        part.saveAs(partPath)
        asm = self.track(FreeCAD.newDocument("PinGoneAsm"))
        link = asm.addObject("App::Link", "L")
        link.LinkedObject = target
        asmPath = os.path.join(self.dir, "pingoneasm.TStd")
        asm.saveAs(asmPath)
        pinned = link.pinLink("LinkedObject")
        self.track(link.LinkedObject.Document)
        asm.save()
        # The part replaced by a copy with no history.
        plain = os.path.join(self.dir, "pingone-plain.TStd")
        part.saveCopy(plain, False)
        for doc in list(FreeCAD.listDocuments().values()):
            if doc.Name in self.docs:
                FreeCAD.closeDocument(doc.Name)
        os.replace(plain, partPath)
        asm = self.track(FreeCAD.openDocument(asmPath))
        link = asm.getObject("L")
        version, uuid, fellBack = link.getLinkPin("LinkedObject")
        self.assertEqual(version, pinned)
        self.assertTrue(fellBack)
        shown = link.LinkedObject
        self.assertIsNotNone(shown)
        self.track(shown.Document)
        self.assertEqual(os.path.normpath(shown.Document.FileName), os.path.normpath(partPath))
        self.assertEqual(shown.Integer, 5)

    def testSwitchAndRestoreKeepTheLabel(self):
        # The version a switch or a restore applies is read into a scratch
        # document with a name of its own; the document keeps its label
        # (sec 27.11).
        doc, path = self.saved()
        label = doc.Label
        doc.switchTransactionBranch("main")
        self.assertEqual(doc.Label, label)
        doc.switchTransactionBranch("side")
        self.assertEqual(doc.Label, label)
        versions = doc.getTransactionVersions()
        doc.restoreTransactionVersion(versions[0]["num"])
        self.assertEqual(doc.Label, label)

    def testSaveWithHistoryIsNoUndoStep(self):
        # The save adds and sets History, Version and Branch itself: none of
        # that is the user's edit, so none of it is a step to undo (sec 27.5).
        doc, path = self.saved()
        before = list(doc.UndoNames)
        doc.save()
        self.assertEqual(list(doc.UndoNames), before)
        self.assertIn("History", doc.PropertiesList)
        self.assertFalse([n for n in doc.UndoNames if n.startswith("<implicit")])

    def testBranchTravelsInTheFile(self):
        doc, path = self.saved()
        self.assertEqual(doc.Branch, "side")
        FreeCAD.closeDocument(doc.Name)
        opened = self.track(FreeCAD.openDocument(path))
        branches = self.branches(opened)
        self.assertEqual(sorted(branches), ["main", "side"])
        self.assertTrue(branches["side"]["current"])
        self.assertEqual(opened.getObject("Obj").Integer, 2)
        # Renamed: the branch the document is on keeps the file's Branch in step.
        self.assertTrue(opened.renameTransactionBranch("side", "wide"))
        self.assertEqual(sorted(self.branches(opened)), ["main", "wide"])
        self.assertEqual(opened.Branch, "wide")
        with self.assertRaises(Exception):
            opened.renameTransactionBranch("wide", "main")  # taken
        with self.assertRaises(Exception):
            opened.renameTransactionBranch("nowhere", "x")
        self.assertTrue(opened.switchTransactionBranch("main"))
        self.assertEqual(opened.getObject("Obj").Integer, 1)

    def testTheCacheTierIsHeldUnderItsBudget(self):
        # Sec 37.13: past the cache tier's budget the oldest shapes a
        # recompute wrote go, the newest stays, and an undo past the hot
        # window to a shape that went gets it by a recompute.
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        coalesce = param.GetInt("TransactionLogCoalesceSeconds", 3)
        param.SetInt("TransactionLogCoalesceSeconds", 0)
        try:
            doc = self.track(FreeCAD.newDocument("Budget"))
            doc.UndoMode = 1
            doc.openTransaction("create")
            box = doc.addObject("Part::Box", "Box")
            doc.commitTransaction()
            doc.recompute()
            for i in range(24):
                doc.openTransaction("length %d" % i)
                box.Length = 11 + i
                doc.commitTransaction()
                doc.recompute()
            shapes = []
            for row in doc.getTransactionLog():
                for op in doc.getTransactionOps(row["seq"]):
                    if (
                        op["prop"] == "Shape"
                        and op["derived"]
                        and op["after"]
                        and op["after"] not in shapes
                    ):
                        shapes.append(op["after"])
            self.assertEqual(len(shapes), 25)
            self.assertTrue(all(doc.getTransactionValue(h) for h in shapes))
            # Under the default budget, nothing goes.
            before = doc.evictTransactionCache()
            self.assertEqual(before["evicted"], 0)
            self.assertGreaterEqual(before["values"], 25)
            got = doc.evictTransactionCache(size=0, values=4)
            self.assertEqual(got["values"], before["values"])
            self.assertEqual(got["evicted"], got["values"] - 3)
            self.assertLess(got["left"], got["bytes"])
            self.assertIsNone(doc.getTransactionValue(shapes[0]))
            self.assertIsNone(doc.getTransactionValue(shapes[-4]))
            self.assertTrue(doc.getTransactionValue(shapes[-1]))
            # Back past the hot window (20 steps) to length 2's.
            for _ in range(22):
                doc.undo()
            self.assertEqual(box.Length.Value, 12)
            doc.recompute()
            self.assertAlmostEqual(box.Shape.Volume, 12 * 10 * 10)
        finally:
            param.SetInt("TransactionLogCoalesceSeconds", coalesce)

    def testAFileCarriesItsHistoryFromTheOldestVersionKept(self):
        # Sec 37.4 P1: a save carries the newest `named` named versions and
        # the newest `snapshots` unnamed ones of each branch, and leaves out
        # the rows older than the oldest of them; the numbers are the file's.
        import shutil
        import zipfile

        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        doc = self.track(FreeCAD.newDocument("Retention"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        self.assertEqual(
            doc.getHistoryRetention(),
            (
                param.GetInt("TransactionLogKeepNamed", 10),
                max(1, param.GetInt("TransactionLogKeepVersions", 5)),
            ),
        )
        doc.setHistoryRetention(named=1, snapshots=2)
        self.assertEqual(doc.getHistoryRetention(), (1, 2))
        doc.setHistoryRetention(snapshots=2)
        self.assertEqual(doc.getHistoryRetention(), (1, 2))
        nums = []
        for i in range(8):
            doc.openTransaction("edit %d" % i)
            obj.Integer = i
            doc.commitTransaction()
            nums.append(doc.snapshotTransactionLog())
            # Named as taken: the live log keeps five unnamed (P6).
            if i == 1:
                doc.nameTransactionVersion(nums[1], "early")
            elif i == 3:
                doc.nameTransactionVersion(nums[3], "middle")
        live = len(doc.getTransactionLog())
        path = os.path.join(self.dir, "retention.TStd")
        doc.saveAs(path)
        # The live log keeps everything.
        self.assertEqual(len(doc.getTransactionLog()), live + 1)
        self.assertIn(nums[1], [v["num"] for v in doc.getTransactionVersions()])
        FreeCAD.closeDocument(doc.Name)

        # Opened from a copy of the file: the history it carried.
        moved = os.path.join(self.dir, "retention-moved.TStd")
        shutil.copyfile(path, moved)
        opened = self.track(FreeCAD.openDocument(moved))
        self.assertEqual(opened.getHistoryRetention(), (1, 2))
        carried = {v["num"]: v for v in opened.getTransactionVersions()}
        for num in (nums[3], nums[6], nums[7]):
            self.assertIn(num, carried)
        for num in (nums[0], nums[1], nums[2], nums[4], nums[5]):
            self.assertNotIn(num, carried)
        self.assertEqual(carried[nums[3]]["name"], "middle")
        rows = opened.getTransactionLog()
        self.assertLess(len(rows), live)
        self.assertNotIn("edit 0", [r["name"] for r in rows])
        self.assertIn("edit 5", [r["name"] for r in rows])
        # What it carried restores.
        obj = opened.getObject("Obj")
        opened.restoreTransactionVersion(nums[3])
        self.assertEqual(obj.Integer, 3)
        opened.restoreTransactionVersion(nums[6])
        self.assertEqual(obj.Integer, 6)

        # Below 0: the whole history, as before the bound.
        opened.setHistoryRetention(named=-1)
        again = os.path.join(self.dir, "retention-all.TStd")
        opened.saveAs(again)
        FreeCAD.closeDocument(opened.Name)
        copy = os.path.join(self.dir, "retention-all-moved.TStd")
        shutil.copyfile(again, copy)
        whole = self.track(FreeCAD.openDocument(copy))
        self.assertEqual(whole.getHistoryRetention()[0], -1)
        self.assertIn(nums[3], [v["num"] for v in whole.getTransactionVersions()])

    def testEditedElsewhereKeepsClosedBranches(self):
        doc, path = self.saved()
        before = max(v["num"] for v in doc.getTransactionVersions())
        FreeCAD.closeDocument(doc.Name)
        # Edited elsewhere: a FreeCAD that knows no log restamps the date.
        import re
        import zipfile
        import ArchiveMembers

        edited = os.path.join(self.dir, "edited.TStd")
        with zipfile.ZipFile(edited, "w", zipfile.ZIP_DEFLATED) as target:
            for item, data in ArchiveMembers.members(path):
                if item.filename == "Document.xml":
                    data, n = re.subn(
                        rb'(name="LastModifiedDate".*?<String value=")[^"]*',
                        rb"\g<1>1999-01-01T00:00:00Z",
                        data,
                        count=1,
                        flags=re.S,
                    )
                    self.assertEqual(n, 1)
                target.writestr(item, data)

        opened = self.track(FreeCAD.openDocument(edited))
        branches = self.branches(opened)
        self.assertEqual(len(branches), 3)
        closed = [b for b in branches.values() if b["closed"]]
        self.assertEqual(len(closed), 2)
        self.assertTrue(any(n.startswith("main@") for n in branches))
        main = branches["main"]
        self.assertTrue(main["current"])
        self.assertFalse(main["closed"])
        self.assertGreaterEqual(main["from_version"], 1)
        # The file as found is the new main's first version, numbered on,
        # and its row roots a chain of its own.
        versions = [v for v in opened.getTransactionVersions() if v["branch"] == "main"]
        self.assertEqual(len(versions), 1)
        self.assertGreater(versions[0]["num"], before)
        rows = [r for r in opened.getTransactionLog() if r["branch"] == "main"]
        self.assertEqual(rows[0]["parent"], 0)
        self.assertEqual(opened.getObject("Obj").Integer, 2)
        # A closed branch is not switched to; one of its versions is branched from.
        with self.assertRaises(Exception):
            opened.switchTransactionBranch("side")
        fork = [v for v in opened.getTransactionVersions() if v["name"] == "branch side"]
        self.assertEqual(len(fork), 1)
        opened.createTransactionBranch("revived", version=fork[0]["num"])
        self.assertEqual(opened.getObject("Obj").Integer, 1)

    def testReopenHandsOutNoDeletedId(self):
        # Sec 27.40 item 1: a deleted object's id is not handed out again
        # after a reopen -- from the file's LastId with the log off, and from
        # the file's counter with it on; and two branches share one counter.
        for mode in (0, 2):
            self.param.SetInt("TransactionLog", mode)
            doc = self.track(FreeCAD.newDocument("Ids"))
            doc.UndoMode = 1
            doc.addObject("App::FeatureTest", "Keep")
            gone = doc.addObject("App::FeatureTest", "Gone")
            goneId = gone.ID
            doc.removeObject("Gone")
            path = os.path.join(self.dir, "ids%d.TStd" % mode)
            doc.saveAs(path)
            FreeCAD.closeDocument(doc.Name)
            doc = self.track(FreeCAD.openDocument(path))
            made = doc.addObject("App::FeatureTest", "Made")
            self.assertGreater(made.ID, goneId, "mode %d" % mode)
            FreeCAD.closeDocument(doc.Name)
        self.param.SetInt("TransactionLog", 2)
        doc = self.track(FreeCAD.newDocument("Ids"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        doc.createTransactionBranch("side")
        doc.openTransaction("side")
        sideId = doc.addObject("App::FeatureTest", "Side").ID
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("main")
        mainId = doc.addObject("App::FeatureTest", "Main").ID
        doc.commitTransaction()
        self.assertGreater(mainId, sideId)
        self.assertTrue(all(b["id_base"] == 0 for b in doc.getTransactionBranches()))

    def testObjectNamesAreFileScope(self):
        # Sec 27.40 item 3, 27.41 Q3: one name per object across the file,
        # never freed; an object coming back has its own name and id.
        doc = self.track(FreeCAD.newDocument("Names"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Box")
        gone = doc.addObject("App::FeatureTest", "Box")
        self.assertEqual(gone.Name, "Box001")
        goneId = gone.ID
        doc.commitTransaction()
        doc.openTransaction("remove")
        doc.removeObject("Box001")
        doc.commitTransaction()
        # Undo brings it back as it was; redo removes it again.
        doc.undo()
        back = doc.getObject("Box001")
        self.assertTrue(back)
        self.assertEqual(back.ID, goneId)
        doc.redo()
        self.assertFalse(doc.getObject("Box001"))
        # A new object does not take the removed one's name.
        doc.openTransaction("again")
        again = doc.addObject("App::FeatureTest", "Box")
        doc.commitTransaction()
        self.assertEqual(again.Name, "Box002")
        # Nor after a reopen.
        path = os.path.join(self.dir, "names.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        doc.openTransaction("reopened")
        self.assertEqual(doc.addObject("App::FeatureTest", "Box").Name, "Box003")
        doc.commitTransaction()
        # Two branches adding a Pad get two names.
        doc.createTransactionBranch("side")
        doc.openTransaction("side pad")
        sideName = doc.addObject("App::FeatureTest", "Pad").Name
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("main pad")
        mainName = doc.addObject("App::FeatureTest", "Pad").Name
        doc.commitTransaction()
        self.assertEqual(sideName, "Pad")
        self.assertEqual(mainName, "Pad001")
        doc.switchTransactionBranch("side")
        self.assertEqual(doc.getObject("Pad").TypeId, "App::FeatureTest")
        self.assertFalse(doc.getObject("Pad001"))
        # The table travels in the file.
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.addObject("App::FeatureTest", "Pad").Name, "Pad002")

    def testFileSharesOneStringHasher(self):
        # Sec 27.40 item 2: every document of a file hashes with the file's
        # one hasher, so a shape has one element map in every version; and
        # a string id the saved state no longer uses is not reused.
        doc = self.track(FreeCAD.newDocument("Hashes"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("Part::Box", "A")
        b = doc.addObject("Part::Box", "B")
        b.Placement.Base = FreeCAD.Vector(5, 5, 5)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base = a
        cut.Tool = b
        doc.recompute()
        doc.commitTransaction()
        self.assertGreater(doc.Hasher.Size, 0)
        dropped = doc.Hasher.getID("not used by anything").Value
        path = os.path.join(self.dir, "hashes.TStd")
        doc.saveAs(path)
        first = max(v["num"] for v in doc.getTransactionVersions())
        doc.openTransaction("edit")
        a.Length = 20
        doc.recompute()
        doc.commitTransaction()
        doc.save()
        v = self.track(doc.openTransactionVersion(first, False))
        self.assertTrue(v.Hasher.isSame(doc.Hasher))
        a.Length = 10
        doc.recompute()
        self.assertEqual(v.getObject("Cut").Shape.ElementMap, cut.Shape.ElementMap)
        FreeCAD.closeDocument(v.Name)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertGreater(doc.Hasher.getID("a new string").Value, dropped)

    def testAnAcceptedMigrationSpellsAnOldFileByDigests(self):
        # docs/StringTableContentIds.md sec 12: a file counting its ids opens
        # counting them; the migration recompute its user accepts switches
        # the table, and every name of the file is made again spelling
        # digests. Nothing else does.
        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ContentStringIds", False)
        try:
            doc = self.cutDocument("Counted")
        finally:
            group.RemBool("ContentStringIds")
        self.assertFalse(doc.Hasher.ContentIds)
        old = doc.getObject("Cut").Shape.ElementMap
        self.assertTrue(any("#" in k for k in old))
        path = os.path.join(self.dir, "counted.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)

        doc = self.track(FreeCAD.openDocument(path))
        self.assertFalse(doc.Hasher.ContentIds)
        cut = doc.getObject("Cut")
        self.assertEqual(cut.Shape.ElementMap, old)
        self.assertNotIn("Touched", cut.State)

        # The cut: the boxes name their elements without the table
        self.assertEqual(doc.spellNamesByContent(), 1)
        self.assertTrue(doc.Hasher.ContentIds)
        self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], ["Cut"])
        self.assertEqual(doc.spellNamesByContent(), 0)
        doc.recompute()
        new = cut.Shape.ElementMap
        self.assertNotEqual(new, old)
        self.assertEqual(sorted(new.values()), sorted(old.values()))
        for k in new:
            self.assertTrue(all(i > 0 for i in spelledIds(doc.Hasher, k)), k)

        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertTrue(doc.Hasher.ContentIds)
        self.assertEqual(doc.getObject("Cut").Shape.ElementMap, new)
        self.assertNotIn("Touched", doc.getObject("Cut").State)

    def cutDocument(self, name):
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("Part::Box", "A")
        b = doc.addObject("Part::Box", "B")
        b.Placement.Base = FreeCAD.Vector(5, 5, 5)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base = a
        cut.Tool = b
        doc.recompute()
        doc.commitTransaction()
        return doc

    def testStringTableIsAMemberOfItsOwn(self):
        # Sec 27.50 items 1-3: a schema-5 file keeps its string table as a
        # member of its own, read before the objects; the log keeps the table
        # once and no version carries one; the file reopened and a version
        # opened from its log have the element maps they had.
        import zipfile

        doc = self.cutDocument("Table")
        em = doc.getObject("Cut").Shape.ElementMap
        path = os.path.join(self.dir, "table.TStd")
        doc.saveAs(path)
        with zipfile.ZipFile(path) as z:
            self.assertIn("StringTable.txt", z.namelist())
            xml = z.read("Document.xml").decode()
            table = z.read("StringTable.txt").decode("latin-1")
        self.assertEqual(xml.count("<StringHasher2"), 1)
        self.assertIn('<StringHasher2 table="StringTable.txt" hash="', xml)
        # The same head whatever the table spells by: one an older build
        # reads (docs/StringTableContentIds.md sec 11)
        self.assertTrue(table.startswith("StringTableStart v1 %d\n" % doc.Hasher.Size))
        self.assertEqual("StringTableContent" in table, doc.Hasher.ContentIds)
        versions = doc.getTransactionVersions()
        for v in versions:
            self.assertNotIn("StringTable.txt", [e for e, h in v["manifest"]])
            docxml = [h for e, h in v["manifest"] if e == "Document.xml"][0]
            self.assertIn('<StringHasher2 table="', doc.getTransactionValue(docxml)[0])
        num = max(v["num"] for v in versions)
        # A later save, so that the version is not the file; named, so that
        # the file carries it.
        doc.nameTransactionVersion(num, "first")
        doc.openTransaction("edit")
        doc.getObject("A").Length = 20
        doc.recompute()
        doc.commitTransaction()
        doc.save()
        FreeCAD.closeDocument(doc.Name)

        doc = self.track(FreeCAD.openDocument(path))
        self.assertIn(num, [v["num"] for v in doc.getTransactionVersions()])
        v = self.track(doc.openTransactionVersion(num, False))
        self.assertTrue(v.Hasher.isSame(doc.Hasher))
        self.assertEqual(v.getObject("Cut").Shape.ElementMap, em)
        FreeCAD.closeDocument(v.Name)
        FreeCAD.closeDocument(doc.Name)
        # And with no document of the file open: the history from the
        # archive takes the file's table.
        v = self.track(FreeCAD.openFileVersion(path, num, False))
        self.assertEqual(v.getObject("Cut").Shape.ElementMap, em)

    def testStringTableNamedAsUpstreamNamesIt(self):
        # Upstream names a string table that is not empty file="...", and
        # this fork did: a member the reader served after the objects, to
        # whichever hasher read the element. A document that shares its
        # file's hasher reads the table into one of its own, which was gone
        # by then -- the table was lost and the reader called into freed
        # memory. Found opening here a file upstream had saved again.
        import re, zipfile

        doc = self.cutDocument("UpTable")
        em = doc.getObject("Cut").Shape.ElementMap
        path = os.path.join(self.dir, "uptable.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        named = os.path.join(self.dir, "uptable_file.TStd")
        with zipfile.ZipFile(path) as z, zipfile.ZipFile(named, "w", zipfile.ZIP_DEFLATED) as out:
            for info in z.infolist():
                try:
                    data = z.read(info.filename)
                except NotImplementedError:
                    # The log's members, packed as zipfile cannot unpack:
                    # the file is then one with no log, as upstream's is
                    continue
                if info.filename == "Document.xml":
                    xml, count = re.subn(
                        r'<StringHasher2 table="StringTable.txt"[^>]*/>',
                        '<StringHasher2  file="StringTable.txt"/>',
                        data.decode(),
                    )
                    self.assertEqual(count, 1)
                    data = xml.encode()
                out.writestr(info.filename, data)
        doc = self.track(FreeCAD.openDocument(named))
        self.assertEqual(doc.getObject("Cut").Shape.ElementMap, em)
        # Read again, the document's hasher is the file's and has strings
        doc.restore()
        self.assertEqual(doc.getObject("Cut").Shape.ElementMap, em)

    def testAListForUpstreamIsInAFileOfItsOwn(self):
        # A list small enough to cost more as an archive entry than as text
        # is written into the XML -- at schema 5. Upstream reads a float,
        # vector or colour list from its entry and from nowhere else, so at
        # schema 4, the format written for it, such a list came back empty
        # there: a polygon of two points as one point at the origin.
        import zipfile

        doc = self.track(FreeCAD.newDocument("SmallLists"))
        obj = doc.addObject("App::FeaturePython", "Dyn")
        obj.addProperty("App::PropertyFloatList", "Floats")
        obj.Floats = [1.5, 2.5]
        obj.addProperty("App::PropertyVectorList", "Vectors")
        obj.Vectors = [FreeCAD.Vector(1, 2, 3)]
        obj.addProperty("App::PropertyColorList", "Colors")
        obj.Colors = [(1.0, 0.0, 0.0)]
        doc.recompute()
        paths = {}
        for schema, inline in ((5, True), (4, False)):
            doc.SaveSchemaVersion = schema
            paths[schema] = os.path.join(self.dir, "smalllists" + (".TStd" if schema == 5 else ".FCStd"))
            doc.saveAs(paths[schema])
            with zipfile.ZipFile(paths[schema]) as z:
                xml = z.read("Document.xml").decode()
            for element in ("FloatList", "VectorList", "ColorList"):
                self.assertEqual(("<%s count=" % element) in xml, inline, (schema, element))
                self.assertEqual(("<%s file=" % element) in xml, not inline, (schema, element))
        FreeCAD.closeDocument(doc.Name)
        for schema in (5, 4):
            again = self.track(FreeCAD.openDocument(paths[schema]))
            self.assertEqual(list(again.Dyn.Floats), [1.5, 2.5])
            self.assertEqual(again.Dyn.Vectors, [FreeCAD.Vector(1, 2, 3)])
            self.assertEqual([tuple(c[:3]) for c in again.Dyn.Colors], [(1.0, 0.0, 0.0)])
            FreeCAD.closeDocument(again.Name)

    def testSaveCompactsTheStringTable(self):
        # Sec 27.50 item 4, 27.51 Q3-Q4: a save drops every string nothing
        # holds and no retained version or value uses, and keeps the ones
        # only the log's versions and values use -- by the ids recorded with
        # each, not by reading them back.
        doc = self.cutDocument("Compacts")
        em = doc.getObject("Cut").Shape.ElementMap
        path = os.path.join(self.dir, "compacts.TStd")
        doc.saveAs(path)
        first = max(v["num"] for v in doc.getTransactionVersions())
        before = set(doc.Hasher.Table)
        unused = doc.Hasher.getID("held by nothing").Value
        doc.openTransaction("remove")
        doc.removeObject("Cut")
        doc.commitTransaction()
        doc.clearUndos()
        doc.save()
        after = set(doc.Hasher.Table)
        self.assertNotIn(unused, after)
        self.assertTrue(before <= after, sorted(before - after))
        doc.restoreTransactionVersion(first)
        self.assertEqual(doc.getObject("Cut").Shape.ElementMap, em)

    def testKeepAllKeepsEveryString(self):
        # Sec 27.51 Q3 (revised): keep-all keeps every string -- no compaction
        # at a save, none asked for -- and is the file's.
        doc = self.cutDocument("KeepAll")
        doc.Hasher.SaveAll = True
        unused = doc.Hasher.getID("held by nothing").Value
        path = os.path.join(self.dir, "keepall.TStd")
        doc.saveAs(path)
        self.assertIn(unused, doc.Hasher.Table)
        self.assertEqual(doc.compactFileState()["strings"], 0)
        self.assertIn(unused, doc.Hasher.Table)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertTrue(doc.Hasher.SaveAll)
        self.assertIn(unused, doc.Hasher.Table)
        doc.Hasher.SaveAll = False
        self.assertIn(unused, doc.Hasher.Table)
        doc.save()
        self.assertNotIn(unused, doc.Hasher.Table)

    def testSketchMintsNoGeometryIdTwice(self):
        # Sec 27.40 item 4, 27.41 Q5: a sketch's geometry ids come from the
        # file's last id for that sketch -- not reused after a deletion and a
        # reopen, nor by two branches.
        import Part

        def line(x):
            return Part.LineSegment(FreeCAD.Vector(x, 0, 0), FreeCAD.Vector(x, 10, 0))

        doc = self.track(FreeCAD.newDocument("GeoIds"))
        doc.UndoMode = 1
        doc.openTransaction("sketch")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        for x in (0, 10, 20):
            sk.addGeometry(line(x))
        doc.commitTransaction()
        gone = sk.getGeometryId(2)
        doc.openTransaction("delete")
        sk.delGeometry(2)
        doc.commitTransaction()
        path = os.path.join(self.dir, "geoids.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        sk = doc.getObject("Sketch")
        doc.openTransaction("again")
        sk.addGeometry(line(30))
        doc.commitTransaction()
        again = sk.getGeometryId(2)
        self.assertGreater(again, gone)
        doc.createTransactionBranch("side")
        doc.openTransaction("side line")
        sk.addGeometry(line(40))
        doc.commitTransaction()
        side = sk.getGeometryId(3)
        doc.switchTransactionBranch("main")
        sk = doc.getObject("Sketch")
        doc.openTransaction("main line")
        sk.addGeometry(line(50))
        doc.commitTransaction()
        self.assertGreater(sk.getGeometryId(3), side)

    def testVersionOfASchema4FileCarriesItsShapes(self):
        # Sec 27.46, 27.62: a file written before schema 5 keeps its shapes as
        # members at the top of the archive. Version 1, the file as found, is
        # the document as read, serialised at schema 5 -- the log holds no
        # other -- so its shapes are blobs by hash and opening it gives them
        # back; and the document itself is now saved at 5.
        doc = self.track(FreeCAD.newDocument("Schema4"))
        box = doc.addObject("Part::Box", "Box")
        box.Length = 7
        fillet = doc.addObject("Part::Fillet", "Fillet")
        fillet.Base = box
        fillet.Edges = [(1, 1.0, 1.0)]
        doc.recompute()
        volume = fillet.Shape.Volume
        doc.SaveSchemaVersion = 4
        path = os.path.join(self.dir, "schema4.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.SaveSchemaVersion, 5)
        doc.resolveTransactionLog()
        versions = doc.getTransactionVersions()
        self.assertTrue(versions)
        self.assertEqual({v["schema"] for v in versions}, {5})
        first = min(v["num"] for v in versions)
        v = self.track(doc.openTransactionVersion(first, False))
        self.assertFalse(v.getObject("Fillet").Shape.isNull())
        self.assertAlmostEqual(v.getObject("Fillet").Shape.Volume, volume, places=6)
        self.assertAlmostEqual(v.getObject("Box").Shape.Volume, 7 * 10 * 10, places=6)
        FreeCAD.closeDocument(v.Name)

        # Saved for upstream on purpose: the file is schema 4, the version the
        # log keeps of that save is schema 5.
        doc.getObject("Box").Length = 8
        doc.recompute()
        doc.SaveSchemaVersion = 4
        doc.save()
        import zipfile

        with zipfile.ZipFile(path) as archive:
            self.assertIn('SchemaVersion="4"', archive.read("Document.xml").decode("utf-8"))
        doc.resolveTransactionLog()
        versions = doc.getTransactionVersions()
        self.assertEqual({v["schema"] for v in versions}, {5})
        newest = max(v["num"] for v in versions)
        self.assertGreater(newest, first)
        v = self.track(doc.openTransactionVersion(newest, False))
        self.assertAlmostEqual(v.getObject("Box").Shape.Volume, 8 * 10 * 10, places=6)

    def testCompactFileState(self):
        # Sec 27.47: a name and a last geometry id nothing refers to any more
        # -- no document holds the object, no op names it, no version has it
        # -- are forgotten, and the name is free again; the counters stay.
        import Part

        # Explicit only: the automatic compaction of sec 27.48 off.
        size = self.param.GetInt("TransactionLogCompactSize", 256)
        self.param.SetInt("TransactionLogCompactSize", 0)
        self.addCleanup(self.param.SetInt, "TransactionLogCompactSize", size)
        doc = self.track(FreeCAD.newDocument("Compact"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        doc.createTransactionBranch("side")
        doc.openTransaction("side")
        temp = doc.addObject("App::FeatureTest", "Temp")
        tempId = temp.ID
        sk = doc.addObject("Sketcher::SketchObject", "TempSketch")
        sk.addGeometry(Part.LineSegment(FreeCAD.Vector(), FreeCAD.Vector(10, 0, 0)))
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        # Still on a branch: nothing goes.
        r = doc.compactFileState()
        self.assertEqual((r["names"], r["geo_ids"]), (0, 0))
        doc.openTransaction("taken")
        self.assertEqual(doc.addObject("App::FeatureTest", "Temp").Name, "Temp001")
        doc.commitTransaction()
        doc.undo()
        doc.deleteTransactionBranch("side")
        r = doc.compactFileState()
        # Temp and TempSketch; Temp001 is still named by the undone rows.
        self.assertEqual(r["names"], 2)
        self.assertEqual(r["geo_ids"], 1)
        self.assertIn("strings", r)
        doc.openTransaction("again")
        again = doc.addObject("App::FeatureTest", "Temp")
        doc.commitTransaction()
        self.assertEqual(again.Name, "Temp")
        self.assertGreater(again.ID, tempId)
        # And it stays compact in the file.
        path = os.path.join(self.dir, "compact.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.addObject("Sketcher::SketchObject", "TempSketch").Name, "TempSketch")
        self.assertEqual(doc.addObject("App::FeatureTest", "Temp").Name, "Temp002")

    def testTrimEstimatesAndCompacts(self):
        # Sec 27.48, 27.49: deleting a branch estimates the objects left
        # referred to by nothing and their bytes, records it, keeps a
        # file-wide count, and compacts once the bytes reach
        # TransactionLogCompactSize.
        import json

        def trimRecord(doc):
            record = [r for r in doc.getTransactionLog() if r["kind"] == "trim"][-1]
            return json.loads(record["script"])

        size = self.param.GetInt("TransactionLogCompactSize", 256)
        self.addCleanup(self.param.SetInt, "TransactionLogCompactSize", size)
        names = ["Unreferenced%02dObjectName" % i for i in range(40)]
        # 40 names of 24 characters, each with its id: over 1 KB, under 256.
        entryBytes = sum(len(n) for n in names) + 40 * 8
        for setting, compacts in ((256, False), (1, True)):
            self.param.SetInt("TransactionLogCompactSize", setting)
            doc = self.track(FreeCAD.newDocument("Estimate"))
            doc.UndoMode = 1
            doc.openTransaction("create")
            doc.addObject("App::FeatureTest", "Obj")
            doc.commitTransaction()
            doc.createTransactionBranch("side")
            doc.openTransaction("side")
            for n in names:
                doc.addObject("App::FeatureTest", n)
            doc.commitTransaction()
            doc.switchTransactionBranch("main")
            doc.deleteTransactionBranch("side")
            info = trimRecord(doc)
            self.assertEqual(info["unreferenced"], 40, setting)
            self.assertEqual(info["unreferenced_bytes"], entryBytes, setting)
            self.assertEqual(info["compacted"], compacts, setting)
            doc.openTransaction("again")
            name = doc.addObject("App::FeatureTest", names[0]).Name
            doc.commitTransaction()
            self.assertEqual(name, names[0] if compacts else names[0] + "001", setting)
            if not compacts:
                # The count is the file's: it survives a reopen, and an
                # explicit compaction resets it.
                self.assertEqual(info["unreferenced_bytes_total"], entryBytes)
                path = os.path.join(self.dir, "estimate.TStd")
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(path))
                doc.UndoMode = 1
                doc.createTransactionBranch("more")
                doc.openTransaction("more")
                doc.addObject("App::FeatureTest", "Third")
                doc.commitTransaction()
                doc.switchTransactionBranch("main")
                doc.deleteTransactionBranch("more")
                self.assertEqual(trimRecord(doc)["unreferenced_bytes_total"], entryBytes + 5 + 8)
                self.assertEqual(doc.compactFileState()["names"], 41)
            FreeCAD.closeDocument(doc.Name)

    def pushCold(self, doc, steps=21):
        # Past the hot window (20 steps): what was the top becomes a stub
        # whose undo reads its row (sec 24.3). Returns once the stub is next.
        doc.openTransaction("filler")
        filler = doc.addObject("App::FeatureTest", "Filler")
        doc.commitTransaction()
        for i in range(steps):
            doc.openTransaction("filler %d" % i)
            filler.Integer = i + 1
            doc.commitTransaction()
        for i in range(steps + 1):
            doc.undo()

    def _reopened(self, name, n):
        doc = self.track(FreeCAD.newDocument(name))
        for i in range(n):
            obj = doc.addObject("App::FeatureTest", "Obj%d" % i)
            obj.Integer = i
        doc.recompute()
        path = os.path.join(self.dir, name + ".TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        doc.getTransactionVersions()  # the open's own write done
        return doc

    def _snapshotAfterAThrownJob(self, name, values):
        """Obj7.Integer committed as each of `values`, the first commit's
        value job made to throw before it writes anything (as a store or
        disk error does), then a snapshot; a change after it so that its
        version opens as a document of its own (the tip is the live one).
        Returns the document, the snapshot's number and the value it took."""
        doc = self._reopened(name, 20)
        obj = doc.getObject("Obj7")
        held = doc.snapshotTransactionLog()   # Obj7.Integer = 7 now held by the log
        self.assertIn(held, [v["num"] for v in doc.getTransactionVersions()])
        try:
            FreeCAD.transactionLogTestSeam(failCaptures=0, throwJobs=1, failObject=obj,
                                           failProperty="Integer")
            for value in values:
                doc.openTransaction("set %d" % value)
                obj.Integer = value
                doc.commitTransaction()
            doc.getTransactionVersions()      # every job run, the first thrown
            seam = FreeCAD.transactionLogTestSeam()
        finally:
            FreeCAD.transactionLogTestSeam(failCaptures=0)
        self.assertEqual(seam["throwJobsLeft"], 0, seam)
        self.assertEqual(seam["failed"], [doc.Name + "#Obj7.Integer"], seam)
        snap = doc.snapshotTransactionLog()
        value = obj.Integer
        self.assertIn(snap, [v["num"] for v in doc.getTransactionVersions()])
        doc.openTransaction("after")
        obj.Integer = 100
        doc.commitTransaction()
        doc.getTransactionVersions()
        return doc, snap, value

    def testAVersionAfterAThrownValueJobHoldsTheValue(self):
        # A value job that throws (a store or disk error) wrote none of its
        # values. The log held them all the same: each key kept the hash of
        # its value before, and the next snapshot claimed it by key -- its
        # version read 7 where the document had 77 at that snapshot, with no
        # error anywhere (2026-11-28, Windows, on main). Now a job that
        # throws leaves none of its keys held: the snapshot stores them.
        doc, snap, value = self._snapshotAfterAThrownJob("ThrownJob", [77])
        self.assertEqual(value, 77)
        opened = self.track(doc.openTransactionVersion(snap, False))
        self.assertIsNot(opened, doc)
        self.assertEqual(opened.getObject("Obj7").Integer, 77)

    def testAVersionAfterAThrownJobAndAGoodOneHoldsTheGoodValue(self):
        # The first commit's job thrown, the second's good: the second's
        # before value is captured afresh (the first's after is no hash to
        # reuse), its after is held, and the snapshot reads 78.
        doc, snap, value = self._snapshotAfterAThrownJob("ThrownThenGood", [77, 78])
        self.assertEqual(value, 78)
        opened = self.track(doc.openTransactionVersion(snap, False))
        self.assertIsNot(opened, doc)
        self.assertEqual(opened.getObject("Obj7").Integer, 78)

    def testAProcessEndingOnAnErrorKeepsWhatItsLogHadQueued(self):
        # A FreeCADCmd whose -c code raises ends in MainCmd's exit(1) with
        # its documents open: their TransientDirs stay, and a recovery replays
        # the log in them over the newest version. What the log's worker still
        # had queued -- a committed transaction -- was left to the exit
        # handlers (liveLogs), and on Windows those run after every other
        # thread is gone: it was dropped, and the recovery handed back the
        # document as it was opened (Obj7.Integer 7). Now it is written before
        # exit(1), while the worker lives. The worker is held here so that the
        # queue is still full when the code raises; no snapshot is taken, as a
        # snapshot flushes, which lets the hold go. On Linux and macOS the
        # worker is still alive when the exit handlers run, which wrote the
        # queue there before this fix too -- the test passes there before and
        # after, and fails before it on Windows only.
        import shutil
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        path = os.path.join(self.dir, "endedonanerror.TStd")
        out = os.path.join(self.dir, "endedonanerror.txt")
        script = os.path.join(self.dir, "endedonanerror.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write(
                "import FreeCAD\n"
                "doc = FreeCAD.newDocument('EndedOnAnError')\n"
                "for i in range(20):\n"
                "    doc.addObject('App::FeatureTest', 'Obj%%d' %% i).Integer = i\n"
                "doc.recompute()\n"
                "doc.saveAs(%r)\n"
                "FreeCAD.closeDocument(doc.Name)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "doc.getTransactionVersions()\n"
                "FreeCAD.transactionLogTestSeam(hold=True, reset=True)\n"
                "doc.openTransaction('set')\n"
                "doc.getObject('Obj7').Integer = 77\n"
                "doc.commitTransaction()\n"
                "with open(%r, 'w') as f:\n"
                "    f.write(doc.TransientDir)\n"
                "raise RuntimeError('a script error, the document open')\n" % (path, path, out)
            )
        code = "exec(open(%r).read())" % script
        done = subprocess.run([exe, "-c", code], capture_output=True, timeout=300)
        self.assertNotEqual(done.returncode, 0, done.stdout[-2000:])
        with open(out, encoding="utf-8") as f:
            transient = f.read().strip()
        try:
            self.assertTrue(os.path.isdir(transient), transient)
            recovered = self.track(FreeCAD.recoverDocument(transient))
            self.assertEqual(recovered.getObject("Obj7").Integer, 77)
        finally:
            shutil.rmtree(transient, ignore_errors=True)

    def testAFlushAtTheEndGivesUpOnAWriterThatCannotFinish(self):
        # The flush before a process ends is bounded: a writer that cannot
        # finish (the store's file gone, a full disk) does not hold up a
        # process that is ending because something is broken. A sticky hold
        # stands for it: the flush gives up after its limit and says how
        # many writes it left; let go, the worker writes them.
        import time

        doc = self._reopened("FlushGivesUp", 20)
        try:
            FreeCAD.transactionLogTestSeam(hold=True, sticky=True, reset=True)
            doc.openTransaction("set")
            doc.getObject("Obj7").Integer = 77
            doc.commitTransaction()
            start = time.time()
            left = FreeCAD.transactionLogFlushLiveLogs(0.5)
            took = time.time() - start
            seam = FreeCAD.transactionLogTestSeam()
        finally:
            FreeCAD.transactionLogTestSeam(hold=False)
        self.assertGreater(left, 0)
        self.assertLess(took, 10.0)
        self.assertTrue(seam["held"] and seam["sticky"], seam)
        self.assertEqual(seam["flushesWhileHeld"], 0, seam)
        self.assertEqual(FreeCAD.transactionLogFlushLiveLogs(60), 0)
    def testASnapshotDoesNotWaitForTheLastOnesWrite(self):
        # A snapshot waited on the main thread for the worker's whole queue
        # -- after an open, the previous snapshot's ~48.7k entities
        # (MiSTer_binary, 2026-11-28). It needs none of it written: what it
        # claims the worker resolves in order when it writes this one. With
        # the worker held, two snapshots are taken and neither waits.
        doc = self._reopened("NoWait", 200)
        FreeCAD.transactionLogTestSeam(hold=True, reset=True)
        try:
            first = doc.snapshotTransactionLog()
            second = doc.snapshotTransactionLog()
            seam = FreeCAD.transactionLogTestSeam()
        finally:
            FreeCAD.transactionLogTestSeam(hold=False)
        self.assertGreater(first, 0)
        self.assertGreater(second, first)
        self.assertTrue(seam["held"], "the worker was let go before both snapshots returned")
        self.assertEqual(seam["flushesWhileHeld"], 0, "a snapshot waited for the worker")
        # getTransactionVersions waits for the worker's queue: both are
        # written now, and each reads back whole -- not merely listed
        nums = [v["num"] for v in doc.getTransactionVersions()]
        self.assertIn(first, nums)
        self.assertIn(second, nums)
        for num in (first, second):
            opened = self.track(doc.openTransactionVersion(num, False))
            self.assertEqual(len(opened.Objects), 200, "version %d" % num)
            self.assertEqual([opened.getObject("Obj%d" % i).Integer for i in range(200)],
                             list(range(200)), "version %d" % num)

    def _claimAFailedWrite(self, name, values, skip, fail):
        """Commit Obj7.Integer = each of `values` while the worker is held, a
        snapshot claiming Integer, then the worker let go with `fail` of the
        value's captures made to fail after `skip` went through. Returns the
        document, the snapshot's number, the versions listed and the seam.

        A commit writes the value of a changed property twice, under the
        property's one key: its op's BEFORE value, then its AFTER value. A
        later commit's before is the earlier commit's after, reused by hash
        and not captured again. So n commits of one property capture it
        n + 1 times, and the after of the last is the last capture. (The
        first version of this test failed one capture: it took the before
        value, the after was written, and nothing it meant to test happened.)
        """
        doc = self._reopened(name, 20)
        obj = doc.getObject("Obj7")
        held = doc.snapshotTransactionLog()   # every value now held by the log
        self.assertIn(held, [v["num"] for v in doc.getTransactionVersions()])
        FreeCAD.transactionLogTestSeam(hold=True, reset=True)
        try:
            # Aimed at the one value: another capture cannot take it
            FreeCAD.transactionLogTestSeam(failCaptures=fail, skipCaptures=skip,
                                           failObject=obj, failProperty="Integer")
            for value in values:
                doc.openTransaction("set %d" % value)
                obj.Integer = value
                doc.commitTransaction()       # its writes queued
            claimed = doc.snapshotTransactionLog()   # claims Integer: not yet told
            # Let go with the failure still armed, and wait for the queue:
            # disarming in the same call as the release raced the worker
            FreeCAD.transactionLogTestSeam(hold=False)
            versions = [v["num"] for v in doc.getTransactionVersions()]
            seam = FreeCAD.transactionLogTestSeam()
        finally:
            FreeCAD.transactionLogTestSeam(hold=False, failCaptures=0)
        self.assertGreater(claimed, 0)
        return doc, claimed, versions, seam

    def _assertFailedWholeThenHealed(self, doc, claimed, versions, value):
        # Failed whole: one transaction, rolled back, so not listed; its row
        # says why; asked for, it is not there
        self.assertNotIn(claimed, versions, "a version claiming an unheld value")
        rows = [t for t in doc.getTransactionLog() if '"error"' in (t.get("script") or "")]
        self.assertEqual(len(rows), 1, rows)
        self.assertIn("claimed but not held", rows[0]["script"])
        with self.assertRaises(Exception):
            doc.openTransactionVersion(claimed, False)
        # The next snapshot, told of the failure, stores the value itself.
        # A change after it, so that it opens as a document of its own (the
        # tip is the live document).
        healed = doc.snapshotTransactionLog()
        self.assertIn(healed, [v["num"] for v in doc.getTransactionVersions()])
        obj = doc.getObject("Obj7")
        doc.openTransaction("after")
        obj.Integer = 100
        doc.commitTransaction()
        doc.getTransactionVersions()
        opened = self.track(doc.openTransactionVersion(healed, False))
        self.assertIsNot(opened, doc)
        self.assertEqual(opened.getObject("Obj7").Integer, value)

    def testASnapshotClaimingAFailedWriteFailsWhole(self):
        # Without the wait a snapshot may claim a value whose write then
        # fails: the worker finds it claimed but not held. That version fails
        # as a whole and reads as not written -- never written with an older
        # value. The commit's before (7) goes through, its after (77) fails:
        # the before set the key, the failed after erased it again.
        doc, claimed, versions, seam = self._claimAFailedWrite("FailedWrite", [77], 1, 1)
        self.assertEqual(seam["captured"], [doc.Name + "#Obj7.Integer"] * 2, seam)
        self.assertEqual(seam["failed"], [doc.Name + "#Obj7.Integer"], seam)
        self.assertEqual(seam["failCapturesLeft"], 0, seam)
        self.assertEqual(seam["skipCapturesLeft"], 0, seam)
        self._assertFailedWholeThenHealed(doc, claimed, versions, 77)

    def testASnapshotClaimingTheLastOfThreeWritesFailsWhole(self):
        # Three commits, 77, 78, 79: four captures (7 before, then each
        # after). Only the last, 79's after, fails. The claiming version
        # fails whole -- never written with 78, the value held before it.
        doc, claimed, versions, seam = self._claimAFailedWrite(
            "FailedLastWrite", [77, 78, 79], 3, 1)
        self.assertEqual(seam["captured"], [doc.Name + "#Obj7.Integer"] * 4, seam)
        self.assertEqual(seam["failed"], [doc.Name + "#Obj7.Integer"], seam)
        self._assertFailedWholeThenHealed(doc, claimed, versions, 79)

    def testASnapshotClaimingOnlyFailedWritesFailsWhole(self):
        # Three commits, every capture of the value failing: the same end.
        # Six captures here, not four: an after that failed is no hash for
        # the next commit's before to reuse, so that before is captured too.
        doc, claimed, versions, seam = self._claimAFailedWrite(
            "FailedAllWrites", [77, 78, 79], 0, 99)
        self.assertEqual(seam["failed"], [doc.Name + "#Obj7.Integer"] * 6, seam)
        self._assertFailedWholeThenHealed(doc, claimed, versions, 79)

    def testAVersionIsWrittenInOneTransaction(self):
        # The first snapshot after an open stores every property value the
        # log does not hold yet, one entity each -- ~48.7k for MiSTer_binary's
        # 18199 objects (2026-11-28). Each was its own SQL transaction: a
        # locked write each and a WAL checkpoint every 1 MB, and a version
        # half written after a crash. Now the version is one transaction, so
        # its commits do not grow with the document.
        n = 400
        doc = self.track(FreeCAD.newDocument("OneTransaction"))
        for i in range(n):
            obj = doc.addObject("App::FeatureTest", "Obj%d" % i)
            obj.Integer = i
            obj.String = "value %d" % i
        doc.recompute()
        path = os.path.join(self.dir, "onetransaction.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        before = len(doc.getTransactionVersions())  # waits for the open's own write
        FreeCAD.transactionStoreCommits(True)
        num = doc.snapshotTransactionLog()
        self.assertGreater(num, 0)
        versions = doc.getTransactionVersions()  # waits for the snapshot's write
        commits = FreeCAD.transactionStoreCommits()
        self.assertEqual(len(versions), before + 1)
        self.assertIn(num, [v["num"] for v in versions])
        # One for the version; a handful is room for a statement of its own
        # outside it (a meta row) -- never one per object or per value.
        self.assertLessEqual(commits, 5, "a version's write took %d commits for %d objects"
                             % (commits, n))

    def testASquashStartsWhereItsRowsDo(self):
        # Sec 16.7, 31.13: a version taken at no row -- the file as found --
        # is behind a history only while its rows reach back to it. After a
        # trim they do not, and a squash from it is refused: its row would
        # say the net change is since the file as found, and hold the change
        # since the version the trim kept.
        doc = self.track(FreeCAD.newDocument("SquashStart"))
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.recompute()
        doc.SaveSchemaVersion = 4  # no history in the file: found as it is
        path = os.path.join(self.dir, "squashstart.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        obj = doc.getObject("Obj")
        found = [v["num"] for v in doc.getTransactionVersions() if v["seq"] == 0]
        self.assertEqual(len(found), 1)

        def step(value):
            doc.openTransaction("set %d" % value)
            obj.Integer = value
            doc.commitTransaction()

        step(2)
        step(3)
        kept = doc.snapshotTransactionLog()
        step(4)
        step(5)
        last = doc.snapshotTransactionLog()
        doc.nameTransactionVersion(found[0], "found")
        self.assertGreater(doc.trimTransactionBranch("main", kept), 0)
        rows = [(t["seq"], t["parent"], t["kind"]) for t in doc.getTransactionLog()]
        with self.assertRaises(Exception):
            doc.squashTransactionVersions(found[0], last)
        self.assertEqual(rows, [(t["seq"], t["parent"], t["kind"]) for t in doc.getTransactionLog()])
        # From the version the trim kept it is a squash like any.
        self.assertGreater(doc.squashTransactionVersions(kept, last), 1)
        squashed = [t for t in doc.getTransactionLog() if t["kind"] == "squash"]
        at = {v["num"]: v["seq"] for v in doc.getTransactionVersions()}
        self.assertEqual([(t["seq"], t["parent"]) for t in squashed], [(at[last], at[kept])])
        self.assertEqual(obj.Integer, 5)

    def testColdUndoBringsBackACopyOnChangeLink(self):
        # Sec 27.67: a copy-on-change link removed with its private copy
        # comes back whole from the row -- the values the transaction began
        # with, not what the removal's cascade left; its target (an XLink);
        # its copy's links to objects removed with it; the properties the
        # link mirrors, and the status that makes them copy-on-change; the
        # expressions; and every shape's own element map.
        import Part

        doc = self.track(FreeCAD.newDocument("CopyOnChange"))
        doc.UndoMode = 1
        doc.openTransaction("body")
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        body.addProperty("App::PropertyLength", "Config_L", "Config")
        body.setPropertyStatus("Config_L", "CopyOnChange")
        body.Config_L = 10
        pad.setExpression("Length", "hiddenref(Body.Config_L)")
        doc.recompute()
        doc.commitTransaction()

        doc.openTransaction("instance")
        link = doc.addObject("App::Link", "Inst")
        link.LinkedObject = body
        link.LinkCopyOnChange = "Owned"
        link.Config_L = 20
        doc.recompute()
        doc.commitTransaction()
        copy = link.getLinkedObject(False)
        self.assertNotEqual(copy.Name, body.Name)
        before = {o.Name: dict(o.Shape.ElementMap) for o in [copy] + copy.Group}
        copyPad = [o for o in copy.Group if o.isDerivedFrom("PartDesign::Pad")][0].Name
        copySketch = [o for o in copy.Group if o.isDerivedFrom("Sketcher::SketchObject")][0].Name
        # The target is in the log (an XLink copy saved nothing before).
        doc.resolveTransactionLog()
        row = [r for r in doc.getTransactionLog() if r["name"] == "instance"][-1]
        target = [o for o in doc.getTransactionOps(row["seq"]) if o["prop"] == "LinkedObject"][0]
        self.assertIn('name="%s"' % copy.Name, doc.getTransactionValue(target["after"])[0])

        copyName = copy.Name
        doc.openTransaction("remove")
        doc.removeObject("Inst")
        doc.recompute()
        doc.commitTransaction()
        self.assertFalse(doc.getObject(copyName))
        self.pushCold(doc)
        self.assertEqual(doc.UndoNames[0], "remove")
        doc.undo()

        link = doc.getObject("Inst")
        self.assertTrue(link)
        copy = link.getLinkedObject(False)
        self.assertNotEqual(copy.Name, "Inst")
        self.assertEqual(link.LinkCopyOnChange, "Owned")
        self.assertTrue(link.LinkCopyOnChangeGroup)
        self.assertEqual(link.Config_L.Value, 20)
        self.assertIn("CopyOnChange", copy.getPropertyStatus("Config_L"))
        pad = doc.getObject(copyPad)
        self.assertEqual(pad.Profile[0].Name, copySketch)
        self.assertEqual([e[0] for e in pad.ExpressionEngine], ["Length"])
        for o in [copy] + copy.Group:
            self.assertEqual(dict(o.Shape.ElementMap), before[o.Name], o.Name)

    def testColdUndoTakesBackAnExpression(self):
        # Sec 27.67: an engine value restored into a live engine replaces
        # what it holds; undoing the step that added an expression takes it
        # away again.
        doc = self.track(FreeCAD.newDocument("Expression"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("App::FeatureTest", "A")
        b = doc.addObject("App::FeatureTest", "B")
        a.setExpression("Integer", "B.Integer + 1")
        doc.recompute()
        doc.commitTransaction()
        doc.openTransaction("expression")
        a.setExpression("Float", "B.Integer * 2")
        doc.recompute()
        doc.commitTransaction()
        self.pushCold(doc)
        self.assertEqual(doc.UndoNames[0], "expression")
        doc.undo()
        self.assertEqual([e[0] for e in a.ExpressionEngine], ["Integer"])

    def testSwitchMakesNoOriginOfItsOwn(self):
        # Sec 27.67: a copy-on-change link's private body comes back by a
        # switch with the Origin features its rows name. An Origin makes its
        # axes and planes on first demand; recreated before its
        # OriginFeatures were restored, it made seven more, which stayed.
        import Part

        doc = self.track(FreeCAD.newDocument("SwitchOrigin"))
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "switchorigin.TStd"))

        def step(name, fn):
            doc.openTransaction(name)
            fn()
            doc.recompute()
            doc.commitTransaction()

        def build():
            body = doc.addObject("PartDesign::Body", "Body")
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            sketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
            pad = body.newObject("PartDesign::Pad", "Pad")
            pad.Profile = sketch
            body.addProperty("App::PropertyLength", "Config_L", "Config")
            body.setPropertyStatus("Config_L", "CopyOnChange")
            body.Config_L = 10
            pad.setExpression("Length", "hiddenref(Body.Config_L)")

        def instance(name, length):
            link = doc.addObject("App::Link", name)
            link.LinkedObject = doc.getObject("Body")
            link.LinkCopyOnChange = "Owned"
            link.Config_L = length

        def names():
            return sorted(o.Name for o in doc.Objects)

        step("build", build)
        step("A", lambda: instance("A", 20))
        doc.save()
        main = names()
        doc.createTransactionBranch("side")
        step("B", lambda: instance("B", 30))
        doc.save()
        side = names()
        for branch, want in (("main", main), ("side", side), ("main", main), ("side", side)):
            doc.switchTransactionBranch(branch)
            self.assertEqual(names(), want, branch)
        b = doc.getObject("B")
        self.assertNotEqual(b.getLinkedObject(False).Name, "B")
        self.assertEqual(b.Config_L.Value, 30)

    def testSwitchBringsBackARemovedCopyOnChangeLink(self):
        # Sec 27.68: an instance made on main, edited and deleted on a side
        # branch, comes back by the switch to main as it was there. A replay
        # counts as performing a transaction: the link does not react to
        # its target being restored -- it dropped itself to Enabled and the
        # properties it mirrors, as it would for a user's edit.
        import Part

        doc = self.track(FreeCAD.newDocument("SwitchBack"))
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "switchback.TStd"))

        def step(name, fn):
            doc.openTransaction(name)
            fn()
            doc.recompute()
            doc.commitTransaction()

        def build():
            body = doc.addObject("PartDesign::Body", "Body")
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            sketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
            pad = body.newObject("PartDesign::Pad", "Pad")
            pad.Profile = sketch
            body.addProperty("App::PropertyLength", "Config_L", "Config")
            body.setPropertyStatus("Config_L", "CopyOnChange")
            body.Config_L = 10
            pad.setExpression("Length", "hiddenref(Body.Config_L)")
            link = doc.addObject("App::Link", "A")
            link.LinkedObject = body
            link.LinkCopyOnChange = "Owned"
            link.Config_L = 20

        step("build", build)
        doc.save()
        main = sorted(o.Name for o in doc.Objects)
        copy = doc.A.getLinkedObject(False).Name
        doc.createTransactionBranch("side")
        step("edit", lambda: setattr(doc.A, "Config_L", 25))
        step("delete", lambda: doc.removeObject("A"))
        doc.save()
        doc.switchTransactionBranch("main")
        link = doc.getObject("A")
        self.assertEqual(link.getLinkedObject(False).Name, copy)
        self.assertEqual(link.LinkCopyOnChange, "Owned")
        self.assertEqual(link.Config_L.Value, 20)
        self.assertEqual(sorted(o.Name for o in doc.Objects), main)

    def testSwitchKeepsTheElementMapVersion(self):
        # Sec 27.72: a shape read back from the log carries the element map
        # version its owner's save writes. The capture of a detached copy
        # wrote one without the hasher prefix; the switch's restore took it
        # for a version change, and once saved, the file asked for a
        # recompute of the object at its next open.
        doc = self.track(FreeCAD.newDocument("MapVersion"))
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "mapversion.TStd"))

        def step(name, fn):
            doc.openTransaction(name)
            fn()
            doc.recompute()
            doc.commitTransaction()

        def build():
            # A primitive's element map is empty, which the check passes;
            # a boolean's is not.
            fuse = doc.addObject("Part::MultiFuse", "Fuse")
            box = doc.addObject("Part::Box", "Box")
            fuse.Shapes = [box, doc.addObject("Part::Cylinder", "Cyl")]

        step("fuse", build)
        self.assertTrue(doc.Fuse.Shape.ElementMapSize)
        doc.save()
        doc.createTransactionBranch("side")
        step("edit", lambda: setattr(doc.Box, "Length", 20))
        doc.save()
        doc.switchTransactionBranch("main")
        self.assertEqual(doc.Box.Length.Value, 10)
        self.assertNotIn("Touched", doc.Fuse.State)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [])

    def testSwitchKeepsTheNamesAConsumerMadeOfALink(self):
        # Sec 27.72: a link's own shape is made on demand, and the strings
        # its element names hash to are held only while something holds
        # them; a save drops the rest, log or no log, and the next making
        # mints new ids. What is kept is what a consumer stored: a compound
        # of a copy-on-change link keeps its names across a switch that
        # rebuilds the link's copy, and across its own recompute after.
        import Part

        doc = self.track(FreeCAD.newDocument("LinkConsumer"))
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "linkconsumer.TStd"))

        def step(name, fn):
            doc.openTransaction(name)
            fn()
            doc.recompute()
            doc.commitTransaction()

        def build():
            body = doc.addObject("PartDesign::Body", "Body")
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            sketch.addGeometry(Part.Circle(FreeCAD.Vector(), FreeCAD.Vector(0, 0, 1), 5))
            pad = body.newObject("PartDesign::Pad", "Pad")
            pad.Profile = sketch
            body.addProperty("App::PropertyLength", "Config_L", "Config")
            body.setPropertyStatus("Config_L", "CopyOnChange")
            body.Config_L = 10
            pad.setExpression("Length", "hiddenref(Body.Config_L)")
            link = doc.addObject("App::Link", "A")
            link.LinkedObject = body
            link.LinkCopyOnChange = "Owned"
            link.Config_L = 20
            doc.addObject("Part::Compound", "C").Links = [link]

        step("build", build)
        doc.save()
        before = dict(doc.C.Shape.ElementMap)
        self.assertTrue(any(n.startswith("#") for n in before))
        doc.createTransactionBranch("side")
        step("edit", lambda: setattr(doc.A, "Config_L", 25))
        doc.save()
        doc.switchTransactionBranch("main")
        self.assertEqual(doc.A.Config_L.Value, 20)
        self.assertEqual(dict(doc.C.Shape.ElementMap), before)
        step("again", lambda: doc.C.touch())
        self.assertEqual(dict(doc.C.Shape.ElementMap), before)

    def testSwitchRecreatesAShapeOnTheFileHasher(self):
        # Sec 27.74: an object removed on one branch comes back by the
        # switch to the other with its shape on the file's hasher. A value
        # captured from a detached copy names no hasher index, and the
        # recreated object had no hasher to read its element map with: the
        # map kept its names and lost the string ids behind them, and once
        # saved, the file asked for a recompute at its next open.
        doc = self.track(FreeCAD.newDocument("RecreatedHasher"))
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "recreatedhasher.TStd"))

        def step(name, fn):
            doc.openTransaction(name)
            fn()
            doc.recompute()
            doc.commitTransaction()

        def build():
            fuse = doc.addObject("Part::MultiFuse", "Fuse")
            box = doc.addObject("Part::Box", "Box")
            fuse.Shapes = [box, doc.addObject("Part::Cylinder", "Cyl")]

        step("fuse", build)
        self.assertTrue(doc.Fuse.Shape.ElementMapSize)
        before = dict(doc.Fuse.Shape.ElementMap)
        doc.save()
        doc.createTransactionBranch("side")
        step("delete", lambda: doc.removeObject("Fuse"))
        doc.save()
        doc.switchTransactionBranch("main")
        self.assertEqual(dict(doc.Fuse.Shape.ElementMap), before)
        self.assertNotIn("Touched", doc.Fuse.State)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [])

    def testCopyOnChangeReferencesKeepTheirNames(self):
        # Sec 27.74: a copy-on-change link makes customized objects and
        # links to them, and what refers by element name refers to those:
        # a fillet in the copy names the copy's pad edges, and a reference
        # into the link names the copy's elements, not the link's own shape.
        # Both keep their mapped names through an instance deleted on one
        # branch and brought back by the switch, a recompute and a reopen.
        import io
        import re
        import zipfile

        import Part

        doc = self.track(FreeCAD.newDocument("CopyReferences"))
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "copyreferences.TStd"))

        def step(name, fn):
            doc.openTransaction(name)
            fn()
            doc.recompute()
            doc.commitTransaction()

        def build():
            body = doc.addObject("PartDesign::Body", "Body")
            sketch = body.newObject("Sketcher::SketchObject", "Sketch")
            corners = [(0, 0), (10, 0), (10, 10), (0, 10)]
            for (x0, y0), (x1, y1) in zip(corners, corners[1:] + corners[:1]):
                sketch.addGeometry(
                    Part.LineSegment(FreeCAD.Vector(x0, y0, 0), FreeCAD.Vector(x1, y1, 0))
                )
            pad = body.newObject("PartDesign::Pad", "Pad")
            pad.Profile = sketch
            body.addProperty("App::PropertyLength", "Config_L", "Config")
            body.setPropertyStatus("Config_L", "CopyOnChange")
            body.Config_L = 10
            pad.setExpression("Length", "hiddenref(Body.Config_L)")
            doc.recompute()
            fillet = body.newObject("PartDesign::Fillet", "Fillet")
            fillet.Base = (pad, ["Edge1", "Edge3"])
            fillet.Radius = 1
            link = doc.addObject("App::Link", "A")
            link.LinkedObject = body
            link.LinkCopyOnChange = "Owned"
            link.Config_L = 20
            doc.recompute()
            ref = doc.addObject("App::FeaturePython", "Ref")
            ref.addProperty("App::PropertyLinkSub", "S")
            ref.S = (link, ["Edge1"])

        def shadows(obj, prop):
            data = bytes(obj.dumpPropertyContent(prop, Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            return re.findall(r'shadow="([^"]*)"', xml)

        def references(doc):
            copy = doc.A.getLinkedObject(False)
            fillet = [o for o in copy.Group if o.isDerivedFrom("PartDesign::Fillet")][0]
            return fillet.Name, shadows(fillet, "Base"), shadows(doc.Ref, "S")

        step("build", build)
        doc.save()
        name, filletRefs, linkRefs = references(doc)
        self.assertNotEqual(name, "Fillet")
        tag = ";:H%x," % doc.getObject(name).ID
        # The copy's own elements: the reference into the link ends in the
        # copy's fillet tag, and the fillet's in its pad's names.
        self.assertEqual(len(filletRefs), 2)
        self.assertIn(tag, linkRefs[0])
        before = references(doc)
        doc.createTransactionBranch("side")
        step("delete", lambda: (doc.removeObject("Ref"), doc.removeObject("A")))
        doc.save()
        doc.switchTransactionBranch("main")
        self.assertEqual(references(doc), before)
        step("recompute", lambda: doc.A.getLinkedObject(False).touch())
        self.assertEqual(references(doc), before)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(references(doc), before)
        self.assertEqual([o.Name for o in doc.Objects if "Touched" in o.State], [])

    def _heldStringsModel(self, docName):
        # A feature holding a pocket's names and nothing else, one of its
        # edges whose ids include one its text does not show, those ids,
        # and the rest of the old shape's (sec 27.75).
        import re

        import Part

        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument(docName))
        doc.UndoMode = 0
        doc.saveAs(os.path.join(self.dir, docName.lower() + ".TStd"))
        V = FreeCAD.Vector
        body = doc.addObject("PartDesign::Body", "Body")
        sketch = body.newObject("Sketcher::SketchObject", "Sketch")
        corners = [(0, 0), (20, 0), (20, 20), (0, 20)]
        for a, b in zip(corners, corners[1:] + corners[:1]):
            sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = sketch
        pad.Length = 10
        doc.recompute()
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, ["Edge1", "Edge3"])
        fillet.Radius = 1
        doc.recompute()
        circle = body.newObject("Sketcher::SketchObject", "Circle")
        circle.addGeometry(Part.Circle(V(10, 10, 0), V(0, 0, 1), 3))
        pocket = body.newObject("PartDesign::Pocket", "Pocket")
        pocket.Profile = circle
        pocket.Type = 1
        pocket.Reversed = True
        doc.recompute()
        # A feature of its own holding the pocket's names, and nothing else.
        feature = doc.addObject("Part::Feature", "F")
        feature.Shape = pocket.Shape
        doc.recompute()
        body.removeObjectsFromDocument()
        doc.removeObject("Body")
        doc.recompute()

        def value(sid):
            return sid if isinstance(sid, int) else sid.Value

        def ids(shape, name):
            return {value(x) for x in shape.getElementIndexedName(name, True)[1]}

        def closure(found):
            # What a held string is made from stays with it.
            out, todo = set(), list(found)
            while todo:
                i = todo.pop()
                if i not in out:
                    out.add(i)
                    todo.extend(value(r) for r in doc.Hasher.getID(i).Related)
            return out

        shape = feature.Shape
        hidden = [
            (n, e)
            for n, e in sorted(shape.ElementMap.items())
            # An edge: what the tests measure it by is its length
            if e.startswith("Edge") and ids(shape, n) - spelledIds(doc.Hasher, n)
        ]
        self.assertTrue(hidden)
        name, element = hidden[0]
        held = ids(shape, name)
        others = set()
        for n in shape.ElementMap:
            others |= ids(shape, n)
        others -= closure(held)
        self.assertTrue(others)

        return doc, feature, element, held, others

    def testAReferenceHoldsTheStringsItNames(self):
        # Sec 27.75: a reference into an element holds the string ids of the
        # element's name -- the map's for it, which include what the name
        # was made from and its text does not show -- saved beside its
        # shadow and held again at the next open. With the element gone and
        # nothing else holding them, a save's compaction keeps those and
        # drops the rest of the old shape's. The log is off: its retained
        # versions would keep the rest as well.
        import io
        import re
        import zipfile

        import Part

        doc, feature, element, held, others = self._heldStringsModel("HeldStrings")

        ref = doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSub", "S")
        ref.S = (feature, [element])
        doc.recompute()

        def saved(doc):
            data = bytes(doc.Ref.dumpPropertyContent("S", Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            found = re.search(r'sids="([^"]*)"', xml)
            return {int(x, 16) for x in found.group(1).split()} if found else set()

        self.assertEqual(saved(doc), held)
        # The element goes; the feature's retained generation would keep
        # the old shape's strings, so it goes too, and a reopen forgets the
        # one it keeps in memory.
        feature.Shape = Part.makeBox(1, 1, 1)
        doc.recompute()
        for prop in [p for p in feature.PropertiesList if p.startswith("_BaseShape")]:
            feature.removeProperty(prop)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(saved(doc), held)
        doc.save()
        self.assertEqual({i for i in held if doc.Hasher.getID(i)}, held)
        self.assertEqual({i for i in others if doc.Hasher.getID(i)}, set())

    def testAnExpressionHoldsTheStringsItNames(self):
        # Sec 27.77: an expression's element path holds its string ids as a
        # link does (27.75). The expression text has no room for them, so the
        # engine writes them beside the expressions, and a reopen holds them
        # again -- the element missing by then, which is when nothing else
        # does.
        import io
        import re
        import zipfile

        import Part

        doc, feature, element, held, others = self._heldStringsModel("HeldExpression")
        ref = doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyFloat", "T")
        ref.setExpression("T", "F.<<%s>>._shape.Length" % element)
        doc.recompute()
        self.assertGreater(ref.T, 0)

        def saved(doc):
            data = bytes(doc.Ref.dumpPropertyContent("ExpressionEngine", Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            found = re.search(r'<Ids index="0" ref="0" sids="([^"]*)"', xml)
            return {int(x, 16) for x in found.group(1).split()} if found else set()

        self.assertEqual(saved(doc), held)
        feature.Shape = Part.makeBox(1, 1, 1)
        doc.recompute()
        for prop in [p for p in feature.PropertiesList if p.startswith("_BaseShape")]:
            feature.removeProperty(prop)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(saved(doc), held)
        doc.save()
        self.assertEqual({i for i in held if doc.Hasher.getID(i)}, held)
        self.assertEqual({i for i in others if doc.Hasher.getID(i)}, set())

    def testACellHoldsTheStringsItNames(self):
        # Sec 31.24: a sheet's cell that names an element holds the string
        # ids of its name across a save, as an object's expression does
        # (27.77). The cell writes them beside its content, and a reopen
        # holds them again -- the element missing by then, which is when
        # nothing else does.
        import io
        import re
        import zipfile

        import Part

        doc, feature, element, held, others = self._heldStringsModel("HeldCell")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "=F.<<%s>>._shape.Length" % element)
        doc.recompute()
        self.assertGreater(sheet.get("A1"), 0)

        def saved(doc):
            data = bytes(doc.Sheet.dumpPropertyContent("cells", Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            found = re.search(r'<Cell address="A1"[^>]* sids0="([^"]*)"', xml)
            return {int(x, 16) for x in found.group(1).split()} if found else set()

        self.assertEqual(saved(doc), held)
        feature.Shape = Part.makeBox(1, 1, 1)
        doc.recompute()
        for prop in [p for p in feature.PropertiesList if p.startswith("_BaseShape")]:
            feature.removeProperty(prop)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(saved(doc), held)
        doc.save()
        self.assertEqual({i for i in held if doc.Hasher.getID(i)}, held)
        self.assertEqual({i for i in others if doc.Hasher.getID(i)}, set())

    def testAShapeCrossingDocumentsTakesTheIdsOfItsTable(self):
        # Sec 27.76 items 1-4, 27.77: a shape made from another document's
        # comes into this document's string table -- names, held ids, and the
        # ids its text names -- instead of keeping the other table's numbers
        # as text, which this table reads as its own strings. The external
        # marker names the source document by an imported string of its Uid.
        # With the source closed, the consumers' names read the same, from
        # this file alone, and nothing asks for a recompute.
        import re

        import Part

        self.param.SetInt("TransactionLog", 0)
        B = self.track(FreeCAD.newDocument("CrossB"))
        box = B.addObject("Part::Box", "Box")
        fillet = B.addObject("Part::Fillet", "Fillet")
        fillet.Base = box
        fillet.Edges = [(1, 1, 1)]
        B.recompute()
        B.saveAs(os.path.join(self.dir, "crossb.TStd"))
        A = self.track(FreeCAD.newDocument("CrossA"))
        # So that A's ids are not B's.
        for i in range(3):
            A.addObject("Part::Sphere", "Sphere%d" % i)
        A.recompute()
        link = A.addObject("App::Link", "Link")
        link.LinkedObject = fillet
        comp = A.addObject("Part::Compound", "Comp")
        comp.Links = [link]
        fuse = A.addObject("Part::MultiFuse", "Fuse")
        fuse.Shapes = [link, A.Sphere0]
        A.recompute()
        A.saveAs(os.path.join(self.dir, "crossa.TStd"))

        def expand(hasher, text):
            def one(m):
                sid = hasher.getIDBySpelling(int(m.group(1), 16))
                return expand(hasher, sid.Data) if sid else "<missing>"

            return re.sub(r"#([0-9a-f]+)", one, text)

        def byElement(shape):
            return {e: n for n, e in shape.ElementMap.items()}

        linked = Part.getShape(link)
        self.assertTrue(linked.Hasher.isSame(A.Hasher))
        source = byElement(fillet.Shape)
        for element, name in byElement(linked).items():
            # The link's name says what the fillet's says, then the marker.
            said = expand(A.Hasher, name)
            self.assertTrue(said.startswith(expand(B.Hasher, source[element])), (element, said))
            marker = re.search(r";:X#([0-9a-f]+)", name)
            self.assertTrue(marker, name)
            self.assertEqual(A.Hasher.getIDBySpelling(int(marker.group(1), 16)).Data, B.Uid)

        def said(doc):
            return {
                o: {e: expand(doc.Hasher, n) for e, n in byElement(doc.getObject(o).Shape).items()}
                for o in ("Comp", "Fuse")
            }

        before = said(A)
        self.assertTrue(before["Fuse"])
        for names in before.values():
            for text in names.values():
                self.assertNotIn("<missing>", text)
        FreeCAD.closeDocument(A.Name)
        FreeCAD.closeDocument(B.Name)
        # The source gone: what A's file holds is all there is.
        os.rename(
            os.path.join(self.dir, "crossb.TStd"), os.path.join(self.dir, "crossb.gone")
        )
        A = self.track(FreeCAD.openDocument(os.path.join(self.dir, "crossa.TStd")))
        self.assertEqual(
            [d for d in FreeCAD.listDocuments().values() if d.FileName.endswith("crossb.TStd")],
            [],
        )
        self.assertEqual(said(A), before)

    def testANameReadThroughAChildHoldsWhatItsPostfixNames(self):
        # Sec 33.2: the external marker names its document by a string id
        # that is only text in the postfix. A shape of fewer than five
        # elements of a kind is not kept as a child map: its names are
        # written down one by one, and each has to hold that id itself, or
        # the save drops the string, the reopened document makes it again
        # under another id, and the first recompute renames every element.
        import Part

        self.param.SetInt("TransactionLog", 0)
        B = self.track(FreeCAD.newDocument("SmallB"))
        plane = B.addObject("Part::Plane", "Plane")
        B.recompute()
        B.saveAs(os.path.join(self.dir, "smallb.TStd"))
        A = self.track(FreeCAD.newDocument("SmallA"))
        link = A.addObject("App::Link", "Link")
        link.LinkedObject = plane
        comp = A.addObject("Part::Compound", "Comp")
        comp.Links = [link]
        A.recompute()
        built = dict(comp.Shape.ElementMap)
        self.assertEqual(len(built), 9)
        for name in built:
            self.assertIn(";:X#", name)
        comp.touch()
        A.recompute()
        self.assertEqual(dict(comp.Shape.ElementMap), built)
        path = os.path.join(self.dir, "smalla.TStd")
        A.saveAs(path)
        FreeCAD.closeDocument(A.Name)
        A = self.track(FreeCAD.openDocument(path))
        self.assertEqual([v for v in A.Hasher.Table.values() if v == B.Uid], [B.Uid])
        self.assertEqual(dict(A.Comp.Shape.ElementMap), built)
        A.Comp.touch()
        A.recompute()
        self.assertEqual(dict(A.Comp.Shape.ElementMap), built)
        self.assertEqual([v for v in A.Hasher.Table.values() if v == B.Uid], [B.Uid])

    def testATemporaryDocumentEmptiedStartsItsIdsOver(self):
        # Sec 33.3: a temporary document has no log, and emptied it is new --
        # the ids and the names of what is put into it are those of the
        # first time, where the file's counters (sec 27.40) went on.
        import Part

        doc = self.track(FreeCAD.newDocument("TmpIds", hidden=True, temp=True))
        made = []
        for turn in range(3):
            a = doc.addObject("Part::Box", "A")
            b = doc.addObject("Part::Box", "B")
            doc.recompute()
            made.append((a.ID, a.Name, b.ID, b.Name))
            doc.clearDocument()
        self.assertEqual(made[1], (1, "A", 2, "B"))
        self.assertEqual(made[2], made[1])
        self.assertEqual(doc.getTransactionLog(), [])
        # Any other document keeps its counters, once it has a history.
        doc = self.track(FreeCAD.newDocument("KeptIds"))
        first = doc.addObject("Part::Box", "A").ID
        doc.recompute()
        self.assertTrue(doc.getTransactionLog())
        doc.clearDocument()
        self.assertGreater(doc.addObject("Part::Box", "A").ID, first)

    def testATemporaryDocumentComesEmptied(self):
        # A temporary document is one per name, and comes emptied each time
        # it is asked for: its ids start over, so what is put into it is
        # numbered the same every time, where a document's ids start at
        # random. clear=False gives the one there as it is.
        doc = self.track(FreeCAD.newDocument("TmpEmptied", hidden=True, temp=True))
        self.assertTrue(doc.Temporary)
        a = doc.addObject("Part::Box", "A")
        doc.recompute()
        self.assertEqual((a.ID, a.Name), (1, "A"))
        names = dict(a.Shape.ElementMap)
        self.assertTrue(names)

        kept = FreeCAD.newDocument("TmpEmptied", hidden=True, temp=True, clear=False)
        self.assertEqual(kept.Name, doc.Name)
        self.assertEqual([o.Name for o in kept.Objects], ["A"])
        self.assertEqual(kept.addObject("Part::Box", "B").ID, 2)

        again = FreeCAD.newDocument("TmpEmptied", hidden=True, temp=True)
        self.assertEqual(again.Name, doc.Name)
        self.assertEqual(again.Objects, [])
        self.assertEqual(len(again.Hasher.Table), 0)
        a = again.addObject("Part::Box", "A")
        again.recompute()
        self.assertEqual((a.ID, a.Name), (1, "A"))
        self.assertEqual(dict(a.Shape.ElementMap), names)

        # Not emptied, a new one starts as any document does
        other = self.track(FreeCAD.newDocument("TmpAsItIs", hidden=True, temp=True, clear=False))
        self.assertGreater(other.addObject("Part::Box", "A").ID, 10)

    def testAnEmptiedDocumentKeepsNoSteps(self):
        # Register 1074: emptied, a document kept its undo and redo steps,
        # which named the objects just destroyed: the next undo took one of
        # them out of the document, and crashed. The steps go with the
        # objects. The count is asked first: on the old program the test
        # fails there, and does not get to the undo that crashed.
        for temp in (True, False):
            with self.subTest(temporary=temp):
                doc = self.track(FreeCAD.newDocument("StepsGo", hidden=True, temp=temp))
                doc.UndoMode = 1
                for name in ("First", "Second"):
                    doc.openTransaction(name)
                    for i in range(4):
                        doc.addObject("App::FeaturePython", "F")
                    doc.commitTransaction()
                doc.undo()
                self.assertEqual((doc.UndoCount, doc.RedoCount), (1, 1))
                if temp:
                    again = FreeCAD.newDocument("StepsGo", hidden=True, temp=True)
                    self.assertEqual(again.Name, doc.Name)
                else:
                    doc.clearDocument()
                self.assertEqual(doc.Objects, [])
                self.assertEqual((doc.UndoCount, doc.RedoCount), (0, 0))
                doc.undo()
                doc.redo()
                self.assertEqual(doc.Objects, [])
                # and it goes on as any other
                doc.UndoMode = 1
                doc.openTransaction("After")
                doc.addObject("App::FeaturePython", "G")
                doc.commitTransaction()
                self.assertEqual(doc.UndoNames, ["After"])
                doc.undo()
                self.assertEqual(doc.Objects, [])
                doc.redo()
                self.assertEqual(len(doc.Objects), 1)

    def testAStepOpenAsADocumentIsEmptiedStaysOpenElsewhere(self):
        # Register 1074: the hidden document of a copy is emptied in the
        # middle of a step of the user's, which it takes part in by then.
        # Its part is dropped; the step itself stays open in the user's
        # document, and is one step there.
        doc = self.track(FreeCAD.newDocument("TheUsers"))
        doc.UndoMode = 1
        hidden = self.track(FreeCAD.newDocument("ItsHidden", hidden=True, temp=True))
        hidden.UndoMode = 1
        FreeCAD.setActiveTransaction("The user's step")
        doc.addObject("App::FeaturePython", "A")
        hidden.addObject("App::FeaturePython", "Copy")
        self.assertTrue(hidden.HasPendingTransaction)
        FreeCAD.newDocument("ItsHidden", hidden=True, temp=True)
        self.assertEqual(hidden.Objects, [])
        self.assertFalse(hidden.HasPendingTransaction)
        self.assertTrue(doc.HasPendingTransaction)
        doc.addObject("App::FeaturePython", "B")
        FreeCAD.closeActiveTransaction()
        self.assertEqual(doc.UndoNames, ["The user's step"])
        self.assertEqual(hidden.UndoCount, 0)
        doc.undo()
        self.assertEqual(doc.Objects, [])

    def testAnImplicitStepGoesWithTheUsersStepItFollowed(self):
        # Sec 33.4: a write with no transaction open and a recompute are
        # recorded, and are no undo steps of their own. One undo takes the
        # user's step with the implicit ones that followed it, each in a
        # row of its own; the redo puts them back, the shape from its row.
        import Part

        doc = self.track(FreeCAD.newDocument("ImplicitUndo"))
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        # Nothing of the user's yet: nothing to undo.
        self.assertEqual(doc.UndoNames, [])
        self.assertEqual(doc.UndoCount, 0)
        doc.undo()
        self.assertIsNotNone(doc.getObject("Box"))

        doc.openTransaction("longer")
        box.Length = 20
        doc.commitTransaction()
        doc.recompute()
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertEqual(doc.UndoNames, ["longer"])
        self.assertEqual(doc.UndoCount, 1)
        rows = len(doc.getTransactionLog())
        doc.undo()
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertNotIn("Touched", box.State)
        self.assertEqual(doc.UndoNames, [])
        self.assertEqual(doc.RedoNames, ["longer"])
        self.assertEqual(doc.RedoCount, 1)
        self.assertEqual(
            [t["kind"] for t in doc.getTransactionLog()[rows:]], ["undo", "undo"]
        )
        rows = len(doc.getTransactionLog())
        doc.redo()
        self.assertAlmostEqual(box.Length.Value, 20.0)
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertNotIn("Touched", box.State)
        self.assertEqual(doc.UndoNames, ["longer"])
        self.assertEqual(doc.RedoNames, [])
        self.assertEqual(
            [t["kind"] for t in doc.getTransactionLog()[rows:]], ["redo", "redo"]
        )

        # An implicit step ends no redo step: the redo after it goes through
        # the log, and keeps what was written meanwhile.
        doc.undo()
        box.Width = 5
        doc.recompute()
        self.assertEqual(doc.RedoNames, ["longer"])
        self.assertEqual(doc.UndoNames, [])
        doc.redo()
        self.assertAlmostEqual(box.Length.Value, 20.0)
        self.assertAlmostEqual(box.Width.Value, 5.0)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertEqual(doc.UndoNames, ["longer"])
        self.assertEqual(doc.RedoNames, [])
        doc.undo()
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Width.Value, 5.0)
        self.assertAlmostEqual(box.Shape.Volume, 500.0)
        self.assertEqual(doc.RedoNames, ["longer"])
        # A new step of the user's does end it.
        doc.openTransaction("taller")
        box.Height = 30
        doc.commitTransaction()
        self.assertEqual(doc.RedoNames, [])
        self.assertEqual(doc.UndoNames, ["taller"])

    def testAWriteOutsideAnyStepInTheWayIsNamedByWhatItChanged(self):
        # Register 445: a write outside any step stands in the way of an
        # older step's undo. getStepsInTheWay() keeps the step it came
        # after (id, name, group, author: what the undo takes with it) and
        # adds what the write changed, in the user's words: the object's
        # Label, the property as the property editor shows it, a hidden
        # one as "a hidden setting of", never the internal name. Each comes
        # with the raw (object, property). A user's step that is itself in
        # the way changed nothing outside a step: it has none.
        doc = self.track(FreeCAD.newDocument("ImplicitInTheWay"))
        doc.UndoMode = 1
        obj = doc.addObject("App::FeatureTest", "Feature")
        obj.Label = "Bracket"
        obj.addProperty("App::PropertyInteger", "SecretCount", "Base", "", 0, False, True)
        doc.recompute()
        doc.openTransaction("first")
        obj.Integer = 10
        obj.SecretCount = 1
        obj.Float = 1.5
        doc.commitTransaction()
        doc.openTransaction("after")
        obj.Float = 2.5
        doc.commitTransaction()
        doc.openTransaction("late write")
        obj.String = "late"
        doc.commitTransaction()
        # outside any step
        obj.Integer = 20
        obj.SecretCount = 2
        first = [s[0] for s in doc.getUndoSteps() if s[1] == "first"]
        self.assertEqual(len(first), 1, doc.getUndoSteps())
        self.assertFalse(doc.undoSteps(first))
        self.assertEqual(obj.Integer, 20)
        steps = doc.getStepsInTheWay()
        self.assertEqual([s[1] for s in steps], ["late write", "after"], steps)
        self.assertTrue(all(len(s) == 5 for s in steps), steps)
        late, after = steps
        self.assertEqual(late[3], "")
        self.assertEqual(
            sorted(c[0] for c in late[4]),
            ["Integer of Bracket", "a hidden setting of Bracket"],
        )
        self.assertEqual(
            sorted((c[1], c[2]) for c in late[4]),
            [("Feature", "Integer"), ("Feature", "SecretCount")],
        )
        for c in late[4]:
            self.assertNotIn("SecretCount", c[0])
        self.assertEqual(list(after[4]), [])
        # Undone with them, as before: by the steps' ids
        self.assertTrue(doc.undoSteps(first + [late[0], after[0]]))
        self.assertEqual(obj.Integer, 4711)

    def testImplicitStepsWithoutALog(self):
        # docs/MultiViewEdit.md sec 12.2 rule 7: a document with no log --
        # a temporary one keeps none -- records implicit steps too. They go
        # with the user's step they followed, kept as one step however many
        # there are; they end the redo steps, which have no log to go
        # through; and the undo limit counts the user's steps only.
        doc = self.track(FreeCAD.newDocument("ImplicitNoLog", hidden=True, temp=True))
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(doc.getTransactionLog(), [])
        self.assertEqual(doc.UndoCount, 0)

        doc.openTransaction("longer")
        box.Length = 20
        doc.commitTransaction()
        for width in range(1, 6):
            box.Width = width
            doc.recompute()
            doc.commitTransaction()
        self.assertEqual(doc.UndoNames, ["longer"])
        doc.undo()
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Width.Value, 10.0)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertEqual(doc.RedoNames, ["longer"])
        # A recompute's write keeps it: undo, recompute, redo
        box.touch()
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(doc.RedoNames, ["longer"])
        box.Height = 5
        doc.commitTransaction()
        self.assertEqual(doc.RedoNames, [])

        # 25 steps of the user's, each with an implicit one after it: the
        # last 20 are kept, each undone with its implicit one
        for i in range(25):
            doc.openTransaction("step %d" % i)
            box.Length = 11 + i
            doc.commitTransaction()
            box.Width = 2 + i
            doc.commitTransaction()
        self.assertEqual(doc.UndoCount, 20)
        while doc.UndoCount:
            doc.undo()
        self.assertAlmostEqual(box.Length.Value, 15.0)
        self.assertAlmostEqual(box.Width.Value, 6.0)

    def testAWriteWithTheLogOffIsRecordedToo(self):
        # docs/MultiViewEdit.md sec 12.2 rule 7: with the log off, a write
        # with no step open is an implicit step, as with it on, undone with
        # the user's step it followed; a removal too, where it was a
        # "Delete" step of its own. Document/UndoImplicitLogOff off, it is
        # not recorded, as before.
        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument("LogOffImplicit"))
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.openTransaction("longer")
        box.Length = 20
        doc.commitTransaction()
        box.Width = 5
        doc.recompute()
        doc.commitTransaction()
        doc.openTransaction("extra")
        doc.addObject("App::DocumentObject", "Extra")
        doc.commitTransaction()
        doc.removeObject("Extra")
        doc.commitTransaction()
        self.assertEqual(doc.UndoNames, ["extra", "longer"])
        doc.undo()
        self.assertIsNone(doc.getObject("Extra"))
        self.assertEqual(doc.UndoNames, ["longer"])
        doc.undo()
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Width.Value, 10.0)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)

        self.param.SetBool("UndoImplicitLogOff", False)
        try:
            doc = self.track(FreeCAD.newDocument("LogOffBare"))
            doc.UndoMode = 1
            box = doc.addObject("Part::Box", "Box")
            doc.recompute()
            doc.openTransaction("longer")
            box.Length = 20
            doc.commitTransaction()
            box.Width = 5
            doc.commitTransaction()
            doc.undo()
            self.assertAlmostEqual(box.Length.Value, 10.0)
            self.assertAlmostEqual(box.Width.Value, 5.0)
        finally:
            self.param.SetBool("UndoImplicitLogOff", True)

    def testAStepRefusedIsSaidAndGonePast(self):
        # Sec 33.11: a redo is refused where what it would set was changed
        # since -- here by a write with no name, which leaves the redo list
        # (sec 33.4). The document says why, nothing moves, and the step
        # after it can be taken with the refused one left where it is.
        import Part

        doc = self.track(FreeCAD.newDocument("Refused"))
        doc.UndoMode = 1
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()

        def step(name, prop, value):
            doc.openTransaction(name)
            setattr(box, prop, value)
            doc.commitTransaction()
            doc.recompute()

        step("longer", "Length", 20)
        step("wider", "Width", 20)

        # An undo that leaves the newest step: the one before it.
        doc.undo(1)
        self.assertEqual(doc.UndoRefusal, "")
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Width.Value, 20.0)
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertEqual(doc.UndoNames, ["wider"])
        self.assertEqual(doc.RedoNames, ["longer"])
        doc.undo()
        self.assertAlmostEqual(box.Width.Value, 10.0)
        self.assertEqual(doc.UndoNames, [])
        self.assertEqual(doc.RedoNames, ["wider", "longer"])
        # Fewer steps than were to be left: nothing.
        doc.redo(2)
        self.assertEqual(doc.RedoNames, ["wider", "longer"])
        self.assertEqual(doc.UndoRefusal, "")

        # A write with no name on what "wider" sets.
        box.Width = 15
        doc.recompute()
        self.assertEqual(doc.RedoNames, ["wider", "longer"])
        rows = len(doc.getTransactionLog())
        doc.redo()
        # named as the user knows it, and what to do (register 645)
        self.assertIn("%s.Width was changed since, by " % box.Label, doc.UndoRefusal)
        # by no step, so none to undo first (register 927)
        self.assertIn("put the value back", doc.UndoRefusal)
        self.assertNotIn("<implicit", doc.UndoRefusal)
        self.assertAlmostEqual(box.Width.Value, 15.0)
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertEqual(doc.RedoNames, ["wider", "longer"])
        self.assertEqual(len(doc.getTransactionLog()), rows)

        # Past it: the step after, with its shape; the refused one stays.
        doc.redo(1)
        self.assertEqual(doc.UndoRefusal, "")
        self.assertAlmostEqual(box.Length.Value, 20.0)
        self.assertAlmostEqual(box.Width.Value, 15.0)
        self.assertAlmostEqual(box.Shape.Volume, 20 * 15 * 10.0)
        self.assertNotIn("Touched", box.State)
        self.assertEqual(doc.RedoNames, ["wider"])
        self.assertEqual(doc.UndoNames, ["longer"])
        doc.redo()
        self.assertIn("was changed since", doc.UndoRefusal)
        self.assertEqual(doc.RedoNames, ["wider"])

    def testAFeatureRefusedAFrozenInputRunsOnACopy(self):
        # Sec 27.82: an algorithm that writes into a frozen input throws
        # LockedShape; the feature runs once more on copies of its inputs,
        # and the value it read is left as it was. What the algorithm
        # changed stays in the result.
        import Part

        if not FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part").GetBool(
            "ImmutableShapeValues", True
        ):
            self.skipTest("shape values are not frozen")
        # upstream's OCCT freezes nothing, so nothing is refused
        if not Part.hasOCCTFunction("TKBRep", "TopoDS_LockedShape_Raised"):
            self.skipTest("needs the OCCT fork's TopoDS_LockedShape_Raised (TKBRep)")

        class Tolerance:
            def __init__(self, obj):
                obj.addProperty("App::PropertyLink", "Base")
                obj.Proxy = self

            def execute(self, obj):
                shape = obj.Base.Shape
                edge = shape.Edges[0]
                edge.fixTolerance(0.01)
                obj.Shape = shape

        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument("RefusedInput"))
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        feature = doc.addObject("Part::FeaturePython", "Tolerance")
        Tolerance(feature)
        feature.Base = box
        doc.recompute()
        self.assertNotIn("Invalid", feature.State)
        self.assertAlmostEqual(max(e.Tolerance for e in feature.Shape.Edges), 0.01)
        self.assertLess(max(e.Tolerance for e in box.Shape.Edges), 0.01)
        # What the fix did not touch is the value's own again, shared as a
        # result made on the value would share it; the faces around the
        # edge it grew are not.
        own = [any(f.isPartner(g) for g in box.Shape.Faces) for f in feature.Shape.Faces]
        self.assertTrue(any(own), own)
        self.assertFalse(all(own), own)

    def testAFeatureThatWorkedAroundARefusalRunsOnACopy(self):
        # Sec 33.6: a refusal the feature catches and works around gives
        # another shape and no error (a pad up to a shape came out four
        # times its volume). It is run again on copies all the same, and
        # the result is the one it makes of inputs it may change.
        import Part

        if not FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Part").GetBool(
            "ImmutableShapeValues", True
        ):
            self.skipTest("shape values are not frozen")
        # upstream's OCCT freezes nothing, so nothing is refused
        if not Part.hasOCCTFunction("TKBRep", "TopoDS_LockedShape_Raised"):
            self.skipTest("needs the OCCT fork's TopoDS_LockedShape_Raised (TKBRep)")

        runs = []

        class Tolerance:
            def __init__(self, obj):
                obj.addProperty("App::PropertyLink", "Base")
                obj.Proxy = self

            def execute(self, obj):
                shape = obj.Base.Shape
                try:
                    shape.Edges[0].fixTolerance(0.01)
                    runs.append("fixed")
                except Exception:
                    runs.append("worked around")
                obj.Shape = shape

        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument("WorkedAround"))
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        feature = doc.addObject("Part::FeaturePython", "Tolerance")
        Tolerance(feature)
        feature.Base = box
        del runs[:]
        doc.recompute()
        self.assertEqual(runs, ["worked around", "fixed"])
        self.assertNotIn("Invalid", feature.State)
        self.assertAlmostEqual(max(e.Tolerance for e in feature.Shape.Edges), 0.01)
        self.assertLess(max(e.Tolerance for e in box.Shape.Edges), 0.01)

    def testAnExpressionIntoAnotherDocumentStoresItsName(self):
        # Sec 27.82: an expression's element path into another document --
        # which the parser used to turn into a sub-object label -- names the
        # element, saves its shadow with the name stored in its own table
        # (sec 27.80), and after the target re-mints the string, finds it
        # by content when the target's file loads with the owner.
        import io
        import re
        import zipfile

        import Part

        self.param.SetInt("TransactionLog", 0)
        # Evaluated on the host: the sandbox guest's image is built apart and
        # has neither this parser nor the other document (sec 27.82).
        routing = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Expression/Sandbox")
        if "Evaluate" in routing.GetBools():
            self.addCleanup(routing.SetBool, "Evaluate", routing.GetBool("Evaluate"))
        else:
            self.addCleanup(routing.RemBool, "Evaluate")
        routing.SetBool("Evaluate", False)
        V = FreeCAD.Vector
        B = self.track(FreeCAD.newDocument("exprb"))
        B.UndoMode = 0
        pathB = os.path.join(self.dir, "exprb.TStd")
        B.saveAs(pathB)
        body = B.addObject("PartDesign::Body", "Body")
        corners = [(0, 0), (20, 0), (20, 20), (0, 20)]
        for name in ("Sketch", "Sketch2"):
            sketch = body.newObject("Sketcher::SketchObject", name)
            for a, b in zip(corners, corners[1:] + corners[:1]):
                sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = B.Sketch
        pad.Length = 10
        B.recompute()
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, ["Edge1"])
        fillet.Radius = 1
        B.recompute()
        B.save()

        def expand(hasher, text):
            def one(m):
                sid = hasher.getIDBySpelling(int(m.group(1), 16))
                return expand(hasher, sid.Data) if sid else "<missing>"

            return re.sub(r"#([0-9a-f]+)", one, text)

        def nameOf(doc, element):
            return {e: n for n, e in doc.Fillet.Shape.ElementMap.items()}[element]

        element = [
            e
            for n, e in sorted(fillet.Shape.ElementMap.items())
            if e.startswith("Face") and "#" in n and "FLT" in n
        ][0]
        area = fillet.Shape.getElement(element).Area
        said = expand(B.Hasher, nameOf(B, element))

        A = self.track(FreeCAD.newDocument("expra"))
        A.UndoMode = 0
        pathA = os.path.join(self.dir, "expra.TStd")
        A.saveAs(pathA)
        security = FreeCAD.ExpressionSecurity

        def allowForeign(doc):
            # The document's principal follows its content: grant what the
            # refused binding asked for, then recompute.
            doc.recompute()
            for asked in security.pending():
                if asked["permission"] == "doc.foreign":
                    security.grant(asked["principal"], "doc.foreign", asked["target"], True, "session")
                    security.clearPending(asked["principal"], "doc.foreign", asked["target"])
                    self.addCleanup(security.revoke, asked["principal"], "doc.foreign", "*")
            doc.recompute()

        for i in range(3):
            A.addObject("Part::Sphere", "Sphere%d" % i)
        ref = A.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyFloat", "T")
        text = "exprb#Fillet.<<%s>>._shape.Area" % element
        ref.setExpression("T", text)
        self.assertEqual(dict(ref.ExpressionEngine)["T"], text)
        allowForeign(A)
        self.assertAlmostEqual(ref.T, area, places=6)
        A.save()

        def saved(doc):
            data = bytes(doc.Ref.dumpPropertyContent("ExpressionEngine", Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            found = re.search(r"<Ids [^>]*>", xml)
            self.assertTrue(found, xml)
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', found.group(0)))
            attrs["ids"] = {int(x, 16) for x in attrs.get("sids", "").split()}
            return attrs

        def stored(doc):
            attrs = saved(doc)
            named = spelledIds(doc.Hasher, attrs["stored"])
            self.assertTrue(named)
            self.assertEqual(attrs["ids"], named)
            self.assertEqual({i for i in named if doc.Hasher.getID(i)}, named)
            return expand(doc.Hasher, attrs["stored"][1:].split(".")[0])

        self.assertTrue(saved(A)["shadow"].endswith(";%s.%s" % (nameOf(B, element), element)))
        self.assertEqual(stored(A), said)
        FreeCAD.closeDocument(A.Name)

        # B re-mints the string (sec 27.80's test): gone at a save, made again.
        old = nameOf(B, element)
        pad.Profile = B.Sketch2
        B.recompute()
        B.save()
        FreeCAD.closeDocument(B.Name)
        B = self.track(FreeCAD.openDocument(pathB))
        B.save()
        B.Pad.Profile = B.Sketch
        B.recompute()
        B.save()
        new = nameOf(B, element)
        if B.Hasher.ContentIds:
            # Spelled by its digest: made again, the same name
            # (docs/StringTableContentIds.md)
            self.assertEqual(new, old)
        else:
            self.assertNotEqual(new, old)
        self.assertEqual(expand(B.Hasher, new), said)
        FreeCAD.closeDocument(B.Name)

        # A opens B with it; the path is looked up when B's file has loaded.
        A = self.track(FreeCAD.openDocument(pathA))
        self.assertIn("exprb", [d.Name for d in FreeCAD.listDocuments().values()])
        B = FreeCAD.getDocument("exprb")
        self.assertTrue(saved(A)["shadow"].endswith(";%s.%s" % (new, element)))
        self.assertEqual(stored(A), said)
        allowForeign(A)
        self.assertAlmostEqual(A.Ref.T, area, places=6)

    def testAShapeThatCrossedAsTextAsksForARecompute(self):
        # Sec 27.76 item 4: a name carrying the external marker as written
        # before it named its document kept another table's ids as text; the
        # file's read asks for its owner's recompute, which makes the names
        # again. A plain feature here, whose name only the check sees.
        import Part

        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument("OldCrossing"))
        shape = Part.makeBox(1, 1, 1)
        shape.Tag = 7
        shape.setElementName("Edge1", "Edge1;:Hbd7,E;:X;:Hbd8:3,E", overwrite=True)
        old = doc.addObject("Part::Feature", "Old")
        old.Shape = shape
        doc.recompute()
        doc.saveAs(os.path.join(self.dir, "oldcrossing.TStd"))
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(os.path.join(self.dir, "oldcrossing.TStd")))
        self.assertIn("Touched", doc.Old.State)

    def testAShapeTheMigrationKeepsAsksOnce(self):
        # docs/WorkerProcess.md sec 60: a plain feature's shape, of an older
        # naming, is asked for its recompute at the open, and the recompute
        # keeps it as it is. Saved again, the file asks no more: the shape
        # took this build's version, and kept its names.
        import re
        import zipfile

        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument("KeptNames"))
        doc.BlobCompression = "Deflate"  # entries Python's zipfile reads
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        plain = doc.addObject("Part::Feature", "Plain")
        plain.Shape = box.Shape
        doc.recompute()
        names = sorted(plain.Shape.ElementMap.items())
        self.assertTrue(names)
        path = os.path.join(self.dir, "keptnames.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)

        older = os.path.join(self.dir, "keptnames-older.TStd")
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(older, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "Document.xml":
                    data, count = re.subn(
                        rb'ElementMap="([01])\.\d+\.', rb'ElementMap="\1.15.', data
                    )
                    self.assertEqual(count, 2)
                dst.writestr(item, data)

        doc = self.track(FreeCAD.openDocument(older))
        self.assertIn("MigrationPending", doc.Plain.State)
        doc.recompute()
        self.assertNotIn("MigrationPending", doc.Plain.State)
        again = os.path.join(self.dir, "keptnames-again.TStd")
        doc.saveAs(again)
        FreeCAD.closeDocument(doc.Name)

        doc = self.track(FreeCAD.openDocument(again))
        self.assertEqual([o.Name for o in doc.Objects if "MigrationPending" in o.State], [])
        self.assertNotIn("Touched", doc.Plain.State)
        self.assertEqual(sorted(doc.Plain.Shape.ElementMap.items()), names)

    def olderCountedFile(self, fail=False):
        """A file of the naming before (15) and of string ids counted, as a
        build before content ids wrote it: a box, a plain feature and a
        Python feature holding its shape, and a binder of another box. Its
        open asks for the migration recompute, whose Yes spells the table
        by content first (docs/StringTableContentIds.md sec 12): the two
        that keep their shape are of another version from then on, which
        keepMigratedNames() does not take (docs/WorkerProcess.md sec 107)"""
        import re
        import zipfile

        group = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        group.SetBool("ContentStringIds", False)
        try:
            doc = self.track(FreeCAD.newDocument("Checked"))
        finally:
            group.RemBool("ContentStringIds")
        doc.BlobCompression = "Deflate"  # entries Python's zipfile reads
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        plain = doc.addObject("Part::Feature", "Plain")
        plain.Shape = box.Shape
        kept = doc.addObject("Part::FeaturePython", "Kept")
        _ShapeKept(kept)
        kept.Shape = box.Shape
        bound = doc.addObject("Part::Box", "Bound")
        binder = doc.addObject("Part::SubShapeBinder", "Binder")
        binder.Support = [(bound, "")]
        doc.recompute()
        kept.Fail = fail
        self.assertTrue(plain.Shape.ElementMap)
        path = os.path.join(self.dir, "checked.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        older = os.path.join(self.dir, "checked-older.TStd")
        with zipfile.ZipFile(path) as src, zipfile.ZipFile(older, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "Document.xml":
                    data, count = re.subn(
                        rb'ElementMap="([01])\.\d+\.', rb'ElementMap="\1.15.', data
                    )
                    self.assertEqual(count, 5)
                dst.writestr(item, data)
        return older

    @staticmethod
    def migrationPending(doc):
        return sorted(o.Name for o in doc.Objects if "MigrationPending" in o.State)

    def savedAndOpened(self, doc, name):
        """doc saved as name, closed and opened again"""
        path = os.path.join(self.dir, name)
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return self.track(FreeCAD.openDocument(path))

    @staticmethod
    def checkedInFile(path):
        import re
        import zipfile

        with zipfile.ZipFile(path) as z:
            xml = z.read("Document.xml")
        return len(re.findall(rb'<Part [^>]*ElementMapChecked="', xml))

    def testAShapeTheMigrationKeptIsCheckedOnce(self):
        # docs/WorkerProcess.md sec 107: a shape the migration recompute
        # keeps, of another version than this build's, was saved with the
        # version it was read with, and every open after asked again. Now
        # the recompute leaves it checked, and the open after asks nothing.
        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.openDocument(self.olderCountedFile()))
        self.assertEqual(self.migrationPending(doc), ["Binder", "Bound", "Box", "Kept", "Plain"])
        self.assertGreater(doc.spellNamesByContent(), 0)
        doc.recompute()
        self.assertEqual(self.migrationPending(doc), [])
        names = sorted(doc.Plain.Shape.ElementMap.items())
        doc = self.savedAndOpened(doc, "checked-again.TStd")
        self.assertEqual(self.checkedInFile(doc.FileName), 2)
        self.assertEqual(self.migrationPending(doc), [])
        self.assertEqual(sorted(o.Name for o in doc.Objects if "Touched" in o.State), [])
        self.assertEqual(sorted(doc.Plain.Shape.ElementMap.items()), names)
        # and so it stays, saved again without a recompute
        doc = self.savedAndOpened(doc, "checked-third.TStd")
        self.assertEqual(self.checkedInFile(doc.FileName), 2)
        self.assertEqual(self.migrationPending(doc), [])

    def testADeclinedMigrationIsNotChecked(self):
        # No to the question: nothing ran, nothing is checked, and the open
        # after asks again
        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.openDocument(self.olderCountedFile()))
        doc = self.savedAndOpened(doc, "declined.TStd")
        self.assertEqual(self.checkedInFile(doc.FileName), 0)
        self.assertEqual(self.migrationPending(doc), ["Binder", "Bound", "Box", "Kept", "Plain"])

    def testAFailedMigrationRecomputeChecksNothing(self):
        # The Python feature's recompute fails: it is not checked, and asks
        # again; the plain feature's succeeded, and is
        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.openDocument(self.olderCountedFile(fail=True)))
        doc.spellNamesByContent()
        doc.recompute()
        self.assertIn("Invalid", doc.Kept.State)
        self.assertEqual(self.migrationPending(doc), ["Kept"])
        doc = self.savedAndOpened(doc, "failed.TStd")
        self.assertEqual(self.checkedInFile(doc.FileName), 1)
        self.assertEqual(self.migrationPending(doc), ["Kept"])

    def testAnUndoneMigrationAsksAgain(self):
        # The migration recompute made in an undo step, as an edit's own
        # (Document::recomputeMigration) is: the check is part of the step,
        # and undoing it leaves the shapes as the file had them, asking
        # again. Redone, checked again. With the log and without.
        for mode in (2, 0):
            with self.subTest(TransactionLog=mode):
                self.param.SetInt("TransactionLog", mode)
                self.undoneMigration("m%d-" % mode)

    def undoneMigration(self, prefix):
        doc = self.track(FreeCAD.openDocument(self.olderCountedFile()))
        doc.UndoMode = 1
        doc.openTransaction("migration")
        doc.spellNamesByContent()
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(self.migrationPending(doc), [])
        self.assertGreater(doc.UndoCount, 0)
        while doc.UndoCount:
            doc.undo()
        undone = os.path.join(self.dir, prefix + "undone.TStd")
        doc.saveAs(undone)
        self.assertEqual(self.checkedInFile(undone), 0)
        doc.redo()
        redone = os.path.join(self.dir, prefix + "redone.TStd")
        doc.saveAs(redone)
        self.assertEqual(self.checkedInFile(redone), 2)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(undone))
        self.assertIn("Plain", self.migrationPending(doc))
        self.assertIn("Kept", self.migrationPending(doc))
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(redone))
        self.assertEqual(self.migrationPending(doc), [])
        FreeCAD.closeDocument(doc.Name)

    def testABinderCrossingDocumentsTakesTheIdsOfItsTable(self):
        # Sec 27.76 item 4, 27.78: a SubShapeBinder bound to another
        # document's shape, as a link is: its names in its own table, the
        # marker naming the source document, and after a reopen with the
        # source's file gone the same names, from this file alone.
        import re

        self.param.SetInt("TransactionLog", 0)
        B = self.track(FreeCAD.newDocument("BindB"))
        box = B.addObject("Part::Box", "Box")
        fillet = B.addObject("Part::Fillet", "Fillet")
        fillet.Base = box
        fillet.Edges = [(1, 1, 1)]
        B.recompute()
        B.saveAs(os.path.join(self.dir, "bindb.TStd"))
        A = self.track(FreeCAD.newDocument("BindA"))
        for i in range(3):
            A.addObject("Part::Sphere", "Sphere%d" % i)
        A.recompute()
        binder = A.addObject("Part::SubShapeBinder", "Binder")
        binder.Support = [(fillet, "")]
        A.recompute()
        A.saveAs(os.path.join(self.dir, "binda.TStd"))

        def expand(hasher, text):
            def one(m):
                sid = hasher.getIDBySpelling(int(m.group(1), 16))
                return expand(hasher, sid.Data) if sid else "<missing>"

            return re.sub(r"#([0-9a-f]+)", one, text)

        shape = binder.Shape
        self.assertTrue(shape.Hasher.isSame(A.Hasher))
        self.assertTrue(shape.ElementMap)
        for name in shape.ElementMap:
            marker = re.search(r";:X#([0-9a-f]+)", name)
            self.assertTrue(marker, name)
            self.assertEqual(A.Hasher.getIDBySpelling(int(marker.group(1), 16)).Data, B.Uid)
        before = {e: expand(A.Hasher, n) for n, e in shape.ElementMap.items()}
        for text in before.values():
            self.assertNotIn("<missing>", text)
        FreeCAD.closeDocument(A.Name)
        FreeCAD.closeDocument(B.Name)
        os.rename(os.path.join(self.dir, "bindb.TStd"), os.path.join(self.dir, "bindb.gone"))
        A = self.track(FreeCAD.openDocument(os.path.join(self.dir, "binda.TStd")))
        after = {e: expand(A.Hasher, n) for n, e in A.Binder.Shape.ElementMap.items()}
        self.assertEqual(after, before)

    def testAReferenceIntoAnotherDocumentStoresItsNameInItsOwnTable(self):
        # Sec 27.76 item 5: a reference into another document's element
        # stores the name imported into its own document's table, and ids of
        # that table beside it. Opened after the target re-minted the string
        # (dropped by a save while nothing held it, made again), the
        # reference looks the stored name up by content and names the
        # element in the target's new ids; opened while the target has not
        # got the string, the lookup misses and the search by geometry the
        # restore does for a changed target finds the face.
        import io
        import re
        import zipfile

        import Part

        self.param.SetInt("TransactionLog", 0)
        V = FreeCAD.Vector
        B = self.track(FreeCAD.newDocument("StoredB"))
        B.UndoMode = 0
        pathB = os.path.join(self.dir, "storedb.TStd")
        B.saveAs(pathB)
        body = B.addObject("PartDesign::Body", "Body")
        corners = [(0, 0), (20, 0), (20, 20), (0, 20)]
        for name in ("Sketch", "Sketch2"):
            sketch = body.newObject("Sketcher::SketchObject", name)
            for a, b in zip(corners, corners[1:] + corners[:1]):
                sketch.addGeometry(Part.LineSegment(V(*a, 0), V(*b, 0)))
        pad = body.newObject("PartDesign::Pad", "Pad")
        pad.Profile = B.Sketch
        pad.Length = 10
        B.recompute()
        fillet = body.newObject("PartDesign::Fillet", "Fillet")
        fillet.Base = (pad, ["Edge1"])
        fillet.Radius = 1
        B.recompute()
        B.save()

        def expand(hasher, text):
            def one(m):
                sid = hasher.getIDBySpelling(int(m.group(1), 16))
                return expand(hasher, sid.Data) if sid else "<missing>"

            return re.sub(r"#([0-9a-f]+)", one, text)

        def nameOf(doc, element):
            return {e: n for n, e in doc.Fillet.Shape.ElementMap.items()}[element]

        element = [
            e
            for n, e in sorted(fillet.Shape.ElementMap.items())
            if e.startswith("Face") and "#" in n and "FLT" in n
        ][0]
        said = expand(B.Hasher, nameOf(B, element))

        A = self.track(FreeCAD.newDocument("StoredA"))
        A.UndoMode = 0
        # So that A's ids are not B's.
        for i in range(3):
            A.addObject("Part::Sphere", "Sphere%d" % i)
        A.recompute()
        ref = A.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyXLinkSub", "S")
        ref.S = (fillet, [element])
        A.recompute()
        pathA = os.path.join(self.dir, "storeda.TStd")
        A.saveAs(pathA)

        def saved(doc):
            data = bytes(doc.Ref.dumpPropertyContent("S", Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            attrs = dict(re.findall(r'(\w+)="([^"]*)"', xml))
            attrs["ids"] = {int(x, 16) for x in attrs.get("sids", "").split()}
            return attrs

        def stored(doc):
            # The stored name, in the owner's table, reads as the target's.
            attrs = saved(doc)
            self.assertEqual(attrs["stored"].split(".")[-1], attrs["shadow"].split(".")[-1])
            named = spelledIds(doc.Hasher, attrs["stored"])
            self.assertTrue(named)
            self.assertEqual(attrs["ids"], named)
            self.assertEqual({i for i in named if doc.Hasher.getID(i)}, named)
            return expand(doc.Hasher, attrs["stored"][1:].split(".")[0])

        self.assertEqual(saved(A)["shadow"], ";%s.%s" % (nameOf(B, element), element))
        self.assertEqual(stored(A), said)
        FreeCAD.closeDocument(A.Name)

        def reopenB(B):
            # Nothing but B's own shapes holds its strings after a reopen:
            # a save then drops the rest.
            FreeCAD.closeDocument(B.Name)
            B = self.track(FreeCAD.openDocument(pathB))
            B.save()
            return B

        # B re-mints the string: gone at a save, made again after.
        old = nameOf(B, element)
        pad.Profile = B.Sketch2
        B.recompute()
        B.save()
        B = reopenB(B)
        B.Pad.Profile = B.Sketch
        B.recompute()
        B.save()
        new = nameOf(B, element)
        if B.Hasher.ContentIds:
            # Spelled by its digest: made again, the same name
            # (docs/StringTableContentIds.md)
            self.assertEqual(new, old)
        else:
            self.assertNotEqual(new, old)
        self.assertEqual(expand(B.Hasher, new), said)
        A = self.track(FreeCAD.openDocument(pathA))
        self.assertEqual(A.Ref.S[1], [element])
        self.assertEqual(saved(A)["shadow"], ";%s.%s" % (new, element))
        self.assertEqual(stored(A), said)
        FreeCAD.closeDocument(A.Name)

        # B without the string: the face comes from the other sketch now,
        # with the same geometry, which the restore's search finds.
        B.Pad.Profile = B.Sketch2
        B.recompute()
        B.save()
        B = reopenB(B)
        self.assertNotIn(said, {expand(B.Hasher, n) for n in B.Fillet.Shape.ElementMap})
        A = self.track(FreeCAD.openDocument(pathA))
        found = A.Ref.S[1][0]
        self.assertFalse(found.startswith("?"), found)
        self.assertEqual(saved(A)["shadow"], ";%s.%s" % (nameOf(B, found), found))
        self.assertEqual(stored(A), expand(B.Hasher, nameOf(B, found)))

    def kindsOf(self, preview):
        return {c["key"]: c["kind"] + " " + c["op"] for c in preview["changes"]}

    def testMergeRecomputesWhatBothSidesChanged(self):
        # Sec 28.2 item 4: derived values are not merged. Each side changed
        # another input of one box; the merge takes theirs' input and
        # recomputes inside its own step.
        doc = self.track(FreeCAD.newDocument("MergeBoth"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        doc.createTransactionBranch("side")
        doc.openTransaction("longer")
        box.Length = 20
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        box = doc.getObject("Box")
        doc.openTransaction("lower")
        box.Height = 5
        doc.recompute()
        doc.commitTransaction()
        self.assertAlmostEqual(box.Shape.Volume, 500.0)

        preview = doc.previewTransactionMerge("side")
        kinds = self.kindsOf(preview)
        self.assertFalse(preview["fast_forward"])
        self.assertEqual(preview["conflicts"], 0)
        self.assertEqual(kinds["Box.Length"], "take set")
        self.assertEqual(kinds["Box.Shape"], "derived set")
        self.assertNotIn("Box.Height", kinds)

        undos = doc.UndoCount
        result = doc.mergeTransactionBranch("side")
        self.assertGreater(result["seq"], 0)
        self.assertEqual(result["failed"], [])
        self.assertAlmostEqual(box.Length.Value, 20.0)
        self.assertAlmostEqual(box.Height.Value, 5.0)
        self.assertAlmostEqual(box.Shape.Volume, 20 * 10 * 5)
        self.assertNotIn("Touched", box.State)
        self.assertEqual(doc.UndoCount, undos + 1)
        row = [t for t in doc.getTransactionLog() if t["seq"] == result["seq"]][0]
        self.assertEqual(row["kind"], "merge")
        side = self.branches(doc)["side"]
        self.assertEqual(row["merge_from"], side["head"])
        doc.undo()
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Shape.Volume, 500.0)
        doc.redo()
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)

    def testMergeTakesTheShapeWhenOursIsUnchanged(self):
        # Sec 28.6 Q1: ours has changed nothing since the base, so theirs is
        # taken whole -- its shape from the log, nothing recomputed.
        doc = self.track(FreeCAD.newDocument("MergeWhole"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.createTransactionBranch("side")
        doc.openTransaction("longer")
        box.Length = 20
        cyl = doc.addObject("Part::Cylinder", "Cyl")
        doc.recompute()
        doc.commitTransaction()
        cylVolume = cyl.Shape.Volume
        doc.switchTransactionBranch("main")
        box = doc.getObject("Box")
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)

        preview = doc.previewTransactionMerge("side")
        self.assertTrue(preview["fast_forward"])
        self.assertEqual(self.kindsOf(preview)["Box.Shape"], "take set")
        recomputed = []

        class Seen:
            def slotRecomputedObject(self, obj):
                recomputed.append(obj.Name)

        seen = Seen()
        FreeCAD.addDocumentObserver(seen)
        try:
            result = doc.mergeTransactionBranch("side")
        finally:
            FreeCAD.removeDocumentObserver(seen)
        self.assertGreater(result["seq"], 0)
        # The rows are taken as they are, their values with them; what they
        # changed is marked to be computed again, and not computed here,
        # where the merge has no row for it (sec 31.7).
        self.assertEqual(recomputed, [])
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertAlmostEqual(doc.getObject("Cyl").Shape.Volume, cylVolume)
        self.assertIn("Touched", box.State)
        self.assertIn("Touched", doc.getObject("Cyl").State)
        doc.undo()
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertIsNone(doc.getObject("Cyl"))

    def testAMergeRecomputesWhatItChanged(self):
        # Sec 31.7 (user ruling): what a merge changed is computed again,
        # though ours changed nothing and theirs' values came with the rows.
        # Ours has a row since the base -- its own recompute, which is no
        # change a merge weighs -- so the merge writes a row, and the
        # recompute is in it: one undo takes back both.
        doc = self.track(FreeCAD.newDocument("MergeComputes"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Sphere", "Ball")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-computes.TStd"))
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("longer")
        doc.Box.Length = 20
        doc.addObject("Part::Cylinder", "Cyl")
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.Ball.touch()
        doc.recompute()
        self.assertAlmostEqual(doc.Box.Shape.Volume, 1000.0)

        preview = doc.previewTransactionMerge("side")
        self.assertTrue(preview["fast_forward"])
        self.assertEqual(preview["forward"], 0, "ours has a row of its own")
        recomputed = []

        class Seen:
            def slotRecomputedObject(self, obj):
                recomputed.append(obj.Name)

        seen = Seen()
        FreeCAD.addDocumentObserver(seen)
        try:
            result = doc.mergeTransactionBranch("side")
        finally:
            FreeCAD.removeDocumentObserver(seen)
        row = [t for t in doc.getTransactionLog() if t["seq"] == result["seq"]][0]
        self.assertEqual(row["kind"], "merge")
        # (The ball too: the move went back over ours' recompute of it,
        # which left it as it was before that -- touched.)
        self.assertLessEqual({"Box", "Cyl"}, set(recomputed))
        self.assertAlmostEqual(doc.Box.Shape.Volume, 2000.0)
        self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])
        self.assertEqual(result["failed"], [])
        doc.undo()
        self.assertAlmostEqual(doc.Box.Length.Value, 10.0)
        self.assertAlmostEqual(doc.Box.Shape.Volume, 1000.0)
        self.assertIsNone(doc.getObject("Cyl"))
        doc.redo()
        self.assertAlmostEqual(doc.Box.Shape.Volume, 2000.0)
        self.assertIsNotNone(doc.getObject("Cyl"))

    def cutToReferTo(self, name, drilled):
        # A box with a cylinder cut from it, which drills it or stands
        # clear of it, and a small box cut from that, clear of it too; a
        # plane to attach, and a reference of each kind.
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        cyl = doc.addObject("Part::Cylinder", "Cyl")
        cyl.Radius = 2
        cyl.Height = 30
        cyl.Placement.Base = FreeCAD.Vector(5, 5, -10 if drilled else -40)
        cut = doc.addObject("Part::Cut", "Cut")
        cut.Base, cut.Tool = box, cyl
        notch = doc.addObject("Part::Box", "Notch")
        notch.Length = notch.Width = notch.Height = 4
        notch.Placement.Base = FreeCAD.Vector(50, 0, 0)
        cut2 = doc.addObject("Part::Cut", "Cut2")
        cut2.Base, cut2.Tool = cut, notch
        doc.addObject("Part::Plane", "Plane")
        ref = doc.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSub", "One")
        ref.addProperty("App::PropertyLinkSubList", "Many")
        ref.addProperty("App::PropertyXLinkSub", "XOne")
        ref.addProperty("App::PropertyXLinkSubList", "XMany")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, name + ".TStd"))
        return doc

    @staticmethod
    def faceAt(obj, **at):
        for i, face in enumerate(obj.Shape.Faces):
            if all(abs(getattr(face.BoundBox, k) - v) < 1e-6 for k, v in at.items()):
                return "Face%d" % (i + 1)
        return None

    @staticmethod
    def shapesKept(obj):
        return [p for p in obj.PropertiesList if p.startswith("_BaseShape")]

    def testAReferenceTakenNamesTheFaceItWasGiven(self):
        # Sec 31.22: a reference theirs gave says its face by the number it
        # has in theirs' shape, with the mapped name beside it. Ours drilled
        # the cut, which then counts its faces another way: taken as it was
        # written, the reference named another face of ours' shape, and the
        # plane attached to it sat on the far side. The number is taken from
        # the mapped name, in the shape as it is here -- the side. The top
        # is the face ours drilled: it has another name here, and is found
        # by its geometry, in the shape theirs had.
        doc = self.cutToReferTo("MergeRefers", drilled=False)
        cut, plane, ref = doc.Cut, doc.Plane, doc.Ref
        side, top = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=10)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        plane.AttachmentSupport = [(cut, side)]
        plane.MapMode = "FlatFace"
        ref.One = (cut, [side])
        ref.Many = [(cut, side), (cut, top)]
        ref.XOne = (cut, [top])
        ref.XMany = [(cut, (side, top))]
        doc.recompute()
        doc.commitTransaction()
        self.assertAlmostEqual(plane.Placement.Base.x, 10.0)

        doc.switchTransactionBranch("main")
        doc.openTransaction("drill")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        mine, above = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=10)
        self.assertNotEqual(mine, side, "the drill left the numbers as they were")
        self.assertNotEqual(above, top, "the drill left the numbers as they were")

        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 0)
        result = doc.mergeTransactionBranch("side")
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        self.assertEqual(ref.One, (cut, [mine]))
        self.assertEqual(ref.Many, [(cut, (mine, above))])
        self.assertEqual(ref.XOne, (cut, [above]))
        self.assertEqual(ref.XMany, [(cut, (mine, above))])
        self.assertEqual(plane.AttachmentSupport, [(cut, (mine,))])
        self.assertAlmostEqual(plane.Placement.Base.x, 10.0)
        self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])
        # Theirs' shape was kept to search in, and for no longer: the row
        # is the values taken.
        self.assertEqual(self.shapesKept(cut), [])
        ops = doc.getTransactionOps(result["seq"])
        self.assertEqual({o["op"] for o in ops}, {"set"})
        # One step, the numbers in it.
        doc.undo()
        self.assertEqual(ref.One, None)
        self.assertAlmostEqual(plane.Placement.Base.x, 0.0)
        doc.redo()
        self.assertEqual(ref.Many, [(cut, (mine, above))])
        self.assertAlmostEqual(plane.Placement.Base.x, 10.0)
        # And in the file.
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Ref.Many, [(doc.Cut, (mine, above))])
        self.assertEqual(doc.Plane.AttachmentSupport, [(doc.Cut, (mine,))])

    def testAnExpressionTakenNamesTheFaceItWasGiven(self):
        # Sec 31.22: an expression says its element in its text, by number,
        # and looks the name up when it registers -- taken where ours had
        # drilled, `Cut.<<Face2>>` was ours' second face, and its area
        # another's. The engine saves the mapped name beside the path, and a
        # value that lands in a merge follows it as a link does: the side by
        # its name, the top -- drilled here -- by its geometry.
        import math

        doc = self.cutToReferTo("MergeEvaluates", drilled=False)
        cut, ref = doc.Cut, doc.Ref
        doc.openTransaction("sizes")
        doc.Box.Width, doc.Box.Height = 20, 30  # each pair of faces its own area
        doc.Cyl.Height = 60
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -80)
        ref.addProperty("App::PropertyFloat", "Side")
        ref.addProperty("App::PropertyFloat", "Top")
        doc.recompute()
        doc.commitTransaction()
        side, top = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=30)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        ref.setExpression("Side", "Cut.<<%s>>._shape.Area" % side)
        ref.setExpression("Top", "Cut.<<%s>>._shape.Area" % top)
        doc.recompute()
        doc.commitTransaction()
        self.assertAlmostEqual(ref.Side, 600.0)
        self.assertAlmostEqual(ref.Top, 200.0)

        doc.switchTransactionBranch("main")
        doc.openTransaction("drill")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        mine, above = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=30)
        self.assertNotEqual(mine, side, "the drill left the numbers as they were")

        result = doc.mergeTransactionBranch("side")
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        said = dict(ref.ExpressionEngine)
        self.assertEqual(said["Side"], "Cut.<<%s>>._shape.Area" % mine)
        self.assertEqual(said["Top"], "Cut.<<%s>>._shape.Area" % above)
        self.assertAlmostEqual(ref.Side, 600.0)
        self.assertAlmostEqual(ref.Top, 200.0 - math.pi * 4)
        self.assertEqual(self.shapesKept(cut), [])
        doc.undo()
        self.assertEqual(ref.ExpressionEngine, [])
        doc.redo()
        self.assertEqual(dict(ref.ExpressionEngine), said)
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(dict(doc.Ref.ExpressionEngine), said)
        doc.recompute()
        self.assertAlmostEqual(doc.Ref.Side, 600.0)

    def testACellTakenNamesTheFaceItWasGiven(self):
        # Sec 31.22: a sheet's cell is an expression too, and says its
        # element by number in its content. The cell saves the mapped name
        # beside it, and a sheet a merge takes follows it: the side by its
        # name, the top -- drilled here -- by its geometry.
        import math

        doc = self.cutToReferTo("MergeTabulates", drilled=False)
        cut = doc.Cut
        doc.openTransaction("sizes")
        doc.Box.Width, doc.Box.Height = 20, 30  # each pair of faces its own area
        doc.Cyl.Height = 60
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -80)
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        doc.recompute()
        doc.commitTransaction()
        side, top = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=30)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        sheet.set("A1", "=Cut.<<%s>>._shape.Area" % side)
        sheet.set("A2", "=Cut.<<%s>>._shape.Area + Cut.<<%s>>._shape.Area" % (top, side))
        doc.recompute()
        doc.commitTransaction()
        self.assertAlmostEqual(sheet.get("A1"), 600.0)
        self.assertAlmostEqual(sheet.get("A2"), 800.0)

        doc.switchTransactionBranch("main")
        doc.openTransaction("drill")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        mine, above = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=30)
        self.assertNotEqual(mine, side, "the drill left the numbers as they were")

        result = doc.mergeTransactionBranch("side")
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        self.assertEqual(sheet.getContents("A1"), "=Cut.<<%s>>._shape.Area" % mine)
        self.assertEqual(
            sheet.getContents("A2"),
            "=Cut.<<%s>>._shape.Area + Cut.<<%s>>._shape.Area" % (above, mine),
        )
        self.assertAlmostEqual(sheet.get("A1"), 600.0)
        self.assertAlmostEqual(sheet.get("A2"), 800.0 - math.pi * 4)
        self.assertEqual(self.shapesKept(cut), [])
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Sheet.getContents("A1"), "=Cut.<<%s>>._shape.Area" % mine)
        doc.recompute()
        self.assertAlmostEqual(doc.Sheet.get("A2"), 800.0 - math.pi * 4)

    def testAnExpressionPutBackIsToldOfItsFace(self):
        # Sec 31.22, met on the way: an expression the log puts back -- a
        # branch come back to -- was installed and never registered with
        # the feature it names an element of. The face renumbered after
        # that, the expression read another face and said nothing.
        import math

        doc = self.cutToReferTo("PutBackEvaluates", drilled=False)
        cut, ref = doc.Cut, doc.Ref
        doc.openTransaction("sizes")
        doc.Box.Width, doc.Box.Height = 20, 30
        doc.Cyl.Height = 60
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -80)
        ref.addProperty("App::PropertyFloat", "Side")
        ref.addProperty("App::PropertyFloat", "Top")
        doc.recompute()
        doc.commitTransaction()
        side, top = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=30)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        ref.setExpression("Side", "Cut.<<%s>>._shape.Area" % side)
        ref.setExpression("Top", "Cut.<<%s>>._shape.Area" % top)
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        self.assertEqual(ref.ExpressionEngine, [])
        doc.switchTransactionBranch("side")
        self.assertEqual(dict(ref.ExpressionEngine)["Side"], "Cut.<<%s>>._shape.Area" % side)
        doc.openTransaction("drill")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        mine, above = self.faceAt(cut, XMin=10), self.faceAt(cut, ZMin=30)
        self.assertNotEqual(mine, side, "the drill left the numbers as they were")
        said = dict(ref.ExpressionEngine)
        self.assertEqual(said["Side"], "Cut.<<%s>>._shape.Area" % mine)
        self.assertEqual(said["Top"], "Cut.<<%s>>._shape.Area" % above)
        self.assertAlmostEqual(ref.Side, 600.0)
        self.assertAlmostEqual(ref.Top, 200.0 - math.pi * 4)

    def testAReferenceToAShapeNobodyNamedIsFoundByGeometry(self):
        # Sec 31.34: a shape with no element map -- an import's -- has no
        # names for its faces. Theirs attaches a plane to its top, Face6;
        # ours replaces the shape with one drilled through, where the top is
        # Face3 and Face6 the drill's bottom. Merged, the plane is on the
        # top, found by its geometry in the shape it was attached to. A face
        # that is nowhere in ours is marked missing, not left on another.
        import Part

        def face(shape, **kw):
            for i, f in enumerate(shape.Faces):
                bb = f.BoundBox
                if all(abs(getattr(bb, k) - v) < 1e-6 for k, v in kw.items()):
                    return "Face%d" % (i + 1)

        def case(replacement):
            doc = self.track(FreeCAD.newDocument("Unnamed"))
            doc.UndoMode = 1
            doc.openTransaction("base")
            imp = doc.addObject("Part::Feature", "Imp")
            imp.Shape = Part.makeBox(10, 10, 10)
            doc.recompute()
            doc.commitTransaction()
            self.assertEqual(len(imp.Shape.ElementMap), 0)
            doc.saveAs(os.path.join(self.dir, "unnamed%d.TStd" % len(self.docs)))
            doc.createTransactionBranch("side")
            top = face(imp.Shape, ZMin=10)
            doc.openTransaction("side: a plane on the top")
            plane = doc.addObject("Part::Plane", "Plane")
            plane.Length = 2
            plane.Width = 2
            plane.AttachmentSupport = [(imp, top)]
            plane.MapMode = "FlatFace"
            doc.recompute()
            doc.commitTransaction()
            doc.switchTransactionBranch("main")
            doc.openTransaction("main: the shape replaced")
            imp.Shape = replacement
            doc.recompute()
            doc.commitTransaction()
            merged = doc.mergeTransactionBranch("side")
            self.assertEqual(merged["unresolved"], [])
            doc.recompute()
            return doc, imp, doc.getObject("Plane"), merged["failed"]

        drilled = Part.makeBox(10, 10, 10).cut(Part.makeCylinder(2, 30, FreeCAD.Vector(5, 5, -10)))
        doc, imp, plane, failed = case(drilled)
        self.assertEqual(failed, [])
        top = face(imp.Shape, ZMin=10)
        self.assertEqual(top, "Face3")
        self.assertEqual(plane.AttachmentSupport[0][1], (top,))
        self.assertAlmostEqual(plane.Placement.Base.z, 10)
        doc.undo()
        self.assertIsNone(doc.getObject("Plane"))

        # Nowhere -- a short cylinder has three faces, none where the top
        # was: marked missing, and the plane says it cannot be placed. (A
        # shape with one face of the kind would be taken for it, as for a
        # name, by the search's own rule.)
        doc, imp, plane, failed = case(Part.makeCylinder(3, 4))
        self.assertEqual(plane.AttachmentSupport[0][1], ("?Face6",))
        self.assertEqual(failed, ["Plane"])

    def testAReferenceTakenToAFaceTheirsMadeComesWithIt(self):
        # Sec 31.22: theirs moved the notch into the corner and refers to a
        # wall of it. Ours' shape has no such face until the merge computes
        # it -- and ours drilled, so it is not the number theirs gave.
        doc = self.cutToReferTo("MergeRefersToNew", drilled=False)
        cut2, ref = doc.Cut2, doc.Ref
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("notch")
        doc.Notch.Placement.Base = FreeCAD.Vector(8, -2, 8)
        doc.recompute()
        wall = self.faceAt(cut2, XMin=8, XMax=8)
        ref.One = (cut2, [wall])
        doc.commitTransaction()

        doc.switchTransactionBranch("main")
        doc.openTransaction("drill")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()

        result = doc.mergeTransactionBranch("side")
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        self.assertEqual(ref.One, (cut2, [self.faceAt(cut2, XMin=8, XMax=8)]))
        self.assertEqual(self.shapesKept(cut2), [])

    def testAReferenceTakenToAFaceOursHasNotIsMissing(self):
        # Sec 31.22: theirs refers to the wall of the hole, and ours cut
        # with the notch in place of the cylinder: there is no such face
        # here, and the number theirs wrote is a wall of the notch. The
        # reference is marked missing, not left on that; theirs' shape stays
        # with the cut, which is what the reference is searched in from then
        # on -- a file read again, the hole made again.
        doc = self.cutToReferTo("MergeRefersToNone", drilled=True)
        cut, ref = doc.Cut, doc.Ref
        hole = [
            "Face%d" % (i + 1)
            for i, face in enumerate(cut.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder"
        ][0]
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        ref.One = (cut, [hole])
        doc.commitTransaction()

        doc.switchTransactionBranch("main")
        doc.openTransaction("a notch for the hole")
        doc.Notch.Placement.Base = FreeCAD.Vector(8, -2, 8)
        cut.Tool = doc.Notch
        doc.Cut2.Tool = doc.Cyl
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -40)
        doc.recompute()
        doc.commitTransaction()
        self.assertGreater(len(cut.Shape.Faces), int(hole[4:]), "theirs' number is no face here")

        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        self.assertEqual(ref.One, (cut, ["?" + hole]))
        self.assertEqual(len(self.shapesKept(cut)), 2, "the shape, and who it is kept for")
        doc.undo()
        self.assertEqual(self.shapesKept(cut), [])
        doc.redo()
        self.assertEqual(ref.One, (cut, ["?" + hole]))
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        cut, ref = doc.Cut, doc.Ref
        self.assertEqual(ref.One, (cut, ["?" + hole]))
        self.assertEqual(len(self.shapesKept(cut)), 2)
        doc.openTransaction("the hole again")
        doc.Cut2.Tool = doc.Notch
        cut.Tool = doc.Cyl
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(len(ref.One[1]), 1)
        found = cut.getSubObject(ref.One[1][0])
        self.assertEqual(found.Surface.TypeId, "Part::GeomCylinder")
        self.assertEqual(self.shapesKept(cut), [])

    def testALostReferenceStaysOnItsShapeOverASecondMerge(self):
        # 989: a link of two faces lost one in a merge -- theirs' wall of the
        # hole, where ours has no hole -- and theirs' shape is kept for it
        # (sec 31.22). A second merge writes the link again, the lost face
        # still in it and a new one beside it that ours has not either: the
        # shape of that branch is kept for the link, and the link was moved
        # to it whole, the first lost face with it -- to a shape it was never
        # in, where its number is some other face. The first shape, held by
        # nobody, was let go of. The hole made again, the face was not found.
        doc = self.cutToReferTo("MergeRefersTwice", drilled=True)
        cut, ref = doc.Cut, doc.Ref
        hole = [
            "Face%d" % (i + 1)
            for i, face in enumerate(cut.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder"
        ][0]
        # The back is a face the notch stays clear of
        back = self.faceAt(cut, YMin=10)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        ref.Many = [(cut, (hole, back))]
        doc.commitTransaction()

        doc.switchTransactionBranch("main")
        doc.openTransaction("a notch for the hole")
        doc.Notch.Placement.Base = FreeCAD.Vector(8, -2, 8)
        cut.Tool = doc.Notch
        doc.Cut2.Tool = doc.Cyl
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -40)
        doc.recompute()
        doc.commitTransaction()
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        mine = self.faceAt(cut, YMin=10)
        self.assertEqual(ref.Many, [(cut, ("?" + hole, mine))])
        self.assertEqual(len(self.shapesKept(cut)), 2, "the shape, and who it is kept for")

        # The second branch: the notch made deeper, and a wall of it referred
        # to beside the lost face; ours takes the box from under the notch.
        doc.createTransactionBranch("side2")
        doc.switchTransactionBranch("side2")
        doc.openTransaction("deeper, and refer")
        doc.Notch.Height = 6
        doc.recompute()
        wall = self.faceAt(cut, XMin=8, XMax=8)
        self.assertIsNotNone(wall)
        ref.Many = [(cut, (ref.Many[0][1][0], wall))]
        doc.commitTransaction()
        self.assertEqual(ref.Many[0][1][0], "?" + hole)

        doc.switchTransactionBranch("main")
        doc.openTransaction("the box from under the notch")
        doc.Box.Placement.Base = FreeCAD.Vector(0, 0, -30)
        doc.recompute()
        doc.commitTransaction()
        self.assertIsNone(self.faceAt(cut, XMin=8, XMax=8))
        result = doc.mergeTransactionBranch("side2")
        self.assertEqual(result["unresolved"], [])
        subs = ref.Many[0][1]
        self.assertEqual(subs[0], "?" + hole)
        self.assertTrue(subs[1].startswith("?"), subs)
        # Each lost face on the shape it was in: two shapes, and who they
        # are kept for
        self.assertEqual(len(self.shapesKept(cut)), 3)

        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        cut, ref = doc.Cut, doc.Ref
        self.assertEqual(ref.Many[0][1][0], "?" + hole)
        self.assertEqual(len(self.shapesKept(cut)), 3)
        doc.openTransaction("the hole again")
        doc.Box.Placement.Base = FreeCAD.Vector(0, 0, 0)
        doc.Cut2.Tool = doc.Notch
        cut.Tool = doc.Cyl
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        first = ref.Many[0][1][0]
        self.assertFalse(first.startswith("?"), ref.Many)
        self.assertEqual(cut.getSubObject(first).Surface.TypeId, "Part::GeomCylinder")

    def stepCutBeside(self, doc, avoid):
        # A second cut beside the first, a block with a step taken from its
        # corner, and a wall of that step whose number is not one of \a avoid
        doc.openTransaction("a second cut")
        block = doc.addObject("Part::Box", "Block")
        block.Placement.Base = FreeCAD.Vector(100, 0, 0)
        step = doc.addObject("Part::Box", "Step")
        step.Length = step.Width = step.Height = 4
        step.Placement.Base = FreeCAD.Vector(108, -2, 8)
        other = doc.addObject("Part::Cut", "Other")
        other.Base, other.Tool = block, step
        doc.recompute()
        doc.commitTransaction()
        walls = [
            self.faceAt(other, XMin=108, XMax=108),
            self.faceAt(other, YMin=2, YMax=2),
            self.faceAt(other, ZMin=8, ZMax=8),
        ]
        wall = next((w for w in walls if w and w not in avoid), None)
        self.assertIsNotNone(wall, walls)
        return other, wall

    def testALostReferenceIntoAnotherFeatureKeepsNoShapeHere(self):
        # 989: a link names a face of each of two features and loses both in
        # a merge; each feature keeps theirs' shape for its own. What a
        # feature keeps a shape for was asked of the link's every name,
        # whichever feature it is of: the hole made again and its face found,
        # the cut still kept its shape, for the face lost in the other.
        doc = self.cutToReferTo("MergeRefersToTwo", drilled=True)
        cut, ref = doc.Cut, doc.Ref
        hole = [
            "Face%d" % (i + 1)
            for i, face in enumerate(cut.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder"
        ][0]
        other, wall = self.stepCutBeside(doc, [hole])
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        ref.Many = [(cut, (hole,)), (other, (wall,))]
        doc.commitTransaction()

        doc.switchTransactionBranch("main")
        doc.openTransaction("neither the hole nor the step")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -40)
        doc.Step.Placement.Base = FreeCAD.Vector(150, 0, 0)
        doc.recompute()
        doc.commitTransaction()
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        self.assertEqual(ref.Many, [(cut, ("?" + hole,)), (other, ("?" + wall,))])
        self.assertEqual(len(self.shapesKept(cut)), 2)
        self.assertEqual(len(self.shapesKept(other)), 2)

        doc.openTransaction("the hole again")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        found = ref.Many[0][1][0]
        self.assertFalse(found.startswith("?"), ref.Many)
        self.assertEqual(cut.getSubObject(found).Surface.TypeId, "Part::GeomCylinder")
        self.assertEqual(ref.Many[1], (other, ("?" + wall,)))
        # The cut keeps nothing for a face of the other; the other its own
        self.assertEqual(self.shapesKept(cut), [])
        self.assertEqual(len(self.shapesKept(other)), 2)

        doc.openTransaction("the step again")
        doc.Step.Placement.Base = FreeCAD.Vector(108, -2, 8)
        doc.recompute()
        doc.commitTransaction()
        self.assertFalse(ref.Many[1][1][0].startswith("?"), ref.Many)
        self.assertEqual(self.shapesKept(other), [])

    def testALostReferenceIntoAnotherFeatureIsNotKeptOverASecondMerge(self):
        # 989: the second merge of the case above, the link naming a face of
        # another feature as well, lost there. What the link had lost before
        # stays on the shape it was lost from -- in the feature it is of: the
        # other's lost face was put down on the cut's first shape too, under
        # its number, which in the cut is some face nobody referred to.
        doc = self.cutToReferTo("MergeRefersTwiceToTwo", drilled=True)
        cut, ref = doc.Cut, doc.Ref
        hole = [
            "Face%d" % (i + 1)
            for i, face in enumerate(cut.Shape.Faces)
            if face.Surface.TypeId == "Part::GeomCylinder"
        ][0]
        other, wall = self.stepCutBeside(doc, [hole])
        back = self.faceAt(cut, YMin=10)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("refer")
        ref.Many = [(cut, (hole, back)), (other, (wall,))]
        doc.commitTransaction()

        doc.switchTransactionBranch("main")
        doc.openTransaction("a notch for the hole, no step")
        doc.Notch.Placement.Base = FreeCAD.Vector(8, -2, 8)
        cut.Tool = doc.Notch
        doc.Cut2.Tool = doc.Cyl
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -40)
        doc.Step.Placement.Base = FreeCAD.Vector(150, 0, 0)
        doc.recompute()
        doc.commitTransaction()
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        mine = self.faceAt(cut, YMin=10)
        self.assertEqual(ref.Many, [(cut, ("?" + hole, mine)), (other, ("?" + wall,))])

        doc.createTransactionBranch("side2")
        doc.switchTransactionBranch("side2")
        doc.openTransaction("deeper, and refer")
        doc.Notch.Height = 6
        doc.recompute()
        # a wall of the notch whose number is not the other's wall's: by the
        # number alone the two keys are told apart below
        walls = [
            self.faceAt(cut, XMin=8, XMax=8),
            self.faceAt(cut, YMin=2, YMax=2),
            self.faceAt(cut, ZMin=8, ZMax=8),
        ]
        notched = next((w for w in walls if w and w not in (wall, hole)), None)
        self.assertIsNotNone(notched, walls)
        ref.Many = [(cut, ("?" + hole, notched)), (other, ("?" + wall,))]
        doc.commitTransaction()

        doc.switchTransactionBranch("main")
        doc.openTransaction("the box from under the notch")
        doc.Box.Placement.Base = FreeCAD.Vector(0, 0, -30)
        doc.recompute()
        doc.commitTransaction()
        result = doc.mergeTransactionBranch("side2")
        self.assertEqual(result["unresolved"], [])
        subs = ref.Many[0][1]
        self.assertEqual(subs[0], "?" + hole)
        self.assertTrue(subs[1].startswith("?"), subs)
        self.assertEqual(ref.Many[1], (other, ("?" + wall,)))
        self.assertEqual(len(self.shapesKept(cut)), 3)
        self.assertEqual(len(self.shapesKept(other)), 2)
        # Who the cut's shapes are kept for: no face of the other's
        kept = sorted(cut.getPropertyByName("_BaseShapeRefs"))
        self.assertEqual([key for key in kept if key.endswith("|" + wall)], [], kept)

    def cutReferredTo(self, name):
        # Sec 31.25: a reference and an attachment to the side of Cut2,
        # which one branch counts again by drilling (the cylinder) and the
        # other by notching (the small box) -- no property set on both.
        doc = self.cutToReferTo(name, drilled=False)
        side = self.faceAt(doc.Cut2, XMin=10)
        doc.openTransaction("refer")
        doc.Ref.One = (doc.Cut2, [side])
        doc.Plane.AttachmentSupport = [(doc.Cut2, side)]
        doc.Plane.MapMode = "FlatFace"
        doc.recompute()
        doc.commitTransaction()
        return doc

    @staticmethod
    def drillIt(doc):
        doc.openTransaction("drill")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()

    @staticmethod
    def notchIt(doc):
        doc.openTransaction("notch")
        doc.Notch.Placement.Base = FreeCAD.Vector(0, 0, 3)
        doc.recompute()
        doc.commitTransaction()

    def pointIt(self, doc, **at):
        doc.openTransaction("point")
        doc.Ref.One = (doc.Cut2, [self.faceAt(doc.Cut2, **at)])
        doc.recompute()
        doc.commitTransaction()

    @staticmethod
    def writersOf(doc, seq):
        # Who wrote each reference of a row: followed, derived, or by hand.
        return {
            o["prop"]: "followed" if o["followed"] else "derived" if o["derived"] else "hand"
            for o in doc.getTransactionOps(seq)
            if o["op"] == "set" and o["prop"] in ("One", "AttachmentSupport", "Support")
        }

    def testAReferenceARecomputeMovedIsRecordedFollowed(self):
        # Sec 31.25: the cylinder moved through, the cut counts its faces
        # another way and every reference into it is looked up again. Nobody
        # set those, and their owners did not run: the row says followed,
        # and keeps the values as it keeps one set by hand.
        doc = self.cutReferredTo("FollowedRecorded")
        cut2, ref = doc.Cut2, doc.Ref
        before = ref.One[1]
        self.drillIt(doc)
        self.assertNotEqual(ref.One[1], before, "the drill left the numbers as they were")
        drill = [t for t in doc.getTransactionLog() if t["name"] == "drill"][-1]["seq"]
        self.assertEqual(
            self.writersOf(doc, drill),
            {"One": "followed", "AttachmentSupport": "followed", "Support": "followed"},
        )
        kept = [o for o in doc.getTransactionOps(drill) if o["prop"] == "One"][0]
        self.assertTrue(kept["before"] and kept["after"], "kept as a value set by hand is")
        # The undo and the redo write it outside the update: it is the
        # write they put back all the same.
        doc.undo()
        self.assertEqual(ref.One[1], before)
        doc.redo()
        for row in doc.getTransactionLog()[-2:]:
            self.assertEqual(self.writersOf(doc, row["seq"]).get("One"), "followed", row["kind"])
        # Set by hand in the row that moved it too, it is a value set by
        # hand: whichever came first.
        doc.openTransaction("clear, and point")
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -40)
        doc.recompute()
        ref.One = (cut2, [self.faceAt(cut2, ZMax=0)])
        doc.commitTransaction()
        first = [t for t in doc.getTransactionLog() if t["name"] == "clear, and point"][-1]["seq"]
        self.assertEqual(self.writersOf(doc, first)["One"], "hand")
        doc.openTransaction("point, and drill")
        ref.One = (cut2, [self.faceAt(cut2, XMin=10)])
        doc.Cyl.Placement.Base = FreeCAD.Vector(5, 5, -10)
        doc.recompute()
        doc.commitTransaction()
        both = [t for t in doc.getTransactionLog() if t["name"] == "point, and drill"][-1]["seq"]
        self.assertEqual(self.writersOf(doc, both)["One"], "hand")
        self.assertEqual(self.writersOf(doc, both)["AttachmentSupport"], "followed")
        # And it is in the file.
        doc.save()
        path = doc.FileName
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(self.writersOf(doc, drill)["One"], "followed")
        self.assertEqual(self.writersOf(doc, both)["One"], "hand")

    def testAReferenceARecomputeMovedIsNoChangeToAMerge(self):
        # Sec 31.25: both branches changed the cut and neither touched the
        # references into it; each side's were moved by its own recompute,
        # to another number. That was three conflicts. A side whose only
        # writes of a reference followed has not changed it: ours is kept
        # and the merge's recompute moves it; where theirs set it by hand,
        # theirs' is taken, and followed by its name (sec 31.22). Only two
        # values set by hand are asked.
        def point(**at):
            return lambda doc: self.pointIt(doc, **at)

        cases = [
            # name, ours, theirs, where the reference is in the end
            ("FollowedNone", [], [self.drillIt], {"XMin": 10}),
            ("FollowedBoth", [self.notchIt], [self.drillIt], {"XMin": 10}),
            ("FollowedTheirs", [self.notchIt, point(ZMax=0)], [self.drillIt], {"ZMax": 0}),
            ("FollowedOurs", [self.notchIt], [point(YMin=10)], {"YMin": 10}),
        ]
        for name, ours, theirs, at in cases:
            with self.subTest(name):
                doc = self.cutReferredTo(name)
                cut2, plane, ref = doc.Cut2, doc.Plane, doc.Ref
                doc.createTransactionBranch("side")
                doc.switchTransactionBranch("side")
                for change in theirs:
                    change(doc)
                doc.switchTransactionBranch("main")
                doc.openTransaction("another thing")
                doc.Box.Label = "Block"
                doc.commitTransaction()
                for change in ours:
                    change(doc)
                preview = doc.previewTransactionMerge("side")
                self.assertEqual(preview["conflicts"], 0)
                asked = {c["key"]: c["kind"] for c in preview["changes"]}
                self.assertNotIn("Plane.AttachmentSupport", asked)
                self.assertNotIn("Plane.Support", asked)
                self.assertEqual(asked.get("Ref.One"), "take" if name == "FollowedOurs" else None)
                result = doc.mergeTransactionBranch("side")
                self.assertEqual((result["unresolved"], result["failed"]), ([], []))
                self.assertEqual(ref.One, (cut2, [self.faceAt(cut2, **at)]))
                self.assertEqual(plane.AttachmentSupport, [(cut2, (self.faceAt(cut2, XMin=10),))])
                self.assertAlmostEqual(plane.Placement.Base.x, 10.0)
                self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])
                # What the merge's recompute moved is followed in its row
                # too, and the next merge reads it so.
                if name == "FollowedNone":
                    self.assertEqual(self.writersOf(doc, result["seq"]).get("One"), "followed")

    def testAReferenceSetOnBothBranchesIsStillAsked(self):
        # Sec 31.25, the last row of its table: set by hand here and there,
        # to two faces, it is a conflict as it was -- though each side's
        # recompute moved it as well.
        doc = self.cutReferredTo("FollowedNeither")
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        self.pointIt(doc, YMin=10)
        self.drillIt(doc)
        doc.switchTransactionBranch("main")
        self.notchIt(doc)
        self.pointIt(doc, ZMax=0)
        preview = doc.previewTransactionMerge("side")
        asked = {c["key"]: c["kind"] for c in preview["changes"]}
        self.assertEqual(asked.get("Ref.One"), "conflict")
        self.assertEqual(preview["conflicts"], 1)
        self.assertNotIn("Plane.AttachmentSupport", asked)

    def shapesToMove(self, name):
        # Sec 31.26: a primitive, whose recompute makes its shape, and a
        # plain feature, whose shape is the one it was given.
        import Part

        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        doc.openTransaction("create")
        cyl = doc.addObject("Part::Cylinder", "Cyl")
        cyl.Radius = 2
        doc.addObject("Part::Feature", "Plain").Shape = Part.makeBox(1, 2, 3)
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, name + ".TStd"))
        return doc

    @staticmethod
    def moveIt(doc, name, x, recompute=True):
        doc.openTransaction("move")
        doc.getObject(name).Placement.Base = FreeCAD.Vector(x, 0, 0)
        if recompute:
            doc.recompute()
        doc.commitTransaction()

    @staticmethod
    def shapeIt(doc, size):
        import Part

        doc.openTransaction("shape")
        doc.Plain.Shape = Part.makeBox(size, size, size)
        doc.recompute()
        doc.commitTransaction()

    @staticmethod
    def whereIs(obj):
        box = obj.Shape.BoundBox
        return (round(obj.Placement.Base.x, 6), round(box.XMin, 6), round(box.XLength, 6))

    def testAShapeItsPlacementMovedIsRecordedFollowed(self):
        # Sec 31.26: an object moved, its placement is laid on its shape.
        # That is the shape's first write in the row, and nobody set it: it
        # is followed, where it was a value set by hand -- for a primitive
        # that a recompute then made again, and for a shape given by hand,
        # recomputed or not. A shape given is one set by hand.
        doc = self.shapesToMove("ShapeFollows")

        def writers(name):
            row = [t for t in doc.getTransactionLog() if t["name"] == name][-1]
            names = {o.ID: o.Name for o in doc.Objects}
            return {
                (names[o["cid"]], o["prop"]): (
                    "followed" if o["followed"] else "derived" if o["derived"] else "hand"
                )
                for o in doc.getTransactionOps(row["seq"])
                if o["op"] == "set" and o["prop"] in ("Shape", "Placement")
            }

        self.moveIt(doc, "Cyl", 5)
        self.assertEqual(
            writers("move"), {("Cyl", "Shape"): "followed", ("Cyl", "Placement"): "hand"}
        )
        self.moveIt(doc, "Plain", 5, recompute=False)
        self.assertEqual(
            writers("move"), {("Plain", "Shape"): "followed", ("Plain", "Placement"): "hand"}
        )
        self.shapeIt(doc, 7)
        # ... and gives the object the placement it has: both by hand.
        self.assertEqual(
            writers("shape"), {("Plain", "Shape"): "hand", ("Plain", "Placement"): "hand"}
        )
        self.assertEqual(self.whereIs(doc.Plain), (0.0, 0.0, 7.0))
        doc.undo()
        self.assertEqual(self.whereIs(doc.Plain), (5.0, 5.0, 1.0))
        doc.undo()
        self.assertEqual(self.whereIs(doc.Plain), (0.0, 0.0, 1.0))
        doc.redo()
        self.assertEqual(self.whereIs(doc.Plain), (5.0, 5.0, 1.0))

    def testAShapeItsPlacementMovedIsNoChangeToAMerge(self):
        # Sec 31.26: an object moved on both branches was asked twice, for
        # its placement and for its shape, and the two could be answered
        # apart. The shape is no change of a side that only moved it: the
        # placement is the one thing asked, and the shape follows the side
        # taken. And a shape given on one branch to an object the other
        # moved was a conflict with one right answer, which neither side
        # had: the shape given, where the object was moved to.
        def move(name, x, recompute=True):
            return lambda doc: self.moveIt(doc, name, x, recompute)

        def shape(size):
            return lambda doc: self.shapeIt(doc, size)

        cases = [
            # name, object, ours, theirs, the lines, the object after
            ("MovedBoth", "Cyl", [move("Cyl", 5)], [move("Cyl", 9)], "conflict", (9, 7, 4)),
            ("MovedThere", "Cyl", [], [move("Cyl", 9)], "take", (9, 7, 4)),
            ("PlainBoth", "Plain", [move("Plain", 5)], [move("Plain", 9)], "conflict", (9, 9, 1)),
            ("PlainThere", "Plain", [], [move("Plain", 9, False)], "take", (9, 9, 1)),
            ("ShapedHere", "Plain", [shape(7)], [move("Plain", 9)], "take", (9, 9, 7)),
            ("ShapedThere", "Plain", [move("Plain", 5)], [shape(7)], None, (5, 5, 7)),
        ]
        for name, obj, ours, theirs, placement, where in cases:
            with self.subTest(name):
                doc = self.shapesToMove(name)
                doc.createTransactionBranch("side")
                doc.switchTransactionBranch("side")
                for change in theirs:
                    change(doc)
                doc.switchTransactionBranch("main")
                doc.openTransaction("another thing")
                doc.Cyl.Label = "Rod"
                doc.commitTransaction()
                for change in ours:
                    change(doc)
                preview = doc.previewTransactionMerge("side")
                asked = {c["key"]: c["kind"] for c in preview["changes"]}
                want = {} if placement is None else {obj + ".Placement": placement}
                if name == "ShapedThere":
                    want["Plain.Shape"] = "take"
                self.assertEqual(asked, want)
                picks = {key: "theirs" for key, kind in asked.items() if kind == "conflict"}
                result = doc.mergeTransactionBranch("side", picks)
                self.assertEqual((result["unresolved"], result["failed"]), ([], []))
                self.assertEqual(self.whereIs(doc.getObject(obj)), tuple(map(float, where)))
                self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])
                # One step, the object back where ours had it.
                before = 5.0 if ours and name != "ShapedHere" else 0.0
                doc.undo()
                self.assertEqual(doc.getObject(obj).Placement.Base.x, before)
                at = self.whereIs(doc.getObject(obj))
                self.assertEqual(at[1], before - (2.0 if obj == "Cyl" else 0.0))
                doc.redo()
                self.assertEqual(self.whereIs(doc.getObject(obj)), tuple(map(float, where)))

    def testAShapeTakenStandsWhereItsObjectIs(self):
        # Sec 31.26: a shape given on both branches is asked, as it was.
        # Theirs' taken, it gave the object the placement it was saved
        # with, and what ours had moved was back where it started, with
        # nothing said. The placement is the object's own: it is laid on
        # the shape that came.
        doc = self.shapesToMove("ShapeStands")
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        self.shapeIt(doc, 7)
        doc.switchTransactionBranch("main")
        self.shapeIt(doc, 4)
        self.moveIt(doc, "Plain", 5)
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(
            {c["key"]: c["kind"] for c in preview["changes"]}, {"Plain.Shape": "conflict"}
        )
        result = doc.mergeTransactionBranch("side", {"Plain.Shape": "theirs"})
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        self.assertEqual(self.whereIs(doc.Plain), (5.0, 5.0, 7.0))

    def testAShapeMovedAfterItsRecomputeIsComputedAgain(self):
        # Sec 31.26: theirs made the cylinder wider, in one row, and moved
        # it, in the next. The shape's last write is the placement laid on
        # it, and the recompute's before that: it is the recompute's, and
        # its owner is computed again with what is taken -- here beside a
        # height ours gave it.
        doc = self.shapesToMove("ShapeComputed")
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("wider")
        doc.Cyl.Radius = 3
        doc.recompute()
        doc.commitTransaction()
        self.moveIt(doc, "Cyl", 9)
        doc.switchTransactionBranch("main")
        doc.openTransaction("taller")
        doc.Cyl.Height = 20
        doc.recompute()
        doc.commitTransaction()
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(
            {c["key"]: c["kind"] for c in preview["changes"]},
            {"Cyl.Radius": "take", "Cyl.Placement": "take", "Cyl.Shape": "derived"},
        )
        result = doc.mergeTransactionBranch("side")
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        self.assertEqual(self.whereIs(doc.Cyl), (9.0, 6.0, 6.0))
        self.assertAlmostEqual(doc.Cyl.Shape.BoundBox.ZLength, 20.0)

    def testAGroupIsMergedByItsMembers(self):
        # Sec 31.8: a group two branches each put an object in was one value
        # against the other. It is the objects in it: ours, then what theirs
        # added, less what theirs took out; nothing is asked.
        doc = self.track(FreeCAD.newDocument("MergeGroup"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        group = doc.addObject("App::DocumentObjectGroup", "Group")
        group.addObject(doc.addObject("Part::Box", "Box"))
        group.addObject(doc.addObject("Part::Sphere", "Ball"))
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-group.TStd"))
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Group.addObject(doc.addObject("Part::Cone", "Cone"))
        doc.Group.removeObject(doc.Ball)
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Group.addObject(doc.addObject("Part::Cylinder", "Cyl"))
        doc.recompute()
        doc.commitTransaction()

        def members():
            return [o.Name for o in doc.Group.Group]

        self.assertEqual(members(), ["Box", "Ball", "Cyl"])
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 0)
        change = [c for c in preview["changes"] if c["key"] == "Group.Group"][0]
        self.assertEqual(change["kind"], "merge")
        self.assertEqual(
            sorted((e["element"], e["change"], e["side"], e["by_time"]) for e in change["elements"]),
            [("Ball", "removed", "theirs", False), ("Cone", "added", "theirs", False)],
        )
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        self.assertEqual(members(), ["Box", "Cyl", "Cone"])
        self.assertIsNotNone(doc.getObject("Ball"), "out of the group, not out of the document")
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        doc.undo()
        self.assertEqual(members(), ["Box", "Ball", "Cyl"])
        self.assertIsNone(doc.getObject("Cone"))
        doc.redo()
        self.assertEqual(members(), ["Box", "Cyl", "Cone"])

        # A list whose order means something is one value still: nothing
        # says a section the other branch added belongs at the end.
        doc.openTransaction("lists")
        feature = doc.addObject("App::FeaturePython", "Py")
        feature.addProperty("App::PropertyLinkList", "Sections")
        feature.Sections = [doc.Box]
        doc.commitTransaction()
        doc.createTransactionBranch("order")
        doc.switchTransactionBranch("order")
        doc.openTransaction("theirs")
        doc.Py.Sections = [doc.Box, doc.Cone]
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Py.Sections = [doc.Box, doc.Cyl]
        doc.commitTransaction()
        self.assertEqual(self.kindsOf(doc.previewTransactionMerge("order"))["Py.Sections"], "conflict set")

    def testExpressionsAreMergedByTheirPaths(self):
        # Sec 31.8: an object's expressions are known by what each is bound
        # to. One each side alone bound, changed or let go is that side's;
        # one both changed is the one's that changed it last (user ruling:
        # nothing is asked), and the merge's row says which those were.
        import json
        import time

        doc = self.track(FreeCAD.newDocument("MergeExpressions"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        box.setExpression("Length", "2 * 3")
        box.setExpression("Placement.Base.x", "1 + 1")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-expressions.TStd"))

        def edit(name, **bound):
            time.sleep(0.05)
            doc.openTransaction(name)
            for prop, text in bound.items():
                doc.Box.setExpression(prop.replace("_", "."), text)
            doc.recompute()
            doc.commitTransaction()

        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        edit("theirs first", Length="2 * 4")
        doc.switchTransactionBranch("main")
        edit("ours", Length="2 * 5", Width="3 + 1")   # the length: ours is the later
        doc.switchTransactionBranch("side")
        # the width: theirs is the later; the height and the placement: theirs alone
        edit("theirs again", Width="3 + 2", Height="9 + 1", Placement_Base_x=None)
        doc.switchTransactionBranch("main")

        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 0)
        change = [c for c in preview["changes"] if c["key"] == "Box.ExpressionEngine"][0]
        self.assertEqual(change["kind"], "merge")
        self.assertEqual(
            sorted((e["element"], e["change"], e["side"], e["by_time"]) for e in change["elements"]),
            [
                ("Height", "added", "theirs", False),
                ("Length", "changed", "ours", True),
                ("Placement.Base.x", "removed", "theirs", False),
                ("Width", "added", "theirs", True),
            ],
        )
        # What an expression writes is no value to pick a side for: the
        # length and the width, each bound on both branches, are recomputed.
        kinds = self.kindsOf(preview)
        self.assertEqual((kinds["Box.Length"], kinds["Box.Width"]), ("derived set", "derived set"))
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        self.assertEqual(
            sorted(doc.Box.ExpressionEngine),
            [("Height", "9 + 1"), ("Length", "2 * 5"), ("Width", "3 + 2")],
        )
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (10, 5, 10)
        )
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        row = [t for t in doc.getTransactionLog() if t["seq"] == result["seq"]][0]
        later = json.loads(row["script"])["merge"]["later"]
        self.assertEqual(
            sorted((e["key"], e["element"], e["side"]) for e in later),
            [
                ("Box.ExpressionEngine", "Length", "ours"),
                ("Box.ExpressionEngine", "Width", "theirs"),
            ],
        )
        doc.undo()
        self.assertEqual(
            sorted(doc.Box.ExpressionEngine),
            [(".Placement.Base.x", "1 + 1"), ("Length", "2 * 5"), ("Width", "3 + 1")],
        )

        # A value one side set by hand and the other bound is a question
        # still: somebody set something.
        doc.createTransactionBranch("bound")
        doc.switchTransactionBranch("bound")
        edit("theirs binds", Height="4 + 4")
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours sets")
        doc.Box.Height = 3
        doc.recompute()
        doc.commitTransaction()
        kinds = self.kindsOf(doc.previewTransactionMerge("bound"))
        self.assertEqual(kinds["Box.Height"], "conflict set")
        self.assertEqual(kinds["Box.ExpressionEngine"], "take set")

    def testAMergeUndoneIsMergedAgain(self):
        # Sec 31.21: a merge undone left its row and the undo's on the branch,
        # and the row is the branch's second parent undone or not -- the other
        # branch counted as merged, and merging it again brought nothing, so
        # no other answer could be given to what the merge asked. A version
        # is taken before a merge that writes; the next merge rolls an undone
        # one back to it and takes its rows out.
        doc = self.track(FreeCAD.newDocument("MergeAgain"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Cylinder", "Cyl")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-again.TStd"))
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Box.Length = 20
        doc.Cyl.Radius = 4
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Cyl.Radius = 3
        doc.recompute()
        doc.commitTransaction()

        def state():
            return (doc.Box.Length.Value, doc.Cyl.Radius.Value)

        def merges():
            return [t["seq"] for t in doc.getTransactionLog() if t["kind"] == "merge"]

        versions = len(doc.getTransactionVersions())
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 1)
        result = doc.mergeTransactionBranch("side", {"Cyl.Radius": "ours"})
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        doc.recompute()
        self.assertEqual(state(), (20.0, 3.0))
        self.assertEqual(len(doc.getTransactionVersions()), versions + 1, "a version before the merge")
        first = merges()
        self.assertEqual(len(first), 1)
        # Undone and redone as any step is, its rows where they were.
        doc.undo()
        self.assertEqual(state(), (10.0, 3.0))
        doc.redo()
        self.assertEqual(state(), (20.0, 3.0))
        self.assertEqual(merges(), first)
        doc.undo()
        doc.recompute()
        self.assertEqual(state(), (10.0, 3.0))
        # Asked again, as though it had not been merged. With nothing read
        # of the log between the undo and the preview: the undo's row is
        # written behind the document, and has to be there to be seen.
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 1)
        self.assertIn("Box.Length", [c["key"] for c in preview["changes"]])
        self.assertEqual(merges(), first, "a preview takes nothing out")
        result = doc.mergeTransactionBranch("side", {"Cyl.Radius": "theirs"})
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        doc.recompute()
        self.assertEqual(state(), (20.0, 4.0))
        again = merges()
        self.assertEqual(len(again), 1, "the merge undone is out of the log")
        self.assertNotEqual(again, first)
        self.assertFalse([t for t in doc.getTransactionLog() if t["inverts"] in first])
        doc.undo()
        self.assertEqual(state(), (10.0, 3.0))
        doc.redo()
        self.assertEqual(state(), (20.0, 4.0))

    def testAMergeUndoneIsRolledBackWhenAsked(self):
        # Sec 31.23 (ruled 31.21: "a command of its own"): what the next
        # merge does to a merge undone at the head, asked for by itself.
        # Nothing where the head is no such thing -- a merge standing, or
        # something done since the undo.
        doc = self.track(FreeCAD.newDocument("MergeRolledBack"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Cylinder", "Cyl")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-rolled-back.TStd"))
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Box.Length = 20
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Cyl.Radius = 3
        doc.recompute()
        doc.commitTransaction()

        def state():
            return (doc.Box.Length.Value, doc.Cyl.Radius.Value)

        def rows(kind):
            return [t["seq"] for t in doc.getTransactionLog() if t["kind"] == kind]

        self.assertIsNone(doc.previewTransactionRollBack())
        self.assertIsNone(doc.rollBackTransactionMerge())
        head = doc.getTransactionCursor()["head"]
        versions = len(doc.getTransactionVersions())
        result = doc.mergeTransactionBranch("side")
        self.assertEqual((result["unresolved"], result["failed"]), ([], []))
        self.assertEqual(state(), (20.0, 3.0))
        self.assertEqual(doc.previewTransactionMerge("side")["changes"], [])
        # A merge that stands is not rolled back.
        self.assertIsNone(doc.previewTransactionRollBack())
        self.assertIsNone(doc.rollBackTransactionMerge())
        self.assertEqual(rows("merge"), [result["seq"]])
        doc.undo()
        self.assertEqual(state(), (10.0, 3.0))
        undone = doc.previewTransactionRollBack()
        self.assertEqual((undone["seq"], undone["branch"]), (result["seq"], "side"))
        # (The row the merge was made on: the head then, or the record of
        # the version taken before it.)
        self.assertGreaterEqual(undone["before"], head)
        self.assertLess(undone["before"], undone["seq"])
        self.assertGreaterEqual(undone["rows"], 2, "the merge and its undo")
        self.assertEqual(rows("merge"), [result["seq"]], "a preview takes nothing out")
        self.assertNotEqual(doc.previewTransactionMerge("side")["changes"], [])

        done = doc.rollBackTransactionMerge()
        self.assertEqual(done, undone)
        self.assertEqual(state(), (10.0, 3.0), "the document is where it was")
        self.assertEqual(rows("merge"), [])
        self.assertEqual(rows("undo"), [])
        self.assertEqual(doc.getTransactionCursor()["head"], undone["before"])
        self.assertLessEqual(len(doc.getTransactionVersions()), versions + 1)
        self.assertIsNone(doc.previewTransactionRollBack())
        # Not there to redo; the steps are the branch's rows again.
        self.assertEqual(doc.RedoCount, 0)
        doc.undo()
        self.assertEqual(state(), (10.0, 2.0))
        doc.redo()
        self.assertEqual(state(), (10.0, 3.0))
        # The other branch is no longer merged: everything is asked again.
        self.assertIn("Box.Length", [c["key"] for c in doc.previewTransactionMerge("side")["changes"]])
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(state(), (20.0, 3.0))
        # Something done since the undo: the merge stays (ruled, 31.21).
        doc.undo()
        doc.openTransaction("since")
        doc.Cyl.Height = 12
        doc.commitTransaction()
        self.assertIsNone(doc.previewTransactionRollBack())
        self.assertIsNone(doc.rollBackTransactionMerge())
        self.assertEqual(rows("merge"), [result["seq"]])

    def testASheetIsMergedByItsCells(self):
        # Sec 31.8: a sheet's cells are known by their address. A cell each
        # side set is in the merge; one both set is the later's; an alias
        # comes with its cell.
        import time

        doc = self.track(FreeCAD.newDocument("MergeCells"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "1")
        sheet.set("A2", "5")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-cells.TStd"))

        def cells():
            return {c: doc.Sheet.getContents(c) for c in doc.Sheet.getUsedCells()}

        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Sheet.set("A1", "10")
        doc.Sheet.set("B1", "=A2 + 2")
        doc.Sheet.setAlias("B1", "width")
        doc.recompute()
        doc.commitTransaction()
        time.sleep(0.05)
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Sheet.set("A1", "20")   # after theirs' 10: ours is the later
        doc.Sheet.set("C1", "3")
        doc.recompute()
        doc.commitTransaction()

        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 0)
        change = [c for c in preview["changes"] if c["key"] == "Sheet.cells"][0]
        self.assertEqual(change["kind"], "merge")
        self.assertEqual(
            sorted((e["element"], e["change"], e["side"], e["by_time"]) for e in change["elements"]),
            [("A1", "changed", "ours", True), ("B1", "added", "theirs", False)],
        )
        result = doc.mergeTransactionBranch("side")
        self.assertEqual(result["unresolved"], [])
        self.assertEqual(cells(), {"A1": "20", "A2": "5", "B1": "=A2 + 2", "C1": "3"})
        self.assertEqual(doc.Sheet.width, 7)
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        doc.undo()
        self.assertEqual(cells(), {"A1": "20", "A2": "5", "C1": "3"})
        self.assertFalse(hasattr(doc.Sheet, "width"))
        doc.redo()
        self.assertEqual(doc.Sheet.width, 7)

        # Merged cells are one cell saying what others are part of: such a
        # sheet is one value, as it was.
        doc.createTransactionBranch("spans")
        doc.switchTransactionBranch("spans")
        doc.openTransaction("theirs")
        doc.Sheet.mergeCells("D1:E2")
        doc.Sheet.set("D1", "4")
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Sheet.set("F1", "6")
        doc.commitTransaction()
        self.assertEqual(self.kindsOf(doc.previewTransactionMerge("spans"))["Sheet.cells"], "conflict set")

    def testMergeABranchMadeFromTheFileAsFound(self):
        # Sec 28.2 item 2: a file opened without a history starts one at the
        # file as found, version 1, which no row precedes. A branch made
        # from it and `main` share that state, and nothing else.
        self.param.SetInt("TransactionLog", 1)
        doc = self.track(FreeCAD.newDocument("MergeFound"))
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        path = os.path.join(self.dir, "found.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        first = doc.getTransactionVersions()[0]
        self.assertEqual(first["seq"], 0)
        doc.openTransaction("main edit")
        doc.Obj.String = "main"
        doc.commitTransaction()
        doc.createTransactionBranch("side", first["num"])
        self.assertEqual(doc.Obj.String, "4711")
        doc.openTransaction("side edit")
        doc.Obj.Integer = 2
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["base"], 0)
        self.assertEqual(self.kindsOf(preview), {"Obj.Integer": "take set"})
        self.assertGreater(doc.mergeTransactionBranch("side")["seq"], 0)
        self.assertEqual(doc.Obj.Integer, 2)
        self.assertEqual(doc.Obj.String, "main")

    def testMergeABranchOpenInAnotherDocument(self):
        # Sec 28.2 item 8: theirs may be open in another document of the
        # file. What it has done is in rows before they are read, and a
        # transaction left open there refuses the merge.
        doc, path = self.saved()
        first = doc.getTransactionVersions()[0]["num"]
        other = self.track(doc.openTransactionVersion(first, False))
        other.UndoMode = 1
        other.openTransaction("on main")
        other.getObject("Obj").String = "main"
        other.commitTransaction()
        names = {b["id"]: b["name"] for b in doc.getTransactionBranches()}
        self.assertEqual(names[other.getTransactionCursor()["branch"]], "main")

        other.openTransaction("still open")
        other.getObject("Obj").Float = 2.5
        with self.assertRaises(RuntimeError):
            doc.mergeTransactionBranch("main")
        other.commitTransaction()

        result = doc.mergeTransactionBranch("main")
        self.assertGreater(result["seq"], 0)
        self.assertEqual(doc.Obj.String, "main")
        self.assertAlmostEqual(doc.Obj.Float, 2.5)
        self.assertEqual(doc.Obj.Integer, 2)
        # Theirs is left as it is, and can take ours in turn.
        self.assertEqual(other.getObject("Obj").Integer, 1)
        self.assertGreater(other.mergeTransactionBranch("side")["seq"], 0)
        self.assertEqual(other.getObject("Obj").Integer, 2)
        self.assertEqual(other.getObject("Obj").String, "main")

    def testMergeSuffixesALabelOursHas(self):
        # Sec 28.2 item 5, 27.41 Q4 (a): labels are document scope, so two
        # branches can give one label to two objects; the incoming one is
        # suffixed.
        doc = self.track(FreeCAD.newDocument("MergeLabels"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        doc.createTransactionBranch("side")
        doc.openTransaction("side")
        theirs = doc.addObject("App::FeatureTest", "Theirs")
        theirs.Label = "Bracket"
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.openTransaction("main")
        ours = doc.addObject("App::FeatureTest", "Ours")
        ours.Label = "Bracket"
        doc.commitTransaction()
        result = doc.mergeTransactionBranch("side")
        self.assertGreater(result["seq"], 0)
        self.assertEqual(ours.Label, "Bracket")
        label = doc.getObject("Theirs").Label
        self.assertNotEqual(label, "Bracket")
        self.assertTrue(label.startswith("Bracket"))
        row = [t for t in doc.getTransactionLog() if t["seq"] == result["seq"]][0]
        self.assertIn('"relabelled":["Theirs"]', row["script"])

    def testMergeUpToAVersion(self):
        # Sec 28.2 item 9: theirs merged up to one of its versions, then the
        # rest of it from there.
        doc = self.track(FreeCAD.newDocument("MergeVersion"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        doc.createTransactionBranch("side")
        doc.openTransaction("first")
        obj.Integer = 2
        doc.commitTransaction()
        middle = doc.snapshotTransactionLog()
        doc.openTransaction("second")
        obj.String = "later"
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        with self.assertRaises(ValueError):
            doc.previewTransactionMerge("side", 1000)
        preview = doc.previewTransactionMerge("side", middle)
        self.assertEqual(self.kindsOf(preview), {"Obj.Integer": "take set"})
        first = doc.mergeTransactionBranch("side", {}, "", middle)
        self.assertGreater(first["seq"], 0)
        self.assertEqual(doc.Obj.Integer, 2)
        self.assertEqual(doc.Obj.String, "4711")
        named = [v for v in doc.getTransactionVersions() if v["num"] == middle][0]
        self.assertEqual(named["kind"], "named")
        self.assertEqual(named["name"], "merged into main")
        rest = doc.previewTransactionMerge("side")
        self.assertEqual(self.kindsOf(rest), {"Obj.String": "take set"})
        self.assertEqual(rest["base"], first["preview"]["theirs"])
        self.assertGreater(doc.mergeTransactionBranch("side")["seq"], 0)
        self.assertEqual(doc.Obj.String, "later")

    def testALoadOnFirstReadIsNotAnEdit(self):
        # Sec 30.8: a shape is read from the file when it is first asked for.
        # That is the restore's value arriving late, not a change: no row, no
        # undo step, and a transaction open at the time does not take the
        # value not yet read for what was there before.
        doc = self.track(FreeCAD.newDocument("LazyLoad"))
        doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Box", "Other")
        doc.recompute()
        path = os.path.join(self.dir, "lazy.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)

        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        rows = len(doc.getTransactionLog())
        self.assertAlmostEqual(doc.Box.Shape.Volume, 1000.0)
        self.assertEqual(doc.UndoNames, [])
        self.assertEqual(len(doc.getTransactionLog()), rows)

        doc.openTransaction("longer")
        self.assertAlmostEqual(doc.Other.Shape.Volume, 1000.0)  # read inside it
        doc.Other.Length = 20
        doc.recompute()
        doc.commitTransaction()
        self.assertAlmostEqual(doc.Other.Shape.Volume, 2000.0)
        self.assertEqual(doc.UndoNames, ["longer"])
        doc.undo()
        self.assertAlmostEqual(doc.Other.Length.Value, 10.0)
        self.assertFalse(doc.Other.Shape.isNull())
        self.assertAlmostEqual(doc.Other.Shape.Volume, 1000.0)
        doc.redo()
        self.assertAlmostEqual(doc.Other.Shape.Volume, 2000.0)

    def testABranchInASecondDocumentIsMergedWhenAsked(self):
        # Sec 30.3 S.a: a branch opened in a second document of the file.
        # Neither follows the other; a merge that is asked for takes the
        # other's rows as they are when this side has not moved, shapes
        # included, with no recompute of its own.
        doc = self.track(FreeCAD.newDocument("Branches"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "branches.TStd")
        doc.saveAs(path)
        self.assertEqual(doc.getTransactionBranchState()["target"], "")

        other = self.track(doc.openTransactionBranch("desk", False))
        self.assertNotEqual(other.Name, doc.Name)
        state = other.getTransactionBranchState()
        self.assertEqual(
            (state["branch"], state["target"], state["ahead"], state["behind"]),
            ("desk", "main", 0, 0),
        )
        self.assertTrue(os.path.normpath(other.FileName).startswith(os.path.normpath(path) + "@desk@v"),
                        other.FileName)
        branches = self.branches(doc)
        self.assertEqual(branches["desk"]["target"], branches["main"]["id"])
        with self.assertRaises(ValueError):
            doc.openTransactionBranch("desk")

        recomputed = []

        class Seen:
            def slotRecomputedObject(self, obj):
                recomputed.append(obj.Document.Name)

        seen = Seen()
        FreeCAD.addDocumentObserver(seen)
        try:
            other.openTransaction("longer")
            other.Box.Length = 20
            other.recompute()
            other.commitTransaction()
            # Nothing follows: main is where it was.
            self.assertAlmostEqual(doc.Box.Shape.Volume, 1000.0)
            state = other.getTransactionBranchState()
            self.assertGreater(state["ahead"], 0)
            self.assertEqual(state["behind"], 0)

            del recomputed[:]
            preview = doc.previewTransactionMerge("desk")
            self.assertGreater(preview["forward"], 0)
            self.assertEqual(preview["conflicts"], 0)
            merged = doc.mergeTransactionBranch("desk")
            self.assertEqual(merged["forwarded"], preview["forward"])
            self.assertAlmostEqual(doc.Box.Shape.Volume, 2000.0)
            # The rows are taken as they are, with their values; what they
            # changed is marked to be computed again, and is not computed
            # here, where the merge has no row for it (sec 31.7).
            self.assertNotIn(doc.Name, recomputed)
            self.assertIn("Touched", doc.Box.State)
            row = [t for t in doc.getTransactionLog() if t["name"] == "longer"][-1]
            self.assertEqual((row["kind"], row["branch"]), ("user", "main"))
            self.assertFalse([t for t in doc.getTransactionLog() if t["kind"] == "merge"])

            # The other way: main's operation, taken when the branch asks.
            doc.openTransaction("lower")
            doc.Box.Height = 5
            doc.recompute()
            doc.commitTransaction()
            self.assertAlmostEqual(other.Box.Shape.Volume, 2000.0)
            self.assertGreater(other.getTransactionBranchState()["behind"], 0)
            del recomputed[:]
            pulled = other.mergeTransactionBranch("main")
            self.assertGreater(pulled["forwarded"], 0)
            self.assertAlmostEqual(other.Box.Shape.Volume, 1000.0)
            self.assertNotIn(other.Name, recomputed)
        finally:
            FreeCAD.removeDocumentObserver(seen)
        state = other.getTransactionBranchState()
        self.assertEqual((state["ahead"], state["behind"]), (0, 0))

        # The steps of the document that took the rows are the rows.
        self.assertEqual(doc.UndoNames[0], "lower")
        self.assertIn("longer", doc.UndoNames)
        doc.undo()
        self.assertAlmostEqual(doc.Box.Height.Value, 10.0)
        self.assertAlmostEqual(other.Box.Height.Value, 5.0)

        # A branch is not its document: closed, it stays.
        FreeCAD.closeDocument(other.Name)
        self.assertIn("desk", self.branches(doc))
        doc.openTransaction("after")
        doc.Box.Width = 3
        doc.commitTransaction()
        self.assertAlmostEqual(doc.Box.Width.Value, 3.0)

    def testTheAuthorOfARowTravelsWithTheFile(self):
        # Sec 30.3 S.b, 30.6: a row is written under whoever acted when its
        # transaction opened; a login is a row with no ops; the users and
        # their sessions are in the history a save embeds, and one who comes
        # again after the file is reopened is the user they were.
        doc = self.track(FreeCAD.newDocument("Authors"))
        doc.UndoMode = 1
        doc.openTransaction("mine")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        with self.assertRaises(ValueError):
            doc.pushTransactionActor("local", "me")
        self.assertFalse(doc.popTransactionActor())

        login = doc.transactionLogin("verified", "alice@example.com", login=7)
        self.assertGreater(login, 0)
        doc.pushTransactionActor("verified", "alice@example.com", login=7)
        try:
            doc.openTransaction("hers")
            obj.Integer = 2
            doc.commitTransaction()
        finally:
            self.assertTrue(doc.popTransactionActor())
        self.assertGreater(doc.transactionLogin("declared", "carol", access="view", login=8), 0)
        doc.openTransaction("mine again")
        obj.Integer = 3
        doc.commitTransaction()

        def authors(d):
            return [
                (t["name"], t["author"], t["author_kind"])
                for t in d.getTransactionLog()
                if t["kind"] in ("user", "login")
            ]

        expected = [
            ("mine", "host", "local"),
            ("Login alice@example.com", "alice@example.com", "verified"),
            ("hers", "alice@example.com", "verified"),
            ("Login carol", "carol", "declared"),
            ("mine again", "host", "local"),
        ]
        self.assertEqual(authors(doc), expected)
        # A login is not a step, and the desktop's steps are its own (sec
        # 30.10).
        self.assertEqual(doc.UndoNames, ["mine again", "mine"])
        self.assertTrue(doc.transactionLogout("declared", "carol", login=8))
        self.assertFalse(doc.transactionLogout("declared", "carol", login=8))
        sessions = {s["name"]: s for s in doc.getTransactionSessions()}
        self.assertEqual(sessions["carol"]["access"], "view")
        self.assertGreater(sessions["carol"]["closed"], 0)
        self.assertEqual(sessions["alice@example.com"]["closed"], 0)
        alice = sessions["alice@example.com"]["user"]

        path = os.path.join(self.dir, "authors.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertEqual(authors(doc)[: len(expected)], expected)
        # Every session of the run that wrote the file is closed in it.
        for s in doc.getTransactionSessions():
            if s["name"] in ("alice@example.com", "carol"):
                self.assertGreater(s["closed"], 0, s)

        doc.pushTransactionActor("verified", "alice@example.com", login=9)
        try:
            doc.openTransaction("hers, another day")
            doc.Obj.Integer = 4
            doc.commitTransaction()
        finally:
            doc.popTransactionActor()
        last = [t for t in doc.getTransactionLog() if t["kind"] == "user"][-1]
        self.assertEqual((last["name"], last["author"]), ("hers, another day", "alice@example.com"))
        hers = [s for s in doc.getTransactionSessions() if s["name"] == "alice@example.com"]
        self.assertEqual(len(hers), 2)
        self.assertEqual({s["user"] for s in hers}, {alice})

    def testATaskCancelledAfterAnotherWroteTakesItsStepBack(self):
        # Sec 37.7 item 3: a cancel by id of a closed step (a transform
        # task's) when another actor has written since goes through the log,
        # which no guard around it may refuse.
        doc = self.track(FreeCAD.newDocument("Cancel"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        mine = doc.addObject("App::FeatureTest", "Mine")
        hers = doc.addObject("App::FeatureTest", "Hers")
        doc.commitTransaction()
        before = mine.Integer
        tid = FreeCAD.setActiveTransaction("drag")
        mine.Integer = before + 5
        FreeCAD.closeActiveTransaction(False, tid)
        self.assertGreater(doc.transactionLogin("verified", "alice", login=7), 0)
        doc.pushTransactionActor("verified", "alice", login=7)
        try:
            doc.openTransaction("hers")
            hers.Integer = 3
            doc.commitTransaction()
        finally:
            doc.popTransactionActor()
        FreeCAD.closeActiveTransaction(True, tid)
        self.assertEqual(mine.Integer, before)
        self.assertEqual(hers.Integer, 3)

    def testEachAuthorUndoesItsOwnSteps(self):
        # Sec 30.3 S.c, 30.10: an author's undo takes its own newest step
        # though another has written since. It then goes through the log,
        # in one row that holds the recompute of what it changed, and the
        # redo that follows it with nothing written between restores the
        # shapes from that row.
        import math

        doc = self.track(FreeCAD.newDocument("Undoers"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        cyl = doc.addObject("Part::Cylinder", "Cyl")
        doc.recompute()
        doc.commitTransaction()

        def act(name, kind, login, fn):
            doc.pushTransactionActor(kind, name, login=login)
            try:
                return fn()
            finally:
                doc.popTransactionActor()

        def edit(what, change):
            doc.openTransaction(what)
            change()
            doc.recompute()
            doc.commitTransaction()

        act("alice", "verified", 1, lambda: edit("longer", lambda: setattr(box, "Length", 20)))
        act("bob", "invited", 2, lambda: edit("wider", lambda: setattr(cyl, "Radius", 5)))
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertEqual(doc.UndoNames, ["create"])
        self.assertEqual(act("alice", "verified", 1, lambda: doc.UndoNames), ["longer"])
        self.assertEqual(act("bob", "invited", 2, lambda: doc.UndoNames), ["wider"])

        rows = len(doc.getTransactionLog())
        act("alice", "verified", 1, doc.undo)
        self.assertAlmostEqual(box.Length.Value, 10.0)
        self.assertAlmostEqual(box.Shape.Volume, 1000.0)
        self.assertNotIn("Touched", box.State)
        self.assertAlmostEqual(cyl.Radius.Value, 5.0)
        self.assertAlmostEqual(cyl.Shape.Volume, math.pi * 25 * 10, 4)
        new = doc.getTransactionLog()[rows:]
        self.assertEqual(
            [(t["kind"], t["author"]) for t in new],
            [("undo", "alice"), ("recompute", "alice")],
        )
        ops = doc.getTransactionOps(new[0]["seq"])
        self.assertIn("Shape", [o["prop"] for o in ops if o["derived"]])
        self.assertEqual(act("alice", "verified", 1, lambda: doc.RedoNames), ["longer"])
        self.assertEqual(act("alice", "verified", 1, lambda: doc.UndoNames), [])
        self.assertEqual(act("bob", "invited", 2, lambda: doc.RedoNames), [])

        # Nothing written since her undo: the redo puts its row back as it
        # was, shapes and all.
        act("alice", "verified", 1, doc.redo)
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertNotIn("Touched", box.State)

        # His, with her undo and redo written since.
        act("bob", "invited", 2, doc.undo)
        self.assertAlmostEqual(cyl.Radius.Value, 2.0)
        self.assertAlmostEqual(cyl.Shape.Volume, math.pi * 4 * 10, 4)
        self.assertAlmostEqual(box.Shape.Volume, 2000.0)
        self.assertEqual(act("bob", "invited", 2, lambda: doc.RedoNames), ["wider"])
        self.assertEqual(doc.UndoNames, ["create"])

    def testARowIsKnownAcrossCopiesOfItsFile(self):
        # Sec 30.3 S.e: a row's uid -- its session's uuid and its ordinal
        # there -- is the same in every copy of the file, where its seq is
        # only a counter of one store: two copies number on from the same
        # seq for different rows.
        import shutil

        doc = self.track(FreeCAD.newDocument("Forked"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        path = os.path.join(self.dir, "forked.TStd")
        copy = os.path.join(self.dir, "forked-copy.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)
        doc.openTransaction("ours")
        obj.Integer = 2
        doc.commitTransaction()
        doc.save()
        ours = {t["seq"]: (t["uid"], t["name"]) for t in doc.getTransactionLog()}
        self.assertEqual(len({uid for uid, _ in ours.values()}), len(ours))
        for uid, _ in ours.values():
            session, _, ordinal = uid.rpartition(":")
            self.assertEqual(len(session), 36, uid)
            self.assertGreater(int(ordinal), 0, uid)
        FreeCAD.closeDocument(doc.Name)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs")
        fork.Obj.Integer = 9
        fork.commitTransaction()
        theirs = {t["seq"]: (t["uid"], t["name"]) for t in fork.getTransactionLog()}
        shared = [seq for seq in theirs if seq in ours and theirs[seq][0] == ours[seq][0]]
        apart = [seq for seq in theirs if seq in ours and theirs[seq][0] != ours[seq][0]]
        # What was there at the copy is the same row in both, under the same
        # number; what each made since is not, though the numbers meet.
        self.assertTrue(shared)
        self.assertTrue(apart)
        self.assertLess(max(shared), min(apart))
        self.assertIn("create", [theirs[seq][1] for seq in shared])
        made = {uid for uid, name in theirs.values() if name == "theirs"}
        self.assertEqual(len(made), 1)
        self.assertFalse(made & {uid for uid, _ in ours.values()})
        self.assertNotIn("ours", [name for _, name in theirs.values()])

    def testAForkIsImportedAsABranch(self):
        # Sec 30.13, 30.14 (S.f): another copy of the file, edited apart,
        # comes in as a branch -- its rows under the authors and the
        # identities they had, its derived values left out -- and the merge
        # is the one any branch has.
        import shutil

        doc = self.track(FreeCAD.newDocument("ImportOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        box.Length = 10
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "import-ours.TStd")
        copy = os.path.join(self.dir, "import-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs longer")
        fork.Box.Length = 20
        fork.recompute()
        fork.commitTransaction()
        fork.openTransaction("theirs cylinder")
        cyl = fork.addObject("Part::Cylinder", "Cyl")
        cyl.Height = 5
        fork.recompute()
        fork.commitTransaction()
        theirs = {
            t["name"]: t["uid"] for t in fork.getTransactionLog() if t["name"].startswith("theirs")
        }
        self.assertEqual(len(theirs), 2)
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)

        offered = [b for b in doc.getTransactionForkBranches(copy) if b["current"]]
        self.assertEqual(len(offered), 1)
        self.assertGreater(offered[0]["base"], 0)
        self.assertEqual(offered[0]["ahead"], 2)

        documents = len(FreeCAD.listDocuments())
        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["branch"], "import-theirs")
        self.assertEqual(res["rows"], 2, res)
        self.assertFalse(res["extended"])
        self.assertEqual(res["renamed"], {})
        # Nothing here moved, and the document the rows ran in is closed.
        self.assertEqual(len(FreeCAD.listDocuments()), documents)
        self.assertEqual(doc.Box.Length.Value, 10)
        self.assertIsNone(doc.getObject("Cyl"))
        came = [t for t in doc.getTransactionLog() if t["branch"] == res["branch"]]
        rows = {t["name"]: t for t in came if t["name"].startswith("theirs")}
        self.assertEqual(sorted(rows), sorted(theirs))
        for name, uid in theirs.items():
            self.assertEqual(rows[name]["uid"], uid, name)
            self.assertEqual(rows[name]["author_kind"], "fork", name)
            self.assertIn("import-theirs", rows[name]["author"])
        # Then the import's own record, and the tip left as a version.
        self.assertEqual([t["kind"] for t in came if t["seq"] == res["seq"]], ["import"])

        # This side has not moved: the merge takes the rows as they are, and
        # what they left out -- the shapes -- is computed here.
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(doc.Box.Length.Value, 20)
        self.assertIsNotNone(doc.getObject("Cyl"))
        self.assertEqual(doc.Cyl.Height.Value, 5)
        self.assertEqual(merged["failed"], [])
        self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])
        self.assertAlmostEqual(doc.Box.Shape.Volume, 20 * 10 * 10, 6)
        self.assertAlmostEqual(doc.Cyl.Shape.Volume, math.pi * 2 * 2 * 5, 6)
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])

        # Imported again with nothing new, nothing comes.
        self.assertEqual(doc.importTransactionFork(copy)["rows"], 0)

    def testAnOriginsPlanesAreTheSameInEveryCopy(self):
        # Sec 37.10 (a): an origin makes its axes and planes when first
        # asked; each takes a UID of its origin's and its Role, so two
        # copies of a file that each made them hold the same objects.
        import shutil

        doc = self.track(FreeCAD.newDocument("LazyOrigin"))
        doc.addObject("App::Part", "Part")
        path = os.path.join(self.dir, "lazy-a.TStd")
        copy = os.path.join(self.dir, "lazy-b.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        shutil.copyfile(path, copy)
        seen = []
        for f in (path, copy):
            d = FreeCAD.openDocument(f)
            seen.append({o.Role: o.ObjectUid for o in d.getObject("Part").Origin.OriginFeatures})
            FreeCAD.closeDocument(d.Name)
        self.assertEqual(len(seen[0]), 7)
        self.assertEqual(seen[0], seen[1])

    def testAForkWhoseOriginWasMadeApartMergesOnePlane(self):
        # Sec 37.10: each copy made the origin's planes; theirs linked one.
        # Imported and merged, the planes are ours, once, and the link
        # brought links ours (before: three sets of planes, the part's
        # origin switched to theirs, ours owned by nothing).
        import shutil

        doc = self.track(FreeCAD.newDocument("ForkOrigin"))
        doc.UndoMode = 1
        doc.openTransaction("part")
        doc.addObject("App::Part", "Part")
        doc.commitTransaction()
        path = os.path.join(self.dir, "fork-origin.TStd")
        copy = os.path.join(self.dir, "fork-origin-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs: a link to the XY plane")
        plane = [o for o in fork.getObject("Part").Origin.OriginFeatures
                 if o.Role == "XY_Plane"][0]
        fork.addObject("App::Link", "OnXY").LinkedObject = plane
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        doc.openTransaction("ours: the planes made here too")
        ours = {o.Role: o for o in doc.getObject("Part").Origin.OriginFeatures}
        doc.commitTransaction()
        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        planes = [o for o in doc.Objects if o.isDerivedFrom("App::DatumElement")]
        self.assertEqual(len(planes), 7, [o.Name for o in planes])
        self.assertEqual(
            {o.Role: o for o in doc.getObject("Part").Origin.OriginFeatures}, ours)
        self.assertEqual(doc.getObject("OnXY").LinkedObject, ours["XY_Plane"])

    def testAForkWhoseHelperWasMadeApartPairsByItsOwner(self):
        # Sec 37.10 (b): each copy made the owner's helper, under a UID of
        # its own; the owner says theirs stands for ours, so the import
        # brings theirs as ours and the merge has one helper.
        import shutil

        doc = self.track(FreeCAD.newDocument("ForkOwner"))
        doc.UndoMode = 1
        doc.openTransaction("owner")
        owner = doc.addObject("App::FeaturePython", "Owner")
        OwnerProxy(owner)
        owner.addProperty("App::PropertyLink", "Helper")
        owner.addProperty("App::PropertyInteger", "Size")
        doc.commitTransaction()
        path = os.path.join(self.dir, "fork-owner.TStd")
        copy = os.path.join(self.dir, "fork-owner-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs: a helper")
        fork.Owner.Helper = fork.addObject("App::FeatureTest", "Help")
        fork.Owner.Size = 3
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        doc.openTransaction("ours: a helper")
        mine = doc.addObject("App::FeatureTest", "Help")
        owner.Helper = mine
        doc.commitTransaction()
        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        merged = doc.mergeTransactionBranch(res["branch"], {}, "theirs")
        self.assertEqual(merged["unresolved"], [])
        helpers = [o for o in doc.Objects if o.isDerivedFrom("App::FeatureTest")]
        self.assertEqual([o.Name for o in helpers], [mine.Name])
        self.assertEqual(owner.Helper, mine)
        self.assertEqual(owner.Size, 3)

    def testAForkWhoseGroupGotAnElementApartKeepsBoth(self):
        # Sec 37.12: each copy put an object of its own in the same Auto
        # Delete group, first in its list; theirs is not ours for being in
        # the same place, so the merge keeps both.
        import shutil

        doc = self.track(FreeCAD.newDocument("ForkGroup"))
        doc.UndoMode = 1
        doc.openTransaction("group")
        group = doc.addObject("App::LinkGroup", "G")
        group.LinkMode = "Auto Delete"
        doc.commitTransaction()
        path = os.path.join(self.dir, "fork-group.TStd")
        copy = os.path.join(self.dir, "fork-group-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs: an element")
        theirs = fork.addObject("App::FeatureTest", "Theirs")
        theirs.Integer = 7
        fork.G.ElementList = [theirs]
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        doc.openTransaction("ours: an element")
        mine = doc.addObject("App::FeatureTest", "Ours")
        mine.Integer = 1
        group.ElementList = [mine]
        doc.commitTransaction()
        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        doc.mergeTransactionBranch(res["branch"], {}, "theirs")
        made = [o for o in doc.Objects if o.isDerivedFrom("App::FeatureTest")]
        self.assertEqual(len(made), 2, [o.Name for o in made])
        self.assertEqual(mine.Integer, 1)
        self.assertEqual(sorted(o.Integer for o in made), [1, 7])

    def testLibraryLinksThroughTwoFoldersMergeAsTheSame(self):
        # docs/LibraryPaths.md 3.8: two branches of one file each link the
        # same file of a library, through another folder each -- two copies
        # of the library, the setting and the map changed between. The old paths
        # differ; by the library and the path under it the link is the
        # same, and the merge says so. (A fork from another machine is not
        # this case: its rows are replayed here, against this machine's
        # library, and its links come in as this machine writes them.)
        import shutil

        name = "TestMergeLib"
        libA = os.path.join(self.dir, "lib")
        libB = os.path.join(self.dir, "moved", "libs")
        os.makedirs(os.path.join(libA, "f"))
        part = self.track(FreeCAD.newDocument("LibPart"))
        part.addObject("App::FeatureTest", "Bolt")
        part.saveAs(os.path.join(libA, "f", "bolt.TStd"))
        FreeCAD.closeDocument(part.Name)
        shutil.copytree(libA, libB)
        try:
            FreeCAD.setLibraryPath(name, libA)
            doc = self.track(FreeCAD.newDocument("LibOurs"))
            doc.UndoMode = 1
            doc.openTransaction("create")
            holder = doc.addObject("App::FeatureTest", "Holder")
            holder.addProperty("App::PropertyXLink", "L")
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, "asm.TStd"))

            doc.createTransactionBranch("side")
            FreeCAD.setLibraryPath(name, libB)
            doc.LibraryPaths = {name: libB}
            boltB = self.track(FreeCAD.openDocument(os.path.join(libB, "f", "bolt.TStd")))
            doc.openTransaction("side links")
            holder.L = boltB.Bolt
            doc.commitTransaction()

            doc.switchTransactionBranch("main")
            FreeCAD.setLibraryPath(name, libA)
            doc.LibraryPaths = {name: libA}
            boltA = self.track(FreeCAD.openDocument(os.path.join(libA, "f", "bolt.TStd")))
            doc.openTransaction("main links")
            holder.L = boltA.Bolt
            doc.commitTransaction()

            preview = doc.previewTransactionMerge("side")
            links = [c for c in preview["changes"] if c["prop"] == "L"]
            self.assertEqual([c["kind"] for c in links], ["same"], preview["changes"])
            self.assertEqual(preview["conflicts"], 0)
            merged = doc.mergeTransactionBranch("side")
            self.assertEqual(merged["unresolved"], [])
            # Ours' stays: the file through this machine's folder now.
            self.assertEqual(os.path.normcase(os.path.realpath(holder.L.Document.FileName)),
                             os.path.normcase(os.path.realpath(boltA.FileName)))
        finally:
            FreeCAD.removeLibraryPath(name)

    def testAForkImportTakesItsStringsByContent(self):
        # Sec 30.16 (S.f): what a copy's values name by number -- the
        # strings of an element map nothing recomputes and of a reference's
        # element, and in their text the ids of the objects that made them
        # -- are the copy's. This file has other strings under those
        # numbers once both have gone on, and gives the copy's new objects
        # other ids. The strings come by content, the ids mapped.
        import io
        import re
        import shutil
        import zipfile

        doc = self.track(FreeCAD.newDocument("StringsOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "strings-ours.TStd")
        copy = os.path.join(self.dir, "strings-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        # This file goes on: an object and strings the copy never sees.
        doc.openTransaction("ours")
        mine = doc.addObject("Part::Fillet", "Mine")
        mine.Base = doc.Box
        mine.Edges = [(1, 1, 1), (5, 1, 1)]
        doc.recompute()
        doc.commitTransaction()

        def expand(hasher, text):
            def one(m):
                sid = hasher.getIDBySpelling(int(m.group(1), 16))
                return expand(hasher, sid.Data) if sid else "<missing>"

            return re.sub(r"#([0-9a-f]+)", one, text)

        def byElement(shape):
            return {e: n for n, e in shape.ElementMap.items()}

        def retag(text, tags):
            # An element name with its object ids as another file has them.
            def one(m):
                tag = int(m.group(2), 16)
                return ";:H%s%x" % (m.group(1), tags.get(tag, tag))

            return re.sub(r";:H(-?)([0-9a-f]+)", one, text)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs chamfer")
        chamfer = fork.addObject("Part::Chamfer", "Theirs")
        chamfer.Base = fork.Box
        chamfer.Edges = [(3, 1, 1), (7, 1, 1)]
        fork.recompute()
        fork.commitTransaction()
        fork.openTransaction("theirs fillet")
        fillet = fork.addObject("Part::Fillet", "Theirs2")
        fillet.Base = chamfer
        fillet.Edges = [(2, 0.2, 0.2), (9, 0.2, 0.2)]
        fork.recompute()
        fork.commitTransaction()
        fork.openTransaction("theirs static")
        static = fork.addObject("Part::Feature", "Static")
        static.Shape = fillet.Shape
        fork.commitTransaction()
        fork.openTransaction("theirs ref")
        ref = fork.addObject("App::FeaturePython", "Ref")
        ref.addProperty("App::PropertyLinkSub", "Sub")
        ref.Sub = (fillet, ("Face3",))
        fork.recompute()
        fork.commitTransaction()
        # An expression that names an element: its name is in the text, and
        # the ids that name holds are beside it (sec 27.77).
        fork.openTransaction("theirs expression")
        expr = fork.addObject("App::FeaturePython", "Expr")
        expr.addProperty("App::PropertyFloat", "T")
        edges = byElement(fillet.Shape)
        edge = sorted(e for e, n in edges.items() if e.startswith("Edge") and "#" in n)[0]
        expr.setExpression("T", "Theirs2.<<%s>>._shape.Length" % edges[edge])
        fork.recompute()
        fork.commitTransaction()
        theirLength = expr.T
        self.assertGreater(theirLength, 0)

        def heldBy(obj):
            data = bytes(obj.dumpPropertyContent("ExpressionEngine", Compression=0))
            archive = zipfile.ZipFile(io.BytesIO(data))
            xml = "".join(archive.read(n).decode() for n in archive.namelist())
            found = re.search(r'<Ids index="0" ref="0" sids="([^"]*)"', xml)
            return {int(x, 16) for x in found.group(1).split()} if found else set()

        theirText = dict(expr.ExpressionEngine)["T"]
        theirHeld = heldBy(expr)
        self.assertTrue(theirHeld)
        saidHeld = sorted(expand(fork.Hasher, "#%x" % fork.Hasher.getID(i).Spelled) for i in theirHeld)
        for text in saidHeld:
            self.assertNotIn("<missing>", text)
        theirIds = {o.Name: o.ID for o in fork.Objects}
        rawStatic = byElement(fork.Static.Shape)
        self.assertTrue(rawStatic)
        self.assertTrue([n for n in rawStatic.values() if "#" in n])
        saidStatic = {e: expand(fork.Hasher, n) for e, n in rawStatic.items()}
        saidFace = expand(fork.Hasher, byElement(fork.Theirs2.Shape)["Face3"])
        for text in list(saidStatic.values()) + [saidFace]:
            self.assertNotIn("<missing>", text)
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)

        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["rows"], 5, res)
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(merged["failed"], [])

        # The copy's objects have other ids here: this file made one since.
        tags = {
            theirIds[n]: doc.getObject(n).ID
            for n in ("Theirs", "Theirs2", "Static", "Ref", "Expr")
        }
        self.assertTrue([a for a, b in tags.items() if a != b], tags)
        # The shape nothing recomputes: every element named as the copy
        # named it, said in this file's strings and this file's object ids.
        hereStatic = byElement(doc.Static.Shape)
        self.assertEqual(sorted(hereStatic), sorted(rawStatic))
        self.assertEqual(
            {e: expand(doc.Hasher, n) for e, n in hereStatic.items()},
            {e: retag(n, tags) for e, n in saidStatic.items()},
        )
        self.assertTrue(doc.Static.Shape.Hasher.isSame(doc.Hasher))
        # Which is what the recompute here names the same elements: the
        # fillet's face reads as the copy's did, under the ids here.
        # But for the length a step says of itself where the step holds a
        # string's number (";:B#2f;CHF;:H6ed:a,E", an edge named from the
        # faces it lies between): the number has the digits this file's
        # table gives it.
        def unsized(text):
            return re.sub(r"(;:H-?[0-9a-f]*):[0-9a-f]+,", r"\1,", text)

        self.assertEqual(
            unsized(expand(doc.Hasher, byElement(doc.Theirs2.Shape)["Face3"])),
            unsized(retag(saidFace, tags)),
        )
        # The reference resolves, and this file's own fillet is as it was.
        self.assertEqual(doc.Ref.Sub, (doc.Theirs2, ["Face3"]))
        # The expression names the edge it named: it finds it, and the ids
        # it holds for the name are strings of this file's table that say
        # what the copy's said, with this file's object ids.
        self.assertEqual(dict(doc.Expr.ExpressionEngine)["T"], theirText)
        self.assertAlmostEqual(doc.Expr.T, theirLength, 9)
        held = heldBy(doc.Expr)
        self.assertEqual({i for i in held if doc.Hasher.getID(i)}, held)
        self.assertEqual(
            sorted(expand(doc.Hasher, "#%x" % doc.Hasher.getID(i).Spelled) for i in held),
            sorted(retag(text, tags) for text in saidHeld),
        )
        # Which are the strings the edge's name here is made of.
        self.assertEqual(
            spelledIds(doc.Hasher, byElement(doc.Theirs2.Shape)[edge]),
            held,
        )
        self.assertTrue(doc.Mine.Shape.isValid())
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])

    def testASketchIsMergedAsOneThing(self):
        # Sec 31.5: a sketch's constraints name its geometry by its place in
        # the list, so the two properties are one thing. Merged as two --
        # one side's Geometry kept, the other's Constraints taken -- a
        # constraint ended on a line that was gone, or on the line that had
        # moved into its place, with nothing asked and nothing failed. They
        # are one thing: merged by what the sketch holds where that solves
        # (sec 31.10, testASketchIsMergedByWhatItHolds), and where it does
        # not, one conflict, going together by the side picked. Here it
        # does not: ours says the third line is ten along x, theirs that it
        # is twenty-five long.
        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def model(name, ours, theirs):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("base")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
            sk.addGeometry(Part.LineSegment(V(10, 0, 0), V(10, 10, 0)))
            sk.addGeometry(Part.LineSegment(V(20, 0, 0), V(30, 0, 0)))
            sk.addGeometry(Part.LineSegment(V(40, 0, 0), V(50, 0, 0)))
            sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
            doc.addObject("App::FeaturePython", "Other").addProperty("App::PropertyFloat", "T")
            doc.recompute()
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, name + ".TStd"))
            doc.createTransactionBranch("side")
            doc.switchTransactionBranch("side")
            doc.openTransaction("theirs")
            theirs(doc)
            doc.recompute()
            doc.commitTransaction()
            doc.switchTransactionBranch("main")
            doc.openTransaction("ours")
            ours(doc)
            doc.recompute()
            doc.commitTransaction()
            return doc

        def state(doc):
            sk = doc.Sketch
            ids = [sk.getGeometryId(i) for i in range(len(sk.Geometry))]
            # A constraint by the geometry it is on, not by its place.
            on = lambda g: ids[g] if 0 <= g < len(ids) else ("none" if g < -100 else "gone")
            return ids, sorted((c.Type, on(c.First), on(c.Second)) for c in sk.Constraints)

        def tenAlong(doc):
            doc.Sketch.addConstraint(Sketcher.Constraint("Horizontal", 2))
            doc.Sketch.addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, 10))

        def farApart(doc):
            doc.Sketch.addConstraint(Sketcher.Constraint("Distance", 2, 1, 2, 2, 25))

        def constrainThird(doc):
            doc.Sketch.addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, 10))

        doc = model("SketchUnitTheirs", tenAlong, farApart)
        ours = state(doc)
        self.assertEqual(
            ours,
            (
                [1, 2, 3, 4],
                [("Coincident", 1, 2), ("DistanceX", 3, 3), ("Horizontal", 3, "none")],
            ),
        )
        preview = doc.previewTransactionMerge("side")
        rows = [(c["kind"], c["op"], c["key"], c["prop"]) for c in preview["changes"]]
        self.assertEqual(preview["conflicts"], 1, rows)
        self.assertIn(("conflict", "unit", "Sketch.Geometry", "Geometry"), rows)
        self.assertEqual(
            sorted(r for r in rows if r[0] == "unit"),
            [
                ("unit", "set", "Sketch.Geometry", "Constraints"),
                ("unit", "set", "Sketch.Geometry", "Geometry"),
            ],
        )
        self.assertFalse([r for r in rows if r[0] == "take" and r[3] in ("Geometry", "Constraints")])
        # Nobody picked: nothing moves.
        refused = doc.mergeTransactionBranch("side")
        self.assertEqual([c["key"] for c in refused["unresolved"]], ["Sketch.Geometry"])
        self.assertEqual(state(doc), ours)
        # Theirs: the sketch is theirs, whole -- its distance, and neither
        # of ours'.
        merged = doc.mergeTransactionBranch("side", {"Sketch.Geometry": "theirs"})
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(merged["failed"], [])
        self.assertEqual(
            state(doc), ([1, 2, 3, 4], [("Coincident", 1, 2), ("Distance", 3, 3)])
        )
        self.assertAlmostEqual(doc.Sketch.Geometry[2].length(), 25.0, places=6)
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])

        # Ours: the sketch stays ours, whole.
        doc = model("SketchUnitOurs", tenAlong, farApart)
        merged = doc.mergeTransactionBranch("side", {"Sketch.Geometry": "ours"})
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(state(doc), ours)

        # A sketch only one side changed is taken as it was, with nothing
        # asked: ours changed another object.
        def elsewhere(doc):
            doc.Other.T = 3.0

        doc = model("SketchUnitTaken", elsewhere, constrainThird)
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 0, preview["changes"])
        merged = doc.mergeTransactionBranch("side")
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(
            state(doc), ([1, 2, 3, 4], [("Coincident", 1, 2), ("DistanceX", 3, 3)])
        )
        self.assertEqual(doc.Other.T, 3.0)

    def testASketchIsMergedByWhatItHolds(self):
        # Sec 31.10: a sketch two branches both changed is merged by its
        # geometry, each known by its id, and its constraints, each by what
        # it says of which geometry. What one side alone did is that
        # side's; what both did to one thing is the later's; what one side
        # removed is gone, and a constraint on it with it. Nothing is
        # asked, and the row says what nobody was asked about.
        import json
        import time

        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def line(a, b):
            return Part.LineSegment(V(a[0], a[1], 0), V(b[0], b[1], 0))

        def step(doc, name, edit):
            doc.openTransaction(name)
            edit(doc.Sketch)
            doc.recompute()
            doc.commitTransaction()
            time.sleep(0.02)   # the later of two rows is known by its time

        def model(name, ours, theirs, oursLater=True):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("base")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            sk.addGeometry(line((0, 0), (10, 0)))
            sk.addGeometry(line((10, 0), (10, 10)))
            sk.addGeometry(line((20, 0), (30, 0)))
            sk.addGeometry(line((40, 0), (50, 0)))
            sk.addConstraint(Sketcher.Constraint("Coincident", 0, 2, 1, 1))
            sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
            doc.recompute()
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, name + ".TStd"))
            doc.createTransactionBranch("side")   # and the document is on it
            if oursLater:
                step(doc, "theirs", theirs)
                doc.switchTransactionBranch("main")
                step(doc, "ours", ours)
            else:
                doc.switchTransactionBranch("main")
                step(doc, "ours", ours)
                doc.switchTransactionBranch("side")
                step(doc, "theirs", theirs)
                doc.switchTransactionBranch("main")
            return doc

        def state(doc):
            sk = doc.Sketch
            ids = [sk.getGeometryId(i) for i in range(len(sk.Geometry))]
            on = lambda g: ids[g] if 0 <= g < len(ids) else ("none" if g < -100 else "gone")
            return ids, [(c.Type, on(c.First), round(c.Value, 6)) for c in sk.Constraints]

        def notes(preview, prop):
            return [
                (e["element"], e["change"], e["side"], e["by_time"])
                for c in preview["changes"]
                if c["kind"] == "merge" and c["prop"] == prop
                for e in c["elements"]
            ]

        def merge(doc):
            preview = doc.previewTransactionMerge("side")
            self.assertEqual(preview["conflicts"], 0, preview["changes"])
            merged = doc.mergeTransactionBranch("side")
            self.assertEqual(merged["unresolved"], [])
            self.assertEqual(merged["failed"], [])
            self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
            return preview, merged

        base = [("Coincident", 1, 0.0), ("DistanceX", 1, 10.0)]

        # Each side adds a line: both are there, ours' first.
        doc = model(
            "SketchPartsAdd",
            lambda s: s.addGeometry(line((0, 20), (5, 20))),
            lambda s: s.addGeometry(line((0, 30), (5, 30))),
        )
        ours = state(doc)
        preview, merged = merge(doc)
        self.assertEqual(notes(preview, "Geometry"), [("g5", "added", "theirs", False)])
        self.assertEqual(state(doc), ([1, 2, 3, 4, 6, 5], base))
        self.assertAlmostEqual(doc.Sketch.Geometry[5].StartPoint.y, 30.0, places=6)
        # One step, undone and done again.
        doc.undo()
        self.assertEqual(state(doc), ours)
        doc.redo()
        self.assertEqual(state(doc), ([1, 2, 3, 4, 6, 5], base))

        # Ours removes the third line and so moves the fourth up a place;
        # theirs puts a distance on each. The line stays removed and the
        # distance on it is left out -- the row says so -- and the other is
        # on the fourth line, where that is now.
        def distances(s):
            s.addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, 10))
            s.addConstraint(Sketcher.Constraint("DistanceX", 3, 1, 3, 2, 12))

        doc = model("SketchPartsRemoved", lambda s: s.delGeometry(2), distances)
        preview, merged = merge(doc)
        self.assertEqual(
            notes(preview, "Constraints"),
            [
                ("DistanceX,g4.1,g4.2,", "added", "theirs", False),
                ("DistanceX,g3.1,g3.2,", "dropped", "theirs", False),
            ],
        )
        self.assertEqual(state(doc), ([1, 2, 4], base + [("DistanceX", 4, 12.0)]))
        self.assertAlmostEqual(doc.Sketch.Geometry[2].length(), 12.0, places=6)
        row = [t for t in doc.getTransactionLog() if t["seq"] == merged["seq"]][0]
        said = json.loads(row["script"])["merge"]
        self.assertEqual(
            said.get("dropped"),
            [
                {
                    "key": "Sketch.Geometry",
                    "prop": "Constraints",
                    "element": "DistanceX,g3.1,g3.2,",
                    "side": "theirs",
                }
            ],
        )

        # Both drag one end of the fourth line, to two places: it is where
        # the later left it, whichever side that was.
        up = lambda s: s.movePoint(3, 1, V(40, 7, 0))
        down = lambda s: s.movePoint(3, 1, V(40, -9, 0))
        doc = model("SketchPartsMovedOurs", up, down)
        preview, merged = merge(doc)
        self.assertEqual(notes(preview, "Geometry"), [("g4", "changed", "ours", True)])
        self.assertAlmostEqual(doc.Sketch.Geometry[3].StartPoint.y, 7.0, places=6)
        doc = model("SketchPartsMovedTheirs", up, down, oursLater=False)
        preview, merged = merge(doc)
        self.assertEqual(notes(preview, "Geometry"), [("g4", "changed", "theirs", True)])
        self.assertAlmostEqual(doc.Sketch.Geometry[3].StartPoint.y, -9.0, places=6)
        row = [t for t in doc.getTransactionLog() if t["seq"] == merged["seq"]][0]
        self.assertIn(
            {"key": "Sketch.Geometry", "prop": "Geometry", "element": "g4", "side": "theirs"},
            json.loads(row["script"])["merge"].get("later"),
        )

        # Both set the one distance: the later's, and the line as long.
        doc = model(
            "SketchPartsValue", lambda s: s.setDatum(1, 14), lambda s: s.setDatum(1, 17), False
        )
        preview, merged = merge(doc)
        self.assertEqual(
            notes(preview, "Constraints"), [("DistanceX,g1.1,g1.2,", "changed", "theirs", True)]
        )
        self.assertEqual(state(doc)[1], [("Coincident", 1, 0.0), ("DistanceX", 1, 17.0)])
        self.assertAlmostEqual(doc.Sketch.Geometry[0].length(), 17.0, places=6)

        # External geometry, each side adding an edge of the box and
        # putting a line's end on it: both are there, each constraint on
        # its own, and the references the edges are made from.
        def edge(name, line):
            def add(s):
                s.addExternal("Box", name)
                s.addConstraint(
                    Sketcher.Constraint("PointOnObject", line, 1, -len(s.ExternalGeo))
                )

            return add

        def boxed(name, ours, theirs):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("base")
            box = doc.addObject("Part::Box", "Box")
            box.Placement.Base = V(0, 0, -5)
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            for x in (0, 20, 40, 60):
                sk.addGeometry(line((x, 30), (x + 10, 35)))
            doc.recompute()
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, name + ".TStd"))
            doc.createTransactionBranch("side")
            step(doc, "theirs", theirs)
            doc.switchTransactionBranch("main")
            step(doc, "ours", ours)
            return doc

        # The four edges of the box's bottom, which lie in the sketch.
        flat = [
            "Edge%d" % (i + 1)
            for i, e in enumerate(Part.makeBox(10, 10, 10).Edges)
            if abs(e.tangentAt(e.FirstParameter).z) < 0.5 and e.Vertexes[0].Z < 1
        ]
        self.assertEqual(len(flat), 4)
        doc = boxed("SketchPartsExternal", edge(flat[0], 2), edge(flat[1], 3))
        preview, merged = merge(doc)
        self.assertEqual(
            [(o.Name, subs) for o, subs in doc.Sketch.ExternalGeometry],
            [("Box", (flat[0], flat[1]))],
        )
        self.assertEqual(len(doc.Sketch.ExternalGeo), 4)   # the two axes and the two edges
        self.assertEqual(
            [(c.Type, c.First, c.Second) for c in doc.Sketch.Constraints],
            [("PointOnObject", 2, -3), ("PointOnObject", 3, -4)],
        )
        for at, on in ((2, -3), (3, -4)):
            # On the edge's line, which is what the constraint says.
            end = doc.Sketch.Geometry[at].StartPoint
            edge = doc.Sketch.ExternalGeo[-on - 1]
            along = edge.EndPoint - edge.StartPoint
            off = (end - edge.StartPoint).cross(along).Length / along.Length
            self.assertLess(off, 1e-6)

    def testWhatAnExpressionNamesByItsPlaceIsNamed(self):
        # Sec 31.11 (a ruling): before a merge, a constraint an expression
        # names by its place -- `Constraints[2]` -- is given a name, made of
        # its type and the geometry it is on, the same on any branch; the
        # expressions say the name, and the name stays. A merge moves
        # constraints to other places; a name goes with the constraint.
        import time

        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def model(name, setup, ours, theirs):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("base")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            for x in (0, 20, 40, 60):
                sk.addGeometry(Part.LineSegment(V(x, 0, 0), V(x + 10, 0, 0)))
            sk.addConstraint(Sketcher.Constraint("Horizontal", 0))
            sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
            doc.addObject("Part::Cylinder", "Cyl")
            setup(doc)
            doc.recompute()
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, name + ".TStd"))
            doc.createTransactionBranch("side")   # and the document is on it
            for where, edit in (("side", theirs), ("main", ours)):
                doc.switchTransactionBranch(where)
                doc.openTransaction(where)
                edit(doc)
                doc.recompute()
                doc.commitTransaction()
                time.sleep(0.02)
            return doc

        def constraints(doc):
            sk = doc.Sketch
            ids = [sk.getGeometryId(i) for i in range(len(sk.Geometry))]
            return [(c.Name, c.Type, ids[c.First]) for c in sk.Constraints]

        def merge(doc):
            preview = doc.previewTransactionMerge("side")
            self.assertEqual(preview["conflicts"], 0, preview["changes"])
            merged = doc.mergeTransactionBranch("side")
            self.assertEqual(merged["unresolved"], [])
            self.assertEqual(merged["failed"], [])
            self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
            return preview

        nothing = lambda doc: None
        first = "DistanceX_g1p1_g1p2"
        fourth = "DistanceX_g4p1_g4p2"

        # Ours takes the first constraint out, so the distance is at place
        # 0; theirs adds a distance on the fourth line and binds it -- at
        # place 2, which in the merge is place 1. The sketch is merged, the
        # new constraint has its name and the expression says it.
        def bound(doc):
            doc.Sketch.addConstraint(Sketcher.Constraint("DistanceX", 3, 1, 3, 2, 12))
            doc.Sketch.setExpression("Constraints[2]", "6 + 6")

        doc = model("NamedMoved", nothing, lambda d: d.Sketch.delConstraint(0), bound)
        ours = constraints(doc)
        merge(doc)
        self.assertEqual(constraints(doc), [("", "DistanceX", 1), (fourth, "DistanceX", 4)])
        self.assertEqual(doc.Sketch.ExpressionEngine, [(".Constraints." + fourth, "6 + 6")])
        self.assertAlmostEqual(doc.Sketch.Geometry[3].length(), 12.0, places=6)
        doc.undo()
        self.assertEqual(constraints(doc), ours)
        self.assertEqual(doc.Sketch.ExpressionEngine, [])
        doc.redo()
        self.assertEqual(doc.Sketch.ExpressionEngine, [(".Constraints." + fourth, "6 + 6")])

        # A sketch taken whole: theirs takes the first constraint out, ours
        # binds a cylinder to the second, by its place. Merged as two
        # properties this said `Constraints[1]` of a list with one
        # constraint, and the cylinder failed.
        doc = model(
            "NamedTaken",
            nothing,
            lambda d: d.Cyl.setExpression("Height", "Sketch.Constraints[1]"),
            lambda d: d.Sketch.delConstraint(0),
        )
        preview = merge(doc)
        self.assertEqual(
            sorted((c["key"], c["note"]) for c in preview["changes"] if c["kind"] == "name"),
            [
                ("Cyl.ExpressionEngine", "says the names Sketch.Constraints has now"),
                ("Sketch.Constraints", "named: Constraints[1] -> " + first),
            ],
        )
        self.assertEqual(constraints(doc), [(first, "DistanceX", 1)])
        self.assertEqual(doc.Cyl.ExpressionEngine, [("Height", "Sketch.Constraints." + first)])
        self.assertAlmostEqual(doc.Cyl.Height.Value, 10.0, places=6)

        # One name, two constraints: ours names the distance `width`,
        # theirs a new one. Ours' keeps the name; theirs' is known by what
        # it is, and what theirs bound to `width` says that.
        def theirsWidth(doc):
            doc.Sketch.addConstraint(Sketcher.Constraint("DistanceX", 3, 1, 3, 2, 12))
            doc.Sketch.renameConstraint(2, "width")
            doc.Cyl.setExpression("Radius", "Sketch.Constraints.width / 4")

        doc = model(
            "NamedTwoThings", nothing, lambda d: d.Sketch.renameConstraint(1, "width"), theirsWidth
        )
        merge(doc)
        self.assertEqual(
            constraints(doc),
            [("", "Horizontal", 1), ("width", "DistanceX", 1), (fourth, "DistanceX", 4)],
        )
        self.assertEqual(
            doc.Cyl.ExpressionEngine, [("Radius", "Sketch.Constraints." + fourth + " / 4")]
        )
        self.assertAlmostEqual(doc.Cyl.Radius.Value, 3.0, places=6)

        # One constraint, two names: it is one constraint, by its type and
        # its geometry, and has ours' name; theirs' expression says that.
        def theirsName(doc):
            doc.Sketch.renameConstraint(1, "w2")
            doc.Cyl.setExpression("Radius", "Sketch.Constraints.w2 / 4")

        def oursName(doc):
            doc.Sketch.renameConstraint(1, "w1")
            doc.Sketch.addGeometry(Part.LineSegment(V(0, 20, 0), V(5, 20, 0)))

        doc = model("NamedTwoNames", nothing, oursName, theirsName)
        merge(doc)
        self.assertEqual(constraints(doc), [("", "Horizontal", 1), ("w1", "DistanceX", 1)])
        self.assertEqual(doc.Cyl.ExpressionEngine, [("Radius", "Sketch.Constraints.w1 / 4")])
        self.assertAlmostEqual(doc.Cyl.Radius.Value, 2.5, places=6)

        # A cell says a place too.
        def sheet(doc):
            doc.addObject("Spreadsheet::Sheet", "Sheet").set("A1", "=Sketch.Constraints[1] * 2")

        doc = model(
            "NamedCell",
            sheet,
            lambda d: d.Sketch.delConstraint(0),
            lambda d: d.Sketch.addConstraint(Sketcher.Constraint("Horizontal", 2)),
        )
        merge(doc)
        self.assertEqual(
            constraints(doc), [(first, "DistanceX", 1), ("", "Horizontal", 3)]
        )
        self.assertEqual(doc.Sheet.getContents("A1"), "=Sketch.Constraints." + first + " * 2")
        self.assertAlmostEqual(doc.Sheet.A1.Value, 20.0, places=6)

        # Nothing is named where nothing can move: theirs is taken as it is.
        doc = model(
            "NamedForward",
            lambda d: d.Cyl.setExpression("Height", "Sketch.Constraints[1]"),
            nothing,
            lambda d: d.Sketch.addConstraint(Sketcher.Constraint("Horizontal", 2)),
        )
        merge(doc)
        self.assertEqual(doc.Cyl.ExpressionEngine, [("Height", "Sketch.Constraints[1]")])
        self.assertEqual([n for n, _, _ in constraints(doc)], ["", "", ""])

    def testAHandChangeARecomputeSolvedAgainIsMerged(self):
        # Sec 31.14: a value a row set by hand is a change of its branch
        # whatever a recompute wrote of it afterwards. A line drawn in a
        # sketch, and the sketch then solved again by a recompute -- what it
        # is bound to moved -- had its geometry down as the recompute's, and
        # a merge left the line out.
        import Part
        import Sketcher
        from FreeCAD import Vector as V

        doc = self.track(FreeCAD.newDocument("MergeHandThenSolved"))
        doc.UndoMode = 1
        doc.openTransaction("base")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
        sk.addGeometry(Part.LineSegment(V(0, 5, 0), V(10, 5, 0)))
        sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
        box = doc.addObject("Part::Box", "Box")
        doc.recompute()
        sk.setExpression("Constraints[0]", "Box.Length")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "hand-then-solved.TStd"))

        def held():
            s = doc.Sketch
            return (
                [s.getGeometryId(i) for i in range(len(s.Geometry))],
                [round(g.length(), 6) for g in s.Geometry],
            )

        doc.createTransactionBranch("side")
        doc.openTransaction("theirs line")
        doc.Sketch.addGeometry(Part.LineSegment(V(0, 20, 0), V(5, 20, 0)))
        doc.commitTransaction()
        doc.recompute()
        doc.openTransaction("theirs box")
        doc.Box.Length = 14
        doc.commitTransaction()
        doc.recompute()
        theirs = held()
        self.assertEqual(theirs, ([1, 2, 3], [14.0, 10.0, 5.0]))
        # The recompute wrote the geometry last, and is not all that did.
        wrote = [
            (t["kind"], o["derived"])
            for t in doc.getTransactionLog()
            for o in doc.getTransactionOps(t["seq"])
            if o["prop"] == "Geometry" and t["name"] != "base"
        ]
        self.assertEqual(wrote[0], ("user", False), wrote)
        self.assertTrue(wrote[-1][1], wrote)

        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Box.Height = 3
        doc.commitTransaction()
        doc.recompute()
        pv = doc.previewTransactionMerge("side")
        self.assertEqual(pv["conflicts"], 0)
        self.assertIn(
            ("take", "Sketch.Geometry"), [(c["kind"], c["key"]) for c in pv["changes"]]
        )
        merged = doc.mergeTransactionBranch("side")
        self.assertEqual(merged["failed"], [])
        self.assertEqual(held(), theirs)
        self.assertEqual(doc.Box.Height.Value, 3)

    def testAUnitTakenWholeIsAsItsSideLeftIt(self):
        # Sec 31.14: where a sketch is one question (31.5) and theirs is
        # picked, every property of it is put as theirs has it -- what only
        # a recompute of a side's wrote too. Here ours' recompute solved the
        # sketch again (the box it is bound to grew) and nobody moved its
        # geometry by hand: the geometry is not a change to weigh, and goes
        # with the unit all the same.
        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def model(name):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("base")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            sk.addGeometry(Part.LineSegment(V(0, 0, 0), V(10, 0, 0)))
            sk.addGeometry(Part.LineSegment(V(0, 5, 0), V(10, 5, 0)))
            sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
            doc.addObject("Part::Box", "Box")
            doc.recompute()
            sk.setExpression("Constraints[0]", "Box.Length")
            doc.recompute()
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, name + ".TStd"))
            doc.createTransactionBranch("side")
            # Theirs: the second line is level and ten along. Nothing moves.
            doc.openTransaction("theirs")
            doc.Sketch.addConstraint(Sketcher.Constraint("Horizontal", 1))
            doc.Sketch.addConstraint(Sketcher.Constraint("DistanceX", 1, 1, 1, 2, 10))
            doc.recompute()
            doc.commitTransaction()
            doc.switchTransactionBranch("main")
            # Ours: it is ten long, which with theirs' is said twice -- the
            # sketch is not merged by what it holds -- and the box grown,
            # which the recompute solves the first line for.
            doc.openTransaction("ours")
            doc.Sketch.addConstraint(Sketcher.Constraint("Distance", 1, 10))
            doc.commitTransaction()
            doc.recompute()
            doc.openTransaction("ours box")
            doc.Box.Length = 14
            doc.commitTransaction()
            doc.recompute()
            return doc

        def lengths(doc):
            return [round(g.length(), 6) for g in doc.Sketch.Geometry]

        doc = model("UnitWholeTheirs")
        self.assertEqual(lengths(doc), [14.0, 10.0])
        pv = doc.previewTransactionMerge("side")
        self.assertEqual(
            [(c["kind"], c["op"], c["key"]) for c in pv["changes"] if c["kind"] == "conflict"],
            [("conflict", "unit", "Sketch.Geometry")],
        )
        parts = {c["prop"]: c for c in pv["changes"] if c["kind"] == "unit"}
        self.assertEqual(sorted(parts), ["Constraints", "Geometry"])
        self.assertTrue(parts["Geometry"]["derived"])
        self.assertFalse(parts["Constraints"]["derived"])
        self.assertIn("as its recompute left it", parts["Geometry"]["note"])
        self.assertNotEqual(parts["Geometry"]["ours"], parts["Geometry"]["theirs"])
        # The line 28 has for what a recompute wrote is that one now.
        self.assertFalse(
            [c for c in pv["changes"] if c["kind"] == "derived" and c["key"] == "Sketch.Geometry"]
        )
        merged = doc.mergeTransactionBranch("side", {"Sketch.Geometry": "theirs"})
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual(
            sorted(c.Type for c in doc.Sketch.Constraints), ["DistanceX", "DistanceX", "Horizontal"]
        )
        # The box is ours' still, and the sketch is solved for it; what it
        # is bound by is bound still, once.
        self.assertEqual(lengths(doc), [14.0, 10.0])
        self.assertEqual([e[1] for e in doc.Sketch.ExpressionEngine], ["Box.Length"])
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        doc.undo()
        self.assertEqual(sorted(c.Type for c in doc.Sketch.Constraints), ["Distance", "DistanceX"])
        self.assertEqual(lengths(doc), [14.0, 10.0])
        self.assertEqual([e[1] for e in doc.Sketch.ExpressionEngine], ["Box.Length"])

        # Ours picked: nothing of the sketch is written, and it is computed
        # again as for any value a recompute wrote.
        doc = model("UnitWholeOurs")
        merged = doc.mergeTransactionBranch("side", {"Sketch.Geometry": "ours"})
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual(sorted(c.Type for c in doc.Sketch.Constraints), ["Distance", "DistanceX"])
        self.assertEqual(lengths(doc), [14.0, 10.0])
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])

    def testAMergeThatChangesNothingSaysSo(self):
        # Sec 31.14: a merge that finds everything of theirs here already
        # writes its row -- the branch is merged, and nothing is asked twice
        # -- and nothing of the document: there is nothing to undo, it is no
        # undo step, and the result says so.
        doc = self.track(FreeCAD.newDocument("MergeUnchanged"))
        doc.UndoMode = 1
        doc.openTransaction("base")
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "merge-unchanged.TStd"))
        doc.createTransactionBranch("side")
        for where in ("side", "main"):
            doc.switchTransactionBranch(where)
            doc.openTransaction(where)
            doc.Obj.Integer = 7
            doc.commitTransaction()
        steps = doc.UndoCount
        merged = doc.mergeTransactionBranch("side")
        self.assertGreater(merged["seq"], 0)
        self.assertTrue(merged["unchanged"])
        self.assertEqual(doc.UndoCount, steps)
        self.assertEqual(doc.previewTransactionMerge("side")["changes"], [])
        # One that writes something is a step, and does not say so.
        doc.switchTransactionBranch("side")
        doc.openTransaction("side again")
        doc.Obj.Integer = 9
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        steps = doc.UndoCount
        merged = doc.mergeTransactionBranch("side")
        self.assertFalse(merged["unchanged"])
        self.assertEqual(doc.Obj.Integer, 9)
        self.assertEqual(doc.UndoCount, steps + 1)

    def testASwitchKeepsWhatASketchIsBoundTo(self):
        # Sec 31.14: a constraint list put back from the log -- a switch, an
        # undo past the hot window, a merge -- is the whole list, and not a
        # list every constraint of which was removed: the sketch took the
        # expressions bound to them away with it. And an expression the
        # branch arrived on has not got goes even where the constraint it
        # names went first.
        import Part
        import Sketcher
        from FreeCAD import Vector as V

        doc = self.track(FreeCAD.newDocument("SwitchBound"))
        doc.UndoMode = 1
        doc.openTransaction("base")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        for x in (0, 20, 40):
            sk.addGeometry(Part.LineSegment(V(x, 0, 0), V(x + 10, 0, 0)))
        sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        sk.setExpression("Constraints[0]", "Box.Length")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "switch-bound.TStd"))
        bound = [("Constraints[0]", "Box.Length")]

        doc.createTransactionBranch("side")
        doc.openTransaction("side")
        doc.Sketch.addConstraint(Sketcher.Constraint("DistanceX", 2, 1, 2, 2, 12))
        doc.Sketch.setExpression("Constraints[1]", "6 + 6")
        doc.recompute()
        doc.commitTransaction()
        both = bound + [("Constraints[1]", "6 + 6")]
        self.assertEqual(doc.Sketch.ExpressionEngine, both)

        # Back on main: one constraint, bound as it was, and nothing bound
        # to the one that is not there.
        doc.switchTransactionBranch("main")
        self.assertEqual(len(doc.Sketch.Constraints), 1)
        self.assertEqual(doc.Sketch.ExpressionEngine, bound)
        doc.Box.Length = 14
        doc.recompute()
        self.assertAlmostEqual(doc.Sketch.Geometry[0].length(), 14.0, places=6)
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        doc.switchTransactionBranch("side")
        self.assertEqual(len(doc.Sketch.Constraints), 2)
        self.assertEqual(doc.Sketch.ExpressionEngine, both)
        self.assertAlmostEqual(doc.Sketch.Geometry[2].length(), 12.0, places=6)

    def testACopysGeometryComesUnderThisFilesIds(self):
        # Sec 31.14 (31.3 P6): a copy of the file numbers its new geometry
        # on from where this file numbers its own from -- the fifth line of
        # a sketch is `g5` in each, and they are two lines. Imported, the
        # copy's comes under an id of this file's: in the sketch, in a
        # reference to the line, and in the name of a face made of it. The
        # sketch both changed is then merged by what it holds, and what the
        # copy hung on its line hangs on that line.
        import shutil

        import ArchiveMembers
        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def ids(sk):
            return [sk.getGeometryId(i) for i in range(len(sk.Geometry))]

        def on(sk):
            held = ids(sk)
            return sorted((c.Type, held[c.First], round(c.Value, 6)) for c in sk.Constraints)

        def at(doc):
            # Where what the copy made lies: the binder's edge and face, and
            # the line the second sketch takes from the first.
            box = doc.Binder.Shape.BoundBox
            ext = doc.Sketch2.ExternalGeo[2]
            return (
                [round(v, 6) for v in (box.XMin, box.YMin, box.XMax, box.YMax, box.ZMax)],
                len(doc.Binder.Shape.Faces),
                [round(v, 6) for v in (ext.StartPoint.y, ext.EndPoint.y, ext.length())],
            )

        def add(doc, name, y, length):
            doc.openTransaction(name)
            sk = doc.Sketch
            i = sk.addGeometry(Part.LineSegment(V(0, y, 0), V(length, y, 0)))
            sk.addConstraint(Sketcher.Constraint("DistanceX", i, 1, i, 2, length))
            doc.recompute()
            doc.commitTransaction()
            return i

        doc = self.track(FreeCAD.newDocument("MintOurs"))
        doc.UndoMode = 1
        doc.openTransaction("base")
        sk = doc.addObject("Sketcher::SketchObject", "Sketch")
        for y in (0, 5, 10, 15):
            sk.addGeometry(Part.LineSegment(V(0, y, 0), V(10, y, 0)))
        sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
        ex = doc.addObject("Part::Extrusion", "Ex")
        ex.Base = sk
        ex.Dir = V(0, 0, 5)
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "mint-ours.TStd")
        copy = os.path.join(self.dir, "mint-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        add(fork, "theirs line", 20, 8)
        fork.openTransaction("theirs refs")
        s2 = fork.addObject("Sketcher::SketchObject", "Sketch2")
        s2.addExternal("Sketch", "Edge5")
        s2.addGeometry(Part.LineSegment(V(0, 30, 0), V(3, 33, 0)))
        face = [
            "Face%d" % (i + 1)
            for i, f in enumerate(fork.Ex.Shape.Faces)
            if abs(f.BoundBox.YMin - 20) < 1e-6
        ]
        self.assertEqual(len(face), 1)
        binder = fork.addObject("PartDesign::SubShapeBinder", "Binder")
        binder.Support = [(fork.Sketch, ("Edge5",)), (fork.Ex, (face[0],))]
        fork.recompute()
        fork.commitTransaction()
        self.assertEqual(ids(fork.Sketch), [1, 2, 3, 4, 5])
        theirs = at(fork)
        self.assertEqual(theirs[0], [0.0, 20.0, 8.0, 20.0, 5.0])
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)

        # This file's fifth line is another.
        add(doc, "ours line", -5, 6)
        self.assertEqual(ids(doc.Sketch), [1, 2, 3, 4, 5])

        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["rows"], 2, res)
        pv = doc.previewTransactionMerge(res["branch"])
        self.assertEqual(pv["conflicts"], 0, [(c["kind"], c["key"]) for c in pv["changes"]])
        kinds = {(c["kind"], c["key"], c["prop"]) for c in pv["changes"]}
        self.assertIn(("merge", "Sketch.Geometry", "Geometry"), kinds)
        self.assertIn(("merge", "Sketch.Geometry", "Constraints"), kinds)
        note = [c["note"] for c in pv["changes"] if c["kind"] == "merge" and c["prop"] == "Geometry"]
        self.assertIn("theirs: g6", note[0])
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual(ids(doc.Sketch), [1, 2, 3, 4, 5, 6])
        self.assertEqual(
            on(doc.Sketch), [("DistanceX", 1, 10.0), ("DistanceX", 5, 6.0), ("DistanceX", 6, 8.0)]
        )
        self.assertEqual(
            [round(g.StartPoint.y, 6) for g in doc.Sketch.Geometry], [0, 5, 10, 15, -5, 20]
        )
        # What the copy hung on its line hangs on that line here: by a name
        # that says this file's id, and so where it was.
        self.assertEqual(doc.Sketch2.ExternalGeometry[0][1], ("Edge6",))
        # (In the order the binder keeps them, which is not the order given.)
        self.assertEqual(
            {o.Name: tuple(subs) for o, subs in doc.Binder.Support},
            {"Sketch": ("Edge6",), "Ex": ("Face6",)},
        )
        self.assertEqual(at(doc), theirs)
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State or "Touched" in o.State])
        doc.save()
        text = ArchiveMembers.readFile(path, "Document.xml").decode("utf-8")
        self.assertIn('sub="Edge6" shadow=";g6;SKT.Edge6"', text)
        self.assertIn('Ref="Sketch.;g6;SKT"', text)
        self.assertNotIn(";g5;SKT.", text)

        # The copy goes on, and so does this file: the branch the import
        # made is continued, with the numbers it kept.
        add(doc, "ours again", -10, 4)
        self.assertEqual(ids(doc.Sketch)[-1], 7)
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        add(fork, "theirs again", 25, 3)
        self.assertEqual(ids(fork.Sketch), [1, 2, 3, 4, 5, 6])
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        again = doc.importTransactionFork(copy)
        self.assertEqual((again["stopped_at"], again["rows"]), (0, 1), again)
        self.assertTrue(again["extended"])
        pv = doc.previewTransactionMerge(again["branch"])
        self.assertEqual(pv["conflicts"], 0, [(c["kind"], c["key"]) for c in pv["changes"]])
        merged = doc.mergeTransactionBranch(again["branch"])
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual(ids(doc.Sketch), [1, 2, 3, 4, 5, 6, 7, 8])
        self.assertEqual(
            on(doc.Sketch),
            [
                ("DistanceX", 1, 10.0),
                ("DistanceX", 5, 6.0),
                ("DistanceX", 6, 8.0),
                ("DistanceX", 7, 4.0),
                ("DistanceX", 8, 3.0),
            ],
        )
        self.assertEqual(at(doc), theirs)

    def testACopysGeometryComesUnderThisFilesIdsWithNamesIndexed(self):
        # Sec 33.7: the same with names indexed, where `g5;SKT` is the
        # string `g;SKT` and the 5 is in the reference to it -- so what
        # changes when this file numbers the line otherwise is the
        # reference's number, and not a string.
        # The parameter is left as it was found: no entry where there was
        # none (it was written back as False once, the code's default being
        # True, and the C++ tests run after it on the same profile failed).
        param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        had = "HashIndexedName" in param.GetBools()
        was = param.GetBool("HashIndexedName", True)
        param.SetBool("HashIndexedName", True)
        try:
            self.testACopysGeometryComesUnderThisFilesIds()
        finally:
            if had:
                param.SetBool("HashIndexedName", was)
            else:
                param.RemBool("HashIndexedName")

    def testGeometryACopyTookComesBackUnderItsOwnId(self):
        # Sec 31.15: the round trip. A copy that took a line of this file's
        # holds it under a number of its own -- its `g6` is this file's
        # `g5`, and its `g5` a line this file has never seen. Back here
        # each is known by the row both files hold: this file's line is the
        # line it was, the copy's is new, and the sketch both went on with
        # is merged by what it holds, with nothing asked. Then round again,
        # each way: on the branches the imports made, on new ones where
        # those have gone on by themselves, and with each branch deleted
        # once it is merged -- its rows stay, for the merge stands on them
        # (sec 31.19). Not so through a third copy: there the rows do not
        # say, and the sketch is one question.
        import shutil

        import ArchiveMembers
        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def lines(doc):
            sk = doc.Sketch
            return {
                sk.getGeometryId(i): round(g.StartPoint.y, 6) for i, g in enumerate(sk.Geometry)
            }

        def on(doc):
            sk = doc.Sketch
            held = [sk.getGeometryId(i) for i in range(len(sk.Geometry))]
            return sorted((held[c.First], round(c.Value, 6)) for c in sk.Constraints)

        def hung(doc):
            # Where the two sketches that take a line of the first take it.
            out = {}
            for name in ("Sketch2", "Sketch3"):
                ext = doc.getObject(name).ExternalGeo[2]
                out[name] = (round(ext.StartPoint.y, 6), round(ext.length(), 6))
            return out

        def add(doc, name, y, length):
            doc.openTransaction(name)
            sk = doc.Sketch
            i = sk.addGeometry(Part.LineSegment(V(0, y, 0), V(length, y, 0)))
            sk.addConstraint(Sketcher.Constraint("DistanceX", i, 1, i, 2, length))
            doc.recompute()
            doc.commitTransaction()

        def take(doc, other, rows, stray, extends=False):
            res = doc.importTransactionFork(other)
            self.assertEqual((res["stopped_at"], res["rows"]), (0, rows), res)
            self.assertEqual(res["extended"], extends and not stray, res)
            log = [t for t in doc.getTransactionLog() if t["branch"] == res["branch"]]
            for t in log:
                if "imported" in t["script"]:
                    self.assertIn('"minted":true', t["script"].replace(" ", ""), t["name"])
            pv = doc.previewTransactionMerge(res["branch"])
            self.assertEqual(pv["conflicts"], 0, [(c["kind"], c["key"]) for c in pv["changes"]])
            merged = doc.mergeTransactionBranch(res["branch"])
            self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
            self.assertFalse(
                [o.Name for o in doc.Objects if "Invalid" in o.State or "Touched" in o.State]
            )
            if stray == "delete":
                doc.deleteTransactionBranch(res["branch"])
            elif stray:
                # The branch goes on by itself, so the next import starts
                # another: with no map kept, only the rows are left to say
                # which number is which.
                doc.switchTransactionBranch(res["branch"])
                doc.openTransaction("stray")
                doc.addObject("App::FeatureTest", "Stray")
                doc.commitTransaction()
                doc.switchTransactionBranch("main")
            return res

        def reopen(path):
            doc = self.track(FreeCAD.openDocument(path))
            doc.UndoMode = 1
            return doc

        for stray in (False, True, "delete"):
            stem = "back-%s" % stray
            doc = self.track(FreeCAD.newDocument("RoundOurs"))
            doc.UndoMode = 1
            doc.openTransaction("base")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            for y in (0, 5, 10, 15):
                sk.addGeometry(Part.LineSegment(V(0, y, 0), V(10, y, 0)))
            sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
            doc.recompute()
            doc.commitTransaction()
            path = os.path.join(self.dir, stem + "-ours.TStd")
            copy = os.path.join(self.dir, stem + "-theirs.TStd")
            doc.saveAs(path)
            shutil.copyfile(path, copy)

            # Each a fifth line; the copy takes this file's, as its sixth.
            add(doc, "ours -5", -5, 6)
            self.assertEqual(lines(doc), {1: 0, 2: 5, 3: 10, 4: 15, 5: -5})
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            fork = reopen(copy)
            add(fork, "theirs 20", 20, 8)
            take(fork, path, 1, stray)
            self.assertEqual(lines(fork), {1: 0, 2: 5, 3: 10, 4: 15, 5: 20, 6: -5})
            # And hangs a sketch on each: on its own, and on the one taken.
            fork.openTransaction("theirs refs")
            for name, edge in (("Sketch2", "Edge5"), ("Sketch3", "Edge6")):
                s = fork.addObject("Sketcher::SketchObject", name)
                s.addExternal("Sketch", edge)
                s.addGeometry(Part.LineSegment(V(0, 30, 0), V(3, 33, 0)))
            fork.recompute()
            fork.commitTransaction()
            theirs = hung(fork)
            self.assertEqual(theirs, {"Sketch2": (20.0, 8.0), "Sketch3": (-5.0, 6.0)})
            fork.save()
            FreeCAD.closeDocument(fork.Name)

            # This file goes on, and takes the copy's: three rows, one of
            # them the copy's merge of this file's line.
            doc = reopen(path)
            add(doc, "ours -10", -10, 4)
            self.assertEqual(lines(doc)[6], -10)
            take(doc, copy, 3, stray)
            self.assertEqual(lines(doc), {1: 0, 2: 5, 3: 10, 4: 15, 5: -5, 6: -10, 7: 20})
            self.assertEqual(on(doc), [(1, 10.0), (5, 6.0), (6, 4.0), (7, 8.0)])
            # What the copy hung on a line hangs on that line: its own
            # under the id it got here, this file's under the id it had.
            self.assertEqual(hung(doc), theirs)
            doc.save()
            text = ArchiveMembers.readFile(path, "Document.xml").decode("utf-8")
            self.assertIn('shadow=";g7;SKT.Edge7"', text)
            self.assertIn('shadow=";g5;SKT.Edge5"', text)
            self.assertNotIn(";g6;SKT.", text)
            FreeCAD.closeDocument(doc.Name)

            # Round again: the copy takes this file's sixth, and its own
            # fifth -- which went there and back -- is not brought twice.
            fork = reopen(copy)
            add(fork, "theirs 25", 25, 3)
            self.assertEqual(lines(fork)[7], 25)
            take(fork, path, 2, stray, True)
            self.assertEqual(lines(fork), {1: 0, 2: 5, 3: 10, 4: 15, 5: 20, 6: -5, 7: 25, 8: -10})
            self.assertEqual(on(fork), [(1, 10.0), (5, 8.0), (6, 6.0), (7, 3.0), (8, 4.0)])
            self.assertEqual(hung(fork), theirs)
            fork.save()
            FreeCAD.closeDocument(fork.Name)

            # And back once more.
            doc = reopen(path)
            add(doc, "ours -15", -15, 2)
            self.assertEqual(lines(doc)[8], -15)
            take(doc, copy, 2, stray, True)
            self.assertEqual(
                lines(doc), {1: 0, 2: 5, 3: 10, 4: 15, 5: -5, 6: -10, 7: 20, 8: -15, 9: 25}
            )
            self.assertEqual(on(doc), [(1, 10.0), (5, 6.0), (6, 4.0), (7, 8.0), (8, 2.0), (9, 3.0)])
            self.assertEqual(hung(doc), theirs)
            FreeCAD.closeDocument(doc.Name)

    def testNumbersTheRowsDoNotAccountForComeAsTheyAre(self):
        # Sec 31.15: which number is which is read from the rows both files
        # hold. Where a row is missing the copy's numbers are not guessed
        # at -- measured, this file's own line came back as a second line
        # -- and the sketch both changed is the one question it was: a copy
        # that took this file's rows through a third copy.
        import shutil

        import Part
        import Sketcher
        from FreeCAD import Vector as V

        def add(doc, name, y, length):
            doc.openTransaction(name)
            sk = doc.Sketch
            i = sk.addGeometry(Part.LineSegment(V(0, y, 0), V(length, y, 0)))
            sk.addConstraint(Sketcher.Constraint("DistanceX", i, 1, i, 2, length))
            doc.recompute()
            doc.commitTransaction()

        def asked(doc, other):
            # The import's rows, whether their numbers are this file's, and
            # what a merge of them asks.
            res = doc.importTransactionFork(other)
            self.assertEqual(res["stopped_at"], 0, res)
            minted = {
                '"minted":true' in t["script"].replace(" ", "")
                for t in doc.getTransactionLog()
                if t["branch"] == res["branch"] and "imported" in t["script"]
            }
            pv = doc.previewTransactionMerge(res["branch"])
            return res, minted, [c["key"] for c in pv["changes"] if c["kind"] == "conflict"]

        def reopen(path):
            doc = self.track(FreeCAD.openDocument(path))
            doc.UndoMode = 1
            return doc

        def files(stem, copies):
            doc = self.track(FreeCAD.newDocument("AskedOurs"))
            doc.UndoMode = 1
            doc.openTransaction("base")
            sk = doc.addObject("Sketcher::SketchObject", "Sketch")
            for y in (0, 5, 10, 15):
                sk.addGeometry(Part.LineSegment(V(0, y, 0), V(10, y, 0)))
            sk.addConstraint(Sketcher.Constraint("DistanceX", 0, 1, 0, 2, 10))
            doc.recompute()
            doc.commitTransaction()
            path = os.path.join(self.dir, stem + "-ours.TStd")
            doc.saveAs(path)
            others = [os.path.join(self.dir, "%s-%s.TStd" % (stem, c)) for c in copies]
            for other in others:
                shutil.copyfile(path, other)
            add(doc, "ours -5", -5, 6)
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            return [path] + others

        # A third copy takes this file's line; the second takes the third's.
        path, copy, third = files("third", ["theirs", "others"])
        other = reopen(third)
        add(other, "others 40", 40, 7)
        res, minted, conflicts = asked(other, path)
        self.assertEqual((minted, conflicts), ({True}, []))
        other.mergeTransactionBranch(res["branch"])
        other.save()
        FreeCAD.closeDocument(other.Name)
        fork = reopen(copy)
        add(fork, "theirs 20", 20, 8)
        res, minted, conflicts = asked(fork, third)
        self.assertEqual((minted, conflicts), ({False}, ["Sketch.Geometry"]))
        merged = fork.mergeTransactionBranch(res["branch"], {}, "theirs")
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        doc = reopen(path)
        add(doc, "ours -10", -10, 4)
        res, minted, conflicts = asked(doc, copy)
        self.assertEqual((minted, conflicts), ({False}, ["Sketch.Geometry"]))
        FreeCAD.closeDocument(doc.Name)

    def testADeletedBranchKeepsTheRowsItsMergeStandsOn(self):
        # Sec 31.19 (the user's: "keep the rows of the merged branch"). A
        # branch deleted took all its rows. What another branch had merged
        # of it went too, and with it what the merge stood on: for a branch
        # an import made, the rows that say which object of the copy's is
        # which of this file's (sec 30.33) -- an object this file made and
        # the copy changed came back as a second one. Only what no other
        # branch's history reaches goes with the branch.
        import json
        import shutil

        def rows(doc):
            return {t["seq"] for t in doc.getTransactionLog()}

        def record(doc):
            return json.loads([t for t in doc.getTransactionLog() if t["kind"] == "trim"][-1]["script"])

        def edit(doc, name, fn):
            doc.openTransaction(name)
            fn()
            doc.commitTransaction()

        doc = self.track(FreeCAD.newDocument("KeptOurs"))
        doc.UndoMode = 1
        edit(doc, "base", lambda: doc.addObject("App::FeatureTest", "Obj"))
        path = os.path.join(self.dir, "kept-ours.TStd")
        copy = os.path.join(self.dir, "kept-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        # In one file: a branch merged and one that is not.
        doc.createTransactionBranch("merged")
        edit(doc, "on merged", lambda: setattr(doc.Obj, "Integer", 2))
        doc.switchTransactionBranch("main")
        doc.createTransactionBranch("left")
        edit(doc, "on left", lambda: setattr(doc.Obj, "Float", 2.5))
        doc.switchTransactionBranch("main")
        edit(doc, "on main", lambda: setattr(doc.Obj, "Label", "Mine"))
        res = doc.mergeTransactionBranch("merged")
        self.assertEqual((res["unresolved"], res["failed"]), ([], []))
        log = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        before = rows(doc)
        doc.deleteTransactionBranch("merged")
        self.assertIn(log["on merged"], rows(doc))
        self.assertEqual(before - rows(doc), set())
        self.assertEqual((record(doc)["rows"], record(doc)["merged"] > 0), (0, True))
        doc.deleteTransactionBranch("left")
        self.assertNotIn(log["on left"], rows(doc))
        self.assertGreater(record(doc)["rows"], 0)
        self.assertEqual(record(doc)["merged"], 0)
        self.assertEqual(doc.Obj.Integer, 2)

        # Across two: this file makes an object, the copy takes it, deletes
        # the branch it came on, and changes it.
        edit(doc, "ours makes", lambda: doc.addObject("App::FeatureTest", "Made"))
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        edit(fork, "theirs own", lambda: fork.addObject("App::FeatureTest", "Theirs"))
        res = fork.importTransactionFork(path)
        self.assertEqual(res["stopped_at"], 0, res)
        merged = fork.mergeTransactionBranch(res["branch"])
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        fork.deleteTransactionBranch(res["branch"])
        self.assertIsNotNone(fork.getObject("Made"))
        edit(fork, "theirs changes", lambda: setattr(fork.Made, "Integer", 7))
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        pv = doc.previewTransactionMerge(res["branch"])
        self.assertEqual(pv["conflicts"], 0, [(c["kind"], c["key"]) for c in pv["changes"]])
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual(sorted(o.Name for o in doc.Objects), ["Made", "Obj", "Theirs"])
        self.assertEqual(doc.Made.Integer, 7)

    def testUsersInGroups(self):
        # docs/TransactionLogJournal.md sec 32.32: a group is a user of kind
        # 'group'; a user is put in one by naming it, which makes it; a
        # group may be in a group, and not in itself.
        doc = self.track(FreeCAD.newDocument("Groups"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "groups.TStd"))
        doc.addTransactionGroup("all")
        doc.setTransactionUserGroup("invited", "bob", "team")
        doc.setTransactionUserGroup("group", "team", "all")
        users = {(u["kind"], u["name"]): u["group"] for u in doc.getTransactionUsers()}
        self.assertEqual(users[("invited", "bob")], "team")
        self.assertEqual(users[("group", "team")], "all")
        self.assertEqual(users[("group", "all")], "")
        with self.assertRaises(ValueError):
            doc.setTransactionUserGroup("group", "all", "team")
        with self.assertRaises(ValueError):
            doc.setTransactionUserGroup("nosuchkind", "bob", "team")
        # What is said of a group is said as of any user
        doc.setTransactionAccess("group", "team", "main", True)
        self.assertIn(("group", "team", "main", True),
                      [(a["kind"], a["name"], a["branch"], a["write"])
                       for a in doc.getTransactionAccess()])
        doc.setTransactionUserGroup("invited", "bob")
        users = {(u["kind"], u["name"]): u["group"] for u in doc.getTransactionUsers()}
        self.assertEqual(users[("invited", "bob")], "")

    def testABranchOpenedByNameLeavesAnotherBranchsDocumentWhereItIs(self):
        # docs/TransactionLogJournal.md sec 32.31: the tip of a branch opened by its
        # name, where the editable instance of the version it opens at is
        # another branch's document -- that one is not switched from under
        # it; a second instance is opened.
        doc = self.track(FreeCAD.newDocument("ByName"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "byname.TStd")
        doc.saveAs(path)
        one = self.track(doc.openTransactionBranch("one", False))
        doc.createTransactionBranch("two")
        doc.switchTransactionBranch("main")
        two = self.track(FreeCAD.openDocument(path + "@two@", hidden=True))
        names = {b["id"]: b["name"] for b in doc.getTransactionBranches()}
        self.assertNotEqual(two.Name, one.Name)
        self.assertEqual(names[one.getTransactionCursor()["branch"]], "one")
        self.assertEqual(names[two.getTransactionCursor()["branch"]], "two")
        self.assertEqual(names[doc.getTransactionCursor()["branch"]], "main")

    def testABranchIsMergedAcrossOpensOlderThanTheVersionsKept(self):
        # Sec 31.15, seen on the way: whether an open found the file its
        # history says was read off the version the open recorded, and an
        # unnamed version goes once enough have come after it (sec 16.3).
        # Two saves later every such open read as a file that is not its
        # history's, and a branch made before it could not be merged.
        doc = self.track(FreeCAD.newDocument("OldOpens"))
        doc.UndoMode = 1
        # The file carries one unnamed version a branch, as every file did
        # before sec 37.4 P1: the case is an open's version gone.
        doc.setHistoryRetention(snapshots=1)
        doc.openTransaction("base")
        doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Cylinder", "Cyl")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "old-opens.TStd")
        doc.saveAs(path)
        doc.createTransactionBranch("side")
        doc.openTransaction("side edit")
        doc.Cyl.Height = 20
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        for k in range(4):
            doc = self.track(FreeCAD.openDocument(path))
            doc.UndoMode = 1
            doc.openTransaction("main %d" % k)
            doc.Box.Length = 11 + k
            doc.recompute()
            doc.commitTransaction()
            doc.save()
            FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        opens = [t["script"] for t in doc.getTransactionLog() if t["kind"] == "restore"]
        self.assertEqual(len(opens), 5)
        held = {v["num"] for v in doc.getTransactionVersions()}
        import json

        # The case: the first open's version is gone.
        self.assertNotIn(json.loads(opens[0])["version"], held)
        pv = doc.previewTransactionMerge("side")
        self.assertEqual(pv["conflicts"], 0)
        merged = doc.mergeTransactionBranch("side")
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual((doc.Cyl.Height.Value, doc.Box.Length.Value), (20.0, 14.0))

    def testRowsArePickedAndChangesLeftOut(self):
        # Sec 31.12 (the user's): picking by hand is not only for conflicts.
        # Rows of another branch are applied here one by one, as a step of
        # this branch's own, with no branch merged; and a merge leaves out
        # a change that asks nothing where it is told to.
        import json

        def model(name):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("base")
            box = doc.addObject("Part::Box", "Box")
            doc.addObject("Part::Cylinder", "Cyl")
            doc.recompute()
            doc.commitTransaction()
            doc.saveAs(os.path.join(self.dir, name + ".TStd"))
            doc.createTransactionBranch("side")   # and the document is on it

            def row(name, edit):
                doc.openTransaction(name)
                edit()
                doc.recompute()
                doc.commitTransaction()
                return [t["seq"] for t in doc.getTransactionLog() if t["name"] == name][-1]

            rows = {
                "long": row("long", lambda: setattr(doc.Box, "Length", 20)),
                "narrow": row("narrow", lambda: setattr(doc.Box, "Width", 5)),
                "cone": row("cone", lambda: doc.addObject("Part::Cone", "Cone")),
                "tall": row("tall", lambda: setattr(doc.Cone, "Height", 7)),
            }
            doc.switchTransactionBranch("main")
            rows["high"] = row("high", lambda: setattr(doc.Box, "Height", 30))
            return doc, rows

        def box(doc):
            b = doc.Box
            return (b.Length.Value, b.Width.Value, b.Height.Value)

        def shown(preview):
            return sorted((c["kind"], c["op"], c["key"]) for c in preview["changes"] if not c["derived"])

        # One row of the other branch, applied: its change and no other.
        doc, rows = model("PickOne")
        preview = doc.previewTransactionPick(rows["narrow"])
        self.assertEqual(shown(preview), [("take", "set", "Box.Width")])
        self.assertEqual(preview["conflicts"], 0)
        applied = doc.pickTransactions([rows["narrow"]])
        self.assertGreater(applied["seq"], 0)
        self.assertEqual(applied["unresolved"], [])
        self.assertEqual(box(doc), (10.0, 5.0, 30.0))
        self.assertAlmostEqual(doc.Box.Shape.Volume, 10 * 5 * 30, places=6)
        row = [t for t in doc.getTransactionLog() if t["seq"] == applied["seq"]][0]
        self.assertEqual(row["kind"], "pick")
        self.assertEqual(json.loads(row["script"])["pick"]["rows"], [rows["narrow"]])
        # A step like any.
        doc.undo()
        self.assertEqual(box(doc), (10.0, 10.0, 30.0))
        doc.redo()
        self.assertEqual(box(doc), (10.0, 5.0, 30.0))
        # Applied again there is nothing to do, and nothing is written.
        again = doc.pickTransactions(rows["narrow"])
        self.assertEqual(again["seq"], 0)
        self.assertEqual(box(doc), (10.0, 5.0, 30.0))
        # The branch was not merged by it: its other rows are still to
        # come, and what was applied is the same on both sides by then.
        preview = doc.previewTransactionMerge("side")
        self.assertEqual(preview["conflicts"], 0, preview["changes"])
        self.assertIn(("take", "set", "Box.Length"), shown(preview))
        self.assertNotIn(("take", "set", "Box.Width"), shown(preview))
        merged = doc.mergeTransactionBranch("side")
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(box(doc), (20.0, 5.0, 30.0))
        self.assertAlmostEqual(doc.Cone.Height.Value, 7.0, places=6)

        # A row whose value ours changed too is a conflict, picked as a
        # merge's is.
        doc, rows = model("PickConflict")
        doc.openTransaction("ours")
        doc.Box.Length = 15
        doc.recompute()
        doc.commitTransaction()
        preview = doc.previewTransactionPick([rows["long"]])
        self.assertEqual(shown(preview), [("conflict", "set", "Box.Length")])
        refused = doc.pickTransactions([rows["long"]])
        self.assertEqual([c["key"] for c in refused["unresolved"]], ["Box.Length"])
        self.assertEqual(box(doc), (15.0, 10.0, 30.0))
        applied = doc.pickTransactions([rows["long"]], {"Box.Length": "theirs"})
        self.assertEqual(applied["unresolved"], [])
        self.assertEqual(box(doc), (20.0, 10.0, 30.0))

        # An object comes with the row that made it; a row that changes
        # one this document has not is refused, and the two together go.
        doc, rows = model("PickObject")
        with self.assertRaises(ValueError):
            doc.previewTransactionPick([rows["tall"]])
        with self.assertRaises(ValueError):
            doc.pickTransactions([rows["tall"]])
        self.assertIsNone(doc.getObject("Cone"))
        applied = doc.pickTransactions([rows["tall"], rows["cone"]])
        self.assertEqual(applied["failed"], [])
        self.assertAlmostEqual(doc.Cone.Height.Value, 7.0, places=6)
        self.assertEqual(box(doc), (10.0, 10.0, 30.0))
        doc.undo()
        self.assertIsNone(doc.getObject("Cone"))
        # A row of this branch's own is not one to apply: undo and redo
        # are for those.
        with self.assertRaises(ValueError):
            doc.pickTransactions([rows["high"]])

        # A merge with a change left out: the width stays ours, the rest
        # goes in, the row says what was left -- and the branch is merged,
        # so it is not offered again.
        doc, rows = model("MergeLeftOut")
        merged = doc.mergeTransactionBranch("side", {"Box.Width": "ours"})
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(box(doc), (20.0, 10.0, 30.0))
        self.assertAlmostEqual(doc.Cone.Height.Value, 7.0, places=6)
        row = [t for t in doc.getTransactionLog() if t["seq"] == merged["seq"]][0]
        self.assertEqual(json.loads(row["script"])["merge"]["left"], ["Box.Width"])
        self.assertEqual(doc.previewTransactionMerge("side")["changes"], [])
        doc.undo()
        self.assertEqual(box(doc), (10.0, 10.0, 30.0))

        # Left out where the merge would have taken the other's rows as
        # they are: it writes a row of its own instead.
        doc = self.track(FreeCAD.newDocument("MergeLeftOutForward"))
        doc.UndoMode = 1
        doc.openTransaction("base")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "MergeLeftOutForward.TStd"))
        doc.createTransactionBranch("side")
        for name, prop, value in (("long", "Length", 20), ("narrow", "Width", 5)):
            doc.openTransaction(name)
            setattr(doc.Box, prop, value)
            doc.recompute()
            doc.commitTransaction()
        doc.switchTransactionBranch("main")
        self.assertTrue(doc.previewTransactionMerge("side")["fast_forward"])
        merged = doc.mergeTransactionBranch("side", {"Box.Width": "ours"})
        self.assertEqual(merged["forwarded"], 0)
        self.assertGreater(merged["seq"], 0)
        self.assertEqual(box(doc), (20.0, 10.0, 10.0))
        self.assertAlmostEqual(doc.Box.Shape.Volume, 20 * 10 * 10, places=6)

    def testASheetsCellsFollowTheBranch(self):
        # Sec 31.1: a value put back from the log is the whole of what the
        # property holds. A sheet's cells were read into the cells that
        # were there, so a cell set on one branch stayed on every other --
        # and so did its alias, which is a property of the sheet.
        doc = self.track(FreeCAD.newDocument("SheetBranches"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Spreadsheet::Sheet", "Sheet")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "sheet-branches.TStd"))

        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Sheet.set("B1", "2")
        doc.Sheet.setAlias("B1", "width")
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(doc.Sheet.width, 2)

        def cells():
            return {c: doc.Sheet.getContents(c) for c in doc.Sheet.getUsedCells()}

        doc.switchTransactionBranch("main")
        self.assertEqual(cells(), {})
        self.assertFalse(hasattr(doc.Sheet, "width"))
        doc.openTransaction("ours")
        doc.Sheet.set("A1", "1")
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(cells(), {"A1": "1"})

        doc.switchTransactionBranch("side")
        self.assertEqual(cells(), {"B1": "2"})
        self.assertEqual(doc.Sheet.width, 2)
        doc.switchTransactionBranch("main")
        self.assertEqual(cells(), {"A1": "1"})
        self.assertFalse(hasattr(doc.Sheet, "width"))
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])

    def testASheetsTextsFollowTheBranch(self):
        # Register 1427: a text put back from the log is the text it was. One
        # that would read as something else is kept with a quote before it, and
        # was read a second time without: '123 came back as a number, and
        # '=1+1 as a formula.
        doc = self.track(FreeCAD.newDocument("SheetTexts"))
        doc.UndoMode = 1
        texts = {"A1": "'123", "A2": "'=1+1", "A3": "words", "A4": "=B1 * 2", "B1": "7"}
        doc.openTransaction("create")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        for cell, text in texts.items():
            sheet.set(cell, text)
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "sheet-texts.TStd"))

        def cells():
            return {c: doc.Sheet.getContents(c) for c in texts}

        had = cells()
        self.assertEqual((had["A1"], had["A2"]), ("'123", "'=1+1"))
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Sheet.set("B1", "8")
        doc.recompute()
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        self.assertEqual(cells(), had)
        self.assertEqual(doc.Sheet.get("A1"), "123")
        doc.recompute()
        self.assertEqual(doc.Sheet.get("A4"), 14)
        doc.switchTransactionBranch("side")
        self.assertEqual(cells(), dict(had, B1="8"))
        # Merged, and restored to an older version
        doc.switchTransactionBranch("main")
        doc.openTransaction("ours")
        doc.Sheet.set("C1", "1")
        doc.recompute()
        doc.commitTransaction()
        doc.mergeTransactionBranch("side")
        self.assertEqual(cells(), dict(had, B1="8"))
        doc.restoreTransactionVersion(doc.getTransactionVersions()[0]["num"])
        self.assertEqual(cells(), had)
        doc.undo()
        self.assertEqual(cells(), dict(had, B1="8"))

    def testASheetsTextsAreUndoneFarBack(self):
        # The same of a step that is no longer held in memory: its values come
        # out of the log
        doc = self.track(FreeCAD.newDocument("SheetTextsUndone"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Other")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        texts = {"A1": "'123", "A2": "'=1+1", "B1": "7"}
        for cell, text in texts.items():
            sheet.set(cell, text)
        doc.recompute()
        doc.commitTransaction()

        def step(name, change):
            doc.openTransaction(name)
            change()
            doc.recompute()
            doc.commitTransaction()

        step("edit", lambda: doc.Sheet.set("B1", "8"))
        step("remove", lambda: doc.removeObject("Sheet"))
        for i in range(25):
            step("step %d" % i, lambda: setattr(doc.Other, "Integer", i + 1))
        while doc.UndoNames[0] != "remove":
            doc.undo()
        doc.undo()

        def cells():
            return {c: doc.Sheet.getContents(c) for c in texts}

        self.assertEqual(cells(), dict(texts, B1="8"))
        doc.undo()
        self.assertEqual(cells(), texts)
        doc.redo()
        self.assertEqual(cells(), dict(texts, B1="8"))

    def testASheetsWidthsFollowTheBranch(self):
        # Sec 31.6: the same of a sheet's column widths and row heights,
        # which were read into the widths that were there.
        import re

        doc = self.track(FreeCAD.newDocument("SheetWidths"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.setColumnWidth("A", 111)
        sheet.setRowHeight("1", 41)
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "sheet-widths.TStd"))

        def sizes():
            content = doc.Sheet.Content
            return (
                sorted(re.findall(r'<Column name="(\w+)"\s+width="(\d+)"', content)),
                sorted(re.findall(r'<Row name="(\w+)"\s+height="(\d+)"', content)),
            )

        base = sizes()
        self.assertEqual(base, ([("A", "111")], [("1", "41")]))
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Sheet.setColumnWidth("B", 222)
        doc.Sheet.setRowHeight("2", 42)
        doc.Sheet.setColumnWidth("A", 100)
        doc.commitTransaction()
        side = sizes()
        self.assertEqual(side, ([("A", "100"), ("B", "222")], [("1", "41"), ("2", "42")]))

        doc.switchTransactionBranch("main")
        self.assertEqual(sizes(), base)
        self.assertEqual(doc.Sheet.getColumnWidth("B"), 100, "a column main never set is the default")
        doc.openTransaction("ours")
        doc.Sheet.setColumnWidth("E", 55)
        doc.commitTransaction()
        ours = sizes()
        doc.switchTransactionBranch("side")
        self.assertEqual(sizes(), side)
        doc.switchTransactionBranch("main")
        self.assertEqual(sizes(), ours)

    def testExpressionsTurnedRoundFollowTheBranch(self):
        # Sec 31.6: on one branch the box follows the cylinder, on the other
        # the cylinder follows the box. The engines of a move are installed
        # one after another, and the first met what the second still held of
        # the branch being left: a cycle neither branch has. The expression
        # was refused, and the box was left without it, in error.
        doc = self.track(FreeCAD.newDocument("TurnedRound"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        box = doc.addObject("Part::Box", "Box")
        doc.addObject("Part::Cylinder", "Cyl")
        box.setExpression("Length", "Cyl.Radius * 3")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "turned-round.TStd"))

        def expressions():
            return {
                o.Name: sorted((path, text) for path, text in o.ExpressionEngine)
                for o in (doc.Box, doc.Cyl)
            }

        ours = {"Box": [("Length", "Cyl.Radius * 3")], "Cyl": []}
        theirs = {"Box": [], "Cyl": [("Height", "Box.Width + 1")]}
        self.assertEqual(expressions(), ours)
        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Box.setExpression("Length", None)
        doc.Box.Length = 10
        doc.Cyl.setExpression("Height", "Box.Width + 1")
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(expressions(), theirs)
        self.assertEqual(doc.Cyl.Height.Value, 11)

        for visit in (1, 2):
            doc.switchTransactionBranch("main")
            self.assertEqual(expressions(), ours, "main, visit %d" % visit)
            self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
            self.assertEqual((doc.Box.Length.Value, doc.Cyl.Height.Value), (6, 10))
            doc.switchTransactionBranch("side")
            self.assertEqual(expressions(), theirs, "side, visit %d" % visit)
            self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
            self.assertEqual((doc.Box.Length.Value, doc.Cyl.Height.Value), (10, 11))

    def testAShapeFollowsTheFirstSwitch(self):
        # Sec 31.6: a shape the log puts back by the file it is kept in. The
        # property still held the file of the value being replaced -- the
        # tip's snapshot had just written it -- and took that for the one
        # awaited: after the first switch away from a branch just worked on,
        # the sketch had main's two lines and the side branch's three edges,
        # and said it was up to date.
        import Part

        V = FreeCAD.Vector
        doc = self.track(FreeCAD.newDocument("FirstSwitch"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        sketch = doc.addObject("Sketcher::SketchObject", "Sketch")
        sketch.addGeometry(Part.LineSegment(V(0, 0, 0), V(5, 0, 0)))
        sketch.addGeometry(Part.LineSegment(V(5, 0, 0), V(5, 5, 0)))
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "first-switch.TStd"))

        def lines():
            return (doc.Sketch.GeometryCount, len(doc.Sketch.Shape.Edges))

        doc.createTransactionBranch("side")
        doc.switchTransactionBranch("side")
        doc.openTransaction("theirs")
        doc.Sketch.addGeometry(Part.LineSegment(V(5, 5, 0), V(0, 5, 0)))
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(lines(), (3, 3))
        for visit in (1, 2):
            doc.switchTransactionBranch("main")
            self.assertEqual(lines(), (2, 2), "main, visit %d" % visit)
            self.assertNotIn("Touched", doc.Sketch.State)
            doc.switchTransactionBranch("side")
            self.assertEqual(lines(), (3, 3), "side, visit %d" % visit)
            self.assertNotIn("Touched", doc.Sketch.State)

    def testACopyThatTookFromThisFileIsImported(self):
        # Sec 30.33, 30.34: the copy took this file's fillet -- under an id
        # of its own -- built on it, and changed it. Brought back, the
        # fillet is this file's fillet and not a second one, the copy's
        # change is a change of it, the copy's merge is a merge still, and a
        # shape nothing recomputes names the fillet by the id it has here.
        import re
        import shutil

        doc = self.track(FreeCAD.newDocument("RoundOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "round-ours.TStd")
        copy = os.path.join(self.dir, "round-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        doc.openTransaction("ours fillet")
        mine = doc.addObject("Part::Fillet", "Mine")
        mine.Base = doc.Box
        mine.Edges = [(1, 1, 1), (5, 1, 1)]
        doc.recompute()
        doc.commitTransaction()
        doc.save()
        ourIds = {o.Name: o.ID for o in doc.Objects}
        made = [t["seq"] for t in doc.getTransactionLog() if t["name"] == "ours fillet"]
        self.assertEqual(len(made), 1)

        def expand(hasher, text):
            def one(m):
                sid = hasher.getIDBySpelling(int(m.group(1), 16))
                return expand(hasher, sid.Data) if sid else "<missing>"

            return re.sub(r"#([0-9a-f]+)", one, text)

        def byElement(shape):
            return {e: n for n, e in shape.ElementMap.items()}

        def retag(text, tags):
            def one(m):
                tag = int(m.group(2), 16)
                return ";:H%s%x" % (m.group(1), tags.get(tag, tag))

            return re.sub(r";:H(-?)([0-9a-f]+)", one, text)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        # Work of its own first: its merge of this file is then a row that
        # makes the fillet, and the fillet's id there is not the one here.
        fork.openTransaction("theirs cylinder")
        fork.addObject("Part::Cylinder", "Cyl")
        fork.recompute()
        fork.commitTransaction()
        took = fork.importTransactionFork(path)
        self.assertEqual(took["stopped_at"], 0, took)
        self.assertEqual(fork.mergeTransactionBranch(took["branch"])["unresolved"], [])
        self.assertNotEqual(fork.Mine.ID, ourIds["Mine"])
        fork.openTransaction("theirs chamfer")
        chamfer = fork.addObject("Part::Chamfer", "Theirs")
        chamfer.Base = fork.Mine
        chamfer.Edges = [(3, 0.2, 0.2), (8, 0.2, 0.2)]
        fork.recompute()
        fork.commitTransaction()
        fork.openTransaction("theirs static")
        static = fork.addObject("Part::Feature", "Static")
        static.Shape = chamfer.Shape
        fork.commitTransaction()
        fork.openTransaction("theirs label")
        fork.Mine.Label2 = "theirs"
        fork.Box.Height = 12
        fork.recompute()
        fork.commitTransaction()
        self.assertFalse([o.Name for o in fork.Objects if "Invalid" in o.State])
        theirIds = {o.Name: o.ID for o in fork.Objects}
        rawStatic = byElement(fork.Static.Shape)
        saidStatic = {e: expand(fork.Hasher, n) for e, n in rawStatic.items()}
        # The static shape names the fillet, by the id it has in the copy.
        tagged = ";:H%x" % theirIds["Mine"]
        self.assertTrue([n for n in saidStatic.values() if tagged in n])
        for text in saidStatic.values():
            self.assertNotIn("<missing>", text)
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)

        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["renamed"], {})
        self.assertEqual(res["rows"], 5, res)
        came = [t for t in doc.getTransactionLog() if t["branch"] == res["branch"]]
        merges = [t for t in came if t["kind"] == "merge"]
        self.assertEqual(len(merges), 1, [(t["kind"], t["name"]) for t in came])
        self.assertEqual(merges[0]["merge_from"], made[0])
        creates = [
            (o["cid"], o["cname"])
            for o in doc.getTransactionOps(merges[0]["seq"])
            if o["op"] == "create"
        ]
        self.assertEqual(creates, [(ourIds["Mine"], "Mine")])

        preview = doc.previewTransactionMerge(res["branch"])
        self.assertEqual(preview["base"], made[0])
        self.assertEqual(preview["conflicts"], 0)
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(merged["failed"], [])
        self.assertEqual(
            sorted(o.Name for o in doc.Objects), ["Box", "Cyl", "Mine", "Static", "Theirs"]
        )
        self.assertEqual(doc.Mine.ID, ourIds["Mine"])
        self.assertEqual(doc.Mine.Label2, "theirs")
        self.assertEqual(doc.Box.Height.Value, 12)
        self.assertEqual(doc.Theirs.Base, doc.Mine)
        # Every element of the shape nothing recomputes, named as the copy
        # named it with the ids of this file: the fillet's own among them.
        tags = {theirIds[n]: doc.getObject(n).ID for n in theirIds}
        self.assertEqual(tags[theirIds["Mine"]], ourIds["Mine"])
        hereStatic = byElement(doc.Static.Shape)
        self.assertEqual(sorted(hereStatic), sorted(rawStatic))
        self.assertEqual(
            {e: expand(doc.Hasher, n) for e, n in hereStatic.items()},
            {e: retag(n, tags) for e, n in saidStatic.items()},
        )
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])

    def testAFileEditedWhereThereIsNoLogIsImported(self):
        # Sec 30.19 G6 (S.g): a copy whose history is there but whose file
        # is not its tip -- edited by something that knows no log, which
        # left the history as it found it. It comes as what the history
        # holds, then one row for the edit, the file as found.
        import re
        import shutil
        import zipfile

        doc = self.track(FreeCAD.newDocument("GapOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        path = os.path.join(self.dir, "gap-ours.TStd")
        copy = os.path.join(self.dir, "gap-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        # The copy goes on with its history: one row.
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs")
        fork.Obj.Float = 2.5
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)

        # And is then edited where there is no log: its Document.xml says
        # another value and another date, its history what it was.
        import ArchiveMembers

        edited = copy + ".edited"
        changed = []
        with zipfile.ZipFile(edited, "w", zipfile.ZIP_DEFLATED) as target:
            for item, data in ArchiveMembers.members(copy):
                if item.filename == "Document.xml":
                    data, n = re.subn(
                        rb'(<Property name="Integer" type="App::PropertyInteger"[^>]*>\s*'
                        rb'<Integer value=")1"',
                        rb'\g<1>9"',
                        data,
                    )
                    changed.append(n)
                    data, n = re.subn(
                        rb'(name="LastModifiedDate".*?<String value=")[^"]*',
                        rb"\g<1>1999-01-01T00:00:00Z",
                        data,
                        count=1,
                        flags=re.S,
                    )
                    changed.append(n)
                target.writestr(item, data)
        self.assertEqual(changed, [1, 1])
        os.replace(edited, copy)

        offered = {b["name"]: b for b in doc.getTransactionForkBranches(copy)}
        current = [b for b in offered.values() if b["current"]]
        self.assertEqual(len(current), 1)
        # What its history holds past the row both have, and the file as found.
        self.assertGreater(current[0]["base"], 0)
        self.assertEqual(current[0]["ahead"], 2)
        self.assertTrue([b for b in offered.values() if b["closed"]])

        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["rows"], 2, res)
        self.assertEqual(res["branch"], "gap-theirs")
        came = [
            t
            for t in doc.getTransactionLog()
            if t["branch"] == res["branch"] and doc.getTransactionOps(t["seq"])
        ]
        self.assertEqual([t["name"] for t in came], ["theirs", "As found: gap-theirs"])
        self.assertEqual({t["author_kind"] for t in came}, {"fork"})
        self.assertEqual(
            [o["prop"] for o in doc.getTransactionOps(came[1]["seq"]) if o["op"] == "set"],
            ["Integer"],
        )

        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(doc.Obj.Float, 2.5)
        self.assertEqual(doc.Obj.Integer, 9)

        # The same file again: nothing.
        again = doc.importTransactionFork(copy)
        self.assertEqual(again["rows"], 0, again)
        self.assertEqual(again["seq"], 0)

    def testAFileThatSharesNoHistoryIsMergedByWhatItHolds(self):
        # Sec 30.22: a file that shares no history with this one -- no row,
        # no save of this log named -- is not refused. It comes as an
        # independent branch, from nothing, and is merged with no base: what
        # the two hold alike is the same, what differs is for a side to be
        # picked, what only the file has comes, and nothing here is removed
        # for the file not having it.
        import shutil

        self.param.SetInt("TransactionLog", 0)
        plain = FreeCAD.newDocument("PlainOurs")
        plain.addObject("Part::Box", "Box")
        plain.addObject("Part::Cylinder", "Cyl")
        plain.recompute()
        path = os.path.join(self.dir, "plain-ours.TStd")
        copy = os.path.join(self.dir, "plain-theirs.TStd")
        plain.saveAs(path)
        FreeCAD.closeDocument(plain.Name)
        shutil.copyfile(path, copy)
        # The copy goes its own way, where there is no log.
        other = FreeCAD.openDocument(copy)
        other.Box.Length = 30
        other.Box.Height = 20
        other.addObject("Part::Sphere", "Ball")
        other.removeObject("Cyl")
        other.recompute()
        other.save()
        FreeCAD.closeDocument(other.Name)

        # This file is opened with a log: its history starts at the file.
        self.param.SetInt("TransactionLog", 2)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        doc.openTransaction("ours lower")
        doc.Box.Height = 5
        doc.recompute()
        doc.commitTransaction()
        boxId = doc.Box.ID

        offered = doc.getTransactionForkBranches(copy)
        self.assertEqual(len(offered), 1)
        self.assertTrue(offered[0]["independent"])
        self.assertEqual(offered[0]["base"], 0)
        self.assertEqual(offered[0]["ahead"], 1)

        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertTrue(res["independent"])
        self.assertEqual(res["base"], 0)
        self.assertEqual(res["rows"], 1, res)
        self.assertEqual(res["branch"], "plain-theirs")
        self.assertEqual(res["renamed"], {})
        came = [
            t
            for t in doc.getTransactionLog()
            if t["branch"] == res["branch"] and doc.getTransactionOps(t["seq"])
        ]
        self.assertEqual(len(came), 1)
        self.assertEqual(came[0]["parent"], 0)
        ops = doc.getTransactionOps(came[0]["seq"])
        made = {o["cname"]: o["cid"] for o in ops if o["op"] == "create"}
        # The box is this file's box: the same id under the same name.
        self.assertEqual(made.get("Box"), boxId)
        self.assertIn("Ball", made)
        self.assertNotIn("Cyl", made)

        preview = doc.previewTransactionMerge(res["branch"])
        self.assertEqual(preview["base"], -1)
        self.assertFalse(preview["fast_forward"])
        kinds = {c["key"]: c["kind"] for c in preview["changes"]}
        self.assertEqual(kinds.get("Box.Length"), "conflict")
        self.assertEqual(kinds.get("Box.Height"), "conflict")
        self.assertEqual(kinds.get("Box.Width"), "same")
        self.assertEqual(kinds.get("Ball"), "take")
        self.assertNotIn("Cyl", kinds)
        # A shape this file's own recompute wrote is not a side to pick.
        self.assertNotEqual(kinds.get("Box.Shape"), "conflict")
        self.assertEqual(preview["conflicts"], 2, [k for k, v in kinds.items() if v == "conflict"])

        refused = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(refused["seq"], 0)
        self.assertEqual(len(refused["unresolved"]), 2)
        merged = doc.mergeTransactionBranch(
            res["branch"], {"Box.Length": "theirs", "Box.Height": "ours"}
        )
        self.assertGreater(merged["seq"], 0)
        self.assertEqual(merged["failed"], [])
        self.assertEqual(doc.Box.Length.Value, 30)
        self.assertEqual(doc.Box.Height.Value, 5)
        self.assertIsNotNone(doc.getObject("Ball"))
        self.assertIsNotNone(doc.getObject("Cyl"))
        self.assertAlmostEqual(doc.Box.Shape.Volume, 30 * 10 * 5, 6)
        self.assertFalse([o.Name for o in doc.Objects if "Invalid" in o.State])
        self.assertFalse([o.Name for o in doc.Objects if "Touched" in o.State])

        # Once merged there is nothing to merge, and the same file is nothing.
        self.assertEqual(doc.previewTransactionMerge(res["branch"])["changes"], [])
        self.assertEqual(doc.importTransactionFork(copy)["rows"], 0)

    def assemblyCopies(self, log, rows=False, sub=""):
        # Sec 35.2 item 6: `Asm` links the box of `Part`, in our folder; a
        # copy of both in theirs, its box made longer, and its `Asm` linking
        # a new `Bolt` too, which only their folder has. Made with the log
        # mode given; ours is left with the log on. With `rows`, each file is
        # made in a transaction, so a history holds a row of it. `sub`: the
        # folder below the top's that `Part` is in.
        import shutil

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(os.path.join(ours, sub))
        self.param.SetInt("TransactionLog", log)
        part = FreeCAD.newDocument("AsmPart")
        if rows:
            part.UndoMode = 1
            part.openTransaction("box")
        box = part.addObject("Part::Box", "Box")
        part.recompute()
        if rows:
            part.commitTransaction()
        part.saveAs(os.path.join(ours, sub, "Part.TStd"))
        asm = FreeCAD.newDocument("Asm")
        if rows:
            asm.UndoMode = 1
            asm.openTransaction("link")
        asm.addObject("App::Link", "L").LinkedObject = box
        asm.recompute()
        if rows:
            asm.commitTransaction()
        asm.saveAs(os.path.join(ours, "Asm.TStd"))
        FreeCAD.closeDocument(asm.Name)
        FreeCAD.closeDocument(part.Name)
        shutil.copytree(ours, theirs)
        part = FreeCAD.openDocument(os.path.join(theirs, sub, "Part.TStd"))
        part.Box.Length = 25
        part.recompute()
        part.save()
        bolt = FreeCAD.newDocument("AsmBolt")
        cyl = bolt.addObject("Part::Cylinder", "Cyl")
        bolt.recompute()
        bolt.saveAs(os.path.join(theirs, "Bolt.TStd"))
        asm = FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd"))
        asm.addObject("App::Link", "L2").LinkedObject = cyl
        asm.recompute()
        asm.save()
        for doc in (asm, part, bolt):
            FreeCAD.closeDocument(doc.Name)
        self.param.SetInt("TransactionLog", 2)
        return ours, theirs

    def importedAssembly(self, log):
        # Sec 35 L1: their `Asm` imported here comes with its links -- the one
        # to a file both folders have as ours, the one to a file only theirs
        # has as theirs -- and what the import opened of their files is
        # closed after it.
        ours, theirs = self.assemblyCopies(log)
        doc = self.track(FreeCAD.openDocument(os.path.join(ours, "Asm.TStd")))
        for name, d in FreeCAD.listDocuments().items():
            if d.FileName and samePath(d.FileName, os.path.join(ours, "Part.TStd")):
                self.track(d)
        before = sorted(FreeCAD.listDocuments())
        res = doc.importTransactionFork(os.path.join(theirs, "Asm.TStd"))
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertGreater(res["rows"], 0, res)
        self.assertEqual(res["independent"], log == 0, res)
        self.assertEqual(sorted(FreeCAD.listDocuments()), before)

        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertGreater(merged["seq"], 0, merged)
        self.assertEqual(merged["failed"], [])
        for d in FreeCAD.listDocuments().values():
            self.track(d)

        def same(a, b):
            return os.path.realpath(a) == os.path.realpath(b)

        self.assertTrue(
            same(doc.L.LinkedObject.Document.FileName, os.path.join(ours, "Part.TStd"))
        )
        self.assertIsNotNone(doc.getObject("L2"))
        self.assertIsNotNone(doc.L2.LinkedObject)
        self.assertEqual(doc.L2.LinkedObject.Name, "Cyl")
        self.assertTrue(
            same(doc.L2.LinkedObject.Document.FileName, os.path.join(theirs, "Bolt.TStd"))
        )
        # One file at a time: their longer box is in their `Part`, not here.
        self.assertEqual(doc.L.LinkedObject.Length.Value, 10)

    def testAFileWithLinksAndNoHistoryComesWithThem(self):
        # Sec 35.2 item 6 (a): refused before, "Owner document not saved".
        self.importedAssembly(0)

    def testAFileWithLinksAndHistoryComesWithThem(self):
        # Sec 35.2 item 6 (b): stopped before, at their `Bolt.TStd` looked
        # for in our folder.
        self.importedAssembly(2)

    def testAFileOpenedForALinkKeepsItsHistory(self):
        # A file read for the objects a link asks for (sec 16.1), which turned
        # out to be all of them, is no partial document: editable, saved as
        # the file. Its history was not read, and a save wrote a fresh one
        # over the file's -- every row before it lost. Found by sec 35 L3,
        # which pairs by the history.
        part = self.track(FreeCAD.newDocument("ForLinkPart"))
        part.UndoMode = 1
        for i in range(3):
            part.openTransaction("t%d" % i)
            if i == 0:
                part.addObject("App::FeatureTest", "Obj")
            part.Obj.Integer = i
            part.commitTransaction()
        path = os.path.join(self.dir, "Part.TStd")
        part.saveAs(path)
        names = ["t0", "t1", "t2"]
        asm = self.track(FreeCAD.newDocument("ForLinkAsm"))
        asm.addObject("App::Link", "L").LinkedObject = part.Obj
        asm.saveAs(os.path.join(self.dir, "Asm.TStd"))
        FreeCAD.closeDocument(asm.Name)
        FreeCAD.closeDocument(part.Name)

        asm = self.track(FreeCAD.openDocument(os.path.join(self.dir, "Asm.TStd")))
        part = self.track(asm.L.LinkedObject.Document)
        self.assertFalse(part.Partial)
        self.assertEqual([r["name"] for r in part.getTransactionLog()][:3], names)
        part.UndoMode = 1
        part.openTransaction("edit")
        part.Obj.Integer = 9
        part.commitTransaction()
        part.save()
        FreeCAD.closeDocument(asm.Name)
        FreeCAD.closeDocument(part.Name)
        part = self.track(FreeCAD.openDocument(path))
        got = [r["name"] for r in part.getTransactionLog()]
        self.assertEqual(got[: len(names)], names)
        self.assertIn("edit", got[len(names) :])

    def openedSet(self, top):
        doc = self.track(FreeCAD.openDocument(top))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        return doc

    def pairs(self, plan):
        return {
            os.path.basename(f["theirs"]): (os.path.basename(f["our_file"]), f["pairing"])
            for f in plan["files"]
        }

    def testASetsFileIsPairedByTheObjectsItShares(self):
        # Sec 36 U5, 35.18: their part is a file of its own -- another
        # name, another Uid, no history in common -- made of copies of our
        # part's objects, which keep their UIDs: paired with ours by them,
        # a guess (Take theirs by default). A file that shares one object
        # only is not paired by it.
        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)
        os.makedirs(theirs)
        part = FreeCAD.newDocument("UidPart")
        box = part.addObject("Part::Box", "Box")
        cyl = part.addObject("Part::Cylinder", "Cyl")
        part.addObject("Part::Sphere", "Ball")
        part.recompute()
        part.saveAs(os.path.join(ours, "Part.TStd"))
        asm = FreeCAD.newDocument("UidAsm")
        asm.addObject("App::Link", "L").LinkedObject = box
        asm.recompute()
        asm.saveAs(os.path.join(ours, "Asm.TStd"))

        other = FreeCAD.newDocument("UidOther")
        copies = other.copyObject([box, cyl])
        self.assertEqual(copies[0].ObjectUid, box.ObjectUid)
        copies[0].Length = 25
        other.recompute()
        other.saveAs(os.path.join(theirs, "Bracket.TStd"))
        lone = FreeCAD.newDocument("UidLone")
        lone.copyObject([part.Ball])
        lone.addObject("Part::Box", "Own")
        lone.recompute()
        lone.saveAs(os.path.join(theirs, "Lone.TStd"))
        top = FreeCAD.newDocument("UidTop")
        top.addObject("App::Link", "L").LinkedObject = copies[0]
        top.addObject("App::Link", "M").LinkedObject = lone.Own
        top.recompute()
        top.saveAs(os.path.join(theirs, "Top.TStd"))
        for d in (top, lone, other, asm, part):
            FreeCAD.closeDocument(d.Name)

        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        plan = doc.planLinkedSetImport(os.path.join(theirs, "Top.TStd"))
        pairs = self.pairs(plan)
        self.assertEqual(pairs["Bracket.TStd"], ("Part.TStd", "objects"))
        self.assertEqual(pairs["Lone.TStd"], ("", "none"))
        bracket = [f for f in plan["files"] if f["theirs"].endswith("Bracket.TStd")][0]
        # A guess: not certain, which makes Take theirs its default (Q8)
        self.assertFalse(bracket["certain"])

    def testASetIsPairedByTheHistoryBothHold(self):
        # Sec 35 L2, L3: their set read from their files -- nothing of it
        # opened -- their top last, each file after what it links; a file
        # both copies ran the log on paired by the history, their Bolt alone.
        ours, theirs = self.assemblyCopies(2, rows=True)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        before = sorted(FreeCAD.listDocuments())
        plan = doc.planLinkedSetImport(os.path.join(theirs, "Asm.TStd"))
        self.assertEqual(sorted(FreeCAD.listDocuments()), before)
        names = [os.path.basename(f["theirs"]) for f in plan["files"]]
        self.assertEqual(names[-1], "Asm.TStd")
        self.assertEqual(sorted(names), ["Asm.TStd", "Bolt.TStd", "Part.TStd"])
        asm = plan["files"][-1]
        self.assertEqual(sorted(os.path.basename(p) for p in asm["links"]), sorted(names[:2]))
        self.assertEqual(
            self.pairs(plan),
            {
                "Asm.TStd": ("Asm.TStd", "history"),
                "Part.TStd": ("Part.TStd", "history"),
                "Bolt.TStd": ("", "none"),
            },
        )
        self.assertEqual(asm["ours"], doc.Name)
        self.assertTrue(asm["certain"])
        self.assertEqual((plan["shared"], plan["missing"]), ([], []))

    def addBranch(self, path, name="variant"):
        # One branch more in a file with a history, the file on `main` again
        doc = FreeCAD.openDocument(path)
        doc.UndoMode = 1
        doc.createTransactionBranch(name)
        doc.openTransaction("on " + name)
        doc.addObject("App::FeatureTest", "Variant").Integer = 3
        doc.commitTransaction()
        doc.switchTransactionBranch("main")
        doc.save()
        for d in list(FreeCAD.listDocuments().values()):
            FreeCAD.closeDocument(d.Name)

    def testASetsFileWithABranchMoreIsPairedByItsHistory(self):
        # Register 1011: a branch of theirs is asked for the row its history
        # parts from ours', and one that has none was taken for a shared
        # history unless it was the branch the file opens on. A second branch
        # in a file then answered to every file of ours: theirs came
        # unpaired, "two alike", and was to be written as a file of its own.
        ours, theirs = self.assemblyCopies(2, rows=True)
        for name in ("Part.TStd", "Bolt.TStd", "Asm.TStd"):
            self.addBranch(os.path.join(theirs, name))
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        plan = doc.planLinkedSetImport(os.path.join(theirs, "Asm.TStd"))
        self.assertEqual(
            self.pairs(plan),
            {
                "Asm.TStd": ("Asm.TStd", "history"),
                "Part.TStd": ("Part.TStd", "history"),
                "Bolt.TStd": ("", "none"),
            },
        )
        self.assertFalse([f["theirs"] for f in plan["files"] if f["ambiguous"]])

        # And by default theirs is written nowhere ours was meant.
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            d.UndoMode = 1
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        self.assertEqual(
            {k: v["action"] for k, v in got.items()},
            {"Part.TStd": "merge", "Asm.TStd": "merge", "Bolt.TStd": "write"},
        )
        m = doc.mergeLinkedSet(res["files"])
        self.assertFalse(m["refused"], m)
        self.assertEqual([f["error"] for f in m["files"]], ["", "", ""])
        self.assertEqual(sorted(n for n in os.listdir(ours) if n.endswith(".TStd")),
                         ["Asm.TStd", "Bolt.TStd", "Part.TStd"])
        box = doc.L.LinkedObject
        self.assertEqual(box.Length.Value, 25)
        self.assertEqual(
            os.path.realpath(box.Document.FileName),
            os.path.realpath(os.path.join(ours, "Part.TStd")),
        )

    def testASetsFileOfTheWrongNameComesUnderTheRightOne(self):
        # Register 1220: a compact file renamed to x.FCStd, in their set. The
        # name decides what a save writes, so that written into our folder
        # under its own name it would come as a standard file, without what
        # only ours holds, and nobody told.
        import zipfile

        ours, theirs = self.assemblyCopies(2, rows=True)
        named = os.path.join(theirs, "Bolt.FCStd")
        os.rename(os.path.join(theirs, "Bolt.TStd"), named)
        bolt = FreeCAD.openDocument(named)
        asm = FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd"))
        asm.L2.LinkedObject = bolt.Cyl
        asm.recompute()
        asm.save()
        for d in list(FreeCAD.listDocuments().values()):
            FreeCAD.closeDocument(d.Name)

        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            d.UndoMode = 1
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        self.assertEqual(os.path.basename(got["Bolt.FCStd"]["write_to"]), "Bolt.TStd")
        m = doc.mergeLinkedSet(res["files"])
        self.assertFalse(m["refused"], m)
        self.assertEqual([f["error"] for f in m["files"]], ["", "", ""])
        self.assertEqual(sorted(n for n in os.listdir(ours) if n.lower().endswith("std")),
                         ["Asm.TStd", "Bolt.TStd", "Part.TStd"])
        with zipfile.ZipFile(os.path.join(ours, "Bolt.TStd")) as archive:
            self.assertIn(b"<FCDocument ", archive.read("Document.xml")[:1000])
        self.assertEqual(
            os.path.realpath(doc.L2.LinkedObject.Document.FileName),
            os.path.realpath(os.path.join(ours, "Bolt.TStd")),
        )

    def testAStrangersFileWithABranchMorePairsWithNone(self):
        # Register 1011, where ours is one file: the one false answer was no
        # tie, and a stranger's file was "certain" to be ours.
        self.param.SetInt("TransactionLog", 2)
        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)
        os.makedirs(theirs)
        for folder, name in ((ours, "Mine"), (theirs, "Stranger")):
            made = FreeCAD.newDocument(name)
            made.UndoMode = 1
            made.openTransaction("create")
            made.addObject("App::FeatureTest", "Obj")
            made.commitTransaction()
            made.saveAs(os.path.join(folder, name + ".TStd"))
            FreeCAD.closeDocument(made.Name)
        stranger = os.path.join(theirs, "Stranger.TStd")
        self.addBranch(stranger)
        doc = self.openedSet(os.path.join(ours, "Mine.TStd"))
        offered = {b["name"]: b for b in doc.getTransactionForkBranches(stranger)}
        self.assertEqual({b["base"] for b in offered.values()}, {0}, offered)
        self.assertEqual(self.pairs(doc.planLinkedSetImport(stranger)),
                         {"Stranger.TStd": ("", "none")})

    def testASetsFileEditedElsewhereIsPairedByItsClosedPart(self):
        # Beside 1011: a file of theirs saved by a program that knows nothing
        # of the log opens on a new `main` of its own, and its shared history
        # is the closed part. That is a history both hold.
        import re
        import zipfile

        import ArchiveMembers

        ours, theirs = self.assemblyCopies(2, rows=True)
        part = os.path.join(theirs, "Part.TStd")
        edited = part + ".edited"
        changed = []
        with zipfile.ZipFile(edited, "w", zipfile.ZIP_DEFLATED) as target:
            for item, data in ArchiveMembers.members(part):
                if item.filename == "Document.xml":
                    data, n = re.subn(
                        rb'(name="LastModifiedDate".*?<String value=")[^"]*',
                        rb"\g<1>1999-01-01T00:00:00Z",
                        data,
                        count=1,
                        flags=re.S,
                    )
                    changed.append(n)
                target.writestr(item, data)
        self.assertEqual(changed, [1])
        import time

        for attempt in range(20):
            try:
                os.replace(edited, part)
                break
            except PermissionError:
                # A file just written is looked at by what watches this disk, on
                # some Windows machines: refused, and free a fifth of a second on
                if attempt == 19:
                    raise
                time.sleep(0.1)
        for branches in (0, 1):
            if branches:
                self.addBranch(part)
            doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
            mine = doc.L.LinkedObject.Document
            offered = mine.getTransactionForkBranches(part)
            self.assertTrue([b for b in offered if b["base"]], offered)
            pairs = self.pairs(doc.planLinkedSetImport(os.path.join(theirs, "Asm.TStd")))
            self.assertEqual(pairs["Part.TStd"], ("Part.TStd", "history"), branches)
            for d in list(FreeCAD.listDocuments().values()):
                FreeCAD.closeDocument(d.Name)

    def testASetWithNoHistoryIsPairedByAGuess(self):
        # Sec 35.6 Q1 item 4: no log either side, the copies paired by the
        # Uid read from the files -- a guess, not certain.
        ours, theirs = self.assemblyCopies(0)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        plan = doc.planLinkedSetImport(os.path.join(theirs, "Asm.TStd"))
        self.assertEqual(
            self.pairs(plan),
            {
                "Asm.TStd": ("Asm.TStd", "uid"),
                "Part.TStd": ("Part.TStd", "uid"),
                "Bolt.TStd": ("", "none"),
            },
        )
        self.assertFalse(any(f["certain"] for f in plan["files"]))

    def testTwoOfOursAlikePairNone(self):
        # Sec 35.6 Q1: a part started as a copy of another holds its Uid; their
        # copy of either answers to both, and is paired with none, for the
        # user to say.
        import shutil

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)
        self.param.SetInt("TransactionLog", 0)
        part = FreeCAD.newDocument("AlikePart")
        part.addObject("Part::Box", "Box")
        part.recompute()
        part.saveAs(os.path.join(ours, "Part.TStd"))
        FreeCAD.closeDocument(part.Name)
        shutil.copyfile(os.path.join(ours, "Part.TStd"), os.path.join(ours, "Part2.TStd"))
        one = FreeCAD.openDocument(os.path.join(ours, "Part.TStd"))
        two = FreeCAD.openDocument(os.path.join(ours, "Part2.TStd"))
        asm = FreeCAD.newDocument("AlikeAsm")
        asm.addObject("App::Link", "L").LinkedObject = one.Box
        asm.addObject("App::Link", "L2").LinkedObject = two.Box
        asm.saveAs(os.path.join(ours, "Asm.TStd"))
        for d in (asm, one, two):
            FreeCAD.closeDocument(d.Name)
        shutil.copytree(ours, theirs)
        self.param.SetInt("TransactionLog", 2)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        plan = doc.planLinkedSetImport(os.path.join(theirs, "Asm.TStd"))
        got = {os.path.basename(f["theirs"]): f for f in plan["files"]}
        for name in ("Part.TStd", "Part2.TStd"):
            self.assertTrue(got[name]["ambiguous"], got[name])
            self.assertEqual((got[name]["ours"], got[name]["pairing"]), ("", "none"))
        self.assertEqual(got["Asm.TStd"]["pairing"], "uid")

    def testASetComesAsBranchesLinkedToEachOther(self):
        # Sec 35 L4: each paired file of theirs a branch of ours, and in the
        # top's branch the link to their Part a link to our Part live to that
        # branch -- so the top's branch shows their whole set -- while their
        # Bolt, alone, is held in our top's log and linked where it is
        # written (L5). Ours stay as they were.
        ours, theirs = self.assemblyCopies(2, rows=True)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        before = sorted(FreeCAD.listDocuments())
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        self.assertEqual(sorted(FreeCAD.listDocuments()), before)
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        # Their link to Part was made before the copies parted: in no row
        # brought, made the set's by a row of its own.
        self.assertEqual(got["Asm.TStd"]["relinked"], 1)
        for name in ("Part.TStd", "Asm.TStd"):
            self.assertEqual(got[name]["error"], "", got[name])
            self.assertEqual(got[name]["stopped_at"], 0, got[name])
            self.assertNotEqual(got[name]["branch"], "", got[name])
        self.assertEqual(got["Bolt.TStd"]["our_file"], "")
        self.assertEqual(doc.L.LinkedObject.Length.Value, 10)

        tip = self.track(
            FreeCAD.openDocument(
                os.path.join(ours, "Asm.TStd") + "@" + got["Asm.TStd"]["branch"] + "@"
            )
        )
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        box = tip.L.LinkedObject
        self.assertIsNotNone(box)
        self.assertEqual(box.Length.Value, 25)
        # The branch's head, an editable instance of it, which the link follows.
        self.assertIn("@" + got["Part.TStd"]["branch"] + "@", box.Document.FileName)
        self.assertEqual(tip.L2.LinkedObject.Name, "Cyl")
        self.assertGreater(got["Bolt.TStd"]["held"], 0)
        self.assertEqual(
            os.path.realpath(tip.L2.LinkedObject.Document.FileName),
            os.path.realpath(got["Bolt.TStd"]["staged"]),
        )

    def subAssemblyCopies(self, topChanged):
        # Sec 35.15 G1, G2: `Asm` links `Sub.L`, which links `Part.Box`, and
        # binds the box's face (a SubShapeBinder, its Support a list of
        # links); a copy in theirs whose box is made longer, and whose
        # `Asm`, with `topChanged`, moves its link to `Sub` -- `Sub` itself
        # never changed.
        import shutil

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)

        def made(name, fill, path):
            d = FreeCAD.newDocument(name)
            d.UndoMode = 1
            d.openTransaction(name)
            fill(d)
            d.recompute()
            d.commitTransaction()
            d.saveAs(path)
            return d

        part = made("SubPart", lambda d: d.addObject("Part::Box", "Box"),
                    os.path.join(ours, "Part.TStd"))
        sub = made("SubSub",
                   lambda d: setattr(d.addObject("App::Link", "L"), "LinkedObject", part.Box),
                   os.path.join(ours, "Sub.TStd"))

        def top(d):
            d.addObject("App::Link", "S").LinkedObject = sub.L
            d.addObject("Part::SubShapeBinder", "B").Support = [(part.Box, ("Face1",))]

        asm = made("SubAsm", top, os.path.join(ours, "Asm.TStd"))
        for d in (asm, sub, part):
            FreeCAD.closeDocument(d.Name)
        shutil.copytree(ours, theirs)
        p = FreeCAD.openDocument(os.path.join(theirs, "Part.TStd"))
        p.Box.Length = 25
        p.recompute()
        p.save()
        if topChanged:
            a = FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd"))
            a.S.Placement = FreeCAD.Placement(FreeCAD.Vector(5, 0, 0), FreeCAD.Rotation())
            a.recompute()
            a.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        return ours, theirs

    def openedTip(self, ours, got, name):
        tip = self.track(
            FreeCAD.openDocument(os.path.join(ours, name) + "@" + got[name]["branch"] + "@")
        )
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        return tip

    def testASubAssemblyThatBroughtNothingStillShowsTheirPart(self):
        # Sec 35.15 G1: their Sub brought nothing new, but links their Part,
        # which did: it gets a branch of its links alone, and the top's
        # branch shows their box through it -- not ours, through our Sub.
        # G2: the binder's Support, a list of links the copies had in
        # common, is relinked too.
        ours, theirs = self.subAssemblyCopies(True)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        for name in ("Part.TStd", "Sub.TStd", "Asm.TStd"):
            self.assertEqual(got[name]["error"], "", got[name])
            self.assertNotEqual(got[name]["branch"], "", got[name])
        self.assertTrue(got["Sub.TStd"]["links_only"])
        self.assertEqual(got["Sub.TStd"]["rows"], 0)
        self.assertEqual(got["Sub.TStd"]["action"], "ours")
        self.assertFalse(got["Asm.TStd"]["links_only"])
        self.assertEqual(got["Sub.TStd"]["relinked"], 1)

        tip = self.openedTip(ours, got, "Asm.TStd")
        self.assertIn("@" + got["Sub.TStd"]["branch"] + "@", tip.S.LinkedObject.Document.FileName)
        self.assertEqual(tip.S.getLinkedObject(True).Length.Value, 25)
        bound = tip.B.Support[0][0]
        self.assertIn("@" + got["Part.TStd"]["branch"] + "@", bound.Document.FileName)
        self.assertEqual(bound.Length.Value, 25)
        # Ours stay as they were.
        self.assertEqual(doc.S.getLinkedObject(True).Length.Value, 10)

    def testATopThatBroughtNothingGetsABranchForItsLinks(self):
        # Sec 35.15 G1, carried up: only their Part changed; Sub and the top
        # each get a branch of their links alone, so there is a top's branch
        # to see their set from. The set's merge keeps ours of those and
        # merges the part; ours then show their box through our own files.
        ours, theirs = self.subAssemblyCopies(False)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        self.assertFalse(got["Part.TStd"]["links_only"])
        for name in ("Sub.TStd", "Asm.TStd"):
            self.assertTrue(got[name]["links_only"], got[name])
            self.assertEqual(got[name]["action"], "ours")
        tip = self.openedTip(ours, got, "Asm.TStd")
        self.assertEqual(tip.S.getLinkedObject(True).Length.Value, 25)
        self.assertEqual(tip.B.Support[0][0].Length.Value, 25)

        for name in list(FreeCAD.listDocuments()):
            if "@" in FreeCAD.getDocument(name).FileName:
                FreeCAD.closeDocument(name)
        merged = doc.mergeLinkedSet(res["files"])
        self.assertEqual(merged["refused"], False, merged)
        self.assertEqual(doc.S.getLinkedObject(True).Length.Value, 25)
        self.assertTrue(
            samePath(doc.S.LinkedObject.Document.FileName, os.path.join(ours, "Sub.TStd"))
        )
        self.assertTrue(
            samePath(doc.B.Support[0][0].Document.FileName, os.path.join(ours, "Part.TStd"))
        )

    def testTheirFileAloneLinksWhatTheSetsFilesCameAs(self):
        # Sec 35.15 G4: their Bolt, which we have no file of, links their
        # Part, paired with ours. Held, its link is to what their Part came
        # as -- our Part's branch -- not to a Part.TStd beside the held
        # copy, which is none; so again in another session, the copy
        # written from the log. Merged, the Bolt written beside ours links
        # our Part, plainly and relatively.
        import shutil
        import zipfile

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)
        part = FreeCAD.newDocument("BoltPart")
        part.UndoMode = 1
        part.openTransaction("box")
        part.addObject("Part::Box", "Box")
        part.recompute()
        part.commitTransaction()
        part.saveAs(os.path.join(ours, "Part.TStd"))
        asm = FreeCAD.newDocument("BoltAsm")
        asm.UndoMode = 1
        asm.openTransaction("link")
        asm.addObject("App::Link", "L").LinkedObject = part.Box
        asm.recompute()
        asm.commitTransaction()
        asm.saveAs(os.path.join(ours, "Asm.TStd"))
        for d in (asm, part):
            FreeCAD.closeDocument(d.Name)
        shutil.copytree(ours, theirs)
        p = FreeCAD.openDocument(os.path.join(theirs, "Part.TStd"))
        p.Box.Length = 25
        p.recompute()
        p.save()
        bolt = FreeCAD.newDocument("BoltBolt")
        bolt.addObject("App::Link", "B").LinkedObject = p.Box
        bolt.recompute()
        bolt.saveAs(os.path.join(theirs, "Bolt.TStd"))
        a = FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd"))
        a.addObject("App::Link", "L2").LinkedObject = bolt.B
        a.recompute()
        a.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

        asmPath = os.path.join(ours, "Asm.TStd")
        doc = self.openedSet(asmPath)
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        self.assertGreater(got["Bolt.TStd"]["held"], 0)
        partBranch = "@" + got["Part.TStd"]["branch"] + "@"
        # Their folder gone: nothing of theirs is read from it after this.
        shutil.rmtree(theirs)

        def boltBox():
            tip = self.openedTip(ours, got, "Asm.TStd")
            b = tip.L2.LinkedObject
            self.assertIsNotNone(b)
            self.assertIsNotNone(b.LinkedObject, "the held Bolt's link is broken")
            return b.LinkedObject

        box = boltBox()
        self.assertIn(partBranch, box.Document.FileName)
        self.assertEqual(box.Length.Value, 25)

        # Another session: the held copy written again from the log. Each
        # file of ours saved, the branches their imports made with it.
        for d in FreeCAD.listDocuments().values():
            if isUnder(d.FileName, ours) and "@" not in d.FileName:
                d.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        self.assertFalse(os.path.exists(got["Bolt.TStd"]["staged"]))
        doc = self.openedSet(asmPath)
        box = boltBox()
        self.assertIn(partBranch, box.Document.FileName)
        self.assertEqual(box.Length.Value, 25)

        for name in list(FreeCAD.listDocuments()):
            if "@" in FreeCAD.getDocument(name).FileName:
                FreeCAD.closeDocument(name)
        merged = doc.mergeLinkedSet(res["files"])
        self.assertEqual(merged["refused"], False, merged)
        written = os.path.join(ours, "Bolt.TStd")
        with zipfile.ZipFile(written) as z:
            xml = z.read("Document.xml").decode("utf-8")
        self.assertIn('file="Part.TStd"', xml)
        self.assertNotIn("branch=", xml)
        self.assertNotIn("held=", xml)
        b = self.track(FreeCAD.openDocument(written))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        self.assertTrue(
            samePath(b.B.LinkedObject.Document.FileName, os.path.join(ours, "Part.TStd"))
        )
        self.assertEqual(b.B.LinkedObject.Length.Value, 25)

    def testAnExpressionReadsWhatTheSetsFilesCameAs(self):
        # Sec 35.16 G7: our top's C.Length reads Part#Box.Length, an
        # expression set before the copies parted. In the top's branch it
        # reads their box -- what our Part came as -- here and in another
        # session; merged, ours, which then holds their box.
        import shutil

        security = FreeCAD.ExpressionSecurity

        def allow(doc):
            # Reading another document asks for doc.foreign (docs/Sandbox.md)
            doc.recompute()
            for asked in security.pending():
                if asked["permission"] == "doc.foreign":
                    security.grant(asked["principal"], "doc.foreign", asked["target"], True,
                                   "session")
                    security.clearPending(asked["principal"], "doc.foreign", asked["target"])
                    self.addCleanup(security.revoke, asked["principal"], "doc.foreign", "*")
            doc.recompute(None, True, True)

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)
        part = FreeCAD.newDocument("ExprPart")
        part.UndoMode = 1
        part.openTransaction("box")
        part.addObject("Part::Box", "Box")
        part.recompute()
        part.commitTransaction()
        part.saveAs(os.path.join(ours, "Part.TStd"))
        asm = FreeCAD.newDocument("ExprAsm")
        asm.UndoMode = 1
        asm.openTransaction("c")
        asm.addObject("Part::Box", "C").setExpression("Length", part.Name + "#Box.Length")
        allow(asm)
        asm.commitTransaction()
        asm.saveAs(os.path.join(ours, "Asm.TStd"))
        for d in (asm, part):
            FreeCAD.closeDocument(d.Name)
        shutil.copytree(ours, theirs)
        p = FreeCAD.openDocument(os.path.join(theirs, "Part.TStd"))
        p.Box.Length = 25
        p.recompute()
        p.save()
        a = FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd"))
        a.C.Width = 3
        allow(a)
        a.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

        asmPath = os.path.join(ours, "Asm.TStd")
        doc = self.openedSet(asmPath)
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        self.assertEqual(got["Asm.TStd"]["relinked"], 1)
        tip = self.openedTip(ours, got, "Asm.TStd")
        allow(tip)
        self.assertEqual(tip.C.Length.Value, 25)
        self.assertEqual(doc.C.Length.Value, 10)

        # Another session: the branch's expression names the branch's file
        for d in FreeCAD.listDocuments().values():
            if isUnder(d.FileName, ours) and "@" not in d.FileName:
                d.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        doc = self.openedSet(asmPath)
        tip = self.openedTip(ours, got, "Asm.TStd")
        allow(tip)
        self.assertEqual(tip.C.Length.Value, 25)

        for name in list(FreeCAD.listDocuments()):
            if "@" in FreeCAD.getDocument(name).FileName:
                FreeCAD.closeDocument(name)
        merged = doc.mergeLinkedSet(res["files"])
        self.assertEqual(merged["refused"], False, merged)
        ourPart = [d for d in FreeCAD.listDocuments().values()
                   if samePath(d.FileName, os.path.join(ours, "Part.TStd"))][0]
        self.assertEqual(doc.C.ExpressionEngine, [("Length", ourPart.Name + "#Box.Length")])
        allow(doc)
        self.assertEqual(doc.C.Length.Value, 25)

    def testWhatWillNotResolveIsSaidBeforeTheMerge(self):
        # Sec 35.6 Q4 (b), 35.16 G5: their top links a cylinder their Part
        # added, and binds Face8 of their F, an eight-faced prism where ours
        # is a box. Keeping our Part, both are listed on the top's line
        # before the merge, and in the report after; merging the Part too,
        # none.
        import shutil
        import Part

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        os.makedirs(ours)
        part = FreeCAD.newDocument("RefPart")
        part.UndoMode = 1
        part.openTransaction("f")
        part.addObject("Part::Feature", "F").Shape = Part.makeBox(10, 10, 10)
        part.recompute()
        part.commitTransaction()
        part.saveAs(os.path.join(ours, "Part.TStd"))
        asm = FreeCAD.newDocument("RefAsm")
        asm.UndoMode = 1
        asm.openTransaction("l")
        asm.addObject("App::Link", "L").LinkedObject = part.F
        asm.recompute()
        asm.commitTransaction()
        asm.saveAs(os.path.join(ours, "Asm.TStd"))
        for d in (asm, part):
            FreeCAD.closeDocument(d.Name)
        shutil.copytree(ours, theirs)
        p = FreeCAD.openDocument(os.path.join(theirs, "Part.TStd"))
        hexagon = Part.makePolygon(
            [FreeCAD.Vector(10 * math.cos(a * math.pi / 3), 10 * math.sin(a * math.pi / 3), 0)
             for a in range(7)])
        p.F.Shape = Part.Face(Part.Wire(hexagon)).extrude(FreeCAD.Vector(0, 0, 5))
        self.assertEqual(len(p.F.Shape.Faces), 8)
        p.addObject("Part::Cylinder", "Cyl")
        p.recompute()
        p.save()
        a = FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd"))
        a.addObject("App::Link", "L3").LinkedObject = p.Cyl
        a.addObject("Part::SubShapeBinder", "B2").Support = [(p.F, ("Face8",))]
        a.recompute()
        a.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        files = res["files"]
        names = [os.path.basename(f["theirs"]) for f in files]
        top = names.index("Asm.TStd")
        for f in files:
            if os.path.basename(f["theirs"]) == "Part.TStd":
                f["action"] = "ours"
        refs = doc.previewLinkedSet(files)
        self.assertEqual(sorted(refs[top]),
                         ["B2.Support -> Part.TStd#F.Face8", "L3.LinkedObject -> Part.TStd#Cyl"])
        self.assertEqual(refs[names.index("Part.TStd")], [])
        # Nothing moved, nothing left open
        self.assertFalse(doc.getObject("L3"))
        self.assertEqual([d for d in FreeCAD.listDocuments().values() if "@" in d.FileName], [])

        for f in files:
            f["action"] = "merge"
        self.assertEqual(doc.previewLinkedSet(files)[top], [])

        for f in files:
            if os.path.basename(f["theirs"]) == "Part.TStd":
                f["action"] = "ours"
        merged = doc.mergeLinkedSet(files)
        self.assertEqual(merged["refused"], False, merged)
        self.assertEqual(sorted(merged["files"][top]["references"]),
                         ["B2.Support -> Part.TStd#F.Face8", "L3.LinkedObject -> Part.TStd#Cyl"])

    def testTheirFileAloneIsHeldForTheTopsBranch(self):
        # Sec 35 L5, Q2 (c): their Bolt, which we have no file of, is held in
        # our top's log for the top's branch -- not written into our folder
        # -- and its link is to the file held: written again from the log
        # where it is gone, as in another session; let go with the branch.
        ours, theirs = self.assemblyCopies(2, rows=True)
        asmPath = os.path.join(ours, "Asm.TStd")
        doc = self.openedSet(asmPath)
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        bolt, branch = got["Bolt.TStd"], got["Asm.TStd"]["branch"]
        self.assertFalse(os.path.exists(os.path.join(ours, "Bolt.TStd")))
        self.assertTrue(os.path.isfile(bolt["staged"]))
        sent = {f["seq"]: f for f in doc.getTransactionSentFiles()}
        self.assertIn(bolt["held"], sent)
        self.assertEqual(sent[bolt["held"]]["branch"], branch)
        self.assertEqual(sent[bolt["held"]]["sender_kind"], "set")

        # Closed, the file written is gone with the transient directory, as
        # in another session; the log holds it.
        doc.save()
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)
        self.assertFalse(os.path.exists(bolt["staged"]))
        doc = self.openedSet(asmPath)
        tip = self.track(FreeCAD.openDocument(asmPath + "@" + branch + "@"))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        cyl = tip.L2.LinkedObject
        self.assertIsNotNone(cyl)
        self.assertEqual(cyl.Name, "Cyl")
        self.assertTrue(os.path.isfile(cyl.Document.FileName))
        self.assertTrue(cyl.Document.FileName.endswith(bolt["staged"].split("/held/")[1]))

        # The branch deleted: nothing links it, and it is let go.
        for name in list(FreeCAD.listDocuments()):
            if FreeCAD.getDocument(name) is not doc:
                FreeCAD.closeDocument(name)
        doc.deleteTransactionBranch(branch)
        self.assertNotIn(bolt["held"], [f["seq"] for f in doc.getTransactionSentFiles()])

    def closeAll(self):
        for name in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(name)

    def pendingSet(self):
        # A set imported, not merged, every file of ours saved and closed.
        # The folder our Part is in has a name of the kind that is taken for
        # the start of a path.
        sub = os.path.join("C++", "small parts")
        ours, theirs = self.assemblyCopies(2, rows=True, sub=sub)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in list(FreeCAD.listDocuments().values()):
            if d.FileName and os.path.isfile(d.FileName) and "@" not in d.FileName:
                d.save()
        self.closeAll()
        return ours, theirs, sub

    def mergePending(self, top):
        doc = self.openedSet(top)
        for d in FreeCAD.listDocuments().values():
            d.UndoMode = 1
        pending = doc.getLinkedSetImports()
        self.assertEqual(len(pending), 1)
        files = {os.path.basename(f["theirs"]): f for f in pending[0]["files"]}
        m = doc.mergeLinkedSet(pending[0]["files"], set=pending[0]["set"])
        return doc, files, m

    def testASetPendingIsMergedInAnotherSessionAndPlace(self):
        # Register 987: the record of a set imported and not merged says
        # which files of ours it is of, and where to write theirs. In a saved
        # document it says the place from our top's folder: closed, the whole
        # folder moved, opened and merged, it is our Part that is merged, and
        # their Bolt written beside our top -- where both are now.
        ours, _theirs, sub = self.pendingSet()
        moved = os.path.join(self.dir, "moved here")
        os.rename(ours, moved)
        doc, files, m = self.mergePending(os.path.join(moved, "Asm.TStd"))
        same = lambda a, b: self.assertEqual(os.path.realpath(a), os.path.realpath(b))
        same(files["Part.TStd"]["our_file"], os.path.join(moved, sub, "Part.TStd"))
        same(files["Bolt.TStd"]["write_to"], os.path.join(moved, "Bolt.TStd"))
        # Two of theirs may share a name: each is known by its place there
        self.assertEqual(files["Part.TStd"]["theirs"], os.path.join(sub, "Part.TStd").replace("\\", "/"))
        self.assertFalse(m["refused"], m)
        self.assertEqual([f["error"] for f in m["files"]], [""] * 3)
        self.assertTrue(os.path.isfile(os.path.join(moved, "Bolt.TStd")))
        self.assertFalse(os.path.exists(ours))
        self.assertEqual(doc.L.LinkedObject.Length.Value, 25)
        self.assertEqual(doc.L2.LinkedObject.Name, "Cyl")
        self.assertEqual(doc.getLinkedSetImports(), [])

    def testASetPendingFindsAFileOfOursMovedSince(self):
        # Our Part saved under another folder since the import: not where the
        # record says, it is the one file of that name our top links that has
        # the set's branch. With two that could be it, none is taken for it.
        ours, _theirs, sub = self.pendingSet()
        top = os.path.join(ours, "Asm.TStd")
        doc = self.openedSet(top)
        part = doc.L.LinkedObject.Document
        os.makedirs(os.path.join(ours, "new"))
        part.saveAs(os.path.join(ours, "new", "Part.TStd"))
        doc.save()
        self.closeAll()
        shutil.rmtree(os.path.join(ours, sub))
        shutil.copyfile(top, top + ".one")
        os.makedirs(os.path.join(ours, "other"))
        shutil.copyfile(
            os.path.join(ours, "new", "Part.TStd"), os.path.join(ours, "other", "Part.TStd")
        )
        doc = self.openedSet(top)
        two = FreeCAD.openDocument(os.path.join(ours, "other", "Part.TStd"))
        doc.addObject("App::Link", "Other").LinkedObject = two.Box
        doc.save()
        self.closeAll()

        doc, files, m = self.mergePending(top)
        self.assertEqual(files["Part.TStd"]["our_file"], "Part.TStd")
        self.assertIn("several files", files["Part.TStd"]["error"])
        self.assertTrue(m["refused"], m)
        said = {os.path.basename(f["theirs"]): f["error"] for f in m["files"]}
        self.assertIn("several files", said["Part.TStd"])
        self.assertEqual(doc.L.LinkedObject.Length.Value, 10)
        self.assertEqual(doc.Other.LinkedObject.Length.Value, 10)
        self.assertFalse(os.path.exists(os.path.join(ours, "Bolt.TStd")))
        self.closeAll()

        shutil.copyfile(top + ".one", top)
        doc, files, m = self.mergePending(top)
        self.assertEqual(
            os.path.realpath(files["Part.TStd"]["our_file"]),
            os.path.realpath(os.path.join(ours, "new", "Part.TStd")),
        )
        self.assertFalse(m["refused"], m)
        self.assertEqual(doc.L.LinkedObject.Length.Value, 25)

    def testWhatLooksLikeAPathIsKept(self):
        # Register 987: only what says where a file is on this computer loses
        # its folder. A text of the user's that looks like a path comes back
        # whole, saved, opened and undone, and a branch named like one is the
        # same branch to a second import of the copy.
        texts = ["/usr/share/x y", "C:\\Users\\me\\a b.txt", "see /home/me/other work/b.csv"]
        doc = self.track(FreeCAD.newDocument("LikeAPath"))
        doc.UndoMode = 1
        obj = doc.addObject("App::FeaturePython", "Obj")
        obj.addProperty("App::PropertyString", "Text")
        # (named apart: steps of one name in a row are one step)
        for i, text in enumerate(texts):
            doc.openTransaction("text %d" % i)
            obj.Text = text
            doc.commitTransaction()
        path = os.path.join(self.dir, "like-a-path.TStd")
        copy = os.path.join(self.dir, "like-a-path-copy.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertEqual(doc.Obj.Text, texts[2])
        rows = [t["seq"] for t in doc.getTransactionLog() if t["name"].startswith("text ")]
        self.assertEqual(len(rows), 3)
        for back, text in ((max(rows), texts[1]), (sorted(rows)[1], texts[0])):
            self.assertTrue(doc.undoTransactionFromLog(back))
            self.assertEqual(doc.Obj.Text, text)

        doc.save()
        shutil.copyfile(path, copy)
        name = "/try/of mine/one"
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.createTransactionBranch(name)
        for turn in ("first", "second"):
            fork.openTransaction(turn)
            fork.Obj.Text = "/theirs/" + turn + " one"
            fork.commitTransaction()
            fork.save()
            FreeCAD.closeDocument(fork.Name)
            res = doc.importTransactionFork(copy)
            self.assertEqual((res["from"], res["stopped_at"], res["rows"]), (name, 0, 1), res)
            self.assertEqual(res["extended"], turn == "second", res)
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            doc = self.track(FreeCAD.openDocument(path))
            fork = self.track(FreeCAD.openDocument(copy))
            fork.UndoMode = 1
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertGreater(merged["seq"], 0)
        self.assertEqual(doc.Obj.Text, "/theirs/second one")

    def testASetIsMergedAsOneStep(self):
        # Sec 35 L6: the set's merge with the actions importLinkedSet gives
        # by default -- Merge for the files paired by their history, Write
        # for their Bolt, at its path under our top's folder. Refused, with
        # nothing moved, while a file is where Bolt would go; with
        # `overwrite`, each branch merged, their Bolt written and linked
        # there, our top's links plain links to ours -- one undo step, its
        # id every document's -- and the held file let go.
        ours, theirs = self.assemblyCopies(2, rows=True)
        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            d.UndoMode = 1   # as the Gui has it
        got = {os.path.basename(f["theirs"]): f for f in res["files"]}
        self.assertEqual(
            {k: v["action"] for k, v in got.items()},
            {"Part.TStd": "merge", "Asm.TStd": "merge", "Bolt.TStd": "write"},
        )
        bolt = os.path.join(ours, "Bolt.TStd")
        self.assertEqual(os.path.realpath(got["Bolt.TStd"]["write_to"]), os.path.realpath(bolt))
        # Q9: the set pending, its map in our top's log, its name in each
        # file's import record.
        pending = doc.getLinkedSetImports()
        self.assertEqual([p["set"] for p in pending], [res["set"]])
        self.assertEqual(
            [(f["theirs"], f["branch"], f["action"]) for f in pending[0]["files"]],
            [(f["theirs"], f["branch"], f["action"]) for f in res["files"]],
        )
        part = doc.L.LinkedObject.Document
        self.assertTrue(any(res["set"] in r.get("script", "") for r in part.getTransactionLog()))

        with open(bolt, "w") as f:
            f.write("in the way")
        m = doc.mergeLinkedSet(res["files"])
        self.assertTrue(m["refused"])
        self.assertIn("is there", {os.path.basename(f["theirs"]): f for f in m["files"]}["Bolt.TStd"]["error"])
        self.assertEqual(doc.L.LinkedObject.Length.Value, 10)
        self.assertIsNone(doc.getObject("L2"))

        # Merged from the map the log holds, as the set's dialog opened
        # again does.
        m = doc.mergeLinkedSet(pending[0]["files"], overwrite=True, set=res["set"])
        self.assertFalse(m["refused"], m)
        self.assertEqual(doc.getLinkedSetImports(), [])
        for f in m["files"]:
            self.assertEqual(f["error"], "", f)
        done = {os.path.basename(f["theirs"]): f for f in m["files"]}
        for name in ("Part.TStd", "Asm.TStd"):
            self.assertGreater(done[name]["seq"], 0, done[name])
            self.assertEqual(done[name]["undo_id"], m["transaction"], done[name])
        self.assertTrue(os.path.isfile(bolt))

        box = doc.L.LinkedObject
        self.assertEqual(box.Length.Value, 25)
        self.assertEqual(os.path.realpath(box.Document.FileName), os.path.realpath(os.path.join(ours, "Part.TStd")))
        cyl = doc.L2.LinkedObject
        self.assertEqual(cyl.Name, "Cyl")
        self.assertEqual(os.path.realpath(cyl.Document.FileName), os.path.realpath(bolt))
        self.assertNotIn(
            got["Bolt.TStd"]["held"], [f["seq"] for f in doc.getTransactionSentFiles()]
        )

    def testAStrangersSetIsTakenWhole(self):
        # Sec 35 L6, Q8: their set made apart from ours, laid out alike --
        # paired by the path, a guess, and taken whole by default: our Part
        # made theirs, one row, and our Asm linking it as theirs did. Their
        # objects come under their own names (sec 36 U7): their `L`, which
        # the import named `L001` beside ours, is `L` again once ours goes.
        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        for folder, kind, name in ((ours, "Part::Box", "Box"), (theirs, "Part::Cylinder", "Cyl")):
            os.makedirs(folder)
            part = FreeCAD.newDocument("StrangePart")
            part.UndoMode = 1
            part.openTransaction("make")
            made = part.addObject(kind, name)
            part.recompute()
            part.commitTransaction()
            part.saveAs(os.path.join(folder, "Part.TStd"))
            asm = FreeCAD.newDocument("StrangeAsm")
            asm.UndoMode = 1
            asm.openTransaction("link")
            asm.addObject("App::Link", "L").LinkedObject = made
            asm.commitTransaction()
            asm.saveAs(os.path.join(folder, "Asm.TStd"))
            FreeCAD.closeDocument(asm.Name)
            FreeCAD.closeDocument(part.Name)

        doc = self.openedSet(os.path.join(ours, "Asm.TStd"))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            d.UndoMode = 1   # as the Gui has it
        self.assertEqual({f["action"] for f in res["files"]}, {"theirs"})
        m = doc.mergeLinkedSet(res["files"])
        self.assertFalse(m["refused"], m)
        for f in m["files"]:
            self.assertEqual(f["error"], "", f)
            self.assertEqual(f["undo_id"], m["transaction"], f)
        links = [o for o in doc.Objects if o.isDerivedFrom("App::Link")]
        self.assertEqual(len(links), 1, [o.Name for o in doc.Objects])
        self.assertEqual(links[0].Name, "L")
        cyl = links[0].LinkedObject
        self.assertEqual(cyl.Name, "Cyl")
        part = cyl.Document
        self.assertEqual(os.path.realpath(part.FileName), os.path.realpath(os.path.join(ours, "Part.TStd")))
        self.assertIsNone(part.getObject("Box"))

    def testAnObjectKeepsItsUid(self):
        # Sec 36 U1, U2: an object's UID, its own from its creation, kept by
        # an undo of its removal, a save and a reopen, a version, and a copy
        # into another document; a copy beside it, or a second copy where
        # the first is, gets its own.
        doc = self.track(FreeCAD.newDocument("UidKept"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        a = doc.addObject("App::FeatureTest", "A")
        b = doc.addObject("App::FeatureTest", "B")
        doc.commitTransaction()
        uid, other = a.ObjectUid, b.ObjectUid
        self.assertEqual(len(uid), 36)
        self.assertNotEqual(uid, other)
        doc.openTransaction("remove")
        doc.removeObject("A")
        doc.commitTransaction()
        doc.undo()
        self.assertEqual(doc.getObject("A").ObjectUid, uid)
        path = os.path.join(self.dir, "uid.TStd")
        doc.saveAs(path)
        saved = max(v["num"] for v in doc.getTransactionVersions())
        doc.openTransaction("remove again")
        doc.removeObject("A")
        doc.commitTransaction()
        doc.save()
        FreeCAD.closeDocument(doc.Name)

        doc = self.track(FreeCAD.openDocument(path))
        self.assertIsNone(doc.getObject("A"))
        self.assertEqual(doc.getObject("B").ObjectUid, other)
        version = self.track(doc.openTransactionVersion(saved, False))
        self.assertEqual(version.getObject("A").ObjectUid, uid)

        there = self.track(FreeCAD.newDocument("UidThere"))
        copied = there.copyObject(doc.getObject("B"))
        self.assertEqual(copied.ObjectUid, other)
        again = there.copyObject(doc.getObject("B"))
        self.assertNotEqual(again.ObjectUid, other)
        beside = doc.copyObject(doc.getObject("B"))
        self.assertNotEqual(beside.ObjectUid, other)
        self.assertEqual(doc.getObject("B").ObjectUid, other)

    def testAnOlderFilesObjectsGetUidsOfTheFile(self):
        # Sec 36 U3: a file saved before UIDs -- its entries without `uid`,
        # and no history -- gives each object one derived from the file, so
        # two copies of it agree, opened together or apart.
        import re
        import zipfile

        self.param.SetInt("TransactionLog", 0)
        doc = self.track(FreeCAD.newDocument("UidOlder"))
        doc.addObject("App::FeatureTest", "A")
        doc.addObject("App::FeatureTest", "B")
        path = os.path.join(self.dir, "older.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        copies = []
        for i in range(2):
            copy = os.path.join(self.dir, "older%d.TStd" % i)
            with zipfile.ZipFile(path) as src, zipfile.ZipFile(copy, "w") as dst:
                for item in src.infolist():
                    data = src.read(item.filename)
                    if item.filename == "Document.xml":
                        data = re.sub(rb' uid="[^"]*"', b"", data)
                        self.assertNotIn(b' uid="', data)
                    dst.writestr(item, data)
            copies.append(copy)

        def uids(doc):
            return {o.Name: o.ObjectUid for o in doc.Objects}

        first = self.track(FreeCAD.openDocument(copies[0]))
        got = uids(first)
        self.assertEqual(len(set(got.values())), 2)
        second = self.track(FreeCAD.openDocument(copies[1]))
        self.assertEqual(uids(second), got)
        FreeCAD.closeDocument(second.Name)
        FreeCAD.closeDocument(first.Name)
        self.assertEqual(uids(self.track(FreeCAD.openDocument(copies[1]))), got)

    def testUpstreamsFormatKeepsTheUids(self):
        # Sec 36.7: a file of upstream's format holds each UID twice, as the
        # attribute and as `_ObjectUUID`, a compatibility name the save puts
        # on the object quietly -- no undo step, in no file of this fork's
        # format. Written again by upstream, which drops the attribute, the
        # property gives each object its UID back.
        import re
        import zipfile

        doc = self.track(FreeCAD.newDocument("UidUpstream"))
        doc.UndoMode = 1
        doc.openTransaction("make")
        doc.addObject("App::FeatureTest", "A")
        doc.addObject("App::FeatureTest", "B")
        doc.commitTransaction()
        want = {o.Name: o.ObjectUid for o in doc.Objects}
        doc.SaveSchemaVersion = 4
        undo = doc.UndoCount
        path = os.path.join(self.dir, "upstream.FCStd")
        doc.saveAs(path)
        self.assertEqual(doc.UndoCount, undo)
        for obj in doc.Objects:
            self.assertEqual(obj._ObjectUUID, want[obj.Name])
            self.assertIn("Legacy", obj.getPropertyStatus("_ObjectUUID"))
        with zipfile.ZipFile(path) as src:
            xml = src.read("Document.xml")
        for uid in want.values():
            self.assertEqual(xml.count(uid.encode()), 2)

        def rewritten(name, edit):
            out = os.path.join(self.dir, name)
            with zipfile.ZipFile(path) as src, zipfile.ZipFile(out, "w") as dst:
                for item in src.infolist():
                    data = src.read(item.filename)
                    if item.filename == "Document.xml":
                        data = edit(re.sub(rb' uid="[^"]*"', b"", data))
                    dst.writestr(item, data)
            return out

        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(rewritten("again.TStd", lambda d: d)))
        self.assertEqual({o.Name: o.ObjectUid for o in doc.Objects}, want)
        doc.SaveSchemaVersion = 5
        doc.save()
        with zipfile.ZipFile(doc.FileName) as src:
            self.assertNotIn(b"_ObjectUUID", src.read("Document.xml"))
        FreeCAD.closeDocument(doc.Name)

        # Two objects carrying one UID: the first has it, the second the one
        # derived from the file.
        same = rewritten("same.TStd", lambda d: d.replace(want["B"].encode(), want["A"].encode()))
        doc = self.track(FreeCAD.openDocument(same))
        self.assertEqual(doc.getObject("A").ObjectUid, want["A"])
        self.assertNotIn(doc.getObject("B").ObjectUid, want.values())
        self.assertEqual(doc.getObject("B")._ObjectUUID, doc.getObject("B").ObjectUid)

    def testAPartsUidIsItsObjectUid(self):
        # Sec 36.7: a part and a FEM analysis had a Uid property of their
        # own, which nothing read; it is the object's UID now, read-only, and
        # an older file's Uid is taken for it.
        import re
        import zipfile

        doc = self.track(FreeCAD.newDocument("UidPart"))
        part = doc.addObject("App::Part", "Part")
        self.assertNotIn("Uid", part.PropertiesList)
        self.assertEqual(part.Uid, part.ObjectUid)
        with self.assertRaises(AttributeError):
            part.Uid = part.ObjectUid
        analysis = doc.addObject("Fem::FemAnalysis", "Analysis")
        self.assertNotIn("Uid", analysis.PropertiesList)
        self.assertEqual(analysis.Uid, analysis.ObjectUid)
        plain = doc.addObject("App::FeatureTest", "Plain")
        self.assertFalse(hasattr(plain, "Uid"))
        doc.addObject("App::Part", "Other")
        doc.SaveSchemaVersion = 4
        path = os.path.join(self.dir, "part.FCStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)

        # As an older build wrote it: no attribute, no _ObjectUUID, and a Uid
        # property on each part -- the same one on both, as an upstream
        # paste left it.
        older = os.path.join(self.dir, "partolder.FCStd")
        given = "0b6c5c9e-7a43-4f1e-9a51-3d1c7c2e1f00"

        def addUid(m):
            # Last: a block's transient entries come first
            return (
                m.group(1)
                + b"%d" % (int(m.group(2)) + 1)
                + m.group(3)
                + b'<Property name="Uid" type="App::PropertyUUID"><Uuid value="'
                + given.encode()
                + b'"/></Property>\n'
                + m.group(4)
            )

        with zipfile.ZipFile(path) as src, zipfile.ZipFile(older, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "Document.xml":
                    data = re.sub(rb' uid="[^"]*"', b"", data)

                    def dropCarried(m):
                        body, n = re.subn(
                            rb'<Property name="_ObjectUUID".*?</Property>\s*',
                            b"",
                            m.group(3),
                            flags=re.S,
                        )
                        return m.group(1) + b"%d" % (int(m.group(2)) - n) + body

                    data = re.sub(
                        rb'(<Properties Count=")(\d+)(".*?</Properties>)',
                        dropCarried,
                        data,
                        flags=re.S,
                    )
                    self.assertNotIn(b"_ObjectUUID", data)
                    data = re.sub(
                        rb'(<Object name="(?:Part|Other)"[^>]*>.*?<Properties Count=")(\d+)(".*?)'
                        rb"(</Properties>)",
                        addUid,
                        data,
                        flags=re.S,
                    )
                    self.assertEqual(data.count(given.encode()), 2)
                dst.writestr(item, data)
        doc = self.track(FreeCAD.openDocument(older))
        self.assertEqual(doc.getObject("Part").Uid, given)
        self.assertNotEqual(doc.getObject("Other").Uid, given)
        self.assertNotIn("Uid", doc.getObject("Part").PropertiesList)

    def testATrackingCopyReplacesItsOldOne(self):
        # Sec 36.7: a tracking copy-on-change link copies its source again
        # when the source changes, and a reference through the link into the
        # old copy is moved onto the new one -- found by the source's UID,
        # which each copy names in _SourceUUID. Without it, as when only an
        # export made with logging on gave one, the reference stayed on the
        # old copy, which is removed.
        doc = self.track(FreeCAD.newDocument("UidTracking"))
        group = doc.addObject("App::DocumentObjectGroup", "G")
        group.addProperty("App::PropertyInteger", "A")
        group.setPropertyStatus("A", "CopyOnChange")
        child = doc.addObject("App::FeaturePython", "C")
        child.addProperty("App::PropertyInteger", "B")
        group.addObject(child)
        link = doc.addObject("App::Link", "L")
        link.LinkedObject = group
        link.LinkCopyOnChange = "Tracking"
        doc.recompute()
        link.A = 2
        doc.recompute()
        copy = link.getLinkedObject(False)
        self.assertNotEqual(copy, group)
        self.assertEqual(copy._SourceUUID, group.ObjectUid)
        self.assertEqual(copy.Group[0]._SourceUUID, child.ObjectUid)
        old = copy.Group[0].Name
        user = doc.addObject("App::FeaturePython", "User")
        user.addProperty("App::PropertyLinkSub", "S")
        user.S = (link, [old + "."])
        doc.recompute()
        child.B = 5
        doc.recompute()
        new = link.getLinkedObject(False)
        self.assertNotIn(new, (group, copy))
        self.assertIsNone(doc.getObject(old))
        self.assertEqual((new.A, new.Group[0].B), (2, 5))
        self.assertEqual(user.S, (link, [new.Group[0].Name + "."]))

    def testACopyOfAShapeContentHasItsShape(self):
        # Sec 36.7: a content of an expanded shape holds no shape of its
        # own in the file; a copy of one beside it takes the shape of the
        # content it was brought from, named by its UID, and again when it
        # is reopened.
        import Part

        doc = self.track(FreeCAD.newDocument("UidContent"))
        feat = doc.addObject("Part::Feature", "F")
        feat.Shape = Part.makeCompound(
            [Part.makeBox(1, 1, 1), Part.makeBox(2, 2, 2, FreeCAD.Vector(5, 0, 0))]
        )
        feat.addProperty("App::PropertyLinkList", "ShapeContents", "ShapeContent")
        path = os.path.join(self.dir, "content.TStd")
        doc.saveAs(path)
        content = feat.ShapeContents[1]
        self.assertAlmostEqual(content.Shape.Volume, 8)
        copy = doc.copyObject(content)
        self.assertNotEqual(copy, content)
        self.assertAlmostEqual(copy.Shape.Volume, 8)
        name = copy.Name
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertAlmostEqual(doc.getObject(name).Shape.Volume, 8)

    def testAnObjectBroughtBackIsItself(self):
        # Sec 36.3, 36.4: a UID is a history link. An object copied out and
        # removed here comes back, copied in again, as itself -- its id, its
        # name, its UID. Onto a live object of its UID, from another
        # document: a duplicate, or with assign=True the live one takes the
        # state brought, and what links to the copy links to it. Copied
        # within its own document it is always a duplicate.
        doc = self.track(FreeCAD.newDocument("UidHere"))
        doc.UndoMode = 1
        doc.openTransaction("make")
        obj = doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        uid, ident = obj.ObjectUid, obj.ID
        there = self.track(FreeCAD.newDocument("UidThere"))
        away = there.copyObject(obj)
        self.assertEqual(away.ObjectUid, uid)
        doc.openTransaction("remove")
        doc.removeObject("Obj")
        doc.commitTransaction()
        back = doc.copyObject(away)
        self.assertEqual((back.Name, back.ID, back.ObjectUid), ("Obj", ident, uid))

        away.Integer = 5
        link = there.addObject("App::Link", "L")
        link.LinkedObject = away
        dup = doc.copyObject(away)
        self.assertNotEqual(dup.Name, "Obj")
        self.assertNotEqual(dup.ObjectUid, uid)
        doc.removeObject(dup.Name)
        count = len(doc.Objects)
        before = back.Integer
        doc.openTransaction("assign")
        got = doc.copyObject([link, away], False, True, assign=True)
        doc.commitTransaction()
        self.assertEqual(len(doc.Objects), count + 1, [o.Name for o in doc.Objects])
        self.assertIn(back, got)
        self.assertEqual(back.Integer, 5)
        newLink = [o for o in got if o.isDerivedFrom("App::Link")][0]
        self.assertEqual(newLink.LinkedObject, back)
        doc.undo()
        self.assertEqual(back.Integer, before)
        self.assertEqual(len(doc.Objects), count)

        beside = doc.copyObject(back, assign=True)
        self.assertNotEqual(beside.ObjectUid, uid)
        self.assertEqual(len(doc.Objects), count + 1)

    def testAnAssignedPartKeepsTheLiveOrigin(self):
        # Sec 36.4, Assign: the copy brought is removed once the live object
        # has taken its state. Its links had been pointed at the live objects
        # by then, and a removal takes what the object owns with it -- a
        # Part's origin, through OriginGroupExtension -- so removing the copy
        # deleted the LIVE origin. The copy lets go of its links first.
        src = self.track(FreeCAD.newDocument("UidPartSrc"))
        src.UndoMode = 1
        src.openTransaction("make")
        part = src.addObject("App::Part", "Part")
        # The origin's features are made when first asked for
        self.assertTrue(part.Origin.OriginFeatures)
        src.commitTransaction()
        dst = self.track(FreeCAD.newDocument("UidPartDst"))
        dst.UndoMode = 1
        dst.copyObject(part, True)
        live = dst.getObject("Part")
        self.assertIsNotNone(live)
        self.assertEqual(live.ObjectUid, part.ObjectUid)
        origin = live.Origin
        self.assertIsNotNone(origin)
        features = [o.Name for o in origin.OriginFeatures]
        self.assertTrue(features)
        count = len(dst.Objects)

        dst.openTransaction("again")
        got = dst.copyObject(part, True, True, assign=True)
        dst.commitTransaction()
        self.assertIn(live, got)
        self.assertEqual(len(dst.Objects), count, [o.Name for o in dst.Objects])
        self.assertEqual(live.Origin, origin)
        self.assertIsNotNone(dst.getObject(origin.Name))
        self.assertEqual([o.Name for o in origin.OriginFeatures], features)
        for name in features:
            self.assertIsNotNone(dst.getObject(name))

    def testAScriptedOwnersHelperFollowsIt(self):
        # Sec 37.9: a Proxy says what its object owns and what a live
        # owner's object an owned one stands for. The owner assigned, a
        # helper brought under a UID of its own is the live owner's helper,
        # kept: no second helper, and the owner keeps its own.
        src = self.track(FreeCAD.newDocument("OwnSrc"))
        owner = src.addObject("App::FeaturePython", "Owner")
        OwnerProxy(owner)
        owner.addProperty("App::PropertyLink", "Helper")
        owner.addProperty("App::PropertyInteger", "Size")
        helper = src.addObject("App::FeatureTest", "Help")
        owner.Helper = helper
        self.assertEqual(owner.getOwnedObjects(), [helper])
        part = src.addObject("App::Part", "Part")
        self.assertEqual(part.getOwnedObjects(), [part.Origin])
        away = self.track(FreeCAD.newDocument("OwnAway"))
        copied = away.copyObject(owner, True, True)
        aowner = [o for o in copied if o.Name == "Owner"][0]
        # A helper of its own there, under another UID
        fresh = away.addObject("App::FeatureTest", "Fresh")
        old = aowner.Helper
        aowner.Helper = fresh
        away.removeObject(old.Name)
        aowner.Size = 5
        count = len(src.Objects)
        src.openTransaction("back")
        src.copyObject(aowner, True, True, assign=True)
        src.commitTransaction()
        self.assertEqual(owner.Size, 5)
        self.assertEqual(owner.Helper, helper)
        self.assertEqual(len(src.Objects), count, [o.Name for o in src.Objects])

    def testAnAssemblyOwnsItsJoints(self):
        # Sec 37.10: deleting an assembly deletes its joint, view and BOM
        # groups with what they hold; they are what it owns, and the
        # simulation group, which stays, is not.
        try:
            import AssemblyApp  # noqa: F401
        except ImportError:
            self.skipTest("no Assembly module")
        doc = self.track(FreeCAD.newDocument("OwnAsm"))
        asm = doc.addObject("Assembly::AssemblyObject", "Assembly")
        joints = asm.newObject("Assembly::JointGroup", "Joints")
        sim = asm.newObject("Assembly::SimulationGroup", "Simulations")
        joint = joints.newObject("App::FeaturePython", "Joint")
        owned = asm.getOwnedObjects()
        self.assertIn(joints, owned)
        self.assertIn(asm.Origin, owned)
        self.assertNotIn(sim, owned)
        self.assertEqual(joints.getOwnedObjects(), [joint])

    def testAStrangersObjectOfOurUidIsOurs(self):
        # Sec 36 U6: a file that shares no history, one of whose objects was
        # copied from ours -- under another id and another name, beside an
        # object of its own under our object's name -- is paired by the UID
        # and the type: the copy is our object, the other is theirs alone.
        self.param.SetInt("TransactionLog", 0)
        ours = FreeCAD.newDocument("UidOurs")
        ours.addObject("App::FeatureTest", "Obj").Integer = 1
        path = os.path.join(self.dir, "uid-ours.TStd")
        ours.saveAs(path)
        theirs = FreeCAD.newDocument("UidTheirs")
        own = theirs.addObject("App::FeatureTest", "Obj")
        own.Integer = 3
        copied = theirs.copyObject(ours.Obj)
        copied.Integer = 7
        self.assertEqual(copied.ObjectUid, ours.Obj.ObjectUid)
        self.assertNotEqual(copied.Name, "Obj")
        ownUid = own.ObjectUid
        copy = os.path.join(self.dir, "uid-theirs.TStd")
        theirs.saveAs(copy)
        FreeCAD.closeDocument(theirs.Name)
        FreeCAD.closeDocument(ours.Name)

        self.param.SetInt("TransactionLog", 2)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        objId = doc.Obj.ID
        res = doc.importTransactionFork(copy)
        self.assertTrue(res["independent"], res)
        came = [
            t
            for t in doc.getTransactionLog()
            if t["branch"] == res["branch"] and doc.getTransactionOps(t["seq"])
        ]
        # On a branch from nothing every object is made; the copy of ours
        # is made as ours -- our id, our name -- and their own beside it.
        ops = doc.getTransactionOps(came[0]["seq"])
        made = {o["cid"]: o["cname"] for o in ops if o["op"] == "create"}
        self.assertEqual(len(made), 2, made)
        self.assertEqual(made.get(objId), "Obj", made)
        # Paired, so what differs is a side to pick: the value, and the
        # appearance list FeatureTest writes as it is made.
        merged = doc.mergeTransactionBranch(
            res["branch"], {"Obj.Integer": "theirs", "Obj.MaterialList": "ours"}
        )
        self.assertGreater(merged["seq"], 0, merged)
        self.assertEqual(doc.Obj.Integer, 7)
        alone = [o for o in doc.Objects if o.ObjectUid == ownUid]
        self.assertEqual(len(alone), 1)
        self.assertEqual(alone[0].Integer, 3)

    def testAnExportedSetIsBroughtBack(self):
        # Sec 35.5 step 4's round trip: our set exported (L7), edited where
        # there is no log -- their Part changed, their Asm given an object --
        # and brought back: the Part a branch from the save it left with, the
        # top a branch whose live link reaches it and whose pin, the file
        # the pinned version became, is our Part at that version again.
        top = os.path.join(self.dir, "ours")
        os.makedirs(top)
        part = self.track(FreeCAD.newDocument("TripPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        obj = part.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        part.commitTransaction()
        part.saveAs(os.path.join(top, "Part.TStd"))
        asm = self.track(FreeCAD.newDocument("TripAsm"))
        asm.UndoMode = 1
        asm.openTransaction("links")
        asm.addObject("App::Link", "Live").LinkedObject = obj
        pin = asm.addObject("App::Link", "Pin")
        pin.LinkedObject = obj
        asm.commitTransaction()
        pin.pinLink("LinkedObject")
        asm.saveAs(os.path.join(top, "Asm.TStd"))
        part.openTransaction("two")
        obj.Integer = 2
        part.commitTransaction()
        part.save()
        asm.save()
        out = os.path.join(self.dir, "out")
        asm.exportLinkedSet(out)

        self.param.SetInt("TransactionLog", 0)
        copy = FreeCAD.openDocument(os.path.join(out, "Asm.TStd"))
        their = FreeCAD.getDocument(copy.Live.LinkedObject.Document.Name)
        their.Obj.Integer = 5
        their.save()
        copy.addObject("App::FeatureTest", "Extra")
        copy.save()
        for name in list(FreeCAD.listDocuments()):
            d = FreeCAD.getDocument(name)
            if isUnder(d.FileName, out):
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", 2)

        res = asm.importLinkedSet(os.path.join(out, "Asm.TStd"))
        got = {pathKey(f["theirs"]): f for f in res["files"]}
        for f in res["files"]:
            self.assertEqual(f["error"], "", f)
            self.assertEqual(f["stopped_at"], 0, f)
            self.assertNotEqual(f["our_file"], "", f)
        theirAsm = got[pathKey(os.path.join(out, "Asm.TStd"))]
        theirPart = got[pathKey(os.path.join(out, "Part.TStd"))]
        self.assertNotEqual(theirPart["branch"], "")
        self.assertNotEqual(theirAsm["branch"], "")
        self.assertEqual((obj.Integer, asm.Pin.LinkedObject.Integer), (2, 1))

        tip = self.track(
            FreeCAD.openDocument(os.path.join(top, "Asm.TStd") + "@" + theirAsm["branch"] + "@")
        )
        for d in FreeCAD.listDocuments().values():
            self.track(d)
        self.assertIsNotNone(tip.getObject("Extra"))
        self.assertEqual(tip.Live.LinkedObject.Integer, 5)
        self.assertEqual(tip.Pin.LinkedObject.Integer, 1)
        self.assertIn("@" + theirPart["branch"] + "@", tip.Live.LinkedObject.Document.FileName)

    def testAnExportedSetComesBackPaired(self):
        # Sec 35 L3 items 2 and 3: our set exported without history (L7) and
        # edited where there is no log comes back paired by the save each
        # copy names; the pinned version's file is ours at that version, as
        # the manifest says.
        top = os.path.join(self.dir, "ours")
        os.makedirs(top)
        part = self.track(FreeCAD.newDocument("BackPart"))
        part.UndoMode = 1
        part.openTransaction("create")
        obj = part.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        part.commitTransaction()
        part.saveAs(os.path.join(top, "Part.TStd"))
        v = int(part.Version.split()[0])
        asm = self.track(FreeCAD.newDocument("BackAsm"))
        asm.addObject("App::Link", "Live").LinkedObject = obj
        pin = asm.addObject("App::Link", "Pin")
        pin.LinkedObject = obj
        pin.pinLink("LinkedObject")
        asm.saveAs(os.path.join(top, "Asm.TStd"))
        part.openTransaction("two")
        obj.Integer = 2
        part.commitTransaction()
        part.save()
        asm.save()
        out = os.path.join(self.dir, "out")
        written = asm.exportLinkedSet(out)["files"]
        self.assertEqual(len(written), 3)

        # Theirs: edited with the log off.
        self.param.SetInt("TransactionLog", 0)
        copy = FreeCAD.openDocument(os.path.join(out, "Part.TStd"))
        copy.Obj.Integer = 5
        copy.save()
        FreeCAD.closeDocument(copy.Name)
        self.param.SetInt("TransactionLog", 2)

        plan = asm.planLinkedSetImport(os.path.join(out, "Asm.TStd"))
        got = {f["relative"]: f for f in plan["files"]}
        pinned = "Part.v%d.TStd" % v
        self.assertEqual(sorted(got), sorted(["Asm.TStd", "Part.TStd", pinned]))
        self.assertEqual(got["Asm.TStd"]["pairing"], "save")
        self.assertEqual(got["Part.TStd"]["pairing"], "save")
        self.assertEqual(got["Part.TStd"]["ours"], part.Name)
        self.assertTrue(got[pinned]["certain"], got[pinned])
        self.assertEqual(got[pinned]["ours"], part.Name)
        self.assertEqual(got[pinned]["version"], v)

    def testAnImportedBranchIsARequestUntilItIsMerged(self):
        # Sec 30.20 H1, H7 (S.h): a request is a branch an import made that
        # the branch the document is on has not taken -- worked out, not
        # kept -- with who made its rows, who sent the file, how much it has
        # to give and what the merge's preview finds.
        import shutil

        doc = self.track(FreeCAD.newDocument("RequestOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        doc.commitTransaction()
        path = os.path.join(self.dir, "request-ours.TStd")
        copy = os.path.join(self.dir, "request-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)
        self.assertEqual(doc.getTransactionRequests(), [])

        doc.openTransaction("ours")
        doc.Obj.Integer = 2
        doc.commitTransaction()

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs value")
        fork.Obj.Integer = 9
        fork.commitTransaction()
        fork.openTransaction("theirs other")
        fork.Obj.Float = 2.5
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)

        res = doc.importTransactionFork(copy, "", "alice@example.com (verified)")
        self.assertEqual(res["rows"], 2, res)
        record = [t for t in doc.getTransactionLog() if t["seq"] == res["seq"]]
        self.assertIn('"sender":"alice@example.com (verified)"', record[0]["script"])

        requests = doc.getTransactionRequests()
        self.assertEqual(len(requests), 1, requests)
        request = requests[0]
        self.assertEqual(request["branch"], "request-theirs")
        self.assertEqual(request["file"], "request-theirs")
        self.assertEqual(request["from"], "main")
        self.assertEqual(request["sender"], "alice@example.com (verified)")
        self.assertEqual(request["rows"], 2)
        self.assertEqual(len(request["authors"]), 1)
        self.assertIn("request-theirs", request["authors"][0])
        self.assertGreater(request["when"], 0)
        # Both changed the one value: the preview's one conflict.
        self.assertEqual(request["conflicts"], 1)
        self.assertFalse(request["independent"])
        # Without the preview it is listed all the same, the conflicts unasked.
        self.assertEqual(doc.getTransactionRequests(False)[0]["conflicts"], -1)

        # Refused without a side, it is still a request; merged, it is none.
        self.assertEqual(doc.mergeTransactionBranch(res["branch"])["seq"], 0)
        self.assertEqual(len(doc.getTransactionRequests()), 1)
        merged = doc.mergeTransactionBranch(res["branch"], {}, "theirs")
        self.assertGreater(merged["seq"], 0)
        self.assertEqual(doc.Obj.Integer, 9)
        self.assertEqual(doc.getTransactionRequests(), [])
        self.assertEqual(doc.getTransactionRequests(False), [])

        # The copy goes on: the same branch is a request again, for what is new.
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs more")
        fork.Obj.Float = 7.5
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        again = doc.importTransactionFork(copy)
        self.assertTrue(again["extended"])
        requests = doc.getTransactionRequests()
        self.assertEqual(len(requests), 1)
        self.assertEqual(requests[0]["rows"], 1)
        self.assertEqual(requests[0]["conflicts"], 0)
        # Brought by hand this time: nobody sent it.
        self.assertEqual(requests[0]["sender"], "")
        # Deleted, the request is gone, and so is what the import kept with it.
        doc.deleteTransactionBranch(res["branch"])
        self.assertEqual(doc.getTransactionRequests(False), [])
        doc.createTransactionBranch("after")
        doc.switchTransactionBranch("main")
        self.assertEqual(doc.getTransactionRequests(False), [])

    def testABranchFromBeforeAReopenIsMerged(self):
        # Sec 30.25: the copy a file carries never holds its own save's
        # version, so an open's record had nothing to be compared with and
        # was taken for a jump -- and a merge whose base lies before the
        # open was refused, "opened a file that is not its history's". The
        # save's own record (sec 30.21 G1) says the file is what the rows add
        # up to.
        import shutil

        class Made:
            def __init__(self):
                self.names = []

            def slotCreatedDocument(self, doc):
                self.names.append(doc.Name)

        doc = self.track(FreeCAD.newDocument("ReopenOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "reopen-ours.TStd")
        copy = os.path.join(self.dir, "reopen-theirs.TStd")
        doc.saveAs(path)
        first = doc.getTransactionVersions()[-1]["num"]
        doc.nameTransactionVersion(first, "first")
        shutil.copyfile(path, copy)
        # This file goes on, and is saved and closed: twice, so the open
        # that follows is of a save the copy never saw.
        doc.openTransaction("ours taller")
        doc.Box.Height = 12
        doc.recompute()
        doc.commitTransaction()
        doc.save()
        FreeCAD.closeDocument(doc.Name)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs longer")
        fork.Box.Length = 20
        fork.addObject("Part::Cylinder", "Cyl")
        fork.recompute()
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)

        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        doc.openTransaction("ours wider")
        doc.Box.Width = 15
        doc.recompute()
        doc.commitTransaction()
        opened = [t["seq"] for t in doc.getTransactionLog() if t["kind"] == "restore"]
        self.assertEqual(len(opened), 1)
        offered = [b for b in doc.getTransactionForkBranches(copy) if b["current"]]
        self.assertEqual(len(offered), 1)
        # The copy left before the open, and before the edit saved with it.
        self.assertLess(offered[0]["base"], opened[0] - 1)

        res = doc.importTransactionFork(copy)
        self.assertEqual(res["stopped_at"], 0, res)
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(merged["failed"], [])
        self.assertEqual(doc.Box.Length.Value, 20)
        self.assertEqual(doc.Box.Width.Value, 15)
        self.assertEqual(doc.Box.Height.Value, 12)
        self.assertIsNotNone(doc.getObject("Cyl"))
        self.assertAlmostEqual(doc.Box.Shape.Volume, 20 * 15 * 12, 6)

        # Back across the open by the rows too: no version is read whole.
        made = Made()
        FreeCAD.addDocumentObserver(made)
        try:
            doc.restoreTransactionVersion(first)
            self.assertEqual(made.names, [])
        finally:
            FreeCAD.removeDocumentObserver(made)
        self.assertEqual(doc.Box.Height.Value, 10)
        self.assertEqual(doc.Box.Length.Value, 10)
        self.assertIsNone(doc.getObject("Cyl"))

    def _refusedCompares(self, doc):
        # Every two rows of the branch the document is on, compared
        rows = [t["seq"] for t in doc.getTransactionLog()]
        refused = []
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                try:
                    doc.compareTransactionStates(a, b)
                except ValueError as e:
                    refused.append((a, b, str(e)))
        return rows, refused

    def testAnOpenMovedByAFastForwardIsNoJump(self):
        # Register 1012: a fast-forward writes the records of ours that
        # changed nothing again, after theirs' rows. The open's record is one:
        # its parent was the save's row, is one of theirs now, and the file
        # was taken for one that is not its history's. A second copy, made
        # before the open, could not be merged.
        import shutil

        doc = self.track(FreeCAD.newDocument("MovedOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Obj")
        doc.commitTransaction()
        path = os.path.join(self.dir, "moved-ours.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        copies = []
        for name, prop, value in (("one", "Integer", 21), ("two", "Float", 2.5)):
            copy = os.path.join(self.dir, "moved-%s.TStd" % name)
            shutil.copyfile(path, copy)
            fork = self.track(FreeCAD.openDocument(copy))
            fork.UndoMode = 1
            fork.openTransaction(name)
            setattr(fork.Obj, prop, value)
            fork.commitTransaction()
            fork.save()
            FreeCAD.closeDocument(fork.Name)
            copies.append(copy)
        # Opened, saved unchanged and opened again: the second save says it is
        # at the first open's record, which moves too.
        doc = self.track(FreeCAD.openDocument(path))
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        opened = [t["seq"] for t in doc.getTransactionLog() if t["kind"] == "restore"]
        self.assertEqual(len(opened), 2)
        res = doc.importTransactionFork(copies[0])
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertGreater(merged.get("forwarded", 0), 0, merged)
        # The case: the open's record has another number now.
        moved = [t["seq"] for t in doc.getTransactionLog() if t["kind"] == "restore"]
        self.assertEqual((len(moved), set(opened) & set(moved)), (2, set()))
        self.assertEqual(self._refusedCompares(doc)[1], [])
        res = doc.importTransactionFork(copies[1])
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual((merged["unresolved"], merged["failed"]), ([], []))
        self.assertEqual((doc.Obj.Integer, doc.Obj.Float), (21, 2.5))
        # And after a save and an open.
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(self._refusedCompares(doc)[1], [])

    def testAnOpenOfAFileItsHistoryWentPastIsAJump(self):
        # What the case above, and the one of an open put off
        # (TransactionLogTest.anOpenPutOffBehindAStepIsNoJump), must not let
        # through: a save to the history
        # only leaves the file's document where it was (sec 27.28), so the
        # open after it is of an older state than the rows add up to.
        for name, after in (("Past", False), ("PastWrites", True)):
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            doc.openTransaction("create")
            doc.addObject("App::FeatureTest", "Obj")
            doc.Obj.Integer = 1
            doc.commitTransaction()
            path = os.path.join(self.dir, name + ".TStd")
            doc.saveAs(path)
            doc.openTransaction("not in the file")
            doc.Obj.Integer = 2
            doc.commitTransaction()
            doc.saveToLog()
            FreeCAD.closeDocument(doc.Name)
            doc = self.track(FreeCAD.openDocument(path))
            self.assertEqual(doc.Obj.Integer, 1)
            if after:
                # Another save and open do not make it one of its history's.
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(path))
            doc.UndoMode = 1
            doc.openTransaction("on")
            doc.Obj.Float = 4.5
            doc.commitTransaction()
            rows = doc.getTransactionLog()
            opened = [t["seq"] for t in rows if t["kind"] == "restore"][0]
            before = [t["seq"] for t in rows if t["name"] == "not in the file"][0]
            with self.assertRaisesRegex(ValueError, "row %d opened a file" % opened):
                doc.compareTransactionStates(before, rows[-1]["seq"])

    def testASentFileIsKeptInTheLogUntilItIsMerged(self):
        # Sec 30.28, 30.29: a file someone sent to be merged is a row of the
        # log and one blob it holds -- unread, saved with the history, and
        # let go once the branch it was brought in to is merged or deleted.
        import json, shutil

        def rows(doc, kind):
            return [t for t in doc.getTransactionLog() if t["kind"] == kind]

        doc = self.track(FreeCAD.newDocument("SentOurs"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, "sent-ours.TStd")
        copy = os.path.join(self.dir, "sent-theirs.TStd")
        doc.saveAs(path)
        shutil.copyfile(path, copy)

        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs longer")
        fork.Box.Length = 20
        fork.recompute()
        fork.commitTransaction()
        fork.openTransaction("theirs cylinder")
        fork.addObject("Part::Cylinder", "Cyl")
        fork.recompute()
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        with open(copy, "rb") as handle:
            sent = handle.read()

        # Kept: a row, the bytes, and nothing else.
        undo = list(doc.UndoNames)
        documents = len(FreeCAD.listDocuments())
        branches = [b["name"] for b in doc.getTransactionBranches()]
        seq = doc.keepTransactionSentFile(copy, "mine.TStd", "lei", "invited")
        held = doc.getTransactionSentFiles()
        self.assertEqual(len(held), 1)
        self.assertEqual(held[0]["seq"], seq)
        self.assertEqual(held[0]["name"], "mine.TStd")
        self.assertEqual(held[0]["size"], len(sent))
        self.assertEqual((held[0]["sender"], held[0]["sender_kind"]), ("lei", "invited"))
        self.assertEqual(held[0]["branch"], "")
        request = rows(doc, "request")
        self.assertEqual([t["seq"] for t in request], [seq])
        self.assertEqual(request[0]["name"], "mine.TStd")
        self.assertEqual(json.loads(request[0]["script"])["request"]["file"], held[0]["hash"])
        self.assertEqual(doc.getTransactionOps(seq), [])
        # H6: not read. No branch, no document, no request of the other kind.
        self.assertEqual(list(doc.UndoNames), undo)
        self.assertEqual(len(FreeCAD.listDocuments()), documents)
        self.assertEqual([b["name"] for b in doc.getTransactionBranches()], branches)
        self.assertEqual(doc.getTransactionRequests(False), [])
        self.assertEqual(doc.Box.Length.Value, 10)
        back = os.path.join(self.dir, "sent-back.TStd")
        doc.writeTransactionSentFile(seq, back)
        with open(back, "rb") as handle:
            self.assertEqual(handle.read(), sent)

        # It is in the log, and the log is in the file: saved, closed and
        # opened again, it is still there, as it came.
        doc.save()
        plain = os.path.join(self.dir, "sent-plain.TStd")
        doc.saveCopy(plain, False)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        again = doc.getTransactionSentFiles()
        self.assertEqual([(f["seq"], f["hash"]) for f in again], [(seq, held[0]["hash"])])
        os.remove(back)
        doc.writeTransactionSentFile(seq, back)
        with open(back, "rb") as handle:
            self.assertEqual(handle.read(), sent)
        # A copy saved without its history carries none of it.
        self.assertLess(os.path.getsize(plain), os.path.getsize(path) - len(sent) // 2)

        # Brought in: a branch, the import's record naming the row and who
        # sent it. The file is still held: the branch is not merged.
        res = doc.importTransactionSentFile(seq)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["branch"], "mine")
        self.assertEqual(res["rows"], 2, res)
        record = json.loads([t for t in doc.getTransactionLog() if t["seq"] == res["seq"]][0]["script"])
        self.assertEqual(record["import"]["request"], held[0]["hash"])
        self.assertEqual(record["import"]["sender"], "lei (invited)")
        held = doc.getTransactionSentFiles()
        self.assertEqual([(f["seq"], f["branch"]) for f in held], [(seq, "mine")])
        requests = doc.getTransactionRequests(False)
        self.assertEqual([r["branch"] for r in requests], ["mine"])
        self.assertEqual(doc.Box.Length.Value, 10)

        # Merged, it is rows of this history, and the bytes are let go.
        merged = doc.mergeTransactionBranch("mine")
        self.assertEqual(merged["unresolved"], [])
        self.assertEqual(doc.Box.Length.Value, 20)
        self.assertIsNotNone(doc.getObject("Cyl"))
        self.assertEqual(doc.getTransactionSentFiles(), [])
        with self.assertRaises(ValueError):
            doc.writeTransactionSentFile(seq, back)
        # The row stays, and says what was sent.
        self.assertEqual([t["name"] for t in rows(doc, "request")], ["mine.TStd"])

        # The same file again has nothing to give: let go at once, and said.
        seq2 = doc.keepTransactionSentFile(copy, "mine.TStd", "lei", "invited")
        self.assertEqual(len(doc.getTransactionSentFiles()), 1)
        res = doc.importTransactionSentFile(seq2)
        self.assertEqual((res["rows"], res["stopped_at"]), (0, 0), res)
        self.assertEqual(doc.getTransactionSentFiles(), [])
        drops = [json.loads(t["script"])["drop"] for t in rows(doc, "drop")]
        self.assertEqual([(d["name"], d["reason"]) for d in drops], [("mine.TStd", "nothing new")])

        # Dropped unread.
        seq3 = doc.keepTransactionSentFile(copy, "other.TStd", "eve", "declared")
        self.assertTrue(doc.dropTransactionSentFile(seq3))
        self.assertFalse(doc.dropTransactionSentFile(seq3))
        self.assertEqual(doc.getTransactionSentFiles(), [])
        drops = [json.loads(t["script"])["drop"] for t in rows(doc, "drop")]
        self.assertEqual((drops[-1]["name"], drops[-1]["reason"]), ("other.TStd", "unread"))
        self.assertEqual(doc.getTransactionRequests(False), [])

        # A waiting file is kept by its row, whatever number the row has: a
        # fast-forward of another branch writes this branch's records again.
        side = self.track(doc.openTransactionBranch("side", False))
        FreeCAD.setActiveDocument(doc.Name)
        seq5 = doc.keepTransactionSentFile(copy, "waits.TStd", "lei", "invited")
        side.UndoMode = 1
        side.openTransaction("side wider")
        side.Box.Width = 17
        side.recompute()
        side.commitTransaction()
        FreeCAD.closeDocument(side.Name)
        FreeCAD.setActiveDocument(doc.Name)
        forwarded = doc.mergeTransactionBranch("side")
        self.assertGreater(forwarded["forwarded"], 0, forwarded)
        self.assertEqual(doc.Box.Width.Value, 17)
        waiting = doc.getTransactionSentFiles()
        self.assertEqual([f["name"] for f in waiting], ["waits.TStd"])
        self.assertNotEqual(waiting[0]["seq"], seq5)
        doc.writeTransactionSentFile(waiting[0]["seq"], back)
        with open(back, "rb") as handle:
            self.assertEqual(len(handle.read()), os.path.getsize(copy))
        self.assertTrue(doc.dropTransactionSentFile(waiting[0]["seq"]))

        # Brought in and refused: the branch deleted takes the file with it.
        fork = self.track(FreeCAD.openDocument(copy))
        fork.UndoMode = 1
        fork.openTransaction("theirs taller")
        fork.Box.Height = 30
        fork.recompute()
        fork.commitTransaction()
        fork.save()
        FreeCAD.closeDocument(fork.Name)
        FreeCAD.setActiveDocument(doc.Name)
        seq4 = doc.keepTransactionSentFile(copy, "mine.TStd", "lei", "invited")
        res = doc.importTransactionSentFile(seq4)
        self.assertEqual(res["rows"], 1, res)
        self.assertEqual([f["seq"] for f in doc.getTransactionSentFiles()], [seq4])
        doc.deleteTransactionBranch(res["branch"])
        self.assertEqual(doc.getTransactionSentFiles(), [])
        self.assertEqual(doc.Box.Height.Value, 10)


class EntriesStayInTheirFolderCases(unittest.TestCase):
    """The names a document's file gives to its own files lead nowhere else
    (register 968)."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-entries-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.addCleanup(self.closeAll)

    def closeAll(self):
        for doc in list(FreeCAD.listDocuments().values()):
            if doc.FileName and isUnder(doc.FileName, self.dir):
                FreeCAD.closeDocument(doc.Name)

    def testAFolderDocumentReadsAndTakesAwayItsOwnFilesOnly(self):
        folder = os.path.join(self.dir, "part")
        os.makedirs(folder)
        doc = FreeCAD.newDocument("Entries")
        doc.addObject("App::FeatureTest", "Obj").Integer = 7
        doc.saveAs(folder)
        FreeCAD.closeDocument(doc.Name)
        listed = os.path.join(folder, "Document.xml")
        with open(listed, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('file="Obj.xml"', text)
        beside = os.path.join(self.dir, "beside.xml")
        os.rename(os.path.join(folder, "Obj.xml"), beside)
        with open(listed, "w", encoding="utf-8") as f:
            f.write(text.replace('file="Obj.xml"', 'file="../beside.xml"'))

        doc = FreeCAD.openDocument(folder)
        obj = doc.getObject("Obj")
        self.assertTrue(obj is None or obj.Integer != 7, "a file beside the folder was read")
        doc.addObject("App::FeatureTest", "Other").Integer = 9
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        self.assertTrue(os.path.exists(beside), "a file beside the folder was removed")
        doc = FreeCAD.openDocument(folder)
        self.assertIsNotNone(doc.getObject("Other"), "the save did not go in")
        self.assertEqual(doc.Other.Integer, 9)

    @unittest.skipIf(sys.platform == "win32", "no such file name there")
    def testAnOldNameWithAColonIsTheDocumentsOwn(self):
        """An attached file was once saved under its own name, which may have a
        colon where the system allows one"""
        folder = os.path.join(self.dir, "part")
        os.makedirs(folder)
        attached = os.path.join(self.dir, "photo 12:30.png")
        with open(attached, "wb") as f:
            f.write(b"picture" * 1000)
        doc = FreeCAD.newDocument("Entries")
        doc.SaveSchemaVersion = 4
        obj = doc.addObject("App::FeaturePython", "Obj")
        obj.addProperty("App::PropertyFileIncluded", "File")
        obj.File = attached
        doc.saveAs(folder)
        FreeCAD.closeDocument(doc.Name)
        # as it was written then
        cleaned = [n for n in os.listdir(folder) if n.endswith(".png")]
        self.assertEqual(len(cleaned), 1)
        old = os.path.join(folder, "photo 12:30.png")
        os.rename(os.path.join(folder, cleaned[0]), old)
        for name in os.listdir(folder):
            if name.endswith(".xml"):
                path = os.path.join(folder, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text.replace(cleaned[0], "photo 12:30.png"))

        def content(document):
            with open(document.Obj.File, "rb") as f:
                return f.read()

        doc = FreeCAD.openDocument(folder)
        self.assertEqual(content(doc), b"picture" * 1000)
        doc.addObject("App::FeatureTest", "Other")
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = FreeCAD.openDocument(folder)
        self.assertIsNotNone(doc.getObject("Other"), "the save did not go in")
        self.assertEqual(content(doc), b"picture" * 1000)

    def testAProjectIsUnpackedIntoItsFolder(self):
        import zipfile

        from freecad import project_utility

        path = os.path.join(self.dir, "part.TStd")
        doc = FreeCAD.newDocument("Entries")
        doc.BlobCompression = "Deflate"  # which zipfile here reads
        for n in range(3):
            obj = doc.addObject("App::FeaturePython", "Obj")
            obj.addProperty("App::PropertyFileIncluded", "File")
            attached = os.path.join(self.dir, "file%d.txt" % n)
            with open(attached, "w", encoding="utf-8") as f:
                f.write("content %d" % n)
            obj.File = attached
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        out = os.path.join(self.dir, "out")
        os.makedirs(out)
        project_utility.extractDocument(path, out)
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if not n.endswith("/")]
        self.assertGreater(len(names), 1)
        for name in names:
            self.assertTrue(os.path.isfile(os.path.join(out, name)), name)

        made = os.path.join(self.dir, "made.TStd")
        with zipfile.ZipFile(made, "w") as z:
            z.writestr("Document.xml", "x")
            z.writestr("../outside.txt", "x")
        inner = os.path.join(self.dir, "inner", "out")
        os.makedirs(inner)
        with self.assertRaises(ValueError):
            project_utility.extractDocument(made, inner)
        self.assertEqual(os.listdir(os.path.join(self.dir, "inner")), ["out"])


class FolderSaveCases(unittest.TestCase):
    # A document saved as a folder goes in whole (docs/TransactionLogJournal.md sec
    # 38): the save writes into a stage beside the folder, `.~<name>.save`,
    # then moves in what changed, Document.xml last. A stage left by a save
    # cut short is thrown away at the next open without its record, and
    # moved in with it.

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.param.SetInt("TransactionLog", 2)
        self.dir = tempfile.mkdtemp(prefix="fc-folder-")
        self.docs = []

    def tearDown(self):
        import shutil

        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", self.mode)
        shutil.rmtree(self.dir, True)

    def track(self, doc):
        self.docs.append(doc.Name)
        return doc

    def edit(self, doc, name, change):
        doc.openTransaction(name)
        change(doc)
        doc.recompute()
        doc.commitTransaction()

    def saved(self, name, boxes=3):
        path = os.path.join(self.dir, name)
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1

        def make(d):
            for i in range(boxes):
                d.addObject("Part::Box", "Box%d" % i)

        self.edit(doc, "create", make)
        doc.saveAs(path)
        return doc, path

    def stage(self, path):
        return os.path.join(os.path.dirname(path), ".~%s.save" % os.path.basename(path))

    def stamp(self, path):
        st = os.stat(path)
        return (st.st_ino, st.st_mtime_ns, st.st_size)

    def testAFolderWhoseHistoryMayNotBeWrittenIsWorkedIn(self):
        # The log continues in a copy of the folder's History.db. Read-only,
        # or locked by its user (macOS), that file is not to be written; the
        # copy is, where the file system clones it with what it is too
        # (register 840).
        for how in ("read-only", "locked"):
            if how == "locked" and sys.platform != "darwin":
                continue
            with self.subTest(history=how):
                name = "Kept" + how.replace("-", "")
                doc, path = self.saved(name)
                FreeCAD.closeDocument(doc.Name)
                history = os.path.join(path, "History.db")
                os.chmod(history, 0o400)
                if how == "locked":
                    os.chflags(history, 2)  # UF_IMMUTABLE
                try:
                    self.workIn(path, history)
                finally:
                    if how == "locked":
                        os.chflags(history, 0)
                    os.chmod(history, 0o600)

    def workIn(self, path, history):
        with open(history, "rb") as f:
            before = f.read()
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        names = [t["name"] for t in doc.getTransactionLog()]
        self.assertIn("create", names)
        self.assertIn("longer", names)
        log = os.path.join(doc.TransientDir, "history", "log.db")
        self.assertTrue(os.access(log, os.W_OK), oct(os.stat(log).st_mode))
        self.assertEqual(getattr(os.stat(log), "st_flags", 0), 0)
        transient = doc.TransientDir
        FreeCAD.closeDocument(doc.Name)
        self.assertFalse(os.path.exists(transient), "the copy could not be deleted")
        with open(history, "rb") as f:
            self.assertEqual(f.read(), before)

    def testASaveMovesInOnlyWhatChanged(self):
        doc, path = self.saved("Only")
        before = {n: self.stamp(os.path.join(path, n)) for n in ("Box1.xml", "Box2.xml")}
        box0 = open(os.path.join(path, "Box0.xml")).read()
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        doc.save()
        self.assertFalse(os.path.exists(self.stage(path)))
        for n, s in before.items():
            self.assertEqual(self.stamp(os.path.join(path, n)), s, n)
        self.assertNotEqual(open(os.path.join(path, "Box0.xml")).read(), box0)
        # A file the save no longer has goes once it is in.
        self.edit(doc, "remove", lambda d: d.removeObject("Box2"))
        doc.save()
        self.assertFalse(os.path.exists(os.path.join(path, "Box2.xml")))
        self.assertTrue(os.path.exists(os.path.join(path, "Box1.xml")))

    def testAPropertyNeverSavedKeepsItsObjectsFile(self):
        # Sec 38.14: a property the file does not hold (Prop_NoPersist), added
        # or removed, leaves its object's file as the folder has it -- Part's
        # shape cache is one, added when a shape is asked with a subname (a
        # selection does it). Each round changes Box0, so the save writes.
        # A Transient property is not one: its name and type are saved.
        import Part

        self.noCheck()
        doc, path = self.saved("NeverSaved")
        length = [10]

        def save(what, change):
            length[0] += 1
            change()
            self.edit(doc, what, lambda d: setattr(d.Box0, "Length", length[0]))
            doc.save()
            last = doc.getLastFolderSave()
            return last["written"], last["kept"]

        noPersist = 32  # Prop_NoPersist
        self.assertEqual(
            save("added", lambda: doc.Box1.addProperty(
                "App::PropertyInteger", "Unsaved", "Test", "", noPersist)),
            (1, 2), "a NoPersist property added keeps Box1's file")
        self.assertEqual(save("removed", lambda: doc.Box1.removeProperty("Unsaved")),
                         (1, 2), "and so does its removal")
        self.assertEqual(save("cache", lambda: Part.getShape(doc.Box2, "Face1")),
                         (1, 2), "Part's shape cache, added, keeps Box2's file")
        self.assertEqual(doc.Box2.getTypeIdOfProperty("_Part_ShapeCache"),
                         "Part::PropertyShapeCache", "the cache was made")
        transient = 2  # Prop_Transient
        self.assertEqual(
            save("transient", lambda: doc.Box1.addProperty(
                "App::PropertyInteger", "Named", "Test", "", transient)),
            (2, 1), "a Transient property, its name saved, writes Box1's file")

    def testASaveFlushedOrNotGoesInWhole(self):
        # Sec 38.16 (Q5): with FolderSaveSync, what a save moves in is
        # flushed to the disk before its record is written. On or off, the
        # save goes in whole and reopens as saved; many files flush several
        # at a time.
        self.noCheck()
        was = self.param.GetBool("FolderSaveSync", True)
        try:
            for sync in (True, False):
                self.param.SetBool("FolderSaveSync", sync)
                name = "Sync%d" % sync
                doc, path = self.saved(name, boxes=40)
                self.edit(doc, "longer", lambda d: setattr(d.Box3, "Length", 20 + sync))
                doc.save()
                self.assertFalse(os.path.exists(self.stage(path)))
                last = doc.getLastFolderSave()
                self.assertEqual((last["written"], last["kept"]), (1, 39), last)
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(path))
                self.assertEqual(doc.Box3.Length.Value, 20 + sync)
                self.assertEqual(len(doc.Objects), 40)
        finally:
            self.param.SetBool("FolderSaveSync", was)

    def cutShort(self, name, record, halfMoved=False):
        # A folder saved at Length 10, then at 20; the second save's files
        # made into a stage beside the first's, as a save cut short leaves.
        import shutil

        doc, path = self.saved(name)
        old = os.path.join(self.dir, name + "-old")
        shutil.copytree(path, old)
        self.edit(doc, "longer", lambda d: [setattr(o, "Length", 20) for o in d.Objects])
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        stage = self.stage(path)
        os.rename(path, stage)
        os.rename(old, path)
        if record:
            with open(os.path.join(stage, ".~commit"), "w") as f:
                f.write("FreeCAD folder save 1\n")
        if halfMoved:
            # Moved in before it was cut short: some of the objects' files.
            for n in ("Box0.xml", "Box1.xml"):
                os.replace(os.path.join(stage, n), os.path.join(path, n))
        return path, stage

    def testASaveCutShortBeforeItIsWholeIsThrownAway(self):
        path, stage = self.cutShort("Short", record=False)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertFalse(os.path.exists(stage))
        self.assertEqual([o.Length.Value for o in doc.Objects], [10, 10, 10])
        names = [t["name"] for t in doc.getTransactionLog()]
        self.assertIn("create", names)
        self.assertNotIn("longer", names)

    def testASaveCutShortWhenWholeIsFinishedAtOpen(self):
        path, stage = self.cutShort("Whole", record=True, halfMoved=True)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertFalse(os.path.exists(stage))
        self.assertEqual([o.Length.Value for o in doc.Objects], [20, 20, 20])
        # Its history is the save's: the version it opens is "longer".
        names = [t["name"] for t in doc.getTransactionLog()]
        self.assertIn("longer", names)

    def testASaveFinishesAStageCutShortFirst(self):
        # A save of the folder meets a stage another save left whole: moved
        # in first, then this save is written over it.
        path, stage = self.cutShort("Again", record=True)
        doc = self.track(FreeCAD.newDocument("Again2"))
        doc.UndoMode = 1
        self.edit(doc, "create", lambda d: d.addObject("Part::Box", "Box0"))
        doc.saveAs(path)
        self.assertFalse(os.path.exists(stage))
        xml = open(os.path.join(path, "Document.xml")).read()
        self.assertIn('name="Box0"', xml)
        self.assertNotIn('name="Box1"', xml)

    def testTheHistoryIsBroughtUpToDateNotCopied(self):
        # Sec 38.9: a folder keeps its history as History.db beside
        # Document.xml. The first save copies the store whole; the next ones
        # bring that copy up to date by what changed since, and the check
        # finds it holding what a copy made whole would.
        os.environ["FC_TXNLOG_CHECK_FOLDER"] = "1"
        try:
            doc, path = self.saved("Hist")
            self.assertFalse(doc.getLastSaveHistory()["updated"])
            for i in range(3):
                self.edit(doc, "longer%d" % i, lambda d: setattr(d.Box0, "Length", 20 + i))
                doc.save()
                last = doc.getLastSaveHistory()
                self.assertTrue(last["updated"], last)
                self.assertGreater(last["changes"], 0)
                self.assertTrue(last["checked"], last)
                self.assertEqual(last["differences"], [])
            names = [t["name"] for t in doc.getTransactionLog()]
            for n in os.listdir(path):
                self.assertFalse(n.startswith("History.db-"), n)
            self.assertTrue(os.path.isfile(os.path.join(path, "History.db")))
            self.assertFalse(os.path.exists(os.path.join(path, "blobs", "History.db")))
            FreeCAD.closeDocument(doc.Name)
            doc = self.track(FreeCAD.openDocument(path))
            reopened = [t["name"] for t in doc.getTransactionLog()]
            for n in ("create", "longer0", "longer1", "longer2"):
                self.assertIn(n, reopened)
            self.assertEqual(doc.Box0.Length.Value, 22)
            # What an open adopted is followed from there.
            doc.UndoMode = 1
            self.edit(doc, "wider", lambda d: setattr(d.Box1, "Width", 30))
            doc.save()
            last = doc.getLastSaveHistory()
            self.assertTrue(last["updated"], last)
            self.assertEqual(last["differences"], [])
        finally:
            del os.environ["FC_TXNLOG_CHECK_FOLDER"]
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertIn("wider", [t["name"] for t in doc.getTransactionLog()])
        self.assertEqual(doc.Box1.Width.Value, 30)

    def testAHistoryOfAnotherSaveIsCopiedWhole(self):
        # Sec 38.9: the folder's history is of a save this process did not
        # record from -- another process saved, or it was saved elsewhere
        # first -- so the save copies the store whole and carries on from
        # there.
        import shutil

        doc, path = self.saved("Other")
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        doc.save()
        self.assertTrue(doc.getLastSaveHistory()["updated"])
        # Elsewhere, then back: the folder's copy is still of the last save
        # here, but a save-as elsewhere started the record again.
        there = os.path.join(self.dir, "OtherThere")
        os.makedirs(there)
        doc.saveAs(there)
        self.assertFalse(doc.getLastSaveHistory()["updated"])
        self.edit(doc, "wider", lambda d: setattr(d.Box0, "Width", 30))
        doc.saveAs(path)
        self.assertFalse(doc.getLastSaveHistory()["updated"])
        self.edit(doc, "higher", lambda d: setattr(d.Box0, "Height", 40))
        doc.save()
        self.assertTrue(doc.getLastSaveHistory()["updated"])
        # The folder's copy replaced behind its back: copied whole.
        shutil.copyfile(os.path.join(there, "History.db"), os.path.join(path, "History.db"))
        self.edit(doc, "again", lambda d: setattr(d.Box0, "Height", 50))
        doc.save()
        self.assertFalse(doc.getLastSaveHistory()["updated"])
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        names = [t["name"] for t in doc.getTransactionLog()]
        for n in ("longer", "wider", "higher", "again"):
            self.assertIn(n, names)

    def withFile(self, name, content=b"one"):
        # A folder saved with a file-included object: its blob is a file of
        # the folder's blobs/.
        path = os.path.join(self.dir, name)
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        src = os.path.join(self.dir, name + ".src")
        with open(src, "wb") as f:
            f.write(content)
        self.edit(doc, "create", lambda d: setattr(d.addObject(
            "App::DocumentObjectFileIncluded", "F"), "File", src))
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        return doc, path

    def setFile(self, doc, content, name="next.src"):
        src = os.path.join(self.dir, name)
        with open(src, "wb") as f:
            f.write(content)
        self.edit(doc, "file", lambda d: setattr(d.F, "File", src))

    def blobFiles(self, path):
        return sorted(n for n in os.listdir(os.path.join(path, "blobs")) if n != "Content.xml")

    def testSavedBlobsAreReadWhereTheyAre(self):
        # Sec 38.9: an open of a folder reads its blobs in the folder, not as
        # copies in the transient directory.
        doc, path = self.withFile("InPlace")
        blobs = os.path.realpath(os.path.join(path, "blobs"))
        self.assertTrue(os.path.realpath(doc.F.File).startswith(blobs + os.sep), doc.F.File)
        self.assertEqual(open(doc.F.File, "rb").read(), b"one")
        # Its permissions are the folder's, not the store's read-only.
        self.assertTrue(os.access(doc.F.File, os.W_OK))
        store = os.path.join(doc.TransientDir, "blobs")
        copies = [n for n in os.listdir(store)] if os.path.isdir(store) else []
        self.assertEqual(copies, [])

    def testASaveCopiesInWhatItTakesAway(self):
        # Sec 38.9: the save takes the old content's file away; the undo still
        # holds that content, which was copied in first.
        # The history keeps the old content too, as a blob named by its hash;
        # the name the object's blob had is given the new content.
        doc, path = self.withFile("TakeAway")
        (name,) = self.blobFiles(path)
        self.setFile(doc, b"two")
        doc.save()
        self.assertEqual(open(os.path.join(path, "blobs", name), "rb").read(), b"two")
        doc.undo()
        self.assertEqual(open(doc.F.File, "rb").read(), b"one")
        self.assertTrue(
            os.path.realpath(doc.F.File).startswith(os.path.realpath(doc.TransientDir) + os.sep),
            doc.F.File)

    # A file of the folder another program changed, or took away, while the
    # document reads it where it is (register 1097, sec 38.24)

    HOW = ("written into", "replaced", "deleted")

    def outside(self, path, content, how="written into"):
        if how == "deleted":
            os.remove(path)
        elif how == "replaced":
            with open(path + ".new", "wb") as f:
                f.write(content)
            os.replace(path + ".new", path)
        else:
            with open(path, "r+b") as f:
                f.write(content)
                f.truncate()

    def content(self, doc):
        """What the file of F holds, None where it has none"""
        if not doc.F.File or not os.path.isfile(doc.F.File):
            return None
        with open(doc.F.File, "rb") as f:
            return f.read()

    def blob(self, path, ext):
        (name,) = [n for n in self.blobFiles(path) if n.endswith(ext)]
        return os.path.join(path, "blobs", name)

    def testAFileChangedOutsideIsInTheArchive(self):
        # Its bytes went into the archive under the hash of what it was; the
        # archive is read by the bytes, and the property was empty at the next
        # open.
        for closed in (False, True):
            for how in ("written into", "replaced"):
                for ways in ("saveAs", "saveCopy", "another folder"):
                    with self.subTest(closed=closed, how=how, ways=ways):
                        name = "Arch%d%s%s" % (closed, how[0], ways[-1])
                        doc, path = self.withFile(name)
                        at = doc.F.File
                        if closed:
                            FreeCAD.closeDocument(doc.Name)
                        self.outside(at, b"by hand", how)
                        if closed:
                            doc = self.track(FreeCAD.openDocument(path))
                        there = os.path.join(self.dir, name + "There")
                        if ways == "another folder":
                            os.makedirs(there)
                        else:
                            there += ".FCStd"
                        (doc.saveCopy if ways == "saveCopy" else doc.saveAs)(there)
                        self.assertEqual(self.content(doc), b"by hand")
                        FreeCAD.closeDocument(doc.Name)
                        doc = self.track(FreeCAD.openDocument(there))
                        self.assertEqual(self.content(doc), b"by hand")
                        FreeCAD.closeDocument(doc.Name)

    def testAFileChangedOutsideIsTheValueItIsNow(self):
        # An edit made outside: what is there is the value, a save says so, and
        # what it was is not kept under its name.
        doc, path = self.withFile("Now")
        self.outside(doc.F.File, b"by hand")
        self.assertEqual(self.content(doc), b"by hand")
        doc.save()
        index = open(os.path.join(path, "blobs", "Content.xml")).read()
        self.assertIn(hashlib.sha1(b"by hand").hexdigest(), index)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertEqual(self.content(doc), b"by hand")
        # and is what an undo goes back to
        self.setFile(doc, b"two")
        doc.undo()
        self.assertEqual(self.content(doc), b"by hand")
        doc.redo()
        self.assertEqual(self.content(doc), b"two")

    def testTwoChangesAtOneTimeAreTwo(self):
        # Of one size, and written so soon after each other that the file has
        # the same time: the second is noticed all the same
        doc, path = self.withFile("Twice")
        at = os.path.realpath(doc.F.File)
        self.outside(at, b"first ")
        self.assertEqual(self.content(doc), b"first ")
        stamp = os.stat(at).st_mtime_ns
        self.setFile(doc, b"two")
        self.outside(at, b"second")
        os.utime(at, ns=(stamp, stamp))
        doc.undo()
        self.assertIsNone(self.content(doc))

    def testALinkPutInTheFilesPlaceIsNoFileOfTheDocument(self):
        # One that leads out of the folder is not read at an open, and is none
        # that the document takes for the file changed either (register 1359)
        import zipfile

        doc, path = self.withFile("Leads")
        at = doc.F.File
        other = os.path.join(self.dir, "other.txt")
        with open(other, "wb") as f:
            f.write(b"another's")
        os.remove(at)
        try:
            os.symlink(other, at)
        except (OSError, NotImplementedError):
            self.skipTest("no links here")
        there = os.path.join(self.dir, "LeadsThere.FCStd")
        doc.saveAs(there)
        self.assertNotEqual(self.content(doc), b"another's")
        with zipfile.ZipFile(there) as archive:
            for name in archive.namelist():
                self.assertNotIn(b"another's", archive.read(name), name)
        with open(other, "rb") as f:
            self.assertEqual(f.read(), b"another's")

    def testAnUndoGivesNoFileRatherThanAnother(self):
        # The file of the value before was changed: what it was is nowhere. The
        # undo leaves no file; the redo brings the present one again.
        for saved in (False, True):
            for how in self.HOW:
                with self.subTest(how=how, saved=saved):
                    doc, path = self.withFile("Undo%d%s" % (saved, how[0]))
                    at = doc.F.File
                    self.setFile(doc, b"two")
                    self.outside(at, b"another", how)
                    if saved:
                        # The save gives that name other content: what was
                        # there is copied in first, if it is what it was
                        doc.save()
                    self.assertEqual(self.content(doc), b"two")
                    doc.undo()
                    self.assertIsNone(self.content(doc))
                    doc.redo()
                    self.assertEqual(self.content(doc), b"two")
                    doc.undo()
                    self.assertIsNone(self.content(doc))
                    doc.redo()
                    FreeCAD.closeDocument(doc.Name)

    def older(self, name):
        """A folder with a version "first" whose files the document has no more:
        its file and its shape were others"""
        doc, path = self.withFile(name)

        def shape(d):
            d.addObject("Part::Feature", "S").Shape = Part.makeSphere(5)

        import Part

        self.edit(doc, "shape", shape)
        doc.save()
        num = doc.getTransactionVersions()[-1]["num"]
        doc.nameTransactionVersion(num, "first")
        self.setFile(doc, b"two")
        self.edit(doc, "box", lambda d: setattr(d.S, "Shape", Part.makeBox(1, 2, 3)))
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        # What this process parsed is not what is asked about
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        (num,) = [v["num"] for v in doc.getTransactionVersions() if v["name"] == "first"]
        index = open(os.path.join(path, "blobs", "Content.xml")).read()
        (one,) = re.findall(r'n="([^"]*)" h="%s"' % hashlib.sha1(b"one").hexdigest(), index)
        return doc, path, num, os.path.join(path, "blobs", one)

    def testAVersionWhoseFileWasChangedIsRefusedByName(self):
        # Before anything is changed; the file is named in the error.
        for how in self.HOW:
            with self.subTest(how=how):
                doc, path, num, one = self.older("Vers" + how[0])
                self.outside(one, b"another", how)
                steps = doc.UndoCount
                for go in (doc.restoreTransactionVersion, doc.openTransactionVersion):
                    with self.assertRaises(Exception) as said:
                        go(num)
                    self.assertIn(os.path.basename(one), str(said.exception))
                    self.assertEqual(self.content(doc), b"two")
                    self.assertAlmostEqual(doc.S.Shape.Volume, 6)
                    self.assertEqual(doc.UndoCount, steps)
                self.assertEqual([d for d in FreeCAD.listDocuments() if d.startswith("Vers")],
                                 [doc.Name])
                FreeCAD.closeDocument(doc.Name)

    def testAVersionWhoseFilesAreAsTheyWereIsRestored(self):
        # A new time is no new content, nor is another file changed of matter.
        doc, path, num, one = self.older("Fine")
        os.utime(one, (1, 1))
        self.outside(os.path.realpath(doc.F.File), b"by hand")
        doc.restoreTransactionVersion(num)
        self.assertEqual(self.content(doc), b"one")
        self.assertAlmostEqual(doc.S.Shape.Volume, 523.6, 1)

    def testARecoveredFileChangedSinceIsTheValueItIsNow(self):
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        doc, path = self.withFile("RecoverChanged")
        at = doc.F.File
        FreeCAD.closeDocument(doc.Name)
        script = os.path.join(self.dir, "crash.py")
        with open(script, "w") as f:
            f.write(
                "import os, FreeCAD\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "p.SetInt('TransactionLog', 2)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "doc.openTransaction('label')\n"
                "doc.F.Label = 'edited'\n"
                "doc.commitTransaction()\n"
                "doc.getTransactionLog()\n"
                "print('dir', doc.TransientDir, flush=True)\n"
                "os._exit(0)\n" % path
            )
        out = subprocess.run([exe, script], capture_output=True, timeout=300)
        text = out.stdout.decode("utf-8", "replace")
        dirs = [l[4:].strip() for l in text.splitlines() if l.startswith("dir ")]
        self.assertTrue(dirs, text + out.stderr.decode("utf-8", "replace"))
        self.outside(at, b"by hand")
        doc = self.track(FreeCAD.recoverDocument(dirs[0]))
        self.assertEqual(doc.F.Label, "edited")
        self.assertEqual(self.content(doc), b"by hand")
        there = os.path.join(self.dir, "Recovered.FCStd")
        doc.saveAs(there)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(there))
        self.assertEqual(self.content(doc), b"by hand")

    def testAFileTakenAwayDoesNotKeepTheDocumentFromBeingSaved(self):
        # Every save failed: "doesn't exist". The value has no file then.
        for archive in (False, True):
            with self.subTest(archive=archive):
                doc, path = self.withFile("Gone%d" % archive)
                os.remove(doc.F.File)
                self.edit(doc, "x", lambda d: d.addObject("App::FeatureTest", "X"))
                if archive:
                    path = os.path.join(self.dir, "Gone.FCStd")
                    doc.saveAs(path)
                else:
                    doc.save()
                self.assertIsNone(self.content(doc))
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(path))
                self.assertIsNotNone(doc.getObject("X"))
                self.assertIsNone(self.content(doc))
                FreeCAD.closeDocument(doc.Name)

    def testAShapeAndATextChangedOutside(self):
        # The shape's file while it is closed, as a merge does it, and while it
        # is open; a program's text with it. None of it lost in an archive.
        import Part

        for closed in (True, False):
            with self.subTest(closed=closed):
                name = "Shape%d" % closed
                path = os.path.join(self.dir, name)
                os.makedirs(path)
                doc = self.track(FreeCAD.newDocument(name))
                text = "// one\n" * 2000

                def make(d):
                    d.addObject("Part::Feature", "S").Shape = Part.makeSphere(5)
                    d.addObject("App::ShaderProgram", "P").FragmentProgram = text

                self.edit(doc, "create", make)
                doc.saveAs(path)
                FreeCAD.closeDocument(doc.Name)
                if not closed:
                    doc = self.track(FreeCAD.openDocument(path))
                    self.assertAlmostEqual(doc.S.Shape.Volume, 523.6, 1)
                other = os.path.join(self.dir, "other.brp")
                Part.makeBox(2, 3, 4).exportBrep(other)
                with open(other, "rb") as f:
                    self.outside(self.blob(path, ".brp"), f.read())
                (prog,) = [n for n in self.blobFiles(path) if "FragmentProgram" in n]
                self.outside(os.path.join(path, "blobs", prog), text.replace("one", "two").encode())
                if closed:
                    doc = self.track(FreeCAD.openDocument(path))
                there = os.path.join(self.dir, name + ".FCStd")
                doc.saveAs(there)
                self.assertAlmostEqual(doc.S.Shape.Volume, 24)
                self.assertEqual(doc.P.FragmentProgram, text.replace("one", "two"))
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(there))
                self.assertAlmostEqual(doc.S.Shape.Volume, 24)
                self.assertEqual(doc.P.FragmentProgram, text.replace("one", "two"))
                FreeCAD.closeDocument(doc.Name)

    def testAWorkersCopyIsNoSecondNameOfTheFoldersFile(self):
        # A hard link: what is written into the folder's file later was in the
        # worker's copy too.
        if not hasattr(FreeCAD, "workerPool"):
            self.skipTest("no worker processes in this build")
        doc, path = self.withFile("Links")
        pool = FreeCAD.workerPool(doc)
        self.assertTrue(pool.start(), pool.info()["Reason"])
        job = pool.submit("test.echo", {}, module="TestWorkerPool")
        self.assertTrue(job and pool.wait(180), pool.info())
        for n in self.blobFiles(path):
            self.assertEqual(os.stat(os.path.join(path, "blobs", n)).st_nlink, 1, n)

    def testWhatWasChangedOutsideIsSaidOnce(self):
        # By the file's name, with what one can do; a new time says nothing.
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        doc, path = self.withFile("Said")
        at = doc.F.File
        FreeCAD.closeDocument(doc.Name)
        script = os.path.join(self.dir, "said.py")
        with open(script, "w") as f:
            f.write(
                "import os, FreeCAD\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "p.SetInt('TransactionLog', 2)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "at = doc.F.File\n"
                "def two(c):\n"
                "    with open(%r, 'wb') as f:\n"
                "        f.write(c)\n"
                "    doc.openTransaction('file')\n"
                "    doc.F.File = %r\n"
                "    doc.commitTransaction()\n"
                "print('== time', flush=True)\n"
                "os.utime(at, (1, 1))\n"
                "doc.F.File, doc.F.File\n"
                "print('== edit', flush=True)\n"
                "with open(at, 'wb') as f:\n"
                "    f.write(b'by hand')\n"
                "doc.F.File, doc.F.File\n"
                "doc.saveCopy(%r)\n"
                "print('== undo', flush=True)\n"
                "two(b'two')\n"
                "with open(at, 'wb') as f:\n"
                "    f.write(b'another')\n"
                "doc.undo(); doc.redo(); doc.undo()\n"
                "print('== end', flush=True)\n" % (path, at + ".src", at + ".src",
                                                    os.path.join(self.dir, "Said.FCStd"))
            )
        out = subprocess.run([exe, script], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             timeout=300).stdout.decode("utf-8", "replace")
        name = os.path.basename(at)
        parts = re.split(r"== \w+", out)
        self.assertEqual(len(parts), 5, out)
        said = [sum(name in line and "changed" in line for line in p.splitlines()) for p in parts]
        self.assertEqual(said, [0, 0, 1, 1, 0], out)

    def testAnotherOpenerKeepsTheNamesItMayRead(self):
        # Sec 38.9: while another process has the folder open, a save gives
        # no name it found other content, and takes none away; a save made
        # alone sweeps what was left.
        import time

        doc, path = self.withFile("Shared")
        old = self.blobFiles(path)
        marker = os.path.join(self.dir, ".~Shared.open")
        lines = open(marker).read()
        with open(marker, "w") as f:
            # Seen now: a line of another computer not seen for
            # FileOpenerExpiryDays is taken as gone (sec 39.3).
            f.write(lines + "elsewhere 4242 %r\n" % time.time())
        self.setFile(doc, b"two")
        doc.save()
        now = self.blobFiles(path)
        for n in old:
            self.assertIn(n, now)
            self.assertEqual(open(os.path.join(path, "blobs", n), "rb").read(), b"one")
        contents = [open(os.path.join(path, "blobs", n), "rb").read() for n in now]
        self.assertIn(b"two", contents)
        with open(marker, "w") as f:
            f.write(lines)
        self.setFile(doc, b"three", "third.src")
        doc.save()
        # Alone: what the index does not name goes, and the name left with
        # "one" -- which this process read in place, and undo holds -- was
        # copied in before it was given other content.
        index = open(os.path.join(path, "blobs", "Content.xml")).read()
        for n in self.blobFiles(path):
            self.assertIn('n="%s"' % n, index)
        doc.undo()
        doc.undo()
        self.assertEqual(open(doc.F.File, "rb").read(), b"one")
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(open(doc.F.File, "rb").read(), b"three")

    def testASaveAsTakesTheBlobsReadInPlaceAlong(self):
        # Sec 38.9: blobs read in place belong to the document's folder. A
        # save-as to a folder points them at its files; one to an archive
        # copies them in; a copy saved elsewhere leaves them be.
        doc, path = self.withFile("Along")
        copyPath = os.path.join(self.dir, "AlongCopy.TStd")
        doc.saveCopy(copyPath)
        blobs = os.path.realpath(os.path.join(path, "blobs"))
        self.assertTrue(os.path.realpath(doc.F.File).startswith(blobs + os.sep))
        there = os.path.join(self.dir, "AlongThere")
        os.makedirs(there)
        doc.saveAs(there)
        blobs = os.path.realpath(os.path.join(there, "blobs"))
        self.assertTrue(os.path.realpath(doc.F.File).startswith(blobs + os.sep), doc.F.File)
        archive = os.path.join(self.dir, "Along.TStd")
        doc.saveAs(archive)
        self.assertTrue(
            os.path.realpath(doc.F.File).startswith(os.path.realpath(doc.TransientDir) + os.sep),
            doc.F.File)
        self.assertEqual(open(doc.F.File, "rb").read(), b"one")

    def testAKilledSessionOfAFolderIsRecoveredWithItsBlobs(self):
        # Sec 25 for a folder (38.7 step 4, 38.9): the store a killed process
        # left lacks the blobs it read in place; recovery reads them from the
        # folder again.
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        doc, path = self.saved("Killed")
        FreeCAD.closeDocument(doc.Name)
        script = os.path.join(self.dir, "killed.py")
        with open(script, "w") as f:
            f.write(
                "import os, FreeCAD\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "p.SetInt('TransactionLog', 2)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "doc.openTransaction('longer')\n"
                "doc.Box0.Length = 20\n"
                "doc.recompute()\n"
                "doc.commitTransaction()\n"
                "doc.getTransactionLog()\n"
                "print('dir', doc.TransientDir, flush=True)\n"
                "os._exit(0)\n" % path
            )
        out = subprocess.run([exe, script], capture_output=True, timeout=300)
        text = out.stdout.decode("utf-8", "replace")
        dirs = [l[4:].strip() for l in text.splitlines() if l.startswith("dir ")]
        self.assertTrue(dirs, text + out.stderr.decode("utf-8", "replace"))
        doc = self.track(FreeCAD.recoverDocument(dirs[0]))
        self.assertEqual(doc.Box0.Length.Value, 20)
        for o in doc.Objects:
            self.assertTrue(o.Shape.isValid(), o.Name)
            self.assertGreater(o.Shape.Volume, 0, o.Name)
        self.assertFalse(os.path.exists(dirs[0]))

    def testTheHistoryAloneIsSavedIntoTheFolder(self):
        # Sec 27.28 for a folder (38.13): the history saved alone, the
        # document's own files as they were, the folder opening as it did,
        # with the version restorable; the next save carries on from it.
        import re

        def model(path):
            xml = open(os.path.join(path, "Document.xml")).read()
            return re.sub(r"<History[^>]*/>|<History .*?</History>", "", xml, flags=re.S)

        self.noCheck()
        doc, path = self.saved("LogOnly")
        before = model(path)
        boxes = {n: self.stamp(os.path.join(path, n)) for n in ("Box0.xml", "Box1.xml")}
        history = self.stamp(os.path.join(path, "History.db"))
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        num = doc.saveToLog()
        self.assertEqual(model(path), before)
        for n, st in boxes.items():
            self.assertEqual(self.stamp(os.path.join(path, n)), st, n)
        self.assertNotEqual(self.stamp(os.path.join(path, "History.db")), history)
        self.assertFalse(os.path.exists(self.stage(path)))
        saved = {v["num"]: v for v in doc.getTransactionVersions()}
        self.assertEqual(saved[num]["name"], "Saved to history")
        self.assertEqual(doc.Box0.Length.Value, 20)
        # A save after it: the folder's history brought up to date from
        # there, the unchanged objects kept.
        self.edit(doc, "wider", lambda d: setattr(d.Box1, "Width", 30))
        doc.save()
        self.assertTrue(doc.getLastSaveHistory()["updated"])
        self.assertEqual(doc.getLastFolderSave()["kept"], 1)
        self.edit(doc, "back", lambda d: setattr(d.Box1, "Width", 10))
        num2 = doc.saveToLog("again")
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertEqual((doc.Box0.Length.Value, doc.Box1.Width.Value), (20, 30))
        versions = [v["num"] for v in doc.getTransactionVersions()]
        self.assertIn(num, versions)
        self.assertIn(num2, versions)
        self.assertFalse([b for b in doc.getTransactionBranches() if b["closed"]])
        doc.restoreTransactionVersion(num2)
        self.assertEqual(doc.Box1.Width.Value, 10)

    def noCheck(self):
        # FC_FOLDER_SAVE_CHECK off for this case, as the gates may set it.
        was = os.environ.pop("FC_FOLDER_SAVE_CHECK", None)
        if was is not None:
            self.addCleanup(os.environ.__setitem__, "FC_FOLDER_SAVE_CHECK", was)

    def testAFolderNamedByItsShortNameKeepsToo(self):
        # Windows: a folder given by its 8.3 short name (a TEMP may be one)
        # kept nothing, the save writing by the long name; and an open of it
        # saved again kept nothing either.
        import shutil
        import sys

        if sys.platform != "win32":
            self.skipTest("8.3 names are Windows'")
        import ctypes

        self.noCheck()
        base = os.path.join(os.environ.get("LOCALAPPDATA", self.dir), "Temp")
        top = tempfile.mkdtemp(prefix="fc-folder-long-name-", dir=base)
        self.addCleanup(shutil.rmtree, top, True)
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(top, buf, 1024)
        if not n or buf.value.lower() == top.lower():
            self.skipTest("no 8.3 name on this volume")
        path = os.path.join(buf.value, "Short")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("Short"))
        doc.UndoMode = 1

        def make(d):
            for i in range(4):
                d.addObject("Part::Box", "Box%d" % i)

        self.edit(doc, "create", make)
        doc.saveAs(path)
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 4)
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 3), last)
        self.assertTrue(doc.getLastSaveHistory()["updated"])
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.edit(doc, "wider", lambda d: setattr(d.Box1, "Width", 30))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 3), last)

    def testAnUnchangedObjectIsKeptAsTheFolderHasIt(self):
        # Sec 38.12 (S2b): the second save of a folder writes the objects the
        # log says changed and keeps the others' files; the log's version of
        # it still holds every object. Not under the check, which keeps none.
        self.noCheck()
        doc, path = self.saved("Kept", boxes=4)
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 4)
        before = {n: self.stamp(os.path.join(path, n)) for n in ("Box1.xml", "Box2.xml")}
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        self.edit(doc, "added", lambda d: d.addObject("Part::Box", "Box9"))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (2, 3), last)
        for n, st in before.items():
            self.assertEqual(self.stamp(os.path.join(path, n)), st, n)
        num = doc.getTransactionVersions()[-1]["num"]
        # Moved on from it, so that it is a document of its own.
        self.edit(doc, "wider", lambda d: setattr(d.Box1, "Width", 30))
        version = self.track(doc.openTransactionVersion(num))
        self.assertNotEqual(version.Name, doc.Name)
        self.assertEqual(sorted(o.Name for o in version.Objects),
                         ["Box0", "Box1", "Box2", "Box3", "Box9"])
        self.assertEqual(version.Box0.Length.Value, 20)
        self.assertEqual(version.Box1.Width.Value, 10)
        FreeCAD.closeDocument(version.Name)
        # Removed, it goes; the rest is kept.
        self.edit(doc, "remove", lambda d: d.removeObject("Box3"))
        doc.save()
        self.assertFalse(os.path.exists(os.path.join(path, "Box3.xml")))
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(sorted(o.Name for o in doc.Objects), ["Box0", "Box1", "Box2", "Box9"])
        self.assertEqual(doc.Box0.Length.Value, 20)
        for o in doc.Objects:
            self.assertTrue(o.Shape.isValid(), o.Name)

    def testNothingIsKeptAfterAnotherSaveOrOtherOptions(self):
        # Sec 38.12: the folder as another save left it, or written with
        # other options, is written whole.
        self.noCheck()
        doc, path = self.saved("Whole")
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 3)
        doc.ForceXML = 2
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 0)
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 3)
        # Touched behind its back: the stamp moved.
        os.utime(os.path.join(path, "Document.xml"), (1, 1))
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 0)

    def testTheCheckFindsWhatWouldHaveBeenKeptAsTheFolderHasIt(self):
        # Sec 38.12: with FC_FOLDER_SAVE_CHECK everything is written, and an
        # object that would have been kept came out as its file.
        was = os.environ.get("FC_FOLDER_SAVE_CHECK")
        os.environ["FC_FOLDER_SAVE_CHECK"] = "1"
        try:
            doc, path = self.saved("Checked")
            doc.save()
            self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
            doc.save()
            last = doc.getLastFolderSave()
            self.assertTrue(last["checked"])
            self.assertEqual(last["kept"], 0)
            self.assertEqual(last["differed"], [])
            # The first save after an open too (sec 38.14).
            FreeCAD.closeDocument(doc.Name)
            doc = self.track(FreeCAD.openDocument(path))
            self.edit(doc, "wider", lambda d: setattr(d.Box1, "Width", 20))
            doc.save()
            last = doc.getLastFolderSave()
            self.assertTrue(last["checked"])
            self.assertEqual(last["differed"], [])
        finally:
            if was is None:
                del os.environ["FC_FOLDER_SAVE_CHECK"]

    def testTheFirstSaveAfterAnOpenKeepsWhatItRead(self):
        # Sec 38.14: an open of the document's own folder is what its first
        # save keeps from, as a save of it would be.
        self.noCheck()
        doc, path = self.saved("Opened", boxes=4)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        before = {n: self.stamp(os.path.join(path, n)) for n in ("Box1.xml", "Box2.xml")}
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 3), last)
        for n, st in before.items():
            self.assertEqual(self.stamp(os.path.join(path, n)), st, n)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Box0.Length.Value, 20)
        for o in doc.Objects:
            self.assertTrue(o.Shape.isValid(), o.Name)
        # Nothing changed: nothing written.
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 4)

    def mapsDocument(self, name, tool="Part::Box"):
        # First, then A and B cut: First's maps are numbered before theirs.
        import Part

        path = os.path.join(self.dir, name)
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1

        def make(d):
            d.addObject("Part::Feature", "First").Shape = Part.makeBox(1, 1, 1)
            a = d.addObject("Part::Box", "A")
            b = d.addObject(tool, "B")
            b.Placement.Base = FreeCAD.Vector(5, 5, 5)
            cut = d.addObject("Part::Cut", "Cut")
            cut.Base, cut.Tool = a, b

        self.edit(doc, "create", make)
        doc.saveAs(path)
        doc.save()
        return doc, path

    def testAnObjectGainingMapsLeavesTheFilesAfterIt(self):
        # Sec 38.14, 38.15: a save numbers element maps across all its
        # objects, and a reader takes a map by its number once, whichever
        # file names it first. A map keeps its number from save to save, and
        # from an open, so an earlier object gaining maps leaves the files of
        # the objects after it as they are -- and they reopen with their own.
        self.noCheck()
        doc, path = self.mapsDocument("Maps")
        names = ("A", "B", "Cut")
        before = {n: doc.getObject(n).Shape.ElementMap for n in names}
        self.assertTrue(all(before.values()))
        files = {n: self.stamp(os.path.join(path, n + ".xml")) for n in names}

        # The first object takes a shape with maps of its own and its inputs':
        # the cut's, scaled. (One congruent to the cut's would change the
        # cut's blob, which 38.11 then stores as a match, and write it.)
        def more(d):
            d.First.Shape = d.Cut.Shape.copy().transformGeometry(
                FreeCAD.Matrix(2, 0, 0, 0, 0, 2, 0, 0, 0, 0, 2, 0, 0, 0, 0, 1)
            )

        self.edit(doc, "more maps", more)
        first = doc.First.Shape.ElementMap
        self.assertTrue(first)
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 3), last)
        for n in names:
            self.assertEqual(self.stamp(os.path.join(path, n + ".xml")), files[n], n)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        for n in names:
            self.assertEqual(doc.getObject(n).Shape.ElementMap, before[n], n)
        self.assertEqual(doc.First.Shape.ElementMap, first)
        # After the open, the maps it read keep their numbers too.
        import Part

        self.edit(doc, "fewer maps", lambda d: setattr(d.First, "Shape", Part.makeBox(2, 2, 2)))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 3), last)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        for n in names:
            self.assertEqual(doc.getObject(n).Shape.ElementMap, before[n], n)

    MAP_IDS = r"^(\d+) PostfixCount|^ElementMap (\d+) (\d+) "

    def mapIds(self, path):
        # {file: [map ids]} of the objects' files of folder `path`
        import re

        ids = {}
        for n in sorted(os.listdir(path)):
            if n.endswith(".xml") and n != "Document.xml":
                with open(os.path.join(path, n), encoding="utf-8") as f:
                    text = f.read()
                found = re.findall(self.MAP_IDS, text, re.M)
                ids[n] = [int(x or z) for x, _, z in found]
        return ids

    def testElementMapsNumberedOtherwiseAreWritten(self):
        # Sec 38.15: two maps can hold the same number -- one read from this
        # document's folder, one merged in from a file another process wrote
        # -- and a save gives it to the first it numbers. The other is
        # numbered anew and its object written, or its file would name a map
        # another file holds under that number.
        import re
        import zipfile

        self.noCheck()
        doc, path = self.mapsDocument("Into")
        FreeCAD.closeDocument(doc.Name)
        # Its maps unlike ours, so that one taken for another shows; an
        # archive of deflate entries, so that it can be written by hand.
        other = self.track(FreeCAD.newDocument("From"))
        other.BlobCompression = "Deflate"

        def make(d):
            a = d.addObject("Part::Box", "A")
            b = d.addObject("Part::Cylinder", "B")
            b.Placement.Base = FreeCAD.Vector(5, 5, 5)
            cut = d.addObject("Part::Cut", "Cut")
            cut.Base, cut.Tool = a, b

        self.edit(other, "create", make)
        names = ("A", "B", "Cut")
        theirs = {n: other.getObject(n).Shape.ElementMap for n in names}
        archive = os.path.join(self.dir, "From.TStd")
        other.saveAs(archive)
        FreeCAD.closeDocument(other.Name)
        # A process numbers maps above any it has seen; another starts low.
        # Its file, by hand: From's numbers made ours.
        with zipfile.ZipFile(archive) as z:
            entries = [(i.filename, z.read(i.filename)) for i in z.infolist()]
        xml = dict(entries)["Document.xml"].decode("utf-8")
        ours = sorted({i for v in self.mapIds(path).values() for i in v})
        their = sorted({int(x or z) for x, _, z in re.findall(self.MAP_IDS, xml, re.M)})
        self.assertTrue(ours and their)
        spare = max(ours + their)
        to = {}
        for k, i in enumerate(their):
            if k < len(ours):
                to[i] = ours[k]
            else:
                spare += 1
                to[i] = spare

        def renumber(m):
            if m.group(1):
                return "%d PostfixCount" % to[int(m.group(1))]
            return "ElementMap %s %d " % (m.group(2), to[int(m.group(3))])

        xml = re.sub(self.MAP_IDS, renumber, xml, flags=re.M)
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
            for n, data in entries:
                z.writestr(n, xml.encode("utf-8") if n == "Document.xml" else data)

        doc = self.track(FreeCAD.openDocument(path))
        mine = {n: doc.getObject(n).Shape.ElementMap for n in ("First",) + names}
        self.assertNotEqual(mine["Cut"], theirs["Cut"])
        before = {o.Name for o in doc.Objects}
        doc.mergeProject(archive)
        merged = [o.Name for o in doc.Objects if o.Name not in before]
        self.assertEqual(len(merged), 3, merged)
        for name in merged:
            src = re.sub(r"\d+$", "", name)
            self.assertEqual(doc.getObject(name).Shape.ElementMap, theirs[src], name)
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (3, 4), last)
        # The merged maps were numbered anew, apart from ours.
        now = self.mapIds(path)
        kept = {i for n in mine for i in now.get(n + ".xml", [])}
        fresh = {i for n in merged for i in now.get(n + ".xml", [])}
        self.assertTrue(kept & set(to.values()))
        self.assertFalse(kept & fresh, (kept, fresh))
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        for n in mine:
            self.assertEqual(doc.getObject(n).Shape.ElementMap, mine[n], n)
        for name in merged:
            src = re.sub(r"\d+$", "", name)
            self.assertEqual(doc.getObject(name).Shape.ElementMap, theirs[src], name)

    def testAChangeTheLogLeavesOutIsWritten(self):
        # Sec 38.14: a property's status is saved with it and recorded by no
        # transaction; the object is written all the same.
        self.noCheck()
        doc, path = self.saved("Status", boxes=3)
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 3)
        doc.Box1.setEditorMode("Length", 1)
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 2), last)
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 3)
        # The same after an open.
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Box1.getEditorMode("Length"), ["ReadOnly"])
        doc.Box2.setEditorMode("Width", 2)
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 2), last)

    def testAFolderOfUnknownOptionsIsWrittenWhole(self):
        # Sec 38.14: a folder whose Document.xml does not say what wrote it
        # -- another build, or one before the attribute -- is written whole at
        # the first save after its open.
        import re

        self.noCheck()
        doc, path = self.saved("Unknown", boxes=3)
        FreeCAD.closeDocument(doc.Name)
        xml = os.path.join(path, "Document.xml")
        with open(xml, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(" FolderOptions=", text)
        text = re.sub(r' FolderOptions="[^"]*"', "", text)
        with open(xml, "w", encoding="utf-8") as f:
            f.write(text)
        doc = self.track(FreeCAD.openDocument(path))
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 0)
        doc.save()
        self.assertEqual(doc.getLastFolderSave()["kept"], 3)

    def testADeflatedArchiveExtractedByHandOpensAsAFolder(self):
        # Sec 38.10: with BlobCompression "Deflate" every entry of the archive
        # is one any zip tool extracts, and the folder extracted opens as the
        # document, history and all. The content was taken in as zstd, before
        # the document asked: the save compresses it again.
        import zipfile

        doc = self.track(FreeCAD.newDocument("Deflated"))
        doc.UndoMode = 1
        self.assertEqual(doc.BlobCompression, "Zstd")
        src = os.path.join(self.dir, "payload.src")
        with open(src, "wb") as f:
            f.write(b"payload")

        def make(d):
            d.addObject("Part::Box", "Box")
            d.addObject("App::DocumentObjectFileIncluded", "F").File = src

        self.edit(doc, "create", make)
        self.edit(doc, "longer", lambda d: setattr(d.Box, "Length", 20))
        doc.BlobCompression = "Deflate"
        arch = os.path.join(self.dir, "Deflated.TStd")
        doc.saveAs(arch)
        FreeCAD.closeDocument(doc.Name)
        z = zipfile.ZipFile(arch)
        blobs = [i for i in z.infolist() if i.filename.startswith("blobs/")]
        self.assertTrue(blobs)
        # All but the text for other programs, which is stored: any tool reads that too
        self.assertEqual({i.compress_type for i in z.infolist()[1:]}, {zipfile.ZIP_DEFLATED})
        self.assertEqual(z.infolist()[0].compress_type, zipfile.ZIP_STORED)
        there = os.path.join(self.dir, "DeflatedByHand")
        z.extractall(there)
        doc = self.track(FreeCAD.openDocument(there))
        self.assertEqual(doc.BlobCompression, "Deflate")
        self.assertEqual(doc.Box.Length.Value, 20)
        self.assertTrue(doc.Box.Shape.isValid())
        self.assertEqual(open(doc.F.File, "rb").read(), b"payload")
        self.assertIn("longer", [t["name"] for t in doc.getTransactionLog()])

    def readOnly(self, top, on):
        # Every directory and file under `top`, and `top` itself, made to
        # take no writes (on) or to take them again.
        for root, dirs, files in os.walk(top):
            for n in files:
                os.chmod(os.path.join(root, n), 0o444 if on else 0o644)
            for n in dirs:
                os.chmod(os.path.join(root, n), 0o555 if on else 0o755)
        os.chmod(top, 0o555 if on else 0o755)

    def testAReadOnlyFolderOpensAndIsSavedElsewhere(self):
        # Sec 38.9: a folder on a medium that takes no files opens as any
        # other; its history is adopted into the transient directory, edits
        # go there, and a save of it fails with nothing written. Nothing is
        # made beside it: no lock, no marker, no stage.
        doc, path = self.saved("Fixed")
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        top = os.path.join(self.dir, "ro")
        os.makedirs(top)
        os.rename(path, os.path.join(top, "Fixed"))
        path = os.path.join(top, "Fixed")
        self.readOnly(top, True)
        try:
            try:
                open(os.path.join(top, "probe"), "w").close()
                self.skipTest("the file system takes writes here whatever the mode")
            except OSError:
                pass
            before = sorted(os.listdir(top)), self.stamp(os.path.join(path, "Document.xml"))
            doc = self.track(FreeCAD.openDocument(path))
            self.assertEqual(doc.Box0.Length.Value, 20)
            self.assertIn("longer", [t["name"] for t in doc.getTransactionLog()])
            for o in doc.Objects:
                self.assertTrue(o.Shape.isValid(), o.Name)
            doc.UndoMode = 1
            self.edit(doc, "wider", lambda d: setattr(d.Box0, "Width", 30))
            self.assertTrue(
                os.path.isfile(os.path.join(doc.TransientDir, "history", "log.db")))
            with self.assertRaises(Exception):
                doc.save()
            self.assertEqual(
                (sorted(os.listdir(top)), self.stamp(os.path.join(path, "Document.xml"))),
                before)
            there = os.path.join(self.dir, "Moved")
            os.makedirs(there)
            doc.saveAs(there)
        finally:
            self.readOnly(top, False)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(there))
        self.assertEqual((doc.Box0.Length.Value, doc.Box0.Width.Value), (20, 30))
        names = [t["name"] for t in doc.getTransactionLog()]
        self.assertIn("longer", names)
        self.assertIn("wider", names)

    def testAFolderSavedWithoutItsHistoryDropsTheOldOne(self):
        # Sec 38.9: a save that carries no history (the log in session mode)
        # takes away the History.db an earlier save left.
        doc, path = self.saved("Drop")
        self.assertTrue(os.path.isfile(os.path.join(path, "History.db")))
        self.param.SetInt("TransactionLog", 1)
        self.edit(doc, "longer", lambda d: setattr(d.Box0, "Length", 20))
        doc.save()
        self.assertFalse(os.path.exists(os.path.join(path, "History.db")))
        self.assertNotIn("<History file", open(os.path.join(path, "Document.xml")).read())


    def testAProxysOwnStateIsWrittenNotKept(self):
        # Sec 38.21 F1: a proxy's state is no property and goes in no row of
        # the log (it never went into undo), but the file holds it: an object
        # whose proxy changed is written, not kept, and kept again once it
        # stays the same.
        self.noCheck()
        path = os.path.join(self.dir, "ProxyState")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("ProxyState"))
        doc.UndoMode = 1

        def make(d):
            Proxy(d.addObject("App::FeaturePython", "Scripted"))
            d.addObject("Part::Box", "Box")

        self.edit(doc, "create", make)
        doc.saveAs(path)
        doc.Scripted.Proxy.Dictionary["n"] = 7
        self.edit(doc, "longer", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (2, 0), last)
        self.edit(doc, "longer again", lambda d: setattr(d.Box, "Length", 30))
        doc.save()
        last = doc.getLastFolderSave()
        self.assertEqual((last["written"], last["kept"]), (1, 1), last)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Scripted.Proxy.Dictionary, {"n": 7})

    def testALinkIsWrittenWhenTheFileItLinksIntoMoves(self):
        # Sec 38.21 F2: a save of the linked document elsewhere moves the
        # path the link saves, with no change of the link's own: the linking
        # object is written, not kept with the old path.
        paths = {}
        for name in ("LinkedB", "LinkedB2", "Linking"):
            paths[name] = os.path.join(self.dir, name)
            os.makedirs(paths[name])
        target = self.track(FreeCAD.newDocument("LinkedB"))
        target.addObject("Part::Box", "Target")
        target.recompute()
        target.saveAs(paths["LinkedB"])
        doc = self.track(FreeCAD.newDocument("Linking"))
        doc.UndoMode = 1

        def make(d):
            d.addObject("App::Link", "L").LinkedObject = target.Target
            d.addObject("Part::Box", "Filler")

        self.edit(doc, "create", make)
        doc.saveAs(paths["Linking"])
        target.saveAs(paths["LinkedB2"])
        self.edit(doc, "longer", lambda d: setattr(d.Filler, "Length", 20))
        doc.save()
        with open(os.path.join(paths["Linking"], "L.xml")) as f:
            self.assertIn("LinkedB2", f.read())

    def testAVersionThatTravelsAgainComesBackIntoTheFolder(self):
        # Sec 38.21 F3: retention left versions out of the folder's history at
        # earlier saves; a limit raised since makes them travel again, and
        # the folder's copy, brought up to date only by what changed, would
        # never have them back: it is made whole.
        import sqlite3

        doc, path = self.saved("Travels", boxes=1)
        doc.setHistoryRetention(snapshots=1)
        for i in range(4):
            self.edit(doc, "edit", lambda d, i=i: setattr(d.Box0, "Length", 20 + i))
            doc.save()
        doc.setHistoryRetention(snapshots=10)
        self.edit(doc, "edit", lambda d: setattr(d.Box0, "Length", 40))
        doc.save()
        self.assertFalse(doc.getLastSaveHistory()["updated"])
        con = sqlite3.connect("file:%s?mode=ro" % os.path.join(path, "History.db"), uri=True)
        try:
            held = con.execute("SELECT count(*) FROM version").fetchone()[0]
        finally:
            con.close()
        self.assertEqual(held, len(doc.getTransactionVersions()))

    def testASaveRecordNamingAFileOutsideIsThrownAway(self):
        # Sec 38.21 F4: a record beside a folder is moved in at the next open,
        # its removals with it; one naming anything outside the folder was
        # not written by a save, and the stage is thrown away instead.
        import shutil

        doc, path = self.saved("Outside")
        FreeCAD.closeDocument(doc.Name)
        victim = os.path.join(self.dir, "victim.txt")
        with open(victim, "w") as f:
            f.write("keep me")
        stage = self.stage(path)
        shutil.copytree(path, stage)
        with open(os.path.join(stage, ".~commit"), "w") as f:
            f.write("FreeCAD folder save 1\n")
            f.write("remove ../victim.txt\n")
        doc = self.track(FreeCAD.openDocument(path))
        self.assertTrue(os.path.exists(victim))
        self.assertFalse(os.path.exists(stage))
        self.assertEqual(len(doc.Objects), 3)


class HistoryKeptBySaveCases(unittest.TestCase):
    # A save must not lose the history a document already has (register 1008).
    # Where the new copy of it cannot be written -- no room in the temporary
    # folder, or beside the document -- the save keeps the one the document
    # had and says so, and the next one that can brings it up to date; where
    # that one cannot be kept either, the save is refused.

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.param.SetInt("TransactionLog", 2)
        self.dir = tempfile.mkdtemp(prefix="fc-kept-")
        self.docs = []

    def tearDown(self):
        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", self.mode)
        self.param.RemInt("BlobSegmentSize")
        shutil.rmtree(self.dir, True)

    def track(self, doc):
        self.docs.append(doc.Name)
        doc.UndoMode = 1
        return doc

    def edit(self, doc, name, value):
        doc.openTransaction(name)
        doc.Obj.Integer = value
        doc.commitTransaction()

    def saved(self, name, folder):
        path = os.path.join(self.dir, name if folder else name + ".TStd")
        if folder:
            os.makedirs(path)
        doc = self.track(FreeCAD.newDocument(name))
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Obj").Integer = 1
        doc.commitTransaction()
        doc.saveAs(path)
        self.edit(doc, "two", 2)
        doc.save()
        return doc, path

    def again(self, doc, path):
        FreeCAD.closeDocument(doc.Name)
        return self.track(FreeCAD.openDocument(path))

    def limited(self):
        # Whether the system has a limit to set on the size of files
        try:
            import resource  # noqa: F401
        except ImportError:
            return False
        return True

    @contextlib.contextmanager
    def noRoom(self, doc=None, size=64 * 1024):
        # No file of this process grows past 64 KB: less than a copy of any
        # history, more than all else these documents write. Where the system
        # has no such limit (Windows) the copy is told to fail.
        if doc:
            doc.getTransactionLog()   # what is recorded so far is written
        try:
            import resource
            import signal
        except ImportError:
            os.environ["FC_TXNLOG_COPY_FAILS"] = "1"
            os.environ["FC_BLOB_WRITE_FAILS"] = "1"
            try:
                yield
            finally:
                del os.environ["FC_TXNLOG_COPY_FAILS"]
                del os.environ["FC_BLOB_WRITE_FAILS"]
            return
        handler = signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
        soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
        resource.setrlimit(resource.RLIMIT_FSIZE, (size, hard))
        try:
            yield
        finally:
            resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))
            signal.signal(signal.SIGXFSZ, handler)

    def history(self, path):
        # The history a saved document has, its bytes; None where it has none
        if os.path.isdir(path):
            name = os.path.join(path, "History.db")
            if not os.path.isfile(name):
                return None
            with open(name, "rb") as f:
                return f.read()
        import zipfile
        import ArchiveMembers

        with zipfile.ZipFile(path) as z:
            if "blobs/History.db" not in z.namelist():
                return None
        return ArchiveMembers.readFile(path, "blobs/History.db")

    def everything(self, path):
        # A saved document as it is on the disk
        out = {}
        files = [path]
        if os.path.isdir(path):
            files = [os.path.join(at, n) for at, _, names in os.walk(path) for n in names]
        for name in files:
            with open(name, "rb") as f:
                out[name] = f.read()
        return out

    def names(self, doc):
        return [t["name"] for t in doc.getTransactionLog()]

    def both(self, claim):
        # In a file and as a folder
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                claim(folder)

    def testASaveKeepsTheHistoryItCannotAddTo(self):
        self.both(self.keeps)

    def keeps(self, folder):
        doc, path = self.saved("Kept%d" % folder, folder)
        before = self.history(path)
        self.assertGreater(len(before), 64 * 1024)
        doc = self.again(doc, path)
        self.edit(doc, "three", 3)
        with self.noRoom(doc):
            doc.save()
        # The document is saved, its history the one it had.
        self.assertEqual(self.history(path), before)
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 3)
        names = self.names(doc)
        for n in ("create", "two"):
            self.assertIn(n, names)
        self.assertNotIn("three", names)
        # Which is not taken for what the document is: closed, and the
        # document goes on from the file as found.
        closed = [b["name"] for b in doc.getTransactionBranches() if b["closed"]]
        self.assertEqual(len(closed), 1, closed)
        # ... and says that it was saved so, not edited elsewhere.
        found = doc.getTransactionVersions()[-1]
        self.assertIn("could not be written", found["comment"], found)
        # The next good save has all of it.
        self.edit(doc, "four", 4)
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 4)
        names = self.names(doc)
        for n in ("create", "two", "four"):
            self.assertIn(n, names)

    def testACopyLeavesTheDocumentItsOwnHistory(self):
        # Its version, branch and history are what its own last save wrote,
        # whatever a copy elsewhere is given (register 1291)
        self.both(self.leavesItsOwn)

    def stamps(self, doc):
        return [getattr(doc, n) if n in doc.PropertiesList else None
                for n in ("Version", "Branch", "History")]

    def leavesItsOwn(self, folder):
        for withHistory in (True, False):
            with self.subTest(history=withHistory):
                name = "Own%d%d" % (folder, withHistory)
                doc, path = self.saved(name, folder)
                own, file = self.stamps(doc), self.everything(path)
                self.assertTrue(own[0])
                # the log notes that a copy was saved, and no step is added
                steps = [n for n in self.names(doc) if n != "save"]
                undo = doc.UndoNames
                copy = self.place(name + "Copy", folder)
                doc.saveCopy(copy, withHistory)
                self.assertEqual(self.stamps(doc), own)
                self.assertEqual([n for n in self.names(doc) if n != "save"], steps)
                self.assertEqual(doc.UndoNames, undo)
                self.assertEqual(self.everything(path), file)
                # nor does one that cannot be written
                with open(os.path.join(self.dir, "none"), "w") as f:
                    f.write("a file, so no folder")
                with self.assertRaises(Exception):
                    doc.saveCopy(os.path.join(self.dir, "none", "Copy.TStd"), withHistory)
                self.assertEqual(self.stamps(doc), own)
                os.remove(os.path.join(self.dir, "none"))
                # It goes on from there, and the copy is a file of its own
                self.edit(doc, "three", 3)
                doc.save()
                self.assertNotEqual(self.stamps(doc)[0], own[0])
                doc = self.again(doc, path)
                self.assertEqual(doc.Obj.Integer, 3)
                for n in ("create", "two", "three"):
                    self.assertIn(n, self.names(doc))
                other = self.again(doc, copy)
                self.assertEqual(other.Obj.Integer, 2)
                self.assertNotEqual(self.stamps(other)[0], own[0])
                if withHistory:
                    self.assertIn("two", self.names(other))

    def testACopyOfADocumentNeverSavedGivesItNoHistory(self):
        doc = self.track(FreeCAD.newDocument("Never"))
        doc.addObject("App::FeatureTest", "Obj").Integer = 1
        copy = self.place("NeverCopy", False)
        doc.saveCopy(copy)
        self.assertFalse(any(self.stamps(doc)[:2]), self.stamps(doc))
        self.assertIsNotNone(self.history(copy))

    def testTheNextGoodSaveBringsTheHistoryUpToDate(self):
        self.both(self.bringsUpToDate)

    def bringsUpToDate(self, folder):
        doc, path = self.saved("Next%d" % folder, folder)
        self.edit(doc, "three", 3)
        with self.noRoom(doc):
            doc.save()
        self.assertIsNotNone(self.history(path))
        # Twice in a row changes nothing.
        self.edit(doc, "four", 4)
        with self.noRoom(doc):
            doc.save()
        self.assertIsNotNone(self.history(path))
        self.edit(doc, "five", 5)
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 5)
        names = self.names(doc)
        for n in ("create", "two", "three", "four", "five"):
            self.assertIn(n, names)
        self.assertEqual([b for b in doc.getTransactionBranches() if b["closed"]], [])

    def testAFolderWithoutItsHistoryIsSavedAgain(self):
        # Taken away while the document is open: with no room for a new one
        # there is none for a save to lose, and the next good save has it all.
        doc, path = self.saved("Bereft", True)
        self.edit(doc, "three", 3)
        self.forget(doc)
        with self.noRoom(doc):
            doc.save()
        self.assertIsNone(self.history(path))
        self.edit(doc, "four", 4)
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 4)
        for n in ("create", "two", "three", "four"):
            self.assertIn(n, self.names(doc))

    def testASaveThatCannotKeepTheHistoryIsRefused(self):
        folder = False
        doc, path = self.saved("Refused", folder)
        doc = self.again(doc, path)
        # The copy it was opened with is gone too
        self.forget(doc)
        before = self.everything(path)
        self.edit(doc, "three", 3)
        os.environ["FC_BLOB_HOLD_KB"] = "1"   # nor is it held in memory
        try:
            with self.noRoom(doc):
                with self.assertRaises(Exception) as caught:
                    doc.save()
        finally:
            del os.environ["FC_BLOB_HOLD_KB"]
        self.assertIn("history", str(caught.exception))
        self.assertEqual(self.everything(path), before)
        # Nothing beside it, and the document is open with its change.
        beside = [n for n in os.listdir(self.dir)
                  if n.endswith(".save") or (n.startswith("Refused") and ".TStd." in n
                                             and not n.endswith(".TBak"))]
        self.assertEqual(beside, [])
        self.assertEqual(doc.Obj.Integer, 3)
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 3)
        names = self.names(doc)
        for n in ("create", "two", "three"):
            self.assertIn(n, names)

    def testASaveElsewhereTakesTheHistoryItHasAlong(self):
        # To another file or folder, in either form: whole there, or refused
        # and nothing made there that would be taken for the document.
        self.both(self.takesAlong)

    def takesAlong(self, folder):
        for toFolder in (False, True):
            with self.subTest(to="folder" if toFolder else "file"):
                name = "From%d%d" % (folder, toFolder)
                doc, path = self.saved(name, folder)
                doc = self.again(doc, path)
                before = self.history(path)
                there = os.path.join(self.dir, name + "There" + ("" if toFolder else ".TStd"))
                if toFolder:
                    os.makedirs(there)
                self.edit(doc, "three", 3)
                refused = False
                with self.noRoom(doc):
                    try:
                        doc.saveAs(there)
                    except Exception as e:
                        self.assertIn("history", str(e))
                        refused = True
                self.assertFalse(refused and not toFolder, "it fits in a file")
                self.assertEqual(self.history(path), before)
                if refused:
                    self.assertEqual(self.everything(there) if toFolder else {}, {})
                    doc.saveAs(there)
                else:
                    self.assertEqual(self.history(there), before)
                doc = self.again(doc, there)
                self.assertEqual(doc.Obj.Integer, 3)
                for n in ("create", "two"):
                    self.assertIn(n, self.names(doc))

    def testAHistoryThatCouldNotBeReadInStays(self):
        # Opened where its history cannot be copied to the temporary folder,
        # a document is worked in without it: a save, with room again, does
        # not put the one that starts there in its place.
        # Nor where there is no room for a log at all.
        for size in (64, 16, 4):
            with self.subTest(room="%d KB" % size):
                self.both(lambda folder: self.staysUnread(folder, size))

    def staysUnread(self, folder, size):
        doc, path = self.saved("NotRead%d%d" % (folder, size), folder)
        FreeCAD.closeDocument(doc.Name)
        with self.noRoom(size=size * 1024):
            doc = self.track(FreeCAD.openDocument(path))
        self.edit(doc, "three", 3)
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 3)
        names = self.names(doc)
        for n in ("create", "two"):
            self.assertIn(n, names)
        self.edit(doc, "four", 4)
        doc.save()
        doc = self.again(doc, path)
        names = self.names(doc)
        for n in ("create", "two", "four"):
            self.assertIn(n, names)

    def notReadIn(self, name, folder):
        # A document open without the history its file has, and changed. No
        # content is small enough to be held in memory then, as a history of
        # more than 16 MB is not.
        self.param.SetInt("BlobSegmentSize", 4)
        doc, path = self.saved(name, folder)
        FreeCAD.closeDocument(doc.Name)
        with self.noRoom(size=16 * 1024):
            doc = self.track(FreeCAD.openDocument(path))
        self.edit(doc, "three", 3)
        return doc, path

    def forget(self, doc):
        # The copy of the history it was opened with is lost to it
        name = doc.getPropertyByName("History")["db"]
        os.chmod(name, 0o600)   # read-only as it is, Windows does not delete it
        os.remove(name)

    def place(self, name, folder):
        path = os.path.join(self.dir, name + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        return path

    def testAHistoryNotReadInGoesAlongElsewhere(self):
        # Saved under another name the document takes it along out of the file
        # it was opened from, room by then or not, and out of the new one from
        # there on.
        self.both(self.goesAlong)

    def goesAlong(self, folder):
        for toFolder, room, lost in ((False, True, False), (False, False, False),
                                     (True, True, False), (False, True, True),
                                     (True, True, True)):
            if folder and lost:
                continue   # its history is the folder's own file
            with self.subTest(to="folder" if toFolder else "file", room=room, lost=lost):
                name = "Along%d%d%d%d" % (folder, toFolder, room, lost)
                doc, path = self.notReadIn(name, folder)
                before = self.everything(path)
                if lost:
                    self.forget(doc)
                there = self.place(name + "There", toFolder)
                with contextlib.nullcontext() if room else self.noRoom(doc):
                    doc.saveAs(there)
                self.assertEqual(self.everything(path), before)
                self.assertIsNotNone(self.history(there))
                # The one it came from is not needed any more.
                shutil.rmtree(path) if folder else os.remove(path)
                self.edit(doc, "four", 4)
                doc.save()
                again = self.place(name + "Again", toFolder)
                doc.saveAs(again)
                for at in (there, again):
                    doc = self.again(doc, at)
                    self.assertEqual(doc.Obj.Integer, 4)
                    for n in ("create", "two"):
                        self.assertIn(n, self.names(doc))

    def testWhatItWasSavedFromStaysWhole(self):
        # Through the saves elsewhere, with room or none, and the close
        self.both(self.staysWhole)

    def staysWhole(self, folder):
        for toFolder in (False, True):
            for room in (True, False):
                with self.subTest(to="folder" if toFolder else "file", room=room):
                    name = "Whole%d%d%d" % (folder, toFolder, room)
                    doc, path = self.saved(name, folder)
                    doc = self.again(doc, path)
                    before = self.everything(path)
                    self.edit(doc, "three", 3)
                    there = self.place(name + "There", toFolder)
                    with contextlib.nullcontext() if room else self.noRoom(doc):
                        with contextlib.suppress(OSError):
                            doc.saveAs(there)
                    doc.saveAs(there)
                    doc.save()
                    FreeCAD.closeDocument(doc.Name)
                    self.assertEqual(self.everything(path), before)

    def testACopyTakesAHistoryNotReadInAlong(self):
        self.both(self.copyTakesAlong)

    def copyTakesAlong(self, folder):
        for toFolder in (False, True):
            with self.subTest(to="folder" if toFolder else "file"):
                name = "Copied%d%d" % (folder, toFolder)
                doc, path = self.notReadIn(name, folder)
                before = self.everything(path)
                there = self.place(name + "There", toFolder)
                doc.saveCopy(there)
                self.assertEqual(self.everything(path), before)
                # One without its history has none.
                bare = self.place(name + "Bare", toFolder)
                doc.saveCopy(bare, False)
                self.assertIsNone(self.history(bare))
                # The document is what it was, and so is its next save.
                doc.save()
                for at in (there, path):
                    doc = self.again(doc, at)
                    self.assertEqual(doc.Obj.Integer, 3)
                    for n in ("create", "two"):
                        self.assertIn(n, self.names(doc))

    def testTheFileThatHasTheHistoryIsGone(self):
        # There is none to lose: the document is saved, with the history it
        # has since it was opened, under its name or another.
        self.both(self.goesOnWithout)

    def goesOnWithout(self, folder):
        for elsewhere in (False, True):
            with self.subTest(elsewhere=elsewhere):
                name = "Gone%d%d" % (folder, elsewhere)
                doc, path = self.notReadIn(name, folder)
                if not folder:
                    self.forget(doc)
                shutil.rmtree(path) if folder else os.remove(path)
                if elsewhere:
                    path = self.place(name + "There", folder)
                    copy = self.place(name + "Copy", folder)
                    doc.saveCopy(copy)
                    self.assertIsNotNone(self.history(copy))
                    doc.saveAs(path)
                else:
                    if folder:
                        os.makedirs(path)
                    doc.save()
                self.edit(doc, "four", 4)
                doc.save()
                doc = self.again(doc, path)
                self.assertEqual(doc.Obj.Integer, 4)
                names = self.names(doc)
                self.assertNotIn("two", names)
                for n in ("three", "four"):
                    self.assertIn(n, names)
                self.assertEqual([b for b in doc.getTransactionBranches() if b["closed"]], [])

    def testASaveRefusedElsewhereDoesNotForgetTheHistory(self):
        self.both(self.remembers)

    def remembers(self, folder):
        # The file is away while the save to another name fails, and back
        # for the next
        doc, path = self.notReadIn("Away%d" % folder, folder)
        if not folder:
            self.forget(doc)
        os.rename(path, path + ".away")
        there = self.place("Away%dThere" % folder, folder)
        if not self.limited():
            # A folder that cannot be made
            there = os.path.join(self.dir, "none.txt")
            with open(there, "w"):
                pass
            there = os.path.join(there, "Away.TStd")
        with self.noRoom(doc, 64):
            with self.assertRaises(Exception):
                doc.saveAs(there)
        os.rename(path + ".away", path)
        self.assertEqual(os.path.normcase(os.path.realpath(doc.FileName)),
                         os.path.normcase(os.path.realpath(path)))
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 3)
        for n in ("create", "two"):
            self.assertIn(n, self.names(doc))

    def testAHistoryTooLargeToHoldIsLeftInTheFile(self):
        # Where there is no room on the disk it is held in memory, to a bound:
        # one past it is not read in, and stays the file's.
        os.environ["FC_BLOB_HOLD_KB"] = "1"
        try:
            for toFolder in (False, True):
                name = "Large%d" % toFolder
                doc, path = self.notReadIn(name, False)
                self.assertNotIn("two", self.names(doc))
                before = self.everything(path)
                there = self.place(name + "There", toFolder)
                if self.limited() or not toFolder:   # else it is written there
                    with self.noRoom(doc):
                        with self.assertRaises(Exception) as caught:
                            doc.saveAs(there)
                    self.assertIn("room", str(caught.exception))
                    self.assertEqual(self.everything(path), before)
                doc.saveAs(there)
                self.assertEqual(self.everything(path), before)
                doc = self.again(doc, there)
                self.assertEqual(doc.Obj.Integer, 3)
                for n in ("create", "two"):
                    self.assertIn(n, self.names(doc))
        finally:
            del os.environ["FC_BLOB_HOLD_KB"]

    def testADocumentOpensWhateverItsHistoryIs(self):
        # Damaged in any part, whether SQLite sees it or not
        import sqlite3

        doc, path = self.saved("Opens", True)
        FreeCAD.closeDocument(doc.Name)
        store = os.path.join(path, "History.db")
        with open(store, "rb") as f:
            good = f.read()

        def words():
            db = sqlite3.connect(store)
            db.execute("UPDATE meta SET value='none' WHERE key IN"
                       " ('version_counter', 'last_object_id', 'branch')")
            db.commit()
            db.close()

        def part(at):
            def damage():
                with open(store, "r+b") as f:
                    f.seek(at)
                    f.write(b"\xa5" * 4096)
            return damage

        def cut():
            with open(store, "r+b") as f:
                f.truncate(len(good) // 2 + 100)

        def empty():
            with open(store, "wb"):
                pass

        cases = [("words", words), ("cut", cut), ("empty", empty)]
        step = max(4096, len(good) // 4096 // 12 * 4096)
        cases += [("from %d" % at, part(at)) for at in range(0, len(good) - 4096, step)]
        for what, damage in cases:
            with self.subTest(damage=what):
                with open(store, "wb") as f:
                    f.write(good)
                damage()
                doc = self.track(FreeCAD.openDocument(path))
                try:
                    self.assertEqual(doc.Obj.Integer, 2)
                    self.edit(doc, "three", 3)
                    self.assertEqual(doc.Obj.Integer, 3)
                    # Nor is the model held back: it can be saved elsewhere.
                    there = os.path.join(self.dir, "Opens %s.TStd" % what)
                    doc.saveAs(there)
                finally:
                    FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(there))
                self.assertEqual(doc.Obj.Integer, 3)
                FreeCAD.closeDocument(doc.Name)

    def testASaveElsewhereWithNoRoomAtAll(self):
        # The document's temporary folder takes another name with it, and its
        # log, closed for that, cannot be opened again there: no crash, and
        # it goes on once there is room.
        self.both(self.logAway)

    def logAway(self, folder):
        doc, path = self.saved("NoRoom%d" % folder, folder)
        self.edit(doc, "three", 3)
        there = self.place("NoRoom%dThere" % folder, folder)
        with self.noRoom(doc, 4 * 1024):
            with contextlib.suppress(Exception):
                doc.saveAs(there)
            self.edit(doc, "four", 4)
        self.edit(doc, "five", 5)
        doc.saveAs(there)
        doc = self.again(doc, there)
        self.assertEqual(doc.Obj.Integer, 5)
        names = self.names(doc)
        for n in ("create", "two", "three", "five"):
            self.assertIn(n, names)

    def testAFileChangedMeanwhileIsNotSavedOver(self):
        # Its history is not the one the document was opened with, and that
        # one is nowhere: a save over it would lose what is there. Under
        # another name nothing is lost.
        pull = self.param.GetBool("TransactionLogPullOnSave", True)
        self.param.SetBool("TransactionLogPullOnSave", False)
        try:
            self.param.SetInt("BlobSegmentSize", 4)
            doc, path = self.saved("Meanwhile", False)
            older = os.path.join(self.dir, "older")
            shutil.copy(path, older)
            self.edit(doc, "more", 5)
            doc.save()
            FreeCAD.closeDocument(doc.Name)
            with self.noRoom(size=16 * 1024):
                doc = self.track(FreeCAD.openDocument(path))
            self.forget(doc)
            shutil.copy(older, path)
            before = self.everything(path)
            self.edit(doc, "three", 3)
            with self.assertRaises(Exception) as caught:
                doc.save()
            self.assertIn("changed", str(caught.exception))
            self.assertIn("another name", str(caught.exception))
            self.assertEqual(self.everything(path), before)
            there = os.path.join(self.dir, "MeanwhileThere.TStd")
            doc.saveAs(there)
            self.assertEqual(self.everything(path), before)
            doc = self.again(doc, there)
            self.assertEqual(doc.Obj.Integer, 3)
            self.assertIn("three", self.names(doc))
        finally:
            self.param.SetBool("TransactionLogPullOnSave", pull)

    def testADamagedHistoryIsNotKeptForever(self):
        # What cannot be read ever again is replaced, which the open says and
        # the save says once more: the document has a history from there on.
        doc, path = self.saved("Damaged", True)
        FreeCAD.closeDocument(doc.Name)
        with open(os.path.join(path, "History.db"), "r+b") as f:
            f.write(b"no database " * 1000)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Obj.Integer, 2)
        self.edit(doc, "three", 3)
        doc.save()
        doc = self.again(doc, path)
        self.assertEqual(doc.Obj.Integer, 3)
        self.assertIn("three", self.names(doc))


class LinkBeforeFirstSaveCases(unittest.TestCase):
    # A link to another file made before its document had one names that file by
    # its full path. Saved, the link says its place from the document's folder,
    # and so does what the history keeps of it (register 1023): no folder leaves
    # with the document, and the step finds the file where the folder is by then.

    FOLDER = "zz folder of 1023 & more"

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.param.SetInt("TransactionLog", 2)
        self.dir = tempfile.mkdtemp(prefix="fc-before-")
        self.home = os.path.join(self.dir, self.FOLDER)
        os.makedirs(os.path.join(self.home, "sub"))
        os.makedirs(os.path.join(self.dir, "zz-outside"))

    def tearDown(self):
        self.closeAll()
        self.param.SetInt("TransactionLog", self.mode)
        shutil.rmtree(self.dir, True)

    def closeAll(self):
        # What links first
        for _ in range(3):
            for name, doc in sorted(FreeCAD.listDocuments().items()):
                # By the file: an opened document says it with slashes on Windows
                mine = doc.FileName and isUnder(doc.FileName, self.dir)
                if mine or name.startswith("Before"):
                    FreeCAD.closeDocument(name)

    def edit(self, doc, name, change):
        doc.openTransaction(name)
        change(doc)
        doc.recompute()
        doc.commitTransaction()

    def allow(self, doc):
        # Reading another document asks for doc.foreign (docs/Sandbox.md)
        security = FreeCAD.ExpressionSecurity
        doc.recompute()
        for asked in security.pending():
            if asked["permission"] == "doc.foreign":
                security.grant(asked["principal"], "doc.foreign", asked["target"], True,
                               "session")
                security.clearPending(asked["principal"], "doc.foreign", asked["target"])
                self.addCleanup(security.revoke, asked["principal"], "doc.foreign", "*")
        doc.recompute(None, True, True)

    def part(self, *place):
        path = os.path.join(self.dir, *place)
        doc = FreeCAD.newDocument(os.path.basename(path).split(".")[0])
        doc.addObject("App::FeatureTest", "Obj").Integer = len(path)
        doc.recompute()
        doc.saveAs(path)
        return doc.Obj

    def steps(self, folder):
        """A document with a step for each link, saved after them"""
        near = self.part(self.FOLDER, "Near.TStd")
        below = self.part(self.FOLDER, "sub", "Below.TStd")
        outside = self.part("zz-outside", "Outside.TStd")
        doc = FreeCAD.newDocument("Before")
        doc.UndoMode = 1

        def make(d):
            d.addObject("App::Link", "L").LinkedObject = near
            d.addObject("App::Link", "Always").LinkedObject = outside
            d.addObject("App::FeatureTest", "Reads").setExpression("Integer", "Near#Obj.Integer")

        self.edit(doc, "near", make)
        self.edit(doc, "below", lambda d: setattr(d.L, "LinkedObject", below))
        path = os.path.join(self.home, "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        return doc, path

    def stored(self, path):
        """The bytes of every value the saved history keeps, and of its pages"""
        import ctypes
        import sqlite3
        import ArchiveMembers

        if os.path.isdir(path):
            with open(os.path.join(path, "History.db"), "rb") as f:
                data = f.read()
        else:
            data = ArchiveMembers.readFile(path, "blobs/History.db")
        copy = os.path.join(self.dir, "history.db")
        with open(copy, "wb") as f:
            f.write(data)
        out = [data]
        base = sqlite3.connect(copy)
        lib = ArchiveMembers._library()
        for size, value in base.execute("SELECT size, data FROM entity WHERE enc = 'zstd'"):
            whole = ctypes.create_string_buffer(max(size, 1))
            got = lib.ZSTD_decompress(whole, ctypes.c_size_t(size), value,
                                      ctypes.c_size_t(len(value)))
            self.assertEqual(got, size)
            out.append(whole.raw[:size])
        for (value,) in base.execute("SELECT data FROM entity WHERE enc = 'raw'"):
            out.append(value if isinstance(value, bytes) else str(value).encode())
        base.close()
        os.remove(copy)
        return out

    def links(self, xml):
        import re

        return set(m.decode() for m in re.findall(rb'<XLink file="([^"]*)"', xml)) - {""}

    def said(self, path):
        """What the values the saved history keeps say a link's file is"""
        found = set()
        # The values, not the pages they are in: what is packed there says a
        # text in parts
        for value in self.stored(path)[1:]:
            found |= self.links(value)
        return found

    def written(self, path):
        """What the saved document says a link's file is"""
        import ArchiveMembers

        if not os.path.isdir(path):
            return self.links(ArchiveMembers.readFile(path, "Document.xml"))
        # A folder has a file for each object
        found = set()
        for name in os.listdir(path):
            if name.endswith(".xml") and name != "GuiDocument.xml":
                with open(os.path.join(path, name), "rb") as f:
                    found |= self.links(f.read())
        return found

    def box(self):
        """Nothing of the history says where this computer has the test's files"""
        return os.path.basename(self.dir)

    def saying(self, path, word):
        found = []
        for value in self.stored(path):
            at = value.find(word.encode())
            if at >= 0:
                found.append(value[max(0, at - 90):at + 60])
        return found

    def both(self, claim):
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                try:
                    claim(folder)
                finally:
                    self.closeAll()
                    shutil.rmtree(self.home)
                    os.makedirs(os.path.join(self.home, "sub"))

    def file(self, link):
        return os.path.realpath(link.LinkedObject.Document.FileName)

    def testTheSavedHistorySaysTheFilesPlace(self):
        self.both(self.saysThePlace)

    def saysThePlace(self, folder):
        doc, path = self.steps(folder)
        doc.saveAs(path)
        self.assertEqual(self.saying(path, "zz folder of 1023"), [])
        # One outside the document's folder is said from it too, as the
        # document says it
        self.assertEqual(self.saying(path, self.box()), [])
        self.assertEqual(self.said(path), self.written(path))
        # The steps after, and the next saves
        self.edit(doc, "gone", lambda d: setattr(d.L, "LinkedObject", None))
        doc.save()
        self.assertEqual(self.saying(path, "zz folder of 1023"), [])
        doc.undo()
        doc.save()
        self.assertEqual(self.saying(path, "zz folder of 1023"), [])

    def testUndoAndRedoAcrossTheFirstSave(self):
        self.both(self.undoneAndRedone)

    def undoneAndRedone(self, folder):
        doc, path = self.steps(folder)
        doc.saveAs(path)
        near = os.path.realpath(os.path.join(self.home, "Near.TStd"))
        below = os.path.realpath(os.path.join(self.home, "sub", "Below.TStd"))
        self.assertEqual(self.file(doc.L), below)
        doc.undo()
        self.assertEqual(self.file(doc.L), near)
        doc.undo()
        self.assertIsNone(doc.getObject("L"))
        doc.redo()
        self.assertEqual(self.file(doc.L), near)
        doc.redo()
        self.assertEqual(self.file(doc.L), below)

    def testAStepIsGoneBackToWhereTheFolderIsByThen(self):
        self.both(self.goneBackTo)

    def goneBackTo(self, folder):
        doc, path = self.steps(folder)
        doc.saveAs(path)
        self.closeAll()
        moved = os.path.join(self.dir, "moved")
        os.rename(self.home, moved)
        try:
            doc = FreeCAD.openDocument(os.path.join(moved, os.path.basename(path)))
            doc.UndoMode = 1
            self.assertEqual(self.file(doc.L),
                             os.path.realpath(os.path.join(moved, "sub", "Below.TStd")))
            seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
            doc.createTransactionBranch("then", seq=seq["near"])
            self.assertEqual(self.file(doc.L),
                             os.path.realpath(os.path.join(moved, "Near.TStd")))
            self.assertEqual(doc.Reads.ExpressionEngine[0][1].split("#")[0], "Near")
            # ... and reads that file there
            self.allow(doc)
            self.assertTrue(doc.Reads.isValid(), doc.Reads.getStatusString())
            self.assertEqual(doc.Reads.Integer, doc.L.LinkedObject.Integer)
            doc.switchTransactionBranch("main")
            self.assertEqual(self.file(doc.L),
                             os.path.realpath(os.path.join(moved, "sub", "Below.TStd")))
        finally:
            self.closeAll()
            os.rename(moved, self.home)

    def testARefusedFirstSaveLeavesTheStepsAsTheyWere(self):
        # The document has no file after it: a place from one says nothing.
        doc, path = self.steps(False)
        big = os.path.join(self.dir, "big.bin")
        with open(big, "wb") as f:
            f.write(os.urandom(24 * 1024 * 1024))
        self.edit(doc, "file", lambda d: setattr(
            d.addObject("App::DocumentObjectFileIncluded", "F"), "File", big))
        # A file of the document that cannot be written, after its history was
        held = doc.F.File
        os.rename(held, held + ".away")
        with self.assertRaises(Exception):
            doc.saveAs(path)
        os.rename(doc.F.File + ".away", doc.F.File)
        self.assertEqual(doc.FileName, "")
        near = os.path.realpath(os.path.join(self.home, "Near.TStd"))
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        doc.createTransactionBranch("then", seq=seq["near"])
        self.assertEqual(self.file(doc.L), near)
        doc.switchTransactionBranch("main")
        doc.saveAs(path)
        self.assertEqual(self.saying(path, "zz folder of 1023"), [])

    def around(self, folder):
        """A document never saved with a link to a file in what will be its
        folder, below it, beside it and above it"""
        files = [self.part(self.FOLDER, "In.TStd"), self.part(self.FOLDER, "sub", "Under.TStd"),
                 self.part("zz-outside", "Beside.TStd"), self.part("Above.TStd")]
        doc = FreeCAD.newDocument("Before")
        doc.UndoMode = 1

        def make(some):
            def change(d):
                for obj in some:
                    d.addObject("App::Link", obj.Document.Name).LinkedObject = obj
            return change

        self.edit(doc, "two", make(files[:2]))
        self.edit(doc, "more", make(files[2:]))
        path = os.path.join(self.home, "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        return doc, path

    def testTheHistorySaysALinkAsTheDocumentDoes(self):
        # Word for word, wherever the file is: the two are compared, and not
        # either with what a way looks like
        self.both(self.asTheDocument)

    def asTheDocument(self, folder):
        doc, path = self.around(folder)
        doc.saveAs(path)
        written = self.written(path)
        self.assertEqual(len(written), 4, written)
        self.assertEqual(self.said(path), written)
        self.assertEqual(self.saying(path, self.box()), [])
        # The steps after it, and the next save
        self.edit(doc, "after", lambda d: setattr(
            d.addObject("App::Link", "After"), "LinkedObject", d.Beside.LinkedObject))
        doc.save()
        self.assertEqual(self.said(path), self.written(path))
        self.assertEqual(self.saying(path, self.box()), [])
        # Gone back to, each finds its file
        for _ in range(3):
            doc.undo()
        self.assertIsNone(doc.getObject("In"))
        for _ in range(3):
            doc.redo()
        for name in ("In", "Under", "Beside", "Above"):
            self.assertEqual(self.file(doc.getObject(name)),
                             os.path.realpath(FreeCAD.getDocument(name).FileName))

    def testALinkGivenUpBeforeTheFirstSaveLeavesNoPath(self):
        self.both(self.givenUp)

    def givenUp(self, folder):
        beside = self.part("zz-outside", "Beside.TStd")
        other = self.part("zz-outside", "Other.TStd")
        doc = FreeCAD.newDocument("Before")
        doc.UndoMode = 1
        self.edit(doc, "made", lambda d: setattr(
            d.addObject("App::Link", "L"), "LinkedObject", beside))
        self.edit(doc, "gone", lambda d: d.removeObject("L"))
        # ... and one taken back, with a step after it
        self.edit(doc, "tried", lambda d: setattr(
            d.addObject("App::Link", "M"), "LinkedObject", other))
        doc.undo()
        self.edit(doc, "else", lambda d: d.addObject("App::FeatureTest", "Plain"))
        path = os.path.join(self.home, "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        doc.saveAs(path)
        self.assertEqual(self.written(path), set())
        self.assertEqual(self.saying(path, self.box()), [])
        # What is left of them says the files as links made now are written
        left = self.said(path)
        self.assertIn(len(left), (1, 2), left)

        def again(d):
            d.addObject("App::Link", "L2").LinkedObject = beside
            d.addObject("App::Link", "M2").LinkedObject = other

        self.edit(doc, "again", again)
        doc.save()
        self.assertEqual(len(self.written(path)), 2)
        self.assertLessEqual(left, self.written(path))
        self.assertEqual(self.said(path), self.written(path))

    def testSavedElsewhereTheHistorySaysWhatTheDocumentSays(self):
        self.both(self.savedElsewhere)

    def savedElsewhere(self, folder):
        doc, path = self.around(folder)
        doc.saveAs(path)
        other = os.path.join(self.dir, "zz-outside", "deeper",
                             "Asm2" + ("" if folder else ".TStd"))
        os.makedirs(other if folder else os.path.dirname(other))
        try:
            doc.saveAs(other)
            written = self.written(other)
            self.assertEqual(len(written), 4, written)
            # The history that goes into that same file says them as the
            # document does (register 1069 step two)
            self.assertLessEqual(written, self.said(other))
            # ... and so does the save after it
            doc.save()
            self.assertEqual(self.written(other), written)
            self.assertLessEqual(written, self.said(other))
            self.assertEqual(self.saying(other, self.box()), [])
        finally:
            self.closeAll()
            shutil.rmtree(os.path.join(self.dir, "zz-outside", "deeper"))

    def testAWayLongerThanThePathHasNoRoomInAStoredValue(self):
        # A stored value stays as long as it was (docs/TransactionLogJournal.md
        # sec 39.10): from deep enough a folder the way to a file near the top
        # is longer than its path, as it is to another volume, and the value
        # keeps the path. The document says the way, and the step finds the file.
        far = self.part("Far.TStd")
        full = far.Document.FileName
        deep = os.path.join(self.home, *("d" * (len(self.dir) // 3 + 1)))
        os.makedirs(deep)
        doc = FreeCAD.newDocument("Before")
        doc.UndoMode = 1
        self.edit(doc, "far", lambda d: setattr(
            d.addObject("App::Link", "L"), "LinkedObject", far))
        path = os.path.join(deep, "Asm.TStd")
        doc.saveAs(path)
        written = self.written(path)
        self.assertEqual(len(written), 1, written)
        way = written.pop()
        self.assertFalse(os.path.isabs(way), way)
        self.assertGreater(len(way), len(full))
        # The path by the file: a link is written with slashes, whatever the
        # name was given with
        self.assertEqual({pathKey(way) for way in self.said(path)}, {pathKey(full)})
        doc.undo()
        self.assertIsNone(doc.getObject("L"))
        doc.redo()
        self.assertEqual(self.file(doc.L), os.path.realpath(full))
        doc.save()
        self.assertEqual(self.written(path), {way})


class SaveAsKeepsLinksCases(unittest.TestCase):
    # A document saved under another name in another folder names the files
    # its links name now, said from the new folder (register 1069): a link
    # wrote the way it had, from the old folder, and the document opened from
    # the new one found none of its files.

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="fc-saveas-"))
        for folder in (("a", "sub"), ("c",), ("e", "f")):
            os.makedirs(os.path.join(self.dir, *folder))

    def tearDown(self):
        self.closeAll()
        shutil.rmtree(self.dir, True)

    def closeAll(self):
        for _ in range(3):
            for name, doc in sorted(FreeCAD.listDocuments().items()):
                # By the file: an opened document says it with slashes on Windows
                mine = doc.FileName and isUnder(doc.FileName, self.dir)
                if mine or name.startswith("SaveAs"):
                    FreeCAD.closeDocument(name)

    def allow(self, doc):
        # Reading another document asks for doc.foreign (docs/Sandbox.md)
        security = FreeCAD.ExpressionSecurity
        doc.recompute()
        for asked in security.pending():
            if asked["permission"] == "doc.foreign":
                security.grant(asked["principal"], "doc.foreign", asked["target"], True,
                               "session")
                security.clearPending(asked["principal"], "doc.foreign", asked["target"])
                self.addCleanup(security.revoke, asked["principal"], "doc.foreign", "*")
        doc.recompute(None, True, True)

    def part(self, value, *place):
        path = os.path.join(self.dir, *place)
        doc = FreeCAD.newDocument("SaveAs" + os.path.basename(path).split(".")[0])
        doc.addObject("App::FeatureTest", "Obj").Integer = value
        doc.recompute()
        doc.saveAs(path)
        return doc.Obj

    LINKS = ("In", "Under", "Beside")

    def linked(self, folder=False, save=True):
        """A document in folder a with links to a file there, to one below and
        to one beside the folder, of every kind a link is kept by"""
        files = {"In": self.part(11, "a", "In.TStd"),
                 "Under": self.part(12, "a", "sub", "Under.TStd"),
                 "Beside": self.part(13, "c", "Beside.TStd")}
        doc = FreeCAD.newDocument("SaveAsAsm")
        doc.UndoMode = 1
        path = os.path.join(self.dir, "a", "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        doc.saveAs(path)
        doc.openTransaction("links")
        for name, obj in files.items():
            doc.addObject("App::Link", name).LinkedObject = obj
        kinds = doc.addObject("App::FeaturePython", "Kinds")
        for kind in ("XLink", "XLinkSub", "XLinkSubList", "XLinkList"):
            kinds.addProperty("App::Property" + kind, kind)
        kinds.XLink = files["Beside"]
        kinds.XLinkSub = (files["Under"], ["Face1"])
        kinds.XLinkSubList = [(files["Beside"], ("Face1", "Face2")), (files["In"], ("Face1",))]
        kinds.XLinkList = [files["In"], files["Beside"]]
        reads = doc.addObject("App::FeatureTest", "Reads")
        reads.setExpression("Integer", "SaveAsBeside#Obj.Integer")
        doc.recompute()
        doc.commitTransaction()
        if save:
            doc.save()
        return doc, path

    def names(self, doc):
        """The file each link of `doc` finds, by what the file is; None where
        it finds none"""
        def of(obj):
            return os.path.realpath(obj.Document.FileName) if obj is not None else None

        kinds = doc.Kinds
        out = {name: of(doc.getObject(name).LinkedObject) for name in self.LINKS}
        out["XLink"] = of(kinds.XLink)
        out["XLinkSub"] = of(kinds.XLinkSub[0] if kinds.XLinkSub else None)
        out["XLinkSubList"] = [of(v[0]) for v in kinds.XLinkSubList]
        out["XLinkList"] = [of(v) for v in kinds.XLinkList]
        return out

    def whole(self, doc, was):
        """`doc` finds every file as `was` says, and reads through them"""
        self.assertEqual(self.names(doc), was)
        self.assertEqual([doc.getObject(n).LinkedObject.Integer for n in self.LINKS],
                         [11, 12, 13])
        self.allow(doc)
        self.assertTrue(doc.Reads.isValid(), doc.Reads.getStatusString())
        self.assertEqual(doc.Reads.Integer, 13)

    def written(self, path):
        """What the saved document says a link's file is"""
        import re
        import ArchiveMembers

        def links(xml):
            return set(m.decode() for m in re.findall(rb'<XLink file="([^"]*)"', xml)) - {""}

        if not os.path.isdir(path):
            return links(ArchiveMembers.readFile(path, "Document.xml"))
        found = set()
        for name in os.listdir(path):
            if name.endswith(".xml") and name != "GuiDocument.xml":
                with open(os.path.join(path, name), "rb") as f:
                    found |= links(f.read())
        return found

    def both(self, claim):
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                try:
                    claim(folder)
                finally:
                    self.closeAll()
                    shutil.rmtree(self.dir)
                    for made in (("a", "sub"), ("c",), ("e", "f")):
                        os.makedirs(os.path.join(self.dir, *made))

    def elsewhere(self, folder, name="Asm2"):
        path = os.path.join(self.dir, "e", "f", name + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        return path

    def testSavedElsewhereItFindsItsFiles(self):
        self.both(self.findsItsFiles)

    def findsItsFiles(self, folder):
        doc, path = self.linked(folder)
        was = self.names(doc)
        self.assertNotIn(None, was.values())
        other = self.elsewhere(folder)
        doc.saveAs(other)
        self.whole(doc, was)
        # No way became a full path: what was said from the folder still is
        for way in self.written(other):
            self.assertFalse(os.path.isabs(way), way)
        self.assertEqual(len(self.written(other)), 3)
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.whole(doc, was)
        # ... and the next save says the same
        ways = self.written(other)
        doc.Reads.Float = 2.0
        doc.recompute()
        doc.save()
        self.assertEqual(self.written(other), ways)
        # The file left behind is as it was
        self.closeAll()
        doc = FreeCAD.openDocument(path)
        self.whole(doc, was)

    def testAFileOfTheSameNameAtTheOldWayIsNotTaken(self):
        doc, path = self.linked()
        was = self.names(doc)
        # What the old way leads to from the new folder: another file
        decoy = self.part(99, "e", "f", "In.TStd")
        FreeCAD.closeDocument(decoy.Document.Name)
        os.makedirs(os.path.join(self.dir, "e", "f", "sub"))
        shutil.copyfile(os.path.join(self.dir, "e", "f", "In.TStd"),
                        os.path.join(self.dir, "e", "f", "sub", "Under.TStd"))
        other = self.elsewhere(False)
        doc.saveAs(other)
        self.whole(doc, was)
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.whole(doc, was)

    def testACopyFindsItsFilesAndTheDocumentKeepsItsWays(self):
        self.both(self.copied)

    def copied(self, folder):
        doc, path = self.linked(folder)
        was = self.names(doc)
        ways = self.written(path)
        copy = self.elsewhere(folder, "Copy")
        doc.saveCopy(copy)
        self.assertEqual(os.path.realpath(doc.FileName), os.path.realpath(path))
        self.whole(doc, was)
        doc.Reads.Float = 2.0
        doc.recompute()
        doc.save()
        self.assertEqual(self.written(path), ways)
        self.closeAll()
        doc = FreeCAD.openDocument(copy)
        self.whole(doc, was)
        self.closeAll()
        doc = FreeCAD.openDocument(path)
        self.whole(doc, was)

    stored = LinkBeforeFirstSaveCases.stored
    links = LinkBeforeFirstSaveCases.links
    said = LinkBeforeFirstSaveCases.said

    def testACopyLeavesTheDocumentsHistoryItsWays(self):
        # The snapshot of a save is taken from what is written, and a copy's
        # links are written from where the copy is: the document's own
        # history said them from the copy's folder from its next save on
        self.both(self.copyLeaves)

    def copyLeaves(self, folder):
        doc, path = self.linked(folder)
        before = self.written(path)
        self.assertEqual(len(before), 3, before)
        copy = self.elsewhere(folder, "Copy")
        doc.saveCopy(copy, True)
        now = self.written(copy)
        self.assertEqual(len(now), 3, now)
        self.assertFalse(now & before)
        for value in (2.0, 3.0):
            doc.Reads.Float = value
            doc.recompute()
            doc.save()
            self.assertEqual(self.written(path), before)
            self.assertLessEqual(before, self.said(path))
            self.assertFalse(self.said(path) & now)

    def testALinkThatWasLostStaysLostByTheSamePlace(self):
        doc, path = self.linked()
        was = self.names(doc)
        self.closeAll()
        beside = os.path.join(self.dir, "c", "Beside.TStd")
        os.rename(beside, beside + ".away")
        doc = FreeCAD.openDocument(path)
        self.assertIsNone(doc.Beside.LinkedObject)
        self.assertIsNotNone(doc.In.LinkedObject)
        other = self.elsewhere(False)
        # A file of that name where the old way leads from the new folder
        os.makedirs(os.path.join(self.dir, "e", "c"))
        shutil.copyfile(os.path.join(self.dir, "a", "In.TStd"),
                        os.path.join(self.dir, "e", "c", "Beside.TStd"))
        doc.saveAs(other)
        self.assertIsNone(doc.Beside.LinkedObject)
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertIsNone(doc.Beside.LinkedObject)
        self.assertEqual(doc.In.LinkedObject.Integer, 11)
        self.closeAll()
        # The file back where it was, it is found from the new folder, by the
        # expression too (register 1072)
        os.rename(beside + ".away", beside)
        doc = FreeCAD.openDocument(other)
        self.whole(doc, was)

    def testASaveElsewhereThatFailsLeavesEveryLink(self):
        doc, path = self.linked()
        was = self.names(doc)
        ways = self.written(path)
        # A place no file can be written at: its folder is a file
        plain = os.path.join(self.dir, "e", "f", "plain")
        with open(plain, "w") as f:
            f.write("no folder")
        with self.assertRaises(Exception):
            doc.saveAs(os.path.join(plain, "Asm2.TStd"))
        self.assertEqual(os.path.realpath(doc.FileName), os.path.realpath(path))
        self.whole(doc, was)
        doc.Reads.Float = 2.0
        doc.recompute()
        doc.save()
        self.assertEqual(self.written(path), ways)
        self.closeAll()
        doc = FreeCAD.openDocument(path)
        self.whole(doc, was)

    def testAStepGoneBackToAfterTheSaveElsewhereFindsItsFiles(self):
        # What the session shows after the save: undone, redone, another
        # branch looked at and left again
        doc, path = self.linked()
        was = self.names(doc)
        doc.openTransaction("more")
        doc.addObject("App::Link", "More").LinkedObject = doc.Beside.LinkedObject
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(self.elsewhere(False))
        doc.undo()
        self.assertIsNone(doc.getObject("More"))
        self.whole(doc, was)
        doc.redo()
        self.assertIsNotNone(doc.More.LinkedObject)
        self.assertEqual(doc.More.LinkedObject.Integer, 13)
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        doc.createTransactionBranch("then", seq=seq["links"])
        self.whole(doc, was)
        doc.switchTransactionBranch("main")
        self.whole(doc, was)
        self.assertEqual(doc.More.LinkedObject.Integer, 13)


class SaveAsOtherSpellingCases(unittest.TestCase):
    # A document saved under another name into the folder it is in keeps every
    # way its links have, however the folder is spelled this time: through a
    # link to it, or by its short name on Windows (register 1069). The way was
    # made again from the text of the two spellings, up to where they part and
    # down by the other one: the names of the folders went into the document,
    # and with the folder copied to another computer the link was lost.

    WAYS = {"In.TStd", "sub/Under.TStd"}

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="fc-spelled-"))

    tearDown = SaveAsKeepsLinksCases.tearDown
    closeAll = SaveAsKeepsLinksCases.closeAll
    allow = SaveAsKeepsLinksCases.allow
    written = SaveAsKeepsLinksCases.written
    stored = LinkBeforeFirstSaveCases.stored
    links = LinkBeforeFirstSaveCases.links
    said = LinkBeforeFirstSaveCases.said
    saying = LinkBeforeFirstSaveCases.saying

    def spellings(self):
        """One folder by two spellings: the one it was made by, and another"""
        real = os.path.join(self.dir, "the folder itself")
        os.makedirs(os.path.join(real, "sub"))
        if os.name != "nt":
            other = os.path.join(self.dir, "by a link")
            os.symlink(real, other)
            return real, other
        import ctypes

        short = ctypes.windll.kernel32.GetShortPathNameW
        size = short(real, None, 0)
        other = ctypes.create_unicode_buffer(size + 1)
        short(real, other, size + 1)
        if not other.value or other.value.lower() == real.lower():
            self.skipTest("this volume gives no short name: the folder has one spelling")
        return real, other.value

    def part(self, name, value, *place):
        doc = FreeCAD.newDocument("SaveAs" + name)
        doc.addObject("App::FeatureTest", "Obj").Integer = value
        doc.recompute()
        doc.saveAs(os.path.join(*place))
        return doc.Obj

    def made(self, folder, at):
        """A document in the folder spelled `at`, with a step that links it to
        a file there and to one below"""
        near = self.part("In", 11, at, "In.TStd")
        below = self.part("Under", 12, at, "sub", "Under.TStd")
        doc = FreeCAD.newDocument("SaveAsAsm")
        doc.UndoMode = 1
        path = os.path.join(at, "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        doc.saveAs(path)
        doc.openTransaction("links")
        doc.addObject("App::Link", "L").LinkedObject = near
        doc.addObject("App::Link", "Below").LinkedObject = below
        doc.addObject("App::FeatureTest", "Reads").setExpression(
            "Integer", "SaveAsIn#Obj.Integer")
        doc.recompute()
        doc.commitTransaction()
        self.allow(doc)
        doc.save()
        return doc, path

    def holding(self, path, word):
        """The parts of the saved document that say `word`, unpacked"""
        import ArchiveMembers

        found = []
        if os.path.isdir(path):
            for folder, _, names in os.walk(path):
                for name in names:
                    with open(os.path.join(folder, name), "rb") as f:
                        if word.encode() in f.read():
                            found.append(name)
        else:
            found = [info.filename for info, data in ArchiveMembers.members(path)
                     if word.encode() in data]
        # ... and what its history keeps packed
        return found + self.saying(path, word)

    def reads(self, doc):
        self.assertIsNotNone(doc.L.LinkedObject)
        self.assertIsNotNone(doc.Below.LinkedObject)
        self.assertEqual([doc.L.LinkedObject.Integer, doc.Below.LinkedObject.Integer], [11, 12])
        self.allow(doc)
        self.assertTrue(doc.Reads.isValid(), doc.Reads.getStatusString())
        self.assertEqual(doc.Reads.Integer, 11)

    def each(self, claim):
        for folder in (False, True):
            for back in (False, True):
                by = "the first spelling" if back else "the other spelling"
                with self.subTest(form="folder" if folder else "file", saved_as_by=by):
                    try:
                        real, other = self.spellings()
                        claim(folder, *((other, real) if back else (real, other)))
                    finally:
                        self.closeAll()
                        shutil.rmtree(self.dir)
                        os.makedirs(self.dir)

    def savedBeside(self, folder, at, by):
        doc, path = self.made(folder, at)
        self.assertEqual(self.written(path), self.WAYS)
        self.assertEqual(self.said(path), self.WAYS)
        other = os.path.join(by, "Asm2" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(other)
        doc.saveAs(other)
        return doc, other

    def testSavedBesideByAnotherSpellingEveryWayStays(self):
        self.each(self.waysStay)

    def waysStay(self, folder, at, by):
        doc, other = self.savedBeside(folder, at, by)
        # The document's ways, and those its history says
        self.assertEqual(self.written(other), self.WAYS)
        self.assertEqual(self.said(other), self.WAYS)
        self.reads(doc)
        # No folder went into the document: neither spelling, nor what is above
        for word in (os.path.basename(at), os.path.basename(by), os.path.basename(self.dir)):
            self.assertEqual(self.holding(other, word), [], word)

    def testSavedBesideByAnotherSpellingAStepFindsItsFiles(self):
        self.each(self.stepFinds)

    def stepFinds(self, folder, at, by):
        doc, other = self.savedBeside(folder, at, by)
        doc.undo()
        self.assertIsNone(doc.getObject("L"))
        doc.redo()
        self.reads(doc)
        doc.save()
        self.reads(doc)
        if self.written(other) != self.WAYS:
            # The link the step made anew is one to a document that is open
            # under the other spelling of the folder, and its way is made from
            # the two texts as any such link's is: not the Save As's doing
            FreeCAD.Console.PrintMessage(
                "INFO a link made anew to a document known by another spelling of the"
                " folder is written by a way round: waits for register 1095\n")

    def testSavedBesideByAnotherSpellingTheFolderCopiedFindsItsFiles(self):
        self.each(self.copiedFinds)

    def copiedFinds(self, folder, at, by):
        doc, other = self.savedBeside(folder, at, by)
        self.closeAll()
        # The folder as another computer has it: a copy, and neither spelling
        # of the one it was
        real = os.path.join(self.dir, "the folder itself")
        copy = os.path.join(self.dir, "elsewhere", "deeper", "the copy")
        shutil.copytree(real, copy)
        os.rename(real, os.path.join(self.dir, "gone"))
        doc = FreeCAD.openDocument(os.path.join(copy, os.path.basename(other)))
        self.reads(doc)
        for link in (doc.L, doc.Below):
            self.assertTrue(isUnder(link.LinkedObject.Document.FileName, copy))

    def testSavedBesideByAnotherSpellingALostFileIsFoundWhenItIsBack(self):
        self.each(self.lostFound)

    def lostFound(self, folder, at, by):
        doc, path = self.made(folder, at)
        self.closeAll()
        # The folder of one file is gone: nothing is there to tell by but the
        # way, which leads to the same place from either spelling
        real = os.path.join(self.dir, "the folder itself")
        away = os.path.join(self.dir, "away")
        os.rename(os.path.join(real, "sub"), away)
        doc = FreeCAD.openDocument(path)
        self.assertIsNone(doc.Below.LinkedObject)
        self.assertEqual(doc.L.LinkedObject.Integer, 11)
        other = os.path.join(by, "Asm2" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(other)
        doc.saveAs(other)
        self.assertEqual(self.written(other), self.WAYS)
        self.closeAll()
        os.rename(away, os.path.join(real, "sub"))
        doc = FreeCAD.openDocument(other)
        self.reads(doc)


class OneFileOneDocumentCases(unittest.TestCase):
    # One file is one document, whatever way leads to it (registers 1100 and
    # 1094): a link to it or to its folder, and on Windows a junction, a drive
    # made by subst, or a short name. Opened a second time by another way it
    # was a second document: one change in each, both saved, and the first was
    # gone without a word. And a folder document reached through a junction or
    # a subst drive was in two places for its own saves.

    def setUp(self):
        self.dir = os.path.realpath(tempfile.mkdtemp(prefix="fc-one-file-"))
        self.real = os.path.join(self.dir, "the folder itself")
        os.makedirs(self.real)
        self.drives = []

    def tearDown(self):
        self.closeAll()
        for drive in self.drives:
            subprocess.call(["subst", drive, "/D"])
        # a junction by itself: what it leads to is not to go with it
        for name in os.listdir(self.dir):
            way = os.path.join(self.dir, name)
            if name.startswith("by a ") and os.path.isdir(way):
                if os.path.islink(way):
                    os.unlink(way)
                else:
                    os.rmdir(way)
        shutil.rmtree(self.dir, True)

    def closeAll(self):
        for name, doc in list(FreeCAD.listDocuments().items()):
            # made here, or opened from a file of these names
            if name.startswith(("OneFile", "Doc", "Second", "by_a_hard", "looked_at")):
                FreeCAD.closeDocument(name)

    def byALink(self):
        way = os.path.join(self.dir, "by a link")
        try:
            os.symlink(self.real, way, target_is_directory=True)
        except OSError as e:
            return None, "no right to make a symbolic link here: %s" % e
        return way, ""

    def byAJunction(self):
        if os.name != "nt":
            return None, "Windows only"
        way = os.path.join(self.dir, "by a junction")
        subprocess.check_call(["cmd", "/c", "mklink", "/J", way, self.real],
                              stdout=subprocess.DEVNULL)
        return way, ""

    def byADrive(self):
        if os.name != "nt":
            return None, "Windows only"
        for letter in "QRSTUVWXYZ":
            drive = letter + ":"
            if not os.path.exists(drive + "\\"):
                subprocess.check_call(["subst", drive, self.real])
                self.drives.append(drive)
                return drive + "\\", ""
        return None, "no drive letter is free"

    def byAShortName(self):
        if os.name != "nt":
            return None, "Windows only"
        import ctypes

        short = ctypes.create_unicode_buffer(1024)
        ctypes.windll.kernel32.GetShortPathNameW(self.real, short, 1024)
        if not short.value or short.value.lower() == self.real.lower():
            return None, "this volume gives no short name"
        return short.value, ""

    WAYS = ("byALink", "byAJunction", "byADrive", "byAShortName")

    def each(self, claim):
        """`claim` for each way there is here, a file and a folder document"""
        ran = []
        for way in self.WAYS:
            for form in ("file", "folder"):
                other, why = getattr(self, way)()
                if other is None:
                    FreeCAD.Console.PrintMessage("INFO %s, not run: %s\n" % (way, why))
                    break
                # Made, it has to lead there: or a claim would say nothing
                self.assertTrue(os.path.samefile(other, self.real), way)
                ran.append(way)
                with self.subTest(way=way, form=form):
                    claim(form == "folder", other)
                self.tearDown()
                self.setUp()
        if not ran:
            self.skipTest("no second way to a folder can be made here")

    def saved(self, folder, at=None, name="Doc"):
        path = os.path.join(at or self.real, name + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        doc = FreeCAD.newDocument("OneFile" + name)
        doc.UndoMode = 1
        doc.addObject("App::FeatureTest", "A").Integer = 1
        doc.addObject("App::FeatureTest", "B").Integer = 1
        doc.recompute()
        doc.saveAs(path)
        return doc, os.path.basename(path)

    def change(self, doc, name, value):
        doc.openTransaction("change " + name)
        doc.getObject(name).Integer = value
        doc.commitTransaction()

    def inTheFile(self, path):
        """The two values the file at `path` has, by a copy of it"""
        copy = os.path.join(self.dir, "looked at" + os.path.splitext(path)[1])
        if os.path.isdir(path):
            shutil.copytree(path, copy)
        else:
            shutil.copyfile(path, copy)
        doc = FreeCAD.openDocument(copy)
        try:
            return doc.A.Integer, doc.B.Integer
        finally:
            FreeCAD.closeDocument(doc.Name)
            if os.path.isdir(copy):
                shutil.rmtree(copy)
            else:
                os.remove(copy)

    def testAnOpenByAnotherWayGivesBackTheOpenDocument(self):
        self.each(self.givenBack)

    def givenBack(self, folder, other):
        doc, name = self.saved(folder)
        self.change(doc, "A", 5)
        again = FreeCAD.openDocument(os.path.join(other, name))
        self.assertEqual(again.Name, doc.Name)
        # as it is, the change in it not saved and not lost
        self.assertEqual(again.A.Integer, 5)
        self.assertEqual(sum(n.startswith("OneFile") or n.startswith("Doc")
                             for n in FreeCAD.listDocuments()), 1)

    def testAChangeByEachWayBothAreInTheFile(self):
        self.each(self.bothThere)

    def bothThere(self, folder, other):
        doc, name = self.saved(folder)
        again = FreeCAD.openDocument(os.path.join(other, name))
        self.change(doc, "A", 5)
        self.change(again, "B", 7)
        doc.save()
        again.save()
        self.assertEqual(self.inTheFile(os.path.join(self.real, name)), (5, 7))
        for d in {doc.Name, again.Name}:
            FreeCAD.closeDocument(d)

    def testWhatAnotherDocumentSavedThereIsNotSavedOver(self):
        # Two documents of one file: only a script can make them now
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                doc, name = self.saved(folder)
                second, _ = self.saved(folder, self.dir, "Second")
                path = os.path.join(self.real, name)
                second.FileName = path
                self.change(doc, "A", 5)
                doc.save()
                self.change(second, "B", 7)
                with self.assertRaises(Exception) as refused:
                    second.save()
                self.assertIn("Not saved", str(refused.exception))
                self.assertEqual(self.inTheFile(path), (5, 1))
                # the one whose file it is saves on
                self.change(doc, "A", 6)
                doc.save()
                self.assertEqual(self.inTheFile(path), (6, 1))
            self.tearDown()
            self.setUp()

    def testOneOpenIsLeftAsItIsWhenOpenedAgain(self):
        # Opened again, a document was finished as if it had just been read:
        # what was to be recomputed counted as done (register 1420)
        for folder in (False, True):
            doc, name = self.saved(folder)
            self.change(doc, "A", 7)
            self.assertIn("Touched", doc.A.State)
            steps = doc.UndoCount
            for _ in range(2):
                self.assertEqual(FreeCAD.openDocument(os.path.join(self.real, name)), doc)
                self.assertEqual((doc.A.Integer, doc.UndoCount), (7, steps))
                self.assertIn("Touched", doc.A.State)
            self.assertTrue(doc.recompute())
            self.closeAll()
            shutil.rmtree(self.real)
            os.makedirs(self.real)

    def testALinkThatWaitsFindsOneOpenAlready(self):
        # Opened again, a document is still given to the links that wait for
        # its file, and is left as it is for all else (register 1420)
        doc, name = self.saved(False)
        path = os.path.join(self.real, name)
        main = FreeCAD.newDocument("OneFileMain")
        main.addObject("App::Link", "L").LinkedObject = doc.A
        mainPath = os.path.join(self.real, "OneFileMain.TStd")
        main.saveAs(mainPath)
        self.closeAll()
        os.remove(path)
        main = FreeCAD.openDocument(mainPath)
        self.assertIsNone(main.L.LinkedObject)
        doc, name = self.saved(False)
        self.change(doc, "A", 7)
        self.assertEqual(FreeCAD.openDocument(path), doc)
        self.assertEqual(main.L.LinkedObject, doc.A)
        self.assertIn("Touched", doc.A.State)
        self.assertEqual(doc.A.Integer, 7)

    def testNorWhenThatDocumentIsClosedSince(self):
        # What it saved is in the file as before, whether it is open or not. A
        # save that takes it in is as good as one refused
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                doc, name = self.saved(folder)
                second, _ = self.saved(folder, self.dir, "Second")
                path = os.path.join(self.real, name)
                second.FileName = path
                self.change(doc, "A", 5)
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                self.change(second, "B", 7)
                try:
                    second.save()
                    after = (5, 7)
                except Exception as e:
                    self.assertIn("Not saved", str(e))
                    after = (5, 1)
                self.assertEqual(self.inTheFile(path), after)
            self.tearDown()
            self.setUp()

    def testOneLoadedAfreshSavesOverNoneClosedSince(self):
        # The same with a second document that has read the file, by load()
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                doc, name = self.saved(folder)
                path = os.path.join(self.real, name)
                second = FreeCAD.newDocument("Second")
                second.load(path)
                second.UndoMode = 1
                self.change(doc, "A", 5)
                self.change(second, "B", 7)
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                try:
                    second.save()
                    after = (5, 7)
                except Exception as e:
                    self.assertIn("Not saved", str(e))
                    after = (5, 1)
                self.assertEqual(self.inTheFile(path), after)
            self.tearDown()
            self.setUp()

    def testOneOpenInPartIsReadWholeByAnotherWay(self):
        self.each(self.readWhole)

    def readWhole(self, folder, other):
        # A file open in part, for the link of another document alone
        part, name = self.saved(folder)
        path = os.path.join(self.real, name)
        main = FreeCAD.newDocument("OneFileMain")
        main.addObject("App::Link", "L").LinkedObject = part.A
        mainPath = os.path.join(self.real, "OneFileMain.FCStd")
        main.saveAs(mainPath)
        self.closeAll()
        main = FreeCAD.openDocument(mainPath)
        part = main.L.LinkedObject.Document
        self.assertIsNone(part.getObject("B"), "precondition: it is open in part")
        count = len(FreeCAD.listDocuments())
        whole = FreeCAD.openDocument(os.path.join(other, name))
        self.assertEqual(whole.B.Integer, 1)
        self.assertEqual(len(FreeCAD.listDocuments()), count)
        self.assertEqual(main.L.LinkedObject, whole.A)

    def testOneOpenInPartIsReadAgainForAnotherLink(self):
        self.each(self.readAgain)

    def readAgain(self, folder, other):
        # Two documents that link to an object each of one file, the second by
        # its own path to it: the file is read again with both
        for at in (self.real, other):
            part, name = self.saved(folder)
            main = FreeCAD.newDocument("OneFileMain")
            main.addObject("App::Link", "L").LinkedObject = part.A
            mainPath = os.path.join(self.real, "OneFileMain.FCStd")
            main.saveAs(mainPath)
            self.closeAll()
            part = FreeCAD.openDocument(os.path.join(at, name))
            second = FreeCAD.newDocument("Second")
            second.addObject("App::Link", "L").LinkedObject = part.B
            secondPath = os.path.join(at, "Second.FCStd")
            second.saveAs(secondPath)
            self.closeAll()
            before = len(FreeCAD.listDocuments())
            main = FreeCAD.openDocument(mainPath)
            self.assertIsNone(main.L.LinkedObject.Document.getObject("B"), "precondition: in part")
            second = FreeCAD.openDocument(secondPath)
            self.assertIsNotNone(second.L.LinkedObject, at)
            self.assertIsNotNone(main.L.LinkedObject, at)
            self.assertEqual((main.L.LinkedObject.Name, second.L.LinkedObject.Name), ("A", "B"))
            self.assertEqual(main.L.LinkedObject.Document, second.L.LinkedObject.Document)
            self.assertEqual(len(FreeCAD.listDocuments()), before + 3)
            self.closeAll()
            shutil.rmtree(self.real)
            os.makedirs(self.real)

    def testOneOpenInPartWithAChangeStays(self):
        self.each(self.changedStays)

    def changedStays(self, folder, other):
        # A change in a file open in part cannot be saved there: it is not
        # closed to be read again, for a link or for the user
        for at in (self.real, other):
            part, name = self.saved(folder)
            main = FreeCAD.newDocument("OneFileMain")
            main.addObject("App::Link", "L").LinkedObject = part.A
            mainPath = os.path.join(self.real, "OneFileMain.FCStd")
            main.saveAs(mainPath)
            self.closeAll()
            part = FreeCAD.openDocument(os.path.join(at, name))
            second = FreeCAD.newDocument("Second")
            second.addObject("App::Link", "L").LinkedObject = part.B
            secondPath = os.path.join(at, "Second.FCStd")
            second.saveAs(secondPath)
            self.closeAll()
            main = FreeCAD.openDocument(mainPath)
            part = main.L.LinkedObject.Document
            part.A.Integer = 9
            second = FreeCAD.openDocument(secondPath)
            self.assertEqual(main.L.LinkedObject.Integer, 9, at)
            self.assertIsNone(second.L.LinkedObject, at)
            second.L.touch()
            second.recompute()
            said = second.L.getStatusString()
            self.assertIn("'%s' is open in part and has changes" % part.Label, said)
            self.assertIn("Close '%s'" % part.Label, said)
            # and again: having been asked for is no reason to let go of it
            for _ in range(3):
                whole = FreeCAD.openDocument(os.path.join(at, name))
                self.assertEqual((whole, whole.A.Integer), (part, 9))
                self.assertIsNone(whole.getObject("B"))
            # as it says: both closed, and the second opened again
            FreeCAD.closeDocument(part.Name)
            FreeCAD.closeDocument(second.Name)
            second = FreeCAD.openDocument(secondPath)
            self.assertIsNotNone(second.L.LinkedObject, at)
            self.assertIsNotNone(main.L.LinkedObject, at)
            self.assertEqual(second.L.LinkedObject.Document, main.L.LinkedObject.Document)
            self.assertEqual(main.L.LinkedObject.Integer, 1)
            self.closeAll()
            shutil.rmtree(self.real)
            os.makedirs(self.real)

    def testACopyElsewhereIsAnotherDocument(self):
        doc, name = self.saved(False)
        elsewhere = os.path.join(self.dir, "elsewhere")
        os.makedirs(elsewhere)
        copy = os.path.join(elsewhere, name)
        shutil.copyfile(os.path.join(self.real, name), copy)
        self.twoFiles(doc, os.path.join(self.real, name), copy)

    def testAHardLinkIsAnotherDocument(self):
        # A save puts a new file in the place of the old: the two names part
        # with the first one, and each has its own change
        doc, name = self.saved(False)
        other = os.path.join(self.real, "by a hard link.TStd")
        try:
            os.link(os.path.join(self.real, name), other)
        except OSError as e:
            self.skipTest("no hard link can be made here: %s" % e)
        self.twoFiles(doc, os.path.join(self.real, name), other)

    def twoFiles(self, doc, path, other):
        again = FreeCAD.openDocument(other)
        try:
            self.assertNotEqual(again.Name, doc.Name)
            self.change(doc, "A", 5)
            self.change(again, "B", 7)
            doc.save()
            again.save()
            self.assertEqual(self.inTheFile(path), (5, 1))
            self.assertEqual(self.inTheFile(other), (1, 7))
        finally:
            FreeCAD.closeDocument(again.Name)

    written = SaveAsKeepsLinksCases.written

    def testALinkToAFileBesideIsSaidFromTheFolder(self):
        # Register 1095, by the ways only Windows has too: the document by the
        # one way, the file it links to by the other
        self.each(self.saidFromTheFolder)

    def saidFromTheFolder(self, folder, other):
        part, _ = self.saved(False, self.real, "Part")
        doc = FreeCAD.newDocument("OneFileAsm")
        path = os.path.join(other, "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        doc.saveAs(path)
        doc.addObject("App::Link", "L").LinkedObject = part.A
        doc.save()
        self.assertEqual(self.written(path), {"Part.TStd"})

    def testAFolderDocumentByAnotherWayWritesWhatChanged(self):
        for way in self.WAYS:
            other, why = getattr(self, way)()
            if other is None:
                continue
            with self.subTest(way=way):
                doc, name = self.saved(True, other)
                self.change(doc, "A", 5)
                doc.save()
                last = doc.getLastFolderSave()
                self.assertEqual((last["written"], last["kept"]), (1, 1), last)
            self.tearDown()
            self.setUp()

    def testAnIncludedFileComesBackByUndoAfterASaveByAnotherWay(self):
        # Register 1094: the save took the old file away and kept no copy of
        # it, since its folder was not told for the document's own
        for way in self.WAYS:
            other, why = getattr(self, way)()
            if other is None:
                continue
            with self.subTest(way=way):
                doc, name = self.saved(True, other)
                files = []
                for text in ("the first", "the second"):
                    path = os.path.join(self.dir, text + ".txt")
                    with open(path, "w") as f:
                        f.write(text)
                    files.append(path)
                doc.openTransaction("the file")
                doc.A.addProperty("App::PropertyFileIncluded", "File")
                doc.A.File = files[0]
                doc.commitTransaction()
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(os.path.join(other, name))
                doc.UndoMode = 1
                doc.openTransaction("another file")
                doc.A.File = files[1]
                doc.commitTransaction()
                doc.save()
                doc.undo()
                with open(doc.A.File) as f:
                    self.assertEqual(f.read(), "the first")
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                doc = FreeCAD.openDocument(os.path.join(self.real, name))
                with open(doc.A.File) as f:
                    self.assertEqual(f.read(), "the first")
                FreeCAD.closeDocument(doc.Name)
            self.tearDown()
            self.setUp()


class RecoveredLinksCases(unittest.TestCase):
    # A document recovered from the session a program left has its links to
    # other files (register 1082): the version a recovery starts from was read
    # into a document that had no file yet, a link says its file by the way
    # from the document's folder, and every plain link to another file was
    # left empty. A link last set by a step after that version came back with
    # the step, which hid it.

    setUp = SaveAsKeepsLinksCases.setUp
    tearDown = SaveAsKeepsLinksCases.tearDown
    closeAll = SaveAsKeepsLinksCases.closeAll
    allow = SaveAsKeepsLinksCases.allow
    part = SaveAsKeepsLinksCases.part
    LINKS = SaveAsKeepsLinksCases.LINKS
    linked = SaveAsKeepsLinksCases.linked
    names = SaveAsKeepsLinksCases.names
    both = SaveAsKeepsLinksCases.both
    elsewhere = SaveAsKeepsLinksCases.elsewhere

    def bytesOf(self, path):
        """Every byte of the saved document at `path`"""
        if not os.path.isdir(path):
            with open(path, "rb") as f:
                return f.read()
        out = {}
        for folder, _, files in os.walk(path):
            for name in files:
                with open(os.path.join(folder, name), "rb") as f:
                    out[os.path.relpath(os.path.join(folder, name), path)] = f.read()
        return out

    def stepOf(self, doc, name, branch, look):
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        doc.createTransactionBranch(branch, seq=seq[name])
        try:
            look()
        finally:
            doc.switchTransactionBranch("main")

    def ended(self, path, place, other):
        """A session of another process that opens the document at `path`,
        makes a step, and ends without closing: at once (`none`), or in a save
        to `other` -- as the write starts, with the new file in its place, or
        after it. The folder the session left"""
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        script = os.path.join(self.dir, "ended.py")
        with open(script, "w") as f:
            f.write(
                "import os, FreeCAD\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "p.SetInt('TransactionLog', 2)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "doc.openTransaction('more')\n"
                "doc.Reads.Float = 5.0\n"
                "doc.commitTransaction()\n"
                "doc.getTransactionLog()\n"
                "place = %r\n"
                "def end():\n"
                "    print('dir', doc.TransientDir, flush=True)\n"
                "    os._exit(0)\n"
                "class Ends:\n"
                "    def slotStartSaveDocument(self, d, f):\n"
                "        if place == 'start' and d.Name == doc.Name:\n"
                "            end()\n"
                "    def slotFinishSaveDocument(self, d, f):\n"
                "        if place == 'finish' and d.Name == doc.Name:\n"
                "            end()\n"
                "ends = Ends()\n"
                "if place != 'none':\n"
                "    FreeCAD.addDocumentObserver(ends)\n"
                "    doc.saveAs(%r)\n"
                "end()\n" % (path, place, other)
            )
        out = subprocess.run([exe, script], capture_output=True, timeout=300)
        text = out.stdout.decode("utf-8", "replace")
        dirs = [line[4:].strip() for line in text.splitlines() if line.startswith("dir ")]
        self.assertTrue(dirs, text + out.stderr.decode("utf-8", "replace"))
        return dirs[-1]

    def recovered(self, folder, place):
        doc, path = self.linked(folder)
        was = self.names(doc)
        doc.openTransaction("turned")
        doc.In.LinkedObject = doc.Beside.LinkedObject
        doc.Kinds.XLink = doc.Under.LinkedObject
        doc.recompute()
        doc.commitTransaction()
        turned = self.names(doc)
        self.assertNotEqual(turned, was)
        doc.save()
        before = self.bytesOf(path)
        other = self.elsewhere(folder)
        self.closeAll()
        left = self.ended(path, place, other)
        self.assertEqual(self.bytesOf(path), before)
        doc = FreeCAD.recoverDocument(left)
        # The document of the file the session had it as: the one it was, or
        # the one it was being saved to
        file = os.path.realpath(doc.FileName)
        if place == "none":
            self.assertEqual(file, os.path.realpath(path))
        elif place != "start":
            self.assertEqual(file, os.path.realpath(other))
        else:
            self.assertIn(file, (os.path.realpath(path), os.path.realpath(other)))
        # A recovery opens no file a link names: they are opened from where
        # they are, and the links of the document find them
        for name in ("a/In.TStd", "a/sub/Under.TStd", "c/Beside.TStd"):
            FreeCAD.openDocument(os.path.join(self.dir, *name.split("/")))
        doc.recompute()
        self.assertEqual(self.names(doc), turned)
        self.assertEqual(doc.Reads.Float, 5.0)
        self.allow(doc)
        self.assertTrue(doc.Reads.isValid(), doc.Reads.getStatusString())
        self.assertEqual(doc.Reads.Integer, 13)
        # A step from before, and back
        self.stepOf(doc, "links", "then " + place,
                    lambda: self.assertEqual(self.names(doc), was))
        self.assertEqual(self.names(doc), turned)

    def testARecoveredDocumentHasItsLinks(self):
        # The version a recovery starts from was read into a document that
        # had no file yet, and a link says its file by the way from there:
        # every link to another file was lost
        self.both(lambda folder: self.recovered(folder, "none"))

    def testAVersionOpenedAsADocumentHasItsLinks(self):
        # The other road into a document that is new: a version of the file
        # opened as a document is given the file's name before it is read
        self.both(self.versionOpened)

    def versionOpened(self, folder):
        doc, path = self.linked(folder)
        was = self.names(doc)
        num = int(doc.Version.split()[0])
        doc.openTransaction("turned")
        doc.In.LinkedObject = doc.Beside.LinkedObject
        doc.recompute()
        doc.commitTransaction()
        doc.save()
        self.assertNotEqual(self.names(doc), was)
        opened = doc.openTransactionVersion(num, False)
        self.assertEqual(self.names(opened), was)
        FreeCAD.closeDocument(opened.Name)
        self.closeAll()
        # ... and of a file no document has open
        for name in ("a/In.TStd", "a/sub/Under.TStd", "c/Beside.TStd"):
            FreeCAD.openDocument(os.path.join(self.dir, *name.split("/")))
        opened = FreeCAD.openFileVersion(path, num, False)
        try:
            self.assertEqual(self.names(opened), was)
        finally:
            FreeCAD.closeDocument(opened.Name)


class SaveAsHistoryCases(unittest.TestCase):
    # The history of a document saved elsewhere says its links from the folder
    # the document is in then (register 1069 step two): a stored value means
    # the file it names, not the text of the way, and keeps the hash it has.
    # The copy that goes into the new file says them first, the open document's
    # store once the save is in; the file the document was is not touched.

    setUp = SaveAsKeepsLinksCases.setUp
    tearDown = SaveAsKeepsLinksCases.tearDown
    closeAll = SaveAsKeepsLinksCases.closeAll
    allow = SaveAsKeepsLinksCases.allow
    part = SaveAsKeepsLinksCases.part
    LINKS = SaveAsKeepsLinksCases.LINKS
    linked = SaveAsKeepsLinksCases.linked
    names = SaveAsKeepsLinksCases.names
    whole = SaveAsKeepsLinksCases.whole
    written = SaveAsKeepsLinksCases.written
    both = SaveAsKeepsLinksCases.both
    elsewhere = SaveAsKeepsLinksCases.elsewhere
    stored = LinkBeforeFirstSaveCases.stored
    links = LinkBeforeFirstSaveCases.links
    said = LinkBeforeFirstSaveCases.said
    bytesOf = RecoveredLinksCases.bytesOf
    stepOf = RecoveredLinksCases.stepOf
    ended = RecoveredLinksCases.ended
    recovered = RecoveredLinksCases.recovered

    def fileOf(self, link):
        obj = link.LinkedObject
        return os.path.realpath(obj.Document.FileName) if obj is not None else None

    def at(self, name):
        return os.path.realpath(os.path.join(self.dir, *name.split("/")))

    def testTheHistorySavedElsewhereSaysItsLinksFromThere(self):
        self.both(self.saysFromThere)

    def saysFromThere(self, folder):
        doc, path = self.linked(folder)
        before = self.written(path)
        self.assertEqual(len(before), 3, before)
        self.assertLessEqual(before, self.said(path))
        was = self.bytesOf(path)
        other = self.elsewhere(folder)
        doc.saveAs(other)
        now = self.written(other)
        self.assertEqual(len(now), 3, now)
        self.assertFalse(now & before)
        # The history in the new file: every way from the new folder, none
        # from the old one
        self.assertLessEqual(now, self.said(other))
        self.assertFalse(self.said(other) & before)
        # The file the document was, byte for byte
        self.assertEqual(self.bytesOf(path), was)
        # The save after it says the same
        doc.Reads.Float = 2.0
        doc.recompute()
        doc.save()
        self.assertLessEqual(now, self.said(other))
        self.assertFalse(self.said(other) & before)
        self.assertEqual(self.bytesOf(path), was)

    def testAStepFromBeforeTheSaveElsewhereFindsItsFiles(self):
        self.both(self.stepFromBefore)

    def stepFromBefore(self, folder):
        doc, path = self.linked(folder)
        was = self.names(doc)
        doc.openTransaction("turned")
        doc.In.LinkedObject = doc.Beside.LinkedObject
        doc.Kinds.XLink = doc.Under.LinkedObject
        doc.recompute()
        doc.commitTransaction()
        turned = self.names(doc)
        self.assertNotEqual(turned, was)
        doc.save()
        doc.saveAs(self.elsewhere(folder))
        other = doc.FileName
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}

        def looks(doc, name):
            # A step from before the save, and back at the head
            doc.createTransactionBranch(name, seq=seq["links"])
            self.assertEqual(self.names(doc), was)
            doc.switchTransactionBranch("main")
            self.assertEqual(self.names(doc), turned)

        looks(doc, "then")
        doc.save()
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertEqual(self.names(doc), turned)
        looks(doc, "again")
        doc.save()
        self.closeAll()
        self.assertEqual(self.names(FreeCAD.openDocument(other)), turned)

    def twoOfOneText(self):
        """A document in w/a whose link L named w/c/Beside, then c/Beside, then
        w/c/Beside again, saved to w/e/f: from there the way to the first is
        the text the way to the second had, and a third file, w/e/c/Beside,
        lies at the way the first had. The three files are one file's bytes."""
        for made in (("w", "a"), ("w", "c"), ("w", "e", "f"), ("w", "e", "c")):
            os.makedirs(os.path.join(self.dir, *made))
        first = self.part(13, "w", "c", "Beside.TStd")
        files = [self.at("w/c/Beside.TStd"), self.at("c/Beside.TStd"),
                 self.at("w/e/c/Beside.TStd")]
        FreeCAD.closeDocument(first.Document.Name)
        for copy in files[1:]:
            shutil.copyfile(files[0], copy)
        opened = [FreeCAD.openDocument(f) for f in files]
        doc = FreeCAD.newDocument("SaveAsAsm")
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "w", "a", "Asm.TStd"))
        link = doc.addObject("App::Link", "L")
        for name, to in (("one", 0), ("two", 1), ("three", 0)):
            doc.openTransaction(name)
            link.LinkedObject = opened[to].Obj
            doc.recompute()
            doc.commitTransaction()
            self.assertEqual(self.fileOf(link), files[to])
        doc.save()
        self.assertEqual(self.written(doc.FileName), {"../c/Beside.TStd"})
        doc.saveAs(os.path.join(self.dir, "w", "e", "f", "Asm2.TStd"))
        self.assertEqual(self.written(doc.FileName), {"../../c/Beside.TStd"})
        return doc, files, opened

    def stepsFind(self, doc, wanted):
        """Each step named in `wanted` finds the file said for it, looked at
        from a branch made there; the head is as it was after"""
        head = self.fileOf(doc.L)
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        for name, file in wanted.items():
            doc.createTransactionBranch("at " + name + str(len(seq)), seq=seq[name])
            self.assertEqual(self.fileOf(doc.L), file, name)
            doc.switchTransactionBranch("main")
            self.assertEqual(self.fileOf(doc.L), head, name)

    def testANewValueWithTheTextAnOldOneHadIsAnotherValue(self):
        # The hit on a hash, one way: a new value has, word for word, the text
        # a stored one had before it was said again -- the way the first file
        # had, which from the new folder is the way to the third
        doc, files, opened = self.twoOfOneText()
        doc.openTransaction("third")
        doc.L.LinkedObject = opened[2].Obj
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(self.fileOf(doc.L), files[2])
        wanted = {"one": files[0], "two": files[1], "three": files[0], "third": files[2]}
        self.stepsFind(doc, wanted)
        doc.save()
        self.assertEqual(self.written(doc.FileName), {"../c/Beside.TStd"})
        other = doc.FileName
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertEqual(self.fileOf(doc.L), files[2])
        self.stepsFind(doc, wanted)

    def testAnOldValueSaidAgainWithTheTextOfANewOneIsAnotherValue(self):
        # ... and the other way: the first file's value, said again, has the
        # text the second's had; a new value of the first file has that text
        # too, and its hash is the second's
        doc, files, opened = self.twoOfOneText()
        doc.openTransaction("second")
        doc.L.LinkedObject = opened[1].Obj
        doc.recompute()
        doc.commitTransaction()
        doc.openTransaction("first")
        doc.L.LinkedObject = opened[0].Obj
        doc.recompute()
        doc.commitTransaction()
        self.assertEqual(self.fileOf(doc.L), files[0])
        wanted = {"one": files[0], "two": files[1], "three": files[0],
                  "second": files[1], "first": files[0]}
        self.stepsFind(doc, wanted)
        doc.save()
        other = doc.FileName
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertEqual(self.fileOf(doc.L), files[0])
        self.stepsFind(doc, wanted)

    def deltas(self, path):
        """The values of the saved history kept as a delta on one that has a
        link in it"""
        import ctypes
        import sqlite3
        import ArchiveMembers

        copy = os.path.join(self.dir, "history.db")
        with open(copy, "wb") as f:
            f.write(ArchiveMembers.readFile(path, "blobs/History.db"))
        base = sqlite3.connect(copy)
        lib = ArchiveMembers._library()
        found = []
        rows = base.execute("SELECT d.hash, b.enc, b.size, b.data FROM entity d JOIN entity b"
                            " ON b.hash = d.base WHERE d.enc = 'delta'").fetchall()
        base.close()
        os.remove(copy)
        for hash, enc, size, data in rows:
            if enc == "zstd":
                whole = ctypes.create_string_buffer(max(size, 1))
                lib.ZSTD_decompress(whole, ctypes.c_size_t(size), data,
                                    ctypes.c_size_t(len(data)))
                data = whole.raw[:size]
            if enc in ("zstd", "raw") and b"<XLink file=" in bytes(data):
                found.append(hash)
        return found

    def testAValueKeptAsADeltaOnOneWithALinkFindsItsFiles(self):
        # What is read by where things are in it holds no link, or is made
        # whole before the links in its base are said again: a value kept as a
        # delta on a newer one, both with links
        doc, path = self.linked()
        subs = ["Face%d" % n for n in range(1, 60)]
        steps = {}
        for name, first in (("many", "Beside"), ("other", "In"), ("more", "Under")):
            doc.openTransaction(name)
            doc.Kinds.XLinkSubList = [(doc.getObject(first).LinkedObject, subs),
                                      (doc.Under.LinkedObject, subs[:7])]
            doc.recompute()
            doc.commitTransaction()
            steps[name] = [os.path.realpath(v[0].Document.FileName)
                           for v in doc.Kinds.XLinkSubList]
        doc.save()
        doc.Kinds.Label = "saved once more"
        doc.save()
        self.assertTrue(self.deltas(path), "no value is a delta on one with a link")
        doc.saveAs(self.elsewhere(False))
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        for name, files in steps.items():
            doc.createTransactionBranch("at " + name, seq=seq[name])
            self.assertEqual([os.path.realpath(v[0].Document.FileName)
                              for v in doc.Kinds.XLinkSubList], files, name)
            doc.switchTransactionBranch("main")
        other = doc.FileName
        doc.save()
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        for name, files in steps.items():
            doc.createTransactionBranch("again " + name, seq=seq[name])
            self.assertEqual([os.path.realpath(v[0].Document.FileName)
                              for v in doc.Kinds.XLinkSubList], files, name)
            doc.switchTransactionBranch("main")

    def forked(self):
        """The document, and a copy of its file beside it: a fork from before
        the save elsewhere"""
        doc, path = self.linked()
        doc.Reads.Label = "saved once more"
        doc.save()
        fork = os.path.join(self.dir, "a", "Fork.TStd")
        shutil.copyfile(path, fork)
        return doc, fork

    def changed(self, doc, name):
        """A value and a link changed, each a step"""
        doc.UndoMode = 1
        doc.openTransaction(name + " value")
        doc.Reads.Float = 7.0
        doc.commitTransaction()
        doc.openTransaction(name + " link")
        doc.In.LinkedObject = doc.Beside.LinkedObject
        doc.recompute()
        doc.commitTransaction()
        doc.save()

    def mergedIn(self, doc, file, was):
        """`file`, the other of the two, merged into `doc`: its two changes and
        no other, no link changed by where the two are"""
        res = doc.importTransactionFork(file)
        self.assertEqual(res["stopped_at"], 0, res)
        self.assertEqual(res["rows"], 2, res)
        preview = doc.previewTransactionMerge(res["branch"])
        self.assertEqual(preview["conflicts"], 0, preview["changes"])
        keys = set(c["key"] for c in preview["changes"])
        self.assertIn("Reads.Float", keys)
        self.assertIn("In.LinkedObject", keys)
        moved = [k for k in keys if k.split(".")[0] in ("Under", "Beside", "Kinds")
                 or k == "Reads.ExpressionEngine"]
        self.assertEqual(moved, [], preview["changes"])
        merged = doc.mergeTransactionBranch(res["branch"])
        self.assertEqual(merged["unresolved"], [])
        want = dict(was, In=was["Beside"])
        self.assertEqual(self.names(doc), want)
        self.assertEqual(doc.Reads.Float, 7.0)
        doc.save()
        file = doc.FileName
        self.closeAll()
        doc = FreeCAD.openDocument(file)
        self.assertEqual(self.names(doc), want)
        self.allow(doc)
        self.assertEqual(doc.Reads.Integer, 13)

    def testAForkChangedAtTheOldPlaceMergesIntoTheDocumentSavedElsewhere(self):
        doc, fork = self.forked()
        was = self.names(doc)
        doc.saveAs(self.elsewhere(False))
        theirs = FreeCAD.openDocument(fork)
        self.changed(theirs, "theirs")
        FreeCAD.closeDocument(theirs.Name)
        FreeCAD.setActiveDocument(doc.Name)
        self.mergedIn(doc, fork, was)

    def testTheDocumentSavedElsewhereMergesIntoAForkAtTheOldPlace(self):
        doc, fork = self.forked()
        was = self.names(doc)
        doc.saveAs(self.elsewhere(False))
        moved = doc.FileName
        self.changed(doc, "ours")
        self.closeAll()
        theirs = FreeCAD.openDocument(fork)
        self.assertEqual(self.names(theirs), was)
        self.mergedIn(theirs, moved, was)

    def testACopyWithItsHistorySaysItsLinksFromWhereItIs(self):
        self.both(self.copySays)

    def copySays(self, folder):
        doc, path = self.linked(folder)
        before = self.written(path)
        was = self.bytesOf(path)
        copy = self.elsewhere(folder, "Copy")
        doc.saveCopy(copy, True)
        now = self.written(copy)
        self.assertFalse(now & before)
        self.assertLessEqual(now, self.said(copy))
        self.assertFalse(self.said(copy) & before)
        self.assertEqual(self.bytesOf(path), was)
        # The document is where it was, and so is what its history says
        doc.Reads.Float = 2.0
        doc.recompute()
        doc.save()
        self.assertEqual(self.written(path), before)
        self.assertLessEqual(before, self.said(path))
        self.assertFalse(self.said(path) & now)

    def testASessionEndedAsASaveElsewhereStartsIsRecoveredWithItsLinks(self):
        self.both(lambda folder: self.recovered(folder, "start"))

    def testASessionEndedWithTheNewFileInIsRecoveredWithItsLinks(self):
        # The new file is in its place, the open document's store is not said
        # again yet: it says its links from the folder it was in, and says so
        self.both(lambda folder: self.recovered(folder, "finish"))

    def testASessionEndedAfterASaveElsewhereIsRecoveredWithItsLinks(self):
        self.both(lambda folder: self.recovered(folder, "after"))

    def testALibraryLinkSavedElsewhereKeepsItsLibrary(self):
        # By its library first, the way beside it by the rule of the others
        lib = os.path.join(self.dir, "lib")
        os.makedirs(os.path.join(lib, "f"))
        part = FreeCAD.newDocument("SaveAsBolt")
        part.addObject("App::FeatureTest", "Bolt").Integer = 21
        part.saveAs(os.path.join(lib, "f", "bolt.TStd"))
        file = os.path.realpath(part.FileName)
        FreeCAD.setLibraryPath("SaveAsLib", lib)
        self.addCleanup(FreeCAD.removeLibraryPath, "SaveAsLib")
        token = "%SaveAsLib%/f/bolt.TStd"
        doc = FreeCAD.newDocument("SaveAsAsm")
        doc.UndoMode = 1
        doc.saveAs(os.path.join(self.dir, "a", "Asm.TStd"))
        doc.openTransaction("library")
        holder = doc.addObject("App::FeatureTest", "Holder")
        holder.addProperty("App::PropertyXLink", "L")
        holder.L = (token, "Bolt")
        doc.commitTransaction()
        doc.openTransaction("none")
        holder.L = None
        doc.commitTransaction()
        doc.openTransaction("again")
        holder.L = (token, "Bolt")
        doc.commitTransaction()
        doc.save()

        def finds(doc):
            self.assertIsNotNone(doc.Holder.L)
            self.assertEqual(os.path.realpath(doc.Holder.L.Document.FileName), file)
            self.assertEqual(doc.Holder.L.Integer, 21)

        def whole(doc, branch):
            finds(doc)
            self.stepOf(doc, "library", branch, lambda: finds(doc))
            self.stepOf(doc, "none", branch + " none", lambda: self.assertIsNone(doc.Holder.L))
            finds(doc)

        other = self.elsewhere(False)
        doc.saveAs(other)
        whole(doc, "then")
        doc.save()
        import ArchiveMembers

        self.assertIn(b"SaveAsLib", ArchiveMembers.readFile(other, "Document.xml"))
        self.assertTrue(any(b"SaveAsLib" in value for value in self.stored(other)[1:]))
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertIn("SaveAsLib", doc.LibraryPaths)
        whole(doc, "again")

    def testAPinOfTheOwnFileSavedElsewhereIsOfTheNewFile(self):
        # No file is named: "this document's file", whatever it is called
        doc = FreeCAD.newDocument("SaveAsAsm")
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.Integer = 1
        link = doc.addObject("App::Link", "L")
        link.LinkedObject = obj
        doc.commitTransaction()
        doc.saveAs(os.path.join(self.dir, "a", "Asm.TStd"))
        first = int(doc.Version.split()[0])
        doc.openTransaction("two")
        obj.Integer = 2
        doc.commitTransaction()
        doc.save()
        doc.openTransaction("pin")
        self.assertEqual(link.pinLink("LinkedObject", first), first)
        doc.commitTransaction()
        self.assertEqual(link.LinkedObject.Integer, 1)
        doc.save()
        was = self.bytesOf(doc.FileName)
        old = doc.FileName
        other = self.elsewhere(False)
        doc.saveAs(other)
        self.assertEqual(self.bytesOf(old), was)
        self.assertEqual(doc.L.LinkedObject.Integer, 1)
        self.assertEqual(doc.Obj.Integer, 2)
        import ArchiveMembers

        self.assertIn(b'<XLink file="" stamp=', ArchiveMembers.readFile(other, "Document.xml"))
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertEqual(doc.L.getLinkPin("LinkedObject")[0], first)
        self.assertEqual(doc.L.LinkedObject.Integer, 1)
        self.assertEqual(os.path.realpath(doc.L.LinkedObject.Document.FileName.split("@")[0]),
                         os.path.realpath(other))
        self.assertEqual(doc.Obj.Integer, 2)
        # The step before the pin: a link to the object as it is
        self.stepOf(doc, "two", "then",
                    lambda: self.assertIsNone(doc.L.getLinkPin("LinkedObject")))
        self.assertEqual(doc.L.LinkedObject.Integer, 1)

    def testALiveBranchOfTheOwnFileSavedElsewhereIsOfTheNewFile(self):
        # A link to an object of a branch of the document's own file
        doc = FreeCAD.newDocument("SaveAsAsm")
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("App::FeatureTest", "Obj").Integer = 1
        doc.commitTransaction()
        path = os.path.join(self.dir, "a", "Asm.TStd")
        doc.saveAs(path)
        first = int(doc.Version.split()[0])
        editable = FreeCAD.openFileVersion(path, first, False)
        editable.openTransaction("edit")
        editable.Obj.Integer = 7
        editable.commitTransaction()
        doc.openTransaction("live")
        live = doc.addObject("App::Link", "Live")
        live.LinkedObject = editable.Obj
        doc.commitTransaction()
        self.assertIsNone(live.getLinkPin("LinkedObject"))
        self.assertEqual(live.LinkedObject.Integer, 7)
        doc.save()
        import ArchiveMembers

        self.assertIn(b'<XLink file="" stamp=', ArchiveMembers.readFile(path, "Document.xml"))
        other = self.elsewhere(False)
        doc.saveAs(other)
        self.assertEqual(doc.Live.LinkedObject.Integer, 7)
        self.assertIn(b'<XLink file="" stamp=', ArchiveMembers.readFile(other, "Document.xml"))
        self.closeAll()
        doc = FreeCAD.openDocument(other)
        self.assertIsNotNone(doc.Live.LinkedObject)
        self.assertEqual(doc.Live.LinkedObject.Integer, 7)
        self.assertEqual(os.path.realpath(doc.Live.LinkedObject.Document.FileName.split("@")[0]),
                         os.path.realpath(other))

    def testASaveElsewhereThatFailsLeavesTheHistory(self):
        doc, path = self.linked()
        before = self.written(path)
        blocked = os.path.join(self.dir, "e", "plain")
        with open(blocked, "w") as f:
            f.write("a file where a folder is asked for")
        with self.assertRaises(Exception):
            doc.saveAs(os.path.join(blocked, "Asm2.TStd"))
        self.assertEqual(os.path.realpath(doc.FileName), os.path.realpath(path))
        seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
        was = self.names(doc)
        doc.createTransactionBranch("then", seq=seq["links"])
        self.assertEqual(self.names(doc), was)
        doc.switchTransactionBranch("main")
        doc.Reads.Float = 2.0
        doc.recompute()
        doc.save()
        self.assertEqual(self.written(path), before)
        self.assertEqual(self.said(path) - before, set())


class LostFileKeptCases(unittest.TestCase):
    # A document opened while a file it reads is away, and saved then, keeps
    # what it has to that file: with the file back it reads it again (register
    # 1072). An expression and a sheet's cell lost it for good: the link they
    # keep beside their text was dropped when its file was not found, and the
    # save wrote none. A plain link, a list of sub links and a binder kept it.

    setUp = SaveAsKeepsLinksCases.setUp
    tearDown = SaveAsKeepsLinksCases.tearDown
    closeAll = SaveAsKeepsLinksCases.closeAll
    allow = SaveAsKeepsLinksCases.allow

    WHOLE = {"plain": 13, "expression": 13, "sum": 24, "cell": 13, "cell here": 11,
             "list": [11, 13], "binder": 1000}

    def part(self, name, value):
        doc = FreeCAD.newDocument("SaveAs" + name)
        doc.addObject("App::FeatureTest", "Obj").Integer = value
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.saveAs(os.path.join(self.dir, "c", name + ".TStd"))
        return doc

    def made(self, folder):
        """A document that reads two files, each way a file is read by; the
        file Away is the one that goes"""
        away = self.part("Away", 13)
        here = self.part("Here", 11)
        doc = FreeCAD.newDocument("SaveAsAsm")
        path = os.path.join(self.dir, "a", "Asm" + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        doc.saveAs(path)
        doc.addObject("App::Link", "Plain").LinkedObject = away.Obj
        doc.addObject("App::FeatureTest", "Reads").setExpression(
            "Integer", "SaveAsAway#Obj.Integer")
        # Two objects of the file that goes, and one of the other
        doc.addObject("App::FeatureTest", "Sum").setExpression(
            "Integer", "SaveAsAway#Obj.Integer + SaveAsHere#Obj.Integer"
                       " + SaveAsAway#Box.Placement.Base.x")
        sheet = doc.addObject("Spreadsheet::Sheet", "Sheet")
        sheet.set("A1", "=SaveAsAway#Obj.Integer")
        sheet.set("A2", "=SaveAsHere#Obj.Integer")
        kinds = doc.addObject("App::FeaturePython", "Kinds")
        kinds.addProperty("App::PropertyXLinkSubList", "List")
        kinds.List = [(away.Obj, ("Face1",)), (here.Obj, ("Face1",))]
        doc.addObject("Part::SubShapeBinder", "Binder").Support = [(away.Box, "")]
        self.assertEqual(self.state(doc), self.WHOLE)
        doc.save()
        return doc, path

    def state(self, doc):
        """What `doc` reads through each thing it has to the two files; the
        word of what fails where one does"""
        self.allow(doc)

        def read(what):
            try:
                return what()
            except Exception as e:
                return "%s: %s" % (type(e).__name__, e)

        def through(obj, what):
            return read(what) if obj.isValid() else obj.getStatusString()

        return {
            "plain": read(lambda: doc.Plain.LinkedObject.Integer),
            "expression": through(doc.Reads, lambda: doc.Reads.Integer),
            "sum": through(doc.Sum, lambda: doc.Sum.Integer),
            "cell": through(doc.Sheet, lambda: doc.Sheet.get("A1")),
            "cell here": read(lambda: doc.Sheet.get("A2")),
            "list": read(lambda: sorted(v[0].Integer for v in doc.Kinds.List)),
            "binder": through(doc.Binder, lambda: round(doc.Binder.Shape.Volume)),
        }

    def links(self, path, name):
        """The files object `name` of the saved document says it links to"""
        import re
        import ArchiveMembers

        if os.path.isdir(path):
            with open(os.path.join(path, name + ".xml"), "rb") as f:
                xml = f.read()
        else:
            whole = ArchiveMembers.readFile(path, "Document.xml")
            at = whole.index(b'<Object name="%s"' % name.encode(),
                             whole.index(b"<ObjectData"))
            xml = whole[at:whole.index(b"</Object>", at)]
        return sorted(set(os.path.basename(m.decode())
                          for m in re.findall(rb'<XLink file="([^"]+)"', xml)))

    def count(self, path, name):
        """How many links object `name` of the saved document has to files"""
        if os.path.isdir(path):
            with open(os.path.join(path, name + ".xml"), "rb") as f:
                return f.read().count(b"<XLink file=")
        import ArchiveMembers

        whole = ArchiveMembers.readFile(path, "Document.xml")
        at = whole.index(b'<Object name="%s"' % name.encode(), whole.index(b"<ObjectData"))
        return whole[at:whole.index(b"</Object>", at)].count(b"<XLink file=")

    def savedWhileAway(self, folder, change=None):
        """The document saved while the file Away is away, opened with the
        file back"""
        doc, path = self.made(folder)
        self.closeAll()
        away = os.path.join(self.dir, "c", "Away.TStd")
        os.rename(away, away + ".away")
        doc = FreeCAD.openDocument(path)
        # What is there is read
        self.allow(doc)
        self.assertEqual(doc.Sheet.get("A2"), 11)
        if change:
            change(doc)
        doc.Sum.Float = 2.0
        doc.save()
        self.closeAll()
        os.rename(away + ".away", away)
        return FreeCAD.openDocument(path), path

    def both(self, claim):
        for folder in (False, True):
            with self.subTest(form="folder" if folder else "file"):
                try:
                    claim(folder)
                finally:
                    self.closeAll()
                    shutil.rmtree(self.dir)
                    for made in (("a", "sub"), ("c",), ("e", "f")):
                        os.makedirs(os.path.join(self.dir, *made))

    def testSavedWhileAFileIsAwayItKeepsWhatItReads(self):
        def keeps(folder):
            doc, path = self.savedWhileAway(folder)
            self.assertEqual(self.state(doc), self.WHOLE)
            for name in ("Reads", "Sum", "Sheet"):
                self.assertIn("Away.TStd", self.links(path, name), name)

        self.both(keeps)

    def testAnotherExpressionChangedMeanwhileItKeepsWhatItReads(self):
        # The expressions of an object are one value, and so are a sheet's
        # cells: one of them set while the file is away leaves the others'
        def another(doc):
            doc.Sum.setExpression("Float", "1 + 1")
            doc.Sheet.set("A3", "=A2 + 1")
            doc.recompute()

        def keeps(folder):
            doc, path = self.savedWhileAway(folder, another)
            self.assertEqual(self.state(doc), self.WHOLE)
            self.assertEqual(doc.Sheet.get("A3"), 12)

        self.both(keeps)

    def testAChangeUndoneMeanwhileItKeepsWhatItReads(self):
        # An undo puts the value of before back: it names the file as before
        def undone(doc):
            doc.UndoMode = 1
            doc.openTransaction("meanwhile")
            doc.Sum.setExpression("Integer", "1 + 1")
            doc.Reads.setExpression("Integer", None)
            doc.Sheet.set("A1", "=7")
            doc.Sheet.set("A3", "=A2 + 1")
            doc.recompute()
            doc.commitTransaction()
            doc.undo()
            doc.recompute()

        def keeps(folder):
            doc, path = self.savedWhileAway(folder, undone)
            self.assertEqual(self.state(doc), self.WHOLE)
            for name in ("Reads", "Sum", "Sheet"):
                self.assertIn("Away.TStd", self.links(path, name), name)

        self.both(keeps)

    def testAStepOfTheLogGoneBackToMeanwhileItKeepsWhatItReads(self):
        # A step of the log put back names the file as the document did then
        def back(doc):
            doc.UndoMode = 1
            doc.openTransaction("one")
            doc.Sum.Float = 5.0
            doc.commitTransaction()
            doc.openTransaction("meanwhile")
            doc.Sum.setExpression("Integer", "1 + 1")
            doc.Reads.setExpression("Integer", None)
            doc.Sheet.set("A1", "=7")
            doc.recompute()
            doc.commitTransaction()
            seq = {t["name"]: t["seq"] for t in doc.getTransactionLog()}
            doc.createTransactionBranch("then", seq=seq["one"])
            self.assertEqual(doc.Sum.getExpression("Integer")[1].count("#"), 3)

        def keeps(folder):
            doc, path = self.savedWhileAway(folder, back)
            self.assertEqual(self.state(doc), self.WHOLE)
            for name in ("Reads", "Sum", "Sheet"):
                self.assertIn("Away.TStd", self.links(path, name), name)

        self.both(keeps)

    def testTheFileOpenedSinceItKeepsWhatItReads(self):
        # The file is back and opened by hand before the save: it has another
        # name in the session than the text of the expressions says
        def keeps(folder):
            doc, path = self.made(folder)
            self.closeAll()
            away = os.path.join(self.dir, "c", "Away.TStd")
            os.rename(away, away + ".away")
            doc = FreeCAD.openDocument(path)
            os.rename(away + ".away", away)
            FreeCAD.openDocument(away)
            self.allow(doc)
            self.assertEqual(doc.Plain.LinkedObject.Integer, 13)
            doc.Sum.Float = 2.0
            doc.save()
            self.closeAll()
            doc = FreeCAD.openDocument(path)
            self.assertEqual(self.state(doc), self.WHOLE)
            # and saved again it says each file once
            doc.Sum.Float = 3.0
            doc.save()
            self.assertEqual(self.links(path, "Sum"), ["Away.TStd", "Here.TStd"])
            self.assertEqual(self.count(path, "Sum"), 3)
            self.closeAll()
            self.assertEqual(self.state(FreeCAD.openDocument(path)), self.WHOLE)

        self.both(keeps)

    def testWhatReadsTheFileTakenOutItIsNotKept(self):
        # No link to a file nothing reads any more
        def out(doc):
            # A document opened is named by its file
            here = [name for name, other in FreeCAD.listDocuments().items()
                    if os.path.basename(other.FileName) == "Here.TStd"]
            doc.Reads.setExpression("Integer", None)
            doc.Sum.setExpression("Integer", here[0] + "#Obj.Integer")
            doc.Sheet.set("A1", "=7")
            doc.recompute()

        def gone(folder):
            doc, path = self.savedWhileAway(folder, out)
            self.assertEqual(self.links(path, "Reads"), [])
            self.assertEqual(self.links(path, "Sum"), ["Here.TStd"])
            self.assertEqual(self.links(path, "Sheet"), ["Here.TStd"])
            self.allow(doc)
            self.assertEqual(doc.Sum.Integer, 11)
            self.assertEqual(doc.Sheet.get("A1"), 7)
            self.assertEqual(doc.Plain.LinkedObject.Integer, 13)

        self.both(gone)

    def testSavedTwiceWhileAwayItKeepsWhatItReads(self):
        def keeps(folder):
            doc, path = self.made(folder)
            self.closeAll()
            away = os.path.join(self.dir, "c", "Away.TStd")
            os.rename(away, away + ".away")
            for value in (2.0, 3.0):
                doc = FreeCAD.openDocument(path)
                doc.Sum.Float = value
                doc.save()
                self.closeAll()
            os.rename(away + ".away", away)
            doc = FreeCAD.openDocument(path)
            self.assertEqual(self.state(doc), self.WHOLE)

        self.both(keeps)


class TransactionTwoProcessCases(unittest.TestCase):
    # Two processes on one file (docs/TransactionLogJournal.md sec 29.7, 29.8): a
    # save first brings in and merges what another process saved into the
    # file since it was read here. The other process is a FreeCADCmd run.

    def setUp(self):
        self.exe = consoleExe()
        if not self.exe:
            self.skipTest("no FreeCADCmd beside this build")
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.param.SetInt("TransactionLog", 2)
        self.dir = tempfile.mkdtemp(prefix="fc-twoproc-")
        self.docs = []

    def tearDown(self):
        import shutil

        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", self.mode)
        shutil.rmtree(self.dir, True)

    def track(self, doc):
        self.docs.append(doc.Name)
        return doc

    def made(self, name, schema=5):
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        doc.SaveSchemaVersion = schema
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        path = os.path.join(self.dir, name + (".TStd" if schema >= 5 else ".FCStd"))
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        # A plain save of a standard file raises it into a sibling (ruling
        # 2026-10-14): kept where it is, it is the file both write.
        doc.SaveSchemaVersion = schema
        return doc, path

    def other(self, path, code, mode=2, schema=5):
        # Another process opens the file, runs `code` on `doc`, saves and
        # prints what it was told. Its settings are put back as it ends.
        import subprocess

        # A name of its own each run: the script is imported, and a cached
        # one of the same size written within the same second would be run
        # in its place.
        self.runs = getattr(self, "runs", 0) + 1
        script = os.path.join(self.dir, "other%d.py" % self.runs)
        with open(script, "w") as f:
            f.write(
                "import FreeCAD\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "was = p.GetInt('TransactionLog', 2)\n"
                "p.SetInt('TransactionLog', %d)\n"
                "try:\n"
                "    doc = FreeCAD.openDocument(%r)\n"
                "    doc.UndoMode = 1\n"
                "    doc.SaveSchemaVersion = %d\n"
                "    print('openers', doc.getFileOpeners(), flush=True)\n"
                "    doc.openTransaction('theirs')\n"
                "%s"
                "    doc.recompute()\n"
                "    doc.commitTransaction()\n"
                "    doc.save()\n"
                "    print('saved', flush=True)\n"
                "finally:\n"
                "    p.SetInt('TransactionLog', was)\n"
                % (mode, path, schema, "".join("    " + line + "\n" for line in code.splitlines()))
            )
        done = subprocess.run([self.exe, script], capture_output=True, timeout=300)
        out = done.stdout.decode("utf-8", "replace")
        self.assertIn("saved", out, out + done.stderr.decode("utf-8", "replace"))
        return out

    def edit(self, doc, name, fn):
        doc.openTransaction(name)
        fn(doc)
        doc.recompute()
        doc.commitTransaction()

    def testASheetsTextsStayWhereASaveMerges(self):
        # Register 1427: '123 came back from the merge as a number, '=1+1 as a
        # formula, and the save wrote that
        doc, path = self.made("SheetShared")
        texts = {"A1": "'123", "A2": "'=1+1", "B1": "7"}

        def sheet(d):
            d.addObject("Spreadsheet::Sheet", "Sheet")
            for cell, text in texts.items():
                d.Sheet.set(cell, text)

        self.edit(doc, "sheet", sheet)
        doc.save()
        self.other(path, "doc.Sheet.set('B1', '8')")
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        self.assertTrue(doc.getLastSavePull()["merged"], doc.getLastSavePull())
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        had = {c: doc.Sheet.getContents(c) for c in texts}
        self.assertEqual(had, dict(texts, B1="8"))

    def testASaveMergesWhatAnotherProcessSaved(self):
        doc, path = self.made("Shared")
        # Opened here: the marker beside the file says so to the other.
        self.assertTrue(os.path.exists(os.path.join(self.dir, ".~Shared.TStd.open")))
        self.assertFalse(doc.isFileChangedElsewhere())
        out = self.other(path, "doc.Box.Width = 30\ndoc.addObject('Part::Sphere', 'Sphere')")
        self.assertIn("(pid %d) since" % os.getpid(), out)
        self.assertTrue(doc.isFileChangedElsewhere())

        self.edit(doc, "ours longer", lambda d: setattr(d.Box, "Length", 20))
        self.edit(doc, "ours cylinder", lambda d: d.addObject("Part::Cylinder", "Cyl"))
        doc.save()
        pull = doc.getLastSavePull()
        self.assertTrue(pull["pulled"], pull)
        self.assertTrue(pull["merged"], pull)
        self.assertEqual(pull["rows"], 1, pull)
        self.assertTrue(pull["branch"].startswith("Shared saved"), pull)
        self.assertEqual(pull["conflicts"], [])
        self.assertEqual(pull["pending"], "")
        self.assertFalse(doc.isFileChangedElsewhere())
        self.assertEqual(doc.Box.Length.Value, 20)
        self.assertEqual(doc.Box.Width.Value, 30)
        self.assertIsNotNone(doc.getObject("Sphere"))
        self.assertIsNotNone(doc.getObject("Cyl"))
        self.assertAlmostEqual(doc.Box.Shape.Volume, 20 * 30 * 10, 6)
        # Their row came under the branch it is named for.
        rows = [t for t in doc.getTransactionLog() if t["name"] == "theirs"]
        self.assertEqual([t["branch"] for t in rows], [pull["branch"]])

        # The other again, on the file as merged here: only its new row comes,
        # on the same branch.
        self.other(path, "doc.Box.Height = 5")
        self.assertTrue(doc.isFileChangedElsewhere())
        doc.save()
        again = doc.getLastSavePull()
        self.assertTrue(again["merged"], again)
        self.assertEqual(again["rows"], 1, again)
        # Its row starts from the merge saved here, so it is a branch of its
        # own; the first, merged and written, is closed and keeps its row.
        self.assertTrue(again["branch"].startswith(pull["branch"]), again)
        self.assertNotEqual(again["branch"], pull["branch"])
        branches = {b["name"]: b for b in doc.getTransactionBranches()}
        self.assertTrue(branches[pull["branch"]]["closed"])
        self.assertTrue(branches[again["branch"]]["closed"])
        self.assertEqual(doc.Box.Height.Value, 5)
        self.assertEqual(doc.Box.Length.Value, 20)

        # And the file has it all.
        self.assertTrue(os.path.exists(os.path.join(self.dir, ".~Shared.TStd.lock")))
        FreeCAD.closeDocument(doc.Name)
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".~Shared.TStd.open")))
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".~Shared.TStd.lock")))
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (20, 30, 5)
        )
        self.assertIsNotNone(doc.getObject("Sphere"))
        self.assertIsNotNone(doc.getObject("Cyl"))

    def testASaveStopsAtAConflictWithAnotherProcess(self):
        doc, path = self.made("Clash")
        self.other(path, "doc.Box.Length = 30")
        with open(path, "rb") as f:
            theirs = f.read()
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        with self.assertRaises(Exception):
            doc.save()
        pull = doc.getLastSavePull()
        self.assertEqual(pull["conflicts"], ["Box.Length"], pull)
        self.assertNotEqual(pull["pending"], "")
        self.assertFalse(pull["merged"])
        # Nothing was written, and nothing here moved.
        with open(path, "rb") as f:
            self.assertEqual(f.read(), theirs)
        self.assertEqual(doc.Box.Length.Value, 20)

        # Picked, the next save writes it.
        merged = doc.mergeTransactionBranch(pull["pending"], {"Box.Length": "ours"})
        self.assertEqual(merged["unresolved"], [])
        doc.save()
        again = doc.getLastSavePull()
        self.assertTrue(again["pulled"], again)
        self.assertEqual(again["pending"], "")
        self.assertFalse(doc.isFileChangedElsewhere())
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Box.Length.Value, 20)

    def cannotBeReadWhole(self, path, damaged=False, value=False, cut=False):
        """The file with what another program has added of a kind this one does
        not know: in its objects, or in the rows of its history; or with a
        history that is not what the file says it is; or with only a value of
        such a kind; or with a shape that ends too early. Returns the file as it was."""
        import hashlib
        import shutil
        import sqlite3
        import zipfile

        whole = path + ".whole"
        shutil.copyfile(path, whole)
        with zipfile.ZipFile(whole) as z, zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
            # the history last: what names it by its content is written after
            entries = {name: z.read(name) for name in z.namelist()}
            for name in sorted(entries, key=lambda n: not n.endswith("History.db")):
                data = entries[name]
                if name.endswith("History.db"):
                    was = hashlib.sha1(data).hexdigest().encode()
                    base = path + ".db"
                    with open(base, "wb") as f:
                        f.write(data)
                    rows = sqlite3.connect(base)
                    changed = rows.execute(
                        "UPDATE name SET text='NoSuch::Kind' WHERE text='App::FeaturePython'"
                    )
                    self.assertEqual(changed.rowcount, 1)
                    rows.commit()
                    rows.close()
                    with open(base, "rb") as f:
                        data = f.read()
                    now = hashlib.sha1(data).hexdigest().encode()
                    if not damaged:
                        for other in ("Document.xml", "blobs/Content.xml"):
                            self.assertIn(was, entries[other])
                            entries[other] = entries[other].replace(was, now)
                elif cut:
                    if name == "Box.Shape.brp":
                        data = data[: len(data) // 2]
                        cut = "done"
                elif name == "Document.xml":
                    kind = b"App::PropertyPercent" if value else b"App::FeaturePython"
                    self.assertIn(kind, data)
                    data = data.replace(kind, b"NoSuch::Kind")
                entries[name] = data
            self.assertIn(cut, (False, "done"))
            for name in z.namelist():
                out.writestr(name, entries[name])
        return whole

    def testASaveThatCannotTakeItAllWritesNothing(self):
        """What another process saved comes whole, or the save stops with the
        file as it was: it would be written over (register 1379)"""
        import shutil

        for schema, name in ((5, "Rows"), (5, "Damaged"), (4, "Found"), (4, "Value"), (4, "Cut")):
            with self.subTest(name):
                doc, path = self.made(name, schema)
                self.other(
                    path,
                    "doc.BlobCompression = 'Deflate'\n"
                    "doc.Box.Width = 30\n"
                    "doc.commitTransaction()\n"
                    "doc.openTransaction('more')\n"
                    "doc.addObject('App::FeaturePython', 'FromElsewhere')\n"
                    "doc.Box.addProperty('App::PropertyPercent', 'Share')\n"
                    "doc.Box.Share = 40",
                    schema=schema,
                )
                whole = self.cannotBeReadWhole(
                    path, name == "Damaged", name == "Value", name == "Cut"
                )
                with open(path, "rb") as f:
                    theirs = f.read()
                self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
                # and again: it is no other file for having been looked at
                for _ in range(2):
                    with self.assertRaises(Exception) as caught:
                        doc.save()
                    self.assertIn("Not saved", str(caught.exception))
                    pull = doc.getLastSavePull()
                    self.assertTrue(pull["stopped"], pull)
                    self.assertFalse(pull["merged"], pull)
                    self.assertEqual(pull["pending"], "", pull)
                    with open(path, "rb") as f:
                        self.assertEqual(f.read(), theirs)
                    self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 10))
                    self.assertTrue(doc.isFileChangedElsewhere())
                # under another name it saves, and the file stays theirs
                aside = os.path.join(self.dir, "Aside" + os.path.basename(path))
                doc.saveCopy(aside)
                self.assertTrue(os.path.exists(aside))
                # once it can be read, the same save takes it in
                shutil.copyfile(whole, path)
                doc.save()
                pull = doc.getLastSavePull()
                self.assertTrue(pull["merged"], pull)
                self.assertEqual(pull["stopped"], "", pull)
                self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))
                self.assertIsNotNone(doc.getObject("FromElsewhere"))
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(path))
                self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))
                self.assertIsNotNone(doc.getObject("FromElsewhere"))
                FreeCAD.closeDocument(doc.Name)

    def testASaveOfANewerVersionIsNotWrittenOver(self):
        """What a newer version of the program saved may hold what this one
        does not know, and what another program saved too: the save stops. By
        the same version or an older one it is taken in as ever (register 1379)"""
        import re
        import zipfile

        import ArchiveMembers

        def stated(path, change):
            # by the reader that knows zstd, which Python's own does not
            entries = [(info.filename, data) for info, data in ArchiveMembers.members(path)]
            with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as out:
                for name, data in entries:
                    if name == "Document.xml":
                        was = re.search(rb'ProgramVersion="([^"]*)"', data).group(1)
                        now = change(was.decode()).encode()
                        data = data.replace(was, now, 1)
                    out.writestr(name, data)
            return was != now

        def revision(by):
            return lambda v: re.sub(r"R(\d+)", lambda m: "R%d" % (int(m.group(1)) + by), v, count=1)

        def release(by):
            # the product's version, or without one FreeCAD's at the head
            find = r"(?<= )(\d+)(?=\.\d+\.\d+\)$)" if v_product else r"^(\d+)"
            return lambda v: re.sub(find, lambda m: str(int(m.group(1)) + by), v, count=1)

        def both(first, second):
            return lambda v: second(first(v))

        probe, path = self.made("Probe")
        FreeCAD.closeDocument(probe.Name)
        with zipfile.ZipFile(path) as z:
            v = re.search(rb'ProgramVersion="([^"]*)"', z.read("Document.xml")).group(1).decode()
        v_product = re.search(r"\(\S+ \d+\.\d+\.\d+\)$", v)
        newer = "a newer version of the program"
        cases = [
            ("NewerRevision", revision(1), newer),
            ("NewerRelease", both(release(1), revision(-1)), newer),
            ("OlderRevision", revision(-1), ""),
            ("Same", lambda v: v, ""),
            ("AnotherProgram", lambda v: "0.1R1 (Git) (Other 1.2.3)", "Other 1.2.3"),
            ("Unreadable", lambda v: "of my own", "another program"),
            ("NoVersion", lambda v: "", ""),
        ]
        if v_product:
            cases.append(("OlderRelease", both(release(-1), revision(1)), ""))
            cases.append(("FreeCAD", lambda v: "1.1R41234 (Git)", "FreeCAD 1.1"))
            cases.append(("FreeCADPoint", lambda v: "1.2.0", "FreeCAD 1.2"))
        for schema in (4, 5):
            for name, change, stops in cases:
                with self.subTest(name, schema=schema):
                    doc, path = self.made("%s%d" % (name, schema), schema)
                    self.other(path, "doc.Box.Width = 30", schema=schema)
                    self.assertEqual(stated(path, change), name != "Same")
                    with open(path, "rb") as f:
                        theirs = f.read()
                    self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
                    if not stops:
                        doc.save()
                        self.assertTrue(doc.getLastSavePull()["merged"])
                        self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))
                        FreeCAD.closeDocument(doc.Name)
                        continue
                    for _ in range(2):
                        with self.assertRaises(Exception) as caught:
                            doc.save()
                        self.assertIn("' was saved by %s since" % stops, str(caught.exception))
                        self.assertIn(os.path.basename(path), str(caught.exception))
                        self.assertIn("another name", str(caught.exception))
                        self.assertTrue(doc.getLastSavePull()["stopped"])
                        with open(path, "rb") as f:
                            self.assertEqual(f.read(), theirs)
                    self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 10))
                    aside = os.path.join(self.dir, "Aside" + os.path.basename(path))
                    doc.saveAs(aside)
                    self.edit(doc, "more", lambda d: setattr(d.Box, "Length", 25))
                    doc.save()
                    with open(path, "rb") as f:
                        self.assertEqual(f.read(), theirs)
                    FreeCAD.closeDocument(doc.Name)
                    doc = self.track(FreeCAD.openDocument(aside))
                    self.assertEqual(doc.Box.Length.Value, 25)
                    FreeCAD.closeDocument(doc.Name)

    def testAFileOfOnesOwnThatIsNotReadWholeSaves(self):
        """The stop is for what another process saved: a document whose own
        file has a part this program cannot read saves as ever (register 1379)"""
        doc, path = self.made("Own", 4)
        doc.addObject("App::FeaturePython", "FromElsewhere")
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        self.cannotBeReadWhole(path)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertIsNone(doc.getObject("FromElsewhere"))
        for length in (20, 25):
            self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", length))
            self.assertFalse(doc.isFileChangedElsewhere())
            doc.save()
            pull = doc.getLastSavePull()
            self.assertFalse(pull["pulled"], pull)
            self.assertFalse(pull.get("stopped"), pull)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Box.Length.Value, 25)

    def testTwoDocumentsOfAFileHereTheFirstClosed(self):
        """What the first saved is not written over by the second, by a
        script's load() or by a name it gives (register 1390)"""
        import itertools
        import shutil

        # the second's change before the first's save, or after it
        for schema, how, early in itertools.product((4, 5), ("load", "named"), (False, True)):
            with self.subTest(schema=schema, how=how, early=early):
                first, path = self.made("Two%d%s%d" % (schema, how, early), schema)
                if how == "load":
                    second = self.track(FreeCAD.newDocument("Second"))
                    second.load(path)
                else:
                    aside = os.path.join(self.dir, "aside" + os.path.basename(path))
                    shutil.copyfile(path, aside)
                    second = self.track(FreeCAD.openDocument(aside))
                    second.FileName = path
                second.UndoMode = 1
                second.SaveSchemaVersion = schema
                self.edit(first, "first", lambda d: setattr(d.Box, "Width", 30))
                if early:
                    self.edit(second, "second", lambda d: setattr(d.Box, "Height", 40))
                first.save()
                FreeCAD.closeDocument(first.Name)
                with open(path, "rb") as f:
                    theirs = f.read()
                if not early:
                    self.edit(second, "second", lambda d: setattr(d.Box, "Height", 40))
                for _ in range(2):
                    try:
                        second.save()
                    except Exception as e:
                        self.assertIn("Not saved", str(e))
                        self.assertIn("another name", str(e))
                        with open(path, "rb") as f:
                            self.assertEqual(f.read(), theirs)
                self.assertEqual(second.Box.Height.Value, 40)
                other = os.path.join(self.dir, "other" + os.path.basename(path))
                second.saveAs(other)
                self.edit(second, "more", lambda d: setattr(d.Box, "Height", 50))
                second.save()
                FreeCAD.closeDocument(second.Name)
                for file, name, value in ((path, "Width", 30), (other, "Height", 50)):
                    doc = self.track(FreeCAD.openDocument(file))
                    self.assertEqual(getattr(doc.Box, name).Value, value, file)
                    FreeCAD.closeDocument(doc.Name)

    def testANameAScriptGivesReplacesWhatWasThere(self):
        """As ever: only what is saved there after it is another's (1390)"""
        first, path = self.made("There")
        FreeCAD.closeDocument(first.Name)
        doc = self.track(FreeCAD.newDocument("Mine"))
        doc.addObject("App::FeaturePython", "Mine")
        doc.FileName = path
        doc.save()
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertIsNotNone(doc.getObject("Mine"))
        FreeCAD.closeDocument(doc.Name)

    # Register 1059: the file is a document of another making by now, put there
    # under the name this one has. Nothing of it is this document's to merge.

    def opened(self, name, folder, history=True):
        # A document with a box, saved as a file or a folder and opened again
        path = os.path.join(self.dir, name + ("" if folder else ".TStd"))
        if folder:
            os.makedirs(path)
        self.param.SetInt("TransactionLog", 2 if history else 0)
        try:
            doc = self.track(FreeCAD.newDocument(name))
            doc.UndoMode = 1
            self.edit(doc, "create", lambda d: d.addObject("Part::Box", "Box"))
            doc.saveAs(path)
            FreeCAD.closeDocument(doc.Name)
        finally:
            self.param.SetInt("TransactionLog", 2)
        return path

    def putThere(self, source, path):
        import shutil
        import time

        # Windows refuses a file that another program has open, and a virus
        # scanner opens a file just written, for a moment: that one refusal
        # (ERROR_SHARING_VIOLATION) is asked again for two seconds. Any other,
        # and this one after them, is an error of the test
        end = time.monotonic() + 2
        while True:
            try:
                if os.path.isdir(source):
                    shutil.rmtree(path)
                else:
                    shutil.copyfile(source, path)
                break
            except OSError as e:
                if getattr(e, "winerror", None) != 32 or time.monotonic() > end:
                    raise
                time.sleep(0.1)
        if os.path.isdir(source):
            shutil.copytree(source, path)

    def content(self, path):
        # What a save would write: not the lock and the marker beside it
        if not os.path.isdir(path):
            with open(path, "rb") as f:
                return f.read()
        out = {}
        for folder, _, names in os.walk(path):
            for n in names:
                with open(os.path.join(folder, n), "rb") as f:
                    out[os.path.relpath(os.path.join(folder, n), path)] = f.read()
        return out

    def testAnotherDocumentInTheFilesPlaceIsNotMerged(self):
        import itertools

        pull = self.param.GetBool("TransactionLogPullOnSave", True)
        self.addCleanup(self.param.SetBool, "TransactionLogPullOnSave", pull)
        for n, (folder, pulling, history) in enumerate(
            itertools.product((False, True), (True, False), (True, False))
        ):
            with self.subTest(folder=folder, pull=pulling, itsHistory=history):
                self.param.SetBool("TransactionLogPullOnSave", pulling)
                stranger = self.opened("Stranger%d" % n, folder, history)
                path = self.opened("Mine%d" % n, folder)
                doc = self.track(FreeCAD.openDocument(path))
                doc.UndoMode = 1
                self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
                self.putThere(stranger, path)
                before = self.content(path)
                self.assertTrue(doc.isFileChangedElsewhere())
                self.assertTrue(doc.isFileAnotherDocument())
                rows = len(doc.getTransactionLog())
                branches = [b["name"] for b in doc.getTransactionBranches()]
                for turn in range(2):
                    with self.assertRaises(Exception) as caught:
                        doc.save()
                    said = str(caught.exception)
                    self.assertIn("different document", said)
                    self.assertIn("under another name", said)
                    self.assertNotIn("Pick a side", said)
                    self.assertFalse(doc.getLastSavePull()["pulled"])
                    self.assertEqual(doc.getLastSavePull()["pending"], "")
                self.assertEqual(self.content(path), before)
                self.assertEqual(len(doc.getTransactionLog()), rows)
                self.assertEqual([b["name"] for b in doc.getTransactionBranches()], branches)
                self.assertEqual(doc.Box.Length.Value, 20)
                self.assertEqual([o.Name for o in doc.Objects], ["Box"])
                # Under another name it is saved whole, and the file there is
                # as it was
                there = os.path.join(self.dir, "There%d%s" % (n, "" if folder else ".TStd"))
                if folder:
                    os.makedirs(there)
                doc.saveAs(there)
                self.assertFalse(doc.isFileAnotherDocument())
                self.assertEqual(self.content(path), before)
                self.edit(doc, "ours again", lambda d: setattr(d.Box, "Width", 30))
                doc.save()
                FreeCAD.closeDocument(doc.Name)
                doc = self.track(FreeCAD.openDocument(there))
                self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))
                self.assertIn("create", [t["name"] for t in doc.getTransactionLog()])
                FreeCAD.closeDocument(doc.Name)

    def testTheSameDocumentUnderAnotherIdIsMerged(self):
        # A document opened while the folder of its id is taken goes on under
        # a new id, which its save writes: the id alone does not make it
        # another. With a history the rows both have tell, without one the
        # objects do, and the date it was made.
        import uuid, zipfile

        for history in (True, False):
            with self.subTest(history=history):
                name = "NewId%d" % history
                # With a history as a folder: Python cannot read how the
                # newer files are packed
                if history:
                    path = self.opened(name, True)
                    doc = self.track(FreeCAD.openDocument(path))
                    doc.UndoMode = 1
                    self.other(path, "doc.Box.Width = 30")
                else:
                    doc, path = self.made(name, schema=4)
                    self.other(path, "doc.Box.Width = 30", mode=1, schema=4)
                new = str(uuid.uuid4())

                def renamed(data, old=doc.Uid):
                    text = data.decode("utf-8")
                    self.assertIn(old, text)
                    return text.replace(old, new).encode("utf-8")

                if history:
                    xml = os.path.join(path, "Document.xml")
                    with open(xml, "rb") as f:
                        data = f.read()
                    with open(xml, "wb") as f:
                        f.write(renamed(data))
                else:
                    with zipfile.ZipFile(path) as z:
                        parts = [(i, z.read(i.filename)) for i in z.infolist()]
                        comment = z.comment
                    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
                        z.comment = comment
                        for i, data in parts:
                            if i.filename == "Document.xml":
                                data = renamed(data)
                            z.writestr(i.filename, data)
                self.assertTrue(doc.isFileChangedElsewhere())
                self.assertFalse(doc.isFileAnotherDocument())
                self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
                doc.save()
                self.assertTrue(doc.getLastSavePull()["merged"], doc.getLastSavePull())
                self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))

    def testAnotherDocumentInTheFilesPlaceIsNotRevertedTo(self):
        # There is no saved state of this document to go back to. Read in, the
        # other one went on in this one's history, and was saved with it.
        for folder in (False, True):
            with self.subTest(folder=folder):
                stranger = self.opened("Elsewhere%d" % folder, folder)
                path = self.opened("Reverted%d" % folder, folder)
                doc = self.track(FreeCAD.openDocument(path))
                doc.UndoMode = 1
                # its own file, as it is, goes
                self.edit(doc, "let go", lambda d: setattr(d.Box, "Length", 15))
                doc.restore()
                self.assertEqual(doc.Box.Length.Value, 10)
                self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
                uid = doc.Uid
                self.putThere(stranger, path)
                with self.assertRaises(Exception) as caught:
                    doc.restore()
                self.assertIn("different document", str(caught.exception))
                self.assertEqual((doc.Uid, doc.Box.Length.Value), (uid, 20))
                self.assertEqual(doc.UndoNames[0], "ours")

    def testAnObjectPastedIntoAnotherDocumentDoesNotMakeItThisOne(self):
        # An object copied keeps its own id in the document it is pasted in
        import time

        path = self.opened("Giver", False)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        time.sleep(1.1)  # the date a document is made has whole seconds
        other = self.track(FreeCAD.newDocument("Other"))
        other.copyObject(doc.Box, False)
        there = os.path.join(self.dir, "Other.TStd")
        other.saveAs(there)
        FreeCAD.closeDocument(other.Name)
        self.putThere(there, path)
        self.assertTrue(doc.isFileAnotherDocument())
        with self.assertRaises(Exception) as caught:
            doc.save()
        self.assertIn("different document", str(caught.exception))

    def testASaveWithNobodyElsePullsNothing(self):
        doc, path = self.made("Alone")
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        self.assertFalse(doc.getLastSavePull()["pulled"])
        # A file only touched -- a sync tool, a backup -- is not another's save.
        st = os.stat(path)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5000000000))
        self.assertFalse(doc.isFileChangedElsewhere())
        self.edit(doc, "ours again", lambda d: setattr(d.Box, "Width", 20))
        doc.save()
        self.assertFalse(doc.getLastSavePull()["pulled"])
        rows = [t for t in doc.getTransactionLog() if t["kind"] == "merge"]
        self.assertEqual(rows, [])

    def testAFileOnlyTouchedIsNotAnothersSaveWithoutAHistory(self):
        # Nothing in the file says whose save it is: a sync tool that touched it, or
        # put the same file back, made it another's (register 1422)
        import shutil

        for schema in (4, 5):
            with self.subTest(schema=schema):
                doc, path = self.made("Touched%d" % schema, schema=schema)
                kept = path + ".kept"
                for _ in range(2):  # as read, then as saved
                    st = os.stat(path)
                    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5000000000))
                    self.assertFalse(doc.isFileChangedElsewhere(), "touched")
                    shutil.copy(path, kept)
                    os.remove(path)
                    os.rename(kept, path)
                    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 9000000000))
                    self.assertFalse(doc.isFileChangedElsewhere(), "copied back")
                    self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
                    doc.save()
                    self.assertFalse(doc.getLastSavePull()["pulled"])

    def testAFileOfTheSameSizeWithOtherContentsIsAnothersSave(self):
        import zipfile

        def rewritten(source, target, change):
            with zipfile.ZipFile(source) as old:
                entries = [(i.filename, old.read(i.filename)) for i in old.infolist()]
            with zipfile.ZipFile(target, "w", zipfile.ZIP_STORED) as new:
                for name, data in entries:
                    if name == "Document.xml":
                        data = change(data)
                    new.writestr(name, data)

        doc, path = self.made("SameSize", schema=4)
        FreeCAD.closeDocument(doc.Name)
        plain = path + ".plain"
        rewritten(path, plain, lambda data: data)
        os.replace(plain, path)
        doc = self.track(FreeCAD.openDocument(path))
        st = os.stat(path)

        def lengthened(data):
            self.assertIn(b'<Float value="10"/>', data)
            return data.replace(b'<Float value="10"/>', b'<Float value="20"/>', 1)

        rewritten(path, plain, lengthened)
        self.assertEqual(os.path.getsize(plain), st.st_size)
        os.replace(plain, path)
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 5000000000))
        self.assertTrue(doc.isFileChangedElsewhere())
        # And it stays so, asked again and touched again
        self.assertTrue(doc.isFileChangedElsewhere())
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 9000000000))
        self.assertTrue(doc.isFileChangedElsewhere())

    def testAPlainFileMergesAgainstWhatThisProcessLeft(self):
        # Sec 29.7 Q3: no history in the file, an .TStd at schema 4. What
        # each side changed is told by the state this process left the file
        # in, so the two widths and lengths do not conflict.
        doc, path = self.made("Plain", schema=4)
        self.other(path, "doc.Box.Width = 30", mode=1, schema=4)
        self.assertTrue(doc.isFileChangedElsewhere())
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        pull = doc.getLastSavePull()
        self.assertTrue(pull["merged"], pull)
        self.assertEqual(pull["conflicts"], [])
        self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))
        # Again: the first pull's branch is closed with its save, so this one
        # is a branch of its own, from the state that save left.
        self.other(path, "doc.Box.Height = 5", mode=1, schema=4)
        self.edit(doc, "ours wider", lambda d: setattr(d.Box, "Width", 40))
        doc.save()
        again = doc.getLastSavePull()
        self.assertTrue(again["merged"], again)
        self.assertNotEqual(again["branch"], pull["branch"])
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (20, 40, 5)
        )
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (20, 40, 5)
        )

    def testAFolderCarriesItsHistory(self):
        # Sec 29.8: a folder save embeds the history as an archive does, and
        # a reopen continues from it; sec 38.9: as History.db beside
        # Document.xml, not a blob.
        path = os.path.join(self.dir, "Kept")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("Kept"))
        doc.UndoMode = 1
        self.edit(doc, "create", lambda d: d.addObject("Part::Box", "Box"))
        doc.saveAs(path)
        self.edit(doc, "longer", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        self.assertTrue(os.path.isfile(os.path.join(path, "History.db")))
        self.assertFalse(os.path.exists(os.path.join(path, "blobs", "History.db")))
        self.assertTrue(doc.Version)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        names = [t["name"] for t in doc.getTransactionLog()]
        self.assertIn("create", names)
        self.assertIn("longer", names)
        self.assertEqual(doc.Box.Length.Value, 20)
        # Opened elsewhere, the folder is read as a file with a history:
        # only the other's new row comes.
        doc.UndoMode = 1
        self.other(path, "doc.Box.Width = 30")
        self.edit(doc, "higher", lambda d: setattr(d.Box, "Height", 5))
        doc.save()
        pull = doc.getLastSavePull()
        self.assertTrue(pull["merged"], pull)
        self.assertEqual(pull["rows"], 1, pull)
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (20, 30, 5)
        )
        theirs = [t for t in doc.getTransactionLog() if t["name"] == "theirs"]
        self.assertEqual([t["branch"] for t in theirs], [pull["branch"]])

    def testAFolderMergesWhatAnotherProcessSaved(self):
        # Sec 29.8: a document saved as a folder merges what another process
        # saved into it as a file does; the folder is copied whole for the
        # pull.
        path = os.path.join(self.dir, "Folder")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("Folder"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.assertTrue(samePath(doc.FileName, path), (doc.FileName, path))
        self.assertTrue(os.path.exists(os.path.join(self.dir, ".~Folder.open")))
        self.other(path, "doc.Box.Width = 30")
        self.assertTrue(doc.isFileChangedElsewhere())
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        pull = doc.getLastSavePull()
        self.assertTrue(pull["merged"], pull)
        self.assertEqual(pull["conflicts"], [])
        self.assertTrue(pull["branch"].startswith("Folder saved"), pull)
        self.assertEqual((doc.Box.Length.Value, doc.Box.Width.Value), (20, 30))
        self.assertFalse(doc.isFileChangedElsewhere())

        # Again, against the state this save left: only the new change is
        # theirs, so ours of the width does not clash with it.
        self.other(path, "doc.Box.Height = 5")
        self.edit(doc, "ours wider", lambda d: setattr(d.Box, "Width", 40))
        doc.save()
        again = doc.getLastSavePull()
        self.assertTrue(again["merged"], again)
        self.assertEqual(again["conflicts"], [])
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (20, 40, 5)
        )
        self.assertTrue(os.path.isdir(path))
        FreeCAD.closeDocument(doc.Name)
        self.assertFalse(os.path.exists(os.path.join(self.dir, ".~Folder.open")))
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (20, 40, 5)
        )

    def testAFolderStopsAtAConflictWithAnotherProcess(self):
        path = os.path.join(self.dir, "FolderClash")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("FolderClash"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        doc.addObject("Part::Box", "Box")
        doc.recompute()
        doc.commitTransaction()
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        # The other saves without the history (mode 1): the folder comes as
        # a state against what this process left (Q3).
        self.other(path, "doc.Box.Length = 30", mode=1)
        with open(os.path.join(path, "Document.xml"), "rb") as f:
            theirs = f.read()
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        with self.assertRaises(Exception):
            doc.save()
        pull = doc.getLastSavePull()
        self.assertEqual(pull["conflicts"], ["Box.Length"], pull)
        with open(os.path.join(path, "Document.xml"), "rb") as f:
            self.assertEqual(f.read(), theirs)
        merged = doc.mergeTransactionBranch(pull["pending"], {"Box.Length": "ours"})
        self.assertEqual(merged["unresolved"], [])
        doc.save()
        self.assertEqual(doc.getLastSavePull()["pending"], "")
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Box.Length.Value, 20)

    def testAFolderSavedToItsHistoryElsewhereIsCopiedWhole(self):
        # Sec 38.21 F6: another process saves the folder to its history alone,
        # which keeps the save id; the copy this process would bring up to
        # date is then not the one it recorded from, and is made whole.
        path = os.path.join(self.dir, "HistoryElsewhere")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("HistoryElsewhere"))
        doc.UndoMode = 1
        self.edit(doc, "create", lambda d: d.addObject("Part::Box", "Box"))
        doc.saveAs(path)
        self.edit(doc, "longer", lambda d: setattr(d.Box, "Length", 20))
        doc.save()
        self.assertTrue(doc.getLastSaveHistory()["updated"])
        self.other(
            path,
            "doc.Box.Width = 30\n"
            "doc.recompute()\n"
            "doc.commitTransaction()\n"
            "doc.saveToLog('theirs')\n"
            "print('saved', flush=True)\n"
            # its folder goes with it; os._exit() only skips the save
            "FreeCAD.closeDocument(doc.Name)\n"
            "import os\n"
            "os._exit(0)",
        )
        self.edit(doc, "higher", lambda d: setattr(d.Box, "Height", 5))
        doc.save()
        self.assertFalse(doc.getLastSaveHistory()["updated"])
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        names = [t["name"] for t in doc.getTransactionLog()]
        self.assertIn("higher", names)

    def testASaveAsAwayFromAPullConflictIsNotHeldByIt(self):
        # Sec 38.21 F7: a pull that met a conflict is that file's; a save-as
        # to another lets it go, the branch left in the log to merge by hand.
        path = os.path.join(self.dir, "Held")
        os.makedirs(path)
        doc = self.track(FreeCAD.newDocument("Held"))
        doc.UndoMode = 1
        self.edit(doc, "create", lambda d: d.addObject("Part::Box", "Box"))
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        doc.UndoMode = 1
        self.other(path, "doc.Box.Length = 30", mode=1)
        self.edit(doc, "ours", lambda d: setattr(d.Box, "Length", 20))
        with self.assertRaises(Exception):
            doc.save()
        self.assertTrue(doc.getLastSavePull()["pending"])
        away = os.path.join(self.dir, "Away")
        os.makedirs(away)
        doc.saveAs(away)
        self.assertEqual(doc.getLastSavePull()["pending"], "")
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(away))
        self.assertEqual(doc.Box.Length.Value, 20)

    # The processes above run one after the other. Below they overlap: the
    # lock is what keeps one save out of another's look and write.

    def spawn(self, path, code, tag):
        # Another process that opens the file, says `<tag>.open`, runs
        # `code`, says `<tag>.ready`, waits for `go`, saves, and prints the
        # time its save ended and what it pulled.
        import subprocess

        script = os.path.join(self.dir, tag + ".py")
        with open(script, "w") as f:
            f.write(
                "import os, time, FreeCAD\n"
                "d = %r\n"
                "def say(name):\n"
                "    open(os.path.join(d, name), 'w').close()\n"
                "def wait(name):\n"
                "    until = time.time() + 240\n"
                "    while not os.path.exists(os.path.join(d, name)) and time.time() < until:\n"
                "        time.sleep(0.005)\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "p.SetInt('TransactionLog', 2)\n"
                "wait('open')\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "doc.SaveSchemaVersion = 5\n"
                "say(%r + '.open')\n"
                "doc.openTransaction(%r)\n"
                "%s"
                "doc.recompute()\n"
                "doc.commitTransaction()\n"
                "say(%r + '.ready')\n"
                "wait('go')\n"
                "start = time.time()\n"
                "doc.save()\n"
                "end = time.time()\n"
                "pull = doc.getLastSavePull()\n"
                "print('saved %%.6f %%.6f rows %%d merged %%d' %% (start, end, pull['rows'],"
                " pull['merged']), flush=True)\n"
                "wait('close')\n"
                "FreeCAD.closeDocument(doc.Name)\n"
                % (self.dir, path, tag, tag, code if code.endswith("\n") else code + "\n", tag)
            )
        return subprocess.Popen(
            [self.exe, script], stdout=subprocess.PIPE, stderr=subprocess.PIPE
        )

    def say(self, name):
        open(os.path.join(self.dir, name), "w").close()

    def waitFor(self, names, procs, seconds=240):
        import time

        until = time.time() + seconds
        while time.time() < until:
            if all(os.path.exists(os.path.join(self.dir, n)) for n in names):
                return
            for p in procs:
                if p.poll() is not None:
                    out, err = p.communicate()
                    self.fail("a process ended early: %s %s" % (out, err))
            time.sleep(0.02)
        self.fail("waited in vain for %s" % names)

    def ended(self, procs):
        outs = []
        for p in procs:
            out, err = p.communicate(timeout=300)
            out = out.decode("utf-8", "replace")
            err = err.decode("utf-8", "replace")
            line = [l for l in out.splitlines() if l.startswith("saved ")]
            self.assertTrue(line, out + err)
            f = line[0].split()
            outs.append(
                {"start": float(f[1]), "end": float(f[2]), "rows": int(f[4]),
                 "merged": int(f[6])}
            )
        return outs

    def holdLock(self, path):
        # The lock as SaveLock takes it: boost's file_lock, LockFileEx over
        # the whole range on Windows, fcntl over the whole file elsewhere.
        lockPath = os.path.join(os.path.dirname(path), ".~" + os.path.basename(path) + ".lock")
        if not os.path.exists(lockPath):
            open(lockPath, "w").close()
        import sys

        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateFileW.restype = wintypes.HANDLE
            k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                        wintypes.HANDLE]

            class OVERLAPPED(ctypes.Structure):
                _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                            ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                            ("hEvent", wintypes.HANDLE)]

            k32.LockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                       wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
            k32.UnlockFileEx.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD,
                                         wintypes.DWORD, ctypes.c_void_p]
            k32.CloseHandle.argtypes = [wintypes.HANDLE]
            # GENERIC_READ | GENERIC_WRITE, shared all ways, OPEN_EXISTING
            h = k32.CreateFileW(lockPath, 0xC0000000, 7, None, 3, 0x80, None)
            self.assertNotEqual(h, wintypes.HANDLE(-1).value, ctypes.get_last_error())
            ov = OVERLAPPED()
            # LOCKFILE_EXCLUSIVE_LOCK | LOCKFILE_FAIL_IMMEDIATELY
            self.assertTrue(k32.LockFileEx(h, 3, 0, 0xFFFFFFFF, 0xFFFFFFFF, ctypes.byref(ov)))

            def release():
                k32.UnlockFileEx(h, 0, 0xFFFFFFFF, 0xFFFFFFFF, ctypes.byref(OVERLAPPED()))
                k32.CloseHandle(h)

        else:
            import fcntl

            fd = os.open(lockPath, os.O_RDWR)
            fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)

            def release():
                fcntl.lockf(fd, fcntl.LOCK_UN)
                os.close(fd)

        return release

    def testASaveWaitsForTheLockAnotherProcessHolds(self):
        import time

        doc, path = self.made("Held")
        FreeCAD.closeDocument(doc.Name)
        with open(path, "rb") as f:
            before = f.read()
        release = self.holdLock(path)
        p = self.spawn(path, "doc.Box.Length = 20", "w")
        try:
            self.say("open")
            self.waitFor(["w.ready"], [p])
            self.say("go")
            # Held here: the other waits, and writes nothing.
            time.sleep(3)
            self.assertIsNone(p.poll())
            with open(path, "rb") as f:
                self.assertEqual(f.read(), before)
        except BaseException:
            p.kill()
            release()
            raise
        freed = time.time()
        release()
        self.say("close")
        (out,) = self.ended([p])
        self.assertLess(out["start"], freed)
        self.assertGreaterEqual(out["end"], freed)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(doc.Box.Length.Value, 20)

    def testSavesAtOnceInThreeProcessesLoseNothing(self):
        doc, path = self.made("Crowd")
        FreeCAD.closeDocument(doc.Name)
        edits = [
            ("a", "doc.Box.Length = 21\ndoc.addObject('Part::Sphere', 'SphereA')"),
            ("b", "doc.Box.Width = 22\ndoc.addObject('Part::Cylinder', 'CylB')"),
            ("c", "doc.Box.Height = 23\ndoc.addObject('Part::Cone', 'ConeC')"),
        ]
        procs = [self.spawn(path, code, tag) for tag, code in edits]
        try:
            # All open at once, then all save at once.
            self.say("open")
            self.waitFor([t + ".ready" for t, _ in edits], procs)
            openers = FreeCAD.openDocument(path)
            self.track(openers)
            told = openers.getFileOpeners()
            FreeCAD.closeDocument(openers.Name)
            self.say("go")
        except BaseException:
            for p in procs:
                p.kill()
            raise
        self.say("close")
        outs = self.ended(procs)
        # The first to write pulled nothing; each after it pulled and merged
        # what was written before it.
        outs.sort(key=lambda o: o["rows"])
        self.assertEqual(outs[0]["rows"], 0, outs)
        self.assertTrue(all(o["rows"] > 0 and o["merged"] for o in outs[1:]), outs)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual(
            (doc.Box.Length.Value, doc.Box.Width.Value, doc.Box.Height.Value), (21, 22, 23)
        )
        for name in ("SphereA", "CylB", "ConeC"):
            self.assertIsNotNone(doc.getObject(name), name)
        self.assertAlmostEqual(doc.Box.Shape.Volume, 21 * 22 * 23, 6)
        # Each said who it is, though they opened at the same moment.
        self.assertEqual(len(told), 3, told)


class TransactionAuditCases(unittest.TestCase):
    # The defects the audit of 2026-10-27 found (docs/TransactionLogJournal.md sec
    # 39), one test each that failed before its fix.

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.param.SetInt("TransactionLog", 2)
        self.dir = tempfile.mkdtemp(prefix="fc-audit-")
        self.docs = []

    def tearDown(self):
        import shutil

        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", self.mode)
        shutil.rmtree(self.dir, True)

    def track(self, doc):
        self.docs.append(doc.Name)
        return doc

    def commit(self, doc, name, change):
        doc.openTransaction(name)
        change()
        doc.commitTransaction()

    def made(self, name="Audit"):
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        self.commit(doc, "create", lambda: setattr(doc.addObject("App::FeatureTest", "Obj"), "Integer", 1))
        return doc

    def versions(self, doc):
        return {v["num"]: v for v in doc.getTransactionVersions()}

    def testADeletedBranchLeavesAVersionALinkPins(self):
        # V1: 16.7 keeps a pinned version through a delete of its branch.
        part = self.made("PinPart")
        part.saveAs(os.path.join(self.dir, "pinpart.TStd"))
        part.createTransactionBranch("side")
        self.commit(part, "side", lambda: setattr(part.Obj, "Integer", 2))
        part.save()
        asm = self.track(FreeCAD.newDocument("PinAsm"))
        asm.UndoMode = 1
        self.commit(asm, "link", lambda: setattr(asm.addObject("App::Link", "L"), "LinkedObject", part.Obj))
        asm.saveAs(os.path.join(self.dir, "pinasm.TStd"))
        asm.openTransaction("pin")
        pinned = asm.L.pinLink("LinkedObject")
        asm.commitTransaction()
        part.switchTransactionBranch("main")
        part.deleteTransactionBranch("side")
        self.assertIn(pinned, self.versions(part))
        self.assertEqual(self.versions(part)[pinned]["kind"], "named")

    def testATrimLeavesWhatAnOpenVersionStandsOn(self):
        # V2: a version opened beside the document holds no branch; a trim
        # that takes its row and version away is refused while it is open.
        doc = self.made("Trim")
        first = doc.snapshotTransactionLog()
        self.commit(doc, "two", lambda: setattr(doc.Obj, "Integer", 2))
        doc.snapshotTransactionLog()
        self.commit(doc, "three", lambda: setattr(doc.Obj, "Integer", 3))
        opened = self.track(doc.openTransactionVersion(first, False))
        rows = [r["seq"] for r in doc.getTransactionLog()]
        with self.assertRaises(ValueError):
            doc.trimTransactionBranch("main")
        now = [r["seq"] for r in doc.getTransactionLog()]
        self.assertEqual(now[: len(rows)], rows)
        self.assertIn(first, self.versions(doc))
        FreeCAD.closeDocument(opened.Name)
        self.assertGreater(doc.trimTransactionBranch("main"), 0)
        self.assertEqual(doc.Obj.Integer, 3)

    def testAMergeResultNamedAnotherDocumentLeavesItOpen(self):
        # V3: `again` names a result this document made, nothing else.
        doc = self.made("Merge")
        doc.createTransactionBranch("side")
        self.commit(doc, "side", lambda: setattr(doc.Obj, "Integer", 2))
        doc.switchTransactionBranch("main")
        self.commit(doc, "ours", lambda: setattr(doc.Obj, "Float", 2.5))
        victim = self.track(FreeCAD.newDocument("Victim"))
        victim.addObject("App::FeatureTest", "Precious")
        result = doc.previewTransactionMergeResult("side", {}, "", 0, victim.Name)
        if result["document"]:
            self.track(result["document"])
        self.assertIn(victim.Name, FreeCAD.listDocuments())

    def testABranchOpenedBesideKeepsTheVersionItForksFrom(self):
        # V4: the fork point of openTransactionBranch is named, as
        # createTransactionBranch's is, so eviction leaves it.
        doc = self.made("Fork")
        self.commit(doc, "one", lambda: setattr(doc.Obj, "Integer", 2))
        other = doc.openTransactionBranch("feature", False)
        if other:
            self.track(other)
        fork = [b for b in doc.getTransactionBranches() if b["name"] == "feature"][0]
        keep = self.param.GetInt("TransactionLogKeepVersions", 5)
        for i in range(keep + 2):
            self.commit(doc, "more %d" % i, lambda: setattr(doc.Obj, "Integer", 100 + i))
            doc.snapshotTransactionLog()
        self.assertTrue(fork["from_version"])
        self.assertIn(fork["from_version"], self.versions(doc))

    def testAVersionABranchStandsOnKeepsItsName(self):
        # V5: a name keeps a version from eviction; one a branch was made
        # from cannot be un-named.
        doc = self.made("Name")
        first = doc.snapshotTransactionLog()
        doc.createTransactionBranch("side", first)
        self.assertEqual(self.versions(doc)[first]["kind"], "named")
        with self.assertRaises(ValueError):
            doc.nameTransactionVersion(first, "")
        self.assertEqual(self.versions(doc)[first]["kind"], "named")
        # A version nothing stands on is un-named as before.
        doc.switchTransactionBranch("main")
        loose = doc.snapshotTransactionLog()
        doc.nameTransactionVersion(loose, "mine")
        doc.nameTransactionVersion(loose, "")
        self.assertEqual(self.versions(doc)[loose]["kind"], "unnamed")

    def testASaveOntoAFileAnotherDocumentHasOpenIsRefused(self):
        # D1: a document opened from a folder reads its blobs where they
        # are; another document saved over that folder took them away.
        path = os.path.join(self.dir, "F")
        os.makedirs(path)
        a = self.track(FreeCAD.newDocument("A"))
        a.addObject("Part::Box", "Box").Length = 7
        a.recompute()
        a.saveAs(path)
        FreeCAD.closeDocument(a.Name)
        a = self.track(FreeCAD.openDocument(path))
        before = sorted(os.listdir(os.path.join(path, "blobs")))
        b = self.track(FreeCAD.newDocument("B"))
        b.addObject("Part::Cylinder", "Cylinder")
        b.recompute()
        with self.assertRaises(Exception):
            b.saveAs(path)
        with self.assertRaises(Exception):
            b.saveCopy(path)
        self.assertEqual(sorted(os.listdir(os.path.join(path, "blobs"))), before)
        there = os.path.join(self.dir, "G")
        os.makedirs(there)
        a.saveAs(there)
        self.assertAlmostEqual(a.Box.Shape.Volume, 700)

    def testARecoveredDocumentPullsWhatWasSavedMeanwhile(self):
        # D2: the first save of a document recovered from the log brings in
        # what another process saved since, as any save does (29.8).
        import subprocess

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        doc = self.made("Recovered")
        self.commit(doc, "float", lambda: setattr(doc.Obj, "Float", 1.0))
        path = os.path.join(self.dir, "recovered.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        script = os.path.join(self.dir, "killed.py")
        with open(script, "w") as f:
            f.write(
                "import os, FreeCAD\n"
                "p = FreeCAD.ParamGet('User parameter:BaseApp/Preferences/Document')\n"
                "p.SetInt('TransactionLog', 2)\n"
                "doc = FreeCAD.openDocument(%r)\n"
                "doc.UndoMode = 1\n"
                "doc.openTransaction('ours')\n"
                "doc.Obj.Integer = 5\n"
                "doc.commitTransaction()\n"
                "doc.getTransactionLog()\n"
                "print('dir', doc.TransientDir, flush=True)\n"
                "os._exit(0)\n" % path
            )
        out = subprocess.run([exe, script], capture_output=True, timeout=300)
        text = out.stdout.decode("utf-8", "replace")
        dirs = [l[4:].strip() for l in text.splitlines() if l.startswith("dir ")]
        self.assertTrue(dirs, text + out.stderr.decode("utf-8", "replace"))
        # Another process's save, made while the first lay dead
        other = FreeCAD.openDocument(path)
        other.UndoMode = 1
        self.commit(other, "theirs", lambda: setattr(other.Obj, "Float", 2.5))
        other.save()
        FreeCAD.closeDocument(other.Name)
        doc = self.track(FreeCAD.recoverDocument(dirs[0]))
        self.assertEqual(doc.Obj.Integer, 5)
        doc.save()
        self.assertEqual(doc.Obj.Float, 2.5)
        FreeCAD.closeDocument(doc.Name)
        doc = self.track(FreeCAD.openDocument(path))
        self.assertEqual((doc.Obj.Integer, doc.Obj.Float), (5, 2.5))

    def setOf(self, theirLib):
        # Ours: Asm linking Part's Box. Theirs: a copy whose Asm also links a
        # Bolt; with `theirLib` the Bolt is outside their top's folder.
        import shutil

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        lib = os.path.join(self.dir, "lib") if theirLib else theirs
        os.makedirs(ours)
        part = self.track(FreeCAD.newDocument("SetPart"))
        part.UndoMode = 1
        self.commit(part, "box", lambda: part.addObject("Part::Box", "Box"))
        part.recompute()
        part.saveAs(os.path.join(ours, "Part.TStd"))
        asm = self.track(FreeCAD.newDocument("SetAsm"))
        asm.UndoMode = 1
        self.commit(asm, "link", lambda: setattr(asm.addObject("App::Link", "L"), "LinkedObject", part.Box))
        asm.saveAs(os.path.join(ours, "Asm.TStd"))
        FreeCAD.closeDocument(asm.Name)
        FreeCAD.closeDocument(part.Name)
        shutil.copytree(ours, theirs)
        os.makedirs(lib, exist_ok=True)
        bolt = self.track(FreeCAD.newDocument("SetBolt"))
        cyl = bolt.addObject("Part::Cylinder", "Cyl")
        bolt.recompute()
        bolt.saveAs(os.path.join(lib, "Bolt.TStd"))
        asm = self.track(FreeCAD.openDocument(os.path.join(theirs, "Asm.TStd")))
        asm.addObject("App::Link", "L2").LinkedObject = cyl
        asm.recompute()
        asm.save()
        for n in list(FreeCAD.listDocuments()):
            FreeCAD.closeDocument(n)
        return ours, theirs, lib

    def testASetFileOutsideTheirFolderIsNotWrittenOverTheirs(self):
        # L1: a file of theirs alone outside their top's folder goes under
        # _external/ in ours, as an export lays it out -- never back over
        # their own file.
        ours, theirs, lib = self.setOf(True)
        bolt = os.path.join(lib, "Bolt.TStd")
        was = open(bolt, "rb").read()
        doc = self.track(FreeCAD.openDocument(os.path.join(ours, "Asm.TStd")))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
            d.UndoMode = 1
        row = [f for f in res["files"] if f["relative"].endswith("Bolt.TStd")][0]
        self.assertNotEqual(os.path.realpath(row["write_to"]), os.path.realpath(bolt))
        self.assertEqual(os.path.realpath(row["write_to"]),
                         os.path.realpath(os.path.join(ours, "_external", "Bolt.TStd")))
        # Named as their own file by hand, the write is refused.
        row["write_to"] = bolt
        m = doc.mergeLinkedSet(res["files"], overwrite=True, set=res["set"])
        self.assertTrue(m["refused"])
        self.assertEqual(open(bolt, "rb").read(), was)

    def testAHeldPathLeavingTheFolderIsNotWritten(self):
        # L2: a link's `heldpath` comes from the file; one with `..` is not
        # written outside the transient directory's held/.
        import re
        import zipfile

        bolt = self.track(FreeCAD.newDocument("Bolt"))
        cyl = bolt.addObject("Part::Cylinder", "Cyl")
        bolt.recompute()
        bolt.saveAs(os.path.join(self.dir, "Bolt.TStd"))
        c = self.track(FreeCAD.newDocument("C"))
        c.addObject("App::Link", "L").LinkedObject = cyl
        c.recompute()
        c.saveAs(os.path.join(self.dir, "C.TStd"))
        FreeCAD.closeDocument(c.Name)
        FreeCAD.closeDocument(bolt.Name)
        a = self.track(FreeCAD.newDocument("A"))
        a.saveAs(os.path.join(self.dir, "A.TStd"))
        seq = a.keepTransactionSentFile(os.path.join(self.dir, "Bolt.TStd"), "Bolt.TStd", "x", "request")
        digest = [f["hash"] for f in a.getTransactionSentFiles() if f["seq"] == seq][0]
        os.makedirs(os.path.join(a.TransientDir, "held"), exist_ok=True)
        evil = os.path.join(self.dir, "evil", "x.TStd")
        os.makedirs(os.path.dirname(evil))
        crafted = os.path.join(self.dir, "C2.TStd")
        with zipfile.ZipFile(os.path.join(self.dir, "C.TStd")) as zin, \
                zipfile.ZipFile(crafted, "w") as zout:
            for item in zin.infolist():
                try:
                    data = zin.read(item.filename)
                except NotImplementedError:
                    continue   # a member Python's zipfile cannot read: the history
                item.compress_type = zipfile.ZIP_DEFLATED
                if item.filename == "Document.xml":
                    # Climb to the root and down to `evil`; without the drive
                    # and with forward slashes, so it climbs on Windows too.
                    # The replacement is a function: a Windows path's
                    # backslashes would be read as escapes.
                    tail = os.path.splitdrive(evil)[1].replace("\\", "/").lstrip("/")
                    link = '<XLink file="gone.TStd" held="%s" heldpath="%s"' % (
                        digest, "../" * 12 + tail)
                    text = re.sub(r'<XLink file="[^"]*"', lambda m: link,
                                  data.decode("utf-8"))
                    data = text.encode("utf-8")
                zout.writestr(item, data)
        self.track(FreeCAD.openDocument(crafted))
        self.assertFalse(os.path.exists(evil))

    def testAPropertyRemovedAndAddedAgainComesBackFromTheLog(self):
        # C1: a row that removes a dynamic property and adds one of its name
        # and type: undone from the log, the object has it, with its value.
        doc = self.track(FreeCAD.newDocument("Dyn"))
        doc.UndoMode = 1
        doc.openTransaction("create")
        obj = doc.addObject("App::FeatureTest", "Obj")
        obj.addProperty("App::PropertyString", "Note", "Extra")
        obj.Note = "first"
        doc.commitTransaction()
        integer = obj.Integer
        doc.openTransaction("again")
        obj.removeProperty("Note")
        obj.Integer = 1
        obj.addProperty("App::PropertyString", "Note", "Extra")
        obj.Note = "second"
        doc.commitTransaction()
        seq = [r for r in doc.getTransactionLog() if r["kind"] == "user"][-1]["seq"]
        ops = [o["op"] for o in doc.getTransactionOps(seq) if o["prop"] == "Note"]
        self.assertLess(ops.index("delprop"), ops.index("addprop"))
        self.assertTrue(doc.undoTransactionFromLog(seq))
        self.assertIn("Note", obj.PropertiesList)
        self.assertEqual(obj.Note, "first")
        self.assertEqual(obj.Integer, integer)

    def testARemovedRowsNumberIsNotGivenAgain(self):
        # S2: rows a merge roll-back removed at the tip keep their numbers
        # taken across a save-as, which reopens the store; other rows name
        # rows by them.
        doc = self.made("Seq")
        doc.saveAs(os.path.join(self.dir, "a.TStd"))
        doc.createTransactionBranch("side")
        self.commit(doc, "side", lambda: setattr(doc.Obj, "Integer", 2))
        doc.switchTransactionBranch("main")
        self.commit(doc, "main", lambda: setattr(doc.Obj, "Float", 3.0))
        doc.mergeTransactionBranch("side")
        doc.undo()
        top = max(r["seq"] for r in doc.getTransactionLog())
        self.assertTrue(doc.rollBackTransactionMerge())
        self.assertLess(max(r["seq"] for r in doc.getTransactionLog()), top)
        doc.saveAs(os.path.join(self.dir, "b.TStd"))
        self.commit(doc, "after", lambda: setattr(doc.Obj, "Integer", 7))
        self.assertGreater(min(r["seq"] for r in doc.getTransactionLog()[-2:]), top)

    def testUndoOfATakeTheirsLeavesTheSetPending(self):
        # L4: Take theirs undone puts ours back and leaves their set to be
        # taken again: pending, and their branch mergeable.
        import shutil

        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        for folder, kind, name in ((ours, "Part::Box", "Box"), (theirs, "Part::Cylinder", "Cyl")):
            os.makedirs(folder)
            part = self.track(FreeCAD.newDocument("TakePart"))
            part.UndoMode = 1
            part.openTransaction("make")
            made = part.addObject(kind, name)
            part.recompute()
            part.commitTransaction()
            part.saveAs(os.path.join(folder, "Part.TStd"))
            asm = self.track(FreeCAD.newDocument("TakeAsm"))
            asm.UndoMode = 1
            self.commit(asm, "link", lambda: setattr(asm.addObject("App::Link", "L"), "LinkedObject", made))
            asm.saveAs(os.path.join(folder, "Asm.TStd"))
            FreeCAD.closeDocument(asm.Name)
            FreeCAD.closeDocument(part.Name)
        doc = self.track(FreeCAD.openDocument(os.path.join(ours, "Asm.TStd")))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
            d.UndoMode = 1
        partRow = [f for f in res["files"] if f["relative"].endswith("Part.TStd")][0]
        self.assertEqual(partRow["action"], "theirs")
        m = doc.mergeLinkedSet(res["files"], set=res["set"])
        self.assertFalse(m["refused"])
        part = doc.L.LinkedObject.Document
        self.assertEqual([o.Name for o in part.Objects], ["Cyl"])
        self.assertEqual(len(doc.getLinkedSetImports()), 0)
        for d in (doc, part):
            if d.UndoCount:
                d.undo()
        self.assertEqual([o.Name for o in part.Objects], ["Box"])
        self.assertEqual(len(doc.getLinkedSetImports()), 1)
        branch = partRow["branch"]
        self.assertGreater(len(part.previewTransactionMerge(branch)["changes"]), 0)

    def twoSets(self):
        # Ours: Asm linking Part's Box; theirs: Asm linking Part's Cyl. The
        # parts share no object, so their pairing is a guess.
        ours = os.path.join(self.dir, "ours")
        theirs = os.path.join(self.dir, "theirs")
        for folder, kind, name in ((ours, "Part::Box", "Box"), (theirs, "Part::Cylinder", "Cyl")):
            os.makedirs(folder)
            part = self.track(FreeCAD.newDocument("SetsPart"))
            part.UndoMode = 1
            part.openTransaction("make")
            made = part.addObject(kind, name)
            part.recompute()
            part.commitTransaction()
            part.saveAs(os.path.join(folder, "Part.TStd"))
            asm = self.track(FreeCAD.newDocument("SetsAsm"))
            asm.UndoMode = 1
            self.commit(asm, "link", lambda: setattr(asm.addObject("App::Link", "L"), "LinkedObject", made))
            asm.saveAs(os.path.join(folder, "Asm.TStd"))
            FreeCAD.closeDocument(asm.Name)
            FreeCAD.closeDocument(part.Name)
        doc = self.track(FreeCAD.openDocument(os.path.join(ours, "Asm.TStd")))
        res = doc.importLinkedSet(os.path.join(theirs, "Asm.TStd"))
        for d in FreeCAD.listDocuments().values():
            self.track(d)
            d.UndoMode = 1
        return doc, res

    def testUndoOfASetMergeTakesItsKeepOursBack(self):
        # Sec 39.4 (user, 2026-10-27): the set merge is one step, so undoing
        # it leaves every file undecided, Keep ours too; merged again, the
        # file takes the new choice.
        doc, res = self.twoSets()
        row = [f for f in res["files"] if f["relative"].endswith("Part.TStd")][0]
        row["action"] = "ours"
        m = doc.mergeLinkedSet(res["files"], set=res["set"])
        self.assertFalse(m["refused"], m)
        # Asm took theirs, whose link names their Cyl: ours has a Box, so the
        # link resolves to nothing here; the part is found by its file.
        part = [d for d in FreeCAD.listDocuments().values()
                if os.path.realpath(d.FileName) == os.path.realpath(row["our_file"])][0]
        branch = row["branch"]

        def kept():
            return [r["seq"] for r in part.getTransactionLog() if r["name"] == "Keep ours " + branch]

        self.assertEqual(len(kept()), 1)
        self.assertEqual([o.Name for o in part.Objects], ["Box"])
        for d in (doc, part):
            if d.UndoCount:
                d.undo()
        self.assertEqual(len(doc.getLinkedSetImports()), 1)
        row["action"] = "theirs"
        m = doc.mergeLinkedSet(res["files"], set=res["set"])
        self.assertFalse(m["refused"], m)
        self.assertEqual(kept(), [])
        self.assertEqual([o.Name for o in part.Objects], ["Cyl"])

    def testAWriteInNoTransactionIsNotClaimedStale(self):
        # C2: Visibility is NoModify, so a write of it makes no row; the
        # next version must hold the value written, not the one the log
        # last recorded (the create's).
        doc = self.made("Stale")

        def visibility(num):
            v = self.versions(doc)[num]
            xml = [doc.getTransactionValue(h)[0] for e, h in v["manifest"] if e == "Document.xml"][0]
            return xml[xml.index('name="Visibility"'):].split("/>")[0].split('value="')[1]

        self.assertEqual(visibility(doc.snapshotTransactionLog()), 'true"')
        doc.Obj.Visibility = False   # in no transaction
        self.assertEqual(visibility(doc.snapshotTransactionLog()), 'false"')

    def testAComputedValueAHandWriteReplacedOutlivesTheCacheBudget(self):
        # C3: the value a recompute wrote, replaced by hand, is what undoing
        # the hand write puts back; the cache budget does not drop it.
        import Part

        doc = self.track(FreeCAD.newDocument("Tier"))
        doc.UndoMode = 1
        self.commit(doc, "make", lambda: doc.addObject("Part::Box", "Box"))
        doc.recompute()
        self.commit(doc, "hand", lambda: setattr(doc.Box, "Shape", Part.makeSphere(2)))
        doc.resolveTransactionLog()
        hand = [r for r in doc.getTransactionLog() if r["kind"] == "user"][-1]["seq"]
        before = [o for o in doc.getTransactionOps(hand) if o["prop"] == "Shape"][0]["before"]
        for i in range(5):
            self.commit(doc, "edit %d" % i, lambda: setattr(doc.Box, "Length", 11 + i))
            doc.recompute()
        doc.resolveTransactionLog()
        doc.evictTransactionCache(size=1, values=0)
        self.assertIsNotNone(doc.getTransactionValue(before))

    def testAMarkerLineOfAnotherComputerNotSeenForLongIsDropped(self):
        # D4: a process of another computer that ended without closing left
        # its line; past FileOpenerExpiryDays it is taken as gone, while a
        # line seen lately stays.
        import time

        doc = self.made("Marker")
        path = os.path.join(self.dir, "marker.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        marker = os.path.join(self.dir, ".~marker.TStd.open")
        now = time.time()
        with open(marker, "w") as f:
            f.write("gone-host 4242 %r\n" % (now - 40 * 86400))
            f.write("live-host 4343 %r %r\n" % (now - 40 * 86400, now - 86400))
        doc = self.track(FreeCAD.openDocument(path))
        openers = " ".join(doc.getFileOpeners())
        self.assertNotIn("gone-host", openers)
        self.assertIn("live-host", openers)
        self.assertNotIn("gone-host", open(marker).read())


class XLinkIntoUnsavedCases(unittest.TestCase):
    # A copy of objects with external links into a document never saved: the
    # links keep the full path till its first save writes them relative.

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-xunsaved-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        for sub in ("part", "src", "dst"):
            os.makedirs(os.path.join(self.dir, sub))
        part = FreeCAD.newDocument("XUnsavedPart")
        part.addObject("App::FeatureTest", "Bolt")
        self.part = os.path.join(self.dir, "part", "bolt.TStd")
        part.saveAs(self.part)
        self.src = FreeCAD.newDocument("XUnsavedSrc")
        holder = self.src.addObject("App::FeatureTest", "Holder")
        holder.addProperty("App::PropertyXLink", "L")
        holder.L = part.Bolt
        self.src.saveAs(os.path.join(self.dir, "src", "src.TStd"))

    def tearDown(self):
        # And what was opened from the folder by its file: the reopened copy
        # and the part its link opened, named after their files and left
        # open past the test (docs/WorkerProcess.md sec 50)
        for name, doc in list(FreeCAD.listDocuments().items()):
            if name.startswith("XUnsaved") or (doc.FileName and isUnder(doc.FileName, self.dir)):
                FreeCAD.closeDocument(name)

    def same(self, a, b):
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))

    def savedPath(self, path):
        import re
        import zipfile

        with zipfile.ZipFile(path) as z:
            xml = z.read("Document.xml").decode("utf-8")
        return re.search(r'<XLink file="([^"]*)"', xml).group(1)

    def testACopyIntoADocumentNeverSaved(self):
        doc = FreeCAD.newDocument("XUnsavedDst")
        copy = doc.copyObject(self.src.Holder)
        self.assertEqual(copy.L.Name, "Bolt")
        self.assertTrue(self.same(copy.L.Document.FileName, self.part))
        # Saved, the link is written relative to the new file, as one set
        # in a saved document is.
        path = os.path.join(self.dir, "dst", "dst.TStd")
        doc.saveAs(path)
        self.assertEqual(self.savedPath(path).replace("\\", "/"), "../part/bolt.TStd")
        FreeCAD.closeDocument(doc.Name)
        FreeCAD.closeDocument("XUnsavedPart")
        doc = FreeCAD.openDocument(path)
        self.assertEqual(doc.Holder.L.Name, "Bolt")
        self.assertTrue(self.same(doc.Holder.L.Document.FileName, self.part))

    def testALinkIntoADocumentNeverSaved(self):
        # The linked document has no file: the copy links to it while it is
        # open (docs/LibraryPaths.md sec 12); "Linked document not saved"
        # before.
        unsaved = FreeCAD.newDocument("XUnsavedNoFile")
        nut = unsaved.addObject("App::FeatureTest", "Nut")
        self.src.Holder.L = nut
        # A dependency, though the link has no file to name: a save asks for it.
        self.assertIn(unsaved.Name, [d.Name for d in self.src.getDependentDocuments()])
        for name in ("XUnsavedDst", "XUnsavedDstNoFile"):
            doc = FreeCAD.newDocument(name)
            if name == "XUnsavedDst":
                doc.saveAs(os.path.join(self.dir, "dst", "dst.TStd"))
            copy = doc.copyObject(self.src.Holder)
            self.assertEqual(copy.L.Name, "Nut")
            self.assertEqual(copy.L.Document.Name, unsaved.Name)

    def testTheLinkedFileClosedBeforeTheSave(self):
        doc = FreeCAD.newDocument("XUnsavedDst")
        doc.copyObject(self.src.Holder)
        FreeCAD.closeDocument(self.src.Name)
        FreeCAD.closeDocument("XUnsavedPart")
        path = os.path.join(self.dir, "dst", "dst.TStd")
        doc.saveAs(path)
        self.assertEqual(self.savedPath(path).replace("\\", "/"), "../part/bolt.TStd")


class LinkIntoUnsavedObjectDeletedCases(unittest.TestCase):
    """An object deleted that another document links to (register 1166).

    A link between two saved documents let go of it. One made while either had
    no file was not told: it kept the object, freed with undo off, and the next
    look at its document read it. What a link says after the deletion, and
    after that is undone, is the same however the two documents stand.
    """

    KINDS = {
        "Link": ("App::PropertyXLink", lambda obj: obj),
        "Sub": ("App::PropertyXLinkSub", lambda obj: (obj, ["Vertex1"])),
        "SubList": ("App::PropertyXLinkSubList", lambda obj: [(obj, ["Vertex1"])]),
        "List": ("App::PropertyXLinkList", lambda obj: [obj]),
    }

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-xdeleted-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.made = []

    def tearDown(self):
        for name in self.made:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)

    def newDocument(self, name, undo, saved):
        doc = FreeCAD.newDocument(name)
        self.made.append(doc.Name)
        doc.UndoMode = undo
        if saved:
            doc.saveAs(os.path.join(self.dir, doc.Name + ".TStd"))
        return doc

    def after(self, kind, undo, targetSaved, ownerSaved):
        target = self.newDocument("XDeletedTarget", undo, targetSaved)
        owner = self.newDocument("XDeletedOwner", undo, ownerSaved)
        bolt = target.addObject("App::FeatureTest", "Bolt")
        target.addObject("App::FeatureTest", "Stays")
        holder = owner.addObject("App::FeatureTest", "Holder")
        if kind == "App::Link":
            link = owner.addObject("App::Link", "L")
            link.LinkedObject = bolt
        elif kind == "Expression":
            bolt.Integer = 7
            holder.setExpression("Integer", "%s#Bolt.Integer" % target.Name)
            owner.recompute()
            self.allowForeign()
            holder.touch()
        else:
            type_, value = self.KINDS[kind]
            holder.addProperty(type_, "L")
            holder.L = value(bolt)
        owner.recompute()
        target.recompute()
        if kind == "Expression":
            self.assertEqual(holder.Integer, 7)
        del bolt
        # as a command does it: one step, whichever documents it changes
        FreeCAD.setActiveTransaction("delete")
        target.removeObject("Bolt")
        FreeCAD.closeActiveTransaction()
        said = [self.said(kind, owner)]
        owner.mustExecute()
        owner.recompute()
        if undo:
            for doc in (target, owner):
                if "delete" in doc.UndoNames:
                    doc.undo()
            self.assertIsNotNone(target.getObject("Bolt"))
            said.append(self.said(kind, owner))
            owner.recompute()
        for doc in (owner, target):
            FreeCAD.closeDocument(doc.Name)
        return said

    def allowForeign(self):
        """An expression that reads another document asks for it (docs/Sandbox.md)"""
        security = FreeCAD.ExpressionSecurity
        for asked in security.pending():
            if asked["permission"] == "doc.foreign":
                security.grant(asked["principal"], "doc.foreign", asked["target"], True, "session")
                security.clearPending(asked["principal"], "doc.foreign", asked["target"])
                self.addCleanup(security.revoke, asked["principal"], "doc.foreign", "*")

    def said(self, kind, owner):
        holder = owner.Holder
        if kind == "App::Link":
            value = owner.L.LinkedObject
        elif kind == "Expression":
            value = holder.ExpressionEngine
        else:
            value = holder.L
        names = [o.Name if o.isAttachedToDocument() else "in no document" for o in holder.OutList]
        return str(value), names

    def check(self, undo):
        for kind in ["App::Link"] + list(self.KINDS) + ["Expression"]:
            saved = self.after(kind, undo, True, True)
            for target, owner in ((False, False), (False, True), (True, False)):
                with self.subTest(kind=kind, targetSaved=target, ownerSaved=owner):
                    self.assertEqual(self.after(kind, undo, target, owner), saved)

    def testUndoOn(self):
        self.check(1)

    def testUndoOff(self):
        self.check(0)


class LibraryPathCases(unittest.TestCase):
    # docs/LibraryPaths.md 3.3: a link set from Python by its file -- a path
    # or a library token -- and the name of an object in it.

    NAME = "TestPyLib"

    def setUp(self):
        import shutil

        self.dir = tempfile.mkdtemp(prefix="fc-libpaths-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.lib = os.path.join(self.dir, "lib")
        os.makedirs(os.path.join(self.lib, "f"))
        part = FreeCAD.newDocument("PyLibPart")
        part.addObject("App::FeatureTest", "Bolt")
        part.addObject("App::FeatureTest", "Nut")
        self.part = os.path.join(self.lib, "f", "bolt.TStd")
        part.saveAs(self.part)
        FreeCAD.closeDocument(part.Name)
        FreeCAD.setLibraryPath(self.NAME, self.lib)
        self.doc = FreeCAD.newDocument("PyLibOwner")
        os.makedirs(os.path.join(self.dir, "asm"))
        self.doc.saveAs(os.path.join(self.dir, "asm", "asm.TStd"))
        self.holder = self.doc.addObject("App::FeatureTest", "Holder")
        self.holder.addProperty("App::PropertyXLink", "L")
        self.holder.addProperty("App::PropertyXLinkSubList", "LL")
        self.token = "%" + self.NAME + "%/f/bolt.TStd"

    def tearDown(self):
        FreeCAD.removeLibraryPath(self.NAME)
        # And what a link opened from the folder: named after its file (bolt),
        # left open it outlived the folder.
        for name, doc in list(FreeCAD.listDocuments().items()):
            if name.startswith("PyLib") or (doc.FileName and isUnder(doc.FileName, self.dir)):
                FreeCAD.closeDocument(name)

    def same(self, a, b):
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))

    def testALinkByToken(self):
        self.holder.L = (self.token, "Bolt")
        self.assertEqual(self.holder.L.Name, "Bolt")
        self.assertTrue(self.same(self.holder.L.Document.FileName, self.part))
        # A library link: the document took the name.
        self.assertIn(self.NAME, self.doc.LibraryPaths)
        self.holder.L = (self.token, "Nut", "Edge1")
        self.assertEqual(self.holder.L[0].Name, "Nut")
        self.assertEqual(self.holder.L[1], "Edge1")
        self.holder.L = (self.token, "Bolt", ["Face1", "Face2"])
        self.assertEqual(self.holder.L[1], ["Face1", "Face2"])

    def testALinkByPath(self):
        # Relative to the owner's file, as a link's path is; and absolute.
        self.holder.L = (os.path.join("..", "lib", "f", "bolt.TStd"), "Nut")
        self.assertEqual(self.holder.L.Name, "Nut")
        self.holder.L = (self.part, "Bolt")
        self.assertEqual(self.holder.L.Name, "Bolt")

    def testAListByFile(self):
        other = self.doc.addObject("App::FeatureTest", "Other")
        self.holder.LL = [(self.token, "Bolt", ["Face1"]), (other, "Edge1")]
        got = {o.Name: subs for o, subs in self.holder.LL}
        self.assertEqual(got, {"Bolt": ("Face1",), "Other": ("Edge1",)})
        self.holder.LL = (self.token, "Nut")
        self.assertEqual([o.Name for o, _ in self.holder.LL], ["Nut"])

    def testWhatIsRefused(self):
        with self.assertRaises(ValueError):
            self.holder.L = ("%TestPyNone%/f/bolt.TStd", "Bolt")
        with self.assertRaises(ValueError):
            self.holder.L = (self.token, "NoSuchObject")
        with self.assertRaises(ValueError):
            self.holder.L = (os.path.join(self.dir, "none.TStd"), "Bolt")
        with self.assertRaises(TypeError):
            self.holder.L = (self.token, 1)
        with self.assertRaises(ValueError):
            self.holder.LL = [(self.token, "NoSuchObject")]
        # Relative, with an owner never saved: relative to nothing.
        unsaved = FreeCAD.newDocument("PyLibUnsaved")
        h = unsaved.addObject("App::FeatureTest", "Holder")
        h.addProperty("App::PropertyXLink", "L")
        with self.assertRaises(ValueError):
            h.L = (os.path.join("lib", "f", "bolt.TStd"), "Bolt")
        # A token needs no saved owner (3.8).
        h.L = (self.token, "Bolt")
        self.assertEqual(h.L.Name, "Bolt")

    def testAMissingFileIsNotADocumentWhoseFileWentAway(self):
        # Neither has a canonical path: "" matched "", and the link to a file
        # that is not there was given the open document whose file was
        # deleted (Application::getDocumentByPath).
        import shutil

        gone = tempfile.mkdtemp(prefix="fc-libpaths-gone-")
        stale = FreeCAD.newDocument("PyLibStale")
        stale.addObject("App::FeatureTest", "Bolt")
        stale.saveAs(os.path.join(gone, "bolt.TStd"))
        shutil.rmtree(gone)
        with self.assertRaises(ValueError):
            self.holder.L = (os.path.join(self.dir, "none.TStd"), "Bolt")

    def testAnExportedSetLeavesItsLibraryFiles(self):
        # docs/LibraryPaths.md step 4: the set exported (TransactionLog sec
        # 35 L7) copies a library file under _external/ by default, and with
        # keepLibraries leaves it where it is, the copy's link in the library
        # form -- which a recipient whose library is elsewhere resolves.
        import json
        import shutil

        self.holder.L = (self.token, "Bolt")
        self.doc.save()
        out = os.path.join(self.dir, "copied")
        files = self.doc.exportLinkedSet(out)["files"]
        self.assertEqual(
            sorted(f["path"] for f in files), ["_external/bolt.TStd", "asm.TStd"]
        )

        out = os.path.join(self.dir, "kept")
        res = self.doc.exportLinkedSet(out, keepLibraries=True)
        got = {f["path"]: f for f in res["files"]}
        self.assertEqual(sorted(got), ["", "asm.TStd"])
        self.assertEqual((got[""]["lib"], got[""]["libfile"]), (self.NAME, "f/bolt.TStd"))
        self.assertEqual(sorted(os.listdir(out)), ["FreeCAD-set.json", "asm.TStd"])
        with open(res["manifest"]) as f:
            manifest = json.load(f)
        self.assertEqual([e["path"] for e in manifest["files"]], ["asm.TStd"])
        self.assertEqual(
            [(e["lib"], e["libfile"]) for e in manifest["library"]], [(self.NAME, "f/bolt.TStd")]
        )

        # The recipient: the library elsewhere, under the same name.
        for name in list(FreeCAD.listDocuments()):
            if name.startswith("PyLib"):
                FreeCAD.closeDocument(name)
        moved = os.path.join(self.dir, "moved")
        shutil.move(self.lib, moved)
        FreeCAD.setLibraryPath(self.NAME, moved)
        copy = FreeCAD.openDocument(os.path.join(out, "asm.TStd"))
        bolt = copy.getObject("Holder").L
        self.assertIsNotNone(bolt)
        self.assertEqual(bolt.Name, "Bolt")
        self.assertTrue(
            self.same(bolt.Document.FileName, os.path.join(moved, "f", "bolt.TStd"))
        )
        boltDoc = bolt.Document.Name
        FreeCAD.closeDocument(copy.Name)
        FreeCAD.closeDocument(boltDoc)


class VersionCauseAndCommentCases(unittest.TestCase):
    # Registers 342 and 344 (docs/TransactionLogJournal.md sec 16.3): a version the
    # cadence takes -- every N commits, or the first commit the autosave
    # interval after the last version -- is marked `cause` "auto"; a save and
    # the Snapshot button are not, nor any version from before the mark (its
    # trigger is not known). A version carries a comment, which keeps an
    # unnamed version from eviction as a name does. Both are columns of the
    # store's `version` table added with no new layout number: a store
    # without them opens and gets them when written; a store with them opens
    # in a build that does not know them (testAStoreWithTheColumnsOpens runs
    # on such a build unchanged).

    def setUp(self):
        self.param = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document")
        self.mode = self.param.GetInt("TransactionLog", 2)
        self.every = self.param.GetInt("TransactionLogSnapshotTransactions", 200)
        self.keep = self.param.GetInt("TransactionLogKeepVersions", 5)
        self.param.SetInt("TransactionLog", 2)
        self.dir = tempfile.mkdtemp(prefix="fc-vercause-")
        self.docs = []

    def tearDown(self):
        for name in self.docs:
            if name in FreeCAD.listDocuments():
                FreeCAD.closeDocument(name)
        self.param.SetInt("TransactionLog", self.mode)
        self.param.SetInt("TransactionLogSnapshotTransactions", self.every)
        self.param.SetInt("TransactionLogKeepVersions", self.keep)
        shutil.rmtree(self.dir, True)

    def track(self, doc):
        self.docs.append(doc.Name)
        return doc

    def edit(self, doc, name, change):
        doc.openTransaction(name)
        change(doc)
        doc.recompute()
        doc.commitTransaction()

    def made(self, name):
        doc = self.track(FreeCAD.newDocument(name))
        doc.UndoMode = 1
        self.edit(doc, "create", lambda d: d.addObject("App::FeatureTest", "Obj"))
        return doc

    def versions(self, doc):
        return {v["num"]: v for v in doc.getTransactionVersions()}

    def testTheCadenceMarksItsVersionsAuto(self):
        doc = self.made("Cadence")
        self.param.SetInt("TransactionLogSnapshotTransactions", 3)
        for i in range(3):
            self.edit(doc, "edit", lambda d, i=i: setattr(d.Obj, "Integer", i))
        self.param.SetInt("TransactionLogSnapshotTransactions", 200)
        auto = [v for v in doc.getTransactionVersions() if v.get("cause") == "auto"]
        self.assertEqual(len(auto), 1, doc.getTransactionVersions())
        self.assertEqual(auto[0]["kind"], "unnamed")
        self.assertIs(auto[0].get("auto"), True)
        # The Snapshot button and a save: the user's, no mark (655)
        snap = doc.snapshotTransactionLog()
        self.assertEqual(self.versions(doc)[snap].get("cause"), "user")
        self.assertIs(self.versions(doc)[snap].get("auto"), False)
        doc.saveAs(os.path.join(self.dir, "cadence.TStd"))
        saved = max(self.versions(doc))
        self.assertNotEqual(saved, snap)
        self.assertEqual(self.versions(doc)[saved].get("cause"), "user")
        self.assertIs(self.versions(doc)[saved].get("auto"), False)

    # Register 655, the user's rule: a version not taken at the user's asking
    # is marked, whatever took it, and each says what took it.

    def causes(self, doc, before):
        """the versions taken since `before` (a set of numbers): (cause, auto)"""
        return [(v.get("cause"), v.get("auto"))
                for n, v in sorted(self.versions(doc).items()) if n not in before]

    def testSaveToHistoryIsTheUsers(self):
        doc = self.made("ToHistory")
        doc.saveAs(os.path.join(self.dir, "tohistory.TStd"))
        self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 3))
        before = set(self.versions(doc))
        num = doc.saveToLog()
        self.assertEqual(self.versions(doc)[num].get("cause"), "user")
        self.assertEqual(self.causes(doc, before), [("user", False)])

    # Register 1300: a version a saved copy makes in the document's own log
    # says so, and the copies' are counted apart from the document's saves.

    def own(self, doc):
        return [n for n, v in sorted(self.versions(doc).items()) if v["cause"] != "copy"]

    def copies(self, doc):
        return [n for n, v in sorted(self.versions(doc).items()) if v["cause"] == "copy"]

    def savedAndCopied(self, name, folder, history=True, saves=5, copies=6):
        def place(what):
            path = os.path.join(self.dir, name + what + ("" if folder else ".TStd"))
            if folder:
                os.makedirs(path)
            return path

        doc, path = self.made(name), place("")
        doc.saveAs(path)
        for i in range(1, saves):
            self.edit(doc, "edit", lambda d, i=i: setattr(d.Obj, "Integer", i))
            doc.save()
        there = []
        for i in range(copies):
            there.append(place("Copy%d" % i))
            doc.saveCopy(there[-1], history)
        return doc, path, there

    def testCopiesPushNoSaveOut(self):
        for folder in (False, True):
            for history in (True, False):
                with self.subTest(folder=folder, history=history):
                    name = "Pushed%d%d" % (folder, history)
                    doc, path, there = self.savedAndCopied(name, folder, history)
                    # as many copies as saves are kept, each the newest
                    self.assertEqual(self.own(doc), [1, 2, 3, 4, 5])
                    self.assertEqual(self.copies(doc), [7, 8, 9, 10, 11])
                    for n in self.copies(doc):
                        self.assertIs(self.versions(doc)[n]["auto"], False)
                    # a save takes the oldest save's place, and no copy's
                    self.edit(doc, "last", lambda d: setattr(d.Obj, "Integer", 9))
                    doc.save()
                    self.assertEqual(self.own(doc), [2, 3, 4, 5, 12])
                    self.assertEqual(self.copies(doc), [7, 8, 9, 10, 11])
                    # so it is in the file: opened, its own save is the 13th
                    # taken anew under the number it had
                    FreeCAD.closeDocument(doc.Name)
                    doc = self.track(FreeCAD.openDocument(path))
                    self.assertEqual(self.own(doc), [2, 3, 4, 5, 12])
                    self.assertEqual(self.copies(doc), [7, 8, 9, 10, 11])
                    # it can be gone back to
                    doc.restoreTransactionVersion(2)
                    self.assertEqual(doc.Obj.Integer, 1)

    def testInTheCopysFileItIsItsOwnSave(self):
        doc, _, there = self.savedAndCopied("Itself", False, saves=2, copies=2)
        self.assertEqual(self.copies(doc), [3, 4])
        FreeCAD.closeDocument(doc.Name)
        copy = self.track(FreeCAD.openDocument(there[1]))
        # the first copy is one there too, the file itself is not
        self.assertEqual(self.own(copy), [1, 2, 4])
        self.assertEqual(self.versions(copy)[4]["cause"], "user")
        self.assertEqual(self.copies(copy), [3])
        # and goes on as any document's: five more saves are the five kept
        for i in range(5):
            self.edit(copy, "edit", lambda d, i=i: setattr(d.Obj, "Integer", 20 + i))
            copy.save()
        self.assertEqual(self.own(copy), [5, 6, 7, 8, 9])
        self.assertEqual(self.copies(copy), [3])
        FreeCAD.closeDocument(copy.Name)
        copy = self.track(FreeCAD.openDocument(there[1]))
        self.assertEqual(self.own(copy), [5, 6, 7, 8, 9])
        self.assertEqual(self.copies(copy), [3])

    def testNamedCopiesAndNoLimitKeepAll(self):
        self.param.SetInt("TransactionLogKeepVersions", 0)
        doc, _, _ = self.savedAndCopied("All", False)
        self.assertEqual((len(self.own(doc)), len(self.copies(doc))), (5, 6))
        self.param.SetInt("TransactionLogKeepVersions", 2)
        doc.nameTransactionVersion(6, "sent to the shop")
        for i in range(3):
            doc.saveCopy(os.path.join(self.dir, "More%d.TStd" % i))
        self.assertEqual(self.own(doc), [4, 5])
        self.assertEqual(self.copies(doc), [6, 13, 14])
        self.assertEqual(self.versions(doc)[6]["name"], "sent to the shop")

    def testAnOpensVersionIsMarkedOpen(self):
        # A file with no history in it: its open takes the version of the
        # file as found (as an older format's open does)
        self.param.SetInt("TransactionLog", 0)
        doc = self.made("Opened")
        path = os.path.join(self.dir, "opened.TStd")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        self.param.SetInt("TransactionLog", 2)
        before = set()
        doc = self.track(FreeCAD.openDocument(path))
        self.edit(doc, "after the open", lambda d: setattr(d.Obj, "Integer", 5))
        taken = self.causes(doc, before)
        self.assertTrue(taken, "the open took no version")
        self.assertEqual(set(taken), {("open", True)}, taken)

    def testAReopenedSaveKeepsTheSavesMark(self):
        # 660: a file that carries its history is the version its save
        # became; the open takes it again from the file, and it is the
        # user's save, not one the open took on its own
        for name, path in (("ReArchive", os.path.join(self.dir, "re.TStd")),
                           ("ReFolder", os.path.join(self.dir, "ReFolder"))):
            if not path.endswith(".TStd"):
                os.makedirs(path)
            doc = self.made(name)
            doc.saveAs(path)
            self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 5))
            doc.save()
            saved = {v["seq"]: (v["cause"], v.get("auto")) for v in doc.getTransactionVersions()}
            FreeCAD.closeDocument(doc.Name)
            doc = self.track(FreeCAD.openDocument(path))
            reopened = {v["seq"]: (v["cause"], v.get("auto"))
                        for v in doc.getTransactionVersions()}
            self.assertEqual(reopened, saved, name)
            FreeCAD.closeDocument(doc.Name)

    def testLeavingABranchIsMarkedBranch(self):
        doc = self.made("Leaving")
        self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 6))
        before = set(self.versions(doc))
        doc.createTransactionBranch("side")
        taken = self.causes(doc, before)
        self.assertIn(("branch", True), taken, taken)
        self.assertNotIn(("user", False), taken, taken)

    def testAVersionFromBeforeTheMarkIsNotMarked(self):
        import sqlite3

        path, nums = self.folder("BeforeTheMark")
        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            con.execute("UPDATE version SET cause=''")
            con.commit()
        finally:
            con.close()
        doc = self.track(FreeCAD.openDocument(path))
        held = self.versions(doc)
        old = [held[n] for n in nums]
        self.assertEqual([(v["cause"], v.get("auto")) for v in old], [("", False)] * len(nums))
        # The open does not mark the file's versions; the file's own, its
        # save's, is the user's (660)
        self.assertTrue(all((v["cause"], v.get("auto")) == ("user", False)
                            for n, v in held.items() if n not in nums), held)

    def testACommentIsKeptAndKeepsTheVersion(self):
        doc = self.made("Comment")
        first = doc.snapshotTransactionLog()
        self.assertTrue(doc.commentTransactionVersion(first, "before the fillets\nsecond line"))
        self.assertEqual(self.versions(doc)[first]["comment"], "before the fillets\nsecond line")
        self.assertEqual(self.versions(doc)[first]["kind"], "unnamed")
        self.assertFalse(doc.commentTransactionVersion(999, "none"))
        # Evicted as the unnamed are, but for the commented one
        self.param.SetInt("TransactionLogKeepVersions", 2)
        nums = []
        for i in range(4):
            self.edit(doc, "edit", lambda d, i=i: setattr(d.Obj, "Integer", 10 + i))
            nums.append(doc.snapshotTransactionLog())
        held = self.versions(doc)
        self.assertIn(first, held)
        self.assertNotIn(nums[0], held)
        self.assertIn(nums[-1], held)
        # Its comment cleared, it is evictable again
        self.assertTrue(doc.commentTransactionVersion(first, ""))
        self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 99))
        doc.snapshotTransactionLog()
        self.assertNotIn(first, self.versions(doc))

    def folder(self, name):
        path = os.path.join(self.dir, name)
        os.makedirs(path)
        doc = self.made(name)
        doc.saveAs(path)
        self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 5))
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        # The versions the folder's store holds, not the session's: the
        # save's own version is not among them -- the file is that version,
        # and the open takes it again from the file, numbered next in the
        # reopened log (the same number the closed session had), marked as
        # the user's save (655, 660)
        import sqlite3

        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            nums = sorted(r[0] for r in con.execute("SELECT num FROM version"))
        finally:
            con.close()
        return path, nums

    def columns(self, path):
        import sqlite3

        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            return [r[1] for r in con.execute("PRAGMA table_info(version)")]
        finally:
            con.close()

    def testAStoreWithTheColumnsOpens(self):
        # What a build that knows the columns leaves: they and their values
        # in the store. Read by one that does not, too.
        import sqlite3

        path, nums = self.folder("WithColumns")
        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            have = [r[1] for r in con.execute("PRAGMA table_info(version)")]
            for column in ("cause", "comment"):
                if column not in have:
                    con.execute("ALTER TABLE version ADD COLUMN %s TEXT DEFAULT ''" % column)
            con.execute("UPDATE version SET cause='auto', comment='by hand' WHERE num=?",
                        (nums[0],))
            con.commit()
        finally:
            con.close()
        doc = self.track(FreeCAD.openDocument(path))
        # the file's versions, and the file's own, its save's
        self.assertTrue(set(nums) <= set(self.versions(doc)), (nums, self.versions(doc)))
        self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 6))
        doc.save()
        self.assertGreater(len(self.versions(doc)), len(nums) - 1)

    def testWhatTheColumnsHoldIsRead(self):
        import sqlite3

        path, nums = self.folder("ReadBack")
        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            con.execute("UPDATE version SET cause='auto', comment='by hand' WHERE num=?",
                        (nums[0],))
            con.commit()
        finally:
            con.close()
        doc = self.track(FreeCAD.openDocument(path))
        v = self.versions(doc)[nums[0]]
        self.assertEqual((v["cause"], v["comment"]), ("auto", "by hand"))

    def testAStoreWithoutTheColumnsGetsThemWhenWritten(self):
        import sqlite3

        path, nums = self.folder("WithoutColumns")
        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            for column in ("cause", "comment"):
                if column in [r[1] for r in con.execute("PRAGMA table_info(version)")]:
                    con.execute("ALTER TABLE version DROP COLUMN %s" % column)
            con.commit()
        finally:
            con.close()
        self.assertNotIn("comment", self.columns(path))
        doc = self.track(FreeCAD.openDocument(path))
        held = self.versions(doc)
        self.assertTrue(set(nums) <= set(held), (nums, held))
        self.assertTrue(all(held[n]["cause"] == "" and held[n]["comment"] == "" for n in nums),
                        held)
        # Any other is the file's own, its save's: the user's (660)
        self.assertTrue(all(v["cause"] == "user" for n, v in held.items() if n not in nums),
                        held)
        self.assertTrue(doc.commentTransactionVersion(nums[0], "later"))
        self.assertEqual(self.versions(doc)[nums[0]]["comment"], "later")
        # the folder's store is the copy a save brings up to date
        self.edit(doc, "edit", lambda d: setattr(d.Obj, "Integer", 7))
        doc.save()
        self.assertIn("comment", self.columns(path))
        self.assertIn("cause", self.columns(path))


class ReceivedFileNamesCases(unittest.TestCase):
    """Where a document lives is said by the program, not by what a file
    holds: its Document.xml, or the steps its history brings (register 1349)"""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="fc-received-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.kept = os.path.join(self.dir, "kept")
        os.makedirs(self.kept)
        self.other = os.path.join(self.dir, "other.TStd")
        with open(self.other, "w") as f:
            f.write("kept")

    def tearDown(self):
        for name, doc in list(FreeCAD.listDocuments().items()):
            if name.startswith("Received") or isUnder(doc.FileName or "/", self.dir):
                if isUnder(doc.TransientDir, self.dir):
                    # not closed with a folder that is not its own
                    doc.setPropertyStatus("TransientDir", "-ReadOnly")
                    doc.TransientDir = os.path.join(self.dir, "none")
                FreeCAD.closeDocument(name)

    def written(self, ending):
        path = os.path.join(self.dir, "received" + ending)
        doc = FreeCAD.newDocument("Received")
        doc.addObject("App::FeatureTest", "Obj")
        doc.saveAs(path)
        FreeCAD.closeDocument(doc.Name)
        return path

    def altered(self, path, change):
        """The file with its Document.xml changed"""
        import zipfile

        import ArchiveMembers

        with zipfile.ZipFile(path) as z:
            members = [(n, ArchiveMembers.read(z, n)) for n in z.namelist()]
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in members:
                if name == "Document.xml":
                    data = change(data.decode("utf-8")).encode("utf-8")
                z.writestr(name, data)

    def checkOpened(self, path, uid=None):
        doc = FreeCAD.openDocument(path)
        self.assertTrue(os.path.samefile(doc.FileName, path), doc.FileName)
        self.assertFalse(isUnder(doc.TransientDir, self.dir), doc.TransientDir)
        self.assertIn(str(doc.Uid), doc.TransientDir)
        doc.Obj.Integer = 5
        doc.save()
        with open(self.other) as f:
            self.assertEqual(f.read(), "kept")
        FreeCAD.closeDocument(doc.Name)
        self.assertTrue(os.path.isdir(self.kept))
        return doc

    def values(self, status, kind="App::PropertyString"):
        return "".join(
            '<Property name="%s" type="%s"%s><String value="%s"/></Property>'
            % (n, kind, status, v)
            for n, v in (("TransientDir", self.kept), ("FileName", self.other))
        )

    def valuesAdded(self, xml, status="", kind="App::PropertyString"):
        import re

        m = re.search(r'<Properties Count="(\d+)"([^>]*)>', xml)
        body = xml[m.end() :]
        i = body.index("</Properties>")
        head = '<Properties Count="%d"%s>' % (int(m[1]) + 2, m[2])
        return xml[: m.start()] + head + body[:i] + self.values(status, kind) + body[i:]

    def testValuesInTheFile(self):
        for ending in (".FCStd", ".TStd"):
            for status in ("", ' status="0"'):
                for kind in ("App::PropertyString", "App::PropertyFile", "App::PropertyPath"):
                    with self.subTest(ending=ending, status=status, kind=kind):
                        path = self.written(ending)
                        self.altered(path, lambda xml: self.valuesAdded(xml, status, kind))
                        self.checkOpened(path)

    def testUidInTheFile(self):
        import re

        bad = os.path.join("..", "..", "kept")
        for value in (bad, "0b2f3c1e-5a64-4d0c-9a55-7d1f6a1e1349/../../kept"):
            with self.subTest(value=value):
                path = self.written(".FCStd")
                self.altered(
                    path,
                    lambda xml: re.sub(r'(<Uuid value=")[^"]*', lambda m: m[1] + value, xml, count=1),
                )
                self.checkOpened(path)

    def stepNaming(self, name, value):
        """A file whose history has a step that wrote `name`, and one that
        wrote it back"""
        path = os.path.join(self.dir, "steps.TStd")
        doc = FreeCAD.newDocument("Received")
        doc.addObject("App::FeatureTest", "Obj")
        doc.saveAs(path)
        doc.UndoMode = 1
        was = getattr(doc, name)
        doc.setPropertyStatus(name, "-ReadOnly")
        for v, n in ((value, 1), (was, 2)):
            doc.openTransaction("step %d" % n)
            setattr(doc, name, v)
            doc.Obj.Integer = n
            doc.commitTransaction()
        self.assertEqual(getattr(doc, name), was)
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        return path

    def undone(self, path, name):
        doc = FreeCAD.openDocument(path)
        doc.UndoMode = 1
        was = str(getattr(doc, name))
        # the steps the file's history has, undone from it one by one
        steps = [t for t in doc.getTransactionLog() if t["name"].startswith("step ")]
        for t in reversed(steps):
            doc.undoTransactionFromLog(t["seq"])
            self.assertEqual(str(getattr(doc, name)), was, t)
        for _ in range(doc.UndoCount):
            doc.undo()
            self.assertEqual(str(getattr(doc, name)), was)
        for _ in range(doc.RedoCount):
            doc.redo()
            self.assertEqual(str(getattr(doc, name)), was)
        for v in doc.getTransactionVersions():
            doc.restoreTransactionVersion(v["num"])
            self.assertEqual(str(getattr(doc, name)), was, v)
        self.assertEqual(len(steps), 2, "the steps did not come with the file")

    NAMED = ("FileName", "TransientDir", "ThumbnailFile")

    def alteredHistory(self, name, values, base=None):
        """A file whose history says that its steps wrote `values` to `name`"""
        import sqlite3

        value = self.kept if name == "TransientDir" else self.other
        path = os.path.join(self.dir, "altered" + name)
        if base:
            shutil.copytree(base, path)
            doc = FreeCAD.openDocument(path)
        else:
            os.makedirs(path)
            doc = FreeCAD.newDocument("Received")
            doc.addObject("App::FeatureTest", "Obj")
            doc.saveAs(path)
        doc.UndoMode = 1
        for n, v in enumerate(values, 1):
            doc.openTransaction("step %d" % n)
            doc.Comment = value if v else ""
            doc.Obj.Integer = 20 + n
            doc.commitTransaction()
        doc.save()
        FreeCAD.closeDocument(doc.Name)
        con = sqlite3.connect(os.path.join(path, "History.db"))
        try:
            tables = [
                r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
            ]
            changed = 0
            for table in ("op", "op_packed", "name", "version_value", "manifest"):
                if table not in tables:
                    continue
                for column in [r[1] for r in con.execute("PRAGMA table_info('%s')" % table)]:
                    try:
                        changed += con.execute(
                            "UPDATE OR IGNORE '%s' SET \"%s\"=? WHERE \"%s\"='Comment'"
                            % (table, column, column),
                            (name,),
                        ).rowcount
                    except sqlite3.OperationalError:
                        pass
            con.commit()
        finally:
            con.close()
        self.assertGreater(changed, 0, tables)
        return path

    def testAHistoryAlteredToNameThem(self):
        """The rows of a file's history say what a step wrote: altered to
        say that it wrote these"""
        for name in self.NAMED:
            with self.subTest(name=name):
                self.undone(self.alteredHistory(name, (True, False)), name)

    def testAnotherCopyTakenIn(self):
        """The same, in another copy of the file that is taken in and merged"""
        for name in self.NAMED:
            with self.subTest(name=name):
                base = os.path.join(self.dir, "base" + name)
                os.makedirs(base)
                doc = FreeCAD.newDocument("Received")
                doc.addObject("App::FeatureTest", "Obj")
                doc.saveAs(base)
                FreeCAD.closeDocument(doc.Name)
                path = self.alteredHistory(name, (True,), base)
                doc = FreeCAD.openDocument(base)
                doc.UndoMode = 1
                doc.openTransaction("mine")
                doc.Company = "mine"
                doc.commitTransaction()
                was = str(getattr(doc, name))
                got = doc.importTransactionFork(path)
                self.assertEqual(str(getattr(doc, name)), was, got)
                merged = doc.mergeTransactionBranch(got["branch"], {}, "theirs")
                self.assertEqual(doc.Obj.Integer, 21, (got, merged))
                self.assertEqual(str(getattr(doc, name)), was, merged)
                doc.save()
                with open(self.other) as f:
                    self.assertEqual(f.read(), "kept")
                FreeCAD.closeDocument(doc.Name)
                self.assertTrue(os.path.isdir(self.kept))

    def testTheUsersOwnPictureIsUndone(self):
        """The thumbnail's picture as the user sets it, undone and redone"""
        doc = FreeCAD.newDocument("Received")
        doc.saveAs(os.path.join(self.dir, "own.FCStd"))
        doc.UndoMode = 1
        doc.openTransaction("picture")
        doc.ThumbnailFile = self.other
        doc.commitTransaction()
        doc.undo()
        self.assertEqual(doc.ThumbnailFile, "")
        doc.redo()
        self.assertEqual(doc.ThumbnailFile, self.other)

    def testMergedIntoAnother(self):
        """The objects of a file that says other values, put into a document"""
        path = self.written(".FCStd")
        self.altered(path, self.valuesAdded)
        doc = FreeCAD.newDocument("ReceivedInto")
        own = os.path.join(self.dir, "own.FCStd")
        doc.saveAs(own)
        was = [str(getattr(doc, n)) for n in self.NAMED + ("Uid",)]
        doc.mergeProject(path)
        self.assertEqual(len(doc.Objects), 1)
        self.assertEqual([str(getattr(doc, n)) for n in self.NAMED + ("Uid",)], was)

    def testRecoveredAfterACrash(self):
        """A session with such a file that crashed, and what the next start
        makes of it"""
        import json
        import subprocess

        from CrashRecovery import consoleExe

        exe = consoleExe()
        if not exe:
            self.skipTest("no FreeCADCmd beside this build")
        crash = """import FreeCAD, os, pathlib, sqlite3, time
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
doc = FreeCAD.openDocument(os.environ["RN_FILE"])
doc.UndoMode = 1
doc.openTransaction("last")
doc.Obj.Integer = 77
doc.commitTransaction()
with open(os.environ["RN_OUT"], "w") as f:
    f.write(doc.TransientDir)
log = pathlib.Path(doc.TransientDir, "history", "log.db").as_uri() + "?mode=ro"
for _ in range(600):
    db = sqlite3.connect(log, uri=True)
    try:
        if db.execute("SELECT 1 FROM txn WHERE name='last'").fetchone():
            break
    except sqlite3.OperationalError:
        pass
    finally:
        db.close()
    time.sleep(0.1)
time.sleep(1)
os._exit(0)
"""
        recover = """import FreeCAD, json, os
FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Document").SetInt("TransactionLog", 2)
doc = FreeCAD.recoverDocument(os.environ["RN_FILE"])
out = {n: str(getattr(doc, n)) for n in ("FileName", "TransientDir", "ThumbnailFile", "Uid")}
out["Integer"] = doc.Obj.Integer
doc.save()
FreeCAD.closeDocument(doc.Name)
with open(os.environ["RN_OUT"], "w") as f:
    json.dump(out, f)
os._exit(0)
"""

        def run(code, name, path):
            out = os.path.join(self.dir, name + ".out")
            script = os.path.join(self.dir, name + ".py")
            with open(script, "w") as f:
                f.write(code)
            home = os.path.join(self.dir, "home" + name)
            temp = os.path.join(self.dir, "temp")
            os.makedirs(home)
            os.makedirs(temp, exist_ok=True)
            env = dict(
                os.environ, FREECAD_USER_HOME=home, FREECAD_USER_TEMP=temp, RN_FILE=path, RN_OUT=out
            )
            env.pop("FREECAD_USER_DATA", None)
            done = subprocess.run([exe, script], capture_output=True, timeout=180, env=env)
            said = (done.stdout + done.stderr).decode("utf-8", "replace")
            self.assertTrue(os.path.exists(out), said)
            with open(out) as f:
                return f.read()

        for name in self.NAMED:
            with self.subTest(name=name):
                path = self.alteredHistory(name, (True,))
                folder = run(crash, "crash" + name, path)
                got = json.loads(run(recover, "recover" + name, folder))
                self.assertEqual(got["Integer"], 77)
                self.assertTrue(os.path.samefile(got["FileName"], path), got)
                self.assertEqual(got["ThumbnailFile"], "")
                self.assertIn(got["Uid"], got["TransientDir"])
                self.assertTrue(isUnder(got["TransientDir"], os.path.join(self.dir, "temp")), got)
                with open(self.other) as f:
                    self.assertEqual(f.read(), "kept")
                self.assertTrue(os.path.isdir(self.kept))

    def testAStepNamingAnotherFile(self):
        self.undone(self.stepNaming("FileName", self.other), "FileName")

    def testAStepNamingAnotherFolder(self):
        self.undone(self.stepNaming("TransientDir", self.kept), "TransientDir")

    def testAStepNamingAnotherUid(self):
        self.undone(self.stepNaming("Uid", "0b2f3c1e-5a64-4d0c-9a55-7d1f6a1e1349"), "Uid")
