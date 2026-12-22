// SPDX-License-Identifier: LGPL-2.1-or-later

// Base::FileInfo::copyTo() says success for a whole copy only (register 857).
// On macOS and Linux it said so when the two files had opened: a disk that
// filled up while it copied left a file cut short, reported as good. A
// file-size limit is the full disk here: a write past it fails the same way,
// with an error and part of the file written. The limit is the process's, so
// the copy is made in a child of its own and the test's log is not under it.

#include "gtest/gtest.h"

#include "Base/FileInfo.h"
#include <src/TempDirectory.h>

#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>

#ifndef _WIN32
#include <csignal>
#include <sys/resource.h>
#include <sys/wait.h>
#include <unistd.h>
#endif

namespace fs = std::filesystem;

namespace
{

/// `size` bytes that repeat at no power of two: a block written twice or left
/// out shows.
std::string bytes(std::size_t size)
{
    std::string out(size, '\0');
    for (std::size_t i = 0; i < size; ++i) {
        out[i] = static_cast<char>((i * 31 + i / 251) & 0xFF);
    }
    return out;
}

void write(const fs::path& path, const std::string& content)
{
    std::ofstream(path, std::ios::binary) << content;
}

std::string read(const fs::path& path)
{
    std::ifstream in(path, std::ios::binary);
    return {std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>()};
}

bool copied(const fs::path& from, const fs::path& to)
{
    return Base::FileInfo(from.string()).copyTo(to.string().c_str());
}

#ifndef _WIN32
/// copyTo() in a child process that may write no file past `limit` bytes:
/// what it returned, or -1 where the child did not end by itself.
int copyUnderLimit(const fs::path& from, const fs::path& to, rlim_t limit)
{
    const std::string source = from.string();
    const std::string target = to.string();
    const pid_t child = fork();
    if (child == 0) {
        // without this the signal ends the process before write() can fail
        signal(SIGXFSZ, SIG_IGN);
        struct rlimit size {limit, limit};
        if (setrlimit(RLIMIT_FSIZE, &size) != 0) {
            _exit(9);
        }
        _exit(Base::FileInfo(source).copyTo(target.c_str()) ? 1 : 0);
    }
    int status = 0;
    if (child < 0 || waitpid(child, &status, 0) != child || !WIFEXITED(status)) {
        return -1;
    }
    return WEXITSTATUS(status);
}
#endif

}  // namespace

TEST(CopyTo, aCopyIsTheWholeFile)
{
    tests::TempDirectory dir {"copyto"};
    for (std::size_t size : {std::size_t(0), std::size_t(1), std::size_t(4096),
                             std::size_t(1048576), std::size_t(3500001)}) {
        const std::string content = bytes(size);
        const fs::path to = dir.path() / ("copy-" + std::to_string(size));
        write(dir.path() / "source", content);
        EXPECT_TRUE(copied(dir.path() / "source", to)) << size;
        EXPECT_TRUE(fs::exists(to)) << size;
        EXPECT_TRUE(read(to) == content) << size;
    }
}

TEST(CopyTo, aMissingSourceIsAFailureAndLeavesNoFile)
{
    tests::TempDirectory dir {"copyto"};
    EXPECT_FALSE(copied(dir.path() / "not-there", dir.path() / "copy"));
    // before: an empty one
    EXPECT_FALSE(fs::exists(dir.path() / "copy"));
}

TEST(CopyTo, aMissingSourceLeavesAnEarlierTargetAlone)
{
    tests::TempDirectory dir {"copyto"};
    write(dir.path() / "copy", "earlier");
    EXPECT_FALSE(copied(dir.path() / "not-there", dir.path() / "copy"));
    // before: emptied
    EXPECT_EQ(read(dir.path() / "copy"), "earlier");
}

TEST(CopyTo, aFileCopiedToItselfIsAFailureAndStays)
{
    tests::TempDirectory dir {"copyto"};
    const std::string content = bytes(5000);
    write(dir.path() / "source", content);
    EXPECT_FALSE(copied(dir.path() / "source", dir.path() / "source"));
    // before: emptied
    EXPECT_TRUE(read(dir.path() / "source") == content);
}

TEST(CopyTo, aFolderInTheWayIsAFailureAndStays)
{
    tests::TempDirectory dir {"copyto"};
    write(dir.path() / "source", "content");
    fs::create_directories(dir.path() / "folder" / "inside");
    EXPECT_FALSE(copied(dir.path() / "source", dir.path() / "folder"));
    EXPECT_TRUE(fs::is_directory(dir.path() / "folder" / "inside"));
}

#ifndef _WIN32
TEST(CopyTo, aLongerTargetIsReplacedWhole)
{
    // CopyFileW is asked to refuse a target there already
    tests::TempDirectory dir {"copyto"};
    write(dir.path() / "source", "short");
    write(dir.path() / "copy", bytes(9000));
    EXPECT_TRUE(copied(dir.path() / "source", dir.path() / "copy"));
    EXPECT_EQ(read(dir.path() / "copy"), "short");
}

TEST(CopyTo, aCopyCutShortIsAFailureAndLeavesNoFile)
{
    tests::TempDirectory dir {"copyto"};
    const std::string content = bytes(1000000);
    write(dir.path() / "source", content);
    const fs::path to = dir.path() / "copy";

    // the control: under a limit it fits, the child copies it whole
    ASSERT_EQ(copyUnderLimit(dir.path() / "source", to, 2000000), 1);
    ASSERT_TRUE(read(to) == content);
    fs::remove(to);

    // before: 1, and a file of 65536 bytes
    EXPECT_EQ(copyUnderLimit(dir.path() / "source", to, 65536), 0);
    EXPECT_FALSE(fs::exists(to)) << fs::file_size(to) << " bytes left";
    EXPECT_TRUE(read(dir.path() / "source") == content);
}
#endif
