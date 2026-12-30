/***************************************************************************
 *   Copyright (c) 2005 Jürgen Riegel <juergen.riegel@web.de>              *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This program is free software; you can redistribute it and/or modify  *
 *   it under the terms of the GNU Library General Public License (LGPL)   *
 *   as published by the Free Software Foundation; either version 2 of     *
 *   the License, or (at your option) any later version.                   *
 *   for detail see the LICENCE text file.                                 *
 *                                                                         *
 *   FreeCAD is distributed in the hope that it will be useful,            *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with FreeCAD; if not, write to the Free Software        *
 *   Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  *
 *   USA                                                                   *
 *                                                                         *
 ***************************************************************************/


#include "PreCompiled.h"

#ifndef _PreComp_
#include <algorithm>
#include <cassert>
#include <cerrno>
#include <chrono>
#include <codecvt>
#include <cstring>
#include <random>
#include <cstdint>
#include <locale>
#include <mutex>
#include <thread>
#include <vector>
#if defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
#include <dirent.h>
#include <fcntl.h>
#include <unistd.h>
#elif defined(FC_OS_WIN32)
#include <io.h>
// std::min and std::max are used below: Windows.h must not define them as
// macros, whoever else defines NOMINMAX or not (the conda recipe's Release
// build gets it from nobody).
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <Windows.h>
#endif
#include <sys/stat.h>
#include <sys/types.h>
#endif

#include "FileInfo.h"
#include "Console.h"
#include "Exception.h"
#include "Stream.h"


using namespace Base;

#ifndef R_OK
#define R_OK 4 /* Test for read permission    */
#endif
#ifndef W_OK
#define W_OK 2 /* Test for write permission   */
#endif
#ifndef X_OK
#define X_OK 1 /* Test for execute permission */
#endif
#ifndef F_OK
#define F_OK 0 /* Test for existence          */
#endif

//**********************************************************************************
// helper

#ifdef FC_OS_WIN32
std::string ConvertFromWideString(const std::wstring& string)
{
    int neededSize = WideCharToMultiByte(CP_UTF8, 0, string.c_str(), -1, 0, 0, 0, 0);
    char* CharString = new char[static_cast<size_t>(neededSize)];
    WideCharToMultiByte(CP_UTF8, 0, string.c_str(), -1, CharString, neededSize, 0, 0);
    std::string String(CharString);
    delete[] CharString;
    CharString = NULL;
    return String;
}

std::wstring ConvertToWideString(const std::string& string)
{
    int neededSize = MultiByteToWideChar(CP_UTF8, 0, string.c_str(), -1, 0, 0);
    wchar_t* wideCharString = new wchar_t[static_cast<size_t>(neededSize)];
    MultiByteToWideChar(CP_UTF8, 0, string.c_str(), -1, wideCharString, neededSize);
    std::wstring wideString(wideCharString);
    delete[] wideCharString;
    wideCharString = NULL;
    return wideString;
}

std::size_t FileInfo::shortPathLimit()
{
    // RtlAreLongPathsEnabled is what the ordinary calls themselves ask: both
    // the manifest and the machine's setting (Windows 10 1607 and after; an
    // older Windows has no long paths at all)
    using Enabled = BOOLEAN(WINAPI*)();
    static const auto enabled = reinterpret_cast<Enabled>(
        reinterpret_cast<void*>(GetProcAddress(GetModuleHandleW(L"ntdll.dll"),
                                               "RtlAreLongPathsEnabled")));
    return enabled && enabled() ? 0 : MAX_PATH - 1;
}

/// The long-path form of \a path, when the path is long enough to need it.
///
/// Past MAX_PATH the ordinary wide calls need two things to be true at once:
/// this process declares longPathAware (src/Main/res/FreeCAD.manifest) and the
/// machine has LongPathsEnabled set. The \\?\ prefix needs neither -- it goes
/// straight to the file system -- but it also turns path normalisation off, so
/// it is applied only where the alternative is a call that fails outright, and
/// only to a fully qualified path that needs no normalising.
static std::wstring toLongPath(std::wstring path)
{
    // MAX_PATH - 12, not MAX_PATH: CreateDirectoryW stops there, because it has
    // to leave room for an 8.3 name inside the directory it makes.
    if (path.size() < static_cast<std::size_t>(MAX_PATH) - 12
        || path.compare(0, 4, L"\\\\?\\") == 0) {
        return path;
    }

    const auto separator = [](wchar_t c) {
        return c == L'/' || c == L'\\';
    };
    const bool unc = path.size() > 2 && separator(path[0]) && separator(path[1]);
    const auto letter = [](wchar_t c) {
        return (c >= L'A' && c <= L'Z') || (c >= L'a' && c <= L'z');
    };
    const bool drive =
        path.size() > 2 && letter(path[0]) && path[1] == L':' && separator(path[2]);
    if (!unc && !drive) {
        // Relative, or a form this does not claim to understand. The prefix
        // only accepts a fully qualified path.
        return path;
    }

    std::replace(path.begin(), path.end(), L'/', L'\\');
    const std::size_t rootEnd = unc ? 2 : 3;
    while (path.size() > rootEnd && path.back() == L'\\') {
        path.pop_back();
    }

    // Behind the prefix "." and ".." are names rather than instructions, and an
    // empty component is an error -- so a path that still needs normalising is
    // handed back unchanged for the ordinary call to deal with.
    for (std::size_t at = rootEnd; at <= path.size();) {
        const std::size_t end = path.find(L'\\', at);
        const std::wstring part = path.substr(at, end == std::wstring::npos ? end : end - at);
        if (part.empty() || part == L"." || part == L"..") {
            return path;
        }
        if (end == std::wstring::npos) {
            break;
        }
        at = end + 1;
    }

    // A UNC path keeps one of its leading separators: \\?\UNC\server\share.
    return unc ? L"\\\\?\\UNC" + path.substr(1) : L"\\\\?\\" + path;
}
#else
std::size_t FileInfo::shortPathLimit()
{
    return 0;
}
#endif


//**********************************************************************************
// FileInfo


FileInfo::FileInfo (const char* fileName, bool autoDelete)
    :AutoDelete(autoDelete)
{
    setFile(fileName);
}

FileInfo::FileInfo (const std::string &fileName, bool autoDelete)
    :AutoDelete(autoDelete)
{
    setFile(fileName.c_str());
}

FileInfo::~FileInfo() 
{
    if(AutoDelete) {
        try {
            if(isDir())
                deleteDirectoryRecursive();
            else
                deleteFile();
        } catch (...)
        {}
    }
}

const std::string& FileInfo::getTempPath()
{
    static std::string tempPath;

    if (tempPath.empty()) {
#ifdef FC_OS_WIN32
        wchar_t buf[MAX_PATH + 2];
        GetTempPathW(MAX_PATH + 1, buf);
        int neededSize = WideCharToMultiByte(CP_UTF8, 0, buf, -1, 0, 0, 0, 0);
        char* dest = new char[static_cast<size_t>(neededSize)];
        WideCharToMultiByte(CP_UTF8, 0, buf, -1, dest, neededSize, 0, 0);
        tempPath = dest;
        delete[] dest;
#else
        const char* tmp = getenv("TMPDIR");
        if (tmp && tmp[0] != '\0') {
            tempPath = tmp;
            FileInfo fi(tempPath);
            if (tempPath.empty() || !fi.isDir()) {  // still empty or non-existent
                tempPath = "/tmp/";
            }
            else if (tempPath.at(tempPath.size() - 1) != '/') {
                tempPath.append("/");
            }
        }
        else {
            tempPath = "/tmp/";
        }
#endif
    }

    return tempPath;
}

std::string FileInfo::getTempFileName(const char* FileName, const char* Path)
{
    // FIXME: To avoid race conditions we should rather return a file pointer
    // than a file name.
#ifdef FC_OS_WIN32
    // Its own name, made here: the prefix, this process's id and a 64-bit
    // random number, created with CREATE_NEW and tried again only where that
    // name is taken. Not GetTempFileNameW: it cut the prefix to three letters
    // and numbered the names FCT1..FCTFFFF, one folder's 65535 per prefix,
    // and gave up long before the folder was full -- with 46,615 old
    // FCT*.tmp in g1pro's %TEMP% (leaked Start page thumbnails, before
    // e47739037c) about two calls in ten failed, and since c74ce92e1d a
    // failure is an exception in whatever asked (2026-11-29)
    std::wstring path = Path ? ConvertToWideString(std::string(Path))
                             : ConvertToWideString(getTempPath());
    if (!path.empty() && path.back() != L'\\' && path.back() != L'/') {
        path += L'\\';
    }
    const std::wstring prefix =
        FileName ? ConvertToWideString(std::string(FileName)) : std::wstring(L"FCTempFile");
    static thread_local std::mt19937_64 draws(
        std::random_device {}() ^ (static_cast<std::uint64_t>(GetCurrentProcessId()) << 32)
        ^ static_cast<std::uint64_t>(
            std::chrono::steady_clock::now().time_since_epoch().count()));
    constexpr int mostTries = 100;
    for (int tries = 1; tries <= mostTries; ++tries) {
        wchar_t tail[48];
        swprintf(tail, sizeof(tail) / sizeof(tail[0]), L"%lu-%016llx.tmp",
                 static_cast<unsigned long>(GetCurrentProcessId()),
                 static_cast<unsigned long long>(draws()));
        const std::wstring name = path + prefix + tail;
        HANDLE made = CreateFileW(name.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                                  FILE_ATTRIBUTE_NORMAL, nullptr);
        if (made != INVALID_HANDLE_VALUE) {
            CloseHandle(made);
            // a name, not a file, as it always was here: what made it to
            // hold the name goes again
            DeleteFileW(name.c_str());
            tempFileNameTries() = tries;
            return ConvertFromWideString(name);
        }
        const unsigned long error = GetLastError();
        if (error != ERROR_FILE_EXISTS && error != ERROR_ALREADY_EXISTS) {
            tempFileNameTries() = tries;
            THROWM(Base::FileException,
                   ("No temporary file name: CreateFileW failed, error "
                    + std::to_string(error))
                       .c_str(),
                   ConvertFromWideString(path).c_str())
        }
    }
    tempFileNameTries() = mostTries;
    THROWM(Base::FileException,
           ("No temporary file name: " + std::to_string(mostTries) + " names taken").c_str(),
           ConvertFromWideString(path).c_str())
#else
    std::string buf;

    // Path where the file is located
    if (Path) {
        buf = Path;
    }
    else {
        buf = getTempPath();
    }

    // File name in the path
    if (FileName) {
        buf += "/";
        buf += FileName;
        buf += "XXXXXX";
    }
    else {
        buf += "/fileXXXXXX";
    }

    std::vector<char> vec;
    std::copy(buf.begin(), buf.end(), std::back_inserter(vec));
    vec.push_back('\0');

    /* coverity[secure_temp] mkstemp uses 0600 as the mode and is safe */
    int id = mkstemp(vec.data());
    if (id < 0) {
        // not the template handed back as a name: one fixed name for every
        // caller
        const int error = errno;
        THROWM(Base::FileException,
               (std::string("No temporary file name: mkstemp failed: ") + std::strerror(error))
                   .c_str(),
               buf.c_str())
    }
    FILE* file = fdopen(id, "w");
    fclose(file);
    vec.pop_back();  // remove '\0'
    std::string str(vec.begin(), vec.end());
    buf.swap(str);
    unlink(buf.c_str());
    tempFileNameTries() = 1;  // mkstemp's own tries, not counted here
    return buf;
#endif
}

int& FileInfo::tempFileNameTries()
{
    static thread_local int tries = 0;
    return tries;
}

int FileInfo::getTempFileNameTries()
{
    return tempFileNameTries();
}

boost::filesystem::path FileInfo::stringToPath(const std::string& str)
{
#if defined(FC_OS_WIN32)
    std::wstring_convert<std::codecvt_utf8_utf16<wchar_t>> converter;
    boost::filesystem::path path(converter.from_bytes(str));
#else
    boost::filesystem::path path(str);
#endif
    return path;
}

std::string FileInfo::pathToString(const boost::filesystem::path& path)
{
#if defined(FC_OS_WIN32)
    std::wstring_convert<std::codecvt_utf8_utf16<wchar_t>> converter;
    return converter.to_bytes(path.wstring());
#else
    return path.string();
#endif
}

void FileInfo::setFile(const char* name)
{
    if (!name) {
        FileName.clear();
        return;
    }

    FileName = name;

#ifdef FC_OS_WIN32
    // keep the UNC paths intact
    if (FileName.substr(0, 2) == std::string("\\\\")) {
        std::replace(FileName.begin() + 2, FileName.end(), '\\', '/');
    }
    else {
        std::replace(FileName.begin(), FileName.end(), '\\', '/');
    }
#endif
}

const std::string &FileInfo::filePath () const
{
    return FileName;
}

std::string FileInfo::fileName() const
{
    return FileName.substr(FileName.find_last_of('/') + 1);
}

std::string FileInfo::dirPath() const
{
    std::size_t last_pos {};
    std::string retval;
    last_pos = FileName.find_last_of('/');
    if (last_pos != std::string::npos) {
        retval = FileName.substr(0, last_pos);
    }
    else {
#ifdef FC_OS_WIN32
        wchar_t buf[MAX_PATH + 1];
        GetCurrentDirectoryW(MAX_PATH, buf);
        retval = std::string(ConvertFromWideString(std::wstring(buf)));
#else
        char buf[PATH_MAX + 1];
        const char* cwd = getcwd(buf, PATH_MAX);
        retval = std::string(cwd ? cwd : ".");
#endif
    }
    return retval;
}

std::string FileInfo::fileNamePure() const
{
    std::string temp = fileName();
    std::string::size_type pos = temp.find_last_of('.');

    if (pos != std::string::npos) {
        return temp.substr(0, pos);
    }

    return temp;
}

std::wstring FileInfo::toStdWString() const
{
    // As FileName is UTF-8 is encoded we have to convert it
    // for Windows because the path names are UTF-16 encoded.
#ifdef FC_OS_WIN32
    return toLongPath(ConvertToWideString(FileName));
#else
    // On other platforms it's discouraged to use wchar_t for file names
    THROWM(Base::FileException, "Cannot use FileInfo::toStdWString() on this platform")
#endif
}

std::string FileInfo::extension() const
{
    std::string::size_type pos = FileName.find_last_of('.');
    if (pos == std::string::npos) {
        return {};
    }
    return FileName.substr(pos + 1);
}

std::string FileInfo::completeExtension() const
{
    std::string::size_type pos = FileName.find_first_of('.');
    if (pos == std::string::npos) {
        return {};
    }
    return FileName.substr(pos + 1);
}

bool FileInfo::hasExtension(const char* Ext) const
{
#if defined(FC_OS_WIN32)
    return _stricmp(Ext, extension().c_str()) == 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return strcasecmp(Ext, extension().c_str()) == 0;
#endif
}

bool FileInfo::hasExtension(std::initializer_list<const char*> Exts) const
{
    return std::any_of(Exts.begin(), Exts.end(), [this](const char* ext) {
        return hasExtension(ext);
    });
}

bool FileInfo::exists() const
{
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return _waccess(wstr.c_str(), F_OK) == 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return access(FileName.c_str(), F_OK) == 0;
#endif
}

bool FileInfo::isReadable() const
{
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return _waccess(wstr.c_str(), R_OK) == 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return access(FileName.c_str(), R_OK) == 0;
#endif
}

bool FileInfo::isWritable() const
{
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return _waccess(wstr.c_str(), W_OK) == 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return access(FileName.c_str(), W_OK) == 0;
#endif
}

bool FileInfo::setPermissions(Permissions perms)
{
    int mode = 0;

    if (perms & FileInfo::ReadOnly) {
        mode |= S_IREAD;
    }
    if (perms & FileInfo::WriteOnly) {
        mode |= S_IWRITE;
    }

    if (mode == 0) {  // bad argument
        return false;
    }
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return _wchmod(wstr.c_str(), mode) == 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return chmod(FileName.c_str(), mode) == 0;
#endif
}

bool FileInfo::isFile() const
{
    if (exists()) {
#ifdef FC_OS_WIN32

        std::wstring wstr = toStdWString();
        FILE* fd = _wfopen(wstr.c_str(), L"rb");
        bool ok = (fd != 0);
        if (fd) {
            fclose(fd);
        }
        return ok;
#else
        // clang-format off
        struct stat st {};
        // clang-format on
        if (stat(FileName.c_str(), &st) != 0) {
            return false;
        }
        return S_ISREG(st.st_mode);
#endif
    }

    // TODO: Check for valid file name
    return true;
}

bool FileInfo::isDir() const
{
    if (exists()) {
        // if we can chdir then it must be a directory, otherwise we assume it
        // is a file (which doesn't need to be true for any cases)
#if defined(FC_OS_WIN32)
        std::wstring wstr = toStdWString();
        // 64 bits for the size as well: with 32 the call fails for a file
        // over 2 GB, and it has no date (register 981)
        struct _stat64 st;

        if (_wstat64(wstr.c_str(), &st) != 0) {
            return false;
        }
        return ((st.st_mode & _S_IFDIR) != 0);

#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
        struct stat st
        {
        };
        if (stat(FileName.c_str(), &st) != 0) {
            return false;
        }
        return S_ISDIR(st.st_mode);
#else
        return false;
#endif
    }
    else {
        return false;
    }

    // TODO: Check for valid path name
    // return true;
}

uint64_t FileInfo::size() const
{
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    struct _stat64 st {};
    if (_wstat64(wstr.c_str(), &st) == 0 && (st.st_mode & _S_IFREG) != 0) {
        return static_cast<uint64_t>(st.st_size);
    }
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    // clang-format off
    struct stat st {};
    // clang-format on
    if (stat(FileName.c_str(), &st) == 0 && S_ISREG(st.st_mode)) {
        return static_cast<uint64_t>(st.st_size);
    }
#else
#error "FileInfo::size() not implemented for this platform!"
#endif
    return 0;
}

TimeInfo FileInfo::lastModified() const
{
    TimeInfo ti = TimeInfo::null();
    if (exists()) {

#if defined(FC_OS_WIN32)
        std::wstring wstr = toStdWString();
        // 64 bits for the size as well: with 32 the call fails for a file
        // over 2 GB, and it has no date (register 981)
        struct _stat64 st;
        if (_wstat64(wstr.c_str(), &st) == 0) {
            ti.setTime_t(st.st_mtime);
        }

#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
        struct stat st
        {
        };
        if (stat(FileName.c_str(), &st) == 0) {
            ti.setTime_t(st.st_mtime);
        }
#endif
    }
    return ti;
}

TimeInfo FileInfo::lastRead() const
{
    TimeInfo ti = TimeInfo::null();
    if (exists()) {

#if defined(FC_OS_WIN32)
        std::wstring wstr = toStdWString();
        // 64 bits for the size as well: with 32 the call fails for a file
        // over 2 GB, and it has no date (register 981)
        struct _stat64 st;
        if (_wstat64(wstr.c_str(), &st) == 0) {
            ti.setTime_t(st.st_atime);
        }

#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
        struct stat st
        {
        };
        if (stat(FileName.c_str(), &st) == 0) {
            ti.setTime_t(st.st_atime);
        }
#endif
    }
    return ti;
}

// --------------------------------------------------------------------------
// A refusal for a moment (docs/WorkerProcess.md sec 47)

namespace
{

struct Retry
{
    std::mutex lock;
    double limit = 10.0;   ///< the most one operation waits
    double first = 1.0;    ///< what it waits before any hold was seen
    double longest = 0;    ///< the longest hold that cleared
    long retried = 0;
    long recovered = 0;
    long failed = 0;
    std::function<int(const char*)> fault;

    double budget() const
    {
        return std::min(limit, std::max(first, 4.0 * longest));
    }
};

Retry& retry()
{
    static Retry r;
    return r;
}

#if defined(FC_OS_WIN32)
using NativeError = DWORD;
#else
using NativeError = int;
#endif

/// The error a fault of the test hook stands for
NativeError faultError(int fault, bool directory)
{
#if defined(FC_OS_WIN32)
    (void)directory;
    return fault == 1 ? ERROR_SHARING_VIOLATION : ERROR_INVALID_NAME;
#else
    (void)directory;
    return fault == 1 ? EBUSY : EINVAL;
#endif
}

/// Something has the file open: it may let go. On Windows a file another
/// process opened without sharing its deletion, or a directory a file
/// under which is open -- unless the file is read-only, which no wait
/// changes -- or one still listing a file deleted while something held it.
/// Elsewhere a busy file; a directory not empty there stays so, nothing
/// being pending
bool momentary(NativeError code, bool directory, const std::wstring& name)
{
#if defined(FC_OS_WIN32)
    switch (code) {
        case ERROR_SHARING_VIOLATION:
        case ERROR_LOCK_VIOLATION:
        case ERROR_USER_MAPPED_FILE:
            return true;
        case ERROR_DIR_NOT_EMPTY:
            return directory;
        case ERROR_ACCESS_DENIED: {
            const DWORD attributes = ::GetFileAttributesW(name.c_str());
            return attributes == INVALID_FILE_ATTRIBUTES
                || (attributes & FILE_ATTRIBUTE_READONLY) == 0;
        }
        default:
            return false;
    }
#else
    (void)name;
    (void)directory;
    return code == EBUSY || code == ETXTBSY;
#endif
}

void setErrno(NativeError code)
{
#if defined(FC_OS_WIN32)
    switch (code) {
        case ERROR_ACCESS_DENIED:
        case ERROR_SHARING_VIOLATION:
        case ERROR_LOCK_VIOLATION:
            errno = EACCES;
            break;
        case ERROR_FILE_NOT_FOUND:
        case ERROR_PATH_NOT_FOUND:
            errno = ENOENT;
            break;
        case ERROR_DIR_NOT_EMPTY:
            errno = ENOTEMPTY;
            break;
        default:
            errno = EIO;
    }
#else
    errno = code;
#endif
}

/** Run `op`, which returns 0 or the error it met, and again while it is
 * refused for a moment, up to the budget; the waits double from 2 ms to
 * 100 ms. False, errno set, when it did not go through
 */
bool attempt(const char* what, const std::string& path, const std::wstring& wide,
             bool directory, const std::function<NativeError()>& op)
{
    Retry& r = retry();
    std::function<int(const char*)> fault;
    double budget = 0;
    {
        std::lock_guard<std::mutex> guard(r.lock);
        fault = r.fault;
        budget = r.budget();
    }
    auto run = [&]() -> NativeError {
        if (fault) {
            if (int f = fault(what)) {
                return faultError(f, directory);
            }
        }
        return op();
    };
    NativeError code = run();
    if (!code) {
        return true;
    }
    if (!momentary(code, directory, wide) || budget <= 0) {
        setErrno(code);
        return false;
    }
    using Clock = std::chrono::steady_clock;
    const auto start = Clock::now();
    auto elapsed = [&]() {
        return std::chrono::duration<double>(Clock::now() - start).count();
    };
    double wait = 0.002;
    int tries = 1;
    while (elapsed() < budget) {
        std::this_thread::sleep_for(
            std::chrono::duration<double>(std::min(wait, std::max(0.0, budget - elapsed()))));
        wait = std::min(wait * 2, 0.1);
        code = run();
        ++tries;
        if (!code) {
            const double held = elapsed();
            {
                std::lock_guard<std::mutex> guard(r.lock);
                ++r.retried;
                ++r.recovered;
                r.longest = std::max(r.longest, held);
            }
            Base::Console().Log("%s of '%s' went through after %d tries, %.0f ms\n", what,
                                path.c_str(), tries, held * 1000.0);
            return true;
        }
        // A delete refused for a moment and then not finding its file: the
        // file went while it waited -- deleted after all, by the one that
        // held it (a file pending deletion refuses the next open), not a
        // refusal (docs/WorkerProcess.md sec 72)
#if defined(FC_OS_WIN32)
        const bool gone = code == ERROR_FILE_NOT_FOUND || code == ERROR_PATH_NOT_FOUND;
#else
        const bool gone = code == ENOENT;
#endif
        if (gone && std::strcmp(what, "delete") == 0) {
            {
                std::lock_guard<std::mutex> guard(r.lock);
                ++r.retried;
                ++r.recovered;
            }
            Base::Console().Log("%s of '%s': gone after %d tries, %.0f ms\n", what,
                                path.c_str(), tries, elapsed() * 1000.0);
            return true;
        }
        if (!momentary(code, directory, wide)) {
            break;
        }
    }
    {
        std::lock_guard<std::mutex> guard(r.lock);
        ++r.retried;
        ++r.failed;
    }
    setErrno(code);
    std::clog << what << " of '" << path << "' still refused after " << tries << " tries, "
              << static_cast<int>(elapsed() * 1000.0) << " ms: " << strerror(errno) << " ("
              << errno << ")" << std::endl;
    return false;
}

#if defined(FC_OS_WIN32)
/** The file `from` takes the name of the file `to`, which others have open and
 * let be deleted: they keep what they opened, and the name is free at once.
 * MoveFileExW() refuses that for as long as they read, ten seconds and more
 * under a file monitor (docs/WorkerProcess.md sec 134). Windows 10 1709 on a
 * local NTFS disk; false elsewhere, and where one shares no deletion or the
 * file may not be written
 */
bool replaceShared(const std::wstring& from, const std::wstring& to)
{
    const DWORD attributes = ::GetFileAttributesW(to.c_str());
    if (attributes == INVALID_FILE_ATTRIBUTES
        || (attributes & (FILE_ATTRIBUTE_DIRECTORY | FILE_ATTRIBUTE_READONLY)) != 0) {
        return false;
    }
    std::vector<wchar_t> full(::GetFullPathNameW(to.c_str(), 0, nullptr, nullptr) + 1);
    const DWORD length =
        ::GetFullPathNameW(to.c_str(), static_cast<DWORD>(full.size()), full.data(), nullptr);
    if (length == 0 || length >= full.size()) {
        return false;
    }
    HANDLE file = ::CreateFileW(from.c_str(),
                                DELETE | SYNCHRONIZE,
                                FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                nullptr,
                                OPEN_EXISTING,
                                FILE_FLAG_OPEN_REPARSE_POINT,
                                nullptr);
    if (file == INVALID_HANDLE_VALUE) {
        return false;
    }
    // By number: the headers name them only for a newer _WIN32_WINNT
    constexpr DWORD replaceIfExists = 1;  // FILE_RENAME_FLAG_REPLACE_IF_EXISTS
    constexpr DWORD posixSemantics = 2;   // FILE_RENAME_FLAG_POSIX_SEMANTICS
    constexpr auto renameInfoEx = static_cast<FILE_INFO_BY_HANDLE_CLASS>(22);
    const std::size_t size = sizeof(FILE_RENAME_INFO) + length * sizeof(wchar_t);
    std::vector<std::uint64_t> buffer(size / sizeof(std::uint64_t) + 1);
    auto info = reinterpret_cast<FILE_RENAME_INFO*>(buffer.data());
    const DWORD flags = replaceIfExists | posixSemantics;
    std::memcpy(info, &flags, sizeof(flags));  // in place of ReplaceIfExists
    info->FileNameLength = static_cast<DWORD>(length * sizeof(wchar_t));
    std::memcpy(info->FileName, full.data(), length * sizeof(wchar_t));
    const bool done =
        ::SetFileInformationByHandle(file, renameInfoEx, info, static_cast<DWORD>(size)) != 0;
    ::CloseHandle(file);
    return done;
}
#endif

}  // namespace

FileInfo::RetryStats FileInfo::retryStats()
{
    Retry& r = retry();
    std::lock_guard<std::mutex> guard(r.lock);
    RetryStats stats;
    stats.retried = r.retried;
    stats.recovered = r.recovered;
    stats.failed = r.failed;
    stats.longest = r.longest;
    stats.budget = r.budget();
    return stats;
}

void FileInfo::setRetryLimit(double seconds)
{
    Retry& r = retry();
    std::lock_guard<std::mutex> guard(r.lock);
    r.limit = std::max(0.0, seconds);
}

double FileInfo::retryLimit()
{
    Retry& r = retry();
    std::lock_guard<std::mutex> guard(r.lock);
    return r.limit;
}

void FileInfo::setRetryFault(std::function<int(const char* operation)> fault)
{
    Retry& r = retry();
    std::lock_guard<std::mutex> guard(r.lock);
    r.fault = std::move(fault);
    r.longest = 0;
    r.retried = r.recovered = r.failed = 0;
}

bool FileInfo::deleteFile() const
{
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return attempt("delete", FileName, wstr, false, [&]() -> NativeError {
        return ::DeleteFileW(wstr.c_str()) ? 0 : ::GetLastError();
    });
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return attempt("delete", FileName, std::wstring(), false, [&]() -> NativeError {
        return ::remove(FileName.c_str()) == 0 ? 0 : errno;
    });
#else
#error "FileInfo::deleteFile() not implemented for this platform!"
#endif
}

bool FileInfo::renameFile(const char* NewName)
{
    bool res {};
    const bool directory = isDir();
#if defined(FC_OS_WIN32)
    std::wstring oldname = toStdWString();
    std::wstring newname = toLongPath(ConvertToWideString(NewName));
    // As rename() does elsewhere: a file there already is replaced, where
    // _wrename() refuses it (errno 13), and what was renamed over a file
    // -- a store written whole beside itself -- was never updated
    res = attempt("rename", FileName, oldname, directory, [&]() -> NativeError {
        if (::MoveFileExW(oldname.c_str(), newname.c_str(),
                          MOVEFILE_REPLACE_EXISTING | MOVEFILE_COPY_ALLOWED)) {
            return 0;
        }
        const NativeError error = ::GetLastError();
        if (!directory && (error == ERROR_ACCESS_DENIED || error == ERROR_SHARING_VIOLATION)
            && replaceShared(oldname, newname)) {
            return 0;
        }
        return error;
    });
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    res = attempt("rename", FileName, std::wstring(), directory, [&]() -> NativeError {
        return ::rename(FileName.c_str(), NewName) == 0 ? 0 : errno;
    });
#else
#error "FileInfo::renameFile() not implemented for this platform!"
#endif
    if (!res) {
        int code = errno;
        std::clog << "Error in renameFile: " << strerror(code) << " (" << code << ")" << std::endl;
    }
    else {
        FileName = NewName;
    }

    return res;
}

#if defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
namespace
{

/// Everything left to read of `from`, written to `to`: how many bytes, or -1
/// where a read or a write failed.
off_t copyBytes(int from, int to)
{
    std::vector<char> buffer(1 << 20);
    off_t total = 0;
    while (true) {
        const ssize_t got = ::read(from, buffer.data(), buffer.size());
        if (got < 0 && errno == EINTR) {
            continue;
        }
        if (got <= 0) {
            return got < 0 ? -1 : total;
        }
        // A disk that fills up takes part of a write and says how much; the
        // next one says why
        for (ssize_t done = 0; done < got;) {
            const ssize_t put = ::write(to, buffer.data() + done, size_t(got - done));
            if (put < 0 && errno == EINTR) {
                continue;
            }
            if (put <= 0) {
                return -1;
            }
            done += put;
        }
        total += got;
    }
}

/** `source` copied over `target`, true for the whole of it only (register 857).
 *
 * Every read, every write and the close of the target is looked at, and its
 * size at the end against what was read and what the source held. A copy that
 * fails leaves no target: part of a file must not be taken for the file. What
 * was at `target` before stays where the copy never began -- the source not to
 * be read, the two the same file, the target not to be opened.
 */
bool copyWhole(const std::string& source, const std::string& target)
{
    const int from = ::open(source.c_str(), O_RDONLY | O_CLOEXEC);
    if (from < 0) {
        return false;
    }
    struct stat before {};
    struct stat there {};
    if (::fstat(from, &before) != 0 || S_ISDIR(before.st_mode)
        || (::stat(target.c_str(), &there) == 0 && there.st_dev == before.st_dev
            && there.st_ino == before.st_ino)) {
        ::close(from);
        return false;
    }
    const int to = ::open(target.c_str(), O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC, 0666);
    if (to < 0) {
        ::close(from);
        return false;
    }
    const off_t copied = copyBytes(from, to);
    struct stat after {};
    const bool known = ::fstat(to, &after) == 0;
    // Only a file has a size to compare, and is ours to remove
    const bool file = known && S_ISREG(after.st_mode);
    bool whole = copied >= 0 && known;
    if (whole && file) {
        whole = after.st_size == copied && (!S_ISREG(before.st_mode) || copied >= before.st_size);
    }
    ::close(from);
    // Some file systems say here that what they took could not be kept
    if (::close(to) != 0) {
        whole = false;
    }
    if (!whole && file) {
        ::unlink(target.c_str());
    }
    return whole;
}

}  // namespace
#endif

bool FileInfo::copyTo(const char* NewName) const
{
#if defined(FC_OS_WIN32)
    std::wstring oldname = toStdWString();
    std::wstring newname = toLongPath(ConvertToWideString(NewName));
    return CopyFileW(oldname.c_str(), newname.c_str(), true) != 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return copyWhole(FileName, FileInfo(NewName).filePath());
#else
#error "FileInfo::copyTo() not implemented for this platform!"
#endif
}

bool FileInfo::createDirectory() const
{
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return _wmkdir(wstr.c_str()) == 0;
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return mkdir(FileName.c_str(), 0777) == 0;
#else
#error "FileInfo::createDirectory() not implemented for this platform!"
#endif
}

bool FileInfo::createDirectories() const
{
    try {
        boost::filesystem::path path(stringToPath(FileName));
        if (boost::filesystem::exists(path)) {
            return true;
        }
        boost::filesystem::create_directories(path);
        return true;
    }
    catch (const boost::filesystem::filesystem_error&) {
        return false;
    }
}

bool FileInfo::deleteDirectory() const
{
    if (!isDir()) {
        return false;
    }
#if defined(FC_OS_WIN32)
    std::wstring wstr = toStdWString();
    return attempt("delete", FileName, wstr, true, [&]() -> NativeError {
        return ::RemoveDirectoryW(wstr.c_str()) ? 0 : ::GetLastError();
    });
#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    return attempt("delete", FileName, std::wstring(), true, [&]() -> NativeError {
        return rmdir(FileName.c_str()) == 0 ? 0 : errno;
    });
#else
#error "FileInfo::rmdir() not implemented for this platform!"
#endif
}

namespace
{

/// What a directory entry is, looked at as the entry itself: a link is never
/// followed -- what it points at is not the directory's to delete
enum class Entry
{
    Gone,           ///< not there any more: another process cleared it meanwhile
    Directory,      ///< a directory of its own, emptied and then removed
    DirectoryLink,  ///< Windows: a junction or a directory symlink, removed as a link
    File,           ///< a regular file
    Other           ///< a link, a socket, a FIFO, a device: removed as an entry
};

Entry entryOf(const FileInfo& fi)
{
#if defined(FC_OS_WIN32)
    const std::wstring wstr = fi.toStdWString();
    const DWORD attr = ::GetFileAttributesW(wstr.c_str());
    if (attr == INVALID_FILE_ATTRIBUTES) {
        const DWORD err = ::GetLastError();
        return err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND ? Entry::Gone
                                                                          : Entry::Other;
    }
    if (attr & FILE_ATTRIBUTE_DIRECTORY) {
        return attr & FILE_ATTRIBUTE_REPARSE_POINT ? Entry::DirectoryLink : Entry::Directory;
    }
    return attr & FILE_ATTRIBUTE_REPARSE_POINT ? Entry::Other : Entry::File;
#else
    // clang-format off
    struct stat st {};
    // clang-format on
    if (::lstat(fi.filePath().c_str(), &st) != 0) {
        return errno == ENOENT || errno == ENOTDIR ? Entry::Gone : Entry::Other;
    }
    if (S_ISDIR(st.st_mode)) {
        return Entry::Directory;
    }
    return S_ISREG(st.st_mode) ? Entry::File : Entry::Other;
#endif
}

}  // namespace

bool FileInfo::deleteDirectoryRecursive() const
{
    // Every kind of entry a directory holds is removed, and none is followed
    // through a link. An entry gone between the listing and the look -- a
    // worker clearing its own folder inside the pool's copy as the pool
    // clears the copy (docs/WorkerProcess.md sec 108) -- is gone. Nothing
    // here throws: what could not be removed leaves the directory standing,
    // and the result false. Named as a link to a directory, the link goes:
    // what it points at is not its to delete -- followed, it was emptied
    const Entry self = entryOf(*this);
    if (self != Entry::Directory) {
        if (self == Entry::Gone || !isDir()) {
            return false;
        }
        return self == Entry::DirectoryLink ? deleteDirectory() : deleteFile();
    }
    bool all = true;
    for (Base::FileInfo& fi : getDirectoryContent()) {
        switch (entryOf(fi)) {
            case Entry::Gone:
                break;
            case Entry::Directory:
                // At least on Linux, directory needs execute permission to be
                // deleted. We don't really need to set permission for directory
                // anyway, since FC code does not touch directory permission.
                all = fi.deleteDirectoryRecursive() && all;
                break;
            case Entry::DirectoryLink:
                all = (fi.deleteDirectory() || entryOf(fi) == Entry::Gone) && all;
                break;
            case Entry::File:
                fi.setPermissions(FileInfo::ReadWrite);
                all = (fi.deleteFile() || entryOf(fi) == Entry::Gone) && all;
                break;
            case Entry::Other:
                // Never chmod: on a link it would change what the link points at
                all = (fi.deleteFile() || entryOf(fi) == Entry::Gone) && all;
                break;
        }
    }
    return deleteDirectory() && all;
}

std::vector<Base::FileInfo> FileInfo::getDirectoryContent() const
{
    std::vector<Base::FileInfo> List;
    listDirectory(List);
    return List;
}

bool FileInfo::listDirectory(std::vector<Base::FileInfo>& entries) const
{
    entries.clear();
#if defined(FC_OS_WIN32)
    struct _wfinddata_t dentry;

    // Find first directory entry. A long path is in its \\?\ form here, which
    // takes no '/': with one the call found nothing
    std::wstring wstr = toStdWString();
    wstr += wstr.compare(0, 4, L"\\\\?\\") == 0 ? L"\\*" : L"/*";

    const intptr_t hFile = _wfindfirst(wstr.c_str(), &dentry);
    if (hFile == -1) {
        // Nothing to find: a drive with nothing on it, whose root has no "."
        return errno == ENOENT && isDir();
    }

    // The first one is "." -- but in a drive's root, which has none
    do {
        if (wcscmp(dentry.name, L".") != 0 && wcscmp(dentry.name, L"..") != 0) {
            entries.push_back(
                FileInfo(FileName + "/" + ConvertFromWideString(std::wstring(dentry.name))));
        }
    } while (_wfindnext(hFile, &dentry) == 0);

    const bool all = errno == ENOENT;
    _findclose(hFile);
    return all;

#elif defined(FC_OS_LINUX) || defined(FC_OS_CYGWIN) || defined(FC_OS_MACOSX) || defined(FC_OS_BSD)
    DIR* dp(nullptr);
    struct dirent* dentry(nullptr);
    if (!(dp = opendir(FileName.c_str()))) {
        return false;
    }

    // No entry is the end, or an error, which errno alone tells
    while (errno = 0, (dentry = readdir(dp))) {
        std::string dir = dentry->d_name;
        if (dir != "." && dir != "..") {
            entries.emplace_back(FileName + "/" + dir);
        }
    }
    const bool all = errno == 0;
    closedir(dp);
    return all;
#else
#error "FileInfo::listDirectory() not implemented for this platform!"
#endif
}
