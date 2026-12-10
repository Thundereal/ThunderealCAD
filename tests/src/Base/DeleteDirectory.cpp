// SPDX-License-Identifier: LGPL-2.1-or-later

// Base::FileInfo::deleteDirectoryRecursive() over every kind of entry a
// directory holds on each system, and over a tree another clears at the same
// time: each entry is removed as itself, a link is never followed, an entry
// gone meanwhile is gone, and nothing throws. It threw on a socket, a FIFO,
// and an entry removed between its listing and its look -- the last a
// worker clearing its own folder in the pool's copy as the pool cleared the
// copy, out of a socket's read, which ended the program
// (docs/WorkerProcess.md sec 108).

#include "gtest/gtest.h"

#include "Base/FileInfo.h"
#include <src/TempDirectory.h>

#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#ifndef _WIN32
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>
#endif

namespace fs = std::filesystem;

namespace
{

void write(const fs::path& path)
{
    std::ofstream(path) << "content";
}

#ifndef _WIN32
/// A unix socket bound at `dir`/`name`: bound from inside `dir`, as its full
/// path may be longer than a socket's address holds (macOS: 104 bytes)
bool bindSocket(const fs::path& dir, const char* name)
{
    const int fd = ::socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        return false;
    }
    const fs::path was = fs::current_path();
    fs::current_path(dir);
    sockaddr_un addr {};
    addr.sun_family = AF_UNIX;
    std::snprintf(addr.sun_path, sizeof(addr.sun_path), "%s", name);
    const bool bound = ::bind(fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) == 0;
    fs::current_path(was);
    ::close(fd);  // the socket's file stays, as a worker's would when it dies
    return bound;
}
#endif

}  // namespace

TEST(DeleteDirectory, everyKindOfEntryIsRemovedAndNoLinkFollowed)
{
    tests::TempDirectory temp {"deletedir"};
    const fs::path root = temp.path() / "tree";
    const fs::path outside = temp.path() / "outside";
    fs::create_directories(root / "a" / "b");
    fs::create_directories(outside / "kept");
    write(outside / "kept" / "file");
    write(outside / "file");
    write(root / "file");
    write(root / "a" / "b" / "file");
    write(root / "a" / "readonly");
    fs::permissions(root / "a" / "readonly", fs::perms::owner_read, fs::perm_options::replace);

    std::error_code ec;
    // Links: to a directory and a file outside, and to nothing. Made where
    // the system lets this user make them (Windows: developer mode)
    fs::create_directory_symlink(outside / "kept", root / "a" / "dirlink", ec);
    const bool links = !ec;
    if (links) {
        fs::create_symlink(outside / "file", root / "a" / "b" / "filelink");
        fs::create_symlink(root / "nowhere", root / "a" / "b" / "dangling");
    }
#ifndef _WIN32
    ASSERT_TRUE(bindSocket(root / "a" / "b", "s"));
    ASSERT_EQ(::mkfifo((root / "a" / "fifo").c_str(), 0600), 0);
#endif

    bool removed = false;
    EXPECT_NO_THROW(removed = Base::FileInfo(root.string()).deleteDirectoryRecursive());
    EXPECT_TRUE(removed);
    EXPECT_FALSE(fs::exists(fs::symlink_status(root)));
    // What the links pointed at is not the tree's, and stays
    EXPECT_TRUE(fs::exists(outside / "kept" / "file"));
    EXPECT_TRUE(fs::exists(outside / "file"));
    if (!links) {
        GTEST_SKIP() << "no links made here: " << ec.message();
    }
}

TEST(DeleteDirectory, aLinkNamedIsRemovedAsTheLink)
{
    tests::TempDirectory temp {"deletedirlink"};
    const fs::path target = temp.path() / "target";
    const fs::path link = temp.path() / "link";
    fs::create_directories(target / "inner");
    write(target / "inner" / "file");
    std::error_code ec;
    fs::create_directory_symlink(target, link, ec);
    if (ec) {
        GTEST_SKIP() << "no links made here: " << ec.message();
    }
    bool removed = false;
    EXPECT_NO_THROW(removed = Base::FileInfo(link.string()).deleteDirectoryRecursive());
    EXPECT_TRUE(removed);
    EXPECT_FALSE(fs::exists(fs::symlink_status(link)));
    EXPECT_TRUE(fs::exists(target / "inner" / "file"));
}

TEST(DeleteDirectory, twoClearingOneTreeAtOnceNeitherThrows)
{
    tests::TempDirectory temp {"deletedirrace"};
    const int rounds = 10;
    for (int round = 0; round < rounds; ++round) {
        const fs::path root = temp.path() / ("tree" + std::to_string(round));
        for (int d = 0; d < 20; ++d) {
            const fs::path dir = root / ("d" + std::to_string(d)) / "inner";
            fs::create_directories(dir);
            for (int f = 0; f < 100; ++f) {
                write(dir / ("f" + std::to_string(f)));
            }
        }
        std::vector<std::string> thrown(2);
        auto clear = [&](int who) {
            try {
                // the worker's folder inside, as the pool clears the whole
                if (who == 0) {
                    Base::FileInfo((root / "d0").string()).deleteDirectoryRecursive();
                }
                Base::FileInfo(root.string()).deleteDirectoryRecursive();
            }
            catch (const std::exception& e) {
                thrown[who] = e.what();
            }
            catch (...) {
                thrown[who] = "unknown";
            }
        };
        std::thread one(clear, 0);
        std::thread two(clear, 1);
        one.join();
        two.join();
        EXPECT_EQ(thrown[0], "") << "round " << round;
        EXPECT_EQ(thrown[1], "") << "round " << round;
        EXPECT_FALSE(fs::exists(root)) << "round " << round;
    }
}
