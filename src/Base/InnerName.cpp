// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>
#include <cctype>
#include <vector>

#include <boost/filesystem.hpp>

#include "FileInfo.h"
#include "InnerName.h"
#include "Tools.h"

namespace
{

bool isSeparator(char c)
{
    return c == '/' || c == '\\';
}

std::vector<std::string> partsOf(const std::string& name)
{
    std::vector<std::string> parts;
    std::size_t start = 0;
    for (std::size_t i = 0; i <= name.size(); ++i) {
        if (i == name.size() || isSeparator(name[i])) {
            parts.push_back(name.substr(start, i - start));
            start = i + 1;
        }
    }
    return parts;
}

/// Whether Windows answers the name with a device: what follows a dot, and
/// blanks before it, do not save it
bool isDevice(const std::string& part)
{
    std::string head = part.substr(0, part.find('.'));
    head.erase(head.find_last_not_of(' ') + 1);
    std::transform(head.begin(), head.end(), head.begin(), [](unsigned char c) {
        return static_cast<char>(std::toupper(c));
    });
    if (head == "CON" || head == "PRN" || head == "AUX" || head == "NUL" || head == "CONIN$"
        || head == "CONOUT$") {
        return true;
    }
    return head.size() == 4 && (head.compare(0, 3, "COM") == 0 || head.compare(0, 3, "LPT") == 0)
        && head[3] >= '0' && head[3] <= '9';
}

bool isPlainPart(const std::string& part)
{
    // "a//b" and a folder's own "blobs/"
    if (part.empty()) {
        return true;
    }
    if (part.back() == '.' || part.back() == ' ' || isDevice(part)) {
        return false;
    }
    return std::none_of(part.begin(), part.end(), [](unsigned char c) {
        return c < 0x20 || c == ':';
    });
}

}  // namespace

bool Base::leavesItsFolder(const std::string& name)
{
    if (name.empty() || isSeparator(name.front())) {
        return true;
    }
    // "C:/a"; what follows a drive without one is relative to where the
    // program is in it, on Windows, and is refused there (isInnerName())
    if (name.size() > 2 && name[1] == ':' && isSeparator(name[2])
        && std::isalpha(static_cast<unsigned char>(name[0]))) {
        return true;
    }
    const auto parts = partsOf(name);
    return std::find(parts.begin(), parts.end(), "..") != parts.end();
}

bool Base::isInnerName(const std::string& name)
{
#ifdef _WIN32
    return isInnerNameEverywhere(name);
#else
    // Elsewhere a document may have a file with a colon or a control
    // character: attached files were once saved under their own name
    // ("photo 12:30.png")
    return !leavesItsFolder(name);
#endif
}

bool Base::isInnerNameEverywhere(const std::string& name)
{
    if (leavesItsFolder(name)) {
        return false;
    }
    const auto parts = partsOf(name);
    return std::all_of(parts.begin(), parts.end(), isPlainPart);
}

std::string Base::innerNameEverywhere(const std::string& name)
{
    std::string result;
    for (const auto& part : partsOf(name)) {
        if (!result.empty()) {
            result += '/';
        }
        result += isPlainPart(part) ? part : Base::Tools::portableFileName(part);
    }
    return result;
}

bool Base::liesInFolder(const std::string& folder, const std::string& path)
{
    namespace fs = boost::filesystem;
    boost::system::error_code failed;
    const fs::path root = fs::canonical(Base::FileInfo::stringToPath(folder), failed);
    if (failed) {
        return false;
    }
    const fs::path target = fs::weakly_canonical(Base::FileInfo::stringToPath(path), failed);
    if (failed) {
        return false;
    }
    const auto ends = std::mismatch(root.begin(), root.end(), target.begin(), target.end());
    return ends.first == root.end();
}
