// SPDX-License-Identifier: LGPL-2.1-or-later

#include "gtest/gtest.h"
#include <Mod/Part/App/TopoShape.h>

#include <BRepBuilderAPI_MakeEdge.hxx>
#include <BRepPrimAPI_MakeBox.hxx>
#include <BRepPrimAPI_MakeCone.hxx>
#include <BRepPrimAPI_MakeCylinder.hxx>
#include <TopoDS.hxx>
#include <gp_Ax2.hxx>
#include <gp_Circ.hxx>
#include <gp_Lin.hxx>

// clang-format off
TEST(TopoShape, TestElementTypeFace1)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex("Face1"),
              std::make_pair(std::string("Face"), 1UL));
}

TEST(TopoShape, TestElementTypeEdge12)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex("Edge12"),
              std::make_pair(std::string("Edge"), 12UL));
}

TEST(TopoShape, TestElementTypeVertex3)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex("Vertex3"),
              std::make_pair(std::string("Vertex"), 3UL));
}

TEST(TopoShape, TestElementTypeFacer)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex("Facer"),
              std::make_pair(std::string(), 0UL));
}

TEST(TopoShape, TestElementTypeVertex)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex("Vertex"),
              std::make_pair(std::string(), 0UL));
}

TEST(TopoShape, TestElementTypeEmpty)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex(""),
              std::make_pair(std::string(), 0UL));
}

TEST(TopoShape, TestElementTypeNull)
{
    EXPECT_EQ(Part::TopoShape::getElementTypeAndIndex(nullptr),
              std::make_pair(std::string(), 0UL));
}

TEST(TopoShape, TestTypeFace1)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex("Face1"),
              std::make_pair(std::string("Face"), 1UL));
}

TEST(TopoShape, TestTypeEdge12)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex("Edge12"),
              std::make_pair(std::string("Edge"), 12UL));
}

TEST(TopoShape, TestTypeVertex3)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex("Vertex3"),
              std::make_pair(std::string("Vertex"), 3UL));
}

TEST(TopoShape, TestTypeFacer)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex("Facer"),
              std::make_pair(std::string("Facer"), 0UL));
}

TEST(TopoShape, TestTypeVertex)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex("Vertex"),
              std::make_pair(std::string("Vertex"), 0UL));
}

TEST(TopoShape, TestTypeEmpty)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex(""),
              std::make_pair(std::string(), 0UL));
}

TEST(TopoShape, TestTypeNull)
{
    EXPECT_EQ(Part::TopoShape::getTypeAndIndex(nullptr),
              std::make_pair(std::string(), 0UL));
}

// The point a view turns about to look at a shape from all sides (register
// 1497): an arc's center and the middle of a round face's axis, which their
// centers of gravity lie beside
TEST(TopoShape, turningCenter)
{
    auto at = [](const TopoDS_Shape& shape) {
        Base::Vector3d center;
        EXPECT_TRUE(Part::TopoShape(shape).getTurningCenter(center));
        return center;
    };
    auto beside = [](const TopoDS_Shape& shape) {
        Base::Vector3d center;
        EXPECT_TRUE(Part::TopoShape(shape).getCenterOfGravity(center));
        return center;
    };
    const gp_Ax2 axis(gp_Pnt(1, 2, 3), gp_Dir(0, 1, 0));
    const TopoDS_Shape arc = BRepBuilderAPI_MakeEdge(gp_Circ(axis, 5.0), 0.2, 1.4).Edge();
    EXPECT_LT((at(arc) - Base::Vector3d(1, 2, 3)).Length(), 1e-9);
    EXPECT_GT((beside(arc) - Base::Vector3d(1, 2, 3)).Length(), 4.0);

    BRepPrimAPI_MakeCylinder pin(axis, 5.0, 8.0, 1.2);
    const TopoDS_Shape round = pin.Cylinder().LateralFace();
    EXPECT_LT((at(round) - Base::Vector3d(1, 6, 3)).Length(), 1e-9);
    EXPECT_GT((beside(round) - Base::Vector3d(1, 6, 3)).Length(), 4.0);

    BRepPrimAPI_MakeCone cone(axis, 5.0, 2.0, 6.0, 1.2);
    EXPECT_LT((at(cone.Cone().LateralFace()) - Base::Vector3d(1, 5, 3)).Length(), 1e-9);

    // Anything else: its center of gravity
    const TopoDS_Shape line = BRepBuilderAPI_MakeEdge(gp_Pnt(0, 0, 0), gp_Pnt(4, 0, 2)).Edge();
    EXPECT_LT((at(line) - Base::Vector3d(2, 0, 1)).Length(), 1e-9);
    const TopoDS_Shape box = BRepPrimAPI_MakeBox(2.0, 4.0, 6.0).Shape();
    EXPECT_LT((at(box) - Base::Vector3d(1, 2, 3)).Length(), 1e-9);
    Base::Vector3d none;
    EXPECT_FALSE(Part::TopoShape().getTurningCenter(none));
}
// clang-format on
