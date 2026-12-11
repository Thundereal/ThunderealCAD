// SPDX-License-Identifier: LGPL-2.1-or-later

// A projected face with holes cuts them out, whichever way a hole's wire
// runs (register 381). The wire joiner's face finder gives a face its holes
// as further wires, each oriented as the joiner left it; one running the way
// the outer wire does was counted in, not cut out: a plate with a pocket's
// outline as its hole measured 7122 for 4765 (its area dimensions and the
// Area annotation read Face::toOccFace), and a geometric hatch clipped to
// DrawGeomHatch::faceFromWires covered the hole.

#include "gtest/gtest.h"

#include <cmath>
#include <vector>

#include <BRepBuilderAPI_MakePolygon.hxx>
#include <BRepGProp.hxx>
#include <GProp_GProps.hxx>
#include <gp_Pnt.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Wire.hxx>

#include <Mod/TechDraw/App/DrawGeomHatch.h>
#include <Mod/TechDraw/App/Geometry.h>

namespace
{

// an axis-aligned square, counter-clockwise seen from +Z
TopoDS_Wire square(double x0, double y0, double size)
{
    BRepBuilderAPI_MakePolygon poly(gp_Pnt(x0, y0, 0.0),
                                    gp_Pnt(x0 + size, y0, 0.0),
                                    gp_Pnt(x0 + size, y0 + size, 0.0),
                                    gp_Pnt(x0, y0 + size, 0.0),
                                    /*Close*/ Standard_True);
    return poly.Wire();
}

double areaOf(const TopoDS_Face& face)
{
    GProp_GProps props;
    BRepGProp::SurfaceProperties(face, props);
    return props.Mass();
}

// a 10 x 10 square with a 2 x 2 hole in it, the hole's wire running the
// same way as the outer one's
std::vector<TopoDS_Wire> plateWithHole()
{
    return {square(0.0, 0.0, 10.0), square(4.0, 4.0, 2.0)};
}

}  // namespace

TEST(FaceHoles, toOccFaceCutsTheHoleOut)
{
    TechDraw::Face face;
    for (const auto& wire : plateWithHole()) {
        face.wires.push_back(new TechDraw::Wire(wire, /*allowCrazy*/ false));
    }
    TopoDS_Face occ = face.toOccFace();
    ASSERT_FALSE(occ.IsNull());
    EXPECT_NEAR(std::fabs(areaOf(occ)), 96.0, 1e-6) << "the outline less the hole, not plus it";
}

TEST(FaceHoles, aGeometricHatchIsClippedToTheFaceLessItsHoles)
{
    TopoDS_Face occ = TechDraw::DrawGeomHatch::faceFromWires(plateWithHole());
    ASSERT_FALSE(occ.IsNull());
    EXPECT_NEAR(std::fabs(areaOf(occ)), 96.0, 1e-6) << "the hatch would cover the hole";
}

TEST(FaceHoles, aFaceOfOneWireIsAsBefore)
{
    TechDraw::Face face;
    face.wires.push_back(new TechDraw::Wire(square(0.0, 0.0, 10.0), false));
    EXPECT_NEAR(std::fabs(areaOf(face.toOccFace())), 100.0, 1e-6);
    EXPECT_NEAR(std::fabs(areaOf(TechDraw::DrawGeomHatch::faceFromWires({square(0.0, 0.0, 10.0)}))),
                100.0,
                1e-6);
}
