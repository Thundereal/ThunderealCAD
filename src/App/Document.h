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

#ifndef APP_DOCUMENT_H
#define APP_DOCUMENT_H

#include <CXX/Objects.hxx>
#include <Base/Observer.h>
#include <Base/Persistence.h>
#include <Base/Type.h>
#include <Base/Handle.h>

#include "PropertyContainer.h"
#include "PropertyLinks.h"
#include "PropertyStandard.h"
#include "PropertyFile.h"

#include <functional>
#include <memory>
#include <map>
#include <type_traits>
#include <vector>
#include <QString>

class QByteArray;

namespace Base {
    class Writer;
    class FileWriter;
}

namespace App
{
    class TransactionalObject;
    struct Actor;
    class DocumentObject;
    class DocumentObjectExecReturn;
    class Document;
    class DocumentPy; // the python document class
    class Application;
    class FileBlobManager;
    struct FilesNotRead;
    class FileHistory;
    class PropertyXLink;
    class TransactionLogCore;
    struct LogVersion;
    class TransactionLog;
    struct LogBranch;
    class Transaction;
    class StringHasher;
    using StringHasherRef = Base::Reference<StringHasher>;
}

namespace App
{

/** While one is open in this thread (docs/TransactionLogJournal.md sec 35 L6, Q3):
 * a merge writes its row where it could take the other branch's rows as
 * they are, and a merge or a restore of a version opens its transaction
 * under the application's active one -- so a set's merge is one undo step
 * across its documents.
 */
class AppExport SetMergeScope
{
public:
    SetMergeScope();
    ~SetMergeScope();
    SetMergeScope(const SetMergeScope&) = delete;
    SetMergeScope& operator=(const SetMergeScope&) = delete;
    static bool active();
};

/** While one is open in this thread (docs/TransactionLogJournal.md sec 35 Q9): an
 * import's record names the set it is of -- its id and name -- so a part
 * file knows its branch is a set's.
 */
class AppExport ImportSetRecord
{
public:
    ImportSetRecord(std::string id, std::string name);
    ~ImportSetRecord();
    ImportSetRecord(const ImportSetRecord&) = delete;
    ImportSetRecord& operator=(const ImportSetRecord&) = delete;
    /// The innermost one open; null when none is.
    static const ImportSetRecord* current();
    const std::string id;
    const std::string name;

private:
    ImportSetRecord* _outer;
};

struct CapturedValue;

/** An object, or a property of one, that a restore to a version could not
 * take back (Document::restoreVersion(), register 1282), or that the document's
 * file has not or cannot be read for (Document::lostValues())
 */
struct NotRestored
{
    long id {0};           ///< the object's; 0 for the document's own property
    std::string object;    ///< its name
    std::string label;     ///< its label, where the document has it
    std::string property;  ///< empty for the object itself
    bool view {false};     ///< the property is its view provider's
    bool link {false};     ///< a link that did not find what it names, and names it still
    bool kept {false};     ///< a save writes what the file has of it, not what is there now
    bool part {false};     ///< some of the value was read, and is there
    std::string why;
};

/// A step an undo or a redo of a view lists: its id, its name and the group
/// of an edit's steps it is one of, 0 for none (docs/MultiViewEdit.md sec
/// 12.11)
struct UndoStep
{
    int id {0};
    std::string name;
    int64_t group {0};
    /// Whose step it is when not the one asking's: the user's name; empty
    /// for one's own
    std::string author {};
    /// And that user, null for the desktop's (when \a author is set)
    std::shared_ptr<const Actor> authorActor {};
    /// What a write outside any step after this one changed, where that
    /// write stands in an undo's way (Document::stepsInTheWay(), register
    /// 445): one per object and property, with the object's name and the
    /// property's
    struct Change
    {
        /// In the user's words, as Python's getStepsInTheWay() gives it:
        /// "<property> of <Label>" with the property's name split at its
        /// capitals (App cannot strip a group's prefix as the property
        /// editor does: the box and a served client name it by the
        /// editor's naming, from \a named), a known internal property by
        /// what it is for, any other hidden one "a hidden setting of
        /// <Label>"
        std::string text;
        std::string object;
        std::string property;
        /// "obj", or "view" for a property of the object's view
        std::string kind;
        /// The object's Label
        std::string label;
        /// Whether \a text names the property, "<property> of <Label>",
        /// and with " (display)" when \a display
        bool named {false};
        bool display {false};
    };
    std::vector<Change> changed {};
    /// Whether the step itself stands in the way, and not only what was
    /// written after it outside any step (Document::stepsInTheWay())
    bool itself {true};
    /// The row the transaction log wrote for it last, 0 for none: the step's
    /// own, or that of the redo which made it again, of the undo which took
    /// it back (register 1385)
    int64_t logSeq {0};
};

/// The document class
class AppExport Document : public App::PropertyContainer
{
    PROPERTY_HEADER_WITH_OVERRIDE(App::Document);

public:
    enum Status {
        SkipRecompute = 0,
        KeepTrailingDigits = 1,
        Closable = 2,
        Restoring = 3,
        Recomputing = 4,
        PartialRestore = 5,
        Importing = 6,
        PartialDoc = 7,
        AllowPartialRecompute = 8, // allow recomputing editing object if SkipRecompute is set
        TempDoc = 9, // Mark as temporary document without prompt for save
        RestoreError = 10,
        LinkStampChanged = 11, // Indicates during restore time if any linked document's time stamp has changed
        IgnoreErrorOnRecompute = 12, // Don't report errors if the recompute failed
        RecomputeOnRestore = 13, // Mark pending recompute on restore for migration purpose
        LiveImport = 14, // A progressive import is filling the document while the GUI
                         // stays interactive; doc-mutating commands are gated meanwhile
        RestoreDrain = 15, // View-side catch-up on a finished restore: the work runs in
                           // full, but nothing it does may modify the document.
                           // See RestoreDrainGuard.
        Initializing = 16, // Being constructed by Application::newDocument: the
                           // writes that set it up open no implicit transaction
        VersionDoc = 17, // A version of a file opened as a document of its own
                         // (docs/TransactionLogJournal.md sec 27.7): read-only as a
                         // partial document is -- save refuses it
        FrozenVersion = 18, // The instance of a version that pins show
                            // (docs/TransactionLogJournal.md sec 27.22): every
                            // change to its data is refused
        OpenedForPin = 19, // Opened because a link pinned it, not by hand:
                           // offered for closing when its pins go (sec 27.30)
        LiveLoad = 20, // The LiveImport a document carries is the GUI's claim on a
                       // load it is finishing (Gui::Application::refreshLiveLoad):
                       // commands are gated as for an import, but no importer is
                       // writing, so a label set meanwhile is made unique as usual
        RecordedImport = 21, // An import fills the document in under Restoring: what it
                             // writes is recorded as any edit is, in a step and in the
                             // log. A document read from its own file is not (1485).
    };

    /** @name Properties */
    //@{
    /// holds the long name of the document (utf-8 coded)
    PropertyString Label;
    /// full qualified (with path) file name (utf-8 coded)
    PropertyString FileName;
    /// creators name (utf-8)
    PropertyString CreatedBy;
    PropertyString CreationDate;
    /// user last modified the document
    PropertyString LastModifiedBy;
    PropertyString LastModifiedDate;
    /// company name UTF8(optional)
    PropertyString Company;
    /// Unit System
    PropertyEnumeration UnitSystem;
    /// long comment or description (UTF8 with line breaks)
    PropertyString Comment;
    /// Id e.g. Part number
    PropertyString Id;
    /// unique identifier of the document
    PropertyUUID Uid;
    /// Full name of the licence e.g. "Creative Commons Attribution". See https://spdx.org/licenses/
    App::PropertyString License;
    /// License description/contract URL
    App::PropertyString LicenseURL;
    /// Meta descriptions
    App::PropertyMap Meta;
    /// Material descriptions, used and defined in the Material module.
    App::PropertyMap Material;
    /** The library paths the document's links use (docs/LibraryPaths.md
     * 3.2): name -> the folder, as it was where the document was last saved.
     * An edit is a remap: the links using the name resolve again.
     */
    App::PropertyMap LibraryPaths;
    /// read-only name of the temp dir created when the document is opened
    PropertyString TransientDir;
    /// Tip object of the document (if any)
    PropertyLink Tip;
    /// Tip object of the document (if any)
    PropertyString TipName;
    /// Whether to show hidden items in TreeView
    PropertyBool ShowHidden;
    /// Whether to use hasher on topological naming
    PropertyBool UseHasher;
    /// Level of preference to save content inside XML
    PropertyInteger ForceXML;
    /// Whether to split object content into separated XML files
    PropertyBool SplitXML;
    /** How the content a file carries is compressed (docs/TransactionLogJournal.md
     * sec 38.10): Zstd, or Deflate, which any zip tool extracts so that the
     * extracted folder opens as the document.
     */
    PropertyEnumeration BlobCompression;
    /// Prefer binary format when saving
    PropertyBool PreferBinary;
    /** Document schema version to write.
     *
     * Restoring understands every version this build knows; writing is only
     * possible for the versions the writer can still produce, which is what
     * getWritableSchemaVersions() lists. Lower it to keep a document readable
     * by an older FreeCAD, at the cost of whatever the newer versions added.
     *
     * A new document starts at the current version -- this fork's format.
     * One restored from a file starts at the version that file was written
     * in, so opening an older document does not convert it.
     */
    PropertyIntegerConstraint SaveSchemaVersion;
    /// Specify user defined thumbnail
    PropertyFile ThumbnailFile;
    /// Indicate whether to auto update thumbnail on saving document
    PropertyBool SaveThumbnail;
    /// Whether \a prop says where the document lives: its FileName, its
    /// TransientDir, or the Uid that folder is named by. The program's to
    /// say, never a value's a file brings (register 1349)
    bool namesPlace(const Property* prop) const
    {
        return prop == &FileName || prop == &TransientDir || prop == &Uid;
    }
    /// Let go of the user's own thumbnail picture, the program's doing where
    /// the thumbnail is to be made at each save again
    void clearThumbnailFile();
    //@}

    /** @name Signals of the document */
    //@{
    /// signal before changing an doc property
    fastsignals::signal<void (const App::Document&, const App::Property&)> signalBeforeChange;
    /// signal on changed doc property
    fastsignals::signal<void (const App::Document&, const App::Property&)> signalChanged;
    /// signal on new Object
    fastsignals::signal<void (const App::DocumentObject&)> signalNewObject;
    //fastsignals::signal<void (const App::DocumentObject&)>     m_sig;
    /// signal on deleted Object
    fastsignals::signal<void (const App::DocumentObject&)> signalDeletedObject;
    /// signal before changing an Object
    fastsignals::signal<void (const App::DocumentObject&, const App::Property&)> signalBeforeChangeObject;
    /// signal on changed Object
    fastsignals::signal<void (const App::DocumentObject&, const App::Property&)> signalChangedObject;
    /// signal on manually called DocumentObject::touch()
    fastsignals::signal<void (const App::DocumentObject&)> signalTouchedObject;
    /// signal on DocumentObject::purgeTouched()
    fastsignals::signal<void (const App::DocumentObject&)> signalPurgeTouchedObject;
    /** An edit: a write or a touch that is one by the table of
     * App/WriteScope.h (the Modified effect). What the Gui marks its
     * document modified on, and nothing else of a write does.
     */
    fastsignals::signal<void (const App::Document&)> signalEdited;
    /// signal on relabeled Object
    fastsignals::signal<void (const App::DocumentObject&)> signalRelabelObject;
    /// signal on activated Object
    fastsignals::signal<void (const App::DocumentObject&)> signalActivatedObject;
    /// signal on created object
    fastsignals::signal<void (const App::DocumentObject&, Transaction*)> signalTransactionAppend;
    /// signal on removed object
    fastsignals::signal<void (const App::DocumentObject&, Transaction*)> signalTransactionRemove;
    /// signal on undo
    fastsignals::signal<void (const App::Document&)> signalUndo;
    /// signal on redo
    fastsignals::signal<void (const App::Document&)> signalRedo;
    /// signal after the branches of the document's transaction log changed
    /// (docs/TransactionLogJournal.md sec 26): a switch, a new branch, a trim or a
    /// deleted branch
    fastsignals::signal<void (const App::Document&)> signalBranchesChanged;
    /// signal after what the log keeps in the file changed (docs/TransactionLogJournal.md
    /// sec 32.11, 32.27): a value kept or let go, an object kept or no longer.
    /// No row says so, so nothing else does
    fastsignals::signal<void (const App::Document&)> signalLogKeptChanged;
    /// A revert could not read the file, and the document is what it was: not
    /// what the file has (revert(), register 1363)
    fastsignals::signal<void (const App::Document&)> signalRevertFailed;
    /// Asks the window whether the document is modified, which knows of the
    /// views as well (isChanged())
    fastsignals::signal<void (const App::Document&, bool&)> signalAskChanged;
    /// signal after the log took a version of the document: a save, a
    /// snapshot, one of its own (register 966). Its row comes with no commit,
    /// so signalCommitTransaction does not tell of it
    fastsignals::signal<void (const App::Document&)> signalVersionTaken;
    /// signal when a save stopped at the merge of what another process saved
    /// into the file (docs/TransactionLogJournal.md sec 29.8): the branch it came as,
    /// whose conflicts are for the user to pick
    fastsignals::signal<void (const App::Document&, const std::string&)> signalSaveMergeConflict;
    /// signal on a frozen version document opened for a pin when the last
    /// link pinned to it lets go (docs/TransactionLogJournal.md sec 27.21 Q5, 27.30):
    /// unpinned, deleted, re-pinned, or its document closed. What becomes of
    /// the document is the Gui's (DocumentParams ClosePinnedVersion).
    fastsignals::signal<void (const App::Document&)> signalPinsReleased;
    /** signal on load/save document
     * this signal is given when the document gets streamed.
     * you can use this hook to write additional information in
     * the file (like the Gui::Document does).
     */
    fastsignals::signal<void (Base::Writer   &)> signalSaveDocument;
    fastsignals::signal<void (Base::XMLReader&)> signalRestoreDocument;
    /** signal collecting the included files a save must carry
     *
     * Emitted before anything is written, because the content is written
     * before the parts of the document that refer to it. Handlers report every
     * App::PropertyFileIncluded they own to the manager; the object list is
     * the subset being written, or empty for the whole document. The Gui
     * document answers for its view providers and its views, which is what
     * lets a view-only file be saved at all.
     */
    fastsignals::signal<void (App::FileBlobManager&,
                                  const std::vector<App::DocumentObject*>&)> signalCollectFiles;
    fastsignals::signal<void (const std::vector<App::DocumentObject*>&,
                                  Base::Writer   &)> signalExportObjects;
    fastsignals::signal<void (const std::vector<App::DocumentObject*>&,
                                  Base::Writer   &)> signalExportViewObjects;
    fastsignals::signal<void (const std::vector<App::DocumentObject*>&,
                                  Base::XMLReader&)> signalImportObjects;
    fastsignals::signal<void (const std::vector<App::DocumentObject*>&, Base::Reader&,
                                  const std::map<std::string, std::string>&)> signalImportViewObjects;
    fastsignals::signal<void (const std::vector<App::DocumentObject*>&)> signalFinishImportObjects;
    /** An import's copies assigned onto live objects that take the look
     * brought (sec 35.18): (copy, live), before the copies go. The view
     * provider's look is the Gui's to take; what the object keeps of it
     * (its Appearances) was taken with its values.
     */
    fastsignals::signal<void (const App::Document&,
                              const std::vector<std::pair<App::DocumentObject*,
                                                          App::DocumentObject*>>&)>
        signalAssignLook;
    //signal starting a save action to a file
    fastsignals::signal<void (const App::Document&, const std::string&)> signalStartSave;
    //signal finishing a save action to a file
    fastsignals::signal<void (const App::Document&, const std::string&)> signalFinishSave;
    fastsignals::signal<void (const App::Document&)> signalBeforeRecompute;
    fastsignals::signal<void (const App::Document&, const std::vector<App::DocumentObject*>&)> signalRecomputed;
    /// A recompute over, on every way out of recompute() that set the
    /// Recomputing bit, a throw included, and after the bit is off again
    /// and a commit it held is made: signalRecomputed still finds the bit
    /// set. What asks whether a recompute could run now -- the Refresh
    /// button, docs/WorkerProcess.md sec 103 -- asks again here
    fastsignals::signal<void (const App::Document&)> signalRecomputeEnded;
    fastsignals::signal<void (const App::DocumentObject&)> signalRecomputedObject;
    //signal a new opened transaction
    fastsignals::signal<void (const App::Document&, std::string)> signalOpenTransaction;
    // signal a committed transaction
    fastsignals::signal<void (const App::Document&)> signalCommitTransaction;
    // signal an aborted transaction
    fastsignals::signal<void (const App::Document&)> signalAbortTransaction;
    fastsignals::signal<void (const App::Document&, const std::vector<App::DocumentObject*>&)> signalSkipRecompute;
    /// an object's late work ended (endLateWork), or the object went
    fastsignals::signal<void (const App::Document&, const App::DocumentObject&)> signalLateWorkEnded;
    fastsignals::signal<void (const App::DocumentObject&)> signalFinishRestoreObject;
    fastsignals::signal<void (const App::Document&,const App::Property&)> signalChangePropertyEditor;
    //@}
    fastsignals::signal<void (std::string)> signalLinkXsetValue;

    void clearDocument();

    /** @name File handling of the document */
    //@{
    /// Save the Document under a new Name
    //void saveAs (const char* Name);
    /// Save the document to the file in Property Path
    bool save ();
    bool saveAs(const char* file);
    /// Save a copy under another name; `withHistory` false leaves the
    /// embedded history out of the copy (docs/TransactionLogJournal.md sec 13.3).
    bool saveCopy(const char* file, bool withHistory = true) const;
    /** @name A file of which only a part could be read (register 1363)
     *
     * An object could not be read, and has its defaults, or the reading ended
     * before all were (RestoreError). The document stays open, for what there is
     * of it to be saved, and is not the file any more: it has no FileName, a save
     * of it asks for a name, and no link finds the file in it.
     */
    //@{
    /** While one lives, an open whose reading ended early leaves the document
     * open too, as the window does for the user. Without one the open throws,
     * and nothing of the file is open.
     */
    class AppExport KeepIncomplete
    {
    public:
        KeepIncomplete();
        ~KeepIncomplete();
        KeepIncomplete(const KeepIncomplete &) = delete;
        KeepIncomplete &operator=(const KeepIncomplete &) = delete;
        static bool active();
    };
    /** Throws where the document is open in part only, for the links to it
     * (PartialDoc): a file written of it would be without the objects that were
     * not read. Every way to write it asks here (register 1395).
     */
    void checkWhole() const;
    /// Whether something was changed in it since it was read or saved: what is
    /// lost if it is closed, to be read again (register 1377). Not a change is
    /// what the read itself touches, as an object that lacks its link
    bool isChanged() const;
    /// The file; empty for any other document, and once saved under a name
    const std::string& incompleteOf() const;
    /// What was thrown, and how many objects have only their defaults
    const std::string& incompleteWhy() const;
    /// Throws what ended the reading, where something did
    void throwIncomplete() const;
    /// Take the document off its file. `why` where the read did not note it
    void setIncomplete(const std::string& why = std::string());
    /** restore(), for the user: where the file cannot be read, or only a part
     * of it, the document is what it was, and this throws.
     */
    void revert();
    //@}
    /** Where a plain save() writes: the document's own file, or a sibling with
     * the extension of the format, where that file's name has the other one's:
     *   - a file in a format other builds read, and the save is not: the
     *     readable file is left as it was;
     *   - a file whose name does not fit what it holds, one renamed by hand
     *     (register 1220) -- unless the sibling is there already, which nobody
     *     has asked to write over: then it stays where it is.
     */
    std::string getSaveFileName() const;
    /** The file that is there already where a plain save() puts the document
     * beside its own file; empty with none, and where it is this document's
     * own, written since it was opened and by nobody since. save() refuses to
     * replace one, unless it was named to mayReplaceOnSave() before, and is
     * still the file it was then.
     */
    std::string getFileInTheWay() const;
    void mayReplaceOnSave(const std::string& file);

    /** The saves of this document, for as long as this is there, go without what
     * cannot be read now of the folder it was opened from
     * (docs/TransactionLogJournal.md sec 38.25). Named in what is saved, said in the
     * report view, and still the values' own in the open document: a later save has
     * them, once they can be read. Without it such a save is refused.
     */
    class AppExport LeaveOutUnread
    {
    public:
        explicit LeaveOutUnread(const Document& doc, bool on = true);
        ~LeaveOutUnread();
        LeaveOutUnread(const LeaveOutUnread&) = delete;
        LeaveOutUnread& operator=(const LeaveOutUnread&) = delete;

    private:
        const Document& doc;
        bool had;
    };
    /// What the last save was refused for, as it could not be read; empty for a
    /// save that went through, or failed for something else
    const FilesNotRead& getFilesNotRead() const;
    /** The objects, by label, that a recovery from a crash left without a part
     * of theirs: it could not be read, and the file it was in is gone. The next
     * save is the first without it; empty once that has been made and said so
     */
    std::vector<std::string> getLostInRecovery() const;

    /** @name Saving by a script (register 1220)
     *
     * The name decides the format, in saveAs() and saveCopy() for whoever
     * calls them: x.FCStd is the standard one, which every FreeCAD opens, and
     * x.TStd this program's own. So a script finds its file under the name it
     * gave, and the name is true. It has no box to ask in: what the standard
     * format can not hold is said, once for a document.
     */
    //@{
    /// The format a document file of this name is in; 0 for a name that does not say
    static long schemaForName(const std::string& file);
    /// saveAs(); the document goes on in that format
    bool saveAsNamed(const char* file);
    /// saveCopy(); the document itself keeps the format it has
    bool saveCopyNamed(const char* file, bool withHistory = true);
    /** save(): a standard x.FCStd is written again as one, where a Save in the
     * window raises it to this program's format beside it. The document is not
     * lowered by it, and keeps its history.
     */
    bool saveNamed();
    /// The format the file at FileName holds, as read or last written; 0 for none
    long getFileSchemaVersion() const;
    //@}
    void save(Base::Writer &writer, bool archive) const;
    /// Restore the document from the file in Property Path
    void restore (const char *filename=nullptr,
            bool delaySignal=false, const std::vector<std::string> &objNames={});
    /// Restore the document from a pre-constructed xml reader
    void restore (Base::XMLReader &xmlReader,
            bool delaySignal=false, const std::vector<std::string> &objNames={});
    /** @name Deferred archive-entry restores (docs/DocumentLoad.md §14)
     *
     * With DeferShapeLoad on, the restore parks the archive entries of
     * properties that opted in (Property::DeferRestore) instead of
     * reading them during the load, and each is served from the still
     * indexed archive on first real use. The consumer's accessors call
     * restoreDeferredFile() before touching their value.
     */
    //@{
    /// Serve \a obj its parked entry; false when nothing was parked.
    bool restoreDeferredFile(Base::Persistence *obj);
    /** Told where a value is found unreadable after the open, by who reads it
     * first: its object, and what links to it, are in error with that and due,
     * as those the open finds (register 1343). No change of the document.
     */
    void tellLost(DocumentObject *obj);
    /// The values whose file is not in the document or cannot be read, as far as
    /// that is known: a shape that is put off is read when it is first asked for
    std::vector<NotRestored> lostValues() const;
    /** What else of the file is not as it was saved: an object or a property
     * whose restore threw, a link whose document or object is not found. Its
     * value is what could be read, or the default, and a save writes that; but
     * where `kept`, it writes what the file has (Property::keepUnread()). In
     * the report view as it happened; the window says it in one box.
     */
    std::vector<NotRestored> notRead() const;
    /// Adds to notRead() while the file of `container`'s document is read.
    /// `property` empty: the object as a whole
    static void noteNotRead(const PropertyContainer& container, const std::string& property,
                            const std::string& why, bool link = false, bool kept = false,
                            bool part = false);
    /// A value of a view that could not be read, and what the file has of it
    /// (Property::keepUnread())
    struct UnreadView
    {
        long id {0};
        std::string property;
        Base::LostDocFile piece;
    };
    /** Once records of views were read, some of whose values could not be: keeps what
     * the file has of those (register 1587). `text` gives the records, and is asked
     * only then. What they name beside it is found as long as the document is being
     * read. A view's value may be set again until the last record is in, so they are
     * given to takeUnreadViews() for that.
     */
    void keepUnreadViews(const std::function<std::string()>& text);
    std::vector<UnreadView> takeUnreadViews();
    /// An entry of what the document is being read from, once more; empty where it
    /// cannot be had, and once the document is read
    std::string readSourceAgain(const std::string& entry) const;
    /// The file or the folder it is being read from, empty once it is read
    const std::string& getReadSource() const;
    /// Whether \a obj still has a parked entry.
    bool hasDeferredFile(const Base::Persistence *obj) const;
    /// Whether anything at all is still parked, i.e. whether this document
    /// still owes a serve phase (and still holds its archive index open).
    bool hasDeferredFiles() const;
    /// Drop \a obj's parked entry unserved -- its value was overwritten
    /// before anything asked for the archived one.
    void cancelDeferredFile(Base::Persistence *obj);
    /** Why an object of a folder could not be read as a whole: its own file there is no
     * XML, or is not there (register 1607). It is in error with that, in English, and is
     * not made anew; a save into a folder leaves its file and all that names as they are,
     * and one into a file is refused. Empty for any other.
     */
    std::string whyUnread(const App::DocumentObject& obj) const;
    /// Whether there is such an object now: a deleted one is none
    bool hasUnreadObjects() const;
    /// What a file of this document that is no XML has and names, held for the saves that
    /// write it again (App::keptFile()); the views' files are kept by this too. `id`: of
    /// the object it is of, `view`: of its view
    Base::LostDocFile keepFile(const Base::LostDocFile& file, long id, bool view) const;
    /// Serve every parked entry, e.g. before the archive is rewritten.
    void flushDeferredFiles();
    /// For the end of the save in progress, which says it: a text of this property has
    /// characters that a document has no room for (Base::inPlaceOf())
    static void noteReplacedText(const PropertyContainer& container, const std::string& property);
    /// Serve parked entries for up to \a budgetSeconds; true while more
    /// remain. The progressive-load drain calls this in slices before it
    /// builds any visuals, so shapes arrive through the same property
    /// change path an edit uses instead of materializing inside a
    /// half-staged visual fill.
    bool serveDeferredFiles(double budgetSeconds);
    //@}
    enum ExportStatus {
        NotExporting,
        Exporting,
    };
    ExportStatus isExporting(const App::DocumentObject *obj) const;
    void exportObjects(const std::vector<App::DocumentObject*>&, std::ostream&);
    void exportGraphviz(std::ostream&) const;
    /** An object brought into this document -- a paste, a merge, a copy --
     * whose UID a live object of its type here has (docs/TransactionLogJournal.md
     * sec 36.4): the copy made, and the object it may be instead.
     */
    struct ImportClash
    {
        DocumentObject* brought = nullptr;
        DocumentObject* live = nullptr;
        bool assign = false;
    };
    /// What a paste does with one object it brings (sec 37.9)
    enum class ImportTake
    {
        /// Brought as a new object, beside the live one if there is one
        Duplicate,
        /// The live one takes its state, and what was brought refers to it
        Assign,
        /// Left out: what was brought refers to the live one, kept as it
        /// is, or -- where there is none -- to nothing
        Exclude,
    };
    /** How the clashes of an import on this thread are taken: duplicated
     * (the default, and always for a copy into its own document), assigned,
     * or as `ask` says -- setting `assign` on each; false cancels the
     * import, and nothing it brought stays.
     */
    class AppExport ImportClashScope
    {
    public:
        enum Mode
        {
            Duplicate,
            Assign,
            Ask,
            /// Answered before the import, by the name each object has in
            /// the stream (`answers`, sec 37.9): nothing is asked
            Answered,
        };
        explicit ImportClashScope(Mode mode,
                                  std::function<bool(std::vector<ImportClash>&)> ask = {});
        /// Mode Answered: the stream's object name -> what it takes; one
        /// not named is duplicated
        std::map<std::string, ImportTake> answers;
        ~ImportClashScope();
        ImportClashScope(const ImportClashScope&) = delete;
        ImportClashScope& operator=(const ImportClashScope&) = delete;
        /// The innermost scope of this thread, null if none.
        static ImportClashScope* current();

        Mode mode;
        std::function<bool(std::vector<ImportClash>&)> ask;
        /** Assigned, the live object takes the look brought too (sec 35.18):
         * the view data the import carries for the copy is read into the live
         * object's, as one more change of the step. Off, it keeps its own.
         */
        bool copyLook = true;

    private:
        ImportClashScope* _previous;
    };
    std::vector<App::DocumentObject*> importObjects(Base::XMLReader& reader);
    /** Import any externally linked objects
     *
     * @param objs: input list of objects. Only objects belonging to this document will
     * be checked for external links. And all found external linked object will be imported
     * to this document. Link type properties of those input objects will be automatically
     * reassigned to the imported objects. Note that the link properties of other objects
     * in the document but not included in the input list, will not be affected even if they
     * point to some object beining imported. To import all objects, simply pass in all objects
     * of this document.
     *
     * @return the list of imported objects
     */
    std::vector<App::DocumentObject*> importLinks(
            const std::vector<App::DocumentObject*> &objs = {});
    /// Opens the document from its file name
    //void open (void);
    /// Is the document already saved to a file?
    bool isSaved() const;
    /// Get the document name
    const char* getName() const;
    /** Returned filename
     *
     * For saved document, this will be the content stored in property
     * 'Filename'. For unsaved temporary file, this will be the content of
     * property 'TransientDir'.
     */
    const char *getFileName() const;
    /// Get program version the project file was created with
    const char* getProgramVersion() const;
    /** Store of the files referenced by this document's PropertyFileIncluded.
     *
     * Owns their lifetime by reference count, and writes and reads their
     * archive entries itself. See App::FileBlobManager.
     */
    FileBlobManager& getFileBlobManager() const;
    /** The files of the document's folder that another program changed, taken
     * as edits made outside (docs/TransactionLogJournal.md sec 38.24): each
     * present value read from one becomes what is there now. At a save, and
     * once the event loop turns after one was met. Nothing where all are as
     * they were.
     */
    void takeOutsideEdits() { takeOutsideEdits(false); }
    /// For a save, which has them also while a step is open: in no step then
    void takeOutsideEdits(bool saving);
    /** A value of `obj` was taken from a file another program changed, which no
     * undo takes back: a result of before that, put back by one, is due for a
     * recompute.
     */
    void noteTakenOutside(const DocumentObject& obj);
    /// The same for every open document, once the event loop turns
    static void postOutsideEdits();
    /** The history of the file this document is (docs/TransactionLogJournal.md
     * sec 27.7): the blob store and the directory the log lives in, shared
     * by every document of the file. Made on first use, in this document's
     * transient directory.
     */
    FileHistory& getFileHistory() const;
    /** The transaction log, or null when the mode is off
     * (DocumentParams::TransactionLog). Created on the first commit
     * after the mode is set, in the transient directory.
     */
    TransactionLog* getTransactionLog() const;
    /** An unnamed version of the document as it stands (docs/TransactionLogJournal.md
     * sec 16.3): the serialisation of a save -- blobs made, Document.xml
     * and GuiDocument.xml streamed -- into the log and nothing on disk but
     * the store. Taken on the cadence DocumentParams::TransactionLogSnapshot*
     * gives, at commit, or on demand. Returns the version number, 0 when
     * there is no log or the document is not in a state to snapshot.
     * `cause` is what took it (LogVersion::cause, register 655): "user"
     * for one the user asked for, else what took it on its own.
     */
    int64_t snapshotToLog(const char* cause = "user");
    /** Why the document cannot be read again from its file in place now --
     * File > Revert, Document.restore(), Document.load() -- or empty when it
     * can. Only on re-entry: a snapshot of it is being taken, the call comes
     * from inside the event pump of its view-provider drain, or it is being
     * read already (a read inside a read). A read in place deletes every
     * object under whatever is walking them: run by a queued call that a
     * snapshot's drain let through, it crashed in the drain's next object
     * (report 293). Not while it merely loads (LiveLoad): a read between the
     * drain's slices drops what the drain had left, and is the file again
     * (tests/gui/progressive-load-diff.py). `whileRead`, when given, is set
     * when the reason is the read, which Document.Loading says the end of.
     */
    std::string whyNoRestoreNow(bool* whileRead = nullptr) const;
    /// A snapshot of the document is being taken (_snapshotToLog())
    bool isSnapshotting() const;
    /** Something of the document is on the stack, using it: a recompute, a
     * transaction applied (undo, redo) or committed, a snapshot, a restore,
     * a checkout -- each of which may pump events (its sequencer) and come
     * back to it. What deletes a closed document waits for this to be
     * false (Gui::Document's drain burial, report 293).
     */
    bool isInUse() const;
    /** Why a recompute, an undo or redo, or a save cannot run on this
     * document now, or empty when it can: called from inside a snapshot of
     * it, or from inside the event pump of its view-provider drain -- a
     * queued call the drain's progress bar let through (report 293). Not
     * merely while it is Restoring: an open recomputes and a put-in is
     * made while the drain runs; only re-entry is refused.
     */
    std::string whyNotNow() const;
    /** Around the event pump of a slice of this document's view-provider
     * drain (Gui::Document::runDeferredRestoreSlice()): what runs inside
     * is an event the drain let through, not the drain's own work.
     */
    class AppExport DrainPumpScope {
    public:
        explicit DrainPumpScope(Document* doc);
        ~DrainPumpScope();
        DrainPumpScope(const DrainPumpScope&) = delete;
        DrainPumpScope& operator=(const DrainPumpScope&) = delete;
    private:
        Document* doc;
    };
    /// Name version `num` of the log (an empty name makes it unnamed), and
    /// say so: the panels refresh, and with the log embedded the document
    /// is modified. False without a log or such a version.
    bool nameLogVersion(int64_t num, const std::string& name);
    /// Give version `num` of the log a comment, an empty one taking it away
    /// (register 344): an unnamed version with one is not evicted. Its kind
    /// and name stay. Says so as nameLogVersion() does. False without a log
    /// or such a version.
    bool commentLogVersion(int64_t num, const std::string& comment);
    /** Save to the log only (docs/TransactionLogJournal.md sec 27.22, 27.28): the
     * log records a version of the document, named `name` so that it is
     * kept, and the file is written again with the new history in it -- its
     * other members copied as they are stored, so what the file opens as
     * does not change. For any editable document of a saved file that
     * carries its history. Returns the version; throws when refused.
     */
    int64_t saveToLog(const char* name = "Saved to history");
    /** Restore the document to a version of its log (docs/TransactionLogJournal.md
     * sec 24.5): one forward transaction, kind `restore`, that makes the
     * document what the version was -- objects the version lacks removed,
     * those it has recreated under their ids and names, dynamic properties
     * and every differing value set -- and an undo step like any. The
     * version is materialised and read into a scratch document to compare
     * against; this document is never reloaded. View providers are not
     * restored. Throws if the version is missing or cannot be read; false
     * when there is no log.
     */
    bool restoreVersion(int64_t num);
    /** As restoreVersion(), and an object the version names as a key of
     * `names` is made under the name it maps to, what refers to it read
     * through the same map -- where the name is free once the restore has
     * removed what goes (docs/TransactionLogJournal.md sec 36 U7): Take theirs
     * gives their objects the names the import could not.
     *
     * What cannot be made what the version has -- its file is not in the
     * history, its value cannot be read, the document has no such property
     * -- keeps what it had. It is added to `left`, and said in the report
     * view; the rest of the restore is done, one step that undo takes back.
     */
    bool restoreVersion(int64_t num, const std::map<std::string, std::string>& names,
                        std::vector<NotRestored>* left = nullptr);
    /** The names the import of a file onto `branch` could not keep (sec
     * 30.4 P4): the name an object has here, to the one its file gave it.
     */
    std::map<std::string, std::string> importedNames(const std::string& branch) const;
    /** Note `uid` on `obj` under the name upstream's format keeps an
     * object's UID by: `_ObjectUUID`, a compatibility name
     * (Property::Legacy), made if missing -- quietly, no undo step, no row
     * of the log, no modification (docs/TransactionLogJournal.md sec 36.7). What a
     * restore of the object takes for its UID where the file gives none.
     */
    void carryObjectUid(DocumentObject* obj, const std::string& uid);
    /// The live object with this UID, null if none (sec 36)
    DocumentObject* getObjectByUid(const std::string& uid) const;
    /** The next object added here takes this UID (docs/TransactionLogJournal.md
     * sec 37.10 (a)), as the rules of 36.3 let it: not one a live object
     * has, nor one the history gave another id. For an object every copy of
     * a file makes on its own and must agree on -- an origin's planes, made
     * when first asked for -- a UID derived from what makes it.
     */
    void giveNextObjectUid(const std::string& uid);
    /// During an import, the UID `obj` was brought with, whatever it was
    /// given here; empty otherwise (sec 36.7).
    std::string getBroughtObjectUid(const DocumentObject* obj) const;
    /** Open version `num` of this document's file as a document of its own
     * (docs/TransactionLogJournal.md sec 27.5, 27.7): on the file's one log, at
     * that version, named `<file>@v<num>`, with status VersionDoc. A
     * version open already -- a version document of it, or a document
     * whose branch has not changed since -- is returned instead. Its first
     * change puts it on a branch: the one whose tip the version is if no
     * document holds it, else a new one, `<branch>@v<num>`. Throws when
     * there is no log or no such version.
     *
     * This is the editable instance (sec 27.22), named
     * `<file>@<branch>@v<num>` (27.23); the frozen one, which pins show,
     * is opened by openFileVersion() with `frozen`.
     */
    Document* openVersion(int64_t num, bool createView = true);
    /** Pin `link` to version `version` of the file it links to
     * (docs/TransactionLogJournal.md sec 16.5, 27.7); 0 pins the version the linked
     * document is -- the file on disk, or a version document's own. The
     * version is named, the file noted as pinned so it saves with its history
     * whatever the preference (27.5 ruling 1), and its document marked
     * modified. The link's change is an undoable write. Returns the version.
     */
    static int64_t pinLink(PropertyXLink& link, int64_t version = 0);
    /// This file is pinned by a link: its log says so, or a loaded link is.
    bool isPinned() const;
    /** Save a version document over its file (docs/TransactionLogJournal.md sec
     * 27.16), which a plain save() refuses: the document takes its branch
     * if it has none, as its first change would, and the file is written
     * from it and reopens on that branch. The document keeps its name.
     * Returns the version the save became; throws on failure.
     */
    int64_t saveVersionAsFile();
    /** Name every version document of this document's file for where it
     * is now (docs/TransactionLogJournal.md sec 27.23): `<file>@v<num>` and
     * `<label>@v<num>` for the frozen instance, `<file>@<branch>@v<num>`
     * and `<label>@<branch>@v<num>` for an editable one -- its branch, or
     * the one its first change will take. After a branch is made, renamed
     * or switched to, and after a save moves a version tail.
     */
    void refreshVersionNames();
    /// A frozen version (FrozenVersion, sec 27.22), throwing `what` refused.
    void checkNotFrozen(const char* what) const;
    /** The same for a file's history, whether or not a document of the file
     * is open (docs/TransactionLogJournal.md sec 27.13; FileHistory::openFile()).
     * `from`, when given, is the document of the file it is named after.
     * `frozen` opens the instance a pin shows (sec 27.22): status
     * FrozenVersion, named `<file>@v<num>`, every change refused; a version
     * has at most one of each.
     * `objNames`, for a frozen one asked for by links (sec 35 L8): those
     * objects and their dependencies only, a PartialDoc; none, or a
     * partial one open when none are named, the whole version.
     */
    static Document* openFileVersion(const std::shared_ptr<FileHistory>& history, int64_t num,
                                     bool createView = true, const Document* from = nullptr,
                                     bool frozen = false,
                                     const std::vector<std::string>& objNames = {});

    /** What a name of parseName() opens (docs/TransactionLogJournal.md sec 27.23,
     * 27.24): with no `branch`, the frozen instance of version `num`; with
     * a branch and a version, the editable instance at that version; with a
     * branch and no version, the document holding the branch, or else the
     * branch's head opened as an editable instance. Throws when there is no
     * such version or branch. `objNames` as openFileVersion() takes them,
     * for the frozen instance.
     */
    static Document* openFileBranch(const std::shared_ptr<FileHistory>& history,
                                    const std::string& branch, int64_t num,
                                    bool createView = true,
                                    const std::vector<std::string>& objNames = {});
    /** The state at log row `seq` as a document of its own
     * (docs/TransactionLogJournal.md sec 32.33), for what the log no longer holds
     * of that state: a value a recompute wrote is a cache, which a file's
     * copy of the log does not carry. The newest version the row's chain
     * reaches is read, with no log and no view, the rows from there to
     * `seq` are folded into it, and what they name and the log let go is
     * computed again. Nothing of this document or its log moves. The
     * caller's to close. Throws when there is no log, no such row, or no
     * version reaches it.
     */
    Document* openRowState(int64_t seq);

    /** Branches (docs/TransactionLogJournal.md sec 17, 26). createBranch() makes
     * branch `name` from version `version`, or else from log row `seq`, or
     * else from the current head, and switches to it; the fork version is
     * named if it was not (a row with no version gets one). Its object ids
     * start a random stride above every other branch's. Returns its id, 0
     * when there is no log; throws on a name taken or a fork not found.
     */
    int64_t createBranch(const std::string& name, int64_t version = 0, int64_t seq = 0);
    /** Make the document the head of branch `name`, in place: the tip left
     * is snapshotted, the head's newest version checked out and its tail
     * replayed, the undo and redo stacks become the branch's own steps
     * since the document was opened. Not an undo step; a `switch` record
     * goes on the branch arrived on. Throws if there is no such branch.
     */
    bool switchBranch(const std::string& name);
    /** Rename branch `name` to `newName` (docs/TransactionLogJournal.md sec 26).
     * Throws if there is no such branch or the new name is empty or taken.
     */
    bool renameBranch(const std::string& name, const std::string& newName);
    /** Trim branch `name` (docs/TransactionLogJournal.md sec 16.7): its rows up to
     * version `version` -- else up to the version at its head -- and its
     * unnamed versions before it go, but never a row another branch's
     * history holds, a named version, or one a branch forked from. The
     * version kept is named if it was not. With `bridge`, where another
     * branch shares the history, the rows from the newest shared one up to
     * the kept version become one row of their net change instead of going,
     * so the two still meet in rows (sec 27.71). Returns the rows removed.
     */
    size_t trimBranch(const std::string& name, int64_t version = 0, bool bridge = true);
    /** Delete branch `name` (sec 16.7): the branch, the rows only it holds,
     * and its versions but those another branch forked from. Not the
     * branch the document is on. Returns the rows removed.
     */
    size_t deleteBranch(const std::string& name);
    /** What a user may do of a branch's history (docs/TransactionLogJournal.md sec
     * 32.25), kept in the log by the user's kind and name and the branch.
     * Read: the branch is listed to the user, who applies its rows to the
     * one it works on and asks for merges of it. With `write` the user
     * also moves a document that is on the branch -- from version
     * `fromVersion` on, or from where the branch forks when that is 0 --
     * and deals with the requests to merge into it. clearBranchAccess()
     * takes what was said away, false when nothing was. Both throw where
     * there is no log, no such branch, no such kind of user or no such
     * version.
     */
    void setBranchAccess(const std::string& kind, const std::string& name,
                         const std::string& branch, bool write, int64_t fromVersion = 0);
    bool clearBranchAccess(const std::string& kind, const std::string& name,
                           const std::string& branch);
    /** Users in groups (docs/TransactionLogJournal.md sec 32.32). A group is a
     * user of kind kLogGroupKind, kept by its name: what is said of it
     * (setBranchAccess) is had by every user in it where nothing is said
     * of the user itself -- the nearest group's, a group being in a group
     * too. addUserGroup() makes one, which setUserGroup() also does: it
     * puts the user of `kind` and `name` in group `group`, or in none
     * where that is empty. Both throw where there is no log, the user is
     * of no kind the log has, or the group would be in itself.
     */
    void addUserGroup(const std::string& group);
    void setUserGroup(const std::string& kind, const std::string& name,
                      const std::string& group);
    /// Of a user, by kind and name: itself, then the groups it is in,
    /// nearest first
    std::vector<std::pair<std::string, std::string>> userGroups(const std::string& kind,
                                                                const std::string& name);
    /** Ask for branch `source` to be merged into `target` (sec 32.25): a
     * request kept in the log under whoever acts, for one who writes
     * `target` to deal with. Returns its id. Throws where there is no log,
     * a branch is unknown, the two are one, or the same is asked already
     * and not yet dealt with.
     */
    int64_t requestMerge(const std::string& source, const std::string& target,
                         const std::string& note = std::string());
    /** End request `id` under whoever acts: `rejected`, `withdrawn`, or
     * `merged` with the row the merge wrote. False where there is no such
     * request still open; throws on another word.
     */
    bool closeMergeRequest(int64_t id, const std::string& state, int64_t result = 0);
    /// What compactFileState() dropped.
    struct CompactResult
    {
        size_t names = 0;     ///< object names freed
        size_t geoIds = 0;    ///< objects whose last geometry id was forgotten
        size_t strings = 0;   ///< strings dropped from the file's hasher
    };
    /** Compact the file-scope state (docs/TransactionLogJournal.md sec 27.47): the
     * name and last geometry id of every object nothing refers to any more
     * -- no document of the file holds it, no op names it, no version has
     * it -- are forgotten, in memory and in the store, so the name is free
     * again; and the strings of the file's hasher nothing holds go. The
     * counters stay. Nothing without a log.
     */
    CompactResult compactFileState();
    /** Make a branch at the head this document is on and open it in a
     * second document of the file, this one staying where it is
     * (docs/TransactionLogJournal.md sec 30.3 S.a) -- `<branch>~<n>` when no name
     * is given. The new branch names this one as its target, the one its
     * merges go to and come from unless another is named; neither follows
     * the other. Throws when the name is taken.
     */
    Document* openNewBranch(const std::string& name = std::string(), bool createView = true);
    /// Where the branch this document is on stands against the branch it
    /// was made from (sec 30.3 S.a), by the rows stored so far.
    struct BranchState
    {
        std::string branch;
        std::string target;   ///< the branch it was made from; empty for none
        size_t ahead {0};     ///< operations here its target does not hold
        size_t behind {0};    ///< operations of its target not held here
    };
    BranchState branchState();

    /// What _noteDroppedRows estimated (sec 27.48).
    struct CompactEstimate
    {
        size_t objects = 0;       ///< objects left referred to by nothing, these rows
        size_t bytes = 0;         ///< their name and geometry-id entries, in bytes
        size_t totalBytes = 0;    ///< the file's estimate since the last compaction
        size_t strings = 0;       ///< strings of the file's hasher nothing holds
        size_t stringBytes = 0;   ///< and their bytes
        bool compacted = false;
    };
    /** Squash the rows between versions `from` and `to` (sec 16.7) into one
     * `squash` transaction whose ops are the net change -- undone, replayed
     * and browsed like any. Both versions stay; unnamed ones between go.
     * Refused (throws) when `from` is not behind `to` on one history, or a
     * branch forks, or a named version sits, between them. Returns the rows
     * folded.
     */
    size_t squashVersions(int64_t from, int64_t to);

    /// One change the other branch made, as a merge sees it
    /// (docs/TransactionLogJournal.md sec 28.2 item 3).
    struct MergeChange
    {
        /** `take`: ours has not changed it, theirs goes in. `same`: both
         * left it the same. `conflict`: both changed it, differently -- a
         * side must be picked. `view`: a conflict on a view-provider
         * property, which keeps ours unless picked otherwise (sec 28.6 Q2).
         * `derived`: a value theirs' recompute wrote, not merged; its owner
         * is recomputed. `unit`: a property that is one thing with others
         * of its object (DocumentObject::getMergeUnit, sec 31.5) and goes
         * by the side picked for the conflict whose `key` it has. `merge`:
         * both changed it, and it holds many things each known by something
         * of its own (Property::splitSaved, sec 31.8): what goes in is
         * `merged`, ours with what theirs did to the things ours left
         * alone, and nothing is asked. `name`: a value of ours as it is
         * with what expressions named by its place named instead (sec
         * 31.11) -- `merged`; it goes in where the merge writes nothing
         * else to that property.
         */
        std::string kind;
        /// `set`, `addprop`, `delprop`, `create`, `remove`, `revive`: an
        /// object ours removed and theirs changed, or `unit`: the conflict
        /// of such properties together, which writes nothing itself.
        std::string op;
        /// What a pick names it by: `<object>.<property>`, `.<property>` for
        /// the document's own, `view:<object>.<property>`, `<object>`.
        std::string key;
        std::string ckind;    ///< `doc`, `obj` or `view`
        long cid {0};
        std::string object;   ///< the object's name
        std::string prop;
        std::string ptype;
        /// The value at the base, ours and theirs, as entity refs; empty
        /// where the property is not there.
        std::string base, ours, theirs;
        bool derived {false};   ///< a value theirs' recompute wrote
        std::string note;     ///< why, where the kind alone does not say
        /// Of a `merge`: the merged value, as an entity ref, and what
        /// became of each thing theirs changed.
        std::string merged;
        struct Element
        {
            std::string key;      ///< what the thing is known by: `B2`, `Length`, `Pad001`
            /// `added`, `changed` or `removed`, by theirs.
            std::string change;
            /// Whose it is in the merge. `theirs` where ours left it
            /// alone. Where ours changed it too, and differently, the one
            /// that wrote it last (user ruling, sec 31.8) -- `byTime`.
            std::string side;
            bool byTime {false};
        };
        std::vector<Element> elements;
    };
    /// What merging a branch would do (sec 28.2 item 9).
    struct MergePreview
    {
        std::string branch;
        int64_t ours {0};     ///< this document's head
        int64_t theirs {0};   ///< the row merged in
        int64_t base {-1};    ///< the newest row both histories hold
        /// Ours has changed nothing since the base: theirs is taken whole,
        /// derived values included (sec 28.6 Q1) -- and what it changed is
        /// computed again all the same (sec 31.7).
        bool fastForward {false};
        /// This branch has not moved since the base at all -- records
        /// only -- and the base is on both chains (sec 30.4 P1): theirs'
        /// rows, oldest first, which the merge takes as they are, writing
        /// no row of its own. Empty when it writes one.
        std::vector<int64_t> forward;
        std::vector<MergeChange> changes;
        size_t conflicts {0};
    };
    /// What a merge did.
    struct MergeResult
    {
        int64_t seq {0};      ///< the merge row, 0 when none was written
        /// The rows taken as they are (sec 30.4 P1); `seq` is then the
        /// last of them, the head merged in.
        size_t forwarded {0};
        /// The conflicts nobody picked a side for: the merge was refused
        /// and nothing moved (sec 28.6 Q3).
        std::vector<MergeChange> unresolved;
        std::vector<std::string> failed;   ///< objects whose recompute failed
        /// The merge wrote its row and nothing of the document: there is
        /// nothing to undo, and it is no undo step (sec 31.14).
        bool unchanged {false};
        MergePreview preview;
    };
    /** What merging branch `branch` into the one this document is on would
     * do (docs/TransactionLogJournal.md sec 28): the base, and every change the
     * other branch made since. Read only. With `version`, the branch up to
     * that version of it. Throws when there is no such branch, or the two
     * share no history in the log's rows.
     */
    MergePreview previewMerge(const std::string& branch, int64_t version = 0);
    /** What one property, or one object, is at two rows of the log
     * (docs/TransactionLogJournal.md sec 32.10). */
    struct StateChange
    {
        std::string ckind;    ///< `doc`, `obj` or `view`
        long cid {0};
        std::string object;   ///< the object's name; empty for the document's own
        /// Empty for an object that is at one of the two only, said once
        /// before its properties.
        std::string prop;
        std::string ptype;
        /// The value at each, as entity refs; empty where the property is
        /// not there, or is a derived value the log did not keep.
        std::string a, b;
        bool derived {false};   ///< a value a recompute wrote
        bool inA {true};        ///< the object is there at a
        bool inB {true};        ///< and at b
    };
    /** What differs between two rows of the log, `a` and `b`: every
     * property some row on the way from the one to the other set, where it
     * is not at b what it was at a, and every object made or removed on
     * the way. 0 is the row this document is on. The two may be on
     * different branches: the way goes back from a to where the two
     * histories meet and on to b. Read only, but for an implicit
     * transaction, which is committed as previewMerge() commits one. Throws
     * where the log has no way between the two.
     */
    std::vector<StateChange> compareStates(int64_t a = 0, int64_t b = 0);

    /** @name Values kept in the file (docs/TransactionLogJournal.md sec 32.11)
     *
     * What a recompute wrote -- a shape -- is in the log while the document
     * is open, and is left out of the history a save writes unless a version
     * kept reaches it. A value kept is written. Kept one by one, or all of
     * an object's. This is the log's, not the document's: no property, no
     * undo step.
     */
    //@{
    /// The value property `prop` of object `cid` has at row `seq` (0: the
    /// row the document is on), as a ref: what the last row of that row's
    /// branch at or before it set. Empty where no row did.
    std::string logValueAt(int64_t seq, long cid, const std::string& prop);
    /** Keep the value property `prop` of object `cid` has at row `seq`, or
     * with `keep` false let it go. With no `prop`, every property of the
     * object a recompute wrote. Returns the refs kept or let go: none where
     * the log holds no such value. `keeperKind` and `keeperName` say who
     * keeps it, as the log names a user (sec 32.27): none for the host. A
     * value kept already stays as it was kept, but for the host's keep,
     * which makes it the host's.
     */
    std::vector<std::string> keepLogValue(long cid, const std::string& prop = std::string(),
                                          int64_t seq = 0, bool keep = true,
                                          const std::string& keeperKind = std::string(),
                                          const std::string& keeperName = std::string());
    struct KeptValue
    {
        std::string ref;
        long cid {0};
        std::string object;   ///< the object's name, where the document has it
        std::string prop;
        int64_t seq {0};      ///< the row it was asked for at
        std::string kind;     ///< who kept it: empty for the host
        std::string name;
    };
    std::vector<KeptValue> keptLogValues();
    /// Let go of the kept value `ref`, whether a row still names it or not:
    /// false where it was not kept.
    bool releaseLogValue(const std::string& ref);
    /// Keep every value of object `cid` the log has and will have.
    void keepLogValuesOf(long cid, bool keep = true);
    std::vector<long> keptLogObjects();
    //@}
    /** Merge branch `branch` into the one this document is on (sec 28):
     * one transaction of kind `merge`, undone like any, whose second parent
     * is the head merged in. `picks` names a side, `ours` or `theirs`, per
     * conflict key; `fallback` is the side of every conflict not picked.
     * A conflict with no side refuses the merge: nothing moves, and the
     * result lists them. The other branch is left as it is.
     *
     * When this branch has not moved since the base (sec 30.4 P1) the
     * merge is a fast-forward: the other branch's rows are taken as they
     * are, this branch's head moves onto them, the document follows as a
     * switch arrives -- its undo steps the rows of the chain -- and no
     * row is written. Records this branch made since the base, a save or
     * a snapshot, are written again after the rows taken, and their
     * versions stay at the base.
     */
    MergeResult mergeBranch(const std::string& branch,
                            const std::map<std::string, std::string>& picks = {},
                            const std::string& fallback = std::string(), int64_t version = 0);
    /** What applying rows `rows` of the log to this document would do
     * (docs/TransactionLogJournal.md sec 31.12): rows of another branch, picked
     * one by one. Read as a merge's preview is: each value the rows set
     * is taken where the document still has what it had before them, is
     * `same` where it has what they made it, and is otherwise for a side
     * to be picked, or merged by what it holds. Throws for a row of this
     * branch's own history, and for rows that change an object this
     * document has not: the row that made it was not picked.
     */
    MergePreview previewPick(const std::vector<int64_t>& rows);
    /** Apply rows `rows` here: one transaction of kind `pick`, undone like
     * any. No branch is merged by it -- the rows stay their branch's, and
     * a merge of it later finds what was applied the same on both sides.
     * `picks` and `fallback` as for mergeBranch().
     *
     * For this and for mergeBranch(): `picks` may also name the key of a
     * change that asks nothing -- one taken, or merged by what it holds --
     * with `ours`, and it is left out. A merge that leaves something out
     * is never a fast-forward, and the branch is merged all the same:
     * what was left out is not asked again.
     */
    MergeResult pickRows(const std::vector<int64_t>& rows,
                         const std::map<std::string, std::string>& picks = {},
                         const std::string& fallback = std::string());
    /// What a merge would make of the document (docs/TransactionLogJournal.md sec
    /// 32.17).
    struct MergeOutcome
    {
        /** The document the merge was made in: this one as it is, read into
         * a document of its own with no log and no view, what the merge
         * takes written to it, and recomputed. Its objects have the ids
         * this document's have. The caller's to close
         * (Application::closeDocument). Null where there is none: the
         * merge would be refused (`unresolved`), brings nothing, or takes
         * the other branch as it is (`theirs`).
         */
        Document* document {nullptr};
        /// A fast-forward: what the merge makes is the other branch.
        bool theirs {false};
        struct Value
        {
            long cid {0};
            std::string object;   ///< its name
            std::string prop;     ///< its geometry: `Shape`
            bool here {true};     ///< this document has the object
        };
        /// The geometry of every object the merge made, wrote the geometry
        /// of, or computed.
        std::vector<Value> values;
        std::vector<long> removed;         ///< objects of this document the merge removes
        std::vector<std::string> failed;   ///< objects whose recompute failed there
        std::vector<MergeChange> unresolved;
        MergePreview preview;
        /// The document of a result made before was rolled back and written
        /// again, and not read anew (sec 32.34)
        bool reused {false};
    };
    /** What mergeBranch() with these arguments would make, in a document
     * of its own (docs/TransactionLogJournal.md sec 32.17). Nothing of this
     * document moves, and nothing is written to the log but its tip as a
     * version, unnamed, where it is none already -- what the merge itself
     * takes first. Throws as mergeBranch() does, and where a transaction
     * is open.
     *
     * `again` names the document of a result made before with other sides
     * (sec 32.34), handed back: where it is of this document as it is still,
     * what was written to it is rolled back and the merge written again,
     * which spares reading the document; otherwise it is closed and the
     * document read anew. Either way it is no longer the caller's.
     */
    MergeOutcome previewMergeResult(const std::string& branch,
                                    const std::map<std::string, std::string>& picks = {},
                                    const std::string& fallback = std::string(),
                                    int64_t version = 0, const std::string& again = {});
    /// The same of pickRows().
    MergeOutcome previewPickResult(const std::vector<int64_t>& rows,
                                   const std::map<std::string, std::string>& picks = {},
                                   const std::string& fallback = std::string(),
                                   const std::string& again = {});
    /// mergeBranch() and pickRows(): `rows` for the second. With `outcome`
    /// it is previewMergeResult(): written to a document of its own, or to
    /// `again` rolled back.
    MergeResult _merge(const std::string& branch,
                       const std::map<std::string, std::string>& picks,
                       const std::string& fallback, int64_t version,
                       const std::vector<int64_t>* rows, MergeOutcome* outcome = nullptr,
                       const std::string& again = {});

    /// A merge undone at the head of this branch, with nothing since
    /// (docs/TransactionLogJournal.md sec 31.21).
    struct UndoneMerge
    {
        int64_t seq {0};      ///< the merge's row; 0 where there is none
        int64_t before {0};   ///< the row the merge was made on
        std::string branch;   ///< the branch it merged
        size_t rows {0};      ///< the merge's rows and those of its undoing
    };
    /** The merge undone at the head, which rollBackMerge() would take out:
     * the head of the branch is a merge, what was computed after it, its
     * undo, and any redo and undo of it again that leave it undone. None
     * where the head is anything else, and where the rows cannot go --
     * another document of the file stands on one, a branch was made from
     * one, a version somebody named was taken at one.
     */
    UndoneMerge undoneMerge();
    /** Roll the merge undone at the head back (sec 31.21, 31.23): the
     * branch is put back on the row the merge was made on, the rows of the
     * merge and of its undoing leave the log with the unnamed versions
     * taken at them, and the other branch is no longer merged -- a merge
     * of it asks everything again. The document is in that state already
     * and does not change; its undo steps are the branch's rows again, and
     * the merge is no longer there to redo. What the next merge does of
     * itself, as an operation of its own. Returns what was rolled back,
     * `seq` 0 where there was nothing to.
     */
    UndoneMerge rollBackMerge();
    /// rollBackMerge() and _merge(): the rows out, where there are any.
    bool _rollBackUndoneMerge();
    /** A linked set's Keep ours of step `step` taken back, the step undone
     * (user, 2026-10-27; docs/TransactionLogJournal.md sec 39.4): the record
     * that took the branch in leaves the log, with the records after it and
     * the unnamed versions taken at them, so that the branch is asked again.
     * 1 taken back; 0 none of that step; -1 there and kept -- a row that
     * changed something came after it, or something stands on it.
     */
    int rollBackSetDecision(int step);

    /// A branch of another copy of the file, as importFork() can take it.
    struct ForkBranch
    {
        std::string name;
        /// The branch the copy's file reopens on: the one an import takes
        /// when none is named (sec 30.14 F6).
        bool current {false};
        bool closed {false};
        /// It shares no history with this file, and is offered all the same
        /// (sec 30.22): what it is now comes as a branch from nothing.
        bool independent {false};
        /// The row here its history parts from this file's, 0 when the two
        /// share none; and how many operations it has made since.
        int64_t base {0};
        size_t ahead {0};
    };
    /** The branches of the copy of this file at `path` (docs/TransactionLogJournal.md
     * sec 30.13, 30.14 F6): what importFork() offers. A file that carries no
     * history offers one thing, itself, under no name. Throws when the file
     * cannot be read, or is this document's own.
     */
    std::vector<ForkBranch> forkBranches(const std::string& path);
    /// What importFork() did.
    struct ImportResult
    {
        std::string branch;   ///< the branch here the rows went to
        std::string from;     ///< the copy's branch they came from
        int64_t base {0};     ///< the row here both histories hold
        size_t rows {0};      ///< rows brought over
        /// Rows with nothing to bring: records, and rows whose every value
        /// was derived.
        size_t skipped {0};
        /// The copy's named versions that came as versions of the branch (F5).
        size_t versions {0};
        /// The branch is an earlier import's, continued (F7).
        bool extended {false};
        /// The branch hangs off no row of this file (sec 30.22): the file
        /// shares no history with it, or names no save of it.
        bool independent {false};
        /// The copy's row the import stopped at, 0 when it took them all,
        /// and why (F8). The rows before it are in. -1 when what could not
        /// come is the file as found, which is a state and no row.
        int64_t stoppedAt {0};
        std::string reason;
        /// The copy's new objects whose names this file had given to others
        /// (sec 30.4 P4): its name, the one it came under.
        std::map<std::string, std::string> renamed;
        int64_t seq {0};      ///< the import's record, 0 when nothing came
    };
    /** Bring a branch of another copy of this file in as a branch here
     * (docs/TransactionLogJournal.md sec 30.13, 30.14): the copy's history is
     * read without its document, the newest row both hold found, and its
     * rows after that replayed -- in a document of their own at that row,
     * this one staying where it is -- each committed as a row of this log
     * under the author and the identity it had. Objects the copy made come
     * under new ids, and under new names where theirs are taken; derived
     * values are left out, and whoever merges the branch recomputes.
     *
     * `branch` names the copy's branch, the one its file reopens on when
     * empty. `sender` is who sent the file, when it was sent by a client
     * of a served document (sec 30.20 H7): the import's record names them.
     * The rows keep the authors the file gives them. The branch here is named after the file -- and after the
     * copy's branch when that is not its file's -- and a second import of
     * the same copy continues it. A row that cannot be applied ends the
     * import, the rows before it kept. Nothing is merged: that is
     * mergeBranch().
     *
     * A file that carries no history comes as one row (sec 30.19): the
     * difference between the file as it is and the state at the save its
     * `Version` names, on a branch from that save's row; brought again,
     * changed, as one more row on that branch. A file whose history is
     * there but is not its tip -- edited where there is no log -- comes as
     * the branch that was the file's, then that one row, then what it has
     * done since.
     *
     * A file that shares no history with this one -- none in its rows, no
     * save of this file's named by its `Version` -- comes all the same (sec
     * 30.22), as an independent branch: what it is, as one row on a branch
     * from nothing, an object of it taken for one of this file's where its
     * id and its name are that object's. mergeBranch() merges such a branch
     * by what the two documents hold, with no base to compare against.
     *
     * Throws when the file cannot be read, or a branch asked for by name
     * is not there or shares no history.
     */
    ImportResult importFork(const std::string& path, const std::string& branch = std::string(),
                            const std::string& sender = std::string());

    /** A branch of this file at row `base`, both copies' row, that brings
     * nothing (docs/TransactionLogJournal.md sec 35.15 G1): made for a file of a set
     * that brought nothing new but links one that did, so that its links can
     * name what that one came as -- else a top's branch shows, through it,
     * ours. Not switched to; named after `file`, its import record says so
     * (`links_only`). Not continued by a later import of the copy. Returns the
     * branch's name; throws as importFork() does.
     */
    std::string importLinksOnly(int64_t base, const std::string& file);

    /// What a save took of the file as another process left it (sec 29.8).
    struct SavePull
    {
        bool pulled {false};      ///< the file had moved, and was brought in
        std::string branch;       ///< the branch it came as
        size_t rows {0};          ///< rows the import brought
        bool merged {false};      ///< merged; the save then wrote it
        bool unchanged {false};   ///< the merge changed nothing here
        /// The conflicts that stopped the save, by key.
        std::vector<std::string> conflicts;
        /// Why not all of it came, which stopped the save; empty when it did.
        std::string stopped;
        double seconds {0};       ///< the import and the merge
    };
    /** The file on disk was written since this document last read or wrote
     * it (docs/TransactionLogJournal.md sec 29.7, 29.8): by another process, or by
     * anything else. One stat while the file is as it was left; a file only
     * touched -- its save id the one this document read or wrote -- is not.
     */
    bool isFileChangedElsewhere() const;
    /** The file on disk was changed so, and is another document by now, not
     * a later save of this one (docs/TransactionLogJournal.md sec 29.8,
     * register 1059): a save here is refused, nothing of it is merged. It is
     * this one when it has its id, a row of its history, a save id of its
     * log, or an object of it and the date it was made; and when it has no
     * id to tell by. Read once for each change of the file.
     */
    bool isFileAnotherDocument() const;
    /// What the last save of this document pulled; `pulled` false when it
    /// found the file as it had left it.
    const SavePull& lastSavePull() const;
    /// The branch whose merge a save stopped at, empty when none waits.
    std::string pendingSaveMerge() const;
    /// The other processes the marker beside the file says have it open.
    std::vector<std::string> fileOpeners() const;

    /// An imported branch that waits to be merged (sec 30.20 H1, 30.23).
    struct ImportRequest
    {
        std::string branch;                 ///< the branch here
        std::string file;                   ///< the file it came from
        std::string from;                   ///< the copy's branch, empty for a file with none
        std::vector<std::string> authors;   ///< who made its rows
        std::string sender;                 ///< who sent the file, when someone did (H7)
        double when {0};                    ///< when it was last brought
        size_t rows {0};                    ///< the operations it has to give
        /// The conflicts the merge's preview finds; -1 when it was not
        /// asked for, or could not be made.
        int conflicts {-1};
        bool independent {false};
        int64_t stoppedAt {0};
    };
    /** The requests (docs/TransactionLogJournal.md sec 30.20 H1): the branches an
     * import made that the branch this document is on has not taken. Not a
     * table: worked out from the branches' own marks and from what this
     * branch's history holds, each time. With `preview`, each is put to
     * previewMerge() -- one that has nothing to give is left out, and the
     * rest say how many conflicts it finds; that reads values, and costs
     * what a merge's preview costs.
     */
    std::vector<ImportRequest> importRequests(bool preview = true);

    /// A file someone sent to be merged, kept in the log (sec 30.29).
    struct SentFile
    {
        /// Its `request` row, as numbered now: a fast-forward gives a
        /// record another number, and the file goes with it.
        int64_t seq {0};
        std::string name;         ///< the file's name
        std::string hash;         ///< the blob that holds it
        int64_t size {0};
        std::string sender;       ///< who sent it
        std::string senderKind;   ///< how that name is known: Actor's kinds
        double when {0};          ///< when it came
        /// The branch it was brought in to; empty until it is. Its bytes
        /// are held until that branch is merged or deleted.
        std::string branch;
    };
    /** Keep `bytes`, a file someone sent to be merged, in the log
     * (docs/TransactionLogJournal.md sec 30.28, 30.29): a `request` row named
     * `name` under whoever acts, saying who sent it, and the bytes as one
     * blob. Nothing of the file is read -- not opened, not unpacked (sec
     * 30.20 H6). It is saved with the history and recovered with it.
     * Returns the row. Throws when the document keeps no log.
     */
    int64_t keepSentFile(const std::string& bytes, const std::string& name,
                         const std::string& sender = std::string(),
                         const std::string& senderKind = std::string());
    /// The same for a file already on disk at `path`, copied into the
    /// store without being read into memory: one that came in pieces
    /// (docs/TransactionLogJournal.md sec 32.37). `path` is left as it is.
    int64_t keepSentFileAt(const std::string& path, const std::string& name,
                           const std::string& sender = std::string(),
                           const std::string& senderKind = std::string());
    /// The sent files the log holds, oldest first.
    std::vector<SentFile> sentFiles();
    /// Let the file of row `seq` go unread, with a record saying so. False
    /// when none is held.
    bool dropSentFile(int64_t seq);
    /// Write the bytes of the file of row `seq` to `path`, as they came.
    void writeSentFile(int64_t seq, const std::string& path);
    /** Bring the file of row `seq` in: importFork() of its bytes, the
     * import's record naming the file and who sent it. The file stays held
     * until the branch it came to is merged into this one or deleted; one
     * that has nothing to give is let go at once.
     */
    ImportResult importSentFile(int64_t seq, const std::string& branch = std::string());
    /** Hold the file of row `seq` for `branch` of this file, as a file
     * brought in is held for the branch it came to: let go once that branch
     * is merged into this one or deleted (sec 30.29). A file of a set's
     * that only links of the branch name (sec 35 L5). False when no file is
     * held for the row, or there is no such branch.
     */
    bool holdSentFileFor(int64_t seq, const std::string& branch);

    /** Crash recovery (docs/TransactionLogJournal.md sec 25): make this new, empty
     * document what the session that crashed with transient directory
     * `oldDir` had -- its newest version, the log's tail replayed over it --
     * taking over that session's log and blobs, so undo and the log reach
     * across the crash. Nothing it writes is a transaction; one `recover`
     * row records it. False when `oldDir` holds no log.
     */
    bool recoverFromLog(const std::string& oldDir);
    /** Undo log row `seq` though it is not the last step (docs/TransactionLogJournal.md
     * sec 24.4): a new transaction, an undo step itself, applying the row
     * reversed. Refused, with the conflicts reported, when an op since
     * changed a property the row left in a state, a created object is
     * gone, or a removed object's name or id is taken. Derived values are
     * not restored; their owners are touched. Returns whether it ran.
     */
    bool undoLogged(int64_t seq);
    /** Undo several log rows as one step (docs/TransactionLogJournal.md sec 33.13):
     * one new transaction applying them reversed, newest first. A row is
     * refused as one alone is, except that what the other rows of the set
     * did is not held against it; if any is refused none is undone. The
     * step is named by what it undid and names no single row it inverts.
     */
    bool undoLogged(const std::vector<int64_t>& seqs);
    /// What a selective undo does with a property changed since the row
    /// set it (docs/HandsOnQueue.md entry 232)
    enum class UndoConflicts
    {
        /// Refuses the undo, as undoLogged() always has
        Refuse,
        /// Puts the row's value back over the later change ("undo anyway")
        Overwrite,
        /// Leaves the later change and takes back the rest ("skip")
        Skip,
    };
    /** undoLogged(seqs) with what to do with a property changed since.
     *
     * Only a property's value: a row whose object is gone, or whose
     * removed object's name or id is taken, is refused whichever is asked.
     */
    bool undoLogged(const std::vector<int64_t>& seqs, UndoConflicts conflicts);
    /** The log rows of the undo steps with transaction ids \a tids, newest
     * first: what undoLogged() takes. A step that is not on the undo stack,
     * or has no row, is left out.
     */
    std::vector<int64_t> logSeqsOf(const std::vector<int>& tids);

    /** How App reaches an object's view provider (docs/TransactionLogJournal.md
     * sec 24.9): the Gui registers a resolver; without one (FreeCADCmd)
     * view state is out of reach and left alone.
     */
    using ViewResolver = std::function<PropertyContainer*(const DocumentObject*)>;
    static void setViewResolver(ViewResolver resolver);
    /// The view provider of `obj`, or null.
    static PropertyContainer* viewOf(const DocumentObject* obj);
    /** Called when an implicit transaction opens outside any invocation
     * (docs/TransactionLogJournal.md sec 24.10): a GUI event that is not a command
     * has nothing that returns to close it. The Gui registers one that
     * commits the implicit transactions once control is back in its event
     * loop; without one (FreeCADCmd) the next invocation, explicit open,
     * save or close commits it, as before.
     */
    static void setImplicitCloser(std::function<void()> closer);
    /// Whether writes are recorded into transactions at all: undo is on,
    /// or the log is (which records without keeping undo steps).
    bool transactionsWanted() const;
    /// Commit the active transaction if it is an implicit one.
    void commitImplicitTransaction();

    /** Tell the manager which included files a save has to carry.
     *
     * Walks the properties of the given objects -- all of them when the list
     * is empty -- and broadcasts signalCollectFiles for the view tier. Runs
     * before anything is written: the content goes into the archive ahead of
     * everything that refers to it.
     */
    void collectFileBlobs(const std::vector<App::DocumentObject*>& objs = {}) const;
    /** Refuses the save in progress, or lets it go without the files that cannot be
     * read now, once every value has noted what it needs: by Save(), for a writer of
     * the mode "CheckFilesRead". `folder`: the one it writes, empty for an archive.
     */
    void checkFilesRead(const std::string& folder) const;
    /// The same of what is in getFilesNotRead(): thrown, or said where the save goes
    /// without them
    void refuseNotRead() const;
    /// Throws where one of them could not be read as a whole, for what has no place for
    /// its file as it is: a document of one file, a copy
    void refuseUnreadObjects(const std::vector<App::DocumentObject*>& objs) const;
    /// Looks again for the file of such an object, which may be back
    void findUnreadFiles() const;
    /// Adds to it what a disk did not give of the file the document was read from
    void noteNotGiven() const;
    /// A value of \a obj that could not be read at the open has been read since: the error
    /// that said so is over
    void readAfterAll(DocumentObject* obj);

    /** Schema versions this build can write, ascending, newest last.
     *
     * Explicit rather than a range: a version is writable only where the
     * writer can still produce that shape, which is not true of every version
     * the reader accepts.
     */
    static const std::vector<long>& getWritableSchemaVersions();
    /// Newest writable schema version.
    static long getCurrentSchemaVersion();
    /** The archive member a schema-5 file keeps its string table in
     * (docs/TransactionLogJournal.md sec 27.50 item 1), read before the objects.
     */
    static const char* stringTableName();
    /// The file a document saved as a folder keeps its history in, beside
    /// Document.xml (docs/TransactionLogJournal.md sec 38.9).
    static const char* historyFileName();
    /** What the last save to a folder wrote and kept (docs/TransactionLogJournal.md
     * sec 38.12): objects written, objects kept as the folder had them, and,
     * with FC_FOLDER_SAVE_CHECK set, the objects that would have been kept
     * whose file came out otherwise.
     */
    struct FolderSaveInfo
    {
        int written {0};
        int kept {0};
        /// The same for the view-provider files (sec 38.14).
        int viewsWritten {0};
        int viewsKept {0};
        bool checked {false};
        std::vector<std::string> differed;
    };
    const FolderSaveInfo& lastFolderSave() const;
    /** A folder save's view-provider files (docs/TransactionLogJournal.md sec
     * 38.14), for the Gui document. keepViewFile(): the file of `obj`'s view
     * provider, named `entry`, `head` what it says outside its properties,
     * is kept as the folder has it when nothing changed it since the
     * folder's last save; true when it is. viewFileWritten(): the entries
     * its write made from the writer's file `before` on, for the next save.
     * viewFileRead(): what an open of the folder read, for the first save
     * after it.
     */
    bool keepViewFile(Base::Writer& writer, const DocumentObject* obj, const std::string& entry,
                      const std::string& head) const;
    void viewFileWritten(Base::Writer& writer, const DocumentObject* obj,
                         const std::string& entry, const std::string& head,
                         std::size_t before) const;
    void viewFileRead(const DocumentObject* obj, const std::string& entry,
                      const std::string& head);
    /** A change to what `who`'s file holds -- an object, or a view provider
     * for its object (sec 38.14) -- that the next save of a folder must not
     * keep the old file over, whether the log records it or not.
     */
    void noteSavedChange(const TransactionalObject* who);
    /** What a write of `what` -- a property of this document, of one of its
     * objects or of a view provider of one -- does now, as WriteEffect bits
     * (WriteScope.h): whether it opens an undo step, is recorded in one,
     * changes the file, marks the document modified, is keyed by Record.
     * The one place a write is classified; ask it, do not test for a cause.
     */
    unsigned writeEffects(const Property& what) const;
    /// The same for a touch of one of its objects, or a purge of it
    unsigned touchEffects() const;
    /** `what` -- an object's property, or a view provider's -- was written:
     * says signalEdited when the write is an edit. An object's own writes
     * get here by themselves; a view provider calls it.
     */
    void noteChanged(const Property& what);
    /** `obj` was touched, or purged: said with signalTouchedObject or
     * signalPurgeTouchedObject, and -- the state being saved -- as an edit,
     * unless an Animation made it. Every touch goes through here.
     */
    void noteTouched(const DocumentObject& obj, bool purged = false);
    /// Schema version this document asks to be written with -- the user's
    /// cap, validated against the writable list, or the one a script's name
    /// asks for while that save runs.
    long getSaveSchemaVersion() const;
    /// Schema version one particular save actually comes out as. The cap
    /// answers "what may this document be?", this answers "what is this
    /// file?" -- kept apart because a save may leave out a half of the
    /// format it cannot carry (a split save shares no default block)
    /// without that changing the version the file is written under.
    long resolveSchemaVersion(const Base::Writer &writer) const;
    /** The file extension, without the dot, a document of `schema` is
     * written under: "TStd" for this fork's own format (5 and later), which
     * no other reader opens, "FCStd" for the standard one.
     */
    static const char* getFileExtension(long schema);
    /// The backup extension for a document file: "TBak" for a .TStd, "FCBak"
    /// for anything else.
    static const char* getBackupExtension(const std::string& file);
    /// Whether `ext` (no dot, any case) names a document file of any schema.
    static bool isDocumentExtension(const std::string& ext);
    /** The document file extensions, without the dot: the one a new document
     * is saved under first ("TStd"), then the others. What a file dialog or a
     * check of a file name takes, never a list of its own (register 473).
     */
    static std::vector<std::string> documentExtensions();
    /// A file dialog's pattern for a document file: "*.TStd *.FCStd".
    static std::string documentFilePattern();
    /// Whether `path` names a document file, by its extension.
    static bool isDocumentFile(const std::string& path);
    /** `file` with its document extension swapped for the one `schema` is
     * written under. A name with no document extension comes back as it is.
     */
    static std::string fileNameForSchema(const std::string& file, long schema);
    /** The other-schema sibling of a document file that exists on disk --
     * `Part.TStd` for `Part.FCStd` and the reverse -- or empty.
     */
    static std::string findSiblingFile(const std::string& file);
    //@}

    void Save (Base::Writer &writer) const override;
    void Restore(Base::XMLReader &reader) override;
    void SaveDocFile(Base::Writer &writer) const override;
    void RestoreDocFile(Base::Reader &reader) override;
    /// The file of one object is no XML, or is not there: it could not be read as a
    /// whole (whyUnread())
    void docFileNotThere(const Base::LostDocFile &file) override;

    bool removeDynamicProperty(const char* prop) override;
    App::Property* addDynamicProperty(
            const char* type, const char* name=0,
            const char* group=0, const char* doc=0,
            short attr=0, bool ro=false, bool hidden=false) override;

    /// returns the complete document memory consumption, including all managed DocObjects and Undo Redo.
    unsigned int getMemSize () const override;

    /** @name Object handling  */
    //@{
    /** Add a feature of sType with sName (ASCII) to this document and set it active.
     * Unicode names are set through the Label property.
     * @param sType       the type of created object
     * @param pObjectName if nonNULL use that name otherwise generate a new unique name based on the \a sType
     * @param isNew       if false don't call the \c DocumentObject::setupObject() callback (default is true)
     * @param viewType    override object's view provider name
     * @param isPartial   indicate if this object is meant to be partially loaded
     * @param preview     the object is what a tool shows of a thing not made
     *                    yet, and removes when it is done: it is in no undo
     *                    step, in no file and in no copy (register 1232). It
     *                    can not be made one, or made a real one, later.
     */
    DocumentObject *addObject(const char* sType, const char* pObjectName=nullptr,
            bool isNew=true, const char *viewType=nullptr, bool isPartial=false,
            bool preview=false);
    /** Add a feature of the given type to the document.
     *
     * The typed form of the call above; the type name is taken from T's own
     * registration. Additive: a call without an explicit T cannot pick this
     * one, so every existing call still resolves to the overload above.
     *
     * @tparam T          the type of created object
     * @param pObjectName if nonNULL use that name otherwise generate a new unique name based on \a T
     * @param isNew       if false don't call the \c DocumentObject::setupObject() callback (default is true)
     * @param viewType    override object's view provider name
     * @param isPartial   indicate if this object is meant to be partially loaded
     */
    template<typename T>
    T* addObject(const char* pObjectName = nullptr, bool isNew = true,
            const char* viewType = nullptr, bool isPartial = false);
    /** Add an array of features of the given types and names.
     * Unicode names are set through the Label property.
     * @param sType       The type of created object
     * @param objectNames A list of object names
     * @param isNew       If false don't call the \c DocumentObject::setupObject() callback (default is true)
     */
    std::vector<DocumentObject *>addObjects(const char* sType, const std::vector<std::string>& objectNames, bool isNew=true);
    /// Remove a feature out of the document
    void removeObject(const char* sName);

    /// Batch remove a number of objects
    void removeObjects(const std::vector<std::string> &objs);
    /** Query if the document is removing so as to delay property change notification
     *
     * The function will also queue the input property to notify change after all objects are moved by removeObjects()
     */
    static bool isRemoving(Property *);
    /** Query if the document is removing so as to delay property change notification
     */
    static void removePendingProperty(Property *);

    /** Query whether a class's recorded defaults are being read into a stand-in.
     *
     * The stand-in belongs to no document and stands for a class rather than
     * for anything in one, so a property landing in it has nobody to notify.
     * Saying so is not an optimisation: an object's reaction to its own
     * property changing is written for an object that is in a document, and
     * App::Link's dereferences one unconditionally.
     */
    static bool isRestoringDefaults();

    /** RAII for isRestoringDefaults(), shared by every block reader.
     *
     * The Gui document restores its view provider blocks into stand-ins of
     * its own, and a detached view provider's reaction to a property is no
     * more written for the occasion than a detached object's -- one guard,
     * both readers.
     */
    class AppExport RestoringDefaultsGuard {
    public:
        RestoringDefaultsGuard();
        ~RestoringDefaultsGuard();
        RestoringDefaultsGuard(const RestoringDefaultsGuard &) = delete;
        RestoringDefaultsGuard &operator=(const RestoringDefaultsGuard &) = delete;
    };

    /** RAII scope that answers isAnyRestoring() with true.
     *
     * For work that replays a load's record after the load itself has let
     * go -- the Gui document's deferred view provider drain. Everything
     * that keys off isAnyRestoring() treated the record's properties as a
     * restore when they were read eagerly; a slice replaying them later is
     * the same work and needs the same answer.
     */
    class AppExport RestoringScopeGuard {
    public:
        RestoringScopeGuard();
        ~RestoringScopeGuard();
        RestoringScopeGuard(const RestoringScopeGuard &) = delete;
        RestoringScopeGuard &operator=(const RestoringScopeGuard &) = delete;
    private:
        bool toggled;
    };

    /** RAII scope for view-side work replayed after a restore has finished.
     *
     * The eager load ran a view provider's updateData() per property while
     * the object was still restoring, and afterRestore() then purged what
     * those handlers touched -- per object, right before it announced the
     * object as finished (see the purgeTouched() call there). A recompute
     * purges its own the same way. So a handler that writes back while it
     * renders -- a page template noting the size of the SVG it just parsed --
     * cost the eager path nothing: the mark never outlived the load.
     *
     * The deferred view provider drain has no such window. It replays those
     * same handlers slices later, past every purge, where the identical
     * write leaves the document needing a recompute merely because it was
     * opened. Marking the objects as restoring again is not the answer:
     * handlers skip their real work while restoring -- rendering an SVG
     * template returns nothing at all -- which is what the catch-up exists
     * to do. This scope says the other half instead, "render, but do not
     * write": a change inside it does not touch its object, and names
     * itself in the document's report, so the handler that should not be
     * writing on a render is found by opening a file rather than by
     * attaching a debugger.
     */
    /** Let a command run, and stop it only if it really changes something.
     *
     * A command declares what it intends to alter in eType, and refusing
     * every command that declares AlterDoc was the first way this document
     * was protected during a live load or import. It is not a good test:
     * eType defaults to AlterDoc, so the great majority of commands claim to
     * alter the document whether or not they touch it, and 138 of them
     * overwrite it with a bare ForEdit and escape the gate entirely. The
     * declaration is simply not evidence, in either direction.
     *
     * So the question is asked where the answer is certain -- at the write.
     * While this guard is alive, any attempt to touch an object, change a
     * property of one, or add or remove an object of a document that is
     * still loading throws, saying why, before anything changes. A command
     * that only looks runs exactly as it always did, and needs no
     * declaration to be trusted.
     *
     * A refused edit leaves nothing behind: the outermost guard, as it ends,
     * aborts the active transaction if anything was refused while it stood,
     * so what the edit wrote before the refusal is rolled back and no undo
     * step is left. A guard is raised by Command::_invoke, after its
     * transaction's committer, and by the editors that write without a
     * command -- the property editor, the tree's rename, an expression
     * binding.
     *
     * What this cannot cover, and what a caller must still refuse by name:
     * an operation that mutates in bulk and would be left half-done by a
     * throw (undo and redo), and one that damages the document without
     * changing an object at all (revert, recompute, and quitting or saving
     * while its objects are still arriving).
     */
    class AppExport UserEditGuard {
    public:
        UserEditGuard();
        ~UserEditGuard();
        UserEditGuard(const UserEditGuard &) = delete;
        UserEditGuard &operator=(const UserEditGuard &) = delete;
    private:
        bool toggled;
        unsigned refusals; ///< checkUserEdit()'s count when this was raised
    };

    /** Scope in which the program fills a document in, whoever asked for it.
     *
     * A load is not a command's edit even when a command started it -- File >
     * Open, a recent file, a macro -- and the command's UserEditGuard is
     * still standing while the load creates the objects of a document that
     * carries LiveImport for exactly as long. Without this every object of a
     * file opened from the menu was refused and the document came up empty.
     *
     * It steps the guard down rather than exempting a restoring document: the
     * load pumps events, a command the user clicks meanwhile raises a guard
     * of its own inside this scope, and that one must still be refused.
     */
    class AppExport UserEditSuspend {
    public:
        UserEditSuspend();
        ~UserEditSuspend();
        UserEditSuspend(const UserEditSuspend &) = delete;
        UserEditSuspend &operator=(const UserEditSuspend &) = delete;
    private:
        bool saved;
    };

    /// Whether a user command is running inside a UserEditGuard.
    static bool isUserEditing();

    /** How many edits the guard has refused so far, in this process.
     *
     * Read-only. Process-wide, not per document or per guard: a count that
     * moved across a synchronous command means some guard refused something
     * while it ran, which is how a caller that catches Base::AbortException
     * tells the guard's refusal from another abort -- Esc cancelling a
     * recompute throws the same type, and a refusal raised inside Python comes
     * back as plain Base::AbortException, so the type cannot tell them apart.
     */
    static unsigned userEditRefusals();

    /** Throw if a user command is changing a document that is still filling.
     *
     * Called from the write paths. \a prop is null when the caller touched
     * the object rather than one of its properties, and \a obj may be null
     * for a change that is about the document itself.
     */
    static void checkUserEdit(const Document *doc, const DocumentObject *obj,
                              const Property *prop);

    class AppExport RestoreDrainGuard {
    public:
        explicit RestoreDrainGuard(Document *doc);
        ~RestoreDrainGuard();
        RestoreDrainGuard(const RestoreDrainGuard &) = delete;
        RestoreDrainGuard &operator=(const RestoreDrainGuard &) = delete;
    private:
        Document *doc;
        bool toggled;
    };

    /// What RestoreDrainGuard suppressed: how many changes, and up to ten
    /// distinct property names among them.
    struct RestoreDrainReport {
        std::size_t count = 0;
        std::vector<std::string> names;
        /// Set once a name is dropped, so a report can say that it is a sample
        bool truncated = false;
    };
    const RestoreDrainReport &getRestoreDrainReport() const;
    void clearRestoreDrainReport();
    /// Record a change suppressed by RestoreDrainGuard. Called from the touch
    /// paths; 'prop' is null when the caller touched the object directly.
    void reportRestoreDrainChange(const DocumentObject *obj, const Property *prop);

    /** Add an existing feature with sName (ASCII) to this document and set it active.
     * Unicode names are set through the Label property.
     * This is an overloaded function of the function above and can be used to create
     * a feature outside and add it to the document afterwards.
     * \note The passed feature must not yet be added to a document, otherwise an exception
     * is raised.
     */
    void addObject(DocumentObject*, const char* pObjectName=nullptr, bool activate=true);

    static void clearPendingRemove();

    /** Remove the objects removeObject() was asked for while they were edited,
     * those whose edit is over: each document's as an undo step of its own.
     * A document with a step open, or in the middle of a recompute or an undo,
     * is left for later.
     * \return whether any is left whose edit is over
     */
    static bool removeAfterEdits();


    /** Copy objects from another document to this document
     *
     * @param recursive: if true, then all objects this object depends on are
     * copied as well. By default \a recursive is false.
     *
     * @param returnAll: if true, return all copied objects including those
     * auto included by recursive searching. If false, then only return the
     * copied object corresponding to the input objects.
     *
     * @return Returns the list of objects copied.
     */
    std::vector<DocumentObject*> copyObject(
            const std::vector<DocumentObject*> &objs,
            bool recursive=false, bool returnAll=false);
    /** Move an object from another document to this document
     * If \a recursive is true then all objects this object depends on
     * are moved as well. By default \a recursive is false.
     * Returns the moved object itself or 0 if the object is already part of this
     * document..
     */
    DocumentObject* moveObject(DocumentObject* obj, bool recursive=false);
    /// Returns the active Object of this document
    DocumentObject *getActiveObject() const;
    /// Returns a Object of this document
    DocumentObject *getObject(const char *Name) const;
    /// Returns a Object of this document by its id
    DocumentObject *getObjectByID(long id) const;
    /// Returns true if the DocumentObject is contained in this document
    bool isIn(const DocumentObject *pFeat) const;
    /// Returns a Name of an Object or 0
    const char *getObjectName(DocumentObject *pFeat) const;
    /** A name no object of the document has. For a new object (`id` 0), also
     * none the file's name table gives another object, in any version or
     * branch (docs/TransactionLogJournal.md sec 27.40 item 3); an object coming
     * back under its id keeps its name when the document has it free.
     */
    std::string getUniqueObjectName(const char *Name, long id = 0) const;
    /** A new geometry id for `obj`, above `floor` -- the largest it holds --
     * and, when the document has a file history, above every id `obj` had
     * in any version or branch of the file (docs/TransactionLogJournal.md sec
     * 27.40 item 4). Sketcher's geometry ids.
     */
    long nextGeoId(const DocumentObject& obj, long floor) const;
    /** The next of a count `obj` keeps of what it numbers, above `floor` --
     * the largest number it holds -- and, when the document has a file
     * history, above every number it gave in any version or branch of the
     * file, whatever was deleted or undone since
     * (docs/TransactionLogJournal.md sec 39.5). `kind` tells the object's counts
     * apart, 0, 1, ... as its class has them: a body's sheet metal walls
     * and bends (docs/SheetMetal.md sec 12).
     */
    long nextObjectCount(const DocumentObject& obj, int kind, long floor) const;
    /** The numbers `obj` gave so far, which nextGeoId() and
     * nextObjectCount() count on from: its last geometry id as kind -1, and
     * the last of each kind it counts. A worker's recompute is given them, to
     * give the numbers this process would, and this process takes the ones it
     * gave (docs/WorkerProcess.md sec 36).
     */
    std::vector<std::pair<int, long>> givenNumbers(const DocumentObject& obj) const;
    /// The count `kind` of `obj` (-1 its geometry ids) raised to `last`; none goes down
    void noteGivenNumber(const DocumentObject& obj, int kind, long last) const;
    /// Returns a name of the form prefix_number. d specifies the number of digits.
    std::string getStandardObjectName(const char *Name, int d) const;
    /// Returns a list of document's objects including the dependencies
    std::vector<DocumentObject*> getDependingObjects() const;
    /// Returns a list of all Objects
    const std::vector<DocumentObject*> &getObjects() const;
    std::vector<DocumentObject*> getObjectsOfType(const Base::Type& typeId) const;
    /// Returns all object with given extensions. If derived=true also all objects with extensions derived from the given one
    std::vector<DocumentObject*> getObjectsWithExtension(const Base::Type& typeId, bool derived = true) const;
    std::vector<DocumentObject*> findObjects(const Base::Type& typeId, const char* objname, const char* label) const;
    /// Returns an array with the correct types already.
    template<typename T> inline std::vector<T*> getObjectsOfType() const;
    int countObjectsOfType(const Base::Type& typeId) const;
    /// Returns the number of objects of the given type.
    template<typename T> inline int countObjectsOfType() const;
    /// get the number of objects in the document
    int countObjects() const;
    //@}

    /** @name methods for modification and state handling
     */
    //@{
    /// Remove all modifications. After this call The document becomes Valid again.
    void purgeTouched();
    /// check if there is any touched object in this document
    bool isTouched() const;
    /// check if there is any object must execute in this document
    bool mustExecute() const;
    /// returns all touched objects
    std::vector<App::DocumentObject *> getTouched() const;
    /** Whether `obj` was touched when the file this document last read was
     * saved: its Object entry's Touched attribute. While the document is
     * restored every object is touched by the properties it reads, until
     * afterRestore() purges it -- after its onDocumentRestored() -- so
     * isTouched() cannot say that there.
     */
    bool wasSavedTouched(const DocumentObject* obj) const;
    /** Whether, of those, `obj` was written so only because it waits for what
     * it links to: that was touched, and neither it nor `obj` was written
     * since `obj` last ran. Said in the copy a worker opens, in no file.
     */
    bool wasSavedWaiting(const DocumentObject* obj) const;
    /// set the document to be closable, this is on by default.
    void setClosable(bool);
    /// check whether the document can be closed
    bool isClosable() const;
    /** Recompute touched features and return the number of recalculated features
     *
     * @param objs: specify a sub set of objects to recompute. If empty, then
     * all object in this document is checked for recompute
     */
    int recompute(const std::vector<App::DocumentObject*> &objs={},
            bool force=false,bool *hasError=nullptr, int options=0);
    /** Recompute an object and what it depends on if any of that still
     * waits for the migration recompute of its restore (ObjectStatus::
     * MigrationPending); nothing otherwise. Returns the number recomputed.
     */
    static int recomputeMigration(App::DocumentObject *obj);
    /** Recompute \a objs and nothing else: of what they depend on, only
     * what is among them. A paste makes what it pasted so (register 1003):
     * an object of the user's that waits, and that a pasted one refers to,
     * is not made on the way, and waits after it as before. Otherwise as
     * recompute(objs): nothing for a document that skips recomputes.
     */
    int recomputeAlone(const std::vector<App::DocumentObject*> &objs, bool *hasError=nullptr);
    /** Spell the names of a document that counts its string ids by the
     * strings' digests from here on (docs/StringTableContentIds.md sec 12):
     * its table switched, and every object whose shape names elements with
     * it marked for the migration recompute that makes the names again.
     * What the migration prompt does when the user accepts it. Returns the
     * number of objects marked; 0, and nothing done, for a table already
     * spelling digests.
     */
    int spellNamesByContent();
    /// Recompute only one feature
    bool recomputeFeature(DocumentObject* Feat,bool recursive=false);
    /// get the text of the error of a specified object
    const char* getErrorDescription(const App::DocumentObject*) const;
    /// set the text of the error of a specified object
    void setErrorDescription(App::DocumentObject *, const char *);
    /// set the text of the error of a specified object
    void setErrorDescription(App::Property *, const char *);
    /// The object is in error no longer: a result put back for it, by an
    /// undo say, is of a state it had none in
    void clearErrorDescription(App::DocumentObject *);
    /** @name Work a recompute left running
     * An object whose recompute returned with work still running -- a
     * TechDraw view's making on a thread -- whose failure, known later, is
     * that recompute's (docs/TechDrawErrors.md 3.5). Whoever started the
     * recompute and reports its end waits for these: the migration
     * prompt's error box. An object removed from the document ends its own.
     */
    //@{
    void addLateWork(App::DocumentObject *);
    void endLateWork(App::DocumentObject *);
    std::vector<App::DocumentObject*> getLateWork() const;
    /// Errors ever logged (setErrorDescription, a failed execute()): grown
    /// since a recompute began, something in it failed
    unsigned long getRecomputeLogAdded() const;
    //@}
    /// return the status bits
    bool testStatus(Status pos) const;
    /// set the status bits
    void setStatus(Status pos, bool on);
    //@}


    /** @name methods for the UNDO REDO and Transaction handling
     *
     * Introduce a new concept of transaction ID. Each transaction must be
     * unique inside the document. Multiple transactions from different
     * documents can be grouped together with the same transaction ID.
     *
     * When undo, Gui component can query getAvailableUndo(id) to see if it is
     * possible to undo with a given ID. If there more than one undo
     * transactions, meaning that there are other transactions before the given
     * ID. The Gui component shall ask user if they want to undo multiple steps.
     * And if the user agrees, call undo(id) to unroll all transaction before
     * and including the one with the given ID. Same applies for redo.
     *
     * The new transaction ID describe here is fully backward compatible.
     * Calling the APIs with a default id=0 gives the original behavior.
     */
    //@{
    /// switch the level of Undo/Redo
    void setUndoMode(int iMode);
    /// switch the level of Undo/Redo
    int getUndoMode() const;
    /// switch the transaction mode
    void setTransactionMode(int iMode);
    /** Open a new command Undo/Redo, an UTF-8 name can be specified
     *
     * @param name: transaction name
     *
     * This function calls App::Application::setActiveTransaction(name) instead
     * to setup a potential transaction which will only be created if there is
     * actual changes.
     */
    void openTransaction(const char* name=nullptr);
    /// Rename the current transaction if the id matches
    void renameTransaction(const char *name, int id);
    /// Commit the Command transaction. Do nothing If there is no Command transaction open.
    void commitTransaction();
    /// Abort the actually running transaction.
    void abortTransaction();
    /// Check if a transaction is open
    bool hasPendingTransaction() const;
    /** Whether the open transaction is an implicit one: a write outside any
     * step opened it, and it is committed as soon as one is opened.
     */
    bool isPendingTransactionImplicit() const;
    /// Return the undo/redo transaction ID starting from the back
    int getTransactionID(bool undo, unsigned pos=0) const;
    /** Return the ID of the transaction this document is currently taking part in
     * Upstream's spelling for "is a transaction open here"; it answers with the
     * open transaction's ID, else the application-wide active transaction's,
     * else zero. See hasPendingTransaction() for the boolean form.
     */
    int getBookedTransactionID() const;
    /// Check if a transaction is open and its list is empty.
    /// If no transaction is open true is returned.
    bool isTransactionEmpty() const;
    /// Set the Undo limit in Byte!
    void setUndoLimit(unsigned int UndoMemSize=0);
    /// Returns the actual memory consumption of the Undo redo stuff.
    unsigned int getUndoMemSize () const;
    /// Set the Undo limit as stack size
    void setMaxUndoStackSize(unsigned int UndoMaxStackSize=20);
    /// Set the Undo limit as stack size
    unsigned int getMaxUndoStackSize()const;
    /// Remove all stored Undos and Redos
    void clearUndos();
    /// Returns the number of stored Undos. If greater than 0 Undo will be effective.
    int getAvailableUndos(int id=0) const;
    /// Returns a list of the Undo names
    std::vector<std::string> getAvailableUndoNames() const;
    /// Will UNDO one step, returns False if no undo was done (Undos == 0).
    bool undo(int id=0);
    /// Returns the number of stored Redos. If greater than 0 Redo will be effective.
    int getAvailableRedos(int id=0) const;
    /// Returns a list of the Redo names.
    std::vector<std::string> getAvailableRedoNames() const;
    /// The steps getAvailableUndoNames() names, newest first
    std::vector<UndoStep> getAvailableUndoSteps() const;
    /// The steps getAvailableRedoNames() names, the next to redo first
    std::vector<UndoStep> getAvailableRedoSteps() const;
    /** Steps \a ids, of either stack, made one group: the steps of an
     * edit ended with OK (docs/MultiViewEdit.md sec 12.11), which one
     * undo takes together and one redo brings back. Implicit steps are
     * not marked: they go with the step they ride on. False, marking
     * nothing, for fewer than two steps.
     */
    bool groupSteps(const std::vector<int>& ids);
    /** The steps on the undo stack that stand in the way of the undo just
     * refused (docs/MultiViewEdit.md sec 12.11): one that changed since a
     * property the step undone set, linked to an object it made, or set a
     * reference its undo would break -- whoever's, each with its author.
     */
    std::vector<UndoStep> stepsInTheWay() const;
    /** Undo steps \a ids of the undo stack, each with the implicit steps
     * riding on it, newest first, whoever's -- the caller has asked whoever
     * had to be asked -- as one run: all of them or none. "Undo with them":
     * an edit with the steps in its way.
     */
    bool undoSteps(const std::vector<int>& ids);
    /// The steps the next undo (or redo) of whoever acts takes, by id
    /// (docs/MultiViewEdit.md sec 12.11): a step with the implicit ones
    /// riding on it, or a group; \a skip as for undoSkipping()
    std::vector<int> getRunIds(bool undo, int skip = 0) const;
    /** Step \a id of the undo stack, whoever's: \a out its name, group
     * and, when not the one asking's, its author. False for no such step.
     */
    bool stepInfo(int id, UndoStep& out) const;
    /// The view step \a id is listed in (Transaction::View, docs/MultiViewEdit.md
    /// sec 12.9): 0 for none, which every view lists; -1 for no such step
    int stepView(int id) const;
    /** The next undo with what was changed since by others left as it is
     * now ("keep theirs", sec 12.11): a property a step made since set
     * again keeps that step's value, the rest goes back. A link or a
     * reference made since still refuses it.
     */
    bool undoKeepingTheirs(int skip = 0);
    /// Will REDO one step, returns False if no redo was done (Redos == 0).
    bool redo(int id=0) ;
    /** Whether the next undo (or redo) of whoever acts goes through the log
     * (docs/TransactionLogJournal.md sec 30.10): someone has written since the
     * step, so it is taken back as a transaction of its own, with a
     * recompute of what it leaves to one. A caller holding a
     * TransactionGuard lets go of it first: the guard defers the touches a
     * recompute works from.
     */
    bool stepNeedsLog(bool undo, int skip = 0) const;
    /** undo() and redo() leaving the `skip` newest steps of whoever acts
     * where they are (docs/TransactionLogJournal.md sec 33.11): for a step that was
     * refused and is gone past. The step taken has others above it, so it
     * goes through the log, and is refused in its turn where what it left
     * was changed since.
     */
    bool undoSkipping(int skip);
    bool redoSkipping(int skip);
    /** After a run of undos or redos, taken once it is all taken: with
     * DocumentParams RecomputeOnUndo on, the document recomputed when it
     * has objects to recompute (docs/MultiViewEdit.md sec 12.10). Returns
     * whether it was. With \a always, whatever the preference: a drawing
     * page's own undo. An object that only stays in error, nothing it reads
     * written by the undo, calls for none and is not made again in one.
     */
    bool recomputeAfterUndo(bool always = false);
    /// Why the last undo() or redo() was refused, empty when it was not.
    const std::string& undoRefusal() const;
    /// returns true if the document is in an Transaction phase, e.g. currently performing a redo/undo or rollback,
    /// or replaying transaction log rows (a branch switch, a crash recovery)
    bool isPerformingTransaction() const;
    /// Whether that is a step being cancelled, and not one undone or redone
    bool isRollingBack() const;
    /// Set LibraryPaths as bookkeeping: no transaction, no remap
    /// (docs/LibraryPaths.md 3.2, Q3).
    void setLibraryPathsQuietly(std::map<std::string, std::string>&& map);
    /** Whether the document is being rebuilt from its transaction log: a
     * branch switch or a crash recovery replaying rows, or a restore to a
     * version (docs/TransactionLogJournal.md sec 27.67). What it writes comes from
     * the log, and an object that makes objects of its own on demand -- an
     * Origin its axes and planes -- must wait for the log to supply them.
     */
    bool isReplaying() const;
    /** A worker's copy moved to a newer version through the log's rows
     * (WorkerPool, docs/WorkerProcess.md sec 58): _moveAlongLog() with
     * isMovingAlongLog() true while it runs. Each value it restores is one
     * the document had, checked when it was made, as with an undo: a value's
     * own check on setting -- a shape's BRepCheck, its fix -- is not run
     * again. Not a replay (isReplaying): a value the log lacks still refuses
     * the move, and the worker opens the version whole.
     */
    bool moveAlongLogQuietly(int64_t fromHead, int64_t toSeq, TransactionLog* through);
    bool isMovingAlongLog() const;
    /** Rows or a state are being written into this document: another copy's
     * (a fork's import, a linked set: docs/TransactionLogJournal.md sec 30.13,
     * 37.10), a version's or a branch's (a restore, a merge: sec 39.21).
     * What they make, they say, and nothing is to be made on the
     * side -- an origin's lazy features, made when a value of theirs is
     * read for. Unlike isReplaying(), the rows are recorded.
     */
    bool isWritingForeign() const;
    /// \internal add or remove property from a transactional object
    void addOrRemovePropertyOfObject(TransactionalObject*, Property *prop, bool add);
    //@}

    /** @name dependency stuff */
    //@{
    /// write GraphViz file
    void writeDependencyGraphViz(std::ostream &out);
    /// checks if the graph is directed and has no cycles
    bool checkOnCycle();
    /// get a list of all objects linking to the given object
    std::vector<App::DocumentObject*> getInList(const DocumentObject* me) const;

    /// Option bit flags used by getDepenencyList()
    enum DependencyOption {
        /// Return topological sorted list
        DepSort = 1,
        /// Do no include object linked by PropertyXLink, as it can handle external link
        DepNoXLinked = 2,
        /// Raise exception on cycles
        DepNoCycle = 4,
    };
    /** Get a complete list of all objects the given objects depend on.
     *
     * This function is defined as static because it accepts objects from
     * different documents, and the returned list will contain dependent
     * objects from all relevant documents
     *
     * @param objs: input objects to query for dependency.
     * @param options: See DependencyOption
     */
    static std::vector<App::DocumentObject*> getDependencyList(
            const std::vector<App::DocumentObject*> &objs, int options=0);

    std::vector<App::Document*> getDependentDocuments(bool sort=true);
    static std::vector<App::Document*> getDependentDocuments(std::vector<App::Document*> docs, bool sort);

    // set Changed
    //void setChanged(DocumentObject* change);
    /// get a list of topological sorted objects (https://en.wikipedia.org/wiki/Topological_sorting)
    std::vector<App::DocumentObject*> topologicalSort() const;
    /// get all root objects (objects no other one reference too)
    std::vector<App::DocumentObject*> getRootObjects() const;
    /** get all tree-root objects, i.e. those referenced only by App::Links
     *
     * getRootObjects() returns the roots of the dependency graph, so an object
     * a Link points at is not one. For the tree-level roots, an object whose
     * every parent is a Link still counts as a root.
     */
    std::vector<App::DocumentObject*> getRootObjectsIgnoreLinks() const;
    /// get all possible paths from one object to another following the OutList
    std::vector<std::list<App::DocumentObject*> > getPathsByOutList
    (const App::DocumentObject* from, const App::DocumentObject* to) const;
    //@}

    /** Called by a property during save to store its StringHasher
     *
     * @param hasher: the input hasher
     * @return Returns a pair<bool,int>. The boolean indicates if the
     * StringHasher has been added before. The integer is the hasher index.
     *
     * The StringHasher object is designed to be shared among multiple objects.
     * We must not save duplicate copies of the same hasher, and must be
     * able to restore with the same sharing relationship. This function returns
     * whether the hasher has been added before by other objects, and the index
     * of the hasher. If the hasher has not been added before, the object must
     * save the hasher by calling StringHasher::Save
     */
    std::pair<bool,int> addStringHasher(const StringHasherRef & hasher) const;

    /** Called by property to restore its StringHasher
     *
     * @param index: the index previously returned by calling addStringHasher()
     * during save. Or if is negative, then return document's own string hasher
     * if UseHasher is True
     *
     * @return Return the resulting string hasher.
     *
     * The caller is responsible for restoring the hasher if the caller is the first
     * owner of the hasher, i.e. if addStringHasher() returns true during save.
     */
    StringHasherRef getStringHasher(int index=-1) const;
    /** The external marker a name of this document's gets where a shape of
     * it crosses into the table `hasher` of another document
     * (docs/TransactionLogJournal.md sec 27.76 item 4): `;:X#<id>`, `<id>` being
     * this document's Uid as a string of `hasher`, so a stored name says
     * which document even when the crossing object is gone.
     */
    std::string externalTagPostfix(const StringHasherRef &hasher) const;

    /// Return the document's own hasher regardless of UseHasher
    StringHasherRef getHasher() const;

    /** Return the links to a given object
     *
     * @param links: holds the links found
     * @param obj: the linked object. If NULL, then all links are returned.
     * @param option: @sa App::GetLinkOption
     * @param maxCount: limit the number of links returned, 0 means no limit
     * @param objs: optional objects to search for, if empty, then all objects
     * of this document are searched.
     */
    void getLinksTo(std::set<DocumentObject*> &links,
            const DocumentObject *obj, int options, int maxCount=0,
            const std::vector<DocumentObject*> &objs = {}) const;

    /// Check if there is any link to the given object
    bool hasLinksTo(const DocumentObject *obj) const;

    /// Called by objects during restore to ask for recompute
    void addRecomputeObject(DocumentObject *obj);

    const std::string &getOldLabel() const {return oldLabel;}

    /// Function called to signal that an object identifier has been renamed
    void renameObjectIdentifiers(const std::map<App::ObjectIdentifier, App::ObjectIdentifier> & paths, const std::function<bool(const App::DocumentObject*)> &selector = [](const App::DocumentObject *) { return true; });

    PyObject *getPyObject() override;

    std::string getFullName(bool python=false) const override;

    App::Document *getOwnerDocument() const override;

    /// Indicate if there is any document restoring/importing
    static bool isAnyRestoring();

    /// Indicate if there is any document recomputing
    static bool isAnyRecomputing();

    long getLastObjectId() const;
    void setLastObjectId(long id); 

    /// Return a revision number that will change on object addition or removal
    long getRevision() const;

    std::pair<long, long> treeRanks() const;
    void reorderObjects(const std::vector<App::DocumentObject *> &objs, App::DocumentObject *before);

    void afterImport(App::DocumentObject *obj);

    friend class Application;
    /// Application::markStepDiscrete() on this document's transaction \a id
    void _markStepDiscrete(int id);
    /// because of transaction handling
    friend class TransactionalObject;
    friend class DocumentObject;
    friend class Transaction;
    friend class TransactionDocumentObject;
    /// takes versions of the log for its workers (docs/WorkerProcess.md)
    friend class WorkerPool;

    /// Destruction
    ~Document() override;

protected:
    /// Construction
    explicit Document(const char *documentName = "");

    bool afterRestore(bool checkPartial=false);
    bool afterRestore(const std::vector<App::DocumentObject *> &, bool checkPartial=false);

    void readObject(Base::XMLReader &reader);
    void writeObject(Base::Writer &writer, App::DocumentObject *obj) const;

    /** The shared default block, written once per object class.
     *
     * buildDefaults picks the classes worth a block, builds a stand-in for
     * each, and records what its eligible properties serialize to
     * (App::SharedDefaults) -- the stand-in itself does not outlive the
     * recording. saveDefaults writes those records; every object of the
     * class is then pointed at its record and saves only what differs from
     * it, byte for byte. See App::SharedDefaults for the mechanism, and
     * writeObjects for what it buys.
     */
    void buildDefaults(Base::Writer &writer,
            const std::vector<App::DocumentObject*>& obj,
            std::map<std::string, SharedDefaults> &defaults) const;
    void saveDefaults(Base::Writer &writer,
            const std::map<std::string, SharedDefaults> &defaults) const;
    /// Read the block, and work out what of it this build does not already produce.
    void restoreDefaults(Base::XMLReader &reader, int count);
    /// Paste that difference onto an object, before its own properties are read.
    void applyDefaults(DocumentObject *obj);

    void _removeObject(DocumentObject* pcObject);
    void _addObject(DocumentObject* pcObject, const char* pObjectName);
    /// The UID of an object just given its id (docs/TransactionLogJournal.md sec 36.3).
    void _giveObjectUid(DocumentObject* pcObject, bool freshId, const std::string& name);
    /// The clashes of an import taken as its scope says (sec 36.4); the
    /// objects brought, an assigned one's copy replaced by the live one.
    std::vector<DocumentObject*> _settleImportClashes(std::vector<DocumentObject*> objs);
    std::vector<DocumentObject*> _importObjects(Base::XMLReader& reader);
    /// What the UID of an object of a file from before UIDs is (sec 36 U3).
    std::string _derivedObjectUid(long id, const std::string& name) const;
    /// The objects just read take the UID they carry as `_ObjectUUID`
    /// where theirs came from nothing (sec 36.7).
    void _adoptCarriedUids(const std::vector<DocumentObject*>& objs);
    /// checks if a valid transaction is open
    void _checkTransaction(DocumentObject* pcDelObj, const Property *What, int line);
    void breakDependency(DocumentObject* pcObject, bool clear);
    /// Break the links an undo or a redo has written back to previews that
    /// were removed since: their steps do not have the object
    void dropLinksToGonePreviews();
    static std::vector<DocumentObject*>
        withoutPreviews(const std::vector<DocumentObject*>& objs);
    std::vector<App::DocumentObject*> readObjects(Base::XMLReader& reader);
    void writeObjects(const std::vector<App::DocumentObject*>&, Base::Writer &writer) const;
    bool saveToFile(const char* filename) const;

    void onBeforeChange(const Property* prop) override;
    void onChanged(const Property* prop) override;
    /// callback from the Document objects before property will be changed
    void onBeforeChangeProperty(const TransactionalObject *Who, const Property *What);
    /// callback from a Document object before its freeze is changed
    void onBeforeChangeFreeze(const DocumentObject *Who);
    /// callback from the Document objects after property was changed
    void onChangedProperty(const DocumentObject *Who, const Property *What);
    /// helper which Recompute only this feature
    /// @return 0 if succeeded, 1 if failed, -1 if aborted by user.
    int _recomputeFeature(DocumentObject* Feat);
    void _clearRedos();
    /// Destroy all undo and redo steps, one still open with them, which is
    /// not committed: it goes on in the other documents it is open in
    void _dropSteps();
    /// Sec 30.10: the redo steps of whoever acts, which a new step of
    /// theirs ends; every one when the log is off.
    void _clearMyRedos();
    /// What one undo (or redo) of whoever acts takes, in the order it is
    /// taken (docs/TransactionLogJournal.md sec 33.4): the user's step with the
    /// implicit ones that go with it. Empty for nothing to take.
    std::vector<Transaction*> _myRun(bool undo, int skip = 0) const;
    /// Take the steps of _myRun(); false when there is none or one refused.
    bool _takeRun(bool undo, int skip = 0);
    /// Take the one undo (or redo) step of `id`, from its copies or through
    /// the log; false when refused.
    bool _takeStep(bool undo, int id);
    /// Whether a step of `run`, taken in its order from where the document
    /// stands, goes through the log.
    bool _runNeedsLog(const std::vector<Transaction*>& run) const;
    /// Whether the undo of the view asking lists \a step (UndoViewScope)
    bool stepListed(const Transaction& step) const;
    /// Whether undo() would take the open step, closed now, back for who acts:
    /// its author, in a view that lists it
    bool _openStepIsMine() const;
    /// Whether `step` can be applied as it is: the document is in the state
    /// the step left.
    bool _atState(const Transaction* step) const;
    /// Take `step` back through the log as a transaction of its own; false
    /// when refused. It leaves a cold step on the other stack.
    bool _revertStep(bool undo, Transaction* step);
    /// Take steps \a ids, all or none (the body of _takeRun)
    bool _takeIds(bool undo, const std::vector<int>& ids);
    /// What a cold step reverts (docs/TransactionLogJournal.md sec 24.3), read
    /// from the log and checked against the document before anything moves.
    struct ColdRevert;
    /// Links made after row \a seq to an object it made (sec 12.11)
    std::string linksMadeSince(TransactionLog& log, int64_t seq, ColdRevert& revert);
    /// Read and check the revert of cold `step`; false, with the reason
    /// reported, when it cannot be applied -- the undo is then refused.
    bool _prepareRevert(int64_t seq, const std::string& name, ColdRevert& revert);
    /// Apply a checked revert, recorded into the open undo record.
    void _applyRevert(ColdRevert& revert);
    /// Log the inverse an undo or redo just recorded (docs/TransactionLogJournal.md
    /// sec 24.2); `applied` is the step it applied, `cold` its revert when
    /// it was a cold one.
    void logInverse(const Transaction& applied, const char* kind,
                    const ColdRevert* cold = nullptr);
    /// Write version `num` out as an unpacked project; returns its directory.
    std::string _materialiseVersion(int64_t num, const std::string& where = std::string());
    /// `blobsInStore`: a schema-5 version's blobs go into the file's blob
    /// store, not onto disk, for a document that restores from that store
    /// (docs/TransactionLogJournal.md sec 27.25 item 2).
    static std::string materialiseVersion(TransactionLogCore& log, int64_t num,
                                          const std::string& dir, bool blobsInStore = false);
    /// Apply the log's rows after `after` forward, folded (sec 25.2 item
    /// 3); returns the rows applied and sets `last` to the last one.
    /// `head` 0 is the log's head; with `whole`, a row that cannot be applied
    /// stops the replay with `*whole` false instead of ending it early.
    size_t _replayLog(int64_t after, int64_t& last, int64_t head = 0, bool* whole = nullptr);
    /// The undo and redo stacks the rows after `after` on the current
    /// branch's chain leave, as cold stubs.
    void _rebuildUndoFromLog(int64_t after = 0);
    /** What a walk to another state could not make what the log has: an
     * object, or a property of it. The one place all of them go through:
     * onto the list of the restore in progress (DocumentP::notRestored),
     * each once, or said as an error of the walk, `doing`.
     */
    void _notRestored(const char* doing, long id, const std::string& object,
                      const std::string& property, bool view, const std::string& why);
    /// `prop` made `value`. In a restore that keeps a list, one that cannot
    /// be is `now` again, what it had, and throws why
    void _putValue(Property& prop, const CapturedValue& value, const CapturedValue& now);
    /// Make this document what `version` (a scratch document holding a
    /// version) is, recorded into the open transaction (sec 24.5); the view
    /// providers too when `views`, or under ViewObjectTransaction.
    void _applyVersion(Document& version, bool views = false,
                       const std::map<std::string, std::string>* names = nullptr);
    /// Version `num` read into a document of its own as openFileVersion()
    /// reads one -- joined to this file's history, blobs by hash, no view,
    /// no log (sec 27.60) -- handed to `fn`, and closed.
    void _readVersion(int64_t num, const std::function<void(Document&)>& fn);
    /// The same, left open and the caller's to close: named after this
    /// document with `stem`. With `active` it is left the active document,
    /// as a new one is; else the one that was is handed back.
    Document* _openReadVersion(int64_t num, const std::string& stem, bool active);
    /// Restore this new document from `dir`, a materialised version of the
    /// file `history` records, as a version document named `fileName`.
    void _restoreAsVersion(const std::shared_ptr<FileHistory>& history, const std::string& dir,
                           const std::string& fileName,
                           const std::vector<std::string>& objNames = {});
    /// Sec 27.7: share `history`, another document's of the same file.
    void _joinHistory(const std::shared_ptr<FileHistory>& history);
    /// `cause`: what the version is marked as taken by -- "auto" for the
    /// cadence (register 342), "" for the rest
    int64_t _snapshotToLog(const char* kind, const char* cause = "");
    /// openFileVersion() once it is known no open document is the version.
    static Document* _openVersionDocument(const std::shared_ptr<FileHistory>& history,
                                          const LogVersion& version, bool createView,
                                          const Document* from, bool frozen,
                                          const std::vector<std::string>& objNames = {});
    /// The log's head was moved (sec 30.4 P1, a fast-forward): the
    /// document follows from the state at row `from`, with nothing recorded.
    void _followHead(int64_t from);
    /// The document an import's rows are replayed in (docs/TransactionLogJournal.md
    /// sec 30.15): the one holding branch `mine`, or that branch opened; with
    /// no branch yet, a version document moved to row `base` and put on a
    /// new branch named `stem`, which `mine` becomes. `scratch` says it was
    /// opened for the import, and is the import's to close.
    Document* _importReplay(int64_t base, const std::string& stem, LogBranch& mine, bool& scratch);
    /// The end of an import: its record on the branch, the maps kept with the
    /// branch (`keep`), the replay's document left as a version and closed.
    void _finishImport(Document* replay, bool scratch, int64_t branch, const std::string& file,
                       const std::string& record, const std::string& keep, ImportResult& result);
    /// Make this document what `from`, a document of another copy of the
    /// file, is (sec 30.19), recorded into the open transaction; the maps
    /// are added to. Throws when something of it cannot come. `same` are
    /// the objects of the other copy that are objects of this file (sec
    /// 30.33), by its id for each: one not here comes under its own id.
    void _applyForeignState(Document& from, std::map<long, long>& ids,
                            std::map<std::string, std::string>& names,
                            std::map<std::string, std::string>& renamed,
                            const Document* kin = nullptr,
                            const std::map<long, long>* same = nullptr);
    /// _applyForeignState() as one row of this document's log, the file its
    /// author. False, the row rolled back and `result` saying why, when it
    /// could not come.
    bool _importStateRow(Document& from, const std::string& file, std::map<long, long>& ids,
                         std::map<std::string, std::string>& names, ImportResult& result,
                         const Document* kin = nullptr,
                         const std::map<long, long>* same = nullptr);
    /// importFork() of a file with no history (sec 30.19): one row against
    /// the save its `Version` names.
    /// Let go every sent file whose branch was merged into this one or is
    /// gone (sec 30.29).
    void _releaseSentFiles();
    ImportResult _importState(const std::string& path, const std::string& file,
                              const std::string& saveId, const std::string& hash,
                              const std::string& sender, int64_t baseSeq = 0);
    /// Sec 29.8: the file as this document now leaves it, or reads it.
    void _noteDiskState(const std::string& file);
    /// Sec 29.8: the file moved under this document: bring it in and merge
    /// it, before the save writes. Throws when the merge conflicts.
    void _pullFromDisk(const std::string& file);
    /// The document at `file` is not this one, whoever saved it last
    bool _isAnotherDocument(const std::string& file) const;
    /// Sec 26: refuse a branch operation in the middle of something else;
    /// an implicit transaction is committed first.
    void _checkBranchable(const char* what);
    /// Sec 26: the tip snapshotted and the last id kept, before leaving.
    void _leaveBranch();
    /// Sec 26: the state at the log's head, checked out in place, unrecorded.
    void _checkoutHead(int64_t fromHead = -1);
    /// Move the document from the state at row `fromHead` to the state at
    /// row `toSeq` through the rows between them (sec 27.34); false when a
    /// row cannot be reverted or applied, or the chains do not meet. The
    /// rows and values are read from `through` where given, a log of the
    /// same file: a document read with none (_openReadVersion) moved by
    /// another's (sec 32.33). `letGo`, where given, gets the objects touched
    /// because the log no longer has a value a recompute wrote of theirs.
    bool _moveAlongLog(int64_t fromHead, int64_t toSeq, bool views,
                       TransactionLog* through = nullptr, std::set<long>* letGo = nullptr);
    /// Sec 26: the undo stacks of the branch arrived on. The id counter is
    /// the file's and does not move (sec 27.40 item 1).
    void _arriveOnBranch();
    /// The document's ids and names, into the file's history just joined.
    void _noteObjectsInHistory() const;
    /// The object ids the ops of `rows` name: taken before they go.
    std::set<long> _objectIdsOfRows(const std::vector<int64_t>& rows);
    /** After rows went (sec 27.48): how many of `named`, the objects their
     * ops named, nothing refers to now -- no op left names it, no document
     * of the file holds it; versions are not read, hence an estimate --
     * added to the file's estimate in bytes, and compactFileState() run
     * when that and the strings nothing holds reach TransactionLogCompactSize.
     */
    CompactEstimate _noteDroppedRows(const std::set<long>& named);
    /** The string table as the file's member (docs/TransactionLogJournal.md sec
     * 27.50 item 1), compacted first (item 4, 27.51 Q3): the whole table,
     * written after Document.xml and named here with its content hash; or,
     * snapshotting for the log, named and not written (item 2).
     */
    void _saveStringTable(Base::Writer& writer);
    /// Read the member `read` was named to, before the objects -- or not,
    /// when the log or an earlier open has the table in memory (item 3).
    void _restoreStringTable(Base::XMLReader& reader, StringHasher& read);
    /** Drop the strings of the document's hasher that nothing in memory
     * holds and, when it is the file's, no retained version or value of the
     * log uses (item 4): from memory and from the store. Keep-all keeps
     * every one. Returns how many went.
     */
    std::size_t _compactStrings();
    /// Keep at most UndoMaxStackSize steps of `stack` hot (sec 24.3): with
    /// the log, the oldest beyond it become cold stubs; without it, they go.
    /// The undo stack only: its steps are deleted oldest first, the order
    /// that never touches an object an older step already destroyed, and
    /// the redo stack cannot be trimmed from its far end in that order.
    /// Delete a transaction, draining the log's queue first when that
    /// destroys an object a queued copy may link to.
    void _deleteTransaction(Transaction* t);
    void _trimHotWindow(std::list<Transaction*>& stack, std::map<int, Transaction*>& map);
    /// Fold the transaction just committed into the step before it when
    /// both wrote the one same property by hand, within the coalescing
    /// window (docs/TransactionLogJournal.md sec 37.4 P4): its rows and its undo
    /// step become the earlier one's. True when folded; the caller then
    /// drops `later`.
    bool _coalesceStep(Transaction* later);
    /// Without a log (docs/MultiViewEdit.md sec 12.2 rule 7): an implicit
    /// step just committed with no step of the user's under it, nothing
    /// undoes, or one that follows an implicit step, folded into it. True
    /// when dropped or folded; the caller then drops `later`.
    bool _foldImplicit(Transaction* later);
    /// The commit of the step open that was asked while the document
    /// recomputed (DocumentP::commitHeld), made as the recompute ends.
    void _commitHeld();

    /// refresh the internal dependency graph
    void _rebuildDependencyList(
        const std::vector<App::DocumentObject*> &objs = std::vector<App::DocumentObject*>());

    std::string getTransientDirectoryName(const std::string& uuid, const std::string& filename) const;
    /// TransientDir set as bookkeeping, which a pinned version allows
    void setTransientDir(const std::string& dir);

    /** Open a new command Undo/Redo, an UTF-8 name can be specified
     *
     * @param name: transaction name
     * @param id: transaction ID, if 0 then the ID is auto generated.
     *
     * @return: Return the ID of the new transaction.
     *
     * This function creates an actual transaction regardless of Application
     * AutoTransaction setting.
     */
    int _openTransaction(const char* name=nullptr, int id=0, bool implicit=false);
    void _openImplicitTransaction();
    /** The view the step \a id of this document is made in
     * (Application::getStepView), and none while the input that opened the
     * document's file is handled: that went to a tab of something else -- the
     * Start page, another document's view -- and what an opening file writes
     * is nobody's work in any view (register 958).
     */
    int viewOfNewStep(int id) const;
    /// Internally called by App::Application to commit the Command transaction.
    void _commitTransaction(bool notify=false);
    /// Internally called by App::Application to abort the running transaction.
    void _abortTransaction();

    void _addOrRemoveProperty(TransactionalObject*, Property *prop, bool add);

    /// Close the Document.xml tap restore(const char*) opened for the log.
    void endRestoreTap(Base::XMLReader& reader);
    /// A version was taken: the snapshot cadence starts over.
    void noteVersionTaken();
    /// Set (or clear) the History and Version properties for a save
    /// (docs/TransactionLogJournal.md sec 16.4, embedded mode). `folder`: the
    /// writer of a save to a folder, whose stage gets the folder's own copy
    /// of the history (sec 38.9).
    void embedHistory(bool archive, Base::FileWriter* folder = nullptr);
    /** The save goes on with the history the document has had since its last
     * good save or its open, the new copy of it not to be had (register
     * 1008): the one in its own folder stays there as it is, any other goes
     * into the archive or folder being written again. Throws where that
     * cannot be done either: the save is then refused, never a document
     * written without the history it had. `why` the new copy was not to be
     * had, for what is said then. False where the history is nowhere any
     * more and this save is over nothing that had it.
     */
    bool keepHistory(Base::FileWriter* folder, const std::string& why);
    /// The user is told that this document has no log while it is open
    void sayLogNotOpen(const std::string& why) const;
    /// saveToLog() of a document saved as a folder (sec 38.13): `xml` its
    /// Document.xml, the History element at [hFrom, hTo).
    void _saveFolderHistory(const std::string& file, std::string xml, const std::string& saveId,
                            const std::string& saveDate, size_t hFrom, size_t hTo);
    /// What an open of the document's own folder read becomes what its
    /// first save keeps from, once the read and the restore after it are
    /// both done (sec 38.14).
    void _takeFolderRead();
    /// Continue the log from the History property's copy when the guard
    /// agrees that the file is the save that wrote it.
    bool adoptEmbeddedHistory();

private:
    // # Data Member of the document +++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++++
    std::list<Transaction*> mUndoTransactions;
    std::map<int,Transaction*> mUndoMap;
    std::list<Transaction*> mRedoTransactions;
    std::map<int,Transaction*> mRedoMap;

    struct DocumentP* d;

    std::string oldLabel;
    std::string myName;
};

template<typename T>
inline std::vector<T*> Document::getObjectsOfType() const
{
    std::vector<T*> type;
    std::vector<App::DocumentObject*> obj = this->getObjectsOfType(T::getClassTypeId());
    type.reserve(obj.size());
    for (std::vector<App::DocumentObject*>::iterator it = obj.begin(); it != obj.end(); ++it)
        type.push_back(static_cast<T*>(*it));
    return type;
}

template<typename T>
inline int Document::countObjectsOfType() const
{
    static_assert(std::is_base_of_v<DocumentObject, T>,
                  "T must be derived from App::DocumentObject");
    return this->countObjectsOfType(T::getClassTypeId());
}

template<typename T>
T* Document::addObject(const char* pObjectName, bool isNew, const char* viewType, bool isPartial)
{
    static_assert(std::is_base_of_v<DocumentObject, T>,
                  "T must be derived from App::DocumentObject");
    // ! Upstream spells this T::getClassName(), a consteval string that its
    // PROPERTY_HEADER_WITH_OVERRIDE macro emits. We have no such member, and
    // adding one is a change to every property container rather than an
    // addition. The registered type name is the same string and is what the
    // non-template overload looks up anyway.
    return static_cast<T*>(addObject(T::getClassTypeId().getName(), pObjectName, isNew,
                                     viewType, isPartial));
}

} //namespace App

#endif // APP_DOCUMENT_H
