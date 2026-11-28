/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#include "PreCompiled.h"

#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <regex>
#include <string>

#include <QDir>
#include <QStandardPaths>
#include <QtGlobal>

#ifndef _WIN32
#include <csignal>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/un.h>
#include <unistd.h>
#endif

#include <Base/Console.h>

#include "LocalSockets.h"

FC_LOG_LEVEL_INIT("Workers", true, true)

using namespace App;

namespace
{

std::string octal(unsigned mode)
{
    char text[8];
    std::snprintf(text, sizeof(text), "0%03o", mode & 0777u);
    return text;
}

struct Chosen
{
    std::string dir;
    std::string why;
};

}  // namespace

std::size_t LocalSockets::pathLimit()
{
#ifdef _WIN32
    return 0;
#else
    return sizeof(sockaddr_un::sun_path) - 1;
#endif
}

std::size_t LocalSockets::longestName()
{
    // a pid of ten digits (what parse() takes), the most a service numbers
    // its helpers in any likely run
    static const std::size_t most = fileName(Kind::Service, 9999999999L, 99999, "ffffffff").size();
    return most;
}

std::string LocalSockets::fileName(Kind kind, long pid, int number, const std::string& token)
{
    const std::string t = token.substr(0, 8);
    const std::string p = std::to_string(pid);
    switch (kind) {
        case Kind::Standby:
            return "thundereal-" + p + "-standby-" + t;
        case Kind::Service:
            return "thundereal-service-" + p + "-" + std::to_string(number) + "-" + t;
        case Kind::Pool:
        default:
            return "thundereal-" + p + "-" + std::to_string(number) + "-" + t;
    }
}

bool LocalSockets::parse(const std::string& file, Kind* kind, long* pid)
{
    // As fileName() names them: a pid first, so that one gone can be told
    static const std::regex name(R"(^thundereal-(service-)?([0-9]{1,10})-([0-9]+|standby)-[0-9a-f]{8}$)");
    std::smatch m;
    if (!std::regex_match(file, m, name)) {
        return false;
    }
    const bool service = m[1].matched;
    const bool standby = m[3].str() == "standby";
    if (service && standby) {
        return false;
    }
    if (kind) {
        *kind = service ? Kind::Service : (standby ? Kind::Standby : Kind::Pool);
    }
    if (pid) {
        *pid = std::stol(m[2].str());
    }
    return true;
}

bool LocalSockets::usableDirectory(const std::string& path, bool create, std::string& why)
{
#ifdef _WIN32
    (void)path;
    (void)create;
    (void)why;
    return true;
#else
    if (create && ::mkdir(path.c_str(), 0700) != 0 && errno != EEXIST) {
        why = path + " cannot be made: " + std::strerror(errno);
        return false;
    }
    // lstat, not stat: a link is refused for what it is, never followed
    struct stat st {};
    if (::lstat(path.c_str(), &st) != 0) {
        why = path + ": " + std::strerror(errno);
        return false;
    }
    if (S_ISLNK(st.st_mode)) {
        why = path + " is a symbolic link";
        return false;
    }
    if (!S_ISDIR(st.st_mode)) {
        why = path + " is not a folder";
        return false;
    }
    if (st.st_uid != ::geteuid()) {
        why = path + " belongs to uid " + std::to_string(st.st_uid) + ", not this user's ("
            + std::to_string(::geteuid()) + ")";
        return false;
    }
    if ((st.st_mode & 077) != 0) {
        why = path + " is open to others (mode " + octal(st.st_mode) + ")";
        return false;
    }
    return true;
#endif
}

std::string LocalSockets::choose(const std::string& runtime,
                                 const std::string& fallback,
                                 std::string* why)
{
    // the folder, its separator and the longest name within the limit
    const std::size_t need = 1 + longestName();
    auto tooLong = [&](const std::string& dir) {
        return dir + " is too long for a socket in it (" + std::to_string(dir.size()) + " + "
            + std::to_string(need) + " bytes, more than the " + std::to_string(pathLimit())
            + " a socket's path holds)";
    };
    std::string reasons;
    if (!runtime.empty()) {
        const std::string dir = runtime + "/thundereal";
        std::string w;
        if (dir.size() + need > pathLimit()) {
            reasons = tooLong(dir);
        }
        else if (usableDirectory(dir, true, w)) {
            return dir;
        }
        else {
            reasons = w;
        }
    }
    std::string w;
    if (fallback.size() + need > pathLimit()) {
        w = tooLong(fallback);
    }
    else if (usableDirectory(fallback, true, w)) {
        return fallback;
    }
    if (why) {
        *why = reasons.empty() ? w : reasons + "; " + w;
    }
    return {};
}

std::string LocalSockets::directory(std::string* why)
{
    static const Chosen chosen = [] {
        Chosen c;
#ifndef _WIN32
        std::string runtime;
#if !defined(__APPLE__)
        // Unset, Qt makes /tmp/runtime-<user> and warns of it; the fallback
        // below is the same thing, said by nobody
        if (!qEnvironmentVariableIsEmpty("XDG_RUNTIME_DIR")) {
            runtime = QStandardPaths::writableLocation(QStandardPaths::RuntimeLocation)
                          .toStdString();
        }
#endif
        const std::string fallback = "/tmp/thundereal-" + std::to_string(::geteuid());
        c.dir = choose(runtime, fallback, &c.why);
        int n = c.dir.empty() ? 0 : removeStale(c.dir);
        // Where they were made before sec 89, for a release: what a build
        // from before left there
        n += removeStale(QDir::tempPath().toStdString());
        if (n) {
            FC_LOG("removed " << n << " socket(s) left by processes that are gone");
        }
        if (c.dir.empty()) {
            FC_LOG("no folder for the sockets: " << c.why);
        }
#endif
        return c;
    }();
    if (why) {
        *why = chosen.why;
    }
    return chosen.dir;
}

bool LocalSockets::serverName(Kind kind,
                              long pid,
                              int number,
                              const std::string& token,
                              std::string& name,
                              std::string& why)
{
#ifdef _WIN32
    (void)why;
    name = fileName(kind, pid, number, token);
    return true;
#else
    std::string w;
    const std::string dir = directory(&w);
    if (dir.empty()) {
        why = "no folder for its socket: " + w;
        return false;
    }
    name = dir + "/" + fileName(kind, pid, number, token);
    if (name.size() > pathLimit()) {
        why = "the socket's path " + name + " is " + std::to_string(name.size())
            + " bytes, more than the " + std::to_string(pathLimit()) + " a socket's path holds";
        return false;
    }
    return true;
#endif
}

std::string LocalSockets::cannotListen(const std::string& name, const std::string& error)
{
#ifdef _WIN32
    return "cannot listen at " + name + ": " + error;
#else
    return "cannot listen at " + name + " (" + std::to_string(name.size()) + " of "
        + std::to_string(pathLimit()) + " bytes): " + error;
#endif
}

int LocalSockets::removeStale(const std::string& folder, int limit)
{
#ifdef _WIN32
    (void)folder;
    (void)limit;
    return 0;
#else
    namespace fs = std::filesystem;
    const long own = static_cast<long>(::getpid());
    int looked = 0;
    int removed = 0;
    std::error_code ec;
    fs::directory_iterator it(fs::u8path(folder), ec);
    for (; !ec && it != fs::directory_iterator(); it.increment(ec)) {
        const std::string file = it->path().filename().string();
        long pid = 0;
        if (!parse(file, nullptr, &pid)) {
            continue;
        }
        if (++looked > limit) {
            break;
        }
        if (pid <= 0 || pid == own) {
            continue;
        }
        // Alive, or not ours to ask (EPERM: another user's, alive): kept
        if (::kill(static_cast<pid_t>(pid), 0) == 0 || errno != ESRCH) {
            continue;
        }
        std::error_code what;
        if (!it->is_socket(what) || it->is_symlink(what)) {
            continue;
        }
        if (fs::remove(it->path(), what)) {
            ++removed;
        }
    }
    return removed;
#endif
}

void LocalSockets::sayCannotListen(Kind kind, const std::string& why)
{
    static std::atomic<bool> said[3] {};
    const int k = static_cast<int>(kind);
    if (said[k].exchange(true)) {
        FC_LOG(why);
        return;
    }
    switch (kind) {
        case Kind::Pool:
            FC_WARN("no worker processes, their work is done in this process: " << why);
            break;
        case Kind::Standby:
            FC_WARN("no standing worker: " << why);
            break;
        case Kind::Service:
            FC_WARN("no service helpers: " << why);
            break;
    }
}
