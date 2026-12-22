// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_CRASHRECOVERY_H
#define APP_CRASHRECOVERY_H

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
 * kill:<step> ends the process as a crash does. Nothing without it.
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

/** A copy at `to` of the log at `from`, as its last commit left it, made by
 * SQLite's backup: one state of it, the rows still in its WAL included,
 * whoever has it open. `from` and its WAL stay as they are. Throws
 * Base::RuntimeError, no file left at `to`, where it is not whole.
 */
void copyStore(const std::string& from, const std::string& to);

/// The log at `path`, every row committed to it, on the disk and not only
/// written. False where it cannot be said.
bool syncStore(const std::string& path);

/// A directory's own entries on the disk, where that is a separate step
void syncDirectory(const std::string& path);

/// What a recovery running on this thread could not bring back, by the name
/// its user knows it by: said by whoever finds it missing. Nothing when no
/// recovery runs.
void missing(const std::string& what);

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

    std::vector<std::string> lost;

private:
    Run* outer;
};

/** What the last recovery left to say to the user: a document recovered but
 * not whole, and which part of it is not there. Empty for one that is whole.
 */
AppExport const std::string& lastNotice();
void setLastNotice(const std::string& text);

}  // namespace App::CrashRecovery

#endif  // APP_CRASHRECOVERY_H
