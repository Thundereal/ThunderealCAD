// SPDX-License-Identifier: LGPL-2.1-or-later

// The Python a link is written as in a command, with sub-element names that
// hold a quote, a backslash or a new line: read by Python it is the object and
// the names again (register 1354). An ordinary name is written as ever.

#include "gtest/gtest.h"

#include <string>
#include <vector>

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/DocumentObserver.h"
#include "App/PropertyLinks.h"
#include "Base/Interpreter.h"
#include "Base/Tools.h"
#include <src/App/InitApplication.h>

class LinksInCommandsTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _doc = App::GetApplication().newDocument("LinksInCommands", "LinksInCommands");
        _obj = _doc->addObject("App::FeatureTest", "Plate");
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_doc->getName());
    }

    /// Whether every text of the command, read by Python, is one of the names
    /// or the document's or object's, and all the names are there
    static bool holds(const std::string& command, const std::vector<std::string>& names)
    {
        std::string list;
        for (const auto& name : names) {
            list += Base::Tools::pythonLiteral(name) + ",";
        }
        const std::string script = "import ast\n"
                                   "result = 'no'\n"
                                   "try:\n"
                                   "    texts = {n.value for n in ast.walk(ast.parse("
            + Base::Tools::pythonLiteral(command)
            + ")) if isinstance(n, ast.Constant) and isinstance(n.value, str)}\n"
              "    if texts - {'LinksInCommands', 'Plate'} == {"
            + list
            + "}:\n"
              "        result = 'yes'\n"
              "except SyntaxError:\n"
              "    pass\n";
        return Base::Interpreter().runStringWithKey(script.c_str(), "result") == "yes";
    }

    App::Document* _doc {};
    App::DocumentObject* _obj {};
    const std::vector<std::string> _names {"Bob's", "3\" plate", "plate\\", "two\nlines"};
};

TEST_F(LinksInCommandsTest, anOrdinaryNameIsWrittenAsEver)
{
    App::PropertyLinkSubList links;
    links.setValues({_obj}, {std::string("Face1")});
    EXPECT_EQ(links.getPyReprString(),
              "[(App.getDocument('LinksInCommands').getObject('Plate'),'Face1')]");
    EXPECT_EQ(App::PropertyLinkT(_obj, {"Face1", "Edge2"}).getPropertyPython(),
              "(" + App::DocumentObjectT(_obj).getObjectPython() + ",['Face1','Edge2',])");
}

TEST_F(LinksInCommandsTest, anyNameIsWhole)
{
    App::PropertyLinkSubList links;
    links.setValues(std::vector<App::DocumentObject*>(_names.size(), _obj), _names);
    EXPECT_TRUE(holds(links.getPyReprString(), _names)) << links.getPyReprString();

    auto xlinks = dynamic_cast<App::PropertyXLinkSubList*>(
        _obj->addDynamicProperty("App::PropertyXLinkSubList", "Links"));
    ASSERT_NE(xlinks, nullptr);
    auto other = _doc->addObject("App::FeatureTest", "Other");
    xlinks->setValues(std::vector<App::DocumentObject*>(_names.size(), other), _names);
    auto withOther = _names;
    withOther.emplace_back("Other");
    EXPECT_TRUE(holds(xlinks->getPyReprString(), withOther)) << xlinks->getPyReprString();

    const std::string one = App::PropertyLinkT(_obj, _names).getPropertyPython();
    EXPECT_TRUE(holds(one, _names)) << one;
}
