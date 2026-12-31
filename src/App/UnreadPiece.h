// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_UNREAD_PIECE_H
#define APP_UNREAD_PIECE_H

#include <string>

#include <FCGlobal.h>

namespace App
{

/** What the XML of a document has of one property, as it stands there.
 *
 * All between `<Property name="...">` and its end: of the object `object`, in
 * Document.xml or in the object's own file in a folder, or of the document
 * itself where that is empty. It is looked for in the text, not parsed, so that
 * a value nobody can read is had byte for byte (register 1587). False where it is
 * not there, or the text is cut off before its end.
 */
AppExport bool unreadPiece(const std::string& xml, const std::string& object,
                           const std::string& property, std::string& piece);

/// Whether a piece names a file beside it, which it is nothing without
AppExport bool namesAFile(const std::string& piece);

}  // namespace App

#endif  // APP_UNREAD_PIECE_H
