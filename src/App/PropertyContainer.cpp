/***************************************************************************
 *   Copyright (c) 2002 Jürgen Riegel <juergen.riegel@web.de>              *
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

#include <optional>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Reader.h>
#include <Base/Writer.h>
#include <Base/XmlText.h>

#include "Document.h"
#include "Property.h"
#include "PropertyContainer.h"
#include "FileBlobManager.h"
#include "TransactionValue.h"
#include "UnreadPiece.h"


FC_LOG_LEVEL_INIT("App",true,true)

using namespace App;
using namespace Base;
using namespace std;

TYPESYSTEM_SOURCE(App::PropertyContainer,Base::Persistence)


//**************************************************************************
// Construction/Destruction

// Here's the implementation! Description should take place in the header file!
PropertyContainer::PropertyContainer()
{
    propertyData.parentPropertyData = nullptr;
}

PropertyContainer::~PropertyContainer() = default;

unsigned int PropertyContainer::getMemSize () const
{
    std::map<std::string,Property*> Map;
    getPropertyMap(Map);
    std::map<std::string,Property*>::const_iterator It;
    unsigned int size = 0;
    for (It = Map.begin(); It != Map.end();++It)
        size += It->second->getMemSize();
    return size;
}


App::Property* PropertyContainer::addDynamicProperty(
    const char* type, const char* name, const char* group, const char* doc,
    short attr, bool ro, bool hidden)
{
    return dynamicProps.addDynamicProperty(*this,type,name,group,doc,attr,ro,hidden);
}

Property *PropertyContainer::getPropertyByName(const char* name) const
{
    auto prop = dynamicProps.getDynamicPropertyByName(name);
    if(prop) {
        return prop;
    }
    return getPropertyData().getPropertyByName(this,name);
}

void PropertyContainer::getPropertyMap(std::map<std::string,Property*> &Map) const
{
    dynamicProps.getPropertyMap(Map);
    getPropertyData().getPropertyMap(this,Map);
}

void PropertyContainer::getPropertyList(std::vector<Property*> &List) const
{
    dynamicProps.getPropertyList(List);
    getPropertyData().getPropertyList(this,List);
}

void PropertyContainer::getPropertyNamedList(std::vector<std::pair<const char*, Property*> > &List) const
{
    dynamicProps.getPropertyNamedList(List);
    getPropertyData().getPropertyNamedList(this,List);
}

FC_STATIC std::vector<Property*> _Props;

void PropertyContainer::setPropertyStatus(Property::Status bit, bool value)
{
    _Props.clear();
    getPropertyList(_Props);
    for(auto prop : _Props)
        prop->setStatus(bit, value);
}

void PropertyContainer::setPropertyStatus(const Property::StatusBits &bits, bool value)
{
    _Props.clear();
    getPropertyList(_Props);
    for(auto prop : _Props)
        prop->setStatus(bits, value);
}

Property *PropertyContainer::testPropertyStatus(const Property::StatusBits &bits,
                                                const Property::StatusBits &mask) const
{
    _Props.clear();
    getPropertyList(_Props);
    for(auto prop : _Props) {
        if(prop->testStatus(bits, mask))
            return prop;
    }
    return nullptr;
}

Property *PropertyContainer::testPropertyStatus(Property::Status bit,
                                                const Property::StatusBits &mask) const
{
    Property::StatusBits bits;
    bits.set(bit);
    return testPropertyStatus(bits, mask);
}

short PropertyContainer::getPropertyType(const Property* prop) const
{
    if (!prop)
        return 0;
    short type = prop->getType();
    // The status bits mirror every type flag but Prop_WorkerResult, which
    // has none of its own: the class's table says it. Only a property never
    // saved can have it (it implies Prop_NoPersist), so only that one asks
    if (type & Prop_NoPersist) {
        if (auto spec = getPropertyData().findProperty(this, prop))
            type |= spec->Type & Prop_WorkerResult;
    }
    return type;
}

short PropertyContainer::getPropertyType(const char *name) const
{
    return getPropertyType(getPropertyByName(name));
}

const char* PropertyContainer::getPropertyGroup(const Property* prop) const
{
    auto group = dynamicProps.getPropertyGroup(prop);
    if(group)
        return group;
    return getPropertyData().getGroup(this,prop);
}

const char* PropertyContainer::getPropertyGroup(const char *name) const
{
    auto group = dynamicProps.getPropertyGroup(name);
    if(group)
        return group;
    return getPropertyData().getGroup(this,name);
}

const char* PropertyContainer::getPropertyDocumentation(const Property* prop) const
{
    auto doc = dynamicProps.getPropertyDocumentation(prop);
    if(doc)
        return doc;
    return getPropertyData().getDocumentation(this,prop);
}

const char* PropertyContainer::getPropertyDocumentation(const char *name) const
{
    auto doc = dynamicProps.getPropertyDocumentation(name);
    if(doc)
        return doc;
    return getPropertyData().getDocumentation(this,name);
}

bool PropertyContainer::isReadOnly(const Property* prop) const
{
    return (getPropertyType(prop) & Prop_ReadOnly) == Prop_ReadOnly;
}

bool PropertyContainer::isReadOnly(const char *name) const
{
    return (getPropertyType(name) & Prop_ReadOnly) == Prop_ReadOnly;
}

bool PropertyContainer::isHidden(const Property* prop) const
{
    return (getPropertyType(prop) & Prop_Hidden) == Prop_Hidden;
}

bool PropertyContainer::isHidden(const char *name) const
{
    return (getPropertyType(name) & Prop_Hidden) == Prop_Hidden;
}

const char* PropertyContainer::getPropertyName(const Property* prop)const
{
    auto res = dynamicProps.getPropertyName(prop);
    if(!res)
        res = getPropertyData().getName(this,prop);
    return res;
}

const PropertyData * PropertyContainer::getPropertyDataPtr(){return &propertyData;}
const PropertyData & PropertyContainer::getPropertyData() const{return propertyData;}


/**
 * @brief PropertyContainer::handleChangedPropertyName is called during restore to possibly
 * fix reading of older versions of this property container. This method is typically called
 * if the property on file has changed its name in more recent versions.
 *
 * The default implementation does nothing.
 *
 * @param reader The XML stream to read from.
 * @param TypeName Name of property type on file.
 * @param PropName Name of property on file that does not exist in the container anymore.
 */

void PropertyContainer::handleChangedPropertyName(Base::XMLReader &reader, const char * TypeName, const char *PropName)
{
    (void)reader;
    (void)TypeName;
    (void)PropName;
}

namespace {
/// The plain link kind a link property is a scope variant of -- "App::PropertyLink"
/// for App::PropertyLink, -Child, -Global and -Hidden, and the same for the List,
/// Sub and SubList kinds -- or empty for any other property. The variants differ in
/// the scope a link may reach and nothing else: each writes what its kind writes.
/// Only these four families: App::PropertyXLink derives from PropertyLinkGlobal and
/// writes another format.
std::string linkKindOf(const char* type)
{
    static const char* const kinds[] = {"App::PropertyLinkSubList",
                                        "App::PropertyLinkList",
                                        "App::PropertyLinkSub",
                                        "App::PropertyLink"};
    static const char* const scopes[] = {"", "Child", "Global", "Hidden"};
    const std::string name = type ? type : "";
    for (const char* kind : kinds) {
        for (const char* scope : scopes) {
            if (name == std::string(kind) + scope) {
                return kind;
            }
        }
    }
    return {};
}
}  // namespace

/**
 * @brief PropertyContainer::handleChangedPropertyType is called during restore to possibly
 * fix reading of older versions of the property container. This method is typically called
 * if the property on file has changed its type in more recent versions.
 *
 * The default implementation reads a link property whose scope alone changed -- a
 * PropertyLink saved, a PropertyLinkGlobal now -- since the two write the same; any
 * other change it drops.
 *
 * @param reader The XML stream to read from.
 * @param TypeName Name of property type on file.
 * @param prop Pointer to property to restore. Its type differs from TypeName.
 */

void PropertyContainer::handleChangedPropertyType(XMLReader &reader, const char *TypeName, Property *prop)
{
    if (!prop) {
        return;
    }
    const std::string kind = linkKindOf(TypeName);
    if (!kind.empty() && kind == linkKindOf(prop->getTypeId().getName())) {
        prop->Restore(reader);
    }
}

PropertyData PropertyContainer::propertyData;

namespace App {
class PropertyContainerP
{
public:
    std::map<std::string, Property*> propertyMap;
    std::vector<Property*> transients;

    void clear()
    {
        propertyMap.clear();
        transients.clear();
    }
};

struct PropertyContainerPGuard
{
    PropertyContainerPGuard(PropertyContainerP & priv)
        :priv(priv)
    {}

    ~PropertyContainerPGuard()
    {
        priv.clear();
    }

    PropertyContainerP & priv;
};
}

void PropertyContainer::beforeSave(Base::Writer &writer) const
{
    if (!_pimpl)
        _pimpl.reset(new PropertyContainerP);
    else
        _pimpl->clear();

    auto & Map = _pimpl->propertyMap;
    auto & transients = _pimpl->transients;

    dynamicProps.beforeSave();

    FC_STATIC std::vector<App::Property*> props;
    props.clear();
    getPropertyList(props);
    // A name over a value kept elsewhere (Property::Legacy) is written for
    // the builds that look for it under that name: upstream, at schema 4.
    // At schema 5, which this fork alone reads, the value is in the file
    // where it is kept and the name is made of it when that is read
    // (docs/ShapeAppearanceDesign.md sec 14.6.6).
    const bool noNames = writer.getSchemaVersion() >= 5;
    for (auto prop : props) {
        if (!prop->getName()
                || prop->getContainer() != this
                || prop->testStatus(Property::PropNoPersist)
                || (noNames && prop->testStatus(Property::Legacy)))
            continue;
        auto res = Map.emplace(prop->getName(), prop);
        if (!res.second && FC_LOG_INSTANCE.isEnabled(FC_LOGLEVEL_LOG))
            FC_WARN("Ignore duplicate property: " << prop->getFullName());
    }

    for(auto it=Map.begin();it!=Map.end();) {
        auto prop = it->second;
        if(!prop->testStatus(Property::PropDynamic)
                && (prop->testStatus(Property::Transient) ||
                    getPropertyType(prop) & Prop_Transient))
        {
            transients.push_back(prop);
            it = Map.erase(it);
        } else {
            prop->beforeSave(writer);
            if (const auto piece = prop->unreadPiece()) {
                markPiece(*piece);
            }
            ++it;
        }
    }
}

namespace {
// What a file keeps of a property's status: every bit but Touched, which no
// file preserves -- the property's own Restore touches it again, and the
// document purges it after -- so that an object read and written again comes
// out as it was (docs/TransactionLogJournal.md sec 38.14).
unsigned long savedStatus(const Property& prop)
{
    return prop.getStatus() & ~(1UL << Property::Touched);
}
} // namespace

void PropertyContainer::Save (Base::Writer &writer) const
{
    if (!_pimpl || _pimpl->propertyMap.empty())
        beforeSave(writer);

    PropertyContainerPGuard guard(*_pimpl);

    auto & Map = _pimpl->propertyMap;
    auto & transients = _pimpl->transients;

    // Drop everything the shared default block already says -- and "says" is
    // literal. A property is left out only when its own serialization is
    // byte-identical to what the block records and the file therefore
    // carries, and its status agrees. No isSame() stands between the file
    // and the decision, so an equivalence that is looser than the bytes can
    // never lose a value. The opt-outs are checked first, so the counters
    // only speak about properties that were actually eligible.
    // A composing sink (docs/TransactionLogJournal.md 23.3) decides the elision by
    // hash, off this thread: the cheap tests stay here and the serialisation
    // that would settle it is exactly what compose mode exists to skip, so
    // the property stays in with the default's hash for the sink's owner to
    // compare against the value it holds.
    Base::PropertySink* sink = writer.isCapturing() ? writer.getPropertySink() : nullptr;
    const bool composing = sink && sink->composes();
    std::map<const Property*, const std::string*> elidable;
    if (auto defaults = getSaveDefaults()) {
        const unsigned long touchedMask = 1UL << Property::Touched;
        std::string bytes;
        for (auto it = Map.begin(); it != Map.end();) {
            auto &prop = *it->second;
            if (!prop.canShareDefault()
                       || prop.testStatus(Property::PropDynamic)
                       || mustSave(prop)
                       // It has a value nobody could read, not the default it shows
                       || prop.unreadPiece()
                       || (prop.lostDocFile() && prop.lostDocFile()->inXml)) {
                ++it;
                continue;
            }
            auto entry = defaults->find(it->first);
            if (!entry || entry->type != prop.getTypeId()) {
                ++savedDefaultsUnknown;
                ++it;
            }
            else if (composing) {
                if ((entry->status & ~touchedMask) == (prop.getStatus() & ~touchedMask)
                        && entry->memSize == prop.getMemSize() && !entry->hash.empty())
                    elidable[&prop] = &entry->hash;
                ++it;
            }
            // ⚠️ Every bit but Touched. A file does not preserve that one:
            // Restore() applies the recorded status and then calls the
            // property's own Restore, which touches it again -- so a property
            // written untouched comes back touched whatever the file said,
            // and that is as true of the properties this leaves in as of the
            // ones it takes out. Comparing it would only refuse to elide
            // anything at all, since a stand-in is freshly built and every
            // settled object has been purged: it was 255 of 411 refusals on
            // the check document.
            else if ((entry->status & ~touchedMask)
                        != (prop.getStatus() & ~touchedMask)) {
                ++savedDefaultsStatus;
                ++it;
            }
            // The memSize test is only a prefilter: unequal sizes cannot
            // serialize equally, and it spares a big list the serialization
            // that would only confirm it differs from a small default. A
            // property that fails to serialize is written out as it always
            // was -- the false from serializeForCompare, never an exception.
            else if (entry->memSize != prop.getMemSize()
                        || !SharedDefaults::serializeForCompare(writer, prop, bytes)
                        || bytes != entry->content) {
                ++savedDefaultsValue;
                ++it;
            }
            else {
                it = Map.erase(it);
                ++savedDefaults;
            }
        }
    }

    writer.incInd(); // indentation for 'Properties Count'
    writer.Stream() << writer.ind() << "<Properties Count=\"";
    if (writer.isCapturing()) {
        // The parts that follow are counted by whoever composes the entry
        // (an elided one is not there); what is counted here is the rest.
        std::size_t rest = 0;
        for (const auto& it : Map) {
            if (it.second->testStatus(Property::Transient)
                    || it.second->getType() & Prop_Transient)
                ++rest;
        }
        writer.writeCount(Map.size(), rest, getFullName());
    }
    else {
        writer.Stream() << Map.size();
    }
    writer.Stream() << "\" TransientCount=\"" << transients.size() << "\">\n";

    // First store transient properties to persist their status value. We use
    // a new element named "_Property" so that the save file can be opened by
    // older versions of FC.
    writer.incInd();
    for(auto prop : transients) {
        writer.Stream() << writer.ind() << "<_Property name=\"" << prop->getName()
            << "\" type=\"" << writer.typeName(prop->getTypeId())
            << "\" status=\"" << savedStatus(*prop) << "\"/>\n";
    }
    writer.decInd();

    // Now store normal properties
    static const std::string noElide;
    std::optional<std::string> others;
    for (const auto& it : Map)
    {
        const std::size_t replaced = Base::replacedInXml();
        const bool transient = it.second->testStatus(Property::Transient)
                || it.second->getType() & Prop_Transient;
        // A part for the capture (23.3): the wrapper, then the body, then
        // the close. A transient element has no body and is no part.
        bool claimed = false;
        if (!transient && writer.isCapturing()) {
            auto e = elidable.find(it.second);
            claimed = writer.beginPart(*this, it.first.c_str(), *it.second, it.second->getID(),
                                      e != elidable.end() ? *e->second : noElide);
        }
        writer.incInd(); // indentation for 'Property name'
        const Base::LostDocFile* piece = it.second->unreadPiece();
        if (piece && piece->part) {
            // All that the file had, where nothing that may count in it has changed
            if (!others) {
                others = inputsDigest(*this);
            }
            if (others->empty() || *others != piece->partOf) {
                piece = nullptr;
                if (!writer.isCapturing()) {
                    FC_WARN(it.second->getFullName() << " was read in part, and its owner was "
                            "changed: what is saved is what was read");
                }
            }
        }
        const Base::LostDocFile* lost = piece ? piece : it.second->lostDocFile();
        writer.Stream() << writer.ind() << "<Property name=\"" << it.first << "\" type=\"";
        if (lost && lost->xml && !lost->xmlType.empty()) {
            writer.Stream() << lost->xmlType;
        }
        else {
            writer.Stream() << writer.typeName(it.second->getTypeId());
        }

        dynamicProps.save(it.second,writer);

        auto status = savedStatus(*it.second);
        if(status)
            writer.Stream() << "\" status=\"" << status;
        // Lost, and what the file had could not be kept: the default that follows is
        // not its value. A program that does not know it reads that
        if (lost && lost->inXml && !lost->xml && !transient)
            writer.Stream() << "\" unread=\"1";
        writer.Stream() << "\">";

        if (transient)
        {
            writer.Stream() << "</Property>\n";
            writer.decInd();
            continue;
        }

        writer.Stream() << '\n';

        writer.incInd(); // indentation for the actual property
        writer.beginBody();

        if (!claimed || sink->verify()) {
            try {
                // We must make sure to handle all exceptions accordingly so that
                // the project file doesn't get invalidated. In the error case this
                // means to proceed instead of aborting the write operation.
                if (lost && lost->xml) {
                    // As it was found: this program could not read it
                    writePiece(*lost, writer, FileBlobManager::managerFor(this),
                               FileBlobManager::referrerOf(it.second));
                }
                else {
                    if (lost && lost->inXml && !writer.isCapturing()) {
                        FC_WARN(it.second->getFullName() << " could not be read, nor be kept as "
                                "it was: what is saved is without it, and says so");
                    }
                    it.second->Save(writer);
                }
            }
            catch (const Base::Exception &e) {
                Base::Console().Error("%s\n", e.what());
            }
            catch (const std::exception &e) {
                Base::Console().Error("%s\n", e.what());
            }
            catch (const char* e) {
                Base::Console().Error("%s\n", e);
            }
#ifndef FC_DEBUG
            catch (...) {
                Base::Console().Error("PropertyContainer::Save: Unknown C++ exception thrown. Try to continue...\n");
            }
#endif
        }
        writer.endBody();
        writer.decInd(); // indentation for the actual property
        writer.Stream() << writer.ind() << "</Property>\n";
        writer.decInd(); // indentation for 'Property name'
        writer.endPart();
        if (replaced != Base::replacedInXml()) {
            Document::noteReplacedText(*this, it.first);
        }
    }
    writer.Stream() << writer.ind() << "</Properties>\n";
    writer.decInd(); // indentation for 'Properties Count'
}

PropertyContainer::RestoreStats PropertyContainer::restoreStats;

namespace App
{
// (declared in private/DocumentP.h, for the document that is being read)
std::size_t& propertiesNotRead();
std::size_t& propertiesNotRead()
{
    static std::size_t count = 0;
    return count;
}
}  // namespace App
std::size_t PropertyContainer::savedDefaults;
std::size_t PropertyContainer::savedDefaultsUnknown;
std::size_t PropertyContainer::savedDefaultsValue;
std::size_t PropertyContainer::savedDefaultsStatus;

bool SharedDefaults::serializeForCompare(const Base::Writer &fileWriter,
                                         const Property &prop, std::string &out)
{
    return serializeForCompare(fileWriter.getSchemaVersion(),
                               fileWriter.getFileVersion(), prop, out);
}

bool SharedDefaults::eligible(const PropertyContainer &owner, const Property &prop)
{
    if (!prop.getName() || prop.getContainer() != &owner)
        return false;
    if (!prop.canShareDefault()
            || prop.testStatus(Property::PropDynamic)
            || owner.mustSave(prop))
        return false;
    if (prop.testStatus(Property::PropNoPersist)
            || prop.testStatus(Property::Transient)
            || (prop.getType() & Prop_Transient))
        return false;
    return true;
}

bool SharedDefaults::serializeForCompare(int schemaVersion, int fileVersion,
                                         const Property &prop, std::string &out)
{
    try {
        // A writer of its own, fresh each time: the canonical settings are
        // the file's schema and version with XML forced and no indentation,
        // and a Save that throws must not leave a shared writer's state for
        // the next comparison to inherit. Fresh construction is a string
        // and a stream -- cheap against what a single elision saves.
        Base::StringWriter scratch;
        scratch.setSchemaVersion(schemaVersion);
        scratch.setFileVersion(fileVersion);
        scratch.setForceXML(9999);
        prop.Save(scratch);
        out = scratch.getString();
        return true;
    }
    catch (Base::Exception &e) {
        FC_LOG("Failed to serialize " << prop.getFullName()
                << " for comparison: " << e.what());
    }
    catch (const std::exception &e) {
        FC_LOG("Failed to serialize " << prop.getFullName()
                << " for comparison: " << e.what());
    }
    catch (...) {
        FC_LOG("Failed to serialize " << prop.getFullName() << " for comparison");
    }
    return false;
}

void SharedDefaults::build(const PropertyContainer &standIn,
                           const Base::Writer &fileWriter)
{
    entries.clear();
    std::vector<Property*> props;
    standIn.getPropertyList(props);
    for (auto prop : props) {
        // The same eligibility the writer applies, settled once at the point
        // of recording: what is not in here can never be elided, whatever a
        // container might have answered.
        if (!eligible(standIn, *prop))
            continue;
        Entry entry;
        entry.type = prop->getTypeId();
        entry.status = prop->getStatus();
        entry.memSize = prop->getMemSize();
        // A Save can emit nothing against the stand-in and still emit
        // something against a real owner -- PropertyXLink returns without
        // writing when its container has no document. Such a recording can
        // never equal any object's own bytes, so it buys no elision, and the
        // property's Restore cannot parse emptiness when the block is read
        // back. Not recorded means not elidable, which is the safe direction.
        if (serializeForCompare(fileWriter, *prop, entry.content)
                && !entry.content.empty()) {
            // A value without attachments hashes as its fragment alone
            // (TransactionLog::putValue), which is what an eligible
            // property's canonical serialisation is.
            entry.hash = hashBytes(entry.content);
            entries.emplace(prop->getName(), std::move(entry));
        }
    }
}

void SharedDefaults::save(Base::Writer &writer) const
{
    // The same element shape PropertyContainer::Save produces, so the same
    // Restore reads it back -- but the content is spliced in verbatim from
    // what build() recorded. The file states the exact bytes every elision
    // was decided against; emitting through a second serialization would
    // reopen the gap this class exists to close. The content was recorded
    // without indentation, and stays that way in the file.
    writer.incInd();
    writer.Stream() << writer.ind() << "<Properties Count=\"" << entries.size()
                    << "\" TransientCount=\"0\">\n";
    for (const auto &v : entries) {
        writer.incInd();
        writer.Stream() << writer.ind() << "<Property name=\"" << v.first
                        << "\" type=\"" << writer.typeName(v.second.type);
        if (v.second.status)
            writer.Stream() << "\" status=\"" << v.second.status;
        writer.Stream() << "\">\n";
        writer.Stream() << v.second.content;
        writer.Stream() << writer.ind() << "</Property>\n";
        writer.decInd();
    }
    writer.Stream() << writer.ind() << "</Properties>\n";
    writer.decInd();
}

namespace {
/** Does this property's type answer to the name the file states?
 *
 * The saved name is resolved rather than compared, so a type renamed since
 * the file was written matches through its alias, and a name no build here
 * knows still answers false instead of throwing.
 */
bool sameType(const Base::Type &type, const char *savedName)
{
    if (strcmp(type.getName(), savedName) == 0) {
        return true;
    }
    Base::Type saved = Base::Type::fromName(savedName);
    return !saved.isBad() && saved == type;
}
}  // namespace

void PropertyContainer::Restore(Base::XMLReader &reader)
{
    auto tRestore = std::chrono::steady_clock::now();

    reader.clearPartialRestoreProperty();
    reader.readElement("Properties");
    int Cnt = reader.getAttributeAsInteger("Count");

    int transientCount = 0;
    if(reader.hasAttribute("TransientCount"))
        transientCount = reader.getAttributeAsUnsigned("TransientCount");

    for (int i=0;i<transientCount; ++i) {
        reader.readElement("_Property");
        Property* prop = getPropertyByName(reader.getAttribute("name"));
        if(prop)
            FC_TRACE("restore transient '" << prop->getFullName() << "'");
        if(prop && reader.hasAttribute("status")) {
            Property::StatusBits status(reader.getAttributeAsUnsigned("status"));
            status.reset(Property::User1);
            status.reset(Property::User2);
            status.reset(Property::User3);
            prop->setStatusValue(status.to_ulong());
        }
    }

    for (int i=0 ;i<Cnt ;i++) {
        int guard;
        reader.readElement("Property",&guard);
        std::string PropName = reader.getAttribute("name");
        Base::ReaderContext rctx(PropName);
        std::string TypeName = reader.getAttribute("type");
        const bool unread = reader.hasAttribute("unread");
        reader.watchMissed();
        // NOTE: We must also check the type of the current property because a
        // subclass of PropertyContainer might change the type of a property but
        // not its name. In this case we would force to read-in a wrong property
        // type and the behaviour would be undefined.
        try {
            auto prop = getPropertyByName(PropName.c_str());
            if(!prop || prop->getContainer() != this)
                prop = dynamicProps.restore(*this,PropName.c_str(),TypeName.c_str(),reader);

            Property::StatusBits status;
            if(reader.hasAttribute("status")) {
                status = Property::StatusBits(reader.getAttributeAsUnsigned("status"));

                // User1~3 are currently reserved for various temporary usage.
                // To avoid some potential problems, no persistence at the moment.
                status.reset(Property::User1);
                status.reset(Property::User2);
                status.reset(Property::User3);
                if(prop)
                    prop->setStatusValue(status.to_ulong());
            }
            // A property class registers its type in the Python init of the
            // module that owns it, so a property whose class lives in another
            // module answers badType until something imports that module --
            // Part::Feature's ShapeMaterial is a Materials::PropertyMaterial,
            // and until Part's init imported Materials, no headless session
            // did. Every other restore
            // path resolves a saved type name through Base::Type with
            // bLoadModule set (Document::addObject for objects,
            // DynamicProperty for dynamic ones), which loads the module named
            // by the type's own prefix. This is the one path that compares the
            // name instead of resolving it, so it read "type changed" where
            // there was only a module not loaded yet, and
            // handleChangedPropertyType dropped the value without a word.
            // Ask for the module here too -- only when the property cannot
            // name its own type, so a real type change still goes where it
            // went before, and Type::importModule remembers what it loaded.
            if (prop && prop->getTypeId().isBad() && !TypeName.empty()) {
                try {
                    Base::Type::importModule(TypeName.c_str());
                }
                catch (const Base::Exception &e) {
                    FC_LOG("no module for " << TypeName << ": " << e.what());
                }
                catch (const std::exception &e) {
                    FC_LOG("no module for " << TypeName << ": " << e.what());
                }
            }
            // Never read from a file: what execute() leaves beside the
            // design, which no file holds -- an element by its name is of
            // an older build or another program (Prop_WorkerResult)
            if (prop && prop->testStatus(Property::PropNoPersist)
                    && (getPropertyType(prop) & Prop_WorkerResult)) {
                FC_TRACE("skip a worker result " << prop->getFullName());
            }
            // name and type match. Compared by resolving the saved name, not
            // by spelling it: a renamed type answers to its former name too
            // (Base::Type::addLegacyName), and a file written before the
            // rename states that former name. A plain strcmp reads that as a
            // type change and hands it to handleChangedPropertyType, which
            // drops the value in silence -- the same trap the module-loading
            // comment above describes, arriving by a different door.
            else if (prop && sameType(prop->getTypeId(), TypeName.c_str())) {
                if (!prop->testStatus(Property::Transient) 
                        && !status.test(Property::Transient)
                        && !status.test(Property::PropTransient)
                        && !prop->testStatus(Property::PropTransient))
                {
                    FC_TRACE("restoring property " << prop->getFullName());
                    auto tValue = std::chrono::steady_clock::now();
                    prop->Restore(reader);
                    auto dValue = std::chrono::steady_clock::now() - tValue;
                    restoreStats.value += dValue;
                    // Self-selecting: a single property worth tens of
                    // milliseconds is never the parse, it is a reaction to
                    // the value -- name it, so a slow restore says where
                    // the time went.
                    if (dValue > std::chrono::milliseconds(5))
                        FC_LOG("slow property restore " << prop->getFullName()
                                << " (" << prop->getTypeId().getName() << "): "
                                << std::chrono::duration<double>(dValue).count()
                                << 's');
                }else
                    FC_TRACE("skip transient " << prop->getFullName());
            }
            // name matches but not the type
            else if (prop) {
                handleChangedPropertyType(reader, TypeName.c_str(), prop);
            }
            // name doesn't match, the sub-class then has to know
            // if the property has been renamed or removed
            else {
                ++restoreStats.unmatched;
                handleChangedPropertyName(reader, TypeName.c_str(), PropName.c_str());
            }
            // An element that is not there under its name, damaged or a newer program's:
            // what was read without it is not the value (register 1602)
            const auto missed = reader.takeMissed();
            if (prop && !missed.element.empty()) {
                // With something found before it, as some items of a list, that is there
                Document::noteNotRead(*this, PropName, "its element '" + missed.element
                                      + "' is not there", false, false, missed.afterOthers);
            }
            if (prop && unread) {
                // It was lost before this was saved, and what was read is the default
                FC_ERR(getFullName() << '.' << PropName << " was lost before this was saved");
                prop->keepUnread({});
            }

            if (reader.testStatus(Base::XMLReader::ReaderStatus::PartialRestoreInProperty)) {
                Base::Console().Error("Property %s of type %s was subject to a partial restore.\n",PropName.c_str(),TypeName.c_str());
                reader.clearPartialRestoreProperty();
                Document::noteNotRead(*this, PropName, "not all of it could be read", false, false,
                                      true);
            }
        }
        catch (const Base::XMLOverrunError &e) {
            // It has less in it than it says; what follows is read
            e.ReportException();
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << ") restore error.");
            Document::noteNotRead(*this, PropName, e.what());
        }
        catch (Base::XMLParseException &e) {
            FC_ERR(e.what() << " while parsing " << getFullName() << '.' << PropName);
            e.setReported(true);
            throw; // re-throw
        }
        catch (const Base::RestoreError &e) {
            e.ReportException();
            reader.setPartialRestore(true);
            reader.clearPartialRestoreProperty();
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << "): was subject to a partial restore.");
            Document::noteNotRead(*this, PropName, e.what(), false, false, true);
        }
        catch (const Base::NotReadNowError &e) {
            // Another program has its file for a moment. The value waits for it, and a
            // save keeps it: not one that could not be read (registers 1431, 1586)
            e.ReportException();
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << ") is not read yet.");
            Document::noteNotRead(*this, PropName, e.what(), false, true);
        }
        catch (const Base::Exception &e) {
            e.ReportException();
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << ") restore error.");
            Document::noteNotRead(*this, PropName, e.what());
        }
        catch (const std::exception &e) {
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << ") restore error: " << e.what());
            Document::noteNotRead(*this, PropName, e.what());
        }
        catch (const char* e) {
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << ") restore error: " << e);
            ++propertiesNotRead();
        }
#ifndef FC_DEBUG
        catch (...) {
            FC_ERR(getFullName() << '.' << PropName << " (" << TypeName
                    << ") restore error: Unknown C++ exception thrown\n");
            ++propertiesNotRead();
        }
#endif
        reader.takeMissed();
        reader.readEndElement("Property",&guard);
    }
    reader.readEndElement("Properties");

    restoreStats.count += Cnt;
    restoreStats.total += std::chrono::steady_clock::now() - tRestore;
}

void PropertyContainer::onPropertyStatusChanged(const Property &prop, unsigned long oldStatus)
{
    (void)prop;
    (void)oldStatus;
}

void PropertyData::addProperty(OffsetBase offsetBase,const char* PropName, Property *Prop, const char* PropertyGroup , PropertyType Type, const char* PropertyDocu)
{
#ifndef FC_DEBUG
    if(!parentMerged)
#endif
    {
        short offset = offsetBase.getOffsetTo(Prop);
        if(offset < 0)
            THROWM(Base::RuntimeError,
                   std::string("Invalid static property '") + PropName + "'")
        auto &index = propertyData.get<1>();
        auto it = index.find(PropName);
        if(it == index.end()) {
            if(parentMerged)
                THROWM(Base::RuntimeError,
                       std::string("Cannot add static property '") + PropName
                           + "': the class property table was already merged with its parent's")
            index.emplace(PropName, PropertyGroup, PropertyDocu, offset, Type);
        } else{
#ifdef FC_DEBUG
            if(it->Offset != offset) {
                FC_ERR("Duplicate property '" << PropName << "'");
            }
#endif
        }
    }

    Prop->syncType(Type);
    Prop->myName = PropName;
}

void PropertyData::merge(PropertyData *other) const {
    if(!other)
        other = const_cast<PropertyData*>(parentPropertyData);
    if(other == parentPropertyData) {
        if(parentMerged)
            return;
        parentMerged = true;
    }
    if(other)  {
        other->merge();
        auto &index = propertyData.get<0>();
        for(const auto &spec : other->propertyData.get<0>())
            index.push_back(spec);
    }
}

void PropertyData::split(PropertyData *other) {
    if(other == parentPropertyData) {
        if(!parentMerged)
            return;
        parentMerged = false;
    }
    if(other)  {
        auto &index = propertyData.get<2>();
        for(const auto &spec : other->propertyData.get<0>())
            index.erase(spec.Offset);
    }
}

const PropertyData::PropertySpec *PropertyData::findProperty(OffsetBase offsetBase,const char* PropName) const
{
    (void)offsetBase;
    merge();
    auto &index = propertyData.get<1>();
    auto it = index.find(PropName);
    if(it != index.end())
        return &(*it);
    return nullptr;
}

const PropertyData::PropertySpec *PropertyData::findProperty(OffsetBase offsetBase,const Property* prop) const
{
    merge();
    int diff = offsetBase.getOffsetTo(prop);
    if(diff<0)
        return nullptr;

    auto &index = propertyData.get<2>();
    auto it = index.find(diff);
    if(it!=index.end())
        return &(*it);

    return nullptr;
}

const char* PropertyData::getName(OffsetBase offsetBase,const Property* prop) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,prop);

  if(Spec)
    return Spec->Name;
  else
    return nullptr;
}

short PropertyData::getType(OffsetBase offsetBase,const Property* prop) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,prop);

  if(Spec)
    return Spec->Type;
  else
    return 0;
}

short PropertyData::getType(OffsetBase offsetBase,const char* name) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,name);

  if(Spec)
    return Spec->Type;
  else
    return 0;
}

const char* PropertyData::getGroup(OffsetBase offsetBase,const Property* prop) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,prop);

  if(Spec)
    return Spec->Group;
  else
    return nullptr;
}

const char* PropertyData::getGroup(OffsetBase offsetBase,const char* name) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,name);

  if(Spec)
    return Spec->Group;
  else
    return nullptr;
}

const char* PropertyData::getDocumentation(OffsetBase offsetBase,const Property* prop) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,prop);

  if(Spec)
    return Spec->Docu;
  else
    return nullptr;
}

const char* PropertyData::getDocumentation(OffsetBase offsetBase,const char* name) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,name);

  if(Spec)
    return Spec->Docu;
  else
    return nullptr;
}

Property *PropertyData::getPropertyByName(OffsetBase offsetBase,const char* name) const
{
  const PropertyData::PropertySpec* Spec = findProperty(offsetBase,name);

  if(Spec)
    return reinterpret_cast<Property *>(Spec->Offset + offsetBase.getOffset());
  else
    return nullptr;
}

void PropertyData::getPropertyMap(OffsetBase offsetBase,std::map<std::string,Property*> &Map) const
{
    merge();
    for(auto &spec : propertyData.get<0>())
        Map[spec.Name] = reinterpret_cast<Property *>(spec.Offset + offsetBase.getOffset());
}

void PropertyData::getPropertyList(OffsetBase offsetBase,std::vector<Property*> &List) const
{
    merge();
    size_t base = List.size();
    List.reserve(base+propertyData.size());
    for (auto &spec : propertyData.get<0>())
        List.push_back(reinterpret_cast<Property *>(spec.Offset + offsetBase.getOffset()));
}

void PropertyData::getPropertyNamedList(OffsetBase offsetBase,
        std::vector<std::pair<const char*,Property*> > &List) const
{
    merge();
    size_t base = List.size();
    List.reserve(base+propertyData.size());
    for (auto &spec : propertyData.get<0>()) {
        auto prop = reinterpret_cast<Property *>(spec.Offset + offsetBase.getOffset());
        List.emplace_back(prop->getName(),prop);
    }
}



/** \defgroup PropFrame Property framework
    \ingroup APP
    \brief System to access object properties
\section Introduction
The property framework introduces the ability to access attributes (member variables) of a class by name without
knowing the class type. It's like the reflection mechanism of Java or C#.
This ability is introduced by the App::PropertyContainer class and can be used by all derived classes.

This makes it possible in the first place to make an automatic mapping to python (e.g. in App::FeaturePy) and
abstract editing properties in Gui::PropertyEditor.

\section Examples

Here some little examples how to use it:

\code
// search in PropertyList
Property *prop = _pcFeature->getPropertyByName(attr);
if(prop)
{
  return prop->getPyObject();
}
\endcode

or:

\code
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
\endcode

*/
