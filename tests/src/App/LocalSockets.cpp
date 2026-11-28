// SPDX-License-Identifier: LGPL-2.1-or-later

// App::LocalSockets (docs/WorkerProcess.md sec 89): the folder the worker
// pool, its standing worker and the service helpers make their sockets in,
// the names they give them, and the sweep of what processes that are gone
// left. The sweep removes only sockets named as fileName() names them, only of
// pids that are not alive and not this process's. On Windows the servers are
// named pipes, which leave nothing on disk and need no folder; this file
// tests nothing there.

#include "gtest/gtest.h"

#ifndef _WIN32

#include <App/LocalSockets.h>

#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <string>

#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/wait.h>
#include <unistd.h>

namespace
{

namespace fs = std::filesystem;
using App::LocalSockets;
using Kind = App::LocalSockets::Kind;

/// A Unix socket file at `path`, bound and closed: what a server that never
/// closed leaves behind
bool plantSocket(const fs::path& path)
{
    int fd = ::socket(AF_UNIX, SOCK_STREAM, 0);
    if (fd < 0) {
        return false;
    }
    sockaddr_un addr {};
    addr.sun_family = AF_UNIX;
    const std::string p = path.string();
    if (p.size() >= sizeof(addr.sun_path)) {
        ::close(fd);
        return false;
    }
    std::strncpy(addr.sun_path, p.c_str(), sizeof(addr.sun_path) - 1);
    const bool bound = ::bind(fd, reinterpret_cast<sockaddr*>(&addr), sizeof(addr)) == 0;
    ::close(fd);
    return bound;
}

/// A pid no process has: a child's, after it has ended and been reaped
long deadPid()
{
    pid_t child = ::fork();
    if (child == 0) {
        ::_exit(0);
    }
    int status = 0;
    ::waitpid(child, &status, 0);
    return static_cast<long>(child);
}

/// The name a socket of `kind` of `pid` has, from the one place that makes it
std::string socketName(long pid, Kind kind = Kind::Service)
{
    return LocalSockets::fileName(kind, pid, 0, "0123abcd");
}

class LocalSocketsTest: public ::testing::Test
{
protected:
    void SetUp() override
    {
        // Short: a socket's path is held to about 100 bytes (sun_path), and
        // a per-user temporary folder on macOS is half of that already
        char tmpl[] = "/tmp/fcss-XXXXXX";
        ASSERT_NE(::mkdtemp(tmpl), nullptr);
        dir = tmpl;
    }
    void TearDown() override
    {
        std::error_code ec;
        fs::permissions(dir, fs::perms::owner_all, fs::perm_options::add, ec);
        fs::remove_all(dir, ec);
    }
    fs::path dir;
};

}  // namespace

TEST_F(LocalSocketsTest, aGoneProcessSocketIsRemovedALiveOneIsKept)
{
    const fs::path dead = dir / socketName(deadPid());
    const fs::path parent = dir / socketName(static_cast<long>(::getppid()));
    const fs::path own = dir / socketName(static_cast<long>(::getpid()));
    ASSERT_TRUE(plantSocket(dead));
    ASSERT_TRUE(plantSocket(parent));
    ASSERT_TRUE(plantSocket(own));

    EXPECT_EQ(LocalSockets::removeStale(dir.string()), 1);
    EXPECT_FALSE(fs::exists(dead));
    EXPECT_TRUE(fs::exists(parent));
    EXPECT_TRUE(fs::exists(own));
}

TEST_F(LocalSocketsTest, aGonePoolsAndStandbysSocketsAreRemovedToo)
{
    // Nothing removed these before sec 89: each is removed by its own name
    // before a listen, and a crashed pool's pid and token never come again
    const long gone = deadPid();
    const fs::path pool = dir / LocalSockets::fileName(Kind::Pool, gone, 3, "89abcdef");
    const fs::path standby = dir / LocalSockets::fileName(Kind::Standby, gone, 0, "89abcdef");
    const fs::path live =
        dir / LocalSockets::fileName(Kind::Pool, static_cast<long>(::getppid()), 1, "89abcdef");
    ASSERT_TRUE(plantSocket(pool));
    ASSERT_TRUE(plantSocket(standby));
    ASSERT_TRUE(plantSocket(live));

    EXPECT_EQ(LocalSockets::removeStale(dir.string()), 2);
    EXPECT_FALSE(fs::exists(pool));
    EXPECT_FALSE(fs::exists(standby));
    EXPECT_TRUE(fs::exists(live));
}

TEST_F(LocalSocketsTest, onlyOurSocketsAreTouched)
{
    const long gone = deadPid();
    // the name, but a plain file: not a socket a server left
    const fs::path file = dir / socketName(gone);
    std::ofstream(file) << "kept";
    // a socket of a dead pid, but not one of our names
    const fs::path other = dir / ("other-service-" + std::to_string(gone) + "-0-0123abcd");
    ASSERT_TRUE(plantSocket(other));
    const fs::path nearly = dir / ("thundereal-service-" + std::to_string(gone) + "-0-NOTHEX12");
    ASSERT_TRUE(plantSocket(nearly));
    const fs::path both = dir / ("thundereal-service-" + std::to_string(gone) + "-standby-0123abcd");
    ASSERT_TRUE(plantSocket(both));
    // a link named as one, to a socket of a dead pid: the link is kept
    const fs::path target = dir / "target";
    ASSERT_TRUE(plantSocket(target));
    const fs::path link = dir / socketName(gone, Kind::Pool);
    fs::create_symlink(target, link);

    EXPECT_EQ(LocalSockets::removeStale(dir.string()), 0);
    EXPECT_TRUE(fs::exists(file));
    EXPECT_TRUE(fs::exists(other));
    EXPECT_TRUE(fs::exists(nearly));
    EXPECT_TRUE(fs::exists(both));
    EXPECT_TRUE(fs::is_symlink(link));
}

TEST_F(LocalSocketsTest, noMoreThanTheLimitIsLookedAt)
{
    for (int i = 0; i < 5; ++i) {
        ASSERT_TRUE(plantSocket(dir / socketName(deadPid())));
    }
    EXPECT_EQ(LocalSockets::removeStale(dir.string(), 2), 2);
    EXPECT_EQ(LocalSockets::removeStale(dir.string()), 3);
}

TEST_F(LocalSocketsTest, theNamesAreReadBackAsMade)
{
    Kind kind = Kind::Pool;
    long pid = 0;
    EXPECT_TRUE(LocalSockets::parse(LocalSockets::fileName(Kind::Service, 4194304, 12, "abcdef0123"),
                                    &kind,
                                    &pid));
    EXPECT_EQ(kind, Kind::Service);
    EXPECT_EQ(pid, 4194304);
    EXPECT_TRUE(
        LocalSockets::parse(LocalSockets::fileName(Kind::Standby, 77, 0, "abcdef01"), &kind, &pid));
    EXPECT_EQ(kind, Kind::Standby);
    EXPECT_EQ(pid, 77);
    EXPECT_TRUE(
        LocalSockets::parse(LocalSockets::fileName(Kind::Pool, 78, 5, "abcdef01"), &kind, &pid));
    EXPECT_EQ(kind, Kind::Pool);
    EXPECT_EQ(pid, 78);
    // the token is cut to its first 8
    EXPECT_EQ(LocalSockets::fileName(Kind::Pool, 1, 2, "0123456789"), "thundereal-1-2-01234567");
    EXPECT_FALSE(LocalSockets::parse("Thundereal"));
    EXPECT_FALSE(LocalSockets::parse("thundereal-1-2-0123456"));
}

TEST_F(LocalSocketsTest, aFolderIsTakenOnlyWhenItIsThisUsersAlone)
{
    std::string why;
    const fs::path mine = dir / "mine";
    EXPECT_TRUE(LocalSockets::usableDirectory(mine.string(), true, why)) << why;
    struct stat st {};
    ASSERT_EQ(::lstat(mine.c_str(), &st), 0);
    EXPECT_EQ(st.st_mode & 0777, 0700u);
    // made already: taken as it is
    EXPECT_TRUE(LocalSockets::usableDirectory(mine.string(), true, why)) << why;

    // open to the group and others
    const fs::path open = dir / "open";
    ASSERT_EQ(::mkdir(open.c_str(), 0700), 0);
    ASSERT_EQ(::chmod(open.c_str(), 0755), 0);
    EXPECT_FALSE(LocalSockets::usableDirectory(open.string(), true, why));
    EXPECT_NE(why.find("open to others"), std::string::npos) << why;

    // a link to a folder that would do: refused for being a link, not followed
    const fs::path link = dir / "link";
    fs::create_directory_symlink(mine, link);
    EXPECT_FALSE(LocalSockets::usableDirectory(link.string(), true, why));
    EXPECT_NE(why.find("symbolic link"), std::string::npos) << why;

    // a file where the folder would be
    const fs::path file = dir / "file";
    std::ofstream(file) << "x";
    EXPECT_FALSE(LocalSockets::usableDirectory(file.string(), true, why));

    // another user's: / belongs to root. Run as root, it is refused as open
    // to others (0755) instead -- refused either way
    EXPECT_FALSE(LocalSockets::usableDirectory("/", false, why));
    if (::geteuid() != 0) {
        EXPECT_NE(why.find("belongs to uid 0"), std::string::npos) << why;
    }
}

TEST_F(LocalSocketsTest, theRuntimeFolderIsPreferredAndTheFallbackTakesOver)
{
    std::string why;
    const fs::path runtime = dir / "run";
    ASSERT_EQ(::mkdir(runtime.c_str(), 0700), 0);
    const fs::path fallback = dir / "fallback";

    // a folder of our own made in the runtime folder
    EXPECT_EQ(LocalSockets::choose(runtime.string(), fallback.string(), &why),
              (runtime / "thundereal").string())
        << why;
    EXPECT_FALSE(fs::exists(fallback));

    // the runtime folder's one not ours to take: the fallback
    const fs::path runtime2 = dir / "run2";
    ASSERT_EQ(::mkdir(runtime2.c_str(), 0700), 0);
    ASSERT_EQ(::mkdir((runtime2 / "thundereal").c_str(), 0755), 0);
    ASSERT_EQ(::chmod((runtime2 / "thundereal").c_str(), 0755), 0);
    EXPECT_EQ(LocalSockets::choose(runtime2.string(), fallback.string(), &why),
              fallback.string());

    // too long for a socket in it, as a deep TMPDIR is: the fallback
    const std::string deep = dir.string() + "/" + std::string(120, 'd');
    EXPECT_EQ(LocalSockets::choose(deep, fallback.string(), &why), fallback.string());

    // no runtime folder at all: the fallback
    EXPECT_EQ(LocalSockets::choose("", fallback.string(), &why), fallback.string());

    // neither: none, and why says both
    const fs::path link = dir / "fallback-link";
    fs::create_directory_symlink(fallback, link);
    EXPECT_EQ(LocalSockets::choose(deep, link.string(), &why), "");
    EXPECT_NE(why.find("too long"), std::string::npos) << why;
    EXPECT_NE(why.find("symbolic link"), std::string::npos) << why;
}

TEST_F(LocalSocketsTest, aServerNameIsAnAbsolutePathThatFits)
{
    std::string name;
    std::string why;
    ASSERT_TRUE(LocalSockets::serverName(Kind::Service, 4194304, 12, "abcdef01", name, why)) << why;
    EXPECT_EQ(name.front(), '/');
    EXPECT_EQ(fs::path(name).filename().string(),
              LocalSockets::fileName(Kind::Service, 4194304, 12, "abcdef01"));
    EXPECT_LE(name.size(), LocalSockets::pathLimit());
    // the folder is never the temporary folder, whatever TMPDIR says
    EXPECT_EQ(fs::path(name).parent_path().string(), LocalSockets::directory());
    // the longest name fits in it with room to spare
    EXPECT_LE(LocalSockets::directory().size() + 1 + LocalSockets::longestName(),
              LocalSockets::pathLimit());
}

#endif
