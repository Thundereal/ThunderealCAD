// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_UNREADATOPENING_H
#define APP_UNREADATOPENING_H

#include <iosfwd>
#include <string>
#include <vector>

#include <FCGlobal.h>

namespace Base
{
class FileInfo;
}

namespace App
{

class Document;
class Property;

/** What of a document's file could not be read when it was opened, for no fault
 * of the file's: something that is read through a temporary file, and no room
 * for one (register 959). A part of it is not to be taken for the whole, as the
 * next save would write that. Its property keeps what the file has, says so
 * here, and writes it back as it is; whoever opened the document tells the user.
 */

/// `prop`, its data called `kind` for the user ("the mesh"), could not be read
AppExport void noteUnread(const Property& prop, const std::string& kind);

/// All of them, each as "the mesh of 'Beam'"
AppExport const std::vector<std::string>& unreadAtOpening(const Document& doc);

/** All that is left in `from` as the file `to`, a temporary one something else
 * reads. False where it is not whole there, the disk full for one: `all` has
 * every byte of it then, for whoever has to keep it.
 */
AppExport bool stageWhole(std::istream& from, const Base::FileInfo& to, std::string& all);

}  // namespace App

#endif  // APP_UNREADATOPENING_H
