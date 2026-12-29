// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <filesystem>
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
    EXPECT_FALSE(Base::liesInFolder(folder + "/gone", folder + "/gone/a"));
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
