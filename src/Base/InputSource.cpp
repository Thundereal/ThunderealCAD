/***************************************************************************
 *   Copyright (c) 2011 Jürgen Riegel <juergen.riegel@web.de>              *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/


#include "PreCompiled.h"

#include <algorithm>
#include <cctype>
#include <string>
#include <utility>

#include "Console.h"
#include "InputSource.h"
#include "XMLTools.h"
#include "XmlText.h"


XERCES_CPP_NAMESPACE_USE

using namespace Base;
using namespace std;


// ---------------------------------------------------------------------------
//  StdInputStream: Constructors and Destructor
// ---------------------------------------------------------------------------

/** Makes a text one that the parser reads, in place: a character that an XML has no room
 * for was written by a program that did not look, and the parser refuses the document
 * for it, with all that is in it (register 1608). A control character becomes a blank,
 * U+FFFE and U+FFFF the mark for such, and a byte that is no UTF-8 a question mark.
 *
 * Only where the text is UTF-8, by what it says at its beginning.
 */
struct StdInputStream::TextCodec
{
    /// The first bytes of a character whose others come with the next block
    std::string begun;
    /// What is read, for the warning
    std::string name;
    bool first {true};
    bool utf8 {true};
    bool said {false};

    static bool saysUtf8(const char* text, std::size_t size)
    {
        const std::string head(text, std::min<std::size_t>(size, 200));
        if (head.compare(0, 5, "<?xml") != 0 && head.compare(0, 8, "\xEF\xBB\xBF<?xml") != 0) {
            // None says so by saying nothing; UTF-16 has a zero or its own mark
            return head.empty()
                || (head.find('\0') == std::string::npos && head.compare(0, 2, "\xFF\xFE") != 0
                    && head.compare(0, 2, "\xFE\xFF") != 0);
        }
        std::string line = head.substr(0, head.find("?>"));
        std::transform(line.begin(), line.end(), line.begin(), [](unsigned char c) {
            return static_cast<char>(std::tolower(c));
        });
        return line.find("encoding") == std::string::npos
            || line.find("utf-8") != std::string::npos;
    }

    /// Gives how many of the bytes are for the parser: not a character's beginning
    std::size_t makeReadable(char* text, std::size_t size, bool last)
    {
        if (first) {
            first = false;
            utf8 = saysUtf8(text, size);
        }
        if (!utf8) {
            return size;
        }
        bool replaced = false;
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
                begun.assign(at, end);
                size = static_cast<std::size_t>(at - text);
                break;
            }
            if (!fitsXml(at, length)) {
                replaced = true;
                if (length == 3) {
                    at[2] = '\xBD';
                }
                else {
                    *at = length == 1 ? ' ' : '?';
                }
            }
            at += length ? length : 1;
        }
        if (replaced && !said) {
            said = true;
            Base::Console().warning("%s: a text in it has characters that no document can have. A "
                                    "blank or a mark stands for each\n", name.c_str());
        }
        return size;
    }
};

StdInputStream::StdInputStream(std::istream& Stream,
                               XERCES_CPP_NAMESPACE_QUALIFIER MemoryManager* const manager)
    : stream(Stream)
    , codec(new TextCodec)
{
    (void)manager;
}

void StdInputStream::setName(const std::string& name)
{
    codec->name = name;
}


StdInputStream::~StdInputStream() = default;


// ---------------------------------------------------------------------------
//  StdInputStream: Implementation of the input stream interface
// ---------------------------------------------------------------------------
XMLFilePos StdInputStream::curPos() const
{
    return static_cast<XMLFilePos>(stream.tellg());
}

XMLSize_t StdInputStream::readBytes(XMLByte* const toFill, const XMLSize_t maxToRead)
{
    //
    //  Read up to the maximum bytes requested. We return the number
    //  actually read.
    //
    // NOLINTNEXTLINE(cppcoreguidelines-pro-type-reinterpret-cast)
    char* const text = reinterpret_cast<char*>(toFill);
    std::size_t len = 0;
    // Nothing is the end of all: not for a block that has the beginning of a character
    // alone
    while (len == 0) {
        const std::string begun = std::exchange(codec->begun, {});
        std::copy(begun.begin(), begun.end(), text);
        stream.read(text + begun.size(), static_cast<std::streamsize>(maxToRead - begun.size()));
        const auto got = static_cast<std::size_t>(stream.gcount());
        if (begun.empty() && got == 0) {
            break;
        }
        len = codec->makeReadable(text, begun.size() + got, got == 0);
    }

    return static_cast<XMLSize_t>(len);
}


// ---------------------------------------------------------------------------
//  StdInputSource: Constructors and Destructor
// ---------------------------------------------------------------------------
StdInputSource::StdInputSource(std::istream& Stream,
                               const char* filePath,
                               XERCES_CPP_NAMESPACE_QUALIFIER MemoryManager* const manager)
    : InputSource(manager)
    , stream(Stream)
{
    // we have to set the file name in case an error occurs
    XStr tmpBuf(filePath);
    setSystemId(tmpBuf.unicodeForm());
}


StdInputSource::~StdInputSource() = default;


// ---------------------------------------------------------------------------
//  StdInputSource: InputSource interface implementation
// ---------------------------------------------------------------------------
BinInputStream* StdInputSource::makeStream() const
{
    StdInputStream* retStrm = new StdInputStream(stream /*, getMemoryManager()*/);
    retStrm->setName(StrX(getSystemId()).c_str());
    return retStrm;
}
