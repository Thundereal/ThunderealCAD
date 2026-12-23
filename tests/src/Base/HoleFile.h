// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef TESTS_BASE_HOLEFILE_H
#define TESTS_BASE_HOLEFILE_H

#include <cstdint>
#include <filesystem>
#include <fstream>

#ifdef _WIN32
#include <windows.h>
#include <winioctl.h>
#endif

namespace tests
{

/// A file of `bytes` bytes that takes no room on the disk: a hole. False where
/// the file system makes none
inline bool makeHoleFile(const std::filesystem::path& path, std::uint64_t bytes)
{
#ifdef _WIN32
    const HANDLE file = ::CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_NEW,
                                      FILE_ATTRIBUTE_NORMAL, nullptr);
    if (file == INVALID_HANDLE_VALUE) {
        return false;
    }
    DWORD got = 0;
    LARGE_INTEGER end;
    end.QuadPart = static_cast<LONGLONG>(bytes);
    // a file made longer has its room taken at once here, unless it is sparse
    const bool made =
        ::DeviceIoControl(file, FSCTL_SET_SPARSE, nullptr, 0, nullptr, 0, &got, nullptr) != 0
        && ::SetFilePointerEx(file, end, nullptr, FILE_BEGIN) != 0 && ::SetEndOfFile(file) != 0;
    ::CloseHandle(file);
    return made;
#else
    std::ofstream(path, std::ios::binary).close();
    std::error_code failed;
    std::filesystem::resize_file(path, bytes, failed);
    return !failed;
#endif
}

}  // namespace tests

#endif  // TESTS_BASE_HOLEFILE_H
