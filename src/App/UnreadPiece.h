// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_UNREAD_PIECE_H
#define APP_UNREAD_PIECE_H

#include <functional>
#include <map>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include <Base/Persistence.h>
#include <FCGlobal.h>

#include "FileBlob.h"
#include "StringHasher.h"

namespace App
{

class PropertyContainer;

/// What the XML of a document has of one property, as it stands there
struct UnreadPiece
{
    bool found {false};
    std::string type;  ///< the property's in the file, which it is read as
    std::string text;  ///< all between `<Property name="...">` and its end
    /// Whether it was written with nothing in it: there is nothing to be lost
    bool empty() const
    {
        return found && text.find_first_not_of(" \t\r\n") == std::string::npos;
    }
};

/// By the object's name, empty for the document itself, and the property's
using UnreadPieces = std::map<std::pair<std::string, std::string>, UnreadPiece>;

/** Finds what `xml` has of each of `wanted`, in one pass over it: Document.xml, or
 * the file an object has of its own in a folder; or the records of the views, by
 * the names of their objects.
 *
 * They are looked for in the text, not parsed, so that a value nobody can read is
 * had byte for byte (register 1587). One that is not there is not found, nor is
 * any past the place where the text is cut off or no whole XML.
 */
AppExport void findUnreadPieces(const std::string& xml, UnreadPieces& wanted);

/// An entry of the document that a piece names
struct PieceFile
{
    std::string name;
    /// Its content, written into an entry again; or what there is of it, where it
    /// is damaged or cannot be read now (Writer::addLostFile())
    std::shared_ptr<const Base::Persistence> content;
    std::shared_ptr<const Base::StoredEntry> stored;
};

/** What a piece names and is nothing without, held for the saves that write it
 * (Base::LostDocFile::xmlNeeds).
 */
struct PieceNeeds
{
    std::vector<PieceFile> files;
    /// Of the document's store, by their hashes, and those that cannot be read
    std::vector<FileBlobHandle> contents;
    /// And those the folder's index names as its own, by the names it has
    std::vector<std::pair<FileBlobHandle, std::string>> named;
    std::vector<std::pair<std::string, std::shared_ptr<const Base::StoredEntry>>> unread;
    /// Of the document's table, by the numbers in it (`#1f`): held, as a table
    /// drops the strings nobody has
    std::vector<StringIDRef> strings;
};

/// Where a piece was read, and what it names there
struct PieceSource
{
    FileBlobManager& blobs;
    /// The table its numbers are of; null where the document has other numbers
    const StringHasher* strings {nullptr};
    /// Finds the entry of that name: leaves it empty where there is none
    std::function<void(PieceFile& file)> file;
};

/// The content of an entry held for a piece
AppExport std::shared_ptr<const Base::Persistence> pieceContent(FileBlobManager& blobs,
                                                                std::string bytes);

/** A piece with all it names, for Property::keepUnread(). Without its text, and
 * `why` says so, where it was found but is no good in this document.
 */
AppExport Base::LostDocFile keptPiece(UnreadPiece piece, const PieceSource& from,
                                      std::string& why);

/** What an object is made of, or a view shows its object by, that and what the
 * object is made of: a hash of the values, but for those read in part and its
 * outputs. One that is only read by the user is in it, as a sketch's external
 * geometry. For whether they are as they were when one was read in part
 * (Property::keepPart()). `ownOnly`: of a view without its object. Serialises them all.
 */
AppExport std::string inputsDigest(const PropertyContainer& owner, bool ownOnly = false);

/** A whole file of a folder that is no XML, or is not there: `text`, empty for none, with
 * all it names. `named`: what the folder's index has for it (FileBlobManager::contentsOf())
 */
AppExport Base::LostDocFile
keptFile(std::string text, std::vector<std::pair<FileBlobHandle, std::string>> named,
         const PieceSource& from);

/// Before the string table is written: the strings the piece has are in use
AppExport void markPiece(const Base::LostDocFile& lost);
/// Notes what the piece names in the store for the save in progress
AppExport void notePiece(const Base::LostDocFile& lost, FileBlobManager& blobs,
                         const BlobReferrer& referrer);
/** Writes it, as it was found but for the name of an entry that is taken, and what
 * it names with it.
 */
AppExport void writePiece(const Base::LostDocFile& lost, Base::Writer& writer,
                          FileBlobManager& blobs, const BlobReferrer& referrer);

}  // namespace App

#endif  // APP_UNREAD_PIECE_H
