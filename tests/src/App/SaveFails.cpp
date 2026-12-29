// SPDX-License-Identifier: LGPL-2.1-or-later

// A save that cannot be written whole -- the disk full -- says so and leaves
// what was there (register 933)

#include "gtest/gtest.h"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <random>
#include <string>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <csignal>
#include <sys/resource.h>
#endif

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentObject.h"
#include "App/DocumentParams.h"
#include "App/FileHistory.h"
#include "App/Link.h"
#include "App/PropertyFile.h"
#include "App/PropertyStandard.h"
#include "App/SaveBackupHook.h"
#include "Base/Exception.h"
#include "Base/FileInfo.h"
#include <src/App/InitApplication.h>

// NOLINTBEGIN(readability-magic-numbers)

namespace
{

#ifndef _WIN32
/// No file grows past `bytes` while it lives: a write stops there, as on a
/// full disk
class Room
{
public:
    explicit Room(rlim_t bytes)
        : _handler(std::signal(SIGXFSZ, SIG_IGN))
    {
        ::getrlimit(RLIMIT_FSIZE, &_had);
        struct rlimit low = _had;
        low.rlim_cur = bytes;
        ::setrlimit(RLIMIT_FSIZE, &low);
    }
    ~Room()
    {
        ::setrlimit(RLIMIT_FSIZE, &_had);
        std::signal(SIGXFSZ, _handler);
    }
    Room(const Room&) = delete;
    Room& operator=(const Room&) = delete;

private:
    struct rlimit _had {};
    void (*_handler)(int);
};
#endif

/// The file a save wrote goes before it takes its name, as with a network
/// folder that goes away
void takeItAway(const std::string& path)
{
    std::filesystem::remove(path);
}

}  // namespace

class SaveFailsTest: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        _create = App::DocumentParams::getCreateBackupFiles();
        _count = App::DocumentParams::getCountBackupFiles();
        _dated = App::DocumentParams::getUseFCBakExtension();
        App::DocumentParams::setCreateBackupFiles(true);
        App::DocumentParams::setCountBackupFiles(1);
        _dir = std::filesystem::path(Base::FileInfo::getTempFileName("SaveFails"))
                   .generic_string();
        ASSERT_TRUE(Base::FileInfo(_dir).createDirectory());
        _name = App::GetApplication().getUniqueDocumentName("saveFails");
        _doc = App::GetApplication().newDocument(_name.c_str(), "testUser");
        auto obj = _doc->addObject("App::FeatureTest", "Holder");
        ASSERT_NE(obj, nullptr);
        _text = dynamic_cast<App::PropertyString*>(
            obj->addDynamicProperty("App::PropertyString", "Text"));
        ASSERT_NE(_text, nullptr);
    }

    void TearDown() override
    {
        App::GetApplication().closeDocument(_name.c_str());
        Base::FileInfo(_dir).deleteDirectoryRecursive();
        App::DocumentParams::setCreateBackupFiles(_create);
        App::DocumentParams::setCountBackupFiles(_count);
        App::DocumentParams::setUseFCBakExtension(_dated);
    }

    std::string path(const std::string& name) const
    {
        return _dir + "/" + name;
    }

    /// Text no compression makes much smaller
    void fill(std::size_t bytes)
    {
        static const char digits[] = "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ-_";
        std::string text(bytes, ' ');
        for (auto& c : text) {
            c = digits[_random() % 64];
        }
        _text->setValue(text);
    }

    /// Every file below the folder of the test, with what is in it; not what is
    /// kept beside a document while it is open or being saved (".~part.lock")
    std::map<std::string, std::string> all() const
    {
        std::map<std::string, std::string> found;
        for (const auto& it : std::filesystem::recursive_directory_iterator(_dir)) {
            std::error_code ec;   // of links that lead to each other
            if (it.is_regular_file(ec) && it.path().filename().string().rfind(".~", 0) != 0) {
                std::ifstream in(it.path(), std::ios::binary);
                found[it.path().generic_string()] = {std::istreambuf_iterator<char>(in),
                                             std::istreambuf_iterator<char>()};
            }
        }
        return found;
    }

    /// The same files as `before`, each as it was
    void nothingChanged(const std::map<std::string, std::string>& before) const
    {
        const auto now = all();
        for (const auto& it : before) {
            auto found = now.find(it.first);
            if (found == now.end()) {
                ADD_FAILURE() << it.first << " is gone";
            }
            else {
                EXPECT_TRUE(found->second == it.second)
                    << it.first << " is not as it was: " << it.second.size() << " bytes, now "
                    << found->second.size();
            }
        }
        for (const auto& it : now) {
            EXPECT_TRUE(before.count(it.first)) << it.first << " is left behind";
        }
    }

#ifndef _WIN32
    /// `save` with no more room than `bytes` for a file raises, naming `file`
    template<typename Save>
    void refused(rlim_t bytes, const std::string& file, Save save) const
    {
        std::string what;
        bool raised = false;
        {
            Room room(bytes);
            try {
                save();
            }
            catch (const Base::FileException& e) {
                raised = true;
                what = e.what();
            }
        }
        EXPECT_TRUE(raised) << "said to be saved, with room for " << bytes << " bytes";
        EXPECT_TRUE(!raised || what.find(Base::FileInfo(file).fileName()) != std::string::npos)
            << what;
    }
#endif

    /// `save` raises where what it wrote cannot take its name
    template<typename Save>
    void notRenamed(Save save) const
    {
        bool raised = false;
        App::setSaveRenameHookForTest(&takeItAway);
        try {
            save();
        }
        catch (const Base::FileException&) {
            raised = true;
        }
        App::setSaveRenameHookForTest(nullptr);
        EXPECT_TRUE(raised) << "said to be saved, though it did not take its name";
    }

    /// The document opens from `file`, with the text `text`
    void opens(const std::string& file, const std::string& text) const
    {
        const std::string copy = path("opened.TStd");
        std::filesystem::copy_file(file, copy);
        App::Document* doc = App::GetApplication().openDocument(copy.c_str());
        ASSERT_NE(doc, nullptr);
        auto obj = doc->getObject("Holder");
        ASSERT_NE(obj, nullptr);
        auto prop = dynamic_cast<App::PropertyString*>(obj->getPropertyByName("Text"));
        ASSERT_NE(prop, nullptr);
        EXPECT_TRUE(text == prop->getValue());
        App::GetApplication().closeDocument(doc->getName());
        std::filesystem::remove(copy);
    }

    App::Document* _doc {};
    App::PropertyString* _text {};
    std::string _dir;

private:
    std::string _name;
    bool _create {true};
    long _count {1};
    bool _dated {true};
    std::mt19937 _random {933};
};

#ifndef _WIN32  // no limit on a file's size to be set there
TEST_F(SaveFailsTest, twoInARowLeaveTheFileAndItsBackup)
{
    const std::string file = path("part.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    fill(1000);
    ASSERT_TRUE(_doc->save());
    const auto before = all();
    ASSERT_EQ(before.size(), 2U);
    fill(1000000);
    for (int n = 0; n < 2; ++n) {
        refused(65536, file, [&] { _doc->save(); });
        nothingChanged(before);
    }
    // with room again it is saved
    ASSERT_TRUE(_doc->save());
    opens(file, _text->getValue());
}

TEST_F(SaveFailsTest, withNoBackupKeptTheFileStays)
{
    App::DocumentParams::setCreateBackupFiles(false);
    const std::string file = path("part.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const auto before = all();
    ASSERT_EQ(before.size(), 1U);
    fill(1000000);
    refused(65536, file, [&] { _doc->save(); });
    nothingChanged(before);
}

TEST_F(SaveFailsTest, withTheBackupPolicyOffTheFileStays)
{
    const bool had = App::DocumentParams::getBackupPolicy();
    App::DocumentParams::setBackupPolicy(false);
    const std::string file = path("part.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const auto before = all();
    ASSERT_EQ(before.size(), 1U);
    fill(1000000);
    refused(65536, file, [&] { _doc->save(); });
    nothingChanged(before);
    ASSERT_TRUE(_doc->save());
    EXPECT_EQ(all().size(), 1U) << "no backup is kept";
    opens(file, _text->getValue());

    // where no file can be made beside it, it is written over as it is
    namespace fs = std::filesystem;
    fill(1000);
    fs::permissions(_dir, fs::perms::owner_write, fs::perm_options::remove);
    EXPECT_NO_THROW(EXPECT_TRUE(_doc->save()));
    fs::permissions(_dir, fs::perms::owner_write, fs::perm_options::add);
    opens(file, _text->getValue());
    App::DocumentParams::setBackupPolicy(had);

    // with it on that is refused, in the same words as the others
    fs::permissions(_dir, fs::perms::owner_write, fs::perm_options::remove);
    std::string what;
    try {
        _doc->save();
    }
    catch (const Base::FileException& e) {
        what = e.what();
    }
    fs::permissions(_dir, fs::perms::owner_write, fs::perm_options::add);
    EXPECT_EQ(what.rfind("Not saved: ", 0), 0U) << what;
    EXPECT_EQ(what.find("part.TStd."), std::string::npos) << what;
}
#endif

TEST_F(SaveFailsTest, aNewFileThatCannotTakeItsNameLeavesTheOldAndItsBackup)
{
    const std::string file = path("part.TStd");
    for (const bool dated : {true, false}) {
        App::DocumentParams::setUseFCBakExtension(dated);
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(file.c_str()));
        fill(1000);
        ASSERT_TRUE(_doc->save());
        const auto before = all();
        ASSERT_GE(before.size(), 2U);
        fill(1000);
        for (int n = 0; n < 2; ++n) {
            notRenamed([&] { _doc->save(); });
            nothingChanged(before);
        }
        // and the next one keeps as many backups as before
        ASSERT_TRUE(_doc->save());
        EXPECT_EQ(all().size(), before.size());
        opens(file, _text->getValue());
    }
}

namespace
{
/// What had the document's name when the new file was about to take it, whole
std::string heldName;
std::string heldThen;
void lookAtTheName(const std::string&)
{
    std::ifstream in(heldName, std::ios::binary);
    heldThen = in ? std::string {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()}
                  : std::string("no file");
}
}  // namespace

TEST_F(SaveFailsTest, theDocumentsNameIsNeverWithoutAFile)
{
    // Register 1022: the old file was moved to its backup's name before the new
    // one took its own, and a program ended in between left no document there
    namespace fs = std::filesystem;
    const std::string file = path("part.TStd");
    heldName = file;
    for (const bool dated : {true, false}) {
        for (const long count : {1L, 3L}) {
            SCOPED_TRACE((dated ? "dated, " : "numbered, ") + std::to_string(count));
            App::DocumentParams::setUseFCBakExtension(dated);
            App::DocumentParams::setCountBackupFiles(count);
            for (const auto& it : all())
                fs::remove(it.first);
            fill(1000);
            ASSERT_TRUE(_doc->saveAs(file.c_str()));
            for (long n = 1; n <= count + 2; ++n) {
                const auto was = all();
                const auto time = fs::last_write_time(file);
                fill(1000);
                App::setSaveRenameHookForTest(&lookAtTheName);
                EXPECT_TRUE(_doc->save());
                App::setSaveRenameHookForTest(nullptr);
                EXPECT_TRUE(heldThen == was.at(file)) << "the document's name had " << heldThen.size()
                                                      << " bytes behind it, not the old file";
                // As many backups as are to be kept, the last of them the old file
                // with the time it had, a file of its own
                const auto now = all();
                EXPECT_EQ(now.size(), 1U + std::min(n, count));
                int same = 0;
                for (const auto& it : now) {
                    if (it.first == file || it.second != was.at(file))
                        continue;
                    ++same;
                    EXPECT_EQ(fs::last_write_time(it.first), time);
                    EXPECT_EQ(fs::hard_link_count(it.first), 1U);
                }
                EXPECT_EQ(same, 1);
                EXPECT_EQ(fs::hard_link_count(file), 1U);
            }
            opens(file, _text->getValue());
            fs::remove(path("opened.TStd"));
        }
    }
}

namespace
{
/// A share that says yes to a second name and keeps none: of what is in the
/// folder only the document, and the new file about to take its name, stay
void loseTheSecondName(const std::string& source)
{
    namespace fs = std::filesystem;
    std::vector<fs::path> gone;
    for (const auto& it : fs::directory_iterator(fs::path(heldName).parent_path())) {
        if (it.path().filename() != fs::path(heldName).filename()
            && it.path().filename() != fs::path(source).filename())
            gone.push_back(it.path());
    }
    for (const auto& it : gone)
        fs::remove(it);
}
}  // namespace

TEST_F(SaveFailsTest, aBackupThatIsNotThereAfterAllIsMadeByAMove)
{
    // Register 1022: the old file has no other name when the new one is about
    // to take its own
    const std::string file = path("part.TStd");
    heldName = file;
    for (const bool dated : {true, false}) {
        SCOPED_TRACE(dated ? "dated" : "numbered");
        App::DocumentParams::setUseFCBakExtension(dated);
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(file.c_str()));
        const std::string was = all().at(file);
        fill(1000);
        App::setSaveRenameHookForTest(&loseTheSecondName);
        EXPECT_TRUE(_doc->save());
        App::setSaveRenameHookForTest(nullptr);
        const auto now = all();
        EXPECT_EQ(now.size(), 2U);
        int same = 0;
        for (const auto& it : now)
            same += it.first != file && it.second == was ? 1 : 0;
        EXPECT_EQ(same, 1) << "the old file is gone, with no backup";
        opens(file, _text->getValue());
        std::filesystem::remove(path("opened.TStd"));
    }
}

TEST_F(SaveFailsTest, aLinkToTheDocumentStaysAndItsBackupIsAFileOfItsOwn)
{
    // The document's name is a symbolic link, one to another link: the save goes
    // to where they lead, and the backup is there and shares nothing with it
    namespace fs = std::filesystem;
    const std::string file = path("part.TStd");
    const fs::path links = fs::path(path("links"));
    fs::create_directory(links);
    const fs::path one = links / "one.TStd";
    const fs::path two = links / "two.TStd";
    for (const bool dated : {true, false}) {
        SCOPED_TRACE(dated ? "dated" : "numbered");
        App::DocumentParams::setUseFCBakExtension(dated);
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(file.c_str()));
        fs::remove(one);
        fs::remove(two);
        std::error_code refusedLink;
        fs::create_symlink(file, two, refusedLink);
        if (refusedLink) {
            GTEST_SKIP() << "no symbolic link can be made here: " << refusedLink.message();
        }
        fs::create_symlink(two, one);
        ASSERT_TRUE(_doc->saveAs(one.string().c_str()));
        const std::string was = all().at(file);
        fill(1000);
        EXPECT_TRUE(_doc->save());
        EXPECT_TRUE(fs::is_symlink(one));
        EXPECT_TRUE(fs::is_symlink(two));
        EXPECT_FALSE(fs::is_symlink(file));
        EXPECT_EQ(fs::hard_link_count(file), 1U);
        const auto now = all();
        int same = 0;
        for (const auto& it : fs::directory_iterator(fs::path(file).parent_path())) {
            const auto bytes = now.find(it.path().generic_string());
            if (it.is_symlink() || it.path() == fs::path(file) || bytes == now.end()
                || bytes->second != was)
                continue;
            ++same;
            EXPECT_EQ(fs::hard_link_count(it.path()), 1U);
        }
        EXPECT_EQ(same, 1) << "the old file has no backup beside it";
        int others = 0;
        for (const auto& it : fs::directory_iterator(links))
            others += it.is_symlink() ? 0 : 1;
        EXPECT_EQ(others, 0) << "something is written beside the links";
        opens(file, _text->getValue());
        fs::remove(path("opened.TStd"));
    }
}

// Links that lead to links (register 1382): the save followed one of them, so the
// second became a file of its own and the document's file stayed as it was

class SaveThroughLinksTest: public SaveFailsTest
{
protected:
    /// Makes `at` a link with the text `to`; false where none can be made here
    static bool link(const std::filesystem::path& to, const std::filesystem::path& at)
    {
        std::error_code refusedLink;
        std::filesystem::create_directories(at.parent_path());
        std::filesystem::create_symlink(to, at, refusedLink);
        return !refusedLink;
    }

    /// Makes `at` lead to the folder `to`: a junction on Windows
    static bool linkFolder(const std::filesystem::path& to, const std::filesystem::path& at)
    {
        std::error_code refusedLink;
#ifdef _WIN32
        const std::wstring command = L"cmd.exe /c mklink /J \""
            + std::filesystem::path(at).make_preferred().wstring() + L"\" \""
            + std::filesystem::path(to).make_preferred().wstring() + L"\" >nul";
        if (_wsystem(command.c_str()) != 0) {
            return false;
        }
#else
        std::filesystem::create_directory_symlink(to, at, refusedLink);
#endif
        return !refusedLink && std::filesystem::exists(at, refusedLink);
    }

    /// The document is in `file` alone, with a backup of what was there, `was`,
    /// beside it where there was something, and `links` are links still
    void isIn(const std::filesystem::path& file,
              const std::string& was,
              const std::vector<std::filesystem::path>& links) const
    {
        namespace fs = std::filesystem;
        for (const auto& it : links) {
            EXPECT_TRUE(fs::is_symlink(it)) << it << " is a link no more";
        }
        ASSERT_TRUE(fs::is_regular_file(fs::symlink_status(file))) << "no file at the end";
        int files = 0;
        int backups = 0;
        for (const auto& it : fs::recursive_directory_iterator(_dir)) {
            if (it.is_symlink() || !it.is_regular_file()
                || it.path().filename().string().rfind(".~", 0) == 0) {
                continue;
            }
            ++files;
            if (it.path() != file) {
                EXPECT_EQ(it.path().parent_path(), file.parent_path())
                    << it.path() << " is not beside the file";
                std::ifstream in(it.path(), std::ios::binary);
                backups += std::string(std::istreambuf_iterator<char>(in),
                                       std::istreambuf_iterator<char>()) == was ? 1 : 0;
            }
        }
        EXPECT_EQ(files, was.empty() ? 1 : 2);
        EXPECT_EQ(backups, was.empty() ? 0 : 1) << "the old file has no backup beside it";
        opens(file.string(), _text->getValue());
    }

    /// What is in `file`
    static std::string in(const std::filesystem::path& file)
    {
        std::ifstream from(file, std::ios::binary);
        return {std::istreambuf_iterator<char>(from), std::istreambuf_iterator<char>()};
    }
};

TEST_F(SaveThroughLinksTest, oneLinkIsFollowed)
{
    const std::filesystem::path file = path("real/part.TStd");
    const std::filesystem::path one = path("links/one.TStd");
    std::filesystem::create_directory(file.parent_path());
    if (!link(file, one)) {
        GTEST_SKIP() << "no symbolic link can be made here";
    }
    ASSERT_TRUE(_doc->saveAs(one.string().c_str()));
    isIn(file, "", {one});
    const std::string was = in(file);
    fill(1000);
    EXPECT_TRUE(_doc->save());
    isIn(file, was, {one});
}

TEST_F(SaveThroughLinksTest, threeInARowAreFollowedToTheFile)
{
    // Each in a folder of its own, two of them by a way from there
    const std::filesystem::path file = path("real/part.TStd");
    const std::filesystem::path one = path("a/one.TStd");
    const std::filesystem::path two = path("b/two.TStd");
    const std::filesystem::path three = path("b/c/three.TStd");
    ASSERT_TRUE(std::filesystem::create_directory(file.parent_path()));
    ASSERT_TRUE(_doc->saveAs(file.string().c_str()));
    if (!link("../../real/part.TStd", three) || !link(three, two)
        || !link("../b/two.TStd", one)) {
        GTEST_SKIP() << "no symbolic link can be made here";
    }
    const std::string was = in(file);
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(one.string().c_str()));
    isIn(file, was, {one, two, three});
    EXPECT_EQ(_doc->FileName.getStrValue(), one.string());
}

TEST_F(SaveThroughLinksTest, aFileThatIsNotThereYetIsMadeAtTheEnd)
{
    for (const int links : {1, 2, 3}) {
        SCOPED_TRACE(links);
        const std::string in_ = path(std::to_string(links));
        const std::filesystem::path file = in_ + "/part.TStd";
        std::vector<std::filesystem::path> chain;
        std::filesystem::path to = file;
        for (int i = 0; i < links; ++i) {
            chain.emplace_back(in_ + "/links/" + std::to_string(i) + ".TStd");
            if (!link(to, chain.back())) {
                GTEST_SKIP() << "no symbolic link can be made here";
            }
            to = chain.back().filename();
        }
        const std::string name = to.string();
        const std::string first = in_ + "/links/" + name;
        // one name for it before it is there and after
        const std::string before = App::FileHistory::canonicalPath(first);
        EXPECT_EQ(before, App::FileHistory::canonicalPath(file.string()));
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(first.c_str()));
        EXPECT_EQ(before, App::FileHistory::canonicalPath(first));
        for (const auto& it : chain) {
            EXPECT_TRUE(std::filesystem::is_symlink(it)) << it << " is a link no more";
        }
        ASSERT_TRUE(std::filesystem::is_regular_file(std::filesystem::symlink_status(file)));
        opens(file.string(), _text->getValue());
    }
}

TEST_F(SaveThroughLinksTest, linksThatLeadToEachOtherAreRefused)
{
    const std::string file = path("part.TStd");
    const std::filesystem::path one = path("links/one.TStd");
    const std::filesystem::path two = path("links/two.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    if (!link("two.TStd", one) || !link(one, two)) {
        GTEST_SKIP() << "no symbolic link can be made here";
    }
    const auto before = all();
    fill(1000);
    for (const bool copy : {false, true}) {
        SCOPED_TRACE(copy ? "a copy" : "another name");
        std::string what;
        try {
            copy ? _doc->saveCopy(one.string().c_str()) : _doc->saveAs(one.string().c_str());
        }
        catch (const Base::FileException& e) {
            what = e.what();
        }
        EXPECT_NE(what.find("links"), std::string::npos) << "'" << what << "'";
        EXPECT_NE(what.find("one.TStd"), std::string::npos) << "'" << what << "'";
        EXPECT_TRUE(std::filesystem::is_symlink(one));
        EXPECT_TRUE(std::filesystem::is_symlink(two));
        nothingChanged(before);
        EXPECT_EQ(_doc->FileName.getStrValue(), file);
    }
    EXPECT_TRUE(_doc->save());
    opens(file, _text->getValue());
}

TEST_F(SaveThroughLinksTest, aFolderThatLeadsElsewhereIsOnTheWay)
{
    const std::filesystem::path file = path("real/part.TStd");
    std::filesystem::create_directory(file.parent_path());
    ASSERT_TRUE(_doc->saveAs(file.string().c_str()));
    const std::filesystem::path way = path("way");
    if (!linkFolder(file.parent_path(), way)) {
        GTEST_SKIP() << "no folder can lead to another here";
    }
    struct Way
    {
        std::filesystem::path at;
        ~Way()
        {
            // by itself: what it leads to is not to go with it
            std::error_code ec;
            std::filesystem::remove(at, ec);
        }
    } gone {way};
    // the file through the folder
    std::string was = in(file);
    fill(1000);
    ASSERT_TRUE(_doc->saveAs((way / "part.TStd").string().c_str()));
    EXPECT_TRUE(in(file) != was) << "the file is as it was";
    opens(file.string(), _text->getValue());
    // two links, the second in the folder it leads to
    const std::filesystem::path one = path("links/one.TStd");
    const std::filesystem::path two = path("real/deep/two.TStd");
    if (!link("../part.TStd", two) || !link(way / "deep" / "two.TStd", one)) {
        GTEST_SKIP() << "no symbolic link can be made here";
    }
    was = in(file);
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(one.string().c_str()));
    EXPECT_TRUE(std::filesystem::is_symlink(one));
    EXPECT_TRUE(std::filesystem::is_symlink(two));
    EXPECT_TRUE(in(file) != was) << "the file is as it was";
    opens(file.string(), _text->getValue());
}

TEST_F(SaveThroughLinksTest, aCopyGoesToTheFile)
{
    const std::filesystem::path file = path("real/copy.TStd");
    const std::filesystem::path one = path("links/one.TStd");
    const std::filesystem::path two = path("links/two.TStd");
    std::filesystem::create_directory(file.parent_path());
    if (!link(file, two) || !link("two.TStd", one)) {
        GTEST_SKIP() << "no symbolic link can be made here";
    }
    fill(1000);
    ASSERT_TRUE(_doc->saveCopy(one.string().c_str()));
    isIn(file, "", {one, two});
    const std::string was = in(file);
    fill(1000);
    ASSERT_TRUE(_doc->saveCopy(one.string().c_str()));
    isIn(file, was, {one, two});
}

TEST_F(SaveThroughLinksTest, aChangeByAnotherIsSeenInTheFile)
{
    // Through one link too: on Windows it was the link that was looked at
    const std::filesystem::path file = path("real/part.TStd");
    const std::filesystem::path one = path("links/one.TStd");
    const std::filesystem::path two = path("links/two.TStd");
    std::filesystem::create_directory(file.parent_path());
    if (!link(file, two) || !link("two.TStd", one)) {
        GTEST_SKIP() << "no symbolic link can be made here";
    }
    for (const auto& way : {file, two, one}) {
        SCOPED_TRACE(way.string());
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(way.string().c_str()));
        // another save of it, put there by its own name
        const std::filesystem::path other = path("other.TStd");
        std::filesystem::copy_file(file, other, std::filesystem::copy_options::overwrite_existing);
        fill(2000);
        ASSERT_TRUE(_doc->save());
        EXPECT_FALSE(_doc->isFileChangedElsewhere());
        std::filesystem::copy_file(other, file, std::filesystem::copy_options::overwrite_existing);
        EXPECT_TRUE(_doc->isFileChangedElsewhere());
        // and gone again, the next save has nothing to take in
        std::filesystem::remove(file);
    }
    // the first link made anew, straight to the file: the same file
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(one.string().c_str()));
    std::filesystem::remove(one);
    ASSERT_TRUE(link(file, one));
    EXPECT_FALSE(_doc->isFileChangedElsewhere());
}

#ifdef _WIN32
TEST_F(SaveThroughLinksTest, aShortNameOnTheWayStays)
{
    const std::filesystem::path folder = path("a folder with a long name");
    std::filesystem::create_directory(folder);
    std::wstring name(MAX_PATH, L'\0');
    name.resize(GetShortPathNameW(std::filesystem::path(folder).make_preferred().c_str(),
                                  name.data(), MAX_PATH));
    if (name.empty() || std::filesystem::path(name).filename() == folder.filename()) {
        GTEST_SKIP() << "this volume gives no short name";
    }
    const std::string file = (std::filesystem::path(name) / "part.TStd").generic_string();
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const std::string was = in(file);
    fill(1000);
    ASSERT_TRUE(_doc->save());
    isIn(folder / "part.TStd", was, {});
    EXPECT_EQ(_doc->FileName.getStrValue(), file);
}
#endif

TEST_F(SaveFailsTest, aFileThatMayNotBeWrittenIsReplacedAndKept)
{
    // As before: the folder decides whether a name may be taken
    namespace fs = std::filesystem;
    const std::string file = path("part.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const auto was = all();
    fs::permissions(file, fs::perms::owner_read, fs::perm_options::replace);
    fill(1000);
    EXPECT_TRUE(_doc->save());
    EXPECT_EQ(all().size(), 2U);
    opens(file, _text->getValue());
}

#ifdef _WIN32
TEST_F(SaveFailsTest, aFileAnotherProgramReadsStaysAloneUntilItIsLetGo)
{
    // Another program has the document open and shares reading only: no file can
    // take its name, and the second name it got for a backup goes again
    namespace fs = std::filesystem;
    for (const bool dated : {true, false}) {
        SCOPED_TRACE(dated ? "dated" : "numbered");
        App::DocumentParams::setUseFCBakExtension(dated);
        const std::string file = path(dated ? "dated.TStd" : "numbered.TStd");
        for (const auto& it : all())
            fs::remove(it.first);
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(file.c_str()));
        const auto before = all();
        ASSERT_EQ(before.size(), 1U);
        HANDLE reader = ::CreateFileW(fs::path(file).c_str(), GENERIC_READ, FILE_SHARE_READ,
                                      nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        ASSERT_NE(reader, INVALID_HANDLE_VALUE);
        fill(1000);
        EXPECT_THROW(_doc->save(), Base::FileException);
        ::CloseHandle(reader);
        const auto now = all();
        ASSERT_EQ(now.count(file), 1U);
        EXPECT_TRUE(now.at(file) == before.at(file)) << "the old file is not as it was";
        EXPECT_EQ(fs::hard_link_count(file), 1U) << "a second name of the document is left";
        // the new file stays, named to the user; the old one has no backup
        EXPECT_EQ(now.size(), 2U);
        for (const auto& it : now) {
            EXPECT_TRUE(it.first == file || it.second != before.at(file))
                << it.first << " is the document under another name";
        }
        // let go of, it is saved, with its one backup
        fill(1000);
        ASSERT_TRUE(_doc->save());
        EXPECT_EQ(all().size(), 2U);
        EXPECT_EQ(fs::hard_link_count(file), 1U);
        opens(file, _text->getValue());
    }
}
#endif

TEST_F(SaveFailsTest, aNewFileThatCannotTakeItsNameLeavesTheOldWithNoBackupKept)
{
    App::DocumentParams::setCreateBackupFiles(false);
    const std::string file = path("part.TStd");
    for (const bool dated : {true, false}) {
        App::DocumentParams::setUseFCBakExtension(dated);
        fill(1000);
        ASSERT_TRUE(_doc->saveAs(file.c_str()));
        const auto before = all();
        ASSERT_EQ(before.size(), 1U);
        fill(1000);
        notRenamed([&] { _doc->save(); });
        nothingChanged(before);
        ASSERT_TRUE(_doc->save());
        EXPECT_EQ(all().size(), 1U);
        opens(file, _text->getValue());
    }
}

#ifndef _WIN32
TEST_F(SaveFailsTest, whereverTheRoomEnds)
{
    const std::string file = path("part.TStd");
    fill(100000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const auto size = Base::FileInfo(file).size();
    const auto before = all();
    // in the first member, half way, in the archive's directory at its end
    for (const auto room : {uint64_t(100), size / 2, size - 100}) {
        refused(room, file, [&] { _doc->save(); });
        nothingChanged(before);
    }
}

TEST_F(SaveFailsTest, aCopyLeavesTheCopyThatWasThere)
{
    const std::string file = path("part.TStd");
    const std::string copy = path("copy.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    ASSERT_TRUE(_doc->saveCopy(copy.c_str()));
    const auto before = all();
    fill(1000000);
    refused(65536, copy, [&] { _doc->saveCopy(copy.c_str()); });
    nothingChanged(before);
}

TEST_F(SaveFailsTest, anotherNameLeavesNoPartOfAFile)
{
    const std::string file = path("part.TStd");
    const std::string other = path("other.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const auto before = all();
    fill(1000000);
    refused(65536, other, [&] { _doc->saveAs(other.c_str()); });
    nothingChanged(before);
    // and the document is still the file's that is there
    EXPECT_EQ(_doc->FileName.getStrValue(), file);
    EXPECT_EQ(_doc->Label.getStrValue(), "part");
    ASSERT_TRUE(_doc->save());
    opens(file, _text->getValue());
    EXPECT_FALSE(Base::FileInfo(other).exists());
}

TEST_F(SaveFailsTest, objectsBroughtInFromAnotherDocumentAreWholeOrNone)
{
    // They go through a temporary file: a part of one was brought in for all
    // of them (register 967)
    fill(1000000);
    ASSERT_TRUE(_doc->saveAs(path("part.TStd").c_str()));
    const std::string name = App::GetApplication().getUniqueDocumentName("brings");
    App::Document* other = App::GetApplication().newDocument(name.c_str(), "testUser");
    ASSERT_TRUE(other->saveAs(path("other.TStd").c_str()));
    auto link = dynamic_cast<App::Link*>(other->addObject("App::Link", "Link"));
    ASSERT_NE(link, nullptr);
    App::DocumentObject* holder = _doc->getObject("Holder");
    link->LinkedObject.setValue(holder);
    ASSERT_EQ(other->countObjects(), 1);

    std::string what;
    {
        Room room(65536);
        try {
            other->importLinks({link});
        }
        catch (const Base::Exception& e) {
            what = e.what();
        }
    }
    EXPECT_NE(what.find("not written whole"), std::string::npos) << "said: " << what;
    EXPECT_EQ(other->countObjects(), 1) << "a part was brought in";
    EXPECT_EQ(link->LinkedObject.getValue(), holder);

    // with room it is
    EXPECT_NO_THROW(other->importLinks({link}));
    EXPECT_EQ(other->countObjects(), 2);
    auto brought = other->getObject("Holder");
    ASSERT_NE(brought, nullptr);
    auto text = dynamic_cast<App::PropertyString*>(brought->getPropertyByName("Text"));
    ASSERT_NE(text, nullptr);
    EXPECT_EQ(text->getStrValue(), _text->getStrValue());
    App::GetApplication().closeDocument(name.c_str());
}

TEST_F(SaveFailsTest, aLargeCopyIsWholeOrNone)
{
    // over 10 MB a copy goes through a temporary file too
    fill(12000000);
    App::DocumentObject* holder = _doc->getObject("Holder");
    const int count = _doc->countObjects();
    std::string what;
    {
        Room room(65536);
        try {
            _doc->copyObject({holder}, false);
        }
        catch (const Base::Exception& e) {
            what = e.what();
        }
    }
    EXPECT_NE(what.find("not written whole"), std::string::npos) << "said: " << what;
    EXPECT_EQ(_doc->countObjects(), count) << "a part was brought in";
    const auto copies = _doc->copyObject({holder}, false);
    ASSERT_EQ(copies.size(), 1U);
    auto text = dynamic_cast<App::PropertyString*>(copies.front()->getPropertyByName("Text"));
    ASSERT_NE(text, nullptr);
    EXPECT_EQ(text->getStrValue(), _text->getStrValue());
}
#endif

TEST_F(SaveFailsTest, whatRefusedSavesLeaveGoesWithTheNextGoodOne)
{
    // Another program holds the file: the new one is whole and stays beside
    // it, named to the user, until the document is saved after all
    // (register 943)
    App::DocumentParams::setCreateBackupFiles(false);
    const std::string file = path("part.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    const auto before = all();
    ASSERT_EQ(before.size(), 1U);
    for (int n = 0; n < 3; ++n) {
        fill(1000);
        Base::FileInfo::setRetryFault([](const char* what) {
            return std::string(what) == "rename" ? 2 : 0;
        });
        EXPECT_THROW(_doc->save(), Base::FileException);
        Base::FileInfo::setRetryFault({});
    }
    auto now = all();
    EXPECT_EQ(now.size(), 4U) << "the new file of each stays";
    EXPECT_TRUE(now[file] == before.at(file)) << "and the old one is as it was";

    // One of them was written since: it is not the program's any more
    std::string changed;
    for (const auto& it : now) {
        if (it.first != file) {
            changed = it.first;
        }
    }
    std::ofstream(changed, std::ios::app) << "by another program";
    // A copy saved elsewhere is not this document saved
    ASSERT_TRUE(_doc->saveCopy(path("copy.TStd").c_str()));
    EXPECT_EQ(all().size(), 5U);
    ASSERT_TRUE(_doc->save());
    now = all();
    EXPECT_EQ(now.size(), 3U);
    EXPECT_EQ(now.count(file), 1U);
    EXPECT_EQ(now.count(changed), 1U);
    opens(file, _text->getValue());
}

#ifndef _WIN32
TEST_F(SaveFailsTest, aRefusedSaveAsTakesItsLockFileAlong)
{
    const std::string file = path("part.TStd");
    const std::string other = path("other.TStd");
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(file.c_str()));
    fill(1000000);
    refused(65536, other, [&] { _doc->saveAs(other.c_str()); });
    EXPECT_FALSE(std::filesystem::exists(path(".~other.TStd.lock")));
    EXPECT_TRUE(std::filesystem::exists(path(".~part.TStd.lock"))) << "the document's own";
    // one that was there is not this program's to take
    std::ofstream(path(".~other.TStd.lock")).close();
    refused(65536, other, [&] { _doc->saveAs(other.c_str()); });
    EXPECT_TRUE(std::filesystem::exists(path(".~other.TStd.lock")));
}

TEST_F(SaveFailsTest, aFolderStaysAsItWas)
{
    const std::string folder = path("part");
    ASSERT_TRUE(Base::FileInfo(folder).createDirectory());
    fill(1000);
    ASSERT_TRUE(_doc->saveAs(folder.c_str()));
    const auto before = all();
    ASSERT_GE(before.size(), 1U);
    fill(1000000);
    refused(65536, folder, [&] { _doc->save(); });
    nothingChanged(before);
    ASSERT_TRUE(_doc->save());
    EXPECT_GT(all().size(), 0U);
}
#endif

// Register 1261: an old file raised to this program's format is saved in a file
// beside it. Where that is refused or fails with nothing written, the document has
// the name it had: under the new one the next save took the file there for its own,
// and replaced it without a word
class RaiseFailsTest: public SaveFailsTest
{
protected:
    /// The document in part.FCStd, with a file it includes, raised and not saved
    void raised()
    {
        old = path("part.FCStd");
        there = path("part.TStd");
        fill(1000);
        std::ofstream(path("note.txt")) << "included";
        auto holder = _doc->getObject("Holder");
        auto file = dynamic_cast<App::PropertyFileIncluded*>(
            holder->addDynamicProperty("App::PropertyFileIncluded", "Note"));
        ASSERT_NE(file, nullptr);
        file->setValue(path("note.txt").c_str());
        ASSERT_TRUE(_doc->saveAs(old.c_str()));
        _doc->SaveSchemaVersion.setValue(App::Document::getCurrentSchemaVersion());
        ASSERT_EQ(_doc->getSaveFileName(), there);
        fill(1000);
    }

    /// Named as it was, with its folder and the file it includes
    void asItWas() const
    {
        EXPECT_EQ(_doc->FileName.getStrValue(), old);
        EXPECT_EQ(_doc->getSaveFileName(), there);
        hasItsFile();
    }

    void hasItsFile() const
    {
        EXPECT_TRUE(Base::FileInfo(_doc->TransientDir.getStrValue()).isDir());
        auto file = dynamic_cast<App::PropertyFileIncluded*>(
            _doc->getObject("Holder")->getPropertyByName("Note"));
        std::ifstream in(file->getValue(), std::ios::binary);
        EXPECT_EQ(std::string(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()),
                  "included");
    }

    std::string old;
    std::string there;
};

TEST_F(RaiseFailsTest, refusedForAnotherDocumentItIsAskedAgain)
{
    raised();
    const std::string name = App::GetApplication().getUniqueDocumentName("saveOther");
    App::Document* other = App::GetApplication().newDocument(name.c_str(), "testUser");
    ASSERT_TRUE(other->saveAs(there.c_str()));
    const auto before = all();

    ASSERT_EQ(_doc->getFileInTheWay(), there);
    _doc->mayReplaceOnSave(there);
    EXPECT_THROW(_doc->save(), Base::FileException);
    nothingChanged(before);
    asItWas();

    // the other one closed, its file is still in the way
    App::GetApplication().closeDocument(name.c_str());
    EXPECT_EQ(_doc->getFileInTheWay(), there);
    EXPECT_THROW(_doc->save(), Base::FileException);
    nothingChanged(before);
    asItWas();

    // and goes by a word for it
    _doc->mayReplaceOnSave(there);
    ASSERT_TRUE(_doc->save());
    EXPECT_EQ(_doc->FileName.getStrValue(), there);
    hasItsFile();
    opens(there, _text->getValue());
}

TEST_F(RaiseFailsTest, notWrittenItHasItsNameBack)
{
    raised();
    const auto before = all();
    for (int n = 0; n < 2; ++n) {
        notRenamed([&] { _doc->save(); });
        nothingChanged(before);
        asItWas();
    }
    // somebody else's file is there by now
    std::ofstream(there) << "another file";
    EXPECT_THROW(_doc->save(), Base::FileException);
    EXPECT_EQ(std::filesystem::file_size(there), 12U);
    std::filesystem::remove(there);
    ASSERT_TRUE(_doc->save());
    EXPECT_EQ(_doc->FileName.getStrValue(), there);
    hasItsFile();
    opens(there, _text->getValue());
}

TEST_F(RaiseFailsTest, writtenAndFailedAfterItKeepsTheNewName)
{
    raised();
    {
        fastsignals::scoped_connection fails = _doc->signalFinishSave.connect(
            [](const App::Document&, const std::string&) { throw Base::RuntimeError("after"); });
        EXPECT_THROW(_doc->save(), Base::RuntimeError);
    }
    EXPECT_EQ(_doc->FileName.getStrValue(), there);
    hasItsFile();
    opens(there, _text->getValue());
    ASSERT_TRUE(_doc->save());
    EXPECT_EQ(_doc->FileName.getStrValue(), there);
}

// The document's own file is not in its way, whatever way its path is written
TEST_F(RaiseFailsTest, itsOwnFileIsKnownByEveryPath)
{
    raised();
    ASSERT_TRUE(_doc->save());
    std::vector<std::string> ways {_dir + "/./part.FCStd", _dir + "/none/../part.FCStd",
        std::filesystem::relative(old).string()};
#ifdef _WIN32
    std::string back = old;
    std::replace(back.begin(), back.end(), '/', '\\');
    ways.push_back(back);
    ways.push_back(path("PART.FCStd"));
#endif
    for (const auto& way : ways) {
        SCOPED_TRACE(way);
        ASSERT_TRUE(_doc->saveAs(way.c_str()));
        _doc->SaveSchemaVersion.setValue(App::Document::getCurrentSchemaVersion());
        ASSERT_NE(_doc->getSaveFileName(), _doc->FileName.getStrValue());
        EXPECT_EQ(_doc->getFileInTheWay(), "");
        fill(1000);
        EXPECT_NO_THROW(EXPECT_TRUE(_doc->save()));
    }
    // written by somebody else since, it is
    ASSERT_TRUE(_doc->saveAs(old.c_str()));
    _doc->SaveSchemaVersion.setValue(App::Document::getCurrentSchemaVersion());
    std::ofstream(there) << "another file";
    EXPECT_NE(_doc->getFileInTheWay(), "");
}

// NOLINTEND(readability-magic-numbers)
