// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
# include <cctype>
# include <cstring>
#endif

#include <boost/crc.hpp>

#include <QDir>
#include <QFileInfo>

#include <nlohmann/json.hpp>

#include <Base/Exception.h>
#include <Base/Persistence.h>

#include "FileHistory.h"
#include "NamesOnly.h"

namespace
{

bool isSeparator(char c)
{
    return c == '/' || c == '\\';
}

/// A character of a word: a path does not begin right behind one ("km/h",
/// "and/or", "a/b", "C++/x"), a second slash of an address neither
bool inWord(char c)
{
    const auto u = static_cast<unsigned char>(c);
    return std::isalnum(u) || u >= 0x80 || std::strchr("_.-~%)]+#/\\", c) != nullptr;
}

/// A character a file's name may start with
bool startsName(char c)
{
    const auto u = static_cast<unsigned char>(c);
    return c != 0 && (std::isalnum(u) || u >= 0x80 || std::strchr("_.-~$@#+(){}[]!%", c));
}

/// Where the path that starts at `at` has its first name, 0 for no path
size_t firstName(const std::string& s, size_t at)
{
    const size_t n = s.size();
    auto after = [&](size_t i) {   // past the separators from i, twice as many in JSON
        while (i < n && isSeparator(s[i]))
            ++i;
        return i < n && startsName(s[i]) ? i : 0;
    };
    if (at > 0 && inWord(s[at - 1]))
        return 0;
    if (s.compare(at, 7, "file://") == 0)
        return after(at + 7);
    // ... "/x", but not "//x", what an address goes on with
    if (s[at] == '/')
        return at + 1 < n && startsName(s[at + 1]) ? at + 1 : 0;
    if (s[at] == '~' && at + 1 < n && s[at + 1] == '/')
        return after(at + 1);
    if (s[at] == '\\' && at + 1 < n && s[at + 1] == '\\')
        return after(at);
    if (std::isalpha(static_cast<unsigned char>(s[at])) && at + 2 < n && s[at + 1] == ':'
            && isSeparator(s[at + 2]))
        return after(at + 2);
    return 0;
}

/// Whether [from, to) looks like a file's name, extension and all
bool isFileName(const std::string& s, size_t from, size_t to)
{
    while (to > from && std::strchr(",;:.)", s[to - 1]))
        --to;
    size_t letters = 0, i = to;
    for (; i > from && std::isalnum(static_cast<unsigned char>(s[i - 1])); --i)
        letters += std::isalpha(static_cast<unsigned char>(s[i - 1])) ? 1 : 0;
    return i > from && s[i - 1] == '.' && i - 1 > from && letters > 0 && to - i <= 8;
}

/// Behind the last separator of the path whose first name is at `name`
size_t lastName(const std::string& s, size_t name)
{
    size_t last = name;
    for (size_t i = name; i < s.size(); ++i) {
        const char c = s[i];
        if (isSeparator(c)) {
            // An escaped quote or line end of JSON ends it as they do
            if (c == '\\' && i + 1 < s.size() && std::strchr("\"n", s[i + 1])
                    && (s[i + 1] == '"' || i + 2 >= s.size()
                        || !std::isalnum(static_cast<unsigned char>(s[i + 2]))))
                break;
            if (i + 1 < s.size() && !isSeparator(s[i + 1]))
                last = i + 1;
            continue;
        }
        if (std::strchr("\"'<>|*?\n\r\t", c))
            break;
        if (c == '&' && s.compare(i, 5, "&amp;") != 0)
            break;   // XML's quote or bracket
        if (c == ':' && i + 1 < s.size() && s[i + 1] == ' ')
            break;
        if (c == ' ' && isFileName(s, last, i))
            break;
    }
    return last;
}

/// A PNG as long as it was, its text `Thumb::URI` gone
std::string pictureWithoutPlace(const std::string& png)
{
    static const std::string key("Thumb::URI\0", 11);
    auto number = [&png](size_t at) {
        size_t n = 0;
        for (size_t i = at; i < at + 4; ++i)
            n = n << 8 | static_cast<unsigned char>(png[i]);
        return n;
    };
    std::string out = png;
    // Each part: its length, its kind, what it holds, and a checksum of the two
    for (size_t at = 8; at + 12 <= png.size();) {
        const size_t size = number(at);
        if (size > png.size() - at - 12)
            break;
        const std::string kind = png.substr(at + 4, 4);
        if ((kind == "tEXt" || kind == "zTXt" || kind == "iTXt")
                && png.compare(at + 8, key.size(), key) == 0) {
            // Of a private kind, which a reader passes over
            out.replace(at + 4, 4, "fcSp");
            out.replace(at + 8, size, size, '\0');
            boost::crc_32_type sum;
            sum.process_bytes(out.data() + at + 4, size + 4);
            for (int i = 0; i < 4; ++i)
                out[at + 8 + size + i] = static_cast<char>(sum.checksum() >> (24 - 8 * i));
        }
        at += size + 12;
    }
    return out;
}

/// The value of an attribute that is one path
std::string nameOf(const std::string& path)
{
    const size_t at = path.find_last_of("/\\");
    return at == std::string::npos ? path : path.substr(at + 1);
}

/// Whether `path` is a full one, of Unix or of Windows, on either
bool isFull(const std::string& path)
{
    return !path.empty()
        && (path[0] == '/' || path[0] == '\\'
            || (path.size() > 2 && std::isalpha(static_cast<unsigned char>(path[0]))
                && path[1] == ':' && isSeparator(path[2])));
}

/// The place of `path`, a full one, from the folder of `file`: false where it is
/// neither in that folder nor below it
bool placeInFolder(const std::string& path, const std::string& file, std::string& place)
{
    const QString full = QString::fromUtf8(path.c_str());
    if (file.empty() || !QDir::isAbsolutePath(full))
        return false;
    // Spelt as the file is, and both by what they are: one of the two
    // may go through a link (/var, /private/var)
    const std::string canonical = App::FileHistory::canonicalPath(path);
    const std::string home = App::FileHistory::canonicalPath(file);
    const std::pair<QString, QString> spelt[] = {
        {full, QString::fromUtf8(file.c_str())},
        {QString::fromUtf8(canonical.c_str()), QString::fromUtf8(home.c_str())}};
    for (const auto& [to, from] : spelt) {
        const QDir folder = QFileInfo(from).absoluteDir();
        const QString rel = QDir::cleanPath(folder.relativeFilePath(to));
        if (!QDir::isAbsolutePath(rel) && rel != QStringLiteral("..")
                && !rel.startsWith(QStringLiteral("../"))) {
            place = rel.toUtf8().constData();
            return true;
        }
    }
    return false;
}

const std::string linkStart("<XLink file=\"");

/// What an attribute says; empty where it says a character by its number
std::string decoded(const std::string& text)
{
    static const std::pair<const char*, char> names[] = {
        {"&amp;", '&'}, {"&lt;", '<'}, {"&gt;", '>'}, {"&quot;", '"'}, {"&apos;", '\''}};
    std::string out;
    for (size_t i = 0; i < text.size();) {
        if (text[i] != '&') {
            out += text[i++];
            continue;
        }
        bool known = false;
        for (const auto& n : names) {
            if (text.compare(i, std::strlen(n.first), n.first) == 0) {
                out += n.second;
                i += std::strlen(n.first);
                known = true;
                break;
            }
        }
        if (!known)
            return {};
    }
    return out;
}

/// What follows `key` in `rest`, up to the quote that ends it
std::string saidBy(const std::string& rest, const char* key)
{
    const size_t at = rest.find(key);
    if (at == std::string::npos)
        return {};
    const size_t from = at + std::strlen(key);
    const size_t end = rest.find('"', from);
    return end == std::string::npos ? std::string() : rest.substr(from, end - from);
}

/// The links of `xml` as App::xmlWithoutFolders() says them
std::string linksByPlace(const std::string& xml, bool sameLength, const std::string& file)
{
    std::string out;
    size_t done = 0;
    for (size_t at = 0; (at = xml.find(linkStart, at)) != std::string::npos;) {
        const size_t from = at + linkStart.size();
        const size_t end = xml.find('"', from);
        const size_t close = xml.find('>', from);
        if (end == std::string::npos || close == std::string::npos)
            break;
        at = end + 1;
        const std::string was = xml.substr(from, end - from);
        const std::string rest = xml.substr(at, close - at);
        std::string is = was;
        // Absolute and Canonical are the user's choice of a full path, which
        // a save leaves too
        const std::string mode = saidBy(rest, " resolve=\"");
        const std::string full = decoded(was);
        if (!file.empty() && mode != "Absolute" && mode != "Canonical" && isFull(was)
                && QDir::isAbsolutePath(QString::fromUtf8(full.c_str()))) {
            try {
                // Word for word what the document's save writes
                const std::string way = App::linkPathSavedIn(full, file, mode);
                if (!way.empty() && !QDir::isAbsolutePath(QString::fromUtf8(way.c_str())))
                    is = Base::Persistence::encodeAttribute(way);
            }
            catch (const Base::Exception&) {
            }
            // A way longer than the path has no room in a value that is to
            // stay as long as it was
            if (sameLength && is.size() > was.size())
                is = was;
        }
        // The spaces of one that went before go where they need not stay
        size_t next = at;
        while (!sameLength && next + 1 < xml.size() && xml[next] == ' ' && xml[next + 1] == ' ')
            ++next;
        if (is == was && next == at)
            continue;
        out.append(xml, done, from - done);
        out += is + '"';
        if (sameLength)
            out.append(was.size() - is.size(), ' ');
        done = next;
    }
    if (done == 0)
        return xml;
    out.append(xml, done, std::string::npos);
    return out;
}

/// The strings of `j`, what the member `key` of a record says, as
/// rowWithoutFolders() says them
void cleanJson(nlohmann::ordered_json& j, const std::string& key, const std::string& file)
{
    if (j.is_object()) {
        for (auto it = j.begin(); it != j.end(); ++it)
            cleanJson(it.value(), it.key(), file);
    }
    else if (j.is_array()) {
        for (auto& e : j)
            cleanJson(e, key, file);
    }
    else if (j.is_string() && key != "branch") {
        const auto was = j.get<std::string>();
        if (key == "our_file" || key == "write_to" || key == "changed")
            j = App::placeFrom(was, file);
        else if (key == "relative") {
            // A place in their folder; one outside goes by way of this computer's
            if (isFull(was) || was.compare(0, 3, "../") == 0)
                j = nameOf(was);
        }
        else
            j = App::withoutFolders(was);
    }
}

}  // namespace

std::string App::placeFrom(const std::string& path, const std::string& file)
{
    if (!isFull(path))
        return path;
    const QString full = QString::fromUtf8(path.c_str());
    if (!QDir::isAbsolutePath(full))
        return nameOf(path);   // a full path of Windows, on Unix
    std::string place;
    if (placeInFolder(path, file, place))
        return place;
    const QFileInfo info(full);
    if (info.exists() || info.absoluteDir().exists())
        return path;
    return nameOf(path);
}

std::string App::rowWithoutFolders(const std::string& text, const std::string& file)
{
    const std::string plain = withoutFolders(text);
    if (plain == text || text.empty() || text[0] != '{')
        return plain;
    auto j = nlohmann::ordered_json::parse(text, nullptr, false);
    if (!j.is_object())
        return plain;
    cleanJson(j, std::string(), file);
    try {
        return j.dump();
    }
    catch (const std::exception&) {   // text that is no UTF-8
        return plain;
    }
}

std::string App::withoutFolders(const std::string& text)
{
    if (text.find_first_of("/\\") == std::string::npos)
        return text;
    std::string out;
    out.reserve(text.size());
    for (size_t i = 0; i < text.size();) {
        if (const size_t name = firstName(text, i)) {
            const size_t last = lastName(text, name);
            // "/x" alone is in no folder, and may be an option or a command
            if (last > name || !(text[i] == '/' && name == i + 1)) {
                i = last;
                // Its name as it is, whatever is in it
                while (i < text.size() && !std::strchr(" \"'<>|*?&\n\r\t", text[i]))
                    out += text[i++];
                continue;
            }
        }
        out += text[i++];
    }
    return out;
}

std::string App::xmlLinksMoved(const std::string& xml, const std::string& from,
                               const std::string& to)
{
    if (from.empty() || to.empty())
        return xml;
    std::string out;
    size_t done = 0;
    for (size_t at = 0; (at = xml.find(linkStart, at)) != std::string::npos;) {
        const size_t begin = at + linkStart.size();
        const size_t end = xml.find('"', begin);
        const size_t close = xml.find('>', begin);
        if (end == std::string::npos || close == std::string::npos)
            break;
        at = end + 1;
        const std::string was = xml.substr(begin, end - begin);
        const std::string mode = saidBy(xml.substr(at, close - at), " resolve=\"");
        const std::string way = decoded(was);
        // None: a pin or a live branch of the document's own file. A full
        // path is the same from anywhere, and what 1023 says by its place
        if (way.empty() || isFull(way) || way.find("://") != std::string::npos
                || mode == "Absolute" || mode == "Canonical")
            continue;
        std::string is;
        try {
            is = Base::Persistence::encodeAttribute(App::linkPathMoved(way, from, to, mode));
        }
        catch (const Base::Exception&) {
            continue;
        }
        if (is == was)
            continue;
        out.append(xml, done, begin - done);
        out += is;
        done = end;
    }
    if (done == 0)
        return xml;
    out.append(xml, done, std::string::npos);
    return out;
}

std::vector<std::string> App::linkFilesOf(const std::string& xml)
{
    std::vector<std::string> files;
    for (size_t at = 0; (at = xml.find(linkStart, at)) != std::string::npos;) {
        at += linkStart.size();
        const size_t end = xml.find('"', at);
        if (end == std::string::npos)
            break;
        files.push_back(xml.substr(at, end - at));
        at = end + 1;
    }
    return files;
}

bool App::hasFullLink(const std::string& xml)
{
    for (size_t at = 0; (at = xml.find(linkStart, at)) != std::string::npos;) {
        at += linkStart.size();
        if (isFull(xml.substr(at, 3)))
            return true;
    }
    return false;
}

std::string App::xmlWithoutFolders(const std::string& given, bool sameLength,
                                   const std::string& file)
{
    if (given.compare(0, 8, "\x89PNG\r\n\x1a\n") == 0)
        return pictureWithoutPlace(given);
    const bool links = given.find(linkStart) != std::string::npos;
    const std::string placed = links ? linksByPlace(given, sameLength, file) : std::string();
    const std::string& xml = links ? placed : given;
    static const struct {
        const char* start;
        bool path;
    } attributes[] = {{" original=\"", true}, {" Error=\"", false}};
    if (xml.find(attributes[0].start) == std::string::npos
            && xml.find(attributes[1].start) == std::string::npos)
        return xml;
    std::string out;
    size_t done = 0;
    for (size_t at = 0; (at = xml.find('"', at)) != std::string::npos;) {
        bool path = false, found = false;
        for (const auto& a : attributes) {
            const size_t n = std::strlen(a.start);
            if (at + 1 >= n && xml.compare(at + 1 - n, n, a.start) == 0) {
                path = a.path;
                found = true;
            }
        }
        const size_t end = found ? xml.find('"', at + 1) : std::string::npos;
        if (!found || end == std::string::npos) {
            ++at;
            continue;
        }
        const std::string was = xml.substr(at + 1, end - at - 1);
        const std::string is = path ? nameOf(was) : withoutFolders(was);
        size_t next = end + 1;
        // Of one written so by an earlier save the spaces go
        size_t spaces = next;
        while (spaces < xml.size() && xml[spaces] == ' ')
            ++spaces;
        const bool padded = path && spaces < xml.size() && xml[spaces] == '/' && spaces > next;
        if (is != was || (padded && !sameLength)) {
            out.append(xml, done, at + 1 - done);
            out += is;
            const std::string fill(sameLength ? was.size() - is.size() : 0, ' ');
            // Behind the attribute, or within a message
            out += path ? '"' + fill : fill + '"';
            done = padded && !sameLength ? spaces : next;
        }
        at = next;
    }
    if (done == 0)
        return xml;
    out.append(xml, done, std::string::npos);
    return out;
}
