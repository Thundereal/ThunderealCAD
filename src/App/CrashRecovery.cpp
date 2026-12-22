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

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/FileInfo.h>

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

/// What was written to `path`, on the disk
bool syncFile(const std::string& path)
{
#ifdef _WIN32
    HANDLE file = CreateFileW(std::filesystem::u8path(path).c_str(), GENERIC_WRITE,
                              FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING,
                              FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) {
        return false;
    }
    const bool done = FlushFileBuffers(file) != 0;
    CloseHandle(file);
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

bool link(const std::string& from, const std::string& to)
{
    std::error_code error;
    std::filesystem::create_hard_link(std::filesystem::u8path(from), std::filesystem::u8path(to),
                                      error);
    return !error;
}

}  // namespace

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
    if (!Base::FileInfo(from).isDir()) {
        return unreadable;
    }
    Base::FileInfo(to).createDirectories();
    std::vector<std::string> taken;
    std::size_t copied = 0;
    for (const auto& file : Base::FileInfo(from).getDirectoryContent()) {
        if (!file.isFile()) {
            continue;
        }
        const std::string target = to + "/" + file.fileName();
        if (link(file.filePath(), target)) {
            taken.push_back(target);
            continue;
        }
        if (Base::FileInfo(file).copyTo(target.c_str()) && syncFile(target)) {
            taken.push_back(target);
            ++copied;
            continue;
        }
        // Not for want of room or of a right to write, where it is the file
        // itself that cannot be read: what it held is gone, the rest is not
        if (FileBlobManager::hashFile(file.filePath().c_str()).empty()) {
            unreadable.push_back(file.fileName());
            continue;
        }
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

void CrashRecovery::missing(const std::string& what)
{
    if (current) {
        current->lost.push_back(what);
    }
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
