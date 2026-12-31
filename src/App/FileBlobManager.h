/***************************************************************************
 *   Copyright (c) 2026 FreeCAD contributors                               *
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

#ifndef APP_FILEBLOBMANAGER_H
#define APP_FILEBLOBMANAGER_H

#include <chrono>
#include <condition_variable>
#include <functional>
#include <map>
#include <mutex>
#include <set>
#include <thread>
#include <unordered_map>
#include <unordered_set>

#include <Base/Persistence.h>

#include "FileBlob.h"

namespace Base
{
class FileWriter;
}

namespace App
{

class BlobArchive;
struct BlobRawMember;
class Document;
class FileHistory;
class Property;
class PropertyContainer;
class PropertyFileIncluded;

/// One line of the content index: what a file holds and who refers to it.
struct BlobIndexEntry
{
    std::string hash;
    std::vector<std::string> referrers;
};

/** Per-document store of the files referenced by PropertyFileIncluded.
 *
 * Ownership is deliberately per document rather than per application. A
 * document knows all of its own referrers, so its counts need no locking
 * against other processes -- which matters because documents are meant to move
 * into separate processes eventually. Cross-document de-duplication is a
 * separate, best-effort concern: losing it costs disk, never data.
 *
 * The manager is also the only file-channel consumer at save time. It writes
 * one archive entry per blob and properties serialize just the hash, which
 * sidesteps Base::Writer::addFile renaming colliding names and ZipReader
 * matching entries to consumers sequentially by name. It therefore owns the
 * names those entries go under, and an index recording them -- see
 * indexName() and noteReferenced().
 */
class AppExport FileBlobManager
{
public:
    /// The store of `history`'s directory (docs/TransactionLogJournal.md sec 27.7);
    /// null for the process-wide default, which lives in the temp directory.
    explicit FileBlobManager(FileHistory* history);
    ~FileBlobManager();

    FileBlobManager(const FileBlobManager&) = delete;
    FileBlobManager& operator=(const FileBlobManager&) = delete;

    /** Take a copy of an external file into the store.
     *
     * Returns a handle to the existing blob when the content is already
     * stored, whatever the referring properties call it, so importing the
     * same image twice costs one file on disk.
     *
     * The extension is the one the content should be stored under; null takes
     * the source file's own, which is right unless the caller is renaming it.
     */
    FileBlobHandle insertFile(const char* srcPath, const char* extension = nullptr);

    /** Adopt a file that is already inside the transient directory, moving it
     * to its place in the store. Used by the restore path, which streams
     * archive content to a staging path first.
     *
     * The extension is the one the content should be stored under. Null takes
     * the incoming file's own, which is right for a scratch file named after
     * what it holds and wrong for a staging path called "blob.part" -- so a
     * caller streaming into one passes what it knows, and an empty string
     * when it knows nothing.
     */
    FileBlobHandle adoptFile(const char* path, const char* extension = nullptr);

    /** Store bytes already held in memory, writing them only if the content
     * is new.
     *
     * The hash is of the bytes, so whether anything has to be written is known
     * before any file exists: content the store already holds costs no file
     * operation at all, and new content costs one write. This is the restore
     * path's route -- it reads an archive entry rather than staging it -- which
     * leaves adoptFile() to the callers that really do have a file to move.
     *
     * The extension is the one the content should be stored under; null or
     * empty stores it without one.
     */
    FileBlobHandle adoptBytes(const std::string& bytes, const char* extension = nullptr);

    /** As adoptBytes(), the content compressed in memory whatever its size: for
     * a save where there is no room for it in the transient directory. The
     * store writes it at the next batch it can. Throws where too much is held
     * so already.
     */
    FileBlobHandle holdBytes(const std::string& bytes, const char* extension = nullptr);

    /** `bytes`, the content of `blob`, whose file is lost or not the document's
     * to keep: a file of its own again, or held in memory where there is no
     * room for one. False where that is too much, and `blob` as it was.
     */
    bool putBack(const FileBlobHandle& blob, const std::string& bytes);
    /** A blob the store has, asked for by its content: with these bytes, where it
     * is read in place and another program changed its file. It holds them again
     * then, for whoever else has it. Not under _mutex.
     */
    FileBlobHandle whole(FileBlobHandle blob, const std::string& bytes,
                         const std::string& ext = {});

    /// Existing blob for a content hash, or null. Never creates.
    FileBlobHandle find(const std::string& hash) const;

    /// Every live blob, i.e. exactly the set a save must write.
    std::vector<FileBlobHandle> blobs() const;

    /// Transient directory of the owning document.
    std::string transientPath() const;

    /// Content hash of a file, or an empty string if it cannot be read.
    static std::string hashFile(const char* path);
    /// Content hash of bytes held in memory, spelled as hashFile() spells it,
    /// so a value computed here matches the blob the same bytes become.
    static std::string hashBytes(const std::string& bytes);

    /** Store for properties that have no owning document.
     *
     * Backed by the system temporary directory. Reference counting works the
     * same; only cross-document de-duplication is meaningless here.
     */
    static FileBlobManager& defaultManager();

    /** The store for a property of `container`: its document's, else the
     * one a capture on this thread names (a detached copy the transaction
     * log serialises, docs/TransactionLogJournal.md sec 27.37), else the default.
     */
    static FileBlobManager& managerFor(const PropertyContainer* container);

    /** Point a blob at a new location after its file has moved.
     *
     * Saving a document under a new name changes TransientDir, which leaves
     * every stored path stale. The content, and therefore the hash, is
     * unchanged, so only the path is updated.
     */
    void repath(const FileBlobHandle& blob, const std::string& path);

    /** Where a blob's file is now, after the transient directory has moved.
     *
     * The directory is renamed with its contents, so the file keeps the name
     * it was given -- only the directory leading to it is stale.
     */
    std::string relocatedPath(const FileBlobHandle& blob) const;

    /** Re-anchor every stored path after the transient directory has moved.
     *
     * The directory is renamed with its contents, so the content is still
     * there and still under its own hash -- only the recorded paths are stale.
     * Restoring an unpacked project hits this: the blobs are copied in before
     * Document.xml restores the Uid, which is what names the directory.
     */
    void relocate();

    /** Close the file handles of the pack store's segments.
     *
     * Must precede anything that renames or deletes the transient directory:
     * Windows refuses either while a file inside it is open. A segment opens
     * again on its next read.
     */
    void closeArchives();

    /** Write the content held in memory into segments.
     *
     * New content is batched (sec 15.7): compressed as it arrives, kept in
     * memory, and written one segment rewrite per batch -- here, at the end
     * of a save and of a restore, or when a segment's worth has gathered.
     * Every segment write is flushed to the disk, directory entry included,
     * before this returns. The segment written to drops its dead members on
     * the way; shrinking, deleting and merging the others is the
     * maintenance worker's.
     */
    void flush();

    /** Crash recovery: take over what a crashed session left in blobDir()
     * (docs/FileBlobsManager.md sec 15.8 and 15.11, docs/TransactionLogJournal.md
     * sec 25.2).
     *
     * Each segment number keeps its newest generation whose central
     * directory checks out; older generations, and a file cut short by the
     * crash, are deleted. A hash found in two segments belongs to the
     * higher number. Loose files are hashed. Nothing is live yet: what the
     * recovery restores asks recovered() for its content, and endRecovery()
     * lets the rest go. Returns the number of pieces of content found.
     */
    std::size_t recoverStore();
    /// A handle on content recoverStore() found; null when it has none.
    FileBlobHandle recovered(const std::string& hash);
    /// Done taking content back: loose files nobody took are deleted, and
    /// segments with nothing live are left to the maintenance worker.
    void endRecovery();

    /** Make the content of these blobs durable: in a segment on disk.
     *
     * The one ordering rule between the transaction log and this store
     * (sec 15.8): a blob's segment reaches the disk before any log row
     * naming the blob commits. One flush for however many blobs, and none
     * when all of them are there already.
     */
    void makeDurable(const std::vector<FileBlobHandle>& blobs);

    /** Hold off every segment write while this lives.
     *
     * For renaming the transient directory: Windows refuses while a file in
     * it is open, and a segment being written is. Take it after anything
     * that waits on a thread which may write here -- the transaction log's
     * worker makes blobs durable.
     */
    std::unique_lock<std::mutex> holdWrites();

    /// Stop the maintenance worker and close every segment: the transient
    /// directory is about to go.
    void shutdown();

    /// Staging path in the transient dir, for content whose hash is not known
    /// yet because it has still to be streamed in.
    std::string uniquePath(const std::string& name) const;

    /** @name Archive blob table (schema 5 and later)
     *
     * Blobs deliberately do not travel through Writer::addFile/writeFiles.
     * That channel matches entries to consumers by walking both lists forward
     * in step, so it can only carry content owned by exactly one property in
     * exactly one place; shared content cannot satisfy that ordering and was
     * silently dropped when it tried. The manager writes its own entries
     * instead, under "blobs/", directly behind Document.xml, and claims them
     * again on restore through Base::XMLReader's archive handler.
     */
    //@{
    /// Prefix of the archive entries holding stored content.
    static const char* archivePrefix();

    /** Name of the content index, inside the blob directory.
     *
     * The index binds a saved file's name to its content and to the referrers
     * that justify it. It is not load-bearing for a restore -- identity stays
     * the hash in Document.xml -- so a file written before it existed, or one
     * whose index a user deleted, still opens; it costs a one-time rename on
     * the next save. What the index buys is the *next* save: the name a file
     * already has, the proof that its content is unchanged, and the list of
     * names that may be pruned.
     */
    static const char* indexName();

    /** A save that rewrites only part of an archive (docs/TransactionLogJournal.md
     * sec 27.28, save to the log only): read one member of the zip archive
     * at `path`, decoded. False when there is no such member.
     */
    static bool readArchiveMember(const std::string& path, const std::string& name,
                                  std::string& bytes);
    /// The content of an entry as an archive has it; false where it is damaged
    static bool decodeEntry(const Base::StoredEntry& entry, std::string& bytes);
    /** Every blob member of the archive, by member name (without the
     * prefix): its hash and referrers as the archive's content index lists
     * them. A member the index does not list -- or every member, when there
     * is no index -- is decoded and hashed, and its referrers are left empty:
     * unknown. `hasIndex` says whether the archive has an index.
     */
    static std::map<std::string, BlobIndexEntry> archiveBlobIndex(const std::string& path,
                                                                  bool* hasIndex = nullptr);
    /// The content index of these entries, as a save writes it.
    static std::string indexText(const std::map<std::string, BlobIndexEntry>& entries);
    /// The referrer the document's own History property is listed under.
    static const std::string& historyReferrer();
    /** Write the archive at `path` again into `target`: every member copied
     * as it is stored, not decoded, except the ones `replace` names, written
     * with its bytes, and those `drop` names, left out; then `add` appended
     * -- each a blob of this store under its member name. Throws on failure.
     */
    void rewriteArchive(const std::string& path, const std::string& target,
                        const std::map<std::string, std::string>& replace,
                        const std::set<std::string>& drop,
                        const std::vector<std::pair<std::string, FileBlobHandle>>& add) const;

    /// Where a save puts the content the document refers to.
    enum class BlobFormat
    {
        /// Below schema 5: nothing, the properties carry their own copies.
        None,
        /// One archive entry per distinct content, named by hash.
        Entries,
        /// A base64 table inside Document.xml, ahead of the object data.
        InlineXml,
    };

    /** Start collecting the blobs a save actually references.
     *
     * The writer decides the format here, once, before anything referring to
     * the content has been written -- so every referrer serializes the same
     * way whatever the answer is, and only this manager has to care.
     */
    void beginSave(Base::Writer& writer);
    /** Which save this is, counted across the whole process.
     *
     * A consumer that has to build something once per save and throw it away
     * afterwards has no other way to tell one save from the next: there is no
     * end-of-save signal, and a document can be saved any number of times.
     * Comparing this against what it built for is what says the answer is
     * stale (docs/SharedShapeStorage.md sec 12.4).
     *
     * *** Counted globally, not per document, and that is load-bearing: a
     * closed document's address is handed straight back to the next one, so a
     * per-document count would let a new document's first save be mistaken
     * for a stale answer built for a dead one.
     */
    uint64_t saveGeneration() const;
    /// Format chosen for the save in progress.
    BlobFormat blobFormat() const;
    /// Whether this save writes a `<Blobs>` element, i.e. there is one to read.
    bool hasInlineBlobs() const;
    /** Record that the document being written refers to this blob.
     *
     * The referrer is what names the file the blob is saved to, so a caller
     * that knows which property it is walking should say so. Noting the same
     * blob again with a different referrer adds to the list rather than
     * replacing it: shared content is one file with several referrers.
     */
    void noteReferenced(const FileBlobHandle& blob, const BlobReferrer& referrer = {});

    /** Identify a referrer for naming.
     *
     * \a object supplies the id when the property's own container has none --
     * a view provider's properties are named after, and belong to the
     * generation of, the object it presents.
     */
    static BlobReferrer referrerOf(const Property* prop,
                                   const DocumentObject* object = nullptr);
    /** The hash of a file that is lost (Base::LostDocFile::name), whether it is
     * named by that alone or by that and an extension; empty for a file with
     * another name, which was no file of a store.
     */
    static std::string hashOfLostFile(const std::string& name);

    /** A file of this document that could not be read, and that a value still
     * names (Base::LostDocFile): the save in progress writes it as it was,
     * under the name it had, unless it has the content after all.
     */
    void noteUnread(const std::string& hash, std::shared_ptr<const Base::StoredEntry> stored,
                    const BlobReferrer& referrer);
    /** The content of this hash that the document read, for one that names it and
     * is no referrer the store serves. Null where it cannot be read, then `unread`
     * is what there is of it, or is not in the document: a file of a folder that
     * has the hash stays there.
     */
    FileBlobHandle contentNamed(const std::string& hash,
                                std::shared_ptr<const Base::StoredEntry>& unread);
    /** The contents that the index of a folder has as those of object `id`, and the
     * names it has them under, without `blobs/` and the extension: for one whose own
     * file, which names them, cannot be read.
     */
    std::vector<std::pair<FileBlobHandle, std::string>> contentsOf(const std::string& folder,
                                                                   long id);
    /// A blob's file as an archive has it; null when it cannot be read
    std::shared_ptr<const Base::StoredEntry> storedEntry(const FileBlobHandle& blob) const;
    /** Take back a reference noted for the save in progress.
     *
     * The collect pass runs before a single property has been written, so it
     * has to note every blob it can see. A property that then decides to
     * write itself out with no content -- the shape store below schema 5
     * (docs/SharedShapeStorage.md) -- says so here, or the archive carries
     * content nothing in the file refers to.
     */
    void dropReferenced(const FileBlobHandle& blob);
    /** Write one entry per collected blob.
     *
     * Must run while the writer is between entries and before anything
     * registers a file of its own, i.e. straight after Document.xml.
     */
    void writeBlobs(Base::Writer& writer);

    /** Write the collected content as a base64 table inside Document.xml.
     *
     * Must run at the head of the document element, ahead of everything that
     * can refer to it. A no-op unless the format is InlineXml.
     */
    void writeInlineBlobs(Base::Writer& writer);

    /// Read back a `<Blobs>` table, storing each entry under its own hash.
    void restoreInlineBlobs(Base::XMLReader& reader);

    /// Claim this document's blob entries out of the archive being read.
    void beginRestore(Base::XMLReader& reader);
    /** Every blob of the document archive at `archive` into this store,
     * with no document restored (docs/TransactionLogJournal.md sec 27.13): held,
     * and named as the archive named them, until endRestore().
     */
    bool splitArchive(const std::string& archive);
    /** Content taken in from here, and an archive written, carry deflate
     * at its fastest level instead of zstd (docs/TransactionLogJournal.md sec 38.10):
     * any zip tool extracts it, and the folder extracted opens as the
     * document. The document's `BlobCompression`, set before each save and
     * after each restore.
     */
    void setDeflate(bool on);
    bool deflates() const;
    /** What each object refers to in the save in progress, by its id: the
     * hash and the referrer's name of every blob it noted, sorted. An object
     * whose list is what it was at the last save names the same files
     * (docs/TransactionLogJournal.md sec 38.12).
     */
    std::map<long, std::vector<std::string>> referencesByObject() const;
    /** The blobs each object's properties were handed by the restores
     * since the last call, by id, as referencesByObject() lists them (hash,
     * then `Object.Property`), sorted; and the lists taken away. What an
     * open of a folder read, for its first save to compare with
     * (docs/TransactionLogJournal.md sec 38.14).
     */
    std::map<long, std::vector<std::string>> takeRestoredReferences();
    /** @name Blobs read where they are (docs/TransactionLogJournal.md sec 38.9)
     *
     * A document saved as a folder keeps its blobs as files under `blobs/`.
     * Its open reads them there, named by the hash the folder's index gives
     * them, instead of copying each into the store: inPlace() blobs. A
     * blob made since is the store's own, as before. A save of the folder
     * never puts other bytes under a name a blob is read from: this process
     * copies such a file in first (copyIn()), and while another process has
     * the folder open the save leaves every name it found alone.
     */
    //@{
    /// The next restore of the folder `dir` (its canonical path) reads its
    /// blobs in place; empty: copied, as from anywhere else.
    void readInPlace(const std::string& dir);
    /// Every blob read in place from the file `path` copied in: a save is
    /// about to replace or remove it.
    void copyIn(const std::string& path);
    /** The document's file is `folder` now, empty for an archive: a blob
     * read in place from another folder is pointed at the file of the same
     * content there, or copied in where it has none.
     */
    void settleInPlace(const std::string& folder);
    /// The file `path` as a blob read where it is, for an archive to take in;
    /// null where it cannot be read.
    FileBlobHandle blobInPlace(const std::string& path);
    /// How many live blobs are read in place.
    size_t inPlaceCount() const;
    /// Every blob of the folder `folder` read in place and held as a
    /// restore holds what it reads, until endRestore(): what a recovery of
    /// the folder's document takes its saved blobs from.
    void holdFolderBlobs(const std::string& folder);
    /** @name A file read in place that another program changed
     *
     * docs/TransactionLogJournal.md sec 38.24. What the document has there now is
     * an edit made outside: the value takes it, under its own hash. What is
     * older is no longer to be had, and nothing is given in its place.
     */
    //@{
    /** The present value's file as it is now: `blob` where it holds its
     * content, else a blob of what is there, null where there is none. Said
     * once a file. `quietly`: the property cannot announce the change, as it is
     * only being read in; the document is told soon.
     */
    FileBlobHandle nowInPlace(const FileBlobHandle& blob, bool quietly = false);
    /** What an undo, or a copy, puts back of `blob`: itself; or, where its
     * file was changed, null for an older value, which is said, and
     * nowInPlace() for a present one.
     */
    FileBlobHandle putBackOf(const FileBlobHandle& blob, const PropertyContainer* container);
    /// The name of its file in the folder and what became of it, for a blob
    /// that does not hold(); what to do about it with `advice`.
    static std::string changedText(const FileBlob& blob, bool advice);
    /// "'blobs/<name>' cannot be read now", and what to do. In English, as
    /// changedText(): both can become an object's error, which is kept and
    /// compared (register 1472)
    static std::string refusedText(const FileBlob& blob);
    /// The same of a save that it stops, in the user's language
    static std::string notSavedText(const FileBlob& blob);
    /// Noticed at a read or a path given: the documents of the file take the
    /// edit once the event loop turns; without one, their next save does.
    void changedOutside();
    /// The pass of a save over all that holds blobs, for either use of it:
    /// the property notes what it holds, or takes the edits made outside.
    void visit(BlobReferrerProperty& referrer, const DocumentObject* object);
    /// Whether the save in progress could not take them: the document was in
    /// the middle of something
    void setPassedOver(bool on) { _passedOver = on; }
    /** Such a save is refused, before it writes anything, where a present value's
     * file was changed: what it is now is in no value yet, and what it was is not
     * to be had. After collectFileBlobs().
     */
    void checkTaken();
    /** A recompute follows the pass: what a value lacks since it was taken marks
     * its object, and is not spoken of yet, as the recompute may bring it.
     */
    void setRecomputeFollows(bool on) { _recomputeFollows = on; }
    bool recomputeFollows() const { return _recomputeFollows; }
    /// Whether a changed file was met since the last pass, one that was not made
    /// for a step being open included
    bool isPassDue() const { return _outsidePosted || _takenAtOpen; }
    /** All there is of that for the save in progress, after collectFileBlobs().
     * `folder`: the one it writes, whose own files stay where they are; empty for
     * an archive. `leaveOut`: they go from what it saves, which names them still.
     */
    FilesNotRead findNotRead(const std::string& folder, bool leaveOut);
    /** The save in progress takes no file of the folder away: a value in it could not
     * be read, and may need more of them than its own.
     */
    void keepAll();
    /// The save that went without them is over
    void clearLeftOut();
    /// The same for content that a value names and has not, where the document was
    /// read with bytes that are not it: they are kept as they are
    void noteUnread(const std::string& hash, const BlobReferrer& referrer);
    /// Whether the save in progress goes without this content (findNotRead())
    bool isLeftOut(const FileBlobHandle& blob) const;
    /// Those passes, from here on, take the edits
    void takeOutsideEdits(bool on);
    bool takingOutsideEdits() const { return _taking; }
    /// They could not be taken now: the next look at such a file asks again
    void lookAgain() { _outsidePosted = false; }
    /// Whether an edit was taken since the last call that no property could
    /// announce, as the document was being opened
    bool takenAtOpen();
    //@}
    //@}
    /** Note that a property refers to this content.
     *
     * The property is handed its blob as soon as the content is available:
     * immediately when it has already been read (a view property restored
     * from a replayed string while the archive is still open), otherwise at
     * dispatchPending() once the entries have been drained.
     *
     * Arriving after endRestore() is an error, not a wait: nothing dispatches
     * any more and the property would be left empty in silence. It is logged.
     * A tier that restores that late has to be restored inside the load --
     * which is why Gui::Document refuses to park a view provider whose record
     * names a blob.
     */
    void addPendingReferrer(const std::string& hash, BlobReferrerProperty* prop);
    /// Withdraw a referrer that died before it could be served.
    void removePendingReferrer(BlobReferrerProperty* prop);
    /// Hand every waiting referrer its blob.
    void dispatchPending();
    /** Where a restore asks for content it was not given, by hash, before a
     * property is left without it: the log a version is read from. It has the
     * content under whatever it was first stored as (register 1280).
     */
    void setSource(std::function<FileBlobHandle(const std::string& hash)> source);
    /** The file a crashed session had open, till endRecovery(): asked for what
     * neither its store nor its log has, by the recovery and by the restore in
     * it, after setSource(). The log does not have what could not be read of
     * the file, for one. Content that is whole there is taken; of any other
     * the bytes are kept for the saves, as from an open (register 1492). The
     * file's index says what is whose, and only what has the hash is taken.
     * For the thread that restores, as setSource(); the file is open for a
     * look alone.
     */
    void setOriginal(const std::string& archive);
    FileBlobHandle fromOriginal(const std::string& hash);
    /// Whether another program held that file when it was last asked: what it has may
    /// be had a moment later
    bool isOriginalHeld() const;
    /** Which content the restores since the last call left properties
     * without, and which properties: by hash, each as Object.Property. One
     * that had something to stand in for it is not listed
     * (BlobReferrerProperty::blobUnavailable()).
     *
     * What a worker says of its copy of a document: what it makes from a
     * property left with nothing is not what the document would give.
     */
    std::map<std::string, std::vector<std::string>> takeUnserved();
    /** Drop the manager's own hold on restored content.
     *
     * Restored blobs are held from the moment they are read until the last
     * point a referrer can appear -- which is after the finish-restore signal,
     * because that is when embedded view documents are replayed. What is still
     * held then is content no property claimed, and it goes.
     *
     * This is also the deadline every restoring tier answers to: anything
     * still to be restored after it cannot be served, so it must not be
     * deferred past it.
     *
     * @param keepUnclaimed: keep what is unclaimed instead, until the next
     * restore. A partially loaded document needs it: a shape it restored may
     * borrow sub-shapes from the file of an object it did not restore
     * (docs/SharedShapeStorage.md sec 11.6), and that file is read when the
     * shape is, after this.
     */
    void endRestore(bool keepUnclaimed = false);
    //@}

    /// Directory holding the stored files, created on demand.
    std::string blobDir() const;

    /// A free path in the store for content that is about to be stored there.
    std::string newBlobPath(const char* extension) const;

    /// The collected save set in hash order, so a document always writes the
    /// same file for the same content. Read by the save itself and by the
    /// transaction log's version manifest (docs/TransactionLogJournal.md 16.3).
    std::vector<FileBlobHandle> collected() const;

    /** The collected save set with the names a save gives it, in name order.
     *
     * The names planSave() derives from the referrers -- `Box.Shape.brp` --
     * as an archive would carry them. The transaction log keys a version's
     * blobs by these (docs/TransactionLogJournal.md sec 23.16): the same property's
     * file has the same name in the next version, which is what pairs the
     * old content with the new for a delta.
     */
    std::vector<std::pair<std::string, FileBlobHandle>> collectedEntries() const;
    /** The same, less the content only the document's own History property
     * refers to -- its database and the blobs it keeps (docs/TransactionLogJournal.md
     * sec 27.29): what a version of the document holds. A version holding
     * them would keep the history of its time in every later history.
     */
    std::vector<std::pair<std::string, FileBlobHandle>> versionEntries() const;

    /** Every live blob with the name the restore read it under, in hash order.
     *
     * The entry name inside `blobs/` for content an archive or a directory
     * carried; content that arrived without one (the inline table) is named
     * by its hash and extension. What a history started from a file keys its
     * first version's blobs by, the same names collectedEntries() gives a
     * save of it.
     */
    std::vector<std::pair<std::string, FileBlobHandle>> restoredEntries() const;

    /// Finds the files a stored file reads, from its bytes; see FileBlob::sources().
    using SourceReader = std::vector<std::string> (*)(const std::string& bytes);
    /// Register the reader for content stored under `ext` (no dot). The
    /// module owning the format does this once, at load.
    static void registerSourceReader(const char* ext, SourceReader reader);

    /** @name Neutral names in the transient directory (docs/HandsOnQueue.md
     * entry 206)
     *
     * Every file a store writes under the transient directory ends in
     * ".blob": `<uuid>.<ext>.blob`, and a checkout's `<name>.blob`. A close
     * deletes the directory, and a file deleted with an image or document
     * extension is what a ransomware heuristic guards -- the user's
     * company's Apex ended the program over a `.png`. The type stays in the
     * name before the suffix and in the blob's own record; nothing reads it
     * off the path's last extension any more.
     */
    //@{
    /// The suffix every file a store writes carries, with the dot.
    static const char* neutralSuffix()
    {
        return ".blob";
    }
    /// `name` as written under the transient directory: name + ".blob".
    static std::string neutralName(const std::string& name);
    /** The extension content at `path` is stored under, without the dot:
     * "png" for `<uuid>.png.blob` and for an old-style `<uuid>.png` alike,
     * empty for none. For any path: a file not of a store answers with its
     * own extension.
     */
    static std::string storedExtension(const std::string& path);
    //@}

private:
    friend class FileBlob;
    /// One file a save is about to write: the name it goes under, the content
    /// it holds and the referrer tokens that justify the name.
    struct SaveEntry
    {
        std::string name;
        FileBlobHandle blob;
        std::vector<std::string> referrers;
    };

    /** Decide what every collected blob is called, in name order.
     *
     * \a previous is the index the target directory already holds, which
     * pins names that are still current -- see the implementation for why a
     * name has to be pinned rather than simply re-derived.
     */
    std::vector<SaveEntry> planSave(const std::map<std::string, BlobIndexEntry>& previous,
                                    const std::set<std::string>& avoid = {}) const;
    /// Parse a content index, or nothing if it is absent or unreadable.
    /// `refused`: it is there, and cannot be read now
    static std::map<std::string, BlobIndexEntry> readIndex(const std::string& path,
                                                           bool* refused = nullptr);
    static std::map<std::string, BlobIndexEntry> readIndex(std::istream& from,
                                                           const std::string& name);
    /// One line of the content index.
    static void writeIndexLine(std::ostream& str, const std::string& name,
                               const std::string& hash,
                               const std::vector<std::string>& referrers);
    /// Write the content index as the first entry of the blob directory.
    /// `carried`: files the save leaves in place and still lists (sec 38.9).
    static void writeIndex(Base::Writer& writer, const std::vector<SaveEntry>& entries,
                           const std::map<std::string, BlobIndexEntry>& carried = {});
    /** The files of the blob directory `dir` this save does not write: what
     * the previous index listed, and files named by their content hash (a
     * save from before the index); never what a user put there. None while
     * another process has the folder open (`alone` false), which may read
     * them where they are (sec 38.9). The save removes them through the
     * writer: a staged save once it is in.
     */
    std::vector<std::string> pruned(const std::string& dir,
                                           const std::map<std::string, BlobIndexEntry>& previous,
                                           const std::set<std::string>& kept, bool alone);
    /// Copy in the blobs read in place from `dir` + each of `names`.
    void copyInNames(const std::string& dir, const std::vector<std::string>& names);
    /// Called from ~FileBlob: drop the map entry and unlink the file.
    void release(FileBlob* blob);
    /// Stream one archive entry into the store, keyed by what it contains.
    /// The entry name is trusted for nothing but the extension.
    void readBlobEntry(const std::string& name, Base::Reader& entry);
    /// Take copies of the content of an unpacked project's blob directory,
    /// or with `inPlace` read it where it is (sec 38.9).
    void restoreFromDirectory(const std::string& dir, bool inPlace = false);
    /// A blob of the file `path`, read where it is (sec 38.9); a live blob
    /// of the content is shared instead.
    FileBlobHandle adoptInPlace(const std::string& path, const std::string& hash, uint64_t size);
    /// Keep restored content alive until its referrers have been served.
    void hold(FileBlobHandle blob);
    /// Remember the entry name restored content arrived under, see
    /// restoredEntries(). `name` may carry the `blobs/` prefix.
    void nameRestored(const FileBlobHandle& blob, const std::string& name);
    FileBlobHandle make(const std::string& hash, const std::string& path, uint64_t size);
    /** Split a zip document's blob entries into the pack store (sec 15.10).
     *
     * False leaves the entries to the archive handler, one at a time.
     */
    bool restoreFromArchive(const std::string& archive);
    /// Write content to a new read-only file in the store and return its path.
    std::string writeNewFile(const std::string& bytes, const char* extension) const;
    /// Give a packed blob its own file, see FileBlob::path().
    void materialize(const FileBlob& blob);
    /// The segment files something still refers to.
    std::vector<std::shared_ptr<BlobArchive>> liveArchives() const;

    /// @name The pack store (docs/FileBlobsManager.md sec 15.7-15.10)
    //@{
    struct Segment;
    /// Whether this store packs its content: a document's, with the switch on.
    bool packStore() const;
    /// Segment cap, and the member size above which content stays a file.
    uint64_t segmentCap() const;
    uint64_t memberCap() const;
    /// How full the segment new content is added to may be before a batch
    /// starts another (BlobAppendSize, sec 37.4 P8 of docs/TransactionLogJournal.md).
    uint64_t appendCap() const;
    /// Take a compressed member in memory for the next batch, and the blob.
    /// Called with the lock held.
    FileBlobHandle makePacked(const std::string& hash, uint64_t size, const std::string& ext,
                              std::shared_ptr<const BlobRawMember> member, int segment);
    /// The member holding a packed blob's content, compressed: from memory,
    /// or read out of its segment. Null when it cannot be had.
    std::shared_ptr<const BlobRawMember> readMember(const FileBlob& blob) const;
    /// A packed blob's content, decoded.
    bool readPacked(const FileBlob& blob, std::string& bytes) const;
    /// The live segment a logical one ended up in. Lock held.
    int resolveSegment(int number) const;
    /// Whether a live blob holds this content. Lock held.
    bool isLive(const std::string& hash) const;
    /// A segment number never used in this store. Lock held.
    int newSegmentNumber();
    /** Write segment \a number's next generation: \a copies, each a member
     * of a live segment by (segment, hash), copied raw, then \a added.
     * Installs it; retires its old generation and any other segment copied
     * from, which is then a merge. _writeMutex held, the lock not.
     */
    void writeGeneration(int number, const std::vector<std::pair<int, std::string>>& copies,
                         const std::vector<std::shared_ptr<const BlobRawMember>>& added);
    /// Write what is in memory into segments. _writeMutex held.
    void flushLocked();
    /// Whether `size` more of compressed content may be held in memory for
    /// want of room on the disk
    bool mayHold(std::size_t size) const;
    /// Content for the next batch written; _mutex held
    void noteUnflushed(const std::string& hash, std::shared_ptr<const BlobRawMember> member);
    /// adoptBytes() with the hash known, and the member when the caller has
    /// it compressed already -- the split on open copies it raw.
    FileBlobHandle adoptMember(const std::string& hash, const std::string& bytes,
                               std::shared_ptr<BlobRawMember> member, const char* extension,
                               bool inMemory = false);
    /// Repack, delete and merge segments by what is live (sec 15.7-15.8).
    /// _writeMutex held.
    void maintain();
    /// Wake the maintenance worker: a segment member died. Any lock but
    /// _workerMutex may be held.
    void scheduleMaintenance();
    void workerLoop();
    void stopWorker();
    //@}

    FileHistory* _history {nullptr};
    /// The folder whose next restore reads its blobs in place (sec 38.9).
    std::string _inPlaceDir;
    /// Files another program changed that were spoken of, by their paths and
    /// what they were found to be; under _mutex
    std::set<std::string> _saidOutside;
    /** The files of the folder that nobody could tell the content of as it was
     * opened: another program had them, and the index (register 1586). A value that
     * is not found meanwhile is not missing, it may be in one of these.
     */
    struct Untold
    {
        std::string dir;              ///< `blobs/` of the folder, canonical, with no slash
        std::set<std::string> names;  ///< those not told yet
    };
    Untold _untold;   ///< under _mutex
    std::chrono::steady_clock::time_point _untoldTried;   ///< all of them, under _mutex
    /// Looks at them again. True when there are none left
    bool readUntold();
    /// What may be in one of them, for a value whose content nobody has: a blob that
    /// cannot be read now. Null where there are none, or that has been found since
    FileBlobHandle untold(const std::string& hash);
    /// Whether a blob was found to be in none of the files, and its values have not
    /// been told yet
    std::atomic<bool> _someNowhere {false};
    bool _givingUp {false};   ///< this pass over the values tells them
    /// Tells `referrer` of those among the blobs it holds, as dispatchPending() tells
    /// of what the document has not: a stand-in, or it is lost
    void giveUpNowhere(BlobReferrerProperty& referrer);
    /// The files of the folder no save of this session takes away, by name: those
    /// it could not read at the open; and by its hash what a value was told is lost
    std::set<std::string> _staying;
    std::set<std::string> _lostHashes;
    void noteLost(const std::string& hash);
    bool stays(const std::string& name, const std::string& hash) const;
    /// The name in the folder `blob` is spoken of by
    static std::string nameInFolder(const FileBlob& blob);
    /// The files read in place that were met changed, by their paths: a save
    /// does not take the index's word for them; under _mutex
    std::set<std::string> _changedFiles;
    void noteChangedFile(const FileBlobHandle& blob);
    std::atomic<bool> _outsidePosted {false};
    std::atomic<bool> _takenAtOpen {false};
    bool _taking {false};
    bool _passedOver {false};
    bool _recomputeFollows {false};
    /// Files the pass met that were changed and could not be read, by their paths
    std::set<std::string> _refusedPaths;
    /// What the save in progress goes without, by its hash; under _mutex
    std::set<std::string> _leftOut;
    std::atomic<bool> _keepAll {false};
    /// nowInPlace() gave a value something else than it had
    std::atomic<bool> _took {false};
    /// Before a save writes: what it would write of files read in place that
    /// do not hold their content goes from what it saves. That is said; once a
    /// file for those in `own`, the folder's `blobs/` it saves to, if any.
    void dropChanged(const std::string& own);
    bool sayOnce(const std::string& key);
    /// Whether anything was said of this file
    bool wasSaid(const std::string& path);
    mutable std::mutex _mutex;
    /// Format the save in progress writes its content in, see beginSave().
    BlobFormat _format {BlobFormat::None};
    /// Which save is in progress, see saveGeneration().
    uint64_t _generation {0};
    /// Blobs this save references, keyed by hash.
    mutable std::unordered_map<std::string, FileBlobHandle> _saveSet;
    /// Who refers to each of them, which is what names the file it goes to.
    std::unordered_map<std::string, std::vector<BlobReferrer>> _saveRefs;
    /// takeRestoredReferences(), under _mutex.
    std::map<long, std::vector<std::string>> _restoredRefs;
    void noteRestored(BlobReferrerProperty* referrer, const FileBlobHandle& blob);
    /// A file that could not be read, by the hash it should have
    struct Unread
    {
        std::string name;
        std::shared_ptr<const Base::StoredEntry> stored;
        std::vector<std::string> referrers;
    };
    /// Those the last restore found; kept, for the names they had
    std::map<std::string, Unread> _unread;
    /// Those the save in progress is told of, noteUnread()
    std::map<std::string, Unread> _saveUnread;
    /// What a referrer to a hash this has not is told
    Base::LostDocFile lostFile(const std::string& hash) const;
    /// Remembers the entry `name`, whose content is not the `hash` it should be
    void unreadRestored(const std::string& name, const std::string& hash,
                        std::shared_ptr<const Base::StoredEntry> stored);
    /// setSource(), used by the thread that restores
    std::function<FileBlobHandle(const std::string&)> _source;
    /// setOriginal(): opened as it is first asked, and what its index says
    struct Original
    {
        std::string path;
        bool looked {false};
        /// Another program had it the last time it was asked
        bool held {false};
        std::shared_ptr<BlobArchive> archive;
        /// Its entries by the hash each should have
        std::map<std::string, std::size_t> entries;
    };
    std::unique_ptr<Original> _original;
    /// takeUnserved(), under _mutex.
    std::map<std::string, std::vector<std::string>> _unserved;
    /// What each of them is, for the ones nothing gets to name: the
    /// extension of the first referrer that offered one. A file named by
    /// its hash still has to say what it holds -- a stored environment
    /// image that came back as a nameless blob was read by whoever
    /// looked at its extension as not being a Radiance picture.
    std::unordered_map<std::string, std::string> _saveExts;
    /// Properties waiting for content that is still to be read.
    std::vector<std::pair<std::string, BlobReferrerProperty*>> _pending;
    /// Whether endRestore() has run, i.e. whether a referrer turning up now
    /// can still be served. See addPendingReferrer().
    bool _restoreClosed {false};
    /// Keeps restored content alive until every referrer has been served.
    std::unordered_map<std::string, FileBlobHandle> _restoreHold;
    /// What a partial restore left unclaimed, see endRestore()
    std::unordered_map<std::string, FileBlobHandle> _keptUnclaimed;
    /// The entry name each piece of content was last restored under, by hash.
    std::unordered_map<std::string, std::string> _restoreNames;
    std::unordered_map<std::string, std::weak_ptr<FileBlob>> _blobs;
    /// Every segment file opened, for closeArchives() and relocate().
    std::vector<std::weak_ptr<BlobArchive>> _archives;

    /// Live segments by number, see Segment.
    std::map<int, std::shared_ptr<Segment>> _segments;
    /// Segments a merge emptied -> the segment it wrote them to (sec 15.8).
    std::unordered_map<int, int> _redirect;
    /// Which segment holds a member for this content, live or dead: a hash
    /// the store has on disk costs no write when it is wanted again.
    std::unordered_map<std::string, int> _where;
    /// Members not yet in a segment, by hash: the batch being gathered.
    std::unordered_map<std::string, std::shared_ptr<const BlobRawMember>> _unflushed;
    uint64_t _unflushedBytes {0};
    /// The next segment number, 0 until the directory has been looked at.
    int _nextSegment {0};
    /// Loose files recoverStore() found and nothing has taken yet:
    /// hash -> (path, size).
    std::unordered_map<std::string, std::pair<std::string, uint64_t>> _recoveredLoose;
    /// The segment new content goes into while it has room.
    int _appendSegment {0};
    /// Serialises segment writes; taken before _mutex, never inside it.
    std::mutex _writeMutex;
    /// Serialises materialize(), which reads under neither lock.
    mutable std::mutex _materializeMutex;
    /// The maintenance worker (sec 15.2: never the GUI's thread), started
    /// the first time a segment member dies.
    std::thread _worker;
    std::mutex _workerMutex;
    std::condition_variable _wake;
    bool _maintenanceDue {false};
    bool _workerStop {false};
    /// Saves writing blobs now: the worker waits for them (sec 15.8).
    std::atomic<int> _saving {0};
    /// setDeflate().
    std::atomic<bool> _deflate {false};
};

}  // namespace App

#endif  // APP_FILEBLOBMANAGER_H
