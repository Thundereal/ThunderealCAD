// SPDX-License-Identifier: LGPL-2.1-or-later

/** A document whose string table is damaged opens, says so, and does not take
 * the table for read; a sound one is never told as damaged (register 1398).
 *
 * The table is an entry of the file. One that cannot be unpacked stopped the
 * open on macOS: there the stream lets the archive's own exception through where
 * it passes over white space. Elsewhere the stream took it for the end of the
 * entry, the table for an empty one, and nobody was told; and the table's hash
 * was noted as read, so that a second document of the file would not read it
 * either.
 */

#include <gtest/gtest.h>

#include <cmath>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <sstream>
#include <string>
#include <vector>

#include <App/Application.h>
#include <App/Document.h>
#include <App/DocumentObject.h>
#include <App/FileBlobManager.h>
#include <App/FileHistory.h>
#include <App/PropertyLinks.h>
#include <App/PropertyStandard.h>
#include <App/StringHasher.h>
#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Mod/Part/App/PartFeature.h>

#include <src/App/InitApplication.h>

namespace
{

namespace fs = std::filesystem;

/// The errors said of a string table, and what a version is said to be without
struct Told: Base::ILogger
{
    std::vector<std::string> errors;
    std::vector<std::string> without;
    void SendLog(const std::string& /*notifiername*/,
                 const std::string& msg,
                 Base::LogStyle level,
                 Base::IntendedRecipient /*recipient*/,
                 Base::ContentType /*content*/) override
    {
        if (level == Base::LogStyle::Error && msg.find("the string table") != std::string::npos) {
            errors.push_back(msg);
        }
        if (level == Base::LogStyle::Warning && msg.find(" is without ") != std::string::npos) {
            without.push_back(msg);
        }
    }
    const char* Name() override
    {
        return "DamagedStringTable";
    }
};

std::string bytesOf(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

void write(const fs::path& path, const std::string& bytes)
{
    std::ofstream out(path, std::ios::binary | std::ios::trunc);
    out.write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
}

class DamagedStringTable: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
        Base::Type::importModule("Part");
    }

    void SetUp() override
    {
        _dir = fs::path(Base::FileInfo::getTempFileName("damaged-table"));
        fs::remove_all(_dir);
        fs::create_directories(_dir / "folder");
        // Names of a cut are hashed: the document has a table
        const std::string name = App::GetApplication().getUniqueDocumentName("table");
        auto doc = App::GetApplication().newDocument(name.c_str(), "testUser");
        auto cut = doc->addObject("Part::Cut", "Cut");
        for (const char* side : {"Base", "Tool"}) {
            auto box = doc->addObject("Part::Box", side);
            static_cast<App::PropertyLink*>(cut->getPropertyByName(side))->setValue(box);
        }
        static_cast<App::PropertyPlacement*>(
            doc->getObject("Tool")->getPropertyByName("Placement"))
            ->setValue(Base::Placement(Base::Vector3d(3, 3, 3), Base::Rotation()));
        // Enough numbers for an entry of their own in the file
        std::vector<double> numbers;
        for (int i = 0; i < 400; ++i) {
            numbers.push_back(std::sqrt(static_cast<double>(i)));
        }
        static_cast<App::PropertyFloatList*>(
            cut->addDynamicProperty("App::PropertyFloatList", "Numbers"))
            ->setValues(numbers);
        doc->recompute();
        doc->saveAs((_dir / "whole.TStd").string().c_str());
        doc->saveAs((_dir / "folder").string().c_str());
        App::GetApplication().closeDocument(name.c_str());
        _table = bytesOf(_dir / "folder" / App::Document::stringTableName());
        // Its count is what a save left of the strings
        const std::string start = "StringTableStart v1 ";
        ASSERT_EQ(_table.rfind(start, 0), 0U);
        _strings = std::stoul(_table.substr(start.size()));
        ASSERT_GT(_strings, 4U);
        ASSERT_NE(_table.find("StringTableContent"), std::string::npos);
        Base::Console().AttachObserver(&_told);
    }

    void TearDown() override
    {
        Base::Console().DetachObserver(&_told);
        close();
        std::error_code failed;
        fs::remove_all(_dir, failed);
    }

    void close()
    {
        if (_doc) {
            const std::string name = _doc->getName();
            _doc = nullptr;
            App::GetApplication().closeDocument(name.c_str());
        }
    }

    /// Opens the file: a path of its own, whose history nothing has read yet
    void open(const fs::path& path)
    {
        close();
        _told.errors.clear();
        ASSERT_NO_THROW(_doc = App::GetApplication().openDocument(path.string().c_str(), false));
        ASSERT_NE(_doc, nullptr);
    }

    /// Opens the document saved as a folder, with this for its table
    void openWithTable(const std::string& table)
    {
        const fs::path folder = _dir / ("copy" + std::to_string(++_copies));
        close();
        fs::copy(_dir / "folder", folder, fs::copy_options::recursive);
        write(folder / App::Document::stringTableName(), table);
        open(folder);
    }

    /// The whole file with one entry that cannot be unpacked
    void damage(const std::string& name, const fs::path& path)
    {
        std::string archive = bytesOf(_dir / "whole.TStd");
        // The entry's own header, which is ahead of the archive's list
        const auto at = archive.find(name);
        ASSERT_NE(at, std::string::npos);
        ASSERT_EQ(archive.compare(at - 30, 4, "PK\3\4"), 0);
        const auto extra = static_cast<unsigned char>(archive[at - 2])
            + 256 * static_cast<unsigned char>(archive[at - 1]);
        archive.replace(at + name.size() + extra, 40, 40, '\xff');
        write(path, archive);
    }

    /// Whether the document's history has the table of the file as read
    bool noted()
    {
        return _doc->getFileHistory().tookTable(App::FileBlobManager::hashBytes(_table));
    }

    /// A sound table, if not the very one saved: read, and nothing said but
    /// that its hash is not that one's
    void expectReadNotNoted(const std::string& what)
    {
        ASSERT_NE(_doc, nullptr) << what;
        EXPECT_TRUE(_told.errors.empty()) << what << ": told as damaged";
        EXPECT_FALSE(_doc->testStatus(App::Document::PartialRestore)) << what;
        EXPECT_EQ(_doc->getStringHasher()->size(), _strings) << what;
        EXPECT_FALSE(noted()) << what << ": the table counts as the one saved";
    }

    void expectTold(const std::string& what)
    {
        ASSERT_NE(_doc, nullptr) << what;
        EXPECT_FALSE(_told.errors.empty()) << what << ": nobody was told";
        EXPECT_TRUE(_doc->testStatus(App::Document::PartialRestore)) << what;
        EXPECT_FALSE(noted()) << what << ": the table counts as read";
        // The rest of the document is there
        auto cut = dynamic_cast<Part::Feature*>(_doc->getObject("Cut"));
        ASSERT_NE(cut, nullptr) << what;
        EXPECT_FALSE(cut->Shape.getShape().isNull()) << what;
    }

    fs::path _dir;
    std::string _table;
    std::size_t _strings {};
    int _copies {};
    App::Document* _doc {};
    Told _told;
};

TEST_F(DamagedStringTable, aWholeOneIsReadAndNoted)
{
    open(_dir / "whole.TStd");
    EXPECT_TRUE(_told.errors.empty());
    EXPECT_FALSE(_doc->testStatus(App::Document::PartialRestore));
    EXPECT_EQ(_doc->getStringHasher()->size(), _strings);
    EXPECT_TRUE(noted());

    openWithTable(_table);
    EXPECT_TRUE(_told.errors.empty());
    EXPECT_FALSE(_doc->testStatus(App::Document::PartialRestore));
    EXPECT_EQ(_doc->getStringHasher()->size(), _strings);
    EXPECT_TRUE(noted());
}

TEST_F(DamagedStringTable, oneThatCannotBeUnpacked)
{
    damage(App::Document::stringTableName(), _dir / "damaged.TStd");
    open(_dir / "damaged.TStd");
    expectTold("not unpacked");
}

TEST_F(DamagedStringTable, oneThatEndsEarly)
{
    const auto trailer = _table.find("StringTableContent");
    const auto lastRow = _table.rfind('\n', trailer - 2);
    const auto firstRow = _table.find('\n') + 1;
    openWithTable("");
    expectTold("nothing in it");
    openWithTable(_table.substr(0, 9));
    expectTold("a part of its first word");
    openWithTable(_table.substr(0, firstRow));
    expectTold("no row");
    openWithTable(_table.substr(0, (firstRow + trailer) / 2));
    expectTold("half its rows");
    openWithTable(_table.substr(0, lastRow + 3));
    expectTold("a part of its last row");
    openWithTable(_table.substr(0, trailer));
    expectTold("all rows, and not how its names are spelled");
}

TEST_F(DamagedStringTable, oneThatCountsMoreRowsThanItHas)
{
    // The older form, a count and its rows: the count is only what it says
    openWithTable("4294967295\n1 0 0:one\n");
    expectTold("a count and one row");
    openWithTable("99999999999\n1 0 0:one\n");
    expectTold("a count past any table's");
}

TEST_F(DamagedStringTable, oneThatIsNone)
{
    openWithTable("no string table\n");
    expectTold("another text");
}

TEST_F(DamagedStringTable, aSoundOneThatIsNotAsSaved)
{
    // A folder's text after a checkout with other line ends
    std::string lines;
    for (char c : _table) {
        if (c == '\n') {
            lines += '\r';
        }
        lines += c;
    }
    openWithTable(lines);
    expectReadNotNoted("other line ends");
    // ... or without the last one
    openWithTable(_table.substr(0, _table.size() - 1));
    expectReadNotNoted("no line end at the end");
}

/// A table that counts its ids has nothing behind its rows: its last string is
/// whole without the line end after it
TEST_F(DamagedStringTable, aSoundOneWhoseLastStringEndsTheFile)
{
    const fs::path folder = _dir / "counting";
    fs::copy(_dir / "folder", folder, fs::copy_options::recursive);
    std::string xml = bytesOf(folder / "Document.xml");
    const std::string says = " contentids=\"1\" registry=\"";
    const auto at = xml.find(says);
    ASSERT_NE(at, std::string::npos);
    xml.erase(at, xml.find('"', at + says.size()) + 1 - at);
    write(folder / "Document.xml", xml);
    const std::string rows = _table.substr(0, _table.find("StringTableContent"));
    ASSERT_EQ(rows.back(), '\n');
    write(folder / App::Document::stringTableName(), rows.substr(0, rows.size() - 1));
    open(folder);
    expectReadNotNoted("no line end after the last string");

    // The older form, a count and its rows
    std::istringstream older("1\n7 0 0:one");
    App::StringHasherRef hasher(new App::StringHasher);
    EXPECT_NO_THROW(hasher->restoreTable(older));
    ASSERT_EQ(hasher->size(), 1U);
    ASSERT_TRUE(hasher->getID(7));
    EXPECT_EQ(hasher->getID(7).dataToText(), "one");
}

/// The history of a file that no document has open: its version of the file as
/// found is without the entry that cannot be unpacked, not with a part of it
TEST_F(DamagedStringTable, aHistoryOfADamagedFile)
{
    // The list of numbers: a shape is a blob, which is read elsewhere
    const std::string numbers = "Cut.Numbers.bin";
    std::string why;
    fs::copy_file(_dir / "whole.TStd", _dir / "sound.TStd");
    auto sound = App::FileHistory::openFile((_dir / "sound.TStd").string(), &why);
    EXPECT_NE(sound, nullptr) << why;
    EXPECT_TRUE(_told.without.empty());

    damage(numbers, _dir / "damaged.TStd");
    auto history = App::FileHistory::openFile((_dir / "damaged.TStd").string(), &why);
    EXPECT_NE(history, nullptr) << why;
    ASSERT_EQ(_told.without.size(), 1U);
    EXPECT_NE(_told.without.front().find(numbers), std::string::npos) << _told.without.front();
}

}  // namespace
