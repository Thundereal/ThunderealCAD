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

#ifndef APP_TRANSACTION_LOG_H
#define APP_TRANSACTION_LOG_H

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <deque>
#include <functional>
#include <map>
#include <set>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <FCGlobal.h>

#include <Base/Writer.h>

#include "FileBlob.h"
#include "TransactionStore.h"
#include "TransactionValue.h"

namespace App
{

class Document;
class FileHistory;
class Property;
class PropertyContainer;
class StringHasher;
class Transaction;

/** The document's transaction log (docs/TransactionLogJournal.md).
 *
 * Written at commit from the in-memory Transaction: one op per object
 * created, removed or changed, one per property touched, with values
 * content-addressed in the store. The rules of sec 20.2 apply --
 *
 * - only detached copies are serialised at commit. A set's *before* is the
 *   copy the undo system took at the first write; its *after* is left
 *   pending and resolved when the property is next copied (the next
 *   transaction to touch it) or when resolvePending() is called for a
 *   snapshot. The live property is never serialised on the commit path.
 * - a value whose copy isSame() as the live property is not serialised,
 *   unless an earlier op is waiting on it.
 * - a value is the fragment plus its attachments, each hashed on its own.
 * - a create is the create op plus one pending set per persisted property;
 *   a remove is one resolved set (before only) per property plus the op.
 *
 * Mode is DocumentParams::TransactionLog: 0 off, 1 session (the store lives
 * in the transient directory and dies with it). Derived values follow
 * DocumentParams::TransactionLogDerived (sec 10).
 *
 * The writer thread (sec 20.2, decision 4). The commit path on the main
 * thread decides what is written -- the ops, which copies are worth
 * serialising, what they resolve -- and numbers the transaction; the
 * serialising, hashing, compressing and the store writes run on one
 * worker, in commit order. A copy handed over is co-owned
 * (TransactionObject::PropData::shared) so it outlives its transaction's
 * eviction until written. The main thread owns the sequence counters and
 * the pending map; the worker owns the store while jobs are queued, and
 * every main-thread read goes through store(), which waits for the queue
 * to drain first.
 */
class TransactionLogCore;
struct Actor;

class AppExport TransactionLog
{
public:
    /** The log of `doc`: a cursor over its file's shared log (sec 27.7).
     * With `at`, the cursor of a version document (sec 27.5 ruling 3): at
     * that version and on no branch until the first change, which takes
     * the branch whose tip the version is when no document holds it, and
     * otherwise makes one, `<branch>@v<num>`. Without it, on the branch the
     * store names, held for this document.
     */
    explicit TransactionLog(Document& doc, const LogVersion* at = nullptr);
    ~TransactionLog();

    TransactionLog(const TransactionLog&) = delete;
    TransactionLog& operator=(const TransactionLog&) = delete;

    /// The commit hook, called with the transaction about to move to the
    /// undo stack, or with the inverse an undo or redo just recorded (kind
    /// `undo`/`redo`, `inverts` the seq of the row it inverts, sec 24.2).
    /// Returns the seq of the row written, 0 when nothing was. Never
    /// throws; a store failure is reported and skipped. \a unchanged, when
    /// given, says whether no row was written because nothing in the
    /// transaction changed anything (every write `same`), not for a failure.
    /// \a unlogged, when given, gets with that what the transaction did
    /// change that the log does not record, "<what>:<property>": a transient
    /// value or one not saved, an alias, a transient property added. Not a
    /// property never saved: a cache is no change to the document (sec
    /// 27.17). Empty, the document is in the state it was in.
    int64_t onCommit(const Transaction& txn, const char* kind = "user",
                     const char* origin = "", int64_t inverts = 0,
                     bool* unchanged = nullptr,
                     std::vector<std::string>* unlogged = nullptr);

    /// One object a recompute made up to date or failed on, for the
    /// recompute record, or one whose touched state it changed otherwise.
    struct RecomputedObject
    {
        long id;
        double seconds;      ///< in its execute(); 0 when only its touches were purged
        bool error;
        std::string message;
        /// False for an object the recompute neither made up to date nor
        /// failed on, whose touched state it changed all the same -- one it
        /// marked for a recompute it did not run (a partial recompute).
        bool done {true};
        /// The touched state just before the recompute (sec 27.58): the
        /// object's DocumentObject::LogTouchedBit bits and the names of its
        /// touched properties; `before` is -1 for an object the recompute
        /// made. `after` and `afterProps` the same once it is done.
        int before {-1};
        std::vector<std::string> beforeProps;
        int after {0};
        std::vector<std::string> afterProps;
    };
    /// The recompute pseudo transaction (sec 11, 27.53): no ops, a record
    /// of the objects the recompute made up to date or failed on -- not
    /// every one it looked at -- by id, with the time each took, the error
    /// text of a failure, and the whole duration, and each one's touched
    /// state before and after (sec 27.58). The environment is the row's
    /// session's. Written at Document::signalRecomputed; with a transaction
    /// `open`, after that transaction's row instead (sec 27.59), since the
    /// writes made before the recompute are in it.
    void onRecompute(const std::vector<RecomputedObject>& objects, double seconds,
                     Transaction* open = nullptr);

    /// The archive entries a version holds, as read: (name, bytes), the
    /// first being Document.xml, then GuiDocument.xml when there is one.
    using Entries = std::vector<std::pair<std::string, std::string>>;
    /// The same as written (sec 23.3): each entry captured by the writer,
    /// cut at every property body, Document.xml first.
    using Captures = std::vector<std::pair<std::string, Base::EntryCapture>>;
    /// The blobs a version holds (sec 23.16): each under the name a save
    /// gives it inside `blobs/` (FileBlobManager::collectedEntries(), or
    /// restoredEntries() as read), with the handle the log takes over.
    using Blobs = std::vector<std::pair<std::string, FileBlobHandle>>;
    /** A version of a file as read (sec 27.29): its blobs, less the ones only
     * the document's History property names. Read off the XML, the only
     * record of who refers to what at that point: a hash in Document.xml's
     * History element and in no other entry goes.
     */
    static Blobs versionBlobs(const Entries& entries, const Blobs& blobs);
    /// The values of `attribute` -- `hash="` -- in xml[from, to), added to
    /// `out` as they are written: how a document names its files, by content
    /// (`hash`, `db`) or as entries (`file`).
    static void attributeValues(const std::string& xml, const std::string& attribute,
                                std::unordered_set<std::string>& out, size_t from = 0,
                                size_t to = std::string::npos);

    /** The property sink a save or snapshot serialises under (sec 23.3).
     *
     * Called before Document::Save: the pending after refs are resolved
     * so the log is complete, and the sink returned is set on the writer.
     * In record mode (`compose` false, a real save) it claims nothing and
     * every property's bytes are captured; in compose mode (a snapshot)
     * it claims every property whose newest value the log already holds,
     * and only the rest run Save. TransactionLogVerify makes compose mode
     * serialise the claimed ones too and compare on the worker.
     */
    Base::PropertySink* beginSnapshot(bool compose);

    /** The save record and the unnamed version it makes (sec 11, 16.3).
     *
     * Called from Document::save once the file's entries are written:
     * `entries` the XML entries as they streamed out (captured, never
     * serialised twice), `blobs` every blob the file carries, `schema` the
     * schema it was written under. Each entry becomes a composite (23.3):
     * its skeleton plus one part per property; each blob an entity the log
     * holds (23.16). `cause` is the version's: "copy" for a copy saved
     * elsewhere. Returns the version number, 0 on failure (reported, not
     * thrown).
     */
    int64_t onSave(const std::string& path, const Captures& entries, const Blobs& blobs,
                   int schema, const char* cause = "user");

    /** The history initialised from a file (sec 16.6).
     *
     * Called from Document::restore with the file as found: `entries` the
     * XML entries as the readers saw them (tapped, sec 16.6), `blobs`
     * every blob the file carried, `schema` what it was written under.
     * Version 1 is that snapshot and a `restore` record follows it; the
     * ops start at the next transaction. Only an empty store is
     * initialised: a store with history is the embedded mode's concern
     * (the hash guard of 16.4) and is left alone with a warning.
     * Returns the version number, 0 when nothing was written.
     */
    int64_t onRestore(const std::string& path, const Entries& entries, const Blobs& blobs,
                      int schema);

    /** The embedded copy (sec 16.4, 13.3), for a save in `embedded` mode.
     *
     * Waits for the queue, copies the store compacted to a file in the
     * history directory, applies the retention policy to the copy -- the
     * unnamed versions and the cache tier go, the ops and the named
     * versions stay -- and stamps it with the save id, date and version
     * counter the guard on open compares. Returns the copy's path and
     * every blob the copy still holds as a file (23.16) -- a surviving
     * version's or an op value's -- with its extension; `version` is the
     * number this save becomes.
     */
    struct Embedded
    {
        std::string path;
        std::vector<std::pair<std::string, std::string>> blobs;   ///< (hash, ext)
        std::string saveId;
        int64_t version {0};
        /// Rows the copy left out, older than what it carries (sec 37.4 P1).
        size_t rowsLeftOut {0};
        /// The folder's own copy brought up to date (sec 38.9), not the
        /// store copied whole; the bytes of changes played into it.
        bool updated {false};
        size_t changes {0};
        /// Seconds the copy took, from the store's state to its close.
        double seconds {0};
        /// FC_TXNLOG_CHECK_FOLDER (sec 38.9): the copy brought up to date
        /// was compared with one made whole, and the tables that differ.
        bool checked {false};
        std::vector<std::string> differences;
    };
    /// The copy the last save of this document carried (embed(),
    /// embedFolder()).
    const Embedded& lastEmbed() const { return _lastEmbed; }
    /// `trigger`: who asked for the save (SaveTrigger.h), recorded with it
    Embedded embed(const std::string& saveDate, const std::string& trigger = std::string());
    /** The copy a save to a folder carries (docs/TransactionLogJournal.md sec 38.9),
     * written to `target`, a file in the save's stage: the folder's own copy
     * `previous` brought up to date by what changed here since its save,
     * where the store recorded that; otherwise the store copied whole, as
     * embed() copies it. `folder` is the folder, the canonical path.
     */
    Embedded embedFolder(const std::string& saveDate, const std::string& folder,
                         const std::string& target, const std::string& previous,
                         const std::string& trigger = std::string());
    /** The folder's copy for a save to the log only (sec 27.28, 38.13): as
     * embedFolder() makes it, carrying the file's own save id and date, as
     * embedForFile() does, so the guard on open still matches.
     */
    Embedded embedFolderForFile(const std::string& saveDate, const std::string& saveId,
                                const std::string& folder, const std::string& target,
                                const std::string& previous,
                                const std::string& trigger = std::string());
    /// The save embedFolder() wrote for is in the folder: the next save
    /// of it plays what changed since (sec 38.9).
    void folderSaved(const std::string& folder, const std::string& saveId);
    /// Nothing is recorded for a folder any more: the document is saved
    /// elsewhere, or without its history.
    void untrackFolder();
    /** The copy a save to the log only puts into the file (sec 27.28): the
     * file's document is not written, so the copy carries the file's own
     * save id and date -- the guard on open then still matches -- and
     * leaves the branch the file reopens on as the store has it.
     */
    Embedded embedForFile(const std::string& saveDate, const std::string& saveId,
                          const std::string& trigger = std::string());
    /** A save that writes the file without its history (sec 30.19 G2): an
     * id is made for it and recorded as an embedding save's is (G1), at the
     * row the document is at. Returns what the file's `Version` is to say:
     * the last version's number and the id.
     */
    std::string noteSave(const std::string& trigger = std::string());
    /// The history of the document's file could not be brought in at its open
    /// (register 1008): there it is still, and this log does not have it.
    bool notAdopted() const;
    /// That history is not the file's any more: this log is what the file has
    void goesOnAlone();
    /** A copy of the document is being written to `file`, whose links it
     * says from the folder of that file; none: it is written. What the log
     * was given before is stored first, and what it is given until the copy
     * is written is said as the document says it (register 1069).
     */
    void copyWrittenTo(const std::string& file);
    /** The document's save to a file it did not have is refused, and it has
     * none again: what beginEmbed() said of its links by their place from that
     * file is said as it was (register 1023).
     */
    void placesTakenBack();
    /** The document is given another file, `to`, and `file` is the one it
     * had: what the store holds of its links is said from the folder of
     * `file` until linksMoved() (register 1069 step two). Before the
     * document's file changes. Nothing where the two are in one folder.
     */
    void linksSaidFrom(const std::string& file, const std::string& to);
    /// The save to the other file is in: the stored links are said from the
    /// folder the document is in now, each value under the hash it has
    void linksMoved();
    /// That save was refused and the document is where it was
    void linksStay();
    /// Whether there is a store to write to
    bool isOpen() const;
    /** The file of a store copied to `to`, sharing its content where the file
     * system does that, so that it takes no room (register 1008). False, and
     * nothing at `to`, where it cannot be done.
     */
    static bool copyStore(const std::string& from, const std::string& to);
    /** Why something of a log failed, in words for the user: `what` the store
     * said, without its statement, or which disk is full, of the folders `dirs`
     * the one that has the least room.
     */
    static std::string plainReason(const std::string& what, const std::vector<std::string>& dirs);
    /** The user is told that the history of `name` could not be read in when it
     * was opened, and what becomes of it (register 1008). `what` stood in the
     * way; `dir` is the folder the log is kept in, and where the disk of it has
     * less than `need` bytes, that is the reason given.
     */
    static void sayNotRead(const std::string& name, const std::string& what,
                           const std::string& dir, uint64_t need);
    /// A store's file taken away with what SQLite has beside it.
    static void deleteStore(const std::string& path);
    /** The save `saveId` names, as this store recorded it (sec 30.19 G1):
     * the version number it became and the row its state is at, and in
     * `trigger`, when asked, who asked for it (docs/HandsOnQueue.md entry
     * 167) -- "unknown" for a save recorded before triggers were. False
     * when the store holds no such save -- the file is not of this
     * history, or was saved before saves were recorded.
     */
    static bool savedAt(TransactionStore& store, const std::string& saveId, int64_t& version,
                        int64_t& seq, std::string* trigger = nullptr);

    /** Continue from an embedded copy (sec 16.4): the live store is
     * replaced by `path`'s content, the counters follow the copy's, and
     * the on-open snapshot then becomes the version the copy expects.
     * Only for a store with no history of its own yet. The copy's blobs
     * are in the document's blob store by then (PropertyHistory restored
     * them); the log takes a handle on each.
     */
    /** The objects an op of a row after `seq` on this branch's chain names
     * (docs/TransactionLogJournal.md sec 38.12): what changed since the save at
     * `seq`. False when `seq` is not on the chain, or no longer stored.
     * `views`, when given, the objects whose view provider an op names
     * (sec 38.14).
     */
    bool objectsChangedSince(int64_t seq, std::set<long>& objects,
                             std::set<long>* views = nullptr);
    /// Version `num` is in the store.
    bool hasVersion(int64_t num);
    /// `folder`: the folder the copy is from, when it is a folder's own
    /// (sec 38.9), whose next save then plays what changed since.
    bool adoptStore(const std::string& path, const std::string& folder = std::string());
    /** The embedded copy of a file edited elsewhere (sec 16.6, 26.2 item
     * 7): adopted as adoptStore() does, every branch of it closed and its
     * `main` renamed `main@<save date>`, and a new, empty `main` opened, so
     * the file as found becomes its first version, numbered on.
     */
    bool adoptClosed(const std::string& path, const std::string& folder = std::string());

    /// What recover() found.
    struct RecoverInfo
    {
        /// Sessions the crashed process never closed, closed now.
        std::vector<int64_t> crashedSessions;
        /// The label and file name the crashed session last recorded.
        std::string label;
        std::string fileName;
        /// What it last noted of the file itself (noteFileState())
        std::string fileState;
    };
    /** Crash recovery (docs/TransactionLogJournal.md sec 25.2 item 4): take over
     * the log and the blob store a crashed session left in `oldDir`, its
     * transient directory. `history/log.db` moves in with its WAL -- the
     * rows committed and not yet checkpointed -- the blob segments and
     * loose files move into this document's store and are swept
     * (FileBlobManager::recoverStore()), and the log holds its blobs again.
     * The sessions the crashed process left open are closed and a new one
     * opened. Only for a log with no history of its own; the caller ends
     * the blob store's recovery (FileBlobManager::endRecovery()) once the
     * document is rebuilt.
     */
    bool recover(const std::string& oldDir, RecoverInfo& info);
    /// The label and file name a recovery shows before anything is read
    /// (meta `label`, `file`), from a leftover store; false if none.
    static bool readRecoveryMeta(const std::string& oldDir, RecoverInfo& info);
    /** Write what every live log's worker still has queued, while the
     * process can: before it ends with documents open (a FreeCADCmd whose
     * code raised, Application::destruct()). Their TransientDirs stay for a
     * recovery, which reads the log; on Windows the exit handlers run after
     * every other thread is gone, and a queue left to them was dropped --
     * committed transactions with it. Waits at most `seconds` in all, so a
     * process ending because something is broken (the store's file gone, a
     * full disk) is not held up for ever; returns the jobs not written by
     * then, and says so on the console.
     */
    static size_t flushLiveLogs(double seconds = flushAtExitSeconds);
    /// The limit flushLiveLogs() takes at a process's end.
    static constexpr double flushAtExitSeconds = 60.0;
    /** What a saved file carries of its history (docs/TransactionLogJournal.md sec
     * 37.4 P1): `named` the newest named versions (0 every one, below 0 the
     * whole history), `snapshots` the newest unnamed ones of each branch, at
     * least 1. The store's own (meta `keep_named`, `keep_snapshots`), which
     * the file carries, else the preferences TransactionLogKeepNamed and
     * TransactionLogKeepVersions.
     */
    static void historyRetention(TransactionStore& store, long& named, long& snapshots);
    static void setHistoryRetention(TransactionStore& store, long named, long snapshots);
    /// The versions a link of another file pins (meta `pins`, a line per pin,
    /// the version first; sec 27): a delete or an un-naming leaves them.
    static std::set<int64_t> pinnedVersions(TransactionStore& store);
    /// Keep the document's label and file name in `meta` for a recovery.
    void noteIdentity();
    /** The document's file as it was read or written, in a text of the
     * document's own, for a recovery: a file without a history has nothing in
     * it to be known again by (register 1549). Of this computer alone, and in
     * no copy of the log.
     */
    void noteFileState(const std::string& state);
    /// Append the `recover` record (sec 25.2), `script` its JSON.
    int64_t recordRecovery(const std::string& script);
    /// Append a record with no ops on the current branch: `kind`, `name`,
    /// `script` its JSON; `mergeFrom` a merge's second parent (sec 28.2).
    /// Returns its seq.
    int64_t record(const char* kind, const std::string& name, const std::string& script,
                   int64_t mergeFrom = 0);
    /** Keep `file`, which someone sent to be merged (docs/TransactionLogJournal.md
     * sec 30.29): a `request` row named `name` under whoever acts, `script`
     * its JSON, and the bytes held by the store until
     * TransactionStore::releaseFile(). Nothing of the file is read.
     * Returns the row's seq.
     */
    int64_t keepFile(const FileBlobHandle& file, const std::string& name,
                     const std::string& script);
    /// The file held for request row `seq`; null when none is.
    FileBlobHandle heldFile(int64_t seq);

    /// Put the log on branch `id` (sec 26): the next row follows its head.
    /// Kept in `meta` so a recovery continues on it. False if no such branch.
    bool setBranch(int64_t id);
    /** Put this cursor, a version document's not yet on a branch, on a new
     * branch `name` made from branch `target` (sec 30.3 S.a): made where the
     * cursor is, with no record of its own, so its head is the target's.
     * Returns its id; throws on a name taken.
     */
    int64_t forkHere(int64_t target, const std::string& name);
    /// The cursor follows its branch to `head`, where the document is
    /// moved without a row (sec 30.4 P1, a fast-forward).
    void moveHead(int64_t head);
    /// Append record `t` again at the head, as it was made but for its
    /// number (sec 30.4 P1): a record a fast-forward took off the chain.
    int64_t reappend(LogTransaction t);
    /// Whether another document of the file stands on one of these rows.
    bool othersStandOn(const std::vector<int64_t>& seqs) const;
    /** Another document of the file that stands on what a trim, a delete or
     * a squash would take away: its head among `rows`, or, opened at a
     * version and not yet changed, that version among `versions`. Null if
     * none.
     */
    Document* otherStandingOn(const std::set<int64_t>& rows,
                              const std::set<int64_t>& versions) const;
    /// On no branch yet: a version document before its first change.
    bool detached() const { return _branch == 0; }
    /// The version a detached cursor is at, 0 for none.
    int64_t detachedAt() const { return _at; }
    /** Sec 27.5 ruling 3, one version open once: the document of the file
     * that is version `version` -- a version document not yet changed, or
     * one whose branch has not changed since that version -- null if none.
     */
    Document* documentAt(const LogVersion& version);
    /// The document of the file holding branch `id`, null if none.
    Document* holderOf(int64_t id) const;
    /// Every document of the file with a log (sec 27.7).
    std::vector<Document*> documents() const;
    /// Forget what the log knew of the live values (sec 26): after the
    /// document was made another state without a transaction.
    void forgetLiveValues();
    /// The same for one property of the document, written as bookkeeping
    /// rather than in a transaction (sec 27.5). Main thread.
    void forgetValue(const Property& prop);


    /** What a cold undo needs of row `seq` (sec 24.3): its ops in log
     * order, and each value they restore read back by hash -- a value the
     * log no longer has (a derived one evicted from the cache tier) is
     * simply absent. Every blob such a value names, and every blob those
     * read, is in the document's blob store again when this returns: a
     * blob the log kept as a delta is decoded and adopted, and held as a
     * file once more. False when the row does not exist.
     */
    struct Revert
    {
        std::vector<LogOp> ops;
        std::map<std::string, CapturedValue> values;
    };
    bool readRevert(int64_t seq, Revert& out);
    /// Make every blob value `hash` names live in the file's store, as
    /// readRevert() does for the values it reads (sec 27.34): a value applied
    /// forward names its blobs by hash, and one the log keeps as a delta is
    /// not live until decoded.
    void restoreBlobsOf(const std::string& hash);

    /// The unnamed version between saves (sec 16.3), from
    /// Document::snapshotToLog: like onSave, with a `snapshot` record.
    int64_t onSnapshot(const Captures& entries, const Blobs& blobs, int schema,
                       const char* kind = "snapshot", const char* cause = "");
    /** The string ids the version the next save or snapshot records uses
     * (docs/TransactionLogJournal.md sec 27.50 item 4): what its save marked. A
     * version recorded without them -- a file as read -- keeps every id the
     * file's hasher holds.
     */
    void noteVersionStrings(std::vector<long> ids)
    {
        _versionStrings = std::move(ids);
        _haveVersionStrings = true;
    }

    /// The process's own session, the desktop user's (sec 30.6).
    int64_t session() const;
    int64_t environment() const;
    /** A connection was admitted (sec 30.6 U2): its session is opened --
     * under its user, made if this is the first login of them -- and a
     * `login` record written at the head, a row with no ops whose
     * annotation says who, how the name is known and with what access.
     * Returns the row's seq; 0 for a version document not yet changed,
     * where the session alone says it, and for the desktop user, who logs
     * in by opening the log.
     */
    int64_t login(const Actor& actor);
    /// The connection left: its session is closed, which is all that says
    /// so (sec 30.6 U2). False when the log had no session of it.
    bool logout(const Actor& actor);
    /** Who `actor` is as this log names a user (LogUser): the kind and the
     * name -- the desktop's own for none, or for the desktop user.
     */
    std::pair<std::string, std::string> userOf(const Actor* actor) const;

    /** What the rows written while it is set are known by (sec 30.13 F3):
     * an imported row is the fork's own, so it goes under the session it
     * was made in there -- brought over by importSession() -- with the
     * ordinal and the time it had. A second import of the same fork then
     * finds what is already here, and a merge back finds its base.
     */
    struct Stamp
    {
        int64_t session {0};
        int64_t ordinal {0};
        double time {0};
        /// Set to the row a commit wrote under it; 0 while none has.
        int64_t seq {0};
    };
    /// Null ends it. The stamp is the caller's, and outlives the rows.
    void setStamp(Stamp* stamp) { _stamp = stamp; }
    /** The session here of a session of another copy of the file (sec
     * 30.13 F3, F4): the one with its uuid, made if this store has none --
     * closed, with the times it had, its environment and its user brought
     * over. `file` names the copy: its desktop user is not this file's, and
     * comes as a user of kind `fork` named `<name> (<file>)`; any other is
     * who they were. Main thread.
     */
    int64_t importSession(const LogSession& session, const LogUser& user,
                          const std::string& environment, const std::string& file);

    /// Serialise the live value behind every pending after ref. What a
    /// version snapshot does first; also what makes the log complete for
    /// a reader that wants the head state from the log alone. With `rows`,
    /// only the refs of ops in those rows.
    void resolvePending(const std::set<int64_t>* rows = nullptr);
    /** Fold row `prevSeq` into row `laterSeq`, the next commit, as one row
     * (docs/TransactionLogJournal.md sec 37.4 P4): the later row keeps its seq and
     * ops and takes the earlier one's befores and parent, and what the
     * earlier changed that the later did not; the rows between go with
     * what they changed folded in too. Those may be recompute records and
     * the rows `implicit`, the recompute's own steps, and nothing else:
     * false, with nothing done, when they are not, or are not in memory.
     * The store is rewritten on the worker without a collection; the values
     * nothing names any more go at the next one. Main thread.
     */
    bool coalesceRows(int64_t prevSeq, int64_t laterSeq, const std::set<int64_t>& implicit);
    size_t pendingCount() const { return _pending.size(); }
    /// The property ids this document's log takes the worker to hold the
    /// newest value of (_recorded), and the ids the file's log holds a hash
    /// for (the worker's map, read after a flush): what forgetProperties()
    /// keeps from growing with every object ever destroyed.
    size_t recordedCount() const { return _recorded.size(); }
    bool recorded(const Property& prop) const;
    size_t heldCount();

    /**
     * The properties of objects destroyed for good: no snapshot claims them
     * again, since a property id is never reused, so what the log holds of
     * them is dropped -- here at once, on the worker as a job of the queue,
     * after every job already queued (a version queued earlier may still
     * resolve a claimed part by one of these ids). Not for an object a
     * transaction keeps for undo: its properties come back with it.
     * Main thread.
     */
    void forgetProperties(std::vector<int64_t> ids);

    /// The store, for reading: what it returns waits for every queued
    /// write before each call, so the reference can be kept.
    TransactionStore& store();
    const std::string& path() const;
    /// Wait until every queued job has been written.
    void flush();
    /// flush(), given up after \a seconds: for a reader that would rather do
    /// without than wait for a long write. True when all is written.
    bool flushWithin(double seconds);
    /// Transactions numbered so far (the last seq, queued writes included).
    int64_t lastSeq() const;
    /// The branch the document is on (sec 26) and its head: the seq of its
    /// newest row, queued writes included, which the next row follows.
    int64_t branch() const { return _branch; }
    int64_t head() const { return _head; }

    /// One row as the touched state reads it (sec 27.63): its script and
    /// its sets' ops, the values left out.
    struct TouchedRow
    {
        int64_t seq {0};
        int64_t parent {0};
        std::string kind;
        std::string script;
        std::vector<LogOp> ops;
    };
    /** The rows from the head back to `seq`, both included, newest first
     * (sec 27.63). From memory for the rows this document numbered lately,
     * so an undo of a step still hot never waits for the worker; else from
     * the store. False when `seq` is not on the head's chain, or a row on
     * the way is gone.
     */
    bool rowsBackTo(int64_t seq, std::vector<TouchedRow>& rows);
    /** The rows from the head back to `from` that this document keeps in
     * memory, newest first: the store is not read, so nothing waits for
     * the worker. Returns where the walk left memory -- the head's chain
     * from there on is the store's -- and 0 when it reached `from` or the
     * root.
     */
    int64_t recentRows(int64_t from, std::vector<TouchedRow>& rows);
    /// Sec 27.16: a version document about to be saved as its file takes
    /// its branch now, as its first change would.
    void takeBranch() { ensureBranch(); }
    /// The name of the branch the document is on, or, before its first
    /// change, of the one it will take (sec 27.23: its name shows it).
    std::string branchName();

    /** The store follows the transient directory.
     *
     * A restore replaces the document's Uid with the file's, and the
     * transient directory is renamed after it; the store is already open
     * there by then (the on-open snapshot needs it before the parse). The
     * database handle would survive a rename, its WAL sidecar, which SQLite
     * finds by path, would not: closeStore() before the rename and
     * reopenStore() after it, which returns false when the store could
     * not be opened at the new path -- the log is then unusable and the
     * document drops it.
     */
    void closeStore();
    bool reopenStore();

    /// Read a value back, decompressed, with its attachments inlined. A
    /// composite (23.3) comes back composed: the fragment is the entry's
    /// bytes, parts in place.
    bool readValue(const std::string& hash, CapturedValue& out);
    /// A composite's data (23.3): the skeleton hash and, in order, each
    /// part's offset in the skeleton, hash, container and property name.
    struct CompositePart
    {
        size_t offset {0};
        std::string hash;
        std::string container;
        std::string name;
    };
    // Exported on its own: MSVC does not export a nested class of a
    // dllexport class, and the Gui's log view decodes composites.
    struct AppExport Composite
    {
        std::string skeleton;
        std::vector<CompositePart> parts;
        std::string encode() const;
        bool decode(const std::string& data);
    };
    /// The full bytes of one entity, whatever its encoding (a delta chain
    /// is decoded through its bases, sec 23.2); the row itself, without
    /// `data`, into `entity` when asked. Worker or flushed caller.
    bool readBytes(const std::string& hash, std::string& out, LogEntity* entity = nullptr,
                   int depth = 0);
    /// The file of a blob the log holds full (sec 23.16), null when the
    /// log has none -- no such entity, or one kept as a delta, which
    /// readValue() decodes. Flushes first.
    FileBlobHandle heldBlob(const std::string& hash);
    /// How many blob files the log holds (sec 23.16). Flushes first.
    size_t heldBlobCount();

    /// zstd patch-from: `bytes` against `base` into `patch`, and back.
    /// False without zstd or on a codec error.
    static bool deltaEncode(const std::string& bytes, const std::string& base,
                            std::string& patch);
    static bool deltaDecode(const std::string& patch, const std::string& base, size_t size,
                            std::string& bytes);

private:
    struct Pending
    {
        int64_t txn;
        int idx;
        long cid;            ///< 0 for the document's own property
        bool view {false};   ///< the view provider of object `cid` (sec 24.9)
        std::string prop;
        std::string tier;
    };

    /// One value the worker serialises: the copy it owns a share of, the
    /// live property's id (what a composed snapshot claims it by), the
    /// tier, the op of the job's transaction whose before ref it fills
    /// (-1 for none) and the earlier op whose after ref it resolves
    /// (resolveTxn 0 for none).
    struct ValueTask
    {
        std::shared_ptr<const Property> copy;
        int64_t key {0};
        std::string tier;
        int opIndex {-1};
        int64_t resolveTxn {0};
        int resolveIdx {0};
        /// A link's value is the name of its target, which the worker
        /// cannot read once the target has left the document -- a link to
        /// an object removed in the same transaction would be logged empty
        /// -- nor safely while the main thread edits it. Links are captured
        /// on the main thread as the task is made (sec 24.3), here.
        CapturedValue captured;
        bool isCaptured {false};
        /// The op of the job's transaction whose after ref this value is,
        /// -1 for none: every commit's after values are copied and written
        /// with it (sec 25.4).
        int afterIndex {-1};
        /// Filled with the value's hash once written, for the copy kept in
        /// TransactionCopyCache.
        std::shared_ptr<std::string> hashOut;
        /// The hash the worker already wrote this copy under, when the
        /// copy is one it wrote as an after value: not serialised again.
        std::shared_ptr<std::string> hashIn;
        /// What the copy shares that must not change while the worker reads
        /// it (Property::holdForOffThread): held from the commit until the
        /// task is gone, which is after it was written.
        std::shared_ptr<void> hold;
        /// The before value of a dynamic property removed: `key` resolves
        /// what waits on it, and is a dead id after -- the worker drops what
        /// it holds of it rather than taking this value as its newest.
        bool gone {false};
        void captureNow(const CaptureConfig& config);
    };

    class Sink;
    friend class Sink;

    /// Open the file's store in the history's directory (the core's), and
    /// take the branch the store names.
    void openStore();
    /// This cursor on the branch the store's meta names, at its head.
    void pickBranch();
    /// Sec 27.5 ruling 3: a detached cursor's first row puts it on a branch.
    void ensureBranch();
    /// The branch ensureBranch() would take: true when it continues
    /// `from`, false when it makes a new one named `name`.
    bool planBranch(LogBranch& from, std::string& name);
    /// A version from the file's entries plus the record (`save` or
    /// `restore`) that names it; what onSave and onRestore share.
    int64_t snapshot(const char* kind, const std::string& path, const Captures& entries,
                     const Blobs& blobs, int schema, const char* cause = "");
    /// Serialise each task's copy and write what it fills and resolves.
    /// Worker thread. Should anything escape, none of the tasks' values
    /// counts as held (see the .cpp) and the exception is rethrown.
    void writeValues(std::vector<ValueTask>& tasks, std::vector<LogOp>& ops);
    /// writeValues without that rule.
    void writeTaskValues(std::vector<ValueTask>& tasks, std::vector<LogOp>& ops);
    /// Take the pending entry of `key` into `task`, if there is one.
    void takePending(int64_t key, ValueTask& task);
    /// Queue a job for the worker, in order.
    void post(std::function<void()> job);
    /// Number a row: the next seq, on the current branch, following its
    /// head, which moves to it. Main thread.
    void number(LogTransaction& t);
    /// Keep row `t` in `_recent`, with the sets of `ops` (sec 27.63).
    void remember(const LogTransaction& t, const std::vector<LogOp>* ops);

    /// The file's history (docs/TransactionLogJournal.md sec 27.7) and the shared
    /// half of its log in it: the store, the worker, the counters, the
    /// entities held (TransactionLogCore, in TransactionLog.cpp). What is
    /// below is this document's cursor on one branch.
    FileHistory& _history;
    TransactionLogCore& _c;

    Document& _doc;
    /// The current branch and its head (sec 26); main thread only.
    int64_t _branch {1};
    int64_t _head {0};
    /// The rows numbered lately, by seq, as rowsBackTo reads them; the
    /// oldest go past a few thousand. Main thread only.
    std::map<int64_t, TouchedRow> _recent;
    int64_t _recentAt {0};   ///< TransactionLogCore::_rewrites when it was kept
    /// An embedded copy was just adopted: the next onRestore is its version.
    bool _adopted {false};
    /// The identity the next rows take (setStamp), null for their own.
    Stamp* _stamp {nullptr};
    /// A detached cursor's version (sec 27.5), and the id base its branch
    /// will start at.
    int64_t _at {0};
    /// Property id -> the op whose after ref that property's next copy
    /// resolves; main thread only.
    std::unordered_map<int64_t, Pending> _pending;
    /// Property ids whose newest value the worker holds by hash (23.3):
    /// every copy posted with a key, every part a snapshot stored; taken
    /// out by a change whose value is not recorded. Main thread only.
    std::unordered_set<int64_t> _recorded;
    /// Keys whose value the worker could not write, to leave _recorded:
    /// filled on the worker, taken on the main thread (dropUnrecorded).
    std::mutex _unrecordedMutex;
    std::vector<int64_t> _unrecorded;
    void dropUnrecorded();
    /// What the sink of the snapshot in progress did not claim, to join
    /// _recorded once the snapshot is posted. Main thread only.
    std::unordered_set<int64_t> _misses;
    std::unique_ptr<Sink> _sink;
    bool _verify {false};
    std::vector<long> _versionStrings;
    bool _haveVersionStrings {false};
    /// What a capture on the worker needs of the document.
    CaptureConfig _config;
    Embedded _lastEmbed;
    friend class TransactionLogCore;
};

/** The shared half of a file's log (docs/TransactionLogJournal.md sec 27.7): what
 * every document of the file writes through -- the store, the worker that
 * writes it, the sequence and version counters, the entities held -- owned
 * by the file's history, so it outlives any one document. Each document's
 * TransactionLog is a cursor on one branch over it.
 */
class AppExport TransactionLogCore
{
public:
    explicit TransactionLogCore(FileHistory& history);
    /** A reader of another process's live store (docs/WorkerProcess.md sec
     * 3): `store` its log.db, read through its WAL and never written -- no
     * session, no environment row, no worker. A blob whose bytes that
     * process keeps in its own files is read from `blobs/<hash>`, where it
     * put them.
     */
    TransactionLogCore(FileHistory& history, const std::string& store, const std::string& blobs);
    ~TransactionLogCore();
    /// Whether it is a reader of another process's store
    bool isReader() const { return _readsOther; }
    /** A lease on version `num` (docs/WorkerProcess.md sec 3): while one
     * stands, retention does not let the version go, which another
     * process reads. Leases count; `hold` false gives one back.
     */
    void holdVersion(int64_t num, bool hold);

    /// Open the store in the history's directory; the counters follow it.
    void openStore();
    /** A reader's view of the other process's store brought up to date
     * (docs/WorkerProcess.md sec 4): its counters, names and the strings it
     * holds that the file's hasher lacks, read again. Nothing for a log
     * that is not a reader.
     */
    void refreshReader();
    /// The core of `history`'s log, made on first use (sec 27.7).
    static TransactionLogCore& of(FileHistory& history);
    /** Continue from an embedded copy (sec 16.4): the store replaced by
     * `path`'s content, the counters following it, a session opened. Only
     * for a store with no history of its own yet. The copy's blobs are in
     * the file's blob store by then; the log takes a handle on each.
     */
    bool adoptEmbedded(const std::string& path, const std::string& folder = std::string());
    /// The copy could not be brought in, for no room or the like: it is where
    /// it was, and what this log holds does not have it (register 1008)
    bool _notAdopted {false};
    /// Sec 16.6, 26.2 item 7: every branch of the copy just adopted closed,
    /// its `main` renamed, a new `main` made current; returns its id.
    int64_t closeAdopted();
    /// The branch the store names as the file's, and its head.
    int64_t metaBranch(int64_t& head);
    /** Record the file as found as a version, with no document (sec
     * 27.13): what TransactionLog::onRestore does for a document opened
     * from it -- `entries` the XML entries as read, Document.xml first,
     * `blobs` its blobs under their archive names. Returns the number.
     */
    int64_t recordFile(const std::string& path, const TransactionLog::Entries& entries,
                       const TransactionLog::Blobs& blobs, int schema);
    /// Write version `v` and its record `t`, numbered already, from the
    /// captured entries and blobs: the worker's half of a snapshot.
    void postVersion(LogVersion v, LogTransaction t, const TransactionLog::Captures& entries,
                     const TransactionLog::Blobs& blobs, int schema, const std::string& path,
                     std::vector<std::pair<long, long>> strings = {}, bool marked = true);
    /// The body of postVersion's job, on the worker: the composites, the
    /// blobs, the version and its record. Throws on a store failure.
    void writeVersion(LogVersion& v, LogTransaction& t, const TransactionLog::Captures& entries,
                      TransactionLog::Blobs& blobs, int schema, const std::string& escaped,
                      size_t nblobs, long keep, std::vector<std::pair<long, long>> strings,
                      bool marked);
    /// writeVersion()'s writes, inside the one store transaction it opens.
    void writeVersionBody(LogVersion& v, LogTransaction& t,
                          const TransactionLog::Captures& entries, TransactionLog::Blobs& blobs,
                          int schema, const std::string& escaped, size_t nblobs, long keep,
                          std::vector<std::pair<long, long>> strings, bool marked);
    /// `text` as the body of a JSON string.
    static std::string escapeJson(const std::string& text);
    /// The ids a version recorded with no marks keeps: every one the file's
    /// hasher holds (sec 27.50 item 4).
    std::vector<std::pair<long, long>> allStrings() const;

    /// The store, for reading: every call waits for the queue first, so the
    /// reference can be kept.
    TransactionStore& store();
    /// Read a value back (TransactionLog::readValue), and one entity's bytes.
    bool readValue(const std::string& hash, CapturedValue& out);
    bool readBytes(const std::string& hash, std::string& out, LogEntity* entity = nullptr,
                   int depth = 0);
    FileBlobHandle heldBlob(const std::string& hash);
    size_t heldBlobCount();
    bool readRevert(int64_t seq, TransactionLog::Revert& out);
    /// `branch`: the saving document's, the one the file reopens on
    /// (sec 27.16); 0 leaves the store's. `head`: the row that document is at.
    /// The branch's own is another's where two documents of one file are open
    /// on it (register 1390); 0 takes the branch's.
    TransactionLog::Embedded embed(const std::string& saveDate, int64_t branch = 0,
                                   const std::string& saveId = std::string(),
                                   const std::string& trigger = std::string(),
                                   int64_t head = 0);
    /// What every copy starts with: the file-scope state into the store,
    /// the save recorded under its id (made when `saveId` is empty), with
    /// who asked for it (`trigger`, entry 167).
    TransactionLog::Embedded beginEmbed(int64_t branch, const std::string& saveId,
                                        const std::string& trigger, int64_t head);
    /// What every copy ends with: retention, the blobs it holds as files,
    /// its sessions closed, the guard's meta.
    void finishEmbed(TransactionStore& copy, TransactionLog::Embedded& out,
                     const std::string& saveDate, int64_t branch, const std::string& trigger);
    /// TransactionLog::embedFolder().
    TransactionLog::Embedded embedFolder(const std::string& saveDate, int64_t branch,
                                         const std::string& folder, const std::string& target,
                                         const std::string& previous,
                                         const std::string& saveId = std::string(),
                                         const std::string& trigger = std::string(),
                                         int64_t head = 0);
    /** What a folder's own copy of the store lacks is recorded (sec 38.9):
     * `folder` the folder, `saveId` the save its copy is of -- the store
     * as it is now, less retention -- and `pending` the save being written
     * that will be, once folderSaved() says it is in.
     */
    struct FolderTrack
    {
        std::string folder;
        std::string saveId;
        std::string pending;
        /// The copy's own token, `copy_id` in its meta, and the one the
        /// pending save's copy carries (sec 38.21 F6): a save to the history
        /// alone keeps the file's save id, so the save id alone does not
        /// tell one copy of a save from another.
        std::string copyId;
        std::string pendingCopy;
    };
    FolderTrack _folderTrack;
    /// No value in the store has a folder left to clean (cleanOldValues)
    bool _namesOnly {false};
    void folderSaved(const std::string& folder, const std::string& saveId);
    void untrackFolder();
    /// The embedded copy `copy` cut to the versions `travel` (sec 37.4 P1):
    /// each branch trimmed at the oldest of them on it where the bound
    /// binds -- a version older on its chain left out (`evictedAt` their
    /// rows), or `snapshots` unnamed ones on it. Returns the rows left out.
    /** The values stored before saves wrote names alone (register 987): the
     * folder taken out of each one's text, once for a store, before a copy of it
     * leaves in a file. Each stays under the hash it has, so that rows, versions
     * and other copies of the document still name it, and as long as it is, for
     * the entries put together from it; what is kept as a delta on one is made
     * whole first.
     */
    void cleanOldValues();
    /// Not where it was closed for its folder's new name and there was no room
    /// to open it again (register 1008)
    bool isOpen() const { return _store != nullptr; }
    /// One of them: 1 cleaned, 0 with nothing to clean, -1 not to be read
    int cleanOldValue(const std::string& hash);
    /** The values stored with a link that names its file by a full path
     * (register 1023): made before the document had a file, or to one outside
     * its folder. Looked at again at each save, which says those in the folder
     * by their place. Written by the worker, read with its queue drained.
     */
    std::set<std::string> _fullLinks;
    void noteFullLink(const std::string& hash, const std::string& xml);
    /// What the save being made changed of them, as it was
    std::map<std::string, std::string> _placed;
    /// `xml` as the document says its links: what is written into a copy
    /// of the document says them from the copy's folder
    std::string linksOfCopy(const std::string& xml) const;
    /// The file a copy of the document is being written to, or none. Read
    /// by the worker, changed while it is idle (TransactionLog::copyWrittenTo)
    std::string _copyFile;
    void placesTakenBack();
    /** The file the store's links are said from, where that is not the
     * document's (register 1069 step two): a Save As to another folder is
     * under way. Every value of the store is said from one folder at any
     * time, this one or the document's: what goes in while it is set is said
     * from it (linksForStore), what is read is said from the document's
     * (linksFromStore), the copy that goes into the new file is said from
     * there (finishEmbed), and linksMoved() says the store itself again once
     * the save is in. The store says it too (meta links_file), for a recovery.
     */
    std::string _linksFile;
    void linksSaidFrom(const std::string& file, const std::string& to);
    /// ... from the folder of `file`; none: of the document's file
    void linksMoved(const std::string& file = std::string(),
                    const std::string& named = std::string());
    /// The document's label and file noted in the store, and with them where
    /// the links are said from while a Save As into another folder is not in
    void identityNoted(const std::string& label, const std::string& file);
    void linksStay();
    /// The file the store's links are said from
    std::string linksFile() const;
    /// The document's file as the log's worker knows it: the worker reads no
    /// property of the document, whose file the main thread may be naming
    /// just then. Told by TransactionLog::noteIdentity() while it is idle
    std::string docFile() const;
    std::string _docFile;
    bool _docFileTold = false;
    std::string linksForStore(const std::string& xml) const;
    std::string linksFromStore(const std::string& xml) const;
    /** The links of every value of `store` -- this one, or a copy of it -- that
     * are said from the folder of `from`, said from the folder of `to`. A
     * value keeps its hash: it means the files it names, not the text of the
     * ways. What is kept as a delta on one is made whole first. The bytes are
     * read from this store, which a copy is the same as. How many were said
     * again.
     */
    size_t sayLinksAgain(TransactionStore& store, const std::string& from,
                         const std::string& to);
    /** The hash to store `xml` under, `hash` being that of what was given
     * (`keyed`): another where the store has a value under `hash` that names
     * other files. Said again after a Save As, a value's text is no more what
     * its hash was made of, and a new value may have just that text.
     */
    std::string hashNotTaken(std::string hash, const std::string& xml, const std::string& keyed);
    size_t trimCopy(TransactionStore& copy, const std::set<int64_t>& travel,
                    const std::set<int64_t>& evictedAt, long snapshots);
    /// The documents of the file and their branches (sec 27.7).
    Document* holderOf(int64_t id) const;
    std::vector<Document*> documents() const;
    Document* documentAt(const LogVersion& version, bool frozen = false);
    /// Row `seq` is on the chain ending at `head`, and nothing after it
    /// there changed the document: only records (save, snapshot, switch).
    bool unchangedSince(int64_t head, int64_t seq);

    // The entity functions (sec 23).
    /// Store one captured entry as a composite (23.3): the parts resolved
    /// or stored, the skeleton, the composite row. `previous` is the last
    /// version's composite of the same entry, for supersession. Returns
    /// the composite's hash; `full` gets the SHA-1 of the entry's bytes
    /// when they are all in hand (record mode), else the composite hash.
    /// `files`, the other entries of the same save: what a part it stores
    /// names as a file of its own (`file="..."`) is attached to that part.
    /// Worker thread.
    std::string putComposite(const std::string& entry, const Base::EntryCapture& capture,
                             const std::string& previous, std::string& full,
                             const TransactionLog::Captures* files = nullptr);
    /// Compose an entry's bytes from its composite's `data`. Worker or
    /// flushed caller.
    bool composeEntry(const std::string& data, std::string& out);
    /// Unnamed versions over `keep` (DocumentParams::TransactionLogKeepVersions,
    /// read when the job was posted) go, oldest first (sec 16.3). Worker
    /// thread, after a version is added. What only they held is left for
    /// collectAtOnce() or collectLeavings() (register 1103): a collection
    /// reads all the store holds.
    void evictVersions(long keep);
    /// What evicted versions left, collected: a job of its own, queued by
    /// post() once CollectAfter versions' leavings wait. It gives way to a
    /// flush until CollectAtLatest wait. Worker thread.
    void collectLeavings();
    /// The same, now and waited for, after a save's version is committed.
    /// One that fails says so and leaves it for the next: it never throws.
    /// Worker thread.
    void collectAtOnce();
    /// The cache tier held under its budget (TransactionStore::evictTier,
    /// sec 37.13). Worker thread, a job of its own: between two jobs
    /// every value put is named by a row.
    void evictCache(uint64_t bytes, uint64_t values);
    /// Store a captured value (fragment and attachments) and return its ref.
    /// Each blob the value names (its `blobs`, decision 6b) is held and
    /// becomes a `blob` ref of the value. Worker thread.
    std::string putValue(const CapturedValue& value, const std::string& tier);
    /// Sec 23.16: a blob of the document's store as an entity, stored as
    /// `file` and held -- made, or made full again if the content had been
    /// kept as a delta -- and its hash returned. Worker thread, or the main
    /// thread with the queue drained.
    std::string putBlob(const FileBlobHandle& blob);
    /// The `blob` refs from a blob to the files it reads (FileBlob::sources),
    /// each of those stored and held in turn: what lets a blob a value
    /// names outlive the version that wrote it. Once per blob per log.
    /// Worker thread.
    void putSources(const FileBlobHandle& blob, int depth = 0);
    /// Make the blob `hash` a file of the document's store again, and the
    /// blobs it reads (sec 24.3); `ext` is its extension, which a blob kept
    /// as a delta no longer carries in `data`. Main thread, queue drained.
    bool restoreBlob(const std::string& hash, const std::string& ext, int depth = 0);
    /// The extension a version's entry gives content the log keeps as
    /// something else than a file, for restoreBlob() asked with none.
    void noteExtension(const std::string& hash, const std::string& ext);
    /// The blob `hash` if the file's store has it live, null if not.
    FileBlobHandle liveBlob(const std::string& hash) const;
    /** Throws where a file version `num` needs, of the document's folder and
     * read there, was changed or removed by another program
     * (docs/TransactionLogJournal.md sec 38.24): it names them, and `what` cannot
     * be done. Main thread, before anything is changed.
     */
    void checkFilesOf(int64_t num, const std::string& what);
    /// Let go of the file of every blob no longer stored as `file`: gone
    /// to the collector, or kept as a delta. After anything that removes
    /// or re-encodes entities.
    void releaseBlobs();
    /// Store plain bytes as an entity of `kind` and return its hash.
    /// Worker thread.
    std::string putBytes(const std::string& bytes, const std::string& kind,
                         const std::string& tier);
    /// Sec 23.2: `older` has been superseded by `newer` -- the before of an
    /// op by its resolved after, a version's entry by the next version's.
    /// Re-encode `older` as a patch against `newer` when the policy allows:
    /// a chain no longer than TransactionLogDeltaHops, a patch no larger
    /// than TransactionLogDeltaRatio of the full. Worker thread.
    void supersede(const std::string& older, const std::string& newer);
    /** Sec 23.2, 37.4 P7: a named version is a full anchor, always. Every
     * entity it reaches -- its entry list, each entry, a composite's
     * skeleton and parts, a value's attachments, a blob and the blobs it
     * reads -- is made full where it is a delta, and supersede() leaves
     * it alone after. The store's nameVersion() calls it through store();
     * main thread, queue drained.
     */
    void anchorVersion(int64_t num);
    /// `hash` is reached from a named version: the set made from the store
    /// on first use, added to by anchorVersion(). A version unnamed or gone
    /// leaves its entities in it, which costs a delta, never a byte read.
    bool anchored(const std::string& hash);
    /// The longest delta chain hanging off `hash`, in hops.
    int chainBelow(const std::string& hash, int depth = 0);

    /** The file's strings into the store (docs/TransactionLogJournal.md sec 27.50
     * item 2): those minted since the last call, or with `all` every one the
     * store lacks. Main thread; the worker writes them ahead of the job
     * posted next. The first call for a hasher takes the store's strings it
     * lacks into it first (loadStrings).
     */
    void syncStrings(bool all);
    /** The store's strings the file's hasher lacks, into it: a version or a
     * value read from the log carries no table (sec 27.50 item 3). Once per
     * hasher and store; memory holds every string the store does after.
     * Main thread.
     */
    void loadStrings();
    /// What openStore() reads of a store once it is open.
    void readState();
    /** Every string id a retained version or value uses (sec 27.50 item 4,
     * 27.51 Q4), merged into ranges: what a compaction keeps besides what
     * memory holds. Main thread; waits for the worker.
     */
    std::vector<std::pair<long, long>> retainedStrings();
    /// A compaction dropped `ids` from the file's hasher: from the store too.
    void dropStrings(const std::vector<long>& ids);
    /// Sorted ids as the inclusive ranges the store keeps them in.
    static std::vector<std::pair<long, long>> idRanges(const std::vector<long>& ids);

    /// Open the process's own session, the desktop user's (sec 30.6): at
    /// open, and again whenever the store is replaced by another.
    void openProcessSession();
    /// Close every session this process opened, the logins' and its own.
    void closeSessions();
    /** The session of `actor` in this log (sec 30.3 S.b): the process's own
     * for none or for the desktop user, else the one of that login, opened
     * at its first use here -- its user row with it. Main thread.
     */
    int64_t sessionOf(const Actor* actor);
    /// Close the session of `actor`'s login; false when there is none.
    bool closeLogin(const Actor& actor);
    /** Where this history and another part (docs/TransactionLogJournal.md sec
     * 30.3 S.e). Two files are one history when they hold a row in common,
     * each row known by its session's uuid and its ordinal there; the base
     * of a fork is the newest such row. `other` is the other file's store
     * and `otherHead` the head of the chain to look along; returns the
     * base's seq there and sets `ours` to its seq here, 0 and 0 when the
     * two hold nothing in common.
     */
    int64_t forkBase(TransactionStore& other, int64_t otherHead, int64_t& ours);

    void run();
    void post(std::function<void()> job);
    /// A reader that must not keep the main thread waiting for the queue
    /// (docs/WorkerProcess.md sec 105): `job` runs on the log's own thread
    /// after everything posted so far, with the store as that thread owns
    /// it -- never store(), whose every call waits for the queue, which
    /// from this thread would never end -- and a lookup of the blob files
    /// the log holds (heldBlob() without its flush). Main thread only, as
    /// post(). False when it will never run: a log that reads another's,
    /// or one ending.
    using Reader = std::function<void(TransactionStore& store,
                                      const std::function<FileBlobHandle(const std::string&)>& held)>;
    bool postReader(Reader job);
    void flush();
    /// flush() until `deadline`; the jobs not written by then, 0 when done.
    size_t flushUntil(std::chrono::steady_clock::time_point deadline);
    /// Every live log's flushUntil(deadline); the jobs left in all of them.
    static size_t flushLiveLogs(std::chrono::steady_clock::time_point deadline);
    /// `endingBy`: from an exit handler, where Windows has ended the worker, or
    /// is about to: it is waited for no longer than that
    void stopWorker(const std::chrono::steady_clock::time_point* endingBy = nullptr);
    void retire(std::shared_ptr<const Property>&& copy);
    void releaseRetired();
    /// The logs alive in the process; `core` null stops every one's worker,
    /// which an atexit handler does.
    static void liveLogs(TransactionLogCore* core, bool add);

    FileHistory& _history;
    std::string _path;
    bool _readsOther {false};
    std::mutex _leaseMutex;
    std::multiset<int64_t> _leases;  ///< versions held for readers
    std::string _blobDir;  ///< a reader's: the blobs its store's owner put out
    std::string _envJson;
    /// The desktop user's name as recorded: `host` unless the privacy
    /// preference names them (sec 30.4 P3), and the machine's with it.
    std::string _localName;
    std::string _host;
    int64_t _environment {0};
    int64_t _localUser {0};
    int64_t _session {0};
    /// The sessions of the logins this process has seen, by login (sec
    /// 30.6); main thread.
    std::map<std::string, int64_t> _actorSessions;
    /// The last ordinal given in each session of this process (sec 30.3
    /// S.e); main thread.
    std::map<int64_t, int64_t> _ordinals;
    /** The store, and its one connection. Two threads use it, by turns:
     * the log's own thread while it runs a job, and the main thread once it
     * has flushed (FlushingStore::inner(): flush(), then the caller's own
     * statements). The turn is kept by one rule: NOTHING BEGINS BY ITSELF
     * ON THE LOG'S THREAD. It runs what post() queued, and post() is the
     * main thread's; so "flushed" means "at rest until I post again". A job
     * that started on a timer of the thread's own would run its transaction
     * beside the main thread's statements. What is to be done later is
     * therefore queued by post() at its next call (the cache budget's look,
     * the collection of what evicted versions left), never from inside.
     */
    std::unique_ptr<TransactionStore> _store;
    class FlushingStore;
    std::unique_ptr<FlushingStore> _reader;
    /// Counts the rewrites of stored rows -- a trim, a squash, a removal --
    /// after which a copy of a row may be stale (sec 27.63); main thread.
    int64_t _rewrites {0};
    /// The last seq and version number handed out; main thread only.
    int64_t _nextSeq {0};
    int64_t _nextVersion {0};
    /// The delta policy, read on the main thread as each job is posted so
    /// the worker never touches the preferences.
    std::atomic<long> _deltaHops {0};
    std::atomic<long> _deltaRatio {0};
    /// The cache tier's budget (sec 37.13), read the same way: bytes and
    /// values, 0 for none.
    std::atomic<uint64_t> _cacheBytes {0};
    std::atomic<uint64_t> _cacheValues {0};
    /// What the worker put in the cache tier since the budget was last
    /// looked at, and that it is to be looked at: set when that passes an
    /// eighth of a budget, and on open, and taken by post(), which queues
    /// the look as a job of its own.
    uint64_t _cacheWrittenBytes {0};
    uint64_t _cacheWrittenValues {0};
    std::atomic<bool> _cacheDue {true};
    /// The versions dropped whose leavings no collection has gone through
    /// for (TransactionStore::dropVersions(), register 1103): counted by
    /// the worker as it drops them, set on open where the store says a
    /// session before left some, read by post().
    std::atomic<long> _uncollected {0};
    /// A collection is queued. Set by post(), cleared by the worker.
    std::atomic<bool> _collectQueued {false};
    /// The flushes waiting for the worker: a collection gives way to one.
    std::atomic<int> _flushWaiting {0};
    /// Leavings of so many versions are collected together, behind the next
    /// job posted; after a collection that gave way, when so many more
    /// wait; and of so many at the latest, whoever waits.
    static constexpr long CollectAfter = 16;
    static constexpr long CollectStep = 8;
    static constexpr long CollectAtLatest = 64;
    /// The count of _uncollected the next collection is queued at.
    std::atomic<long> _collectAt {CollectAfter};
    /// The ids the store's string table holds, and the largest, as posted
    /// (sec 27.50 item 2); the hasher whose strings the store's were last
    /// taken into (loadStrings). Main thread.
    std::unordered_set<long> _storedStrings;
    long _storedMax {0};
    const StringHasher* _stringsFor {nullptr};
    /// Property id -> the hash of its newest value. Worker thread only.
    std::unordered_map<int64_t, std::string> _hashById;
    /// The blobs stored as `file` (sec 23.16), held so the blob store keeps
    /// their files: every one a version or a value names, until the
    /// collector drops it or a delta replaces it (releaseBlobs). Worker
    /// thread, or a flushed caller.
    std::unordered_map<std::string, FileBlobHandle> _blobs;
    /// noteExtension()
    std::unordered_map<std::string, std::string> _extensions;
    /// The blobs putSources() has read. Worker thread.
    std::unordered_set<std::string> _sourced;
    /// Every entity a named version reaches (anchored()), with the blobs
    /// among them and their extensions. Worker thread, or a flushed caller.
    std::unordered_set<std::string> _anchors;
    bool _anchorsLoaded {false};
    /// Add `hash` and what it reaches to `_anchors` and to `out`, each
    /// once a walk (`seen`), with `ext` the extension a blob is written
    /// back under.
    void anchorClosure(const std::string& hash, const std::string& ext,
                       std::vector<std::pair<std::string, std::string>>& out,
                       std::unordered_set<std::string>& seen, int depth = 0);

    std::thread _worker;
    std::mutex _mutex;
    std::condition_variable _wake;
    std::condition_variable _done;
    std::deque<std::function<void()>> _queue;
    bool _running {false};
    bool _stop {false};
    /// Copies the worker has written, released on the main thread: a copy
    /// may unregister itself from a list the main thread walks (an
    /// expression engine's copy leaves PropertyExpressionContainer's), so
    /// its last reference is never dropped on the worker (sec 25.4).
    std::vector<std::shared_ptr<const Property>> _retired;
    std::mutex _retiredMutex;
    std::thread::id _mainThread {std::this_thread::get_id()};

    /// The documents' cursors, and which holds each branch: a branch is
    /// checked out by one document at most (sec 27.7). Main thread.
    std::set<TransactionLog*> _cursors;
    std::map<int64_t, TransactionLog*> _holders;
};

/** A branch's history cut at a version (docs/TransactionLogJournal.md sec 16.7,
 * "trim a branch"; the bridge of 27.71), on any store: what Document::
 * trimBranch does to the live store and the embedded copy to itself (sec
 * 37.4 P1). `keep` stays and anchors what is left; the rows of the chain up
 * to it that no other branch shares go, and the unnamed versions on them.
 */
struct TrimPlan
{
    LogVersion keep;
    std::vector<int64_t> rows;           ///< the chain's rows that go, squashed or not
    std::vector<int64_t> versions;       ///< the versions evicted with them
    std::vector<LogTransaction> span;    ///< squashed into keep's row: the bridge
    int64_t from {0};                    ///< the bridge row's parent
    size_t removed {0};                  ///< after applyTrim: rows removed outright
    size_t squashed {0};                 ///< and rows folded into the bridge
};
/// What a trim of `branch` to `keep` takes; `bridge` asks for 27.71's.
/// Nothing is changed.
AppExport TrimPlan planTrim(TransactionStore& store, const LogBranch& branch,
                            const LogVersion& keep, bool bridge);
/// Carry `plan` out; `name` is the branch's, for the bridge row.
AppExport void applyTrim(TransactionStore& store, TrimPlan& plan, const std::string& name);

/** Test seams of the logs' workers (FreeCAD.transactionLogTestSeam()), for
 * what a test cannot otherwise make happen on time on every box. They do
 * nothing unless a test arms them, and they disarm when their count is used.
 *
 * A capture made to fail is a value the worker writes failing as a Save
 * that threw does: the value never reaches the log. A job made to throw is
 * a whole value job of the worker throwing before it writes anything, as a
 * store or disk error does. Either can be aimed at one value, by its key;
 * failed captures can let a number of the value's captures through first
 * (a commit writes a value twice: its op's before, then its after).
 *
 * A held worker runs no job until released: what is posted queues, as it
 * does behind a long write. A flush() that would wait for a held worker
 * releases it instead of waiting for ever, and is counted -- so a test asks
 * "did anything wait" without a timer. A sticky hold is not released by a
 * flush: a worker that cannot finish, for TransactionLog::flushLiveLogs()'s
 * limit.
 */
struct TransactionLogSeam
{
    bool held {false};
    bool sticky {false};
    int flushesWhileHeld {0};
    int failCapturesLeft {0};
    int skipCapturesLeft {0};
    int throwJobsLeft {0};
    /// The value the seams are aimed at (Property::getID()), 0 for any.
    int64_t failKey {0};
    /// The values a worker captured since the seams were armed, in order
    /// (at most 256), and the one each failure was taken by.
    std::vector<int64_t> capturedKeys;
    std::vector<int64_t> failedKeys;
};
/// Arm `count` failed captures and `throwJobs` thrown value jobs, for the
/// values whose key is `key` (Property::getID() of the live property, the key
/// a commit's value task carries), or for any value when `key` is 0; the
/// failed captures only after `skip` captures of it went through. Arming
/// clears capturedKeys and failedKeys.
AppExport void transactionLogSeamFailCaptures(int count, int64_t key = 0, int throwJobs = 0,
                                              int skip = 0);
/// Hold or let go every log's worker; `sticky`: a flush does not release it.
AppExport void transactionLogSeamHold(bool hold, bool sticky = false);
/// The seams as they stand; `reset` zeroes the count of flushes.
AppExport TransactionLogSeam transactionLogSeam(bool reset = false);

} // namespace App

#endif // APP_TRANSACTION_LOG_H
