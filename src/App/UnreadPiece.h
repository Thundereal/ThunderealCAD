// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_UNREAD_PIECE_H
#define APP_UNREAD_PIECE_H

#include <map>
#include <string>
#include <utility>

#include <FCGlobal.h>

namespace App
{

/// What the XML of a document has of one property, as it stands there
struct UnreadPiece
{
    bool found {false};
    std::string type;  ///< the property's in the file, which it is read as
    std::string text;  ///< all between `<Property name="...">` and its end
};

/// By the object's name, empty for the document itself, and the property's
using UnreadPieces = std::map<std::pair<std::string, std::string>, UnreadPiece>;

/** Finds what `xml` has of each of `wanted`, in one pass over it: Document.xml, or
 * the file an object has of its own in a folder.
 *
 * They are looked for in the text, not parsed, so that a value nobody can read is
 * had byte for byte (register 1587). One that is not there is not found, nor is
 * any past the place where the text is cut off or no whole XML.
 */
AppExport void findUnreadPieces(const std::string& xml, UnreadPieces& wanted);

/// Whether a piece names a file beside it, which it is nothing without
AppExport bool namesAFile(const std::string& piece);

/// Whether a piece may have numbers of the document's string table in it (`#1f`),
/// which a save writes anew with the strings in use, and other numbers
AppExport bool leansOnStrings(const std::string& piece);

}  // namespace App

#endif  // APP_UNREAD_PIECE_H
