// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include <cctype>
#include <cstring>
#include <set>
#include <vector>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Writer.h>

#include "Document.h"
#include "DocumentObject.h"
#include "FileBlobManager.h"
#include "PropertyGeo.h"
#include "TransactionValue.h"
#include "UnreadPiece.h"

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;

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

/// An attribute of a tag: its name, and where in the text its value is
struct Attribute
{
    std::string name;
    std::size_t begin {0};
    std::size_t end {0};
};

/// The attribute from `at` on, which goes behind it; false at the tag's end
bool nextAttribute(const std::string& xml, const Tag& tag, std::size_t& at, Attribute& found)
{
    at = xml.find_first_not_of(" \t\r\n", at);
    const std::size_t equals = xml.find('=', at);
    if (equals == std::string::npos || equals >= tag.end) {
        return false;
    }
    const std::size_t open = xml.find_first_of("\"'", equals);
    if (open == std::string::npos || open >= tag.end) {
        return false;
    }
    const std::size_t close = xml.find(xml[open], open + 1);
    if (close == std::string::npos || close >= tag.end) {
        return false;
    }
    found.name = xml.substr(at, equals - at);
    found.name.erase(found.name.find_last_not_of(" \t\r\n") + 1);
    found.begin = open + 1;
    found.end = close;
    at = close + 1;
    return true;
}

/// The value of `attribute` as it is written, escapes and all; empty where the tag
/// has none
std::string valueOf(const std::string& xml, const Tag& tag, const std::string& attribute)
{
    Attribute found;
    for (std::size_t at = tag.begin + 1 + tag.element.size(); nextAttribute(xml, tag, at, found);) {
        if (found.name == attribute) {
            return xml.substr(found.begin, found.end - found.begin);
        }
    }
    return {};
}

/// Calls `each` with every attribute of the text and its value
void forAttributes(const std::string& xml,
                   const std::function<void(const Attribute&, const std::string&)>& each)
{
    Tag tag;
    for (std::size_t at = 0; nextTag(xml, at, tag); at = tag.end) {
        Attribute found;
        for (std::size_t in = tag.begin + 1 + tag.element.size();
             !tag.closing && nextAttribute(xml, tag, in, found);) {
            each(found, xml.substr(found.begin, found.end - found.begin));
        }
    }
}

/// An entry's content, which a writer asks for once the XML is written
class PieceContent: public Base::Persistence
{
public:
    PieceContent(FileBlobHandle blob, std::string bytes)
        : _blob(std::move(blob))
        , _bytes(std::move(bytes))
    {}
    unsigned int getMemSize() const override
    {
        return static_cast<unsigned int>(_bytes.size());
    }
    void Save(Base::Writer& /*writer*/) const override
    {}
    void Restore(Base::XMLReader& /*reader*/) override
    {}
    void SaveDocFile(Base::Writer& writer) const override
    {
        std::string read;
        if (_blob && !_blob->read(read)) {
            THROWM(Base::FileSystemError, "a file of a value that could not be read is gone")
        }
        const std::string& bytes = _blob ? read : _bytes;
        writer.Stream().write(bytes.data(), static_cast<std::streamsize>(bytes.size()));
    }

private:
    FileBlobHandle _blob;
    std::string _bytes;
};

const App::PieceNeeds* needsOf(const Base::LostDocFile& lost)
{
    return static_cast<const App::PieceNeeds*>(lost.xmlNeeds.get());
}

/// The strings of the table that the text has numbers of, `#1f`. Another number
/// behind a `#` is none, nor is `&#10;`, a character
void findStrings(const std::string& text, const StringHasher& table,
                 std::vector<StringIDRef>& strings)
{
    constexpr std::size_t most = 15;  // digits of a number there can be
    std::set<std::int64_t> seen;
    for (std::size_t at = text.find('#'); at != std::string::npos; at = text.find('#', at + 1)) {
        std::size_t end = at + 1;
        while (end < text.size() && std::isxdigit(static_cast<unsigned char>(text[end]))) {
            ++end;
        }
        const std::size_t digits = end - at - 1;
        if (!digits || digits > most || (at && text[at - 1] == '&')) {
            continue;
        }
        const std::int64_t number = std::stoll(text.substr(at + 1, digits), nullptr, 16);
        if (!seen.insert(number).second) {
            continue;
        }
        if (auto string = table.getIDBySpelling(number)) {
            strings.push_back(string);
        }
    }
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
        if (tag.element == "Object" || tag.element == "ViewProvider") {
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

std::shared_ptr<const Base::Persistence> App::pieceContent(FileBlobManager& blobs,
                                                           std::string bytes)
{
    FileBlobHandle blob;
    try {
        blob = blobs.adoptBytes(bytes);
        bytes = {};
    }
    catch (const Base::FileSystemError& e) {
        // No room for its file: held in memory
        FC_WARN("A file is held in memory: " << e.what());
    }
    return std::make_shared<PieceContent>(std::move(blob), std::move(bytes));
}

namespace
{
/// Finds all that `text` names. `otherTable`: a shape's names in it are of a table of
/// their own
void findNeeds(const std::string& text, const PieceSource& from, PieceNeeds& needs,
               bool& otherTable)
{
    std::set<std::string> seen;
    for (const auto& each : needs.named) {
        seen.insert(each.first->hash());
    }
    // A shape may be read from others, which it borrows of
    for (const auto& each : needs.named) {
        for (const auto& source : each.first->sources()) {
            std::shared_ptr<const Base::StoredEntry> none;
            auto blob = seen.insert(source).second ? from.blobs.contentNamed(source, none)
                                                   : FileBlobHandle();
            if (blob) {
                needs.contents.push_back(std::move(blob));
            }
        }
    }
    forAttributes(text, [&](const Attribute& attribute, const std::string& value) {
        // A shape's names may be of a table of their own, which another has in it
        otherTable = otherTable || (attribute.name == "HasherIndex" && value != "0");
        if (value.empty() || !seen.insert(value).second) {
            return;
        }
        const std::string hash = FileBlobManager::hashOfLostFile(value);
        if (!hash.empty() && hash == value) {
            std::shared_ptr<const Base::StoredEntry> unread;
            if (auto blob = from.blobs.contentNamed(hash, unread)) {
                // With what its content is read from, a shape that borrows
                std::vector<FileBlobHandle> open {std::move(blob)};
                while (!open.empty()) {
                    needs.contents.push_back(std::move(open.back()));
                    open.pop_back();
                    for (const auto& source : needs.contents.back()->sources()) {
                        std::shared_ptr<const Base::StoredEntry> none;
                        auto next = seen.insert(source).second
                            ? from.blobs.contentNamed(source, none) : FileBlobHandle();
                        if (next) {
                            open.push_back(std::move(next));
                        }
                    }
                }
            }
            else if (unread) {
                needs.unread.emplace_back(hash, std::move(unread));
            }
        }
        else if (attribute.name == "file" && from.file) {
            // Not found: another document's, of a link, or one that is lost too
            PieceFile file {value, {}, {}};
            from.file(file);
            if (file.content || file.stored) {
                needs.files.push_back(std::move(file));
            }
        }
    });
    if (from.strings) {
        findStrings(text, *from.strings, needs.strings);
    }
}
}  // namespace

Base::LostDocFile App::keptPiece(UnreadPiece piece, const PieceSource& from, std::string& why)
{
    Base::LostDocFile lost;
    lost.inXml = true;
    if (!piece.found) {
        why = "it is not found again in the file";
        return lost;
    }
    auto needs = std::make_shared<PieceNeeds>();
    bool otherTable = false;
    findNeeds(piece.text, from, *needs, otherTable);
    if (otherTable) {
        why = "its names are of another table of strings";
        return lost;
    }
    lost.xml = std::make_shared<const std::string>(std::move(piece.text));
    lost.xmlType = std::move(piece.type);
    if (!needs->files.empty() || !needs->contents.empty() || !needs->unread.empty()
        || !needs->strings.empty()) {
        lost.xmlNeeds = std::move(needs);
    }
    return lost;
}

Base::LostDocFile App::keptFile(std::string text,
                                std::vector<std::pair<FileBlobHandle, std::string>> named,
                                const PieceSource& from)
{
    Base::LostDocFile lost;
    lost.inXml = true;
    auto needs = std::make_shared<PieceNeeds>();
    needs->named = std::move(named);
    if (!text.empty()) {
        // Of whichever table: that goes with the files of the others
        bool otherTable = false;
        findNeeds(text, from, *needs, otherTable);
        lost.xml = std::make_shared<const std::string>(std::move(text));
    }
    lost.xmlNeeds = std::move(needs);
    return lost;
}

std::string App::inputsDigest(const PropertyContainer& owner, bool ownOnly)
{
    const Document* doc = owner.getOwnerDocument();
    if (!doc) {
        return {};
    }
    std::map<std::string, Property*> props;
    owner.getPropertyMap(props);
    std::string all;
    const auto add = [&all](const std::string& text) {
        all += std::to_string(text.size()) + ' ' + text;
    };
    for (const auto& each : props) {
        const Property& prop = *each.second;
        const auto piece = prop.unreadPiece();
        const auto is = [&prop](Property::Status status) { return prop.testStatus(status); };
        if ((piece && piece->part) || is(Property::Output) || is(Property::PropOutput)
            || is(Property::NoRecompute) || is(Property::PropNoRecompute)
            || is(Property::Transient) || is(Property::PropTransient)
            || is(Property::PropNoPersist)
            // Shown and hidden is no edit of a view
            || (ownOnly && each.first == "Visibility")
            || prop.isDerivedFrom(PropertyComplexGeoData::getClassTypeId())) {
            continue;
        }
        const CapturedValue value = captureValue(*doc, prop);
        if (!value.ok) {
            return {};
        }
        add(each.first);
        add(value.fragment);
        for (const auto& file : value.attachments) {
            add(file.bytes);
        }
    }
    if (ownOnly) {
        return FileBlobManager::hashBytes(all);
    }
    if (const auto view = Base::freecad_dynamic_cast<const TransactionalObject>(&owner)) {
        const DocumentObject* object = view->getTransactionOwner();
        if (object && static_cast<const PropertyContainer*>(object) != &owner) {
            add(inputsDigest(*object));
        }
    }
    return FileBlobManager::hashBytes(all);
}

void App::markPiece(const Base::LostDocFile& lost)
{
    if (const auto needs = needsOf(lost)) {
        for (const auto& string : needs->strings) {
            string.mark();
        }
    }
}

void App::notePiece(const Base::LostDocFile& lost, FileBlobManager& blobs,
                    const BlobReferrer& referrer)
{
    const auto needs = needsOf(lost);
    if (!needs) {
        return;
    }
    for (const auto& each : needs->named) {
        if (!each.first->isNowhere()) {
            BlobReferrer own;
            own.id = referrer.id;
            own.name = each.second;
            const std::string ext = each.first->extension();
            own.ext = ext.empty() ? std::string() : "." + ext;
            blobs.noteReferenced(each.first, own);
        }
    }
    for (const auto& blob : needs->contents) {
        // One waited for since the open may turn out not to be there
        if (!blob->isNowhere()) {
            blobs.noteReferenced(blob, referrer);
        }
    }
    for (const auto& file : needs->unread) {
        blobs.noteUnread(file.first, file.second, referrer);
    }
}

void App::writePiece(const Base::LostDocFile& lost, Base::Writer& writer, FileBlobManager& blobs,
                     const BlobReferrer& referrer)
{
    const auto needs = needsOf(lost);
    if (!needs) {
        writer.Stream() << *lost.xml;
        return;
    }
    notePiece(lost, blobs, referrer);
    for (const auto& string : needs->strings) {
        StringIDCollector::take(string);
    }
    std::map<std::string, std::string> names;
    for (const auto& file : needs->files) {
        const std::string name = file.content
            ? writer.addWholeFile(file.name.c_str(), file.content.get())
            : writer.addLostFile(file.name, Base::LostDocFile(file.name, file.stored));
        if (name != file.name) {
            names[file.name] = name;
        }
    }
    if (names.empty()) {
        writer.Stream() << *lost.xml;
        return;
    }
    std::string text;
    std::size_t done = 0;
    forAttributes(*lost.xml, [&](const Attribute& attribute, const std::string& value) {
        const auto other = attribute.name == "file" ? names.find(value) : names.end();
        if (other != names.end()) {
            text.append(*lost.xml, done, attribute.begin - done);
            text += Base::Persistence::encodeAttribute(other->second);
            done = attribute.end;
        }
    });
    text.append(*lost.xml, done, std::string::npos);
    writer.Stream() << text;
}
