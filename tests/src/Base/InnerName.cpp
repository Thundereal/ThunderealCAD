// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <string>

#include <Base/InnerName.h>

TEST(InnerNameTest, namesOfADocumentsOwnFiles)
{
    for (const char* name : {"Document.xml", "blobs/6ae1.brp", "thumbnails/Thumbnail.png",
                             "a..b", "..a/b", "a/..b/c...", ".hidden", "a//b", "Pad 1.brp"}) {
        EXPECT_TRUE(Base::isInnerName(name)) << name;
    }
}

TEST(InnerNameTest, namesThatLeaveTheFolder)
{
    for (const char* name : {"", "/a", "\\a", "..", "../a", "..\\a", "a/../../b", "a\\..\\b",
                             "a/.."}) {
        EXPECT_FALSE(Base::isInnerName(name)) << name;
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
    for (const char* name : {"C:a", "C:\\a", "photo 12:30.png", "a\nb"}) {
        EXPECT_EQ(Base::isInnerName(name), lawful) << name;
    }
}
