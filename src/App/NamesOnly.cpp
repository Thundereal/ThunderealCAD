// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#ifndef _PreComp_
# include <cctype>
# include <cstring>
#endif

#include "NamesOnly.h"

namespace
{

bool isSeparator(char c)
{
    return c == '/' || c == '\\';
}

/// A character of a word: a path does not begin right behind one ("km/h",
/// "and/or", "a/b"), a second slash of an address neither
bool inWord(char c)
{
    const auto u = static_cast<unsigned char>(c);
    return std::isalnum(u) || u >= 0x80 || std::strchr("_.-~%)]/\\", c) != nullptr;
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

/// The value of an attribute that is one path
std::string nameOf(const std::string& path)
{
    const size_t at = path.find_last_of("/\\");
    return at == std::string::npos ? path : path.substr(at + 1);
}

}  // namespace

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

std::string App::xmlWithoutFolders(const std::string& xml, bool sameLength)
{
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
