// SPDX-License-Identifier: LGPL-2.1-or-later

// A document saved under another name in another folder: each link says the
// file it names from the new folder, in the link's own path mode (register 1069)

#include "gtest/gtest.h"

#include <cstdlib>
#include <filesystem>
#include <string>
#include <utility>
#include <vector>

#include <QDir>
#include <QString>
#include <QTemporaryDir>

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/FileHistory.h"
#include "App/PropertyLinks.h"
#include "Base/Exception.h"
#include <src/App/InitApplication.h>

class LinkWaysTest: public ::testing::Test
{
protected:
    using Mode = App::PropertyXLink::PathResolveMode;

    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        ASSERT_TRUE(_made.isValid());
        const QDir dir(QDir(_made.path()).canonicalPath());
        _dir = dir.path().toUtf8().constData();
        for (const char* folder : {"a", "c", "e/f"}) {
            ASSERT_TRUE(dir.mkpath(QString::fromUtf8(folder)));
        }
    }

    void TearDown() override
    {
        closeAll();
    }

    void closeAll()
    {
        // Opened again, a document is named by its file
        std::vector<std::string> names;
        for (const App::Document* doc : App::GetApplication().getDocuments()) {
            const std::string file = doc->getFileName();
            if (file.compare(0, _dir.size(), _dir) == 0 || file.empty()) {
                names.emplace_back(doc->getName());
            }
        }
        for (const std::string& name : names) {
            App::GetApplication().closeDocument(name.c_str());
        }
    }

    /// Makes `link` lead to the folder `real`; false where that cannot be done.
    /// One that was made and is not told for that folder is a failure
    static bool linkFolder(const std::string& real, const std::string& link)
    {
        const auto native = [](const std::string& path) {
            return std::filesystem::path(QString::fromUtf8(path.c_str()).toStdU16String())
                .make_preferred();
        };
        std::error_code error;
        std::filesystem::remove(native(link), error);
        error.clear();
#ifdef _WIN32
        // A junction needs no right of its own, a symbolic link does
        const std::wstring command = L"cmd.exe /c mklink /J \"" + native(link).wstring() + L"\" \""
            + native(real).wstring() + L"\" >nul";
        if (_wsystem(command.c_str()) != 0) {
            return false;
        }
#else
        std::filesystem::create_directory_symlink(native(real), native(link), error);
#endif
        if (error || !std::filesystem::exists(native(link), error)) {
            return false;
        }
        EXPECT_TRUE(App::FileHistory::samePath(real, link))
            << link << " leads to " << real << " and is told for another folder";
        return true;
    }

    static App::PropertyXLink* linkOf(App::Document* doc)
    {
        App::DocumentObject* link = doc ? doc->getObject("L") : nullptr;
        return link ? dynamic_cast<App::PropertyXLink*>(link->getPropertyByName("LinkedObject"))
                    : nullptr;
    }

    /// A document in folder a with a link in `mode` to a file in folder c,
    /// saved, then saved as a file in e/f: the way the link has after it
    std::string savedElsewhere(Mode mode)
    {
        try {
            return saved(mode);
        }
        catch (const Base::Exception& e) {
            ADD_FAILURE() << e.what();
            return {};
        }
    }

    std::string saved(Mode mode)
    {
        closeAll();
        const std::string part = _dir + "/c/Part.FCStd";
        App::Document* target = App::GetApplication().newDocument("LinkWaysPart");
        App::DocumentObject* obj = target->addObject("App::FeaturePython", "Obj");
        target->saveAs(part.c_str());

        App::Document* doc = App::GetApplication().newDocument("LinkWaysAsm");
        doc->saveAs((_dir + "/a/Asm.FCStd").c_str());
        doc->addObject("App::Link", "L");
        App::PropertyXLink* link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (!link) {
            return {};
        }
        link->setValue(obj);
        link->setPathResolveMode(mode);
        doc->save();
        const std::string had = link->getFilePath();

        const std::string other = _dir + "/e/f/Asm2.FCStd";
        doc->saveAs(other.c_str());
        const std::string has = link->getFilePath();
        EXPECT_EQ(link->getValue(), obj);

        // Opened from there, it finds the file
        closeAll();
        doc = App::GetApplication().openDocument(other.c_str());
        link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (link) {
            EXPECT_NE(link->getValue(), nullptr) << "way " << has << ", was " << had;
            EXPECT_EQ(std::string(link->getFilePath()), has);
            if (link->getValue()) {
                EXPECT_EQ(QDir::cleanPath(QString::fromUtf8(
                              link->getValue()->getDocument()->getFileName())),
                          QString::fromUtf8(part.c_str()));
            }
        }
        return has;
    }

    /// The ways a link in `mode` has before and after its document, in a
    /// folder with the file it names, is saved under another name into that
    /// folder given by another spelling of it; false where there is none
    bool savedBesideBySpelling(Mode mode, std::string& had, std::string& has)
    {
        try {
            return besideBySpelling(mode, had, has);
        }
        catch (const Base::Exception& e) {
            ADD_FAILURE() << e.what();
            return true;
        }
    }

    bool besideBySpelling(Mode mode, std::string& had, std::string& has)
    {
        closeAll();
        // A link to the folder: its other spelling wherever links are (a
        // short name on Windows is the Python test's, Document.py)
        const std::string real = _dir + "/a";
        const std::string other = _dir + "/by a link";
        if (!linkFolder(real, other)) {
            return false;
        }
        App::Document* target = App::GetApplication().newDocument("LinkWaysPart");
        App::DocumentObject* obj = target->addObject("App::FeaturePython", "Obj");
        target->saveAs((other + "/Part.FCStd").c_str());

        App::Document* doc = App::GetApplication().newDocument("LinkWaysAsm");
        doc->saveAs((other + "/Asm.FCStd").c_str());
        doc->addObject("App::Link", "L");
        App::PropertyXLink* link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (!link) {
            return true;
        }
        link->setValue(obj);
        link->setPathResolveMode(mode);
        doc->save();
        had = link->getFilePath();

        const std::string beside = real + "/Asm2.FCStd";
        doc->saveAs(beside.c_str());
        has = link->getFilePath();
        EXPECT_EQ(link->getValue(), obj);

        // Opened by that spelling, it finds the file
        closeAll();
        doc = App::GetApplication().openDocument(beside.c_str());
        link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (link) {
            EXPECT_NE(link->getValue(), nullptr) << "way " << has << ", was " << had;
            EXPECT_EQ(std::string(link->getFilePath()), has);
        }
        return true;
    }

    /// The way a link in `mode` has that is made in the document `doc` to the
    /// file `part`, both below the test's folder, and that it is found again;
    /// "none" where no link to a folder can be made. "by a link" leads to
    /// folder a, "e/up" to folder c, "e/turn" to a/sub
    /// `first`: where the document is saved before it has the link and is then
    /// saved as `doc`; "" for a link made before the document's first save
    std::string made(Mode mode, const std::string& doc, const std::string& part)
    {
        return made(mode, doc, part, doc);
    }

    std::string made(Mode mode, const std::string& doc, const std::string& part,
                     const std::string& first)
    {
        try {
            return madeBySpelling(mode, _dir + "/" + doc, _dir + "/" + part,
                                  first.empty() ? first : _dir + "/" + first);
        }
        catch (const Base::Exception& e) {
            ADD_FAILURE() << e.what();
            return {};
        }
    }

    std::string madeBySpelling(Mode mode, const std::string& file, const std::string& part,
                               const std::string& first)
    {
        closeAll();
        QDir(QString::fromUtf8(_dir.c_str())).mkpath(QStringLiteral("a/sub"));
        const std::vector<std::pair<std::string, std::string>> links {
            {"/by a link", "/a"}, {"/e/up", "/c"}, {"/e/turn", "/a/sub"}};
        for (const auto& [name, folder] : links) {
            if (!linkFolder(_dir + folder, _dir + name)) {
                return "none";
            }
        }
        App::Document* target = App::GetApplication().newDocument("LinkWaysPart");
        App::DocumentObject* obj = target->addObject("App::FeaturePython", "Obj");
        target->saveAs(part.c_str());

        App::Document* doc = App::GetApplication().newDocument("LinkWaysAsm");
        if (!first.empty()) {
            doc->saveAs(first.c_str());
        }
        doc->addObject("App::Link", "L");
        App::PropertyXLink* link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (!link) {
            return {};
        }
        link->setPathResolveMode(mode);
        link->setValue(obj);
        if (first == file) {
            doc->save();
        }
        else {
            doc->saveAs(file.c_str());
        }
        const std::string has = link->getFilePath();

        closeAll();
        doc = App::GetApplication().openDocument(file.c_str());
        link = linkOf(doc);
        EXPECT_NE(link, nullptr);
        if (link) {
            EXPECT_NE(link->getValue(), nullptr) << "way " << has;
        }
        return has;
    }

    QTemporaryDir _made;
    std::string _dir;
};

TEST_F(LinkWaysTest, aWayFromTheFolderIsSaidFromTheNewOne)
{
    EXPECT_EQ(savedElsewhere(Mode::Dynamic), "../../c/Part.FCStd");
    EXPECT_EQ(savedElsewhere(Mode::Relative), "../../c/Part.FCStd");
    EXPECT_EQ(savedElsewhere(Mode::RelativeCanonical), "../../c/Part.FCStd");
}

TEST_F(LinkWaysTest, aFullPathStaysOne)
{
    EXPECT_EQ(savedElsewhere(Mode::Absolute), _dir + "/c/Part.FCStd");
    EXPECT_EQ(savedElsewhere(Mode::Canonical), _dir + "/c/Part.FCStd");
}

TEST_F(LinkWaysTest, savedBesideByAnotherSpellingOfTheFolderAWayStays)
{
    // The folder is the one it was: nothing of a way is made again from the
    // text of its two spellings (register 1069)
    for (Mode mode : {Mode::Dynamic, Mode::Relative}) {
        std::string had;
        std::string has;
        if (!savedBesideBySpelling(mode, had, has)) {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_EQ(had, "Part.FCStd");
        EXPECT_EQ(has, "Part.FCStd");
    }
    // ... nor of what a mode says by the folder's canonical name, or in full
    for (Mode mode : {Mode::RelativeCanonical, Mode::Absolute, Mode::Canonical}) {
        std::string had;
        std::string has;
        if (!savedBesideBySpelling(mode, had, has)) {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_FALSE(had.empty());
        EXPECT_EQ(has, had);
    }
}

TEST_F(LinkWaysTest, aFileInTheDocumentsFolderIsSaidFromThereHoweverItIsSpelled)
{
    // Register 1095: the way was made from the text of two spellings of one
    // folder, up to where they part and down by the other one
    for (Mode mode : {Mode::Dynamic, Mode::Relative, Mode::RelativeCanonical}) {
        SCOPED_TRACE(static_cast<int>(mode));
        const std::string beside = made(mode, "by a link/Asm.FCStd", "a/Part.FCStd");
        if (beside == "none") {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_EQ(beside, "Part.FCStd");
        EXPECT_EQ(made(mode, "a/Asm.FCStd", "by a link/Part.FCStd"), "Part.FCStd");
        EXPECT_EQ(made(mode, "by a link/Asm.FCStd", "a/sub/Part.FCStd"), "sub/Part.FCStd");
        EXPECT_EQ(made(mode, "a/Asm.FCStd", "by a link/sub/Part.FCStd"), "sub/Part.FCStd");
        EXPECT_EQ(made(mode, "by a link/sub/Asm.FCStd", "a/Part.FCStd"), "../Part.FCStd");
    }
}

TEST_F(LinkWaysTest, aSaveIntoTheFilesFolderByAnotherSpellingSaysItFromThere)
{
    // ... with the link made before the first save, and by a Save As into
    // the folder from elsewhere (register 1095)
    for (Mode mode : {Mode::Dynamic, Mode::Relative, Mode::RelativeCanonical}) {
        for (const char* first : {"", "e/f/Asm.FCStd"}) {
            SCOPED_TRACE(std::to_string(static_cast<int>(mode)) + " first " + first);
            const std::string way = made(mode, "by a link/Asm.FCStd", "a/Part.FCStd", first);
            if (way == "none") {
                GTEST_SKIP() << "no link to a folder can be made here";
            }
            EXPECT_EQ(way, "Part.FCStd");
            EXPECT_EQ(made(mode, "a/Asm.FCStd", "by a link/Part.FCStd", first), "Part.FCStd");
        }
    }
}

TEST_F(LinkWaysTest, aWayThroughALinkThatIsNoLongerThanTheOtherStays)
{
    // Folder up is a link its user made and may turn elsewhere: a way by it
    // that climbs no further than the one without it is kept as given
    for (Mode mode : {Mode::Dynamic, Mode::Relative}) {
        SCOPED_TRACE(static_cast<int>(mode));
        const std::string below = made(mode, "e/Asm.FCStd", "e/up/Part.FCStd");
        if (below == "none") {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_EQ(below, "up/Part.FCStd");
        EXPECT_EQ(made(mode, "e/f/Asm.FCStd", "e/up/Part.FCStd"), "../up/Part.FCStd");
    }
}

TEST_F(LinkWaysTest, aWayByALinkThatLeadsBelowTheDocumentStays)
{
    // Folder turn leads to a/sub today: whose user turns it to another folder
    // wants the documents that link by it to follow
    for (Mode mode : {Mode::Dynamic, Mode::Relative, Mode::RelativeCanonical}) {
        SCOPED_TRACE(static_cast<int>(mode));
        const std::string way = made(mode, "a/Asm.FCStd", "e/turn/Part.FCStd");
        if (way == "none") {
            GTEST_SKIP() << "no link to a folder can be made here";
        }
        EXPECT_EQ(way, "../e/turn/Part.FCStd");
        // ... a document in the very folder it leads to has the file beside it
        EXPECT_EQ(made(mode, "a/sub/Asm.FCStd", "e/turn/Part.FCStd"), "Part.FCStd");
    }
}

TEST_F(LinkWaysTest, aWayThatLeadsElsewhereFromTheOtherSpellingIsNotTaken)
{
    // From folder up, which is folder c, the shorter way ../a leads to e/a,
    // which is not there: the way as spelled does lead to the file
    const std::string way = made(Mode::Relative, "e/up/Asm.FCStd", "a/Part.FCStd");
    if (way == "none") {
        GTEST_SKIP() << "no link to a folder can be made here";
    }
    EXPECT_EQ(way, "../../a/Part.FCStd");
}
