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

#ifndef APP_TRANSACTION_STORE_H
#define APP_TRANSACTION_STORE_H

#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <tuple>
#include <vector>
#include <FCGlobal.h>

namespace App
{

/** One committed transaction as the store keeps it (docs/TransactionLogJournal.md
 * sec 13.2, table `txn`). `seq` is assigned by the store on append.
 */
struct LogTransaction
{
    int64_t seq {0};
    int64_t parent {0};      ///< seq of the transaction this one follows
    int id {0};              ///< App::Transaction::getID(), for grouping across documents
    std::string kind;        ///< "user", "implicit", "recompute", "restore", ...
    std::string origin;      ///< "gui", "python", ...
    std::string name;        ///< the transaction's display name
    double time {0};         ///< seconds since the epoch
    std::string script;      ///< the MacroManager lines, an annotation
    int64_t session {0};     ///< the session row this was written in
    /// The seq of the transaction this one is the inverse of (sec 24.2):
    /// an `undo` names what it undid, a `redo` the undo it redid. 0 else.
    int64_t inverts {0};
    /// The branch it was made on (sec 26), `main` being 1.
    int64_t branch {1};
    /// A `merge` row's second parent (sec 28.2 item 1): the seq of the head
    /// merged in. 0 on any other row.
    int64_t mergeFrom {0};
    /// Its place among the rows of its session, from 1 (sec 30.3 S.e). With
    /// the session's uuid it is what the row is known by when its file has
    /// been copied and each copy has numbered on: `seq` is a counter of one
    /// store, and two copies give the same one to different rows.
    int64_t ordinal {0};
    /// The group of an edit's steps it is one of (docs/MultiViewEdit.md
    /// sec 12.11): the seq of the group's oldest row, 0 for none. Set when
    /// the edit ends, after the row is written (setGroup).
    int64_t group {0};
    /// The view the step was made in (register 649), as it is known for
    /// good: "page:<id>" or "sheet:<id>" for a drawing page's or a
    /// spreadsheet's view (its object's id), "object:<id>" for another
    /// object's, "3d" for a 3D view, "view" for another view of no object
    /// (a start page), "all" for none (a step every view lists). Empty: not
    /// recorded -- a record, or a row from before.
    std::string view;
};

/// An object the ops of a row name (register 649): what the log view lists
/// as the row's objects. Once per row, kind and id: `obj` the object, `view`
/// its view provider (sec 24.9).
struct LogRowObject
{
    int64_t txn {0};
    std::string ckind;   ///< "obj" or "view"
    long cid {0};        ///< DocumentObject::getID()
    std::string cname;   ///< the internal name a create or remove op carried, else empty
};

/// A container the ops of one row name, counted (register 649 item 11):
/// what the transaction panel's operations tree shows of a row before any
/// op of it is read. Once per kind and id, `doc` the document.
struct LogOpOwner
{
    std::string ckind;   ///< "doc", "obj" or "view"
    long cid {0};
    std::string cname;   ///< the internal name a create or remove op carried, else empty
    std::string ctype;   ///< the type a create or remove op carried, else empty
    int ops {0};         ///< every op on it
    int creates {0};
    int removes {0};
    /// sets with a value on one side only: a made or removed object's
    /// content as the log keeps it (TransactionLogDesign 2.1)
    int oneSided {0};
    int first {0};       ///< the idx of its first op, for the order
};

/// The skeleton of a row (register 343): what the transaction panel keeps
/// of every row -- its place in the graph and what its filters ask -- with
/// none of its texts, which it reads for the rows it shows.
struct LogRowHead
{
    int64_t seq {0};
    int64_t parent {0};
    int64_t mergeFrom {0};
    int64_t branch {1};
    int64_t session {0};
    /// Changed nothing: no op (sec 11).
    bool record {false};
    /// A login (sec 30.6): kind "login".
    bool login {false};
};

/// What a row is known by across copies of its file (sec 30.3 S.e): the
/// uuid of the session that made it and its ordinal there.
struct LogRowId
{
    std::string session;
    int64_t ordinal {0};
    bool operator==(const LogRowId& other) const
    {
        return ordinal == other.ordinal && session == other.session;
    }
};

/** A branch row (sec 17.1, 26): a named tip into the `parent` tree.
 * `head` is the seq of its newest transaction, moved by every append on
 * it; the branch's history is the parent chain from there. `idBase` is
 * where its object ids started under the stride of sec 17.2, which the
 * file's own counter replaced (sec 27.40 item 1): 0 for any branch made
 * since. `lastId` the last id its document had, kept when it leaves it. `closed` is the
 * time it was closed, 0 while open.
 */
struct LogBranch
{
    int64_t id {0};
    std::string name;
    int64_t fromVersion {0};
    int64_t fromSeq {0};
    int64_t head {0};
    long idBase {0};
    long lastId {0};
    double created {0};
    double closed {0};
    /// The branch this one was made from when it was opened in a document
    /// of its own (sec 30.3 S.a): the default side of its merges. 0 for
    /// none.
    int64_t target {0};
    /// The branch a document was opened on to be served (sec 32.25) where
    /// one who joined that document made this one: everyone who joins it
    /// writes this one too, from its fork. 0 for none -- the host's own,
    /// and every branch made elsewhere.
    int64_t joined {0};
};

/** A user row (sec 30.6 U1): who the author of a row is, known across
 * logins. One row per kind and name; the kinds are App::Actor's -- `local`,
 * the desktop user, named `host` unless the privacy preference names them
 * (sec 30.4 P3); `verified`, `invited`, `declared`.
 */
struct LogUser
{
    int64_t id {0};
    std::string kind;
    std::string name;
    /// The group it is in (sec 32.32): the id of a user of kind
    /// kLogGroupKind, 0 for none
    int64_t parent {0};
};

/** The kind of a user that is a group (sec 32.32): no one who logs in, a
 * name the host gives, said read or write of a branch as any user is. A
 * user in it (LogUser::parent) has what is said of the group where nothing
 * is said of itself; a group may be in a group.
 */
constexpr const char* kLogGroupKind = "group";

/** What a user may do of one branch's history (sec 32.25). A user is who
 * the log says wrote a row: a kind and a name (LogUser), whichever login.
 *
 * `read`: the branch's rows and versions are listed to the user, who may
 * apply its rows to the branch it works on and ask for it to be merged
 * into another it reads. `write`: the user also moves a document that is
 * on the branch -- restores a version of it, switches to it, branches from
 * it, deletes what was branched from it -- from a point on: `fromSeq` and
 * `fromVersion`, the branch's own fork where both are 0. The host needs no
 * entry. `made`: the user made the branch, by a branch it writes -- it is
 * the user's own, and the user's to delete; one that was given is not.
 */
struct LogAccess
{
    std::string kind;
    std::string name;
    int64_t branch {0};
    bool write {false};
    int64_t fromSeq {0};
    int64_t fromVersion {0};
    bool made {false};
};

/** A request to merge one branch into another (sec 32.25): asked by a user
 * who reads both, dealt with by one who writes the second, or the host.
 */
struct LogMergeRequest
{
    int64_t id {0};
    int64_t source {0};     ///< the branch to merge
    int64_t target {0};     ///< the branch to merge it into
    std::string kind;       ///< who asks: the user's kind and name
    std::string name;
    std::string note;
    double created {0};
    /// `open`, or how it ended: `merged`, `rejected`, `withdrawn`
    std::string state {"open"};
    double closed {0};
    std::string closedKind; ///< who ended it
    std::string closedName;
    int64_t result {0};     ///< the row the merge wrote, where it was merged
};

/** A session row (sec 11, 30.6): one login of one user -- the process's
 * own for the desktop user, opened with the log, and one more for each
 * admitted connection. `user` names its LogUser; `access` is what a
 * connection was admitted with (`view`, `edit`, `host`), empty for the
 * desktop's. `host` is the machine, recorded only if the preference says
 * so.
 */
struct LogSession
{
    int64_t id {0};
    int64_t env {0};
    int64_t user {0};
    std::string host;
    std::string access;
    double opened {0};
    double closed {0};
    /// Its own, made when it is opened (sec 30.3 S.e): two copies of a file
    /// open sessions with the same id, never with the same uuid.
    std::string uuid;
};

/** One op of a transaction (table `op`).
 *
 * `vbefore` / `vafter` are entity refs (LogEntity::hash), empty when there is
 * none: a `create` has no before, a `remove` no after, and an after that is
 * not yet resolved (sec 20.2, decision 4) is empty until resolveAfter().
 */
struct LogOp
{
    int64_t txn {0};
    int idx {0};
    std::string op;          ///< create, remove, set, addprop, delprop
    std::string ckind;       ///< "doc", "obj", "view"
    long cid {0};            ///< DocumentObject::getID(), 0 for the document
    std::string cname;       ///< object internal name (create/remove), else empty
    std::string ctype;       ///< object type name (create/remove), else empty
    std::string prop;        ///< property name, empty for create/remove
    std::string ptype;       ///< property type name
    std::string meta;        ///< dynamic-property metadata for addprop/delprop
    std::string vbefore;
    std::string vafter;
    bool derived {false};
    /// A set the element reference update made (sec 31.25): the value
    /// follows the shape of the object referred to. Kept as a value set by
    /// hand is, and no change to a merge. Never with `derived`; the store
    /// holds the two in one column, so a row from before has neither more
    /// nor less than it had.
    bool followed {false};
    /// A set's touched state before it (sec 27.58), DocumentObject::
    /// LogTouchedBit packed: the property's bit and its object's. -1 when
    /// not recorded -- another op, a container that is no object, a write
    /// made during a recompute (the recompute record has the recompute's),
    /// a created object.
    /// The state after is the write's: the property touched, and the object
    /// too unless the property is an output.
    int touched {-1};
};

/// One edge out of an entity (table `ref`, sec 23.1): an attachment it
/// carries (`attach`, `name` the file name), the entity its delta applies
/// to (`base`), a part of a composite (`part`, `name` the property), or a
/// blob a value names or a blob reads (`blob`, sec 23.16).
struct LogRef
{
    std::string target;
    std::string role {"attach"};
    std::string name;
};

/// A value kept by its hash (TransactionStore::keepValue()): whose it is,
/// and the row it was asked for at -- what a list of the kept says of it.
/// And who kept it, as the log names a user (sec 32.27): empty for the
/// host. A keeper may let go of what it kept.
struct LogKept
{
    std::string hash;
    long cid {0};
    std::string prop;
    int64_t seq {0};
    std::string kind;
    std::string name;
};

/// What TransactionStore::evictTier() found and left (sec 37.13).
struct LogTierEviction
{
    uint64_t values {0};    ///< the tier's values the rows name, before
    uint64_t bytes {0};     ///< the bytes only they hold, before
    uint64_t evicted {0};   ///< the values that went
    uint64_t left {0};      ///< the bytes only the values left hold
};

/** A stored entity (table `entity`, sec 23.1): anything the log holds
 * bytes for -- a property's fragment (`prop`), a file it handed to
 * addFile() (`attach`), a file of the document's blob store (`blob`), an
 * XML entry, a skeleton or a composite. `hash` is the identity: the SHA-1
 * of the full content (for a fragment, the fragment plus its ordered
 * attachment list), never of the stored form. `enc` says how `data` is
 * stored -- "raw", "zstd", "delta", a zstd patch against the entity `base`
 * names, or "file" (sec 23.16): the bytes are the blob store's file of
 * that hash, which the log holds, and `data` is its extension -- and a
 * re-encode changes `enc`/`base`/`data` under the same hash.
 */
struct LogEntity
{
    std::string hash;
    std::string kind {"prop"};
    std::string enc {"raw"};
    std::string base;               ///< the delta's base, when enc is "delta"
    std::string tier {"durable"};   ///< "durable" or "cache" (sec 10)
    uint64_t size {0};              ///< full bytes of the content
    std::string data;
    std::vector<LogRef> refs;

    /// The attachments, in order, as (name, hash).
    std::vector<std::pair<std::string, std::string>> attachments() const
    {
        std::vector<std::pair<std::string, std::string>> out;
        for (const auto& r : refs) {
            if (r.role == "attach")
                out.emplace_back(r.name, r.target);
        }
        return out;
    }
};

/** A version row (sec 16.3): a snapshot of the document as a file, held
 * apart. `num` is the per-document number people and links use; `uuid`
 * tells two documents' "version 7" apart. `docxml_hash` is the SHA-1 of
 * the `Document.xml` the snapshot holds, which is also what a file on
 * disk is matched to a version by (sec 11, `save`).
 */
struct LogVersion
{
    int64_t num {0};
    std::string uuid;
    int64_t branch {1};             ///< the branch row it was taken on
    std::string kind {"unnamed"};   ///< "unnamed" or "named"
    std::string name;
    int64_t seq {0};                ///< the log sequence the snapshot is at
    int64_t env {0};
    std::string docxml_hash;
    int schema {0};                 ///< the document schema it was written under
    double created {0};
    std::string manifest;           ///< the entity holding its entries (sec 27.54)
    /// What took it (registers 342, 655): "user" for one the user asked for --
    /// a save, the Snapshot button, Save to History, Python's
    /// snapshotTransactionLog, the browser's snapshot. One taken on its own:
    /// "auto" the cadence (every N commits, or the autosave interval),
    /// "open" a file opened that carried no history or was in an older
    /// format (one that carried its history is its save's version again,
    /// "user"), "workers" the workers' copy, "branch" the
    /// tip a branch switch leaves, "merge" one a merge takes. "copy" one a
    /// saved copy makes in the log of the document it is of (register 1300):
    /// the user asked for it, and it is not the document's own save. "" for a
    /// version from before the mark: its trigger is not known. The
    /// `version` table's column, added with no new layout number.
    std::string cause;
    /// The user's comment, free text: an unnamed version with one is not
    /// evicted, as a named one is not (344). A column like `cause`.
    std::string comment;

    /// Taken on its own, not at the user's asking (655): marked as such
    /// wherever versions are listed. Not one from before the mark.
    bool takenOnItsOwn() const
    {
        return !cause.empty() && cause != "user" && !ofCopy();
    }

    /// A saved copy's, in the log of the document it is of: counted apart
    /// from the document's own where unnamed versions are limited in number,
    /// so that copies push no save out (register 1300)
    bool ofCopy() const
    {
        return cause == "copy";
    }
};

/// One entry of a version's manifest: archive entry name -> entity hash.
/// The XML entries by their archive names, the blobs by the names a save
/// gives them under `blobs/` (sec 23.16). A version's entries are kept as
/// one entity (sec 27.54).
struct LogManifestEntry
{
    std::string entry;
    std::string hash;
};

/** One string of the file's string table (docs/TransactionLogJournal.md sec 27.50
 * item 2, table `strtable`): the table is file-scope state, kept once, and
 * no version carries one. `sids` names the strings it is built from, as
 * `id` or `id:index`, space separated; `data` and `postfix` are its bytes as
 * the hasher holds them.
 */
struct LogString
{
    long id {0};
    int flags {0};
    std::string sids;
    std::string data;
    std::string postfix;
};

/** A file someone sent to be merged, for as long as the log holds its bytes
 * (table `heldfile`, docs/TransactionLogJournal.md sec 30.29): `seq` the `request`
 * row that says who sent what, `hash` the blob, `branch` the branch it was
 * brought in to -- 0 until it is. The store keeps it by the row's identity
 * (LogRowId), so `seq` is the number the row has now: a fast-forward gives
 * a record another.
 */
struct LogHeldFile
{
    int64_t seq {0};
    std::string hash;
    int64_t branch {0};
};

/** The interface the document sees: a log is appended, read and truncated
 * through this and nothing else (sec 13.2). openSQLite() is the one
 * implementation.
 */
class AppExport TransactionStore
{
public:
    virtual ~TransactionStore() = default;

    /// Append one transaction with its ops, atomically. Returns its seq;
    /// the ops' `txn` and `idx` are filled in. A `seq` set ahead (> 0) is
    /// used as given, so a caller that numbers on one thread and writes
    /// on another can name the row before it exists; 0 takes the next.
    /// The head of `txn.branch` moves to it.
    virtual int64_t append(LogTransaction& txn, std::vector<LogOp>& ops) = 0;
    /// Fill the after ref of an op left pending by append().
    virtual void resolveAfter(int64_t txn, int idx, const std::string& hash) = 0;

    /** One transaction around many writes: every write between beginBatch()
     * and commitBatch() commits with it (each still undoing itself alone on
     * an error), and rollbackBatch() undoes them all. A version's write is
     * one (TransactionLogCore::writeVersion): ~48.7k entities of a first
     * snapshot were as many commits, each a locked write and, every 1 MB of
     * WAL, a checkpoint (MiSTer_binary, 2026-11-28); and a version half
     * written must read as not written. Batches nest. The default does
     * nothing: a store without transactions writes as it goes.
     */
    virtual void beginBatch() {}
    virtual void commitBatch() {}
    virtual void rollbackBatch() {}

    virtual bool hasEntity(const std::string& hash) = 0;
    /// Store an entity with its refs; a hash already present is left as it is.
    virtual void putEntity(const LogEntity& entity) = 0;
    /// Read an entity back, `data` as stored, refs in insertion order.
    /// False if absent.
    virtual bool getEntity(const std::string& hash, LogEntity& entity) = 0;
    /// Change how an entity is stored, under the same hash (sec 23.2): the
    /// new `enc`, `base` and `data`; the `base` ref is replaced. Refs of
    /// other roles stay.
    virtual void reencodeEntity(const std::string& hash, const std::string& enc,
                                const std::string& base, const std::string& data) = 0;
    /// Change what an entity is kept as, under the same hash: content stored
    /// for one use and named in another (TransactionLogCore::putBlob()). Its
    /// encoding and its refs stay.
    virtual void retypeEntity(const std::string& hash, const std::string& kind,
                              const std::string& tier) = 0;
    /// An entity said again under the hash it has (register 1069 step two):
    /// stored whole as `enc` and `data`, `size` bytes long now. Its refs stay.
    virtual void resayEntity(const std::string& hash, const std::string& enc,
                             const std::string& data, int64_t size) = 0;
    /// The entities whose delta is based on `hash`.
    virtual std::vector<std::string> basedOn(const std::string& hash) = 0;
    /// Add an edge to an entity already stored, after its others; one
    /// already there is left as it is.
    virtual void addRef(const std::string& entity, const LogRef& ref) = 0;
    /// Every entity stored as `enc`, by hash.
    virtual std::vector<std::string> entitiesStoredAs(const std::string& enc) = 0;

    /// Transactions with seq >= from, in order, at most `limit` (0: all).
    virtual std::vector<LogTransaction> transactions(int64_t from = 0, int limit = 0) = 0;
    virtual std::vector<LogOp> ops(int64_t txn) = 0;
    /// Of the ops of `txn`, in order, the sets of an object's property that
    /// have a value after: what the row made of its objects' values, which
    /// the transaction panel compares (register 1019). One query where
    /// ops() reads every op: a row that deleted 2000 objects has 96,000
    /// ops, and not one of these.
    virtual std::vector<LogOp> objectSets(int64_t txn) = 0;
    /// The transactions with seq >= from that have an op: the rest are
    /// records (sec 11). One query where ops() per row reads every op.
    virtual std::vector<int64_t> rowsWithOps(int64_t from) = 0;
    /// The objects the ops of each transaction with seq >= from name, once
    /// per row, in the order the row first names them (register 649). One
    /// query where ops() per row reads every op.
    virtual std::vector<LogRowObject> rowObjects(int64_t from) = 0;
    /// The same for the rows with seq from `first` to `last`, both
    /// included (the transaction panel's block of rows, register 649).
    virtual std::vector<LogRowObject> rowObjectsBetween(int64_t first, int64_t last) = 0;
    /// The rows whose ops name one of the objects `cids` (as object or
    /// view provider), in seq order: the panel's "Selected objects" filter
    /// asks the store, not every row (register 649).
    virtual std::vector<int64_t> rowsTouching(const std::vector<long>& cids) = 0;
    /// The containers row `txn`'s ops name, counted, in the order the row
    /// first names them (register 649 item 11): one query, no op read.
    virtual std::vector<LogOpOwner> opOwners(int64_t txn) = 0;
    /// Row `txn`'s ops on one container, by idx, its create and remove left
    /// out, `limit` of them from the `offset`th (register 649 item 11).
    virtual std::vector<LogOp> containerOps(int64_t txn, const std::string& ckind, long cid,
                                            int offset, int limit) = 0;
    /// Row `txn`'s op on property `prop` of a container, the first; false
    /// for none.
    virtual bool findOp(int64_t txn, const std::string& ckind, long cid, const std::string& prop,
                        LogOp& op) = 0;
    virtual bool getOp(int64_t txn, int idx, LogOp& op) = 0;
    /// The transactions on the parent chain ending at `head`, oldest
    /// first, those with seq >= from (sec 26): one branch's history. A
    /// chain ends where a row's parent is 0 or no longer stored.
    virtual std::vector<LogTransaction> chain(int64_t head, int64_t from = 0) = 0;
    /// Every stored row the `parent` and `mergeFrom` edges reach from
    /// `head`, itself included, oldest first (sec 28.2 item 1): a row's
    /// history, where chain() is one branch's.
    virtual std::vector<LogTransaction> history(int64_t head) = 0;
    /// The skeleton of every row with seq >= from, in seq order (343): one
    /// query, no text read.
    virtual std::vector<LogRowHead> rowHeads(int64_t from = 0) = 0;
    /// The rows with seq from `first` to `last`, both included, in seq
    /// order (343); their scripts left empty unless `withScript`.
    virtual std::vector<LogTransaction> transactionsBetween(int64_t first, int64_t last,
                                                            bool withScript) = 0;
    /// The seqs of chain(head, from), oldest first, no row read (343).
    virtual std::vector<int64_t> chainSeqs(int64_t head, int64_t from = 0) = 0;
    /// The rows that took row `seq` back or made it again (their `inverts`),
    /// oldest first (register 1301).
    virtual std::vector<int64_t> invertedBy(int64_t seq) = 0;
    /// One row's script (343), empty for none or no such row.
    virtual std::string script(int64_t seq) = 0;
    /// Rows `seqs` made one group, keyed `group` (0 lets them go)
    virtual void setGroup(const std::vector<int64_t>& seqs, int64_t group) = 0;
    /// The newest op on property `prop` of container (`ckind`, `cid`) in a
    /// transaction after `after` on the chain ending at `head` (0: in any
    /// transaction); false when there is none (sec 24.4).
    virtual bool lastOpOn(const std::string& ckind, long cid, const std::string& prop,
                          int64_t after, int64_t head, LogOp& op) = 0;
    virtual int64_t lastSeq() = 0;
    /// The largest object id any op names (sec 27.40 item 1), 0 if none.
    virtual long maxObjectId() = 0;
    /** The file's object names (sec 27.40 item 3): the `objname` table's
     * pairs, then every `create` op's (id, name), newest first -- the
     * table is written only into an embedded copy, and the ops cover what
     * came after it.
     */
    virtual std::vector<std::pair<long, std::string>> objectNames() = 0;
    /// Add `names` to the `objname` table; a pair whose id or name it has
    /// is left out.
    virtual void addObjectNames(const std::vector<std::pair<long, std::string>>& names) = 0;
    /** The file's object UIDs (sec 36.3): the `objuid` table's pairs, then
     * every `create` op's (id, UID), newest first -- as the names, the
     * table is written into an embedded copy and the ops cover the rest.
     */
    virtual std::vector<std::pair<long, std::string>> objectUids() = 0;
    /// Add `uids` to the `objuid` table; a pair whose id or UID it has is
    /// left out.
    virtual void addObjectUids(const std::vector<std::pair<long, std::string>>& uids) = 0;
    /// The last geometry id of each object (sec 27.40 item 4), table
    /// `lastgeoid`: (object id, id).
    virtual std::vector<std::pair<long, long>> lastGeoIds() = 0;
    /// Raise the rows of `ids`, adding the missing ones.
    virtual void addLastGeoIds(const std::vector<std::pair<long, long>>& ids) = 0;
    /// What each object counts (sec 39.5), table `objcount`: (object id,
    /// kind, last number). None from a store that has no such table.
    virtual std::vector<std::tuple<long, int, long>> objectCounts() = 0;
    /// Raise the rows of `counts`, adding the missing ones.
    virtual void addObjectCounts(const std::vector<std::tuple<long, int, long>>& counts) = 0;
    /// Every object id an op names (sec 27.47).
    virtual std::vector<long> objectIdsInOps() = 0;
    /// Drop the `objname`, `lastgeoid` and `objcount` rows of `ids` (sec 27.47).
    virtual void removeObjectState(const std::vector<long>& ids) = 0;

    /// Add `strings` to the file's string table (sec 27.50 item 2); an id
    /// the table has is left as it is.
    virtual void addStrings(const std::vector<LogString>& strings) = 0;
    /// The strings of `ids`, all of them when `ids` is empty, in id order.
    virtual std::vector<LogString> strings(const std::vector<long>& ids = {}) = 0;
    /// Every id the string table holds, in order.
    virtual std::vector<long> stringIds() = 0;
    /// Drop the strings of `ids` (a compaction, sec 27.50 item 4).
    virtual void removeStrings(const std::vector<long>& ids) = 0;
    /// Drop the whole string table: an embedded copy, whose file carries
    /// the table as a member of its own.
    virtual void clearStrings() = 0;
    /// Drop the secondary indexes: the embedded copy travels without them
    /// (a tenth of it), and the open of an adopted copy makes them again.
    virtual void dropIndexes() = 0;
    /** Every row's name and script and every meta value that has a slash or a
     * backslash in it, given to `change` and written as it says, where that is
     * something else: what an embedded copy leaves out of them (register 987).
     * How many were written.
     */
    virtual size_t
    rewriteTexts(const std::function<std::string(const std::string&)>& change) = 0;
    /** The string ids entity `owner` uses (sec 27.50 item 4, 27.51 Q4), as
     * inclusive ranges: a version's manifest (the ids its save marked), a
     * value (the ids its capture listed). Dropped with the entity.
     */
    virtual void addStringRefs(const std::string& owner,
                               const std::vector<std::pair<long, long>>& ranges) = 0;
    /// Every range any entity holds, merged, in order.
    virtual std::vector<std::pair<long, long>> stringRefs() = 0;

    /// Drop every transaction with seq < before, and the entities nothing
    /// reaches any more (sec 23.5).
    virtual void truncate(int64_t before) = 0;
    /// Drop these transactions with their ops, and the entities nothing
    /// reaches any more, atomically (sec 16.7, trimming).
    virtual void removeTransactions(const std::vector<int64_t>& seqs) = 0;
    /// Rewrite row `txn.seq` -- its fields and its ops -- and drop the rows
    /// `seqs`, then the entities nothing reaches, atomically (sec 16.7,
    /// squash). The ops' `txn` and `idx` are filled in. Without `collect`
    /// what nothing reaches waits for the next collection (sec 37.4 P4: a
    /// coalesced commit, too frequent to walk the store for).
    virtual void replaceTransactions(const LogTransaction& txn, std::vector<LogOp>& ops,
                                     const std::vector<int64_t>& seqs, bool collect = true) = 0;

    /// Id of the environment row holding `json`, made if absent (sec 11).
    virtual int64_t environment(const std::string& json) = 0;
    virtual std::string environmentJson(int64_t id) = 0;
    /// Id of the user row of `kind` and `name`, made if absent (sec 30.6).
    virtual int64_t user(const std::string& kind, const std::string& name) = 0;
    virtual std::vector<LogUser> users() = 0;
    /// Put user `user` in group `parent` (a user's id; 0: in none)
    virtual void setUserParent(int64_t user, int64_t parent) = 0;
    virtual int64_t openSession(int64_t env, int64_t user, const std::string& host,
                                const std::string& access, const std::string& uuid,
                                double opened) = 0;
    /// What row `seq` is known by across copies (sec 30.3 S.e); false when
    /// there is no such row, or it was written before rows had one.
    virtual bool rowId(int64_t seq, LogRowId& id) = 0;
    /// The row known by `id` in this store, 0 for none.
    virtual int64_t findRow(const LogRowId& id) = 0;
    virtual void closeSession(int64_t id, double closed) = 0;
    virtual std::vector<LogSession> sessions() = 0;

    /// Append a version with its manifest, atomically; `num` is assigned
    /// (the next number, or as preset when > 0, as for append) and returned.
    virtual int64_t addVersion(LogVersion& version,
                               const std::vector<LogManifestEntry>& manifest) = 0;
    virtual std::vector<LogVersion> versions() = 0;
    /// The highest version number, 0 when there is none.
    virtual int64_t lastVersion() = 0;
    virtual bool getVersion(int64_t num, LogVersion& version) = 0;
    /// The latest version whose Document.xml hashes to `hash`, or false.
    virtual bool findVersion(const std::string& docxmlHash, LogVersion& version) = 0;
    virtual std::vector<LogManifestEntry> manifest(int64_t num) = 0;
    /// Remove a version and its manifest, and the entities nothing reaches
    /// any more (sec 16.3, eviction). Ops are never removed by this.
    virtual void evictVersion(int64_t num) = 0;
    /// evictVersion() of each of `nums`, collected once.
    virtual void evictVersions(const std::vector<int64_t>& nums) = 0;
    /** evictVersions() with the collecting left for later (register 1103):
     * the versions' rows go at once -- none of them is listed or got again
     * -- and the entities only they reached stay until a collect() goes
     * through. The store says so until then (uncollected()), over a close
     * and an open too. Collecting reads the whole graph of what is held
     * (sec 27.69): made at every eviction, a version taken with every edit
     * was a read of all the session had written with every edit.
     */
    virtual void dropVersions(const std::vector<int64_t>& nums) = 0;
    /** Free what nothing reaches any more: the whole graph of what is held
     * read and walked, then the deleting, in one transaction. `giveWay`, if
     * given, is asked all through it, the statements' own steps included:
     * once it answers true the collection stops, the transaction is rolled
     * back -- nothing is changed, uncollected() stays as it was -- and
     * false is returned. True when it went through.
     */
    virtual bool collect(const std::function<bool()>& giveWay = {}) = 0;
    /// Whether dropVersions() left what no collection has gone through for.
    virtual bool uncollected() = 0;
    /// Make a version named (kind `named`, never evicted) with `name`; an
    /// empty name makes it unnamed again. False if there is no such version.
    virtual bool nameVersion(int64_t num, const std::string& name) = 0;
    /// Give a version `comment`; an empty one takes it away. Its kind and
    /// name stay. False if there is no such version.
    virtual bool commentVersion(int64_t num, const std::string& comment) = 0;

    /// The branches, by id (sec 26). Every store has `main`, id 1.
    virtual std::vector<LogBranch> branches() = 0;
    virtual bool getBranch(int64_t id, LogBranch& branch) = 0;
    virtual bool findBranch(const std::string& name, LogBranch& branch) = 0;
    /// Add a branch; `id` is assigned and returned. A name already taken
    /// throws.
    virtual int64_t addBranch(LogBranch& branch) = 0;
    /// False if there is no such branch; a name already taken throws.
    virtual bool renameBranch(int64_t id, const std::string& name) = 0;
    /// Write a branch row's fields back, all but `head`, which only an
    /// append moves. False if there is no such branch.
    virtual bool updateBranch(const LogBranch& branch) = 0;
    /// Drop a branch row; its transactions and versions are the caller's
    /// (sec 16.7). False if there is no such branch.
    virtual bool removeBranch(int64_t id) = 0;
    /** Fast-forward branch `id` to `head` (sec 30.4 P1): its head moves
     * there, and the rows `seqs` -- another branch's, which `id` now holds
     * as its own -- and the versions taken at them become `id`'s. False if
     * there is no such branch.
     */
    virtual bool forwardBranch(int64_t id, int64_t head, const std::vector<int64_t>& seqs) = 0;
    /** The versions taken at the rows `seqs` are taken at row `to` instead
     * (sec 30.4 P1): for records after `to` with nothing between that
     * changed the document, which a fast-forward takes off the chain --
     * the versions are the state at `to`, and stay on it.
     */
    virtual void anchorVersions(const std::vector<int64_t>& seqs, int64_t to) = 0;

    /** The access users have of branches (sec 32.25), by user and branch.
     * setAccess() writes the entry of its user and branch, replacing the
     * one there; clearAccess() takes it away, false where there was none.
     * A branch removed takes its entries, and the requests that name it,
     * with it (removeBranch()).
     */
    //@{
    virtual std::vector<LogAccess> accesses() = 0;
    virtual void setAccess(const LogAccess& access) = 0;
    virtual bool clearAccess(const std::string& kind, const std::string& name,
                             int64_t branch) = 0;
    //@}
    /** The requests to merge a branch into another (sec 32.25), oldest
     * first. addMergeRequest() assigns and returns the id;
     * updateMergeRequest() writes how one ended, false where there is no
     * such request.
     */
    //@{
    virtual std::vector<LogMergeRequest> mergeRequests() = 0;
    virtual int64_t addMergeRequest(LogMergeRequest& request) = 0;
    virtual bool updateMergeRequest(const LogMergeRequest& request) = 0;
    //@}

    virtual std::string getMeta(const std::string& key) = 0;
    virtual void setMeta(const std::string& key, const std::string& value) = 0;
    /// Every meta entry whose key starts with `prefix`, as (key, value).
    virtual std::vector<std::pair<std::string, std::string>>
    metaWithPrefix(const std::string& prefix) = 0;

    /// Hold blob `hash` for the request row `seq` (sec 30.29): a root of
    /// the collector until it is released, or its row goes.
    virtual void holdFile(int64_t seq, const std::string& hash) = 0;
    /// Say which branch the file of row `seq` was brought in to.
    virtual void setHeldFileBranch(int64_t seq, int64_t branch) = 0;
    /// Let the file of row `seq` go, and collect. False when none is held.
    virtual bool releaseFile(int64_t seq) = 0;
    /// Let go every file whose row is gone -- trimmed, squashed, deleted
    /// with its branch -- and collect. Not while a fast-forward has taken
    /// records out to write them again. Returns how many.
    virtual size_t releaseOrphanFiles() = 0;
    /// The files held, by row.
    virtual std::vector<LogHeldFile> heldFiles() = 0;

    /// A consistent, compacted copy of the whole store at `path` (SQLite's
    /// VACUUM INTO); the file must not exist. What the embedded mode ships.
    virtual void copyTo(const std::string& path) = 0;
    /// Rewrite the store without its free pages (SQLite's VACUUM): what
    /// the embedded copy does once retention has emptied them (sec 27.53).
    virtual void vacuum() = 0;
    /// The share of the store's pages that are free, 0 to 1.
    virtual double freeShare() = 0;
    /** @name What changed since a save (docs/TransactionLogJournal.md sec 38.9)
     *
     * The history a folder holds is this store as the folder's last save
     * left it, less what retention took out of it. The next save brings a
     * copy of it up to date by what changed here since, instead of copying
     * the whole store again. beginChanges() starts the record, of every
     * table but the string table, which a file carries as a member of its
     * own (sec 27.50 item 2); takeChanges() hands what was recorded over and
     * records again from there; applyChanges() plays it into another store.
     * The first two answer false where this build's SQLite has no session
     * extension: the caller copies the store whole then.
     */
    //@{
    virtual bool beginChanges() = 0;
    virtual bool takeChanges(std::string& changes) = 0;
    virtual void endChanges() = 0;
    /// In one transaction. A row changed or removed there that this store
    /// does not have -- retention took it out -- is left out; a row added
    /// there that this store has is replaced. Any other disagreement
    /// throws, with nothing applied.
    virtual void applyChanges(const std::string& changes) = 0;
    /// What this store and the one at `path` disagree on, table by table:
    /// one line per table that differs, empty when none does. A session's
    /// closing time and the string table are not compared (the check of
    /// sec 38.9: a copy brought up to date against one made whole).
    virtual std::vector<std::string> differences(const std::string& path) = 0;
    //@}
    /** @name Kept values (docs/TransactionLogJournal.md sec 32.11)
     *
     * A derived value -- a shape -- is of the cache tier, which the copy
     * that travels in the file leaves out (dropTier()). One kept is left
     * in, with what it reaches: by its own hash, where it is one value of
     * one object that was asked for; or as any value of an object all of
     * whose values are kept. A value kept by its hash is a root of its own
     * as well: it stays when its row goes.
     *
     * A value kept again stays as it was kept -- its row, its keeper --
     * except that the host's keep makes it the host's. False where
     * nothing moved: kept already, and as it stays.
     */
    //@{
    virtual bool keepValue(const LogKept& kept) = 0;
    /// False where `hash` was not kept.
    virtual bool releaseValue(const std::string& hash) = 0;
    virtual std::vector<LogKept> keptValues() = 0;
    virtual void keepObject(long cid, bool keep) = 0;
    virtual std::vector<long> keptObjects() = 0;
    /// The rows that set property `prop` of object `cid`, each with the
    /// value its last set left, in row order.
    virtual std::vector<std::pair<int64_t, std::string>> valuesOf(long cid,
                                                                  const std::string& prop) = 0;
    /// The properties of object `cid` that some row set as its recompute's.
    virtual std::vector<std::string> derivedPropsOf(long cid) = 0;
    //@}

    /// Drop every entity of `tier` that no manifest reaches, that is not
    /// kept (keepValue(), keepObject()) and that no delta
    /// is based on (the embedded copy carries no cache tier, sec 13.3).
    /// The ops' refs stay; the entity goes. The versions `evict` go first,
    /// as evictVersions() would take them, in the same collection -- the
    /// embedded copy's retention, which paid for three (sec 27.69).
    virtual void dropTier(const std::string& tier, const std::vector<int64_t>& evict) = 0;

    /** Hold the values of `tier` the rows name under a budget
     * (docs/TransactionLogJournal.md sec 10, 16.3, 37.13): `bytes` of what only
     * they hold, `values` of them, 0 for no limit. Over either, values go
     * until both are at three quarters: of each property the oldest first
     * (a value is a delta on the one after it, 23.2), and across properties
     * by age in values since, times bytes, over the seconds the object's
     * recomputes took. What stays whatever the budget: the newest value of
     * a property on each branch, what a manifest lists and a value kept
     * (keepValue(), keepObject()). A delta that stays on a base that goes
     * is written full. The ops' refs stay; a value gone is one a reader
     * recomputes.
     */
    virtual LogTierEviction evictTier(const std::string& tier, uint64_t bytes,
                                      uint64_t values) = 0;

    /// The SQL transactions every SQLite store of the process has committed,
    /// explicit or a single statement's own; `reset` sets the count to zero
    /// after reading it. For tests (FreeCAD.transactionStoreCommits()): what
    /// a version's write costs in commits, whatever the box's disk.
    static int64_t sqlCommits(bool reset = false);
    /// The times every SQLite store of the process has read the whole graph
    /// of what is held, to walk it (sec 27.69): a collection after an
    /// eviction, a tier's eviction or drop. `reset` sets the count to zero
    /// after reading it. For tests (FreeCAD.transactionStoreGraphWalks()):
    /// such a read grows with all the store holds, so how often one is made
    /// is what an eviction costs, whatever the box's disk (register 1103).
    static int64_t graphWalks(bool reset = false);
    /// The collect() calls of every SQLite store of the process that went
    /// through; `reset` sets the count to zero after reading it. For tests:
    /// one that gave way is not among them.
    static int64_t collections(bool reset = false);

    /// Open or create the SQLite log at `path` (WAL, synchronous=NORMAL).
    /// `readOnly` reads a file as it is -- the embedded copy a guard reads
    /// (sec 16.4), a content-addressed blob no open may rewrite: no journal
    /// mode set, no migration in place, no -shm made beside it.
    /// Throws Base::RuntimeError on failure.
    static std::unique_ptr<TransactionStore> openSQLite(const std::string& path,
                                                        bool readOnly = false);
    /// Open the copy of the store that travels in a file, to bring it up to
    /// date (sec 38.9): a rollback journal held in memory, so no WAL is made
    /// and none is left in the file, and no index is made.
    static std::unique_ptr<TransactionStore> openSQLiteCopy(const std::string& path);
    /// Open another process's live store to read it (docs/WorkerProcess.md
    /// sec 3): read-only, through its WAL -- not immutable, since its
    /// owner goes on writing it -- never migrated, never written.
    /// `busyMs`: how long a read waits for a lock before it fails with
    /// SQLITE_BUSY (thrown); 0 for a reader that must not wait at all.
    static std::unique_ptr<TransactionStore> openSQLiteReader(const std::string& path,
                                                              int busyMs = 5000);
};

} // namespace App

#endif // APP_TRANSACTION_STORE_H
