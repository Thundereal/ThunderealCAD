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
#include <string>
#include <utility>

#include <QCoreApplication>
#include <QString>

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

/** Hands the parser a text that it reads (Base::makeReadable()), and says so where it had
 * to be changed for that (register 1608). Only where the text is UTF-8, by what it says at
 * its beginning.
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

    /// Gives how many of the bytes are for the parser: not a character's beginning
    std::size_t blockForParser(char* text, std::size_t size, bool last)
    {
        if (first) {
            first = false;
            utf8 = Base::saysUtf8(text, size);
        }
        if (!utf8) {
            return size;
        }
        const std::size_t all = size;
        const bool replaced = Base::makeReadable(text, size, last);
        begun.assign(text + size, text + all);
        if (replaced && !said) {
            said = true;
            const QString what = QCoreApplication::translate(
                "App",
                QT_TRANSLATE_NOOP("App", "%1: a text in it has characters that no document can "
                                         "have. A blank or a mark stands for each."));
            Base::Console().translatedUserWarning(
                name, "%s\n", what.arg(QString::fromStdString(name)).toUtf8().constData());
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
        // A parser that asks for less than a character gets what there is
        len = codec->blockForParser(text, begun.size() + got, got == 0 || maxToRead < 8);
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
