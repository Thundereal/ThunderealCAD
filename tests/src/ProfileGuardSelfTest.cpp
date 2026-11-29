// SPDX-License-Identifier: LGPL-2.1-or-later

// The profile check of tests/src/TempGuard.cpp, tested: a test executable that
// writes the profile it watches fails, one that does not passes. The check is
// pointed by FC_TEST_PROFILE_DIR at a folder of the build tree (ctest's
// ENVIRONMENT, tests/CMakeLists.txt) -- never at the account's own profile.

#include "gtest/gtest.h"

#include <chrono>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>

TEST(ProfileGuardSelfTest, writesTheWatchedProfile)
{
    // registered with WILL_FAIL: the guard is to fail this executable
    const char* dir = std::getenv("FC_TEST_PROFILE_DIR");
    ASSERT_TRUE(dir && *dir) << "FC_TEST_PROFILE_DIR is not set: not run as registered";
    std::filesystem::create_directories(dir);
    std::ofstream out(std::filesystem::path(dir) / "user.cfg", std::ios::trunc);
    out << "written by the self-test at "
        << std::chrono::steady_clock::now().time_since_epoch().count() << "\n";
}

TEST(ProfileGuardSelfTest, leavesTheWatchedProfileAlone)
{
    const char* dir = std::getenv("FC_TEST_PROFILE_DIR");
    ASSERT_TRUE(dir && *dir) << "FC_TEST_PROFILE_DIR is not set: not run as registered";
    // and the home is one of the process's own, unless one was given
    const char* home = std::getenv("FREECAD_USER_HOME");
    EXPECT_TRUE(home && *home);
}
