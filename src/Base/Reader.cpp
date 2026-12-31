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
#include <map>
#include <memory>
#include <sstream>
#include <string_view>
#include <unordered_set>
#include <xercesc/sax2/XMLReaderFactory.hpp>
#endif

#include <array>
#include <atomic>
#include <algorithm>
#include <vector>
#include <iterator>
#include <stdexcept>
#include <cstdint>
#include <functional>
#include <locale>
#include <mutex>
#include <utility>

#include <QCryptographicHash>
#include <zlib.h>
#include <boost/ref.hpp>
#include <boost/algorithm/string/predicate.hpp>

#include "Reader.h"
#include "InnerName.h"
#include "Base64.h"
#include "Base64Filter.h"
#include "Console.h"
#include "InputSource.h"
#include "Persistence.h"
#include "ProgramVersion.h"
#include "Sequencer.h"
#include "Stream.h"
#include "StringUtils.h"
#include "XMLTools.h"

#ifdef _MSC_VER
#include <zipios++/zipios-config.h>
#endif
#include <zipios++/ziphead.h>
#include <zipios++/zipinputstream.h>
#include <boost/iostreams/filtering_stream.hpp>


FC_LOG_LEVEL_INIT("Base",true,true);

XERCES_CPP_NAMESPACE_USE

using namespace std;
using namespace Base;

namespace bio = boost::iostreams;

static std::string _ReaderContext;

#define _FC_READER_THROW(_excp,_msg) \
    FC_THROWM(_excp, _msg << "\nIn context: " << _ReaderContext);

#define FC_READER_THROW(_msg) _FC_READER_THROW(Base::XMLParseException, _msg)

ReaderContext::ReaderContext(const char *name)
{
    init(name);
}

ReaderContext::ReaderContext(const std::string &name)
{
    init(name.c_str());
}

void ReaderContext::init(const char *name)
{
    size = std::string::npos;
    if(name && name[0]) {
        size = _ReaderContext.size();
        _ReaderContext += "|";
        _ReaderContext += name;
    }
}

ReaderContext::~ReaderContext()
{
    if(size != std::string::npos)
        _ReaderContext.resize(size);
}

// ---------------------------------------------------------------------------
//  Base::XMLReader: Constructors and Destructor
// ---------------------------------------------------------------------------

Base::XMLReader::XMLReader(Base::Reader &reader, std::size_t bufsize)
  : FileVersion(reader.getFileVersion()),
    _File(reader.getFileName()),
    _reader(&reader),
    _ownReader(false)
{
    init(bufsize);
}

Base::XMLReader::XMLReader(const char *name, std::istream &str, std::size_t bufsize)
  : _File(name),
    _reader(new Base::Reader(str,name)),
    _ownReader(true)
{
    init(bufsize);
}

void Base::XMLReader::init(std::size_t bufsize) {
#ifdef _MSC_VER
    _reader->imbue(std::locale::empty());
#else
    _reader->imbue(std::locale::classic());
#endif

    // create the parser
    parser = XMLReaderFactory::createXMLReader();  // NOLINT
    XMLTools::onlyTheText(*parser);

    parser->setInputBufferSize(bufsize);
    parser->setContentHandler(this);

    // We don't seem to need this?
    // parser->setLexicalHandler(this);

    parser->setErrorHandler(this);

    try {
        StdInputSource file(*_reader, _File.filePath().c_str());
        _valid = parser->parseFirst(file, token);
    }
    catch (const XMLException& toCatch) {
        char* message = XMLString::transcode(toCatch.getMessage());
        cerr << "Exception message is: \n" << message << "\n";
        noteFailure(message, static_cast<long>(toCatch.getSrcLine()));
        XMLString::release(&message);
        _valid = false;
    }
    catch (const SAXParseException& toCatch) {
        char* message = XMLString::transcode(toCatch.getMessage());
        cerr << "Exception message is: \n" << message << "\n";
        noteFailure(message, static_cast<long>(toCatch.getLineNumber()));
        XMLString::release(&message);
        _valid = false;
    }
    catch (const Base::Exception& e) {
        cerr << "Exception message is: \n" << e.what() << "\n";
        noteFailure(e.what(), 0);
        _valid = false;
    }
#ifndef FC_DEBUG
    catch (...) {
        cerr << "Unexpected Exception \n";
    }
#endif
}

Base::XMLReader::~XMLReader()
{
    //  Delete the parser itself.  Must be done prior to calling Terminate, below.
    delete parser;
    if(_ownReader)
        delete _reader;
}

const char* Base::XMLReader::localName() const
{
    return LocalName.c_str();
}

unsigned int Base::XMLReader::getAttributeCount() const
{
    return static_cast<unsigned int>(AttrCount);
}

long Base::XMLReader::getAttributeAsInteger(const char* AttrName, const char *def) const
{
    return atol(getAttribute(AttrName,def));
}

unsigned long Base::XMLReader::getAttributeAsUnsigned(const char* AttrName, const char *def) const
{
    return strtoul(getAttribute(AttrName,def),0,10);
}

double Base::XMLReader::getAttributeAsFloat  (const char* AttrName, const char *def) const
{
    return StringUtils::toDouble(getAttribute(AttrName,def));
}

const char* Base::XMLReader::getAttribute (const char* AttrName, const char *def) const
{
    if (const std::string *value = findAttribute(AttrName))
        return value->c_str();
    else if(def)
        return def;
    else {
        _FC_READER_THROW(Base::XMLAttributeError, "XML Attribute: '" << AttrName << "' not found");
    }
}

namespace
{
template<typename T>
T readerCast(const char* value)
{
    if constexpr (std::is_same_v<T, const char*>) {
        return value;
    }
    if constexpr (std::is_same_v<T, long>) {
        return std::stol(value);
    }
    if constexpr (std::is_same_v<T, int>) {
        return std::stoi(value);
    }
    if constexpr (std::is_same_v<T, unsigned long>) {
        return std::stoul(value, nullptr);
    }
    if constexpr (std::is_same_v<T, double>) {
        return Base::StringUtils::stringToDouble(value);
    }
    if constexpr (std::is_same_v<T, bool>) {
        // ! Upstream reads this as (value != "0") alone, which makes the
        // string "false" true. That is safe for them only because nothing
        // spelling a bool that way goes through here -- PropertyBool writes
        // "true"/"false" and restores it by comparing the string itself.
        // Our Writer spells them the same way, so the two words are honoured
        // here as well: upstream's "1"/"0" attributes read identically, and
        // a fork caller who points this at a Bool attribute gets the answer
        // the file actually holds.
        std::string_view raw(value);
        return raw != "0" && raw != "false";
    }
}
}  // namespace

template<typename T>
    requires Base::XMLReader::instantiated<T>
T Base::XMLReader::getAttribute(const char* AttrName, T defaultValue) const
{
    const std::string *value = findAttribute(AttrName);
    if (!value)
        return defaultValue;
    return readerCast<T>(value->c_str());
}

template<typename T>
    requires Base::XMLReader::instantiated<T>
T Base::XMLReader::getAttribute(const char* AttrName) const
{
    const std::string *value = findAttribute(AttrName);
    if (!value) {
        // wrong name, use hasAttribute if not sure!
        _FC_READER_THROW(Base::XMLAttributeError, "XML Attribute: '" << AttrName << "' not found");
    }
    return readerCast<T>(value->c_str());
}

// Explicit template instantiation
#define FC_READER_INSTANTIATE(_T) \
    template BaseExport _T Base::XMLReader::getAttribute<_T>(const char*, _T) const; \
    template BaseExport _T Base::XMLReader::getAttribute<_T>(const char*) const;

FC_READER_INSTANTIATE(bool)
FC_READER_INSTANTIATE(const char*)
FC_READER_INSTANTIATE(double)
FC_READER_INSTANTIATE(int)
FC_READER_INSTANTIATE(long)
FC_READER_INSTANTIATE(unsigned long)

#undef FC_READER_INSTANTIATE

bool Base::XMLReader::hasAttribute(const char* AttrName) const
{
    return findAttribute(AttrName) != nullptr;
}

const std::string *Base::XMLReader::findAttribute(const char* AttrName) const
{
    for (std::size_t i = 0; i < AttrCount; ++i) {
        if (AttrStore[i].name == AttrName)
            return &AttrStore[i].value;
    }
    return nullptr;
}

void Base::XMLReader::serveEntry(Base::Reader& entry, Base::Persistence* object,
                                 const std::string& name)
{
    // What comes out of a damaged entry may look like a value
    const auto check = [&entry](const std::string& what) {
        if (!entry.readWhole()) {
            THROWM(Base::BadFormatError,
                   what + " in the document is damaged: it is not what was written")
        }
    };
    if (!_entrySink) {
        const std::string held(name);
        object->RestoreDocFile(entry);
        check(held);
        return;
    }
    // The name is held before the owner reads: `name` is usually the
    // entry in the top reader's FileList, and an owner that restores a
    // nested document registers that document's files there -- the list
    // grows while it is walked and may move (register 692).
    const std::string held(name);
    std::string bytes;
    entry.beginTap([&bytes](const char* p, std::size_t n) { bytes.append(p, n); });
    try {
        object->RestoreDocFile(entry);
    }
    catch (...) {
        entry.endTap();
        throw;
    }
    entry.endTap();
    check(held);
    _entrySink(held, std::move(bytes));
}

void Base::XMLReader::noteFailure(const std::string& what, long line)
{
    if (_failure.empty()) {
        _failure = what.empty() ? std::string("the XML parser failed") : what;
        _failureLine = line;
    }
}

void Base::XMLReader::read()
{
    // The parser failed before: it cannot be asked again -- a read after its
    // fatal error crashed in it (register 495). The same error, every time,
    // until the reader is let go
    if (!_failure.empty()) {
        FC_READER_THROW(_failure);
    }

    if(ReadType == EndDocument)
        FC_READER_THROW("End of document reached");

    ReadType = None;

    try {
        parser->parseNext(token);
    }
    catch (const XMLException& toCatch) {

        char* message = XMLString::transcode(toCatch.getMessage());
        std::string what = message;
        XMLString::release(&message);
        noteFailure(what, static_cast<long>(toCatch.getSrcLine()));
        _FC_READER_THROW(Base::XMLBaseException, what);
    }
    catch (const SAXParseException& toCatch) {

        char* message = XMLString::transcode(toCatch.getMessage());
        std::string what = message;
        XMLString::release(&message);
        noteFailure(what, static_cast<long>(toCatch.getLineNumber()));
        FC_READER_THROW(what);
    }
    catch (...) {
        _FC_READER_THROW(Base::XMLBaseException, "Unexpected XML exception");
    }
}

bool Base::XMLReader::isAtGuardedEnd() const
{
    return !Guards.empty() && (ReadType == EndElement || ReadType == StartEndElement)
        && Level == Guards.back().level;
}

void Base::XMLReader::readElement(const char* ElementName, int *guard)
{
    endCharStream();

    AttrCount = 0;

    if (ElementName && !guard && isAtGuardedEnd()) {
        // Asked for one more after one that was not there, or in an element with nothing in
        // it. The next one of that name is another's (register 1602)
        // Said once: a damaged count may ask for millions
        if (_missed.element.empty() && _sawElement) {
            FC_ERR("Document XML element '" << ElementName << "' not found\n"
                    << "In context: " << _ReaderContext);
            _missed = {ElementName, _foundElement};
        }
        return;
    }

    int currentLevel = Level;
    std::string currentName = LocalName;
    do {
        read();
        if (ReadType == EndElement && currentName == LocalName && currentLevel >= Level) {
            // we have reached the end of the element when calling this method
            // thus we must stop reading on.
            if(ElementName && currentName!=ElementName && !_sawElement) {
                FC_LOG("Nothing in " << _ReaderContext);
            }
            else if(ElementName && currentName!=ElementName) {
                // Missing element. Consider this as non-fatal
                FC_ERR("Document XML element '" << (ElementName?ElementName:"") << "' not found\n"
                        << "In context: " << _ReaderContext);
                AttrCount = 0;
                if (_missed.element.empty()) {
                    _missed = {ElementName, _foundElement};
                }
            }
            break;
        }
        else if (ReadType == EndDocument) {
            // the end of the document has been reached but we still try to continue on reading
            FC_READER_THROW("End of document reached");
        }

        if(Guards.size() && Level < Guards.back().level)
            FC_READER_THROW("Document parsing error");
        // The end of what is guarded: read on, the values behind it were gone with it,
        // a list that has fewer items than it says cost the document (register 1602)
        if(Guards.size() && ReadType == EndElement && Level == Guards.back().level)
            _FC_READER_THROW(Base::XMLOverrunError, "It ends before '"
                    << (ElementName?ElementName:"an element") << "'");

        _sawElement = _sawElement || ReadType == StartElement || ReadType == StartEndElement;

    } while ((ReadType != StartElement && ReadType != StartEndElement)
             || (ElementName && LocalName != ElementName));

    _foundElement = _foundElement || ReadType == StartElement || ReadType == StartEndElement;

    if(guard) {
        if(ReadType == StartEndElement)
            *guard = Level;
        else
            *guard = Level-1;
        Guards.push_back({guard, *guard});
    }
}

bool Base::XMLReader::readNextElement()
{
    while (true) {
        read();
        if (ReadType == StartElement) {
            break;
        }
        if (ReadType == StartEndElement) {
            break;
        }
        if (ReadType == EndElement) {
            break;
        }
        if (ReadType == EndDocument) {
            break;
        }
    };

    return (ReadType == StartElement || ReadType == StartEndElement);
}

int Base::XMLReader::level() const
{
    return Level;
}

bool Base::XMLReader::isEndOfElement() const
{
    return (ReadType == EndElement);
}

bool Base::XMLReader::isStartOfDocument() const
{
    return (ReadType == StartDocument);
}

bool Base::XMLReader::isEndOfDocument() const
{
    return (ReadType == EndDocument);
}

void Base::XMLReader::readEndElement(const char* ElementName, int *guard)
{
    if(guard) {
        // The marks of what was begun in this element and not ended, by a reader
        // that threw: those are gone, and are not to be looked at again
        const auto mine = std::find_if(Guards.rbegin(), Guards.rend(),
                                       [guard](const Guarded& each) { return each.by == guard; });
        if(mine != Guards.rend())
            Guards.erase(mine.base(), Guards.end());
    }
    endCharStream();

    int level = -1;
    if(guard) {
        if(!Guards.empty() && Guards.back().by == guard)
            level = Guards.back().level;
        if(Guards.empty() || Guards.back().by!=guard || Level < level)
            FC_READER_THROW("Parsing error while reading end element '"
                    << (ElementName?ElementName:"?") << "'");
    }

    // if we are already at the end of the current element
    if ((ReadType == EndElement || ReadType == StartEndElement)
            && ElementName
            && LocalName == ElementName
            && (level<0 || level==Level))
    {
        if(guard)
            Guards.pop_back();
        return;
    }
    else if (ElementName && !guard && isAtGuardedEnd()) {
        // The element was not there (readElement()), and so its end is not. Looked for, all
        // that follows was gone over, to the end of the document (register 1602)
        return;
    }
    else if (ReadType == EndDocument) {
        // the end of the document has been reached but we still try to continue on reading
        FC_READER_THROW("End of document reached while reading end element '"
                    << (ElementName?ElementName:"?") << "'");
    }

    do {
        read();
        if (ReadType == EndDocument) {
            break;
        }
        if (ElementName && !guard && LocalName != ElementName && isAtGuardedEnd()) {
            break;
        }
    } while (ReadType != EndElement
                || (ElementName
                    && (LocalName != ElementName
                        || (level>=0 && level!=Level))));

    if(guard)
        Guards.pop_back();
}

static void appendEscaped(std::string &out, const std::string &s, bool attribute);

void Base::XMLReader::captureCloseTag()
{
    if (CaptureTagOpen) {
        *CaptureBuf += '>';
        CaptureTagOpen = false;
    }
}

void Base::XMLReader::captureChildren(std::string &out)
{
    endCharStream();
    if (ReadType == StartEndElement)
        return;  // an empty element has no content to capture
    if (ReadType != StartElement)
        FC_READER_THROW("captureChildren() called outside a start element");

    CaptureBuf = &out;
    CaptureLevel = Level;
    CaptureTagOpen = false;
    try {
        while (CaptureBuf)
            read();
    }
    catch (...) {
        // The buffer belongs to the caller; a dangling diversion would have
        // the next parse writing into whatever it left behind.
        CaptureBuf = nullptr;
        CaptureTagOpen = false;
        throw;
    }
}

void Base::XMLReader::captureElement(std::string &out)
{
    out += '<';
    out += LocalName;
    for (std::size_t i = 0; i < AttrCount; ++i) {
        out += ' ';
        out += AttrStore[i].name;
        out += "=\"";
        appendEscaped(out, AttrStore[i].value, true);
        out += '"';
    }
    if (ReadType == StartEndElement) {
        // Empty here too, and for the same reason as inside the capture: give
        // it back self-closing or the replay parses it as two tokens.
        out += "/>";
        return;
    }
    out += '>';
    captureChildren(out);
    // Both ways out of captureChildren leave LocalName on this element:
    // an empty element never changed it, and a captured one ends on its
    // own end tag, which is processed normally.
    out += "</";
    out += LocalName;
    out += '>';
}

std::streamsize Base::XMLReader::read(char_type* s, std::streamsize n)
{
    char_type *buf = s;
    if(CharacterOffset<0)
        return -1;

    for(;;) {
        std::streamsize copy_size = Characters.size()-CharacterOffset;
        if(n<copy_size)
            copy_size = n;
        std::memcpy(s,Characters.c_str()+CharacterOffset,copy_size);
        n -= copy_size;
        s += copy_size;
        CharacterOffset += copy_size;

        if(!n)  {
            break;
        }

        if(ReadType==Chars) {
            read();
        }
        else {
            CharacterOffset = -1;
            break;
        }
    }

    return s - buf;
}

void Base::XMLReader::endCharStream()
{
    CharacterOffset = -1;
    CharStream.reset();
}

std::istream &Base::XMLReader::charStream()
{
    if(!CharStream) 
        FC_READER_THROW("no current character stream");
    return *CharStream;
}

std::istream& Base::XMLReader::beginCharStream(CharStreamFormat format)
{
    if (CharStream) {
        THROWM(Base::XMLParseException, "recursive character stream")
    }

    // TODO: An XML element can actually contain a mix of child elements and
    // characters. So we should not actually demand 'StartElement' here. But
    // with the current implementation of character stream, we cannot track
    // child elements and character content at the same time.
    if (ReadType == StartElement) {
        CharacterOffset = 0;
        Characters.clear();
        read();
    } else if (ReadType == StartEndElement) {
        // If we are current at a self closing element, just leave the offset
        // as negative and do not read any characters. This will result in an
        // empty input stream for the caller.
        CharacterOffset = -1;
    } else
        FC_READER_THROW("invalid state while reading character stream");

    CharStream = std::make_unique<boost::iostreams::filtering_istream>();
    auto* filteringStream = dynamic_cast<boost::iostreams::filtering_istream*>(CharStream.get());
    if (format == CharStreamFormat::Base64Encoded) {
        filteringStream->push(
            base64_decoder(Base::base64DefaultBufferSize, Base64ErrorHandling::silent));
    }
    filteringStream->push(boost::ref(*this));
    return *CharStream;
}

void Base::XMLReader::readCharacters(const char* filename, CharStreamFormat format)
{
    Base::FileInfo fi(filename);
    Base::ofstream to(fi, std::ios::out | std::ios::binary | std::ios::trunc);
    if (!to) {
        _FC_READER_THROW(Base::FileException, "failed to open binary file " << filename);
    }

    beginCharStream(format) >> to.rdbuf();
    to.close();
    endCharStream();
}

std::string Base::XMLReader::readCharacters()
{
    std::stringstream ss;
    beginCharStream() >> ss.rdbuf();
    endCharStream();
    return ss.str();
}

void Base::XMLReader::readFiles()
{
    // An archive handler is reason enough to walk the entries even when no
    // reader registered for one: shared content is claimed by the handler.
    if(FileList.size() || hasArchiveHandler()) {
        assert(!_reader->getParent());
        _reader->readFiles(*this);
    }
}

const char* Base::XMLReader::addFile(const char* Name, Base::Persistence* Object)
{
    if(_reader->getParent()) {
        return _reader->getParent()->addFile(Name,Object);
    }

    FileEntry temp;
    temp.FileName = Name;
    temp.Object = Object;

    FileList.push_back(temp);
    FileNames.push_back(temp.FileName);

    return Name;
}

const std::vector<std::string>& Base::XMLReader::getFilenames() const
{
    if(_reader->getParent()) {
        return _reader->getParent()->getFilenames();
    }

    return FileNames;
}

void Base::XMLReader::fileNotThere(const FileEntry &entry)
{
    if (!entry.Object)
        return;
    entry.Object->docFileNotThere(entry.FileName);
    // Said of a value alone: many a file may be left out, such as those of the
    // window in a document saved without one
    if (entry.Object->lostDocFile())
        FC_WARN("File " << entry.FileName << " is missing from the document");
}

void Base::XMLReader::fileUnreadable(const FileEntry &entry,
                                     std::shared_ptr<const StoredEntry> stored)
{
    if (entry.Object)
        entry.Object->docFileNotThere(LostDocFile(entry.FileName, std::move(stored)));
}

const std::vector<Base::XMLReader::FileEntry> &Base::XMLReader::getFileList() const {
    return FileList;
}

bool Base::XMLReader::isRegistered(Base::Persistence* Object) const
{
    if(_reader->getParent()) {
        return _reader->getParent()->isRegistered(Object);
    }

    if (Object) {
        for (const auto& it : FileList) {
            if (it.Object == Object) {
                return true;
            }
        }
    }

    return false;
}

void Base::XMLReader::addName(const char *key, const char *value)
{
    if(_reader->getParent()) {
        _reader->getParent()->addName(key,value);
    }
}

const char* Base::XMLReader::getName(const char* name) const
{
    if(_reader->getParent()) {
        return _reader->getParent()->getName(name);
    }
    else {
        return name;
    }
}

bool Base::XMLReader::doNameMapping() const
{
    if(_reader->getParent()) {
        return _reader->getParent()->doNameMapping();
    }
    else {
        return false;
    }
}

// ---------------------------------------------------------------------------
//  Base::XMLReader: Implementation of the SAX DocumentHandler interface
// ---------------------------------------------------------------------------

// XMLCh is UTF-16. Convert straight into a caller-owned string: the
// transcode helpers allocate a fresh buffer per call, and the element
// handlers would pay that for every name and value of every element.
static void appendUTF8(std::string &out, const XMLCh *s, std::size_t len)
{
    for (std::size_t i = 0; i < len; ++i) {
        char32_t c = s[i];
        if (c >= 0xD800 && c <= 0xDBFF && i + 1 < len
                && s[i+1] >= 0xDC00 && s[i+1] <= 0xDFFF) {
            c = 0x10000 + ((c - 0xD800) << 10) + (s[i+1] - 0xDC00);
            ++i;
        }
        if (c < 0x80)
            out += static_cast<char>(c);
        else if (c < 0x800) {
            out += static_cast<char>(0xC0 | (c >> 6));
            out += static_cast<char>(0x80 | (c & 0x3F));
        }
        else if (c < 0x10000) {
            out += static_cast<char>(0xE0 | (c >> 12));
            out += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (c & 0x3F));
        }
        else {
            out += static_cast<char>(0xF0 | (c >> 18));
            out += static_cast<char>(0x80 | ((c >> 12) & 0x3F));
            out += static_cast<char>(0x80 | ((c >> 6) & 0x3F));
            out += static_cast<char>(0x80 | (c & 0x3F));
        }
    }
}

static void assignUTF8(std::string &out, const XMLCh *s)
{
    out.clear();
    appendUTF8(out, s, XMLString::stringLen(s));
}

// Re-escaping for captured subtrees. The parser hands over decoded text, so
// writing it back out must escape exactly what Persistence::encodeAttribute
// escaped, or a replayed fragment parses to different bytes than the
// original did -- an attribute value's newline, in particular, would be
// normalized to a space on the second parse if written literally.
static void appendEscaped(std::string &out, const std::string &s, bool attribute)
{
    for (char c : s) {
        switch (c) {
        case '<': out += "&lt;"; break;
        case '>': out += "&gt;"; break;
        case '&': out += "&amp;"; break;
        case '"': if (attribute) { out += "&quot;"; break; } out += c; break;
        case '\'': if (attribute) { out += "&apos;"; break; } out += c; break;
        case '\r': out += "&#13;"; break;
        case '\n': if (attribute) { out += "&#10;"; break; } out += c; break;
        case '\t': if (attribute) { out += "&#9;"; break; } out += c; break;
        default: out += c; break;
        }
    }
}

void Base::XMLReader::startDocument()
{
    ReadType = StartDocument;
}

void Base::XMLReader::endDocument()
{
    ReadType = EndDocument;
}

void Base::XMLReader::startElement(const XMLCh* const /*uri*/,
                                   const XMLCh* const localname,
                                   const XMLCh* const /*qname*/,
                                   const XERCES_CPP_NAMESPACE_QUALIFIER Attributes& attrs)
{
    Level++;  // new scope

    if (CaptureBuf) {
        captureCloseTag();  // the parent's tag: it has content after all
        std::string &out = *CaptureBuf;
        out += '<';
        assignUTF8(CaptureScratch, localname);
        out += CaptureScratch;
        for (XMLSize_t i = 0; i < attrs.getLength(); ++i) {
            out += ' ';
            assignUTF8(CaptureScratch, attrs.getQName(i));
            out += CaptureScratch;
            out += "=\"";
            assignUTF8(CaptureScratch, attrs.getValue(i));
            appendEscaped(out, CaptureScratch, true);
            out += '"';
        }
        CaptureTagOpen = true;  // '>' or '/>' once the next event says which
        ReadType = StartElement;
        return;
    }

    assignUTF8(LocalName, localname);

    // the attributes of the current scope replace the previous element's;
    // entries beyond AttrCount are stale and never read
    AttrCount = attrs.getLength();
    if (AttrStore.size() < AttrCount)
        AttrStore.resize(AttrCount);
    for (std::size_t i = 0; i < AttrCount; ++i) {
        assignUTF8(AttrStore[i].name, attrs.getQName(i));
        assignUTF8(AttrStore[i].value, attrs.getValue(i));
    }

    ReadType = StartElement;
}

void Base::XMLReader::endElement(const XMLCh* const /*uri*/,
                                 const XMLCh* const localname,
                                 const XMLCh* const /*qname*/)
{
    Level--;  // end of scope

    if (CaptureBuf) {
        if (Level >= CaptureLevel) {
            if (CaptureTagOpen) {
                // Nothing came between the tags, so it was an empty element
                // and has to go back out as one.
                *CaptureBuf += "/>";
                CaptureTagOpen = false;
                ReadType = StartEndElement;
            }
            else {
                *CaptureBuf += "</";
                assignUTF8(CaptureScratch, localname);
                *CaptureBuf += CaptureScratch;
                *CaptureBuf += '>';
                ReadType = EndElement;
            }
            return;
        }
        // This end tag closes the element being captured; the diversion is
        // over and the tag itself is the caller's, processed as usual.
        CaptureBuf = nullptr;
        CaptureTagOpen = false;
    }

    assignUTF8(LocalName, localname);

    if (ReadType == StartElement) {
        ReadType = StartEndElement;
    }
    else {
        ReadType = EndElement;
    }

    if(Guards.size() && Level<Guards.back().level) {
        Guards.back().level = INT_MAX;
    }
}

void Base::XMLReader::startCDATA()
{
    ReadType = StartCDATA;
}

void Base::XMLReader::endCDATA()
{
    ReadType = EndCDATA;
}

void Base::XMLReader::characters(const XMLCh* const chars, const XMLSize_t length)
{
    ReadType = Chars;

    if (CaptureBuf) {
        captureCloseTag();
        CaptureScratch.clear();
        appendUTF8(CaptureScratch, chars, length);
        appendEscaped(*CaptureBuf, CaptureScratch, false);
        return;
    }

    // We only capture characters when some one wants it
    if(CharacterOffset>=0) {
        Characters.erase(Characters.begin(), Characters.begin()+CharacterOffset);
        appendUTF8(Characters, chars, length);
        CharacterOffset = 0;
    }
}

void Base::XMLReader::ignorableWhitespace(const XMLCh* const /*chars*/, const XMLSize_t /*length*/)
{
    // fSpaceCount += length;
}

void Base::XMLReader::resetDocument()
{
    // fAttrCount = 0;
    // fCharacterCount = 0;
    // fElementCount = 0;
    // fSpaceCount = 0;
}


// ---------------------------------------------------------------------------
//  Base::XMLReader: Overrides of the SAX ErrorHandler interface
// ---------------------------------------------------------------------------
void Base::XMLReader::error(const XERCES_CPP_NAMESPACE_QUALIFIER SAXParseException& e)
{
    // print some details to error output and throw an
    // exception to abort the parsing
    cerr << "Error at file " << StrX(e.getSystemId()) << ", line " << e.getLineNumber() << ", char "
         << e.getColumnNumber() << "\n";
    char* message = XMLString::transcode(e.getMessage());
    noteFailure(message, static_cast<long>(e.getLineNumber()));
    XMLString::release(&message);
    throw e;
}

void Base::XMLReader::fatalError(const XERCES_CPP_NAMESPACE_QUALIFIER SAXParseException& e)
{
    // print some details to error output and throw an
    // exception to abort the parsing
    cerr << "Fatal Error at file " << StrX(e.getSystemId()) << ", line " << e.getLineNumber()
         << ", char " << e.getColumnNumber() << "\n";
    char* message = XMLString::transcode(e.getMessage());
    noteFailure(message, static_cast<long>(e.getLineNumber()));
    XMLString::release(&message);
    throw e;
}

void Base::XMLReader::warning(const XERCES_CPP_NAMESPACE_QUALIFIER SAXParseException& e)
{
    // print some details to error output and throw an
    // exception to abort the parsing
    cerr << "Warning at file " << StrX(e.getSystemId()) << ", line " << e.getLineNumber()
         << ", char " << e.getColumnNumber() << "\n";
    char* message = XMLString::transcode(e.getMessage());
    noteFailure(message, static_cast<long>(e.getLineNumber()));
    XMLString::release(&message);
    throw e;
}

void Base::XMLReader::resetErrors()
{}

bool Base::XMLReader::testStatus(ReaderStatus pos) const
{
    return StatusBits.test(static_cast<size_t>(pos));
}

void Base::XMLReader::setStatus(ReaderStatus pos, bool on)
{
    if(testStatus(pos)!=on) {
        if(_reader->getParent() && pos == PartialRestore)
            _reader->getParent()->setStatus(pos,on);
        StatusBits.set(static_cast<size_t>(pos), on);
    }
}

void Base::XMLReader::setPartialRestore(bool on)
{
    setStatus(PartialRestore, on);
    setStatus(PartialRestoreInDocumentObject, on);
    setStatus(PartialRestoreInProperty, on);
    setStatus(PartialRestoreInObject, on);
}

void Base::XMLReader::clearPartialRestoreDocumentObject()
{
    setStatus(PartialRestoreInDocumentObject, false);
    setStatus(PartialRestoreInProperty, false);
    setStatus(PartialRestoreInObject, false);
}

void Base::XMLReader::watchMissed()
{
    _missed = {};
    _foundElement = _sawElement = false;
}

Base::XMLReader::Missed Base::XMLReader::takeMissed()
{
    // For what this was a part of, there was something
    _foundElement = _sawElement = true;
    return std::exchange(_missed, {});
}

void Base::XMLReader::clearPartialRestoreProperty()
{
    setStatus(PartialRestoreInProperty, false);
    setStatus(PartialRestoreInObject, false);
}

void Base::XMLReader::clearPartialRestoreObject()
{
    setStatus(PartialRestoreInObject, false);
}

// ----------------------------------------------------------

// NOLINTNEXTLINE
Base::Reader::Reader(std::istream &str, const std::string& name, Base::XMLReader *parent)
  : std::istream(str.rdbuf())
  , _name(name)
  , _parent(parent)
{
}

// NOLINTNEXTLINE
Base::Reader::Reader(const std::string& name, Base::XMLReader *parent)
  : std::istream(nullptr)
  , _name(name)
  , _parent(parent)
{
}

// The input side of Writer::TapBuf: forwards every get to the stream's own
// buffer and shows the sink what came back. istream::read() arrives as
// xsgetn; the one-byte get area serves the character-at-a-time calls.
class Base::Reader::TapBuf : public std::streambuf
{
public:
    TapBuf(std::streambuf* inner, TapSink sink)
        : inner(inner), sink(std::move(sink))
    {}

    /// Everything the inner buffer still holds, into the sink.
    void drain()
    {
        char buf[16 * 1024];
        for (;;) {
            std::streamsize n = inner->sgetn(buf, sizeof(buf));
            if (n <= 0)
                break;
            sink(buf, static_cast<std::size_t>(n));
        }
    }

protected:
    int underflow() override
    {
        if (gptr() < egptr())
            return traits_type::to_int_type(*gptr());
        int c = inner->sbumpc();
        if (c == traits_type::eof())
            return c;
        ch = traits_type::to_char_type(c);
        sink(&ch, 1);
        setg(&ch, &ch, &ch + 1);
        return c;
    }
    std::streamsize xsgetn(char* s, std::streamsize n) override
    {
        std::streamsize got = 0;
        if (gptr() < egptr() && n > 0) {
            *s = *gptr();
            gbump(1);
            got = 1;
        }
        if (n > got) {
            std::streamsize m = inner->sgetn(s + got, n - got);
            if (m > 0) {
                sink(s + got, static_cast<std::size_t>(m));
                got += m;
            }
        }
        return got;
    }

private:
    std::streambuf* inner;
    TapSink sink;
    char ch {0};
};

void Base::Reader::beginTap(TapSink sink)
{
    if (_tapBuf)
        THROWM(Base::RuntimeError, "Reader::beginTap(): a tap is already open")
    _tappedBuf = rdbuf();
    if (!_tappedBuf)
        THROWM(Base::RuntimeError, "Reader::beginTap(): no stream")
    _tapBuf = std::make_unique<TapBuf>(_tappedBuf, std::move(sink));
    rdbuf(_tapBuf.get());
}

void Base::Reader::endTap()
{
    if (!_tapBuf)
        return;
    _tapBuf->drain();
    rdbuf(_tappedBuf);
    _tappedBuf = nullptr;
    _tapBuf.reset();
}

// After TapBuf is complete: the unique_ptr's deleter is instantiated here.
Base::Reader::~Reader()
{
    _tapBuf.reset();
}

const std::string &Base::Reader::getFileName() const
{
    return this->_name;
}

int Base::Reader::getFileVersion() const
{
    return _parent?_parent->FileVersion:0;
}

int Base::Reader::getDocumentSchema() const
{
    return _parent?_parent->DocumentSchema:0;
}

Base::XMLReader *Base::Reader::getParent() const {
    return _parent;
}

bool Base::alphaIsOpacity(const Base::XMLReader &reader)
{
    return alphaIsOpacity(std::string_view(reader.ProgramVersion));
}

bool Base::alphaIsOpacity(const Base::Reader &reader)
{
    auto parent = reader.getParent();
    return parent && alphaIsOpacity(*parent);
}

// ----------------------------------------------------------

Base::ZipReader::ZipReader(zipios::ZipInputStream &str, const std::string &name, Base::XMLReader *parent)
    :Base::Reader(str,name,parent),_stream(str)
{
}

bool Base::ZipReader::readWhole()
{
    return _stream.readWhole();
}

std::shared_ptr<const Base::StoredEntry> Base::ZipReader::storedEntry()
{
    try {
        const auto &header = _stream.getCurrentEntry();
        auto entry = std::make_shared<StoredEntry>();
        entry->method = static_cast<int>(header.getMethod());
        entry->crc = header.getCrc();
        entry->size = _stream.getStatedSize();
        if (_stream.readStored(entry->data))
            return entry;
    }
    catch (const std::exception&) {
        // said by who reads the entry
    }
    return {};
}

namespace {
/** Offers an entry nobody registered for to the archive handler: whether it is
 * dealt with. One that cannot be read is: a damaged entry costs what is in it,
 * not the rest of the document (register 1342).
 */
bool offerEntry(const std::string &name, const std::function<bool()> &offer)
{
    try {
        return offer();
    }
    catch (const Base::AbortException&) {
        throw;
    }
    // Memory that is gone is no damage of the file
    catch (const Base::MemoryException&) {
        throw;
    }
    catch (const std::bad_alloc&) {
        throw;
    }
    catch (const Base::Exception &e) {
        e.ReportException();
    }
    catch (const std::exception &e) {
        FC_ERR(e.what());
    }
    FC_ERR("Reading failed from embedded file: " << name);
    return true;
}

/// The archive's stream, or an error the user can read: what zipios throws
/// where the first entry is damaged is the C++ library's
template<class Open>
std::unique_ptr<zipios::ZipInputStream> openFirst(const std::string &fileName, const Open &open)
{
    try {
        return open();
    }
    catch (const Base::Exception&) {
        throw;
    }
    catch (const std::exception&) {
        THROWM(Base::FileException,
               "The file is incomplete or damaged: its first entry cannot be read",
               fileName.c_str())
    }
}
}

void Base::ZipReader::readFiles(XMLReader &xmlReader)
{
    // It's possible that not all objects inside the document could be created, e.g. if a module
    // is missing that would know these object types. So, there may be data files inside the zip
    // file that cannot be read. We simply ignore these files.
    // On the other hand, however, it could happen that a file should be read that is not part of
    // the zip file. This happens e.g. if a document is written without GUI up but is read with GUI
    // up. In this case the associated GUI document asks for its file which is not part of the ZIP
    // file, then.
    // In either case it's guaranteed that the order of the files is kept.
    const auto &FileList = xmlReader.getFileList();
    // By its place in the list, which grows while it is walked
    std::unordered_set<std::size_t> served;
    auto tellMissing = [&]() {
        for (std::size_t i = 0; i < FileList.size(); ++i) {
            if (!served.count(i)) {
                const XMLReader::FileEntry missing = FileList[i];
                XMLReader::fileNotThere(missing);
            }
        }
    };
    zipios::ConstEntryPointer entry;
    try {
        entry = _stream.getNextEntry();
    }
    catch (const std::exception&) {
        // There is no further file at all. This can happen if the
        // project file was created without GUI
        tellMissing();
        return;
    }
    std::size_t it = 0;
    Base::SequencerLauncher seq("Importing project files...", FileList.size());

    // Attribution for the archive stage. 'advance' is what the forward-only
    // stream costs on its own -- inflating past entries nobody reads --
    // separated from the parse each owner does, which is broken out by
    // extension because one archive mixes shape data, a nested XML document
    // and tens of thousands of near-empty property files.
    FC_DURATION_DECL_INIT(dAdvance);
    std::map<std::string, std::pair<std::size_t, FC_DURATION>> kinds;
    std::size_t entryCount = 0;
    FC_TIME_INIT(tAdvance);

    while (entry->isValid()) {
        ++entryCount;
        // Entries nobody registered for may still have an owner -- shared
        // included files are written once and referred to from anywhere, so
        // they cannot take part in the ordered match below. Offer them first;
        // a consumed entry leaves the match cursor where it was.
        if (xmlReader.hasArchiveHandler()) {
            const std::string name = entry->getName();
            if (offerEntry(name, [&]() {
                    Base::ZipReader zipreader(_stream, name, &xmlReader);
                    return xmlReader.handleArchiveEntry(name, zipreader);
                })) {
                try {
                    entry = _stream.getNextEntry();
                }
                catch (const std::exception&) {
                    break;
                }
                continue;
            }
        }

        // Those in front of the last one served were passed by
        const bool passed = served.size() < it;
        if (it >= FileList.size() && !passed) {
            break;
        }

        auto jt = it;
        // Check if the current entry is registered, otherwise check the next registered files as soon as
        // both file names match
        while (jt < FileList.size() && entry->getName() != FileList[jt].FileName)
            ++jt;
        // Or one passed by: another program may have put the entries in an order of its own
        if (jt == FileList.size() && passed) {
            for (std::size_t i = 0; i < it; ++i) {
                if (!served.count(i) && entry->getName() == FileList[i].FileName) {
                    jt = i;
                    break;
                }
            }
        }
        // If this condition is true both file names match and we can read-in the data, otherwise
        // no file name for the current entry in the zip was registered.
        if (jt < FileList.size()) {
            FC_DURATION_PLUS(dAdvance, tAdvance);
            served.insert(jt);
            const auto unreadable = [&]() {
                const XMLReader::FileEntry damaged = FileList[jt];
                XMLReader::fileUnreadable(damaged, Base::ZipReader(_stream, damaged.FileName)
                                                       .storedEntry());
            };
            try {
                Base::ZipReader zipreader(_stream, FileList[jt].FileName, &xmlReader);
                xmlReader.serveEntry(zipreader, FileList[jt].Object, FileList[jt].FileName);
            } catch(const Base::MemoryException &) {
                // Memory that is gone is no damage of the file
                throw;
            } catch(const std::bad_alloc &) {
                throw;
            } catch(Base::AbortException &e) {
                e.ReportException();
                FC_ERR("User abort when reading embedded file: " << FileList[jt].FileName);
                throw;
            } catch(Base::Exception &e) {
                e.ReportException();
                FC_ERR("Reading failed from embedded file: " << FileList[jt].FileName);
                unreadable();
            } catch(...) {
                // For any exception we just continue with the next file.
                // It doesn't matter if the last reader has read more or
                // less data than the file size would allow.
                // All what we need to do is to notify the user about the
                // failure.
                FC_ERR("Reading failed from embedded file: " << FileList[jt].FileName);
                unreadable();
            }
            const auto &fname = FileList[jt].FileName;
            auto pos = fname.rfind('.');
            auto &kind = kinds[pos == std::string::npos ? std::string("(none)")
                                                       : fname.substr(pos + 1)];
            ++kind.first;
            kind.second += Base::GetDuration(tAdvance);
            // Go to the next registered file name
            it = std::max(it, jt + 1);
        }

        seq.next();

        // In either case we must go to the next entry
        try {
            entry = _stream.getNextEntry();
        }
        catch (const std::exception&) {
            // there is no further entry
            break;
        }
    }

    tellMissing();

    FC_DURATION_PLUS(dAdvance, tAdvance);
    if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
        std::stringstream ss;
        ss << "readFiles " << getFileName() << ": " << entryCount << " entries, "
           << FileList.size() << " registered, advance " << dAdvance.count() << 's';
        for (const auto &v : kinds)
            ss << ", " << v.first << ' ' << v.second.first << '/'
               << v.second.second.count() << 's';
        FC_LOG(ss.str());
    }
}


// ----------------------------------------------------------

/** The open handles of one archive that no entry stream is reading from.
 *
 * An entry stream needs a handle to itself while it lives: the main XML
 * and a registered file, a nested restore, readers on other threads are
 * alive together and each seeks and reads. But a handle opened anew for
 * every entry is paid once an entry, and an open is not cheap everywhere:
 * 1.2 ms on a Windows box whose file system is watched, 2 s for the 1652
 * entries of one document against 2 ms for the same seeks and reads on one
 * handle (docs/HandsOnLog.md, entry 47). So a stream gives its handle back
 * when it is done and the next one takes it; a second handle is opened
 * only while the first is in use.
 */
struct Base::ZipFileReader::HandlePool
{
    explicit HandlePool(const std::string &name)
        :fileName(name)
    {}

    std::unique_ptr<std::ifstream> take()
    {
        {
            std::lock_guard<std::mutex> lock(mutex);
            if (!idle.empty()) {
                auto handle = std::move(idle.back());
                idle.pop_back();
                return handle;
            }
        }
        return std::make_unique<Base::ifstream>(Base::FileInfo(fileName),
                                                std::ios::in | std::ios::binary);
    }

    void give(std::unique_ptr<std::ifstream> handle)
    {
        // A handle that never opened is not worth keeping; one that read
        // past the end or met a bad entry is as good as new after a seek,
        // which is the first thing the next stream does with it.
        if (!handle || !handle->is_open())
            return;
        handle->clear();
        std::lock_guard<std::mutex> lock(mutex);
        idle.push_back(std::move(handle));
    }

    /// What an entry stream holds of the pool: destroyed after the stream
    /// that reads from the handle, being the base named first.
    struct Lease
    {
        explicit Lease(std::shared_ptr<HandlePool> p)
            :pool(std::move(p))
            ,handle(pool->take())
        {}
        ~Lease()
        {
            pool->give(std::move(handle));
        }

        std::shared_ptr<HandlePool> pool;
        std::unique_ptr<std::ifstream> handle;
    };

    /// An archive entry read through a handle of the pool's.
    class EntryStream : private Lease, public zipios::ZipInputStream
    {
    public:
        EntryStream(std::shared_ptr<HandlePool> pool, std::streampos pos)
            :Lease(std::move(pool))
            ,zipios::ZipInputStream(*handle, pos)
        {}
    };

    const std::string fileName;
    std::mutex mutex;
    std::vector<std::unique_ptr<std::ifstream>> idle;
};

namespace {
std::atomic<std::size_t> zipDirectoryReads {0};

std::uint16_t zipLe16(const unsigned char *p)
{
    return std::uint16_t(p[0] | (p[1] << 8));
}

std::uint32_t zipLe32(const unsigned char *p)
{
    return std::uint32_t(zipLe16(p)) | (std::uint32_t(zipLe16(p + 2)) << 16);
}

std::uint64_t zipLe64(const unsigned char *p)
{
    return std::uint64_t(zipLe32(p)) | (std::uint64_t(zipLe32(p + 4)) << 32);
}

/** The central directory of the zip archive at \a fileName: every entry's
 * name and local header offset, in archive order.
 *
 * Read with one read of the archive's tail and one of the directory, and
 * parsed from memory. zipios read it a field at a time through the stream,
 * asking it for its position for every field -- a buffer sync and a seek each
 * -- and then sought to every entry's local header to compare it with the
 * directory's: 0.6 s for the 18009 entries of one document (register 840).
 * The local headers are read when their entries are, which is where a
 * damaged one shows; here an offset only has to lie inside the archive and
 * before the directory.
 *
 * Zip64 too, which zipios never read: a directory past what the classic end
 * record can say -- more than 65535 entries, or past 4 GiB -- is found
 * through the zip64 end record its locator points at, and an entry's offset,
 * where its directory record says 0xFFFFFFFF, in its zip64 extra field.
 *
 * Throws std::runtime_error for anything that is not such an archive.
 */
struct ZipDirectoryRecord
{
    std::string name;
    std::uint64_t offset {0};
    std::uint64_t packed {0};
    std::uint64_t size {0};
    std::uint32_t crc {0};
    int method {0};
};

std::vector<ZipDirectoryRecord> readZipDirectory(const std::string &fileName)
{
    constexpr std::uint32_t endSig = 0x06054b50;
    constexpr std::uint32_t end64Sig = 0x06064b50;
    constexpr std::uint32_t locatorSig = 0x07064b50;
    constexpr std::uint32_t entrySig = 0x02014b50;
    constexpr std::size_t endSize = 22;
    constexpr std::size_t locatorSize = 20;
    constexpr std::size_t end64Size = 56;
    constexpr std::size_t entrySize = 46;

    Base::ifstream in(Base::FileInfo(fileName), std::ios::in | std::ios::binary);
    if (!in)
        throw std::runtime_error("cannot open the archive");
    in.seekg(0, std::ios::end);
    const std::uint64_t size = std::uint64_t(std::streamoff(in.tellg()));
    if (size < endSize)
        throw std::runtime_error("not a zip archive: too short");

    // The end record is the archive's last 22 bytes and its comment, which
    // is at most 65535 bytes; the zip64 locator sits right before it.
    const std::uint64_t tailSize = std::min<std::uint64_t>(size, endSize + 0xFFFF + locatorSize);
    std::vector<unsigned char> tail(tailSize);
    in.seekg(std::streamoff(size - tailSize));
    if (!in.read(reinterpret_cast<char*>(tail.data()), std::streamsize(tailSize)))
        throw std::runtime_error("cannot read the end of the archive");
    std::int64_t end = -1;
    for (std::int64_t i = std::int64_t(tailSize - endSize); i >= 0; --i) {
        if (zipLe32(&tail[i]) == endSig
                && std::uint64_t(i) + endSize + zipLe16(&tail[i + 20]) == tailSize) {
            end = i;
            break;
        }
    }
    if (end < 0)
        throw std::runtime_error("not a zip archive: no end-of-central-directory record");
    const unsigned char *rec = &tail[end];
    std::uint64_t count = zipLe16(rec + 10);
    std::uint64_t dirSize = zipLe32(rec + 12);
    std::uint64_t dirOffset = zipLe32(rec + 16);
    // Where the directory must end: at the end record, or at the zip64 one.
    std::uint64_t dirEnd = size - tailSize + std::uint64_t(end);
    if (end >= std::int64_t(locatorSize)
            && zipLe32(&tail[end - locatorSize]) == locatorSig) {
        const std::uint64_t at = zipLe64(&tail[end - locatorSize + 8]);
        unsigned char rec64[end64Size];
        if (at + end64Size > size)
            throw std::runtime_error("zip64 end record past the end of the archive");
        in.seekg(std::streamoff(at));
        if (!in.read(reinterpret_cast<char*>(rec64), std::streamsize(end64Size))
                || zipLe32(rec64) != end64Sig)
            throw std::runtime_error("bad zip64 end-of-central-directory record");
        count = zipLe64(rec64 + 32);
        dirSize = zipLe64(rec64 + 40);
        dirOffset = zipLe64(rec64 + 48);
        dirEnd = at;
    }
    // Subtracted, not added: zip64 values are 64 bits, and a sum can wrap
    // round to look right with a directory of any size behind it.
    if (dirOffset > dirEnd || dirEnd - dirOffset != dirSize)
        throw std::runtime_error("the central directory does not end where the end record begins");
    // A directory record is 46 bytes at least: a count it cannot hold is a
    // damaged end record, and not a reason to reserve that much.
    if (count > dirSize / entrySize)
        throw std::runtime_error("more entries than the central directory can hold");

    std::vector<unsigned char> dir(dirSize);
    in.seekg(std::streamoff(dirOffset));
    if (dirSize && !in.read(reinterpret_cast<char*>(dir.data()), std::streamsize(dirSize)))
        throw std::runtime_error("cannot read the central directory");

    std::vector<ZipDirectoryRecord> entries;
    entries.reserve(count);
    std::size_t pos = 0;
    for (std::uint64_t n = 0; n < count; ++n) {
        if (pos + entrySize > dir.size() || zipLe32(&dir[pos]) != entrySig)
            throw std::runtime_error("bad central directory record");
        const unsigned char *e = &dir[pos];
        const std::size_t nameLen = zipLe16(e + 28);
        const std::size_t extraLen = zipLe16(e + 30);
        const std::size_t commentLen = zipLe16(e + 32);
        if (pos + entrySize + nameLen + extraLen + commentLen > dir.size())
            throw std::runtime_error("central directory record past the directory");
        std::uint64_t offset = zipLe32(e + 42);
        std::uint64_t size = zipLe32(e + 24);
        std::uint64_t packed = zipLe32(e + 20);
        if (offset == 0xFFFFFFFFU || size == 0xFFFFFFFFU || packed == 0xFFFFFFFFU) {
            // The zip64 extra field holds, in this order, those of the
            // uncompressed size, the compressed size and the offset that
            // the record gives as all ones.
            const unsigned char *x = e + entrySize + nameLen;
            const unsigned char *xEnd = x + extraLen;
            bool found = offset != 0xFFFFFFFFU;
            while (x + 4 <= xEnd) {
                const std::uint16_t id = zipLe16(x);
                const std::size_t len = zipLe16(x + 2);
                if (x + 4 + len > xEnd)
                    break;
                if (id == 0x0001) {
                    std::size_t at = 4;
                    for (std::uint64_t *value : {&size, &packed, &offset}) {
                        if (*value != 0xFFFFFFFFU)
                            continue;
                        if (at + 8 > 4 + len)
                            break;
                        *value = zipLe64(x + at);
                        at += 8;
                        if (value == &offset)
                            found = true;
                    }
                    break;
                }
                x += 4 + len;
            }
            if (!found)
                throw std::runtime_error("zip64 offset missing from its extra field");
        }
        if (offset > dirOffset || dirOffset - offset < 30 + nameLen)
            throw std::runtime_error("an entry's local header lies past the central directory");
        entries.push_back({std::string(reinterpret_cast<const char*>(e + entrySize), nameLen),
                           offset, packed, size, zipLe32(e + 16), zipLe16(e + 10)});
        pos += entrySize + nameLen + extraLen + commentLen;
    }
    return entries;
}
}

Base::ArchiveContents::ArchiveContents()
    : _hash(std::make_unique<QCryptographicHash>(QCryptographicHash::Sha256))
{}

Base::ArchiveContents::~ArchiveContents() = default;

void Base::ArchiveContents::add(const std::string& name, std::uint64_t size, std::uint32_t crc)
{
    if (std::exchange(_first, false) && name == archiveNoteName())
        return;
    // No name holds a zero, so no two lists give one text
    std::string text = name;
    text += '\0';
    text += std::to_string(size) + ' ' + std::to_string(crc) + '\n';
    _hash->addData(QByteArray::fromRawData(text.data(), static_cast<qsizetype>(text.size())));
}

std::string Base::ArchiveContents::result() const
{
    return _hash->result().toHex().toStdString();
}

std::string Base::archiveContents(const std::string& fileName)
{
    try {
        ArchiveContents contents;
        for (const auto& entry : readZipDirectory(fileName))
            contents.add(entry.name, entry.size, entry.crc);
        return contents.result();
    }
    catch (const std::exception&) {
        return {};
    }
}

std::string Base::ZipFileReader::contents() const
{
    ArchiveContents contents;
    for (const auto& name : _entryOrder) {
        const Listed& listed = _entries.at(name);
        contents.add(name, listed.size, listed.crc);
    }
    return contents.result();
}

const char* Base::archiveNoteName()
{
    return "README.txt";
}

bool Base::beginsWithArchiveNote(std::istream& archive)
{
    constexpr std::uint32_t localSig = 0x04034b50;
    // Read before, perhaps to its end: zipios goes back to the start as well
    archive.clear();
    archive.seekg(0);
    const std::string note = archiveNoteName();
    std::array<unsigned char, 30> header {};
    std::string name(note.size(), '\0');
    const bool begins =
        archive.read(reinterpret_cast<char*>(header.data()), std::streamsize(header.size()))
        && zipLe32(header.data()) == localSig && zipLe16(&header[26]) == note.size()
        && archive.read(name.data(), std::streamsize(name.size())) && name == note;
    archive.clear();
    archive.seekg(0);
    return begins;
}

namespace
{
/// Read in turn, the entries of some programs cannot be told from each other:
/// all but the first counted as missing, and the next save left them out
void refuseUnknownLengths(const zipios::ZipInputStream& entries, const std::string& fileName)
{
    if (entries.isLengthUnknown()) {
        THROWM(Base::FileException,
               "The file is incomplete or damaged: the list of its entries cannot be read, and "
               "they do not say their length",
               fileName.c_str())
    }
}

void passOverArchiveNote(zipios::ZipInputStream& entries, const std::string& fileName)
{
    refuseUnknownLengths(entries, fileName);
    try {
        entries.getNextEntry();
    }
    catch (const std::exception&) {
        THROWM(Base::FileException,
               "The file is incomplete or damaged: it has no Document.xml",
               fileName.c_str())
    }
}

}  // namespace

std::unique_ptr<zipios::ZipInputStream> Base::openArchive(std::istream& archive)
{
    const bool note = beginsWithArchiveNote(archive);
    auto entries = openFirst(std::string(), [&]() {
        return std::make_unique<zipios::ZipInputStream>(archive);
    });
    if (note) {
        passOverArchiveNote(*entries, std::string());
    }
    refuseUnknownLengths(*entries, std::string());
    return entries;
}

std::unique_ptr<zipios::ZipInputStream> Base::openArchive(const std::string& fileName)
{
    bool note = false;
    {
        Base::ifstream archive(Base::FileInfo(fileName), std::ios::in | std::ios::binary);
        note = beginsWithArchiveNote(archive);
    }
    auto entries = openFirst(fileName, [&]() {
        return std::make_unique<zipios::ZipInputStream>(fileName);
    });
    if (note) {
        passOverArchiveNote(*entries, fileName);
    }
    refuseUnknownLengths(*entries, fileName);
    return entries;
}

std::size_t Base::ZipFileReader::directoryReads()
{
    return zipDirectoryReads.load();
}

Base::ZipFileReader::ZipFileReader(const std::string &fileName, Base::XMLReader *parent)
    :Base::Reader(fileName, parent)
    ,_fileName(fileName)
    ,_handles(std::make_shared<HandlePool>(fileName))
{
    ++zipDirectoryReads;
    try {
        // Entries are opened by local-header offset afterwards, on a
        // handle of the pool's: the directory is all that is kept.
        bool first = true;
        for (auto &entry : readZipDirectory(fileName)) {
            // A text in front is no part of the document
            if (std::exchange(first, false) && entry.name == archiveNoteName())
                continue;
            const Listed listed {std::streamoff(entry.offset), entry.packed, entry.size,
                                 entry.crc, entry.method};
            if (_entries.emplace(entry.name, listed).second)
                _entryOrder.push_back(std::move(entry.name));
        }
    } catch (const std::exception &e) {
        THROWM(Base::FileException, e.what(), fileName.c_str());
    }
    if (_entryOrder.empty())
        THROWM(Base::FileException, "Empty project archive", fileName.c_str());
    // Stream the document's main XML, its first entry, through this
    // reader, as the forward-only reader did.
    _mainStream = openFirst(fileName, [&]() { return openEntry(_entryOrder.front()); });
    rdbuf(_mainStream->rdbuf());
}

Base::ZipFileReader::~ZipFileReader() = default;

bool Base::ZipFileReader::hasEntry(const std::string &name) const
{
    return _entries.count(name) != 0;
}

std::unique_ptr<zipios::ZipInputStream>
Base::ZipFileReader::openEntry(const std::string &name) const
{
    auto it = _entries.find(name);
    if (it == _entries.end())
        return nullptr;
    auto stream = std::make_unique<HandlePool::EntryStream>(_handles, it->second.offset);
    // By the directory, which is what a zip program goes by
    stream->expect(it->second.crc, it->second.size, it->second.packed);
    return stream;
}

std::shared_ptr<const Base::StoredEntry>
Base::ZipFileReader::storedEntry(const std::string &name) const
{
    auto it = _entries.find(name);
    if (it == _entries.end())
        return {};
    const Listed &listed = it->second;
    HandlePool::Lease lease(_handles);
    std::istream &in = *lease.handle;
    in.clear();
    in.seekg(0, std::ios::end);
    const std::uint64_t end = std::uint64_t(std::streamoff(in.tellg()));
    // Bytes that are there and do not come are the disk's, or another program's
    // that keeps them: no damage, and there to be asked for again
    const auto refused = [&]() -> std::shared_ptr<const StoredEntry> {
        return laterEntry(name);
    };
    unsigned char header[30];
    in.seekg(listed.offset);
    if (!in.read(reinterpret_cast<char*>(header), sizeof(header))) {
        if (std::uint64_t(listed.offset) + sizeof(header) <= end)
            return refused();
        return {};
    }
    // The entry's own header has the length of what comes before its data. Where
    // that is damaged as well, this program writes nothing but the name there
    const bool sound = zipLe32(header) == 0x04034b50 && zipLe16(header + 26) == name.size();
    const std::uint64_t start = std::uint64_t(listed.offset) + sizeof(header) + name.size()
        + (sound ? zipLe16(header + 28) : 0);
    if (start > end || end - start < listed.packed)
        return {};
    auto entry = std::make_shared<StoredEntry>();
    entry->method = listed.method;
    entry->crc = listed.crc;
    entry->size = listed.size;
    entry->data.resize(static_cast<std::size_t>(listed.packed));
    in.seekg(std::streamoff(start));
    if (!in.read(entry->data.data(), std::streamsize(listed.packed)))
        return refused();
    return entry;
}

std::shared_ptr<Base::StoredEntry>
Base::ZipFileReader::laterEntry(const std::string &name) const
{
    auto entry = laterEntry(getFileName(), name);
    if (auto it = _entries.find(name); it != _entries.end()) {
        const Listed listed = it->second;
        entry->method = listed.method;
        entry->crc = listed.crc;
        entry->size = listed.size;
        entry->setLater(fetchFrom(getFileName(), name, [listed](const StoredEntry &found) {
            // The file may have been written since, by a save of this document
            return found.crc == listed.crc && found.size == listed.size;
        }));
    }
    return entry;
}

std::shared_ptr<Base::StoredEntry>
Base::ZipFileReader::laterEntry(const std::string &fileName, const std::string &name)
{
    auto entry = std::make_shared<StoredEntry>();
    entry->setLater(fetchFrom(fileName, name, [](const StoredEntry &) { return true; }));
    return entry;
}

std::function<Base::StoredEntry::Fetched(Base::StoredEntry&)>
Base::ZipFileReader::fetchFrom(const std::string &fileName, const std::string &name,
                               std::function<bool(const StoredEntry&)> isIt)
{
    return [fileName, name, isIt = std::move(isIt)](StoredEntry &wanted) {
        // On a drive that dropped there is no file, and none was taken away
        if (!FileInfo(fileName).exists())
            return StoredEntry::Fetched::Refused;
        std::shared_ptr<const StoredEntry> found;
        try {
            const ZipFileReader again(fileName);
            if (!again.hasEntry(name))
                return StoredEntry::Fetched::Gone;
            found = again.storedEntry(name);
        }
        catch (const Base::MemoryException &) {
            throw;
        }
        catch (const Base::Exception &) {
            return StoredEntry::Fetched::Refused;
        }
        if (found && found->isRefused())
            return StoredEntry::Fetched::Refused;
        if (!found || !isIt(*found))
            return StoredEntry::Fetched::Gone;
        wanted.method = found->method;
        wanted.crc = found->crc;
        wanted.size = found->size;
        wanted.data = found->data;
        return StoredEntry::Fetched::Read;
    };
}

void Base::ZipFileReader::readFiles(XMLReader &xmlReader)
{
    const auto &FileList = xmlReader.getFileList();
    Base::SequencerLauncher seq("Importing project files...", FileList.size());

    FC_DURATION_DECL_INIT(dParse);
    std::map<std::string, std::pair<std::size_t, FC_DURATION>> kinds;
    FC_TIME_INIT(tParse);

    // Entries nobody registered for may still have an owner -- shared
    // included files are written once and referred to from anywhere.
    // Serve them first: the consumers queue up while the document XML is
    // parsed and are dispatched after this walk, so before-the-owners is
    // as early as the content can matter. The name filter keeps this
    // from opening the thousands of entries the handler would refuse.
    std::unordered_set<std::string> consumed;
    consumed.insert(_entryOrder.front());
    if (xmlReader.hasArchiveHandler()) {
        for (std::size_t i = 1; i < _entryOrder.size(); ++i) {
            const std::string &name = _entryOrder[i];
            if (!xmlReader.wantsArchiveEntry(name))
                continue;
            if (offerEntry(name, [&]() {
                    auto stream = openEntry(name);
                    Base::ZipReader zipreader(*stream, name, &xmlReader);
                    return xmlReader.handleArchiveEntry(name, zipreader);
                }))
                consumed.insert(name);
        }
    }

    // Registered files, in registration order. The list grows while it
    // is walked -- a nested document restored from one entry registers
    // entries of its own -- so the size is re-read every iteration and
    // the entry is copied before its consumer runs.
    std::size_t deferred = 0;
    for (std::size_t i = 0; i < FileList.size(); ++i) {
        FileEntry entry = FileList[i];
        if (consumed.count(entry.FileName) || !hasEntry(entry.FileName)) {
            // Not an error as such: e.g. a document saved without GUI serves
            // no GuiDocument.xml. The one that asked knows what it is without.
            XMLReader::fileNotThere(entry);
            continue;
        }
        if (xmlReader.deferFileEntry(entry.FileName, entry.Object)) {
            ++deferred;
            seq.next();
            continue;
        }
        FC_DURATION_PLUS(dParse, tParse);
        const auto unreadable = [&]() {
            XMLReader::fileUnreadable(entry, storedEntry(entry.FileName));
        };
        try {
            // Inside the guard: an entry the central directory promises but
            // the archive cannot deliver throws from the open, and one bad
            // entry must cost its own consumer, not the rest of the load --
            // which is what the forward-only walk did by construction.
            auto stream = openEntry(entry.FileName);
            Base::ZipReader zipreader(*stream, entry.FileName, &xmlReader);
            xmlReader.serveEntry(zipreader, entry.Object, entry.FileName);
        } catch(const Base::MemoryException &) {
            // Memory that is gone is no damage of the file
            throw;
        } catch(const std::bad_alloc &) {
            throw;
        } catch(Base::AbortException &e) {
            e.ReportException();
            FC_ERR("User abort when reading embedded file: " << entry.FileName);
            throw;
        } catch(Base::Exception &e) {
            e.ReportException();
            FC_ERR("Reading failed from embedded file: " << entry.FileName);
            unreadable();
        } catch(...) {
            FC_ERR("Reading failed from embedded file: " << entry.FileName);
            unreadable();
        }
        auto pos = entry.FileName.rfind('.');
        auto &kind = kinds[pos == std::string::npos ? std::string("(none)")
                                                    : entry.FileName.substr(pos + 1)];
        ++kind.first;
        kind.second += Base::GetDuration(tParse);
        seq.next();
    }

    FC_DURATION_PLUS(dParse, tParse);
    if (FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG)) {
        std::stringstream ss;
        ss << "readFiles(random access) " << getFileName() << ": "
           << _entryOrder.size() << " entries, "
           << FileList.size() << " registered, "
           << deferred << " deferred, other " << dParse.count() << 's';
        for (const auto &v : kinds)
            ss << ", " << v.first << ' ' << v.second.first << '/'
               << v.second.second.count() << 's';
        FC_LOG(ss.str());
    }
}

// ----------------------------------------------------------

Base::FileReader::FileReader(const Base::FileInfo &fi,
        const std::string &name, Base::XMLReader *parent)
    :Base::Reader(name.size()?name:fi.fileName(),parent)
    ,_dir(fi.dirPath())
    ,_path(fi.filePath())
    ,_stream(fi,std::ios::in|std::ios::binary)
{
    this->rdbuf(_stream.rdbuf());
}

std::shared_ptr<const Base::StoredEntry> Base::FileReader::storedEntry()
{
    auto entry = std::make_shared<StoredEntry>();
    _stream.clear();
    _stream.seekg(0);
    entry->data.assign(std::istreambuf_iterator<char>(_stream), std::istreambuf_iterator<char>());
    const FileInfo file(_path);
    const auto whole = [](StoredEntry &read) {
        read.size = read.data.size();
        read.crc = static_cast<std::uint32_t>(
            crc32_z(0, reinterpret_cast<const Bytef*>(read.data.data()), read.data.size()));
    };
    if (_stream.bad() || entry->data.size() < file.size()) {
        // The disk's, or another program's that keeps them: asked for again later
        entry->data.clear();
        entry->setLater([file, whole](StoredEntry &wanted) {
            Base::ifstream again(file, std::ios::in | std::ios::binary);
            std::string data;
            if (again)
                data.assign(std::istreambuf_iterator<char>(again), std::istreambuf_iterator<char>());
            if (!again || again.bad() || data.size() < file.size())
                return StoredEntry::Fetched::Refused;
            wanted.data = std::move(data);
            whole(wanted);
            return StoredEntry::Fetched::Read;
        });
        return entry;
    }
    whole(*entry);
    return entry;
}

void Base::FileReader::readFiles(Base::XMLReader &xmlReader) {
    const auto &FileList = xmlReader.getFileList();
    Base::SequencerLauncher seq("Importing project files...", FileList.size());
    std::string dirname = Base::FileInfo(_dir).fileName();
    Base::InnerFolder folder(_dir);
    for(size_t i=0; i<FileList.size(); ++i) {
        // A copy: the list grows while it is walked -- a nested document
        // restored from one entry registers entries of its own -- and may
        // move under a reference (register 692)
        const FileEntry entry = FileList[i];
        // The document's folder has its files, and nothing else is read for
        // one of them (register 968)
        if (!Base::isInnerName(entry.FileName)) {
            const std::string msg = "Not a file of this document: " + entry.FileName;
            FC_ERR(msg);
            entry.Object->SetRestoreError(msg.c_str());
            XMLReader::fileNotThere(entry);
            seq.next();
            continue;
        }
        Base::FileInfo fi(_dir+'/'+entry.FileName);
        const std::string keptName = StoredEntry::folderName(entry.FileName);
        const std::string kept = _dir + '/' + keptName;
        // nor through a link in it
        if ((fi.exists() && !folder.has(entry.FileName))
            || (Base::FileInfo(kept).exists() && !folder.has(keptName))) {
            const std::string msg = "Not a file of this document's folder: " + entry.FileName;
            FC_ERR(msg);
            entry.Object->SetRestoreError(msg.c_str());
            XMLReader::fileNotThere(entry);
            seq.next();
            continue;
        }
        const auto unreadable = [&]() {
            XMLReader::fileUnreadable(entry, Base::FileReader(fi).storedEntry());
        };
        // Not read when it was saved, and kept as it was (Writer::writeUnread())
        if (!fi.exists() && Base::FileInfo(kept).exists()) {
            FC_ERR("Reading failed: " << kept);
            std::shared_ptr<const StoredEntry> stored;
            try {
                stored = Base::ZipFileReader(kept).storedEntry(entry.FileName);
            } catch(const Base::Exception &e) {
                e.ReportException();
            }
            XMLReader::fileUnreadable(entry, std::move(stored));
            seq.next();
            continue;
        }
        if (!fi.exists()
            && (entry.FileName == "GuiDocument.xml"
                || entry.FileName == "thumbnails/Thumbnail.png")) {
            // A folder saved without the window has neither, nor a picture where none is
            // wanted, and nothing is wrong with it
            FC_LOG("No " << fi.filePath());
            XMLReader::fileNotThere(entry);
            seq.next();
            continue;
        }
        try {
            Base::FileReader freader(fi, dirname+'/'+entry.FileName, &xmlReader);
            if(!freader._stream.is_open()) {
                std::string msg("Failed to open ");
                msg += fi.filePath();
                FC_ERR(msg);
                // By its name in the document: the folder may be one of a
                // recovery, gone in a moment (register 1492)
                entry.Object->SetRestoreError(
                    ("Its file " + entry.FileName + " is missing in the document").c_str());
                XMLReader::fileNotThere(entry);
            } else
                xmlReader.serveEntry(freader, entry.Object, entry.FileName);
        } catch(const Base::MemoryException &) {
            // Memory that is gone is no damage of the file
            throw;
        } catch(const std::bad_alloc &) {
            throw;
        } catch(Base::AbortException &e) {
            e.ReportException();
            FC_ERR("User abort when reading: " << fi.filePath());
            throw;
        } catch(Base::Exception &e) {
            e.ReportException();
            FC_ERR("Reading failed: " << fi.filePath());
            unreadable();
        }
        catch(...) {
            // For any exception we just continue with the next file.
            // It doesn't matter if the last reader has read more or
            // less data than the file size would allow.
            // All what we need to do is to notify the user about the
            // failure.
            FC_ERR("Reading failed: " << fi.filePath());
            unreadable();
        }
        seq.next();
    }
}
