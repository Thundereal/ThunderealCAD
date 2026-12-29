# SPDX-License-Identifier: LGPL-2.1-or-later

"""The shapes of an IFC file are read, by each way the program has and in each schema (register
1429)

On macOS the first shape ended the program, so each way has a console process of its own here,
in which it is the first one."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import FreeCAD

from nativeifc import has_ifcopenshell

# A block of 2 x 3 x 4 m. The same text is right in all the schemas
BLOCK = """ISO-10303-21;
HEADER;
FILE_DESCRIPTION(('ViewDefinition [CoordinationView]'),'2;1');
FILE_NAME('block.ifc','2026-12-30T00:00:00',(''),(''),'','','');
FILE_SCHEMA(('%s'));
ENDSEC;
DATA;
#1=IFCPROJECT('0YvctVUKr0kugbFTf53O9L',$,'Project',$,$,$,$,(#6),#2);
#2=IFCUNITASSIGNMENT((#3));
#3=IFCSIUNIT(*,.LENGTHUNIT.,$,.METRE.);
#4=IFCCARTESIANPOINT((0.,0.,0.));
#5=IFCAXIS2PLACEMENT3D(#4,$,$);
#6=IFCGEOMETRICREPRESENTATIONCONTEXT($,'Model',3,1.E-05,#5,$);
#7=IFCLOCALPLACEMENT($,#5);
#8=IFCCARTESIANPOINT((0.,0.));
#9=IFCAXIS2PLACEMENT2D(#8,$);
#10=IFCRECTANGLEPROFILEDEF(.AREA.,$,#9,2.,3.);
#11=IFCDIRECTION((0.,0.,1.));
#12=IFCEXTRUDEDAREASOLID(#10,#5,#11,4.);
#13=IFCSHAPEREPRESENTATION(#6,'Body','SweptSolid',(#12));
#14=IFCPRODUCTDEFINITIONSHAPE($,$,(#13));
#15=IFCBUILDINGELEMENTPROXY('1YvctVUKr0kugbFTf53O9L',$,'Block',$,$,#7,#14,$,$);
#16=IFCSITE('2YvctVUKr0kugbFTf53O9L',$,'Site',$,$,#7,$,$,.ELEMENT.,$,$,$,$,$);
#17=IFCRELAGGREGATES('3YvctVUKr0kugbFTf53O9L',$,$,$,#1,(#16));
#18=IFCRELCONTAINEDINSPATIALSTRUCTURE('0ZvctVUKr0kugbFTf53O9L',$,$,$,(#15),#16);
ENDSEC;
END-ISO-10303-21;
"""

SCHEMAS = ("IFC2X3", "IFC4", "IFC4X3_ADD2")

# The process: WAY of reading FILE, the volume in m3 to OUT. With SPOILT a library of a schema is
# one that is not there, and one is no library
CHILD = """
import json, os, sys, traceback
import FreeCAD
import nativeifc
way, path = os.environ["IFC_WAY"], os.environ["IFC_FILE"]
told = {}
def solids(doc):
    # (a BIM object and what it is made of may both have the shape)
    shapes = [o.Shape for o in doc.Objects if hasattr(o, "Shape")]
    return max(sum(solid.Volume for solid in shape.Solids) for shape in shapes) / 1e9
try:
    if os.environ.get("IFC_SPOILT"):
        there = nativeifc.schema_libraries()
        told["libraries"] = len(there)
        text = os.path.join(os.path.dirname(path), "ifcopenshell_parse_schema_text.dylib")
        with open(text, "w") as file:
            file.write("no library")
        nativeifc.schema_libraries = lambda: [text + ".none", text] + there
    settings = FreeCAD.ParamGet("User parameter:BaseApp/Preferences/Mod/Arch")
    if way in ("one core", "several cores"):
        settings.SetInt("ifcMulticore", 1 if way == "one core" else 4)
        from importers import importIFC
        importIFC.open(path)
        told["volume"] = solids(FreeCAD.ActiveDocument)
    elif way == "open file":
        import ifcopenshell
        from importers import importIFC
        doc = FreeCAD.newDocument("Block")
        importIFC.insert(ifcopenshell.open(path), doc.Name)
        told["volume"] = solids(doc)
    elif way == "native":
        from nativeifc import ifc_tools
        doc = FreeCAD.newDocument("Block")
        ifc_tools.create_document_object(doc, filename=path, silent=True, shapemode=0, strategy=2)
        doc.recompute()
        told["volume"] = solids(doc)
    elif way == "shape":
        import ifcopenshell, Part
        from importers import importIFCHelper
        settings = importIFCHelper.getGeomSettings(importIFCHelper.getPreferences())
        file = ifcopenshell.open(path)
        product = file.by_type("IfcBuildingElementProxy")[0]
        shape = Part.Shape()
        made = importIFCHelper.createShape(settings, product)
        shape.importBrepFromString(made.geometry.brep_data, False)
        told["volume"] = shape.Volume
except Exception:
    told["error"] = traceback.format_exc()
with open(os.environ["IFC_OUT"], "w") as out:
    json.dump(told, out)
sys.stdout.flush()
os._exit(0)
"""


def consoleExe():
    """The console program beside this build, named after the running one"""
    ext = ".exe" if sys.platform == "win32" else ""
    base = os.path.splitext(os.path.basename(sys.executable))[0]
    for name in (base if base.endswith("Cmd") else base + "Cmd", "FreeCADCmd"):
        exe = os.path.join(FreeCAD.getHomePath(), "bin", name + ext)
        if os.path.isfile(exe):
            return exe
    return None


@unittest.skipUnless(has_ifcopenshell(), "no IfcOpenShell")
class TestIFCGeometry(unittest.TestCase):

    def setUp(self):
        self.exe = consoleExe()
        self.assertTrue(self.exe, "no console program beside this build")
        self.dir = tempfile.mkdtemp(prefix="ifc-geometry-")
        self.addCleanup(shutil.rmtree, self.dir, True)

    def read(self, way, schema="IFC4", **more):
        """What a process of its own tells of the file read this way"""
        folder = tempfile.mkdtemp(dir=self.dir)
        path, out = os.path.join(folder, "block.ifc"), os.path.join(folder, "told.json")
        script, home = os.path.join(folder, "read.py"), os.path.join(folder, "home")
        os.makedirs(home)
        for name, text in ((path, BLOCK % schema), (script, CHILD)):
            with open(name, "w", encoding="ascii") as file:
                file.write(text)
        env = dict(os.environ, FREECAD_USER_HOME=home, IFC_WAY=way, IFC_FILE=path, IFC_OUT=out)
        env.pop("FREECAD_USER_DATA", None)
        env.update(more)
        done = subprocess.run([self.exe, script], capture_output=True, timeout=300, env=env)
        said = (done.stdout + done.stderr).decode("utf-8", "replace")[-1500:]
        self.assertTrue(os.path.exists(out), (way, schema, done.returncode, said))
        with open(out) as file:
            return json.load(file)

    def check(self, way, schema="IFC4", **more):
        told = self.read(way, schema, **more)
        self.assertNotIn("error", told, told.get("error"))
        self.assertAlmostEqual(told["volume"], 24, 4)
        return told

    def testImportedWithOneCore(self):
        self.check("one core")

    def testImportedWithSeveralCores(self):
        self.check("several cores")

    def testImportedFromAnOpenFile(self):
        self.check("open file")

    def testOpenedAsIFC(self):
        self.check("native")

    def testOneShape(self):
        self.check("shape")

    def testEverySchema(self):
        for schema in SCHEMAS:
            for way in ("several cores", "native"):
                with self.subTest(schema=schema, way=way):
                    self.check(way, schema)

    @unittest.skipUnless(sys.platform == "darwin", "the libraries are loaded on macOS alone")
    def testALibraryThatCannotBeLoaded(self):
        told = self.check("native", IFC_SPOILT="1")
        self.assertGreaterEqual(told["libraries"], len(SCHEMAS))
