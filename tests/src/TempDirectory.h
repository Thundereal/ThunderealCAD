// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <Base/FileInfo.h>

#include <filesystem>
#include <stdexcept>
#include <string>

#ifdef _WIN32
# include <process.h>
#else
# include <unistd.h>
#endif

namespace tests
{

/// RAII wrapper that creates a unique temporary directory on construction
/// and removes it (with all contents) on destruction.
class TempDirectory
{
public:
    explicit TempDirectory(const std::string& prefix = "fctest")
    {
        auto base = std::filesystem::path(Base::FileInfo::getTempPath());
        // With the process in the name: ctest runs the cases of a class side by
        // side, and one that removed its folder took away the folder another
        // had just made under the same name
#ifdef _WIN32
        const std::string process = std::to_string(::_getpid());
#else
        const std::string process = std::to_string(::getpid());
#endif
        for (int suffix = 0;; ++suffix) {
            auto candidate = base / (prefix + "_" + process + "_" + std::to_string(suffix));
            std::error_code ec;
            if (std::filesystem::create_directory(candidate, ec)) {
                _path = candidate;
                return;
            }
            if (ec && ec != std::errc::file_exists) {
                throw std::runtime_error(
                    "Unable to create temporary test directory: " + candidate.string()
                );
            }
        }
    }

    ~TempDirectory()
    {
        if (!_path.empty()) {
            std::error_code ec;
#ifdef _WIN32
            // In the long-path form: a test may make entries past the 260
            // characters Windows stops at (FileWriterTest.entryPathPastMaxPath),
            // which the plain form cannot reach to remove (g1pro, 2026-11-29)
            std::filesystem::path full = std::filesystem::absolute(_path, ec);
            if (!ec) {
                full.make_preferred();
                std::wstring text = full.wstring();
                if (text.rfind(L"\\\\?\\", 0) != 0) {
                    text = (text.rfind(L"\\\\", 0) == 0 ? L"\\\\?\\UNC\\" + text.substr(2)
                                                        : L"\\\\?\\" + text);
                }
                std::filesystem::remove_all(std::filesystem::path(text), ec);
            }
            if (ec || std::filesystem::exists(_path)) {
                std::filesystem::remove_all(_path, ec);
            }
#else
            std::filesystem::remove_all(_path, ec);
#endif
        }
    }

    TempDirectory(const TempDirectory&) = delete;
    TempDirectory& operator=(const TempDirectory&) = delete;
    TempDirectory(TempDirectory&&) = default;
    TempDirectory& operator=(TempDirectory&&) = default;

    const std::filesystem::path& path() const
    {
        return _path;
    }

    std::string string() const
    {
        // Upstream routes this through Base::FileInfo::pathToString, which on
        // this fork still takes a boost::filesystem::path. std::filesystem
        // converts on its own, so ask the path directly.
        return _path.string();
    }

private:
    std::filesystem::path _path;
};

}  // namespace tests
