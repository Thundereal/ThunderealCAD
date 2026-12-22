// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_CRASHRECOVERY_H
#define APP_CRASHRECOVERY_H

#include <FCGlobal.h>

/// What the recovery of a crashed session is made of
/// (Application::recoverDocument, docs/TransactionLogJournal.md sec 25).
namespace App::CrashRecovery
{

/** A step of the recovery reached, for its tests
 * (src/Mod/Test/CrashRecovery.py): FC_RECOVERY_TEST=fail:<step> throws here,
 * kill:<step> ends the process as a crash does. Nothing without it.
 */
AppExport void step(const char* name);

}  // namespace App::CrashRecovery

#endif  // APP_CRASHRECOVERY_H
