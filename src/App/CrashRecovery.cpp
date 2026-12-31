// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
#include <cstdlib>
#include <filesystem>
#include <string>
#include <system_error>
#ifdef _WIN32
#include <Windows.h>
#else
#include <fcntl.h>
#include <unistd.h>
#endif
#endif

#include <QDateTime>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Stream.h>

#include "CrashRecovery.h"
#include "FileBlobManager.h"

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;

namespace
{

thread_local CrashRecovery::Run* current = nullptr;

std::string& notice()
{
    static std::string text;
    return text;
}

/// `path` as the file system calls take it. On Windows one near the 260
/// characters they stop at is given its \\?\ form, which has no such end.
std::filesystem::path native(const std::string& path)
{
    std::filesystem::path out = std::filesystem::u8path(path);
#ifdef _WIN32
    if (out.is_absolute() && out.native().size() >= 240 && out.native().rfind(L"\\\\", 0) != 0) {
        // taken as it is written: no '/', no "..", no two separators in a row
        out = out.lexically_normal().make_preferred();
        out = std::filesystem::path(L"\\\\?\\" + out.native());
    }
#endif
    return out;
}

/// What was written to `path`, on the disk
bool syncFile(const std::string& path)
{
#ifdef _WIN32
    // A flush needs a handle that may write, which a read-only file gives
    // nobody -- the attached files are, and a copy of one is
    const std::wstring name = native(path).native();
    const DWORD attributes = GetFileAttributesW(name.c_str());
    const bool readOnly = attributes != INVALID_FILE_ATTRIBUTES
        && (attributes & FILE_ATTRIBUTE_READONLY) != 0;
    if (readOnly) {
        SetFileAttributesW(name.c_str(), attributes & ~DWORD(FILE_ATTRIBUTE_READONLY));
    }
    HANDLE file = CreateFileW(name.c_str(), GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE,
                              nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    bool done = false;
    if (file != INVALID_HANDLE_VALUE) {
        done = FlushFileBuffers(file) != 0;
        CloseHandle(file);
    }
    if (readOnly) {
        SetFileAttributesW(name.c_str(), attributes);
    }
    return done;
#else
    const int file = ::open(path.c_str(), O_RDONLY | O_CLOEXEC);
    if (file < 0) {
        return false;
    }
    const bool done = ::fsync(file) == 0;
    ::close(file);
    return done;
#endif
}

/// Whether `path` is a file nobody is to write, as the attached ones are
bool readOnly(const std::string& path)
{
    std::error_code error;
    const auto perms = std::filesystem::status(native(path), error).permissions();
    return !error && (perms & std::filesystem::perms::owner_write) == std::filesystem::perms::none;
}

bool link(const std::string& from, const std::string& to)
{
    // For the tests: a file system that makes none
    const char* test = std::getenv("FC_RECOVERY_TEST");
    if (test && std::string("nolink") == test) {
        return false;
    }
    std::error_code error;
    std::filesystem::create_hard_link(native(from), native(to), error);
    return !error;
}

}  // namespace

bool CrashRecovery::flushToDisk(const std::string& path)
{
    return syncFile(path);
}

void CrashRecovery::step(const char* name)
{
    const char* test = std::getenv("FC_RECOVERY_TEST");
    if (!test) {
        return;
    }
    if (std::string("kill:") + name == test) {
        std::_Exit(86);
    }
    if (std::string("fail:") + name == test) {
        THROWM(Base::RuntimeError, std::string("made to fail at '") + name + "'");
    }
}

std::vector<std::string> CrashRecovery::takeBlobs(const std::string& from, const std::string& to)
{
    std::vector<std::string> unreadable;
    // Listed here, and not by FileInfo, which has no way to say that it could
    // not: a folder that cannot be looked into is not an empty one. One that
    // is not there is, and what the log misses then is said (lacking()).
    std::error_code error;
    const auto status = std::filesystem::status(native(from), error);
    if (status.type() == std::filesystem::file_type::not_found) {
        return unreadable;
    }
    std::vector<std::string> names;
    if (!error) {
        std::filesystem::directory_iterator it(native(from), error);
        for (; !error && it != std::filesystem::directory_iterator(); it.increment(error)) {
            std::error_code none;
            if (!it->is_directory(none)) {
                // char8_t since C++20
                const auto name = it->path().filename().u8string();
                names.emplace_back(name.begin(), name.end());
            }
        }
    }
    if (error) {
        THROWM(Base::FileSystemError, "the folder with the files attached to it, '" + from
                                      + "', cannot be looked into: " + error.message());
    }
    Base::FileInfo(to).createDirectories();
    std::vector<std::string> taken;
    std::size_t copied = 0;
    for (const auto& name : names) {
        const Base::FileInfo file(from + "/" + name);
        const std::string target = to + "/" + name;
        if (link(file.filePath(), target)) {
            taken.push_back(target);
            continue;
        }
        if (Base::FileInfo(file).copyTo(target.c_str()) && syncFile(target)) {
            if (readOnly(file.filePath())) {   // the copy is not everywhere
                Base::FileInfo(target).setPermissions(Base::FileInfo::ReadOnly);
            }
            taken.push_back(target);
            ++copied;
            continue;
        }
        // Not for want of room or of a right to write, where it is the file
        // itself that cannot be read: what it held is gone, the rest is not
        if (FileBlobManager::hashFile(file.filePath().c_str()).empty()) {
            unreadable.push_back(name);
            continue;
        }
        Base::FileInfo(target).deleteFile();
        for (const auto& path : taken) {
            Base::FileInfo(path).deleteFile();
        }
        FC_ERR("recovery: '" << file.filePath() << "' could not be copied to '" << target << "'");
        THROWM(Base::FileSystemError, "a file attached to it could not be copied to '" + to + "'");
    }
    syncDirectory(to);
    FC_LOG("recovery: " << taken.size() - copied << " blob files linked, " << copied << " copied, "
                        << unreadable.size() << " unreadable");
    return unreadable;
}

void CrashRecovery::syncDirectory(const std::string& path)
{
#ifndef _WIN32
    syncFile(path);
#else
    (void)path;
#endif
}

void CrashRecovery::lacking(const std::string& hash)
{
    if (current) {
        current->contents.insert(hash);
    }
}

void CrashRecovery::held(const std::string& file)
{
    if (current) {
        current->file = file;
    }
}

void CrashRecovery::missing(const std::string& what, const std::string& hash)
{
    if (current) {
        current->named.push_back(what);
        current->contents.erase(hash);
    }
}

std::vector<std::string> CrashRecovery::Run::lost() const
{
    std::vector<std::string> all = named;
    if (contents.size() == 1) {
        all.emplace_back("an attached file kept for undo");
    }
    else if (!contents.empty()) {
        all.push_back(std::to_string(contents.size()) + " attached files kept for undo");
    }
    return all;
}

namespace
{
const char* const PartNote = "/recovered-in-part.txt";
const char* const WholeNote = "/recovered.txt";
}

void CrashRecovery::retire(const std::string& dir, const std::string& blobs)
{
    // First the name a recovery looks for: what is left if this ends half
    // way is then nothing to recover from, and is cleaned away
    const std::string log = dir + "/history/log.db";
    if (!Base::FileInfo(log).renameFile((log + ".recovered").c_str())) {
        FC_WARN("recovery: the session was recovered, but its folder '"
                << dir << "' could not be removed. Another program may be using it");
        noteRecovered(dir, {});
        return;
    }
    step("retired");
    // A read-only file is made writable to be deleted, and a hard link to it
    // is that same file: the document's would be left writable
    std::vector<std::string> guarded;
    std::error_code error;
    for (std::filesystem::directory_iterator it(native(blobs), error);
         !error && it != std::filesystem::directory_iterator(); it.increment(error)) {
        const auto name = it->path().filename().u8string();
        const std::string path = blobs + "/" + std::string(name.begin(), name.end());
        if (readOnly(path)) {
            guarded.push_back(path);
        }
    }
    Base::FileInfo(dir).deleteDirectoryRecursive();
    for (const auto& path : guarded) {
        Base::FileInfo file(path);
        if (file.exists()) {
            file.setPermissions(Base::FileInfo::ReadOnly);
        }
    }
}

void CrashRecovery::noteRecovered(const std::string& dir, const std::vector<std::string>& lost)
{
    Base::ofstream out(Base::FileInfo(dir + (lost.empty() ? WholeNote : PartNote)),
                       std::ios::out | std::ios::binary);
    out << QDateTime::currentDateTimeUtc().toString(Qt::ISODate).toStdString() << "\n";
    for (const auto& what : lost) {
        out << what << "\n";
    }
    out.close();
    if (!out) {
        FC_WARN("recovery: no note could be left in '" << dir << "'");
    }
}

CrashRecovery::Part CrashRecovery::partOf(const std::string& dir)
{
    Part part;
    // Recovered whole says more than an earlier time in part
    Base::FileInfo file(dir + WholeNote);
    if (!file.exists()) {
        file.setFile(dir + PartNote);
    }
    if (!file.exists()) {
        return part;
    }
    Base::ifstream in(file, std::ios::in | std::ios::binary);
    std::string line;
    // An editor, or a program that keeps folders in step, may have given it
    // the line ends of Windows
    const auto next = [&in, &line]() {
        const bool got = bool(std::getline(in, line));
        if (got && !line.empty() && line.back() == '\r') {
            line.pop_back();
        }
        return got;
    };
    if (next()) {
        part.when = line;
    }
    while (next()) {
        part.lost.push_back(line);
    }
    return part;
}

bool CrashRecovery::running()
{
    return current != nullptr;
}

CrashRecovery::Run::Run()
    : outer(current)
{
    current = this;
}

CrashRecovery::Run::~Run()
{
    current = outer;
}

const std::string& CrashRecovery::lastNotice()
{
    return notice();
}

void CrashRecovery::setLastNotice(const std::string& text)
{
    notice() = text;
}
