// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <cstring>
#include <vector>

#include "UnreadPiece.h"

namespace
{

/// A tag of an XML text, from `<` to behind its `>`
struct Tag
{
    std::size_t begin {0};
    std::size_t end {0};
    std::string element;
    bool closing {false};
    bool closed {false};  ///< `<.../>`
};

/// The next tag from `at` on, past comments, character data and declarations.
/// False at the end of the text, or where it is cut off
bool nextTag(const std::string& xml, std::size_t at, Tag& tag)
{
    const auto past = [&xml](std::size_t from, const char* end) {
        const std::size_t found = xml.find(end, from);
        return found == std::string::npos ? found : found + std::strlen(end);
    };
    while ((at = xml.find('<', at)) != std::string::npos) {
        if (xml.compare(at, 4, "<!--") == 0) {
            at = past(at + 4, "-->");
        }
        else if (xml.compare(at, 9, "<![CDATA[") == 0) {
            at = past(at + 9, "]]>");
        }
        else if (xml.compare(at, 2, "<?") == 0) {
            at = past(at + 2, "?>");
        }
        else if (xml.compare(at, 2, "<!") == 0) {
            at = past(at + 2, ">");
        }
        else {
            tag = {};
            tag.begin = at++;
            if (at < xml.size() && xml[at] == '/') {
                tag.closing = true;
                ++at;
            }
            const std::size_t name = at;
            while (at < xml.size() && !std::strchr(" \t\r\n/>", xml[at])) {
                ++at;
            }
            tag.element = xml.substr(name, at - name);
            // A value may have a `>` in it
            for (char quote = 0; at < xml.size(); ++at) {
                if (quote) {
                    quote = xml[at] == quote ? 0 : quote;
                }
                else if (xml[at] == '"' || xml[at] == '\'') {
                    quote = xml[at];
                }
                else if (xml[at] == '>') {
                    tag.closed = xml[at - 1] == '/';
                    tag.end = at + 1;
                    return true;
                }
            }
            return false;
        }
        if (at == std::string::npos) {
            return false;
        }
    }
    return false;
}

/// The value of `attribute` as it is written, escapes and all; empty where the tag
/// has none
std::string valueOf(const std::string& xml, const Tag& tag, const std::string& attribute)
{
    std::size_t at = tag.begin + 1 + tag.element.size();
    while (at < tag.end) {
        at = xml.find_first_not_of(" \t\r\n", at);
        const std::size_t equals = xml.find('=', at);
        if (equals == std::string::npos || equals >= tag.end) {
            break;
        }
        std::string name = xml.substr(at, equals - at);
        name.erase(name.find_last_not_of(" \t\r\n") + 1);
        const std::size_t open = xml.find_first_of("\"'", equals);
        if (open == std::string::npos || open >= tag.end) {
            break;
        }
        const std::size_t close = xml.find(xml[open], open + 1);
        if (close == std::string::npos || close >= tag.end) {
            break;
        }
        if (name == attribute) {
            return xml.substr(open + 1, close - open - 1);
        }
        at = close + 1;
    }
    return {};
}

/// Whether it has `attribute` with this value, one that needs no escape: the names
/// of objects and of properties are identifiers
bool has(const std::string& xml, const Tag& tag, const char* attribute, const std::string& value)
{
    return !value.empty() && valueOf(xml, tag, attribute) == value;
}

}  // namespace

bool App::unreadPiece(const std::string& xml, const std::string& object,
                      const std::string& property, std::string& piece)
{
    struct Open
    {
        std::string element;
        bool wanted;  ///< it, and all it is in as far as that says anything
    };
    std::vector<Open> open;
    Tag tag;
    for (std::size_t at = 0; nextTag(xml, at, tag); at = tag.end) {
        if (tag.closing) {
            if (open.empty() || open.back().element != tag.element) {
                return false;  // no whole XML
            }
            open.pop_back();
            continue;
        }
        const std::string in = open.empty() ? std::string() : open.back().element;
        const bool wantedIn = !open.empty() && open.back().wanted;
        bool wanted = false;
        if (tag.element == "Object") {
            wanted = !object.empty() && has(xml, tag, "name", object);
        }
        else if (tag.element == "Document") {
            wanted = object.empty() && open.empty();
        }
        else if (tag.element == "Properties") {
            wanted = wantedIn && in == (object.empty() ? "Document" : "Object");
        }
        else if (tag.element == "Property" && wantedIn && in == "Properties"
                 && has(xml, tag, "name", property)) {
            if (tag.closed) {
                piece.clear();
                return true;
            }
            // Its end: that of no property a value has inside
            const std::size_t begin = tag.end;
            Tag inner;
            int depth = 1;
            for (std::size_t from = begin; nextTag(xml, from, inner); from = inner.end) {
                if (inner.element != "Property" || inner.closed) {
                    continue;
                }
                depth += inner.closing ? -1 : 1;
                if (depth == 0) {
                    piece = xml.substr(begin, inner.begin - begin);
                    return true;
                }
            }
            return false;
        }
        if (!tag.closed) {
            open.push_back({tag.element, wanted});
        }
    }
    return false;
}

bool App::namesAFile(const std::string& piece)
{
    Tag tag;
    for (std::size_t at = 0; nextTag(piece, at, tag); at = tag.end) {
        // An empty one names none
        if (!tag.closing
            && (!valueOf(piece, tag, "file").empty() || !valueOf(piece, tag, "hash").empty())) {
            return true;
        }
    }
    return false;
}
