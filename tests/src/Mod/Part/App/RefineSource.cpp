// SPDX-License-Identifier: LGPL-2.1-or-later

// GenericShapeMapper::init: what a face of an output that is no face of the
// input is taken to be made of, where the algorithm's own history does not
// say. A refine hands out such faces: one whose edges were fused is made
// again on its surface and keeps only the edges that were not fused.
//
// Where such a face shares one edge with the input, every face of the input
// at that edge is a candidate, and those on the output face's surface are
// its sources. The face it was before is one; a neighbour on the same
// cylinder across that edge is another, and is not what it was made of. The
// candidates were walked in the order of a map keyed by their addresses and
// the first on the surface taken, so the same feature recomputed twice in
// one process named its faces after one or the other (register 1085).

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <numbers>
#include <string>
#include <vector>

#include <BRepAlgoAPI_Cut.hxx>
#include <BRepBuilderAPI_Copy.hxx>
#include <BRepBuilderAPI_MakeFace.hxx>
#include <BRepBuilderAPI_MakeVertex.hxx>
#include <BRepCheck_Analyzer.hxx>
#include <BRepClass3d_SolidExplorer.hxx>
#include <BRepExtrema_DistShapeShape.hxx>
#include <BRepGProp.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepTools_ReShape.hxx>
#include <BRep_Builder.hxx>
#include <BRep_Tool.hxx>
#include <GProp_GProps.hxx>
#include <Geom_CylindricalSurface.hxx>
#include <TopExp.hxx>
#include <TopExp_Explorer.hxx>
#include <TopoDS.hxx>
#include <TopoDS_Compound.hxx>
#include <TopoDS_Edge.hxx>
#include <TopoDS_Face.hxx>
#include <TopoDS_Shell.hxx>
#include <TopoDS_Vertex.hxx>
#include <gp_Ax3.hxx>

#include <Mod/Part/App/TopoShape.h>
#include <Mod/Part/App/TopoShapeOpCode.h>

#include "src/App/InitApplication.h"

using Part::GenericShapeMapper;
using Part::TopoShape;

class RefineSourceTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        surface = new Geom_CylindricalSurface(gp_Ax3(gp_Pnt(), gp_Dir(0, 0, 1), gp_Dir(1, 0, 0)),
                                              5.0);
    }

    /// Half of the cylinder between two heights, away from where its angle
    /// starts over
    TopoDS_Face patch(double low, double high) const
    {
        return BRepBuilderAPI_MakeFace(surface,
                                       std::numbers::pi / 2,
                                       3 * std::numbers::pi / 2,
                                       low,
                                       high,
                                       1e-7)
            .Face();
    }

    /// The edge of a patch that lies at one height
    static TopoDS_Edge edgeAt(const TopoDS_Shape& face, double z)
    {
        for (TopExp_Explorer it(face, TopAbs_EDGE); it.More(); it.Next()) {
            TopoDS_Vertex first, last;
            TopExp::Vertices(TopoDS::Edge(it.Current()), first, last);
            if (std::fabs(BRep_Tool::Pnt(first).Z() - z) < 1e-9
                && std::fabs(BRep_Tool::Pnt(last).Z() - z) < 1e-9) {
                return TopoDS::Edge(it.Current());
            }
        }
        return {};
    }

    /// Have `is`, an edge of another face on the surface, stand where `was`
    /// does, with its vertices
    static void put(BRepTools_ReShape& reshape, const TopoDS_Edge& was, const TopoDS_Edge& is)
    {
        const TopoDS_Edge a = TopoDS::Edge(was.Oriented(TopAbs_FORWARD));
        const TopoDS_Edge b = TopoDS::Edge(is.Oriented(TopAbs_FORWARD));
        TopoDS_Vertex a1, a2, b1, b2;
        TopExp::Vertices(a, a1, a2);
        TopExp::Vertices(b, b1, b2);
        const bool along = BRep_Tool::Pnt(a1).Distance(BRep_Tool::Pnt(b1)) < 1e-6;
        reshape.Replace(a, along ? b : TopoDS::Edge(b.Reversed()));
        reshape.Replace(a1.Oriented(TopAbs_FORWARD),
                        (along ? b1 : b2).Oriented(TopAbs_FORWARD));
        reshape.Replace(a2.Oriented(TopAbs_FORWARD),
                        (along ? b2 : b1).Oriented(TopAbs_FORWARD));
    }

    /// The same patch with a hole through its middle
    TopoDS_Face patchWithAHole(double low, double high) const
    {
        const double mid = 0.5 * (low + high);
        const TopoDS_Shape box =
            BRepPrimAPI_MakeBox(gp_Pnt(-7, -1, mid - 1), 4.0, 2.0, 2.0).Shape();
        const TopoDS_Shape cut = BRepAlgoAPI_Cut(patch(low, high), box).Shape();
        TopExp_Explorer it(cut, TopAbs_FACE);
        return it.More() ? TopoDS::Face(it.Current()) : TopoDS_Face();
    }

    /// A face of its own beside another, on the same surface: it can take
    /// an edge of another face there only with the curve that edge has on
    /// that surface
    static TopoDS_Face again(const TopoDS_Face& face)
    {
        return TopoDS::Face(BRepBuilderAPI_Copy(face, Standard_False).Shape());
    }

    /// A face between two heights whose edges there are the edges of other
    /// faces: all else of it stays its own
    static TopoDS_Face sharing(const TopoDS_Face& face,
                               double low,
                               double high,
                               const TopoDS_Edge& atLow,
                               const TopoDS_Edge& atHigh)
    {
        BRepTools_ReShape reshape;
        if (!atLow.IsNull()) {
            put(reshape, edgeAt(face, low), atLow);
        }
        if (!atHigh.IsNull()) {
            put(reshape, edgeAt(face, high), atHigh);
        }
        return TopoDS::Face(reshape.Apply(face));
    }

    TopoDS_Face patchSharing(double low,
                             double high,
                             const TopoDS_Edge& atLow,
                             const TopoDS_Edge& atHigh) const
    {
        return sharing(patch(low, high), low, high, atLow, atHigh);
    }

    static TopoDS_Shape shellOf(const std::vector<TopoDS_Shape>& faces)
    {
        BRep_Builder builder;
        TopoDS_Shell shell;
        builder.MakeShell(shell);
        for (const auto& face : faces) {
            builder.Add(shell, face);
        }
        return shell;
    }

    static TopoDS_Shape compoundOf(const std::vector<TopoDS_Shape>& faces)
    {
        BRep_Builder builder;
        TopoDS_Compound compound;
        builder.MakeCompound(compound);
        for (const auto& face : faces) {
            builder.Add(compound, face);
        }
        return compound;
    }

    static int wires(const TopoDS_Shape& face)
    {
        int count = 0;
        for (TopExp_Explorer it(face, TopAbs_WIRE); it.More(); it.Next()) {
            ++count;
        }
        return count;
    }

    /// Whether the point the kernel finds inside one face lies on another
    static bool pointOfLiesOn(const TopoDS_Shape& of, const TopoDS_Shape& on)
    {
        gp_Pnt pnt;
        if (!BRepClass3d_SolidExplorer::FindAPointInTheFace(TopoDS::Face(of), pnt)) {
            ADD_FAILURE() << "no point found in a face";
            return false;
        }
        BRepExtrema_DistShapeShape dist(BRepBuilderAPI_MakeVertex(pnt).Vertex(), on);
        return dist.IsDone() && dist.NbSolution() > 0 && dist.Value() < 1e-6;
    }

    /// The faces of the input handed in for a face of the output, by their
    /// numbers in the input
    static std::vector<int> sourcesOf(const TopoShape& src,
                                      const TopoDS_Shape& dst,
                                      const TopoDS_Shape& face,
                                      GenericShapeMapper::Walk walk)
    {
        GenericShapeMapper mapper;
        mapper.walk = walk;
        mapper.init(src, dst);
        std::vector<int> res;
        for (int i = 1; i <= static_cast<int>(src.countSubShapes(TopAbs_FACE)); ++i) {
            if (holds(mapper.modified(src.getSubShape(TopAbs_FACE, i)), face)) {
                res.push_back(i);
            }
        }
        return res;
    }

    static double area(const TopoDS_Shape& shape)
    {
        GProp_GProps props;
        BRepGProp::SurfaceProperties(shape, props);
        return props.Mass();
    }

    static int sharedEdges(const TopoShape& with, const TopoDS_Shape& face)
    {
        int count = 0;
        for (TopExp_Explorer it(face, TopAbs_EDGE); it.More(); it.Next()) {
            count += with.findShape(it.Current()) ? 1 : 0;
        }
        return count;
    }

    static bool holds(const std::vector<TopoDS_Shape>& shapes, const TopoDS_Shape& shape)
    {
        return std::any_of(shapes.begin(), shapes.end(), [&](const TopoDS_Shape& s) {
            return s.IsSame(shape);
        });
    }

    /// Every name of the output, its sources tried in the order given
    static std::vector<std::string>
    names(const TopoShape& src, const TopoDS_Shape& dst, GenericShapeMapper::Walk walk)
    {
        GenericShapeMapper mapper;
        mapper.walk = walk;
        mapper.init(src, dst);
        TopoShape out(2);
        out.makESHAPE(dst, mapper, {src}, Part::OpCodes::Refine);
        std::vector<std::string> res;
        for (const char* type : {"Face", "Edge", "Vertex"}) {
            const TopAbs_ShapeEnum kind = TopoShape::shapeType(type);
            for (int i = 1; i <= static_cast<int>(out.countSubShapes(kind)); ++i) {
                const auto indexed = Data::IndexedName::fromConst(type, i);
                res.push_back(indexed.toString() + "=" + out.getMappedName(indexed).toString());
            }
        }
        return res;
    }

    static std::string nameOf(const std::vector<std::string>& all,
                              const TopoDS_Shape& dst,
                              const TopoDS_Shape& face)
    {
        const TopoShape out(dst);
        const std::string key = "Face" + std::to_string(out.findShape(face)) + "=";
        for (const auto& name : all) {
            if (name.rfind(key, 0) == 0) {
                return name.substr(key.size());
            }
        }
        return {};
    }

    Handle(Geom_CylindricalSurface) surface;
};

// A lower and an upper face of one cylinder with the edge between them; the
// lower one made again with that edge alone kept, as a refine leaves a face
// whose other edges it fused. It is named after the lower face, which it
// was, and not after the upper one: whichever of the two is tried first,
// and with the faces turned round as well.
TEST_F(RefineSourceTest, aFaceMadeAgainIsNamedAfterTheFaceItWas)
{
    for (bool turned : {false, true}) {
        SCOPED_TRACE(turned ? "faces reversed" : "faces forward");
        const TopoDS_Face plainUpper = patch(10.0, 16.0);
        const TopoDS_Edge between = edgeAt(plainUpper, 10.0);
        ASSERT_FALSE(between.IsNull());
        const TopoDS_Face plainWas = patchSharing(0.0, 10.0, TopoDS_Edge(), between);
        const TopoDS_Face plainIs = patchSharing(0.0, 10.0, TopoDS_Edge(), between);
        ASSERT_TRUE(BRepCheck_Analyzer(plainWas).IsValid());
        ASSERT_TRUE(BRepCheck_Analyzer(plainIs).IsValid());
        const TopoDS_Shape upper = turned ? plainUpper.Reversed() : TopoDS_Shape(plainUpper);
        const TopoDS_Shape was = turned ? plainWas.Reversed() : TopoDS_Shape(plainWas);
        const TopoDS_Shape is = turned ? plainIs.Reversed() : TopoDS_Shape(plainIs);

        // The upper face first: were the first face met taken, it would be
        // the wrong one
        const TopoShape src(shellOf({upper, was}), 1);
        const TopoDS_Shape dst = compoundOf({is, upper});

        // The model is what it is said to be
        ASSERT_FALSE(is.IsSame(was));
        ASSERT_EQ(src.findShape(is), 0);
        ASSERT_EQ(sharedEdges(src, is), 1);
        ASSERT_EQ(src.findShape(upper), 1);
        ASSERT_EQ(src.findShape(was), 2);
        ASSERT_NEAR(area(is), area(was), 1e-6);
        ASSERT_GT(area(is), area(upper) + 1.0);

        for (auto walk : {GenericShapeMapper::Walk::Met, GenericShapeMapper::Walk::MetBackward}) {
            EXPECT_EQ(sourcesOf(src, dst, is, walk), std::vector<int> {2})
                << "walk " << static_cast<int>(walk);
        }

        const auto forward = names(src, dst, GenericShapeMapper::Walk::Met);
        const auto backward = names(src, dst, GenericShapeMapper::Walk::MetBackward);
        EXPECT_EQ(forward, backward);
        for (const auto& all : {forward, backward}) {
            // the face of the lower area has the lower face's name in it,
            // the upper face its own as it was
            EXPECT_EQ(nameOf(all, dst, is).rfind("Face2;", 0), 0u) << nameOf(all, dst, is);
            EXPECT_EQ(nameOf(all, dst, upper).rfind("Face1", 0), 0u) << nameOf(all, dst, upper);
        }
    }
}

// The same with a hole through the lower face's middle: the point that
// tells the face from its neighbour is taken in the face, not in its hole
TEST_F(RefineSourceTest, aFaceWithAHoleMadeAgainIsNamedAfterTheFaceItWas)
{
    const TopoDS_Face upper = patch(10.0, 16.0);
    const TopoDS_Edge between = edgeAt(upper, 10.0);
    const TopoDS_Face holed = patchWithAHole(0.0, 10.0);
    ASSERT_FALSE(holed.IsNull());
    const TopoDS_Face was = sharing(holed, 0.0, 10.0, TopoDS_Edge(), between);
    const TopoDS_Face is = sharing(again(holed), 0.0, 10.0, TopoDS_Edge(), between);

    const TopoShape src(shellOf({upper, was}), 1);
    const TopoDS_Shape dst = compoundOf({is, upper});

    ASSERT_TRUE(BRepCheck_Analyzer(was).IsValid());
    ASSERT_TRUE(BRepCheck_Analyzer(is).IsValid());
    ASSERT_EQ(wires(was), 2);
    ASSERT_EQ(wires(is), 2);
    ASSERT_LT(area(is), area(patch(0.0, 10.0)) - 1.0);
    ASSERT_NEAR(area(is), area(was), 1e-6);
    ASSERT_EQ(src.findShape(is), 0);
    ASSERT_EQ(sharedEdges(src, is), 1);
    ASSERT_EQ(src.findShape(was), 2);

    for (auto walk : {GenericShapeMapper::Walk::Met, GenericShapeMapper::Walk::MetBackward}) {
        EXPECT_EQ(sourcesOf(src, dst, is, walk), std::vector<int> {2})
            << "walk " << static_cast<int>(walk);
    }
    EXPECT_EQ(names(src, dst, GenericShapeMapper::Walk::Met),
              names(src, dst, GenericShapeMapper::Walk::MetBackward));
}

// The two faces joined into one that keeps an edge of each: both are what
// it was made of, both are handed in, and the first of their names is the
// joined face's name, as for every element that has several sources.
TEST_F(RefineSourceTest, aJoinedFaceHasEveryFaceItJoins)
{
    const TopoDS_Face upper = patch(10.0, 16.0);
    const TopoDS_Face lower = patchSharing(0.0, 10.0, TopoDS_Edge(), edgeAt(upper, 10.0));
    const TopoDS_Face joined =
        sharing(patch(0.0, 16.0), 0.0, 16.0, edgeAt(lower, 0.0), edgeAt(upper, 16.0));

    const TopoShape src(shellOf({lower, upper}), 1);
    const TopoDS_Shape dst = compoundOf({joined});

    ASSERT_TRUE(BRepCheck_Analyzer(joined).IsValid());
    ASSERT_EQ(src.findShape(joined), 0);
    ASSERT_EQ(sharedEdges(src, joined), 2);
    ASSERT_NEAR(area(joined), area(lower) + area(upper), 1e-6);

    for (auto walk : {GenericShapeMapper::Walk::Met, GenericShapeMapper::Walk::MetBackward}) {
        EXPECT_EQ(sourcesOf(src, dst, joined, walk), (std::vector<int> {1, 2}))
            << "walk " << static_cast<int>(walk);
    }

    const auto forward = names(src, dst, GenericShapeMapper::Walk::Met);
    const auto backward = names(src, dst, GenericShapeMapper::Walk::MetBackward);
    EXPECT_EQ(forward, backward);
    for (const auto& all : {forward, backward}) {
        EXPECT_EQ(nameOf(all, dst, joined).rfind("Face1;", 0), 0u) << nameOf(all, dst, joined);
    }
}

// Where no point tells: a narrow strip along the edge between the two
// faces holds the point of neither. One face is handed in all the same, the
// first that is met at the strip's edges, and the same one whichever end
// the candidates are tried from: the order met decides here and nothing of
// the day's addresses.
TEST_F(RefineSourceTest, whereNoPointTellsTheFirstFaceMetIsTaken)
{
    const TopoDS_Face upper = patch(10.0, 16.0);
    const TopoDS_Edge between = edgeAt(upper, 10.0);
    const TopoDS_Face lower = patchSharing(0.0, 10.0, TopoDS_Edge(), between);
    const TopoDS_Face strip = patchSharing(10.0, 10.5, between, TopoDS_Edge());

    const TopoShape src(shellOf({lower, upper}), 1);
    const TopoDS_Shape dst = compoundOf({strip});

    ASSERT_TRUE(BRepCheck_Analyzer(strip).IsValid());
    ASSERT_EQ(src.findShape(strip), 0);
    ASSERT_EQ(sharedEdges(src, strip), 1);
    ASSERT_FALSE(pointOfLiesOn(lower, strip));
    ASSERT_FALSE(pointOfLiesOn(upper, strip));

    const auto atTheEdge =
        src.findAncestorsShapes(src.getSubShape(TopAbs_EDGE, src.findShape(between)), TopAbs_FACE);
    ASSERT_EQ(atTheEdge.size(), 2u);
    const std::vector<int> first {src.findShape(atTheEdge.front())};

    for (auto walk : {GenericShapeMapper::Walk::Met, GenericShapeMapper::Walk::MetBackward}) {
        EXPECT_EQ(sourcesOf(src, dst, strip, walk), first) << "walk " << static_cast<int>(walk);
    }
    EXPECT_EQ(names(src, dst, GenericShapeMapper::Walk::Met),
              names(src, dst, GenericShapeMapper::Walk::MetBackward));
}
