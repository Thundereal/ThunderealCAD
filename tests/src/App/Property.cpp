#include <memory>

#include "gtest/gtest.h"

#include "App/PropertyLinks.h"
#include "App/PropertyUnits.h"
#include <src/App/InitApplication.h>

// The Application has to exist before a property may be touched: this fork's
// Property::touch() asks GetApplication().isClosingAll() before it does
// anything, and GetApplication() hands back a null reference until then. The
// other suites in this directory take the same step for the same reason.
class PropertyLink: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }
};

TEST_F(PropertyLink, TestSetValues)
{
    App::PropertyLinkSubList prop;
    std::vector<App::DocumentObject*> objs {nullptr, nullptr};
    std::vector<const char*> subs {"Sub1", "Sub2"};
    prop.setValues(objs, subs);
    const auto& sub = prop.getSubValues();
    EXPECT_EQ(sub.size(), 2);
    EXPECT_EQ(sub[0], "Sub1");
    EXPECT_EQ(sub[1], "Sub2");
}

// A quantity property's Property View item (register 724): the class's own
// unless one is set on the instance, as PropertyEnumeration's -- PMI shows its
// drawing values with the decimals they have. Unset, nothing changes.
TEST(PropertyQuantityEditor, unsetIsTheClassItem)
{
    App::PropertyQuantity quantity;
    App::PropertyDistance distance;
    App::PropertyLength length;
    App::PropertyQuantityConstraint constrained;
    EXPECT_STREQ(quantity.getEditorName(), "Gui::PropertyEditor::PropertyUnitItem");
    EXPECT_STREQ(distance.getEditorName(), "Gui::PropertyEditor::PropertyUnitItem");
    EXPECT_STREQ(length.getEditorName(), "Gui::PropertyEditor::PropertyUnitConstraintItem");
    EXPECT_STREQ(constrained.getEditorName(), "Gui::PropertyEditor::PropertyUnitConstraintItem");
}

TEST(PropertyQuantityEditor, setOnTheInstanceOnly)
{
    App::PropertyLength length;
    App::PropertyLength other;
    length.setEditorName("Mod::SomeItem");
    EXPECT_STREQ(length.getEditorName(), "Mod::SomeItem");
    EXPECT_STREQ(other.getEditorName(), "Gui::PropertyEditor::PropertyUnitConstraintItem");
    // and a copy (an undo's) is the class's: the name is the instance's,
    // never saved or copied
    std::unique_ptr<App::Property> copy(length.Copy());
    EXPECT_STREQ(copy->getEditorName(), "Gui::PropertyEditor::PropertyUnitConstraintItem");
    length.setEditorName(nullptr);
    EXPECT_STREQ(length.getEditorName(), "Gui::PropertyEditor::PropertyUnitConstraintItem");
    App::PropertyDistance distance;
    distance.setEditorName("Mod::OtherItem");
    EXPECT_STREQ(distance.getEditorName(), "Mod::OtherItem");
    distance.setEditorName("");
    EXPECT_STREQ(distance.getEditorName(), "Gui::PropertyEditor::PropertyUnitItem");
}
