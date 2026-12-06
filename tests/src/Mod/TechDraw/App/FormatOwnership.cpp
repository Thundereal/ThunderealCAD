// SPDX-License-Identifier: LGPL-2.1-or-later

// What CosmeticExtension::addGeomFormat() leaves alive: the view's list
// keeps CLONES of what it is given (PropertyGeomFormatList::setValues), and
// the copy addGeomFormat() made to hand it was kept nowhere -- one
// TechDraw::GeomFormat leaked per format added (found 2026-12-06 beside the
// restore leak; on main, 257 bytes of heap per format added from Python,
// left after the list was emptied). Counted by GeomFormat::liveCount().

#include "gtest/gtest.h"

#include <set>
#include <string>

#include <Base/Type.h>
#include <App/Application.h>
#include <Mod/TechDraw/App/Cosmetic.h>
#include <Mod/TechDraw/App/CosmeticExtension.h>
#include <Mod/TechDraw/App/PropertyGeomFormatList.h>
#include <src/App/InitApplication.h>

namespace
{

class FormatOwnership: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        if (Base::Type::fromName("TechDraw::GeomFormat").isBad()) {
            TechDraw::GeomFormat::init();
        }
        if (Base::Type::fromName("TechDraw::PropertyGeomFormatList").isBad()) {
            TechDraw::PropertyGeomFormatList::init();
        }
        if (Base::Type::fromName("TechDraw::PropertyCosmeticVertexList").isBad()) {
            TechDraw::PropertyCosmeticVertexList::init();
        }
        if (Base::Type::fromName("TechDraw::PropertyCosmeticEdgeList").isBad()) {
            TechDraw::PropertyCosmeticEdgeList::init();
        }
        if (Base::Type::fromName("TechDraw::PropertyCenterLineList").isBad()) {
            TechDraw::PropertyCenterLineList::init();
        }
        if (Base::Type::fromName("TechDraw::CosmeticExtension").isBad()) {
            TechDraw::CosmeticExtension::init();
        }
    }
};

TEST_F(FormatOwnership, eachFormatAddedIsAliveOnceInTheList)
{
    const int n = 5;
    const long before = TechDraw::GeomFormat::liveCount();
    {
        TechDraw::CosmeticExtension ext;
        std::set<std::string> tags;
        for (int i = 0; i < n; ++i) {
            TechDraw::LineFormat format;
            format.m_weight = 0.5 + i;
            TechDraw::GeomFormat given(i, format);  // the caller's, as TaskLineDecor's
            const std::string tag = ext.addGeomFormat(&given);
            ASSERT_NE(ext.getGeomFormat(tag), nullptr) << "the tag returned is the list's element's";
            EXPECT_NE(tag, given.getTagAsString()) << "the element has a tag of its own, as before";
            tags.insert(tag);
        }
        ASSERT_EQ(ext.GeomFormats.getSize(), n);
        EXPECT_EQ(tags.size(), static_cast<size_t>(n));
        EXPECT_EQ(TechDraw::GeomFormat::liveCount() - before, n)
            << "alive with " << n << " added: the list's own, nothing beside them";
    }
    EXPECT_EQ(TechDraw::GeomFormat::liveCount(), before)
        << "the extension destroyed: no format left alive";
}

}  // namespace
