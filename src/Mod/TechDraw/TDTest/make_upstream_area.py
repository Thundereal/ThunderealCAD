# Makes UpstreamAreaDimension.FCStd, the fixture AreaDimensionTest reads
# (register 542). Run it under UPSTREAM FreeCAD 26.3, not this one:
#   UPFIX_OUT=<where to save the .FCStd> UPFIX_TEMPLATE=<an A4 template .svg>
#   FreeCADCmd -c "exec(open('make_upstream_area.py').read())"
# It is not a test and is not run by the suite.
# The document keeps UPFIX_TEMPLATE as it is given: run it in the folder that
# holds the template and give the bare file name (TestTemplate.svg), so that
# no folder of the box that made it is in the document (register 1001).
import os
import FreeCAD
import Part
import TechDraw

out = os.environ["UPFIX_OUT"]
doc = FreeCAD.newDocument("UpstreamArea")
page = doc.addObject("TechDraw::DrawPage", "Page")
tpl = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
tpl.Template = os.environ["UPFIX_TEMPLATE"]
page.Template = tpl
plate = Part.makeBox(40, 20, 5).cut(
    Part.makeCylinder(5, 5, FreeCAD.Vector(20, 10, 0)))
src = doc.addObject("Part::Feature", "Plate")
src.Shape = plate
view = doc.addObject("TechDraw::DrawViewPart", "View")
page.addView(view)
view.Source = [src]
view.Direction = (0.0, 0.0, 1.0)
view.Scale = 1.0
doc.recompute()
faces = [n for n in view.getFaceNames()] if hasattr(view, "getFaceNames") else []
print("UPFIX faces", faces)
for name, actual in (("AreaNet", True), ("AreaOuter", False)):
    dim = doc.addObject("TechDraw::DrawViewDimension", name)
    dim.Type = "Area"
    dim.References2D = [(view, "Face0")]
    dim.MeasureType = "Projected"
    if hasattr(dim, "UseActualArea"):
        dim.UseActualArea = actual
    page.addView(dim)
doc.recompute()
for name in ("AreaNet", "AreaOuter"):
    d = doc.getObject(name)
    print("UPFIX", name, d.Type, d.getRawValue(), d.getText() if hasattr(d, "getText") else "")
doc.saveAs(out)
print("UPFIX saved", out, FreeCAD.Version()[:4])
