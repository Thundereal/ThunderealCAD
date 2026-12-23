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
                             "a/..", "C:a", "C:\\a", "a:b", "a\nb"}) {
        EXPECT_FALSE(Base::isInnerName(name)) << name;
    }
}
