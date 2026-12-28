/***************************************************************************
 *   Copyright (c) 2011 Jürgen Riegel <juergen.riegel@web.de>              *
 *   Copyright (c) 2011 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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
# include <cassert>
#endif

#include <algorithm>
#include <atomic>
#include <cstdlib>
#include <vector>
#include <Base/Console.h>
#include <Base/ExceptionSafeCall.h>
#include <Base/Tools.h>
#include <Base/Reader.h>
#include <Base/Writer.h>

#include "Transactions.h"
#include "Actor.h"
#include "Animation.h"
#include "PropertyLinks.h"

#include "Application.h"
#include "Document.h"
#include "DocumentObject.h"
#include "Property.h"


FC_LOG_LEVEL_INIT("App",true,true)

using namespace App;
using namespace std;

namespace {
/// How deep this thread is in TransactionFollowing
thread_local int followingDepth = 0;
}

TransactionFollowing::TransactionFollowing()
{
    ++followingDepth;
}

TransactionFollowing::~TransactionFollowing()
{
    --followingDepth;
}

bool TransactionFollowing::active()
{
    return followingDepth > 0;
}

namespace {
/// The owners of the TransactionDerived this thread is in, innermost last
thread_local std::vector<const DocumentObject*> derivedOwners;
}

TransactionDerived::TransactionDerived(const DocumentObject* owner)
    : _owner(owner)
{
    derivedOwners.push_back(owner);
}

TransactionDerived::~TransactionDerived()
{
    auto it = std::find(derivedOwners.rbegin(), derivedOwners.rend(), _owner);
    if (it != derivedOwners.rend())
        derivedOwners.erase(std::next(it).base());
}

bool TransactionDerived::active(const DocumentObject* obj)
{
    return obj && std::find(derivedOwners.begin(), derivedOwners.end(), obj)
                      != derivedOwners.end();
}

namespace {
/// How deep this thread is in TransactionRecomputing
thread_local int recomputingDepth = 0;

/// Whether a write to `obj` now is one a recompute makes
bool writtenByRecompute(const DocumentObject* obj)
{
    if (TransactionRecomputing::active() || obj->isRecomputing())
        return true;
    auto doc = obj->getDocument();
    return doc && doc->testStatus(Document::Recomputing);
}
}

TransactionRecomputing::TransactionRecomputing()
{
    ++recomputingDepth;
}

TransactionRecomputing::~TransactionRecomputing()
{
    --recomputingDepth;
}

bool TransactionRecomputing::active()
{
    return recomputingDepth > 0;
}

TYPESYSTEM_SOURCE(App::Transaction, Base::Persistence)

//**************************************************************************
// Construction/Destruction

namespace {
std::atomic<long> _LiveTransactions {0};
}

long Transaction::liveCount()
{
    return _LiveTransactions.load();
}

Transaction::Transaction(int id)
{
    if(!id) id = getNewID();
    transID = id;
    Author = ActorScope::current();
    ++_LiveTransactions;
}

/**
 * A destructor.
 * A more elaborate description of the destructor.
 */
Transaction::~Transaction()
{
    --_LiveTransactions;
    auto &index = _Objects.get<0>();
    for (const auto & It : index) {
        if (It.second->status == TransactionObject::New) {
            // If an object has been removed from the document the transaction
            // status is 'New'. The 'pcNameInDocument' member serves as criterion
            // to check whether the object is part of the document or not.
            // Note, it's possible that the transaction status is 'New' while the
            // object is (again) part of the document. This usually happens when
            // a previous removal is undone.
            // Thus, if the object has been removed, i.e. the status is 'New' and
            // is still not part of the document the object must be destroyed not
            // to cause a memory leak. This usually is the case when the removal
            // of an object is not undone or when an addition is undone.

            if (It.first && !It.first->isAttachedToDocument()) {
                if (It.first->isDerivedFrom<DocumentObject>()) {
                    // #0003323: Crash when clearing transaction list
                    // It can happen that when clearing the transaction list several objects
                    // are destroyed with dependencies which can lead to dangling pointers.
                    // When setting the 'Destroy' flag of an object the destructors of link
                    // properties don't ry to remove backlinks, i.e. they don't try to access
                    // possible dangling pointers.
                    // An alternative solution is to call breakDependency inside
                    // Document::_removeObject. Make this change in v0.18.
                    const DocumentObject* obj = static_cast<const DocumentObject*>(It.first);
                    const_cast<DocumentObject*>(obj)->setStatus(ObjectStatus::Destroy, true);
                }
                delete It.first;
            }
        }
        delete It.second;
    }
}

static std::atomic<int> _TransactionID;

int Transaction::getNewID() {
    int id = ++_TransactionID;
    if(id)
        return id;
    // wrap around? really?
    return ++_TransactionID;
}

int Transaction::getLastID() {
    return _TransactionID;
}

unsigned int Transaction::getMemSize () const
{
    return 0;
}

void Transaction::Save (Base::Writer &/*writer*/) const
{
    assert(0);
}

void Transaction::Restore(Base::XMLReader &/*reader*/)
{
    assert(0);
}

int Transaction::getID() const
{
    return transID;
}

bool Transaction::isEmpty() const
{
    return _Objects.empty();
}

bool Transaction::handWrite(const TransactionalObject*& obj, int64_t& propId) const
{
    obj = nullptr;
    propId = 0;
    int hand = 0;
    for (const auto& info : _Objects.get<0>()) {
        const TransactionObject* to = info.second;
        if (to->status != TransactionObject::Chn || to->_frozen >= 0)
            return false;
        for (const auto& pd : to->_PropChangeMap) {
            if (pd.second.derived || pd.second.followed)
                continue;
            if (++hand > 1)
                return false;
            obj = info.first;
            propId = pd.first;
        }
    }
    return hand == 1;
}

bool Transaction::absorbable() const
{
    for (const auto& info : _Objects.get<0>()) {
        if (info.second->status != TransactionObject::Chn || info.second->_frozen >= 0)
            return false;
    }
    return true;
}

bool Transaction::derivedOnly() const
{
    if (!absorbable())
        return false;
    for (const auto& info : _Objects.get<0>()) {
        for (const auto& pd : info.second->_PropChangeMap) {
            if (!pd.second.derived)
                return false;
        }
    }
    return true;
}

bool Transaction::recomputesOnly() const
{
    if (!absorbable())
        return false;
    for (const auto& info : _Objects.get<0>()) {
        for (const auto& pd : info.second->_PropChangeMap) {
            if (!pd.second.derived && !pd.second.byRecompute)
                return false;
        }
    }
    return true;
}

bool Transaction::wroteByHand(const TransactionalObject* obj) const
{
    const auto& objects = _Objects.get<1>();
    auto it = objects.find(obj);
    if (it == objects.end())
        return false;
    const TransactionObject* to = it->second;
    if (to->status != TransactionObject::Chn || to->_frozen >= 0)
        return true;
    return std::any_of(to->_PropChangeMap.begin(), to->_PropChangeMap.end(),
                       [](const auto& pd) { return !pd.second.derived; });
}

bool Transaction::wroteOutsideRecompute(const TransactionalObject* obj) const
{
    const auto& objects = _Objects.get<1>();
    auto it = objects.find(obj);
    if (it == objects.end())
        return false;
    const TransactionObject* to = it->second;
    if (to->status != TransactionObject::Chn || to->_frozen >= 0)
        return true;
    return std::any_of(to->_PropChangeMap.begin(), to->_PropChangeMap.end(), [](const auto& pd) {
        // Nor a dynamic output property, whose writes never mark its object:
        // Part's shape cache, added whenever a shape is first asked for
        if (!pd.second.name.empty() && (pd.second.attr & Prop_Output) != 0)
            return false;
        return !pd.second.derived && !pd.second.byRecompute;
    });
}

bool Transaction::holdsRecomputes() const
{
    for (const auto& info : _Objects.get<0>()) {
        for (const auto& pd : info.second->_PropChangeMap) {
            if (pd.second.derived || pd.second.byRecompute)
                return true;
        }
    }
    return false;
}

bool Transaction::absorb(Transaction& later)
{
    if (!later.absorbable())
        return false;
    auto& mine = _Objects.get<1>();
    auto& theirs = later._Objects.get<0>();
    for (auto it = theirs.begin(); it != theirs.end();) {
        auto here = mine.find(it->first);
        if (here == mine.end()) {
            // Changed only later: the entry moves over whole.
            _Objects.get<0>().push_back(*it);
            it = theirs.erase(it);
            continue;
        }
        TransactionObject* to = here->second;
        TransactionObject* from = it->second;
        for (auto& pd : from->_PropChangeMap) {
            auto held = to->_PropChangeMap.find(pd.first);
            if (held != to->_PropChangeMap.end()) {
                // The earlier before stays. What is said of the write holds
                // of the two together only where it held of each, as within
                // one transaction (setProperty): a recompute's value written
                // over by hand in the later step is no recompute's, and the
                // undo's recompute and a redo over the step count it
                // (register 1027). Nobody's decision, a result or a value
                // that followed another, stays so where both were
                auto& mine = held->second;
                const auto& theirs = pd.second;
                const bool nobodys = (mine.derived || mine.followed)
                    && (theirs.derived || theirs.followed);
                mine.derived = mine.derived && theirs.derived;
                mine.followed = nobodys && !mine.derived;
                mine.byRecompute = mine.byRecompute && theirs.byRecompute;
                continue;
            }
            to->_PropChangeMap.emplace(pd.first, std::move(pd.second));
            // Given away: not the giver's to delete any more.
            pd.second.property = nullptr;
            pd.second.shared.reset();
        }
        if (to->_objectBitsBefore < 0)
            to->_objectBitsBefore = from->_objectBitsBefore;
        ++it;
    }
    return true;
}

bool Transaction::destroysObjects() const
{
    for (auto& info : _Objects.get<0>()) {
        if (info.second->status == TransactionObject::New && info.first
                && !info.first->isAttachedToDocument())
            return true;
    }
    return false;
}

void Transaction::destroyedProperties(std::vector<int64_t>& ids) const
{
    std::vector<Property*> props;
    for (auto& info : _Objects.get<0>()) {
        if (info.second->status != TransactionObject::New || !info.first
                || info.first->isAttachedToDocument())
            continue;
        props.clear();
        info.first->getPropertyList(props);
        for (auto prop : props)
            ids.push_back(prop->getID());
    }
}

Transaction* Transaction::coldCopy(const Transaction& t)
{
    auto stub = new Transaction(t.getID());
    stub->Name = t.Name;
    stub->Implicit = t.Implicit;
    stub->Origin = t.Origin;
    stub->LogSeq = t.LogSeq;
    stub->Unchanged = t.Unchanged;
    stub->Author = t.Author;   // the step's, not whoever trims the window
    stub->View = t.View;
    stub->Group = t.Group;
    stub->StateBefore = t.StateBefore;
    stub->StateAfter = t.StateAfter;
    stub->Cold = true;
    return stub;
}

void Transaction::inheritDerived(const Transaction& from)
{
    auto& byObject = from._Objects.get<1>();
    for (auto& info : _Objects.get<0>()) {
        auto it = byObject.find(info.first);
        if (it == byObject.end())
            continue;
        const auto& theirs = it->second->_PropChangeMap;
        for (auto& kv : info.second->_PropChangeMap) {
            auto found = theirs.find(kv.first);
            if (found != theirs.end()) {
                kv.second.derived = found->second.derived;
                kv.second.followed = found->second.followed;
                kv.second.byRecompute = found->second.byRecompute;
            }
        }
    }
}

void Transaction::inheritDerived(
    const std::function<bool(const TransactionalObject*, const Property*)>& derived,
    const std::function<bool(const TransactionalObject*, const Property*)>& followed)
{
    for (auto& info : _Objects.get<0>()) {
        for (auto& kv : info.second->_PropChangeMap) {
            if (!kv.second.propertyOrig)
                continue;
            if (derived(info.first, kv.second.propertyOrig))
                kv.second.derived = true;
            else if (followed(info.first, kv.second.propertyOrig))
                kv.second.followed = true;
        }
    }
}

void Transaction::addEntry(const TransactionalObject *Obj, TransactionObject *To)
{
    // Asked now, while the container is alive: a view provider names its
    // object, an object nothing
    To->_owner = Obj ? Obj->getTransactionOwner() : nullptr;
    _Objects.get<1>().emplace(Obj, To);
}

bool Transaction::hasObject(const TransactionalObject *Obj) const
{
    return !!_Objects.get<1>().count(Obj);
}

void Transaction::addOrRemoveProperty(TransactionalObject *Obj,
                                    const Property* pcProp, bool add)
{
    auto &index = _Objects.get<1>();
    auto pos = index.find(Obj);

    TransactionObject *To;

    if (pos != index.end()) {
        To = pos->second;
    }
    else {
        if (Obj)
            To = TransactionFactory::instance().createTransaction(Obj->getTypeId());
        else
            To = new TransactionObject;
        To->status = TransactionObject::Chn;
        addEntry(Obj, To);
    }

    To->addOrRemoveProperty(pcProp,add);
}

//**************************************************************************
// separator for other implementation aspects

static int _TransactionActive;
static bool _FlushingProps;

// Hold all changed property when transactions are applied. The mapped value is
// index for remembering the order. Although the property change order within
// the same object is not kept, but there is some ordering of changes between
// different objects
static std::unordered_map<Property*, int> _PendingProps;
static std::vector<TransactionalObject *> _PendingRemove;
static std::set<std::string> _TransactionDocs;
static int _PendingPropIndex;
static std::vector<std::function<void()>> _AfterTouches;

TransactionGuard::TransactionGuard(TransactionType type)
    :transactionType(type)
{
    if(_FlushingProps) {
        FC_ERR("Recursive transaction");
        return;
    }
    ++_TransactionActive;
}

TransactionGuard::~TransactionGuard()
{
    if(_FlushingProps)
        return;

    if(--_TransactionActive)
        return;

    Base::StateLocker locker(_FlushingProps);

    std::vector<std::pair<Property*,int> > props;
    props.reserve(_PendingProps.size());
    props.insert(props.end(),_PendingProps.begin(),_PendingProps.end());
    std::sort(props.begin(), props.end(),
        [](const std::pair<Property*,int> &a, const std::pair<Property*,int> &b) {
            return a.second < b.second;
        });

    std::string errMsg;

    for(auto &v : props) {
        auto prop = v.first;
        // double check if the property exists, because it may be removed
        // while we are looping.
        if(_PendingProps.count(prop)) {
            FC_LOG("transaction touch " << prop->getFullName());
            Base::exceptionSafeCall(errMsg, [](Property *prop){prop->touch();}, prop);
            if(errMsg.size()) {
                FC_ERR("Exception on finishing transaction "
                        << prop->getFullName() << ": " << errMsg);
                errMsg.clear();
            }
        }
    }
    _PendingProps.clear();
    _PendingPropIndex = 0;

    for (auto &docName : _TransactionDocs) {
        if (auto doc = GetApplication().getDocument(docName.c_str()))
            finishObjects(*doc);
    }

    auto after = std::move(_AfterTouches);
    _AfterTouches.clear();
    for (auto& fn : after) {
        Base::exceptionSafeCall(errMsg, fn);
        if (errMsg.size()) {
            FC_ERR("Exception on finishing transaction: " << errMsg);
            errMsg.clear();
        }
    }

    switch (transactionType) {
    case Undo:
        for (auto &docName : _TransactionDocs) {
            auto doc = GetApplication().getDocument(docName.c_str());
            if (!doc)
                continue;
            Base::exceptionSafeCall(errMsg, doc->signalUndo, *doc);
            if (errMsg.size()) {
                FC_ERR("Exception on signal undo " << doc->getName() << ": " << errMsg);
                errMsg.clear();
            }
        }
        Base::exceptionSafeCall(errMsg, GetApplication().signalUndo);
        if (errMsg.size()) {
            FC_ERR("Exception on signal undo: " << errMsg);
            errMsg.clear();
        }
        break;
    case Redo:
        for (auto &docName : _TransactionDocs) {
            auto doc = GetApplication().getDocument(docName.c_str());
            if (!doc)
                continue;
            Base::exceptionSafeCall(errMsg, doc->signalRedo, *doc);
            if (errMsg.size()) {
                FC_ERR("Exception on signal redo " << doc->getName() << ": " << errMsg);
                errMsg.clear();
            }
        }
        Base::exceptionSafeCall(errMsg, GetApplication().signalRedo);
        if (errMsg.size()) {
            FC_ERR("Exception on signal redo: " << errMsg);
            errMsg.clear();
        }
        break;
    default:
        break;
    }

    for (auto obj : _PendingRemove)
        delete obj;
    _PendingRemove.clear();
    _TransactionDocs.clear();
}

void TransactionGuard::afterTouches(std::function<void()> fn)
{
    if (!_TransactionActive || _FlushingProps) {
        fn();
        return;
    }
    _AfterTouches.push_back(std::move(fn));
}

void TransactionGuard::addDocument(const Document& doc)
{
    // as Transaction::apply registers the document it applies to
    if (_TransactionActive && !_FlushingProps)
        _TransactionDocs.insert(doc.getName());
}

std::vector<DocumentObject*> TransactionGuard::finishObjects(Document& doc)
{
    std::vector<DocumentObject*> finished;
    std::string errMsg;
    for (auto obj : doc.getObjects()) {
        if (obj->testStatus(ObjectStatus::PendingTransactionUpdate)) {
            Base::exceptionSafeCall(errMsg,
                    [](DocumentObject *obj){obj->onUndoRedoFinished();}, obj);
            if (errMsg.size()) {
                FC_ERR("Exception on finishing transaction "
                        << obj->getFullName() << ": " << errMsg);
                errMsg.clear();
            }
            obj->setStatus(ObjectStatus::PendingTransactionUpdate, false);
            finished.push_back(obj);
        }
    }
    return finished;
}

bool TransactionGuard::addPendingRemove(TransactionalObject *obj)
{
    if(!_TransactionActive && !_FlushingProps)
        return false;
    obj->detachFromDocument();
    _PendingRemove.push_back(obj);
    return true;
}

bool Transaction::isApplying(Property *prop)
{
    if (_TransactionActive) {
        if(prop)
            _PendingProps.insert(std::make_pair(prop, _PendingPropIndex++));
        return true;
    }

    // If we are flushing the property changes, then
    // Document::isPerformingTransaction() shall still report true. That's why
    // we return true here if prop is not given.
    if (!prop)
        return _FlushingProps;

    // Property::hasSetValue/touch() also call us (with a given prop) to see if
    // it shall notify its container about the change. Now, it is debatable if
    // we shall allow further propagation of the change notification, because
    // optimally speaking, no recomputation shall be performed while undo/redo.
    // We can stop the chain of notification after informing change of the
    // given property. This, however, may cause problem for those not
    // 'optimally' coded objects. So we didn't do that, but only remove the
    // soon to be notified property here.
    _PendingProps.erase(prop);
    return false;
}

void Transaction::removePendingProperty(Property *prop)
{
    _PendingProps.erase(prop);
}

namespace {
std::unordered_map<int64_t, TransactionCopyCache::Entry>& copyCache()
{
    // Never destroyed: at the program's exit a static map's destructor
    // destroyed the copies left in it, and each copy's ~Property() asked this
    // map, already being taken apart, to drop its id -- a crash in
    // TransactionCopyCache::take at exit (docs/HandsOnQueue.md entry 131).
    // A process ended from a script with a document open (os._exit()) leaves
    // some too, and on Windows that path still runs this library's static
    // destructors. What is left at exit goes with the process.
    static auto *cache = new std::unordered_map<int64_t, TransactionCopyCache::Entry>();
    return *cache;
}
}

void TransactionCopyCache::put(int64_t id, Entry entry)
{
    // The entry replaced dies after the map is consistent again: a copy's
    // destructor calls drop() for its own id.
    Entry old;
    auto& slot = copyCache()[id];
    std::swap(old, slot);
    slot = std::move(entry);
}

TransactionCopyCache::Entry TransactionCopyCache::take(int64_t id)
{
    Entry entry;
    auto& cache = copyCache();
    if (cache.empty())
        return entry;
    auto it = cache.find(id);
    if (it == cache.end())
        return entry;
    entry = std::move(it->second);
    cache.erase(it);
    return entry;
}

void TransactionCopyCache::dropSlow(int64_t id)
{
    Entry gone = take(id);
}

void TransactionCopyCache::dropOwner(const void* owner)
{
    std::vector<Entry> gone;
    auto& cache = copyCache();
    for (auto it = cache.begin(); it != cache.end();) {
        if (it->second.owner == owner) {
            gone.push_back(std::move(it->second));
            it = cache.erase(it);
        }
        else
            ++it;
    }
}

unsigned long TransactionCopyCache::statusOf(const Property& live)
{
    return live.getStatus() & ~(1ul << Property::Touched);
}

bool TransactionCopyCache::empty()
{
    return copyCache().empty();
}

std::size_t TransactionCopyCache::size()
{
    return copyCache().size();
}

void Transaction::apply(Document &Doc, bool forward)
{
    std::string errMsg;
    try {
        if (_TransactionActive && !_FlushingProps)
            _TransactionDocs.insert(Doc.getName());
        auto &index = _Objects.get<0>();
        for(auto &info : index) 
            info.second->applyDel(Doc, const_cast<TransactionalObject*>(info.first));
        for(auto &info : index) 
            info.second->applyNew(Doc, const_cast<TransactionalObject*>(info.first));
        for(auto &info : index) 
            info.second->applyChn(Doc, const_cast<TransactionalObject*>(info.first), forward);
        // A link written back to a preview that is gone since
        Doc.dropLinksToGonePreviews();

    }catch(Base::Exception &e) {
        e.ReportException();
        errMsg = e.what();
    }catch(std::exception &e) {
        errMsg = e.what();
    }catch(...) {
        errMsg = "Unknown exception";
    }
    if(!errMsg.empty()) {
        FC_ERR("Exception on " << (forward?"redo":"undo") << " '" 
                << Name << "':" << errMsg);
    }
}

void Transaction::addObjectNew(TransactionalObject *Obj)
{
    auto &index = _Objects.get<1>();
    auto pos = index.find(Obj);
    if (pos != index.end()) {
        if (pos->second->status == TransactionObject::Del) {
            // first remove the item from the container before deleting it
            auto second = pos->second;
            auto first = pos->first;
            index.erase(pos);
            // Created and removed here, the object is gone for good, and
            // with it whatever this transaction holds of a view of it that
            // the Gui did not take out with its own view provider (a
            // view provider's child attached to the same object, as
            // PartGui::ViewProviderCustom makes): such an entry would undo
            // nothing, and its owner is a dangling pointer that a commit
            // reads (TransactionLog's describe()). Matched on the owner kept
            // when the entry was made -- the container itself may be gone.
            auto &seq = _Objects.get<0>();
            for (auto it = seq.begin(); it != seq.end();) {
                if (it->second->_owner && it->second->_owner == Obj) {
                    delete it->second;
                    it = seq.erase(it);
                }
                else {
                    ++it;
                }
            }
            Obj->detachFromDocument();
            delete second;
            delete first;
        }
        else {
            pos->second->status = TransactionObject::New;
            pos->second->_NameInDocument = Obj->detachFromDocument();
            // move item at the end to make sure the order of removal is kept
            auto &seq = _Objects.get<0>();
            seq.relocate(seq.end(),_Objects.project<0>(pos));
        }
    }
    else {
        TransactionObject *To = TransactionFactory::instance().createTransaction(Obj->getTypeId());
        To->status = TransactionObject::New;
        To->_NameInDocument = Obj->detachFromDocument();
        addEntry(Obj, To);
    }
}

void Transaction::addObjectDel(const TransactionalObject *Obj)
{
    auto &index = _Objects.get<1>();
    auto pos = index.find(Obj);

    // is it created in this transaction ?
    if (pos != index.end() && pos->second->status == TransactionObject::New) {
        // remove completely from transaction
        delete pos->second;
        index.erase(pos);
    }
    else if (pos != index.end() && pos->second->status == TransactionObject::Chn) {
        pos->second->status = TransactionObject::Del;
    }
    else {
        TransactionObject *To = TransactionFactory::instance().createTransaction(Obj->getTypeId());
        To->status = TransactionObject::Del;
        addEntry(Obj, To);
    }
}

void Transaction::addObjectChange(const TransactionalObject *Obj, const Property *Prop)
{
    auto &index = _Objects.get<1>();
    auto pos = index.find(Obj);

    TransactionObject *To;

    if (pos != index.end()) {
        To = pos->second;
    }
    else {
        if (Obj)
            To = TransactionFactory::instance().createTransaction(Obj->getTypeId());
        else
            To = new TransactionObject;
        To->status = TransactionObject::Chn;
        addEntry(Obj, To);
    }

    To->setProperty(Prop);
}

void Transaction::addObjectFreeze(const TransactionalObject *Obj, bool wasFrozen)
{
    auto &index = _Objects.get<1>();
    auto pos = index.find(Obj);

    TransactionObject *To;

    if (pos != index.end()) {
        To = pos->second;
    }
    else {
        To = TransactionFactory::instance().createTransaction(Obj->getTypeId());
        To->status = TransactionObject::Chn;
        addEntry(Obj, To);
    }

    To->setFrozen(wasFrozen);
}


//**************************************************************************
//**************************************************************************
// TransactionObject
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE_ABSTRACT(App::TransactionObject, Base::Persistence)

//**************************************************************************
// Construction/Destruction

/**
 * A constructor.
 * A more elaborate description of the constructor.
 */
TransactionObject::TransactionObject() = default;

/**
 * A destructor.
 * A more elaborate description of the destructor.
 */
TransactionObject::~TransactionObject()
{
    for(auto &v : _PropChangeMap) {
        if (!v.second.shared)
            delete v.second.property;
    }
}

void TransactionObject::applyDel(Document & /*Doc*/, TransactionalObject * /*pcObj*/)
{
}

void TransactionObject::applyNew(Document & /*Doc*/, TransactionalObject * /*pcObj*/)
{
}

void TransactionObject::applyChn(Document &Doc, TransactionalObject *pcObj, bool /* Forward */)
{
    App::PropertyContainer *container;
    if(pcObj)
        container = pcObj;
    else
        container = &Doc;

    if (status == New || status == Chn) {
        // Property change order is not preserved, as it is recursive in nature.
        //
        // But the properties added are removed first: a property removed and
        // one of the same name added in its place, of another type, as
        // App::LinkArray swaps its inputs, must not have the old one restored
        // into the new one before that goes.
        for(auto &v : _PropChangeMap) {
            auto &data = v.second;
            if(!data.property) {
                // here means we are undoing/redoing and property add operation
                container->removeDynamicProperty(data.name.c_str());
            }
        }
        for(auto &v : _PropChangeMap) {
            auto &data = v.second;
            auto prop = const_cast<Property*>(data.propertyOrig);

            if(!data.property)
                continue;

            // getPropertyName() is specially coded to be safe even if prop has
            // been destroies. We must prepare for the case where user removed
            // a dynamic property but does not recordered as transaction.
            auto name = container->getPropertyName(prop);
            if(!name || (!data.name.empty() && data.name != name) || data.propertyType != prop->getTypeId()) {
                // Here means the original property is not found, probably removed
                if(data.name.empty()) {
                    // not a dynamic property, nothing to do
                    continue;
                }

                // It is possible for the dynamic property to be removed and
                // restored. But since restoring property is actually creating
                // a new property, the property key inside redo stack will not
                // match. So we search by name first.
                prop = container->getDynamicPropertyByName(data.name.c_str());
                if(!prop) {
                    // Still not found, re-create the property
                    prop = container->addDynamicProperty(
                            data.propertyType.getName(),
                            data.name.c_str(), data.group.c_str(), data.getDoc(),
                            data.attr, data.readonly, data.hidden);
                    if(!prop)
                        continue;
                    prop->setStatusValue(data.property->getStatus());
                }
            }

            // Many properties do not bother implement Copy() and accepts
            // derived types just fine in Paste(). So we do not enforce type
            // matching here. But instead, strengthen type checking in all
            // Paste() implementation.
            //
            // if(data.propertyType != prop->getTypeId()) {
            //     FC_WARN("Cannot " << (Forward?"redo":"undo")
            //             << " change of property " << prop->getName()
            //             << " because of type change: "
            //             << data.propertyType.getName()
            //             << " -> " << prop->getTypeId().getName());
            //     continue;
            // }
            try {
                prop->Paste(*data.property);
                prop->takeLostDocFile(*data.property);
            } catch (Base::Exception &e) {
                e.ReportException();
                FC_ERR("exception while restoring " << prop->getFullName() << ": " << e.what());
            } catch (std::exception &e) {
                FC_ERR("exception while restoring " << prop->getFullName() << ": " << e.what());
            } catch (...)
            {}
        }
    }

    // After the properties, so that a freeze taken back finds them as they
    // were. Applying it records the other way into the transaction being
    // built by this undo, which is what redo applies.
    auto obj = Base::freecad_dynamic_cast<DocumentObject>(pcObj);
    if (_frozen >= 0 && obj && (status == New || status == Chn)) {
        if (_frozen)
            obj->freeze();
        else
            obj->unfreeze();
    }
}

void TransactionObject::setFrozen(bool wasFrozen)
{
    if (_frozen < 0)
        _frozen = wasFrozen ? 1 : 0;
}

void TransactionObject::setProperty(const Property* pcProp)
{
    auto &data = _PropChangeMap[pcProp->getID()];
    if (data.followed && !TransactionFollowing::active()) {
        // Followed first and now written outside any following (sec
        // 31.25): somebody set it after all. Not by its owner's own
        // recompute, which decides no more than the following did.
        auto obj = Base::freecad_dynamic_cast<DocumentObject>(pcProp->getContainer());
        if (!obj || !obj->isRecomputing())
            data.followed = false;
    }
    if (data.derived) {
        // The same for one a recompute derived and somebody set after it, in
        // the one step: theirs, and no redo takes it back (register 927).
        // Not a write some recompute makes, which is no one's
        auto obj = Base::freecad_dynamic_cast<DocumentObject>(pcProp->getContainer());
        auto doc = obj ? obj->getDocument() : nullptr;
        if (obj && !obj->isRecomputing() && !TransactionDerived::active(obj)
                && !(doc && doc->testStatus(Document::Recomputing)))
            data.derived = false;
    }
    if (data.byRecompute) {
        // And for one a recompute wrote first, a result or not
        auto obj = Base::freecad_dynamic_cast<DocumentObject>(pcProp->getContainer());
        if (obj && !TransactionDerived::active(obj) && !writtenByRecompute(obj))
            data.byRecompute = false;
    }
    if(!data.property && data.name.empty()) {
        static_cast<DynamicProperty::PropData&>(data) = 
            pcProp->getContainer()->getDynamicPropertyData(pcProp);
        data.propertyOrig = pcProp;
        // The log's copy of the value at its last commit, when this is the
        // first write since (docs/TransactionLogJournal.md sec 25.4). A status
        // changed since, `Touched` aside, means a fresh copy: the cached one
        // is shared with the log's worker and is not written to.
        auto cached = TransactionCopyCache::take(pcProp->getID());
        // A property an Animation is playing held its rest value, the
        // design's, before this edit; the pose on show is no value of the
        // document's (docs/Animation.md sec 5.2)
        if (auto rest = Animation::restValueOf(*pcProp)) {
            data.property = rest->Copy();
            data.property->setStatusValue(pcProp->getStatus());
            data.property->takeLostDocFile(*pcProp);
        }
        else if (cached.copy && cached.copy->getTypeId() == pcProp->getTypeId()
                && cached.status == TransactionCopyCache::statusOf(*pcProp)) {
            // FC_TXNLOG_CHECK_COPIES: the copy must still be the live value,
            // or a write escaped aboutToSetValue (sec 23.6).
            static const bool check = std::getenv("FC_TXNLOG_CHECK_COPIES") != nullptr;
            // Not for a link: isSame reads the targets a detached copy names.
            // isSame alone is not enough: some types answer "different" for
            // any copy (PropertyPath always, PropertyTopoShapeList deep-copies
            // its shapes), so the serialised values decide.
            if (check && !dynamic_cast<const PropertyLinkBase*>(pcProp)
                    && !cached.copy->isSame(*pcProp) && !cached.copy->isSameContent(*pcProp))
                FC_ERR("stale log copy of " << pcProp->getFullName()
                       << ": a write escaped aboutToSetValue");
            data.shared = std::move(cached.copy);
            data.property = data.shared.get();
            data.logHash = std::move(cached.hash);
        }
        else {
            data.property = pcProp->Copy();
            data.property->setStatusValue(pcProp->getStatus());
            data.property->takeLostDocFile(*pcProp);
        }
        data.propertyType = pcProp->getTypeId();
        if (auto obj = Base::freecad_dynamic_cast<DocumentObject>(pcProp->getContainer())) {
            data.derived = obj->isRecomputing() || TransactionDerived::active(obj);
            // Sec 31.25: written because another value changed -- the
            // shape a reference names, the placement of a shape's object.
            data.followed = !data.derived && TransactionFollowing::active();
            // Register 1027: a recompute's, whatever step records it
            data.byRecompute = data.derived || writtenByRecompute(obj);
            // The touched state before this write, for the log (sec 27.58):
            // the object's as it was before the transaction first wrote to
            // it, so every op of the object in the row says the same. None
            // for a write a recompute makes -- derived or not: a binder
            // refreshed from its source, a feature's flags set as another
            // runs -- whose state is the recompute record's.
            auto doc = obj->getDocument();
            if (!doc || !doc->testStatus(Document::Recomputing)) {
                if (_objectBitsBefore < 0)
                    _objectBitsBefore = obj->getLogTouchedBits();
                data.touchedBefore = _objectBitsBefore
                    | (pcProp->hasTouchedBit() ? DocumentObject::LogPropTouched : 0);
            }
        }
    }
}

void TransactionObject::addOrRemoveProperty(const Property* pcProp, bool add)
{
    (void)add;
    if(!pcProp || !pcProp->getContainer())
        return;

    auto &data = _PropChangeMap[pcProp->getID()];
    if(!data.name.empty()) {
        if(!add && !data.property) {
            // this means add and remove the same property inside a single
            // transaction, so they cancel each other out.
            _PropChangeMap.erase(pcProp->getID());
        }
        return;
    }
    // Register 1027: added or removed while a recompute runs, it is the
    // recompute's, as a value first written then is
    const bool first = !data.property && !data.propertyOrig;
    auto owner = Base::freecad_dynamic_cast<DocumentObject>(pcProp->getContainer());
    data.byRecompute = (first || data.byRecompute) && owner && writtenByRecompute(owner);
    if(data.property) {
        if (!data.shared)
            delete data.property;
        data.shared.reset();
        data.property = nullptr;
    }
    data.propertyOrig = pcProp;
    static_cast<DynamicProperty::PropData&>(data) = 
        pcProp->getContainer()->getDynamicPropertyData(pcProp);
    // The type of an added property too: the transaction log names it in
    // the op, and a row that said `BadType` could not be replayed
    // (docs/TransactionLogJournal.md sec 30.18).
    data.propertyType = pcProp->getTypeId();
    if(add) 
        data.property = nullptr;
    else {
        data.property = pcProp->Copy();
        data.property->setStatusValue(pcProp->getStatus());
        data.property->takeLostDocFile(*pcProp);
    }
}

unsigned int TransactionObject::getMemSize () const
{
    return 0;
}

void TransactionObject::Save (Base::Writer &/*writer*/) const
{
    assert(0);
}

void TransactionObject::Restore(Base::XMLReader &/*reader*/)
{
    assert(0);
}

//**************************************************************************
//**************************************************************************
// TransactionDocumentObject
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

TYPESYSTEM_SOURCE_ABSTRACT(App::TransactionDocumentObject, App::TransactionObject)

//**************************************************************************
// Construction/Destruction

/**
 * A constructor.
 * A more elaborate description of the constructor.
 */
TransactionDocumentObject::TransactionDocumentObject() = default;

/**
 * A destructor.
 * A more elaborate description of the destructor.
 */
TransactionDocumentObject::~TransactionDocumentObject() = default;

void TransactionDocumentObject::applyDel(Document &Doc, TransactionalObject *pcObj)
{
    if (status == Del) {
        DocumentObject* obj = static_cast<DocumentObject*>(pcObj);

#ifndef USE_OLD_DAG
        //Make sure the backlinks of all linked objects are updated. As the links of the removed
        //object are never set to [] they also do not remove the backlink. But as they are 
        //not in the document anymore we need to remove them anyway to ensure a correct graph
        auto list = obj->getOutList();
        for (auto link : list)
            link->_removeBackLink(obj);
#endif

        // simply filling in the saved object
        Doc._removeObject(obj);
    }
}

void TransactionDocumentObject::applyNew(Document &Doc, TransactionalObject *pcObj)
{
    if (status == New) {
        DocumentObject* obj = static_cast<DocumentObject*>(pcObj);
        Doc._addObject(obj, _NameInDocument.c_str());

#ifndef USE_OLD_DAG
        //make sure the backlinks of all linked objects are updated
        auto list = obj->getOutList();
        for (auto link : list)
            link->_addBackLink(obj);
#endif
    }
}

//**************************************************************************
//**************************************************************************
// TransactionFactory
//++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++

App::TransactionFactory* App::TransactionFactory::self = nullptr;

TransactionFactory& TransactionFactory::instance()
{
    if (!self)
        self = new TransactionFactory;
    return *self;
}

void TransactionFactory::destruct()
{
    delete self;
    self = nullptr;
}

void TransactionFactory::addProducer (const Base::Type& type, Base::AbstractProducer *producer)
{
    producers[type] = producer;
}

/**
 * Creates a transaction object for the given type id.
 */
TransactionObject* TransactionFactory::createTransaction (const Base::Type& type) const
{
    std::map<Base::Type, Base::AbstractProducer*>::const_iterator it;
    for (it = producers.begin(); it != producers.end(); ++it) {
        if (type.isDerivedFrom(it->first)) {
            return static_cast<TransactionObject*>(it->second->Produce());
        }
    }

    assert(0);
    return nullptr;
}

// ---------------------------------------------------------------------------

namespace {
thread_local const UndoView* currentUndoView = nullptr;
}

bool UndoView::sees(const Transaction& step) const
{
    if (limited)
        return only.count(step.getID()) != 0;
    if (hide.count(step.getID()))
        return false;
    return !view || !step.View || step.View == view;
}

UndoViewScope::UndoViewScope(UndoView view)
    : mine(std::move(view))
    , previous(currentUndoView)
{
    currentUndoView = &mine;
}

UndoViewScope::~UndoViewScope()
{
    currentUndoView = previous;
}

const UndoView* UndoViewScope::current()
{
    return currentUndoView;
}
