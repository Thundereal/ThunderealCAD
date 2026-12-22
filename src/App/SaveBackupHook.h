// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_SAVEBACKUPHOOK_H
#define APP_SAVEBACKUPHOOK_H

#include <string>

#include <FCGlobal.h>

namespace App
{

/** For tests only: called with each file a save's backup step is about to
 * remove -- an old backup it prunes, or the old file when no backup is kept
 * -- just before it does (Document.cpp, BackupPolicy). Where a second process
 * saving the same name in the same folder can remove it first; a test makes
 * that race here without one. Null (none) by default; pass null to end it.
 */
AppExport void setBackupRemoveHookForTest(void (*hook)(const std::string& path));

/** For tests only: called just before the file a save wrote whole takes its
 * name, with the name it has until then. A test takes it away here, and the
 * rename fails as it does when a network folder goes. Null by default.
 */
AppExport void setSaveRenameHookForTest(void (*hook)(const std::string& path));

}  // namespace App

#endif  // APP_SAVEBACKUPHOOK_H
