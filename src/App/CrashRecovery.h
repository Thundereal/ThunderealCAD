// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_CRASHRECOVERY_H
#define APP_CRASHRECOVERY_H

#include <set>
#include <string>
#include <vector>

#include <FCGlobal.h>

/** What the recovery of a crashed session is made of
 * (Application::recoverDocument, docs/TransactionLogJournal.md sec 25.9).
 *
 * The session's transient directory is the only place its log and its
 * attached files are. It is read and never emptied: the new document takes
 * the files by hard link, or by a checked copy, and the log by a copy; it is
 * rebuilt from its own directory, that directory is made durable, and only
 * then is the old one removed. An error, or a crash, anywhere before that
 * leaves it whole (register 857).
 */
namespace App::CrashRecovery
{

/** A step of the recovery reached, for its tests
 * (src/Mod/Test/CrashRecovery.py): FC_RECOVERY_TEST=fail:<step> throws here,
 * kill:<step> ends the process as a crash does; nolink makes takeBlobs() copy
 * where it could link. Nothing without it.
 */
AppExport void step(const char* name);

/** The files of the crashed session's blob store `from`, in `to` too: a hard
 * link where the file system makes one, a copy checked and flushed to the disk
 * where it does not. None of them is ever written in place -- a segment is
 * replaced by a newer one, a loose file is read-only -- so a link shares
 * nothing that changes, and a delete in `to` leaves `from` its file.
 *
 * Returns the names of those that can be neither linked nor read; throws
 * Base::FileSystemError where one can be read and not copied, `to` then
 * without any of them.
 */
std::vector<std::string> takeBlobs(const std::string& from, const std::string& to);

/// What the log in a crashed session's directory says of its document
struct Session
{
    std::string label;
    std::string fileName;
    /// Why it cannot be read, in words for its user; empty where it can
    std::string trouble;
};

/** Read as it lies there: no row is folded in from its WAL, no layout brought
 * up to date, and its files keep their times, which say when the session last
 * changed.
 */
AppExport Session look(const std::string& dir);

/** A copy at `to` of the log at `from`, as its last commit left it, made by
 * SQLite's backup: one state of it, the rows still in its WAL included,
 * whoever has it open. `from` and its WAL stay as they are. Throws
 * Base::RuntimeError, no file left at `to`, where it is not whole.
 */
void copyStore(const std::string& from, const std::string& to);

/// The log at `path`, every row committed to it, on the disk and not only
/// written. False where it cannot be said.
bool syncStore(const std::string& path);

/// What was written to the file `path` is on the disk, not only taken by the
/// system; false where that cannot be had
bool flushToDisk(const std::string& path);

/// A directory's own entries on the disk, where that is a separate step
void syncDirectory(const std::string& path);

/// Attached content the crashed session's log names, by hash, that is not
/// there: said by whoever takes the store over, before anything asks for it.
/// Nothing when no recovery runs.
void lacking(const std::string& hash);

/// What a recovery running on this thread could not bring back, by the name
/// its user knows it by: said by whoever finds it missing, with the content's
/// hash where that is what is missing. Nothing when no recovery runs.
void missing(const std::string& what, const std::string& hash = std::string());

/// The document's own file, which has what the session had not, is held by another
/// program: said to the user with what is missing. Empty once it is let go. Nothing
/// when no recovery runs.
void held(const std::string& file);

/// Whether a recovery runs on this thread: what cannot be read is then said
/// by missing() and gone past, where it would else be an error
bool running();

/// The recovery of this thread, from its construction to its end
class Run
{
public:
    Run();
    ~Run();
    Run(const Run&) = delete;
    Run& operator=(const Run&) = delete;

    /// All that is missing: what missing() said, and how many contents
    /// lacking() named that nothing in the document asked for, which only an
    /// undo or an older version would
    std::vector<std::string> lost() const;
    /// What held() said, empty for nothing
    const std::string& heldFile() const { return file; }

private:
    friend void lacking(const std::string& hash);
    friend void missing(const std::string& what, const std::string& hash);
    friend void held(const std::string& file);

    Run* outer;
    std::string file;
    std::vector<std::string> named;
    std::set<std::string> contents;
};

/** Takes the directory of a session away that was recovered whole into a
 * document with its attached files in `blobs`. Where it cannot be, for a
 * program that has its log open, it stays with a note in it (noteRecovered()).
 */
void retire(const std::string& dir, const std::string& blobs);

/** A crashed session recovered but not whole keeps its directory: a note in it
 * of when that was and what was missing, for the next start that offers it;
 * nothing missing for one recovered whole that could not be taken away. It is
 * a help to the reader, no part of the recovery: one that cannot be written
 * changes nothing.
 */
void noteRecovered(const std::string& dir, const std::vector<std::string>& lost);

/// The note in `dir`: when, in ISO 8601 and UTC, empty for no note, and what
/// was missing, nothing where it was recovered whole
struct Part
{
    std::string when;
    std::vector<std::string> lost;
};
AppExport Part partOf(const std::string& dir);

/** What the last recovery left to say to the user: a document recovered but
 * not whole, and which part of it is not there. Empty for one that is whole.
 */
AppExport const std::string& lastNotice();
void setLastNotice(const std::string& text);

}  // namespace App::CrashRecovery

#endif  // APP_CRASHRECOVERY_H
