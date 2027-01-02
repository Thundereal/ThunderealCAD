// A formula as a person types and reads it by the number setting, and as it is
// stored (register 1730). FormulaTexts.txt has the formulas of our own test
// files and test documents, one a line.

#include "gtest/gtest.h"

#include <fstream>
#include <string>

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/ExpressionParser.h"
#include "App/FormulaText.h"
#include "InitApplication.h"

using App::FormulaText;

namespace
{

std::string stored(const std::string& typed, char decimal)
{
    const FormulaText text = FormulaText::fromTyped(typed, decimal);
    EXPECT_EQ(text.refusal, FormulaText::None) << typed << ": " << text.example;
    return text.stored;
}

void refused(const std::string& typed, char decimal, FormulaText::Refusal why,
             const std::string& example)
{
    const FormulaText text = FormulaText::fromTyped(typed, decimal);
    EXPECT_EQ(text.refusal, why) << typed;
    EXPECT_EQ(text.example, example) << typed;
    EXPECT_LT(text.at, typed.size()) << typed;
}

}  // namespace

TEST(FormulaTextTest, typedWithAComma)
{
    EXPECT_EQ(stored("min(1,5; 2)", ','), "min(1.5, 2)");
    EXPECT_EQ(stored("min(1,5;2)", ','), "min(1.5, 2)");
    EXPECT_EQ(stored("min(1,5, 2)", ','), "min(1.5, 2)");
    EXPECT_EQ(stored("min(1,5)", ','), "min(1.5)");
    EXPECT_EQ(stored("min(a,5)", ','), "min(a, 5)");
    EXPECT_EQ(stored("Box.Length * 1,5", ','), "Box.Length * 1.5");
    EXPECT_EQ(stored(",5 mm", ','), ".5 mm");
    EXPECT_EQ(stored("1,5e-3", ','), "1.5e-3");
    EXPECT_EQ(stored("a ? 1,5 : ,5", ','), "a ? 1.5 : .5");
    refused("1.5", ',', FormulaText::Sign, "1,5");
    refused("1.500,5", ',', FormulaText::Sign, "1,500");
    refused("min(1,5,2)", ',', FormulaText::Separator, "min(1,5; 2)");
}

TEST(FormulaTextTest, typedWithAPoint)
{
    // between values a comma needs no space behind it
    EXPECT_EQ(stored("min(1,5)", '.'), "min(1, 5)");
    EXPECT_EQ(stored("min(1.5,2)", '.'), "min(1.5, 2)");
    EXPECT_EQ(stored("min(1.5; 2)", '.'), "min(1.5, 2)");
    EXPECT_EQ(stored("min(a,b)", '.'), "min(a,b)");
    refused("1,5", '.', FormulaText::Sign, "1.5");
}

TEST(FormulaTextTest, leftAlone)
{
    for (const char* text : {"<<1,5; 2.5>>.x", "x # 1.5, 2", "doc#Box.Length", "A1.5x",
                             "Sketch.Constraints[0]", "5' 3\"", "a; b",
                             "#@pybegin\nf(1.5, 2)\n#@pyend"}) {
        EXPECT_EQ(stored(text, ','), text);
        EXPECT_EQ(stored(text, '.'), text);
        EXPECT_EQ(FormulaText::toShown(text, '.'), text);
    }
}

TEST(FormulaTextTest, shown)
{
    EXPECT_EQ(FormulaText::toShown("min(1.5, 2)", ','), "min(1,5; 2)");
    EXPECT_EQ(FormulaText::toShown("min(1.5, 2)", '.'), "min(1.5, 2)");
    EXPECT_EQ(FormulaText::toShown("list(1, [2, 3])", ','), "list(1; [2; 3])");
    EXPECT_EQ(FormulaText::toShown("1. + 2", ','), "1,0 + 2");
}

TEST(FormulaTextTest, thePlaceOfTheCursor)
{
    // min(1,5;2| -> min(1.5, 2|
    std::size_t position = 9;
    EXPECT_EQ(FormulaText::fromTyped("min(1,5;2)", ',', &position).stored, "min(1.5, 2)");
    EXPECT_EQ(position, 10U);
    position = 10;
    EXPECT_EQ(FormulaText::toShown("min(1.5, 2)", ',', &position), "min(1,5; 2)");
    EXPECT_EQ(position, 10U);
    position = 3;
    FormulaText::fromTyped("a+b", ',', &position);
    EXPECT_EQ(position, 3U);
}

// Each formula of our test files, as the program stores it: shown with a comma and
// typed as it is shown, it is the same formula
TEST(FormulaTextTest, thereAndBack)
{
    tests::initApplication();
    App::Document* doc = App::GetApplication().newDocument("FormulaText");
    App::DocumentObject* owner = doc->addObject("App::FeatureTest", "Box");
    std::ifstream file(FC_TEST_FORMULAS);
    std::string line;
    int read = 0;
    while (std::getline(file, line)) {
        std::string text;
        try {
            text = App::Expression::parse(owner, line)->toString();
        }
        catch (const Base::Exception&) {
            continue;  // a formula some test wants refused, or a unit's
        }
        ++read;
        const std::string shown = FormulaText::toShown(text, ',');
        const std::string back = stored(shown, ',');
        EXPECT_EQ(back, text) << shown;
        try {
            EXPECT_EQ(App::Expression::parse(owner, back)->toString(), text);
        }
        catch (const Base::Exception& e) {
            ADD_FAILURE() << back << ": " << e.what();
        }
        EXPECT_EQ(stored(text, '.'), text);
    }
    EXPECT_GT(read, 300);
    App::GetApplication().closeDocument(doc->getName());
}
