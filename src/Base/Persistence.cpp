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

#ifndef _PreComp_
#include <cassert>
#endif
#include <cstring>

#include "Exception.h"
#include "Reader.h"
#include "Writer.h"

/// Here the FreeCAD includes sorted by Base,App,Gui......
#include "Persistence.h"
#include "XmlText.h"

namespace
{
/// How many entries have bytes that are still to be read
std::atomic<int> laterEntries {0};
}  // namespace

void Base::StoredEntry::setLater(std::function<Fetched(StoredEntry&)> how)
{
    std::lock_guard<std::recursive_mutex> guard(mutex);
    laterEntries += (how ? 1 : 0) - (later ? 1 : 0);
    later = std::move(how);
}

bool Base::StoredEntry::isRefused() const
{
    std::lock_guard<std::recursive_mutex> guard(mutex);
    return static_cast<bool>(later);
}

bool Base::StoredEntry::fetch() const
{
    // No lock but the entry's own is taken in here
    std::lock_guard<std::recursive_mutex> guard(mutex);
    if (!later) {
        return !gone;
    }
    auto self = const_cast<StoredEntry*>(this);
    const Fetched got = later(*self);
    if (got == Fetched::Refused) {
        return false;
    }
    self->gone = got == Fetched::Gone;
    self->setLater({});
    return !gone;
}

bool Base::StoredEntry::anyLater()
{
    return laterEntries > 0;
}

Base::StoredEntry::~StoredEntry()
{
    setLater({});
}


using namespace Base;

TYPESYSTEM_SOURCE_ABSTRACT(Base::Persistence, Base::BaseClass)


//**************************************************************************
// Construction/Destruction


//**************************************************************************
// separator for other implementation aspects

unsigned int Persistence::getMemSize() const
{
    // you have to implement this method in all descending classes!
    assert(0);
    return 0;
}

void Persistence::Save(Writer& /*writer*/) const
{
    // you have to implement this method in all descending classes!
    assert(0);
}

void Persistence::Restore(XMLReader& /*reader*/)
{
    // you have to implement this method in all descending classes!
    assert(0);
}

void Persistence::SaveDocFile(Writer& /*writer*/) const
{}

void Persistence::RestoreDocFile(Reader& /*reader*/)
{}

std::string Persistence::encodeAttribute(const std::string& str)
{
    std::string tmp;
    tmp.reserve(str.size());
    const char* const end = str.data() + str.size();
    for (const char* at = str.data(); at != end;) {
        const std::size_t length = utf8Character(at, end);
        const char* const one = fitsXml(at, length) ? at : inPlaceOf(at);
        const std::size_t size = one == at ? length : std::strlen(one);
        at += length ? length : 1;
        switch (*one) {
            case '<':
                tmp += "&lt;";
                break;
            case '\"':
                tmp += "&quot;";
                break;
            case '\'':
                tmp += "&apos;";
                break;
            case '&':
                tmp += "&amp;";
                break;
            case '>':
                tmp += "&gt;";
                break;
            case '\r':
                tmp += "&#13;";
                break;
            case '\n':
                tmp += "&#10;";
                break;
            case '\t':
                tmp += "&#9;";
                break;
            default:
                tmp.append(one, size);
        }
    }

    return tmp;
}

void Persistence::dumpToStream(std::ostream& stream, int compression)
{
    // we need to close the zipstream to get a good result, the only way to do this is to delete the
    // ZipWriter. Hence the scope...
    {
        // create the writer
        Base::ZipWriter writer(stream);
        writer.setLevel(compression);
        writer.putNextEntry("Persistence.xml");
        writer.setMode("BinaryBrep");

        // save the content (we need to encapsulate it with xml tags to be able to read single
        // element xmls like happen for properties)
        writer.Stream() << "<Content>" << std::endl;
        Save(writer);
        writer.Stream() << "</Content>";
        writer.writeFiles();
    }
}

void Persistence::restoreFromStream(std::istream& stream)
{
    zipios::ZipInputStream zipstream(stream);
    Base::ZipReader zreader(zipstream,std::string("<stream>"));
    Base::XMLReader reader(zreader);

    if (!reader.isValid()) {
        THROWM(Base::ValueError, "Unable to construct reader")
    }

    reader.readElement("Content");
    Restore(reader);
    reader.readFiles();
    restoreFinished();
}
