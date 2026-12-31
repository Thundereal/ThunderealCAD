/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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
# include <algorithm>
# include <atomic>
# include <chrono>
# include <cstdlib>
# include <iterator>
# include <map>
# include <set>
# include <sstream>
#endif

#ifdef FC_HAVE_ZSTD
# include <zstd.h>
#endif

#include <Base/Console.h>
#include <QStorageInfo>
#include <Base/Exception.h>
#include <Base/FileInfo.h>
#include <Base/Interpreter.h>
#include <Base/Stream.h>
#include <Base/Uuid.h>

#include "Animation.h"
#include "CrashRecovery.h"
#include "TransactionLog.h"
#include "Actor.h"
#include "Application.h"
#include "Document.h"
#include "DocumentObject.h"
#include "Extension.h"
#include "DocumentParams.h"
#include "FileBlobManager.h"
#include "FileHistory.h"
#include "NamesOnly.h"
#include "Property.h"
#include "PropertyLinks.h"
#include "PropertyPythonObject.h"
#include "Sentence.h"
#include "Transactions.h"
#include "private/Unpack.h"
#include <Base/Parameter.h>

#ifdef FC_OS_WIN32
# ifndef NOMINMAX
#  define NOMINMAX
# endif
# include <windows.h>
#elif defined(FC_OS_MACOSX)
# include <sys/clonefile.h>
# include <sys/stat.h>
# include <unistd.h>
#elif defined(FC_OS_LINUX)
# include <fcntl.h>
# include <linux/fs.h>
# include <sys/ioctl.h>
# include <unistd.h>
#endif

FC_LOG_LEVEL_INIT("App", true, true)

using namespace App;

namespace {

const char* tierFor(bool derived)
{
    // sec 10: none records no value, cache the evictable tier, full durable
    return (derived && DocumentParams::getTransactionLogDerived() == 1) ? "cache" : "durable";
}

bool recordsValue(bool derived)
{
    return !derived || DocumentParams::getTransactionLogDerived() != 0;
}

/// A dynamic property's metadata: group, doc, then "attr[ ro][ hidden]"
/// and, with `prop`, " status=N" -- its status bits as a save writes them
/// (sec 27.67): an object a cold undo or a switch recreates gets them back,
/// CopyOnChange among them, which a copy-on-change link reads off its
/// target. A static property's status is not carried: its op has no meta.
std::string dynamicMeta(const DynamicProperty::PropData& d, const Property* prop = nullptr)
{
    std::string m = d.group;
    m += '\n';
    m += d.getDoc() ? d.getDoc() : "";
    m += '\n';
    m += std::to_string(d.attr);
    m += d.readonly ? " ro" : "";
    m += d.hidden ? " hidden" : "";
    if (prop) {
        m += " status=";
        m += std::to_string(prop->getStatus());
    }
    return m;
}

/// A `create` or `remove` op's metadata, as JSON so the store can read
/// it: the object's UID (sec 36.3) and the Python extensions it carries
/// (sec 9.2), which a recreate by type alone would not give it. Empty
/// with neither.
std::string createMeta(const DocumentObject& obj)
{
    std::string out;
    const std::string& uid = obj.getObjectUid();
    if (!uid.empty())
        out = "\"uid\":\"" + uid + "\"";
    std::string ext;
    for (auto e : obj.getExtensionsDerivedFrom(Extension::getExtensionClassTypeId())) {
        if (e && e->isPythonExtension())
            ext += std::string(ext.empty() ? "" : ",") + "\"" + e->getExtensionTypeId().getName() + "\"";
    }
    if (!ext.empty())
        out += std::string(out.empty() ? "" : ",") + "\"ext\":[" + ext + "]";
    return out.empty() ? std::string() : "{" + out + "}";
}

/// Whether a copy and the live property hold the same value, as the log
/// sees it. isSame() compares links through getLinks(), which leaves out a
/// target that has left the document -- "links to the removed B" and "links
/// to nothing" compare equal, and the change that cleared the link would be
/// dropped. A link is compared by what the log would write for it, under
/// the removed objects' names (CaptureNames, sec 24.3).
bool sameForLog(const CaptureConfig& config, const Property& copy, const Property& live)
{
    if (dynamic_cast<const PropertyLinkBase*>(&copy)) {
        CapturedValue a = captureValue(config, copy);
        CapturedValue b = captureValue(config, live);
        return a.ok && b.ok && a.fragment == b.fragment;
    }
    return copy.isSame(live);
}

/// Whether the log holds a property's value: one that is saved, and is the
/// container's own. A name over a value kept elsewhere (Property::Legacy --
/// a view provider's ShapeColor where its object holds the looks,
/// docs/ShapeAppearanceDesign.md sec 14.6.5) is logged where it is kept:
/// put back from a row of its own it would be written over what it names.
bool logged(const PropertyContainer& container, const Property& prop)
{
    const short type = container.getPropertyType(&prop);
    // A static property marked transient by status is not saved either
    // (PropertyContainer::Save); a dynamic one is, name and type.
    const bool statusTransient =
        !prop.testStatus(Property::PropDynamic) && prop.testStatus(Property::Transient);
    return !(type & Prop_Transient) && !(type & Prop_NoPersist) && !statusTransient
        && !prop.testStatus(Property::Legacy);
}

double now()
{
    return std::chrono::duration<double>(
               std::chrono::system_clock::now().time_since_epoch()).count();
}

/// What an op says about its container.
struct ContainerInfo
{
    const PropertyContainer* container;
    std::string ckind;
    long cid {0};
    std::string cname;
    std::string ctype;
};

ContainerInfo describe(Document& doc, const TransactionalObject* tobj, const std::string& nameInTxn)
{
    ContainerInfo c;
    c.container = tobj ? static_cast<const PropertyContainer*>(tobj)
                       : static_cast<const PropertyContainer*>(&doc);
    c.ctype = c.container->getTypeId().getName();
    if (auto obj = Base::freecad_dynamic_cast<const DocumentObject>(tobj)) {
        c.ckind = "obj";
        c.cid = obj->getID();
        c.cname = obj->getNameInDocument() ? obj->getNameInDocument() : nameInTxn;
    }
    else if (tobj) {
        // A view provider (sec 24.9): named by its object's id, which is
        // how a cold undo and resolvePending() find it again. One with no
        // owner keeps -1 and resolves only through the next copy.
        c.ckind = "view";
        auto owner = tobj->getTransactionOwner();
        c.cid = owner ? owner->getID() : -1;
        c.cname = owner && owner->getNameInDocument() ? owner->getNameInDocument()
                                                      : c.container->getFullName();
    }
    else {
        c.ckind = "doc";
    }
    return c;
}

/// The versions that travel in a file's copy of `store` (16.4, 13.3, 37.4
/// P1), with the retention numbers they were worked out by: what
/// finishEmbed() keeps, and what an updated folder copy is checked against
/// (sec 38.21 F3).
std::set<int64_t> travelling(TransactionStore& store, const std::vector<LogVersion>& versions,
                             long& keepNamed, long& keepSnapshots)
{
    TransactionLog::historyRetention(store, keepNamed, keepSnapshots);
    std::set<int64_t> travel;
    std::map<int64_t, int64_t> newest;
    for (const auto& v : versions)
        newest[v.branch] = v.num;
    for (const auto& kv : newest)
        travel.insert(kv.second);
    long named = 0;
    // A branch's own, and the copies' apart (register 1300)
    std::map<std::pair<int64_t, bool>, long> unnamed;
    for (auto it = versions.rbegin(); it != versions.rend(); ++it) {
        const auto& v = *it;
        if (v.kind == "named") {
            if (keepNamed <= 0 || named++ < keepNamed)
                travel.insert(v.num);
        }
        else if (keepNamed >= 0 && unnamed[{v.branch, v.ofCopy()}]++ < keepSnapshots) {
            travel.insert(v.num);
        }
    }
    for (const auto& b : store.branches()) {
        if (b.fromVersion)
            travel.insert(b.fromVersion);
    }
    // A pin names its version by number from another file (sec 27).
    const std::set<int64_t> pinned = TransactionLog::pinnedVersions(store);
    travel.insert(pinned.begin(), pinned.end());
    return travel;
}

} // namespace

/** What store() hands out: every call waits for the worker's queue to
 * drain, then forwards. A reference kept across commits stays safe, which
 * a bare reference to the store would not be.
 */
class TransactionLogCore::FlushingStore : public TransactionStore
{
public:
    explicit FlushingStore(TransactionLogCore& core) : _core(core) {}

    int64_t append(LogTransaction& txn, std::vector<LogOp>& ops) override
    { return inner().append(txn, ops); }
    void resolveAfter(int64_t txn, int idx, const std::string& hash) override
    { inner().resolveAfter(txn, idx, hash); }
    bool hasEntity(const std::string& hash) override { return inner().hasEntity(hash); }
    void putEntity(const LogEntity& entity) override { inner().putEntity(entity); }
    bool getEntity(const std::string& hash, LogEntity& entity) override
    { return inner().getEntity(hash, entity); }
    void reencodeEntity(const std::string& hash, const std::string& enc,
                        const std::string& base, const std::string& data) override
    { inner().reencodeEntity(hash, enc, base, data); }
    void retypeEntity(const std::string& hash, const std::string& kind,
                      const std::string& tier) override
    { inner().retypeEntity(hash, kind, tier); }
    void resayEntity(const std::string& hash, const std::string& enc, const std::string& data,
                     int64_t size) override
    { inner().resayEntity(hash, enc, data, size); }
    std::vector<std::string> basedOn(const std::string& hash) override
    { return inner().basedOn(hash); }
    void addRef(const std::string& entity, const LogRef& ref) override
    { inner().addRef(entity, ref); }
    std::vector<std::string> entitiesStoredAs(const std::string& enc) override
    { return inner().entitiesStoredAs(enc); }
    std::vector<LogTransaction> transactions(int64_t from, int limit) override
    { return inner().transactions(from, limit); }
    std::vector<LogOp> ops(int64_t txn) override { return inner().ops(txn); }
    std::vector<LogOp> objectSets(int64_t txn) override { return inner().objectSets(txn); }
    std::vector<int64_t> rowsWithOps(int64_t from) override { return inner().rowsWithOps(from); }
    std::vector<LogRowObject> rowObjects(int64_t from) override
    {
        return inner().rowObjects(from);
    }
    std::vector<LogRowObject> rowObjectsBetween(int64_t first, int64_t last) override
    {
        return inner().rowObjectsBetween(first, last);
    }
    std::vector<int64_t> rowsTouching(const std::vector<long>& cids) override
    {
        return inner().rowsTouching(cids);
    }
    std::vector<LogOpOwner> opOwners(int64_t txn) override
    {
        return inner().opOwners(txn);
    }
    std::vector<LogOp> containerOps(int64_t txn, const std::string& ckind, long cid, int offset,
                                    int limit) override
    {
        return inner().containerOps(txn, ckind, cid, offset, limit);
    }
    bool findOp(int64_t txn, const std::string& ckind, long cid, const std::string& prop,
                LogOp& op) override
    {
        return inner().findOp(txn, ckind, cid, prop, op);
    }
    bool getOp(int64_t txn, int idx, LogOp& op) override { return inner().getOp(txn, idx, op); }
    std::vector<LogTransaction> chain(int64_t head, int64_t from) override
    { return inner().chain(head, from); }
    std::vector<LogTransaction> history(int64_t head) override { return inner().history(head); }
    std::vector<LogRowHead> rowHeads(int64_t from) override { return inner().rowHeads(from); }
    std::vector<LogTransaction> transactionsBetween(int64_t first, int64_t last,
                                                    bool withScript) override
    { return inner().transactionsBetween(first, last, withScript); }
    std::vector<int64_t> chainSeqs(int64_t head, int64_t from) override
    { return inner().chainSeqs(head, from); }
    std::vector<int64_t> invertedBy(int64_t seq) override { return inner().invertedBy(seq); }
    std::string script(int64_t seq) override { return inner().script(seq); }
    void setGroup(const std::vector<int64_t>& seqs, int64_t group) override
    { inner().setGroup(seqs, group); }
    bool lastOpOn(const std::string& ckind, long cid, const std::string& prop, int64_t after,
                  int64_t head, LogOp& op) override
    { return inner().lastOpOn(ckind, cid, prop, after, head, op); }
    int64_t lastSeq() override { return inner().lastSeq(); }
    long maxObjectId() override { return inner().maxObjectId(); }
    std::vector<std::pair<long, std::string>> objectNames() override
    { return inner().objectNames(); }
    void addObjectNames(const std::vector<std::pair<long, std::string>>& names) override
    { inner().addObjectNames(names); }
    std::vector<std::pair<long, std::string>> objectUids() override
    { return inner().objectUids(); }
    void addObjectUids(const std::vector<std::pair<long, std::string>>& uids) override
    { inner().addObjectUids(uids); }
    std::vector<std::pair<long, long>> lastGeoIds() override { return inner().lastGeoIds(); }
    void addLastGeoIds(const std::vector<std::pair<long, long>>& ids) override
    { inner().addLastGeoIds(ids); }
    std::vector<std::tuple<long, int, long>> objectCounts() override
    { return inner().objectCounts(); }
    void addObjectCounts(const std::vector<std::tuple<long, int, long>>& counts) override
    { inner().addObjectCounts(counts); }
    std::vector<long> objectIdsInOps() override { return inner().objectIdsInOps(); }
    void removeObjectState(const std::vector<long>& ids) override
    { inner().removeObjectState(ids); }
    bool keepValue(const LogKept& kept) override { return inner().keepValue(kept); }
    bool releaseValue(const std::string& hash) override { return inner().releaseValue(hash); }
    std::vector<LogKept> keptValues() override { return inner().keptValues(); }
    void keepObject(long cid, bool keep) override { inner().keepObject(cid, keep); }
    std::vector<long> keptObjects() override { return inner().keptObjects(); }
    std::vector<std::pair<int64_t, std::string>> valuesOf(long cid,
                                                          const std::string& prop) override
    { return inner().valuesOf(cid, prop); }
    std::vector<std::string> derivedPropsOf(long cid) override
    { return inner().derivedPropsOf(cid); }
    void addStrings(const std::vector<LogString>& strings) override
    { inner().addStrings(strings); }
    std::vector<LogString> strings(const std::vector<long>& ids) override
    { return inner().strings(ids); }
    std::vector<long> stringIds() override { return inner().stringIds(); }
    void removeStrings(const std::vector<long>& ids) override { inner().removeStrings(ids); }
    void clearStrings() override { inner().clearStrings(); }
    void dropIndexes() override { inner().dropIndexes(); }
    size_t rewriteTexts(const std::function<std::string(const std::string&)>& change) override
    { return inner().rewriteTexts(change); }
    void addStringRefs(const std::string& owner,
                       const std::vector<std::pair<long, long>>& ranges) override
    { inner().addStringRefs(owner, ranges); }
    std::vector<std::pair<long, long>> stringRefs() override { return inner().stringRefs(); }
    void truncate(int64_t before) override
    {
        inner().truncate(before);
        ++_core._rewrites;
        _core.releaseBlobs();
    }
    void removeTransactions(const std::vector<int64_t>& seqs) override
    {
        inner().removeTransactions(seqs);
        ++_core._rewrites;
        _core.releaseBlobs();
    }
    void replaceTransactions(const LogTransaction& txn, std::vector<LogOp>& ops,
                             const std::vector<int64_t>& seqs, bool collect) override
    {
        inner().replaceTransactions(txn, ops, seqs, collect);
        ++_core._rewrites;
        _core.releaseBlobs();
    }
    int64_t environment(const std::string& json) override { return inner().environment(json); }
    std::string environmentJson(int64_t id) override { return inner().environmentJson(id); }
    int64_t user(const std::string& kind, const std::string& name) override
    { return inner().user(kind, name); }
    std::vector<LogUser> users() override { return inner().users(); }
    void setUserParent(int64_t user, int64_t parent) override
    { inner().setUserParent(user, parent); }
    int64_t openSession(int64_t env, int64_t user, const std::string& host,
                        const std::string& access, const std::string& uuid,
                        double opened) override
    { return inner().openSession(env, user, host, access, uuid, opened); }
    bool rowId(int64_t seq, LogRowId& id) override { return inner().rowId(seq, id); }
    int64_t findRow(const LogRowId& id) override { return inner().findRow(id); }
    void closeSession(int64_t id, double closed) override { inner().closeSession(id, closed); }
    std::vector<LogSession> sessions() override { return inner().sessions(); }
    int64_t addVersion(LogVersion& version, const std::vector<LogManifestEntry>& manifest) override
    { return inner().addVersion(version, manifest); }
    std::vector<LogVersion> versions() override { return inner().versions(); }
    int64_t lastVersion() override { return inner().lastVersion(); }
    bool getVersion(int64_t num, LogVersion& version) override
    { return inner().getVersion(num, version); }
    bool findVersion(const std::string& docxmlHash, LogVersion& version) override
    { return inner().findVersion(docxmlHash, version); }
    std::vector<LogManifestEntry> manifest(int64_t num) override { return inner().manifest(num); }
    void evictVersion(int64_t num) override
    {
        inner().evictVersion(num);
        _core.releaseBlobs();
    }
    void evictVersions(const std::vector<int64_t>& nums) override
    {
        inner().evictVersions(nums);
        _core.releaseBlobs();
    }
    void dropVersions(const std::vector<int64_t>& nums) override { inner().dropVersions(nums); }
    bool collect(const std::function<bool()>& giveWay) override
    {
        const bool through = inner().collect(giveWay);
        if (through)
            _core.releaseBlobs();
        return through;
    }
    bool uncollected() override { return inner().uncollected(); }
    void copyTo(const std::string& path) override { inner().copyTo(path); }
    void vacuum() override { inner().vacuum(); }
    double freeShare() override { return inner().freeShare(); }
    bool beginChanges() override { return inner().beginChanges(); }
    bool takeChanges(std::string& changes) override { return inner().takeChanges(changes); }
    void endChanges() override { inner().endChanges(); }
    void applyChanges(const std::string& changes) override { inner().applyChanges(changes); }
    std::vector<std::string> differences(const std::string& path) override
    { return inner().differences(path); }
    void dropTier(const std::string& tier, const std::vector<int64_t>& evict) override
    {
        inner().dropTier(tier, evict);
        _core.releaseBlobs();
    }
    LogTierEviction evictTier(const std::string& tier, uint64_t bytes, uint64_t values) override
    {
        auto r = inner().evictTier(tier, bytes, values);
        if (r.evicted)
            _core.releaseBlobs();
        return r;
    }
    bool nameVersion(int64_t num, const std::string& name) override
    {
        if (!inner().nameVersion(num, name))
            return false;
        // A named version is a full anchor (sec 23.2, 37.4 P7).
        if (!name.empty())
            _core.anchorVersion(num);
        return true;
    }
    bool commentVersion(int64_t num, const std::string& comment) override
    { return inner().commentVersion(num, comment); }
    std::vector<LogBranch> branches() override { return inner().branches(); }
    bool getBranch(int64_t id, LogBranch& branch) override
    { return inner().getBranch(id, branch); }
    bool findBranch(const std::string& name, LogBranch& branch) override
    { return inner().findBranch(name, branch); }
    int64_t addBranch(LogBranch& branch) override { return inner().addBranch(branch); }
    bool renameBranch(int64_t id, const std::string& name) override
    { return inner().renameBranch(id, name); }
    bool updateBranch(const LogBranch& branch) override { return inner().updateBranch(branch); }
    bool removeBranch(int64_t id) override { return inner().removeBranch(id); }
    std::vector<LogAccess> accesses() override { return inner().accesses(); }
    void setAccess(const LogAccess& access) override { inner().setAccess(access); }
    bool clearAccess(const std::string& kind, const std::string& name, int64_t branch) override
    { return inner().clearAccess(kind, name, branch); }
    std::vector<LogMergeRequest> mergeRequests() override { return inner().mergeRequests(); }
    int64_t addMergeRequest(LogMergeRequest& request) override
    { return inner().addMergeRequest(request); }
    bool updateMergeRequest(const LogMergeRequest& request) override
    { return inner().updateMergeRequest(request); }
    bool forwardBranch(int64_t id, int64_t head, const std::vector<int64_t>& seqs) override
    { return inner().forwardBranch(id, head, seqs); }
    void anchorVersions(const std::vector<int64_t>& seqs, int64_t to) override
    { inner().anchorVersions(seqs, to); }
    std::string getMeta(const std::string& key) override { return inner().getMeta(key); }
    void setMeta(const std::string& key, const std::string& value) override
    { inner().setMeta(key, value); }
    std::vector<std::pair<std::string, std::string>>
    metaWithPrefix(const std::string& prefix) override
    { return inner().metaWithPrefix(prefix); }
    void holdFile(int64_t seq, const std::string& hash) override { inner().holdFile(seq, hash); }
    void setHeldFileBranch(int64_t seq, int64_t branch) override
    { inner().setHeldFileBranch(seq, branch); }
    bool releaseFile(int64_t seq) override
    {
        const bool held = inner().releaseFile(seq);
        _core.releaseBlobs();
        return held;
    }
    size_t releaseOrphanFiles() override
    {
        const size_t gone = inner().releaseOrphanFiles();
        if (gone)
            _core.releaseBlobs();
        return gone;
    }
    std::vector<LogHeldFile> heldFiles() override { return inner().heldFiles(); }

private:
    TransactionStore& inner()
    {
        _core.flush();
        return *_core._store;
    }
    TransactionLogCore& _core;
};

/** The property sink (sec 23.3). Record mode claims nothing; compose
 * mode claims a property whose newest value the worker holds and no
 * pending after ref is waiting on. Whatever is not claimed is noted, so
 * the part the snapshot stores for it counts as held from then on.
 */
class TransactionLog::Sink : public Base::PropertySink
{
public:
    Sink(TransactionLog& log, bool compose) : _log(log), _compose(compose) {}

    bool claim(const Base::Persistence&, const char*, const Base::Persistence& prop,
               int64_t key) override
    {
        // Never a blob referrer (sec 23.16): its Save names the file this
        // save's own pass makes (a shape's beforeSave), and writes what
        // only the live property in its document knows (the hasher index),
        // so the value a detached copy gave the log is not its part.
        if (_compose && _log._recorded.count(key) && !_log._pending.count(key)
                && !dynamic_cast<const BlobReferrerProperty*>(&prop))
            return true;
        _log._misses.insert(key);
        return false;
    }
    bool verify() const override { return _compose && _log._verify; }
    bool composes() const override { return _compose; }

private:
    TransactionLog& _log;
    bool _compose;
};

void TransactionLog::dropUnrecorded()
{
    std::vector<int64_t> keys;
    {
        std::lock_guard<std::mutex> lock(_unrecordedMutex);
        keys.swap(_unrecorded);
    }
    for (int64_t key : keys)
        _recorded.erase(key);
}

Base::PropertySink* TransactionLog::beginSnapshot(bool compose)
{
    resolvePending();
    // What the worker could not write is not recorded -- as far as it has
    // said so far. No flush: the worker's queue may hold the last version's
    // whole write (~48.7k entities for MiSTer_binary's first snapshot), and
    // a snapshot waited for all of it on the main thread. Nothing here needs
    // it written: a claimed part is resolved on the worker, from _hashById,
    // when this version is written, after everything queued before it. A
    // value whose write fails meanwhile -- or whose whole job throws -- is
    // not held by then (writeValues), so that version fails as a whole
    // ("claimed but not held": one transaction, rolled back; its row in the
    // chain says the error) and the next snapshot, told by then, stores the
    // value as a part (docs/TransactionLogJournal.md sec 23.3). Never a
    // version written with an older value.
    dropUnrecorded();
    _misses.clear();
    _verify = DocumentParams::getTransactionLogVerify();
#ifdef FC_DEBUG
    _verify = true;
#endif
    _sink = std::make_unique<Sink>(*this, compose);
    return _sink.get();
}

TransactionLogCore::TransactionLogCore(FileHistory& history)
    : _history(history)
{
    openStore();

    // The environment row (sec 11): what App::Application::Config() knows
    // of this build, stored once and referred to by the session. Nothing
    // per-document records the kernel version today; this does.
    std::string env = "{";
    auto& config = Application::Config();
    const char* keys[] = {"ExeName", "ExeVersion", "BuildVersionMajor", "BuildVersionMinor",
                          "BuildVersionPoint", "BuildRevision", "BuildRevisionHash",
                          "BuildRevisionBranch", "BuildRevisionDate", "OCC_VERSION",
                          "PythonVersion", "QtVersion", "SystemName", nullptr};
    bool first = true;
    for (const char** k = keys; *k; ++k) {
        auto it = config.find(*k);
        if (it == config.end())
            continue;
        env += first ? "\"" : ",\"";
        first = false;
        env += *k;
        env += "\":\"";
        for (char c : it->second) {
            if (c == '"' || c == '\\')
                env += '\\';
            env += c;
        }
        env += '"';
    }
    env += '}';
    _envJson = env;
    // The desktop user (sec 30.4 P3): `host` until the privacy preference
    // names them.
    _localName = "host";
    if (DocumentParams::getTransactionLogIdentity()) {
        auto u = config.find("UserName");
        if (u != config.end() && !u->second.empty())
            _localName = u->second;
        auto h = config.find("HostName");
        if (h != config.end())
            _host = h->second;
    }
    openProcessSession();
    _worker = std::thread([this]() {
        // the log's writes read their settings before they are queued
        ParameterWorkerScope scope("TransactionLog");
        run();
    });
    liveLogs(this, true);
    FC_LOG("transaction log " << _path << " session " << _session);
}

TransactionLogCore::TransactionLogCore(FileHistory& history, const std::string& store,
                                       const std::string& blobs)
    : _history(history)
    , _path(store)
    , _readsOther(true)
    , _blobDir(blobs)
{
    // What it reads only: the counters, the names, the strings
    openStore();
    FC_LOG("transaction log reader of " << _path);
}

TransactionLogCore::~TransactionLogCore()
{
    liveLogs(this, false);
    try {
        stopWorker();
        _blobs.clear();
        closeSessions();
    }
    catch (...) {
    }
}

void TransactionLogCore::openProcessSession()
{
    // Main thread, with the store its own: at open, before the worker has
    // anything, or with the queue drained.
    _environment = _store->environment(_envJson);
    _localUser = _store->user(Actor::kindName(Actor::Local), _localName);
    _session = _store->openSession(_environment, _localUser, _host, std::string(),
                                   Base::Uuid::createUuid(), now());
    _actorSessions.clear();
    _ordinals.clear();
}

void TransactionLogCore::closeSessions()
{
    if (!_store)
        return;
    const double closed = now();
    for (const auto& s : _actorSessions)
        _store->closeSession(s.second, closed);
    _actorSessions.clear();
    if (_session)
        _store->closeSession(_session, closed);
    _session = 0;
}

namespace
{
/// What tells one login from the next: the connection when there is one,
/// else the user, who then has one session for the life of the process.
std::string actorKey(const Actor& actor)
{
    if (actor.login)
        return "#" + std::to_string(actor.login);
    return std::string(Actor::kindName(actor.kind)) + ":" + actor.name;
}
}  // namespace

int64_t TransactionLogCore::sessionOf(const Actor* actor)
{
    if (!actor || actor->kind == Actor::Local)
        return _session;
    const std::string key = actorKey(*actor);
    auto it = _actorSessions.find(key);
    if (it != _actorSessions.end())
        return it->second;
    // The first this log sees of the login: its user, made if this is the
    // first of them too, and its session. Once per login, so the wait for
    // the worker is not on any path that repeats.
    flush();
    const int64_t user = _store->user(Actor::kindName(actor->kind), actor->name);
    const int64_t session = _store->openSession(_environment, user, std::string(),
                                                actor->access, Base::Uuid::createUuid(),
                                                now());
    _actorSessions[key] = session;
    return session;
}

int64_t TransactionLogCore::forkBase(TransactionStore& other, int64_t otherHead, int64_t& ours)
{
    ours = 0;
    flush();
    // Newest first along the other's chain, a stretch of it at a time: a
    // fork parts near its head, and the walk ends at the first row both
    // hold.
    const int64_t span = 256;
    for (int64_t cur = otherHead; cur > 0;) {
        const auto rows = other.chain(cur, std::max<int64_t>(1, cur - span + 1));
        if (rows.empty())
            break;
        for (auto it = rows.rbegin(); it != rows.rend(); ++it) {
            LogRowId id;
            if (!other.rowId(it->seq, id))
                continue;
            if (const int64_t seq = _store->findRow(id)) {
                ours = seq;
                return it->seq;
            }
        }
        cur = rows.front().parent;
    }
    return 0;
}

bool TransactionLogCore::closeLogin(const Actor& actor)
{
    auto it = _actorSessions.find(actorKey(actor));
    if (it == _actorSessions.end())
        return false;
    flush();
    _store->closeSession(it->second, now());
    _actorSessions.erase(it);
    return true;
}

/** Which save a copy is of. A copy says so of the one that left no folder in its
 * values (register 987, meta `names_only`): a program from before knows nothing of
 * it, and what it saves is another save, whose values are looked through again.
 */
static std::string saveMark(TransactionStore& copy)
{
    // The word is what the values were looked through for: links too since 1023
    return copy.getMeta("save_id") + " " + copy.getMeta("version_counter") + " links";
}

void TransactionLogCore::openStore()
{
    _namesOnly = false;
    if (_readsOther) {
        _store = TransactionStore::openSQLiteReader(_path);
    }
    else {
        std::string dir = _history.directory() + "/history";
        Base::FileInfo(dir).createDirectories();
        _path = dir + "/log.db";
        _store = TransactionStore::openSQLite(_path);
        // What a session before this one dropped and did not collect -- it
        // ended first, or died: collected behind the first job posted
        if (_store->uncollected())
            _uncollected = CollectAfter;
    }
    try {
        readState();
    }
    catch (const std::exception& e) {
        // A number that is none: a store that is damaged
        _store.reset();
        THROWM(Base::RuntimeError, std::string("the transaction log is malformed: ") + e.what());
    }
    catch (...) {
        _store.reset();   // open is open whole
        throw;
    }
}

void TransactionLogCore::refreshReader()
{
    if (_readsOther && _store)
        readState();
}

void TransactionLogCore::readState()
{
    // A Save As to another folder that was under way (register 1069 step
    // two): a store left behind, or one opened again in its middle
    _linksFile = _store->getMeta("links_file");
    _anchors.clear();
    _anchorsLoaded = false;
    _nextSeq = _store->lastSeq();
    _nextVersion = _store->lastVersion();
    // An adopted embedded copy may have had every version dropped by its
    // retention; the counter it carries keeps the numbering monotonic.
    const std::string counter = _store->getMeta("version_counter");
    if (!counter.empty())
        _nextVersion = std::max<int64_t>(_nextVersion, std::stoll(counter) - 1);
    // The file's object ids go on past every id its history knows (sec
    // 27.40 item 1): the one an embedded copy carries, any op's, and any
    // branch's -- the ops of a removed object may be trimmed away.
    const std::string lastId = _store->getMeta("last_object_id");
    if (!lastId.empty())
        _history.noteObjectId(std::stol(lastId));
    _history.noteObjectId(_store->maxObjectId());
    for (const auto& b : _store->branches())
        _history.noteObjectId(std::max(b.idBase, b.lastId));
    // And its names (item 3).
    for (const auto& n : _store->objectNames())
        _history.noteObjectName(n.second, n.first);
    // And their UIDs (sec 36.3).
    for (const auto& u : _store->objectUids())
        _history.noteObjectUid(u.first, u.second);
    // And the last geometry id of each object (item 4).
    for (const auto& g : _store->lastGeoIds())
        _history.noteGeoId(g.first, g.second);
    // And what each object counts (sec 39.5).
    for (const auto& c : _store->objectCounts())
        _history.noteObjectCount(std::get<0>(c), std::get<1>(c), std::get<2>(c));
    // What compaction would drop, as estimated so far (sec 27.48).
    const std::string estimate = _store->getMeta("compact_estimate");
    if (!estimate.empty())
        _history.setCompactEstimate(std::stoul(estimate));
    // The strings the store holds (sec 27.50 item 2); memory takes in the
    // ones it lacks before anything is read from the log (loadStrings).
    _storedStrings.clear();
    _storedMax = 0;
    for (long id : _store->stringIds()) {
        _storedStrings.insert(id);
        _storedMax = std::max(_storedMax, id);
    }
    _stringsFor = nullptr;
    loadStrings();
}

void TransactionLogCore::syncStrings(bool all)
{
    const StringHasherRef& hasher = _history.hasher();
    if (!hasher || !_store)
        return;
    if (_stringsFor != hasher.get()) {
        loadStrings();
        all = true;
    }
    // Past the highest stored, and back to what a worker's result brought in
    // below it under ids leased to that worker (docs/WorkerProcess.md sec 15)
    long after = all ? 0 : _storedMax;
    if (const long low = hasher->takeLowTaken())
        after = std::min(after, low - 1);
    const auto rows = hasher->rows(after,
                                   [this](long id) { return _storedStrings.count(id) == 0; });
    if (rows.empty())
        return;
    std::vector<LogString> out;
    out.reserve(rows.size());
    for (const auto& row : rows) {
        LogString str;
        str.id = row.id;
        str.flags = row.flags;
        for (const auto& sid : row.sids) {
            if (!str.sids.empty())
                str.sids += ' ';
            str.sids += std::to_string(sid.first);
            if (sid.second)
                str.sids += ':' + std::to_string(sid.second);
        }
        str.data.assign(row.data.constData(), static_cast<std::size_t>(row.data.size()));
        str.postfix.assign(row.postfix.constData(), static_cast<std::size_t>(row.postfix.size()));
        _storedStrings.insert(row.id);
        _storedMax = std::max(_storedMax, row.id);
        out.push_back(std::move(str));
    }
    post([this, out = std::move(out)]() { _store->addStrings(out); });
}

void TransactionLogCore::loadStrings()
{
    const StringHasherRef& hasher = _history.hasher();
    if (!hasher || !_store || _stringsFor == hasher.get())
        return;
    _stringsFor = hasher.get();
    std::vector<long> missing;
    for (long id : _storedStrings) {
        if (!hasher->hasID(id))
            missing.push_back(id);
    }
    if (missing.empty())
        return;
    std::vector<StringHasher::Row> rows;
    for (const auto& str : store().strings(missing)) {
        StringHasher::Row row;
        row.id = str.id;
        row.flags = str.flags;
        std::istringstream in(str.sids);
        std::string token;
        while (in >> token) {
            const auto colon = token.find(':');
            row.sids.emplace_back(std::stol(token.substr(0, colon)),
                                  colon == std::string::npos ? 0
                                                             : std::stoi(token.substr(colon + 1)));
        }
        row.data = QByteArray(str.data.data(), static_cast<int>(str.data.size()));
        row.postfix = QByteArray(str.postfix.data(), static_cast<int>(str.postfix.size()));
        rows.push_back(std::move(row));
    }
    std::size_t conflicts = 0;
    const std::size_t taken = hasher->insertRows(rows, &conflicts);
    FC_LOG("transaction log: " << taken << " string(s) of the store taken into the file's hasher");
    if (conflicts)
        FC_WARN("transaction log: " << conflicts
                << " string(s) of the store disagree with the file's hasher or miss a part;"
                   " left out");
}

std::vector<std::pair<long, long>> TransactionLogCore::retainedStrings()
{
    return store().stringRefs();
}

void TransactionLogCore::dropStrings(const std::vector<long>& ids)
{
    if (ids.empty() || !_store)
        return;
    std::vector<long> stored;
    for (long id : ids) {
        if (_storedStrings.erase(id))
            stored.push_back(id);
    }
    if (!stored.empty())
        post([this, stored]() { _store->removeStrings(stored); });
}

std::vector<std::pair<long, long>> TransactionLogCore::idRanges(const std::vector<long>& ids)
{
    std::vector<std::pair<long, long>> out;
    for (long id : ids) {
        if (!out.empty() && id <= out.back().second + 1)
            out.back().second = std::max(out.back().second, id);
        else
            out.emplace_back(id, id);
    }
    return out;
}

namespace {
/// The logs alive in the process (TransactionLogCore::liveLogs).
struct LiveLogs
{
    std::mutex mutex;
    std::set<TransactionLogCore*> logs;
    bool registered = false;
};
LiveLogs& liveLogRegistry()
{
    static LiveLogs live;
    return live;
}
} // namespace

void TransactionLogCore::liveLogs(TransactionLogCore* core, bool add)
{
    // A process may end with documents open -- a script, a test, a crash
    // handler's exit -- and then no ~TransactionLogCore runs, while a
    // worker exporting a shape meets OCCT's statics being destroyed (sec
    // 25.6). atexit handlers run before the destructors of statics
    // constructed earlier, which the libraries loaded before the first
    // log's are.
    LiveLogs& live = liveLogRegistry();
    std::vector<TransactionLogCore*> all;
    {
        std::lock_guard<std::mutex> lock(live.mutex);
        if (core) {
            if (add)
                live.logs.insert(core);
            else
                live.logs.erase(core);
            if (add && !live.registered) {
                live.registered = true;
                std::atexit([]() { liveLogs(nullptr, false); });
            }
            return;
        }
        all.assign(live.logs.begin(), live.logs.end());
    }
    // one bound for them all: their workers were ended at once
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    for (auto l : all)
        l->stopWorker(&deadline);
}

size_t TransactionLogCore::flushLiveLogs(std::chrono::steady_clock::time_point deadline)
{
    LiveLogs& live = liveLogRegistry();
    std::vector<TransactionLogCore*> all;
    {
        std::lock_guard<std::mutex> lock(live.mutex);
        all.assign(live.logs.begin(), live.logs.end());
    }
    size_t left = 0;
    for (auto l : all)
        left += l->flushUntil(deadline);
    return left;
}

size_t TransactionLog::flushLiveLogs(double seconds)
{
    // Before a process ends with documents open (MainCmd's exit(1) after
    // its code raised, Application::destruct()): their TransientDirs stay
    // for a recovery, which reads the log, and on Windows the exit handlers
    // (liveLogs) run after every other thread is gone -- a queue left to
    // them was dropped, committed transactions with it (2026-11-29: a
    // FreeCADCmd -c whose code raised, the worker still busy: the recovery
    // handed back the document as it was opened). Here the workers still
    // live. Bounded: a process ending because something is broken (the
    // store's file gone, a full disk) is not held up for ever.
    const auto deadline = std::chrono::steady_clock::now()
        + std::chrono::milliseconds(static_cast<int64_t>(std::max(0.0, seconds) * 1000));
    const size_t left = TransactionLogCore::flushLiveLogs(deadline);
    if (left)
        Base::Console().Error("Transaction log: %zu write(s) still queued after %g s at the "
                              "process's end; not written, and a recovery of this session will "
                              "not have them\n",
                              left, seconds);
    return left;
}

void TransactionLogCore::stopWorker(
    [[maybe_unused]] const std::chrono::steady_clock::time_point* endingBy)
{
#ifdef FC_OS_WIN32
    // Windows ends every other thread before the exit handlers of a DLL
    // run, and liveLogs() is one of those here: the worker is gone, with
    // whatever it had not written, and a wait for it never returns. What is
    // left of the queue is dropped; a document closed before the process
    // ends has its log ended by ~TransactionLogCore, the worker alive.
    // One that was writing is ended a little later, as the disk is done: it is
    // waited for here, or it would pass for alive and be waited for for ever
    // (register 1611).
    DWORD wait = 0;
    if (endingBy) {
        const auto left = std::chrono::duration_cast<std::chrono::milliseconds>(
            *endingBy - std::chrono::steady_clock::now());
        wait = static_cast<DWORD>(std::max<int64_t>(0, left.count()));
    }
    const DWORD ended = _worker.joinable()
        ? WaitForSingleObject(static_cast<HANDLE>(_worker.native_handle()), wait)
        : WAIT_FAILED;
    if (endingBy && ended == WAIT_TIMEOUT) {
        _worker.detach();
        return;
    }
    if (ended == WAIT_OBJECT_0) {
        std::unique_lock<std::mutex> lock(_mutex, std::try_to_lock);
        if (!lock) {
            // ended holding the lock: nothing here can be waited for
            _worker.detach();
            return;
        }
        _stop = true;
        _queue.clear();
        _running = false;
    }
#endif
    try {
        flush();
    }
    catch (...) {
    }
    {
        // The worker still runs what was queued after flush() took the GIL
        // back, and a value's Save may take it (flush's own comment): the
        // join lets it go (register 839). Around the mutex, not inside it.
        std::unique_ptr<Base::PyGILStateRelease> unlocked;
        if (Py_IsInitialized() && PyGILState_Check())
            unlocked = std::make_unique<Base::PyGILStateRelease>();
        {
            std::lock_guard<std::mutex> lock(_mutex);
            _stop = true;
        }
        _wake.notify_all();
        if (_worker.joinable())
            _worker.join();
    }
}

namespace {
// The hold seam (transactionLogSeamHold in TransactionLog.h): idle unless armed.
std::atomic<bool> SeamHold {false};
std::atomic<bool> SeamHoldSticky {false};
std::atomic<int> SeamFlushesWhileHeld {0};

/// A wait for a held worker that would never end: counted, and the worker
/// released unless the hold is sticky. Under the log's mutex.
void seamReleaseForFlush(std::condition_variable& wake, bool queued, bool stopping)
{
    if (SeamHold.load() && !SeamHoldSticky.load() && queued && !stopping) {
        ++SeamFlushesWhileHeld;
        SeamHold = false;
        wake.notify_all();
    }
}
} // namespace

void TransactionLogCore::run()
{
    std::unique_lock<std::mutex> lock(_mutex);
    for (;;) {
        // Held (a test's seam): the queue waits; the stop does not.
        while (!(_stop || (!_queue.empty() && !SeamHold.load()))) {
            if (SeamHold.load())
                _wake.wait_for(lock, std::chrono::milliseconds(20));
            else
                _wake.wait(lock);
        }
        if (_queue.empty()) {
            if (_stop)
                return;
            continue;
        }
        auto job = std::move(_queue.front());
        _queue.pop_front();
        _running = true;
        lock.unlock();
        try {
            job();
        }
        catch (Base::Exception& e) {
            FC_ERR("transaction log: " << e.what());
        }
        catch (std::exception& e) {
            FC_ERR("transaction log: " << e.what());
        }
        catch (...) {
            FC_ERR("transaction log: write failed");
        }
        lock.lock();
        _running = false;
        _done.notify_all();
    }
}

namespace {
// The test seams (transactionLogSeam* in TransactionLog.h): idle unless armed.
std::atomic<int> SeamFailCaptures {0};
std::atomic<int> SeamThrowJobs {0};
std::atomic<int64_t> SeamFailKey {0};
std::atomic<int> SeamSkipCaptures {0};
std::mutex SeamKeysMutex;
std::vector<int64_t> SeamCapturedKeys;
std::vector<int64_t> SeamFailedKeys;

/// Takes one of `counter`'s armed uses; false when none is left.
bool seamTake(std::atomic<int>& counter)
{
    int n = counter.load();
    while (n > 0) {
        if (counter.compare_exchange_weak(n, n - 1))
            return true;
    }
    return false;
}

/// A worker's capture of the value `key`: recorded while failures are
/// armed, and failed when one is aimed at it (or at any value) and the
/// captures to let through first are used up.
bool seamFailCapture(int64_t key)
{
    if (SeamFailCaptures.load() <= 0)
        return false;
    {
        std::lock_guard<std::mutex> lock(SeamKeysMutex);
        if (SeamCapturedKeys.size() < 256)
            SeamCapturedKeys.push_back(key);
    }
    const int64_t aim = SeamFailKey.load();
    if (aim != 0 && aim != key)
        return false;
    if (seamTake(SeamSkipCaptures) || !seamTake(SeamFailCaptures))
        return false;
    std::lock_guard<std::mutex> lock(SeamKeysMutex);
    SeamFailedKeys.push_back(key);
    return true;
}

/// A value job about to write `keys`: thrown when a throw is armed and
/// aimed at one of them (or at any job).
bool seamThrowJob(const std::vector<int64_t>& keys)
{
    if (SeamThrowJobs.load() <= 0)
        return false;
    const int64_t aim = SeamFailKey.load();
    if (aim != 0 && std::find(keys.begin(), keys.end(), aim) == keys.end())
        return false;
    if (!seamTake(SeamThrowJobs))
        return false;
    std::lock_guard<std::mutex> lock(SeamKeysMutex);
    SeamFailedKeys.push_back(aim);
    return true;
}
} // namespace

void App::transactionLogSeamFailCaptures(int count, int64_t key, int throwJobs, int skip)
{
    {
        std::lock_guard<std::mutex> lock(SeamKeysMutex);
        SeamCapturedKeys.clear();
        SeamFailedKeys.clear();
    }
    SeamFailKey = count > 0 || throwJobs > 0 ? key : 0;
    SeamThrowJobs = std::max(0, throwJobs);
    SeamSkipCaptures = count > 0 ? std::max(0, skip) : 0;
    SeamFailCaptures = std::max(0, count);
}

void App::transactionLogSeamHold(bool hold, bool sticky)
{
    // A held worker looks again every 20 ms (run()), so a release needs no
    // reach into each log's condition variable.
    SeamHoldSticky = hold && sticky;
    SeamHold = hold;
}

TransactionLogSeam App::transactionLogSeam(bool reset)
{
    TransactionLogSeam s;
    s.held = SeamHold.load();
    s.sticky = SeamHoldSticky.load();
    s.flushesWhileHeld = reset ? SeamFlushesWhileHeld.exchange(0) : SeamFlushesWhileHeld.load();
    s.skipCapturesLeft = SeamSkipCaptures.load();
    s.failCapturesLeft = SeamFailCaptures.load();
    s.throwJobsLeft = SeamThrowJobs.load();
    s.failKey = SeamFailKey.load();
    std::lock_guard<std::mutex> lock(SeamKeysMutex);
    s.capturedKeys = SeamCapturedKeys;
    s.failedKeys = SeamFailedKeys;
    return s;
}

void TransactionLogCore::retire(std::shared_ptr<const Property>&& copy)
{
    std::lock_guard<std::mutex> lock(_retiredMutex);
    _retired.push_back(std::move(copy));
}

void TransactionLogCore::releaseRetired()
{
    if (std::this_thread::get_id() != _mainThread)
        return;
    std::vector<std::shared_ptr<const Property>> gone;
    {
        std::lock_guard<std::mutex> lock(_retiredMutex);
        gone.swap(_retired);
    }
}

void TransactionLogCore::post(std::function<void()> job)
{
    if (_readsOther) {
        // Never written, and no worker would take it: a wait for the queue
        // would never end
        FC_WARN("transaction log reader of " << _path << ": a write refused");
        return;
    }
    releaseRetired();   // every post is the main thread's
    _deltaHops = DocumentParams::getTransactionLogDeltaHops();
    _deltaRatio = DocumentParams::getTransactionLogDeltaRatio();
    const auto mb = std::max(0L, DocumentParams::getTransactionLogCacheSize());
    const uint64_t cacheBytes = static_cast<uint64_t>(mb) << 20;
    const uint64_t cacheValues =
        static_cast<uint64_t>(std::max(0L, DocumentParams::getTransactionLogCacheValues()));
    _cacheBytes = cacheBytes;
    _cacheValues = cacheValues;
    {
        std::lock_guard<std::mutex> lock(_mutex);
        if (_stop)
            return;   // the process is ending (liveLogs): nothing runs it
        // The budget looked at between two jobs (sec 37.13), ahead of this
        // one: what the worker put since is named by rows by now.
        if ((cacheBytes || cacheValues) && _cacheDue.exchange(false))
            _queue.push_back([this, cacheBytes, cacheValues]() {
                evictCache(cacheBytes, cacheValues);
            });
        _queue.push_back(std::move(job));
        // What evicted versions left (register 1103), collected once
        // enough of it waits: behind this job, so that the rows a flush
        // asks for are written first and the walk has the quiet after
        // them. Queued here and nowhere else: nothing begins by itself on
        // the log's thread (the rule at _store).
        if (_uncollected.load() >= _collectAt.load() && !_collectQueued.exchange(true))
            _queue.push_back([this]() { collectLeavings(); });
    }
    _wake.notify_one();
}

void TransactionLogCore::collectLeavings()
{
    _collectQueued = false;
    const long waiting = _uncollected.load();
    if (waiting <= 0 || !_store)
        return;
    // It gives way to whoever waits for this thread -- a hand-over to a
    // worker, a read of the log: nothing is changed before its one commit,
    // the store's mark stays, and the next post queues it again. A wait of
    // seconds for it, by chance, once in sixteen edits, would feel like a
    // hang with no reason. In a long run of quick edits it would be put
    // off for ever: past CollectAtLatest it goes through, waited for.
    // One that gave way read part of the store for nothing: the next is
    // tried only when CollectStep more versions' leavings wait.
    std::function<bool()> giveWay;
    if (waiting < CollectAtLatest)
        giveWay = [this]() { return _flushWaiting.load() > 0; };
    // Set before it is tried: one that fails -- a full disk, a broken page --
    // leaves here by its exception, and would be queued again, read the
    // store whole and say its error, behind every write
    _collectAt = waiting + CollectStep;
    if ((giveWay && giveWay()) || !_store->collect(giveWay))
        return;
    _uncollected = 0;
    _collectAt = CollectAfter;
    releaseBlobs();
}

void TransactionLogCore::collectAtOnce()
{
    if (_uncollected.load() <= 0)
        return;
    const auto failed = [](const char* what) {
        FC_ERR("transaction log: what evicted versions left is not collected, " << what);
    };
    try {
        if (_store->collect()) {
            _uncollected = 0;
            _collectAt = CollectAfter;
            releaseBlobs();
        }
    }
    catch (const Base::Exception& e) {
        failed(e.what());
    }
    catch (const std::exception& e) {
        failed(e.what());
    }
}

bool TransactionLogCore::postReader(Reader job)
{
    if (_readsOther)
        return false;
    {
        std::lock_guard<std::mutex> lock(_mutex);
        if (_stop)
            return false;
    }
    post([this, job = std::move(job)]() {
        const std::function<FileBlobHandle(const std::string&)> held =
            [this](const std::string& hash) {
                auto it = _blobs.find(hash);
                return it != _blobs.end() ? it->second : FileBlobHandle();
            };
        try {
            job(*_store, held);
        }
        catch (std::exception& e) {
            FC_ERR("transaction log reader: " << e.what());
        }
        catch (...) {
            FC_ERR("transaction log reader: unknown exception");
        }
    });
    return true;
}

void TransactionLogCore::flush()
{
    {
        // Never wait for the worker holding the GIL: a value's Save may
        // take it (sec 25.6), and ~Document holds it around the log's end.
        std::unique_ptr<Base::PyGILStateRelease> unlocked;
        if (Py_IsInitialized() && PyGILState_Check())
            unlocked = std::make_unique<Base::PyGILStateRelease>();
        std::unique_lock<std::mutex> lock(_mutex);
        seamReleaseForFlush(_wake, !_queue.empty(), _stop);
        // a collection under way gives way to this wait (collectLeavings())
        ++_flushWaiting;
        _done.wait(lock, [this]() { return (_queue.empty() || _stop) && !_running; });
        --_flushWaiting;
    }
    releaseRetired();
}

size_t TransactionLogCore::flushUntil(std::chrono::steady_clock::time_point deadline)
{
    size_t left = 0;
    {
        // As flush(): never wait for the worker holding the GIL
        std::unique_ptr<Base::PyGILStateRelease> unlocked;
        if (Py_IsInitialized() && PyGILState_Check())
            unlocked = std::make_unique<Base::PyGILStateRelease>();
        std::unique_lock<std::mutex> lock(_mutex);
        seamReleaseForFlush(_wake, !_queue.empty(), _stop);
        const auto done = [this]() { return (_queue.empty() || _stop) && !_running; };
        ++_flushWaiting;
        if (!_done.wait_until(lock, deadline, done))
            left = _queue.size() + (_running ? 1 : 0);
        --_flushWaiting;
    }
    releaseRetired();
    return left;
}

namespace
{

/** `to`, which is not there yet, made a copy of `from` whose content the file
 * system shares until either is written: APFS, btrfs, XFS, whatever the size,
 * in no time and no room. False, and nothing at `to`, where it does not do
 * that, for the two on different volumes too. On Windows CopyFileW, the copy
 * after this, does it by itself where it can.
 */
bool cloneFile(const std::string& from, const std::string& to)
{
#if defined(FC_OS_MACOSX)
    if (::clonefile(from.c_str(), to.c_str(), 0) != 0) {
        return false;
    }
    // Its flags with it: of a file its user locked in the Finder a locked
    // one, not to be written and its mode not to be changed
    if (::chflags(to.c_str(), 0) == 0) {
        return true;
    }
    ::unlink(to.c_str());
    return false;
#elif defined(FC_OS_LINUX) && defined(FICLONE)
    const int source = ::open(from.c_str(), O_RDONLY | O_CLOEXEC);
    if (source < 0) {
        return false;
    }
    const int target = ::open(to.c_str(), O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600);
    if (target < 0) {
        ::close(source);
        return false;
    }
    bool done = ::ioctl(target, FICLONE, source) == 0;
    ::close(source);
    done = ::close(target) == 0 && done;
    if (!done) {
        ::unlink(to.c_str());
    }
    return done;
#else
    (void)from;
    (void)to;
    return false;
#endif
}

}  // namespace

bool TransactionLogCore::adoptEmbedded(const std::string& path, const std::string& folder)
{
    flush();
    if (_nextSeq != 0 || _nextVersion != 0) {
        FC_WARN("transaction log of " << _history.path() << " has history; not adopting the embedded copy");
        return false;
    }
    closeSessions();
    _store.reset();
    Base::FileInfo(_path).deleteFile();
    Base::FileInfo(_path + "-wal").deleteFile();
    Base::FileInfo(_path + "-shm").deleteFile();
    // 60 MB for a document of 18000 objects, at the end of its open
    const bool cloned = cloneFile(path, _path);
    std::string why;
    if (std::getenv("FC_TXNLOG_COPY_FAILS")) {
        why = "told to fail (FC_TXNLOG_COPY_FAILS)";   // see beginEmbed()
    }
    else if (!cloned && !Base::FileInfo(path).copyTo(_path.c_str())) {
        why = "it could not be copied to '" + _path + "'";
    }
    else {
        // A blob of the file's store may not be written, and on Windows the
        // copy of a file takes that with it: the log writes to its own.
        Base::FileInfo(_path).setPermissions(Base::FileInfo::ReadWrite);
        try {
            openStore();
        }
        catch (const Base::Exception& e) {
            // The copy is there and there is no room to work in it
            why = e.what();
        }
    }
    if (!why.empty()) {
        FC_ERR("cannot adopt the embedded history of " << _history.path() << ": " << why);
        if (why.find("malformed") != std::string::npos
            || why.find("not a database") != std::string::npos) {
            // Damaged, which no other open will get past either
            _store.reset();
            TransactionLog::deleteStore(_path);
            openStore();
            THROWM(Base::RuntimeError, why);
        }
        // The file has it still, and every save keeps it there (registers 857,
        // 1008: Document::keepHistory())
        _notAdopted = true;
        TransactionLog::sayNotRead(_history.path(), why, _history.directory(),
                                   Base::FileInfo(path).size());
        _store.reset();
        TransactionLog::deleteStore(_path);
        openStore();
        return false;
    }
    _namesOnly = _store->getMeta("names_only") == saveMark(*_store);
    // A folder's own copy (sec 38.9): what changes from here is what its
    // next save plays into it, so the record starts before anything else
    // is written -- the session opened below is the first of it.
    _folderTrack = FolderTrack();
    if (!folder.empty() && _store->beginChanges()) {
        _folderTrack.folder = folder;
        _folderTrack.saveId = _store->getMeta("save_id");
        _folderTrack.copyId = _store->getMeta("copy_id");
    }
    // The copy's blobs came with the file, restored into the file's blob
    // store for the History property; the log holds them from here.
    _blobs.clear();
    _sourced.clear();
    auto& manager = _history.blobs();
    for (const auto& hash : _store->entitiesStoredAs("file")) {
        if (auto blob = manager.find(hash))
            _blobs[hash] = blob;
        else
            FC_WARN("embedded history of " << _history.path() << ": blob " << hash
                    << " is not in the file's store");
    }
    openProcessSession();
    FC_LOG("transaction log of " << _history.path() << " continues from the embedded copy, "
           << (cloned ? "cloned" : "copied") << ": seq "
           << _nextSeq << ", next version " << (_nextVersion + 1));
    return true;
}

int64_t TransactionLogCore::closeAdopted()
{
    // Sec 16.6, 26.2 item 7: the copy's history kept, every branch of it
    // closed and its `main` renamed after the save it came from; a new
    // `main` with no rows yet, whose first version -- the file as found,
    // the on-open snapshot -- numbers on and roots a chain of its own: the
    // gap has no ancestry.
    const double closed = now();
    std::string date = _store->getMeta("save_date");
    if (date.empty())
        date = std::to_string(static_cast<int64_t>(closed));
    // Which of them was the file's (sec 30.19 G6): what the file as found
    // was made from, elsewhere, and what an import of it starts with.
    {
        int64_t head = 0;
        _store->setMeta("closed_branch", std::to_string(metaBranch(head)));
    }
    for (auto b : _store->branches()) {
        if (b.name == "main") {
            std::string name = "main@" + date;
            LogBranch taken;
            for (int i = 2; _store->findBranch(name, taken); ++i)
                name = "main@" + date + "#" + std::to_string(i);
            b.name = name;
        }
        if (b.closed == 0)
            b.closed = closed;
        _store->updateBranch(b);
    }
    // The copy's counter is the number the save that wrote the file took in
    // the store it came from; the file edited since is not that version, so
    // it numbers past it.
    const std::string counter = _store->getMeta("version_counter");
    if (!counter.empty())
        _nextVersion = std::max<int64_t>(_nextVersion, std::stoll(counter));
    LogBranch fresh;
    fresh.name = "main";
    fresh.fromVersion = _store->lastVersion();
    fresh.created = closed;
    _store->addBranch(fresh);
    _store->setMeta("branch", std::to_string(fresh.id));
    return fresh.id;
}

TransactionLogCore& TransactionLogCore::of(FileHistory& history)
{
    auto& core = history.logCore();
    if (!core)
        core = std::make_shared<TransactionLogCore>(history);
    else if (!core->_store)
        core->openStore();   // closed for a rename, and no room then to open it again
    return *core;
}

void TransactionLogCore::postVersion(LogVersion v, LogTransaction t,
                                     const TransactionLog::Captures& entries,
                                     const TransactionLog::Blobs& blobs, int schema,
                                     const std::string& path,
                                     std::vector<std::pair<long, long>> strings, bool marked)
{
        std::string escaped;
        // Its name alone: the folder is nobody's business (register 987)
        for (char c : path.substr(path.find_last_of("/\\") + 1)) {
            if (c == '"' || c == '\\')
                escaped += '\\';
            escaped += c;
        }
        const size_t nblobs = blobs.size();
        const long keep = DocumentParams::getTransactionLogKeepVersions();
        post([this, v, t, entries, blobs = TransactionLog::Blobs(blobs), schema, escaped, nblobs,
              keep, strings = std::move(strings), marked]() mutable {
            // The row is numbered and the head moved: appended whatever
            // the version's writing did, so the chain holds; without the
            // version it is a row that says a snapshot failed.
            try {
                writeVersion(v, t, entries, blobs, schema, escaped, nblobs, keep, strings, marked);
            }
            catch (const Base::Exception& e) {
                t.script = "{\"error\":\"" + TransactionLogCore::escapeJson(e.what()) + "\"}";
                std::vector<LogOp> none;
                _store->append(t, none);
                throw;
            }
            catch (const std::exception& e) {
                t.script = "{\"error\":\"" + TransactionLogCore::escapeJson(e.what()) + "\"}";
                std::vector<LogOp> none;
                _store->append(t, none);
                throw;
            }
        });
}

std::string TransactionLogCore::escapeJson(const std::string& text)
{
    std::string out;
    for (char c : text) {
        if (c == '"' || c == '\\')
            out += '\\';
        if (static_cast<unsigned char>(c) < 0x20)
            out += ' ';
        else
            out += c;
    }
    return out;
}

void TransactionLogCore::writeVersion(LogVersion& v, LogTransaction& t,
                                      const TransactionLog::Captures& entries,
                                      TransactionLog::Blobs& blobs, int schema,
                                      const std::string& escaped, size_t nblobs, long keep,
                                      std::vector<std::pair<long, long>> strings, bool marked)
{
        // One SQL transaction for the whole version: its entities, the
        // version row, its strings, the superseding, the eviction and the
        // row in the chain commit together or not at all. Each in its own
        // was a commit per entity -- ~48.7k for a first snapshot of 18199
        // objects -- and a crash part way left them without the version.
        _store->beginBatch();
        try {
            writeVersionBody(v, t, entries, blobs, schema, escaped, nblobs, keep,
                             std::move(strings), marked);
            _store->commitBatch();
        }
        catch (...) {
            _store->rollbackBatch();
            throw;
        }
        // The user's own Save and history version: what evicted versions left
        // is collected at once. Any other -- a worker's copy, the cadence's, a
        // recovery's -- leaves it for later (register 1103). After the commit,
        // and in a transaction of its own: a collection that fails on a full
        // disk has SQLite undo all that is open, and the version went with it
        if (t.kind == "save" || t.kind == "history")
            collectAtOnce();
}

void TransactionLogCore::writeVersionBody(LogVersion& v, LogTransaction& t,
                                          const TransactionLog::Captures& entries,
                                          TransactionLog::Blobs& blobs, int schema,
                                          const std::string& escaped, size_t nblobs, long keep,
                                          std::vector<std::pair<long, long>> strings, bool marked)
{
        {
            // Each XML entry is a composite (sec 23.3): its skeleton plus
            // the parts, or the bytes themselves when it was read rather
            // than written; each blob an entity the log holds (23.16). The
            // previous version's entries are superseded by this one's (sec
            // 23.2): matched by name, re-encoded toward the newer, parts and
            // skeletons included. A blob's name is its referrer's
            // (`Box.Shape.brp`), so one property's files pair up too.
            std::map<std::string, std::string> previous;
            LogVersion pv;
            if (const int64_t prev = _store->lastVersion()) {
                for (const auto& e : _store->manifest(prev))
                    previous[e.entry] = e.hash;
                _store->getVersion(prev, pv);
            }
            std::vector<LogManifestEntry> manifest;
            std::string docHash;
            // Entries the save did not write (sec 38.12): as the version it
            // names has them.
            std::map<int64_t, std::map<std::string, std::string>> keptFrom;
            for (const auto& e : entries) {
                if (e.second.keepFrom > 0) {
                    auto& kept = keptFrom[e.second.keepFrom];
                    if (kept.empty()) {
                        for (const auto& m : _store->manifest(e.second.keepFrom))
                            kept[m.entry] = m.hash;
                    }
                    auto k = kept.find(e.first);
                    if (k == kept.end())
                        THROWM(Base::RuntimeError, "entry " + e.first + " kept from version "
                               + std::to_string(e.second.keepFrom) + " is not in it")
                    manifest.push_back({e.first, k->second});
                    continue;
                }
                auto it = previous.find(e.first);
                std::string full;
                const std::string hash = putComposite(
                    e.first, e.second, it != previous.end() ? it->second : std::string(), full,
                    &entries);
                // Document.xml, first by contract: matched to a file on
                // disk by the SHA-1 of the bytes (sec 11) when they were
                // all in hand, else named by its composite.
                if (docHash.empty())
                    docHash = full;
                manifest.push_back({e.first, hash});
            }
            v.docxml_hash = docHash;
            // A file as read has no marks of this session: it uses what the
            // save that wrote it marked, which its table element says
            // (`used`), and else every string the hasher held -- sec 27.50
            // item 4.
            if (!marked && !entries.empty()) {
                std::vector<std::pair<long, long>> used;
                if (StringHasher::parseUsed(entries.front().second.bytes(), used))
                    strings = std::move(used);
            }
            std::vector<FileBlobHandle> named;
            for (const auto& b : blobs)
                named.push_back(b.second);
            // On disk before the manifest naming them commits (sec 15.8).
            _history.blobs().makeDurable(named);
            for (const auto& b : blobs) {
                if (b.second)
                    manifest.push_back({b.first, putBlob(b.second)});
            }
            blobs.clear();   // the log holds what it keeps; the job lets go
            _store->addVersion(v, manifest);
            // The string ids it uses, beside its entry list and gone with it
            // (sec 27.50 item 4).
            _store->addStringRefs(v.manifest, strings);
            for (const auto& e : manifest) {
                auto it = previous.find(e.entry);
                if (it != previous.end() && it->second != e.hash)
                    supersede(it->second, e.hash);
            }
            // The entry list too (sec 27.54): the previous one a delta on
            // this one, a line or two where a save changed that many.
            if (!pv.manifest.empty() && pv.manifest != v.manifest)
                supersede(pv.manifest, v.manifest);
            evictVersions(keep);

            t.script = "{\"version\":" + std::to_string(v.num) + ",\"docxml\":\"" + docHash
                     + "\",\"blobs\":" + std::to_string(nblobs) + ",\"schema\":"
                     + std::to_string(schema) + ",\"path\":\"" + escaped + "\"}";
            std::vector<LogOp> none;
            _store->append(t, none);
        }
}

std::vector<std::pair<long, long>> TransactionLogCore::allStrings() const
{
    const StringHasherRef& hasher = _history.hasher();
    if (!hasher || hasher->lastID() <= 0)
        return {};
    return {{1, hasher->lastID()}};
}

int64_t TransactionLogCore::metaBranch(int64_t& head)
{
    flush();
    int64_t id = 1;
    const std::string current = _store->getMeta("branch");
    if (!current.empty())
        id = std::stoll(current);
    LogBranch branch;
    if (!_store->getBranch(id, branch)) {
        id = 1;
        _store->getBranch(id, branch);
    }
    head = branch.head;
    return id;
}

int64_t TransactionLogCore::recordFile(const std::string& path, const TransactionLog::Entries& entries,
                                    const TransactionLog::Blobs& blobs, int schema)
{
    // What TransactionLog::onRestore records for a document opened from the
    // file, with no document (sec 27.13): the file as found is the version
    // its embedded copy numbers next, on the branch the copy names.
    if (entries.empty() || entries.front().first != "Document.xml")
        return 0;
    int64_t head = 0;
    const int64_t branch = metaBranch(head);
    LogVersion v;
    v.num = ++_nextVersion;
    v.uuid = Base::Uuid::createUuid();
    v.seq = head;
    v.branch = branch;
    v.env = _environment;
    v.schema = schema;
    v.created = now();
    LogTransaction t;
    t.parent = head;
    t.branch = branch;
    t.seq = ++_nextSeq;
    t.kind = "restore";
    t.name = "restore";
    t.time = v.created;
    t.session = sessionOf(ActorScope::current().get());
    t.ordinal = ++_ordinals[t.session];
    TransactionLog::Captures captures;
    for (const auto& e : entries)
        captures.emplace_back(e.first, Base::EntryCapture(e.second));
    syncStrings(true);
    postVersion(v, t, captures, blobs, schema, path, allStrings(), false);
    return v.num;
}

TransactionLog::TransactionLog(Document& doc, const LogVersion* at)
    : _history(doc.getFileHistory())
    , _c(TransactionLogCore::of(_history))
    , _doc(doc)
{
    // A reader's store is another process's, and never written
    if (!_c._readsOther && _c._store->getMeta("document").empty())
        _c._store->setMeta("document", _doc.Uid.getValueStr());
    if (at) {
        _branch = 0;
        _head = at->seq;
        _at = at->num;
    }
    else {
        pickBranch();
        auto it = _c._holders.find(_branch);
        if (it == _c._holders.end()) {
            _c._holders[_branch] = this;
        }
        else {
            // Its branch is checked out already (sec 27.7), by a version
            // document that took it: this one stays at its head, and a
            // change makes a branch of its own.
            FC_WARN("the branch " << _branch << " of " << _history.path()
                    << " is open in another document; " << _doc.getName()
                    << " branches at its first change");
            _branch = 0;
        }
    }
    _config = CaptureConfig(doc);
    _c._cursors.insert(this);   // last: one that throws has no destructor to take it out
}

void TransactionLog::pickBranch()
{
    // The branch the document is on (sec 26), `main` unless the store says
    // otherwise, and its head: what the next row follows.
    _branch = 1;
    const std::string current = _c._store->getMeta("branch");
    if (!current.empty())
        _branch = std::stoll(current);
    LogBranch branch;
    if (!_c._store->getBranch(_branch, branch)) {
        _branch = 1;
        _c._store->getBranch(_branch, branch);
    }
    _head = branch.head;
}

void TransactionLog::openStore()
{
    _c.openStore();
    pickBranch();
}

void TransactionLog::post(std::function<void()> job)
{
    dropUnrecorded();
    _c.post(std::move(job));
}

void TransactionLog::flush()
{
    _c.flush();
    dropUnrecorded();
}

bool TransactionLog::flushWithin(double seconds)
{
    return _c.flushUntil(std::chrono::steady_clock::now()
                         + std::chrono::milliseconds(static_cast<int64_t>(seconds * 1000)))
        == 0;
}

int64_t TransactionLog::session() const
{
    return _c._session;
}

int64_t TransactionLog::environment() const
{
    return _c._environment;
}

const std::string& TransactionLog::path() const
{
    return _c._path;
}

int64_t TransactionLog::lastSeq() const
{
    return _c._nextSeq;
}

TransactionStore& TransactionLogCore::store()
{
    if (!_reader)
        _reader = std::make_unique<FlushingStore>(*this);
    return *_reader;
}

namespace {

/// A copy of the store being written, taken away again unless it became whole.
/// Made before the store that writes it is opened, so closed after that is.
struct PartOfCopy
{
    std::string path;
    ~PartOfCopy()
    {
        if (!path.empty())
            TransactionLog::deleteStore(path);
    }
};

} // namespace

TransactionLog::Embedded TransactionLogCore::beginEmbed(int64_t branch, const std::string& saveId,
                                                       const std::string& trigger, int64_t head)
{
    flush();
    // A copy that cannot be written, for the tests, where nothing else can
    // make one fail (register 1008)
    if (std::getenv("FC_TXNLOG_COPY_FAILS"))
        THROWM(Base::RuntimeError, "told to fail (FC_TXNLOG_COPY_FAILS)");
    TransactionLog::Embedded out;
    out.saveId = saveId.empty() ? Base::Uuid::createUuid() : saveId;
    out.version = _nextVersion + 1;
    // The file-scope state (sec 27.40), into the store itself, so that the
    // copy carries it and a recovery after a crash has it as of this save.
    // The strings too (sec 27.50 item 2), which the copy then leaves out:
    // the file carries them as a member of its own.
    syncStrings(true);
    flush();
    _placed.clear();
    cleanOldValues();
    for (const auto& hash : std::set<std::string>(_fullLinks)) {
        if (_store->hasEntity(hash))
            cleanOldValue(hash);
        else
            _fullLinks.erase(hash);
    }
    // The save, by its id (sec 30.19 G1): the version it becomes and the
    // row its state is at, so a file that says only `Version` names a save
    // this history made. Before the copy is taken, which carries it.
    if (branch) {
        LogBranch saving;
        if (_store->getBranch(branch, saving))
            // ... and who asked for it, after the two numbers (entry 167): a
            // reader of the numbers alone stops there.
            _store->setMeta("save:" + out.saveId,
                            std::to_string(out.version) + " " + std::to_string(head ? head : saving.head)
                                + (trigger.empty() ? std::string() : " " + trigger));
    }
    _store->setMeta("last_object_id", std::to_string(_history.lastObjectId()));
    std::vector<std::pair<long, std::string>> names;
    names.reserve(_history.objectNames().size());
    for (const auto& n : _history.objectNames())
        names.emplace_back(n.second, n.first);
    _store->addObjectNames(names);
    _store->addObjectUids({_history.objectUids().begin(), _history.objectUids().end()});
    _store->addLastGeoIds({_history.lastGeoIds().begin(), _history.lastGeoIds().end()});
    std::vector<std::tuple<long, int, long>> counts;
    counts.reserve(_history.objectCounts().size());
    for (const auto& c : _history.objectCounts())
        counts.emplace_back(c.first.first, c.first.second, c.second);
    _store->addObjectCounts(counts);
    return out;
}

TransactionLog::Embedded TransactionLogCore::embed(const std::string& saveDate, int64_t branch,
                                                  const std::string& saveId,
                                                  const std::string& trigger, int64_t head)
{
    auto clock = std::chrono::steady_clock::now();
    auto split = [&clock]() {
        auto now = std::chrono::steady_clock::now();
        double secs = std::chrono::duration<double>(now - clock).count();
        clock = now;
        return secs;
    };
    TransactionLog::Embedded out = beginEmbed(branch, saveId, trigger, head);
    const std::string dir = _history.directory() + "/history";
    Base::FileInfo(dir).createDirectories();
    out.path = dir + "/embed-" + out.saveId + ".db";
    Base::FileInfo(out.path).deleteFile();
    // A part of a copy takes the room it is short of
    PartOfCopy part {out.path};
    const double tState = split();
    _store->copyTo(out.path);
    auto copy = TransactionStore::openSQLite(out.path);
    const double tCopy = split();
    finishEmbed(*copy, out, saveDate, branch, trigger);
    // The copy was the whole store; what retention took out is free pages,
    // which would travel in the file and come back as the live store when
    // it is opened elsewhere (sec 27.53).
    const double tRetain = split();
    copy->vacuum();
    copy.reset();
    part.path.clear();
    const double tVacuum = split();
    out.seconds = tState + tCopy + tRetain + tVacuum;
    FC_LOG("embed: state and flush " << tState << "s, copy " << tCopy << "s, retention "
           << tRetain << "s, vacuum " << tVacuum << "s");
    return out;
}

TransactionLog::Embedded TransactionLogCore::embedFolder(const std::string& saveDate,
                                                        int64_t branch, const std::string& folder,
                                                        const std::string& target,
                                                        const std::string& previous,
                                                        const std::string& saveId,
                                                        const std::string& trigger, int64_t head)
{
    auto clock = std::chrono::steady_clock::now();
    auto split = [&clock]() {
        auto now = std::chrono::steady_clock::now();
        double secs = std::chrono::duration<double>(now - clock).count();
        clock = now;
        return secs;
    };
    TransactionLog::Embedded out = beginEmbed(branch, saveId, trigger, head);
    out.path = target;
    Base::FileInfo(target).deleteFile();
    // Nor is a part of one to be moved in with the stage
    PartOfCopy part {target};
    const double tState = split();
    // What changed since the folder's last save, if that is what was
    // recorded, and the record starts again here either way: the copy
    // written below is the store as it is now, whichever way it is made.
    std::string changes;
    const bool recorded = _store->takeChanges(changes);
    if (!recorded)
        _store->beginChanges();
    const FolderTrack was = _folderTrack;
    _folderTrack.folder = folder;
    _folderTrack.saveId.clear();
    _folderTrack.copyId.clear();
    _folderTrack.pending = out.saveId;
    _folderTrack.pendingCopy = Base::Uuid::createUuid();
    std::unique_ptr<TransactionStore> copy;
    if (recorded && !was.saveId.empty() && FileHistory::samePath(was.folder, folder)
            && !previous.empty() && Base::FileInfo(previous).exists()) {
        try {
            if (!Base::FileInfo(previous).copyTo(target.c_str()))
                THROWM(Base::FileException, "cannot copy", previous.c_str())
            Base::FileInfo(target).setPermissions(Base::FileInfo::ReadWrite);
            copy = TransactionStore::openSQLiteCopy(target);
            // One written before it left the folders out (register 987) may
            // have them in the free space of its pages too
            if (copy->getMeta("names_only") != saveMark(*copy))
                THROWM(Base::RuntimeError, "the folder's history is from before names alone")
            // Another process may have saved the folder since: its copy is
            // then of a save this store did not record from.
            if (copy->getMeta("save_id") != was.saveId)
                THROWM(Base::RuntimeError, "the folder's history is of another save")
            // ... or of the same save made again elsewhere, to the history
            // alone, which keeps the save id (sec 38.21 F6). A copy older
            // than the token has none: made whole once.
            if (was.copyId.empty() || copy->getMeta("copy_id") != was.copyId)
                THROWM(Base::RuntimeError, "the folder's history is another copy")
            const auto keptBefore = copy->keptObjects();
            std::set<std::string> valuesBefore;
            for (const auto& k : copy->keptValues())
                valuesBefore.insert(k.hash);
            copy->applyChanges(changes);
            // What retention left out of this copy at an earlier save never
            // comes back by the record, which holds only rows the store
            // wrote since (sec 38.21 F3). A version that now travels -- a
            // limit raised, a pin, a newer one unnamed -- or a value or an
            // object kept since that the copy may have dropped: made whole.
            std::set<int64_t> has;
            for (const auto& v : copy->versions())
                has.insert(v.num);
            long named = 0, snapshots = 0;
            for (int64_t num : travelling(*_store, _store->versions(), named, snapshots)) {
                if (!has.count(num))
                    THROWM(Base::RuntimeError, "a version that travels now was left out before")
            }
            for (const auto& k : copy->keptValues()) {
                if (!valuesBefore.count(k.hash) && !copy->hasEntity(k.hash))
                    THROWM(Base::RuntimeError, "a value kept since was left out before")
            }
            auto keptNow = copy->keptObjects();
            std::sort(keptNow.begin(), keptNow.end());
            auto keptWas = keptBefore;
            std::sort(keptWas.begin(), keptWas.end());
            if (!std::includes(keptWas.begin(), keptWas.end(), keptNow.begin(), keptNow.end()))
                THROWM(Base::RuntimeError, "an object kept since may have rows left out before")
            out.updated = true;
        }
        catch (const Base::Exception& e) {
            FC_LOG("embed " << folder << ": copied whole, " << e.what());
            copy.reset();
            Base::FileInfo(target).deleteFile();
        }
    }
    if (!copy) {
        _store->copyTo(target);
        copy = TransactionStore::openSQLiteCopy(target);
    }
    const double tCopy = split();
    finishEmbed(*copy, out, saveDate, branch, trigger);
    copy->setMeta("copy_id", _folderTrack.pendingCopy);
    const double tRetain = split();
    // The check (sec 38.9): the same copy made whole, here and now, holds
    // the same rows. Not where retention trimmed rows: a copy trimmed save
    // after save squashes them otherwise than one trimmed once.
    if (out.updated && std::getenv("FC_TXNLOG_CHECK_FOLDER")) {
        const std::string check = target + ".check";
        Base::FileInfo(check).deleteFile();
        try {
            _store->copyTo(check);
            auto whole = TransactionStore::openSQLiteCopy(check);
            TransactionLog::Embedded same = out;
            finishEmbed(*whole, same, saveDate, branch, trigger);
            whole->setMeta("copy_id", _folderTrack.pendingCopy);
            whole.reset();
            out.checked = true;
            out.differences = copy->differences(check);
            for (const auto& d : out.differences)
                FC_ERR("embed " << folder << ": the copy brought up to date differs from one made"
                       " whole, " << d);
        }
        catch (const Base::Exception& e) {
            FC_ERR("embed " << folder << ": the check failed, " << e.what());
        }
        Base::FileInfo(check).deleteFile();
    }
    // A copy made whole carries the free pages retention made; one brought
    // up to date reuses them, and is rewritten only once they are a quarter
    // of it.
    if (!out.updated || copy->freeShare() > 0.25)
        copy->vacuum();
    copy.reset();
    part.path.clear();
    out.changes = changes.size();
    const double tVacuum = split();
    out.seconds = tState + tCopy + tRetain + tVacuum;
    FC_LOG("embed " << folder << (out.updated ? ": updated" : ": whole") << ", "
           << changes.size() << " bytes of changes; state and flush " << tState << "s, copy "
           << tCopy << "s, retention " << tRetain << "s, vacuum " << tVacuum << "s");
    return out;
}

void TransactionLogCore::folderSaved(const std::string& folder, const std::string& saveId)
{
    if (FileHistory::samePath(_folderTrack.folder, folder) && _folderTrack.pending == saveId) {
        _folderTrack.saveId = saveId;
        _folderTrack.copyId = _folderTrack.pendingCopy;
        _folderTrack.pending.clear();
        _folderTrack.pendingCopy.clear();
    }
}

void TransactionLogCore::untrackFolder()
{
    flush();
    if (_store)
        _store->endChanges();
    _folderTrack = FolderTrack();
}

namespace
{
std::string fileOfLinks(const FileHistory& history);
}  // namespace

void TransactionLogCore::finishEmbed(TransactionStore& copyRef, TransactionLog::Embedded& out,
                                     const std::string& saveDate, int64_t branch,
                                     const std::string& trigger)
{
    TransactionStore* copy = &copyRef;
    // Retention (16.4, 13.3, 37.4 P1): the versions that travel, and the
    // cache tier does not. Each branch's newest travels (sec 26.2 item 5),
    // so a switch in the file opened elsewhere checks out its own tip, with
    // the newest `snapshots` unnamed ones of each branch and the newest
    // `named` named ones (0 every one); a version a branch forked from and
    // a pinned one always. The rows older than the oldest version that
    // travels on a branch are left out as a trim leaves them (sec 16.7,
    // 27.71). A file that says `named` below 0 carries every named version
    // and every row, as before the bound.
    long keepNamed = 0, keepSnapshots = 0;
    const auto versions = copy->versions();
    const std::set<int64_t> travel = travelling(*copy, versions, keepNamed, keepSnapshots);
    std::vector<int64_t> evicted;
    std::set<int64_t> evictedAt;
    for (const auto& v : versions) {
        if (!travel.count(v.num)) {
            evicted.push_back(v.num);
            evictedAt.insert(v.seq);
        }
    }
    copy->dropTier("cache", evicted);
    if (keepNamed >= 0)
        out.rowsLeftOut = trimCopy(*copy, travel, evictedAt, keepSnapshots);
    copy->clearStrings();
    // The indexes are made again when the copy is adopted (setUp); in the
    // file they were a tenth of the copy (sec 27.69, 37.4).
    copy->dropIndexes();
    // Every blob the copy still holds as a file (23.16): a kept version's,
    // and an op value's. The ones kept as deltas travel inside the copy.
    for (const auto& hash : copy->entitiesStoredAs("file")) {
        LogEntity e;
        // Whatever kind: what is stored as a file is not in the copy itself
        if (!copy->getEntity(hash, e))
            continue;
        out.blobs.emplace_back(hash, e.data.empty() ? std::string() : "." + e.data);
    }
    // The copy's history ends at this save: a session still open here is
    // closed there, now. A closing time is all that says a user left (sec
    // 30.6 U2), and a file would otherwise say of everyone who was in when
    // it was saved that they never did.
    const double saved = now();
    for (const auto& session : copy->sessions()) {
        if (session.closed == 0)
            copy->closeSession(session.id, saved);
    }
    copy->setMeta("save_id", out.saveId);
    copy->setMeta("save_date", saveDate);
    if (!trigger.empty())
        copy->setMeta("save_trigger", trigger);
    copy->setMeta("version_counter", std::to_string(out.version));
    // The branch the file reopens on is the saving document's (sec 27.16):
    // the store's names whichever document of the file last switched, and a
    // version document saved as the file never sets it.
    if (branch)
        copy->setMeta("branch", std::to_string(branch));
    // No folder of this computer leaves with it (register 987): where this
    // document is, what script saved it, which file was merged, what a
    // recompute said. The document's own path is for the recovery alone,
    // which reads the live store
    // (a folder's copy brought up to date has none: the store says where)
    const std::string file = _store->getMeta("file");
    copy->setMeta("file", std::string());
    copy->setMeta("file_state", std::string());
    // The copy says its links from the folder of the file it goes into
    // (register 1069 step two): the one the document is saved to, or a copy
    // of it is written to. This store is said again once that save is in
    copy->setMeta("links_file", std::string());
    {
        const std::string to = _copyFile.empty() ? fileOfLinks(_history) : _copyFile;
        copy->beginBatch();
        try {
            sayLinksAgain(*copy, linksFile(), to);
            copy->commitBatch();
        }
        catch (...) {
            copy->rollbackBatch();
            throw;
        }
    }
    copy->rewriteTexts([&file](const std::string& text) {
        return rowWithoutFolders(text, file);
    });
    copy->setMeta("names_only", _namesOnly ? saveMark(*copy) : std::string());
}

namespace {

/// zstd at level 3 for anything over 128 bytes; smaller stays raw.
void compressInto(LogEntity& e, const std::string& bytes)
{
    e.size = bytes.size();
    e.data = bytes;
    e.enc = "raw";
#ifdef FC_HAVE_ZSTD
    if (bytes.size() > 128) {
        std::string out(ZSTD_compressBound(bytes.size()), '\0');
        size_t n = ZSTD_compress(out.data(), out.size(), bytes.data(), bytes.size(), 3);
        if (!ZSTD_isError(n)) {
            out.resize(n);
            e.data = std::move(out);
            e.enc = "zstd";
        }
    }
#endif
}

} // namespace

namespace
{
/// The file a link's way is said from: the document's, spelt as the document
/// has it, which is what a link's save reckons from (linkPathSavedIn()). The
/// history knows its file by what it physically is, another spelling where a
/// folder on the way is a link (/var, /private/var)
std::string fileOfLinks(const FileHistory& history)
{
    if (const Document* doc = history.home()) {
        std::string file = doc->FileName.getStrValue();
        FileHistory::splitVersion(file);
        if (!file.empty())
            return file;
    }
    return history.path();
}
}  // namespace

void TransactionLogCore::cleanOldValues()
{
    if (_namesOnly)
        return;
    // A save whose history cannot be written goes on without it: whatever is
    // wrong with one old value, or with this, the history still goes with it
    try {
        size_t cleaned = 0, left = 0;
        // All of them before the first is written: one made whole is stored
        // another way from there, and would be in none of the lists
        std::vector<std::string> values;
        for (const char* enc : {"raw", "zstd", "delta"}) {
            const auto stored = _store->entitiesStoredAs(enc);
            values.insert(values.end(), stored.begin(), stored.end());
        }
        for (const auto& hash : values) {
            const int cleanedNow = cleanOldValue(hash);
            cleaned += cleanedNow > 0 ? 1 : 0;
            left += cleanedNow < 0 ? 1 : 0;
        }
        _namesOnly = true;
        if (left)
            FC_WARN("transaction log of " << _history.path() << ": " << left
                    << " stored value(s) cannot be read and are left as they are");
        if (cleaned)
            FC_LOG("transaction log: the folder taken out of " << cleaned << " stored values");
    }
    catch (const Base::Exception& e) {
        FC_ERR("transaction log of " << _history.path()
               << ": its old values keep the folders in them, " << e.what());
    }
}

int TransactionLogCore::cleanOldValue(const std::string& hash)
{
    LogEntity e;
    if (!_store->getEntity(hash, e)
            || (e.kind != "prop" && e.kind != "xml" && e.kind != "skeleton"))
        return 0;
    std::string bytes;
    if (!readBytes(hash, bytes))
        return -1;
    // From the folder the store says its links from (linksFile())
    const std::string names = xmlWithoutFolders(bytes, true, linksFile());
    if (hasFullLink(names))
        _fullLinks.insert(hash);
    else
        _fullLinks.erase(hash);
    if (names == bytes)
        return 0;
    if (hasFullLink(bytes))
        _placed[hash] = bytes;
    // What is kept as a delta on it, first: ended in the middle of this, the
    // store has each value whole or on a base not yet changed
    for (const auto& on : _store->basedOn(hash)) {
        std::string whole;
        if (!readBytes(on, whole))
            return -1;
        LogEntity full;
        compressInto(full, whole);
        _store->reencodeEntity(on, full.enc, std::string(), full.data);
    }
    LogEntity full;
    compressInto(full, names);
    _store->reencodeEntity(hash, full.enc, std::string(), full.data);
    return 1;
}

namespace
{
const std::string linkOfXml("<XLink file=\"");

/// Whether the two files are in one folder: a link's way is the same from both.
/// However it is spelled, by a short name on Windows too, as the links' own rule
/// has it (DocInfo::wayFromElsewhere)
bool sameFolder(const std::string& a, const std::string& b)
{
    const auto folder = [](const std::string& file) {
        const std::string whole = FileHistory::canonicalPath(file);
        const size_t at = whole.find_last_of("/\\");
        return at == std::string::npos ? std::string() : whole.substr(0, at);
    };
    const std::string first = folder(a), second = folder(b);
    return first == second
        || (!first.empty() && !second.empty() && FileHistory::samePath(first, second));
}
}  // namespace

std::string TransactionLogCore::linksOfCopy(const std::string& xml) const
{
    // What is written into a copy says its links from the copy's folder, and
    // the snapshot of that save is taken from what is written: in the
    // document's history it is said as the document says it, which is the
    // value it has there already. The worker asks this, of its own log
    // alone: which copy is being written is told to this log while it is
    // idle (copyWrittenTo()), and nothing of another thread is read
    if (_copyFile.empty() || xml.find(linkOfXml) == std::string::npos)
        return xml;
    const std::string to = docFile();
    if (to.empty() || sameFolder(_copyFile, to))
        return xml;
    return xmlLinksMoved(xml, _copyFile, to);
}

void TransactionLogCore::noteFullLink(const std::string& hash, const std::string& xml)
{
    if (hasFullLink(xml))
        _fullLinks.insert(hash);
}

void TransactionLogCore::placesTakenBack()
{
    flush();
    for (const auto& value : _placed) {
        if (!_store->hasEntity(value.first))
            continue;
        LogEntity full;
        compressInto(full, value.second);
        _store->reencodeEntity(value.first, full.enc, std::string(), full.data);
        _fullLinks.insert(value.first);
    }
    _placed.clear();
}

std::string TransactionLogCore::linksFile() const
{
    return _linksFile.empty() ? fileOfLinks(_history) : _linksFile;
}

std::string TransactionLogCore::docFile() const
{
    // For the worker, which reads no property of the document: the main
    // thread may be setting the file's name just then. Told while the worker
    // is idle (TransactionLog::noteIdentity()); a core no document tells
    // has no worker either
    return _docFileTold ? _docFile : fileOfLinks(_history);
}

std::string TransactionLogCore::linksForStore(const std::string& xml) const
{
    if (_linksFile.empty() || xml.find(linkOfXml) == std::string::npos)
        return xml;
    return xmlLinksMoved(xml, docFile(), _linksFile);
}

std::string TransactionLogCore::linksFromStore(const std::string& xml) const
{
    if (_linksFile.empty() || xml.find(linkOfXml) == std::string::npos)
        return xml;
    return xmlLinksMoved(xml, _linksFile, fileOfLinks(_history));
}

void TransactionLogCore::linksSaidFrom(const std::string& file, const std::string& to)
{
    // One Save As after another that was not said yet: the store says its
    // links from where it did
    if (file.empty() || !_linksFile.empty())
        return;
    // Into the same folder every way stays what it is: nothing to mark, and
    // nothing to say again
    if (!to.empty() && sameFolder(file, to))
        return;
    flush();
    _linksFile = file;
    // With no room where the store is, the save goes on without the note:
    // this session knows, and the store is told again with the document's
    // new name or not at all (identityNoted())
    try {
        _store->setMeta("links_file", file);
    }
    catch (const Base::Exception& e) {
        FC_WARN("transaction log of " << _history.path()
                << ": where its links are said from is not noted, " << e.what());
    }
}

void TransactionLogCore::identityNoted(const std::string& label, const std::string& file)
{
    // The name of the file and where the links are said from, both or
    // neither: a recovery takes the document for the file named, and says
    // the links from there unless the store says another folder (register
    // 1069 step two)
    _store->beginBatch();
    try {
        if (!_linksFile.empty())
            _store->setMeta("links_file", _linksFile);
        _store->setMeta("label", label);
        _store->setMeta("file", file);
        _store->commitBatch();
    }
    catch (...) {
        _store->rollbackBatch();
        throw;
    }
}

void TransactionLogCore::linksStay()
{
    if (_linksFile.empty())
        return;
    flush();
    // The document is where the store says its links from, or it is not and
    // the store goes on saying them from there
    if (!sameFolder(_linksFile, fileOfLinks(_history)))
        return;
    _linksFile.clear();
    // (not written: a recovery finds the document in the folder noted, and
    // has nothing to say again)
    try {
        _store->setMeta("links_file", std::string());
    }
    catch (const Base::Exception& e) {
        FC_WARN("transaction log of " << _history.path()
                << ": where its links are said from stays noted, " << e.what());
    }
}

void TransactionLogCore::linksMoved(const std::string& file, const std::string& named)
{
    if (_linksFile.empty())
        return;
    flush();
    const std::string to = file.empty() ? fileOfLinks(_history) : file;
    // The whole of it or nothing: ended in its middle, the store says its
    // links from the old folder still, and says so. The name of the file
    // goes with it: with no room for it when the name changed, the store
    // names the old file still, and would say the links of another
    _store->beginBatch();
    try {
        const size_t said = sayLinksAgain(*_store, _linksFile, to);
        _store->setMeta("links_file", std::string());
        if (!named.empty())
            _store->setMeta("file", named);
        _store->commitBatch();
        if (said)
            FC_LOG("transaction log: " << said << " stored value(s) say their links from the"
                   " folder the document was saved to");
    }
    catch (const Base::Exception& e) {
        // Said by the next save that is in, and known to this session
        _store->rollbackBatch();
        FC_ERR("transaction log of " << _history.path()
               << ": its values say their links from the folder it was in, " << e.what());
        return;
    }
    catch (...) {
        _store->rollbackBatch();
        throw;
    }
    _linksFile.clear();
}

size_t TransactionLogCore::sayLinksAgain(TransactionStore& store, const std::string& from,
                                         const std::string& to)
{
    if (from.empty() || to.empty() || sameFolder(from, to))
        return 0;
    // All of them before the first is written: one made whole is stored
    // another way from there
    std::vector<std::string> values;
    for (const char* enc : {"raw", "zstd", "delta"}) {
        const auto stored = store.entitiesStoredAs(enc);
        values.insert(values.end(), stored.begin(), stored.end());
    }
    size_t said = 0;
    for (const auto& hash : values) {
        LogEntity e;
        if (!store.getEntity(hash, e) || (e.kind != "prop" && e.kind != "xml"))
            continue;
        // From this store: a copy has the value as this one does, and this
        // one is not changed while a copy is
        std::string bytes;
        if (!readBytes(hash, bytes) || bytes.find(linkOfXml) == std::string::npos)
            continue;
        const std::string moved = xmlLinksMoved(bytes, from, to);
        if (moved == bytes)
            continue;
        // What is kept as a delta on it, first: a delta is read by where
        // things are in its base
        for (const auto& on : store.basedOn(hash)) {
            std::string whole;
            if (!readBytes(on, whole))
                THROWM(Base::RuntimeError, "a stored value cannot be read")
            LogEntity full;
            compressInto(full, whole);
            store.reencodeEntity(on, full.enc, std::string(), full.data);
        }
        LogEntity full;
        compressInto(full, moved);
        store.resayEntity(hash, full.enc, full.data, static_cast<int64_t>(full.size));
        ++said;
    }
    return said;
}

std::string TransactionLogCore::hashNotTaken(std::string hash, const std::string& xml,
                                             const std::string& keyed)
{
    if (xml.find(linkOfXml) == std::string::npos)
        return hash;
    const std::string file = _linksFile.empty() ? docFile() : _linksFile;
    const auto files = linkFilesOf(xmlWithoutFolders(xml, false, file));
    for (int n = 0; n < 64 && _store->hasEntity(hash); ++n) {
        std::string stored;
        if (!readBytes(hash, stored)
                || linkFilesOf(xmlWithoutFolders(stored, false, file)) == files)
            break;
        // The value there names other files: it was said again after a Save
        // As, and this one has the text it had (register 1069 step two)
        hash = hashBytes(keyed + '\0' + "said again " + std::to_string(n));
    }
    return hash;
}

size_t TransactionLogCore::trimCopy(TransactionStore& copy, const std::set<int64_t>& travel,
                                   const std::set<int64_t>& evictedAt, long snapshots)
{
    // Each branch cut at the oldest version that travels on its chain, as
    // trimBranch() cuts it with the bridge (sec 16.7, 27.71); in turn, so a
    // branch trimmed sees what the ones before it left. The version a cut
    // keeps is named for it, as a trim names it: it is what the rows after
    // it start from, and the file opened elsewhere must not evict it.
    size_t left = 0;
    for (const auto& b : copy.branches()) {
        std::set<int64_t> points {0, b.head};
        for (const auto& t : copy.chain(b.head)) {
            points.insert(t.seq);
            points.insert(t.parent);
        }
        LogVersion keep;
        bool have = false;
        long unnamed = 0;
        for (const auto& v : copy.versions()) {
            if (!travel.count(v.num) || !points.count(v.seq))
                continue;
            if (v.kind != "named" && !v.ofCopy())
                ++unnamed;
            if (!have || v.seq < keep.seq) {
                keep = v;
                have = true;
            }
        }
        if (!have || keep.seq <= 0)
            continue;
        // Only where the bound binds: the copy left a version of the chain
        // out, or the chain carries as many unnamed ones as it may -- the
        // live store evicts past the same count (P6) before the copy sees
        // them. A chain under the bound keeps its rows back to the start
        // the oldest of its versions is reached from.
        if (unnamed < snapshots
                && std::none_of(evictedAt.begin(), evictedAt.end(), [&](int64_t seq) {
                       return seq < keep.seq && points.count(seq);
                   }))
            continue;
        TrimPlan plan = planTrim(copy, b, keep, true);
        // What travels stays, whatever row it is at.
        plan.versions.erase(std::remove_if(plan.versions.begin(), plan.versions.end(),
                                           [&travel](int64_t num) { return travel.count(num) != 0; }),
                            plan.versions.end());
        // The kept version's own row stays too, where a trim takes it (a
        // bridge keeps it anyway): a copy opened elsewhere starts at the
        // version its open recorded, at the last row the two files share,
        // and an import of its fork (sec 30.13) meets ours there.
        if (plan.span.empty())
            plan.rows.erase(std::remove(plan.rows.begin(), plan.rows.end(), keep.seq),
                            plan.rows.end());
        if (plan.rows.empty())
            continue;
        if (keep.kind != "named")
            copy.nameVersion(keep.num, "trim " + b.name);
        applyTrim(copy, plan, b.name);
        left += plan.removed + plan.squashed;
    }
    return left;
}

void TransactionLog::historyRetention(TransactionStore& store, long& named, long& snapshots)
{
    // Sec 37.4 P1: the file's own, else the preferences.
    auto number = [&store](const char* key, long dflt) {
        const std::string value = store.getMeta(key);
        if (value.empty())
            return dflt;
        try {
            return std::stol(value);
        }
        catch (...) {
            return dflt;
        }
    };
    named = number("keep_named", DocumentParams::getTransactionLogKeepNamed());
    snapshots = std::max(1L, number("keep_snapshots",
                                    DocumentParams::getTransactionLogKeepVersions()));
}

void TransactionLog::setHistoryRetention(TransactionStore& store, long named, long snapshots)
{
    store.setMeta("keep_named", std::to_string(named));
    store.setMeta("keep_snapshots", std::to_string(std::max(1L, snapshots)));
}

std::set<int64_t> TransactionLog::pinnedVersions(TransactionStore& store)
{
    std::set<int64_t> pinned;
    std::istringstream pins(store.getMeta("pins"));
    for (std::string line; std::getline(pins, line);) {
        const long long num = std::atoll(line.c_str());
        if (num > 0)
            pinned.insert(num);
    }
    return pinned;
}

bool TransactionLog::readRecoveryMeta(const std::string& oldDir, RecoverInfo& info)
{
    const std::string path = oldDir + "/history/log.db";
    if (!Base::FileInfo(path).exists())
        return false;
    const auto session = CrashRecovery::look(oldDir);
    info.label = session.label;
    info.fileName = session.fileName;
    return session.trouble.empty();
}

void TransactionLog::noteIdentity()
{
    // A version or a branch opened from the file writes to the file's own log:
    // a crash recovery after it named the document `<file>@<branch>@v<num>`
    if (_doc.testStatus(Document::VersionDoc))
        return;
    // Where the document is, for the log's worker (docFile()): told with the
    // log up to date, so that what it was given before is stored as of the
    // file it was given in, and the worker is idle when the word changes
    try {
        _c.flush();
    }
    catch (...) {
    }
    _c._docFile = fileOfLinks(_c._history);
    _c._docFileTold = true;
    std::string label = _doc.Label.getValue();
    std::string file = _doc.FileName.getValue();
    post([this, label, file]() {
        _c.identityNoted(label, file);
    });
}

bool TransactionLog::recover(const std::string& oldDir, RecoverInfo& info)
{
    flush();
    const std::string oldLog = oldDir + "/history/log.db";
    if (!Base::FileInfo(oldLog).exists())
        return false;
    if (_c._nextSeq != 0 || _c._nextVersion != 0) {
        FC_ERR("transaction log of " << _doc.getName() << " has history; not recovering "
               << oldDir);
        return false;
    }
    _c.closeSessions();
    _c._store.reset();
    auto dropOwn = [this]() {
        for (const char* suffix : {"", "-wal", "-shm", "-journal"}) {
            Base::FileInfo(_c._path + suffix).deleteFile();
        }
    };
    dropOwn();
    // Taken, not moved (sec 25.9, register 857): `oldDir` is the only place
    // the crashed session is, and stays as it is until the document rebuilt
    // from what is taken here can be recovered from by itself.
    // Application::recoverDocument() removes it then.
    auto& manager = _doc.getFileBlobManager();
    try {
        for (const auto& name : CrashRecovery::takeBlobs(
                 oldDir + "/blobs", _doc.getFileHistory().directory() + "/blobs")) {
            FC_WARN("recovery of " << oldDir << ": '" << name << "' cannot be read");
        }
        CrashRecovery::step("blobs");
        CrashRecovery::copyStore(oldLog, _c._path);
        CrashRecovery::step("log");
    }
    catch (...) {
        // This document has a log of its own again, for as long as it lives
        try {
            dropOwn();
            openStore();
            _c.openProcessSession();
        }
        catch (const Base::Exception& e) {
            FC_ERR("transaction log of " << _doc.getName() << ": " << e.what());
        }
        throw;
    }
    manager.recoverStore();

    openStore();
    // A document saved as a folder read its saved blobs where they are, so
    // the store left behind does not have them (docs/TransactionLogJournal.md sec
    // 38.9): they are read from the folder again. Its name is the log's, the
    // recovered document having none yet.
    const std::string file = _c._store->getMeta("file");
    if (!file.empty() && Base::FileInfo(file).isDir())
        manager.holdFolderBlobs(file);
    // One in an archive has what was saved, and could not be read then
    // (register 1492)
    manager.setOriginal(file);
    _c._blobs.clear();
    _c._sourced.clear();
    std::vector<std::string> absent;
    for (const auto& hash : _c._store->entitiesStoredAs("file")) {
        if (auto blob = manager.recovered(hash)) {
            _c._blobs[hash] = blob;
        }
        else if (auto saved = manager.fromOriginal(hash)) {
            _c._blobs[hash] = saved;
        }
        else {
            absent.push_back(hash);
        }
    }
    size_t missing = 0;
    for (const auto& hash : absent) {
        // Those that were asked for while another program had the file: it may have
        // let go of it since
        if (auto saved = manager.fromOriginal(hash)) {
            _c._blobs[hash] = saved;
            continue;
        }
        ++missing;
        CrashRecovery::lacking(hash);
    }
    if (missing)
        FC_WARN("recovery of " << _doc.getName() << ": " << missing
                << " blob(s) the log names are not in the store left behind");
    const double closed = now();
    for (const auto& session : _c._store->sessions()) {
        if (session.closed == 0) {
            _c._store->closeSession(session.id, closed);
            info.crashedSessions.push_back(session.id);
        }
    }
    info.label = _c._store->getMeta("label");
    info.fileName = _c._store->getMeta("file");
    info.fileState = _c._store->getMeta("file_state");
    // Ended in a Save As to another folder: the document recovered is the
    // one of the file the store names, and its links are said from there
    // (register 1069 step two)
    if (!info.fileName.empty())
        _c.linksMoved(info.fileName);
    _c.openProcessSession();
    FC_LOG("transaction log of " << _doc.getName() << " recovered from " << oldDir << ": seq "
           << _c._nextSeq << ", versions " << _c._nextVersion);
    return true;
}

void TransactionLog::noteFileState(const std::string& state)
{
    // As noteIdentity(): a version opened from the file is not the file
    if (_doc.testStatus(Document::VersionDoc))
        return;
    post([this, state]() {
        // With no room for it a recovery takes the file for another's, and asks
        try {
            _c._store->setMeta("file_state", state);
        }
        catch (const Base::Exception& e) {
            FC_WARN("transaction log of " << _c._history.path()
                    << ": the state of its file is not noted, " << e.what());
        }
    });
}

int64_t TransactionLog::recordRecovery(const std::string& script)
{
    return record("recover", "Recovered", script);
}

int64_t TransactionLog::record(const char* kind, const std::string& name,
                               const std::string& script, int64_t mergeFrom)
{
    LogTransaction t;
    number(t);
    t.mergeFrom = mergeFrom;
    t.kind = kind;
    t.name = name;
    t.time = now();
    t.script = script;
    remember(t, nullptr);
    post([this, t]() mutable {
        std::vector<LogOp> none;
        _c._store->append(t, none);
    });
    return t.seq;
}

int64_t TransactionLog::keepFile(const FileBlobHandle& file, const std::string& name,
                                 const std::string& script)
{
    // docs/TransactionLogJournal.md sec 30.29: a row that says who sent what, under
    // whoever acts, and the bytes held as one blob. The blob is made
    // durable and named in the store before the row that says it is there.
    LogTransaction t;
    number(t);
    t.kind = "request";
    t.name = name;
    t.time = now();
    t.script = script;
    remember(t, nullptr);
    post([this, t, file]() mutable {
        std::vector<LogOp> none;
        std::string hash;
        try {
            hash = _c.putBlob(file);
        }
        catch (...) {
            _c._store->append(t, none);   // the row whatever the blob did
            throw;
        }
        _c._store->append(t, none);
        _c._store->holdFile(t.seq, hash);
    });
    return t.seq;
}

FileBlobHandle TransactionLog::heldFile(int64_t seq)
{
    flush();
    for (const auto& f : _c._store->heldFiles()) {
        if (f.seq != seq)
            continue;
        if (auto blob = _c.liveBlob(f.hash))
            return blob;
        _c.restoreBlob(f.hash, std::string());
        return _c.liveBlob(f.hash);
    }
    return FileBlobHandle();
}

int64_t TransactionLog::login(const Actor& actor)
{
    const int64_t session = _c.sessionOf(&actor);
    // A version document not yet changed is on no branch, and a login is
    // no change (sec 27.5): the session says who came, with no row.
    if (_branch == 0 || !session || session == _c._session)
        return 0;
    auto quoted = [](const std::string& text) {
        std::string j = "\"";
        for (char c : text) {
            if (c == '"' || c == '\\')
                j += '\\';
            j += static_cast<unsigned char>(c) < 0x20 ? ' ' : c;
        }
        return j + '"';
    };
    // Who, how the name is known, and what the connection may do (sec 30.6
    // U2). Where it came from is not recorded.
    std::string script = "{\"user\":" + quoted(actor.name) + ",\"kind\":\""
        + Actor::kindName(actor.kind) + "\",\"access\":" + quoted(actor.access)
        + ",\"verified\":" + (actor.kind == Actor::Verified ? "true" : "false");
    // Which browser (sec 30.32), so it can be followed from one login to
    // another, under whatever token or sign-in.
    if (!actor.device.empty())
        script += ",\"device\":" + quoted(actor.device);
    script += "}";
    LogTransaction t;
    t.session = session;
    number(t);
    t.kind = "login";
    t.name = "Login " + actor.name;
    t.time = now();
    t.script = script;
    remember(t, nullptr);
    post([this, t]() mutable {
        std::vector<LogOp> none;
        _c._store->append(t, none);
    });
    return t.seq;
}

bool TransactionLog::logout(const Actor& actor)
{
    return _c.closeLogin(actor);
}

std::pair<std::string, std::string> TransactionLog::userOf(const Actor* actor) const
{
    if (!actor || actor->kind == Actor::Local)
        return {Actor::kindName(Actor::Local), _c._localName};
    return {Actor::kindName(actor->kind), actor->name};
}

int64_t TransactionLog::importSession(const LogSession& session, const LogUser& user,
                                      const std::string& environment, const std::string& file)
{
    flush();
    auto& store = *_c._store;
    if (!session.uuid.empty()) {
        for (const auto& s : store.sessions()) {
            if (s.uuid == session.uuid)
                return s.id;
        }
    }
    // The other copy's desktop user is its own (sec 30.13 F4).
    const bool local = user.kind.empty() || user.kind == Actor::kindName(Actor::Local);
    const std::string name = user.name.empty() ? std::string("host") : user.name;
    const int64_t here = local ? store.user(Actor::kindName(Actor::Fork), name + " (" + file + ")")
                               : store.user(user.kind, name);
    const int64_t env = store.environment(environment);
    const int64_t id = store.openSession(env, here, session.host, session.access, session.uuid,
                                         session.opened);
    store.closeSession(id, session.closed > 0 ? session.closed : session.opened);
    return id;
}

int64_t TransactionLog::reappend(LogTransaction t)
{
    // The record as it was made -- its kind, name, annotation, time and
    // session -- at the head, under a new number.
    number(t);
    t.mergeFrom = 0;
    t.inverts = 0;
    remember(t, nullptr);
    post([this, t]() mutable {
        std::vector<LogOp> none;
        _c._store->append(t, none);
    });
    return t.seq;
}

bool TransactionLog::othersStandOn(const std::vector<int64_t>& seqs) const
{
    for (const TransactionLog* cursor : _c._cursors) {
        if (cursor != this && std::find(seqs.begin(), seqs.end(), cursor->_head) != seqs.end())
            return true;
    }
    return false;
}

Document* TransactionLog::otherStandingOn(const std::set<int64_t>& rows,
                                          const std::set<int64_t>& versions) const
{
    for (const TransactionLog* cursor : _c._cursors) {
        if (cursor == this)
            continue;
        // One at a version needs the version, which is whole: its row may go
        // (a pin's frozen document; a first change then forks from it).
        if (cursor->_branch == 0 && cursor->_at) {
            if (versions.count(cursor->_at))
                return &cursor->_doc;
            continue;
        }
        if (rows.count(cursor->_head))
            return &cursor->_doc;
    }
    return nullptr;
}

int64_t TransactionLog::forkHere(int64_t target, const std::string& name)
{
    flush();
    auto& store = *_c._store;
    LogBranch taken;
    if (name.empty() || store.findBranch(name, taken))
        THROWM(Base::ValueError, "branch name '" + name + "' is empty or taken");
    LogBranch branch;
    branch.name = name;
    branch.fromVersion = _at;
    branch.fromSeq = _head;
    branch.head = _head;
    branch.target = target;
    branch.created = now();
    store.addBranch(branch);
    // The fork point outlives eviction, as createBranch's does (17.1):
    // named, so the branch's `from_version` names a version that is there.
    LogVersion fork;
    if (_at && store.getVersion(_at, fork) && fork.kind != "named")
        store.nameVersion(_at, "branch " + name);
    auto held = _c._holders.find(_branch);
    if (held != _c._holders.end() && held->second == this)
        _c._holders.erase(held);
    _c._holders[branch.id] = this;
    _branch = branch.id;
    _at = 0;
    return branch.id;
}

void TransactionLog::moveHead(int64_t head)
{
    flush();
    _head = head;
}

bool TransactionLog::setBranch(int64_t id)
{
    flush();
    LogBranch branch;
    if (!_c._store->getBranch(id, branch))
        return false;
    // One document per branch (sec 27.7, git's worktree rule).
    auto other = _c._holders.find(id);
    if (other != _c._holders.end() && other->second != this)
        THROWM(Base::RuntimeError, "branch '" + branch.name + "' is open in "
                                       + other->second->_doc.Label.getStrValue());
    auto held = _c._holders.find(_branch);
    if (held != _c._holders.end() && held->second == this)
        _c._holders.erase(held);
    _c._holders[id] = this;
    _branch = id;
    _head = branch.head;
    _at = 0;
    // The branch a file continues on when it is next opened: a version
    // document's is not the file's, until it is saved as the file.
    if (!_doc.testStatus(Document::VersionDoc))
        _c._store->setMeta("branch", std::to_string(id));
    return true;
}

bool TransactionLog::planBranch(LogBranch& from, std::string& name)
{
    auto& store = *_c._store;
    LogVersion version;
    const bool haveVersion = _at && store.getVersion(_at, version);
    // The branch whose tip this is, if nothing moved it since and no
    // document holds it: the version's document continues it.
    bool haveFrom = false;
    for (const auto& b : store.branches()) {
        if (haveVersion ? b.id == version.branch : b.head == _head) {
            from = b;
            haveFrom = true;
            break;
        }
    }
    if (haveFrom && from.closed == 0 && !_c._holders.count(from.id)
            && _c.unchangedSince(from.head, _head)) {
        name = from.name;
        return true;
    }
    // A branch of its own (sec 27.5 ruling 3), named after where it forked.
    std::string base = haveFrom ? from.name : std::string("branch");
    base += haveVersion ? "@v" + std::to_string(version.num) : "@" + std::to_string(_head);
    name = base;
    LogBranch taken;
    for (int i = 2; store.findBranch(name, taken); ++i)
        name = base + "#" + std::to_string(i);
    return false;
}

std::string TransactionLog::branchName()
{
    LogBranch branch;
    if (_branch != 0)
        return store().getBranch(_branch, branch) ? branch.name : std::string();
    std::string name;
    planBranch(branch, name);
    return name;
}

void TransactionLog::ensureBranch()
{
    if (_branch != 0)
        return;
    flush();
    auto& store = *_c._store;
    LogVersion version;
    const bool haveVersion = _at && store.getVersion(_at, version);
    LogBranch from;
    std::string name;
    if (planBranch(from, name)) {
        _c._holders[from.id] = this;
        _branch = from.id;
        _head = from.head;
        _at = 0;
        return;
    }
    LogBranch branch;
    branch.name = name;
    branch.fromVersion = haveVersion ? version.num : 0;
    branch.fromSeq = _head;
    branch.head = _head;
    branch.created = now();
    store.addBranch(branch);
    if (haveVersion && version.kind != "named")
        _c.store().nameVersion(version.num, "branch " + name);   // anchors it (37.4 P7)
    _c._holders[branch.id] = this;
    _branch = branch.id;
    _at = 0;
    FC_LOG(_doc.getName() << " branches as '" << name << "' at its first change");
    // The branch's own record, before the row that made it.
    std::ostringstream script;
    script << "{\"from_version\":" << branch.fromVersion << ",\"from_seq\":" << branch.fromSeq
           << ",\"implicit\":true}";
    LogTransaction t;
    number(t);
    t.kind = "branch";
    t.name = "Branch " + name;
    t.time = now();
    t.script = script.str();
    remember(t, nullptr);
    post([this, t]() mutable {
        std::vector<LogOp> none;
        _c._store->append(t, none);
    });
    _doc.refreshVersionNames();
    _doc.signalBranchesChanged(_doc);
}

Document* TransactionLogCore::holderOf(int64_t id) const
{
    auto it = _holders.find(id);
    return it != _holders.end() ? &it->second->_doc : nullptr;
}

std::vector<Document*> TransactionLogCore::documents() const
{
    std::vector<Document*> docs;
    for (auto cursor : _cursors)
        docs.push_back(&cursor->_doc);
    return docs;
}

bool TransactionLogCore::unchangedSince(int64_t head, int64_t seq)
{
    if (head == seq)
        return true;
    if (head < seq)
        return false;
    flush();
    bool reached = false;
    for (const auto& t : _store->chain(head, seq)) {
        if (t.seq == seq)
            reached = true;
        else if (t.seq > seq && !_store->ops(t.seq).empty())
            return false;
    }
    return reached;
}

Document* TransactionLogCore::documentAt(const LogVersion& version, bool frozen)
{
    // A document is the version when its branch moved past it only by
    // records -- a save, a snapshot, a switch: rows with no ops.
    for (auto cursor : _cursors) {
        // A pin takes only the frozen instance, which never moves (sec
        // 27.14, 27.22); anything else never takes it.
        if (frozen != cursor->_doc.testStatus(Document::FrozenVersion))
            continue;
        if (cursor->_head == version.seq)
            return &cursor->_doc;
        if (cursor->_branch != version.branch && cursor->_branch != 0)
            continue;
        if (unchangedSince(cursor->_head, version.seq))
            return &cursor->_doc;
    }
    return nullptr;
}

// The file-level half is the core's (sec 27.7); a document's log hands it on.

TransactionStore& TransactionLog::store()
{
    return _c.store();
}

bool TransactionLog::readValue(const std::string& hash, CapturedValue& out)
{
    return _c.readValue(hash, out);
}

bool TransactionLog::readBytes(const std::string& hash, std::string& out, LogEntity* entity,
                               int depth)
{
    return _c.readBytes(hash, out, entity, depth);
}

FileBlobHandle TransactionLog::heldBlob(const std::string& hash)
{
    return _c.heldBlob(hash);
}

size_t TransactionLog::heldBlobCount()
{
    return _c.heldBlobCount();
}

bool TransactionLog::readRevert(int64_t seq, Revert& out)
{
    return _c.readRevert(seq, out);
}

TransactionLog::Embedded TransactionLog::embed(const std::string& saveDate,
                                               const std::string& trigger)
{
    _lastEmbed = _c.embed(saveDate, _branch, std::string(), trigger, _head);
    return _lastEmbed;
}

TransactionLog::Embedded TransactionLog::embedFolder(const std::string& saveDate,
                                                    const std::string& folder,
                                                    const std::string& target,
                                                    const std::string& previous,
                                                    const std::string& trigger)
{
    _lastEmbed = _c.embedFolder(saveDate, _branch, folder, target, previous, std::string(),
                                trigger, _head);
    return _lastEmbed;
}

TransactionLog::Embedded TransactionLog::embedFolderForFile(const std::string& saveDate,
                                                           const std::string& saveId,
                                                           const std::string& folder,
                                                           const std::string& target,
                                                           const std::string& previous,
                                                           const std::string& trigger)
{
    // Branch 0: the branch the file reopens on stays the store's, as
    // embedForFile() leaves it.
    _lastEmbed = _c.embedFolder(saveDate, 0, folder, target, previous, saveId, trigger);
    return _lastEmbed;
}

void TransactionLog::folderSaved(const std::string& folder, const std::string& saveId)
{
    _c.folderSaved(folder, saveId);
}

void TransactionLog::untrackFolder()
{
    _c.untrackFolder();
}

TransactionLog::Embedded TransactionLog::embedForFile(const std::string& saveDate,
                                                      const std::string& saveId,
                                                      const std::string& trigger)
{
    return _c.embed(saveDate, 0, saveId, trigger);
}

std::string TransactionLog::noteSave(const std::string& trigger)
{
    flush();
    const std::string id = Base::Uuid::createUuid();
    const std::string num = std::to_string(_c._store->lastVersion());
    _c._store->setMeta("save:" + id, num + " " + std::to_string(_head)
                                         + (trigger.empty() ? std::string() : " " + trigger));
    return num + " " + id;
}

bool TransactionLog::notAdopted() const
{
    return _c._notAdopted;
}

void TransactionLog::goesOnAlone()
{
    _c._notAdopted = false;
}

void TransactionLog::copyWrittenTo(const std::string& file)
{
    // What was given before is stored first, and what the copy gave is
    // stored before the copy is forgotten; and the worker, which reads this,
    // is idle when it changes
    try {
        flush();
    }
    catch (...) {
        // Set whatever comes of that: a copy that is written must not stay
        // the folder every later value is taken to be said from
        _c._copyFile = file;
        throw;
    }
    _c._copyFile = file;
}

void TransactionLog::placesTakenBack()
{
    if (_c._store && !_c._readsOther)
        _c.placesTakenBack();
}

void TransactionLog::linksSaidFrom(const std::string& file, const std::string& to)
{
    if (_c._store && !_c._readsOther)
        _c.linksSaidFrom(file, to);
}

void TransactionLog::linksMoved()
{
    if (_c._store && !_c._readsOther)
        _c.linksMoved(std::string(), _doc.testStatus(Document::VersionDoc)
                                         ? std::string()
                                         : std::string(_doc.FileName.getValue()));
}

void TransactionLog::linksStay()
{
    if (_c._store && !_c._readsOther)
        _c.linksStay();
}

bool TransactionLog::isOpen() const
{
    return _c._store != nullptr;
}

std::string TransactionLog::plainReason(const std::string& what,
                                        const std::vector<std::string>& dirs)
{
    // As the database says it, or a file that was not written whole
    if (what.find("disk is full") != std::string::npos
        || what.find(App::whyNotWhole(ENOSPC)) != std::string::npos) {
        std::string least;
        qint64 room = -1;
        for (const auto& dir : dirs) {
            const QStorageInfo disk(QString::fromUtf8(dir.c_str()));
            if (disk.isValid() && (room < 0 || disk.bytesAvailable() < room)) {
                room = disk.bytesAvailable();
                least = dir;
            }
        }
        if (least.empty())
            return App::whyNotWhole(ENOSPC);
        // The first is the document's place among the temporary files
        return least == dirs.front()
            ? sentence(QT_TRANSLATE_NOOP("App", "the disk of the temporary folder is full (%1)"),
                       {least})
            : sentence(QT_TRANSLATE_NOOP("App", "the disk is full (%1)"), {least});
    }
    std::string why = what;
    const std::string mine = "Transaction log: ";
    if (why.compare(0, mine.size(), mine) == 0)
        why.erase(0, mine.size());
    for (const char* sql : {" in CREATE ", " in COMMIT", " in INSERT ", " in PRAGMA ", " in BEGIN",
                            " in UPDATE ", " in DELETE ", " in SELECT ", " in VACUUM", " in DROP "}) {
        const auto at = why.find(sql);
        if (at != std::string::npos)
            why.erase(at);
    }
    return why;
}

void TransactionLog::sayNotRead(const std::string& name, const std::string& what,
                                const std::string& dir, uint64_t need)
{
    const QStorageInfo disk(QString::fromUtf8(dir.c_str()));
    const bool full = disk.isValid() && disk.bytesAvailable() < static_cast<qint64>(need);
    const std::string why = plainReason(full ? "disk is full" : what, {dir});
    const std::string text = sentence(
        QT_TRANSLATE_NOOP("App", "The history of '%1' could not be read: %2. The document is open, "
                          "and its history stays in it: saving keeps it as it is. The steps of this "
                          "session are not added to it. To go on with the history, close the "
                          "document and open it again when that is mended."),
        {name, why});
    Base::Console().translatedUserWarning(name, "%s\n", text.c_str());
}

void TransactionLog::deleteStore(const std::string& path)
{
    for (const char* tail : {"", "-journal", "-wal", "-shm"})
        Base::FileInfo(path + tail).deleteFile();
}

bool TransactionLog::copyStore(const std::string& from, const std::string& to)
{
    deleteStore(to);
    const Base::FileInfo source(from);
    if (!source.exists())
        return false;
    if (cloneFile(from, to)
        || (source.copyTo(to.c_str()) && Base::FileInfo(to).size() == source.size())) {
        Base::FileInfo(to).setPermissions(Base::FileInfo::ReadWrite);
        return true;
    }
    deleteStore(to);
    return false;
}

bool TransactionLog::savedAt(TransactionStore& store, const std::string& saveId,
                             int64_t& version, int64_t& seq, std::string* trigger)
{
    version = 0;
    seq = 0;
    if (saveId.empty())
        return false;
    const std::string meta = store.getMeta("save:" + saveId);
    if (meta.empty())
        return false;
    std::istringstream in(meta);
    in >> version >> seq;
    if (trigger) {
        // The rest of the line, which may hold spaces; none for a save
        // recorded before triggers were (entry 167)
        std::string rest;
        std::getline(in, rest);
        const auto start = rest.find_first_not_of(' ');
        *trigger = start == std::string::npos ? std::string("unknown") : rest.substr(start);
    }
    return seq > 0;
}

Document* TransactionLog::holderOf(int64_t id) const
{
    return _c.holderOf(id);
}

std::vector<Document*> TransactionLog::documents() const
{
    return _c.documents();
}

Document* TransactionLog::documentAt(const LogVersion& version)
{
    return _c.documentAt(version);
}

void TransactionLog::forgetLiveValues()
{
    // Sec 26: the document was made another branch's state without a
    // transaction, so nothing the log knew of its live values holds -- what
    // an after ref waits on, which properties it holds current, the copies
    // kept for the next edit. The next snapshot serialises afresh.
    // This document's only: the hashes are the file's, by property, and
    // another document of the file still holds its own current (sec 29.6).
    flush();
    _pending.clear();
    for (int64_t key : _recorded)
        _c._hashById.erase(key);
    _recorded.clear();
    _misses.clear();
    TransactionCopyCache::dropOwner(this);
}

void TransactionLog::forgetValue(const Property& prop)
{
    _recorded.erase(prop.getID());
}

void TransactionLog::forgetProperties(std::vector<int64_t> ids)
{
    if (ids.empty())
        return;
    for (int64_t id : ids)
        _recorded.erase(id);
    if (_c.isReader())
        return;   // writes nothing, so holds nothing
    post([this, ids = std::move(ids)]() {
        for (int64_t id : ids)
            _c._hashById.erase(id);
    });
}

bool TransactionLog::recorded(const Property& prop) const
{
    return _recorded.count(prop.getID()) != 0;
}

size_t TransactionLog::heldCount()
{
    flush();
    return _c._hashById.size();
}

bool TransactionLog::objectsChangedSince(int64_t seq, std::set<long>& objects,
                                         std::set<long>* views)
{
    flush();
    objects.clear();
    if (views)
        views->clear();
    if (seq == _head)
        return true;
    if (seq <= 0 || !_c._store)
        return false;
    const auto rows = _c._store->chain(_head, seq);
    // Not this branch's row, or trimmed: nothing can be said since it.
    if (rows.empty() || rows.front().seq != seq)
        return false;
    for (const auto& t : rows) {
        if (t.seq == seq)
            continue;
        for (const auto& op : _c._store->ops(t.seq)) {
            if (op.ckind == "obj")
                objects.insert(op.cid);
            else if (views && op.ckind == "view")
                views->insert(op.cid);
        }
    }
    return true;
}

bool TransactionLog::hasVersion(int64_t num)
{
    flush();
    LogVersion v;
    return num > 0 && _c._store && _c._store->getVersion(num, v);
}

bool TransactionLog::adoptStore(const std::string& path, const std::string& folder)
{
    if (!_c.adoptEmbedded(path, folder))
        return false;
    pickBranch();
    _adopted = true;
    // The copy does not say where the document is (register 987); the
    // recovery is to know
    noteIdentity();
    return true;
}

bool TransactionLog::adoptClosed(const std::string& path, const std::string& folder)
{
    if (!adoptStore(path, folder))
        return false;
    return setBranch(_c.closeAdopted());
}

void TransactionLog::closeStore()
{
    flush();
    // What it recorded goes with it (sec 38.9): a folder's next save
    // copies the store whole.
    _c._folderTrack = TransactionLogCore::FolderTrack();
    _c._store.reset();
}

bool TransactionLog::reopenStore()
{
    if (_c._store)
        return true;
    try {
        openStore();
        FC_LOG("transaction log moved to " << _c._path);
        return true;
    }
    catch (Base::Exception& e) {
        FC_ERR("cannot reopen the transaction log of " << _doc.getName() << ": " << e.what());
    }
    return false;
}

TransactionLog::~TransactionLog()
{
    // The worker is the file's and goes on; this document's jobs, which
    // name this cursor, are written before it goes.
    _c._cursors.erase(this);
    auto held = _c._holders.find(_branch);
    if (held != _c._holders.end() && held->second == this)
        _c._holders.erase(held);
    TransactionCopyCache::dropOwner(this);
    try {
        flush();
    }
    catch (...) {
    }
}

void TransactionLog::onRecompute(const std::vector<RecomputedObject>& objects, double seconds,
                                 Transaction* open)
{
    // A version document recomputed but not changed is still the version:
    // no record, and no branch for it (sec 27.5).
    if (objects.empty() || _branch == 0)
        return;
    try {
        LogTransaction t;
        t.kind = "recompute";
        t.name = "recompute";
        t.time = now();
        // Recorded after an operation, the recompute is its author's (sec
        // 30.3 S.b): the open transaction's, else whoever acts now.
        t.session = _c.sessionOf(open ? open->Author.get() : ActorScope::current().get());
        // The record, as JSON in the script column: the duration, and per
        // object its id, the seconds it took, and its error text if any;
        // then its touched state before ("b" the bits, "p" the touched
        // properties) and after ("a", "q"), after left out when clean
        // (sec 27.58). The environment is not repeated: the row's session
        // names it.
        auto secs = [](double v) {
            char buf[32];
            snprintf(buf, sizeof(buf), "%.4g", v);
            return std::string(buf);
        };
        auto quoted = [](std::string& j, const std::string& text) {
            j += '"';
            for (char c : text) {
                if (c == '"' || c == '\\')
                    j += '\\';
                else if (c == '\n') {
                    j += "\\n";
                    continue;
                }
                j += c;
            }
            j += '"';
        };
        auto names = [&](std::string& j, const char* key, const std::vector<std::string>& props) {
            if (props.empty())
                return;
            j += ",\"";
            j += key;
            j += "\":[";
            for (size_t i = 0; i < props.size(); ++i) {
                if (i)
                    j += ',';
                quoted(j, props[i]);
            }
            j += ']';
        };
        std::string j = "{\"seconds\":" + secs(seconds) + ",\"objects\":[";
        bool first = true;
        for (auto& o : objects) {
            j += first ? "{" : ",{";
            first = false;
            j += "\"id\":" + std::to_string(o.id);
            if (o.done)
                j += ",\"s\":" + secs(o.seconds);
            if (o.error) {
                j += ",\"error\":";
                quoted(j, o.message);
            }
            if (o.before >= 0) {
                j += ",\"b\":" + std::to_string(o.before);
                names(j, "p", o.beforeProps);
            }
            if (o.after || !o.afterProps.empty()) {
                j += ",\"a\":" + std::to_string(o.after);
                names(j, "q", o.afterProps);
            }
            j += '}';
        }
        j += "]}";
        t.script = j;
        auto write = [t](TransactionLog& log) mutable {
            log.number(t);
            log.remember(t, nullptr);
            log.post([&log, t]() mutable {
                std::vector<LogOp> none;
                log._c._store->append(t, none);
            });
        };
        if (open)
            open->AfterLogRow.emplace_back(std::move(write));
        else
            write(*this);
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction log: " << e.what());
    }
    catch (std::exception& e) {
        FC_ERR("transaction log: " << e.what());
    }
}

int64_t TransactionLog::onSave(const std::string& path, const Captures& entries,
                               const Blobs& blobs, int schema, const char* cause)
{
    return snapshot("save", path, entries, blobs, schema, cause);
}

bool TransactionLogCore::readRevert(int64_t seq, TransactionLog::Revert& out)
{
    flush();
    bool found = false;
    for (const auto& t : _store->transactions(seq, 1))
        found = t.seq == seq;
    if (!found)
        return false;
    out.ops = _store->ops(seq);
    for (const auto& o : out.ops) {
        if (o.vbefore.empty() || out.values.count(o.vbefore))
            continue;
        LogEntity e;
        if (!_store->getEntity(o.vbefore, e))
            continue;
        for (const auto& r : e.refs) {
            if (r.role == "blob")
                restoreBlob(r.target, r.name);
        }
        CapturedValue v;
        if (readValue(o.vbefore, v))
            out.values.emplace(o.vbefore, std::move(v));
    }
    return true;
}

void TransactionLogCore::noteExtension(const std::string& hash, const std::string& ext)
{
    if (!ext.empty())
        _extensions[hash] = ext;
}

bool TransactionLogCore::restoreBlob(const std::string& hash, const std::string& ext, int depth)
{
    if (depth > 1024)
        return false;
    // What names it names a file, whatever the entity was first stored as: a
    // shape's file may have the bytes of an attachment the log had before
    // (register 1280)
    LogEntity e;
    if (!_store->getEntity(hash, e))
        return false;
    auto& manager = _history.blobs();
    FileBlobHandle blob = manager.find(hash);
    if (!blob) {
        std::string bytes;
        if (!readBytes(hash, bytes)) {
            FC_ERR("transaction log: blob " << hash << " cannot be read back");
            return false;
        }
        std::string extension = e.enc == "file" ? e.data : ext;
        if (extension.empty()) {
            if (auto it = _extensions.find(hash); it != _extensions.end())
                extension = it->second;
        }
        blob = manager.adoptBytes(bytes, extension.empty() ? nullptr : extension.c_str());
        if (!blob || blob->hash() != hash) {
            FC_ERR("transaction log: blob " << hash << " read back as "
                   << (blob ? blob->hash() : std::string("nothing")));
            return false;
        }
    }
    // Held as a file again: current once more, the newest of its chain. Held
    // where the store keeps the bytes as something else too, or nothing would
    // hold it when the property comes to ask.
    putBlob(blob);
    _blobs.emplace(hash, blob);
    for (const auto& r : e.refs) {
        if (r.role == "blob")
            restoreBlob(r.target, r.name, depth + 1);
    }
    return true;
}

int64_t TransactionLog::onSnapshot(const Captures& entries, const Blobs& blobs, int schema,
                                   const char* kind, const char* cause)
{
    return snapshot(kind, _doc.FileName.getValue(), entries, blobs, schema, cause);
}

void TransactionLog::attributeValues(const std::string& xml, const std::string& attribute,
                                     std::unordered_set<std::string>& out, size_t from, size_t to)
{
    for (size_t at = xml.find(attribute, from); at != std::string::npos && at < to;
         at = xml.find(attribute, at + 1)) {
        const size_t start = at + attribute.size();
        const size_t end = xml.find('"', start);
        if (end == std::string::npos)
            break;
        out.insert(xml.substr(start, end - start));
    }
}

TransactionLog::Blobs TransactionLog::versionBlobs(const Entries& entries, const Blobs& blobs)
{
    auto hashesIn = [](const std::string& xml, size_t from, size_t to,
                       std::unordered_set<std::string>& out) {
        attributeValues(xml, "hash=\"", out, from, to);
        attributeValues(xml, "db=\"", out, from, to);
    };
    std::unordered_set<std::string> history, model;
    for (const auto& e : entries) {
        const std::string& xml = e.second;
        size_t from = std::string::npos, to = std::string::npos;
        if (e.first == "Document.xml") {
            const size_t prop = xml.find("<Property name=\"History\"");
            if (prop != std::string::npos) {
                from = xml.find("<History", prop);
                const size_t close = xml.find("</Property>", prop);
                to = close;
                if (from == std::string::npos || from > close)
                    from = to = std::string::npos;
            }
        }
        if (from == std::string::npos) {
            hashesIn(xml, 0, xml.size(), model);
            continue;
        }
        hashesIn(xml, from, to, history);
        hashesIn(xml, 0, from, model);
        hashesIn(xml, to, xml.size(), model);
    }
    Blobs out;
    for (const auto& b : blobs) {
        if (b.second && history.count(b.second->hash()) && !model.count(b.second->hash()))
            continue;
        out.push_back(b);
    }
    return out;
}

int64_t TransactionLog::onRestore(const std::string& path, const Entries& entries,
                                  const Blobs& blobs, int schema)
{
    if (!_adopted && (_c._nextSeq != 0 || _c._nextVersion != 0)) {
        // A store with history at restore is either an adopted embedded
        // copy, whose version the file now becomes, or a mistake.
        FC_WARN("transaction log of " << _doc.getName() << " is not empty at restore");
        return 0;
    }
    const bool adopted = _adopted;
    _adopted = false;
    // Read, not saved: no marks say which strings it uses (sec 27.50 item 4).
    _versionStrings.clear();
    _haveVersionStrings = false;
    // As read, the entries are bytes: no parts to hold, the file itself.
    Captures captures;
    for (const auto& e : entries)
        captures.emplace_back(e.first, Base::EntryCapture(e.second));
    // What took it (655, 660): a file that carried its history is the
    // version its save became, taken again here from the file -- the
    // user's save, as every save of a document is asked for. A file with
    // none is first seen here: a version the open took on its own.
    return snapshot("restore", path, captures, blobs, schema, adopted ? "user" : "open");
}

int64_t TransactionLog::snapshot(const char* kind, const std::string& path,
                                 const Captures& entries, const Blobs& blobs, int schema,
                                 const char* cause)
{
    if (entries.empty() || entries.front().first != "Document.xml") {
        FC_ERR("transaction log: a snapshot needs Document.xml first");
        return 0;
    }
    // A version writes the shapes' blobs, after which a fresh copy names
    // its blob where a kept one carries the exported bytes: the next edit
    // of each property copies again (sec 25.4).
    TransactionCopyCache::dropOwner(this);
    try {
        // Whatever the sink did not claim is stored by this snapshot as a
        // part, and held from here on; a snapshot taken without a sink
        // (restore) resolves what is pending itself.
        if (_sink) {
            _recorded.insert(_misses.begin(), _misses.end());
            _misses.clear();
            _sink.reset();
        }
        else {
            resolvePending();
        }

        // Numbered here, written by the worker after everything queued
        // before it -- the resolves above included, so the version's ops
        // are complete when it lands.
        LogVersion v;
        v.num = ++_c._nextVersion;
        v.uuid = Base::Uuid::createUuid();
        v.seq = _head;
        v.branch = _branch;
        v.env = _c._environment;
        v.schema = schema;
        v.created = now();
        // What took it (342, 655): LogVersion::cause
        v.cause = cause ? cause : "";

        LogTransaction t;
        number(t);
        t.kind = kind;
        t.name = kind;
        t.time = v.created;

        // The file's strings go first, and the ids this version uses with it
        // (sec 27.50 items 2, 4).
        _c.syncStrings(true);
        const bool marked = _haveVersionStrings;
        std::vector<std::pair<long, long>> strings =
            marked ? TransactionLogCore::idRanges(_versionStrings) : _c.allStrings();
        _versionStrings.clear();
        _haveVersionStrings = false;
        remember(t, nullptr);
        _c.postVersion(v, t, entries, blobs, schema, path, std::move(strings), marked);
        return v.num;
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction log: " << e.what());
    }
    catch (std::exception& e) {
        FC_ERR("transaction log: " << e.what());
    }
    return 0;
}

void TransactionLogCore::holdVersion(int64_t num, bool hold)
{
    std::lock_guard<std::mutex> lock(_leaseMutex);
    if (hold) {
        _leases.insert(num);
    }
    else if (auto it = _leases.find(num); it != _leases.end()) {
        _leases.erase(it);
    }
}

void TransactionLogCore::evictVersions(long keep)
{
    // Sec 16.3: unnamed versions over the limit go, oldest first; named
    // ones never, and never the newest, which is what the cadence and a
    // cold undo anchor on. Worker thread, after an addVersion; the limit
    // was read on the main thread when the job was posted.
    if (keep <= 0)
        return;
    auto versions = _store->versions();
    // The newest of each branch stays whatever the limit (sec 26): what a
    // switch to it checks out, so a switch never replays more than the
    // branch's own tail. On a log that never branched, the newest.
    std::map<int64_t, int64_t> newest;
    for (const auto& v : versions)
        newest[v.branch] = v.num;
    std::set<int64_t> kept;
    for (const auto& kv : newest)
        kept.insert(kv.second);
    // Copies are counted apart (register 1300): of the document's own and of
    // them, whether one of the newest above is among the `keep`
    bool newestOwn = false, newestCopy = false;
    for (const auto& v : versions) {
        if (kept.count(v.num))
            (v.ofCopy() ? newestCopy : newestOwn) = true;
    }
    // And one another process reads (docs/WorkerProcess.md sec 3)
    {
        std::lock_guard<std::mutex> lock(_leaseMutex);
        kept.insert(_leases.begin(), _leases.end());
    }
    // An unnamed version with a comment stays, as a named one does (344);
    // an older build, knowing no comments, evicts it as any unnamed one
    std::vector<int64_t> own, copies;
    for (const auto& v : versions) {
        if (v.kind == "unnamed" && v.comment.empty() && !kept.count(v.num))
            (v.ofCopy() ? copies : own).push_back(v.num);
    }
    // What is left is the older unnamed ones; keep the last (keep - 1) of
    // them so that, with the newest, `keep` unnamed versions remain -- the
    // last `keep` where the newest is one of the other sort.
    auto overLimit = [keep](std::vector<int64_t>& nums, bool withNewest) {
        const size_t count = nums.size() + (withNewest ? 1 : 0);
        nums.resize(count > static_cast<size_t>(keep) ? count - static_cast<size_t>(keep) : 0);
    };
    overLimit(own, newestOwn);
    overLimit(copies, newestCopy);
    std::vector<int64_t> unnamed;
    std::merge(own.begin(), own.end(), copies.begin(), copies.end(), std::back_inserter(unnamed));
    if (unnamed.empty())
        return;
    FC_LOG("transaction log: evict versions " << unnamed.front() << ".." << unnamed.back());
    // Gone at once, none of them listed or got again; what only they held
    // is collected later: behind a save's own version (collectAtOnce()), or
    // for several of them together (post())
    _store->dropVersions(unnamed);
    _uncollected += static_cast<long>(unnamed.size());
}

void TransactionLogCore::evictCache(uint64_t bytes, uint64_t values)
{
    if (!_store)
        return;
    const auto r = _store->evictTier("cache", bytes, values);
    if (!r.evicted)
        return;
    FC_LOG("transaction log: cache tier " << r.values << " values, " << r.bytes
           << " bytes; " << r.evicted << " evicted, " << r.left << " bytes left");
    releaseBlobs();
}

namespace {

#ifdef FC_HAVE_ZSTD
/// The window has to cover the whole base for a match anywhere in it to
/// be found (zstd's --patch-from sets it the same way).
int windowLogFor(size_t baseSize)
{
    const ZSTD_bounds bounds = ZSTD_cParam_getBounds(ZSTD_c_windowLog);
    int log = bounds.lowerBound;
    while ((size_t(1) << log) < baseSize && log < bounds.upperBound)
        ++log;
    return log;
}
#endif

} // namespace

bool TransactionLog::deltaEncode(const std::string& bytes, const std::string& base,
                                 std::string& patch)
{
#ifdef FC_HAVE_ZSTD
    std::unique_ptr<ZSTD_CCtx, size_t (*)(ZSTD_CCtx*)> cctx(ZSTD_createCCtx(), ZSTD_freeCCtx);
    if (!cctx)
        return false;
    ZSTD_CCtx_setParameter(cctx.get(), ZSTD_c_compressionLevel, 3);
    ZSTD_CCtx_setParameter(cctx.get(), ZSTD_c_windowLog, windowLogFor(base.size() + bytes.size()));
    ZSTD_CCtx_setParameter(cctx.get(), ZSTD_c_enableLongDistanceMatching, 1);
    if (ZSTD_isError(ZSTD_CCtx_refPrefix(cctx.get(), base.data(), base.size())))
        return false;
    patch.assign(ZSTD_compressBound(bytes.size()), '\0');
    size_t n = ZSTD_compress2(cctx.get(), patch.data(), patch.size(), bytes.data(), bytes.size());
    if (ZSTD_isError(n))
        return false;
    patch.resize(n);
    return true;
#else
    (void)bytes; (void)base; (void)patch;
    return false;
#endif
}

bool TransactionLog::deltaDecode(const std::string& patch, const std::string& base,
                                 size_t size, std::string& bytes)
{
#ifdef FC_HAVE_ZSTD
    return unpackZstd(patch, size, bytes, &base);
#else
    (void)patch; (void)base; (void)size; (void)bytes;
    return false;
#endif
}

std::string TransactionLogCore::putValue(const CapturedValue& value, const std::string& tier)
{
    LogEntity e;
    e.kind = "prop";
    e.tier = tier;
    // Attachments first, each its own entity: a fragment that changes while
    // its geometry does not (a move at schema 5) shares the geometry.
    for (auto& a : value.attachments) {
        LogEntity ae;
        ae.kind = "attach";
        ae.tier = tier;
        ae.hash = hashBytes(a.bytes);
        e.refs.push_back(LogRef {ae.hash, "attach", a.name});
        if (_store->hasEntity(ae.hash))
            continue;
        compressInto(ae, a.bytes);
        _store->putEntity(ae);
    }
    // As the document says its links, whatever copy of it is being written
    const std::string said = linksOfCopy(value.fragment);
    std::string keyed = said;
    for (auto& r : e.refs) {
        keyed += '\0';
        keyed += r.name;
        keyed += '\0';
        keyed += r.target;
    }
    e.hash = hashBytes(keyed);
    // The blobs the fragment names (decision 6b) are edges, not part of
    // the identity: the fragment already spells their hashes (sec 23.16).
    std::vector<LogRef> blobRefs;
    for (const auto& blob : value.blobs) {
        if (!blob)
            continue;
        // The edge carries the extension: once the blob is kept as a delta
        // its row no longer does, and a cold undo re-adopts it (sec 24.3).
        blobRefs.push_back(LogRef {putBlob(blob), "blob", blob->extension()});
        putSources(blob);
    }
    // Its links as the store says them (register 1069 step two)
    const std::string fragment = linksForStore(said);
    e.hash = hashNotTaken(e.hash, fragment, keyed);
    if (_store->hasEntity(e.hash)) {
        // Stored before, possibly as a part that named the files without
        // an edge to them.
        for (const auto& r : blobRefs)
            _store->addRef(e.hash, r);
        return e.hash;
    }
    e.refs.insert(e.refs.end(), blobRefs.begin(), blobRefs.end());
    // (putBytes() says why)
    compressInto(e, xmlWithoutFolders(fragment, true));
    noteFullLink(e.hash, fragment);
    _store->putEntity(e);
    if (tier == "cache") {
        // An eighth of a budget put since it was last looked at has it
        // looked at again (sec 37.13).
        _cacheWrittenBytes += e.data.size();
        for (const auto& a : value.attachments)
            _cacheWrittenBytes += a.bytes.size();
        for (const auto& blob : value.blobs) {
            if (blob)
                _cacheWrittenBytes += blob->size();
        }
        ++_cacheWrittenValues;
        const uint64_t bytes = _cacheBytes, values = _cacheValues;
        if ((bytes && _cacheWrittenBytes >= bytes / 8)
            || (values && _cacheWrittenValues >= values / 8)) {
            _cacheWrittenBytes = _cacheWrittenValues = 0;
            _cacheDue = true;
        }
    }
    // The string ids it uses (sec 27.50 item 4), dropped with it.
    _store->addStringRefs(e.hash, idRanges(value.stringIds));
    return e.hash;
}

std::string TransactionLogCore::putBlob(const FileBlobHandle& blob)
{
    const std::string& hash = blob->hash();
    if (_readsOther) {
        // Another process's store says what the blob is, and is not
        // written: the blob is only held here, for what reads it
        _blobs[hash] = blob;
        return hash;
    }
    // The row below names the blob, so its bytes go to the disk first
    // (docs/FileBlobsManager.md sec 15.8). A commit made its blobs durable
    // in one go already; this catches whatever path did not.
    _history.blobs().makeDurable({blob});
    LogEntity e;
    if (!_store->getEntity(hash, e)) {
        e = LogEntity();
        e.hash = hash;
        e.kind = "blob";
        e.enc = "file";
        e.tier = "durable";
        e.size = blob->size();
        e.data = blob->extension();
        _store->putEntity(e);
    }
    else if (e.kind != "blob" && e.kind != "attach") {
        // A value, or an entry of a version, that reads as the file does: it
        // stays what it is, which its readers go by, and is where the file is
        // read back from. Not to go with the cache, though.
        if (e.tier != "durable")
            _store->retypeEntity(hash, e.kind, "durable");
        if (e.enc != "file")
            return hash;
    }
    else {
        // The bytes of an attachment stored before (register 1280): a file
        // from now on, held and kept as any. The values it is attached to
        // name it by its hash, and read it as before.
        if (e.kind != "blob" || e.tier != "durable")
            _store->retypeEntity(hash, "blob", "durable");
        // Or superseded once and current again (a shape changed and changed
        // back): the newest is full (23.2), and here is its file.
        if (e.enc != "file")
            _store->reencodeEntity(hash, "file", "", blob->extension());
    }
    _blobs[hash] = blob;
    return hash;
}

void TransactionLogCore::putSources(const FileBlobHandle& blob, int depth)
{
    if (!blob || depth > 1024 || !_sourced.insert(blob->hash()).second)
        return;
    for (const auto& hash : blob->sources()) {
        std::string ext;
        if (auto source = _history.blobs().find(hash)) {
            putBlob(source);
            putSources(source, depth + 1);
            ext = source->extension();
        }
        else if (!_store->hasEntity(hash)) {
            FC_WARN("transaction log: blob " << blob->hash() << " reads " << hash
                    << ", which is in no store");
            continue;
        }
        _store->addRef(blob->hash(), LogRef {hash, "blob", ext});
    }
}

void TransactionLogCore::releaseBlobs()
{
    if (_blobs.empty())
        return;
    const auto files = _store->entitiesStoredAs("file");
    const std::unordered_set<std::string> kept(files.begin(), files.end());
    for (auto it = _blobs.begin(); it != _blobs.end();) {
        if (kept.count(it->first))
            ++it;
        else
            it = _blobs.erase(it);
    }
}

void TransactionLog::restoreBlobsOf(const std::string& hash)
{
    flush();
    LogEntity e;
    if (!_c._store->getEntity(hash, e))
        return;
    for (const auto& r : e.refs) {
        if (r.role != "blob")
            continue;
        // Held from here, live or not. A file that is live is live by
        // whoever holds it, and nothing says that holder outlasts the
        // restore this is for: the tip's snapshot had just made the file a
        // patch of its successor, its last holder let go between this and
        // the property asking, and the property waited for a file nobody
        // was going to bring (docs/TransactionLogJournal.md sec 31.6).
        if (FileBlobHandle live = _c.liveBlob(r.target))
            _c.putBlob(live);
        else
            _c.restoreBlob(r.target, r.name);
    }
}

FileBlobHandle TransactionLogCore::liveBlob(const std::string& hash) const
{
    return _history.blobs().find(hash);
}

void TransactionLogCore::checkFilesOf(int64_t num, const std::string& what)
{
    if (!_history.blobs().inPlaceCount())
        return;
    flush();
    std::set<std::string> seen;
    std::vector<std::string> todo;
    for (const auto& e : _store->manifest(num))
        todo.push_back(e.hash);
    std::string text;
    int count = 0;
    while (!todo.empty()) {
        const std::string hash = std::move(todo.back());
        todo.pop_back();
        LogEntity e;
        if (hash.empty() || !seen.insert(hash).second || !_store->getEntity(hash, e))
            continue;
        if (e.enc == "delta")
            todo.push_back(e.base);
        for (const auto& r : e.refs)
            todo.push_back(r.target);
        if (e.enc != "file")
            continue;
        const auto it = _blobs.find(hash);
        const FileBlobHandle blob = it != _blobs.end() ? it->second : liveBlob(hash);
        const bool refused = blob && blob->isRefused();
        if (!blob || (!refused && blob->holds()))
            continue;
        if (++count == 1)
            text = refused ? FileBlobManager::refusedText(*blob)
                           : FileBlobManager::changedText(*blob, true);
    }
    if (!count)
        return;
    // The present value may be read from it too
    _history.blobs().changedOutside();
    if (count > 1)
        text += " (and " + std::to_string(count - 1) + " more)";
    THROWM(Base::RuntimeError, what + ": " + text);
}

FileBlobHandle TransactionLogCore::heldBlob(const std::string& hash)
{
    flush();
    auto it = _blobs.find(hash);
    return it != _blobs.end() ? it->second : FileBlobHandle();
}

size_t TransactionLogCore::heldBlobCount()
{
    flush();
    return _blobs.size();
}

std::string TransactionLogCore::putBytes(const std::string& bytes, const std::string& kind,
                                     const std::string& tier)
{
    LogEntity e;
    e.kind = kind;
    e.tier = tier;
    const bool text = kind == "prop" || kind == "xml";
    // As the document says its links, whatever copy of it is being written
    const std::string said = text ? linksOfCopy(bytes) : bytes;
    e.hash = hashBytes(said);
    // Its links as the store says them (register 1069 step two)
    const std::string given = text ? linksForStore(said) : said;
    if (text)
        e.hash = hashNotTaken(e.hash, given, said);
    if (_store->hasEntity(e.hash))
        return e.hash;
    // Under the hash of what was given, which is what a file on disk, a row
    // and another copy of the document know it by, and without the folder a
    // file saved before names (register 987): opened, its text comes here as
    // it is, whenever cleanOldValues() was done
    compressInto(e, xmlWithoutFolders(given, true));
    noteFullLink(e.hash, given);
    _store->putEntity(e);
    return e.hash;
}

std::string TransactionLog::Composite::encode() const
{
    // One line per item: the skeleton first, then `c <container>` where
    // the container changes and `p <offset> <hash> <name>` per part.
    std::string out = "skeleton " + skeleton + '\n';
    std::string container;
    for (const auto& p : parts) {
        if (p.container != container) {
            container = p.container;
            out += "c " + container + '\n';
        }
        out += "p " + std::to_string(p.offset) + ' ' + p.hash + ' ' + p.name + '\n';
    }
    return out;
}

bool TransactionLog::Composite::decode(const std::string& data)
{
    parts.clear();
    skeleton.clear();
    std::string container;
    size_t pos = 0;
    while (pos < data.size()) {
        size_t end = data.find('\n', pos);
        if (end == std::string::npos)
            end = data.size();
        const std::string line = data.substr(pos, end - pos);
        pos = end + 1;
        if (line.compare(0, 9, "skeleton ") == 0) {
            skeleton = line.substr(9);
        }
        else if (line.compare(0, 2, "c ") == 0) {
            container = line.substr(2);
        }
        else if (line.compare(0, 2, "p ") == 0) {
            size_t a = line.find(' ', 2);
            size_t b = a == std::string::npos ? a : line.find(' ', a + 1);
            if (b == std::string::npos)
                return false;
            CompositePart p;
            p.offset = std::stoull(line.substr(2, a - 2));
            p.hash = line.substr(a + 1, b - a - 1);
            p.name = line.substr(b + 1);
            p.container = container;
            parts.push_back(std::move(p));
        }
        else if (!line.empty()) {
            return false;
        }
    }
    return !skeleton.empty();
}

std::string TransactionLogCore::putComposite(const std::string& entry,
                                         const Base::EntryCapture& capture,
                                         const std::string& previous, std::string& full,
                                         const TransactionLog::Captures* files)
{
    using Segment = Base::EntryCapture::Segment;
    const auto& segs = capture.segments;
    bool plain = true;
    for (const auto& s : segs) {
        if (s.kind != Segment::Text) {
            plain = false;
            break;
        }
    }
    if (plain) {
        // As read, or written by a container that made no parts: the
        // bytes are the entity, an `xml` like any other.
        full = putBytes(capture.bytes(), "xml", "durable");
        return full;
    }

    // Each part to its hash: what the worker holds for a claimed one,
    // stored from the bytes otherwise. A verified part carries its bytes
    // although claimed; a mismatch is the defect of 23.6, reported by
    // name, and the bytes win so the version is right.
    std::vector<std::string> hashes(segs.size());
    std::vector<bool> keep(segs.size(), true);
    bool allBytes = true;
    std::string container;
    for (size_t i = 0; i < segs.size(); ++i) {
        const Segment& s = segs[i];
        if (s.kind == Segment::Count) {
            container = s.name;
            continue;
        }
        if (s.kind != Segment::Part)
            continue;
        std::string hash;
        if (s.claimed) {
            auto it = _hashById.find(s.key);
            if (it == _hashById.end())
                THROWM(Base::RuntimeError, "transaction log: " + entry + ": " + container + "."
                                           + s.name + " claimed but not held");
            hash = it->second;
            if (!s.text.empty()) {
                const std::string fresh = hashBytes(s.text);
                if (fresh != hash) {
                    FC_ERR("transaction log: " << entry << ": " << container << "." << s.name
                           << " changed without aboutToSetValue (held " << hash << ", is "
                           << fresh << ")");
                    hash = putBytes(s.text, "prop", "durable");
                    _hashById[s.key] = hash;
                }
            }
            else {
                allBytes = false;
            }
        }
        else {
            // Held from here on, and claimed by the next snapshot, whose
            // save of it is then skipped: a file the part names -- a list's
            // `Fillet.Edges.bin`, which the save wrote as an entry of its
            // own -- goes with it as its attachment, as a commit's capture
            // has it, or a version after this one names a file it lacks
            CapturedValue value;
            if (files) {
                static const std::string open = "file=\"";
                for (size_t at = s.text.find(open); at != std::string::npos;
                     at = s.text.find(open, at + open.size())) {
                    const size_t from = at + open.size();
                    const size_t to = s.text.find('"', from);
                    if (to == std::string::npos || to == from)
                        break;
                    const std::string name = s.text.substr(from, to - from);
                    for (const auto& f : *files) {
                        if (f.first == name && f.second.keepFrom <= 0) {
                            value.attachments.push_back({name, f.second.bytes()});
                            break;
                        }
                    }
                }
            }
            if (value.attachments.empty()) {
                hash = putBytes(s.text, "prop", "durable");
            }
            else {
                value.fragment = s.text;
                value.ok = true;
                hash = putValue(value, "durable");
            }
            _hashById[s.key] = hash;
        }
        hashes[i] = hash;
        // Equal to the shared default the file carries: left out, as the
        // save would have left it out (23.3).
        if (!s.elide.empty() && s.elide == hash)
            keep[i] = false;
    }

    // The counts: each Count's base plus the parts kept after it.
    std::vector<size_t> counts(segs.size(), 0);
    size_t current = segs.size();
    for (size_t i = 0; i < segs.size(); ++i) {
        if (segs[i].kind == Segment::Count)
            current = i;
        else if (segs[i].kind == Segment::Part && keep[i] && current < segs.size())
            ++counts[current];
    }

    // The skeleton, the composite, and the entry's bytes when they are
    // all here (record mode: what a file on disk is matched by, sec 11).
    TransactionLog::Composite c;
    std::string skeleton;
    std::string composed;
    container.clear();
    for (size_t i = 0; i < segs.size(); ++i) {
        const Segment& s = segs[i];
        switch (s.kind) {
        case Segment::Text:
            skeleton += s.text;
            if (allBytes)
                composed += s.text;
            break;
        case Segment::Count: {
            container = s.name;
            const std::string n = std::to_string(
                std::stoull(s.text.empty() ? "0" : s.text) + counts[i]);
            skeleton += n;
            if (allBytes)
                composed += n;
            break;
        }
        case Segment::Part:
            if (!keep[i])
                break;
            skeleton += s.open;
            TransactionLog::CompositePart p;
            p.offset = skeleton.size();
            p.hash = hashes[i];
            p.container = container;
            p.name = s.name;
            c.parts.push_back(std::move(p));
            skeleton += s.close;
            if (allBytes) {
                composed += s.open;
                composed += s.text;
                composed += s.close;
            }
            break;
        }
    }
    c.skeleton = putBytes(skeleton, "skeleton", "durable");

    LogEntity ce;
    ce.kind = "composite";
    ce.tier = "durable";
    const std::string data = c.encode();
    ce.hash = hashBytes(data);
    if (!_store->hasEntity(ce.hash)) {
        // No edge per value: the composite's data lists them, and the
        // collector reads it (sec 27.53).
        ce.refs.push_back(LogRef {c.skeleton, "skeleton", ""});
        compressInto(ce, data);
        _store->putEntity(ce);
    }
    full = allBytes ? hashBytes(composed) : ce.hash;

    // Supersession (23.2) below the entry: the previous composite's
    // skeleton by this one's, its parts by the parts of the same
    // container and property. The op path has already done this for
    // every value it recorded; what is left is the rest.
    if (!previous.empty() && previous != ce.hash) {
        LogEntity pe;
        std::string pdata;
        TransactionLog::Composite pc;
        if (_store->getEntity(previous, pe) && pe.kind == "composite"
                && readBytes(previous, pdata) && pc.decode(pdata)) {
            if (pc.skeleton != c.skeleton)
                supersede(pc.skeleton, c.skeleton);
            std::map<std::pair<std::string, std::string>, std::string> byName;
            for (const auto& p : c.parts)
                byName[{p.container, p.name}] = p.hash;
            for (const auto& p : pc.parts) {
                auto it = byName.find({p.container, p.name});
                if (it != byName.end() && it->second != p.hash)
                    supersede(p.hash, it->second);
            }
        }
    }
    return ce.hash;
}

bool TransactionLogCore::composeEntry(const std::string& data, std::string& out)
{
    TransactionLog::Composite c;
    if (!c.decode(data))
        return false;
    std::string skeleton;
    if (!readBytes(c.skeleton, skeleton))
        return false;
    out.clear();
    size_t pos = 0;
    std::string part;
    for (const auto& p : c.parts) {
        if (p.offset < pos || p.offset > skeleton.size())
            return false;
        out.append(skeleton, pos, p.offset - pos);
        pos = p.offset;
        if (!readBytes(p.hash, part))
            return false;
        out += part;
    }
    out.append(skeleton, pos, std::string::npos);
    return true;
}

int TransactionLogCore::chainBelow(const std::string& hash, int depth)
{
    if (depth > 64)
        return depth;
    int longest = 0;
    for (const auto& below : _store->basedOn(hash))
        longest = std::max(longest, 1 + chainBelow(below, depth + 1));
    return longest;
}

void TransactionLogCore::supersede(const std::string& older, const std::string& newer)
{
    const long hops = _deltaHops;
    const long ratio = _deltaRatio;
    if (hops <= 0 || older.empty() || newer.empty() || older == newer)
        return;
    LogEntity old;
    if (!_store->getEntity(older, old))
        return;
    if (old.kind == "prop") {
        // A value's files are superseded with it (23.16): its attachments
        // by name, the blob it names when each names one. A shape's
        // fragment is a line; its geometry is what the pair is for.
        LogEntity cur;
        if (_store->getEntity(newer, cur) && cur.kind == "prop") {
            std::map<std::string, std::string> attach;
            std::vector<std::string> oldBlobs, newBlobs;
            for (const auto& r : cur.refs) {
                if (r.role == "attach")
                    attach[r.name] = r.target;
                else if (r.role == "blob")
                    newBlobs.push_back(r.target);
            }
            for (const auto& r : old.refs) {
                if (r.role == "attach") {
                    auto it = attach.find(r.name);
                    if (it != attach.end())
                        supersede(r.target, it->second);
                }
                else if (r.role == "blob") {
                    oldBlobs.push_back(r.target);
                }
            }
            if (oldBlobs.size() == 1 && newBlobs.size() == 1)
                supersede(oldBlobs.front(), newBlobs.front());
        }
    }
    // A named version's entities stay full (sec 23.2, 37.4 P7).
    if (old.enc == "delta" || old.size <= 128 || anchored(older))
        return;
    if (old.kind != "prop" && old.kind != "xml" && old.kind != "skeleton"
            && old.kind != "composite" && old.kind != "manifest" && old.kind != "attach"
            && old.kind != "blob")
        return;
    // The newer one must not decode through the older, or the chain is a
    // loop; and the chain already hanging off the older one, plus this
    // hop, must fit the bound.
    LogEntity walk;
    for (std::string h = newer; !h.empty();) {
        if (h == older || !_store->getEntity(h, walk))
            return;
        h = walk.enc == "delta" ? walk.base : std::string();
    }
    if (chainBelow(older) + 1 > hops)
        return;
    std::string oldBytes, newBytes, patch;
    if (!readBytes(older, oldBytes) || !readBytes(newer, newBytes))
        return;
    if (!TransactionLog::deltaEncode(oldBytes, newBytes, patch))
        return;
    // Against what it costs full in the log: its compressed size. A file
    // (23.16) is not compressed where it lies, so that is measured here.
    size_t full = old.data.size();
    if (old.enc == "file") {
        LogEntity compressed;
        compressInto(compressed, oldBytes);
        full = compressed.data.size();
    }
    if (patch.size() * 100 > full * static_cast<size_t>(ratio))
        return;
    _store->reencodeEntity(older, "delta", newer, patch);
    // The patch is the content now; the file can go, unless something
    // else holds it (the live property, an undo copy).
    if (old.enc == "file")
        _blobs.erase(older);
}

void TransactionLogCore::anchorClosure(const std::string& hash, const std::string& ext,
                                       std::vector<std::pair<std::string, std::string>>& out,
                                       std::unordered_set<std::string>& seen, int depth)
{
    // `seen` is the caller's walk, not _anchors: a hash anchored by another
    // version is walked again, as it may predate anchoring, a delta still.
    if (hash.empty() || depth > 1024 || !seen.insert(hash).second)
        return;
    LogEntity e;
    if (!_store->getEntity(hash, e))
        return;
    _anchors.insert(hash);
    out.emplace_back(hash, e.enc == "file" ? e.data : ext);
    if (e.kind == "composite") {
        std::string data;
        TransactionLog::Composite c;
        if (readBytes(hash, data) && c.decode(data)) {
            anchorClosure(c.skeleton, std::string(), out, seen, depth + 1);
            for (const auto& p : c.parts)
                anchorClosure(p.hash, std::string(), out, seen, depth + 1);
        }
    }
    for (const auto& r : e.refs) {
        if (r.role == "attach" || r.role == "skeleton")
            anchorClosure(r.target, std::string(), out, seen, depth + 1);
        else if (r.role == "blob")
            anchorClosure(r.target, r.name, out, seen, depth + 1);
    }
}

bool TransactionLogCore::anchored(const std::string& hash)
{
    if (!_anchorsLoaded) {
        // Every named version the store holds, once a store: a version
        // named before anchoring existed is kept from supersede() too,
        // though its older entities may stay deltas.
        _anchorsLoaded = true;
        for (const auto& v : _store->versions()) {
            if (v.kind != "named")
                continue;
            std::vector<std::pair<std::string, std::string>> reached;
            std::unordered_set<std::string> seen;
            anchorClosure(v.manifest, std::string(), reached, seen);
            for (const auto& e : _store->manifest(v.num))
                anchorClosure(e.hash, Base::FileInfo(e.entry).extension(), reached, seen);
        }
    }
    return _anchors.count(hash) > 0;
}

void TransactionLogCore::anchorVersion(int64_t num)
{
    LogVersion v;
    if (!_store->getVersion(num, v) || v.kind != "named")
        return;
    anchored(std::string());   // the set made before this adds to it
    std::vector<std::pair<std::string, std::string>> reached;
    std::unordered_set<std::string> seen;
    anchorClosure(v.manifest, std::string(), reached, seen);
    for (const auto& e : _store->manifest(num))
        anchorClosure(e.hash, Base::FileInfo(e.entry).extension(), reached, seen);
    // Any order: each is decoded through its chain as it stands, and a
    // base made full first decodes to the same bytes.
    for (const auto& r : reached) {
        LogEntity e;
        if (!_store->getEntity(r.first, e) || e.enc != "delta")
            continue;
        if (e.kind == "blob") {
            // A file of the blob store again, held (sec 23.16).
            restoreBlob(r.first, r.second);
            continue;
        }
        std::string bytes;
        if (!readBytes(r.first, bytes)) {
            FC_WARN("transaction log: " << r.first << " of version " << num
                    << " cannot be read to anchor it");
            continue;
        }
        LogEntity full;
        compressInto(full, bytes);
        _store->reencodeEntity(r.first, full.enc, std::string(), full.data);
    }
}

/// The full bytes of an entity, decoding a delta chain base first (sec
/// 23.2). `depth` guards a cycle a corrupt store could hold.
bool TransactionLogCore::readBytes(const std::string& hash, std::string& out, LogEntity* entity,
                               int depth)
{
    LogEntity e;
    if (!_store->getEntity(hash, e))
        return false;
    bool ok = false;
    if (e.enc == "raw") {
        out = std::move(e.data);
        ok = true;
    }
#ifdef FC_HAVE_ZSTD
    else if (e.enc == "zstd") {
        ok = unpackZstd(e.data, e.size, out);
    }
#endif
    else if (e.enc == "file") {
        // Sec 23.16: the document's blob store holds the bytes.
        auto it = _blobs.find(hash);
        FileBlobHandle blob =
            it != _blobs.end() ? it->second : _history.blobs().find(hash);
        ok = blob && blob->read(out);
        if (!ok && _readsOther && !_blobDir.empty()) {
            // Another process's store: where it put the blob out
            Base::ifstream in(Base::FileInfo(_blobDir + "/" + hash),
                              std::ios::in | std::ios::binary);
            if (in) {
                out.assign(std::istreambuf_iterator<char>(in), std::istreambuf_iterator<char>());
                ok = !in.bad();
            }
        }
    }
    else if (e.enc == "delta" && depth < 1024) {
        std::string base;
        ok = readBytes(e.base, base, nullptr, depth + 1)
            && TransactionLog::deltaDecode(e.data, base, e.size, out);
    }
    if (ok && entity) {
        e.data.clear();
        *entity = std::move(e);
    }
    return ok;
}

bool TransactionLogCore::readValue(const std::string& hash, CapturedValue& out)
{
    flush();
    LogEntity e;
    out = CapturedValue();
    if (!readBytes(hash, out.fragment, &e))
        return false;
    if (e.kind == "composite") {
        std::string composed;
        if (!composeEntry(out.fragment, composed))
            return false;
        out.fragment = xmlWithoutFolders(linksFromStore(composed), false,
                                         fileOfLinks(_history));
        out.ok = true;
        return true;
    }
    // As a save writes it now: one stored before is the same value
    // (register 987)
    out.fragment = xmlWithoutFolders(linksFromStore(out.fragment), false,
                                     fileOfLinks(_history));
    for (auto& r : e.refs) {
        if (r.role != "attach")
            continue;
        CapturedValue::Attachment att;
        att.name = r.name;
        if (!readBytes(r.target, att.bytes))
            return false;
        out.attachments.push_back(std::move(att));
    }
    out.ok = true;
    return true;
}

void TransactionLog::takePending(int64_t key, ValueTask& task)
{
    auto it = _pending.find(key);
    if (it == _pending.end())
        return;
    task.resolveTxn = it->second.txn;
    task.resolveIdx = it->second.idx;
    _pending.erase(it);
}

void TransactionLog::ValueTask::captureNow(const CaptureConfig& config)
{
    if (!copy)
        return;
    if (dynamic_cast<const PropertyLinkBase*>(copy.get())) {
        captured = captureValue(config, *copy);
        isCaptured = true;
    }
    else if (dynamic_cast<const PropertyPythonObject*>(copy.get())) {
        // A Python object (a Proxy) is Python's to touch, on the thread that
        // runs it: its Save pickles through the interpreter, and releasing
        // the copy drops a reference. Both happen here, never on the worker
        // (sec 24.10: a view provider's Proxy, once view changes were
        // recorded, crashed the worker).
        captured = captureValue(config, *copy);
        isCaptured = true;
        copy.reset();
    }
    else if (!copy->canSaveOffThread()) {
        // A value sharing what the main thread may still change in place --
        // an unfrozen shape (sec 27.99) -- is written now, as committed.
        // The copy stays: the worker reads only its blob handle
        // (contentBlob()), and TransactionCopyCache hands it out again.
        captured = captureValue(config, *copy);
        isCaptured = true;
    }
    else {
        // Written on the worker: what it shares with the live value is
        // held until then (sec 31.31).
        hold = copy->holdForOffThread();
    }
}

void TransactionLog::writeValues(std::vector<ValueTask>& tasks, std::vector<LogOp>& ops)
{
    try {
        writeTaskValues(tasks, ops);
    }
    catch (...) {
        // Something escaped -- a store or disk error, a blob store that
        // could not make its files durable. The job wrote some of its values
        // or none, and its keys still hold the hashes of their values before:
        // a snapshot claiming one (by key, beginSnapshot) would resolve it to
        // that older value and be written WRONG, without an error anywhere
        // (seen 2026-11-28: a version reading 7 where the document had 77).
        // So no key of this job counts as held any more, whatever it wrote:
        // each is unrecorded as a failed value is, and the next snapshot
        // stores the value itself -- slower, never wrong. The caller's job
        // ends here; the worker's loop reports the error once.
        std::lock_guard<std::mutex> lock(_unrecordedMutex);
        for (const auto& task : tasks) {
            if (!task.key)
                continue;
            _c._hashById.erase(task.key);
            _unrecorded.push_back(task.key);
        }
        throw;
    }
}

void TransactionLog::writeTaskValues(std::vector<ValueTask>& tasks, std::vector<LogOp>& ops)
{
    // Captured first, all of them: the rows written below name the blobs
    // the values hold, and a blob's bytes reach the disk before any row
    // naming it commits (docs/FileBlobsManager.md sec 15.8) -- one flush of
    // the blob store for the whole commit, not one per blob.
    {
        // A test's fault seam: the whole job thrown before it writes
        // anything, as a store or disk error does
        std::vector<int64_t> keys;
        for (const auto& task : tasks)
            keys.push_back(task.key);
        if (seamThrowJob(keys))
            THROWM(Base::RuntimeError, "transaction value job: a test's fault seam threw")
    }
    std::vector<CapturedValue> captured(tasks.size());
    std::vector<FileBlobHandle> named;
    for (std::size_t i = 0; i < tasks.size(); ++i) {
        auto& task = tasks[i];
        if (!task.copy && !task.isCaptured)
            continue;
        if (task.hashIn && !task.hashIn->empty())
            continue;   // written already, as the last commit's after value
        // A value that names its blob (decision 6b, `hash=` in the
        // fragment) is complete only while the file exists: the blob is an
        // entity of its own, held as long as the value is (sec 23.16).
        CapturedValue& cv = captured[i];
        cv = task.isCaptured ? std::move(task.captured) : captureValue(_config, *task.copy);
        if (seamFailCapture(task.key)) {
            // A test's fault seam: as captureValue() says a Save that threw
            cv = CapturedValue();
            FC_WARN("transaction value: serialise failed: a test's fault seam");
        }
        // A shape names its file without noting it (it notes in
        // beforeSave, which a capture does not run): its contentBlob().
        if (auto referrer = task.copy ? dynamic_cast<const BlobReferrerProperty*>(task.copy.get())
                                      : nullptr) {
            auto blob = referrer->contentBlob();
            if (blob && std::find(cv.blobs.begin(), cv.blobs.end(), blob) == cv.blobs.end())
                cv.blobs.push_back(blob);
        }
        if (cv.ok)
            named.insert(named.end(), cv.blobs.begin(), cv.blobs.end());
    }
    _doc.getFileBlobManager().makeDurable(named);

    for (std::size_t i = 0; i < tasks.size(); ++i) {
        auto& task = tasks[i];
        std::string hash;
        if (task.hashIn && !task.hashIn->empty())
            hash = *task.hashIn;
        else if (task.copy || task.isCaptured) {
            CapturedValue& cv = captured[i];
            if (cv.ok)
                hash = _c.putValue(cv, task.tier);
        }
        if (task.hashOut)
            *task.hashOut = hash;
        if (task.key && task.gone) {
            _c._hashById.erase(task.key);
        }
        else if (task.key && !hash.empty()) {
            _c._hashById[task.key] = hash;
        }
        else if (task.key && (task.copy || task.isCaptured)) {
            // The value never reached the log: not held by hash, and the
            // next snapshot stores it as a part (unrecorded on the main
            // thread, where _recorded lives).
            //
            // This erase -- with writeValues' own for a job that throws --
            // is what makes a snapshot's claim by key safe without waiting
            // for the queue (beginSnapshot): a claimed part carries no
            // identity of the value it means (its Segment has the key alone,
            // no hash, no sequence), and the version resolves it to whatever
            // _hashById holds for the key when it is written, after every
            // job queued before it. A key's last write in a job is its after
            // value (the op's before comes first; a later commit's before is
            // the earlier after, reused by hash). So a failed write is either
            // followed by a good one that sets the key, or leaves it erased
            // here: the claiming version then fails whole ("claimed but not
            // held") and is never written with an older value.
            _c._hashById.erase(task.key);
            std::lock_guard<std::mutex> lock(_unrecordedMutex);
            _unrecorded.push_back(task.key);
        }
        if (task.opIndex >= 0)
            ops[task.opIndex].vbefore = hash;
        if (task.afterIndex >= 0) {
            LogOp& op = ops[task.afterIndex];
            op.vafter = hash;
            // The op's before is now the older of the pair (sec 23.2); the
            // before tasks of this job come first, so it is filled.
            if (!hash.empty() && !op.vbefore.empty())
                _c.supersede(op.vbefore, hash);
        }
        if (task.resolveTxn > 0) {
            _c._store->resolveAfter(task.resolveTxn, task.resolveIdx, hash);
            // The op's before is now the older of the pair (sec 23.2).
            LogOp resolved;
            if (!hash.empty() && _c._store->getOp(task.resolveTxn, task.resolveIdx, resolved))
                _c.supersede(resolved.vbefore, hash);
        }
        // The share goes as soon as it is written, dropped on the main
        // thread.
        if (task.copy)
            _c.retire(std::move(task.copy));
    }
}

void TransactionLog::number(LogTransaction& t)
{
    // A version document's first row puts it on a branch (sec 27.5).
    if (_branch == 0)
        ensureBranch();
    t.parent = _head;
    t.branch = _branch;
    t.seq = ++_c._nextSeq;
    _head = t.seq;
    // Whoever acts now (sec 30.3 S.b), unless the row names its author: a
    // transaction's is the actor it was opened under, a record appended
    // again keeps the one it was made under.
    if (!t.session)
        t.session = _c.sessionOf(ActorScope::current().get());
    // Its place among its session's rows (sec 30.3 S.e); a record appended
    // again keeps the one it has, since it is the same row.
    if (!t.ordinal)
        t.ordinal = ++_c._ordinals[t.session];
    // Every row is remembered by its maker once its kind and script are
    // set, so a walk back from the head finds its parent in memory as the
    // store would give it.
}

void TransactionLog::remember(const LogTransaction& t, const std::vector<LogOp>* ops)
{
    if (_recentAt != _c._rewrites) {
        _recent.clear();
        _recentAt = _c._rewrites;
    }
    auto& row = _recent[t.seq];
    row.seq = t.seq;
    row.parent = t.parent;
    row.kind = t.kind;
    row.script = t.script;
    row.ops.clear();
    if (ops) {
        for (const auto& o : *ops) {
            if (o.op != "set" || o.ckind != "obj")
                continue;
            LogOp slim;
            slim.op = o.op;
            slim.ckind = o.ckind;
            slim.cid = o.cid;
            slim.prop = o.prop;
            slim.derived = o.derived;
            slim.followed = o.followed;
            slim.touched = o.touched;
            row.ops.push_back(std::move(slim));
        }
    }
    while (_recent.size() > 4096)
        _recent.erase(_recent.begin());
}

bool TransactionLog::coalesceRows(int64_t prevSeq, int64_t laterSeq,
                                  const std::set<int64_t>& implicit)
{
    if (_recentAt != _c._rewrites) {
        _recent.clear();
        _recentAt = _c._rewrites;
    }
    auto later = _recent.find(laterSeq);
    auto prev = _recent.find(prevSeq);
    if (later == _recent.end() || prev == _recent.end() || later->second.kind != "user"
            || prev->second.kind != "user")
        return false;
    // Between them only the earlier one's recompute, its records and its
    // steps: a version, a save, a switch or anything else is a row of its
    // own kind there. Newest first.
    std::vector<int64_t> drop;
    size_t steps = 0;
    for (int64_t cur = later->second.parent; cur != prevSeq;) {
        auto it = _recent.find(cur);
        if (cur < prevSeq || it == _recent.end())
            return false;
        if (it->second.kind == "implicit" && implicit.count(cur))
            ++steps;
        else if (it->second.kind != "recompute")
            return false;
        drop.push_back(cur);
        cur = it->second.parent;
    }
    if (steps != implicit.size())
        return false;
    drop.push_back(prevSeq);
    // What the earlier row's ops still wait for, in hand before it goes:
    // the later row took over the refs of what it changed again.
    const std::set<int64_t> dropped(drop.begin(), drop.end());
    resolvePending(&dropped);
    const int64_t parent = prev->second.parent;
    using Key = std::tuple<std::string, long, std::string>;
    // Later's ops in their places -- what is pending on them stays right --
    // with the earlier befores, then what only the earlier one changed.
    auto merge = [](std::vector<LogOp>& into, const std::vector<LogOp>& earlier) {
        std::map<Key, size_t> at;
        for (size_t i = 0; i < into.size(); ++i)
            at.emplace(Key {into[i].ckind, into[i].cid, into[i].prop}, i);
        for (const auto& o : earlier) {
            auto it = at.find(Key {o.ckind, o.cid, o.prop});
            if (it == at.end()) {
                into.push_back(o);
                continue;
            }
            into[it->second].vbefore = o.vbefore;
            into[it->second].touched = o.touched;
        }
    };
    post([this, laterSeq, parent, drop, merge]() {
        auto& store = *_c._store;
        const auto rows = store.chain(laterSeq, laterSeq);
        if (rows.empty() || rows.front().seq != laterSeq)
            return;
        LogTransaction t = rows.front();
        t.parent = parent;
        // Newest to oldest, so the oldest before is the one left.
        std::vector<LogOp> ops = store.ops(laterSeq);
        for (int64_t seq : drop)
            merge(ops, store.ops(seq));
        store.replaceTransactions(t, ops, drop, false);
    });
    // The rows as the store will have them.
    for (int64_t seq : drop)
        merge(later->second.ops, _recent[seq].ops);
    later->second.parent = parent;
    for (int64_t seq : drop)
        _recent.erase(seq);
    return true;
}

bool TransactionLog::rowsBackTo(int64_t seq, std::vector<TouchedRow>& rows)
{
    rows.clear();
    if (seq <= 0)
        return false;
    // A trim or a squash rewrote rows the copies may name.
    if (_recentAt != _c._rewrites) {
        _recent.clear();
        _recentAt = _c._rewrites;
    }
    for (int64_t cur = _head; cur >= seq;) {
        auto it = _recent.find(cur);
        if (it == _recent.end())
            break;
        rows.push_back(it->second);
        if (cur == seq)
            return true;
        cur = it->second.parent;
    }
    // Not all in memory: the store's, which waits for the worker.
    rows.clear();
    const auto chain = store().chain(_head, seq);
    if (chain.empty() || chain.front().seq != seq)
        return false;
    for (auto it = chain.rbegin(); it != chain.rend(); ++it) {
        TouchedRow row;
        row.seq = it->seq;
        row.parent = it->parent;
        row.kind = it->kind;
        row.script = it->script;
        for (auto& o : store().ops(it->seq)) {
            if (o.op == "set" && o.ckind == "obj")
                row.ops.push_back(std::move(o));
        }
        rows.push_back(std::move(row));
    }
    return true;
}

int64_t TransactionLog::recentRows(int64_t from, std::vector<TouchedRow>& rows)
{
    rows.clear();
    if (_recentAt != _c._rewrites) {
        _recent.clear();
        _recentAt = _c._rewrites;
    }
    int64_t cur = _head;
    for (; cur > 0 && cur >= from;) {
        auto it = _recent.find(cur);
        if (it == _recent.end())
            return cur;
        rows.push_back(it->second);
        cur = it->second.parent;
    }
    return 0;
}

int64_t TransactionLog::onCommit(const Transaction& txn, const char* kind, const char* origin,
                                 int64_t inverts, bool* unchanged,
                                 std::vector<std::string>* unlogged)
{
    if (unchanged)
        *unchanged = false;
    if (txn.isEmpty()) {
        if (unchanged)
            *unchanged = true;
        return 0;
    }
    try {
        // The strings minted since, ahead of the values that name them
        // (sec 27.50 item 2): a recovery has every one a value it replays
        // refers to. The hasher the captures list ids of is the document's;
        // changed only with the worker idle, which reads it.
        _c.syncStrings(false);
        if (_config.hasher != _doc.getHasher().get()) {
            flush();
            _config.hasher = _doc.getHasher().get();
        }
        // The author is the actor the transaction was opened under (sec
        // 30.3 S.b), whoever closes it.
        LogTransaction t;
        // -- or the row's own, when it is another copy's (sec 30.13 F3).
        if (_stamp) {
            t.session = _stamp->session;
            t.ordinal = _stamp->ordinal;
        }
        else {
            t.session = _c.sessionOf(txn.Author.get());
        }
        // Numbered once the ops say there is a row (below): a transaction
        // whose every write is `same` takes no ordinal, and puts no version
        // document on a branch (sec 27.5, 37.7 item 2).
        t.id = txn.getID();
        t.kind = kind;
        t.origin = origin;
        t.name = txn.Name;
        t.time = _stamp && _stamp->time > 0 ? _stamp->time : now();
        t.inverts = inverts;
        // The view it was made in, as known for good (register 649)
        t.view = GetApplication().undoViewIdentity(txn.View);
        t.mergeFrom = txn.MergeFrom;
        t.script = txn.LogScript;

        std::vector<LogOp> ops;
        std::vector<ValueTask> tasks;
        // What has no op because the log does not record it, compared only
        // when no row comes of the transaction: the copy and the live value,
        // none for a property added or removed.
        struct Unlogged
        {
            const char* what;
            std::string name;
            const Property* copy;
            const Property* live;
        };
        std::vector<Unlogged> skipped;
        // Ops whose after ref is pending, by property id, keyed to
        // (t.seq, idx), the seq filled in when numbered; moved into
        // _pending once the job is queued.
        std::vector<std::pair<int64_t, Pending>> newPending;
        // The live properties behind them, and whether the copy is kept for
        // the next write (sec 25.4): only for a set, not for the sets a
        // create or an added dynamic property implies.
        std::vector<std::pair<const Property*, bool>> newPendingProps;
        auto pendOp = [&](const Property& prop, const ContainerInfo& c, const char* tier,
                          bool keep) {
            Pending p;
            p.txn = 0;   // the row's seq, once it is numbered
            p.idx = static_cast<int>(ops.size()) - 1;   // the op just emitted
            p.cid = c.cid;
            p.view = c.ckind == "view";
            p.prop = ops.back().prop;
            p.tier = tier;
            newPending.emplace_back(prop.getID(), p);
            newPendingProps.emplace_back(&prop, keep);
        };
        // A copy for the worker: the transaction's own, co-owned from now
        // (decision 4), or one made here for a value the transaction does
        // not hold. `fill` is the op whose before it is, -1 for none.
        auto task = [&](std::shared_ptr<const Property> copy, const char* tier, int fill,
                        int64_t pendingKey, std::shared_ptr<std::string> known = {}) {
            ValueTask v;
            v.copy = std::move(copy);
            v.key = pendingKey;
            v.tier = tier;
            v.opIndex = fill;
            v.hashIn = std::move(known);
            takePending(pendingKey, v);
            if (v.copy)
                _recorded.insert(pendingKey);
            v.captureNow(_config);
            tasks.push_back(std::move(v));
        };
        // Links to what this transaction removed are captured under the
        // names the objects had (ValueTask::captureNow).
        std::unordered_map<const DocumentObject*, std::string> removedNames;
        for (auto& info : txn._Objects.get<0>()) {
            if (info.second->status == TransactionObject::New && !info.second->_NameInDocument.empty())
                if (auto obj = Base::freecad_dynamic_cast<const DocumentObject>(info.first))
                    removedNames.emplace(obj, info.second->_NameInDocument);
        }
        CaptureNames names(std::move(removedNames));
        auto share = [](TransactionObject::PropData& data) {
            if (!data.shared && data.property)
                data.shared.reset(data.property);
            return std::shared_ptr<const Property>(data.shared);
        };

        for (auto& info : txn._Objects.get<0>()) {
            const TransactionalObject* tobj = info.first;
            TransactionObject& rec = *info.second;
            ContainerInfo c = describe(_doc, tobj, rec._NameInDocument);
            auto emit = [&](const char* op, const std::string& prop, const std::string& ptype) {
                LogOp o;
                o.op = op;
                o.ckind = c.ckind;
                o.cid = c.cid;
                o.prop = prop;
                o.ptype = ptype;
                ops.push_back(std::move(o));
                return &ops.back();
            };
            auto last = [&]() { return static_cast<int>(ops.size()) - 1; };

            if (rec.status == TransactionObject::Del) {
                // Created in this transaction: the op, the dynamic property
                // metadata, and a pending set per persisted property.
                auto o = emit("create", "", "");
                o->cname = c.cname;
                o->ctype = c.ctype;
                // Its UID (sec 36.3): the history knows it from here on.
                if (auto obj = Base::freecad_dynamic_cast<const DocumentObject>(tobj))
                    o->meta = createMeta(*obj);
                std::map<std::string, Property*> props;
                c.container->getPropertyMap(props);
                for (auto& kv : props) {
                    if (!logged(*c.container, *kv.second))
                        continue;
                    if (!kv.second->getName())
                        continue;
                    std::string typeName = kv.second->getTypeId().getName();
                    auto dyn = c.container->getDynamicPropertyData(kv.second);
                    if (!dyn.name.empty()) {
                        auto a = emit("addprop", kv.first, typeName);
                        a->meta = dynamicMeta(dyn, kv.second);
                    }
                    emit("set", kv.first, typeName);
                    pendOp(*kv.second, c, "durable", false);
                }
                continue;
            }

            if (rec.status == TransactionObject::New) {
                // Removed in this transaction. The object is detached and
                // alive (the transaction holds it), but not for as long as
                // the worker may need it: each value is copied here, the
                // way the undo system copies a changed one, and the copy is
                // what is serialised. Each resolves whatever was pending.
                //
                // The value is the one the transaction began with (sec
                // 27.67). A removal is often the end of a cascade that
                // wrote to the object first -- a copy-on-change link loses
                // its copy, its target and the properties it mirrored
                // before it goes -- and the undo system's copy at the
                // first write is what the object was; the live value is
                // what the cascade left.
                std::map<std::string, Property*> props;
                c.container->getPropertyMap(props);
                // The touched state it goes with (sec 27.58): a removal
                // leaves it alone, so it is the state before.
                auto removed = Base::freecad_dynamic_cast<const DocumentObject>(tobj);
                const int objectBits = rec._objectBitsBefore >= 0 ? rec._objectBitsBefore
                    : removed                                     ? removed->getLogTouchedBits()
                                                                  : -1;
                for (auto& kv : props) {
                    if (!logged(*c.container, *kv.second))
                        continue;
                    if (!kv.second->getName())
                        continue;
                    auto it = rec._PropChangeMap.find(kv.second->getID());
                    auto* first = it != rec._PropChangeMap.end() && it->second.property
                            && it->second.propertyType == kv.second->getTypeId()
                        ? &it->second
                        : nullptr;
                    auto o = emit("set", kv.first, kv.second->getTypeId().getName());
                    if (first && first->touchedBefore >= 0)
                        o->touched = first->touchedBefore;
                    else if (objectBits >= 0)
                        o->touched = objectBits
                            | (kv.second->hasTouchedBit() ? DocumentObject::LogPropTouched : 0);
                    // A dynamic property's metadata rides on its set, so a
                    // cold undo can add it back to the recreated object.
                    auto dyn = c.container->getDynamicPropertyData(kv.second);
                    if (!dyn.name.empty())
                        o->meta = dynamicMeta(dyn, first ? first->property : kv.second);
                    if (first) {
                        task(share(*first), "durable", last(), it->first, first->logHash);
                        continue;
                    }
                    std::shared_ptr<Property> copy(kv.second->Copy());
                    copy->takeLostDocFile(*kv.second);
                    task(std::move(copy), "durable", last(), kv.second->getID());
                }
                // Dynamic properties the cascade removed before the object:
                // gone from it, kept by the transaction, and set like the
                // rest so a cold undo adds them back.
                for (auto& kv : rec._PropChangeMap) {
                    auto& data = kv.second;
                    if (!data.property || data.name.empty())
                        continue;
                    auto prop = data.propertyOrig;
                    const char* name = c.container->getPropertyName(prop);
                    // The same id, not only the same address: a property
                    // added in the removed one's freed place is another.
                    if (name && data.name == name && data.propertyType == prop->getTypeId()
                            && prop->getID() == kv.first)
                        continue;   // still there: set above
                    if ((data.attr & Prop_Transient) || (data.attr & Prop_NoPersist))
                        continue;
                    auto o = emit("set", data.name, data.propertyType.getName());
                    if (data.touchedBefore >= 0)
                        o->touched = data.touchedBefore;
                    o->meta = dynamicMeta(data, data.property);
                    task(share(data), "durable", last(), kv.first, data.logHash);
                }
                auto o = emit("remove", "", "");
                o->cname = c.cname;
                o->ctype = c.ctype;
                if (auto obj = Base::freecad_dynamic_cast<const DocumentObject>(tobj))
                    o->meta = createMeta(*obj);
                continue;
            }

            // Removals first (sec 39, C1): a property removed and one of its
            // name added in the transaction read forward as delprop, addprop,
            // set -- the map's order put the delprop last, and a replay
            // removed what it had just added.
            for (int pass = 0; pass < 2; ++pass)
            for (auto& kv : rec._PropChangeMap) {
                auto& data = kv.second;
                auto prop = const_cast<Property*>(data.propertyOrig);
                std::string typeName = data.propertyType.getName();
                if (!data.property) {
                    if (pass == 0)
                        continue;
                    // Nothing that is not saved is logged: a cache a module
                    // hangs on an object as a dynamic property (Part's
                    // shape cache) is not the document's (sec 30.18).
                    if ((data.attr & Prop_Transient) || (data.attr & Prop_NoPersist)) {
                        // A transient one's name and type are saved, though
                        if (!(data.attr & Prop_NoPersist))
                            skipped.push_back({"added", data.name, nullptr, nullptr});
                        continue;
                    }
                    // Dynamic property added: metadata, then its value pending.
                    auto a = emit("addprop", data.name, typeName);
                    const char* name = c.container->getPropertyName(prop);
                    const bool alive = name && data.name == name;
                    a->meta = dynamicMeta(data, alive ? prop : nullptr);
                    if (alive) {
                        emit("set", data.name, typeName);
                        pendOp(*prop, c, "durable", false);
                    }
                    continue;
                }
                const char* name = c.container->getPropertyName(prop);
                // `prop` is read only once found live in the container; the
                // id tells a property added in a removed one's freed address
                // (the same name and type, in one transaction) from it.
                const bool gone = !name || (!data.name.empty() && data.name != name)
                        || data.propertyType != prop->getTypeId()
                        || prop->getID() != kv.first;
                if (gone != (pass == 0))
                    continue;
                if (gone) {
                    // The original is gone: a dynamic property removed.
                    if (data.name.empty())
                        continue;
                    auto o = emit("delprop", data.name, typeName);
                    o->meta = dynamicMeta(data, data.property);
                    task(share(data), "durable", last(), kv.first);
                    // The property is destroyed, its id never taken again:
                    // nothing of it is held (Document::_addOrRemoveProperty)
                    tasks.back().gone = true;
                    _recorded.erase(kv.first);
                    continue;
                }
                if (!logged(*c.container, *prop)) {
                    skipped.push_back({prop->testStatus(Property::Legacy) ? "alias" : "unsaved",
                                       name, data.property, prop});
                    continue;
                }

                bool derived = data.derived;
                bool waiting = _pending.count(kv.first) != 0;
                // A property an Animation shows a pose of is, to the
                // document, its rest value (docs/Animation.md sec 5.2)
                const Property* rest = Animation::heldRestValue(*prop);
                bool same = sameForLog(_config, *data.property, rest ? *rest : *prop);
                if (!waiting && same)
                    continue;   // a write that changed nothing, sec 9.1
                if (waiting && same) {
                    // Only the earlier op needed this copy (decision 6a).
                    task(share(data), tierFor(derived), -1, kv.first);
                    continue;
                }
                auto o = emit("set", name, typeName);
                o->derived = derived;
                o->followed = !derived && data.followed;
                if (!derived)
                    o->touched = data.touchedBefore;
                if (recordsValue(derived) || waiting)
                    task(share(data), tierFor(derived), recordsValue(derived) ? last() : -1,
                         kv.first, data.logHash);
                if (recordsValue(derived))
                    pendOp(*prop, c, tierFor(derived), true);
                else
                    _recorded.erase(kv.first);   // changed, and the value not kept
            }
        }

        if (ops.empty()) {
            // Nothing to record; copies that only resolve earlier ops are
            // still written.
            if (!tasks.empty()) {
                post([this, tasks]() mutable {
                    std::vector<LogOp> none;
                    writeValues(tasks, none);
                });
            }
            if (unchanged)
                *unchanged = true;
            if (unlogged) {
                for (const auto& s : skipped) {
                    if (!s.copy || !sameForLog(_config, *s.copy, *s.live))
                        unlogged->push_back(std::string(s.what) + ":" + s.name);
                }
            }
            return 0;
        }
        number(t);
        for (auto& p : newPending)
            p.second.txn = t.seq;
        // Every after value this commit leaves pending is copied now and
        // written with it (sec 25.4): nothing the commit set lives only in
        // memory once the worker has run the job. FC_TXNLOG_NO_STREAM leaves
        // them pending as before, for measuring what this costs.
        static const bool noStream = std::getenv("FC_TXNLOG_NO_STREAM") != nullptr;
        if (noStream) {
            for (auto& p : newPending)
                _pending[p.first] = p.second;
            newPending.clear();
        }
        for (std::size_t i = 0; i < newPending.size(); ++i) {
            const Property* live = newPendingProps[i].first;
            const Pending& p = newPending[i].second;
            // Not the pose an Animation shows: its rest value is the
            // document's (docs/Animation.md sec 5.2)
            const Property* rest = Animation::heldRestValue(*live);
            std::shared_ptr<Property> copy((rest ? rest : live)->Copy());
            copy->setStatusValue(live->getStatus());
            copy->takeLostDocFile(rest ? *rest : *live);
            ValueTask v;
            v.copy = copy;
            v.key = newPending[i].first;
            v.tier = p.tier;
            v.afterIndex = p.idx;
            _recorded.insert(v.key);
            v.captureNow(_config);
            if (newPendingProps[i].second && v.copy) {
                v.hashOut = std::make_shared<std::string>();
                TransactionCopyCache::put(
                    v.key, {copy, v.hashOut, this, TransactionCopyCache::statusOf(*live)});
            }
            tasks.push_back(std::move(v));
        }
        remember(t, &ops);
        post([this, t, ops, tasks]() mutable {
            // The row is numbered and the head moved: it is appended
            // whatever its values did, else the next row's parent names a
            // row that is not there. Written short of a value it is the
            // incomplete row recovery stops before (sec 25.2 item 3).
            try {
                writeValues(tasks, ops);
            }
            catch (...) {
                for (auto& task : tasks) {
                    if (task.copy)
                        _c.retire(std::move(task.copy));
                }
                _c._store->append(t, ops);
                throw;
            }
            _c._store->append(t, ops);
        });
        if (_stamp)
            _stamp->seq = t.seq;
        return t.seq;
    }
    catch (Base::Exception& e) {
        FC_ERR("transaction log: " << e.what());
    }
    catch (std::exception& e) {
        FC_ERR("transaction log: " << e.what());
    }
    return 0;
}

void TransactionLog::resolvePending(const std::set<int64_t>* rows)
{
    // Copy the live values behind the pending refs -- the copy the undo
    // system would take, here for the log -- and let the worker write
    // them. Looked up by container id and name rather than through the
    // property pointer, which may be gone without a remove op if undo
    // was off for a while.
    std::vector<ValueTask> tasks;
    std::vector<std::pair<int64_t, Pending>> todo(_pending.begin(), _pending.end());
    for (auto& kv : todo) {
        if (rows && !rows->count(kv.second.txn))
            continue;
        const PropertyContainer* container = nullptr;
        if (kv.second.cid < 0) {
            _pending.erase(kv.first);
            continue;
        }
        if (kv.second.view)
            container = Document::viewOf(_doc.getObjectByID(kv.second.cid));
        else if (kv.second.cid == 0)
            container = &_doc;
        else
            container = _doc.getObjectByID(kv.second.cid);
        if (!container) {
            _pending.erase(kv.first);
            continue;
        }
        Property* prop = container->getPropertyByName(kv.second.prop.c_str());
        if (!prop || prop->getID() != kv.first) {
            _pending.erase(kv.first);
            continue;
        }
        ValueTask v;
        // Not the pose an Animation shows: its rest value is the document's
        // (docs/Animation.md sec 5.2)
        const Property* rest = Animation::heldRestValue(*prop);
        Property* copy = (rest ? rest : prop)->Copy();
        if (rest)
            copy->setStatusValue(prop->getStatus());
        copy->takeLostDocFile(rest ? *rest : *prop);
        v.copy.reset(copy);
        v.key = kv.first;
        v.tier = kv.second.tier;
        takePending(kv.first, v);
        _recorded.insert(kv.first);
        v.captureNow(_config);
        tasks.push_back(std::move(v));
    }
    if (tasks.empty())
        return;
    post([this, tasks]() mutable {
        std::vector<LogOp> none;
        writeValues(tasks, none);
    });
}
