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
#include <algorithm>
#include <limits>

#include <QDir>
#include <QFileInfo>
#include <boost/algorithm/string/predicate.hpp>
#include <boost/iostreams/device/array.hpp>
#include <boost/iostreams/stream.hpp>

#include <Base/Console.h>
#include <Base/Exception.h>
#include <Base/Reader.h>
#include <Base/Stream.h>
#include <Base/Writer.h>
#include <Base/Tools.h>

#include "PropertyLinks.h"
#include "ExportSet.h"
#include "NamesOnly.h"
#include "Application.h"
#include "TransactionValue.h"
#include "FileHistory.h"
#include "LibraryPaths.h"
#include "TransactionLog.h"
#include "WriteScope.h"
#include "Transactions.h"
#include "Document.h"
#include "DocumentObject.h"
#include "DocumentObjectPy.h"
#include "DocumentObserver.h"
#include "GeoFeature.h"
#include "GroupExtension.h"
#include "Link.h"
#include "ObjectIdentifier.h"
#include "RecomputeHook.h"
#include "Sentence.h"


FC_LOG_LEVEL_INIT("App",true,true)

using namespace App;
using namespace Base;
using namespace std;
namespace sp = std::placeholders;
namespace bio = boost::iostreams;

//**************************************************************************
//**************************************************************************
// PropertyLinkBase
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE_ABSTRACT(App::PropertyLinkBase , App::Property)

static std::unordered_map<std::string, std::set<PropertyLinkBase*> > _LabelMap;

static std::unordered_map<App::DocumentObject *, std::unordered_set<PropertyLinkBase*> > _ElementRefMap;

PropertyLinkBase::PropertyLinkBase() = default;

PropertyLinkBase::~PropertyLinkBase() {
    unregisterLabelReferences();
    unregisterElementReference();
}

void PropertyLinkBase::setAllowExternal(bool allow) {
    setFlag(LinkAllowExternal,allow);
}

void PropertyLinkBase::setSilentRestore(bool allow) {
    setFlag(LinkSilentRestore,allow);
}

void PropertyLinkBase::setReturnNewElement(bool enable)
{ 
    setFlag(LinkNewElement, enable);
}

void PropertyLinkBase::setTouchedBit(bool forTarget)
{
    if (hasTouchedBit()) {
        if (!forTarget)
            setFlag(LinkTargetTouched, false);
        return;
    }
    setFlag(LinkTargetTouched, forTarget);
    Property::StatusBits bit;
    bit.set(Property::Touched);
    setStatus(bit, true);
}

void PropertyLinkBase::touch()
{
    setFlag(LinkTargetTouched, false);
    Property::touch();
}

void PropertyLinkBase::purgeTouched()
{
    setFlag(LinkTargetTouched, false);
    Property::purgeTouched();
}

void PropertyLinkBase::hasSetValue() {
    auto owner = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
    if(owner)
        owner->clearOutListCache();
    Property::hasSetValue();
}

bool PropertyLinkBase::isSame(const Property &other) const
{
    if(&other == this)
        return true;
    if(!other.isDerivedFrom(PropertyLinkBase::getClassTypeId())
        || getScope() != static_cast<const PropertyLinkBase*>(&other)->getScope())
        return false;

    FC_STATIC std::vector<App::DocumentObject*> ret;
    FC_STATIC std::vector<std::string> subs;
    FC_STATIC std::vector<App::DocumentObject*> ret2;
    FC_STATIC std::vector<std::string> subs2;

    ret.clear();
    subs.clear();
    ret2.clear();
    subs2.clear();
    getLinks(ret,true,&subs,false);
    static_cast<const PropertyLinkBase *>(&other)->getLinks(ret2,true,&subs2,true);

    return ret==ret2 && subs==subs2;
}

void PropertyLinkBase::unregisterElementReference() {
    for(auto obj : _ElementRefs) {
        auto it = _ElementRefMap.find(obj);
        if(it != _ElementRefMap.end()) {
            it->second.erase(this);
            if(it->second.empty())
                _ElementRefMap.erase(it);
            // Found in the map, so the feature is alive: a feature that is
            // destroyed takes its entry with it (clearElementReferences).
            if (auto geo = Base::freecad_dynamic_cast<GeoFeature>(obj))
                geo->onElementReferenceReleased(this);
        }
    }
    _ElementRefs.clear();
}

void PropertyLinkBase::clearElementReferences(DocumentObject *feature)
{
    _ElementRefMap.erase(feature);
}

void PropertyLinkBase::unregisterLabelReferences()
{
    for(auto &label : _LabelRefs) {
        auto it = _LabelMap.find(label);
        if(it!=_LabelMap.end()) {
            it->second.erase(this);
            if(it->second.empty())
                _LabelMap.erase(it);
        }
    }
    _LabelRefs.clear();
}

void PropertyLinkBase::getLabelReferences(std::vector<std::string> &subs,const char *subname) {
    const char *dot;
    for (; (subname = strchr(subname, '$')) != nullptr; subname = dot + 1) {
        ++subname;
        dot = strchr(subname,'.');
        if(!dot) break;
        subs.emplace_back(subname,dot-subname);
    }
}

void PropertyLinkBase::registerLabelReferences(std::vector<std::string> &&labels, bool reset) {
    if(reset)
        unregisterLabelReferences();
    for(auto &label : labels) {
        auto res = _LabelRefs.insert(std::move(label));
        if(res.second)
            _LabelMap[*res.first].insert(this);
    }
}

void PropertyLinkBase::checkLabelReferences(const std::vector<std::string> &subs, bool reset) {
    if(reset)
        unregisterLabelReferences();
    std::vector<std::string> labels;
    for(auto &sub : subs) {
        labels.clear();
        getLabelReferences(labels,sub.c_str());
        registerLabelReferences(std::move(labels),false);
    }
}

std::string PropertyLinkBase::updateLabelReference(const App::DocumentObject *parent,
        const char *subname, App::DocumentObject *obj, const std::string &ref, const char *newLabel)
{
    if(!obj || !obj->isAttachedToDocument() || !parent || !parent->isAttachedToDocument())
        return {};

    // Because the label is allowed to be the same across different
    // hierarchies, we have to search for all occurrences, and make sure the
    // referenced sub-object at the found hierarchy is actually the given
    // object.
    for (const char *pos = subname; ((pos = strstr(pos, ref.c_str())) != nullptr); pos += ref.size()) {
        // Only a whole step counts. "$Elements." inside "$$Elements." is a
        // step through the property Elements, which no relabel changes.
        if (pos != subname && pos[-1] != '.')
            continue;
        auto sub = std::string(subname,pos+ref.size()-subname);
        auto sobj = parent->getSubObject(sub.c_str());
        if(sobj == obj) {
            sub = subname;
            sub.replace(pos+1-subname,ref.size()-2,newLabel);
            return sub;
        }
    }
    return {};
}

std::vector<std::pair<Property*, std::unique_ptr<Property> > >
PropertyLinkBase::updateLabelReferences(App::DocumentObject *obj, const char *newLabel)
{
    std::vector<std::pair<Property*,std::unique_ptr<Property> > >  ret;
    if(!obj || !obj->isAttachedToDocument())
        return ret;
    auto it = _LabelMap.find(obj->Label.getStrValue());
    if(it == _LabelMap.end())
        return ret;
    std::string ref("$");
    ref += obj->Label.getValue();
    ref += '.';
    std::vector<PropertyLinkBase*> props;
    props.reserve(it->second.size());
    props.insert(props.end(),it->second.begin(),it->second.end());
    for(auto prop : props) {
        if(!prop->getContainer())
            continue;
        std::unique_ptr<Property> copy(prop->CopyOnLabelChange(obj,ref,newLabel));
        if(copy)
            ret.emplace_back(prop,std::move(copy));
    }
    return ret;
}

static std::string propertyName(const Property *prop) {
    if(!prop)
        return {};
    if(!prop->getContainer() || !prop->hasName()) {
        auto xlink = Base::freecad_dynamic_cast<const PropertyXLink>(prop);
        if(xlink)
            return propertyName(xlink->parent());
    }
    return prop->getFullName();
}

std::vector<App::SubObjectT>
PropertyLinkBase::linkedElementsT(bool all) const
{
    std::vector<App::DocumentObject*> objs;
    std::vector<std::string> subs;
    getLinks(objs,all,&subs,true);
    std::vector<App::SubObjectT> res;
    res.reserve(objs.size());
    assert(objs.size() == subs.size());
    for (unsigned i=0; i<objs.size(); ++i)
        res.emplace_back(objs[i], subs[i].c_str());
    return res;
}

const std::unordered_set<PropertyLinkBase*>&
PropertyLinkBase::getElementReferences(DocumentObject *feature)
{
    static std::unordered_set<PropertyLinkBase*> none;

    auto it = _ElementRefMap.find(feature);
    if(it == _ElementRefMap.end())
        return none;

    return it->second;
}

std::map<DocumentObject*, std::vector<PropertyLinkBase*>>
PropertyLinkBase::getExternalElementReferences(const Document *doc)
{
    std::map<DocumentObject*, std::vector<PropertyLinkBase*>> res;
    if (!doc)
        return res;
    for (auto &v : _ElementRefMap) {
        if (!v.first || v.first->getDocument() == doc)
            continue;
        for (auto prop : v.second) {
            auto owner = Base::freecad_dynamic_cast<DocumentObject>(prop->getContainer());
            if (owner && owner->getDocument() == doc)
                res[v.first].push_back(prop);
        }
    }
    return res;
}

namespace {
/// How _updateElementReference() takes a mapped name the shape does not
/// have, inside followElementReferences()
enum class Following {
    No,     ///< as ever: searched by geometry, else marked missing
    Names,  ///< left as it is, and said in followMissed
    Mark,   ///< marked missing, nothing searched
    /// As No, and an element no mapped name says -- of a shape nobody
    /// named, an import's -- is searched by geometry too (sec 31.34)
    Unnamed,
};
thread_local Following following = Following::No;
thread_local bool followMissed = false;

struct FollowingScope
{
    explicit FollowingScope(Following how) : before(following) { following = how; }
    ~FollowingScope() { following = before; }
    Following before;
};
}

/// A tool's preview that was removed while a step still held a link to it: an
/// undo or a redo writes the link without it (Document::dropLinksToGonePreviews())
static bool isGonePreview(const DocumentObject *obj)
{
    return obj && !obj->isAttachedToDocument() && obj->isPreview();
}

void PropertyLinkBase::followElementReferences(const ElementEvidence &evidence)
{
    if (!getContainer())
        return;
    // Updating one may register or release another
    const std::vector<DocumentObject*> features(_ElementRefs.begin(), _ElementRefs.end());
    for (auto feature : features) {
        if (!feature || !feature->isAttachedToDocument() || !_ElementRefs.count(feature))
            continue;
        {
            FollowingScope byName(Following::Names);
            followMissed = false;
            updateElementReference(feature, false, true);
        }
        if (!followMissed || !_ElementRefs.count(feature))
            continue;
        auto geo = Base::freecad_dynamic_cast<GeoFeature>(feature);
        if (geo && evidence && evidence(geo, this)) {
            // The feature has what this was written against: as any
            // reference whose element went, and one that no name says, by
            // the geometry its number had there (sec 31.34)
            FollowingScope search(Following::Unnamed);
            updateElementReference(feature, false, true);
        }
        else {
            FollowingScope marked(Following::Mark);
            updateElementReference(feature, false, true);
        }
    }
}

void PropertyLinkBase::updateElementReferences(DocumentObject *feature, bool reverse) {
    if(!feature || !feature->isAttachedToDocument())
        return;
    auto it = _ElementRefMap.find(feature);
    if(it == _ElementRefMap.end())
        return;
    // What is written from here on follows the feature's shape: nobody
    // sets it (docs/TransactionLogJournal.md sec 31.25)
    TransactionFollowing scope;
    std::vector<PropertyLinkBase*> props;
    props.reserve(it->second.size());
    props.insert(props.end(),it->second.begin(),it->second.end());
    // In an order of their own, not their addresses': one reference's update
    // may name an element another's then reads by a name derived from it (a
    // wire's from its edges'), and a set of pointers ordered them otherwise
    // from one run, or one process, to the next (docs/WorkerProcess.md sec
    // 20: a binder's wire named by a worker in one run of three)
    auto key = [](const PropertyLinkBase* prop) {
        auto owner = dynamic_cast<const DocumentObject*>(prop->getContainer());
        return std::make_tuple(owner ? 0 : 1, owner ? owner->getID() : 0L,
                               std::string(prop->getName() ? prop->getName() : ""));
    };
    std::sort(props.begin(), props.end(), [&key](const PropertyLinkBase* a, const PropertyLinkBase* b) {
        return key(a) < key(b);
    });
    for(auto prop : props) {
        // Put in from a worker's result in this recompute: brought up to
        // date there, for this change of the feature. Again here its new
        // numbers read as the numbers before (RecomputeHook::linkPutIn())
        if (RecomputeHook::isLinkPutIn(*prop))
            continue;
        if(prop->getContainer()) {
            try {
                prop->updateElementReference(feature,reverse,true);
            }catch(Base::Exception &e) {
                e.ReportException();
                FC_ERR("Failed to update element reference of " << propertyName(prop));
            }catch(std::exception &e) {
                FC_ERR("Failed to update element reference of " << propertyName(prop)
                        << ": " << e.what());
            }
        }
    }
}

/// The table of the document owning 'container', null for a property no
/// document owns.
static StringHasherRef ownerHasher(const PropertyContainer *container)
{
    auto owner = dynamic_cast<const DocumentObject*>(container);
    if (!owner || !owner->getDocument())
        return {};
    return owner->getDocument()->getStringHasher();
}

/// The table the names of 'geo' are in: its geometry's, else its document's.
static StringHasherRef elementHasher(const GeoFeature *geo)
{
    if (!geo)
        return {};
    auto prop = geo->getPropertyOfGeometry();
    auto data = prop ? prop->getComplexData() : nullptr;
    if (data && data->Hasher)
        return data->Hasher;
    return geo->getDocument() ? geo->getDocument()->getStringHasher() : StringHasherRef();
}

/** The element part of a name, ';<mapped>.<indexed>', with the string ids of
 * its mapped name rewritten from one table's to another's: imported into
 * 'to', holding in 'sids' what the new text names, or looked up with 'sids'
 * null, taking nothing in. False when a string cannot be had, which for a
 * lookup means the other table has no such name. An element part with no
 * mapped name comes back as it is.
 */
static bool translateElement(const char *element, const StringHasher &from, StringHasher &to,
                             std::string &out, Data::ElementIDRefs *sids)
{
    const char *mapped = Data::isMappedElement(element);
    if (!mapped) {
        out = element;
        return true;
    }
    // A mapped name has no dot: the last one starts the indexed name.
    const char *dot = strrchr(mapped, '.');
    QByteArray text(mapped, dot ? static_cast<int>(dot - mapped) : static_cast<int>(strlen(mapped)));
    QByteArray res;
    StringHasher::ImportMemo memo;
    QVector<StringIDRef> named;
    bool ok = sids ? to.importText(text, from, res, &named, memo)
                   : to.lookupText(text, from, res, memo);
    if (!ok)
        return false;
    out = Data::elementMapPrefix();
    out.append(res.constData(), res.size());
    if (dot)
        out += dot;
    if (sids)
        *sids = std::move(named);
    return true;
}

/// A reference across tables keeps 'first' imported into the owner's table:
/// what the file stores (docs/TransactionLogJournal.md sec 27.76 item 5).
static void storeShadow(PropertyLinkBase::ShadowSub &shadow, StringHasher &owner,
                        const StringHasher &target)
{
    shadow.pending = false;
    const char *element = Data::findElementName(shadow.first.c_str());
    if (!element || !Data::isMappedElement(element)
            || !translateElement(element, target, owner, shadow.stored, &shadow.storedIds)) {
        shadow.stored.clear();
        shadow.storedIds.clear();
    }
}

/** A restored reference across tables (docs/TransactionLogJournal.md sec 27.76 item
 * 5) takes its working form, 'first', from what the file stored: the stored
 * name looked up by content in the target's table, which the target may have
 * compacted or re-minted since. The ids read are held in the owner's table.
 * False when the target's table has not got a string the name names: its
 * current shape has no such element. 'first' is then emptied and the old
 * style name carries the missing marker, so that nothing resolves the stale
 * text or adopts the indexed name; the lookup is tried again each time the
 * reference is updated.
 */
static bool lookupShadow(DocumentObject *obj, std::string &sub,
                         PropertyLinkBase::ShadowSub &shadow, const StringHasherRef &owner)
{
    if (!shadow.pending)
        return true;
    if (!owner || shadow.stored.empty()) {
        shadow.pending = false;
        return true;
    }
    const std::string &names = shadow.first.empty() ? shadow.second : shadow.first;
    const char *element = Data::findElementName(names.c_str());
    std::string prefix(names.c_str(), element ? element - names.c_str() : names.size());
    GeoFeature *geo = nullptr;
    std::pair<std::string, std::string> unused;
    GeoFeature::resolveElement(obj, prefix.c_str(), unused, false,
            GeoFeature::ElementNameType::Export, nullptr, nullptr, &geo);
    StringHasherRef target = elementHasher(geo);
    if (!target)
        return true;
    if (!shadow.savedIds.empty()) {
        shadow.storedIds.clear();
        for (long id : shadow.savedIds) {
            if (auto sid = owner->getID(id))
                shadow.storedIds.push_back(sid);
        }
        shadow.savedIds.clear();
    }
    std::string working;
    if (target == owner) {
        // One table after all: the stored name is the working one.
        working = shadow.stored;
        shadow.sids = shadow.storedIds;
        shadow.stored.clear();
        shadow.storedIds.clear();
    }
    else if (!translateElement(shadow.stored.c_str(), *owner, *target, working, nullptr)) {
        const char *dot = strrchr(shadow.stored.c_str(), '.');
        std::string marked = prefix;
        const char *indexed = dot ? dot + 1 : shadow.stored.c_str();
        if (!boost::starts_with(indexed, Data::missingPrefix()))
            marked += Data::missingPrefix();
        marked += indexed;
        // As a missing reference's value reads (_updateElementReference).
        sub = marked;
        shadow.second = std::move(marked);
        shadow.first.clear();
        return false;
    }
    std::string first = prefix + working;
    if (sub == shadow.first || Data::hasMappedElementName(sub.c_str()))
        sub = first;
    shadow.first = std::move(first);
    shadow.pending = false;
    return true;
}

/** Hold the string ids of the element 'shadow' names in 'geo'
 * (docs/TransactionLogJournal.md sec 27.75). 'element' is the element part of the
 * resolved new style name, null while the element is missing: a missing
 * reference keeps what it holds, which is the point. An element the
 * reference moved to takes the map's ids. Otherwise the ids a file gave are
 * held first -- numbers of the target document's table, looked up as they
 * are -- and the map is asked only when nothing is held yet.
 *
 * A reference whose names are another table's than the owner's (sec 27.76
 * item 5) holds the target's ids in memory, and keeps its name imported into
 * the owner's table as well: that is what a save writes, and what outlives
 * the target's own saves while this document is closed.
 */
static void holdShadowIDs(PropertyLinkBase::ShadowSub &shadow, const GeoFeature *geo,
                          const char *element, bool moved, const StringHasherRef &owner)
{
    if (!geo)
        return;
    StringHasherRef target = elementHasher(geo);
    if (owner && target && owner != target) {
        // Another table's numbers, as a file before sec 27.76 item 5 wrote
        // them, say nothing once that table has been saved on its own.
        shadow.savedIds.clear();
        if (element && (moved || shadow.sids.empty()))
            shadow.sids = geo->getElementIDs(element);
        if (element && (moved || shadow.stored.empty() || shadow.pending))
            storeShadow(shadow, *owner, *target);
        return;
    }
    shadow.stored.clear();
    shadow.storedIds.clear();
    shadow.pending = false;
    if (moved && element) {
        shadow.sids = geo->getElementIDs(element);
        shadow.savedIds.clear();
        return;
    }
    if (!shadow.savedIds.empty()) {
        if (!target)
            return;
        shadow.sids.clear();
        for (long id : shadow.savedIds) {
            if (auto sid = target->getID(id))
                shadow.sids.push_back(sid);
        }
        shadow.savedIds.clear();
        return;
    }
    if (shadow.sids.empty() && element)
        shadow.sids = geo->getElementIDs(element);
}

/// The element part of a shadow's new style name, null when it has none.
static const char *shadowElement(const PropertyLinkBase::ShadowSub &shadow)
{
    if (shadow.first.empty())
        return nullptr;
    const char *element = Data::findElementName(shadow.first.c_str());
    return element && element[0] ? element : nullptr;
}

void PropertyLinkBase::_registerElementReference(App::DocumentObject *obj, std::string &sub, ShadowSub &shadow)
{
    if(!obj || !obj->isAttachedToDocument() || sub.empty())
        return;
    // Missing by the lookup, 'first' is empty and the branch below takes it.
    lookupShadow(obj, sub, shadow, ownerHasher(getContainer()));
    // A sub-name carrying the missing marker is asked about again rather
    // than taken as it is: restored with its old shadow, it is the reload
    // request of docs/TopoNamingEnhance.md section 7 (_updateElementReference
    // searches the retained evidence while the document is restoring).
    if(shadow.first.empty() || GeoFeature::hasMissingElement(sub.c_str())) {
        _updateElementReference(0,obj,sub,shadow,false);
        return;
    }
    GeoFeature *geo = 0;
    const char *element = 0;
    std::pair<std::string, std::string> elementName;
    GeoFeature::resolveElement(obj,sub.c_str(), elementName,true,
                GeoFeature::ElementNameType::Export,0,&element,&geo);
    if(!geo || !element || !element[0])
        return;

    // A restored shadow is taken as it is when the geometry it names was
    // saved together with this document.  Reached through a link into
    // another document it was not: that document may have been edited
    // while this one was closed, and a reference merely registered here
    // reads as saved whatever happened to the face, until a later
    // regeneration confirms it against the wrong baseline.  So it is
    // verified now, while the document is restoring and the reload
    // request above can serve it (docs/TopoNamingEnhance.md 7.16).
    auto owner = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
    if (owner && owner->getDocument() && geo->getDocument() != owner->getDocument()
            && (testFlag(LinkRestoring)
                || owner->getDocument()->testStatus(Document::Restoring))) {
        _updateElementReference(0,obj,sub,shadow,false);
        return;
    }

    holdShadowIDs(shadow, geo, shadowElement(shadow), false, ownerHasher(getContainer()));
    if(_ElementRefs.insert(geo).second)
        _ElementRefMap[geo].insert(this);
}

void PropertyLinkBase::restoreLabelReference(const DocumentObject *obj,
        std::string &subname, ShadowSub *shadow)
{
    std::ostringstream ss;
    char *sub = &subname[0];
    char *next=sub;
    for(char *dot=strchr(next,'.');dot;next=dot+1,dot=strchr(next,'.')) {
        if(dot!=next && dot[-1]!='@')
            continue;
        DocumentObject *sobj;
        try {
            StringGuard guard(dot-1);
            sobj = obj->getSubObject(subname.c_str());
            if(!sobj) {
                FC_ERR("Failed to restore label reference " << obj->getFullName()
                        << '.' << ss.str());
                return;
            }
        }catch(...){
            throw;
        }
        ss.write(sub,next-sub);
        ss << '$' << sobj->Label.getStrValue() << '.';
        sub = dot+1;
    }
    if(sub == subname.c_str())
        return;

    size_t count = sub-subname.c_str();
    const auto &newSub = ss.str();
    if(shadow && shadow->second.size()>=count)
        shadow->second = newSub + (shadow->second.c_str()+count);
    if(shadow && shadow->first.size()>=count)
        shadow->first = newSub + (shadow->first.c_str()+count);
    subname = newSub + sub;
}

/** The guard on a reference that resolves (docs/TopoNamingEnhance.md sec
 * 9.12). The target has just changed its shape and the reference's name is
 * still one of its names. A name that holds a place -- the second of two
 * results, the first of several -- may by now be the name of another
 * element, and nothing said so: the reference moved, silently. Here the
 * element the reference was on is looked for in the new shape by its
 * geometry, as a missing one is. Where it is still there, unchanged, as one
 * element, and that is not the element the name finds, the reference has
 * been moved off it: said in the report, and kept with the reference
 * (ShadowSub::elsewhere) for the panel that shows it. The reference itself
 * goes on by its name: a shape that changed is no ground for moving it
 * unseen (ruled 2026-11-11).
 */
void PropertyLinkBase::doubtElementReference(GeoFeature *geo, DocumentObject *obj,
        const char *subname, const char *element, ShadowSub &shadow,
        const ShadowSub &resolved)
{
    if (resolved.first.empty() || shadow.second.empty())
        return;
    // What is kept is saved with the reference: a change of it is a change
    // to what the file holds
    struct NoteKept
    {
        PropertyLinkBase *prop;
        const std::string &kept;
        std::string was;
        ~NoteKept()
        {
            if (kept == was)
                return;
            auto owner = freecad_dynamic_cast<DocumentObject>(prop->getContainer());
            if (owner && owner->getDocument())
                owner->getDocument()->noteSavedChange(owner);
        }
    } noteKept {this, shadow.elsewhere, shadow.elsewhere};
    // The element as the reference held it before this change, by number
    const char *oldElement = Data::findElementName(shadow.second.c_str());
    const char *newElement = Data::findElementName(resolved.second.c_str());
    if (!oldElement || !oldElement[0] || Data::hasMissingElement(oldElement)
            || !newElement || !newElement[0])
        return;
    std::string oldSub(subname, strlen(subname) - strlen(element));
    oldSub += oldElement;
    const auto &names = geo->searchElementCache(oldElement,
            Data::SearchOption::CheckGeometry, 1e-7, 1e-10, this, obj, oldSub.c_str());
    // Not there any more: it changed, and the name is all there is to go by.
    // There as the element the name finds: nothing moved.
    if (names.empty() || std::find(names.begin(), names.end(), newElement) != names.end()) {
        // What was kept from before stays only while it still names an
        // element other than this one
        if (!shadow.elsewhere.empty()) {
            ShadowSub kept;
            const char *keptElement = nullptr;
            GeoFeature::resolveElement(obj, shadow.elsewhere.c_str(), kept, true,
                    GeoFeature::ElementNameType::Export, nullptr, &keptElement);
            if (kept.first.empty() || GeoFeature::hasMissingElement(kept.second.c_str())
                    || kept.second == resolved.second)
                shadow.elsewhere.clear();
        }
        return;
    }
    // In several places: which of them it is cannot be told
    if (names.size() != 1) {
        shadow.elsewhere.clear();
        return;
    }
    std::string there(subname, strlen(subname) - strlen(element));
    there += names.front();
    ShadowSub found;
    GeoFeature::resolveElement(obj, there.c_str(), found, true,
            GeoFeature::ElementNameType::Export);
    shadow.elsewhere = found.first.empty() ? found.second : found.first;
    FC_WARN(propertyName(this) << " element reference " << obj->getFullName() << " "
            << resolved.first << " names " << newElement << " now, and the element it was on is "
            << names.front() << ": the reference goes by the name; check it");
}

std::vector<PropertyLinkBase::ReferenceElsewhere>
PropertyLinkBase::getReferencesElsewhere(const PropertyContainer *owner)
{
    std::vector<ReferenceElsewhere> res;
    if (!owner)
        return res;
    auto add = [&res](const Property *prop, DocumentObject *obj, const std::string &sub,
                      const ShadowSub &shadow) {
        if (!obj || !obj->isAttachedToDocument() || shadow.elsewhere.empty())
            return;
        // As the target has it now; one it has no more is no answer
        ShadowSub there;
        GeoFeature::resolveElement(obj, shadow.elsewhere.c_str(), there, true,
                GeoFeature::ElementNameType::Export);
        if (there.first.empty() || there.second.empty()
                || GeoFeature::hasMissingElement(there.second.c_str())
                || there.second == sub || there.second == shadow.second)
            return;
        res.push_back({prop, obj, shadow.second.empty() ? sub : shadow.second, there.second});
    };
    std::vector<Property*> props;
    owner->getPropertyList(props);
    for (auto prop : props) {
        if (auto link = freecad_dynamic_cast<PropertyLinkSub>(prop)) {
            const auto &subs = link->getSubValues();
            const auto &shadows = link->getShadowSubs();
            for (size_t i = 0; i < subs.size() && i < shadows.size(); ++i)
                add(prop, link->getValue(), subs[i], shadows[i]);
        }
        else if (auto list = freecad_dynamic_cast<PropertyLinkSubList>(prop)) {
            const auto &objs = list->getValues();
            const auto &subs = list->getSubValues();
            const auto &shadows = list->getShadowSubs();
            for (size_t i = 0; i < objs.size() && i < subs.size() && i < shadows.size(); ++i)
                add(prop, objs[i], subs[i], shadows[i]);
        }
        else if (auto xlink = freecad_dynamic_cast<PropertyXLink>(prop)) {
            const auto &subs = xlink->getSubValues();
            const auto &shadows = xlink->getShadowSubs();
            for (size_t i = 0; i < subs.size() && i < shadows.size(); ++i)
                add(prop, xlink->getValue(), subs[i], shadows[i]);
        }
    }
    return res;
}

bool PropertyLinkBase::_updateElementReference(DocumentObject *feature,
        App::DocumentObject *obj, std::string &sub, ShadowSub &shadow,
        bool reverse, bool notify)
{
    if(!obj || !obj->isAttachedToDocument()) return false;
    auto hasher = ownerHasher(getContainer());
    // Missing by the lookup, 'first' is empty and the old style name carries
    // the missing marker, which is resolved below as any restored missing
    // reference is.
    bool found = lookupShadow(obj, sub, shadow, hasher);
    ShadowSub elementName;
    const char *subname;
    if(shadow.first.size())
        subname = shadow.first.c_str();
    else if(shadow.second.size())
        subname = shadow.second.c_str();
    else
        subname = sub.c_str();
    GeoFeature *geo = 0;
    const char *element=0;
    auto ret = GeoFeature::resolveElement(obj,subname, elementName,true,
                GeoFeature::ElementNameType::Export,feature,&element,&geo);
    if(!ret || !geo || !element || !element[0]) {
        if(elementName.second.size())
            shadow.second.swap(elementName.second);
        return false;
    }

    if(_ElementRefs.insert(geo).second)
        _ElementRefMap[geo].insert(this);

    bool missing = GeoFeature::hasMissingElement(elementName.second.c_str());
    bool unnamed = false;
    if (!missing && Data::hasMissingElement(element)) {
        // The sub-name is itself the missing marker ('?Face3', what a
        // missing reference reads as once it has been saved and restored).
        // Looked up as a name it comes back as an unknown mapped name with
        // no indexed one, which a regeneration below would adopt and then
        // write out as an empty sub-name.  It is missing, as marked; the
        // search below may still recover it.
        elementName.first.clear();
        elementName.second.assign(subname, element - subname);
        elementName.second += element;
        missing = true;
    }
    // A reference being restored: the link is coming back from a file
    // (restoreLink), or the whole document is (onContainerRestored).  A
    // reference that is missing now was resolved against a shape the file
    // no longer holds, and this is its one chance to ask for the evidence
    // the feature, or this document, kept for it (docs/TopoNamingEnhance.md
    // section 7, the reload flow).
    auto owner = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
    bool restoring = !feature
        && (testFlag(LinkRestoring)
            || (owner && owner->getDocument()
                      && owner->getDocument()->testStatus(Document::Restoring)));
    if (!reverse && feature == geo && !missing && following == Following::No)
        doubtElementReference(geo, obj, subname, element, shadow, elementName);
    if (!reverse) {
        // Missing by the lookup while restoring, it was there when the file
        // was saved: the target changed while this document was closed, and
        // the search below is what the restore is for (TopoNamingEnhance.md
        // 7.16).
        if (elementName.first.empty() && !(restoring && !found)) {
            // No name says the element -- a shape nobody named, an
            // import's (sec 31.34). In a merge its number is theirs': said
            // as a name missed is, so that what it was written against is
            // had, and then searched for by geometry as a missing one is.
            const bool merged = feature == geo && !GeoFeature::hasMissingElement(sub.c_str());
            if (following == Following::Names && merged) {
                followMissed = true;
                return false;
            }
            if (following != Following::Unnamed || !merged) {
                shadow.second.swap(elementName.second);
                return false;
            }
            unnamed = true;
            missing = true;
        }
        // Unchanged, unless it is a missing reference being restored: the
        // XML pass may have resolved it before the shapes arrived, and the
        // request below is what the restore is for.
        if(shadow==elementName && !(restoring && missing) && !unnamed) {
            holdShadowIDs(shadow, geo, missing ? nullptr : shadowElement(shadow), false, hasher);
            return false;
        }
    }
    // A value another branch wrote, taken by its names first
    // (followElementReferences)
    if (following == Following::Names && missing) {
        if (!GeoFeature::hasMissingElement(sub.c_str()))
            followMissed = true;
        return false;
    }
    // Regenerating for a new map version ('reverse'), the old element is
    // looked up by its number in the shape the feature had and found again
    // by geometry. A reference that says already what the new map says is
    // not one written against that shape: it was set since. A property
    // that mirrors another (Support and AttachmentSupport, UpToFace and
    // UpToShape) is pasted the other's value as soon as that one is
    // brought up to date, and brought up to date itself in the same pass:
    // its new number, read as an old one, was moved once more, and pasted
    // back (a pad whose sketch's wire now starts an edge later: Face4 to
    // Face3, right, then Face3 to Face2, and the sketch on it failed).
    if (reverse && !missing && !unnamed && !shadow.first.empty() && shadow == elementName) {
        holdShadowIDs(shadow, geo, shadowElement(shadow), false, hasher);
        return false;
    }
    // Nor searched where the feature has not the shape it was written
    // against: its old element is a number in that branch's shape, and
    // looked up by position in a shape of this feature it is some other
    // element.
    if ((feature == geo || restoring) && (missing || reverse) && following != Following::Mark) {
        // If the referenced element is missing, or we are generating element
        // map for the first time, or we are re-generating the element map due
        // to version change, i.e. 'reverse', try search by geometry first
        const char *oldElement = Data::findElementName(shadow.second.c_str());
        if (restoring) {
            // Nothing was resolved before in this session: the old element is
            // the indexed name the file carried, which the missing marker
            // preserves ('?Face3' for a reference that was 'Face3').
            if (!oldElement || !oldElement[0])
                oldElement = Data::findElementName(elementName.second.c_str());
            if (oldElement && Data::hasMissingElement(oldElement))
                oldElement += Data::missingPrefix().size();
        }
        if(oldElement && oldElement[0] && !Data::hasMissingElement(oldElement)) {
            // The reference as this property holds it, ending in the old
            // element: what evidence kept by this document is filed under.
            std::string oldSub(subname, strlen(subname) - strlen(element));
            oldSub += oldElement;
            // The name it has for it, where it is missing and has one: evidence
            // kept for another element is told by it (986)
            std::string oldName;
            if (missing && !reverse && !unnamed && !shadow.first.empty()) {
                const std::string named = Data::newElementName(shadow.first.c_str());
                const char *mapped = Data::findElementName(named.c_str());
                mapped = mapped ? Data::isMappedElement(mapped) : nullptr;
                if (mapped)
                    oldName = mapped;
            }
            const auto &names = geo->searchElementCache(oldElement,
                    Data::SearchOption::CheckGeometry, 1e-7, 1e-10, this, obj, oldSub.c_str(),
                    oldName.empty() ? nullptr : oldName.c_str());
            if(names.size()) {
                missing = false;
                std::string newsub(subname, strlen(subname) - strlen(element));
                newsub += names.front();
                GeoFeature::resolveElement(obj, newsub.c_str(), elementName,true,
                        GeoFeature::ElementNameType::Export,feature);
                const auto &oldName = shadow.first.size()?shadow.first:shadow.second;
                const auto &newName = elementName.first.size()?elementName.first:elementName.second;
                if (oldName != newName) {
                    FC_WARN(propertyName(this) 
                            << " auto change element reference " << ret->getFullName() << " "
                            << oldName << " -> " << newName);
                }
            }
            // Not found, an unnamed one is marked as a missed name is: left
            // as its number, it is some other element of this shape
            else if (unnamed) {
                std::string marked(subname, strlen(subname) - strlen(element));
                marked += Data::missingPrefix();
                marked += element;
                elementName.second = marked;
            }
            // Note: the following code proves to be too risky. There is no way
            // (so far) to ensure the recompute do not change the geometry. If
            // the geometry does remain the same, the above geometry search
            // should be able to find the new reference any way!
#if 0
            else if (missing && reverse && shadow.first.size()) {
                // reverse means we are trying to either generate the element
                // name for the first time, or upgrade to a new map version. In
                // case of upgrading, we still consult the original mapped name
                // in first try. Here means the first try failed, and the
                // geometry search cannot find any match, so we try the
                // non-mapped name as a last resort.
                // 
                // WARNING! We are assuming the recomputation is done with no
                // actual property change, and the resulting geometry remains
                // the same. If this condition is not met, the result may be
                // undesirable. TODO: find a way to ensure this condition.

                GeoFeature::resolveElement(obj, shadow.second.c_str(), elementName, true,
                        GeoFeature::ElementNameType::Export,feature);
                if(!elementName.second.empty()) {
                    missing = Data::hasMissingElement(elementName.second.c_str());
                    if (!missing) {
                        FC_WARN(propertyName(this) 
                            << " element reference changed " << ret->getFullName() << " "
                            << shadow.first << " -> " << elementName.first);
                    }
                }
            }
#endif
        }
    }

    // A reference put right with no signal -- a restore's (docs/
    // TransactionLogJournal.md sec 38.14) -- is still a change to what the file
    // holds, which a folder's next save must not keep the old file over.
    struct NoteChange
    {
        PropertyLinkBase* prop;
        const std::string& sub;
        const ShadowSub& shadow;
        std::string subWas;
        ShadowSub shadowWas;
        ~NoteChange()
        {
            if (sub == subWas && shadow == shadowWas)
                return;
            auto obj = freecad_dynamic_cast<DocumentObject>(prop->getContainer());
            if (obj && obj->getDocument())
                obj->getDocument()->noteSavedChange(obj);
        }
    };
    std::optional<NoteChange> noteChange;
    if(notify)
        aboutToSetValue();
    else
        noteChange.emplace(NoteChange {this, sub, shadow, sub, shadow});

    auto updateSub = [&](const std::string &newSub) {
        if (sub != newSub) {
            signalUpdateElementReference(sub, newSub);
            sub = newSub;
        }
    };

    if(missing) {
        std::ostringstream ss;
        ss << propertyName(this) 
                << " missing element reference " << ret->getFullName() << " "
                << (elementName.first.size()?elementName.first:elementName.second);
        if (owner && owner->isRecomputing())
            FC_WARN(ss.str());
        else
            FC_LOG(ss.str());
        shadow.second.swap(elementName.second);
        holdShadowIDs(shadow, geo, nullptr, false, hasher);
    } else {
        FC_TRACE(propertyName(this) 
                << " element reference shadow update " << ret->getFullName() << " "
                << shadow.first << " -> " << elementName.first);
        shadow.swap(elementName);
        holdShadowIDs(shadow, geo, shadowElement(shadow), true, hasher);
        if(shadow.first.size() && Data::hasMappedElementName(sub.c_str()))
            updateSub(shadow.first);
        // Found by geometry with no name (sec 31.34): its number is all
        else if (unnamed)
            updateSub(shadow.second);
    }

    if(reverse) {
        if(shadow.first.size() && Data::hasMappedElementName(sub.c_str()))
            updateSub(shadow.first);
        else
            updateSub(shadow.second);
        return true;
    }
    if (missing) {
        if (sub != shadow.first)
            updateSub(shadow.second);
        return true;
    }
    auto pos2 = shadow.first.rfind('.');
    if(pos2 == std::string::npos)
        return true;
    ++pos2;
    auto pos = sub.rfind('.');
    if(pos == std::string::npos)
        pos = 0;
    else
        ++pos;
    if(pos==pos2) {
        if(sub.compare(pos,sub.size()-pos,&shadow.first[pos2])!=0) {
            FC_LOG("element reference update " << sub << " -> " << shadow.first);
            std::string newSub(sub);
            newSub.replace(pos,sub.size()-pos,&shadow.first[pos2]);
            updateSub(newSub);
        } 
    } else if(sub!=shadow.second) {
        FC_LOG("element reference update " << sub << " -> " << shadow.second);
        updateSub(shadow.second);
    }
    return true;
}

std::pair<DocumentObject*, std::string>
PropertyLinkBase::tryReplaceLink(const PropertyContainer *owner, DocumentObject *obj,
    const DocumentObject *parent, DocumentObject *oldObj, DocumentObject *newObj, const char *subname)
{
    std::pair<DocumentObject*, std::string> res;
    res.first = 0;
    if (!obj)
        return res;

    if(oldObj == obj) {
        if(owner == parent) {
            res.first = newObj;
            if(subname) res.second = subname;
            return res;
        }
        return res;
    } else if (newObj == obj) {
        // This means the new object is already sub-object of this parent
        // (consider a case of swapping the tool and base object of the Cut
        // feature). We'll swap the old and new object.
        return tryReplaceLink(owner, obj, parent, newObj, oldObj, subname);
    }

    if(!subname || !subname[0])
        return res;

    App::DocumentObject *prev = obj;
    std::size_t prevPos = 0;
    std::string sub = subname;
    for(auto pos=sub.find('.');pos!=std::string::npos;pos=sub.find('.',pos)) {
        ++pos;
        char c = sub[pos];
        if (c == '.')
            continue;
        sub[pos] = 0;
        auto sobj = obj->getSubObject(sub.c_str());
        sub[pos] = c;
        if(!sobj)
            break;
        if(sobj == oldObj) {
            if(prev == parent) {
                // A step through a property follows whatever the property
                // holds, so there is nothing to rewrite
                App::DocumentObject *propObj = nullptr;
                if(prev->resolvePropertyStep(sub.c_str()+prevPos, propObj))
                    break;
                if(sub[prevPos] == '$')
                    sub.replace(prevPos+1,pos-1-prevPos,newObj->Label.getValue());
                else
                    sub.replace(prevPos,pos-1-prevPos,newObj->getNameInDocument());
                res.first = obj;
                res.second = std::move(sub);
                return res;
            }
            break;
        }else if(sobj == newObj) {
            return tryReplaceLink(owner, obj, parent, newObj, oldObj, subname);
        }else if(prev == parent)
            break;
        prev = sobj;
        prevPos = pos;
    }
    return res;
}

std::pair<DocumentObject*,std::vector<std::string> >
PropertyLinkBase::tryReplaceLinkSubs(const PropertyContainer *owner,
        DocumentObject *obj, const DocumentObject *parent, DocumentObject *oldObj,
        DocumentObject *newObj, const std::vector<std::string> &subs)
{
    std::pair<DocumentObject*,std::vector<std::string> > res;
    res.first = 0;
    if (!obj)
        return res;

    auto r = tryReplaceLink(owner,obj,parent,oldObj,newObj);
    if(r.first) {
        res.first = r.first;
        res.second = subs;
        return res;
    }
    for(auto it=subs.begin();it!=subs.end();++it) {
        auto r = tryReplaceLink(owner,obj,parent,oldObj,newObj,it->c_str());
        if(r.first) {
            if(!res.first) {
                res.first = r.first;
                res.second.insert(res.second.end(),subs.begin(),it);
            }
            res.second.push_back(std::move(r.second));
        }else if(res.first)
            res.second.push_back(*it);
    }
    return res;
}

//**************************************************************************
//**************************************************************************
// PropertyLinkListBase
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE_ABSTRACT(App::PropertyLinkListBase , App::PropertyLinkBase)

//**************************************************************************
//**************************************************************************
// PropertyLink
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyLink, App::PropertyLinkBase)
TYPESYSTEM_SOURCE(App::PropertyLinkChild , App::PropertyLink)
TYPESYSTEM_SOURCE(App::PropertyLinkGlobal , App::PropertyLink)
TYPESYSTEM_SOURCE(App::PropertyLinkHidden , App::PropertyLink)

//**************************************************************************
// Construction/Destruction


PropertyLink::PropertyLink() = default;

PropertyLink::~PropertyLink()
{
    resetLink();
}

//**************************************************************************
// Base class implementer

void PropertyLink::resetLink() {
    //in case this property gets dynamically removed
#ifndef USE_OLD_DAG
    // maintain the back link in the DocumentObject class if it is from a document object
    if (_pcScope!=LinkScope::Hidden &&
        _pcLink &&
        getContainer() &&
        getContainer()->isDerivedFrom(App::DocumentObject::getClassTypeId()))
    {
        App::DocumentObject* parent = static_cast<DocumentObject*>(getContainer());
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy)) {
            if (_pcLink)
                _pcLink->_removeBackLink(parent);
        }
    }
#endif
    _pcLink = nullptr;
}

void PropertyLink::setValue(App::DocumentObject * lValue)
{
    auto parent = dynamic_cast<App::DocumentObject*>(getContainer());
    if(!testFlag(LinkAllowExternal) && parent && lValue && parent->getDocument()!=lValue->getDocument())
        FC_THROWM(Base::ValueError,
                "Cannot link to  external object " << lValue->getFullName()
                << " in " << getFullName());

    // the refusal PropertyXLink::setValue has always made, which the rest of
    // the link properties were missing; Restore() nullifies a stored self
    // link before it gets here, so an old document still loads
    if(lValue && lValue == parent)
        THROWM(Base::ValueError, "self linking")

    aboutToSetValue();
#ifndef USE_OLD_DAG
    // maintain the back link in the DocumentObject class if it is from a document object
    if (_pcScope!=LinkScope::Hidden && parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy)) {
            if (_pcLink)
                _pcLink->_removeBackLink(parent);
            if (lValue)
                lValue->_addBackLink(parent);
        }
    }
#endif
    _pcLink=lValue;
    hasSetValue();
}

App::DocumentObject * PropertyLink::getValue() const
{
    return _pcLink;
}

App::DocumentObject * PropertyLink::getValue(Base::Type t) const
{
    return (_pcLink && _pcLink->getTypeId().isDerivedFrom(t)) ? _pcLink : nullptr;
}

PyObject *PropertyLink::getPyObject()
{
    if (_pcLink)
        return _pcLink->getPyObject();
    else
        Py_Return;
}

void PropertyLink::setPyObject(PyObject *value)
{
    Base::PyTypeCheck(&value, &DocumentObjectPy::Type);
    if (value) {
        DocumentObjectPy *pcObject = static_cast<DocumentObjectPy*>(value);
        setValue(pcObject->getDocumentObjectPtr());
    }
    else {
        setValue(nullptr);
    }
}

static inline int linkRevision(DocumentObject *obj)
{
    return obj?obj->getRevision():0;
}

bool PropertyLink::isTouched() const {
    if(PropertyLinkBase::isTouched())
        return true;
    return _pcScope != LinkScope::Hidden
        && linkRevision(_pcLink) != _revision;
}

bool PropertyLink::readsWritten() const {
    if(hasTouchedBit() && !testFlag(LinkTargetTouched))
        return true;
    return _pcScope != LinkScope::Hidden
        && _pcLink && _pcLink->getWrittenAt() > _readAt;
}

void PropertyLink::purgeTouched() {
    PropertyLinkBase::purgeTouched();
    _revision = linkRevision(_pcLink);
    _readAt = DocumentObject::writeClock();
}

void PropertyLink::Save (Base::Writer &writer) const
{
    writer.Stream() << writer.ind() << "<Link value=\"" <<  (_pcLink?_pcLink->getExportName():"") <<"\"/>\n";
}

void PropertyLink::Restore(Base::XMLReader &reader)
{
    // read my element
    reader.readElement("Link");
    // get the value of my attribute
    std::string name = reader.getName(reader.getAttribute("value"));

    // Property not in a DocumentObject!
    assert(getContainer()->isDerivedFrom<App::DocumentObject>() );

    if (!name.empty()) {
        DocumentObject* parent = static_cast<DocumentObject*>(getContainer());

        App::Document* document = parent->getDocument();
        DocumentObject* object = document ? document->getObject(name.c_str()) : nullptr;
        if (!object) {
            if (reader.isVerbose()) {
                Base::Console().Warning("Lost link to '%s' while loading, maybe "
                                        "an object was not loaded correctly\n",name.c_str());
            }
        }
        else if (parent == object) {
            if (reader.isVerbose()) {
                Base::Console().Warning("Object '%s' links to itself, nullify it\n",name.c_str());
            }
            object = nullptr;
        }

        setValue(object);
    }
    else {
        setValue(nullptr);
    }
}

Property *PropertyLink::Copy() const
{
    PropertyLink *p= new PropertyLink();
    p->_pcLink = _pcLink;
    return p;
}

void PropertyLink::Paste(const Property &from)
{
    if (!from.isDerivedFrom(PropertyLink::getClassTypeId()))
        THROWM(Base::TypeError, "Incompatible property to paste to")

    setValue(static_cast<const PropertyLink&>(from)._pcLink);
}

void PropertyLink::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> *subs, bool newStyle) const
{
    (void)newStyle;
    (void)subs;
    if((all||_pcScope!=LinkScope::Hidden) && _pcLink && _pcLink->isAttachedToDocument())
        objs.push_back(_pcLink);
}

void PropertyLink::getLinksTo(std::vector<App::ObjectIdentifier> &identifiers,
                              App::DocumentObject *obj,
                              const char *subname,
                              bool all) const
{
    (void)subname;
    if((all||_pcScope!=LinkScope::Hidden) && obj && _pcLink == obj)
        identifiers.emplace_back(*this);
}

void PropertyLink::breakLink(App::DocumentObject *obj, bool clear) {
    if(_pcLink == obj || (clear && getContainer()==obj))
        setValue(nullptr);
}

bool PropertyLink::adjustLink(const std::set<App::DocumentObject*> &inList) {
    (void)inList;
    return false;
}

Property *PropertyLink::CopyOnLinkReplace(const App::DocumentObject *parent,
        App::DocumentObject *oldObj, App::DocumentObject *newObj) const
{
    auto res = tryReplaceLink(getContainer(),_pcLink,parent,oldObj,newObj);
    if(res.first) {
        auto p = new PropertyLink();
        p->_pcLink = res.first;
        return p;
    }
    return nullptr;
}

//**************************************************************************
// PropertyLinkList
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyLinkList, App::PropertyLinkListBase)
TYPESYSTEM_SOURCE(App::PropertyLinkListChild, App::PropertyLinkList)
TYPESYSTEM_SOURCE(App::PropertyLinkListGlobal, App::PropertyLinkList)
TYPESYSTEM_SOURCE(App::PropertyLinkListHidden, App::PropertyLinkList)

//**************************************************************************
// Construction/Destruction


PropertyLinkList::PropertyLinkList() = default;

PropertyLinkList::~PropertyLinkList()
{
    //in case this property gety dynamically removed
#ifndef USE_OLD_DAG
    //maintain the back link in the DocumentObject class
    if (_pcScope!=LinkScope::Hidden &&
        !this->getValues().empty() &&
        getContainer() &&
        getContainer()->isDerivedFrom(App::DocumentObject::getClassTypeId()))
    {
        App::DocumentObject* parent = static_cast<DocumentObject*>(getContainer());
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy)) {
            for(auto *obj : this->getValues()) {
                if (obj)
                    obj->_removeBackLink(parent);
            }
        }
    }
#endif

}

void PropertyLinkList::declareUnchangedPrefix(int prefix)
{
    // Changes can be batched (AtomicPropertyChange) so that one notification
    // covers several of them. What survived all of them is the shortest prefix,
    // and a single undeclared change poisons the whole batch.
    if (!_prefixPending) {
        _prefixPending = true;
        _pendingPrefix = prefix;
    }
    else if (_pendingPrefix >= 0)
        _pendingPrefix = (prefix < 0) ? -1 : std::min(_pendingPrefix, prefix);
}

void PropertyLinkList::hasSetValue()
{
    // The prefix belongs to the notification about to be sent; anything that
    // changed the list without declaring one leaves it at "unknown".
    _changePrefix = _prefixPending ? _pendingPrefix : -1;
    _prefixPending = false;
    _pendingPrefix = -1;
    inherited::hasSetValue();
}

void PropertyLinkList::setSize(int newSize)
{
    declareUnchangedPrefix(-1);
    for(int i=newSize;i<(int)this->getValues().size();++i) {
        auto obj = this->getValues()[i];
        if (!obj || !obj->isAttachedToDocument())
            continue;
        _nameMap.erase(obj->getNameInDocument());
#ifndef USE_OLD_DAG
        if (_pcScope!=LinkScope::Hidden)
            obj->_removeBackLink(static_cast<DocumentObject*>(getContainer()));
#endif
    }
    atomic_change guard(*this);
    mutableValues(guard).resize(newSize);
}

void PropertyLinkList::setSize(int newSize, const_reference def) {
    auto oldSize = getSize();
    atomic_change guard(*this);
    setSize(newSize);
    auto &values = mutableValues(guard);
    for(auto i=oldSize;i<newSize;++i)
        values[i] = def;
}

void PropertyLinkList::set1Value(int idx, DocumentObject* const &value) {
    declareUnchangedPrefix(-1);
    DocumentObject *obj = nullptr;
    if(idx>=0 && idx<(int)this->getValues().size()) {
        obj = this->getValues()[idx];
        if(obj == value)
            return;
    }

    if(!value || !value->isAttachedToDocument())
        THROWM(Base::ValueError, "invalid document object")

    _nameMap.clear();

#ifndef USE_OLD_DAG
    if (getContainer() && getContainer()->isDerivedFrom(App::DocumentObject::getClassTypeId())) {
        App::DocumentObject* parent = static_cast<DocumentObject*>(getContainer());
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            if(obj)
                obj->_removeBackLink(static_cast<DocumentObject*>(getContainer()));
            if(value)
                value->_addBackLink(static_cast<DocumentObject*>(getContainer()));
        }
    }
#endif

    inherited::set1Value(idx,value);
}

// Whether the list is what a group, or a link group, holds
static bool holdsMembers(const DocumentObject *owner, const PropertyLinkList &prop)
{
    if (!owner)
        return false;
    if (auto group = owner->getExtensionByType<GroupExtension>(true); group && &group->Group == &prop)
        return true;
    auto link = owner->getExtensionByType<LinkBaseExtension>(true);
    return link && link->getElementListProperty() == &prop && !link->getLinkedObjectProperty();
}

void PropertyLinkList::setValues(std::vector<DocumentObject*> &&lValue) {
    if(lValue.size()==1 && !lValue[0]) {
        // one null element means clear, as backward compatibility for old code
        setValues(std::vector<DocumentObject*>());
        return;
    }

    auto parent = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    for(auto obj : lValue) {
        if(!obj || !obj->isAttachedToDocument())
            FC_THROWM(Base::ValueError,
                    "Invalid linked document object in " << getFullName());
        if(!testFlag(LinkAllowExternal) && parent && parent->getDocument()!=obj->getDocument())
            FC_THROWM(Base::ValueError,
                    "Cannot link to  external object " << obj->getFullName()
                    << " in " << getFullName());
        if(obj == parent)
            FC_THROWM(Base::ValueError, "self linking in " << getFullName());
    }
    // Filling a group (or any other link list) appends one object at a time,
    // which arrives here as a new list holding the old one as its prefix. Both
    // the name map and the back links can be carried over in that case; redoing
    // them for the whole list would cost O(size) on every single append.
    const bool append = lValue.size() >= this->getValues().size()
        && std::equal(this->getValues().begin(), this->getValues().end(), lValue.begin());

    if (holdsMembers(parent, *this)) {
        // Those it has are not asked for: a group that has one that makes a
        // cycle, by a file from before it was refused, has to let go of others
        const auto &has = this->getValues();
        std::vector<DocumentObject*> added;
        if (append)
            added.assign(lValue.begin() + has.size(), lValue.end());
        else {
            std::set<DocumentObject*> hasSet(has.begin(), has.end());
            std::copy_if(lValue.begin(), lValue.end(), std::back_inserter(added),
                         [&hasSet](DocumentObject *obj) { return !hasSet.count(obj); });
        }
        if (!added.empty())
            LinkBaseExtension::refuseCycle(parent, added, true);
    }

    // Consumers that keep per-element state can skip the prefix too
    declareUnchangedPrefix(append ? (int)this->getValues().size() : -1);

    // Only a map that is complete for the current list can be extended - an
    // incomplete one is indistinguishable from a stale one to find().
    if (append && !_nameMap.empty() && _nameMap.size() == this->getValues().size()) {
        for (int i=(int)this->getValues().size(); i<(int)lValue.size(); ++i) {
            auto obj = lValue[i];
            if (obj && obj->isAttachedToDocument())
                _nameMap[obj->getNameInDocument()] = i;
        }
    }
    else
        _nameMap.clear();

#ifndef USE_OLD_DAG
    //maintain the back link in the DocumentObject class
    if (parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            // Removing and re-adding the back link of an unchanged element
            // leaves the child's in-list unchanged, so skip the common prefix.
            std::size_t begin = 0;
            if (append)
                begin = this->getValues().size();
            else {
                for(auto *obj : this->getValues()) {
                    if (obj)
                        obj->_removeBackLink(parent);
                }
            }
            for(std::size_t i=begin; i<lValue.size(); ++i) {
                if (lValue[i])
                    lValue[i]->_addBackLink(parent);
            }
        }
    }
#endif
    inherited::setValues(std::move(lValue));
}

PyObject *PropertyLinkList::getPyObject()
{
    int count = getSize();
#if 0//FIXME: Should switch to tuple
    Py::Tuple sequence(count);
#else
    Py::List sequence(count);
#endif
    for (int i = 0; i<count; i++) {
        auto obj = this->getValues()[i];
        if(obj && obj->isAttachedToDocument())
            sequence.setItem(i, Py::asObject(this->getValues()[i]->getPyObject()));
        else
            sequence.setItem(i, Py::None());
    }

    return Py::new_reference_to(sequence);
}

DocumentObject *PropertyLinkList::getPyValue(PyObject *item) const
{
    Base::PyTypeCheck(&item, &DocumentObjectPy::Type);

    return item ? static_cast<DocumentObjectPy*>(item)->getDocumentObjectPtr() : nullptr;
}

bool PropertyLinkList::isTouched() const {
    if(PropertyLinkBase::isTouched())
        return true;
    if(_pcScope == LinkScope::Hidden)
        return false;
    if(this->getValues().size() != _revisions.size())
        return true;
    int i=0;
    for(auto l : this->getValues()) {
        if(linkRevision(l) != _revisions[i++])
            return true;
    }
    return false;
}

bool PropertyLinkList::readsWritten() const {
    if(hasTouchedBit() && !testFlag(LinkTargetTouched))
        return true;
    if(_pcScope == LinkScope::Hidden)
        return false;
    if(this->getValues().size() != _revisions.size())
        return true;
    for(auto l : this->getValues()) {
        if(l && l->getWrittenAt() > _readAt)
            return true;
    }
    return false;
}

void PropertyLinkList::purgeTouched() {
    PropertyLinkBase::purgeTouched();
    if(_pcScope == LinkScope::Hidden)
        return;
    _readAt = DocumentObject::writeClock();
    _revisions.resize(this->getValues().size());
    int i=0;
    for(auto l : this->getValues())
        _revisions[i++] = linkRevision(l);
}

void PropertyLinkList::Save(Base::Writer &writer) const
{
    writer.Stream() << writer.ind() << "<LinkList count=\"" << getSize() << "\">\n";
    writer.incInd();
    for (int i = 0; i<getSize(); i++) {
        DocumentObject* obj = this->getValues()[i];
        if (obj)
            writer.Stream() << writer.ind() << "<Link value=\"" << obj->getExportName() << "\"/>" << endl;
        else
            writer.Stream() << writer.ind() << "<Link value=\"\"/>\n";
    }

    writer.decInd();
    writer.Stream() << writer.ind() << "</LinkList>\n";
}

bool PropertyLinkList::splitSaved(const std::string &fragment, SavedElements &elements) const
{
    // Save(): `<LinkList count="n">`, a `<Link value="name"/>` each. An
    // object linked twice, or a place with nothing in it, is a list that is
    // not a set of objects: one value.
    if (fragment.find("<LinkList ") == std::string::npos
            || !savedTags(fragment, "Link", "value", elements))
        return false;
    std::set<std::string> seen;
    for (const auto &e : elements) {
        if (e.first.empty() || !seen.insert(e.first).second)
            return false;
    }
    return true;
}

bool PropertyLinkList::joinSaved(const SavedElements &elements, std::string &fragment) const
{
    std::ostringstream out;
    out << "<LinkList count=\"" << elements.size() << "\">\n";
    for (const auto &e : elements)
        out << e.second << '\n';
    out << "</LinkList>\n";
    fragment = out.str();
    return true;
}

void PropertyLinkList::Restore(Base::XMLReader &reader)
{
    declareUnchangedPrefix(-1);
    // read my element
    reader.readElement("LinkList");
    // get the value of my attribute
    int count = reader.getAttributeAsInteger("count");
    App::PropertyContainer* container = getContainer();
    if (!container)
        THROWM(Base::RuntimeError, "Property is not part of a container")
    if (!container->isDerivedFrom<App::DocumentObject>()) {
        std::stringstream str;
        str << "Container is not a document object ("
            << container->getTypeId().getName() << ")";
        THROWM(Base::TypeError, str.str())
    }

    std::vector<DocumentObject*> values;
    values.reserve(Base::roomFor(count));
    for (int i = 0; i < count; i++) {
        reader.readElement("Link");
        std::string name = reader.getName(reader.getAttribute("value"));
        // In order to do copy/paste it must be allowed to have defined some
        // referenced objects in XML which do not exist anymore in the new
        // document. Thus, we should silently ignore this.
        // Property not in an object!
        DocumentObject* father = static_cast<DocumentObject*>(getContainer());
        App::Document* document = father->getDocument();
        DocumentObject* child = document ? document->getObject(name.c_str()) : nullptr;
        if (child == father) {
            // a stored self reference predates the check in setValues() below;
            // drop it rather than fail the load, as PropertyLink::Restore does
            if (reader.isVerbose())
                FC_WARN("Object " << name << " links to itself, dropping it");
        }
        else if (child)
            values.push_back(child);
        else if (reader.isVerbose())
            FC_WARN("Lost link to " << (document?document->getName():"") << " " << name
                    << " while loading, maybe an object was not loaded correctly");
    }

    reader.readEndElement("LinkList");

    // assignment
    LinkBaseExtension::AsItWas asItWas;
    setValues(values);
}

Property *PropertyLinkList::CopyOnLinkReplace(const App::DocumentObject *parent,
        App::DocumentObject *oldObj, App::DocumentObject *newObj) const
{
    std::vector<DocumentObject*> links;
    bool copied = false;
    bool found = false;
    for(auto it=this->getValues().begin();it!=this->getValues().end();++it) {
        auto res = tryReplaceLink(getContainer(),*it,parent,oldObj,newObj);
        if(res.first) {
            found = true;
            if(!copied) {
                copied = true;
                links.insert(links.end(),this->getValues().begin(),it);
            }
            links.push_back(res.first);
        } else if(*it == newObj) {
            // in case newObj already exists here, we shall remove all existing
            // entry, and insert it to take over oldObj's position.
            if(!copied) {
                copied = true;
                links.insert(links.end(),this->getValues().begin(),it);
            }
        }else if(copied)
            links.push_back(*it);
    }
    if(!found)
        return nullptr;
    auto p= new PropertyLinkList();
    atomic_change guard(*p);
    p->mutableValues(guard) = std::move(links);
    return p;
}

Property *PropertyLinkList::Copy() const
{
    PropertyLinkList *p = new PropertyLinkList();
    atomic_change guard(*p);
    p->mutableValues(guard) = this->getValues();
    return p;
}

void PropertyLinkList::Paste(const Property &from)
{
    if(!from.isDerivedFrom(PropertyLinkList::getClassTypeId()))
        THROWM(Base::TypeError, "Incompatible property to paste to")

    LinkBaseExtension::AsItWas asItWas;
    std::vector<DocumentObject*> links = static_cast<const PropertyLinkList&>(from).getValues();
    links.erase(std::remove_if(links.begin(), links.end(), isGonePreview), links.end());
    setValues(std::move(links));
}

unsigned int PropertyLinkList::getMemSize() const
{
    return static_cast<unsigned int>(this->getValues().size() * sizeof(App::DocumentObject *));
}

DocumentObject *PropertyLinkList::find(const char *name, int *pindex) const {
    if (!name)
        return nullptr;
    if(this->getValues().size() <= 10) {
        for(int i=0;i<(int)this->getValues().size();++i) {
            auto obj = this->getValues()[i];
            if(obj && obj->isAttachedToDocument()
                   && boost::equals(name, obj->getNameInDocument())) {
                if(pindex)
                    *pindex = i;
                return obj;
            }
        }
        return nullptr;
    }

    if(_nameMap.empty() || _nameMap.size()>this->getValues().size()) {
        _nameMap.clear();
        for(int i=0;i<(int)this->getValues().size();++i) {
            auto obj = this->getValues()[i];
            if(obj && obj->isAttachedToDocument())
                _nameMap[obj->getNameInDocument()] = i;
        }
    }
    auto it = _nameMap.find(name);
    if(it == _nameMap.end())
        return nullptr;
    if(pindex) *pindex = it->second;
    return this->getValues()[it->second];
}

DocumentObject *PropertyLinkList::find(const std::string &name, int *pindex) const {
    if (_nameMap.size() == this->getValues().size()) {
        auto it = _nameMap.find(name);
        if(it == _nameMap.end())
            return nullptr;
        if(pindex) *pindex = it->second;
        return this->getValues()[it->second];
    }
    return find(name.c_str(), pindex);
}

void PropertyLinkList::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> *subs, bool newStyle) const
{
    (void)subs;
    (void)newStyle;
    if(all||_pcScope!=LinkScope::Hidden) {
        objs.reserve(objs.size()+this->getValues().size());
        for(auto obj : this->getValues()) {
            if(obj && obj->isAttachedToDocument())
                objs.push_back(obj);
        }
    }
}

void PropertyLinkList::getLinksTo(std::vector<App::ObjectIdentifier> &identifiers,
                                  App::DocumentObject *obj,
                                  const char *subname,
                                  bool all) const
{
    (void)subname;
    if (!obj || (!all && _pcScope == LinkScope::Hidden))
        return;
    int i = -1;
    for(auto o : this->getValues()) {
        ++i;
        if (o == obj) {
            identifiers.emplace_back(*this, i);
            break;
        }
    }
}

void PropertyLinkList::breakLink(App::DocumentObject *obj, bool clear) {
    if(clear && getContainer()==obj) {
        setValues({});
        return;
    }
    std::vector<App::DocumentObject*> values;
    values.reserve(this->getValues().size());
    for(auto o : this->getValues()) {
        if(o != obj)
            values.push_back(o);
    }
    if(values.size()!=this->getValues().size())
        setValues(values);
}

bool PropertyLinkList::adjustLink(const std::set<App::DocumentObject*> &inList) {
    (void)inList;
    return false;
}


//**************************************************************************
// PropertyLinkSub
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyLinkSub, App::PropertyLinkBase)
TYPESYSTEM_SOURCE(App::PropertyLinkSubChild, App::PropertyLinkSub)
TYPESYSTEM_SOURCE(App::PropertyLinkSubGlobal, App::PropertyLinkSub)
TYPESYSTEM_SOURCE(App::PropertyLinkSubHidden, App::PropertyLinkSub)

//**************************************************************************
// Construction/Destruction


PropertyLinkSub::PropertyLinkSub() = default;

PropertyLinkSub::~PropertyLinkSub()
{
    //in case this property is dynamically removed
#ifndef USE_OLD_DAG
    if (_pcLinkSub && getContainer() && getContainer()->isDerivedFrom(App::DocumentObject::getClassTypeId())) {
        App::DocumentObject* parent = static_cast<DocumentObject*>(getContainer());
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            if (_pcLinkSub)
                _pcLinkSub->_removeBackLink(parent);
        }
    }
#endif
}

void PropertyLinkSub::setSyncSubObject(bool enable)
{
    _Flags.set((std::size_t)LinkSyncSubObject, enable);
}

void PropertyLinkSub::setValue(App::DocumentObject * lValue,
        const std::vector<std::string> &SubList, std::vector<ShadowSub> &&shadows)
{
    setValue(lValue,std::vector<std::string>(SubList),std::move(shadows));
}

void PropertyLinkSub::setValue(App::DocumentObject * lValue,
        std::vector<std::string> &&subs, std::vector<ShadowSub> &&shadows)
{
    auto parent = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    if(lValue) {
        if(!lValue->isAttachedToDocument())
            FC_THROWM(Base::ValueError,
                    "Invalid linked document object in " << getFullName());
        if(!testFlag(LinkAllowExternal) && parent && parent->getDocument()!=lValue->getDocument())
            FC_THROWM(Base::ValueError,
                    "Cannot link to  external object " << lValue->getFullName()
                    << " in " << getFullName());
    }
    aboutToSetValue();
#ifndef USE_OLD_DAG
    if(parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            if (_pcLinkSub)
                _pcLinkSub->_removeBackLink(parent);
            if (lValue)
                lValue->_addBackLink(parent);
        }
    }
#endif
    _pcLinkSub=lValue;
    _cSubList=std::move(subs);
    if(shadows.size()==_cSubList.size()) {
        _ShadowSubList = std::move(shadows);
        onContainerRestored(); // re-register element references
    } else
        updateElementReference(nullptr);
    checkLabelReferences(_cSubList);
    hasSetValue();
}

App::DocumentObject * PropertyLinkSub::getValue() const
{
    return _pcLinkSub;
}

const std::vector<std::string>& PropertyLinkSub::getSubValues() const
{
    return _cSubList;
}

static inline const std::string &getSubNameWithStyle(const std::string &subName,
        const PropertyLinkBase::ShadowSub &shadow, bool newStyle, std::string &tmp)
{
    if(!newStyle) {
        if(!shadow.second.empty())
            return shadow.second;
    } else if (!shadow.first.empty()) {
        if (Data::hasMissingElement(shadow.second.c_str())) {
            auto pos = shadow.first.rfind('.');
            if (pos != std::string::npos) {
                tmp = shadow.first.substr(0, pos+1);
                tmp += shadow.second;
                return tmp;
            }
        }
        return shadow.first;
    }
    return subName;
}

std::vector<std::string> PropertyLinkSub::getSubValues(bool newStyle) const {
    assert(_cSubList.size() == _ShadowSubList.size());
    std::vector<std::string> ret;
    ret.reserve(_cSubList.size());
    std::string tmp;
    for(size_t i=0;i<_ShadowSubList.size();++i)
        ret.push_back(getSubNameWithStyle(_cSubList[i],_ShadowSubList[i],newStyle,tmp));
    return ret;
}

std::vector<std::string> PropertyLinkSub::getSubValuesStartsWith(const char* starter, bool newStyle) const
{
    assert(_cSubList.size() == _ShadowSubList.size());
    std::vector<std::string> ret;
    std::string tmp;
    for(size_t i=0;i<_ShadowSubList.size();++i) {
        const auto &sub = getSubNameWithStyle(_cSubList[i],_ShadowSubList[i],newStyle,tmp);
        auto element = Data::findElementName(sub.c_str());
        if(element && boost::starts_with(element,starter))
            ret.emplace_back(element);
    }
    return ret;
}

App::DocumentObject * PropertyLinkSub::getValue(Base::Type t) const
{
    return (_pcLinkSub && _pcLinkSub->getTypeId().isDerivedFrom(t)) ? _pcLinkSub : nullptr;
}

PyObject *PropertyLinkSub::getPyObject()
{
    Py::Tuple tup(2);
    Py::List list(static_cast<int>(_cSubList.size()));
    if (_pcLinkSub) {
        tup[0] = Py::asObject(_pcLinkSub->getPyObject());
        int i = 0;
        for (auto &sub : getSubValues(testFlag(LinkNewElement)))
            list[i++] = Py::String(sub);
        tup[1] = list;
        return Py::new_reference_to(tup);
    }
    else {
        return Py::new_reference_to(Py::None());
    }
}

void PropertyLinkSub::setPyObject(PyObject *value)
{
    if (PyObject_TypeCheck(value, &(DocumentObjectPy::Type))) {
        DocumentObjectPy  *pcObject = static_cast<DocumentObjectPy*>(value);
        setValue(pcObject->getDocumentObjectPtr());
    }
    else if (PyTuple_Check(value) || PyList_Check(value)) {
        Py::Sequence seq(value);
        if(seq.size() == 0)
            setValue(nullptr);
        else if(seq.size()!=2)
            THROWM(Base::TypeError, "Expect input sequence of size 2")
        else if (PyObject_TypeCheck(seq[0].ptr(), &(DocumentObjectPy::Type))) {
            DocumentObjectPy  *pcObj = static_cast<DocumentObjectPy*>(seq[0].ptr());
            static const char *errMsg = "type of second element in tuple must be str or sequence of str";
            PropertyString propString;
            if (seq[1].isString()) {
                std::vector<std::string> vals;
                propString.setPyObject(seq[1].ptr());
                vals.emplace_back(propString.getValue());
                setValue(pcObj->getDocumentObjectPtr(),std::move(vals));
            }
            else if (seq[1].isSequence()) {
                Py::Sequence list(seq[1]);
                std::vector<std::string> vals(list.size());
                unsigned int i=0;
                for (Py::Sequence::iterator it = list.begin();it!=list.end();++it,++i) {
                    if(!(*it).isString())
                        THROWM(Base::TypeError, errMsg)
                    propString.setPyObject((*it).ptr());
                    vals[i] = propString.getValue();
                }
                setValue(pcObj->getDocumentObjectPtr(),std::move(vals));
            }
            else {
                THROWM(Base::TypeError, errMsg)
            }
        }
        else {
            std::string error = std::string("type of first element in tuple must be 'DocumentObject', not ");
            error += seq[0].ptr()->ob_type->tp_name;
            THROWM(Base::TypeError, error)
        }
    }
    else if(Py_None == value) {
        setValue(nullptr);
    }
    else {
        std::string error = std::string("type must be 'DocumentObject', 'NoneType' or ('DocumentObject',['String',]) not ");
        error += value->ob_type->tp_name;
        THROWM(Base::TypeError, error)
    }
}

static bool updateLinkReference(App::PropertyLinkBase *prop,
        App::DocumentObject *feature, bool reverse, bool notify,
        App::DocumentObject *link, std::vector<std::string> &subs, std::vector<int> &mapped,
        std::vector<PropertyLinkBase::ShadowSub> &shadows)
{
    bool touched = false;
    int i = 0;
    if(!feature) {
        std::vector<PropertyLinkBase::ShadowSub> tmpShadows;
        for (const auto &sub : subs) {
            if (GeoFeature::hasMissingElement(sub.c_str())) {
                for (const auto &shadow : shadows) {
                    if (shadow.second == sub) {
                        tmpShadows.resize(subs.size());
                        tmpShadows[i] = shadow;
                    }
                }
            }
            ++i;
        }
#ifdef FC_DEBUG
        assert(!notify);
#endif
        std::swap(shadows, tmpShadows);
        prop->unregisterElementReference();
    }
    shadows.resize(subs.size());
    if(!link || !link->isAttachedToDocument())
        return false;
    auto owner = dynamic_cast<DocumentObject*>(prop->getContainer());
    if(owner && owner->isRestoring())
        return false;
    i = 0;
    for(auto &sub : subs) {
        if(prop->_updateElementReference(
                    feature,link,sub,shadows[i++],reverse,notify&&!touched))
            touched = true;
    }
    if(!touched)
        return false;
    for(int idx : mapped) {
        if(idx<(int)subs.size() && !shadows[idx].first.empty())
            subs[idx] = shadows[idx].first;
    }
    mapped.clear();
    if(owner && feature)
        owner->onUpdateElementReference(prop);
    return true;
}

void PropertyLinkSub::afterRestore() {
    _ShadowSubList.resize(_cSubList.size());
    if(!testFlag(LinkRestoreLabel) ||!_pcLinkSub || !_pcLinkSub->isAttachedToDocument())
        return;
    setFlag(LinkRestoreLabel,false);
    for(std::size_t i=0;i<_cSubList.size();++i)
        restoreLabelReference(_pcLinkSub,_cSubList[i],&_ShadowSubList[i]);
}

void PropertyLinkSub::onContainerRestored() {
    unregisterElementReference();
    if(!_pcLinkSub || !_pcLinkSub->isAttachedToDocument())
        return;
    for(std::size_t i=0;i<_cSubList.size();++i)
        _registerElementReference(_pcLinkSub,_cSubList[i],_ShadowSubList[i]);
}

void PropertyLinkSub::updateElementReference(DocumentObject *feature, bool reverse, bool notify) {
    if(!updateLinkReference(this,feature,reverse,notify,_pcLinkSub,_cSubList,_mapped,_ShadowSubList))
        return;
    if(notify)
        hasSetValue();
}

bool PropertyLinkSub::referenceChanged() const {
    return !_mapped.empty();
}

/// A sub-object path read from a value of another copy of the file names
/// its element in that copy's string table (docs/TransactionLogJournal.md sec
/// 30.16): taken into this file's, where a restore is reading one.
static std::string importSubStrings(std::string sub)
{
    auto strings = RestoreStrings::current();
    return strings ? strings->sub(sub) : sub;
}

std::string PropertyLinkBase::importSubName(Base::XMLReader &reader, const char *sub, bool &restoreLabel) {
    if(!reader.doNameMapping())
        return importSubStrings(sub);
    std::ostringstream str;
    for(const char *dot=strchr(sub,'.');dot;sub=dot+1,dot=strchr(sub,'.')) {
        size_t count = dot-sub;
        const char *tail = ".";
        if(count && dot[-1] == '@') {
            // tail=='@' means we are exporting a label reference. So retain
            // this marker so that the label can be restored in afterRestore().
            tail = "@.";
            --count;
            restoreLabel = true;
        }
        str << reader.getName(std::string(sub,count).c_str()) << tail;
    }
    str << sub;
    return importSubStrings(str.str());
}

const char *PropertyLinkBase::exportSubName(std::string &output,
        const App::DocumentObject *obj, const char *sub, bool first_obj)
{
    std::ostringstream str;
    const char *res = sub;

    if(!sub || !sub[0])
        return res;

    bool touched = false;
    if(first_obj) {
        auto dot = strchr(sub,'.');
        if(!dot)
            return res;
        const char *hash;
        for(hash=sub;hash<dot && *hash!='#';++hash) {}
        App::Document *doc = nullptr;
        if(*hash == '#')
            doc = GetApplication().getDocument(std::string(sub,hash-sub).c_str());
        else {
            hash = nullptr;
            if(obj && obj->isAttachedToDocument())
                doc = obj->getDocument();
        }
        if(!doc) {
            FC_ERR("Failed to get document for the first object in " << sub);
            return res;
        }
        obj = doc->getObject(std::string(sub,dot-sub).c_str());
        if(!obj || !obj->isAttachedToDocument())
            return res;
        if(hash) {
            if(!obj->isExporting())
                str << doc->getName() << '#';
            sub = hash+1;
        }
    }else if(!obj || !obj->isAttachedToDocument())
        return res;

    for(const char *dot=strchr(sub,'.');dot;sub=dot+1,dot=strchr(sub,'.')) {
        // name with trailing '.'
        auto name = std::string(sub,dot-sub+1);
        bool byProperty = false;
        if(first_obj)
            first_obj = false;
        else {
            App::DocumentObject *propObj = nullptr;
            byProperty = obj->resolvePropertyStep(name.c_str(), propObj);
            obj = obj->getSubObject(name.c_str());
        }
        if(!obj || !obj->isAttachedToDocument()) {
            FC_WARN("missing sub object '" << name << "' in '" << sub <<"'");
            break;
        }
        // A step through a property names no object, and stays as it is
        if(obj->isExporting() && !byProperty) {
            if(name[0] == '$') {
                if(name.compare(1,name.size()-2,obj->Label.getValue())!=0) {
                    str << obj->getExportName(true) << "@.";
                    touched = true;
                    continue;
                }
            } else if(name.compare(0,name.size()-1,obj->getNameInDocument())==0) {
                str << obj->getExportName(true) << '.';
                touched = true;
                continue;
            }
        }
        str << name;
    }
    if(!touched)
        return res;
    str << sub;
    output = str.str();
    return output.c_str();
}

App::DocumentObject *PropertyLinkBase::tryImport(const App::Document *doc,
            const App::DocumentObject *obj, const std::map<std::string,std::string> &nameMap)
{
    if(doc && obj && obj->isAttachedToDocument())  {
        auto it = nameMap.find(obj->getExportName(true));
        if(it!=nameMap.end()) {
            obj = doc->getObject(it->second.c_str());
            if(!obj)
                FC_THROWM(Base::RuntimeError,"Cannot find import object " << it->second);
        }
    }
    return const_cast<DocumentObject*>(obj);
}

std::string PropertyLinkBase::tryImportSubName(const App::DocumentObject *obj, const char *_subname,
        const App::Document *doc, const std::map<std::string,std::string> &nameMap)
{
    if(!doc || !obj || !obj->isAttachedToDocument())
        return {};

    std::ostringstream ss;
    std::string subname(_subname);
    char *sub = &subname[0];
    char *next = sub;
    for(char *dot=strchr(next,'.');dot;next=dot+1,dot=strchr(next,'.')) {
        StringGuard guard(dot);
        auto sobj = obj->getSubObject(subname.c_str());
        if(!sobj) {
            FC_ERR("Failed to restore label reference " << obj->getFullName() << '.' << subname);
            return {};
        }
        dot[0] = 0;
        if(next[0] == '$') {
            if(strcmp(next+1,sobj->Label.getValue())!=0)
                continue;
        } else if(strcmp(next,sobj->getNameInDocument())!=0) {
            continue;
        }
        auto it = nameMap.find(sobj->getExportName(true));
        if(it == nameMap.end())
            continue;
        auto imported = doc->getObject(it->second.c_str());
        if(!imported)
            FC_THROWM(RuntimeError, "Failed to find imported object " << it->second);
        ss.write(sub,next-sub);
        if(next[0] == '$')
            ss << '$' << imported->Label.getStrValue() << '.';
        else
            ss << it->second << '.';
        sub = dot+1;
    }
    if(sub!=subname.c_str())
        return ss.str();
    return {};
}

struct CharSaver {
    CharSaver(char &c)
        :c(c), v(c)
    {
        if(c)
            c = 0;
    }
    ~CharSaver()
    {
        if (v)
            c = v;
    }
    char &c;
    char v;
};

static bool _checkRevisions(App::DocumentObject *obj,
                            std::string &sub,
                            std::vector<int>::const_iterator &it,
                            const std::vector<int>::const_iterator &itEnd)
{
    for(auto pos=sub.find('.'); pos!=std::string::npos; pos=sub.find('.',pos+1)) {
        if (it == itEnd)
            return true;
        CharSaver guard(sub[pos+1]);
        auto sobj = obj->getSubObject(sub.c_str());
        if(!sobj || !sobj->isAttachedToDocument())
            return true;
        if (sobj->getRevision() != *it++)
            return true;
    }
    return false;
}

static inline bool _checkRevisions(App::DocumentObject *obj,
                                   std::string &subbuf,
                                   const std::string &sub,
                                   std::vector<int>::const_iterator &it,
                                   const std::vector<int>::const_iterator &itEnd)
{
    auto element = Data::findElementName(sub.c_str());
    if (!element || element == sub.c_str())
        return false;
    subbuf.assign(sub.c_str(), element);
    return _checkRevisions(obj, subbuf, it, itEnd);
}

static inline bool _checkRevisions(App::DocumentObject *obj,
                                   std::string &subbuf,
                                   const std::vector<std::string> &subs,
                                   std::vector<int>::const_iterator &it,
                                   const std::vector<int>::const_iterator &itEnd)
{
    if (!obj)
        return false;
    for (auto &sub : subs) {
        if (_checkRevisions(obj, subbuf, sub, it, itEnd))
            return true;
    }
    return false;
}

static inline bool _checkRevisions(App::DocumentObject *obj,
                                   const std::vector<std::string> &subs,
                                   const std::vector<int> &revisions)
{
    std::string buf;
    auto it = revisions.begin();
    return _checkRevisions(obj, buf, subs, it, revisions.end());
}

static void _updateRevisions(App::DocumentObject *obj,
                             std::string &sub,
                             std::vector<int> &revisions)
{
    auto element = Data::findElementName(sub.c_str());
    if (element == sub.c_str())
        return;
    CharSaver guard(const_cast<char&>(*element)); // strip out non-sub-object element reference
    for(auto pos=sub.find('.'); pos!=std::string::npos; pos=sub.find('.',pos+1)) {
        CharSaver guard(sub[pos+1]); // strip at the end of the current sub object
        auto sobj = obj->getSubObject(sub.c_str());
        if(!sobj || !sobj->isAttachedToDocument())
            break;
        revisions.push_back(sobj->getRevision());
    }
}

static inline void _updateRevisions(App::DocumentObject *obj,
                                    std::vector<std::string> &subs,
                                    std::vector<int> &revisions)
{
    if (!obj)
        return;
    for (auto &sub : subs)
        _updateRevisions(obj, sub, revisions);
}

bool PropertyLinkSub::isTouched() const {
    if(PropertyLinkBase::isTouched())
        return true;
    if(_pcScope == LinkScope::Hidden)
        return false;
    return _revision != linkRevision(_pcLinkSub)
        || _checkRevisions(_pcLinkSub, _cSubList, _revisions);
}

void PropertyLinkSub::purgeTouched() {
    PropertyLinkBase::purgeTouched();
    _revision = linkRevision(_pcLinkSub);
    _revisions.clear();
    _updateRevisions(_pcLinkSub, _cSubList, _revisions);
}

#define ATTR_SHADOWED "shadowed"
#define ATTR_SHADOW "shadow"
#define ATTR_MAPPED "mapped"
#define ATTR_SIDS "sids"
#define ATTR_ELSEWHERE "elsewhere"
#define ATTR_STORED "stored"

/// Whether every id of 'sids' is one of 'hasher's
static bool allOf(const Data::ElementIDRefs &sids, const StringHasherRef &hasher)
{
    for (const auto &sid : sids) {
        if (!sid.isFromSameHasher(hasher))
            return false;
    }
    return true;
}

/** The string ids a shadow holds, written beside it as the element map
 * writes its own (hex, space separated), and noted for a transaction-log
 * capture of the value (sec 27.50 item 4): docs/TransactionLogJournal.md sec
 * 27.75. Ids read and not yet held go out as they came in.
 *
 * Only the owner's table's: a reference across tables (sec 27.76 item 5)
 * writes the name it stored in that table, 'stored=', and the ids of that;
 * the target's numbers mean nothing once the target is saved on its own.
 */
static void saveShadowIDs(Base::Writer &writer, const PropertyLinkBase::ShadowSub &shadow,
                          const PropertyContainer *container)
{
    StringHasherRef hasher = ownerHasher(container);
    // Where the element the reference was on lies, while its name is
    // another element's (doubtElementReference())
    if (!shadow.elsewhere.empty())
        writer.Stream() << "\" " ATTR_ELSEWHERE "=\""
                        << Base::Persistence::encodeAttribute(shadow.elsewhere);
    const Data::ElementIDRefs *held = &shadow.sids;
    if (!shadow.stored.empty() && (!hasher || allOf(shadow.storedIds, hasher))) {
        writer.Stream() << "\" " ATTR_STORED "=\""
                        << Base::Persistence::encodeAttribute(shadow.stored);
        held = &shadow.storedIds;
    }
    std::ostringstream ids;
    ids << std::hex;
    const char *sep = "";
    for (const auto &sid : *held) {
        if (hasher && !sid.isFromSameHasher(hasher))
            continue;
        StringIDCollector::take(sid);
        ids << sep << sid.value();
        sep = " ";
    }
    for (long id : shadow.savedIds) {
        ids << sep << id;
        sep = " ";
    }
    if (!*sep)
        return;
    writer.Stream() << "\" " ATTR_SIDS "=\"" << ids.str();
}

static void restoreShadowIDs(Base::XMLReader &reader, PropertyLinkBase::ShadowSub &shadow)
{
    shadow.sids.clear();
    shadow.savedIds.clear();
    shadow.stored.clear();
    shadow.storedIds.clear();
    shadow.pending = false;
    shadow.elsewhere.clear();
    // Not from another copy of the file: its names are of another table
    if (!RestoreStrings::current() && reader.hasAttribute(ATTR_ELSEWHERE))
        shadow.elsewhere = reader.getAttribute(ATTR_ELSEWHERE);
    if (auto strings = RestoreStrings::current()) {
        // A value of another copy of the file (sec 30.16): the name was
        // taken into this table as it was read (importSubName), and the
        // numbers written beside it are the other table's. What is held is
        // what the name now names.
        shadow.sids = strings->held(shadow.first);
        if (reader.hasAttribute(ATTR_STORED)) {
            shadow.stored = strings->element(reader.getAttribute(ATTR_STORED));
            shadow.storedIds = strings->held(shadow.stored);
            shadow.pending = !shadow.stored.empty();
        }
        return;
    }
    if (reader.hasAttribute(ATTR_STORED)) {
        shadow.stored = reader.getAttribute(ATTR_STORED);
        shadow.pending = !shadow.stored.empty();
    }
    if (!reader.hasAttribute(ATTR_SIDS))
        return;
    std::istringstream ids(reader.getAttribute(ATTR_SIDS));
    ids >> std::hex;
    long id;
    while (ids >> id) {
        if (id > 0)
            shadow.savedIds.push_back(id);
    }
}

/// Marks the ids of the owner's own table the shadows hold, as an element
/// map marks its own before a save: the ids the saved version uses.
static void markShadowIDs(const std::vector<PropertyLinkBase::ShadowSub> &shadows,
                          const PropertyContainer *container)
{
    StringHasherRef hasher = ownerHasher(container);
    if (!hasher)
        return;
    for (const auto &shadow : shadows) {
        for (const auto *sids : {&shadow.sids, &shadow.storedIds}) {
            for (const auto &sid : *sids) {
                if (sid.isFromSameHasher(hasher))
                    sid.mark();
            }
        }
    }
}

/// Whether a link target is written: in the document, or removed while a
/// transaction-log capture holds the name it had (docs/TransactionLogJournal.md sec
/// 24.3, 27.67) -- a value of an object removed with its target.
static bool isSavedTarget(const DocumentObject* obj)
{
    return obj && (obj->isAttachedToDocument() || CaptureNames::find(obj));
}

void PropertyLinkSub::beforeSave(Base::Writer &writer) const
{
    (void)writer;
    markShadowIDs(_ShadowSubList, getContainer());
}

void PropertyLinkSub::Save (Base::Writer &writer) const
{
    assert(_cSubList.size() == _ShadowSubList.size());

    std::string internal_name;
    // it can happen that the object is still alive but is not part of the document anymore and thus
    // returns 0
    if (isSavedTarget(_pcLinkSub))
        internal_name = _pcLinkSub->getExportName();
    writer.Stream() << writer.ind() << "<LinkSub value=\""
        <<  internal_name <<"\" count=\"" <<  _cSubList.size();
    writer.Stream() << "\">\n";
    writer.incInd();
    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    bool exporting = owner && owner->isExporting();
    for(unsigned int i = 0;i<_cSubList.size(); i++) {
        const auto &shadow = _ShadowSubList[i];
        // shadow.second stores the old style element name. For backward
        // compatibility reason, we shall store the old name into attribute
        // 'value' whenever possible.
        const auto &sub = shadow.second.empty()?_cSubList[i]:shadow.second;
        writer.Stream() << writer.ind() << "<Sub value=\"";
        if(exporting) {
            std::string exportName;
            writer.Stream() << encodeAttribute(exportSubName(exportName,_pcLinkSub,sub.c_str()));
            if(!shadow.second.empty() && shadow.first == _cSubList[i])
                writer.Stream() << "\" " ATTR_MAPPED "=\"1";
        } else {
            writer.Stream() << encodeAttribute(sub);
            if(!_cSubList[i].empty()) {
                if(sub!=_cSubList[i]) {
                    // Stores the actual value that is shadowed. For new version FC,
                    // we will restore this shadowed value instead.
                    writer.Stream() << "\" " ATTR_SHADOWED "=\"" << encodeAttribute(_cSubList[i]);
                }else if(!shadow.first.empty()){
                    // Here means the user set value is old style element name.
                    // We shall then store the shadow somewhere else.
                    writer.Stream() << "\" " ATTR_SHADOW "=\"" << encodeAttribute(shadow.first);
                }
            }
            saveShadowIDs(writer, shadow, getContainer());
        }
        writer.Stream()<<"\"/>\n";
    }
    writer.decInd();
    writer.Stream() << writer.ind() << "</LinkSub>\n" ;
}

void PropertyLinkSub::Restore(Base::XMLReader &reader)
{
    // read my element
    reader.readElement("LinkSub");
    // get the values of my attributes
    std::string name = reader.getName(reader.getAttribute("value"));
    int count = reader.getAttributeAsInteger("count");

    // Property not in a DocumentObject!
    assert(getContainer()->isDerivedFrom<App::DocumentObject>() );
    App::Document* document = static_cast<DocumentObject*>(getContainer())->getDocument();

    DocumentObject *pcObject = nullptr;
    if (!name.empty()) {
        pcObject = document ? document->getObject(name.c_str()) : nullptr;
        if (!pcObject) {
            if (reader.isVerbose()) {
                FC_WARN("Lost link to " << name
                        << " while loading, maybe an object was not loaded correctly");
            }
        }
    }

    std::vector<int> mapped;
    std::vector<std::string> values;
    std::vector<ShadowSub> shadows;
    values.reserve(Base::roomFor(count));
    bool restoreLabel=false;
    // The paths are elements of this object's, where they name no other.
    RestoreStrings::Target target(name);
    // Sub may store '.' separated object names, so be aware of the possible mapping when import
    for (int i = 0; i < count; i++) {
        reader.readElement("Sub");
        values.emplace_back();
        shadows.emplace_back();
        shadows[i].second = importSubName(reader,reader.getAttribute("value"),restoreLabel);
        if(reader.hasAttribute(ATTR_SHADOWED)) {
            values[i] = shadows[i].first =
                importSubName(reader,reader.getAttribute(ATTR_SHADOWED),restoreLabel);
        } else {
            values[i] = shadows[i].second;
            if(reader.hasAttribute(ATTR_SHADOW))
                shadows[i].first = importSubName(reader,reader.getAttribute(ATTR_SHADOW),restoreLabel);
        }
        restoreShadowIDs(reader, shadows[i]);
        if(reader.hasAttribute(ATTR_MAPPED))
            mapped.push_back(i);
    }
    setFlag(LinkRestoreLabel,restoreLabel);

    reader.readEndElement("LinkSub");

    if(pcObject) {
        setValue(pcObject,std::move(values),std::move(shadows));
        _mapped = std::move(mapped);
    }
    else {
       setValue(nullptr);
    }
}

template<class Func, class... Args >
std::vector<std::string> updateLinkSubs(const App::DocumentObject *obj,
        const std::vector<std::string> &subs, Func *f, Args&&... args )
{
    if(!obj || !obj->isAttachedToDocument())
        return {};

    std::vector<std::string> res;
    for(auto it=subs.begin();it!=subs.end();++it) {
        const auto &sub = *it;
        auto new_sub = (*f)(obj,sub.c_str(),std::forward<Args>(args)...);
        if(new_sub.size()) {
            if(res.empty()) {
                res.reserve(subs.size());
                res.insert(res.end(),subs.begin(),it);
            }
            res.push_back(std::move(new_sub));
        }else if(!res.empty())
            res.push_back(sub);
    }
    return res;
}

Property *PropertyLinkSub::CopyOnImportExternal(
        const std::map<std::string,std::string> &nameMap) const
{
    auto owner = dynamic_cast<const DocumentObject*>(getContainer());
    if(!owner || !owner->getDocument())
        return nullptr;
    if(!_pcLinkSub || !_pcLinkSub->isAttachedToDocument())
        return nullptr;

    auto subs = updateLinkSubs(_pcLinkSub,_cSubList,
            &tryImportSubName,owner->getDocument(),nameMap);
    auto linked = tryImport(owner->getDocument(),_pcLinkSub,nameMap);
    if(subs.empty() && linked==_pcLinkSub)
        return nullptr;

    PropertyLinkSub *p= new PropertyLinkSub();
    p->_pcLinkSub = linked;
    if(subs.empty())
        p->_cSubList = _cSubList;
    else
        p->_cSubList = std::move(subs);
    return p;
}

Property *PropertyLinkSub::CopyOnLabelChange(App::DocumentObject *obj,
        const std::string &ref, const char *newLabel) const
{
    auto owner = dynamic_cast<const DocumentObject*>(getContainer());
    if(!owner || !owner->getDocument())
        return nullptr;
    if(!_pcLinkSub || !_pcLinkSub->isAttachedToDocument())
        return nullptr;

    auto subs = updateLinkSubs(_pcLinkSub,_cSubList,&updateLabelReference,obj,ref,newLabel);
    if(subs.empty())
        return nullptr;

    PropertyLinkSub *p= new PropertyLinkSub();
    p->_pcLinkSub = _pcLinkSub;
    p->_cSubList = std::move(subs);
    return p;
}

Property *PropertyLinkSub::CopyOnLinkReplace(const App::DocumentObject *parent,
        App::DocumentObject *oldObj, App::DocumentObject *newObj) const
{
    auto res = tryReplaceLinkSubs(getContainer(),_pcLinkSub,parent,oldObj,newObj,_cSubList);
    if(res.first) {
        PropertyLinkSub *p= new PropertyLinkSub();
        p->_pcLinkSub = res.first;
        p->_cSubList = std::move(res.second);
        return p;
    }
    return nullptr;
}

Property *PropertyLinkSub::Copy() const
{
    PropertyLinkSub *p= new PropertyLinkSub();
    p->_pcLinkSub = _pcLinkSub;
    p->_cSubList = _cSubList;
    p->_ShadowSubList = _ShadowSubList;
    return p;
}

void PropertyLinkSub::Paste(const Property &from)
{
    if(!from.isDerivedFrom(PropertyLinkSub::getClassTypeId()))
        THROWM(Base::TypeError, "Incompatible property to paste to")
    auto &link = static_cast<const PropertyLinkSub&>(from);
    if (isGonePreview(link._pcLinkSub)) {
        setValue(nullptr);
        return;
    }
    setValue(link._pcLinkSub, link._cSubList,
            std::vector<ShadowSub>(link._ShadowSubList));
}

void PropertyLinkSub::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> *subs, bool newStyle) const
{
    if(all||_pcScope!=LinkScope::Hidden) {
        if(_pcLinkSub && _pcLinkSub->isAttachedToDocument()) {
            objs.push_back(_pcLinkSub);
            if(subs)
                *subs = getSubValues(newStyle);
        }
    }
}

static void _getLinksTo(const App::PropertyLinkBase *prop,
                        std::vector<App::ObjectIdentifier> &identifiers,
                        App::DocumentObject *obj,
                        const char *subname,
                        App::DocumentObject *link,
                        const std::vector<std::string> &subs,
                        const std::vector<PropertyLinkBase::ShadowSub> &shadows,
                        bool withIndex=false)
{
    if (!obj || obj != link)
        return;
    if (!subname) {
        identifiers.emplace_back(*prop);
        return;
    }
    App::SubObjectT objT(obj, subname);
    auto sobj = objT.getSubObject();
    auto subElement = objT.getOldElementName();

    int i = -1;
    for (const auto &sub : subs) {
        ++i;
        if (sub == subname) {
            if (withIndex) {
                identifiers.emplace_back(*prop, i);
                continue;
            }
            identifiers.emplace_back(*prop);
            return;
        }
        if (!sobj)
            continue;
        App::SubObjectT sobjT(obj, sub.c_str());
        if (sobjT.getSubObject() == sobj
                && sobjT.getOldElementName() == subElement) {
            if (withIndex) {
                identifiers.emplace_back(*prop, i);
                continue;
            }
            identifiers.emplace_back(*prop);
            return;
        }
        if (i < (int)shadows.size()) {
            const auto &shadow = shadows[i];
            if (shadow.first == subname
                    || shadow.second == subname)
            {
                if (withIndex) {
                    identifiers.emplace_back(*prop, i);
                    continue;
                }
                identifiers.emplace_back(*prop);
                return;
            }
            if (!sobj)
                continue;
            App::SubObjectT sobjT(obj, shadow.first.empty() ? shadow.second.c_str() : shadow.first.c_str());
            if (sobjT.getSubObject() == sobj
                    && sobjT.getOldElementName() == subElement) {
                if (withIndex) {
                    identifiers.emplace_back(*prop, i);
                    continue;
                }
                identifiers.emplace_back(*prop);
                return;
            }
        }
    }
}

void PropertyLinkSub::getLinksTo(std::vector<App::ObjectIdentifier> &identifiers,
                                 App::DocumentObject *obj,
                                 const char *subname,
                                 bool all) const
{
    if (all || _pcScope != LinkScope::Hidden)
        _getLinksTo(this, identifiers, obj, subname, _pcLinkSub, _cSubList, _ShadowSubList);
}

void PropertyLinkSub::breakLink(App::DocumentObject *obj, bool clear) {
    if(obj == _pcLinkSub || (clear && getContainer()==obj))
        setValue(nullptr);
}

static App::DocumentObject *adjustLinkSubs(App::PropertyLinkBase *prop,
        const std::set<App::DocumentObject*> &inList,
        App::DocumentObject *link, std::vector<std::string> &subs,
        std::map<App::DocumentObject *, std::vector<std::string> > *links=nullptr)
{
    App::DocumentObject *newLink = nullptr;
    for(auto &sub : subs) {
        size_t pos = sub.find('.');
        for(;pos!=std::string::npos;pos=sub.find('.',pos+1)) {
            auto sobj = link->getSubObject(sub.substr(0,pos+1).c_str());
            if(!sobj ||
               (!prop->testFlag(PropertyLinkBase::LinkAllowExternal) &&
                sobj->getDocument()!=link->getDocument()))
            {
                pos = std::string::npos;
                break;
            }
            if(!newLink) {
                if(inList.count(sobj))
                    continue;
                newLink = sobj;
                if(links)
                    (*links)[sobj].push_back(sub.substr(pos+1));
                else
                    sub = sub.substr(pos+1);
            }else if(links)
                (*links)[sobj].push_back(sub.substr(pos+1));
            else if(sobj == newLink)
                sub = sub.substr(pos+1);
            break;
        }
        if(pos == std::string::npos)
            return nullptr;
    }
    return newLink;
}

bool PropertyLinkSub::adjustLink(const std::set<App::DocumentObject*> &inList) {
    if (_pcScope==LinkScope::Hidden)
        return false;
    if(!_pcLinkSub || !_pcLinkSub->isAttachedToDocument() || !inList.count(_pcLinkSub))
        return false;
    auto subs = _cSubList;
    auto link = adjustLinkSubs(this,inList,_pcLinkSub,subs);
    if(link) {
        setValue(link,std::move(subs));
        return true;
    }
    return false;
}

//**************************************************************************
// PropertyLinkSubList
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyLinkSubList, App::PropertyLinkBase)
TYPESYSTEM_SOURCE(App::PropertyLinkSubListChild, App::PropertyLinkSubList)
TYPESYSTEM_SOURCE(App::PropertyLinkSubListGlobal, App::PropertyLinkSubList)
TYPESYSTEM_SOURCE(App::PropertyLinkSubListHidden, App::PropertyLinkSubList)

//**************************************************************************
// Construction/Destruction


PropertyLinkSubList::PropertyLinkSubList() = default;

PropertyLinkSubList::~PropertyLinkSubList()
{
    //in case this property is dynamically removed
#ifndef USE_OLD_DAG
    //maintain backlinks
    if (!_lValueList.empty() && getContainer() && getContainer()->isDerivedFrom(App::DocumentObject::getClassTypeId())) {
        App::DocumentObject* parent = static_cast<DocumentObject*>(getContainer());
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            for(auto *obj : _lValueList) {
                if (obj)
                    obj->_removeBackLink(parent);
            }
        }
    }
#endif
}

void PropertyLinkSubList::setSyncSubObject(bool enable)
{
    _Flags.set((std::size_t)LinkSyncSubObject, enable);
}

void PropertyLinkSubList::verifyObject(App::DocumentObject* obj, App::DocumentObject* parent)
{
    if (obj) {
        if (!obj->isAttachedToDocument())
            FC_THROWM(Base::ValueError, "Invalid linked document object in " << getFullName());
        if (!testFlag(LinkAllowExternal) && parent && parent->getDocument() != obj->getDocument())
            FC_THROWM(Base::ValueError, "Cannot link to  external object " << obj->getFullName()
                    << " in " << getFullName());
    }
}

void PropertyLinkSubList::setSize(int newSize)
{
    _lValueList.resize(newSize);
    _lSubList  .resize(newSize);
    _ShadowSubList.resize(newSize);
}

int PropertyLinkSubList::getSize() const
{
    return static_cast<int>(_lValueList.size());
}


void PropertyLinkSubList::setValue(DocumentObject* lValue,const char* SubName)
{
    auto parent = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    verifyObject(lValue, parent);

#ifndef USE_OLD_DAG
    //maintain backlinks
    if(parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            for(auto *obj : _lValueList) {
                if (obj)
                    obj->_removeBackLink(parent);
            }
            if (lValue)
                lValue->_addBackLink(parent);
        }
    }
#endif

    if (lValue) {
        aboutToSetValue();
        _lValueList.resize(1);
        _lValueList[0]=lValue;
        _lSubList.resize(1);
        _lSubList[0]=SubName;
    }
    else {
        aboutToSetValue();
        _lValueList.clear();
        _lSubList.clear();
    }
    updateElementReference(nullptr);
    checkLabelReferences(_lSubList);
    hasSetValue();
}

void PropertyLinkSubList::setValues(const std::vector<DocumentObject*>& lValue, const std::vector<const char*>& lSubNames)
{
    auto parent = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    for(auto obj : lValue) {
        verifyObject(obj, parent);
    }

    if (lValue.size() != lSubNames.size())
        THROWM(Base::ValueError, "PropertyLinkSubList::setValues: size of subelements list != size of objects list")

#ifndef USE_OLD_DAG
    //maintain backlinks.
    if(parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            //_lValueList can contain items multiple times, but we trust the document
            //object to ensure that this works
            for(auto *obj : _lValueList) {
                if (obj)
                    obj->_removeBackLink(parent);
            }

            //maintain backlinks. lValue can contain items multiple times, but we trust the document
            //object to ensure that the backlink is only added once
            for(auto *obj : lValue) {
                if (obj)
                    obj->_addBackLink(parent);
            }
        }
    }
#endif

    aboutToSetValue();
    _lValueList = lValue;
    _lSubList.resize(lSubNames.size());
    int i = 0;
    for (std::vector<const char*>::const_iterator it = lSubNames.begin();it!=lSubNames.end();++it,++i) {
        if (*it)
            _lSubList[i] = *it;
    }
    updateElementReference(nullptr);
    checkLabelReferences(_lSubList);
    hasSetValue();
}

void PropertyLinkSubList::setValues(const std::vector<DocumentObject*>& lValue,
        const std::vector<std::string>& lSubNames, std::vector<ShadowSub> &&ShadowSubList)
{
    setValues(std::vector<DocumentObject*>(lValue),
            std::vector<std::string>(lSubNames),std::move(ShadowSubList));
}

void PropertyLinkSubList::setValues(std::vector<DocumentObject*>&& lValue,
        std::vector<std::string>&& lSubNames, std::vector<ShadowSub> &&ShadowSubList)
{
    auto parent = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    for(auto obj : lValue) {
        verifyObject(obj, parent);
    }
    if (lValue.size() != lSubNames.size())
        THROWM(Base::ValueError, "PropertyLinkSubList::setValues: size of subelements list != size of objects list")

#ifndef USE_OLD_DAG
    //maintain backlinks.
    if(parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            //_lValueList can contain items multiple times, but we trust the document
            //object to ensure that this works
            for(auto *obj : _lValueList) {
                if (obj)
                    obj->_removeBackLink(parent);
            }

            //maintain backlinks. lValue can contain items multiple times, but we trust the document
            //object to ensure that the backlink is only added once
            for(auto *obj : lValue) {
                if (obj)
                    obj->_addBackLink(parent);
            }
        }
    }
#endif

    aboutToSetValue();
    _lValueList = std::move(lValue);
    _lSubList = std::move(lSubNames);
    if(ShadowSubList.size()==_lSubList.size()) {
        _ShadowSubList = std::move(ShadowSubList);
        onContainerRestored(); // re-register element references
    } else
        updateElementReference(nullptr);
    checkLabelReferences(_lSubList);
    hasSetValue();
}

void PropertyLinkSubList::setValue(DocumentObject* lValue, const std::vector<std::string> &SubList)
{
    auto parent = dynamic_cast<App::DocumentObject*>(getContainer());
    verifyObject(lValue, parent);

#ifndef USE_OLD_DAG
    //maintain backlinks.
    if(parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
            //_lValueList can contain items multiple times, but we trust the document
            //object to ensure that this works
            for(auto *obj : _lValueList) {
                if (obj)
                    obj->_removeBackLink(parent);
            }

            //maintain backlinks. lValue can contain items multiple times, but we trust the document
            //object to ensure that the backlink is only added once
            if (lValue)
                lValue->_addBackLink(parent);
        }
    }
#endif

    aboutToSetValue();
    std::size_t size = SubList.size();
    _lValueList.clear();
    this->_lSubList.clear();
    if (size == 0) {
        if (lValue) {
            _lValueList.push_back(lValue);
            this->_lSubList.emplace_back();
        }
    }
    else {
        this->_lSubList = SubList;
        _lValueList.insert(_lValueList.begin(), size, lValue);
    }
    updateElementReference(nullptr);
    checkLabelReferences(_lSubList);
    hasSetValue();
}

void PropertyLinkSubList::addValue(App::DocumentObject *obj, const std::vector<std::string> &subs, bool reset)
{
    auto parent = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    verifyObject(obj, parent);

#ifndef USE_OLD_DAG
    //maintain backlinks.
    if (parent) {
        // before accessing internals make sure the object is not about to be destroyed
        // otherwise the backlink contains dangling pointers
        if (!parent->testStatus(ObjectStatus::Destroy) && _pcScope != LinkScope::Hidden) {
            //_lValueList can contain items multiple times, but we trust the document
            //object to ensure that this works
            if (reset) {
                for(auto* value : _lValueList) {
                    if (value && value == obj)
                        value->_removeBackLink(parent);
                }
            }

            //maintain backlinks. lValue can contain items multiple times, but we trust the document
            //object to ensure that the backlink is only added once
            if (obj)
                obj->_addBackLink(parent);
        }
    }
#endif

    std::vector<DocumentObject*> valueList;
    std::vector<std::string>     subList;

    if (reset) {
        for (std::size_t i=0; i<_lValueList.size(); i++) {
            if (_lValueList[i] != obj) {
                valueList.push_back(_lValueList[i]);
                subList.push_back(_lSubList[i]);
            }
        }
    }
    else {
        valueList = _lValueList;
        subList = _lSubList;
    }

    std::size_t size = subs.size();
    if (size == 0) {
        if (obj) {
            valueList.push_back(obj);
            subList.emplace_back();
        }
    }
    else if (obj) {
        subList.insert(subList.end(), subs.begin(), subs.end());
        valueList.insert(valueList.end(), size, obj);
    }

    aboutToSetValue();
    _lValueList = valueList;
    _lSubList = subList;
    updateElementReference(nullptr);
    checkLabelReferences(_lSubList);
    hasSetValue();
}

const string PropertyLinkSubList::getPyReprString() const
{
    assert(_lValueList.size() == this->_lSubList.size());

    if (_lValueList.empty())
        return std::string("None");

    std::stringstream strm;
    strm << "[";
    for (std::size_t i = 0; i < this->_lSubList.size(); i++) {
        if (i>0)
            strm << ",(";
        else
            strm << "(";
        App::DocumentObject* obj = _lValueList[i];
        if (obj) {
            strm << "App.getDocument('" << obj->getDocument()->getName()
                 << "').getObject('" << obj->getNameInDocument() << "')";
        } else {
            strm << "None";
        }
        strm << ",";
        strm << Base::Tools::pythonLiteral(this->_lSubList[i]);
        strm << ")";
    }
    strm << "]";
    return strm.str();
}

DocumentObject *PropertyLinkSubList::getValue() const
{
    App::DocumentObject* ret = nullptr;
    //FIXME: cache this to avoid iterating each time, to improve speed
    for (auto i : _lValueList) {
        if (!ret)
            ret = i;
        if (ret != i)
            return nullptr;
    }
    return ret;
}

int PropertyLinkSubList::removeValue(App::DocumentObject *lValue)
{
    assert(_lValueList.size() == this->_lSubList.size());

    std::size_t num = std::count(_lValueList.begin(), _lValueList.end(), lValue);
    if (num == 0)
        return 0;

    std::vector<DocumentObject*> links;
    std::vector<std::string> subs;
    links.reserve(_lValueList.size() - num);
    subs.reserve(this->_lSubList.size() - num);

    for (std::size_t i=0; i<_lValueList.size(); ++i) {
        if (_lValueList[i] != lValue) {
            links.push_back(_lValueList[i]);
            subs.push_back(this->_lSubList[i]);
        }
    }

    setValues(links, subs);
    return static_cast<int>(num);
}

void PropertyLinkSubList::setSubListValues(const std::vector<PropertyLinkSubList::SubSet>& values)
{
    std::vector<DocumentObject*> links;
    std::vector<std::string> subs;

    for (const auto &value : values) {
        if (value.second.empty()) {
            links.push_back(value.first);
            subs.emplace_back();
            continue;
        }
        for (const auto &jt : value.second) {
            links.push_back(value.first);
            subs.push_back(jt);
        }
    }

    setValues(links, subs);
}

std::vector<PropertyLinkSubList::SubSet> PropertyLinkSubList::getSubListValues(bool newStyle) const
{
    std::vector<PropertyLinkSubList::SubSet> values;
    if (_lValueList.size() != _lSubList.size())
        THROWM(Base::ValueError, "PropertyLinkSubList::getSubListValues: size of subelements list != size of objects list")

    assert(_ShadowSubList.size() == _lSubList.size());

    for (std::size_t i = 0; i < _lValueList.size(); i++) {
        App::DocumentObject* link = _lValueList[i];
        std::string sub;
        if(newStyle && !_ShadowSubList[i].first.empty())
            sub = _ShadowSubList[i].first;
        else if(!newStyle && !_ShadowSubList[i].second.empty())
            sub = _ShadowSubList[i].second;
        else
            sub = _lSubList[i];
        if (values.empty() || values.back().first != link){
            //new object started, start a new subset.
            values.emplace_back(link, std::vector<std::string>());
        }
        values.back().second.push_back(sub);
    }
    return values;
}

PyObject *PropertyLinkSubList::getPyObject()
{
    std::vector<SubSet> subLists = getSubListValues(testFlag(LinkNewElement));
    std::size_t count = subLists.size();
#if 0//FIXME: Should switch to tuple
    Py::Tuple sequence(count);
#else
    Py::List sequence(count);
#endif
    for (std::size_t i = 0; i<count; i++) {
        Py::Tuple tup(2);
        tup[0] = Py::asObject(subLists[i].first->getPyObject());

        const std::vector<std::string>& sub = subLists[i].second;
        Py::Tuple items(sub.size());
        for (std::size_t j = 0; j < sub.size(); j++) {
            items[j] = Py::String(sub[j]);
        }

        tup[1] = items;
        sequence[i] = tup;
    }

    return Py::new_reference_to(sequence);
}

void PropertyLinkSubList::setPyObject(PyObject *value)
{
    try { //try PropertyLinkSub syntax
        PropertyLinkSub dummy;
        dummy.setPyObject(value);
        this->setValue(dummy.getValue(), dummy.getSubValues());
        return;
    }
    catch (...) {}
    try {
        // try PropertyLinkList syntax
        PropertyLinkList dummy;
        dummy.setPyObject(value);
        const auto &values = dummy.getValues();
        std::vector<std::string> subs(values.size());
        this->setValues(values,subs);
        return;
    }catch(...) {}

    static const char *errMsg =
        "Expects sequence of items of type DocObj, (DocObj,SubName), or (DocObj, (SubName,...))";

    if (!PyTuple_Check(value) && !PyList_Check(value))
        THROWM(Base::TypeError, errMsg)

    Py::Sequence list(value);
    Py::Sequence::size_type size = list.size();

    std::vector<DocumentObject*> values;
    values.reserve(size);
    std::vector<std::string>     SubNames;
    SubNames.reserve(size);
    for (Py::Sequence::size_type i=0; i<size; i++) {
        Py::Object item = list[i];
        if ((item.isTuple() || item.isSequence()) && PySequence_Size(*item)==2) {
            Py::Sequence seq(item);
            if (PyObject_TypeCheck(seq[0].ptr(), &(DocumentObjectPy::Type))){
                auto obj = static_cast<DocumentObjectPy*>(seq[0].ptr())->getDocumentObjectPtr();
                PropertyString propString;
                if (seq[1].isString()) {
                    values.push_back(obj);
                    propString.setPyObject(seq[1].ptr());
                    SubNames.emplace_back(propString.getValue());
                } else if (seq[1].isSequence()) {
                    Py::Sequence list(seq[1]);
                    for (Py::Sequence::iterator it = list.begin(); it != list.end(); ++it) {
                        if(!(*it).isString())
                            THROWM(Base::TypeError, errMsg)
                        values.push_back(obj);
                        propString.setPyObject((*it).ptr());
                        SubNames.emplace_back(propString.getValue());
                    }
                } else
                    THROWM(Base::TypeError, errMsg)
            }
        } else if (PyObject_TypeCheck(*item, &(DocumentObjectPy::Type))) {
            DocumentObjectPy *pcObj;
            pcObj = static_cast<DocumentObjectPy*>(*item);
            values.push_back(pcObj->getDocumentObjectPtr());
            SubNames.emplace_back();
        } else
            THROWM(Base::TypeError, errMsg)
    }
    setValues(values,SubNames);
}

void PropertyLinkSubList::afterRestore() {
    assert(_lSubList.size() == _ShadowSubList.size());
    if(!testFlag(LinkRestoreLabel))
        return;
    setFlag(LinkRestoreLabel,false);
    for(size_t i=0;i<_lSubList.size();++i)
        restoreLabelReference(_lValueList[i],_lSubList[i],&_ShadowSubList[i]);
}

void PropertyLinkSubList::onContainerRestored() {
    unregisterElementReference();
    for(size_t i=0;i<_lSubList.size();++i)
        _registerElementReference(_lValueList[i],_lSubList[i],_ShadowSubList[i]);
}

void PropertyLinkSubList::updateElementReference(DocumentObject *feature, bool reverse, bool notify) {
    int i = 0;
    bool touched = false;
    if(!feature) {
        std::vector<PropertyLinkBase::ShadowSub> tmpShadows;
        auto old = this->getOldValue<const PropertyLinkSubList>();
        if (old && old->getValues().size() == old->_ShadowSubList.size()) {
            for (const auto &sub : _lSubList) {
                if (GeoFeature::hasMissingElement(sub.c_str())) {
                    int j=0;
                    for (const auto &shadow : old->_ShadowSubList) {
                        const auto oldValue = old->getValues()[j++];
                        if (oldValue == _lValueList[i] && shadow.second == sub) {
                            tmpShadows.resize(this->_lSubList.size());
                            tmpShadows[i] = shadow;
                        }
                    }
                }
                ++i;
            }
        }
        touched = true;
        if (notify)
            aboutToSetValue();
        std::swap(_ShadowSubList, tmpShadows);
        unregisterElementReference();
    }
    _ShadowSubList.resize(_lSubList.size());
    auto owner = freecad_dynamic_cast<DocumentObject>(getContainer());
    if(owner && owner->isRestoring())
        return;
    i=0;
    for(auto &sub : _lSubList) {
        auto obj = _lValueList[i];
        if(_updateElementReference(feature,obj,sub,_ShadowSubList[i++],reverse,notify&&!touched))
            touched = true;
    }
    if(!touched)
        return;

    std::vector<int> mapped;
    mapped.reserve(_mapped.size());
    for(int idx : _mapped) {
        if(idx<(int)_lSubList.size()) {
            if(!_ShadowSubList[idx].first.empty())
                _lSubList[idx] = _ShadowSubList[idx].first;
            else
                mapped.push_back(idx);
        }
    }
    _mapped.swap(mapped);
    if(owner && feature)
        owner->onUpdateElementReference(this);
    if(notify)
        hasSetValue();
}

bool PropertyLinkSubList::referenceChanged() const{
    return !_mapped.empty();
}

bool PropertyLinkSubList::isTouched() const {
    if(PropertyLinkBase::isTouched())
        return true;
    if(_pcScope == LinkScope::Hidden)
        return false;
    int i = 0;
    auto it = _revisions.begin();
    auto itEnd = _revisions.end();
    std::string subbuf;
    for(const auto &sub : _lSubList) {
        if (_lValueList[i]) {
            // A copy, as a transaction keeps one, was never read: it has no revisions
            if(it == itEnd
                    || *it++ != linkRevision(_lValueList[i])
                    || _checkRevisions(_lValueList[i], subbuf, sub, it, itEnd))
                return true;
        }
        ++i;
    }
    return false;
}

void PropertyLinkSubList::purgeTouched() {
    PropertyLinkBase::purgeTouched();
    if(_pcScope == LinkScope::Hidden)
        return;
    _revisions.clear();
    if(_lValueList.size() == _lSubList.size()) {
        int i=0;
        for(auto &sub : _lSubList) {
            if (_lValueList[i]) {
                _revisions.push_back(linkRevision(_lValueList[i]));
                _updateRevisions(_lValueList[i], sub, _revisions);
            }
            ++i;
        }
    }
}

void PropertyLinkSubList::beforeSave(Base::Writer &writer) const
{
    (void)writer;
    markShadowIDs(_ShadowSubList, getContainer());
}

void PropertyLinkSubList::Save (Base::Writer &writer) const
{
    assert(_lSubList.size() == _ShadowSubList.size());

    int count = 0;
    for(auto obj : _lValueList) {
        if(isSavedTarget(obj))
            ++count;
    }
    writer.Stream() << writer.ind() << "<LinkSubList count=\"" << count <<"\">\n";
    writer.incInd();
    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    bool exporting = owner && owner->isExporting();
    for (int i = 0; i < getSize(); i++) {
        auto obj = _lValueList[i];
        if(!isSavedTarget(obj))
            continue;
        const auto &shadow = _ShadowSubList[i];
        // shadow.second stores the old style element name. For backward
        // compatibility reason, we shall store the old name into attribute
        // 'value' whenever possible.
        const auto &sub = shadow.second.empty()?_lSubList[i]:shadow.second;

        writer.Stream() << writer.ind() << "<Link obj=\"" << obj->getExportName() << "\" sub=\"";
        if(exporting) {
            std::string exportName;
            writer.Stream() << encodeAttribute(exportSubName(exportName,obj,sub.c_str()));
            if(!shadow.second.empty() && _lSubList[i]==shadow.first)
                writer.Stream() << "\" " ATTR_MAPPED "=\"1";
        } else {
            writer.Stream() << encodeAttribute(sub);
            if(!_lSubList[i].empty()) {
                if(sub!=_lSubList[i]) {
                    // Stores the actual value that is shadowed. For new version FC,
                    // we will restore this shadowed value instead.
                    writer.Stream() << "\" " ATTR_SHADOWED "=\"" << encodeAttribute(_lSubList[i]);
                }else if(!shadow.first.empty()) {
                    // Here means the user set value is old style element name.
                    // We shall then store the shadow somewhere else.
                    writer.Stream() << "\" " ATTR_SHADOW "=\"" << encodeAttribute(shadow.first);
                }
            }
            saveShadowIDs(writer, shadow, getContainer());
        }
        writer.Stream() << "\"/>\n";
    }

    writer.decInd();
    writer.Stream() << writer.ind() << "</LinkSubList>\n" ;
}

void PropertyLinkSubList::Restore(Base::XMLReader &reader)
{
    // read my element
    reader.readElement("LinkSubList");
    // get the value of my attribute
    int count = reader.getAttributeAsInteger("count");

    std::vector<DocumentObject*> values;
    values.reserve(Base::roomFor(count));
    std::vector<std::string> SubNames;
    SubNames.reserve(Base::roomFor(count));
    std::vector<ShadowSub> shadows;
    shadows.reserve(Base::roomFor(count));
    DocumentObject* father = dynamic_cast<DocumentObject*>(getContainer());
    App::Document* document = father ? father->getDocument() : nullptr;
    std::vector<int> mapped;
    bool restoreLabel=false;
    for (int i = 0; i < count; i++) {
        reader.readElement("Link");
        std::string name = reader.getName(reader.getAttribute("obj"));
        // In order to do copy/paste it must be allowed to have defined some
        // referenced objects in XML which do not exist anymore in the new
        // document. Thus, we should silently ignore this.
        // Property not in an object!
        DocumentObject* child = document ? document->getObject(name.c_str()) : nullptr;
        if (child) {
            RestoreStrings::Target target(name);
            values.push_back(child);
            shadows.emplace_back();
            auto &shadow = shadows.back();
            shadow.second = importSubName(reader,reader.getAttribute("sub"),restoreLabel);
            if(reader.hasAttribute(ATTR_SHADOWED)) {
                shadow.first = importSubName(reader,reader.getAttribute(ATTR_SHADOWED),restoreLabel);
                SubNames.push_back(shadow.first);
            }else{
                SubNames.push_back(shadow.second);
                if(reader.hasAttribute(ATTR_SHADOW))
                    shadow.first = importSubName(reader,reader.getAttribute(ATTR_SHADOW),restoreLabel);
            }
            restoreShadowIDs(reader, shadow);
            if(reader.hasAttribute(ATTR_MAPPED))
                mapped.push_back(i);
        } else if (reader.isVerbose())
            Base::Console().Warning("Lost link to '%s' while loading, maybe "
                                    "an object was not loaded correctly\n",name.c_str());
    }
    setFlag(LinkRestoreLabel,restoreLabel);

    reader.readEndElement("LinkSubList");

    // assignment
    setValues(values,std::move(SubNames),std::move(shadows));
    _mapped.swap(mapped);
}

bool PropertyLinkSubList::upgrade(Base::XMLReader &reader, const char *typeName)
{
    Base::Type type = Base::Type::fromName(typeName);
    if (type.isDerivedFrom(PropertyLink::getClassTypeId())) {
        PropertyLink prop;
        prop.setContainer(getContainer());
        prop.Restore(reader);
        setValue(prop.getValue());
        return true;
    }
    else if (type.isDerivedFrom(PropertyLinkList::getClassTypeId())) {
        PropertyLinkList prop;
        prop.setContainer(getContainer());
        prop.Restore(reader);
        std::vector<std::string> subnames;
        subnames.resize(prop.getSize());
        setValues(prop.getValues(), subnames);
        return true;
    }
    else if (type.isDerivedFrom(PropertyLinkSub::getClassTypeId())) {
        PropertyLinkSub prop;
        prop.setContainer(getContainer());
        prop.Restore(reader);
        setValue(prop.getValue(), prop.getSubValues());
        return true;
    }

    return false;
}

Property *PropertyLinkSubList::CopyOnImportExternal(
        const std::map<std::string,std::string> &nameMap) const
{
    auto owner = dynamic_cast<const DocumentObject*>(getContainer());
    if(!owner || !owner->getDocument() || _lValueList.size()!=_lSubList.size())
        return nullptr;
    std::vector<App::DocumentObject *> values;
    std::vector<std::string> subs;
    auto itSub = _lSubList.begin();
    for(auto itValue=_lValueList.begin();itValue!=_lValueList.end();++itValue,++itSub) {
        auto value = *itValue;
        const auto &sub = *itSub;
        if(!value || !value->isAttachedToDocument()) {
            if(!values.empty()) {
                values.push_back(value);
                subs.push_back(sub);
            }
            continue;
        }
        auto linked = tryImport(owner->getDocument(),value,nameMap);
        auto new_sub = tryImportSubName(value,sub.c_str(),owner->getDocument(),nameMap);
        if(linked!=value || !new_sub.empty()) {
            if(values.empty()) {
                values.reserve(_lValueList.size());
                values.insert(values.end(),_lValueList.begin(),itValue);
                subs.reserve(_lSubList.size());
                subs.insert(subs.end(),_lSubList.begin(),itSub);
            }
            values.push_back(linked);
            subs.push_back(std::move(new_sub));
        }else if(!values.empty()) {
            values.push_back(linked);
            subs.push_back(sub);
        }
    }
    if(values.empty())
        return nullptr;
    std::unique_ptr<PropertyLinkSubList> p(new PropertyLinkSubList);
    p->_lValueList = std::move(values);
    p->_lSubList = std::move(subs);
    return p.release();
}

Property *PropertyLinkSubList::CopyOnLabelChange(App::DocumentObject *obj,
        const std::string &ref, const char *newLabel) const
{
    auto owner = dynamic_cast<const DocumentObject*>(getContainer());
    if(!owner || !owner->getDocument())
        return nullptr;
    std::vector<App::DocumentObject *> values;
    std::vector<std::string> subs;
    auto itSub = _lSubList.begin();
    for(auto itValue=_lValueList.begin();itValue!=_lValueList.end();++itValue,++itSub) {
        auto value = *itValue;
        const auto &sub = *itSub;
        if(!value || !value->isAttachedToDocument()) {
            if(!values.empty()) {
                values.push_back(value);
                subs.push_back(sub);
            }
            continue;
        }
        auto new_sub = updateLabelReference(value,sub.c_str(),obj,ref,newLabel);
        if(!new_sub.empty()) {
            if(values.empty()) {
                values.reserve(_lValueList.size());
                values.insert(values.end(),_lValueList.begin(),itValue);
                subs.reserve(_lSubList.size());
                subs.insert(subs.end(),_lSubList.begin(),itSub);
            }
            values.push_back(value);
            subs.push_back(std::move(new_sub));
        }else if(!values.empty()) {
            values.push_back(value);
            subs.push_back(sub);
        }
    }
    if(values.empty())
        return nullptr;
    std::unique_ptr<PropertyLinkSubList> p(new PropertyLinkSubList);
    p->_lValueList = std::move(values);
    p->_lSubList = std::move(subs);
    return p.release();
}

Property *PropertyLinkSubList::CopyOnLinkReplace(const App::DocumentObject *parent,
        App::DocumentObject *oldObj, App::DocumentObject *newObj) const
{
    std::vector<App::DocumentObject *> values;
    std::vector<std::string> subs;
    auto itSub = _lSubList.begin();
    std::vector<size_t> positions;
    for(auto itValue=_lValueList.begin();itValue!=_lValueList.end();++itValue,++itSub) {
        auto value = *itValue;
        const auto &sub = *itSub;
        if(!value || !value->isAttachedToDocument()) {
            if(!values.empty()) {
                values.push_back(value);
                subs.push_back(sub);
            }
            continue;
        }
        auto res = tryReplaceLink(getContainer(),value,parent,oldObj,newObj,sub.c_str());
        if(res.first) {
            if(values.empty()) {
                values.reserve(_lValueList.size());
                values.insert(values.end(),_lValueList.begin(),itValue);
                subs.reserve(_lSubList.size());
                subs.insert(subs.end(),_lSubList.begin(),itSub);
            }
            if(res.first == newObj) {
                // check for duplication
                auto itS = subs.begin();
                for(auto itV=values.begin();itV!=values.end();) {
                    if(*itV == res.first && *itS == res.second) {
                        itV = values.erase(itV);
                        itS = subs.erase(itS);
                    } else {
                        ++itV;
                        ++itS;
                    }
                }
                positions.push_back(values.size());
            }
            values.push_back(res.first);
            subs.push_back(std::move(res.second));
        }else if(!values.empty()) {
            bool duplicate = false;
            if(value == newObj) {
                for(auto pos : positions) {
                    if(sub == subs[pos]) {
                        duplicate = true;
                        break;
                    }
                }
            }
            if(!duplicate) {
                values.push_back(value);
                subs.push_back(sub);
            }
        }
    }
    if(values.empty())
        return nullptr;
    std::unique_ptr<PropertyLinkSubList> p(new PropertyLinkSubList);
    p->_lValueList = std::move(values);
    p->_lSubList = std::move(subs);
    return p.release();
}

Property *PropertyLinkSubList::Copy() const
{
    PropertyLinkSubList *p = new PropertyLinkSubList();
    p->_lValueList = _lValueList;
    p->_lSubList   = _lSubList;
    p->_ShadowSubList = _ShadowSubList;
    return p;
}

void PropertyLinkSubList::Paste(const Property &from)
{
    if(!from.isDerivedFrom(PropertyLinkSubList::getClassTypeId()))
        THROWM(Base::TypeError, "Incompatible property to paste to")
    auto &link = static_cast<const PropertyLinkSubList&>(from);
    const auto &objs = link.getValues();
    if (std::any_of(objs.begin(), objs.end(), isGonePreview)) {
        std::vector<DocumentObject*> values;
        std::vector<std::string> subs;
        std::vector<ShadowSub> shadows;
        for (std::size_t i = 0; i < objs.size(); ++i) {
            if (isGonePreview(objs[i]))
                continue;
            values.push_back(objs[i]);
            subs.push_back(i < link._lSubList.size() ? link._lSubList[i] : std::string());
            shadows.push_back(i < link._ShadowSubList.size() ? link._ShadowSubList[i]
                                                             : ShadowSub());
        }
        setValues(std::move(values), std::move(subs), std::move(shadows));
        return;
    }
    setValues(link.getValues(), link._lSubList,
              std::vector<ShadowSub>(link._ShadowSubList));
}

unsigned int PropertyLinkSubList::getMemSize () const
{
   unsigned int size = static_cast<unsigned int>(_lValueList.size() * sizeof(App::DocumentObject *));
   for(int i = 0;i<getSize(); i++)
       size += _lSubList[i].size();
   return size;
}

std::vector<std::string> PropertyLinkSubList::getSubValues(bool newStyle) const {
    assert(_lSubList.size() == _ShadowSubList.size());
    std::vector<std::string> ret;
    ret.reserve(_ShadowSubList.size());
    std::string tmp;
    for(size_t i=0;i<_ShadowSubList.size();++i)
        ret.push_back(getSubNameWithStyle(_lSubList[i],_ShadowSubList[i],newStyle,tmp));
    return ret;
}

void PropertyLinkSubList::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> *subs, bool newStyle) const
{
    if(all||_pcScope!=LinkScope::Hidden) {
        objs.reserve(objs.size()+_lValueList.size());
        for(auto obj : _lValueList) {
            if(obj && obj->isAttachedToDocument())
                objs.push_back(obj);
        }
        if(subs) {
            auto _subs = getSubValues(newStyle);
            subs->reserve(subs->size()+_subs.size());
            std::move(_subs.begin(),_subs.end(),std::back_inserter(*subs));
        }
    }
}

void PropertyLinkSubList::getLinksTo(std::vector<App::ObjectIdentifier> &identifiers,
                                     App::DocumentObject *obj,
                                     const char *subname,
                                     bool all) const
{
    if (!obj || (!all && _pcScope == LinkScope::Hidden))
        return;
    App::SubObjectT objT(obj, subname);
    auto sobj = objT.getSubObject();
    auto subElement = objT.getOldElementName();

    int i = -1;
    for (const auto &o : _lValueList) {
        ++i;
        if (o != obj)
            continue;
        if (!subname || (i < (int)_lSubList.size() && subname == _lSubList[i])) {
            identifiers.emplace_back(*this, i);
            continue;
        }
        if (!sobj || i < (int)_lSubList.size())
            continue;
        App::SubObjectT sobjT(obj, _lSubList[i].c_str());
        if (sobjT.getSubObject() == sobj
                && sobjT.getOldElementName() == subElement) {
            identifiers.emplace_back(*this);
            continue;
        }
        if (i < (int)_ShadowSubList.size()) {
            const auto &shadow = _ShadowSubList[i];
            App::SubObjectT sobjT(obj, shadow.first.empty() ? shadow.second.c_str() : shadow.first.c_str());
            if (sobjT.getSubObject() == sobj
                    && sobjT.getOldElementName() == subElement) {
                identifiers.emplace_back(*this);
                continue;
            }
        }
    }
}

void PropertyLinkSubList::breakLink(App::DocumentObject *obj, bool clear) {
    std::vector<DocumentObject*> values;
    std::vector<std::string> subs;

    if(clear && getContainer()==obj) {
        setValues(values,subs);
        return;
    }
    assert(_lValueList.size()==_lSubList.size());

    values.reserve(_lValueList.size());
    subs.reserve(_lSubList.size());

    int i=-1;
    for(auto o : _lValueList) {
        ++i;
        if(o==obj)
            continue;
        values.push_back(o);
        subs.push_back(_lSubList[i]);
    }
    if(values.size()!=_lValueList.size())
        setValues(values,subs);
}

bool PropertyLinkSubList::adjustLink(const std::set<App::DocumentObject*> &inList) {
    if (_pcScope==LinkScope::Hidden)
        return false;
    auto subs = _lSubList;
    auto links = _lValueList;
    int idx = -1;
    bool touched = false;
    for(std::string &sub : subs) {
        ++idx;
        auto &link = links[idx];
        if(!link || !link->isAttachedToDocument() || !inList.count(link))
            continue;
        touched = true;
        size_t pos = sub.find('.');
        for(;pos!=std::string::npos;pos=sub.find('.',pos+1)) {
            auto sobj = link->getSubObject(sub.substr(0,pos+1).c_str());
            if(!sobj || sobj->getDocument()!=link->getDocument()) {
                pos = std::string::npos;
                break;
            }
            if(!inList.count(sobj)) {
                link = sobj;
                sub = sub.substr(pos+1);
                break;
            }
        }
        if(pos == std::string::npos)
            return false;
    }
    if(touched)
        setValues(links,subs);
    return touched;
}

//**************************************************************************
// DocInfo
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

// Key on absolute path.
// Because of possible symbolic links, multiple entry may refer to the same
// file. We used to rely on QFileInfo::canonicalFilePath to resolve it, but
// has now been changed to simply use the absoluteFilePath(), and rely on user
// to be aware of possible duplicated file location. The reason being that
// some user (especially Linux user) use symlink to organize file tree.
using DocInfoMap = std::map<QString, DocInfoPtr>;
DocInfoMap _DocInfoMap;

namespace {

/// The file a link's owner is a document of: its FileName, or the file a
/// version document is of (docs/TransactionLogJournal.md sec 27.20); empty when
/// the owner is not saved.
std::string ownFileOf(const DocumentObject* owner)
{
    if (!owner || !owner->getDocument())
        return {};
    std::string file = owner->getDocument()->FileName.getStrValue();
    FileHistory::splitVersion(file);
    return file;
}

bool isOwnFile(const DocumentObject* owner, const std::string& file)
{
    const std::string own = ownFileOf(owner);
    return !own.empty() && !file.empty()
        && FileHistory::samePath(own, file);
}

} // namespace

class App::DocInfo :
    public std::enable_shared_from_this<App::DocInfo>
{
public:
    using Connection = fastsignals::scoped_connection;
    Connection connFinishRestoreDocument;
    Connection connPendingReloadDocument;
    Connection connDeleteDocument;
    Connection connSaveDocument;
    Connection connDeletedObject;

    DocInfoMap::iterator myPos;
    std::string myPath;
    App::Document *pcDoc{nullptr};
    std::set<PropertyXLink*> links;
    /// For a pinned link's DocInfo (docs/TransactionLogJournal.md sec 27.7), keyed
    /// `<file>@v<num>`: the version, and the file's history, kept open until
    /// the version's document has it.
    int64_t version {0};
    std::shared_ptr<App::FileHistory> history;
    /// For a live link to a branch (sec 27.23), keyed `<file>@<branch>@`:
    /// the branch, whose holder is the document.
    std::string branch;

    /// Whether `doc` is this DocInfo's document: for a branch, the document
    /// holding it, whichever that is -- the file's own or an editable
    /// instance; else the document whose file is this one's.
    bool isDocument(const App::Document* doc) const
    {
        if (!doc)
            return false;
        if (!branch.empty()) {
            auto h = FileHistory::find(myPath);
            if (!h)
                return false;
            auto& core = TransactionLogCore::of(*h);
            LogBranch b;
            return core.store().findBranch(branch, b) && core.holderOf(b.id) == doc;
        }
        QString fullpath(getFullPath());
        return !fullpath.isEmpty() && getFullPath(doc->getFileName()) == fullpath;
    }

    /** Cross-document links made while the owner or the linked document
     * had no file: setValue() delays their DocInfo till Save(), so no
     * DocInfo watches the linked document for them, and closing that
     * document used to leave _pcLink pointing at a deleted object.  They
     * are kept here until a DocInfo takes over or the link lets go.
     */
    static std::set<PropertyXLink*> &untrackedLinks() {
        static std::set<PropertyXLink*> untracked;
        return untracked;
    }

    static void trackUntracked(PropertyXLink *l, bool on) {
        if (!on) {
            untrackedLinks().erase(l);
            return;
        }
        static bool connected;
        if (!connected) {
            connected = true;
            // never disconnected: the set outlives every document
            App::GetApplication().signalDeleteDocument.connect(&DocInfo::slotDeleteUntracked);
        }
        untrackedLinks().insert(l);
    }

    /// slotDeleteDocument for the links no DocInfo holds
    static void slotDeleteUntracked(const App::Document &doc) {
        std::map<App::PropertyLinkBase*,std::vector<App::PropertyXLink*> > parentLinks;
        std::vector<App::PropertyXLink*> going;
        auto &untracked = untrackedLinks();
        for (auto it = untracked.begin(); it != untracked.end();) {
            auto link = *it;
            auto owner = dynamic_cast<DocumentObject*>(link->getContainer());
            if (owner && owner->getDocument() == &doc) {
                // The owner goes with the document, and its link with it --
                // which has to let go of what it links NOW, as
                // slotDeleteDocument() has the links of a DocInfo do: once
                // the document marks its objects as being destroyed, a link
                // leaves its back link alone (resetLink()), and the linked
                // object, in a document that stays, kept the deleted owner
                // in its in list. Whoever read that list next read freed
                // memory: the tree, asking for the group of an object
                // selected after the link's document was closed (dell,
                // 2026-12-05). Unlinked below, outside this walk of the
                // set: unlink() takes the link out of it by itself.
                it = untracked.erase(it);
                going.push_back(link);
                continue;
            }
            if (link->_pcLink && link->_pcLink->getDocument() == &doc) {
                it = untracked.erase(it);
                link->setFlag(PropertyLinkBase::LinkDetached);
                parentLinks[link->parentProp].push_back(link);
                continue;
            }
            ++it;
        }
        for (auto link : going)
            link->unlink();
        for (auto &v : parentLinks) {
            if (v.first) {
                v.first->setFlag(PropertyLinkBase::LinkDetached);
                v.first->aboutToSetValue();
            }
            for (auto l : v.second) {
                // detach() without the DocInfo: the object name stays
                l->aboutToSetValue();
                l->resetLink();
                l->updateElementReference(nullptr);
                l->hasSetValue();
            }
            if (v.first) {
                v.first->hasSetValue();
                v.first->setFlag(PropertyLinkBase::LinkDetached, false);
            }
        }
    }

    struct PathInfo {
        QDir dir;
        QString postfix;
    };

    static QString resolvePath(const QString &path, QFileInfo docPath)
    {
        std::set<QString> visited;
        std::vector<PathInfo> pendings;
        QDir docDir(docPath.dir());
        pendings.push_back({docDir, QString()});
        visited.insert(docPath.path());

        // Handle the case where the owner document is a symlink
        while (true) {
            QString target = docPath.symLinkTarget();
            if (target.isEmpty() || !visited.insert(target).second)
                break;
            docPath = QFileInfo(target);
            docDir = docPath.dir();
            pendings.push_back({docDir, QString()});
        }

        for (size_t i=0; i<pendings.size(); ) {
            // Make copy instead of reference to the entry as we may push back
            // new entries later which invalidates the reference.
            PathInfo entry = pendings[i];
            QDir dir(entry.dir.absoluteFilePath(entry.postfix));
            QString testPath = QDir::cleanPath(dir.filePath(path));
            if (QFileInfo(testPath).exists())
                return testPath;
            // Check symlink in upper directory
            while (true) {
                QFileInfo currentPath(QDir::cleanPath(entry.dir.path()));
                if (testPath.startsWith(currentPath.filePath() + QStringLiteral("/"))) {
                    // We are working from the bottom up. And here means the
                    // link path does not refer to any upper directory. So
                    // we're done with this path.
                    ++i;
                    break;
                }
                QString target = QDir::cleanPath(currentPath.symLinkTarget());
                QString postfix = entry.postfix;
                if (postfix.isEmpty())
                    entry.postfix = entry.dir.dirName();
                else
                    entry.postfix = QDir(entry.dir.dirName()).filePath(postfix);
                entry.dir.cdUp();
                if (!target.isEmpty()) {
                    if (!postfix.isEmpty()) {
                        target = QDir(target).absoluteFilePath(postfix);
                    }
                    if (visited.insert(target).second) {
                        // Symlink found. Push back for processing later. We'll
                        // try to first finish searching through the current
                        // hierarchy.
                        pendings.push_back({QDir(target), QString()});
                    }
                }
                if (entry.dir.isRoot()) {
                    ++i;
                    break;
                }
            }
        }
        return QString();
    }

    /// How often `way` goes up from the folder it starts in; one that is no
    /// way from there at all, to another drive, goes further than any
    static int climbs(const QString& way)
    {
        if (!QFileInfo(way).isRelative())
            return std::numeric_limits<int>::max();
        int up = 0;
        for (const QString& name : way.split(QLatin1Char('/'))) {
            if (name != QStringLiteral(".."))
                break;
            ++up;
        }
        return up;
    }

    /// The way from `folder` to the file `path`. It is made from the text of
    /// the two, and where they are spelled apart -- one through a link to a
    /// folder the other is reached without -- it goes up to where the
    /// spellings part and down by the other one: the names of folders of this
    /// computer in the document, and the file not found once they are copied
    /// to another. So a folder above the file that is `folder`, or above it,
    /// by another spelling is taken for that one, and the way goes from there
    /// (register 1095). It is taken where it climbs less and leads to the file
    /// from the folder as that is spelled. Below that folder the way stays as
    /// it was given: a link there may be one its user turns elsewhere, for
    /// the documents to follow. The disk is asked only for a way that climbs
    static QString wayFrom(const QDir& folder, const QString& path)
    {
        const QString way = QDir::cleanPath(folder.relativeFilePath(path));
        const int up = climbs(way);
        if (up == 0)
            return way;
        auto real = [](const QString& dir) {
            return QString::fromUtf8(
                FileHistory::canonicalPath(dir.toUtf8().constData()).c_str());
        };
        const QString own = real(folder.absolutePath());
        const QFileInfo file(path);
        QString rest = file.fileName();
        QString at = file.absolutePath();
        // The root, of a drive or a share, is the folder that is its own parent
        for (QString next; (next = QFileInfo(at).absolutePath()) != at; at = next) {
            const QString above = real(at);
            if (own == above || own.startsWith(above + QLatin1Char('/'))) {
                const QString other =
                    QDir::cleanPath(QDir(own).relativeFilePath(QDir(above).filePath(rest)));
                const QString there = QDir::cleanPath(folder.absoluteFilePath(other));
                if (climbs(other) < up
                    && FileHistory::samePath(there.toUtf8().constData(),
                                             path.toUtf8().constData()))
                    return other;
                break;
            }
            rest = QFileInfo(at).fileName() + QLatin1Char('/') + rest;
        }
        return way;
    }

    static std::string getDocPath(const char *filename,
                                  App::Document *pDoc,
                                  PropertyXLink::PathResolveMode mode,
                                  QString *fullPath = nullptr)
    {
        return getDocPathFrom(filename, pDoc->getFileName(), mode, fullPath);
    }

    /// getDocPath() of a document whose file is `docPath`, saved or not: the
    /// one place that says how a link's file is written
    static std::string getDocPathFrom(const char *filename,
                                      const char *docPath,
                                      PropertyXLink::PathResolveMode mode,
                                      QString *fullPath = nullptr)
    {
        bool absolute;
        // The path could be an URI, in that case
        // TODO: build a far much more resilient approach to test for an URI
        QString path = QString::fromUtf8(filename);
        if (path.startsWith(QStringLiteral("https://"))) {
            // We do have an URI
            if (fullPath)
                *fullPath = path;
            return filename;
        }

        // Check if filename is absolute path
        path = QDir::cleanPath(path);
        QFileInfo fileInfo(path);
        if((absolute = fileInfo.isAbsolute())) {
            if(fullPath)
                *fullPath = path;
            if(mode == PropertyXLink::PathResolveMode::Absolute)
                return path.toUtf8().constData();
            else if (mode == PropertyXLink::PathResolveMode::Canonical)
                return QFileInfo(path).canonicalFilePath().toUtf8().constData();
        }

        if(!docPath || *docPath==0) {
            // An owner not saved yet keeps the full path; its Save writes it
            // in the link's mode (PropertyXLink::Save).
            if (absolute)
                return path.toUtf8().constData();
            THROWM(Base::RuntimeError, "Owner document not saved")
        }

        QFileInfo docInfo(QString::fromUtf8(docPath));
        QDir docDir(docInfo.absoluteDir());

        if (!absolute) {
            if (mode == PropertyXLink::PathResolveMode::Relative) {
                if (fullPath)
                    *fullPath = docDir.absoluteFilePath(path);
                return path.toUtf8().constData();
            } else if (mode == PropertyXLink::PathResolveMode::RelativeCanonical) {
                if (fullPath)
                    *fullPath = QFileInfo(docDir.canonicalPath(), path).filePath();
                return path.toUtf8().constData();
            }
            // Since the given pass is relative, we'll dynamically resolve to
            // absolute path here, regardless if the mode is either Dynamic,
            // Absolute, or Canonical
            QString resolved = resolvePath(path, docInfo);
            if (resolved.isEmpty()) {
                // Cannot find the document, fallback to Absolute
                resolved = docDir.absoluteFilePath(path);
            }
            if (fullPath)
                *fullPath = resolved;
            if (mode == PropertyXLink::PathResolveMode::Dynamic)
                return path.toUtf8().constData();
            path = resolved;
        }

        if (mode == PropertyXLink::PathResolveMode::Absolute) {
            return path.toUtf8().constData();
        } else if (mode == PropertyXLink::PathResolveMode::Canonical) {
            return QFileInfo(path).canonicalFilePath().toUtf8().constData();
        } else if (mode == PropertyXLink::PathResolveMode::Relative) {
            return wayFrom(docDir, path).toUtf8().constData();
        } else if (mode == PropertyXLink::PathResolveMode::RelativeCanonical) {
            return wayFrom(QDir(docDir.canonicalPath()), path).toUtf8().constData();
        }

        // Here we are converting absolute path to dynamic resolving relative
        // path. It is possible to resolve to many different relative paths if
        // there is any symlink in the path of the owner document. To simplify
        // things a bit, we only consider two possible paths, the current and
        // the cannoical path, with the following criteria,
        //
        // a) choose the path that can resolve to a relative path, if the other
        //    cannot,
        // b) If both can, then Prefer the current path, because otherwise,
        //    loading the owner document from the same path may resolve to a
        //    different path due to the search order in resolvePath().
        //
        // Where the two folders are spelled apart, wayFrom() has a word first.
        path = wayFrom(docDir, path);
        if (!QFileInfo(path).isRelative()) {
            QString altPath = QDir::cleanPath(
                    QDir(docDir.canonicalPath()).relativeFilePath(path));
            if (QFileInfo(altPath).isRelative()) {
                path = altPath;
            }
        }
        return path.toUtf8().constData();
    }

    /// The file `l` names by the way it has from the folder of `ownerFile`,
    /// said from the folder of `to` in the link's own mode (register 1069):
    /// what the link had where it names no file by a path, or its owner's own
    static std::string pathFromElsewhere(const PropertyXLink* l, const char* ownerFile,
                                         const char* to, int apart = -1)
    {
        const std::string& path = l->filePath;
        if (path.empty() || l->_selfFile || !ownerFile || !*ownerFile || !to || !*to)
            return path;
        return wayFromElsewhere(path, ownerFile, to, l->getPathResolveMode(), apart);
    }

    /// Whether the files `ownerFile` and `to` are in one folder that is
    /// spelled two ways -- through a link to it, by a short name (register
    /// 1069). The disk is asked only where the two spellings differ
    static bool spelledApart(const char* ownerFile, const char* to)
    {
        if (!ownerFile || !*ownerFile || !to || !*to)
            return false;
        const QString a =
            QDir::cleanPath(QFileInfo(QString::fromUtf8(ownerFile)).absoluteDir().path());
        const QString b = QDir::cleanPath(QFileInfo(QString::fromUtf8(to)).absoluteDir().path());
        return a != b && FileHistory::samePath(a.toUtf8().constData(), b.toUtf8().constData());
    }

    /// The way `path` from the folder of `ownerFile`, said from the folder of
    /// `to` in `mode`: the one rule of pathFromElsewhere() and of what the
    /// history says after a Save As (App::linkPathMoved())
    /// `apart` is spelledApart() of the two where the caller asked it once
    /// for many links; below zero it is asked here
    static std::string wayFromElsewhere(const std::string& path, const char* ownerFile,
                                        const char* to, PropertyXLink::PathResolveMode mode,
                                        int apart = -1)
    {
        try {
            // Into the folder it is in, spelled another way this time, the way
            // stays what it is. It is made from the text of the two folders,
            // and would go up to where the spellings part and down by the
            // other one: the names of the folders in the document, and the
            // file not found once the folder is copied to another computer.
            // What does not climb out of the folder leads to the same place
            // from either spelling, whether its file is there or not
            const bool spelled = apart < 0 ? spelledApart(ownerFile, to) : apart != 0;
            const QString way = QDir::cleanPath(QString::fromUtf8(path.c_str()));
            const bool climbs = way == QStringLiteral("..")
                || way.startsWith(QStringLiteral("../"));
            if (spelled && !climbs)
                return path;
            QString full;
            getDocPathFrom(path.c_str(), ownerFile, mode, &full);
            if (full.isEmpty() || full.startsWith(QStringLiteral("https://")))
                return path;
            full = QDir::cleanPath(full);
            if (spelled) {
                // A way that climbs above the link its folder is reached by
                // leads elsewhere from the other spelling: it stays where it
                // leads to the same file, and where no file is there to tell
                if (!QFileInfo::exists(full))
                    return path;
                QString there;
                getDocPathFrom(path.c_str(), to, mode, &there);
                if (!there.isEmpty()
                    && FileHistory::samePath(full.toUtf8().constData(),
                                             QDir::cleanPath(there).toUtf8().constData()))
                    return path;
            }
            return getDocPathFrom(full.toUtf8().constData(), to, mode);
        }
        catch (const Base::Exception&) {
            return path;
        }
    }

    /// linksFollowOwnerFile()
    static LinkWays followOwnerFile(const App::Document& doc, const std::string& was)
    {
        LinkWays changed;
        std::set<PropertyXLink*> seen;
        // Asked of the disk once for the save, not for each link
        const int apart = spelledApart(was.c_str(), doc.getFileName()) ? 1 : 0;
        for (auto& v : _DocInfoMap) {
            for (auto link : v.second->links) {
                if (!seen.insert(link).second)
                    continue;
                auto owner = Base::freecad_dynamic_cast<DocumentObject>(link->getContainer());
                if (!owner || owner->getDocument() != &doc)
                    continue;
                const std::string now =
                    pathFromElsewhere(link, was.c_str(), doc.getFileName(), apart);
                if (now == link->filePath)
                    continue;
                changed.emplace_back(link, link->filePath);
                link->filePath = now;
            }
        }
        return changed;
    }

    static void waysAsBefore(const LinkWays& ways)
    {
        // One that is gone since is in no list
        std::set<PropertyXLink*> there;
        for (auto& v : _DocInfoMap)
            there.insert(v.second->links.begin(), v.second->links.end());
        for (auto& v : ways) {
            if (there.count(v.first))
                v.first->filePath = v.second;
        }
    }

    static bool takesLibraryForm(const PropertyXLink* l)
    {
        // Absolute and Canonical are a user's choice of an absolute path
        // (docs/LibraryPaths.md Q6).
        auto mode = l->getPathResolveMode();
        return mode != PropertyXLink::PathResolveMode::Absolute
            && mode != PropertyXLink::PathResolveMode::Canonical;
    }

    /** Work out `l`'s library form for the file at `fullPath`
     * (docs/LibraryPaths.md 3.4); whether it is a library link.
     */
    static bool updateLibraryForm(PropertyXLink* l, App::Document* doc, const QString& fullPath)
    {
        if (fullPath.isEmpty() || fullPath.startsWith(QStringLiteral("https://"))
                || !takesLibraryForm(l)) {
            l->clearLibraryForm();
            return false;
        }
        const std::string full = fullPath.toUtf8().constData();
        // Restored, and found nowhere: kept for a machine that has it.
        if (!l->_libName.empty() && l->_libFolder.empty() && !QFileInfo(fullPath).exists())
            return false;
        if (!l->_libName.empty()) {
            // Resolved through its folder: a restore, a remap, a paste.
            if (!l->_libFolder.empty()
                    && LibraryPaths::samePath(l->_libFolder + "/" + l->_libFile, full)) {
                noteFolder(l, doc);
                return true;
            }
            // Through its old path, to a file still at its place under the
            // library: the library moved with the document (3.6 step 3).
            if (l->_libFolder.empty()) {
                const std::string norm = LibraryPaths::normalize(full);
                const std::string tail = "/" + l->_libFile;
                if (norm.size() > tail.size()
                        && norm.compare(norm.size() - tail.size(), tail.size(), tail) == 0) {
                    l->_libFolder = norm.substr(0, norm.size() - tail.size());
                    noteFolder(l, doc);
                    return true;
                }
            }
        }
        auto owner = Base::freecad_dynamic_cast<DocumentObject>(l->getContainer());
        LibraryPaths::Match m;
        if (LibraryPaths::match(full,
                                doc ? doc->LibraryPaths.getValues() : LibraryPaths::Map(),
                                LibraryPaths::getSystem(),
                                ownFileOf(owner),
                                m)) {
            if (m.renamed)
                FC_WARN(l->getFullName() << ": library '" << m.name << "' is " << m.folder
                        << ", which the settings name otherwise; the document names that "
                        "name another folder");
            l->setLibraryForm(m.name, m.file, m.folder);
            noteFolder(l, doc);
            return true;
        }
        l->clearLibraryForm();
        return false;
    }

    /// The document's map takes the folder `l` resolved through.
    static void noteFolder(PropertyXLink* l, App::Document* doc)
    {
        if (!doc || l->_libFolder.empty())
            return;
        const auto& map = doc->LibraryPaths.getValues();
        auto it = map.find(l->_libName);
        if (it != map.end() && LibraryPaths::samePath(it->second, l->_libFolder))
            return;
        if (it == map.end() || !doc->testStatus(App::Document::Restoring)) {
            // Settled at the end of a restore otherwise: links read later may
            // still resolve through the folder the document names.
            LibraryPaths::settle(*doc, false, l);
        }
    }

    /// Whether `filename`, the file of a document a link is set to, is in a
    /// library: the link then needs no saved owner (3.8).
    static bool isLibraryTarget(const PropertyXLink* l, App::Document* doc, const char* filename)
    {
        if (!filename || !*filename || !takesLibraryForm(l))
            return false;
        std::string plain(filename);
        FileHistory::NameParts parts;
        if (FileHistory::parseName(plain, parts))
            plain = parts.file;
        if (!QFileInfo(QString::fromUtf8(plain.c_str())).isAbsolute())
            return false;
        LibraryPaths::Match m;
        return LibraryPaths::match(LibraryPaths::normalize(plain),
                                   doc ? doc->LibraryPaths.getValues() : LibraryPaths::Map(),
                                   LibraryPaths::getSystem(),
                                   std::string(),
                                   m);
    }

    /// `l` to the same object of the file at `path` (3.7), a change of its value.
    static void relink(PropertyXLink* l, const std::string& path, const std::string& folder)
    {
        auto parent = l->parentProp;
        if (parent)
            parent->aboutToSetValue();
        l->_libFolder = folder;
        std::string name = l->objectName;
        auto subs = l->_SubList;
        auto shadows = l->_ShadowSubList;
        l->setValue(std::string(path), std::move(name), std::move(subs), std::move(shadows));
        if (parent)
            parent->hasSetValue();
    }

    static DocInfoPtr get(const char *filename,
            App::Document *pDoc,PropertyXLink *l, const char *objName)
    {
        // A version document is named `<file>@v<num>` (docs/TransactionLogJournal.md
        // sec 27.7): a link to it is pinned to that version, and the path it
        // keeps is the file's.
        std::string plain(filename ? filename : "");
        FileHistory::NameParts parts;
        const bool named = FileHistory::parseName(plain, parts);
        if (named)
            plain = parts.file;
        l->_selfFile = isOwnFile(Base::freecad_dynamic_cast<DocumentObject>(l->getContainer()),
                                 plain);
        if (named) {
            plain = parts.file;
            if (parts.branch.empty()) {
                if (l->_pinVersion != parts.version) {
                    l->_pinVersion = parts.version;
                    l->_pinUuid.clear();
                }
                l->_liveBranch.clear();
            }
            else {
                // An editable instance, or a branch's tip: a live link to the
                // branch, never a pin -- pinning is the user's act (27.23).
                l->_liveBranch = parts.branch;
                l->_pinVersion = 0;
                l->_pinUuid.clear();
            }
        }
        QString fullPath;
        const char* ownerPath = pDoc->getFileName();
        const QString given = QDir::cleanPath(QString::fromUtf8(plain.c_str()));
        if ((!ownerPath || !*ownerPath) && QFileInfo(given).isAbsolute()
                && updateLibraryForm(l, pDoc, given)) {
            // An owner not saved yet holds a library link (docs/LibraryPaths.md
            // 3.8): the old path is the full one till the owner has a file.
            fullPath = given;
            l->filePath = given.toUtf8().constData();
        }
        else {
            l->filePath = getDocPath(plain.c_str(),pDoc,l->getPathResolveMode(),&fullPath);
            updateLibraryForm(l, pDoc, fullPath);
        }

        FC_LOG("finding doc " << filename);

        // Pinned: resolved to the version when it can be found, else to the
        // file as an unpinned link is, with a warning (27.5 ruling 2); the
        // pin stays for the next open.
        QString key = fullPath;
        std::shared_ptr<FileHistory> history;
        l->_pinFellBack = false;
        if (l->_pinVersion > 0 && !fullPath.startsWith(QStringLiteral("https://"))) {
            std::string reason;
            const std::string path = fullPath.toUtf8().constData();
            if (FileHistory::findVersion(path, l->_pinVersion, l->_pinUuid, history, reason)) {
                key += QStringLiteral("@v") + QString::number(l->_pinVersion);
                if (l->_pinUuid.empty()) {
                    LogVersion version;
                    if (TransactionLogCore::of(*history).store().getVersion(l->_pinVersion, version))
                        l->_pinUuid = version.uuid;
                }
            }
            else {
                l->_pinFellBack = true;
                history.reset();
                static std::set<std::string> warned;
                if (warned.insert(path + "@v" + std::to_string(l->_pinVersion)).second)
                    FC_WARN("link " << l->getFullName() << " is pinned to version "
                            << l->_pinVersion << " of " << path << ", which cannot be opened ("
                            << reason << "): it shows the file");
            }
        }
        else if (!l->_liveBranch.empty() && !fullPath.startsWith(QStringLiteral("https://"))) {
            key += QStringLiteral("@") + QString::fromUtf8(l->_liveBranch.c_str())
                + QStringLiteral("@");
        }

        auto it = _DocInfoMap.find(key);
        DocInfoPtr info;
        if(it != _DocInfoMap.end()) {
            info = it->second;
            if(!info->pcDoc) {
                if (l->testFlag(PropertyLinkBase::LinkSilentRestore) || QFileInfo(fullPath).exists()) {
                    if (auto doc = App::GetApplication().addPendingDocument(
                                key.toUtf8().constData(),
                                objName,
                                l->testFlag(PropertyLinkBase::LinkAllowPartial))) {
                            info->attach(doc);
                    }
                }
            }
            else if (objName && *objName
                     && info->pcDoc->testStatus(App::Document::PartialDoc)) {
                // A version read in part for other links (TransactionLog sec
                // 35 L8), without this one's object: read again, with it. And
                // a file, while documents are opened, as init() has it for the
                // first link into one (register 1389)
                const bool version = info->pcDoc->testStatus(App::Document::VersionDoc);
                auto obj = info->pcDoc->getObject(objName);
                if ((!obj || obj->testStatus(App::PartialObject))
                        && (version || App::GetApplication().isRestoring()))
                    App::GetApplication().addPendingDocument(
                        info->pcDoc->FileName.getValue(), objName,
                        !version && l->testFlag(PropertyLinkBase::LinkAllowPartial));
            }
        } else {
            info = std::make_shared<DocInfo>();
            info->history = history;
            info->version = key == fullPath || l->_pinVersion <= 0 ? 0 : l->_pinVersion;
            if (key != fullPath && !info->version)
                info->branch = l->_liveBranch;
            auto ret = _DocInfoMap.insert(std::make_pair(key,info));
            info->init(ret.first,objName,l);
        }

        if(info->pcDoc) {
            // make sure to attach only external object
            auto owner = Base::freecad_dynamic_cast<DocumentObject>(l->getContainer());
            if(owner && owner->getDocument() == info->pcDoc)
                return info;
        }

        info->links.insert(l);
        return info;
    }

    static QString getFullPath(const char *p) {
        QString path = QString::fromUtf8(p);
        if (path.isEmpty())
            return path;

        if (path.startsWith(QStringLiteral("https://")))
            return path;
        else {
            return QFileInfo(path).absoluteFilePath();
        }
    }

    QString getFullPath() const {
        QString path = myPos->first;
        if (path.startsWith(QStringLiteral("https://")))
            return path;
        else {
            return QFileInfo(myPos->first).absoluteFilePath();
        }
    }

    const char *filePath() const {
        return myPath.c_str();
    }

    void deinit() {
        FC_LOG("deinit " << (pcDoc?pcDoc->getName():filePath()));
        assert(links.empty());
        // The last pin of a version opened for pins lets go (sec 27.30).
        App::Document* released = version && pcDoc
                && pcDoc->testStatus(App::Document::FrozenVersion)
                && pcDoc->testStatus(App::Document::OpenedForPin)
                && !App::GetApplication().isClosingAll()
            ? pcDoc : nullptr;
        connFinishRestoreDocument.disconnect();
        connPendingReloadDocument.disconnect();
        connDeleteDocument.disconnect();
        connSaveDocument.disconnect();
        connDeletedObject.disconnect();

        auto me = shared_from_this();
        _DocInfoMap.erase(myPos);
        myPos = _DocInfoMap.end();
        myPath.clear();
        pcDoc = nullptr;
        if (released) {
            // Closed later, when the operation that let go has ended (sec
            // 27.38), unless the Gui handles the signal.
            App::GetApplication().noteReleasedVersion(*released);
            released->signalPinsReleased(*released);
        }
    }

    void init(DocInfoMap::iterator pos, const char *objName, PropertyXLink *l) {
        myPos = pos;
        myPath = myPos->first.toUtf8().constData();
        // A version's key is `<file>@v<num>`; the path is the file's.
        FileHistory::splitVersion(myPath);
        App::Application &app = App::GetApplication();
        //NOLINTBEGIN
        connFinishRestoreDocument = app.signalFinishRestoreDocument.connect(
            std::bind(&DocInfo::slotFinishRestoreDocument,this,sp::_1));
        connPendingReloadDocument = app.signalPendingReloadDocument.connect(
            std::bind(&DocInfo::slotFinishRestoreDocument,this,sp::_1));
        connDeleteDocument = app.signalDeleteDocument.connect(
            std::bind(&DocInfo::slotDeleteDocument,this,sp::_1));
        connSaveDocument = app.signalSaveDocument.connect(
            std::bind(&DocInfo::slotSaveDocument,this,sp::_1));
        //NOLINTEND

        QString fullpath(getFullPath());
        if(fullpath.isEmpty())
            FC_ERR("document not found " << filePath());
        else {
            for(App::Document *doc : App::GetApplication().getDocuments()) {
                if(isDocument(doc)) {
                    if(doc->testStatus(App::Document::PartialDoc) && !doc->getObject(objName))
                        break;
                    attach(doc);
                    return;
                }
            }
            // The same file open under another spelling -- through a folder
            // link, as macOS's /var is /private/var -- is that document, not
            // a second one opened beside it. The key stays the spelling the
            // link asked by (the comment on _DocInfoMap): only a file that is
            // physically one is taken for one.
            if (myPos->first == fullpath && !l->_selfFile) {
                if (auto doc = app.getDocumentByPath(fullpath.toUtf8().constData(),
                        App::Application::PathMatchMode::MatchCanonical)) {
                    if (!doc->testStatus(App::Document::VersionDoc)
                            && !(doc->testStatus(App::Document::PartialDoc)
                                 && !doc->getObject(objName))) {
                        attach(doc);
                        return;
                    }
                }
            }
            // An import's link to a file that is not there is broken, as at
            // an open (TransactionLog sec 35 L1), not a stop.
            if ((l->testFlag(PropertyLinkBase::LinkSilentRestore)
                        || PropertyXLink::ImportPaths::covering(*l))
                    && !QFileInfo(QString::fromUtf8(myPath.c_str())).exists()) {
                FC_LOG("document file does not exists: " << filePath());
                return;
            }
            FC_LOG("document pending " << filePath());
            if (auto doc = app.addPendingDocument(fullpath.toUtf8().constData(),objName,
                    l->testFlag(PropertyLinkBase::LinkAllowPartial))) {
                attach(doc);
            }
        }
    }

    void attach(Document *doc) {
        assert(!pcDoc);
        pcDoc = doc;
        FC_LOG("attaching " << doc->getName() << ", " << doc->getFileName());
        std::map<App::PropertyLinkBase*,std::vector<App::PropertyXLink*> > parentLinks;
        // Found again, a link is what its own file has, unless what it finds is
        // of another time: no edit then, but what was made without it is out of
        // date (WriteCause::LinkedFile)
        const auto isAsSaved = [doc](const PropertyXLink* link) {
            return link->stamp == doc->LastModifiedDate.getValue();
        };
        for(auto it=links.begin(),itNext=it;it!=links.end();it=itNext) {
            ++itNext;
            auto link = *it;
            if(link->_pcLink)
                continue;
            if(link->parentProp) {
                parentLinks[link->parentProp].push_back(link);
                continue;
            }
            auto obj = doc->getObject(link->objectName.c_str());
            if(obj) {
                std::optional<WriteScope> found;
                if (isAsSaved(link))
                    found.emplace(WriteCause::LinkedFile);
                link->restoreLink(obj);
            }
            else if (doc->testStatus(App::Document::PartialDoc)) {
                App::GetApplication().addPendingDocument(
                        doc->FileName.getValue(),
                        link->objectName.c_str(),
                        false);
                FC_WARN("reloading partial document '" << doc->FileName.getValue()
                        << "' due to object " << link->objectName);
            } else
                FC_WARN("object '" << link->objectName << "' not found in document '"
                        << doc->getName() << "'");
        }
        for(auto &v : parentLinks) {
            std::optional<WriteScope> found;
            if (std::all_of(v.second.begin(), v.second.end(), isAsSaved))
                found.emplace(WriteCause::LinkedFile);
            v.first->setFlag(PropertyLinkBase::LinkRestoring);
            v.first->aboutToSetValue();
            for(auto link : v.second) {
                auto obj = doc->getObject(link->objectName.c_str());
                if(obj)
                    link->restoreLink(obj);
                else if (doc->testStatus(App::Document::PartialDoc)) {
                    App::GetApplication().addPendingDocument(
                            doc->FileName.getValue(),
                            link->objectName.c_str(),
                            false);
                    FC_WARN("reloading partial document '" << doc->FileName.getValue()
                            << "' due to object " << link->objectName);
                } else
                    FC_WARN("object '" << link->objectName << "' not found in document '"
                            << doc->getName() << "'");
            }
            v.first->hasSetValue();
            v.first->setFlag(PropertyLinkBase::LinkRestoring,false);
        }
    }

    void remove(PropertyXLink *l) {
        auto it = links.find(l);
        if(it != links.end()) {
            links.erase(it);
            if(links.empty())
                deinit();
        }
    }

    static void restoreDocument(const App::Document &doc) {
        auto it = _DocInfoMap.find(getFullPath(doc.FileName.getValue()));
        if(it!=_DocInfoMap.end())
            it->second->slotFinishRestoreDocument(doc);
        // Links that wait for the same file by another path to it, as init()
        // gives them the document when it is open already (register 1389)
        if (!doc.testStatus(App::Document::VersionDoc)) {
            std::vector<DocInfoPtr> waiting;
            for (auto& v : _DocInfoMap) {
                if (v.second && !v.second->pcDoc && !v.second->version
                        && v.second->branch.empty() && !v.second->links.empty()
                        && std::none_of(v.second->links.begin(), v.second->links.end(),
                                        [](const PropertyXLink* l) { return l->_selfFile; })
                        && FileHistory::samePath(v.second->myPath, doc.FileName.getValue()))
                    waiting.push_back(v.second);
            }
            for (auto& info : waiting) {
                if (!info->pcDoc)
                    info->attach(const_cast<App::Document*>(&doc));
            }
        }
        // A branch's DocInfo is keyed by the branch, not by any document's
        // name: whichever document holds the branch (sec 27.23).
        std::vector<DocInfoPtr> branches;
        for (auto& v : _DocInfoMap) {
            if (v.second && !v.second->branch.empty() && !v.second->pcDoc)
                branches.push_back(v.second);
        }
        for (auto& info : branches)
            info->slotFinishRestoreDocument(doc);
    }

    void slotFinishRestoreDocument(const App::Document &doc) {
        if(pcDoc)
            return;
        if(isDocument(&doc))
            attach(const_cast<App::Document*>(&doc));
    }

    void slotSaveDocument(const App::Document &doc) {
        if(!pcDoc) {
            slotFinishRestoreDocument(doc);
            return;
        }
        if(&doc!=pcDoc)
            return;

        // A version's or a branch's DocInfo is keyed by what it names, not by
        // the document's name, which a save of a branch's holder moves (sec
        // 27.23): nothing to rekey, only the stamp to pass on.
        QFileInfo info(myPos->first);
        if (version || !branch.empty())
            info = QFileInfo(getFullPath(doc.getFileName()));
        QString path(info.absoluteFilePath());
        const char *filename = doc.getFileName();
        QString docPath(getFullPath(filename));

        // A document this was given by the file it physically is (init) is
        // spelt otherwise, and saving it in place moves nothing
        const bool samePhysical = !path.isEmpty() && path != docPath
            && !QFileInfo(path).canonicalFilePath().isEmpty()
            && QFileInfo(path).canonicalFilePath() == QFileInfo(docPath).canonicalFilePath();
        if(path.isEmpty() || (path!=docPath && !samePhysical)) {
            FC_LOG("document '" << doc.getName() << "' path changed");
            auto me = shared_from_this();
            auto ret = _DocInfoMap.insert(std::make_pair(docPath,me));
            if(!ret.second) {
                // is that even possible?
                FC_WARN("document '" << doc.getName() << "' path exists, detach");
                slotDeleteDocument(doc);
                return;
            }
            _DocInfoMap.erase(myPos);
            myPos = ret.first;

            std::set<PropertyXLink *> tmp;
            tmp.swap(links);
            for(auto link : tmp) {
                auto owner = static_cast<DocumentObject*>(link->getContainer());
                link->filePath.clear();
                // adjust file path for each PropertyXLink
                DocInfo::get(filename,owner->getDocument(),link,link->objectName.c_str());
            }
        }

        // time stamp changed, touch the linking document.
        std::set<Document*> docs;
        for(auto link : links) {
            auto owner = static_cast<DocumentObject*>(link->getContainer());
            auto linkdoc = owner->getDocument();
            // What the link saves -- the file's path and stamp -- moved
            // with no change of its own: a folder save writes the owner
            // again rather than keep its file (TransactionLog sec 38.21 F2).
            if (linkdoc)
                linkdoc->noteSavedChange(owner);
            auto ret = docs.insert(linkdoc);
            if(ret.second) {
                // This will signal the Gui::Document to call setModified();
                FC_LOG("touch document " << linkdoc->getName() 
                        << " on time stamp change of " << link->getFullName());
                linkdoc->Comment.touch();
            }
        }
    }

    void slotDeleteDocument(const App::Document &doc) {
        for(auto it=links.begin(),itNext=it;it!=links.end();it=itNext) {
            ++itNext;
            auto link = *it;
            auto obj = dynamic_cast<DocumentObject*>(link->getContainer());
            if(obj && obj->getDocument() == &doc) {
                links.erase(it);
                // must call unlink here, so that PropertyLink::resetLink can
                // remove back link before the owner object is marked as being
                // destroyed
                link->unlink();
            }
        }
        if(links.empty()) {
            deinit();
            return;
        }
        if(pcDoc!=&doc)
            return;
        // A link whose file is closed names what it named, and is saved so: no
        // edit of the document it is in (register 1400)
        const WriteScope apart(WriteCause::LinkedFile);
        std::map<App::PropertyLinkBase*,std::vector<App::PropertyXLink*> > parentLinks;
        for(auto link : links) {
            link->setFlag(PropertyLinkBase::LinkDetached);
            if(link->parentProp)
                parentLinks[link->parentProp].push_back(link);
            else
                parentLinks[nullptr].push_back(link);
        }
        for(auto &v : parentLinks) {
            if(v.first) {
                v.first->setFlag(PropertyLinkBase::LinkDetached);
                v.first->aboutToSetValue();
            }
            for(auto l : v.second)
                l->detach();
            if(v.first) {
                v.first->hasSetValue();
                v.first->setFlag(PropertyLinkBase::LinkDetached,false);
            }
        }
        pcDoc = nullptr;
    }

    bool hasXLink(const App::Document *doc) const{
        for(auto link : links) {
            auto obj = dynamic_cast<DocumentObject*>(link->getContainer());
            if(obj && obj->getDocument() == doc)
                return true;
        }
        return false;
    }

#define CATCH_ON_BREAK_LINK(_prop) \
    catch (Base::Exception &e) {\
        e.ReportException();\
        FC_ERR("Exception on breaking link property " << _prop->getFullName());\
    } catch (std::exception &e) {\
        FC_ERR("Exception on breaking link property " << _prop->getFullName() << ": " << e.what());\
    } catch (...) {\
        FC_ERR("Exception on breaking link property " << _prop->getFullName());\
    }

    static void breakLinks(App::DocumentObject *obj, bool clear) {
        auto doc = obj->getDocument();
        for(auto itD=_DocInfoMap.begin(),itDNext=itD;itD!=_DocInfoMap.end();itD=itDNext) {
            ++itDNext;
            auto docInfo = itD->second;
            if(docInfo->pcDoc != doc)
                continue;
            auto &links = docInfo->links;
            std::set<PropertyLinkBase*> parentLinks;
            for(auto it=links.begin(),itNext=it;it!=links.end();it=itNext) {
                ++itNext;
                auto link = *it;
                if(link->_pcLink!=obj && !(clear && link->getContainer()==obj))
                    continue;
                if(link->parentProp)
                    parentLinks.insert(link->parentProp);
                else {
                    try {
                        link->breakLink(obj,clear);
                    } CATCH_ON_BREAK_LINK(link);
                }
            }
            for(auto link : parentLinks) {
                try {
                    link->breakLink(obj,clear);
                } CATCH_ON_BREAK_LINK(link);
            }
        }
        breakUntracked(obj, clear);
    }

    /// breakLinks() for the links no DocInfo holds: one made before either
    /// document had a file kept the deleted object (register 1166)
    static void breakUntracked(App::DocumentObject *obj, bool clear) {
        std::vector<PropertyXLink*> going;
        // each with one of its links, to know it is still there by
        std::map<PropertyLinkBase*, PropertyXLink*> parentLinks;
        for (auto link : untrackedLinks()) {
            if (link->_pcLink != obj && !(clear && link->getContainer() == obj))
                continue;
            if (link->parentProp)
                parentLinks.emplace(link->parentProp, link);
            else
                going.push_back(link);
        }
        for (auto link : going) {
            // breaking one may have taken another with it
            if (!untrackedLinks().count(link))
                continue;
            try {
                link->breakLink(obj, clear);
            } CATCH_ON_BREAK_LINK(link);
        }
        for (auto& [link, child] : parentLinks) {
            if (!untrackedLinks().count(child))
                continue;
            try {
                link->breakLink(obj, clear);
            } CATCH_ON_BREAK_LINK(link);
        }
    }
};

void PropertyLinkBase::breakLinks(App::DocumentObject *link,
        const std::vector<App::DocumentObject*> &objs, bool clear)
{
    std::vector<Property*> props;
    for(auto obj : objs) {
        props.clear();
        obj->getPropertyList(props);
        for(auto prop : props) {
            auto linkProp = Base::freecad_dynamic_cast<PropertyLinkBase>(prop);
            if(linkProp) {
                try {
                    linkProp->breakLink(link,clear);
                } CATCH_ON_BREAK_LINK(linkProp);
            }
        }
    }
    DocInfo::breakLinks(link,clear);
}

//**************************************************************************
// PropertyXLink
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyXLink , App::PropertyLink)

PropertyXLink::PropertyXLink(bool _allowPartial, PropertyLinkBase *parent)
    :parentProp(parent)
{
    setAllowPartial(_allowPartial);
    setAllowExternal(true);
    setSyncSubObject(true);
    if(parent) {
        setContainer(parent->getContainer());
        if (parent->getScope() == LinkScope::Hidden) {
            // A Hidden list has to be hidden through its elements too.  The
            // back-link is the CHILD's business (setValue, restoreLink and
            // resetLink all read their own _pcScope), so a child left at its
            // own default puts the container back into the linked object's
            // InList -- and Document::recompute walks that list to enforce a
            // recompute on everything referencing what it just rebuilt, which
            // is exactly what a Hidden link is asking not to be.  Only Hidden
            // is inherited: Local against Global on a child is read by
            // nothing, and copying it would be a change with no caller.  Set
            // the scope BEFORE the values -- an element that already exists is
            // not revisited.
            setScope(LinkScope::Hidden);
        }
    }
}

PropertyXLink::~PropertyXLink() {
    unlink();
}

bool PropertyXLink::isTouched() const {
    if(inherited::isTouched())
        return true;
    if(_pcScope == LinkScope::Hidden)
        return false;
    return _checkRevisions(_pcLink, _SubList, _revisions);
}

void PropertyXLink::purgeTouched() {
    inherited::purgeTouched();
    _revisions.clear();
    _updateRevisions(_pcLink, _SubList, _revisions);
}

void PropertyXLink::setSyncSubObject(bool enable)
{
    _Flags.set((std::size_t)LinkSyncSubObject, enable);
}

void PropertyXLink::unlink() {
    DocInfo::trackUntracked(this, false);
    if(docInfo) {
        docInfo->remove(this);
        docInfo.reset();
    }
    objectName.clear();
    resetLink();
}

void PropertyXLink::detach() {
    if(docInfo && _pcLink) {
        aboutToSetValue();
        resetLink();
        updateElementReference(nullptr);
        hasSetValue();
    }
}

void PropertyXLink::touch() {
    if(parentProp)
        parentProp->touch();
    else
        inherited::touch();
}

std::string PropertyXLink::getFullName(bool python) const {
    if((getName() && getName()[0]) || python || !parentProp)
        return inherited::getFullName(python);

    std::ostringstream ss;
    ss << parentProp->getFullName() << ":" << this;
    return ss.str();
}

void PropertyXLink::aboutToSetValue() {
    if(parentProp)
        parentProp->aboutToSetChildValue(*this);
    else
        inherited::aboutToSetValue();
}

void PropertyXLink::hasSetValue() {
    if(parentProp)
        parentProp->hasSetChildValue(*this);
    else
        inherited::hasSetValue();
}

void PropertyXLink::setSubName(const char *subname)
{
    std::vector<std::string> subs;
    if(subname && subname[0])
        subs.emplace_back(subname);
    aboutToSetValue();
    setSubValues(std::move(subs));
    hasSetValue();
}

void PropertyXLink::setSubValuesNoNotify(std::vector<std::string> &&subs,
                                         std::vector<ShadowSub> &&shadows)
{
    setSubValues(std::move(subs), std::move(shadows));
}

void PropertyXLink::setSubValues(std::vector<std::string> &&subs,
                                 std::vector<ShadowSub> &&shadows)
{
    _SubList = std::move(subs);
    _ShadowSubList.clear();
    if(shadows.size() == _SubList.size()) {
        _ShadowSubList = std::move(shadows);
        onContainerRestored(); // re-register element references
    } else
        updateElementReference(nullptr);
    checkLabelReferences(_SubList);
}

void PropertyXLink::setValue(App::DocumentObject * lValue) {
    setValue(lValue,nullptr);
}

void PropertyXLink::setValue(App::DocumentObject * lValue, const char *subname)
{
    std::vector<std::string> subs;
    if(subname && subname[0])
        subs.emplace_back(subname);
    setValue(lValue,std::move(subs));
}

void PropertyXLink::restoreLink(App::DocumentObject *lValue) {
    assert(!_pcLink && lValue && docInfo);

    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    if(!owner || !owner->isAttachedToDocument())
        THROWM(Base::RuntimeError, "invalid container")

    bool touched = owner->isTouched();
    setFlag(LinkDetached,false);
    setFlag(LinkRestoring);
    aboutToSetValue();
#ifndef USE_OLD_DAG
    if (!owner->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden)
        lValue->_addBackLink(owner);
#endif
    _pcLink=lValue;
    DocInfo::trackUntracked(this, false);
    updateElementReference(nullptr);
    hasSetValue();
    setFlag(LinkRestoring,false);

    if(!touched &&
        owner->isTouched() &&
        docInfo &&
        docInfo->pcDoc &&
        stamp==docInfo->pcDoc->LastModifiedDate.getValue())
    {
        owner->purgeTouched();
    }
}

void PropertyXLink::setValue(App::DocumentObject *lValue,
        std::vector<std::string> &&subs, std::vector<ShadowSub> &&shadows)
{
    if(lValue && (!lValue->isAttachedToDocument() || !lValue->getDocument())) {
        THROWM(Base::ValueError, "Invalid object")
        return;
    }

    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    if(!owner || !owner->isAttachedToDocument()) {
        if (lValue) {
            THROWM(Base::RuntimeError, "invalid container")
        }
        return;
    }

    // A link to its own container is a cycle -- but for a link of hidden
    // scope, which takes no part in its owner's dependencies (no back link
    // is kept for one, below) and may name the owner: a binder that stands
    // at the root of its document has itself for its context
    // (docs/HandsOnQueue.md entry 113).
    if(lValue == owner && _pcScope != LinkScope::Hidden)
        THROWM(Base::ValueError, "self linking")

    // Nor may what a link links hold the link. The one it has already is not
    // asked for: only its sub-names change.
    if (lValue && lValue != _pcLink) {
        auto link = owner->getExtensionByType<LinkBaseExtension>(true);
        if (link && link->getLinkedObjectProperty() == this)
            LinkBaseExtension::refuseCycle(owner, {lValue}, false);
    }

    aboutToSetValue();

    // Held (sec 35 L5) while it is to the held file.
    if (!_heldHash.empty()) {
        const std::string tail = "/held/" + _heldPath;
        const std::string file = lValue ? lValue->getDocument()->FileName.getStrValue() : "";
        if (file.size() < tail.size() || file.compare(file.size() - tail.size(), tail.size(), tail))
            _heldHash.clear(), _heldPath.clear();
    }

    DocInfoPtr info;
    const char *name = "";
    if(lValue) {
        name = lValue->getNameInDocument();
        if(lValue->getDocument() != owner->getDocument()) {
            if (!docInfo || lValue->getDocument()!=docInfo->pcDoc) {
                this->filePath.clear();
                // Another file: its library form is worked out afresh.
                clearLibraryForm();
                // An editable instance with no branch yet takes it now: the
                // link is to the branch, and has to save its name (sec 27.23).
                Document* linkedDoc = lValue->getDocument();
                if (linkedDoc->testStatus(Document::VersionDoc)
                        && !linkedDoc->testStatus(Document::FrozenVersion)) {
                    if (auto vlog = linkedDoc->getTransactionLog(); vlog && vlog->detached())
                        vlog->takeBranch();
                }
                const char *filename = lValue->getDocument()->getFileName();
                const char *ownerPath = owner->getDocument()->getFileName();
                // To the file itself, not to a branch of it (sec 27.23).
                FileHistory::NameParts parts;
                if (!filename || !FileHistory::parseName(filename, parts))
                    _liveBranch.clear();
                // A library link needs no saved owner (docs/LibraryPaths.md 3.8).
                if (filename && *filename && (!ownerPath || *ownerPath == 0)
                        && DocInfo::isLibraryTarget(this, owner->getDocument(), filename)) {
                    info = DocInfo::get(filename,owner->getDocument(),this,name);
                } else if(!filename || *filename==0 || !ownerPath || *ownerPath==0) {
                    // linked or owner document not saved, delay getting file path till Save()
                } else {
                    FC_LOG("xlink set to new document " << lValue->getDocument()->getName());
                    info = DocInfo::get(filename,owner->getDocument(),this,name);
                    assert(info && info->pcDoc == lValue->getDocument());
                }
            }else
                info = docInfo;
        }
    }

    setFlag(LinkDetached,false);
#ifndef USE_OLD_DAG
    if (!owner->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden) {
        if(_pcLink)
            _pcLink->_removeBackLink(owner);
        if(lValue)
            lValue->_addBackLink(owner);
    }
#endif
    if(docInfo!=info) {
        unlink();
        docInfo = info;
    }
    if(!docInfo)
        filePath.clear();
    _pcLink=lValue;
    DocInfo::trackUntracked(this,
            lValue && !docInfo && lValue->getDocument() != owner->getDocument());
    if(docInfo && docInfo->pcDoc)
        stamp=docInfo->pcDoc->LastModifiedDate.getValue();
    objectName = name;
    setSubValues(std::move(subs),std::move(shadows));
    hasSetValue();
}

void PropertyXLink::setValue(std::string &&filename, std::string &&name,
        std::vector<std::string> &&subs, std::vector<ShadowSub> &&shadows)
{
    if(name.empty()) {
        setValue(nullptr,std::move(subs),std::move(shadows));
        return;
    }
    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    if(!owner || !owner->isAttachedToDocument())
        THROWM(Base::RuntimeError, "invalid container")

    // The token form, `%Name%/file` (docs/LibraryPaths.md 3.3): through the
    // document's folder for the name, then the system's.
    std::string libName, libFile;
    if (LibraryPaths::parseToken(filename, libName, libFile)) {
        LibraryPaths::Resolved r;
        if (!LibraryPaths::resolve(libName, libFile,
                                   owner->getDocument()->LibraryPaths.getValues(),
                                   LibraryPaths::getSystem(), r))
            FC_THROWM(Base::ValueError, "No library '" << libName << "' holds '" << libFile << "'");
        setLibraryForm(libName, libFile, r.folder);
        filename = r.path;
    }

    DocumentObject *pObject=nullptr;
    DocInfoPtr info;
    if(!filename.empty()) {
        owner->getDocument()->signalLinkXsetValue(filename);
        info = DocInfo::get(filename.c_str(),owner->getDocument(),this,name.c_str());
        if(info->pcDoc)
            pObject = info->pcDoc->getObject(name.c_str());
    }else
        pObject = owner->getDocument()->getObject(name.c_str());

    if(pObject) {
        // Through the DocInfo just found, not one derived again from the
        // document's name: a version document saved as its file keeps the
        // name of the version it was opened at (docs/TransactionLogJournal.md sec
        // 27.16), and that name would pin the link back to it.
        if (info && docInfo != info) {
            if (docInfo)
                docInfo->remove(this);
            docInfo = info;
        }
        setValue(pObject,std::move(subs),std::move(shadows));
        return;
    }
    setFlag(LinkDetached,false);
    aboutToSetValue();
#ifndef USE_OLD_DAG
    if (_pcLink && !owner->testStatus(ObjectStatus::Destroy) && _pcScope!=LinkScope::Hidden)
        _pcLink->_removeBackLink(owner);
#endif
    _pcLink = nullptr;
    DocInfo::trackUntracked(this, false);
    if(docInfo!=info) {
        unlink();
        docInfo = info;
    }
    if(!docInfo)
        filePath.clear();
    if(docInfo && docInfo->pcDoc)
        stamp=docInfo->pcDoc->LastModifiedDate.getValue();
    objectName = std::move(name);
    setSubValues(std::move(subs),std::move(shadows));
    hasSetValue();
}

void PropertyXLink::setValue(App::DocumentObject *link,
        const std::vector<std::string> &subs, std::vector<ShadowSub> &&shadows)
{
    setValue(link,std::vector<std::string>(subs),std::move(shadows));
}

App::Document *PropertyXLink::getDocument() const {
    return docInfo?docInfo->pcDoc:nullptr;
}

const char *PropertyXLink::getDocumentPath() const {
    return docInfo?docInfo->filePath():filePath.c_str();
}

const char *PropertyXLink::getObjectName() const {
    return objectName.c_str();
}

void PropertyXLink::setPin(int64_t version, const std::string& uuid)
{
    OperationScope scope;   // sec 27.38
    if (version < 0)
        version = 0;
    if (version == _pinVersion && (version == 0 || uuid == _pinUuid))
        return;
    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    if (!owner || !owner->isAttachedToDocument())
        THROWM(Base::RuntimeError, "invalid container")
    // The file linked, whatever its document is now -- the file itself, or
    // a version of it (docs/TransactionLogJournal.md sec 27.7).
    std::string file;
    if (docInfo)
        file = docInfo->myPath;
    else if (_pcLink && _pcLink->getDocument() != owner->getDocument()) {
        const char* name = _pcLink->getDocument()->getFileName();
        file = name ? name : "";
        FileHistory::splitVersion(file);
    }
    else if (_pcLink || !objectName.empty()) {
        // A local link: pinned to a version of its own file (sec 27.20).
        file = ownFileOf(owner);
    }
    if (file.empty())
        THROWM(Base::RuntimeError, "a pin needs a link to a saved file")
    const bool self = isOwnFile(owner, file);
    std::string name = _pcLink && _pcLink->isAttachedToDocument()
        ? std::string(_pcLink->getNameInDocument()) : objectName;
    std::vector<std::string> subs(_SubList);
    std::vector<ShadowSub> shadows(_ShadowSubList);
    aboutToSetValue();
    _pinVersion = version;
    _pinUuid = version ? uuid : std::string();
    // A pin names a version, not a branch; unpinned, the link is to the file.
    _liveBranch.clear();
    // Resolved again under the pin: a new DocInfo, `<file>@v<num>` or the
    // file's own.
    if (docInfo) {
        docInfo->remove(this);
        docInfo.reset();
    }
    if (self && !version) {
        // Unpinned, a link to its own file is local again: to the object of
        // that name in the document, or to none if it is gone (sec 27.20).
        setValue(owner->getDocument()->getObject(name.c_str()), std::move(subs),
                 std::move(shadows));
        hasSetValue();
        return;
    }
    setValue(std::move(file), std::move(name), std::move(subs), std::move(shadows));
    hasSetValue();
}

void PropertyXLink::setPlainFile(const std::string& path)
{
    OperationScope scope;   // sec 27.38
    auto owner = dynamic_cast<DocumentObject*>(getContainer());
    if (!owner || !owner->isAttachedToDocument())
        THROWM(Base::RuntimeError, "invalid container")
    std::string name = _pcLink && _pcLink->isAttachedToDocument()
        ? std::string(_pcLink->getNameInDocument()) : objectName;
    if (name.empty() || path.empty())
        return;
    std::vector<std::string> subs(_SubList);
    std::vector<ShadowSub> shadows(_ShadowSubList);
    aboutToSetValue();
    _pinVersion = 0;
    _pinUuid.clear();
    _liveBranch.clear();
    _heldHash.clear();
    _heldPath.clear();
    clearLibraryForm();
    if (docInfo) {
        docInfo->remove(this);
        docInfo.reset();
    }
    setValue(std::string(path), std::move(name), std::move(subs), std::move(shadows));
    hasSetValue();
}

std::vector<PropertyXLink*> PropertyXLink::getPinsTo(const std::string& path)
{
    std::vector<PropertyXLink*> pins;
    for (auto& v : _DocInfoMap) {
        if (!v.second || !v.second->version)
            continue;
        if (!FileHistory::samePath(v.second->myPath, path))
            continue;
        pins.insert(pins.end(), v.second->links.begin(), v.second->links.end());
    }
    return pins;
}

bool PropertyXLink::upgrade(Base::XMLReader &reader, const char *typeName) {
    if(strcmp(typeName,App::PropertyLinkGlobal::getClassTypeId().getName())==0 ||
       strcmp(typeName,App::PropertyLink::getClassTypeId().getName())==0 ||
       strcmp(typeName,App::PropertyLinkChild::getClassTypeId().getName())==0)
    {
        PropertyLink::Restore(reader);
        return true;
    }
    FC_ERR("Cannot upgrade from " << typeName);
    return false;
}

std::string PropertyXLink::notLoadedAdvice() const
{
    if (_pcLink || !docInfo || objectName.empty())
        return {};
    const Document* doc = docInfo->pcDoc;
    if (!doc && docInfo->filePath() && *docInfo->filePath())
        doc = GetApplication().getDocumentByPath(docInfo->filePath(),
                                                 Application::PathMatchMode::MatchCanonical);
    if (!doc || !doc->testStatus(Document::PartialDoc) || !doc->isChanged()
            || doc->getObject(objectName.c_str()))
        return {};
    auto owner = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
    const std::string label = doc->Label.getStrValue();
    if (owner && owner->getDocument()) {
        return sentence(QT_TRANSLATE_NOOP(
                            "App", "'%1' is open in part and has changes, so '%2' was not loaded "
                            "from it. Close '%1' and '%3', and open that again."),
                        {label, objectName, owner->getDocument()->Label.getStrValue()});
    }
    return sentence(QT_TRANSLATE_NOOP("App", "'%1' is open in part and has changes, so '%2' was "
                                      "not loaded from it. Close '%1'."), {label, objectName});
}

int PropertyXLink::checkRestore(std::string *msg) const {
    if(!docInfo) {
        if(!testFlag(LinkSilentRestore) && !_pcLink && !objectName.empty()) {
            // this condition means linked object not found
            if(msg) {
                std::ostringstream ss;
                ss << "Link not restored\n";
                ss << "Object: " << objectName;
                if(!filePath.empty())
                    ss << "\nFile: " << filePath;
                *msg = ss.str();
            }
            return 2;
        }
        return 0;
    }
    if(!_pcLink) {
        if (testFlag(LinkSilentRestore))
            return 0;
        if(testFlag(LinkAllowPartial) &&
           (!docInfo->pcDoc ||
            docInfo->pcDoc->testStatus(App::Document::PartialDoc)))
        {
            return 0;
        }
        if(msg) {
            std::ostringstream ss;
            ss << "Link not restored\n";
            ss << "Linked object: " << objectName;
            if(docInfo->pcDoc)
                ss << "\nLinked document: " << docInfo->pcDoc->Label.getValue();
            else if(!filePath.empty())
                ss << "\nLinked file: " << filePath;
            const std::string advice = notLoadedAdvice();
            if (!advice.empty())
                ss << "\n" << advice;
            *msg = ss.str();
        }
        return 2;
    }
    if(!docInfo->pcDoc || stamp==docInfo->pcDoc->LastModifiedDate.getValue())
        return 0;

    if(msg) {
        std::ostringstream ss;
        ss << "Time stamp changed on link "
            << _pcLink->getFullName();
        *msg = ss.str();
    }
    return 1;
}

void PropertyXLink::afterRestore() {
    assert(_SubList.size() == _ShadowSubList.size());
    if (_restoreSelf) {
        _restoreSelf = false;
        auto owner = dynamic_cast<DocumentObject*>(getContainer());
        std::string file = ownFileOf(owner);
        if (owner && !file.empty()) {
            std::vector<std::string> subs(_SubList);
            std::vector<ShadowSub> shadows(_ShadowSubList);
            setValue(std::move(file), std::string(objectName), std::move(subs),
                     std::move(shadows));
        }
    }
    if(!testFlag(LinkRestoreLabel) || !_pcLink || !_pcLink->isAttachedToDocument())
        return;
    setFlag(LinkRestoreLabel,false);
    for(size_t i=0;i<_SubList.size();++i)
        restoreLabelReference(_pcLink,_SubList[i],&_ShadowSubList[i]);
}

void PropertyXLink::onContainerRestored() {
    if(!_pcLink || !_pcLink->isAttachedToDocument())
        return;
    for(size_t i=0;i<_SubList.size();++i)
        _registerElementReference(_pcLink,_SubList[i],_ShadowSubList[i]);
}

void PropertyXLink::updateElementReference(DocumentObject *feature,bool reverse,bool notify) {
    if(!updateLinkReference(this,feature,reverse,notify,_pcLink,_SubList,_mapped,_ShadowSubList))
        return;
    if(notify)
        hasSetValue();
}

bool PropertyXLink::referenceChanged() const{
    return !_mapped.empty();
}

const PropertyXLink::PathResolveModeMap &PropertyXLink::getPathResolveModeDocs()
{
    static PathResolveModeMap docs = {
        {PathResolveMode::Dynamic, {"Dynamic",
            "Resolve the path realtive to the current file path of the owner\n"
            "document. In case file not found, fallback by searching through any\n"
            "symlinks inside owner document path."}
        },
        {PathResolveMode::Relative, {"Relative",
            "Resolve the path relative to the file path of the owner documents"}
        },
        {PathResolveMode::RelativeCanonical, {"Relative Canonical",
            "Resolve the path relative to the canonical (i.e. with all symlink\n"
            "resolved) file path of the owner documents."}
        },
        {PathResolveMode::Absolute, {"Absolute",
            "Save and load from the absoluate path of the linked file"}
        },
        {PathResolveMode::Canonical, {"Canonical",
            "Save and load from the canonical path of the linked file"}
        }
    };
    return docs;
}

void PropertyXLink::setPathResolveMode(const char *mode)
{
    if (mode) {
        for (const auto &v : getPathResolveModeDocs()) {
            if (boost::iequals(mode, v.second.name)) {
                setPathResolveMode(v.first);
                return;
            }
        }
    }
    THROWM(Base::ValueError, "Invalid mode")
}

void PropertyXLink::setPathResolveMode(PathResolveMode mode)
{
    if (mode == resolveMode)
        return;
    aboutToSetValue();
    auto owner = Base::freecad_dynamic_cast<const DocumentObject>(getContainer());
    if(owner && owner->getDocument()
             && (!_pcLink
                 || _pcLink->getDocument() != owner->getDocument())) {
        filePath = getFilePath(mode);
    }
    resolveMode = mode;
    // Absolute and Canonical keep no library form, the others take one
    // (docs/LibraryPaths.md Q6).
    if (docInfo && owner)
        DocInfo::updateLibraryForm(this, owner->getDocument(),
                                   QString::fromUtf8(docInfo->filePath()));
    hasSetValue();
}

std::string PropertyXLink::getFullPath() const
{
    return docInfo ? std::string(docInfo->filePath()) : std::string();
}

void PropertyXLink::setLibraryForm(const std::string& name, const std::string& file,
                                   const std::string& folder)
{
    _libName = name;
    _libFile = file;
    _libFolder = folder;
    _libToken = LibraryPaths::makeToken(name, file);
}

void PropertyXLink::clearLibraryForm()
{
    _libName.clear();
    _libFile.clear();
    _libFolder.clear();
    _libToken.clear();
}

void PropertyXLink::renameLibrary(const std::string& name)
{
    if (!_libName.empty())
        setLibraryForm(name, _libFile, _libFolder);
}

void PropertyXLink::relinkFile(const std::string& path, const std::string& folder)
{
    DocInfo::relink(this, path, folder);
}

std::vector<PropertyXLink*> PropertyXLink::getLibraryLinks(const App::Document* doc)
{
    std::vector<PropertyXLink*> ret;
    std::set<PropertyXLink*> seen;
    for (auto& v : _DocInfoMap) {
        for (auto link : v.second->links) {
            if (link->_libName.empty() || !seen.insert(link).second)
                continue;
            auto owner = Base::freecad_dynamic_cast<DocumentObject>(link->getContainer());
            if (owner && owner->getDocument() == doc)
                ret.push_back(link);
        }
    }
    return ret;
}

std::string PropertyXLink::getFilePath(PathResolveMode mode) const
{
    // For various reason, this->filePath may not be in the same format as
    // this->resolveMode. So we try to make sure to get the absolute path
    // first.
    std::string filename;
    auto owner = Base::freecad_dynamic_cast<const DocumentObject>(getContainer());
    if (_pcLink) {
        filename = _pcLink->getDocument()->getFileName();
    } else if (owner && owner->getDocument() && !filePath.empty()) {
        QString fullPath;
        DocInfo::getDocPath(filePath.c_str(),owner->getDocument(),resolveMode,&fullPath);
        filename = fullPath.toUtf8().constData();
    } else {
        filename = filePath;
    }

    if (filename.empty())
        return {};

    QFileInfo fileInfo(QString::fromUtf8(filename.c_str()));
    bool absolute = fileInfo.isAbsolute();
    if (absolute) {
        if (mode == PathResolveMode::Absolute)
            return filename;
        else if (mode == PathResolveMode::Canonical)
            return fileInfo.canonicalFilePath().toUtf8().constData();
    } else if (mode == PathResolveMode::Absolute
            || mode == PathResolveMode::Canonical) {
        THROWM(Base::RuntimeError, "Fail to resolve path")
    } else
        return filename;

    if (!owner || !owner->getDocument())
        THROWM(Base::RuntimeError, "No owner document")

    return DocInfo::getDocPath(filename.c_str(),owner->getDocument(),mode);
}

LinkWays App::linksFollowOwnerFile(Document& doc, const std::string& was)
{
    const char* file = doc.getFileName();
    if (was.empty() || !file || !*file || was == file)
        return {};
    return DocInfo::followOwnerFile(doc, was);
}

void App::linksAsBefore(const LinkWays& ways)
{
    DocInfo::waysAsBefore(ways);
}

std::string App::linkPathSavedIn(const std::string &file, const std::string &ownerFile,
                                 const std::string &mode)
{
    auto resolve = PropertyXLink::PathResolveMode::Dynamic;
    if (!mode.empty()) {
        for (const auto &v : PropertyXLink::getPathResolveModeDocs()) {
            if (boost::iequals(mode, v.second.name))
                resolve = v.first;
        }
    }
    return DocInfo::getDocPathFrom(file.c_str(), ownerFile.c_str(), resolve);
}

std::string App::linkPathMoved(const std::string &way, const std::string &from,
                               const std::string &to, const std::string &mode)
{
    if (way.empty() || from.empty() || to.empty())
        return way;
    auto resolve = PropertyXLink::PathResolveMode::Dynamic;
    if (!mode.empty()) {
        for (const auto &v : PropertyXLink::getPathResolveModeDocs()) {
            if (boost::iequals(mode, v.second.name))
                resolve = v.first;
        }
    }
    return DocInfo::wayFromElsewhere(way, from.c_str(), to.c_str(), resolve);
}

PropertyXLink::PathResolveMode PropertyXLink::getPathResolveMode() const
{
    return resolveMode;
}

const char *PropertyXLink::getPathResolveModeName() const
{
    const auto &docs = getPathResolveModeDocs();
    auto it = docs.find(resolveMode);
    if (it == docs.end()) {
#ifdef FC_DEBUG
        assert("Unknown mode" && false);
#endif
        return "";
    }
    return it->second.name;
}

void PropertyXLink::beforeSave(Base::Writer &writer) const
{
    (void)writer;
    markShadowIDs(_ShadowSubList, getContainer());
}

namespace {
// The snapshots of the current SnapshotScope: document -> file.
std::map<const App::Document*, std::string> _Snapshots;
int _SnapshotDepth;

/// The objects `obj`'s external link properties point to.
void xlinkTargets(App::DocumentObject* obj, std::vector<App::DocumentObject*>& out)
{
    std::vector<App::Property*> props;
    obj->getPropertyList(props);
    for (auto prop : props) {
        if (prop->isDerivedFrom<PropertyXLink>() || prop->isDerivedFrom<PropertyXLinkSubList>()
                || prop->isDerivedFrom<PropertyXLinkContainer>())
            static_cast<PropertyLinkBase*>(prop)->getLinks(out, true);
    }
}

/// The snapshot `link` is written as, in a scope; empty for none.
const std::string& snapshotOf(const PropertyXLink& link, const App::DocumentObject* target,
                              bool exporting)
{
    static const std::string none;
    if (!_SnapshotDepth || !target)
        return none;
    auto owner = Base::freecad_dynamic_cast<const App::DocumentObject>(link.getContainer());
    auto doc = target->getDocument();
    // A link within the document a snapshot is saved from stays local.
    if (!exporting && owner && owner->getDocument() == doc)
        return none;
    auto it = _Snapshots.find(doc);
    return it == _Snapshots.end() ? none : it->second;
}
}  // namespace

void PropertyXLink::Save (Base::Writer &writer) const {
    auto owner = dynamic_cast<const DocumentObject *>(getContainer());
    // A detached copy -- a before value the undo system took, a value the
    // transaction log copies at commit -- has no owner; it writes relative
    // to the document the log's capture is for (docs/TransactionLogJournal.md sec
    // 27.67). It holds no _pcLink, only the names copyTo() kept.
    const Document* ownerDoc = owner ? owner->getDocument() : capturingDocument();
    if(!ownerDoc)
        return;

    assert(_SubList.size() == _ShadowSubList.size());

    auto exporting = owner && owner->isExporting();
    if(_pcLink && exporting && _pcLink->isExporting()) {
        // this means, we are exporting the owner and the linked object together.
        // Lets save the export name
        writer.Stream() << writer.ind() << "<XLink name=\"" << _pcLink->getExportName();
    }else {
        // Into a document never saved, in a copy: its snapshot (sec 12 of
        // docs/LibraryPaths.md).
        const std::string& snapshot = snapshotOf(*this, _pcLink, exporting);
        if (snapshot.empty() && owner && filePath.empty() && _pcLink
                && _pcLink->getDocument() != owner->getDocument()) {
            const char *filename = _pcLink->getDocument()->getFileName();
            if(!filename || *filename == 0) {
                FC_ERR("Linked document not saved for object " << _pcLink->getFullName());
                THROWM(Base::RuntimeError, "Linked document not saved")
            } else {
                auto self = const_cast<PropertyXLink*>(this);
                self->docInfo = DocInfo::get(filename,owner->getDocument(),self,_pcLink->getNameInDocument());
                DocInfo::trackUntracked(self, false);
                self->stamp = docInfo->pcDoc->LastModifiedDate.getValue();
            }
        }

        const char *path = filePath.c_str();
        std::string _path;
        if (!owner && filePath.empty() && !docName.empty() && docName != ownerDoc->getName()) {
            // A copy of a link to another document that was never saved
            // with its file: the file, as the owner's save would write it.
            auto doc = GetApplication().getDocument(docName.c_str());
            const char* filename = doc ? doc->getFileName() : nullptr;
            if (filename && *filename) {
                try {
                    _path = DocInfo::getDocPath(
                        filename, const_cast<Document*>(ownerDoc), resolveMode);
                }
                catch (Base::Exception&) {
                    _path = filename;
                }
            }
        }
        if (!snapshot.empty())
            _path = snapshot;
        else if(exporting) {
            // docInfo!=nullptr means we are exporting the owner but not exporting the
            // linked object.  Try to use absolute file path for easy transition
            // into document at different directory
            if(docInfo)
                _path = docInfo->filePath();
            else {
                auto pDoc = owner->getDocument();
                const char *docPath = pDoc->getFileName();
                if(docPath && docPath[0]) {
                    if(!filePath.empty())
                        _path = DocInfo::getDocPath(filePath.c_str(),pDoc,PathResolveMode::Absolute);
                    else
                        _path = docPath;
                }else
                    FC_WARN("PropertyXLink export without saving the document");
            }
        }
        // ... which is not what the log keeps of the link meanwhile
        const char* copy = _path.empty() && !exporting && !capturingDocument()
            ? CopyPaths::fileOf(ownerDoc) : nullptr;
        if(!_path.empty())
            path = _path.c_str();
        // A copy of the document written elsewhere (register 1069): the way
        // from where the copy is, to the file the link names from here
        else if (copy) {
            _path = DocInfo::pathFromElsewhere(this, ownerDoc->getFileName(), copy);
            path = _path.c_str();
        }
        // A link set or pasted while its owner had no file holds the full
        // path (docs/LibraryPaths.md 3.8): the owner has one now, and the old
        // path is written in the link's mode.
        else if (owner && docInfo && DocInfo::takesLibraryForm(this)
                 && QFileInfo(QString::fromUtf8(filePath.c_str())).isAbsolute()) {
            const char* own = ownerDoc->getFileName();
            if (own && *own) {
                try {
                    auto self = const_cast<PropertyXLink*>(this);
                    self->filePath = DocInfo::getDocPath(
                        docInfo->filePath(), const_cast<Document*>(ownerDoc), resolveMode);
                    path = filePath.c_str();
                    // Saved inside the library: a relative link (Q5).
                    if (!_libName.empty() && LibraryPaths::isUnder(own, _libFolder))
                        self->clearLibraryForm();
                }
                catch (Base::Exception&) {
                }
            }
        }
        // A set exported (TransactionLog sec 35 L7): a link to a document of
        // the set names that document's copy, as a plain link.
        std::string setPath;
        {
            const Document* target = docInfo && docInfo->pcDoc ? docInfo->pcDoc
                : (_pcLink ? _pcLink->getDocument() : nullptr);
            if (target && target != ownerDoc)
                setPath = ExportSetPaths::pathTo(ownerDoc, target);
        }
        const bool plain = !setPath.empty();
        if (plain)
            path = setPath.c_str();
        // A link of the copy to a document left out of the set -- a file in
        // a library (LibraryPaths.md step 4), or one not open -- names its
        // file in full: the copy is not where its owner is. A library link
        // keeps its library and resolves through it first.
        else if (docInfo && ExportSetPaths::writingCopyOf(ownerDoc)) {
            _path = docInfo->filePath();
            path = _path.c_str();
        }
        // A pin or a live branch of the owner's own file is saved with no
        // file: "this document's file", whatever it is called after a Save
        // As (sec 27.20, 27.21 Q2). A FreeCAD that does not know the pin
        // reads a local link.
        else if (!exporting && docInfo && (_pinVersion > 0 || !_liveBranch.empty()) && _selfFile)
            path = "";
        writer.Stream() << writer.ind()
            << "<XLink file=\"" << encodeAttribute(path)
            << "\" stamp=\"" << (docInfo&&docInfo->pcDoc?docInfo->pcDoc->LastModifiedDate.getValue():"")
            << "\" name=\"" << objectName;

        if (this->resolveMode != PathResolveMode::Dynamic) {
            writer.Stream() << "\" resolve=\"" << getPathResolveModeName();
        }
        // A library link (docs/LibraryPaths.md 3.3): the name and the path
        // under its folder, read first; absent otherwise, and a FreeCAD that
        // does not know them resolves the file.
        // The document the snapshot is of: a paste links to it while it is
        // open. Absent otherwise; a FreeCAD that does not know it opens the
        // snapshot.
        if (!snapshot.empty())
            writer.Stream() << "\" snapshot=\"" << _pcLink->getDocument()->Uid.getValueStr();
        if (!plain && !_libName.empty() && !_libFile.empty() && *path) {
            writer.Stream() << "\" lib=\"" << encodeAttribute(_libName)
                            << "\" libfile=\"" << encodeAttribute(_libFile);
        }
        // Held (sec 35 L5): the file is written again from the log where the
        // path is gone. Absent otherwise; a FreeCAD that does not know it
        // finds the file or not.
        if (!plain && !_heldHash.empty()) {
            writer.Stream() << "\" held=\"" << encodeAttribute(_heldHash)
                            << "\" heldpath=\"" << encodeAttribute(_heldPath);
        }
        // Pinned (docs/TransactionLogJournal.md sec 16.5, 27): absent otherwise,
        // and a FreeCAD that does not know them resolves the file.
        if (!plain && _pinVersion > 0) {
            writer.Stream() << "\" version=\"" << _pinVersion;
            if (!_pinUuid.empty())
                writer.Stream() << "\" vuuid=\"" << encodeAttribute(_pinUuid);
        }
        // Live to a branch of the file (sec 27.23): whatever holds it.
        else if (!plain && !_liveBranch.empty()) {
            writer.Stream() << "\" branch=\"" << encodeAttribute(_liveBranch);
        }
    }

    if(testFlag(LinkAllowPartial))
        writer.Stream() << "\" partial=\"1";

    if(_SubList.empty()) {
        writer.Stream() << "\"/>\n";
    } else if(_SubList.size() == 1) {
        const auto &subName = _SubList[0];
        const auto &shadowSub = _ShadowSubList[0];
        const auto &sub = shadowSub.second.empty()?subName:shadowSub.second;
        if(exporting) {
            std::string exportName;
            writer.Stream() << "\" sub=\"" << 
                encodeAttribute(exportSubName(exportName,_pcLink,sub.c_str()));
            if(!shadowSub.second.empty() && shadowSub.first==subName)
                writer.Stream() << "\" " ATTR_MAPPED "=\"1";
        }else{
            writer.Stream() << "\" sub=\"" << encodeAttribute(sub);
            if(!sub.empty()) {
                if(sub!=subName)
                    writer.Stream() << "\" " ATTR_SHADOWED "=\"" << encodeAttribute(subName);
                else if(!shadowSub.first.empty())
                    writer.Stream() << "\" " ATTR_SHADOW "=\"" << encodeAttribute(shadowSub.first);
            }
            saveShadowIDs(writer, shadowSub, getContainer());
        }
        writer.Stream() << "\"/>\n";
    }else {
        writer.Stream() <<"\" count=\"" << _SubList.size() << "\">\n";
        writer.incInd();
        for(unsigned int i = 0;i<_SubList.size(); i++) {
            const auto &shadow = _ShadowSubList[i];
            // shadow.second stores the old style element name. For backward
            // compatibility reason, we shall store the old name into attribute
            // 'value' whenever possible.
            const auto &sub = shadow.second.empty()?_SubList[i]:shadow.second;
            writer.Stream() << writer.ind() << "<Sub value=\"";
            if(exporting) {
                std::string exportName;
                writer.Stream() << encodeAttribute(exportSubName(exportName,_pcLink,sub.c_str()));
                if(!shadow.second.empty() && shadow.first == _SubList[i])
                    writer.Stream() << "\" " ATTR_MAPPED "=\"1";
            } else {
                writer.Stream() << encodeAttribute(sub);
                if(!_SubList[i].empty()) {
                    if(sub!=_SubList[i])
                        writer.Stream() << "\" " ATTR_SHADOWED "=\"" << encodeAttribute(_SubList[i]);
                    else if(!shadow.first.empty())
                        writer.Stream() << "\" " ATTR_SHADOW "=\"" << encodeAttribute(shadow.first);
                }
                saveShadowIDs(writer, shadow, getContainer());
            }
            writer.Stream()<<"\"/>\n";
        }
        writer.decInd();
        writer.Stream() << writer.ind() << "</XLink>\n" ;
    }
}

namespace {
thread_local PropertyXLink::ImportPaths* _ImportPaths = nullptr;
thread_local PropertyXLink::ImportSetLinks* _ImportSetLinks = nullptr;

std::string folderOf(const std::string& file)
{
    return QFileInfo(QString::fromUtf8(file.c_str())).absolutePath().toUtf8().constData();
}

/** The file of theirs a set import holds by `hash` (sec 35 L5), written to
 * `held/<heldPath>` in the transient directory of the document whose log
 * holds it -- `owner` first, then every open one -- unless it is there
 * already. Its path; empty when no document holds it.
 */
std::string writeHeldFile(const std::string& hash, const std::string& heldPath,
                          App::Document* owner)
{
    // The path comes from a file: one with no way out of held/ -- not
    // absolute, no `..`, no `\` or `:` -- as the import makes it (holdAlone)
    // and as a save record's lines are taken (sec 39, L2).
    if (heldPath.empty() || heldPath.front() == '/'
            || heldPath.find_first_of("\\:") != std::string::npos) {
        FC_WARN("the held file '" << heldPath << "' is not a path under held/: not written");
        return {};
    }
    for (const QString& part : QString::fromUtf8(heldPath.c_str()).split(QLatin1Char('/'))) {
        if (part == QStringLiteral("..")) {
            FC_WARN("the held file '" << heldPath << "' leaves held/: not written");
            return {};
        }
    }
    std::vector<App::Document*> docs;
    if (owner)
        docs.push_back(owner);
    for (auto doc : GetApplication().getDocuments()) {
        if (doc != owner)
            docs.push_back(doc);
    }
    for (auto doc : docs) {
        if (!doc->getTransactionLog())
            continue;
        for (const auto& f : doc->sentFiles()) {
            if (f.hash != hash)
                continue;
            const std::string path = doc->TransientDir.getStrValue() + "/held/" + heldPath;
            if (!QFileInfo::exists(QString::fromUtf8(path.c_str()))) {
                QDir().mkpath(QFileInfo(QString::fromUtf8(path.c_str())).absolutePath());
                try {
                    doc->writeSentFile(f.seq, path);
                }
                catch (Base::Exception& e) {
                    FC_ERR("cannot write the held file " << path << ": " << e.what());
                    return {};
                }
            }
            return path;
        }
    }
    return {};
}

/// A full path, cleaned, the one key of a file.
std::string fileKey(const QString& path)
{
    const QFileInfo info(path);
    const QString canonical = info.canonicalFilePath();
    return (canonical.isEmpty() ? QDir::cleanPath(info.absoluteFilePath()) : canonical)
        .toUtf8().constData();
}
} // namespace

PropertyXLink::ImportSetLinks::ImportSetLinks()
    : _outer(_ImportSetLinks)
{
    _ImportSetLinks = this;
}

PropertyXLink::ImportSetLinks::~ImportSetLinks()
{
    _ImportSetLinks = _outer;
}

void PropertyXLink::ImportSetLinks::add(const std::string& theirs, const Target& target)
{
    if (_ImportSetLinks)
        _ImportSetLinks->_targets[fileKey(QString::fromUtf8(theirs.c_str()))] = target;
}

const PropertyXLink::ImportSetLinks::Target*
PropertyXLink::ImportSetLinks::find(const std::string& theirs)
{
    if (!_ImportSetLinks)
        return nullptr;
    auto it = _ImportSetLinks->_targets.find(fileKey(QString::fromUtf8(theirs.c_str())));
    return it == _ImportSetLinks->_targets.end() ? nullptr : &it->second;
}

PropertyXLink::ImportPaths::ImportPaths(const std::string& theirFile, const std::string& ourFile)
    : _theirDir(folderOf(theirFile))
    , _ourDir(folderOf(ourFile))
    , _outer(_ImportPaths)
{
    _ImportPaths = this;
}

PropertyXLink::ImportPaths::~ImportPaths()
{
    _ImportPaths = _outer;
}

void PropertyXLink::ImportPaths::into(const App::Document* doc)
{
    if (_ImportPaths)
        _ImportPaths->_into = doc;
}

void PropertyXLink::ImportPaths::intoFile(const std::string& file)
{
    if (_ImportPaths)
        _ImportPaths->_intoFile = FileHistory::canonicalPath(file);
}

const PropertyXLink::ImportPaths* PropertyXLink::ImportPaths::covering(const PropertyXLink& link)
{
    if (!_ImportPaths || (!_ImportPaths->_into && _ImportPaths->_intoFile.empty()))
        return nullptr;
    auto owner = Base::freecad_dynamic_cast<const DocumentObject>(link.getContainer());
    if (!owner || !owner->getDocument())
        return nullptr;
    if (_ImportPaths->_into)
        return owner->getDocument() == _ImportPaths->_into ? _ImportPaths : nullptr;
    return FileHistory::canonicalPath(owner->getDocument()->FileName.getStrValue())
            == _ImportPaths->_intoFile
        ? _ImportPaths
        : nullptr;
}

std::string PropertyXLink::ImportPaths::map(const std::string& file, Mapped* mapped) const
{
    QString path = QString::fromUtf8(file.c_str());
    if (path.startsWith(QStringLiteral("https://")))
        return file;
    const bool absolute = QFileInfo(path).isAbsolute();
    path = QDir::cleanPath(path);
    const QString theirs = absolute
        ? path : QDir(QString::fromUtf8(_theirDir.c_str())).absoluteFilePath(path);
    // A file of their set paired with ours (sec 35 L4): ours, relative as a
    // link is written.
    if (auto target = ImportSetLinks::find(theirs.toUtf8().constData())) {
        if (mapped) {
            mapped->set = true;
            mapped->branch = target->branch;
            mapped->version = target->version;
            mapped->held = target->held;
            mapped->heldPath = target->heldPath;
        }
        // Held: where it is written, which is no place relative to ours.
        if (!target->held.empty())
            return target->file;
        return QDir(QString::fromUtf8(_ourDir.c_str()))
            .relativeFilePath(QString::fromUtf8(target->file.c_str())).toUtf8().constData();
    }
    if (absolute)
        return file;
    const QString ours = QDir(QString::fromUtf8(_ourDir.c_str())).absoluteFilePath(path);
    if (QFileInfo::exists(ours) || !QFileInfo::exists(theirs))
        return file;
    return QDir::cleanPath(theirs).toUtf8().constData();
}

void PropertyXLink::Restore(Base::XMLReader &reader)
{
    LinkBaseExtension::AsItWas asItWas;
    // read my element
    reader.readElement("XLink");
    std::string stampAttr,file;
    if(reader.hasAttribute("stamp"))
        stampAttr = reader.getAttribute("stamp");
    if(reader.hasAttribute("file"))
        file = reader.getAttribute("file");
    // Their link, brought into this file by an import (TransactionLog sec 35 L1).
    ImportPaths::Mapped setTarget;
    if (!file.empty()) {
        if (auto paths = ImportPaths::covering(*this))
            file = paths->map(file, &setTarget);
    }

    this->resolveMode = PathResolveMode::Dynamic;
    if(reader.hasAttribute("resolve")) {
        std::string mode = reader.getAttribute("resolve");
        for (const auto &v : getPathResolveModeDocs()) {
            if (boost::iequals(mode, v.second.name)) {
                this->resolveMode = v.first;
                break;
            }
        }
    }

    setFlag(LinkAllowPartial,
            reader.hasAttribute("partial") &&
            reader.getAttributeAsInteger("partial"));
    _pinVersion = reader.hasAttribute("version")
        ? std::atoll(reader.getAttribute("version")) : 0;
    _pinUuid = reader.hasAttribute("vuuid") ? reader.getAttribute("vuuid") : "";
    _liveBranch = reader.hasAttribute("branch") ? reader.getAttribute("branch") : "";
    // To a file of a set, paired with ours (sec 35 L4): what their file is
    // here, whatever pin or branch their link had of theirs.
    if (setTarget.set) {
        _liveBranch = setTarget.branch;
        _pinVersion = setTarget.branch.empty() ? setTarget.version : 0;
        _pinUuid.clear();
    }
    // A file of theirs a set import holds (sec 35 L5): written again from
    // the log that holds it when it is not where the link last saw it.
    _heldHash = setTarget.set ? setTarget.held
        : (reader.hasAttribute("held") ? reader.getAttribute("held") : "");
    _heldPath = setTarget.set ? setTarget.heldPath
        : (reader.hasAttribute("heldpath") ? reader.getAttribute("heldpath") : "");
    if (!setTarget.set && !_heldHash.empty() && !_heldPath.empty()
            && !QFileInfo::exists(QString::fromUtf8(file.c_str()))) {
        auto ownerObj = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
        const std::string written =
            writeHeldFile(_heldHash, _heldPath, ownerObj ? ownerObj->getDocument() : nullptr);
        if (!written.empty())
            file = written;
        else
            FC_WARN(getFullName() << ": the held file " << _heldPath << " is held by no open document");
    }
    // No file with a pin or a branch: the owner's own file (sec 27.20). Not
    // saved (a copy being pasted into a new document): a local link.
    const bool self = file.empty() && (_pinVersion > 0 || !_liveBranch.empty());
    if (self)
        file = ownFileOf(static_cast<DocumentObject*>(getContainer()));

    // A library link (docs/LibraryPaths.md 3.6): through the document's
    // folder for the name, then the system's, then the old path.
    clearLibraryForm();
    std::string libReport;
    if (!self && !setTarget.set && !file.empty() && reader.hasAttribute("lib")
            && reader.hasAttribute("libfile")) {
        std::string libName = reader.getAttribute("lib");
        std::string libFile = reader.getAttribute("libfile");
        auto ownerObj = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
        Document* doc = ownerObj ? ownerObj->getDocument() : nullptr;
        const LibraryPaths::Map docMap = doc ? doc->LibraryPaths.getValues() : LibraryPaths::Map();
        LibraryPaths::Resolved r;
        if (!LibraryPaths::isValidName(libName) || libFile.empty()) {
            FC_WARN(getFullName() << ": invalid library '" << libName << "'");
        }
        else if (LibraryPaths::resolve(libName, libFile, docMap, LibraryPaths::getSystem(), r)) {
            setLibraryForm(libName, libFile, r.folder);
            file = r.path;
            if (r.conflict && doc) {
                static std::set<std::string> warned;
                if (warned.insert(doc->Uid.getValueStr() + "/" + libName).second)
                    FC_WARN(doc->Label.getValue() << ": library '" << libName
                            << "': the document uses " << r.folder << ", the settings say "
                            << r.other);
            }
        }
        else {
            setLibraryForm(libName, libFile, std::string());
            auto it = docMap.find(libName);
            auto sys = LibraryPaths::getSystem();
            auto itSys = sys.find(libName);
            std::ostringstream ss;
            if (itSys != sys.end())
                ss << "library '" << libName << "' (" << itSys->second << ") holds no '"
                   << libFile << "'";
            else
                ss << "library '" << libName << "' is not set here";
            if (it != docMap.end())
                ss << " (the document had " << it->second << ")";
            libReport = ss.str();
        }
    }
    // A copy's link into a document never saved (docs/LibraryPaths.md sec
    // 12): to that document while it is open -- or a snapshot of it opened
    // by an earlier paste, which has its Uid -- else to its snapshot, opened
    // as a document never saved: one the save of what links to it asks to
    // save first, as any other.
    Document* live = nullptr;
    if (!self && !file.empty() && reader.hasAttribute("snapshot")) {
        const std::string uid = reader.getAttribute("snapshot");
        for (auto doc : GetApplication().getDocuments()) {
            if (doc->Uid.getValueStr() == uid) {
                live = doc;
                break;
            }
        }
        if (!live)
            live = GetApplication().openDocumentAsNew(file.c_str());
        auto ownerObj = Base::freecad_dynamic_cast<DocumentObject>(getContainer());
        if (live && ownerObj && live == ownerObj->getDocument()) {
            // Pasted into it: a local link.
            file.clear();
            live = nullptr;
        }
    }
    std::string name;
    if(file.empty())
        name = reader.getName(reader.getAttribute("name"));
    else
        name = reader.getAttribute("name");

    assert(getContainer()->isDerivedFrom<App::DocumentObject>());
    DocumentObject *object = nullptr;
    if(!name.empty() && file.empty()) {
        DocumentObject* parent = static_cast<DocumentObject*>(getContainer());
        Document *document = parent->getDocument();
        object = document ? document->getObject(name.c_str()) : nullptr;
        if(!object) {
            if(reader.isVerbose()) {
                FC_WARN("Lost link to '" << name << "' while loading, maybe "
                        "an object was not loaded correctly");
            }
        }
    }

    std::vector<std::string> subs;
    std::vector<ShadowSub> shadows;
    std::vector<int> mapped;
    bool restoreLabel = false;
    // The paths are elements of this object's, where they name no other
    // and it is of this document.
    static const std::string none;
    RestoreStrings::Target target(file.empty() ? name : none);
    if(reader.hasAttribute("sub")) {
        if(reader.hasAttribute(ATTR_MAPPED))
            mapped.push_back(0);
        subs.emplace_back();
        auto &subname = subs.back();
        shadows.emplace_back();
        auto &shadow = shadows.back();
        shadow.second = importSubName(reader,reader.getAttribute("sub"),restoreLabel);
        if(reader.hasAttribute(ATTR_SHADOWED))
            subname = shadow.first = importSubName(reader,reader.getAttribute(ATTR_SHADOWED),restoreLabel);
        else {
            subname = shadow.second;
            if(reader.hasAttribute(ATTR_SHADOW))
                shadow.first = importSubName(reader,reader.getAttribute(ATTR_SHADOW),restoreLabel);
        }
        restoreShadowIDs(reader, shadow);
    }else if(reader.hasAttribute("count")) {
        int count = reader.getAttributeAsInteger("count");
        subs.reserve(Base::roomFor(count));
        for (int i = 0; i < count; i++) {
            reader.readElement("Sub");
            subs.emplace_back();
            shadows.emplace_back();
            shadows[i].second = importSubName(reader,reader.getAttribute("value"),restoreLabel);
            if(reader.hasAttribute(ATTR_SHADOWED))
                subs[i] = shadows[i].first = 
                    importSubName(reader,reader.getAttribute(ATTR_SHADOWED),restoreLabel);
            else {
                subs[i] = shadows[i].second;
                if(reader.hasAttribute(ATTR_SHADOW))
                    shadows[i].first = importSubName(reader,reader.getAttribute(ATTR_SHADOW),restoreLabel);
            }
            restoreShadowIDs(reader, shadows[i]);
            if(reader.hasAttribute(ATTR_MAPPED))
                mapped.push_back(i);
        }
        reader.readEndElement("XLink");
    }
    setFlag(LinkRestoreLabel,restoreLabel);

    if (name.empty()) {
        setValue(nullptr);
        return;
    }

    // Its own file's version is in the history the document reads after its
    // objects: named now, resolved in afterRestore().
    if (self && !file.empty()) {
        aboutToSetValue();
        setFlag(LinkDetached, false);
        _pcLink = nullptr;
        _restoreSelf = true;
        objectName = std::move(name);
        setSubValues(std::move(subs), std::move(shadows));
        _mapped = std::move(mapped);
        hasSetValue();
        return;
    }

    if (live) {
        if (auto obj = live->getObject(name.c_str())) {
            setValue(obj, std::move(subs), std::move(shadows));
            _mapped = std::move(mapped);
            return;
        }
    }

    if(!file.empty() || (!object && !name.empty())) {
        this->stamp = stampAttr;
        setValue(std::move(file),std::move(name),std::move(subs),std::move(shadows));
    }else
        setValue(object,std::move(subs),std::move(shadows));
    _mapped = std::move(mapped);

    // Not through the library, and not at its old path either: broken, with
    // the library named (3.6 step 4).
    if (!libReport.empty() && _libFolder.empty()) {
        const std::string full = getFullPath();
        if (full.empty() || !QFileInfo(QString::fromUtf8(full.c_str())).exists()) {
            static std::set<std::string> warned;
            if (warned.insert(getFullName() + "/" + libReport).second)
                FC_WARN(getFullName() << ": " << libReport);
        }
    }
}

Property *PropertyXLink::CopyOnImportExternal(
        const std::map<std::string,std::string> &nameMap) const
{
    auto owner = Base::freecad_dynamic_cast<const DocumentObject>(getContainer());
    if(!owner || !owner->getDocument() || !_pcLink || !_pcLink->isAttachedToDocument())
        return nullptr;

    auto subs = updateLinkSubs(_pcLink,_SubList,
                    &tryImportSubName,owner->getDocument(),nameMap);
    auto linked = tryImport(owner->getDocument(),_pcLink,nameMap);
    if(subs.empty() && linked==_pcLink)
        return nullptr;

    std::unique_ptr<PropertyXLink> p(new PropertyXLink);
    copyTo(*p,linked,&subs);
    return p.release();
}

Property *PropertyXLink::CopyOnLinkReplace(const App::DocumentObject *parent,
        App::DocumentObject *oldObj, App::DocumentObject *newObj) const
{
    auto res = tryReplaceLinkSubs(getContainer(),_pcLink,parent,oldObj,newObj,_SubList);
    if(!res.first)
        return nullptr;
    std::unique_ptr<PropertyXLink> p(new PropertyXLink);
    copyTo(*p,res.first,&res.second);
    return p.release();
}

Property *PropertyXLink::CopyOnLabelChange(App::DocumentObject *obj,
        const std::string &ref, const char *newLabel) const
{
    auto owner = dynamic_cast<const DocumentObject*>(getContainer());
    if(!owner || !owner->getDocument() || !_pcLink || !_pcLink->isAttachedToDocument())
        return nullptr;
    auto subs = updateLinkSubs(_pcLink,_SubList,&updateLabelReference,obj,ref,newLabel);
    if(subs.empty())
        return nullptr;
    std::unique_ptr<PropertyXLink> p(new PropertyXLink);
    copyTo(*p,_pcLink,&subs);
    return p.release();
}

void PropertyXLink::copyTo(PropertyXLink &other,
        DocumentObject *linked, std::vector<std::string> *subs) const
{
    if(!linked)
        linked = _pcLink;
    if(linked && linked->isAttachedToDocument()) {
        other.docName = linked->getDocument()->getName();
        other.objectName = linked->getNameInDocument();
        other.docInfo.reset();
        // Kept for Paste(): the document may be gone by then -- a pinned
        // version is closed when its last pin goes (docs/TransactionLogJournal.md
        // sec 27.38), and an undo that pins again must find it by file.
        other.filePath = linked == _pcLink ? filePath : std::string();
    }else{
        other.objectName = objectName;
        other.docName.clear();
        other.docInfo = docInfo;
        other.filePath = filePath;
    }
    if(subs)
        other._SubList = std::move(*subs);
    else {
        other._SubList = _SubList;
        other._ShadowSubList = _ShadowSubList;
    }
    other._Flags = _Flags;
    other._pinVersion = _pinVersion;
    other._pinUuid = _pinUuid;
    other._liveBranch = _liveBranch;
    other._heldHash = _heldHash;
    other._heldPath = _heldPath;
    other._selfFile = _selfFile;
    other._libName = _libName;
    other._libFile = _libFile;
    other._libFolder = _libFolder;
    other._libToken = _libToken;
}

void PropertyXLink::getLinkIdentity(std::string &doc, std::string &obj) const
{
    if (_pcLink && _pcLink->isAttachedToDocument()) {
        doc = _pcLink->getDocument()->getName();
        obj = _pcLink->getNameInDocument();
    }
    else {
        doc = docName;
        obj = objectName;
    }
}

bool PropertyXLink::isSame(const Property &other) const
{
    if (&other == this)
        return true;
    if (!other.isDerivedFrom(PropertyXLink::getClassTypeId())
            || getScope() != static_cast<const PropertyLinkBase*>(&other)->getScope())
        return false;
    auto &o = static_cast<const PropertyXLink&>(other);
    std::string doc, obj, otherDoc, otherObj;
    getLinkIdentity(doc, obj);
    o.getLinkIdentity(otherDoc, otherObj);
    return doc == otherDoc && obj == otherObj
        && filePath == o.filePath
        && _SubList == o._SubList
        && _pinVersion == o._pinVersion && _pinUuid == o._pinUuid
        && _liveBranch == o._liveBranch && _heldHash == o._heldHash;
}

Property *PropertyXLink::Copy() const
{
    std::unique_ptr<PropertyXLink> p(new PropertyXLink);
    copyTo(*p);
    return p.release();
}

void PropertyXLink::Paste(const Property &from)
{
    if(!from.isDerivedFrom(PropertyXLink::getClassTypeId()))
        THROWM(Base::TypeError, "Incompatible property to paste to")

    LinkBaseExtension::AsItWas asItWas;
    const auto &other = static_cast<const PropertyXLink&>(from);
    // The pin first: resolving the value reads it.
    _pinVersion = other._pinVersion;
    _pinUuid = other._pinUuid;
    _liveBranch = other._liveBranch;
    _heldHash = other._heldHash;
    _heldPath = other._heldPath;
    _selfFile = other._selfFile;
    _libName = other._libName;
    _libFile = other._libFile;
    _libFolder = other._libFolder;
    _libToken = other._libToken;
    auto doc = other.docName.empty() ? nullptr : GetApplication().getDocument(other.docName.c_str());
    if(!other.docName.empty() && (doc || other.filePath.empty())) {
        if(!doc) {
            FC_WARN("Document '" << other.docName << "' not found");
            return;
        }
        auto obj = doc->getObject(other.objectName.c_str());
        if(!obj) {
            FC_WARN("Object '" << other.docName << '#' << other.objectName << "' not found");
            return;
        }
        setValue(obj,std::vector<std::string>(other._SubList),
                 std::vector<ShadowSub>(other._ShadowSubList));
    } else
        // By file: no document was named, or the one named is gone and the
        // file it was a document of opens it again (a pinned version, 27.38).
        setValue(std::string(other.filePath),std::string(other.objectName),
                std::vector<std::string>(other._SubList),
                std::vector<ShadowSub>(other._ShadowSubList));
    setFlag(LinkAllowPartial,other.testFlag(LinkAllowPartial));
}

bool PropertyXLink::supportXLink(const App::Property *prop) {
    return prop->isDerivedFrom(PropertyXLink::getClassTypeId()) ||
        prop->isDerivedFrom(PropertyXLinkSubList::getClassTypeId()) ||
        prop->isDerivedFrom(PropertyXLinkContainer::getClassTypeId());
}

bool PropertyXLink::hasXLink(const App::Document *doc) {
    for(auto &v : _DocInfoMap) {
        if(v.second->hasXLink(doc))
            return true;
    }
    return false;
}

bool PropertyXLink::hasXLink(
        const std::vector<App::DocumentObject*> &objs, std::vector<App::Document*> *unsaved)
{
    std::set<App::Document*> docs;
    bool ret = false;
    for(auto o : objs) {
        if(o && o->isAttachedToDocument() && docs.insert(o->getDocument()).second) {
            if(!hasXLink(o->getDocument()))
                continue;
            if(!unsaved)
                return true;
            ret = true;
            if(!o->getDocument()->isSaved())
                unsaved->push_back(o->getDocument());
        }
    }
    return ret;
}

void PropertyXLink::restoreDocument(const App::Document &doc) {
    DocInfo::restoreDocument(doc);
}

std::string PropertyXLink::getSnapshotPath(const App::Document* doc)
{
    QDir dir(QString::fromUtf8(doc->TransientDir.getValue()));
    return QDir::cleanPath(dir.absoluteFilePath(
               QStringLiteral("Snapshot/") + QString::fromUtf8(doc->getName())
               + QStringLiteral(".")
               + QString::fromUtf8(Document::getFileExtension(doc->getSaveSchemaVersion()))))
        .toUtf8()
        .constData();
}

PropertyXLink::SnapshotScope::SnapshotScope(const std::vector<App::DocumentObject*>& objs,
                                            bool write)
{
    if (_SnapshotDepth++ > 0)
        return;
    std::vector<App::Document*> queue;
    auto want = [&](App::Document* doc) {
        if (!doc || doc->isSaved() || doc->testStatus(Document::TempDoc)
                || _Snapshots.count(doc))
            return;
        _Snapshots[doc] = getSnapshotPath(doc);
        queue.push_back(doc);
    };
    // What the copy links to in a document never saved: another document,
    // or an object of its own document left out of it.
    std::set<const App::DocumentObject*> copied(objs.begin(), objs.end());
    std::vector<App::DocumentObject*> targets;
    for (auto obj : objs) {
        if (!obj || !obj->isAttachedToDocument())
            continue;
        targets.clear();
        xlinkTargets(obj, targets);
        for (auto target : targets) {
            if (target && (target->getDocument() != obj->getDocument() || !copied.count(target)))
                want(target->getDocument());
        }
    }
    // And what those link to: a snapshot has its links written the same way.
    for (std::size_t i = 0; i < queue.size(); ++i) {
        for (auto obj : queue[i]->getObjects()) {
            targets.clear();
            xlinkTargets(obj, targets);
            for (auto target : targets) {
                if (target && target->getDocument() != queue[i])
                    want(target->getDocument());
            }
        }
    }
    if (!write)
        return;
    for (auto doc : queue) {
        const std::string& path = _Snapshots[doc];
        try {
            QDir().mkpath(QFileInfo(QString::fromUtf8(path.c_str())).absolutePath());
            doc->saveCopy(path.c_str(), false);
        }
        catch (Base::Exception& e) {
            FC_ERR("cannot write the snapshot of " << doc->getName() << " to " << path << ": "
                                                   << e.what());
        }
    }
}

PropertyXLink::SnapshotScope::~SnapshotScope()
{
    if (--_SnapshotDepth == 0)
        _Snapshots.clear();
}

namespace {
/** The links no DocInfo holds -- into a document never saved, or of an
 * owner never saved -- as owner and linked document: a dependency all the
 * same, whose save comes first (docs/LibraryPaths.md sec 12).
 */
template<class F>
void forEachUntracked(F f)
{
    for (auto link : DocInfo::untrackedLinks()) {
        auto linkedObj = link->getValue();
        if (!linkedObj || !linkedObj->isAttachedToDocument()
                || link->getScope() == LinkScope::Hidden
                || link->testStatus(Property::PropTransient)
                || link->testStatus(Property::Transient)
                || link->testStatus(Property::PropNoPersist))
            continue;
        auto obj = dynamic_cast<App::DocumentObject*>(link->getContainer());
        if (!obj || !obj->isAttachedToDocument() || !obj->getDocument())
            continue;
        if (linkedObj->getDocument() != obj->getDocument())
            f(obj->getDocument(), linkedObj->getDocument());
    }
}
}  // namespace

std::map<App::Document*,std::set<App::Document*> >
PropertyXLink::getDocumentOutList(App::Document *doc) {
    std::map<App::Document*,std::set<App::Document*> > ret;

    for(auto &v : _DocInfoMap) {
        for(auto link : v.second->links) {
            if(!v.second->pcDoc
                    || link->getScope() == LinkScope::Hidden
                    || link->testStatus(Property::PropTransient)
                    || link->testStatus(Property::Transient)
                    || link->testStatus(Property::PropNoPersist))
                continue;
            auto obj = dynamic_cast<App::DocumentObject*>(link->getContainer());
            if(!obj || !obj->isAttachedToDocument() || !obj->getDocument())
                continue;
            if(doc && obj->getDocument()!=doc)
                continue;
            ret[obj->getDocument()].insert(v.second->pcDoc);
        }
    }
    forEachUntracked([&](App::Document* owner, App::Document* linked) {
        if (!doc || owner == doc)
            ret[owner].insert(linked);
    });
    return ret;
}

std::map<App::Document*, PropertyXLink::LinkedDocument>
PropertyXLink::getLinkedDocuments(App::Document* doc)
{
    std::map<App::Document*, LinkedDocument> ret;
    for (auto& v : _DocInfoMap) {
        for (auto link : v.second->links) {
            if (!v.second->pcDoc
                    || link->getScope() == LinkScope::Hidden
                    || link->testStatus(Property::PropTransient)
                    || link->testStatus(Property::Transient)
                    || link->testStatus(Property::PropNoPersist))
                continue;
            auto obj = dynamic_cast<App::DocumentObject*>(link->getContainer());
            if (!obj || !obj->isAttachedToDocument() || obj->getDocument() != doc)
                continue;
            auto& linked = ret[v.second->pcDoc];
            if (link->_libName.empty())
                linked.library = false;
            else if (linked.libName.empty()) {
                linked.libName = link->_libName;
                linked.libFile = link->_libFile;
            }
        }
    }
    // Set with no file: never a library link.
    forEachUntracked([&](App::Document* owner, App::Document* linked) {
        if (owner == doc)
            ret[linked].library = false;
    });
    return ret;
}

std::map<App::Document*,std::set<App::Document*> >
PropertyXLink::getDocumentInList(App::Document *doc) {
    std::map<App::Document*,std::set<App::Document*> > ret;
    for(auto &v : _DocInfoMap) {
        if(!v.second->pcDoc || (doc && doc!=v.second->pcDoc))
            continue;
        auto &docs = ret[v.second->pcDoc];
        for(auto link : v.second->links) {
            if(link->getScope() == LinkScope::Hidden
                    || link->testStatus(Property::PropTransient)
                    || link->testStatus(Property::Transient)
                    || link->testStatus(Property::PropNoPersist))
                continue;
            auto obj = dynamic_cast<App::DocumentObject*>(link->getContainer());
            if(obj && obj->isAttachedToDocument() && obj->getDocument())
                docs.insert(obj->getDocument());
        }
    }
    forEachUntracked([&](App::Document* owner, App::Document* linked) {
        if (!doc || linked == doc)
            ret[linked].insert(owner);
    });
    return ret;
}

PyObject *PropertyXLink::getPyObject()
{
    if(!_pcLink)
        Py_Return;
    const auto &subs = getSubValues(testFlag(LinkNewElement));
    if(subs.empty())
        return _pcLink->getPyObject();
    Py::Tuple ret(2);
    ret.setItem(0,Py::Object(_pcLink->getPyObject(),true));
    PropertyString propString;
    if (subs.size() == 1) {
        propString.setValue(subs.front());
        ret.setItem(1,Py::asObject(propString.getPyObject()));
    } else {
        Py::List list(subs.size());
        int i = 0;
        for (auto &sub : subs) {
            propString.setValue(sub);
            list[i++] = Py::asObject(propString.getPyObject());
        }
        ret.setItem(1, list);
    }
    return Py::new_reference_to(ret);
}

namespace {

/** The form `(path, object)` or `(path, object, subs)` of a link set from
 * Python (docs/LibraryPaths.md 3.3): `path` a file, or a library token
 * `%Name%/file`, and `object` the name of an object in it; `subs` a string
 * or a sequence of strings. The file is opened if it is not, and `obj` is
 * its object. False when `value` is not in this form: its first item is
 * not a string.
 */
bool linkByFile(PyObject* value, const PropertyContainer* container,
                DocumentObject*& obj, std::vector<std::string>& subs)
{
    if (!PyTuple_Check(value) && !PyList_Check(value))
        return false;
    Py::Sequence seq(value);
    if (seq.size() < 2 || seq.size() > 3 || !PyUnicode_Check(seq[0].ptr()))
        return false;
    if (!PyUnicode_Check(seq[1].ptr()))
        THROWM(Base::TypeError, "Expect (file, object name[, subname(s)]): the object name is a string")
    const std::string path = Py::String(seq[0].ptr()).as_std_string("utf-8");
    const std::string name = Py::String(seq[1].ptr()).as_std_string("utf-8");
    subs.clear();
    if (seq.size() == 3) {
        Py::Object pySub(seq[2].ptr());
        if (pySub.isString())
            subs.push_back(Py::String(pySub).as_std_string("utf-8"));
        else if (pySub.isSequence()) {
            Py::Sequence list(pySub);
            for (Py_ssize_t i = 0; i < list.size(); ++i) {
                Py::Object sub(list[i]);
                if (!sub.isString())
                    THROWM(Base::TypeError, "Expect only strings for the subnames")
                subs.push_back(Py::String(sub).as_std_string("utf-8"));
            }
        }
        else if (!pySub.isNone())
            THROWM(Base::TypeError, "Expect a string or a sequence of strings for the subnames")
    }

    auto owner = Base::freecad_dynamic_cast<const DocumentObject>(container);
    Document* ownerDoc = owner ? owner->getDocument() : nullptr;
    std::string full = LibraryPaths::resolveToken(path, ownerDoc);
    if (full.empty())
        FC_THROWM(Base::ValueError, "No library holds '" << path << "'");
    QFileInfo info(QString::fromUtf8(full.c_str()));
    if (info.isRelative()) {
        // Relative to the owner's file, as a link's path is.
        const char* own = ownerDoc ? ownerDoc->getFileName() : nullptr;
        if (!own || !*own)
            FC_THROWM(Base::ValueError, "'" << path << "' is relative and the owner's document "
                      "is not saved");
        info = QFileInfo(QFileInfo(QString::fromUtf8(own)).absoluteDir(), info.filePath());
        full = QDir::cleanPath(info.absoluteFilePath()).toUtf8().constData();
    }
    Document* doc = GetApplication().getDocumentByPath(
        full.c_str(), Application::PathMatchMode::MatchCanonical);
    if (!doc) {
        if (!info.exists())
            FC_THROWM(Base::ValueError, "No file '" << full << "'");
        doc = GetApplication().openDocument(full.c_str(), false);
        if (!doc)
            FC_THROWM(Base::RuntimeError, "Cannot open '" << full << "'");
    }
    obj = doc->getObject(name.c_str());
    if (!obj)
        FC_THROWM(Base::ValueError, "No object '" << name << "' in '" << full << "'");
    return true;
}

} // namespace

void PropertyXLink::setPyObject(PyObject *value) {
    OperationScope scope;   // sec 27.38
    {
        DocumentObject* obj = nullptr;
        std::vector<std::string> subs;
        if (linkByFile(value, getContainer(), obj, subs)) {
            setValue(obj, std::move(subs));
            return;
        }
    }
    if(PySequence_Check(value)) {
        Py::Sequence seq(value);
        if(seq.size()!=2)
            THROWM(Base::ValueError, "Expect input sequence of size 2")
        std::vector<std::string> subs;
        Py::Object pyObj(seq[0].ptr());
        Py::Object pySub(seq[1].ptr());
        if(pyObj.isNone()) {
            setValue(nullptr);
            return;
        } else if(!PyObject_TypeCheck(pyObj.ptr(), &DocumentObjectPy::Type))
            THROWM(Base::TypeError, "Expect the first element to be of 'DocumentObject'")
        PropertyString propString;
        if(pySub.isString()) {
            propString.setPyObject(pySub.ptr());
            subs.push_back(propString.getStrValue());
        } else if (pySub.isSequence()) {
            Py::Sequence seq(pySub);
            subs.reserve(seq.size());
            for(Py_ssize_t i=0;i<seq.size();++i) {
                Py::Object sub(seq[i]);
                if(!sub.isString())
                    THROWM(Base::TypeError, "Expect only string inside second argument")
                propString.setPyObject(sub.ptr());
                subs.push_back(propString.getStrValue());
            }
        }else
            THROWM(Base::TypeError, "Expect the second element to be a string or sequence of string")
        setValue(static_cast<DocumentObjectPy*>(pyObj.ptr())->getDocumentObjectPtr(), std::move(subs));
    } else if(PyObject_TypeCheck(value, &(DocumentObjectPy::Type))) {
        setValue(static_cast<DocumentObjectPy*>(value)->getDocumentObjectPtr());
    } else if (Py_None == value) {
        setValue(nullptr);
    } else {
        THROWM(Base::TypeError, "type must be 'DocumentObject', 'None', or '(DocumentObject, SubName)' or "
                "'DocumentObject, [SubName..])");
    }
}

const char *PropertyXLink::getSubName(bool newStyle) const {
    if(_SubList.empty() || _ShadowSubList.empty())
        return "";
    return getSubNameWithStyle(_SubList[0],_ShadowSubList[0],newStyle,tmpShadow).c_str();
}

void PropertyXLink::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> *subs, bool newStyle) const
{
    if((all||_pcScope!=LinkScope::Hidden) && _pcLink && _pcLink->isAttachedToDocument()) {
        objs.push_back(_pcLink);
        if(subs && _SubList.size()==_ShadowSubList.size())
            *subs = getSubValues(newStyle);
    }
}

void PropertyXLink::getLinksTo(std::vector<App::ObjectIdentifier> &identifiers,
                               App::DocumentObject *obj,
                               const char *subname,
                               bool all) const
{
    if (all || _pcScope != LinkScope::Hidden)
        _getLinksTo(this, identifiers,obj,subname,_pcLink,_SubList,_ShadowSubList);
}

bool PropertyXLink::adjustLink(const std::set<App::DocumentObject*> &inList) {
    if (_pcScope==LinkScope::Hidden)
        return false;
    if(!_pcLink || !_pcLink->isAttachedToDocument() || !inList.count(_pcLink))
        return false;
    auto subs = _SubList;
    auto link = adjustLinkSubs(this,inList,_pcLink,subs);
    if(link) {
        setValue(link,std::move(subs));
        return true;
    }
    return false;
}

std::vector<std::string> PropertyXLink::getSubValues(bool newStyle) const {
    assert(_SubList.size() == _ShadowSubList.size());
    std::vector<std::string> ret;
    ret.reserve(_SubList.size());
    std::string tmp;
    for(size_t i=0;i<_ShadowSubList.size();++i)
        ret.push_back(getSubNameWithStyle(_SubList[i],_ShadowSubList[i],newStyle,tmp));
    return ret;
}

std::vector<std::string> PropertyXLink::getSubValuesStartsWith(const char* starter, bool newStyle) const
{
    assert(_SubList.size() == _ShadowSubList.size());
    std::vector<std::string> ret;
    std::string tmp;
    for(size_t i=0;i<_ShadowSubList.size();++i) {
        const auto &sub = getSubNameWithStyle(_SubList[i],_ShadowSubList[i],newStyle,tmp);
        auto element = Data::findElementName(sub.c_str());
        if(element && boost::starts_with(element,starter))
            ret.emplace_back(element);
    }
    return ret;
}

void PropertyXLink::setAllowPartial(bool enable) {
    setFlag(LinkAllowPartial,enable);
    if(enable)
        return;
    auto owner = dynamic_cast<const DocumentObject*>(getContainer());
    if(!owner)
        return;
    if(!App::GetApplication().isRestoring() &&
       !owner->getDocument()->isPerformingTransaction() &&
       !_pcLink && docInfo && !filePath.empty() && !objectName.empty() &&
       (!docInfo->pcDoc || docInfo->pcDoc->testStatus(Document::PartialDoc)))
    {
        auto path = docInfo->getDocPath(filePath.c_str(),owner->getDocument(),PathResolveMode::Absolute);
        if(!path.empty())
            App::GetApplication().openDocument(path.c_str());
    }
}

//**************************************************************************
// PropertyXLinkSub
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyXLinkSub , App::PropertyXLink)
TYPESYSTEM_SOURCE(App::PropertyXLinkSubHidden , App::PropertyXLinkSub)

PropertyXLinkSub::PropertyXLinkSub(bool allowPartial, PropertyLinkBase *parent)
    :PropertyXLink(allowPartial,parent)
{

}

PropertyXLinkSub::~PropertyXLinkSub() = default;

bool PropertyXLinkSub::upgrade(Base::XMLReader &reader, const char *typeName) {
    if(strcmp(typeName, PropertyLinkSubGlobal::getClassTypeId().getName())==0 ||
       strcmp(typeName, PropertyLinkSub::getClassTypeId().getName())==0 ||
       strcmp(typeName, PropertyLinkSubChild::getClassTypeId().getName())==0)
    {
        App::PropertyLinkSub linkProp;
        linkProp.setContainer(getContainer());
        linkProp.Restore(reader);
        setValue(linkProp.getValue(),linkProp.getSubValues());
        return true;
    }
    return PropertyXLink::upgrade(reader,typeName);
}

PyObject *PropertyXLinkSub::getPyObject()
{
    if(!_pcLink)
        Py_Return;
    Py::Tuple ret(2);
    ret.setItem(0,Py::Object(_pcLink->getPyObject(),true));
    const auto &subs = getSubValues(testFlag(LinkNewElement));
    Py::List list(subs.size());
    int i = 0;
    PropertyString propString;
    for (auto &sub : subs) {
        propString.setValue(sub);
        list[i++] = Py::asObject(propString.getPyObject());
    }
    ret.setItem(1, list);
    return Py::new_reference_to(ret);
}

//**************************************************************************
// PropertyXLinkSubList
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyXLinkSubList , App::PropertyLinkBase)

//**************************************************************************
// Construction/Destruction


PropertyXLinkSubList::PropertyXLinkSubList()
{
    _pcScope = LinkScope::Global;
    setSyncSubObject(true);
}

PropertyXLinkSubList::~PropertyXLinkSubList() = default;

void PropertyXLinkSubList::setSyncSubObject(bool enable)
{
    _Flags.set((std::size_t)LinkSyncSubObject, enable);
}

int PropertyXLinkSubList::getSize() const
{
    return static_cast<int>(_Links.size());
}

void PropertyXLinkSubList::setValue(DocumentObject* lValue,const char* SubName)
{
    std::map<DocumentObject*,std::vector<std::string> > values;
    if(lValue) {
        auto &subs = values[lValue];
        if(SubName)
            subs.emplace_back(SubName);
    }
    setValues(std::move(values));
}

void PropertyXLinkSubList::setValues(
        const std::vector<DocumentObject*>& lValue,
        const std::vector<const char*>& lSubNames)
{
#define CHECK_SUB_SIZE(_l,_r) do{\
        if(_l.size()!=_r.size())\
            FC_THROWM(Base::ValueError, "object and subname size mismatch");\
    }while(0)
    CHECK_SUB_SIZE(lValue,lSubNames);
    std::map<DocumentObject*,std::vector<std::string> > values;
    int i=0;
    for(auto &obj : lValue) {
        const char *sub = lSubNames[i++];
        if(sub)
            values[obj].emplace_back(sub);
    }
    setValues(std::move(values));
}

void PropertyXLinkSubList::setValues(const std::vector<DocumentObject*>& lValue,
                                     const std::vector<std::string>& lSubNames)
{
    CHECK_SUB_SIZE(lValue,lSubNames);
    std::map<DocumentObject*,std::vector<std::string> > values;
    int i=0;
    for(auto &obj : lValue)
        values[obj].push_back(lSubNames[i++]);
    setValues(std::move(values));
}

void PropertyXLinkSubList::setSubListValues(const std::vector<PropertyLinkSubList::SubSet> &svalues) {
    std::map<DocumentObject*,std::vector<std::string> > values;
    for(auto &v : svalues) {
        auto &s = values[v.first];
        s.reserve(s.size()+v.second.size());
        s.insert(s.end(),v.second.begin(),v.second.end());
    }
    setValues(std::move(values));
}

void PropertyXLinkSubList::setValues(
        const std::map<App::DocumentObject*,std::vector<std::string> > &values)
{
    setValues(std::map<App::DocumentObject*,std::vector<std::string> >(values));
}

void PropertyXLinkSubList::setValues(
        std::map<App::DocumentObject*,std::vector<std::string> > &&values)
{
    for(auto &v : values) {
        if(!v.first || !v.first->isAttachedToDocument())
            FC_THROWM(Base::ValueError,"invalid document object");
    }

    atomic_change guard(*this);

    for (unsigned i=0; i<_Links.size(); ) {
        auto iter = values.find(_Links[i].getValue());
        if(iter == values.end()) {
            _Links.erase(_Links.begin() + i);
            continue;
        }
        _Links[i].setSubValues(std::move(iter->second));
        values.erase(iter);
        ++i;
    }

    for(auto &v : values) {
        _Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),this));
        _Links.back().setValue(v.first,std::move(v.second));
    }
    guard.tryInvoke();
}

void PropertyXLinkSubList::addValue(App::DocumentObject *obj,
        const std::vector<std::string> &subs, bool reset)
{
    addValue(obj,std::vector<std::string>(subs),reset);
}

void PropertyXLinkSubList::addValue(App::DocumentObject *obj,
        std::vector<std::string> &&subs, bool reset) {

    if(!obj || !obj->isAttachedToDocument())
        FC_THROWM(Base::ValueError,"invalid document object");

    for(auto &l : _Links) {
        if(l.getValue() == obj) {
            auto s = l.getSubValues();
            if(s.empty() || reset)
                l.setSubValues(std::move(subs));
            else {
                s.reserve(s.size()+subs.size());
                std::move(subs.begin(),subs.end(),std::back_inserter(s));
                l.setSubValues(std::move(s));
            }
            return;
        }
    }
    atomic_change guard(*this);
    _Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),this));
    _Links.back().setValue(obj,std::move(subs));
    guard.tryInvoke();
}

void PropertyXLinkSubList::setValue(DocumentObject *lValue, const std::vector<std::string> &SubList)
{
    std::map<DocumentObject *, std::vector<std::string> > values;
    if(lValue)
        values[lValue] = SubList;
    setValues(std::move(values));
}

void PropertyXLinkSubList::setValues(const std::vector<DocumentObject*> &values) {
    atomic_change guard(*this);
    _Links.clear();
    for(auto obj : values) {
        _Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),this));
        _Links.back().setValue(obj);
    }
    guard.tryInvoke();
}

void PropertyXLinkSubList::set1Value(int idx,
                                     DocumentObject *value,
                                     const std::vector<std::string> &SubList)
{
    if(idx < -1 || idx > getSize())
        THROWM(Base::RuntimeError, "index out of bound")

    if(idx < 0 || idx+1 == getSize()) {
        if(SubList.empty()) {
            addValue(value,SubList);
            return;
        }
        atomic_change guard(*this);
        _Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),this));
        _Links.back().setValue(value);
        guard.tryInvoke();
        return;
    }

    _Links[idx].setValue(value, SubList);
}

const string PropertyXLinkSubList::getPyReprString() const
{
    if (_Links.empty())
        return std::string("None");
    std::ostringstream ss;
    ss << '[';
    for(auto &link : _Links) {
        auto obj = link.getValue();
        if(!obj || !obj->isAttachedToDocument())
            continue;
        ss << "(App.getDocument('" << obj->getDocument()->getName()
           << "').getObject('" << obj->getNameInDocument() << "'),  (";
        const auto &subs = link.getSubValues();
        if(subs.empty())
            ss << "''";
        else{
            for(auto &sub : subs)
                ss << Base::Tools::pythonLiteral(sub) << ",";
        }
        ss << ")), ";
    }
    ss << ']';
    return ss.str();
}

DocumentObject *PropertyXLinkSubList::getValue() const
{
    if(!_Links.empty())
        return _Links.begin()->getValue();
    return nullptr;
}

int PropertyXLinkSubList::removeValue(App::DocumentObject *lValue)
{
    atomic_change guard(*this,false);
    int ret = 0;
    for (unsigned i=0; i<_Links.size(); ) {
        if(_Links[i].getValue() != lValue)
            ++i;
        else {
            guard.aboutToChange();
            _Links.erase(_Links.begin()+i);
            ++ret;
        }
    }
    guard.tryInvoke();
    return ret;
}

PyObject *PropertyXLinkSubList::getPyObject()
{
    Py::List list;
    for(auto &link : _Links) {
        auto obj = link.getValue();
        if(!obj || !obj->isAttachedToDocument())
            continue;

        Py::Tuple tup(2);
        tup[0] = Py::asObject(obj->getPyObject());

        const auto &subs = link.getSubValues(testFlag(LinkNewElement));
        Py::Tuple items(subs.size());
        for (std::size_t j = 0; j < subs.size(); j++) {
            items[j] = Py::String(subs[j]);
        }
        tup[1] = items;
        list.append(tup);
    }
    return Py::new_reference_to(list);
}

void PropertyXLinkSubList::setPyObject(PyObject *value)
{
    // One link by its file (docs/LibraryPaths.md 3.3).
    {
        DocumentObject* obj = nullptr;
        std::vector<std::string> subs;
        if (linkByFile(value, getContainer(), obj, subs)) {
            this->setValue(obj, subs);
            return;
        }
    }
    try { //try PropertyLinkSub syntax
        PropertyLinkSub dummy;
        dummy.setAllowExternal(true);
        dummy.setPyObject(value);
        this->setValue(dummy.getValue(), dummy.getSubValues());
        return;
    }
    catch (Base::TypeError&) {}

    if (!PyTuple_Check(value) && !PyList_Check(value))
        THROWM(Base::TypeError, "Invalid type. Accepts (DocumentObject, (subname...)) or sequence of such type.")
    Py::Sequence seq(value);
    std::map<DocumentObject*, std::vector<std::string> > values;
    for(Py_ssize_t i=0;i<seq.size();++i) {
        // An entry by its file says what is wrong with it itself.
        DocumentObject* byFile = nullptr;
        std::vector<std::string> fileSubs;
        if (linkByFile(seq[i].ptr(), getContainer(), byFile, fileSubs)) {
            auto &s = values[byFile];
            s.insert(s.end(), fileSubs.begin(), fileSubs.end());
            continue;
        }
        try {
            PropertyLinkSub link;
            link.setAllowExternal(true);
            link.setPyObject(seq[i].ptr());
            const auto &subs = link.getSubValues();
            auto &s = values[link.getValue()];
            s.reserve(s.size()+subs.size());
            s.insert(s.end(),subs.begin(),subs.end());
        }
        catch(Base::Exception&){
            THROWM(Base::TypeError, "Invalid type inside sequence. Must be type of (DocumentObject, (subname...)) or (file, object name, (subname...))")
        }
    }
    setValues(std::move(values));
}

void PropertyXLinkSubList::afterRestore() {
    for(auto &l : _Links)
        l.afterRestore();
}

void PropertyXLinkSubList::onContainerRestored() {
    for(auto &l : _Links)
        l.onContainerRestored();
}

void PropertyXLinkSubList::followElementReferences(const ElementEvidence &evidence)
{
    for(auto &l : _Links)
        l.followElementReferences(evidence);
}

void PropertyXLinkSubList::updateElementReference(DocumentObject *feature, bool reverse,bool notify) {
    for(auto &l : _Links)
        l.updateElementReference(feature,reverse,notify);
}

bool PropertyXLinkSubList::referenceChanged() const{
    for(auto &l : _Links) {
        if(l.referenceChanged())
            return true;
    }
    return false;
}

bool PropertyXLinkSubList::isTouched() const {
    if(PropertyLinkBase::isTouched())
        return true;
    if(_pcScope == LinkScope::Hidden)
        return false;
    for(auto &l : _Links) {
        if(l.isTouched())
            return true;
    }
    return false;
}

void PropertyXLinkSubList::purgeTouched() {
    PropertyLinkBase::purgeTouched();
    for(auto &l : _Links)
        l.purgeTouched();
}

void PropertyXLinkSubList::beforeSave(Base::Writer &writer) const
{
    for (const auto &link : _Links)
        link.beforeSave(writer);
}

void PropertyXLinkSubList::Save (Base::Writer &writer) const
{
    writer.Stream() << writer.ind() << "<XLinkSubList count=\"" << _Links.size();
    if(testFlag(LinkAllowPartial))
        writer.Stream() << "\" partial=\"1";
    writer.Stream() <<"\">\n";
    writer.incInd();
    for(auto &l : _Links)
        l.Save(writer);
    writer.decInd();
    writer.Stream() << writer.ind() << "</XLinkSubList>\n" ;
}

void PropertyXLinkSubList::Restore(Base::XMLReader &reader)
{
    reader.readElement("XLinkSubList");
    setFlag(LinkAllowPartial,
                reader.hasAttribute("partial") &&
                reader.getAttributeAsInteger("partial"));
    int count = reader.getAttributeAsInteger("count");
    atomic_change guard(*this,false);
    _Links.clear();
    for(int i=0;i<count;++i) {
        _Links.push_back(new PropertyXLinkSub(false,this));
        _Links.back().Restore(reader);
    }
    reader.readEndElement("XLinkSubList");
    guard.tryInvoke();
}

Property *PropertyXLinkSubList::CopyOnImportExternal(
        const std::map<std::string,std::string> &nameMap) const
{
    std::unique_ptr<Property> copy;
    auto it = _Links.begin();
    for(;it!=_Links.end();++it) {
        copy.reset(it->CopyOnImportExternal(nameMap));
        if(copy) break;
    }
    if(!copy)
        return nullptr;
    std::unique_ptr<PropertyXLinkSubList> p(new PropertyXLinkSubList);
    for(auto iter=_Links.begin();iter!=it;++iter) {
        p->_Links.push_back(new PropertyXLinkSub);
        iter->copyTo(p->_Links.back());
    }
    p->_Links.push_back(new PropertyXLinkSub);
    static_cast<PropertyXLinkSub&>(*copy).copyTo(p->_Links.back());
    for(++it;it!=_Links.end();++it) {
        p->_Links.push_back(new PropertyXLinkSub);
        copy.reset(it->CopyOnImportExternal(nameMap));
        if(copy)
            static_cast<PropertyXLinkSub&>(*copy).copyTo(p->_Links.back());
        else
            it->copyTo(p->_Links.back());
    }
    return p.release();
}

Property *PropertyXLinkSubList::CopyOnLabelChange(App::DocumentObject *obj,
        const std::string &ref, const char *newLabel) const
{
    std::unique_ptr<Property> copy;
    auto it = _Links.begin();
    for(;it!=_Links.end();++it) {
        copy.reset(it->CopyOnLabelChange(obj,ref,newLabel));
        if(copy) break;
    }
    if(!copy)
        return nullptr;
    std::unique_ptr<PropertyXLinkSubList> p(new PropertyXLinkSubList);
    for(auto iter=_Links.begin();iter!=it;++iter) {
        p->_Links.push_back(new PropertyXLinkSub);
        iter->copyTo(p->_Links.back());
    }
    p->_Links.push_back(new PropertyXLinkSub);
    static_cast<PropertyXLinkSub&>(*copy).copyTo(p->_Links.back());
    for(++it;it!=_Links.end();++it) {
        p->_Links.push_back(new PropertyXLinkSub);
        copy.reset(it->CopyOnLabelChange(obj,ref,newLabel));
        if(copy)
            static_cast<PropertyXLinkSub&>(*copy).copyTo(p->_Links.back());
        else
            it->copyTo(p->_Links.back());
    }
    return p.release();
}

Property *PropertyXLinkSubList::CopyOnLinkReplace(const App::DocumentObject *parent,
        App::DocumentObject *oldObj, App::DocumentObject *newObj) const
{
    std::unique_ptr<Property> copy;
    PropertyXLinkSub *copied = nullptr;
    std::set<std::string> subs;
    auto it = _Links.begin();
    for(;it!=_Links.end();++it) {
        copy.reset(it->CopyOnLinkReplace(parent,oldObj,newObj));
        if(copy) {
            copied = static_cast<PropertyXLinkSub*>(copy.get());
            if(copied->getValue() == newObj) {
                for(auto &sub : copied->getSubValues())
                    subs.insert(sub);
            }
            break;
        }
    }
    if(!copy)
        return nullptr;
    std::unique_ptr<PropertyXLinkSubList> p(new PropertyXLinkSubList);
    for(auto iter=_Links.begin();iter!=it;++iter) {
        if(iter->getValue()==newObj && copied->getValue()==newObj) {
            // merge subnames in case new object already exists
            for(auto &sub : iter->getSubValues()) {
                if(subs.insert(sub).second)
                    copied->_SubList.push_back(sub);
            }
        } else {
            p->_Links.push_back(new PropertyXLinkSub);
            iter->copyTo(p->_Links.back());
        }
    }
    p->_Links.push_back(new PropertyXLinkSub);
    copied->copyTo(p->_Links.back());
    copied = &p->_Links.back();
    for(++it;it!=_Links.end();++it) {
        if((it->getValue()==newObj||it->getValue()==oldObj)
                && copied->getValue()==newObj)
        {
            // merge subnames in case new object already exists
            for(auto &sub : it->getSubValues()) {
                if(subs.insert(sub).second)
                    copied->_SubList.push_back(sub);
            }
            continue;
        }
        p->_Links.push_back(new PropertyXLinkSub);
        copy.reset(it->CopyOnLinkReplace(parent,oldObj,newObj));
        if(copy)
            static_cast<PropertyXLinkSub&>(*copy).copyTo(p->_Links.back());
        else
            it->copyTo(p->_Links.back());
    }
    return p.release();
}

Property *PropertyXLinkSubList::Copy() const
{
    PropertyXLinkSubList *p = new PropertyXLinkSubList();
    for(auto &l : _Links) {
        p->_Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),p));
        l.copyTo(p->_Links.back());
    }
    return p;
}

void PropertyXLinkSubList::Paste(const Property &from)
{
    if(!from.isDerivedFrom(PropertyXLinkSubList::getClassTypeId()))
        THROWM(Base::TypeError, "Incompatible property to paste to")

    aboutToSetValue();
    _Links.clear();
    for(auto &l : static_cast<const PropertyXLinkSubList&>(from)._Links) {
        _Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),this));
        _Links.back().Paste(l);
    }
    hasSetValue();
}

unsigned int PropertyXLinkSubList::getMemSize () const
{
    unsigned int size=0;
    for(auto &l : _Links)
        size += l.getMemSize();
   return size;
}

const std::vector<std::string> &PropertyXLinkSubList::getSubValues(App::DocumentObject *obj) const {
    for(auto &l : _Links) {
        if(l.getValue() == obj)
            return l.getSubValues();
    }
    FC_THROWM(Base::RuntimeError, "object not found");
}

std::vector<std::string> PropertyXLinkSubList::getSubValues(App::DocumentObject *obj, bool newStyle) const {
    for(auto &l : _Links) {
        if(l.getValue() == obj)
            return l.getSubValues(newStyle);
    }
    return {};
}

void PropertyXLinkSubList::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> *subs, bool newStyle) const
{
    if(all||_pcScope!=LinkScope::Hidden) {
        if(!subs) {
            objs.reserve(objs.size()+_Links.size());
            for(auto &l : _Links) {
                auto obj = l.getValue();
                if(obj && obj->isAttachedToDocument())
                    objs.push_back(obj);
            }
            return;
        }
        size_t count=0;
        for(auto &l : _Links) {
            auto obj = l.getValue();
            if(obj && obj->isAttachedToDocument())
                count += std::max((int)l.getSubValues().size(), 1);
        }
        if(!count) {
            objs.reserve(objs.size()+_Links.size());
            for(auto &l : _Links) {
                auto obj = l.getValue();
                if(obj && obj->isAttachedToDocument())
                    objs.push_back(obj);
            }
            return;
        }

        objs.reserve(objs.size()+count);
        subs->reserve(subs->size()+count);
        for(auto &l : _Links) {
            auto obj = l.getValue();
            if(obj && obj->isAttachedToDocument()) {
                auto subnames = l.getSubValues(newStyle);
                if (subnames.empty())
                    subnames.emplace_back("");
                for(auto &sub : subnames) {
                    objs.push_back(obj);
                    subs->push_back(std::move(sub));
                }
            }
        }
    }
}

void PropertyXLinkSubList::getLinksTo(std::vector<App::ObjectIdentifier> &identifiers,
                                      App::DocumentObject *obj,
                                      const char *subname,
                                      bool all) const
{
    if (all || _pcScope != LinkScope::Hidden) {
        for(auto &l : _Links)
            _getLinksTo(this, identifiers,obj,subname,l._pcLink,l._SubList,l._ShadowSubList,true);
    }
}

void PropertyXLinkSubList::breakLink(App::DocumentObject *obj, bool clear) {
    if(clear && getContainer()==obj) {
        setValue(nullptr);
        return;
    }
    atomic_change guard(*this,false);
    for(auto &l : _Links) {
        if(l.getValue() == obj) {
            try {
                guard.aboutToChange();
                l.setValue(nullptr);
            } CATCH_ON_BREAK_LINK(this);
        }
    }
    guard.tryInvoke();
}

bool PropertyXLinkSubList::adjustLink(const std::set<App::DocumentObject*> &inList) {
    if (_pcScope==LinkScope::Hidden)
        return false;
    std::map<App::DocumentObject*,std::vector<std::string> > values;
    bool touched = false;
    int count=0;
    for(auto &l : _Links) {
        auto obj = l.getValue();
        if(!obj || !obj->isAttachedToDocument()) {
            ++count;
            continue;
        }
        if(inList.count(obj) && adjustLinkSubs(this,inList,obj,l._SubList,&values))
            touched = true;
    }
    if(touched) {
        decltype(_Links) tmp;
        if(count) {
            // XLink allows detached state, i.e. with closed external document. So
            // we need to preserve empty link
            for (unsigned i=0; i<_Links.size(); ++i) {
                auto it = _Links.begin()+i;
                if(!it->getValue())
                    tmp.transfer(tmp.end(),it,_Links);
                else
                    ++i;
            }
        }
        setValues(std::move(values));
        _Links.transfer(_Links.end(),tmp.begin(),tmp.end(), tmp);
    }
    return touched;
}

int PropertyXLinkSubList::checkRestore(std::string *msg) const {
    for(auto &l : _Links) {
        int res;
        if((res = l.checkRestore(msg)))
            return res;
    }
    return 0;
}

bool PropertyXLinkSubList::upgrade(Base::XMLReader &reader, const char *typeName) {
    if(strcmp(typeName, PropertyLinkListGlobal::getClassTypeId().getName())==0 ||
       strcmp(typeName, PropertyLinkList::getClassTypeId().getName())==0 ||
       strcmp(typeName, PropertyLinkListChild::getClassTypeId().getName())==0)
    {
        PropertyLinkList linkProp;
        linkProp.setContainer(getContainer());
        linkProp.Restore(reader);
        setValues(linkProp.getValues());
        return true;
    } else if (strcmp(typeName, PropertyLinkSubListGlobal::getClassTypeId().getName())==0 ||
               strcmp(typeName, PropertyLinkSubList::getClassTypeId().getName())==0 ||
               strcmp(typeName, PropertyLinkSubListChild::getClassTypeId().getName())==0)
    {
        PropertyLinkSubList linkProp;
        linkProp.setContainer(getContainer());
        linkProp.Restore(reader);
        std::map<DocumentObject *, std::vector<std::string> > values;
        const auto &objs = linkProp.getValues();
        const auto &subs = linkProp.getSubValues();
        assert(objs.size() == subs.size());
        for(size_t i=0;i<objs.size();++i)
            values[objs[i]].push_back(subs[i]);
        setValues(std::move(values));
        return true;
    }
    _Links.clear();
    _Links.push_back(new PropertyXLinkSub(testFlag(LinkAllowPartial),this));
    if(!_Links.back().upgrade(reader,typeName)) {
        _Links.clear();
        return false;
    }
    return true;
}

void PropertyXLinkSubList::setAllowPartial(bool enable) {
    setFlag(LinkAllowPartial,enable);
    for(auto &l : _Links)
        l.setAllowPartial(enable);
}

bool PropertyXLinkSubList::isSame(const Property &other) const
{
    if (&other == this)
        return true;
    if (!other.isDerivedFrom(PropertyXLinkSubList::getClassTypeId())
            || getScope() != static_cast<const PropertyLinkBase*>(&other)->getScope())
        return false;
    auto &o = static_cast<const PropertyXLinkSubList&>(other);
    if (_Links.size() != o._Links.size())
        return false;
    auto it = _Links.begin();
    auto it2 = o._Links.begin();
    for (; it != _Links.end(); ++it, ++it2) {
        if (!it->isSame(*it2))
            return false;
    }
    return true;
}

void PropertyXLinkSubList::hasSetChildValue(Property &) {
    if(!signalCounter)
        hasSetValue();
}

void PropertyXLinkSubList::aboutToSetChildValue(Property &) {
    if(!signalCounter || !hasChanged) {
        aboutToSetValue();
        if(signalCounter)
            hasChanged = true;
    }
}

std::vector<App::DocumentObject*> PropertyXLinkSubList::getValues() const
{
    std::vector<DocumentObject*> xLinks;
    getLinks(xLinks);
    return(xLinks);
}

//**************************************************************************
// PropertyXLinkList
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE(App::PropertyXLinkList , App::PropertyXLinkSubList)

//**************************************************************************
// Construction/Destruction

PropertyXLinkList::PropertyXLinkList() = default;

PropertyXLinkList::~PropertyXLinkList() = default;

PyObject *PropertyXLinkList::getPyObject()
{
    for(auto &link : _Links) {
        auto obj = link.getValue();
        if(!obj || !obj->isAttachedToDocument())
            continue;
        if(link.hasSubName())
            return PropertyXLinkSubList::getPyObject();
    }

    Py::List list;
    for(auto &link : _Links) {
        auto obj = link.getValue();
        if(!obj || !obj->isAttachedToDocument())
            continue;
        list.append(Py::asObject(obj->getPyObject()));
    }
    return Py::new_reference_to(list);
}

void PropertyXLinkList::setPyObject(PyObject *value)
{
    try { //try PropertyLinkList syntax
        PropertyLinkList dummy;
        dummy.setAllowExternal(true);
        dummy.setPyObject(value);
        this->setValues(dummy.getValues());
        return;
    }
    catch (Base::Exception&) {}

    PropertyXLinkSubList::setPyObject(value);
}

//**************************************************************************
// PropertyXLinkContainer
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
TYPESYSTEM_SOURCE_ABSTRACT(App::PropertyXLinkContainer , App::PropertyLinkBase)

PropertyXLinkContainer::PropertyXLinkContainer() {
    _pcScope = LinkScope::Global;
    _LinkRestored = false;
}

PropertyXLinkContainer::~PropertyXLinkContainer() = default;

void PropertyXLinkContainer::afterRestore() {
    _DocMap.clear();
    if(!_XLinkRestores)
        return;
    _Deps.clear();
    for(auto &info : *_XLinkRestores) {
        auto obj = info.xlink->getValue();
        if(!obj) {
            // Its file was not found: kept as a plain link keeps its, and
            // saved again while what is held names the document (register
            // 1072). Dropped here, the next save wrote no link, and what read
            // the file did not find it when it was back.
            // Those kept before stay: a value put back into a live property
            // (a step of the log) is a copy's, which has none of them.
            const char *file = info.xlink->getFilePath();
            const char *name = info.xlink->getObjectName();
            bool kept = !file || !*file || !name || !*name;
            for(auto &had : _XLinksLost) {
                if(kept)
                    break;
                kept = had.xlink && boost::equals(had.xlink->getFilePath(), file)
                    && boost::equals(had.xlink->getObjectName(), name);
            }
            if(kept)
                continue;
            if(info.docName.empty()) {
                // A document is named once, at the first link into it: the
                // others into the same file are into that document
                auto named = [&](const RestoreInfo &other) {
                    if(other.docName.empty() || !other.xlink
                            || !boost::equals(other.xlink->getFilePath(), file))
                        return false;
                    info.docName = other.docName;
                    info.docLabel = other.docLabel;
                    return true;
                };
                bool found = false;
                for(auto &other : _XLinksLost) {
                    if((found = named(other)))
                        break;
                }
                for(auto &other : *_XLinkRestores) {
                    if(found || (found = named(other)))
                        break;
                }
            }
            _XLinksLost.push_back(std::move(info));
            continue;
        }
        if(!info.docName.empty()) {
            if(info.docName != obj->getDocument()->getName())
                _DocMap[info.docName] = obj->getDocument()->getName();
            if(info.docLabel != obj->getDocument()->Label.getValue())
                _DocMap[App::quote(info.docLabel)] = obj->getDocument()->Label.getValue();
        }
        if(_Deps.insert(std::make_pair(obj,info.xlink->getScope()==LinkScope::Hidden)).second) {
            _XLinks[obj->getFullName()] = std::move(info.xlink);
            onAddDep(obj);
        }
    }
    _XLinkRestores.reset();
}

void PropertyXLinkContainer::breakLink(App::DocumentObject *obj, bool clear) {
    if(!obj || !obj->isAttachedToDocument())
        return;
    auto owner = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    if(!owner || !owner->isAttachedToDocument())
        return;
    if(!clear || obj!=owner) {
        auto it = _Deps.find(obj);
        if(it == _Deps.end())
            return;
        aboutToSetValue();
        _onBreakLink(obj);
        if (obj->getDocument() != owner->getDocument())
            _XLinks.erase(obj->getFullName());
        else if (!it->second)
            obj->_removeBackLink(owner);
        _Deps.erase(it);
        onRemoveDep(obj);
        hasSetValue();
        return;
    }
    if(obj!=owner)
        return;
    for(auto &v : _Deps) {
        auto key = v.first;
        if(!key || !key->isAttachedToDocument())
            continue;
        _onBreakLink(key);
        if(!v.second && key->getDocument()==owner->getDocument())
            key->_removeBackLink(owner);
    }
    _XLinks.clear();
    _XLinksLost.clear();
    _Deps.clear();
}

bool PropertyXLinkContainer::namesDocument(const std::string &, const std::string &) const {
    return true;
}

std::vector<const PropertyXLinkContainer::RestoreInfo*> PropertyXLinkContainer::lostToSave() const {
    std::vector<const RestoreInfo*> res;
    for(auto &info : _XLinksLost) {
        if(!info.xlink)
            continue;
        // While what the property holds names the document, by the names the
        // file had for it: nothing resolved that text here, so it stands as
        // it was read, also where the file was opened since under another
        // name
        if(!namesDocument(info.docName, info.docLabel))
            continue;
        // Found since under those names and held among the found: said there
        if(auto obj = info.xlink->getValue()) {
            auto doc = obj->getDocument();
            if(doc && _XLinks.count(obj->getFullName())
                   && (info.docName.empty()
                       || (info.docName == doc->getName()
                           && info.docLabel == doc->Label.getValue())))
                continue;
        }
        res.push_back(&info);
    }
    return res;
}

bool PropertyXLinkContainer::hasXLinks() const {
    return !_XLinks.empty() || !lostToSave().empty();
}

int PropertyXLinkContainer::checkRestore(std::string *msg) const {
    if(_LinkRestored) {
        for(auto &v : _XLinks) {
            int res = v.second->checkRestore(msg);
            if(res)
                return res;
        }
    }
    return 0;
}

void PropertyXLinkContainer::Save (Base::Writer &writer) const {

    // The links kept though their file was not found (register 1072), behind
    // the others
    const auto lost = lostToSave();

    writer.Stream() << writer.ind() << "<XLinks count=\"" << _XLinks.size() + lost.size();

    std::map<App::Document*,int> docSet;
    // A document that is not here, by the name and the label the file had
    // for it
    std::vector<std::pair<const RestoreInfo*,int> > lostDocs;
    auto owner = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    if(owner && !owner->isExporting()) {
        // Document name and label can change on restore, we shall record the
        // current document name and label and pair it with the associated
        // xlink, so that we can restore them correctly.
        int i=-1;
        for(auto &v : _XLinks) {
            ++i;
            auto obj = v.second->getValue();
            if(obj && obj->getDocument())
                docSet.insert(std::make_pair(obj->getDocument(),i));
        }
        std::set<std::string> said;
        for(auto info : lost) {
            ++i;
            if(!info->docName.empty() && said.insert(info->docName).second)
                lostDocs.emplace_back(info,i);
        }

        if(!docSet.empty() || !lostDocs.empty())
            writer.Stream() << "\" docs=\"" << docSet.size() + lostDocs.size();
    }

    std::ostringstream ss;
    int hidden = 0;
    int i=-1;
    for(auto &v : _XLinks) {
        ++i;
        if(v.second->getScope() == LinkScope::Hidden) {
            ss << i << ' ';
            ++hidden;
        }
    }
    for(auto info : lost) {
        ++i;
        if(info->xlink->getScope() == LinkScope::Hidden) {
            ss << i << ' ';
            ++hidden;
        }
    }
    if(hidden)
        writer.Stream() << "\" hidden=\"" << ss.str();

    writer.Stream() << "\">\n";
    writer.incInd();

    for(auto &v : docSet) {
        writer.Stream() << writer.ind() << "<DocMap "
            << "name=\"" << v.first->getName()
            << "\" label=\"" << encodeAttribute(v.first->Label.getValue())
            << "\" index=\"" << v.second << "\"/>\n";
    }
    for(auto &v : lostDocs) {
        writer.Stream() << writer.ind() << "<DocMap "
            << "name=\"" << encodeAttribute(v.first->docName)
            << "\" label=\"" << encodeAttribute(v.first->docLabel)
            << "\" index=\"" << v.second << "\"/>\n";
    }

    for(auto &v : _XLinks)
        v.second->Save(writer);
    for(auto info : lost)
        info->xlink->Save(writer);
    writer.decInd();

    writer.Stream() << writer.ind() << "</XLinks>\n";
}

void PropertyXLinkContainer::Restore(Base::XMLReader &reader) {
    reader.readElement("XLinks");
    auto count = reader.getAttributeAsUnsigned("count");
    _XLinkRestores = std::make_unique<std::vector<RestoreInfo>>();
    // By their place among the links, which are read after them
    std::set<unsigned long> hidden;
    std::map<unsigned long, std::pair<std::string, std::string>> docs;

    if(reader.hasAttribute("hidden")) {
        const char *attr = reader.getAttribute("hidden");
        bio::stream<bio::array_source> iss(attr, std::strlen(attr));
        int index;
        while(iss >> index) {
            if(index>=0 && index<static_cast<int>(count))
                hidden.insert(index);
        }
    }

    if(reader.hasAttribute("docs")) {
        auto docCount = reader.getAttributeAsUnsigned("docs");
        _DocMap.clear();
        for(unsigned i=0;i<docCount;++i) {
            reader.readElement("DocMap");
            auto index = reader.getAttributeAsUnsigned("index");
            if(index>=count) {
                FC_ERR(propertyName(this) << " invalid document map entry");
                continue;
            }
            auto &doc = docs[index];
            doc.first = reader.getAttribute("name");
            doc.second = reader.getAttribute("label");
        }
    }

    for(unsigned long i=0;i<count;++i) {
        _XLinkRestores->emplace_back();
        auto &info = _XLinkRestores->back();
        info.hidden = hidden.count(i) != 0;
        auto doc = docs.find(i);
        if(doc != docs.end()) {
            info.docName = doc->second.first;
            info.docLabel = doc->second.second;
        }
        info.xlink.reset(createXLink());
        if(info.hidden)
            info.xlink->setScope(LinkScope::Hidden);
        info.xlink->Restore(reader);
    }
    reader.readEndElement("XLinks");
}

void PropertyXLinkContainer::aboutToSetChildValue(App::Property &prop) {
    auto xlink = Base::freecad_dynamic_cast<App::PropertyXLink>(&prop);
    if(xlink && xlink->testFlag(LinkDetached)) {
        auto obj = const_cast<App::DocumentObject*>(xlink->getValue());
        if(_Deps.erase(obj)) {
            _onBreakLink(xlink->getValue());
            onRemoveDep(obj);
        }
    }
}

void PropertyXLinkContainer::onBreakLink(DocumentObject *) {
}

void PropertyXLinkContainer::_onBreakLink(DocumentObject *obj) {
    try {
        onBreakLink(obj);
    } CATCH_ON_BREAK_LINK(this);
}

PropertyXLink *PropertyXLinkContainer::createXLink() {
    return new PropertyXLink(false,this);
}

bool PropertyXLinkContainer::isLinkedToDocument(const App::Document &doc) const {
    auto iter = _XLinks.lower_bound(doc.getName());
    if(iter != _XLinks.end()) {
        size_t len = strlen(doc.getName());
        return iter->first.size()>len
            && iter->first[len] == '#'
            && boost::starts_with(iter->first,doc.getName());
    }
    return false;
}

void PropertyXLinkContainer::updateDeps(std::map<DocumentObject*,bool> &&newDeps) {
    auto owner = Base::freecad_dynamic_cast<App::DocumentObject>(getContainer());
    if(!owner || !owner->isAttachedToDocument())
        return;
    newDeps.erase(owner);

    for(auto &v : newDeps) {
        auto obj = v.first;
        if(obj && obj->isAttachedToDocument()) {
            auto it = _Deps.find(obj);
            if(it != _Deps.end()) {
                if(v.second != it->second) {
                    if(v.second)
                        obj->_removeBackLink(owner);
                    else
                        obj->_addBackLink(owner);
                }
                _Deps.erase(it);
                continue;
            }
            if(owner->getDocument()!=obj->getDocument()) {
                auto &xlink = _XLinks[obj->getFullName()];
                if(!xlink) {
                    xlink.reset(createXLink());
                    xlink->setValue(obj);
                }
                xlink->setScope(v.second?LinkScope::Hidden:LinkScope::Global);
            }
            else if(!v.second)
                obj->_addBackLink(owner);

            onAddDep(obj);
        }
    }
    for(auto &v : _Deps) {
        auto obj = v.first;
        if(!obj || !obj->isAttachedToDocument())
            continue;
        if(obj->getDocument()==owner->getDocument()) {
            if(!v.second)
                obj->_removeBackLink(owner);
        }else
            _XLinks.erase(obj->getFullName());
        onRemoveDep(obj);
    }
    _Deps = std::move(newDeps);

    // One kept while its file was not found (register 1072): with the file
    // there since, and nothing naming its document any more, it is a link
    // nothing reads. One still lost stays, named or not: an undo may bring
    // back what names it, and only a save asks.
    for(auto it=_XLinksLost.begin();it!=_XLinksLost.end();) {
        if(it->xlink && it->xlink->getValue()
                && !namesDocument(it->docName, it->docLabel))
            it = _XLinksLost.erase(it);
        else
            ++it;
    }

    _LinkRestored = testFlag(LinkRestoring);

    if(!_LinkRestored && !testFlag(LinkDetached)) {
        for(auto it=_XLinks.begin(),itNext=it;it!=_XLinks.end();it=itNext) {
            ++itNext;
            if(!it->second->getValue())
                _XLinks.erase(it);
        }
    }
}

void PropertyXLinkContainer::clearDeps() {
    auto owner = dynamic_cast<App::DocumentObject*>(getContainer());
    if(!owner || !owner->isAttachedToDocument())
        return;
#ifndef USE_OLD_DAG
    if (!owner->testStatus(ObjectStatus::Destroy)) {
        for(auto &v : _Deps) {
            auto obj = v.first;
            if(!v.second && obj && obj->isAttachedToDocument() && obj->getDocument()==owner->getDocument())
                obj->_removeBackLink(owner);
        }
    }
#endif
    _Deps.clear();
    _XLinks.clear();
    // Those kept while their file was not found stay (register 1072): a sheet
    // clears before a value is put into it -- an undo, a step of the log --
    // and that value's text may name them. A save asks whether it does.
    _LinkRestored = false;
}

void PropertyXLinkContainer::getLinks(std::vector<App::DocumentObject *> &objs,
        bool all, std::vector<std::string> * /*subs*/, bool /*newStyle*/) const
{
    for(auto &v : _Deps) {
        if(all || !v.second)
            objs.push_back(v.first);
    }
}
