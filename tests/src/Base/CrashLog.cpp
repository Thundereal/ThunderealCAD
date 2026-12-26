// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <sstream>
#include <string>

#include <Base/CrashLog.h>
#include <Base/FileInfo.h>

namespace fs = std::filesystem;

namespace
{

/// A crash in the program's teardown: destroyed after everything made later
struct CrashesLast
{
    ~CrashesLast()
    {
        Base::CrashLog::Entry entry(Base::CrashLog::Severity::Fatal, "at the very end");
    }
};

[[noreturn]] void crashAtTheVeryEnd(const std::string& dir)
{
    // before the log's own statics, so gone after them
    static CrashesLast last;
    Base::CrashLog::setDirectory(dir);
    std::exit(0);
}

}  // namespace

// The log's folder and file name were gone by then, and the log went to a file
// of a garbage name in the current folder (register 1182)
TEST(CrashLog, anEntryWrittenAtTheVeryEndGoesToItsFile)
{
    // as deep as a user's folder is, so that the path is not kept in the string
    const std::string name = Base::FileInfo::getTempFileName("CrashLogAtTheVeryEnd");
    const std::string dir = name + ".d/";
    // its answer is no sign: libc++ says false for a path that ends in "/"
    fs::create_directories(dir);
    ASSERT_TRUE(fs::is_directory(dir));

    EXPECT_EXIT(crashAtTheVeryEnd(dir), testing::ExitedWithCode(0), "at the very end");

    int logs = 0;
    for (const auto& each : fs::directory_iterator(dir)) {
        ++logs;
        EXPECT_EQ(each.path().filename().string().rfind("crash-", 0), 0U) << each.path();
        std::ostringstream text;
        text << std::ifstream(each.path()).rdbuf();
        EXPECT_NE(text.str().find("at the very end"), std::string::npos) << text.str();
    }
    EXPECT_EQ(logs, 1);
    fs::remove_all(dir);
    fs::remove(name);
}
