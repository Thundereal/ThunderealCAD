// SPDX-License-Identifier: LGPL-2.1-or-later

/** A cell's text is read once from what a file has of it (register 1427).
 *
 * A text that would read as something else is saved with a quote before it, and
 * the quote is no part of the cell's text. Read a second time, from the text the
 * cell had by then, '123 was a number and '=1+1 a formula.
 */

#include <gtest/gtest.h>

#include <map>
#include <string>

#include <App/Application.h>
#include <App/Document.h>
#include <App/Property.h>
#include <App/Range.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Mod/Spreadsheet/App/Cell.h>
#include <Mod/Spreadsheet/App/Sheet.h>

#include <src/App/InitApplication.h>

namespace
{

using Texts = std::map<std::string, std::string>;

const Texts given {{"A1", "'123"}, {"A2", "'=1+1"}, {"A3", "words"}, {"A4", "=B1 * 2"}, {"B1", "7"}};

Texts textsOf(Spreadsheet::Sheet& sheet)
{
    Texts texts;
    for (const auto& cell : given) {
        std::string text;
        if (auto had = sheet.getCell(App::CellAddress(cell.first.c_str()))) {
            had->getStringContent(text);
        }
        texts[cell.first] = text;
    }
    return texts;
}

void finishTwice()
{
    auto& app = App::GetApplication();
    for (const std::string ext : {".TStd", ".FCStd"}) {
        const std::string file = App::Application::getTempFileName("CellTexts") + ext;
        auto doc = app.newDocument("CellTexts");
        auto sheet = static_cast<Spreadsheet::Sheet*>(doc->addObject("Spreadsheet::Sheet", "Sheet"));
        ASSERT_TRUE(sheet);
        for (const auto& cell : given) {
            sheet->setCell(cell.first.c_str(), cell.second.c_str());
        }
        doc->recompute();
        const Texts had = textsOf(*sheet);
        EXPECT_EQ(had.at("A1"), "'123");
        EXPECT_EQ(had.at("A2"), "'=1+1");
        ASSERT_TRUE(doc->saveAs(file.c_str()));
        app.closeDocument(doc->getName());

        doc = app.openDocument(file.c_str());
        ASSERT_TRUE(doc);
        sheet = static_cast<Spreadsheet::Sheet*>(doc->getObject("Sheet"));
        ASSERT_TRUE(sheet);
        EXPECT_EQ(textsOf(*sheet), had) << ext;
        auto cells = sheet->getPropertyByName("cells");
        ASSERT_TRUE(cells);
        cells->afterRestore();
        EXPECT_EQ(textsOf(*sheet), had) << ext << ", finished a second time";
        sheet->setCell("B1", "8");
        doc->recompute();
        EXPECT_TRUE(sheet->isValid());
        app.closeDocument(doc->getName());
        Base::FileInfo(file).deleteFile();
    }
}

}  // namespace

TEST(CellTexts, areReadOnceHoweverOftenTheSheetIsFinished)
{
    tests::initApplication();
    try {
        // Not where the program looks for its modules: see the CMakeLists.txt
        Base::Interpreter().runString("import sys; sys.path[:0] = ['" FC_BUILD_LIB_DIR
                                      "', '" FC_BUILD_MOD_SPREADSHEET_DIR "']\n"
                                      "import Spreadsheet");
        finishTwice();
    }
    catch (const Base::Exception& e) {
        FAIL() << e.what();
    }
}
