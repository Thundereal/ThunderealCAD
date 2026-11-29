// SPDX-License-Identifier: LGPL-2.1-or-later

// A parameter file is saved beside itself and renamed over, never in place
// (Base/Parameter.cpp, ParameterManager::SaveDocument, 2026-11-30): a reader
// never sees it empty or cut short. A link stays a link, a file that may not
// be written is not replaced, a failed write leaves the old file; and a file
// that cannot be read whole is copied aside before anything saves over it.
// Scratch files only: no default profile is involved.

#include "gtest/gtest.h"

#include "Base/Parameter.h"
#include <src/TempDirectory.h>

#include <atomic>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#include <process.h>
#else
#include <unistd.h>
#endif

namespace fs = std::filesystem;

namespace
{

std::string readAll(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

/// A manager of `values` entries, so its file takes some writing
Base::Reference<ParameterManager> made(int values)
{
    auto mgr = ParameterManager::Create();
    mgr->CreateDocument();
    auto group = mgr->GetGroup("BaseApp/Preferences/ParameterSave");
    for (int i = 0; i < values; ++i) {
        group->SetASCII(("Value" + std::to_string(i)).c_str(),
                        std::string(40, char('a' + i % 26)).c_str());
    }
    return mgr;
}

std::vector<std::string> names(const fs::path& dir)
{
    std::vector<std::string> out;
    for (const auto& entry : fs::directory_iterator(dir)) {
        out.push_back(entry.path().filename().string());
    }
    return out;
}

long pid()
{
#ifdef _WIN32
    return _getpid();
#else
    return static_cast<long>(getpid());
#endif
}

}  // namespace

TEST(ParameterSave, aSaveReplacesTheFileAndLeavesNoTemporary)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    auto mgr = made(10);
    mgr->SaveDocument(file.string().c_str());
    mgr->GetGroup("BaseApp/Preferences/ParameterSave")->SetInt("Changed", 7);
    mgr->SaveDocument(file.string().c_str());
    EXPECT_EQ(names(dir.path()), std::vector<std::string> {"user.cfg"});
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(file.string().c_str()), 1);
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/ParameterSave")->GetInt("Changed", 0), 7);
}

TEST(ParameterSave, aReaderNeverSeesThePartOfAFile)
{
    // The one most wanted on Windows, run there more than once: a save in
    // place truncated the file and wrote it in chunks, and a reader between
    // the two read it empty or cut short
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    auto mgr = made(3000);
    mgr->SaveDocument(file.string().c_str());
    const std::string whole = readAll(file);
    ASSERT_GT(whole.size(), 100000U);

    std::atomic<bool> done {false};
    std::atomic<int> reads {0};
    std::atomic<int> partial {0};
    size_t shortest = whole.size();
    std::thread reader([&] {
        while (!done) {
            const std::string seen = readAll(file);
            ++reads;
            if (seen != whole) {
                ++partial;
                shortest = std::min(shortest, seen.size());
            }
        }
    });
    for (int i = 0; i < 200; ++i) {
        mgr->SaveDocument(file.string().c_str());
    }
    done = true;
    reader.join();
    EXPECT_EQ(partial.load(), 0) << partial << " of " << reads << " reads saw " << shortest
                                 << " bytes of " << whole.size();
    EXPECT_GT(reads.load(), 0);
}

TEST(ParameterSave, aReadOnlyFileIsNotReplaced)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(5)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    fs::permissions(file,
                    fs::perms::owner_write | fs::perms::group_write | fs::perms::others_write,
                    fs::perm_options::remove);
    made(50)->SaveDocument(file.string().c_str());
    const std::string after = readAll(file);
    fs::permissions(file, fs::perms::owner_write, fs::perm_options::add);
    EXPECT_EQ(after, before);
    EXPECT_EQ(names(dir.path()), std::vector<std::string> {"user.cfg"});
}

TEST(ParameterSave, aLinkStaysALinkAndItsTargetIsWritten)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path real = dir.path() / "real.cfg";
    const fs::path link = dir.path() / "user.cfg";
    made(5)->SaveDocument(real.string().c_str());
    std::error_code ec;
    fs::create_symlink(real, link, ec);
    if (ec) {
        // Windows without the right or developer mode to make one
        GTEST_SKIP() << "no symbolic link can be made here: " << ec.message();
    }
    made(20)->SaveDocument(link.string().c_str());
    EXPECT_TRUE(fs::is_symlink(link));
    auto back = ParameterManager::Create();
    EXPECT_EQ(back->LoadDocument(real.string().c_str()), 1);
    EXPECT_EQ(back->GetGroup("BaseApp/Preferences/ParameterSave")->GetASCII("Value19", ""),
              std::string(40, 't'));
}

TEST(ParameterSave, aFailedWriteLeavesTheOldFile)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(5)->SaveDocument(file.string().c_str());
    const std::string before = readAll(file);
    // the temporary's name taken by a folder: the new content cannot be
    // written
    fs::path blocked = file;
    blocked += "." + std::to_string(pid()) + ".tmp";
    fs::create_directory(blocked);
    made(50)->SaveDocument(file.string().c_str());
    EXPECT_EQ(readAll(file), before);
    EXPECT_TRUE(fs::is_directory(blocked)) << "what was in the way is not the save's to remove";
}

TEST(ParameterSave, aFileCutShortIsKeptAsideAndSaid)
{
    tests::TempDirectory dir {"paramsave"};
    const fs::path file = dir.path() / "user.cfg";
    made(200)->SaveDocument(file.string().c_str());
    const std::string whole = readAll(file);
    const std::string cut = whole.substr(0, whole.size() / 2);
    {
        std::ofstream out(file, std::ios::binary | std::ios::trunc);
        out << cut;
    }
    auto mgr = ParameterManager::Create();
    // the part before the cut is what this session has, as before -- but the
    // load says it was not whole
    EXPECT_EQ(mgr->LoadDocument(file.string().c_str()), 0);
    std::vector<fs::path> kept;
    for (const auto& entry : fs::directory_iterator(dir.path())) {
        if (entry.path().filename().string().rfind("user.cfg.unreadable-", 0) == 0) {
            kept.push_back(entry.path());
        }
    }
    ASSERT_EQ(kept.size(), 1U) << "the damaged file was not kept aside";
    EXPECT_EQ(readAll(kept.front()), cut);
}
