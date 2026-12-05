// SPDX-License-Identifier: LGPL-2.1-or-later

// Who owns what a TechDraw list property makes when it is restored.
//
// A page with formats on its views' edges leaked one TechDraw::GeomFormat per
// format, every time the page was opened (the macOS allocation history and
// heaptrack, 2026-12-05): PropertyGeomFormatList keeps CLONES of what
// setValues() is given, and Restore() made each format, handed them to
// setValues() and kept them nowhere. The formats are counted here as objects
// alive in the process (GeomFormat::liveCount(), a test aid): a list
// restored and then destroyed leaves the count as it found it.

#include "gtest/gtest.h"

#include <sstream>
#include <string>

#include <Base/Reader.h>
#include <Base/Type.h>
#include <Base/Writer.h>
#include <App/Application.h>
#include <Mod/TechDraw/App/Cosmetic.h>
#include <Mod/TechDraw/App/PropertyGeomFormatList.h>
#include <src/App/InitApplication.h>

namespace
{

class RestoreOwnership: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        // the types a restore makes by name, as the module's init registers them
        if (Base::Type::fromName("TechDraw::GeomFormat").isBad()) {
            TechDraw::GeomFormat::init();
        }
        if (Base::Type::fromName("TechDraw::PropertyGeomFormatList").isBad()) {
            TechDraw::PropertyGeomFormatList::init();
        }
    }

    /// A list of `n` formats, as a document stores it
    static std::string savedList(int n)
    {
        TechDraw::PropertyGeomFormatList list;
        std::vector<TechDraw::GeomFormat*> made;
        for (int i = 0; i < n; ++i) {
            TechDraw::LineFormat format;
            format.m_weight = 0.5 + i;
            made.push_back(new TechDraw::GeomFormat(i, format));
        }
        list.setValues(made);  // clones them
        for (auto* f : made) {
            delete f;
        }
        Base::StringWriter writer;
        writer.setForceXML(1);
        list.Save(writer);
        return writer.getString();
    }

    static void restore(TechDraw::PropertyGeomFormatList& list, const std::string& xml)
    {
        std::string doc =
            R"(<?xml version="1.0" encoding="UTF-8"?><document>)" + xml + "</document>";
        std::istringstream stream(doc);
        Base::XMLReader reader("Document.xml", stream);
        list.Restore(reader);
    }
};

TEST_F(RestoreOwnership, aRestoredFormatListHoldsWhatItRestoredAndNothingMore)
{
    const int n = 7;
    const std::string xml = savedList(n);
    const long before = TechDraw::GeomFormat::liveCount();
    {
        TechDraw::PropertyGeomFormatList list;
        restore(list, xml);
        ASSERT_EQ(list.getSize(), n);
        EXPECT_EQ(TechDraw::GeomFormat::liveCount() - before, n)
            << "alive while the restored list is: the list's own " << n
            << " and nothing beside them";
        EXPECT_DOUBLE_EQ(list.getValues()[3]->m_format.m_weight, 3.5);
    }
    EXPECT_EQ(TechDraw::GeomFormat::liveCount(), before)
        << "the restored list destroyed: no format of it left alive";
}

TEST_F(RestoreOwnership, restoringTwiceLeavesNothingOfTheFirst)
{
    const std::string xml = savedList(4);
    const long before = TechDraw::GeomFormat::liveCount();
    {
        TechDraw::PropertyGeomFormatList list;
        restore(list, xml);
        restore(list, xml);
        ASSERT_EQ(list.getSize(), 4);
        EXPECT_EQ(TechDraw::GeomFormat::liveCount() - before, 4);
    }
    EXPECT_EQ(TechDraw::GeomFormat::liveCount(), before);
}

}  // namespace
