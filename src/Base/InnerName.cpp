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

namespace fs = boost::filesystem;

/// The path with its links followed, as far as it is there
bool follow(const std::string& path, std::string& real)
{
    boost::system::error_code failed;
    const fs::path found = fs::weakly_canonical(Base::FileInfo::stringToPath(path), failed);
    if (failed) {
        return false;
    }
    real = Base::FileInfo::pathToString(found);
    return true;
}

/// The path from the root and without dots, nothing asked of the disk
std::string asWritten(const std::string& path)
{
    boost::system::error_code failed;
    fs::path whole = Base::FileInfo::stringToPath(path);
    if (!whole.is_absolute()) {
        const fs::path here = fs::current_path(failed);
        if (!failed) {
            whole = here / whole;
        }
    }
    return Base::FileInfo::pathToString(whole.lexically_normal());
}

bool isSamePart(const std::string& a, const std::string& b)
{
#ifdef _WIN32
    return a.size() == b.size()
        && std::equal(a.begin(), a.end(), b.begin(), [](unsigned char x, unsigned char y) {
               return std::tolower(x) == std::tolower(y);
           });
#else
    return a == b;
#endif
}

/// Whether one path is the other or below it, part by part
bool isBelow(const std::string& folder, const std::string& path)
{
    auto parts = [](const std::string& whole) {
        auto all = partsOf(whole);
        // "/a/b/" and "/a/b/."
        while (!all.empty() && (all.back().empty() || all.back() == ".")) {
            all.pop_back();
        }
        return all;
    };
    const auto root = parts(folder);
    const auto target = parts(path);
    return root.size() <= target.size()
        && std::equal(root.begin(), root.end(), target.begin(), isSamePart);
}

/// Whether it is a link, a junction too. A file a service keeps elsewhere until
/// it is read is none: it is asked for by its name.
bool isLink(const std::string& path)
{
    boost::system::error_code failed;
    return fs::symlink_status(Base::FileInfo::stringToPath(path), failed).type()
        == fs::symlink_file;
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
    std::string root;
    std::string target;
    if (follow(folder, root) && follow(path, target)) {
        return isBelow(root, target);
    }
    return isBelow(asWritten(folder), asWritten(path));
}

Base::InnerFolder::InnerFolder(std::string folder, Follow follow)
    : _folder(std::move(folder))
    , _follow(follow ? std::move(follow) : Follow(::follow))
{}

bool Base::InnerFolder::has(const std::string& name)
{
    const auto parts = partsOf(name);
    std::string at = _folder;
    for (std::size_t i = 0; i < parts.size(); ++i) {
        if (parts[i].empty() || parts[i] == ".") {
            continue;
        }
        if (parts[i] == "..") {
            return false;
        }
        at += '/' + parts[i];
        const bool last = i + 1 == parts.size();
        if (!last) {
            const auto known = _looked.find(at);
            if (known != _looked.end()) {
                if (!known->second) {
                    return false;
                }
                continue;
            }
        }
        const bool in = !isLink(at) || !leadsOut(at);
        if (!last) {
            _looked.emplace(at, in);
        }
        if (!in) {
            return false;
        }
    }
    return true;
}

bool Base::InnerFolder::leadsOut(const std::string& link)
{
    if (!_asked) {
        _asked = true;
        if (!_follow(_folder, _real)) {
            _real.clear();
        }
    }
    std::string target;
    // (one to something not there is given back as it is, still a link)
    if (!_real.empty() && _follow(link, target) && !isLink(target)) {
        return !isBelow(_real, target);
    }
    // What the link itself says, where the system cannot follow it. One that
    // does not say it either leads nowhere anything could be read from.
    boost::system::error_code failed;
    const fs::path at = Base::FileInfo::stringToPath(link);
    const fs::path said = fs::read_symlink(at, failed);
    if (failed || said.empty()) {
        return true;
    }
    target = asWritten(Base::FileInfo::pathToString(
        said.is_absolute() ? said : at.parent_path() / said));
    return !isBelow(asWritten(_folder), target) && (_real.empty() || !isBelow(_real, target));
}
