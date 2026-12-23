// SPDX-License-Identifier: LGPL-2.1-or-later

// What FileInfo says of a file over 2 GB, whose size takes more than 32 bits
// (register 981)

#include <gtest/gtest.h>

#include <algorithm>
#include <chrono>
#include <cstdint>
#include <ctime>
#include <filesystem>
#include <string>
#include <vector>

#include <Base/FileInfo.h>
#include <Base/TimeInfo.h>

#include "HoleFile.h"

class LargeFileTest: public ::testing::TestWithParam<std::uint64_t>
{
protected:
    void SetUp() override
    {
        _dir = Base::FileInfo::getTempFileName("LargeFile");
        ASSERT_TRUE(Base::FileInfo(_dir).createDirectory());
        _path = _dir + "/large.bin";
        if (!tests::makeHoleFile(std::filesystem::u8path(_path), GetParam())) {
            GTEST_SKIP() << "no file of " << GetParam() << " bytes without its room here";
        }
    }

    void TearDown() override
    {
        Base::FileInfo(_dir).deleteDirectoryRecursive();
    }

    /// A date of the last hour, not none
    static void isOfNow(const Base::TimeInfo& date)
    {
        const auto now = static_cast<std::int64_t>(std::time(nullptr));
        EXPECT_FALSE(date.isNull());
        EXPECT_GT(date.getSeconds(), now - 3600);
        EXPECT_LT(date.getSeconds(), now + 3600);
    }

    std::string _dir;
    std::string _path;
};

TEST_P(LargeFileTest, hasItsSizeAndItsDates)
{
    const Base::FileInfo file(_path);
    EXPECT_TRUE(file.exists());
    EXPECT_TRUE(file.isFile());
    EXPECT_FALSE(file.isDir());
    EXPECT_EQ(file.size(), GetParam());
    isOfNow(file.lastModified());
    isOfNow(file.lastRead());
}

TEST_P(LargeFileTest, isListedInItsFolder)
{
    std::vector<Base::FileInfo> entries;
    EXPECT_TRUE(Base::FileInfo(_dir).listDirectory(entries));
    ASSERT_EQ(entries.size(), 1U);
    EXPECT_EQ(entries.front().fileName(), "large.bin");
}

// under 2 GB, over it, over 4 GB
INSTANTIATE_TEST_SUITE_P(Sizes, LargeFileTest,
                         ::testing::Values((std::uint64_t(1) << 31) - 1, std::uint64_t(3) << 30,
                                           std::uint64_t(5) << 30));
