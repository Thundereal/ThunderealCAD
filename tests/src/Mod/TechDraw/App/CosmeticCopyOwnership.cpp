// SPDX-License-Identifier: LGPL-2.1-or-later

// What a copy of a TechDraw cosmetic list holds (389).
//
// Erasing a cosmetic -- the eraser, the Delete key -- removed its record from
// the view's list and deleted it. The copy of the list an undo and the
// transaction log keep (Property::Copy()) held the SAME record objects, so
// the log, saving that copy on its thread, read a deleted record, and
// FreeCAD crashed; an undo would have put the deleted record back. A copy
// must hold records of its own, and a list given a copy's value back (an
// undo, Paste()) records of its own as well, each the one it copied: the
// same id, format and geometry.

#include "gtest/gtest.h"

#include <chrono>
#include <memory>
#include <string>

#include <Base/Vector3D.h>
#include <App/Application.h>
#include <Mod/TechDraw/App/CenterLine.h>
#include <Mod/TechDraw/App/Cosmetic.h>
#include <Mod/TechDraw/App/CosmeticVertex.h>
#include <Mod/TechDraw/App/PropertyCenterLineList.h>
#include <Mod/TechDraw/App/PropertyCosmeticEdgeList.h>
#include <Mod/TechDraw/App/PropertyCosmeticVertexList.h>
#include <src/App/InitApplication.h>

namespace
{

class CosmeticCopyOwnership: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }
};

template<class List, class Record>
void ownsItsRecords(List& list, Record* record, const char* id)
{
    record->setTag(id);
    record->m_format.m_weight = 0.7;
    list.setValues({record});

    std::unique_ptr<App::Property> copy(list.Copy());
    auto& copied = static_cast<List&>(*copy).getValues();
    ASSERT_EQ(copied.size(), 1u);
    // a record of its own, the same one
    EXPECT_NE(copied[0], record) << "the copy shares the list's record";
    EXPECT_EQ(copied[0]->getTagAsString(), std::string(id));
    EXPECT_DOUBLE_EQ(copied[0]->m_format.m_weight, 0.7);

    // the list given the copy's value back: records of its own as well
    List other;
    other.Paste(*copy);
    ASSERT_EQ(other.getValues().size(), 1u);
    EXPECT_NE(other.getValues()[0], copied[0]) << "the list shares the copy's record";
    EXPECT_EQ(other.getValues()[0]->getTagAsString(), std::string(id));
    EXPECT_DOUBLE_EQ(other.getValues()[0]->m_format.m_weight, 0.7);
}

}  // namespace

TEST_F(CosmeticCopyOwnership, aCosmeticEdgeListsCopyHoldsRecordsOfItsOwn)
{
    TechDraw::PropertyCosmeticEdgeList list;
    auto edge = new TechDraw::CosmeticEdge(Base::Vector3d(-15, -10, 0), Base::Vector3d(15, 10, 0));
    ownsItsRecords(list, edge, "7");
    std::unique_ptr<App::Property> copy(list.Copy());
    auto copied = static_cast<TechDraw::PropertyCosmeticEdgeList&>(*copy).getValues()[0];
    // the geometry, and the points it is remade from
    EXPECT_TRUE(copied->permaStart.IsEqual(edge->permaStart, 1e-9));
    EXPECT_TRUE(copied->permaEnd.IsEqual(edge->permaEnd, 1e-9));
    EXPECT_EQ(copied->m_geometry->getCosmeticTag(), std::string("7"));
}

// A copy of an edge -- what an undo gives the list back -- keeps the points its
// edit panel and Python's Start/End show, and is drawn at a scale as the
// original is (CosmeticEdge::copy() dropped the points)
TEST_F(CosmeticCopyOwnership, aCopiedCosmeticEdgeKeepsItsPointsAndScales)
{
    TechDraw::CosmeticEdge edge(Base::Vector3d(-15, -10, 0), Base::Vector3d(15, 10, 0));
    std::unique_ptr<TechDraw::CosmeticEdge> copied(edge.clone());
    EXPECT_TRUE(copied->permaStart.IsEqual(edge.permaStart, 1e-9))
        << copied->permaStart.x << "," << copied->permaStart.y;
    EXPECT_TRUE(copied->permaEnd.IsEqual(edge.permaEnd, 1e-9))
        << copied->permaEnd.x << "," << copied->permaEnd.y;
    auto here = edge.scaledGeometry(2.0);
    auto there = copied->scaledGeometry(2.0);
    EXPECT_TRUE(here->getStartPoint().IsEqual(there->getStartPoint(), 1e-9));
    EXPECT_TRUE(here->getEndPoint().IsEqual(there->getEndPoint(), 1e-9));
}

TEST_F(CosmeticCopyOwnership, aCentreLineListsCopyHoldsRecordsOfItsOwn)
{
    TechDraw::PropertyCenterLineList list;
    auto line = new TechDraw::CenterLine(Base::Vector3d(0, -18, 0), Base::Vector3d(0, 18, 0));
    ownsItsRecords(list, line, "8");
    std::unique_ptr<App::Property> copy(list.Copy());
    auto copied = static_cast<TechDraw::PropertyCenterLineList&>(*copy).getValues()[0];
    EXPECT_TRUE(copied->m_start.IsEqual(line->m_start, 1e-9));
    EXPECT_TRUE(copied->m_end.IsEqual(line->m_end, 1e-9));
}

TEST_F(CosmeticCopyOwnership, aCosmeticVertexListsCopyHoldsRecordsOfItsOwn)
{
    TechDraw::PropertyCosmeticVertexList list;
    auto vertex = new TechDraw::CosmeticVertex(Base::Vector3d(5, 5, 0));
    vertex->setTag("9");
    list.setValues({vertex});
    std::unique_ptr<App::Property> copy(list.Copy());
    auto& copied = static_cast<TechDraw::PropertyCosmeticVertexList&>(*copy).getValues();
    ASSERT_EQ(copied.size(), 1u);
    EXPECT_NE(copied[0], vertex) << "the copy shares the list's record";
    EXPECT_EQ(copied[0]->getTagAsString(), std::string("9"));
    EXPECT_TRUE(copied[0]->permaPoint.IsEqual(vertex->permaPoint, 1e-9));
    TechDraw::PropertyCosmeticVertexList other;
    other.Paste(*copy);
    EXPECT_NE(other.getValues()[0], copied[0]) << "the list shares the copy's record";
    EXPECT_EQ(other.getValues()[0]->getTagAsString(), std::string("9"));
}

// What a copy costs: a transaction copies a list each time it changes. 500
// cosmetic edges, copied and the copy dropped, timed (printed, not claimed)
TEST_F(CosmeticCopyOwnership, theCostOfCopyingFiveHundredEdges)
{
    TechDraw::PropertyCosmeticEdgeList list;
    std::vector<TechDraw::CosmeticEdge*> edges;
    for (int i = 0; i < 500; ++i) {
        edges.push_back(new TechDraw::CosmeticEdge(Base::Vector3d(0, i, 0), Base::Vector3d(10, i, 0)));
        edges.back()->setTag(std::to_string(i + 1));
    }
    list.setValues(edges);
    const int rounds = 20;
    auto start = std::chrono::steady_clock::now();
    for (int r = 0; r < rounds; ++r) {
        std::unique_ptr<App::Property> copy(list.Copy());
        ASSERT_EQ(static_cast<TechDraw::PropertyCosmeticEdgeList&>(*copy).getValues().size(),
                  500u);
    }
    const double us = std::chrono::duration<double, std::micro>(
                          std::chrono::steady_clock::now() - start)
                          .count()
        / rounds;
    std::printf("COST a copy of 500 cosmetic edges: %.0f us\n", us);
}
