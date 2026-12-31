// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <algorithm>
#include <cctype>

#include "XmlText.h"

namespace
{
thread_local std::size_t replaced = 0;
}

std::size_t Base::utf8Character(const char* at, const char* end, bool* cut)
{
    const auto byte = [](const char* c) { return static_cast<unsigned char>(*c); };
    if (cut) {
        *cut = false;
    }
    if (at == end) {
        return 0;
    }
    const unsigned char lead = byte(at);
    if (lead < 0x80) {
        return 1;
    }
    // The second byte has bounds of its own behind some: no longer form than is
    // needed, no half of a pair of UTF-16, nothing past the last character
    std::size_t length = 0;
    unsigned char low = 0x80;
    unsigned char high = 0xBF;
    if (lead >= 0xC2 && lead <= 0xDF) {
        length = 2;
    }
    else if (lead >= 0xE0 && lead <= 0xEF) {
        length = 3;
        low = lead == 0xE0 ? 0xA0 : low;
        high = lead == 0xED ? 0x9F : high;
    }
    else if (lead >= 0xF0 && lead <= 0xF4) {
        length = 4;
        low = lead == 0xF0 ? 0x90 : low;
        high = lead == 0xF4 ? 0x8F : high;
    }
    for (std::size_t i = 1; i < length; ++i) {
        if (at + i == end) {
            if (cut) {
                *cut = true;
            }
            return 0;
        }
        const unsigned char next = byte(at + i);
        if (next < low || next > high) {
            return 0;
        }
        low = 0x80;
        high = 0xBF;
    }
    return length;
}

bool Base::fitsXml(const char* at, std::size_t length)
{
    if (length == 1) {
        const auto byte = static_cast<unsigned char>(*at);
        return byte >= 0x20 || byte == '\t' || byte == '\n' || byte == '\r';
    }
    // U+FFFE and U+FFFF
    return length != 0
        && !(length == 3 && at[0] == '\xEF' && at[1] == '\xBF'
             && (at[2] == '\xBE' || at[2] == '\xBF'));
}

const char* Base::inPlaceOf(const char* at)
{
    ++replaced;
    return *at == '\v' || *at == '\f' ? "\n" : "\xEF\xBF\xBD";
}

std::size_t Base::replacedInXml()
{
    return replaced;
}

std::string Base::fittingXml(const std::string& text)
{
    std::string fitting;
    fitting.reserve(text.size());
    const char* const end = text.data() + text.size();
    for (const char* at = text.data(); at != end;) {
        const std::size_t length = utf8Character(at, end);
        if (fitsXml(at, length)) {
            fitting.append(at, length);
        }
        else {
            fitting += inPlaceOf(at);
        }
        at += length ? length : 1;
    }
    return fitting;
}

bool Base::saysUtf8(const char* text, std::size_t size)
{
    const std::string head(text, std::min<std::size_t>(size, 200));
    if (head.compare(0, 5, "<?xml") != 0 && head.compare(0, 8, "\xEF\xBB\xBF<?xml") != 0) {
        // None says so by saying nothing; UTF-16 has a zero or its own mark
        return head.find('\0') == std::string::npos && head.compare(0, 2, "\xFF\xFE") != 0
            && head.compare(0, 2, "\xFE\xFF") != 0;
    }
    std::string line = head.substr(0, head.find("?>"));
    std::transform(line.begin(), line.end(), line.begin(), [](unsigned char c) {
        return static_cast<char>(std::tolower(c));
    });
    return line.find("encoding") == std::string::npos || line.find("utf-8") != std::string::npos;
}

bool Base::makeReadable(char* text, std::size_t& size, bool last)
{
    bool changed = false;
    char* const end = text + size;
    for (char* at = text; at != end;) {
        const auto byte = static_cast<unsigned char>(*at);
        if (byte >= 0x20 && byte < 0x80) {
            ++at;
            continue;
        }
        bool cut = false;
        const std::size_t length = utf8Character(at, end, &cut);
        if (cut && !last) {
            size = static_cast<std::size_t>(at - text);
            break;
        }
        if (!fitsXml(at, length)) {
            changed = true;
            if (length == 3) {
                at[2] = '\xBD';
            }
            else {
                *at = length == 1 ? ' ' : '?';
            }
        }
        at += length ? length : 1;
    }
    return changed;
}
