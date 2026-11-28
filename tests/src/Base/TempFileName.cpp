// SPDX-License-Identifier: LGPL-2.1-or-later

// Base::FileInfo::getTempFileName() gives a name it could make, or fails with a
// reason: never a name it did not get. A folder it cannot make a file in is
// the failure every platform can show. On Windows the names are made here
// (the prefix, the pid, a 64-bit random number) since 2026-11-29, not by
// GetTempFileNameW, whose names ran out per prefix and folder.

#include "gtest/gtest.h"

#include "Base/Exception.h"
#include "Base/FileInfo.h"
#include <src/TempDirectory.h>

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <set>
#include <string>

TEST(TempFileName, aFreshNameInTheFolder)
{
    tests::TempDirectory dir {"tempfilename"};
    const std::string first = Base::FileInfo::getTempFileName(nullptr, dir.string().c_str());
    const std::string second = Base::FileInfo::getTempFileName(nullptr, dir.string().c_str());
    const auto folder = std::filesystem::weakly_canonical(dir.path());
    EXPECT_EQ(std::filesystem::weakly_canonical(std::filesystem::path(first).parent_path()),
              folder);
    // a name, not a file: what made it to hold the name has gone again
    EXPECT_FALSE(std::filesystem::exists(first));
    EXPECT_NE(first, second);
}

TEST(TempFileName, aFolderItCannotWriteToIsAFailure)
{
    tests::TempDirectory dir {"tempfilename"};
    const std::string missing = (dir.path() / "not-there" / "nor-this").string();
    // before: on Windows an uninitialised buffer, elsewhere the template
    // ".../fileXXXXXX" itself, given as the name
    EXPECT_THROW(Base::FileInfo::getTempFileName(nullptr, missing.c_str()), Base::FileException);
    EXPECT_FALSE(std::filesystem::exists(missing));
}

// A folder already holding tens of thousands of the old names -- g1pro's
// %TEMP% had 46,615 FCT<hex>.tmp, leaked Start page thumbnails, and
// GetTempFileNameW then failed about two calls in ten (2026-11-29) -- still
// gives a fresh name every time, at the first try: the names are made here,
// the prefix, the pid and a 64-bit random number, not a count of the
// prefix's. Counted in tries, not in seconds.
TEST(TempFileName, aFreshNameEveryTimeBesideTensOfThousandsOfOldOnes)
{
    tests::TempDirectory dir {"tempfilename"};
    constexpr int old = 30000;
    for (int i = 1; i <= old; ++i) {
        char name[16];
        std::snprintf(name, sizeof(name), "FCT%X.tmp", i);
        std::ofstream(dir.path() / name).put('x');
    }
    std::set<std::string> given;
    int tries = 0;
    for (int i = 0; i < 200; ++i) {
        const std::string name = Base::FileInfo::getTempFileName(nullptr, dir.string().c_str());
        tries += Base::FileInfo::getTempFileNameTries();
        EXPECT_TRUE(given.insert(name).second) << name;
        EXPECT_FALSE(std::filesystem::exists(name)) << name;
        EXPECT_EQ(std::filesystem::path(name).filename().string().rfind("FCT", 0) == 0
                      && std::filesystem::path(name).filename().string().size() <= 11,
                  false)
            << "an old-style name: " << name;
    }
    // said, so that a run shows the number it is judged by (g1pro)
    std::cout << "TempFileName: 200 names beside " << old << " old ones took " << tries
              << " tries\n";
    EXPECT_EQ(tries, 200);
}

// The prefix a caller gives is kept whole: GetTempFileNameW cut it to three
// letters ("texture" -> "tex1A2B.tmp")
TEST(TempFileName, thePrefixIsKeptWhole)
{
    tests::TempDirectory dir {"tempfilename"};
    const std::string name = Base::FileInfo::getTempFileName("texture", dir.string().c_str());
    EXPECT_EQ(std::filesystem::path(name).filename().string().rfind("texture", 0), 0U) << name;
}
