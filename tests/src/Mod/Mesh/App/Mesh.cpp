#include "gtest/gtest.h"
#include <sstream>
#include <string>
#include <vector>
#include <Base/Reader.h>
#include <Base/Writer.h>
#include <Mod/Mesh/App/Mesh.h>
#include <Mod/Mesh/App/MeshProperties.h>

#include <src/App/InitApplication.h>

// NOLINTBEGIN(cppcoreguidelines-*,readability-*)
TEST(MeshTest, TestDefault)
{
    MeshCore::MeshKernel kernel;
    Base::Vector3f p1 {
        0,
        0,
        0,
    };
    Base::Vector3f p2 {0, 0, 1};
    Base::Vector3f p3 {0, 1, 0};
    kernel.AddFacet(MeshCore::MeshGeomFacet(p1, p2, p3));

    EXPECT_EQ(kernel.CountPoints(), 3);
    EXPECT_EQ(kernel.CountEdges(), 3);
    EXPECT_EQ(kernel.CountFacets(), 1);
}

// A list written as text, as in a folder, is read as it was written: the directions of the
// largest and the smallest curvature came back in each other's place (register 1587)
TEST(MeshTest, CurvatureAsText)
{
    // A list asks the preferences as it is written
    tests::initApplication();
    Mesh::CurvatureInfo info;
    info.fMaxCurvature = 3;
    info.fMinCurvature = 2;
    info.cMaxCurvDir = Base::Vector3f(1, 0, 0);
    info.cMinCurvDir = Base::Vector3f(0, 1, 0.5F);
    Mesh::PropertyCurvatureList list;
    list.setValues(std::vector<Mesh::CurvatureInfo> {info, info});

    Base::StringWriter writer;
    list.Save(writer);
    std::istringstream text("<?xml version='1.0' encoding='utf-8'?>\n<Value>\n"
                            + writer.getString() + "</Value>\n");
    Base::XMLReader reader("Value.xml", text);
    reader.readElement("Value");
    Mesh::PropertyCurvatureList read;
    read.Restore(reader);

    ASSERT_EQ(read.getValues().size(), 2U);
    for (const auto& now : read.getValues()) {
        EXPECT_FLOAT_EQ(now.fMaxCurvature, 3);
        EXPECT_FLOAT_EQ(now.fMinCurvature, 2);
        EXPECT_EQ(now.cMaxCurvDir, info.cMaxCurvDir);
        EXPECT_EQ(now.cMinCurvDir, info.cMinCurvDir);
    }
}
// NOLINTEND(cppcoreguidelines-*,readability-*)
