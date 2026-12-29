// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <string>

#include <Base/FileInfo.h>
#include <Base/InnerName.h>

TEST(InnerNameTest, namesOfADocumentsOwnFiles)
{
    for (const char* name : {"Document.xml", "blobs/6ae1.brp", "thumbnails/Thumbnail.png",
                             "a..b", "..a/b", "a/..b/c", ".hidden", "a//b", "Pad 1.brp"}) {
        EXPECT_TRUE(Base::isInnerName(name)) << name;
        EXPECT_TRUE(Base::isInnerNameEverywhere(name)) << name;
        EXPECT_FALSE(Base::leavesItsFolder(name)) << name;
        EXPECT_EQ(Base::innerNameEverywhere(name), name);
    }
}

TEST(InnerNameTest, namesThatLeaveTheFolder)
{
    for (const char* name : {"", "/a", "\\a", "..", "../a", "..\\a", "a/../../b", "a\\..\\b",
                             "a/..", "C:/a", "C:\\a", "c:/", "\\\\host\\share\\a", "//host/share"}) {
        EXPECT_FALSE(Base::isInnerName(name)) << name;
        EXPECT_FALSE(Base::isInnerNameEverywhere(name)) << name;
        EXPECT_TRUE(Base::leavesItsFolder(name)) << name;
    }
}

TEST(InnerNameTest, namesOnlySomeSystemsHave)
{
    // lawful for a file here and there, a drive or a stream on Windows
#ifdef _WIN32
    constexpr bool lawful = false;
#else
    constexpr bool lawful = true;
#endif
    for (const char* name : {"C:a", "photo 12:30.png", "a.png:b", "a\nb", "CON", "a/nul.brp",
                             "Com1.txt", "LPT9", "CON .brp", "conin$.txt", "a./b", "a /b", "b.",
                             "a/b ", "a/."}) {
        EXPECT_EQ(Base::isInnerName(name), lawful) << name;
        EXPECT_FALSE(Base::isInnerNameEverywhere(name)) << name;
        const std::string other = Base::innerNameEverywhere(name);
        EXPECT_NE(other, name);
        EXPECT_TRUE(Base::isInnerNameEverywhere(other)) << name << " -> " << other;
    }
    for (const char* name : {"CONE.brp", "Com12", "console", "a.CON"}) {
        EXPECT_TRUE(Base::isInnerNameEverywhere(name)) << name;
    }
}

TEST(InnerNameTest, wherePathsLieOnTheDisk)
{
    namespace fs = std::filesystem;
    const fs::path root = fs::path(Base::FileInfo::getTempFileName()).concat("d");
    fs::create_directories(root / "folder" / "sub");
    fs::create_directories(root / "folder2");
    const std::string folder = (root / "folder").string();
    EXPECT_TRUE(Base::liesInFolder(folder, folder + "/a"));
    EXPECT_TRUE(Base::liesInFolder(folder, folder + "/sub/b/c"));
    EXPECT_TRUE(Base::liesInFolder(folder + "/", folder + "/sub/../a"));
    EXPECT_FALSE(Base::liesInFolder(folder, folder + "/../a"));
    EXPECT_FALSE(Base::liesInFolder(folder, folder + "2/a"));
    // not there, and so not known to lead out
    EXPECT_TRUE(Base::liesInFolder(folder + "/gone", folder + "/gone/a"));
    EXPECT_FALSE(Base::liesInFolder(folder + "/gone", folder + "/a"));
    std::error_code failed;
    fs::create_directory_symlink(root / "folder2", root / "folder" / "out", failed);
    if (!failed) {
        EXPECT_FALSE(Base::liesInFolder(folder, folder + "/out/a"));
        fs::create_directory_symlink(root / "folder", root / "same", failed);
        EXPECT_TRUE(Base::liesInFolder((root / "same").string(), folder + "/a"));
        EXPECT_TRUE(Base::liesInFolder(folder, (root / "same" / "a").string()));
    }
    fs::remove_all(root, failed);
}

/// Once as the system follows links, and once with it unable to follow any: a
/// network or a memory drive of Windows
TEST(InnerNameTest, theFilesOfAFolder)
{
    namespace fs = std::filesystem;
    const fs::path root = fs::path(Base::FileInfo::getTempFileName()).concat("d");
    fs::create_directories(root / "folder" / "sub");
    fs::create_directories(root / "folder2");
    const std::string folder = (root / "folder").string();
    for (const auto& file :
         {root / "folder" / "a", root / "folder" / "sub" / "b", root / "folder2" / "c"}) {
        std::ofstream(file) << "x";
    }
    std::error_code failed;
    fs::create_symlink(root / "folder2" / "c", root / "folder" / "out", failed);
    const bool links = !failed;
    if (links) {
        fs::create_symlink("../folder2/c", root / "folder" / "out2", failed);
        fs::create_symlink("../gone", root / "folder" / "nowhere", failed);
        fs::create_symlink("sub/b", root / "folder" / "in", failed);
        fs::create_symlink(root / "folder" / "a", root / "folder" / "in2", failed);
        fs::create_directory_symlink(root / "folder2", root / "folder" / "outsub", failed);
        fs::create_directory_symlink("sub", root / "folder" / "insub", failed);
        fs::create_directory_symlink(root / "folder", root / "same", failed);
    }
    for (const bool able : {true, false}) {
        SCOPED_TRACE(able);
        int asked = 0;
        const Base::InnerFolder::Follow follow = [&](const std::string& path, std::string& real) {
            ++asked;
            std::error_code none;
            real = able ? fs::weakly_canonical(path, none).string() : std::string();
            return able && !none;
        };
        Base::InnerFolder inner(folder, follow);
        for (const char* name : {"a", "sub/b", "sub/new", "new", "new/sub/a", "./a", "sub"}) {
            EXPECT_TRUE(inner.has(name)) << name;
        }
        EXPECT_FALSE(inner.has("sub/../../folder2/c"));
        EXPECT_EQ(asked, 0) << "nothing is followed that is no link";
        if (!links) {
            continue;
        }
        for (const char* name : {"in", "in2", "insub/b", "insub/new"}) {
            EXPECT_TRUE(inner.has(name)) << name;
        }
        for (const char* name : {"out", "out2", "outsub/c", "outsub/new", "outsub/c"}) {
            EXPECT_FALSE(inner.has(name)) << name;
        }
        EXPECT_FALSE(inner.has("nowhere"));
        // by a link to the folder its files are its own
        Base::InnerFolder same((root / "same").string(), follow);
        EXPECT_TRUE(same.has("a"));
        EXPECT_TRUE(same.has("in"));
        EXPECT_FALSE(same.has("out"));
    }
    fs::remove_all(root, failed);
}
