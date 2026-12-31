// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <cctype>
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

}  // namespace

void App::findUnreadPieces(const std::string& xml, UnreadPieces& wanted)
{
    struct Open
    {
        std::string element;
        /// Whose properties are right in it, where it is an object or the document
        bool holds {false};
        std::string object;
    };
    std::vector<Open> open;
    std::size_t left = wanted.size();
    Tag tag;
    for (std::size_t at = 0; left && nextTag(xml, at, tag); at = tag.end) {
        if (tag.closing) {
            if (open.empty() || open.back().element != tag.element) {
                return;  // no whole XML
            }
            open.pop_back();
            continue;
        }
        Open here {tag.element, false, {}};
        if (tag.element == "Object") {
            here.object = valueOf(xml, tag, "name");
            here.holds = !here.object.empty();
        }
        else if (tag.element == "Document") {
            here.holds = open.empty();
        }
        else if (tag.element == "Properties" && !open.empty() && open.back().holds) {
            here = open.back();
            here.element = tag.element;
        }
        else if (tag.element == "Property" && !open.empty() && open.back().holds
                 && open.back().element == "Properties") {
            const auto found = wanted.find({open.back().object, valueOf(xml, tag, "name")});
            const bool asked = found != wanted.end() && !found->second.found;
            UnreadPiece piece {true, asked ? valueOf(xml, tag, "type") : std::string(), {}};
            if (!tag.closed) {
                // Its end: that of no property a value has inside
                const std::size_t begin = tag.end;
                Tag inner;
                int depth = 1;
                std::size_t from = begin;
                for (; depth && nextTag(xml, from, inner); from = inner.end) {
                    if (inner.element == "Property" && !inner.closed) {
                        depth += inner.closing ? -1 : 1;
                    }
                }
                if (depth) {
                    return;  // cut off in it
                }
                if (asked) {
                    piece.text = xml.substr(begin, inner.begin - begin);
                }
                tag.end = inner.end;
            }
            if (asked) {
                found->second = std::move(piece);
                --left;
            }
            continue;
        }
        if (!tag.closed) {
            open.push_back(std::move(here));
        }
    }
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

bool App::leansOnStrings(const std::string& piece)
{
    for (std::size_t at = piece.find('#'); at != std::string::npos; at = piece.find('#', at + 1)) {
        // Not `&#10;`, a character
        if (at + 1 < piece.size() && std::isxdigit(static_cast<unsigned char>(piece[at + 1]))
            && (at == 0 || piece[at - 1] != '&')) {
            return true;
        }
    }
    return false;
}
