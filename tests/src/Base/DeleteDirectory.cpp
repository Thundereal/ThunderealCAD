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

#include <chrono>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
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
        GTEST_SKIP() << "no symlinks made here (" << ec.message()
                     << "); on Windows the junction cases cover the directory-link path";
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
        GTEST_SKIP() << "no symlinks made here (" << ec.message()
                     << "); on Windows the junction cases cover the directory-link path";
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

#ifdef _WIN32
// On Windows a directory link a user makes without privilege is a junction,
// and a file may be held open by another process -- an editor without
// delete sharing, an indexer or a virus scanner with it. Each is what a
// pool's copy can meet as it is cleared

namespace
{

/// A junction at `link` to `target` (mklink /J needs no privilege)
bool junction(const fs::path& link, const fs::path& target)
{
    std::wstring cmd =
        L"cmd.exe /c mklink /J \"" + link.wstring() + L"\" \"" + target.wstring() + L"\" >nul";
    STARTUPINFOW si {};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi {};
    if (!::CreateProcessW(nullptr,
                          cmd.data(),
                          nullptr,
                          nullptr,
                          FALSE,
                          CREATE_NO_WINDOW,
                          nullptr,
                          nullptr,
                          &si,
                          &pi)) {
        return false;
    }
    ::WaitForSingleObject(pi.hProcess, 30000);
    ::CloseHandle(pi.hThread);
    ::CloseHandle(pi.hProcess);
    const DWORD attr = ::GetFileAttributesW(link.wstring().c_str());
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_REPARSE_POINT) != 0;
}

/// Whether `path` is open somewhere without delete sharing
bool heldWithoutDeleteSharing(const fs::path& path)
{
    HANDLE h = ::CreateFileW(path.wstring().c_str(),
                             DELETE,
                             FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                             nullptr,
                             OPEN_EXISTING,
                             FILE_ATTRIBUTE_NORMAL,
                             nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        return ::GetLastError() == ERROR_SHARING_VIOLATION;
    }
    ::CloseHandle(h);
    return false;
}

/// Another process holding `path` open, sharing read and write but not
/// delete, as an editor does; started without a window. Its handle, or null
HANDLE holdInAnotherProcess(const fs::path& path)
{
    std::wstring cmd = L"powershell.exe -NoProfile -NonInteractive -Command \"$f=[IO.File]::Open('"
        + path.wstring() + L"','Open','Read','ReadWrite'); Start-Sleep -Seconds 60\"";
    STARTUPINFOW si {};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi {};
    if (!::CreateProcessW(nullptr,
                          cmd.data(),
                          nullptr,
                          nullptr,
                          FALSE,
                          CREATE_NO_WINDOW,
                          nullptr,
                          nullptr,
                          &si,
                          &pi)) {
        return nullptr;
    }
    ::CloseHandle(pi.hThread);
    const auto end = std::chrono::steady_clock::now() + std::chrono::seconds(30);
    while (std::chrono::steady_clock::now() < end) {
        if (heldWithoutDeleteSharing(path)) {
            return pi.hProcess;
        }
        std::this_thread::sleep_for(std::chrono::milliseconds(100));
    }
    ::TerminateProcess(pi.hProcess, 1);
    ::CloseHandle(pi.hProcess);
    return nullptr;
}

}  // namespace

TEST(DeleteDirectory, aJunctionInsideIsRemovedAsTheLink)
{
    tests::TempDirectory temp {"deletedirjunction"};
    const fs::path root = temp.path() / "tree";
    const fs::path outside = temp.path() / "outside";
    fs::create_directories(root / "a");
    fs::create_directories(outside / "kept");
    write(outside / "kept" / "file");
    write(root / "a" / "file");
    write(root / "a" / "readonly");
    fs::permissions(root / "a" / "readonly", fs::perms::owner_read, fs::perm_options::replace);
    ASSERT_TRUE(junction(root / "a" / "junction", outside / "kept"));
    bool removed = false;
    EXPECT_NO_THROW(removed = Base::FileInfo(root.string()).deleteDirectoryRecursive());
    EXPECT_TRUE(removed);
    EXPECT_FALSE(fs::exists(fs::symlink_status(root)));
    // What the junction pointed at is not the tree's, and stays
    EXPECT_TRUE(fs::exists(outside / "kept" / "file"));
}

TEST(DeleteDirectory, aJunctionNamedIsRemovedAsTheLink)
{
    tests::TempDirectory temp {"deletedirjunctionnamed"};
    const fs::path target = temp.path() / "target";
    const fs::path link = temp.path() / "link";
    fs::create_directories(target / "inner");
    write(target / "inner" / "file");
    ASSERT_TRUE(junction(link, target));
    bool removed = false;
    EXPECT_NO_THROW(removed = Base::FileInfo(link.string()).deleteDirectoryRecursive());
    EXPECT_TRUE(removed);
    EXPECT_FALSE(fs::exists(fs::symlink_status(link)));
    EXPECT_TRUE(fs::exists(target / "inner" / "file"));
}

TEST(DeleteDirectory, aFileHeldOpenByAnotherProcessStaysAndTheRestGoes)
{
    tests::TempDirectory temp {"deletedirheld"};
    const fs::path root = temp.path() / "tree";
    fs::create_directories(root / "a" / "b");
    write(root / "a" / "held");
    write(root / "a" / "b" / "other");
    write(root / "first");
    HANDLE holder = holdInAnotherProcess(root / "a" / "held");
    ASSERT_NE(holder, nullptr) << "no process came to hold the file";
    bool removed = true;
    EXPECT_NO_THROW(removed = Base::FileInfo(root.string()).deleteDirectoryRecursive());
    EXPECT_FALSE(removed);
    EXPECT_TRUE(fs::exists(root / "a" / "held"));
    EXPECT_FALSE(fs::exists(root / "a" / "b"));
    EXPECT_FALSE(fs::exists(root / "first"));
    ::TerminateProcess(holder, 1);
    ::WaitForSingleObject(holder, 10000);
    ::CloseHandle(holder);
    // Let go of: the next call removes what stayed
    EXPECT_TRUE(Base::FileInfo(root.string()).deleteDirectoryRecursive());
    EXPECT_FALSE(fs::exists(root));
}

TEST(DeleteDirectory, aFileHeldWithDeleteSharingNeitherThrowsNorMisreports)
{
    // Held as an indexer or a virus scanner holds a file: with delete
    // sharing. The result says whether the directory went
    tests::TempDirectory temp {"deletedirshared"};
    const fs::path root = temp.path() / "tree";
    fs::create_directories(root);
    write(root / "held");
    HANDLE h = ::CreateFileW((root / "held").wstring().c_str(),
                             GENERIC_READ,
                             FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                             nullptr,
                             OPEN_EXISTING,
                             FILE_ATTRIBUTE_NORMAL,
                             nullptr);
    ASSERT_NE(h, INVALID_HANDLE_VALUE);
    bool removed = false;
    EXPECT_NO_THROW(removed = Base::FileInfo(root.string()).deleteDirectoryRecursive());
    const bool left = fs::exists(root);
    ::CloseHandle(h);
    EXPECT_EQ(removed, !left) << "returned " << removed << ", the directory "
                              << (left ? "left" : "gone");
    if (left) {
        // Once let go of, nothing stays
        EXPECT_TRUE(Base::FileInfo(root.string()).deleteDirectoryRecursive());
    }
    EXPECT_FALSE(fs::exists(root));
}
#endif
