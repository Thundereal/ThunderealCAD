// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <atomic>
#include <clocale>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <string>
#include <thread>

#include <Base/Utf8FileNames.h>

namespace
{

std::string ctype()
{
    const char* now = std::setlocale(LC_CTYPE, nullptr);
    return now ? now : "";
}

// Greek and Chinese: no code page has both
const std::u8string name = u8"\u0391\u03c4\u03c3 \u94a2.txt";

}  // namespace

TEST(Utf8FileNames, aLibraryOpensTheFileOfThatName)
{
    const auto file = std::filesystem::temp_directory_path() / name;
    std::filesystem::remove(file);
    const std::u8string utf8 = file.u8string();
    const std::string narrow(utf8.begin(), utf8.end());
    {
        Base::Utf8FileNames names;
        std::ofstream(narrow.c_str()) << "text";
    }
    EXPECT_TRUE(std::filesystem::exists(file));
    std::filesystem::remove(file);
}

TEST(Utf8FileNames, itIsPutBackAlsoByAnException)
{
    const std::string before = ctype();
    {
        Base::Utf8FileNames names;
#ifdef _WIN32
        EXPECT_NE(ctype(), before);
#endif
    }
    EXPECT_EQ(ctype(), before);
    try {
        Base::Utf8FileNames names;
        throw std::runtime_error("out of the library");
    }
    catch (const std::runtime_error&) {
        EXPECT_EQ(ctype(), before);
    }
#ifdef _WIN32
    const int mode = _configthreadlocale(0);
    {
        Base::Utf8FileNames names;
        EXPECT_EQ(_configthreadlocale(0), _ENABLE_PER_THREAD_LOCALE);
    }
    EXPECT_EQ(_configthreadlocale(0), mode);
#endif
}

TEST(Utf8FileNames, theOtherThreadsKeepTheirs)
{
    const std::string before = ctype();
    std::string running;
    std::string started;
    {
        // one that runs already, and asks while the names are UTF-8 here
        std::atomic<int> step {0};
        std::thread other([&] {
            ctype();
            step = 1;
            step.notify_all();
            step.wait(1);
            running = ctype();
        });
        step.wait(0);
        Base::Utf8FileNames names;
        step = 2;
        step.notify_all();
        other.join();
        std::thread([&] { started = ctype(); }).join();
    }
    EXPECT_EQ(running, before);
    EXPECT_EQ(started, before);
    EXPECT_EQ(ctype(), before);
}
