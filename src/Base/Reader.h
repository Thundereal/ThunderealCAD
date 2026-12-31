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

#ifndef BASE_READER_H
#define BASE_READER_H

#include <bitset>
#include <map>
#include <memory>
#include <sstream>
#include <functional>
#include <string>
#include <type_traits>
#include <unordered_map>
#include <vector>

#include <xercesc/framework/XMLPScanToken.hpp>
#include <xercesc/sax2/Attributes.hpp>
#include <xercesc/sax2/DefaultHandler.hpp>

#include <boost/iostreams/concepts.hpp>

#include "FileInfo.h"
#include "Writer.h"
#include "Stream.h"

class QCryptographicHash;

namespace zipios
{
class ZipInputStream;
}

XERCES_CPP_NAMESPACE_BEGIN
class DefaultHandler;
class SAX2XMLReader;
XERCES_CPP_NAMESPACE_END

namespace Base
{

class Reader;

/** The XML reader class
 * This is an important helper class for the store and retrieval system
 * of objects in FreeCAD. These classes mainly inherit the App::Persitance
 * base class and implement the Restore() method.
 *  \par
 * The reader gets mainly initialized by the App::Document on retrieving a
 * document out of a file. From there subsequently the Restore() method will
 * by called on all object stored.
 *  \par
 * A simple example is the Restore of App::PropertyString:
 *  \code
void PropertyString::Save (short indent,std::ostream &str)
{
    str << "<String value=\"" <<  _cValue.c_str() <<"\"/>" ;
}

void PropertyString::Restore(Base::Reader &reader)
{
    // read my Element
    reader.readElement("String");
    // get the value of my Attribute
    _cValue = reader.getAttribute("value");
}

 *  \endcode
 *  \par
 *  An more complicated example is the retrieval of the App::PropertyContainer:
 *  \code
void PropertyContainer::Save (short indent,std::ostream &str)
{
    std::map<std::string,Property*> Map;
    getPropertyMap(Map);

    str << ind(indent) << "<Properties Count=\"" << Map.size() << "\">" << endl;
    std::map<std::string,Property*>::iterator it;
    for(it = Map.begin(); it != Map.end(); ++it)
    {
        str << ind(indent+1) << "<Property name=\"" << it->first << "\" type=\"" <<
it->second->getTypeId().getName() << "\">" ; it->second->Save(indent+2,str); str << "</Property>" <<
endl;
    }
    str << ind(indent) << "</Properties>" << endl;
}

void PropertyContainer::Restore(Base::Reader &reader)
{
    reader.readElement("Properties");
    int Cnt = reader.getAttributeAsInteger("Count");

    for(int i=0 ;i<Cnt ;i++)
    {
        reader.readElement("Property");
        string PropName = reader.getAttribute("name");
        Property* prop = getPropertyByName(PropName.c_str());
        if(prop)
            prop->Restore(reader);

        reader.readEndElement("Property");
    }
    reader.readEndElement("Properties");
}
 *  \endcode
 * \see Base::Persistence
 * \author Juergen Riegel
 */
class BaseExport XMLReader: public XERCES_CPP_NAMESPACE_QUALIFIER DefaultHandler
{
public:
    enum ReaderStatus
    {
        PartialRestore =
            0,  // This bit indicates that a partial restore took place somewhere in this Document
        PartialRestoreInDocumentObject = 1,  // This bit is local to the DocumentObject being read
                                             // indicating a partial restore therein
        PartialRestoreInProperty = 2,        // Local to the Property
        PartialRestoreInObject = 3           // Local to the object partially restored itself
    };
    /// open the file and read the first element
    XMLReader(Base::Reader &reader, std::size_t bufsize=16*1024);
    XMLReader(const char *name, std::istream &, std::size_t bufsize=16*1024);
    ~XMLReader() override;

    /** @name boost iostream device interface */
    //@{
    using category = boost::iostreams::source_tag;
    using char_type = char;
    std::streamsize read(char_type* s, std::streamsize n);
    //@}

    bool isValid() const
    {
        return _valid;
    }
    /** What the parser said when it failed, empty while it has not: a file
     * cut short, or damaged. The parser cannot go on after it, so every read
     * after it throws this again without asking the parser (register 495).
     * parseFailureLine() is the line it failed at.
     */
    const std::string& parseFailure() const
    {
        return _failure;
    }
    long parseFailureLine() const
    {
        return _failureLine;
    }
    bool isVerbose() const
    {
        return _verbose;
    }
    void setVerbose(bool on)
    {
        _verbose = on;
    }

    /** @name Parser handling */
    //@{
    /// get the local name of the current Element
    const char* localName() const;
    /// get the current element level
    int level() const;
    /** read until a start element is found (\<name\>) or start-end element (\<name/\>) (with special name if given)
     *
     * @param ElementName: element name to look for. If NULL, then th
     * parse will return when encounter any start element. If not NULL,
     * then the parse will only search within the current element for
     * any child element start with this name, and throw exception if
     * not found.
     *
     * @param guard: The guard is used to protect against over reading when
     * calling readEndElement(). When the guard is not given, it is possible
     * for the matching readEndElement() call to acsend above the current level
     * (at the time of calling readElement()) and look for end element in
     * parent or sibling elements, potentially skipping elements in between
     * without caller noticing. If the guard is given, it will be assigned the
     * element level immediate above the found start element, and you must pass
     * the same pointered integer when calling readEndElement() to disarm the
     * guard. Every following call of read(End)Element() will check if the
     * current level goes above the current guard, and throw exception if it
     * does. The reader internally keeps a stack of guards, so you can setup
     * additional guard when calling readElement() at deeper level.
     */
    void readElement   (const char* ElementName=nullptr, int *guard=nullptr);

    /// return true if the end of an element is reached, false otherwise
    bool isEndOfElement() const;

    /// return true if the on the start of the document, false otherwise
    bool isStartOfDocument() const;

    /// return true if the end of the document is reached, false otherwise
    bool isEndOfDocument() const;

    /// Read in the next element. Return true if it succeeded and false otherwise
    bool readNextElement();

    /** read until an end element is found
     *
     * @param ElementName: optional end element name to look for. If given, then
     * the parser will read until this name is found.
     *
     * @param guard: optional level guard. @sa readElement().
     */
    void readEndElement(const char* ElementName=nullptr, int *guard=nullptr);

    /** Capture the current element's content as XML text instead of parsing it
     *
     * To be called right after readElement() has read the element whose
     * content is to be captured. Consumes the reader up to the element's end
     * tag -- which is left as the current position, so a readEndElement()
     * for the element still matches -- and appends everything in between to
     * \a out, re-serialized with the same escaping the writer used. The
     * captured text can later be replayed through a fresh XMLReader wrapped
     * in any root element, which is what lets a restore park a subtree and
     * apply it after the load has let go.
     */
    void captureChildren(std::string &out);

    /** Capture the current element, tags included, as XML text
     *
     * Same contract as captureChildren(), with the element's own start and
     * end tag re-serialized around the content -- the form a caller wants
     * when the fragment is replayed on its own.
     */
    void captureElement(std::string &out);

    /** Read element character content and save to a file
     *
     *  @param filename: file name to save into
     *  @param base64: whether to decode data with base64 before saving
     *
     *  This function assumes you are in the middle of an element, or else
     *  exception will be thrown.
     */
    void readCharacters(const char* filename, CharStreamFormat format = CharStreamFormat::Raw);
    /** Read element base-64 encoded character content and save to a file
     *
     *  @param filename: file name to save into
     *
     *  This function assumes you are in the middle of an element, or else
     *  exception will be thrown.
     */
    void readBase64(const char* filename)
    {
        readCharacters(filename, CharStreamFormat::Base64Encoded);
    }
    /** Read element character content as text string
     *
     *  This function reads the entire character content of the current element
     *  and return it as a string. This function assumes you are in the middle
     *  of an element, or else exception will be thrown.
     *
     *  For more memory efficient reading of large amount of characters,
     *  consider using beginCharStream().
     */
    std::string readCharacters();
    /** Obtain an input stream for reading characters
     *
     *  @param format: character stream format
     *
     *  @return Return a input stream for reading characters. The stream will be
     *  auto destroyed when you call with readElement() or readEndElement(), or
     *  you can end it explicitly with endCharStream().
     */
    std::istream& beginCharStream(CharStreamFormat format = CharStreamFormat::Raw);

    /** Create an input stream for reading base 64 encoded binary data
     *
     * @return Returns an input stream.
     */
    std::istream& beginBase64Stream()
    {
        return beginCharStream(CharStreamFormat::Base64Encoded);
    }

    /// Manually end the current character stream
    void endCharStream();
    /// Obtain the current character stream
    std::istream& charStream();
    //@}

    /** @name Attribute handling */
    //@{
    /// get the number of attributes of the current element
    unsigned int getAttributeCount() const;
    /// check if the read element has a special attribute
    bool hasAttribute(const char* AttrName) const;
    /// return the named attribute as an integer (does type checking)
    long getAttributeAsInteger(const char* AttrName, const char *def=nullptr) const;
    unsigned long getAttributeAsUnsigned(const char* AttrName, const char *def=nullptr) const;
    /// return the named attribute as a double floating point (does type checking)
    double getAttributeAsFloat(const char* AttrName, const char *def=nullptr) const;
    /// return the named attribute as a double floating point (does type checking)
    const char* getAttribute(const char* AttrName, const char *def=nullptr) const;

private:
    /* Upstream's typed attribute accessors, added alongside the four above.
     *
     * Purely additive: every existing call keeps resolving to the
     * non-template getAttribute(), which wins overload resolution against
     * an equally good template, and none of these can deduce T from the
     * arguments alone -- a caller has to name it.
     *
     * The types the out-of-line template is instantiated for. Naming them
     * makes an unsupported T a compile error at the call site instead of a
     * link error at the end of the build.
     */
    template<typename T>
    static constexpr bool instantiated = std::is_same_v<T, bool> || std::is_same_v<T, const char*>
        || std::is_same_v<T, double> || std::is_same_v<T, int> || std::is_same_v<T, long>
        || std::is_same_v<T, unsigned long>;

public:
    /// return the named attribute as T (does type checking); if missing return defaultValue
    template<typename T>
        requires Base::XMLReader::instantiated<T>
    T getAttribute(const char* AttrName, T defaultValue) const;

    /// No default? Will throw an exception if not found!
    template<typename T>
        requires Base::XMLReader::instantiated<T>
    T getAttribute(const char* AttrName) const;

    /// Anything constructible from the raw string, e.g. std::string
    template<typename T>
    T getAttribute(const char* AttrName) const
    {
        return T(getAttribute<const char*>(AttrName));
    }
    template<typename T>
    T getAttribute(const char* AttrName, T defaultValue) const
    {
        return T(getAttribute<const char*>(AttrName, defaultValue));
    }

    /// Enum classes
    template<typename T>
        requires std::is_enum_v<T>
    T getAttribute(const char* AttrName, T defaultValue) const
    {
        return static_cast<T>(
            getAttribute<unsigned long>(AttrName, static_cast<unsigned long>(defaultValue)));
    }
    /// Enum classes
    template<typename T>
        requires std::is_enum_v<T>
    T getAttribute(const char* AttrName) const
    {
        return static_cast<T>(getAttribute<unsigned long>(AttrName));
    }
    //@}

    /** @name additional file reading */
    //@{
    /// add a read request of a persistent object
    const char *addFile(const char* Name, Base::Persistence *Object);
    /// add a read request of a persistent object
    const char *addFile(const std::string &Name, Base::Persistence *Object) {
        return addFile(Name.c_str(),Object);
    }
    /// process the requested file writes
    void readFiles();

    struct FileEntry {
        std::string FileName;
        Base::Persistence *Object;
    };
    const std::vector<FileEntry> &getFileList() const;
    /// Tell the one who asked for this file that the document has none of the name
    static void fileNotThere(const FileEntry &entry);
    /// Tell the one who asked for this file that it cannot be read: with what is
    /// there of it, if that could be had
    static void fileUnreadable(const FileEntry &entry, std::shared_ptr<const StoredEntry> stored);

    /** Consumer for archive entries that belong to no registered reader.
     *
     * readFiles() matches entries to consumers by walking both lists forward
     * in step, which requires the archive to hold them in registration order.
     * Content that is not owned by a single property cannot satisfy that --
     * shared included files are written once but referred to from anywhere --
     * so such entries are offered to this handler first, and one that returns
     * true consumes the entry without disturbing the match cursor.
     */
    using ArchiveHandler = std::function<bool(const std::string &, Base::Reader &)>;
    /** Name-only predicate telling whether the handler wants an entry.
     *
     * The forward-only walk offers every entry for free -- its stream is
     * already positioned there -- but a random-access reader has to open
     * an entry before it can offer content, so it asks this first and
     * skips the open for entries the handler would refuse anyway.
     */
    using ArchiveFilter = std::function<bool(const std::string &)>;
    void setArchiveHandler(ArchiveHandler handler, ArchiveFilter filter = {}) {
        _archiveHandler = std::move(handler);
        _archiveFilter = std::move(filter);
    }
    /// Offer an entry to the handler; true when it took it.
    bool handleArchiveEntry(const std::string &name, Base::Reader &reader) const {
        return wantsArchiveEntry(name) && _archiveHandler(name, reader);
    }
    bool hasArchiveHandler() const { return static_cast<bool>(_archiveHandler); }
    /// Whether the handler exists and its filter (if any) accepts \a name.
    bool wantsArchiveEntry(const std::string &name) const {
        return _archiveHandler && (!_archiveFilter || _archiveFilter(name));
    }

    /** Deferred serving of registered files.
     *
     * A random-access archive walk consults this before serving a
     * registered entry; true means the installer took ownership of the
     * entry -- recorded it, and will reopen and serve it later -- so the
     * walk skips the consumer's RestoreDocFile. Meaningless for the
     * forward-only walk, which cannot reopen anything and ignores it.
     */
    using FileDeferrer = std::function<bool(const std::string &, Base::Persistence *)>;
    void setFileDeferrer(FileDeferrer deferrer) { _fileDeferrer = std::move(deferrer); }

    /** Hand the bytes of every entry readFiles() serves to `sink`, by name.
     *
     * The transaction log's version manifest wants each XML entry of the
     * file as found (docs/TransactionLogJournal.md sec 16.1, 16.6): the readers
     * tap the entry's Reader around RestoreDocFile() and pass on what
     * streamed, drained to the end. Blob entries go through the archive
     * handler, not through this.
     */
    using EntrySink = std::function<void(const std::string&, std::string)>;
    void setEntrySink(EntrySink sink) { _entrySink = std::move(sink); }
    bool hasEntrySink() const { return static_cast<bool>(_entrySink); }
    /** RestoreDocFile() on `object` from `entry`, tapped for the sink if one is
     * set. Throws where the entry is not what the archive says it is, whatever
     * the object made of it. Whoever calls tells the object (fileUnreadable()).
     */
    void serveEntry(Base::Reader& entry, Base::Persistence* object, const std::string& name);
    /// Offer a registered entry for deferral; true when it was taken.
    bool deferFileEntry(const std::string &name, Base::Persistence *obj) const {
        return _fileDeferrer && _fileDeferrer(name, obj);
    }

    /// Reader this parser draws from, or null. Its getDirectory() tells a
    /// consumer whether the document is an archive or an unpacked directory.
    Base::Reader *getReader() const { return _reader; }

    /// get all registered file names
    const std::vector<std::string>& getFilenames() const;
    bool isRegistered(Base::Persistence* Object) const;
    virtual void addName(const char*, const char*);
    virtual const char* getName(const char*) const;
    virtual bool doNameMapping() const;
    //@}

    /// Schema Version of the document
    int DocumentSchema {0};
    /// Version of FreeCAD that wrote this document
    std::string ProgramVersion;
    /// Version of the file format
    int FileVersion {0};
    /** Whether the document carries a string hasher: every document this
     * fork writes does, and upstream's since 1.0. Objects exported for
     * copy and paste do not, whoever wrote them.
     */
    bool HasStringHasher {false};

    /// sets simultaneously the global and local PartialRestore bits
    void setPartialRestore(bool on);

    void clearPartialRestoreDocumentObject();
    void clearPartialRestoreProperty();
    /// What readElement() was asked for and did not find
    struct Missed
    {
        std::string element;       ///< the first of them, empty for none
        bool afterOthers {false};  ///< and something it was asked for was found before
    };
    /** From here on, and to the end of what is read now, up to takeMissed(). It says
     * so and goes on, and whoever asked for it reads a value without it, empty or a
     * part of it (register 1602).
     *
     * Not where there is no element at all: who wrote that had nothing to write, as
     * FreeCAD a filter without a result, and nothing is missing.
     */
    void watchMissed();
    Missed takeMissed();

private:
    /// Whether this is the end of the element that is guarded: what comes next is not in it
    bool isAtGuardedEnd() const;

public:
    void clearPartialRestoreObject();

    /// return the status bits
    bool testStatus(ReaderStatus pos) const;
    /// set the status bits
    void setStatus(ReaderStatus pos, bool on);

    /// read the next element
    void read();

protected:

    void init(std::size_t bufsize);

    // -----------------------------------------------------------------------
    //  Handlers for the SAX ContentHandler interface
    // -----------------------------------------------------------------------
    /** @name Content handler */
    //@{
    void startDocument() override;
    void endDocument() override;
    void startElement(const XMLCh* const uri,
                      const XMLCh* const localname,
                      const XMLCh* const qname,
                      const XERCES_CPP_NAMESPACE_QUALIFIER Attributes& attrs) override;
    void endElement(const XMLCh* const uri,
                    const XMLCh* const localname,
                    const XMLCh* const qname) override;
    void characters(const XMLCh* const chars, const XMLSize_t length) override;
    void ignorableWhitespace(const XMLCh* const chars, const XMLSize_t length) override;
    //@}

    /** @name Lexical handler */
    //@{
    void startCDATA() override;
    void endCDATA() override;
    //@}

    /** @name Document handler */
    //@{
    void resetDocument() override;
    //@}


    // -----------------------------------------------------------------------
    //  Handlers for the SAX ErrorHandler interface
    // -----------------------------------------------------------------------
    /** @name Error handler */
    //@{
    void warning(const XERCES_CPP_NAMESPACE_QUALIFIER SAXParseException& exc) override;
    void error(const XERCES_CPP_NAMESPACE_QUALIFIER SAXParseException& exc) override;
    void fatalError(const XERCES_CPP_NAMESPACE_QUALIFIER SAXParseException& exc) override;
    void resetErrors() override;
    //@}

    int Level {0};
    std::string LocalName;
    std::string Characters;
    std::streamsize CharacterOffset {-1};

    /** The attributes of the current element, one entry per attribute.
     * The store is reused across elements -- entries are assigned in
     * place so their string capacity survives the next startElement --
     * and AttrCount says how many of them are live. Lookup is a linear
     * scan: an element carries a handful of attributes, and this runs
     * once per attribute access against once per element for the
     * allocations a fresh container would cost.
     */
    struct Attribute {
        std::string name;
        std::string value;
    };
    std::vector<Attribute> AttrStore;
    std::size_t AttrCount {0};
    Missed _missed;
    /// Whether one was found, and whether there was any, since watchMissed()
    bool _foundElement {true};
    bool _sawElement {true};
    const std::string *findAttribute(const char *AttrName) const;

    /** Where captureChildren() is diverting the SAX events, if anywhere.
     * While set, the element handlers append re-serialized XML here instead
     * of updating the element state; the end tag of the element being
     * captured (the first one below CaptureLevel) drops the diversion and
     * is processed normally.
     */
    std::string *CaptureBuf {nullptr};
    int CaptureLevel {0};
    std::string CaptureScratch;
    /** A captured start tag whose '>' is not written yet.
     *
     * An empty element has to be re-serialized as <x/> and not as <x></x>.
     * The two are the same XML, but not the same parse: the parser hands a
     * self-closing tag back as one token and a pair as two, and readElement()
     * is built on that difference -- so a pair makes the *next* readElement()
     * take the sibling's end tag for the end of its own scope. Whether a tag
     * is empty is only known once the following event arrives, hence a tag
     * left open until then.
     */
    bool CaptureTagOpen {false};
    void captureCloseTag();

    enum
    {
        None = 0,
        Chars,
        StartDocument,
        EndDocument,
        StartElement,
        StartEndElement,
        EndElement,
        StartCDATA,
        EndCDATA
    } ReadType {None};


    FileInfo _File;
    XERCES_CPP_NAMESPACE_QUALIFIER SAX2XMLReader* parser;
    XERCES_CPP_NAMESPACE_QUALIFIER XMLPScanToken token;
    bool _valid {false};
    bool _verbose {true};
    std::string _failure;
    long _failureLine {0};
    void noteFailure(const std::string& what, long line);

    std::vector<FileEntry> FileList;
    ArchiveHandler _archiveHandler;
    ArchiveFilter _archiveFilter;
    FileDeferrer _fileDeferrer;
    EntrySink _entrySink;
    std::vector<std::string> FileNames;

    /// An element begun with a guard, by whose variable: that is compared and not looked
    /// at, as it may be of a function that threw and is gone
    struct Guarded
    {
        int* by;
        int level;
    };
    std::vector<Guarded> Guards;

    std::bitset<32> StatusBits;

    std::unique_ptr<std::istream> CharStream;

    Base::Reader *_reader {nullptr};
    bool _ownReader {false};
};

class BaseExport Reader: public std::istream
{
public:
    Reader(std::istream&, const std::string&, XMLReader *parent=nullptr);
    ~Reader() override;

    XMLReader *getParent() const;
    const std::string &getFileName() const;
    int getFileVersion() const;
    int getDocumentSchema() const;
    /// Directory the document is read from, for readers backed by one.
    virtual std::string getDirectory() const { return {}; }
    /** Reads what is left of the file: whether it is as long and has the
     * checksum it should. True where nothing says what it should be.
     */
    virtual bool readWhole() { return true; }
    /// The file as it is stored, to be kept where it cannot be read; null where
    /// it cannot be had. Nothing can be read from here after that.
    virtual std::shared_ptr<const StoredEntry> storedEntry() { return {}; }

    /** @name Byte tap
     *
     * The mirror of Writer::beginTap(): every byte read through this stream
     * between beginTap() and endTap() is also handed to the sink, in order.
     * endTap() first drains what is left of the stream into the sink, so a
     * parser that stopped at the closing element still leaves the sink with
     * the whole entry -- which is how a restore hashes Document.xml as found
     * (docs/TransactionLogJournal.md sec 16.6) without inflating it twice. It must
     * therefore be ended while the stream is still on that entry: a
     * forward-only archive reader moves on at readFiles().
     */
    //@{
    using TapSink = std::function<void(const char*, std::size_t)>;
    void beginTap(TapSink sink);
    void endTap();
    bool isTapping() const { return static_cast<bool>(_tapBuf); }
    //@}

    friend class XMLReader;

protected:
    Reader(const std::string&, XMLReader *parent=nullptr);

    typedef XMLReader::FileEntry FileEntry;
    virtual void readFiles(XMLReader &) {};

private:
    class TapBuf;
    std::string _name;
    XMLReader *_parent;
    std::streambuf *_tappedBuf {nullptr};
    std::unique_ptr<TapBuf> _tapBuf;
};

/** The name of the text a document's archive may begin with (register 1220)
 *
 * A program that takes the archive's first entry for Document.xml, as FreeCAD
 * does, refuses a file that begins with a text, and leaves it alone. Where it
 * does not know the root of Document.xml it opens an empty document under the
 * file's name instead, and its next save writes that over the file. So the text
 * is for those who can not read the rest, and says what the file is.
 *
 * Only an archive's first entry is meant: an included file may have the name too.
 */
BaseExport const char* archiveNoteName();

/// Whether \a archive, taken from its start, begins with that text. It stands at
/// its start afterwards.
BaseExport bool beginsWithArchiveNote(std::istream& archive);

/** The entries of a document's archive one after the other, the first of them
 * open: Document.xml, with a text in front of it passed over. The stream is read
 * from its start, wherever it stands, and has to outlive the result.
 */
BaseExport std::unique_ptr<zipios::ZipInputStream> openArchive(std::istream& archive);
BaseExport std::unique_ptr<zipios::ZipInputStream> openArchive(const std::string& fileName);

class BaseExport ZipReader : public Base::Reader
{
public:
    ZipReader(zipios::ZipInputStream &, const std::string&, XMLReader *parent=nullptr);

    bool readWhole() override;
    std::shared_ptr<const StoredEntry> storedEntry() override;

protected:
    void readFiles(XMLReader &reader) override;

    zipios::ZipInputStream &_stream;
};

/** What an archive says it holds, in one short text: a hash over each entry's
 * name, size and checksum, in archive order. The text in front, archiveNoteName(),
 * is no part of it.
 */
class BaseExport ArchiveContents
{
public:
    ArchiveContents();
    ~ArchiveContents();
    ArchiveContents(const ArchiveContents&) = delete;
    ArchiveContents& operator=(const ArchiveContents&) = delete;
    void add(const std::string& name, std::uint64_t size, std::uint32_t crc);
    std::string result() const;

private:
    std::unique_ptr<QCryptographicHash> _hash;
    bool _first {true};
};

/// ArchiveContents of the zip archive at \a fileName, from the directory at its
/// end: no entry is read. Empty when the file is not a whole archive.
BaseExport std::string archiveContents(const std::string& fileName);

/** Random-access archive reader over a document zip.
 *
 * Where ZipReader hands every consumer the one forward-only stream --
 * which requires the archive to hold entries in registration order and
 * pays for inflating past entries nobody reads -- this reader indexes
 * the zip central directory once and opens each entry as an independent
 * stream. Registered files can then be restored in any order, an entry
 * can be reopened after the walk, and entries can in principle be read
 * concurrently: a stream has a file handle to itself for as long as it
 * lives, and hands it on to the next stream when it is done.
 *
 * The reader itself streams the first archive entry (the document's
 * main XML), mirroring what the forward-only reader exposed.
 */
class BaseExport ZipFileReader : public Base::Reader
{
public:
    /// Indexes the archive; throws Base::FileException when \a fileName
    /// is not a readable zip archive with at least one entry.
    explicit ZipFileReader(const std::string &fileName, XMLReader *parent=nullptr);
    ~ZipFileReader() override;

    bool hasEntry(const std::string &name) const;
    /// Every entry's name, in archive order.
    const std::vector<std::string> &entryNames() const { return _entryOrder; }
    /// Open an archive entry as an independent stream; null when absent.
    std::unique_ptr<zipios::ZipInputStream> openEntry(const std::string &name) const;
    /// An entry as the archive has it, by what its directory says: also where
    /// the entry cannot be opened. Null when absent, or cut off by the file's end.
    /// Where the bytes are there and cannot be read, as the disk fails, they are
    /// asked for again later (StoredEntry::fetch()).
    std::shared_ptr<const StoredEntry> storedEntry(const std::string &name) const;
    using Base::Reader::storedEntry;
    /// An entry whose bytes are still to be read, from this file: the one its list has,
    /// not another of that name in a file saved there since
    std::shared_ptr<StoredEntry> laterEntry(const std::string &name) const;
    /// The same where the list could not be read. For a name that says what the content
    /// is, as those of the blobs do: any entry of that name is taken
    static std::shared_ptr<StoredEntry> laterEntry(const std::string &fileName,
                                                   const std::string &name);

    /// archiveContents() of the file, as its directory was read
    std::string contents() const;

    /// How many times a central directory has been read, by any reader, since
    /// the process started: one per reader made. An open that reads its
    /// archive's directory twice pays for it twice, and on a document of
    /// 18000 entries that was 0.6 s each time (register 840).
    static std::size_t directoryReads();

protected:
    void readFiles(XMLReader &reader) override;

private:
    struct HandlePool;
    /// What the central directory says of an entry
    struct Listed
    {
        std::streamoff offset {0};
        std::uint64_t packed {0};
        std::uint64_t size {0};
        std::uint32_t crc {0};
        int method {0};
    };
    /// Reads the entry from the file as it is by then, if it is the one wanted
    static std::function<StoredEntry::Fetched(StoredEntry&)>
    fetchFrom(const std::string &fileName, const std::string &name,
              std::function<bool(const StoredEntry&)> isIt);

    std::string _fileName;
    /// the archive's open handles no entry stream is reading from; the
    /// streams share it, as one of them may outlive this reader
    std::shared_ptr<HandlePool> _handles;
    /// by entry name, from the central directory
    std::unordered_map<std::string, Listed> _entries;
    /// archive order, for walking unregistered entries
    std::vector<std::string> _entryOrder;
    /// the first entry, streamed through this reader's own streambuf
    std::unique_ptr<zipios::ZipInputStream> _mainStream;
};

class BaseExport FileReader : public Base::Reader
{
public:
    FileReader(const Base::FileInfo &fi, const std::string &name = std::string(), XMLReader *parent=nullptr);

    std::string getDirectory() const override { return _dir; }
    std::shared_ptr<const StoredEntry> storedEntry() override;

protected:
    void readFiles(XMLReader &reader) override;

    std::string _dir;
    std::string _path;
    Base::ifstream _stream;
};


/// Helper class for providing diagnoistic information in the process if xml parsing
class BaseExport ReaderContext {
private:
    /// Private new operator to prevent heap allocation
    void* operator new(size_t size);
    void init(const char *name);

public:
    ReaderContext(const char *name);
    ReaderContext(const std::string &name);
    ~ReaderContext();

private:
    std::size_t size;
};

}  // namespace Base


#endif
