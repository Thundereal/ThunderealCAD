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
#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <limits>
#include <map>
#include <locale>
#include <iomanip>
#include <system_error>
#include <vector>

#include <Build/Version.h>

#include "Writer.h"
#include "OlderTypeName.h"
#include "Base64.h"
#include "Base64Filter.h"
#include "Exception.h"
#include "FileInfo.h"
#include "Persistence.h"
#include "ProgramVersion.h"
#include "Reader.h"
#include "Sequencer.h"
#include "Stream.h"
#include "Tools.h"
#include "XmlText.h"

#include <boost/iostreams/filtering_stream.hpp>

using namespace Base;
using namespace std;
using namespace zipios;

namespace
{

/** Where the stream asks for the save format, a double as its shortest
 * round-trip text.
 *
 * The fixed format at digits10 + 1 decimals wrote 0.1 as 0.1000000000000000,
 * 1e-20 as 0.0000000000000000 and 12345.678 as 12345.6779999999998836, and
 * what it read back was not always the double written: 16 decimals is one
 * significant digit short of max_digits10 at magnitude 0.1 to 1, and more
 * below (of 100000 random values in (-1, 1), 31426 came back another double;
 * in (-1e-3, 1e-3), 99915). %.15g, %.16g, %.17g in turn, the first that
 * strtod reads back as the value: 17 significant digits always do.
 */
class ShortestNumPut: public std::num_put<char>
{
protected:
    iter_type do_put(iter_type out, std::ios_base& str, char_type fill, double value) const override
    {
        const auto field = str.flags() & std::ios_base::floatfield;
        if (str.precision() != std::numeric_limits<double>::digits10 + 1
            || (field != std::ios_base::fixed && field != std::ios_base::fmtflags(0))
            || str.width() != 0 || !std::isfinite(value)) {
            return std::num_put<char>::do_put(out, str, fill, value);
        }
        char buf[40];
        int len = 0;
        // 15 digits read back as the double they were rounded from, except
        // below DBL_MIN, where a double has fewer
        const int fewest = std::fpclassify(value) == FP_SUBNORMAL ? 1 : 15;
        for (int digits = fewest; digits <= 17; ++digits) {
            len = std::snprintf(buf, sizeof(buf), "%.*g", digits, value);
            if (digits == 17 || std::strtod(buf, nullptr) == value) {
                break;
            }
        }
        // snprintf and strtod agree on the C locale's decimal point, which
        // need not be '.'; the file's is
        for (int i = 0; i < len; ++i) {
            *out++ = buf[i] == ',' ? '.' : buf[i];
        }
        return out;
    }
};

}  // namespace

void Base::setSaveNumberFormat(std::ios& stream)
{
    // Never destroyed: the transaction log's thread can still make a writer
    // while the process exits, after a static here would have gone
    static const auto* locale = new std::locale(std::locale::classic(), new ShortestNumPut);
    stream.imbue(*locale);
    stream.precision(std::numeric_limits<double>::digits10 + 1);
    stream.setf(ios::fixed, ios::floatfield);
}

bool Base::writerAlphaIsOpacity()
{
    // The release this build's code derives from, which is what it stamps
    // into the ProgramVersion attribute of every document it writes -- so it
    // is also what a later reader will judge those documents by. Not the
    // product's own number, which follows it in the attribute.
    static const bool opacity = alphaIsOpacity(FCBaseVersionMajor "." FCBaseVersionMinor);
    return opacity;
}

// boost iostream filter to escape ']]>' in text file saved into CDATA section, and
// to replace what an XML has no room for (Base::inPlaceOf()).
struct cdata_filter
{

    using char_type = char;
    struct category: boost::iostreams::output_filter_tag, boost::iostreams::closable_tag
    {
    };

    template<typename Device>
    inline bool put(Device& dev, char ch)
    {
        const auto byte = static_cast<unsigned char>(ch);
        if (begun.empty() && ((byte >= 0x20 && byte < 0x80) || ch == '\n')) {
            return write(dev, ch);
        }
        begun += ch;
        return writeBegun(dev, false);
    }

    template<typename Device>
    void close(Device& dev)
    {
        writeBegun(dev, true);
        brackets = 0;
    }

private:
    /// The bytes of a character that has not all of them yet. `last`: no more come
    template<typename Device>
    bool writeBegun(Device& dev, bool last)
    {
        while (!begun.empty()) {
            const char* const at = begun.data();
            bool cut = false;
            const std::size_t length = Base::utf8Character(at, at + begun.size(), &cut);
            if (cut && !last) {
                break;
            }
            std::string one = begun.substr(0, length);
            if (!Base::fitsXml(at, length)) {
                one = Base::inPlaceOf(at);
                if (one == "\n") {
                    // Some texts say how many lines they have, ahead of them (OutputStream)
                    one = " ";
                }
            }
            begun.erase(0, length ? length : 1);
            for (char ch : one) {
                if (!write(dev, ch)) {
                    return false;
                }
            }
        }
        return true;
    }

    template<typename Device>
    bool write(Device& dev, char ch)
    {
        if (ch == ']') {
            // The last two count, however many there are
            brackets = brackets < 2 ? brackets + 1 : 2;
        }
        else {
            if (ch == '>' && brackets == 2) {
                static const char escape[] = "]]><![CDATA[";
                boost::iostreams::write(dev, escape, sizeof(escape) - 1);
            }
            brackets = 0;
        }
        return boost::iostreams::put(dev, ch);
    }

    std::string begun;
    int brackets = 0;
};

// ---------------------------------------------------------------------------
//  Writer: Constructors and Destructor
// ---------------------------------------------------------------------------

Writer::Writer(short indent_size)
  : indent_size(indent_size)
{
}

std::ostream& Writer::beginCharStream(CharStreamFormat format, unsigned line_size)
{
    if (CharStream) {
        THROWM(Base::RuntimeError, "Writer::beginCharStream(): invalid state")
    }
    charStreamFormat = format;
    if (format == CharStreamFormat::Base64Encoded) {
        CharStream = create_base64_encoder(Stream(), line_size);
    }
    else {
        Stream() << "<![CDATA[";
        CharStream = std::make_unique<boost::iostreams::filtering_ostream>();
        auto* filteredStream = dynamic_cast<boost::iostreams::filtering_ostream*>(CharStream.get());
        filteredStream->push(cdata_filter());
        filteredStream->push(Stream());
        setSaveNumberFormat(*filteredStream);
    }
    return *CharStream;
}

std::ostream& Writer::endCharStream()
{
    if(CharStream) {
        CharStream.reset();
        if (charStreamFormat == CharStreamFormat::Raw) {
            Stream() << "]]>";
        }
    }
    return Stream();
}

std::ostream& Writer::charStream()
{
    if (!CharStream) {
        THROWM(Base::RuntimeError, "Writer::endCharStream(): no current character stream")
    }
    return *CharStream;
}

void Writer::insertText(const std::string& str)
{
    beginCharStream() << str;
    endCharStream();
}

void Writer::insertAsciiFile(const char* FileName)
{
    Base::FileInfo fi(FileName);
    Base::ifstream from(fi, std::ios::in | std::ios::binary);
    if (!from) {
        THROWM(Base::FileException, "Writer::insertAsciiFile() Could not open file!")
    }

    copyWhole(from, beginCharStream(), fi);
    endCharStream();
}

void Writer::insertBinFile(const char* FileName, unsigned line_size)
{
    Base::FileInfo fi(FileName);
    Base::ifstream from(fi, std::ios::in | std::ios::binary);
    if (!from)
        THROWM(Base::FileException, "Writer::insertBinaryFile() Could not open file!")

    copyWhole(from, beginCharStream(CharStreamFormat::Base64Encoded, line_size), fi);
    endCharStream();
}

void Writer::setForceXML(int on)
{
    forceXML = on;
}

int Writer::isForceXML() const
{
    return forceXML;
}

void Writer::setSplitXML(bool on)
{
    splitXML = on;
}

bool Writer::isSplitXML() const
{
    return splitXML;
}

void Writer::setPreferBinary(bool on)
{
    preferBinary = on;
}

bool Writer::isPreferBinary() const
{
    return preferBinary;
}

void Writer::setFileVersion(int version)
{
    fileVersion = version;
}

void Writer::setSchemaVersion(int version)
{
    schemaVersion = version;
}

int Writer::getSchemaVersion() const
{
    return schemaVersion;
}

namespace
{
std::map<unsigned int, std::string>& olderTypeNames()
{
    static std::map<unsigned int, std::string> names;
    return names;
}
}  // namespace

void Base::setOlderTypeName(const Base::Type& type, const char* name)
{
    if (!type.isBad() && name && name[0]) {
        olderTypeNames()[type.getKey()] = name;
    }
}

const char* Base::getOlderTypeName(const Base::Type& type)
{
    const auto& names = olderTypeNames();
    auto it = names.find(type.getKey());
    return it == names.end() ? nullptr : it->second.c_str();
}

const char* Writer::typeName(const Base::Type& type) const
{
    // 0 is "no document schema resolved" -- an object export, a content
    // dump. Nothing there is being written for an older reader, so it gets
    // the current name like schema 5 does.
    if (schemaVersion > 0 && schemaVersion < 5) {
        // The type the reader has the property under, where this build's
        // is one of its own made of it (OlderTypeName.h)
        if (const char* older = getOlderTypeName(type)) {
            return older;
        }
        if (const char* legacy = type.getLegacyName()) {
            return legacy;
        }
    }
    return type.getName();
}

int Writer::getFileVersion() const
{
    return fileVersion;
}

void Writer::setMode(const std::string& mode)
{
    Modes.insert(mode);
}

void Writer::setModes(const std::set<std::string>& modes)
{
    Modes = modes;
}

bool Writer::getMode(const std::string& mode) const
{
    std::set<std::string>::const_iterator it = Modes.find(mode);
    return (it != Modes.end());
}

std::set<std::string> Writer::getModes() const
{
    return Modes;
}

void Writer::clearMode(const std::string& mode)
{
    std::set<std::string>::iterator it = Modes.find(mode);
    if (it != Modes.end()) {
        Modes.erase(it);
    }
}

void Writer::clearModes()
{
    Modes.clear();
}

void Writer::addError(const std::string& msg)
{
    Errors.push_back(msg);
}

bool Writer::hasErrors() const
{
    return (!Errors.empty());
}

void Writer::clearErrors()
{
    Errors.clear();
}

std::vector<std::string> Writer::getErrors() const
{
    return Errors;
}

/** The entry name a save will actually use, component by component.
 *
 * An entry is named after whoever asked for it, and for an object or a
 * property that is a name someone chose -- which is not bound to be a name a
 * file system will take. A directory project writes every entry as a real
 * file, so a name over the length limit, or one Windows reads as a device,
 * loses the entry outright and quietly. Names that were already fine are
 * unchanged, so a document's entries only move if they could not have been
 * written.
 *
 * Split on '/' because a few entries are paths -- `thumbnails/Thumbnail.png`
 * -- and the separator is the one character that must survive.
 */
std::string Writer::portableEntryName(const char* name)
{
    std::string result;
    const std::string text(name);
    std::size_t at = 0;
    while (at <= text.size()) {
        const std::size_t slash = text.find('/', at);
        const std::size_t end = slash == std::string::npos ? text.size() : slash;
        result += Base::Tools::portableFileName(text.substr(at, end - at));
        if (slash == std::string::npos) {
            break;
        }
        result += '/';
        at = slash + 1;
    }
    return result;
}

const std::string& Writer::addLostFile(const char* Name, const LostDocFile& lost)
{
    // The file of this value was not in the document it was read from: the
    // empty value it reads as is not written in its place. Its name is, for
    // the next reader to find it lost as well, and no other file gets that
    // name (register 1304)
    // What there is of a file that cannot be read is written as it was, for the
    // next reader to find it as this one did (register 1343)
    std::string kept = portableEntryName(lost.name.c_str());
    const std::string kind = FileInfo(Name).extension();
    if (FileInfo(kept).extension().empty() && !kind.empty()) {
        kept += '.' + kind;
    }
    if (!FileNameSet.insert(kept).second) {
        kept = getUniqueFileName(kept.c_str());
        FileNameSet.insert(kept);
    }
    FileNames.push_back(kept);
    if (!writesUnread()) {
        return FileNames.back();
    }
    if (lost.stored && !lost.stored->fetch() && lost.stored->isRefused()
        && getMode("CheckFilesRead") && !getMode("LeaveOutUnread")) {
        THROWM(NotReadNowError,
               "Not saved: '" + lost.name + "' of the document cannot be read now. Try again once "
               "it can be read");
    }
    if (lost.stored && lost.stored->fetch()) {
        UnreadList.push_back({kept, lost.stored, FileList.size()});
    }
    return FileNames.back();
}

const std::string& Writer::addFile(const char* Name,const Base::Persistence *Object)
{
    assert(Name);

    if (const LostDocFile* lost = Object ? Object->lostDocFile() : nullptr) {
        return addLostFile(Name, *lost);
    }
    return addWholeFile(Name, Object);
}

const std::string& Writer::addWholeFile(const char* Name, const Base::Persistence* Object)
{
    FileList.emplace_back();
    FileEntry &entry = FileList.back();

    const std::string name = portableEntryName(Name);
    if(!FileNameSet.insert(name).second) {
        entry.FileName = getUniqueFileName(name.c_str());
        FileNameSet.insert(entry.FileName);
    } else
        entry.FileName = name;

    FileNames.push_back(entry.FileName);

    entry.Object = Object;
    return entry.FileName;
}

std::string Writer::getUniqueFileName(const char* Name)
{
    std::vector<std::string> names;
    names.reserve(FileNames.size());
    FileInfo fi(Name);
    std::string CleanName = fi.fileNamePure();
    std::string ext = fi.extension();
    for (auto pos = FileNames.begin();pos != FileNames.end();++pos) {
        fi.setFile(*pos);
        std::string FileName = fi.fileNamePure();
        if (fi.extension() == ext)
            names.push_back(FileName);
    }
    std::stringstream str;
    str << Base::Tools::getUniqueName(CleanName, names);
    if (!ext.empty()) {
        str << "." << ext;
    }

    return str.str();
}

const std::vector<std::string>& Writer::getFilenames() const
{
    return FileNames;
}

void Writer::incInd()
{
    int pos = sizeof(indBuf)-1;
    if(indent < pos)
        pos = indent;
    for(int i=0;i<indent_size && pos-1<(int)sizeof(indBuf);++i)
        indBuf[pos++] = ' ';
    indBuf[pos] = 0;
    indent += indent_size;
}

void Writer::decInd()
{
    if (indent >= indent_size) {
        indent -= indent_size;
    }
    else {
        indent = 0;
    }
    if(indent < (int)sizeof(indBuf))
        indBuf[indent] = '\0';
}

void Writer::putNextEntry(const char *file, const char *obj) {
    endTap();
    ObjectName = obj?obj:file;
}

// A streambuf that forwards to the stream's own buffer and shows the sink
// every byte on the way past. Unbuffered (no put area) so xsputn and
// overflow see everything and nothing is held back from the sink.
class Writer::TapBuf : public std::streambuf
{
public:
    TapBuf(std::streambuf* inner, TapSink sink)
        : inner(inner), sink(std::move(sink))
    {}

protected:
    int overflow(int c) override
    {
        if (c == traits_type::eof())
            return traits_type::not_eof(c);
        char ch = traits_type::to_char_type(c);
        sink(&ch, 1);
        return inner->sputc(ch);
    }
    std::streamsize xsputn(const char* s, std::streamsize n) override
    {
        if (n > 0)
            sink(s, static_cast<std::size_t>(n));
        return inner->sputn(s, n);
    }
    int sync() override
    {
        return inner->pubsync();
    }

private:
    std::streambuf* inner;
    TapSink sink;
};

void Writer::putStoredEntry(const std::string& filename, const StoredEntry& entry)
{
    RawEntry raw;
    raw.method = entry.method;
    raw.crc = entry.crc;
    raw.size = entry.size;
    raw.data = entry.data.data();
    raw.compressedSize = entry.data.size();
    if (putRawEntry(filename.c_str(), raw)) {
        return;
    }
    putNextEntry(StoredEntry::folderName(filename).c_str());
    ZipWriter alone(Stream());
    alone.putRawEntry(filename.c_str(), raw);
    alone.close();
}

void Writer::writeUnread(std::size_t index)
{
    while (!UnreadList.empty() && UnreadList.front().Before <= index) {
        const UnreadEntry entry = std::move(UnreadList.front());
        UnreadList.pop_front();
        putStoredEntry(entry.FileName, *entry.Stored);
    }
}

void Writer::writeEntry(const FileEntry& entry)
{
    putNextEntry(entry.FileName.c_str());
    indent = 0;
    indBuf[0] = 0;
    if (!entrySink) {
        entry.Object->SaveDocFile(*this);
        return;
    }
    beginCapture();
    try {
        entry.Object->SaveDocFile(*this);
    }
    catch (...) {
        endTap();
        capture.reset();
        throw;
    }
    endCapture(entry.FileName);
}

// ----------------------------------------------------------------------------
// The entry capture and the property marks (docs/TransactionLogJournal.md 23.3)

EntryCapture::EntryCapture(std::string bytes)
{
    Segment s;
    s.text = std::move(bytes);
    segments.push_back(std::move(s));
}

std::string EntryCapture::bytes() const
{
    // A Count's final number is its base plus the parts that follow it
    // (up to the next Count), so the parts are counted first.
    std::vector<std::size_t> counts(segments.size(), 0);
    std::size_t current = segments.size();
    for (std::size_t i = 0; i < segments.size(); ++i) {
        const Segment& s = segments[i];
        if (s.kind == Segment::Count)
            current = i;
        else if (s.kind == Segment::Part && current < segments.size())
            ++counts[current];
    }
    std::string out;
    for (std::size_t i = 0; i < segments.size(); ++i) {
        const Segment& s = segments[i];
        switch (s.kind) {
        case Segment::Text:
            out += s.text;
            break;
        case Segment::Count:
            out += std::to_string(std::stoull(s.text.empty() ? "0" : s.text) + counts[i]);
            break;
        case Segment::Part:
            out += s.open;
            out += s.text;
            out += s.close;
            break;
        }
    }
    return out;
}

void Writer::beginCapture()
{
    if (capture)
        THROWM(Base::RuntimeError, "Writer::beginCapture(): a capture is already open")
    capture = std::make_unique<EntryCapture>();
    captureTarget = CaptureTarget::Text;
    partOpen = false;
    partNesting = 0;
    beginTap([this](const char* p, std::size_t n) { captureBytes(p, n); });
}

void Writer::endCapture(const std::string& name)
{
    if (!capture)
        return;
    endTap();
    if (partOpen)
        endPart();
    std::unique_ptr<EntryCapture> done = std::move(capture);
    if (entrySink)
        entrySink(name, std::move(*done));
}

void Writer::captureBytes(const char* p, std::size_t n)
{
    if (!capture || n == 0)
        return;
    auto& segs = capture->segments;
    switch (captureTarget) {
    case CaptureTarget::Text:
        if (segs.empty() || segs.back().kind != EntryCapture::Segment::Text)
            segs.emplace_back();
        segs.back().text.append(p, n);
        break;
    case CaptureTarget::PartOpen:
        segs.back().open.append(p, n);
        break;
    case CaptureTarget::PartBody:
        segs.back().text.append(p, n);
        break;
    case CaptureTarget::PartClose:
        segs.back().close.append(p, n);
        break;
    }
}

void Writer::writeCount(std::size_t total, std::size_t rest, const std::string& container)
{
    if (!capture || partOpen) {
        Stream() << total;
        return;
    }
    Stream().flush();
    EntryCapture::Segment s;
    s.kind = EntryCapture::Segment::Count;
    s.text = std::to_string(rest);
    s.name = container;
    capture->segments.push_back(std::move(s));
    captureTarget = CaptureTarget::Text;
    // The file still gets the number, past the tap: the capture's is the
    // segment, whose final value whoever composes the entry decides.
    const std::string digits = std::to_string(total);
    tappedBuf->sputn(digits.data(), static_cast<std::streamsize>(digits.size()));
}

bool Writer::beginPart(const Persistence& container, const char* name, const Persistence& prop,
                       int64_t key, const std::string& elide)
{
    if (!capture)
        return false;
    if (partOpen) {
        ++partNesting;
        return false;
    }
    Stream().flush();
    EntryCapture::Segment s;
    s.kind = EntryCapture::Segment::Part;
    s.name = name;
    s.key = key;
    s.elide = elide;
    s.claimed = propertySink && propertySink->claim(container, name, prop, key);
    capture->segments.push_back(std::move(s));
    captureTarget = CaptureTarget::PartOpen;
    partOpen = true;
    return capture->segments.back().claimed;
}

void Writer::beginBody()
{
    if (!capture || !partOpen || partNesting)
        return;
    Stream().flush();
    captureTarget = CaptureTarget::PartBody;
    // The body is written at no indentation, so that its bytes are the
    // bytes a capture of the property on its own produces and the two hash
    // the same (sec 23.3). The wrapper keeps the entry's indentation.
    bodyIndent = indent;
    indent = 0;
    indBuf[0] = 0;
}

void Writer::endBody()
{
    if (!capture || !partOpen || partNesting)
        return;
    Stream().flush();
    captureTarget = CaptureTarget::PartClose;
    indent = 0;
    while (indent < bodyIndent)
        incInd();
}

void Writer::endPart()
{
    if (!capture || !partOpen)
        return;
    if (partNesting) {
        --partNesting;
        return;
    }
    Stream().flush();
    captureTarget = CaptureTarget::Text;
    partOpen = false;
}

void Writer::beginTap(TapSink sink)
{
    if (tapBuf)
        THROWM(Base::RuntimeError, "Writer::beginTap(): a tap is already open")
    std::ostream& os = Stream();
    os.flush();
    tappedBuf = os.rdbuf();
    tapBuf = std::make_unique<TapBuf>(tappedBuf, std::move(sink));
    os.rdbuf(tapBuf.get());
}

void Writer::endTap()
{
    if (!tapBuf)
        return;
    std::ostream& os = Stream();
    os.flush();
    os.rdbuf(tappedBuf);
    tappedBuf = nullptr;
    tapBuf.reset();
}

// After TapBuf is complete: the unique_ptr's deleter is instantiated here.
Writer::~Writer() = default;

// ----------------------------------------------------------------------------

// In English, marked for the translators: App::whyNotWhole() has it for the user
std::string Base::whyNotWhole(int error)
{
    switch (error) {
        case ENOSPC:
            return QT_TRANSLATE_NOOP("App", "the disk is full");
#ifdef EDQUOT
        case EDQUOT:
            return QT_TRANSLATE_NOOP("App", "the space you may use on that disk is full");
#endif
        case EFBIG:
            return QT_TRANSLATE_NOOP(
                "App", "the file is larger than that disk, or a limit set here, allows");
        case 0:
            return QT_TRANSLATE_NOOP(
                "App", "it could not be written whole, the disk may be full");
        default:
            return "it could not be written whole (" + std::generic_category().message(error)
                + ")";
    }
}

void Base::copyWhole(std::istream& from, std::ostream& to, const FileInfo& name)
{
    std::vector<char> piece(1 << 16);
    while (from && to) {
        from.read(piece.data(), static_cast<std::streamsize>(piece.size()));
        if (from.gcount() > 0) {
            to.write(piece.data(), from.gcount());
        }
    }
    if (from.bad() || (to && !from.eof())) {
        THROWM(Base::FileException, "Cannot read to its end", name);
    }
}

void WatchedStreambuf::fail()
{
    if (!lost) {
        lost = true;
        reason = errno;
    }
}

void WatchedStreambuf::wrote(std::streamsize n)
{
    pos += n;
    end = std::max(end, pos);
}

WatchedStreambuf::int_type WatchedStreambuf::overflow(int_type c)
{
    if (traits_type::eq_int_type(c, traits_type::eof())) {
        return traits_type::not_eof(c);
    }
    errno = 0;
    const int_type taken = target->sputc(traits_type::to_char_type(c));
    if (traits_type::eq_int_type(taken, traits_type::eof())) {
        fail();
    }
    else {
        wrote(1);
    }
    return taken;
}

std::streamsize WatchedStreambuf::xsputn(const char* s, std::streamsize n)
{
    errno = 0;
    const std::streamsize taken = target->sputn(s, n);
    wrote(std::max<std::streamsize>(taken, 0));
    if (taken != n) {
        fail();
    }
    return taken;
}

WatchedStreambuf::pos_type
WatchedStreambuf::seekoff(off_type off, std::ios_base::seekdir dir, std::ios_base::openmode which)
{
    errno = 0;
    const pos_type at = target->pubseekoff(off, dir, which);
    if (at != pos_type(off_type(-1))) {
        pos = off_type(at);
    }
    else if (off != 0 || dir != std::ios_base::cur) {
        // only a question where it is may go unanswered
        fail();
    }
    return at;
}

WatchedStreambuf::pos_type WatchedStreambuf::seekpos(pos_type to, std::ios_base::openmode which)
{
    errno = 0;
    const pos_type at = target->pubseekpos(to, which);
    if (at != pos_type(off_type(-1))) {
        pos = off_type(at);
    }
    else {
        fail();
    }
    return at;
}

int WatchedStreambuf::sync()
{
    errno = 0;
    const int done = target->pubsync();
    if (done == -1) {
        fail();
    }
    return done;
}

ZipWriter::ZipWriter(const char* FileName)
    : File(std::make_unique<Base::ofstream>(Base::FileInfo(FileName),
                                            std::ios::out | std::ios::binary))
    , Watch(File->rdbuf())
    , Watched(&Watch)
    , ZipStream(Watched)
{
    setSaveNumberFormat(ZipStream);
}

ZipWriter::ZipWriter(std::ostream& os)
    : Watch(os.rdbuf())
    , Watched(&Watch)
    , ZipStream(Watched)
{
    setSaveNumberFormat(ZipStream);
}

bool ZipWriter::close()
{
    ZipStream.close();
    Watched.flush();
    return !Watch.failed() && !ZipStream.entryTooLarge();
}

std::string ZipWriter::contents() const
{
    ArchiveContents contents;
    for (const auto& entry : ZipStream.entries()) {
        contents.add(entry.getName(), entry.getSize(), entry.getCrc());
    }
    return contents.result();
}

std::size_t Writer::progressBase() const
{
    return progressSeq ? progressSeq->progress() : 0;
}

void Writer::stepProgress(std::size_t base, std::size_t count)
{
    if (!progressSeq) {
        return;
    }
    progressSeq->setTotalSteps(base + count);
    progressSeq->next();
}

void ZipWriter::putNextEntry(const char *file, const char *obj) {
    Writer::putNextEntry(file,obj);

    ZipStream.putNextEntry(file);
}

bool ZipWriter::putRawEntry(const char* file, const RawEntry& entry)
{
    // zipios writes no zip64: a member it cannot describe goes the long way.
    constexpr uint64_t limit = 0xFFFFFFFFu;
    if (entry.size >= limit || entry.compressedSize >= limit) {
        return false;
    }
    Writer::putNextEntry(file);
    zipios::ZipCDirEntry header(file);
    header.setMethod(static_cast<zipios::StorageMethod>(entry.method));
    header.setCrc(entry.crc);
    header.setSize(static_cast<zipios::uint32>(entry.size));
    ZipStream.putRawEntry(header, entry.data, entry.compressedSize);
    return true;
}

void ZipWriter::writeFiles()
{
    // use a while loop because it is possible that while
    // processing the files new ones can be added
    size_t index = 0;
    const size_t base = progressBase();
    while (index < FileList.size()) {
        stepProgress(base, FileList.size());
        writeUnread(index);
        FileEntry entry = FileList[index];
        writeEntry(entry);
        index++;
    }
    writeUnread();
}

bool ZipWriter::closeWhole(Base::ofstream& file, const FileInfo& where, int& error)
{
    const bool taken = close();
    error = Watch.error();
    errno = 0;
    file.close();
    if (!taken) {
        return false;
    }
    if (!file) {
        error = errno;
        return false;
    }
    error = 0;
    return where.size() == static_cast<uint64_t>(Watch.size());
}

ZipWriter::~ZipWriter()
{
    close();
}

// ----------------------------------------------------------------------------

StringWriter::StringWriter() {
    setFileVersion(2);
    setForceXML(9999);
    setSplitXML(false);
    setPreferBinary(false);
    setSaveNumberFormat(this->StrStream);
}

void StringWriter::writeFiles() {
    if(!FileList.empty()) {
        THROWM(Base::FileException, "StringWriter does not support saving into multiple files")
    }
}

// ----------------------------------------------------------------------------

class NullWriter::NullBuf : public std::streambuf
{
protected:
    int overflow(int c) override { return traits_type::not_eof(c); }
    std::streamsize xsputn(const char*, std::streamsize n) override { return n; }
};

NullWriter::NullWriter()
    : _buf(std::make_unique<NullBuf>())
    , _stream(nullptr)
{
    _stream.rdbuf(_buf.get());
    setSaveNumberFormat(_stream);
}

NullWriter::~NullWriter()
{
    endTap();
}

void NullWriter::writeFiles()
{
    size_t index = 0;
    while (index < FileList.size()) {
        FileEntry entry = FileList[index];
        writeEntry(entry);
        index++;
    }
}

// ----------------------------------------------------------------------------

FileWriter::FileWriter(const char* DirName)
    : DirName(DirName)
{}

FileWriter::~FileWriter() = default;

void FileWriter::putNextEntry(const char* file, const char *obj)
{
    Writer::putNextEntry(file,obj);

    // Opening a stream that is already open fails and leaves the old file
    // selected, so everything written to the new entry would silently go to
    // the previous one -- or nowhere, once the stream is in a failed state.
    // writeFiles() closes between entries itself; anything writing two entries
    // in a row (the included-file blobs) relies on this.
    close();

    std::string fileName = (StageDir.empty() ? DirName : StageDir) + "/" + file;
    if (!StageDir.empty()) {
        // A stage starts empty: an entry under a subdirectory (blobs/) finds
        // none there, where the directory itself has it from the last save.
        auto slash = fileName.rfind('/');
        Base::FileInfo parent(fileName.substr(0, slash));
        if (!parent.exists()) {
            parent.createDirectories();
        }
    }
    Entry = file;
    Watch.restart();
    Watched.clear();
    this->FileStream.open(Base::FileInfo(fileName),
                          std::ios::out | std::ios::binary | std::ios::trunc);
    if (!this->FileStream.is_open()) {
        broken(errno);
    }
    // One float format for every writer, the archive's (ZipWriter): a
    // value has to serialise to the same bytes whichever writer it goes
    // through, or the log cannot hold one copy of it (TransactionLogJournal.md
    // 23.3).
    setSaveNumberFormat(this->Watched);
}

void FileWriter::broken(int error)
{
    if (Broken.empty()) {
        Broken = Entry;
        BrokenError = error;
    }
}

void FileWriter::close()
{
    if (!FileStream.is_open()) {
        return;
    }
    if (Watch.failed()) {
        broken(Watch.error());
    }
    // What the file had in its buffer is written now
    errno = 0;
    FileStream.close();
    if (!FileStream) {
        broken(errno);
    }
}

void FileWriter::dropFile(const std::string& name)
{
    if (!StageDir.empty()) {
        Removals.push_back(name);
        return;
    }
    Base::FileInfo fi(DirName + "/" + name);
    if (fi.exists()) {
        fi.deleteFile();
    }
}

void FileWriter::keepFile(const std::string& name)
{
    Kept.insert(name);
    if (FileNameSet.insert(name).second)
        FileNames.push_back(name);
}

bool FileWriter::shouldWrite(const std::string& /*name*/, const Base::Persistence* /*obj*/) const
{
    return true;
}

void FileWriter::writeFiles()
{
    // use a while loop because it is possible that while
    // processing the files new ones can be added
    size_t index = 0;
    const size_t base = progressBase();
    close();
    while (index < FileList.size()) {
        stepProgress(base, FileList.size());
        FileEntry entry = FileList[index];

        if (!Kept.count(entry.FileName) && shouldWrite(entry.FileName, entry.Object)) {
            std::string filePath = entry.FileName;
            std::string::size_type pos = 0;
            const std::string& root = StageDir.empty() ? DirName : StageDir;
            while ((pos = filePath.find('/', pos)) != std::string::npos) {
                std::string dirName = root + "/" + filePath.substr(0, pos);
                pos++;
                Base::FileInfo fi(dirName);
                fi.createDirectory();
            }

            writeEntry(entry);
            close();
        }

        index++;
    }
    writeUnread();
    close();
}
