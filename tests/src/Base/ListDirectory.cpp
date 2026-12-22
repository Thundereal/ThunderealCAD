// SPDX-License-Identifier: LGPL-2.1-or-later

// Base::FileInfo::listDirectory(): every entry of a directory, or false. The
// listing before it gave an empty one for a directory it could not open, and
// its callers took that for a directory with nothing in it (register 862).

#include "gtest/gtest.h"

#include "Base/FileInfo.h"
#include <src/TempDirectory.h>

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#ifndef _WIN32
#include <unistd.h>
#endif

namespace fs = std::filesystem;

namespace
{

std::vector<std::string> names(const std::vector<Base::FileInfo>& entries)
{
    std::vector<std::string> out;
    for (const auto& entry : entries) {
        out.push_back(entry.fileName());
    }
    std::sort(out.begin(), out.end());
    return out;
}

using Names = std::vector<std::string>;

}  // namespace

TEST(ListDirectory, everyEntryAndNoneOfTheDirectorysOwn)
{
    tests::TempDirectory temp {"listdir"};
    fs::create_directories(temp.path() / "folder" / "inner");
    for (const char* name : {"a", ".hidden", "b.txt"}) {
        std::ofstream(temp.path() / name) << "content";
    }
    const Base::FileInfo dir(temp.path().string());
    std::vector<Base::FileInfo> entries {Base::FileInfo("from before")};
    EXPECT_TRUE(dir.listDirectory(entries));
    EXPECT_EQ(names(entries), (Names {".hidden", "a", "b.txt", "folder"}));
    EXPECT_EQ(names(dir.getDirectoryContent()), names(entries));
}

TEST(ListDirectory, anEmptyDirectoryIsListed)
{
    tests::TempDirectory temp {"listempty"};
    std::vector<Base::FileInfo> entries;
    EXPECT_TRUE(Base::FileInfo(temp.path().string()).listDirectory(entries));
    EXPECT_TRUE(entries.empty());
}

TEST(ListDirectory, whatIsNoDirectoryIsNot)
{
    tests::TempDirectory temp {"listnone"};
    std::ofstream(temp.path() / "file") << "content";
    std::vector<Base::FileInfo> entries;
    EXPECT_FALSE(Base::FileInfo((temp.path() / "nowhere").string()).listDirectory(entries));
    EXPECT_FALSE(Base::FileInfo((temp.path() / "file").string()).listDirectory(entries));
    EXPECT_TRUE(entries.empty());
}

#ifndef _WIN32
TEST(ListDirectory, oneThatMayNotBeReadIsNotAnEmptyOne)
{
    if (::geteuid() == 0) {
        GTEST_SKIP() << "root may read every directory";
    }
    tests::TempDirectory temp {"listdenied"};
    const fs::path denied = temp.path() / "denied";
    fs::create_directories(denied);
    std::ofstream(denied / "file") << "content";
    fs::permissions(denied, fs::perms::owner_write | fs::perms::owner_exec);
    std::vector<Base::FileInfo> entries;
    const bool listed = Base::FileInfo(denied.string()).listDirectory(entries);
    fs::permissions(denied, fs::perms::owner_all);
    EXPECT_FALSE(listed);
    EXPECT_TRUE(entries.empty());
}
#endif

// On Windows one whose path is near the 260 characters the ordinary calls
// stop at was listed as empty: each length around that, and well past it
TEST(ListDirectory, aDeepDirectoryIsListed)
{
    tests::TempDirectory temp {"listdeep"};
    for (const std::size_t length : {240, 247, 248, 249, 255, 258, 259, 260, 261, 300, 400}) {
        std::string path = temp.path().string();
        ASSERT_LT(path.size() + 2, length);
        while (path.size() < length) {
            // no component longer than 40, none of them empty
            const std::size_t left = length - path.size() - 1;
            path += "/" + std::string(left <= 40 ? left : std::min<std::size_t>(left - 2, 40), 'd');
        }
        ASSERT_EQ(path.size(), length);
        const Base::FileInfo dir(path);
        ASSERT_TRUE(dir.createDirectories()) << length;
        ASSERT_TRUE(Base::FileInfo(path + "/inner").createDirectories()) << length;
        std::vector<Base::FileInfo> entries;
        EXPECT_TRUE(dir.listDirectory(entries)) << length;
        const Names found = names(entries);
        EXPECT_EQ(std::count(found.begin(), found.end(), "inner"), 1) << length;
    }
    EXPECT_TRUE(Base::FileInfo(temp.path().string() + "/" + std::string(40, 'd'))
                    .deleteDirectoryRecursive());
}

#ifdef _WIN32
// A drive's root has no "." and no "..": its first entry was left out
TEST(ListDirectory, aDrivesRootHasItsFirstEntry)
{
    const fs::path root = fs::temp_directory_path().root_path();
    Names want;
    for (const auto& entry : fs::directory_iterator(root)) {
        const auto name = entry.path().filename().u8string();
        want.emplace_back(name.begin(), name.end());
    }
    std::sort(want.begin(), want.end());
    std::vector<Base::FileInfo> entries;
    EXPECT_TRUE(Base::FileInfo(root.string()).listDirectory(entries));
    EXPECT_EQ(names(entries), want);
}
#endif
