// SPDX-License-Identifier: LGPL-2.1-or-later

// A mesh level's twin is meshed through Part::meshShape (register 425), so
// that a level is made in a mesh helper when Workers/MeshInWorker says so,
// and so that it carries meshShape's parameters -- AllowQualityDecrease
// among them, which is what lets a coarser level replace the finer display
// mesh its structure copy brings along.
//
// MeshLevelBuild.cpp tested OCC_VERSION_HEX without including
// Standard_Version.hxx: the macro was undefined there, every version test
// false, and meshForLevel took the old call, BRepMesh_IncrementalMesh in
// this process without AllowQualityDecrease. The level was never counted as
// "a level's copy", never reached a helper, and a copy that already carried
// a finer mesh kept it.
//
// No document and no application: with no application meshShape meshes
// here (Part::meshInWorker), which is all the parameters need.

#include <gtest/gtest.h>

#include <BRepBuilderAPI_Copy.hxx>
#include <BRepMesh_IncrementalMesh.hxx>
#include <BRepPrimAPI_MakeSphere.hxx>
#include <BRep_Tool.hxx>
#include <Poly_Triangulation.hxx>
#include <TopExp_Explorer.hxx>
#include <TopLoc_Location.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Shape.hxx>

#include <Mod/Part/App/MeshService.h>
#include <Mod/Part/Gui/MeshLevelSource.h>

namespace
{

long triangles(const TopoDS_Shape& shape)
{
    long n = 0;
    for (TopExp_Explorer xp(shape, TopAbs_FACE); xp.More(); xp.Next()) {
        TopLoc_Location loc;
        const Handle(Poly_Triangulation) tri =
            BRep_Tool::Triangulation(TopoDS::Face(xp.Current()), loc);
        if (!tri.IsNull()) {
            n += tri->NbTriangles();
        }
    }
    return n;
}

long levelCalls()
{
    const auto info = Part::meshServiceInfo();
    const auto it = info.calls.find("a level's copy");
    return it == info.calls.end() ? 0 : it->second;
}

}  // namespace

// The twin of a shape the view has meshed finely: a structure copy that
// carries the display mesh. A level asked 50 times coarser replaces it.
TEST(MeshLevelTwin, CoarserLevelReplacesTheFinerCopiedMesh)
{
    const TopoDS_Shape shape = BRepPrimAPI_MakeSphere(100.0).Shape();
    BRepMesh_IncrementalMesh(shape, 0.1, Standard_False, 0.5, Standard_True);
    const long fine = triangles(shape);
    ASSERT_GT(fine, 10000);

    // the copy keeps the triangulation, as the level twins' copies do
    const TopoDS_Shape twin = BRepBuilderAPI_Copy(shape, Standard_True, Standard_True).Shape();
    ASSERT_EQ(triangles(twin), fine);

    const long calls0 = levelCalls();
    bool outOfMemory = true;
    EXPECT_TRUE(PartGui::meshLevelTwin(twin, 5.0, 0.5, &outOfMemory));
    EXPECT_FALSE(outOfMemory);

    // through Part::meshShape: counted as a level's copy
    EXPECT_EQ(levelCalls() - calls0, 1);
    // coarser for real: a tenth of the fine mesh at most (a deflection of 5
    // on a sphere of radius 100 is some hundreds of triangles)
    const long coarse = triangles(twin);
    EXPECT_GT(coarse, 0);
    EXPECT_LT(coarse, fine / 10) << "fine " << fine << ", the level " << coarse;
}
