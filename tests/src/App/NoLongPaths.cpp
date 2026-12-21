// SPDX-License-Identifier: LGPL-2.1-or-later

// Where a document's history cannot be kept, the user is told -- once a
// session, not at every save or commit -- and the document still works and
// saves. Before, a line in the log was all: on Windows without long paths, a
// temp folder deep enough lost every saved file's history silently.
//
// NoLongPaths_tests_run is built without the longPathAware manifest
// (tests/CMakeLists.txt), so on Windows these paths fail whatever the
// machine's LongPathsEnabled says. The three cases, from the shallowest:
//   - the copy a save makes of the history, <transient>/history/embed-<uuid>
//     .db, past MAX_PATH while the transient folder and the log's own files
//     fit: saved, the file without its history, said;
//   - the transient folder made, its history folder or the log's files past
//     the limit: no log, said;
//   - the transient folder itself past what CreateDirectoryW makes: no
//     folder, said.
// Elsewhere there is no such limit to meet, and the folders are made
// read-only instead.

#include "gtest/gtest.h"

#include <algorithm>
#include <filesystem>
#include <string>
#include <vector>

#ifdef _WIN32
#include <process.h>
#include <windows.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#endif

#include "App/Application.h"
#include "App/Document.h"
#include "App/DocumentParams.h"
#include "App/FileHistory.h"
#include "Base/Console.h"

#include "InitApplication.h"

namespace fs = std::filesystem;

namespace
{

/// The user warnings sent while it is attached
struct Told: Base::ILogger
{
    std::vector<std::string> warnings;
    void SendLog(const std::string& /*notifiername*/,
                 const std::string& msg,
                 Base::LogStyle level,
                 Base::IntendedRecipient recipient,
                 Base::ContentType /*content*/) override
    {
        if (level == Base::LogStyle::Warning && recipient == Base::IntendedRecipient::User) {
            warnings.push_back(msg);
        }
    }
    const char* Name() override
    {
        return "NoLongPathsTold";
    }
    size_t about(const std::string& text) const
    {
        return std::count_if(warnings.begin(), warnings.end(), [&](const std::string& w) {
            return w.find(text) != std::string::npos;
        });
    }
    std::string all() const
    {
        std::string s;
        for (const auto& w : warnings) {
            s += w;
        }
        return s;
    }
};

int pid()
{
#ifdef _WIN32
    return _getpid();
#else
    return static_cast<int>(getpid());
#endif
}

/// A path past MAX_PATH reached anyway, to make and to remove what is there
fs::path reach(const std::string& path)
{
#ifdef _WIN32
    return fs::path(L"\\\\?\\" + fs::path(path).wstring());
#else
    return fs::path(path);
#endif
}

/// The folder this run makes everything in
std::string root()
{
    return (fs::temp_directory_path() / ("fc-nolp-" + std::to_string(pid()))).string();
}

#ifdef _WIN32
/// A folder in root() whose path, with its separator, is \a length long
std::string deepFolder(size_t length)
{
    std::string deep = root();
    while (deep.size() + 1 < length) {
        deep += "\\" + std::string(std::min<size_t>(100, length - deep.size() - 2), 'd');
    }
    deep += "\\";
    return deep;
}

/// How long a document's transient folder name is in this process:
/// <exe>_Doc_<uuid>_<hash6>_<pid> (Document::getTransientDirectoryName())
size_t transientName()
{
    return App::Application::getExecutableName().size() + 5 + 36 + 1 + 6 + 1
        + std::to_string(pid()).size();
}
#endif

class NoLongPaths: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        // The temp folder, set before the application reads it. 165
        // characters on Windows: the transient folder (about 65 more) still
        // under what CreateDirectoryW makes, the log's files (19 more) under
        // MAX_PATH, the embedded copy (54 more) past it.
#ifdef _WIN32
        const std::string deep = deepFolder(165);
        fs::create_directories(reach(deep));
        _putenv_s("FREECAD_USER_TEMP", deep.c_str());
        SetEnvironmentVariableA("FREECAD_USER_TEMP", deep.c_str());
#else
        const std::string deep = root() + "/";
        fs::create_directories(deep);
        setenv("FREECAD_USER_TEMP", deep.c_str(), 1);
#endif
        tests::initApplication();
        _cache = App::Application::getUserCachePath();
    }

    static void TearDownTestSuite()
    {
        std::error_code ec;
#ifndef _WIN32
        // a folder a test made read-only and could not give back stops the
        // remove: make every folder of the run writable first
        for (auto it = fs::recursive_directory_iterator(root(), ec);
             !ec && it != fs::recursive_directory_iterator();
             it.increment(ec)) {
            if (it->is_directory(ec)) {
                chmod(it->path().c_str(), 0755);
            }
        }
        ec.clear();
#endif
        fs::remove_all(reach(root()), ec);
        // nothing of the run is left in the temp folder (register 803)
        EXPECT_FALSE(fs::exists(reach(root()))) << root() << " is left behind: " << ec.message();
    }

    void SetUp() override
    {
#ifndef _WIN32
        if (geteuid() == 0) {
            GTEST_SKIP() << "run as root: a read-only folder does not stop it";
        }
#endif
        _mode = App::DocumentParams::getTransactionLog();
        App::DocumentParams::setTransactionLog(2);  // embedded
        Base::Console().AttachObserver(&told);
    }

    void TearDown() override
    {
        Base::Console().DetachObserver(&told);
        App::DocumentParams::setTransactionLog(_mode);
        App::Application::Config()["UserCachePath"] = _cache;
    }

    static void edit(App::Document* doc, const char* name)
    {
        doc->openTransaction(name);
        doc->addObject("App::FeatureTest", "Obj");
        doc->commitTransaction();
    }

    Told told;
    static std::string _cache;
    long _mode {0};
};

std::string NoLongPaths::_cache;

}  // namespace

TEST_F(NoLongPaths, aSaveWhoseHistoryCannotBeWrittenSaysSo)
{
    const std::string file = root() + "-save.FCStd";
    App::Document* doc = App::GetApplication().newDocument("NoLongPathsSave", "NoLongPathsSave");
    doc->setUndoMode(1);
    edit(doc, "make");
    // The log itself is open: what fails is the copy a save makes of it
    EXPECT_TRUE(doc->getTransactionLog());
    const std::string history = doc->TransientDir.getStrValue() + "/history";
#ifndef _WIN32
    chmod(history.c_str(), 0555);
#endif

    // Saved, its history not in the file, and the user told why
    EXPECT_TRUE(doc->saveAs(file.c_str()));
    App::FileHistory::Saved saved;
    std::string reason;
    EXPECT_TRUE(App::FileHistory::savedAs(file, saved, &reason)) << reason;
    EXPECT_FALSE(saved.history);
    EXPECT_EQ(told.about("could not be written into the file"), 1u) << told.all();
    EXPECT_EQ(told.about("The document itself is saved"), 1u);
#ifdef _WIN32
    EXPECT_EQ(told.about("too deep for Windows"), 1u);
#endif

    // Saved again: saved, and not said again
    edit(doc, "more");
    EXPECT_TRUE(doc->save());
    EXPECT_EQ(told.about("could not be written into the file"), 1u);

    // Closed, the document's folder goes, its history with it (register 803).
    // The save moved that folder -- its name is made from the file's -- so
    // the history to make writable again is where it is now.
    const std::string transient = doc->TransientDir.getStrValue();
#ifndef _WIN32
    chmod(history.c_str(), 0755);
    chmod((transient + "/history").c_str(), 0755);
#endif
    App::GetApplication().closeDocument(doc->getName());
    EXPECT_FALSE(fs::exists(transient)) << transient << " is left behind";
    // The file and the backup its second save made
    std::error_code ec;
    const std::string stem = fs::path(root()).filename().string() + "-save";
    for (const auto& entry : fs::directory_iterator(fs::temp_directory_path(), ec)) {
        if (entry.path().filename().string().rfind(stem, 0) == 0) {
            fs::remove(entry.path(), ec);
        }
    }
}

TEST_F(NoLongPaths, aLogThatCannotOpenSaysSo)
{
#ifdef _WIN32
    // The transient folder 244 long: made, and nothing the log makes in it
    // fits -- its history folder (252) past what CreateDirectoryW makes
    const std::string cache = deepFolder(244 - transientName());
    fs::create_directories(reach(cache));
    App::Application::Config()["UserCachePath"] = cache;
    App::Document* doc = App::GetApplication().newDocument("NoLongPathsLog", "NoLongPathsLog");
    ASSERT_FALSE(doc->TransientDir.getStrValue().empty());
    EXPECT_EQ(doc->TransientDir.getStrValue().size(), 244u) << doc->TransientDir.getStrValue();
#else
    App::Document* doc = App::GetApplication().newDocument("NoLongPathsLog", "NoLongPathsLog");
    ASSERT_FALSE(doc->TransientDir.getStrValue().empty());
    chmod(doc->TransientDir.getValue(), 0555);
#endif
    doc->setUndoMode(1);
    // No log, the commits made all the same, and said once
    edit(doc, "make");
    edit(doc, "more");
    EXPECT_FALSE(doc->getTransactionLog());
    EXPECT_EQ(doc->countObjects(), 2);
    EXPECT_EQ(told.about("keeps no history while it is open"), 1u) << told.all();
#ifdef _WIN32
    EXPECT_EQ(told.about("too deep for Windows"), 1u);
#else
    chmod(doc->TransientDir.getValue(), 0755);
#endif
    App::GetApplication().closeDocument(doc->getName());
}

TEST_F(NoLongPaths, noTransientFolderSaysSo)
{
#ifdef _WIN32
    // The transient folder 255 long: past what CreateDirectoryW makes
    const std::string cache = deepFolder(255 - transientName());
    fs::create_directories(reach(cache));
#else
    const std::string cache = root() + "/readonly/";
    fs::create_directories(cache);
    chmod(cache.c_str(), 0555);
#endif
    App::Application::Config()["UserCachePath"] = cache;
    App::Document* doc =
        App::GetApplication().newDocument("NoLongPathsFolder", "NoLongPathsFolder");
    EXPECT_TRUE(doc->TransientDir.getStrValue().empty()) << doc->TransientDir.getStrValue();
    doc->setUndoMode(1);
    edit(doc, "make");
    EXPECT_EQ(doc->countObjects(), 1);
    EXPECT_EQ(told.about("has no folder of its own while it is open"), 1u) << told.all();
#ifdef _WIN32
    EXPECT_EQ(told.about("too deep for Windows"), 1u);
#else
    chmod(cache.c_str(), 0755);
#endif
    App::GetApplication().closeDocument(doc->getName());
}
