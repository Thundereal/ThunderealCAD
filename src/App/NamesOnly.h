// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_NAMESONLY_H
#define APP_NAMESONLY_H

#include <string>
#include <vector>

#include <FCGlobal.h>

namespace App
{

/** What leaves with a document names a file, never the folder it is in
 * (register 987): a folder says whose computer it is, and what the user calls
 * the work. These take the folders out of what is written into a file. The
 * running program, and the log on this computer, may know them.
 */

/** `text` with the folder taken off every path in it, as Windows and as Unix
 * write one, in a sentence, a script line or JSON: "cannot read data.csv" for
 * "cannot read /home/me/work/data.csv". A path is known by how it starts, "/x",
 * "C:\\", "\\\\server" or "file://"; an address of the web is left alone. Where a
 * folder's name has a space in it nothing says where the path ends: it is
 * taken to end at a file's extension, a quote or the line's end, and rather
 * a word of the message goes than a folder's name stays.
 */
AppExport std::string withoutFolders(const std::string& text);

/** The saved XML `xml` with no folder in the attribute an attached file's
 * source is in, original="...", and in a failed object's Error="...". With
 * `sameLength` the text is as long as it was, spaces for what went: a stored
 * value is cut and put together by where things are in it.
 *
 * One that is a document's preview picture (PNG), as the saved history keeps it
 * too, loses where the document was (`Thumb::URI`): as long as it was, a part no
 * reader of pictures knows in its place.
 *
 * With the document's own `file` given, the file of a link, <XLink file="...">,
 * is said by its way from the folder of `file`, word for word as the link is
 * written when the document is saved (register 1023, linkPathSavedIn()):
 * one made before the document had a file holds the full path. A link that is to
 * say the full path always (resolve="Absolute", "Canonical") keeps it, and so
 * does a file there is no way to, on another drive. With `sameLength`, a way
 * longer than the path keeps the path too: there is no room for it.
 */
AppExport std::string xmlWithoutFolders(const std::string& xml, bool sameLength = false,
                                        const std::string& file = std::string());

/// Whether a link in the saved XML `xml` names its file by a full path
AppExport bool hasFullLink(const std::string& xml);

/** The saved XML `xml` of a document that was the file `from` and is the file
 * `to` (register 1069): each link, <XLink file="...">, names the file
 * it named by its way from the folder of `from`, by the way from the folder
 * of `to`, in the link's own mode and by the links' one rule (linkPathMoved()).
 * One that names no file, or names it by a full path, is left.
 */
AppExport std::string xmlLinksMoved(const std::string& xml, const std::string& from,
                                    const std::string& to);

/// What each link of the saved XML `xml` says its file is, in their order
AppExport std::vector<std::string> linkFilesOf(const std::string& xml);

/** How a link to `file`, a full path, is written by a document whose file is
 * `ownerFile`, in the path mode called `mode` (none: Dynamic). It is what a
 * link made while its owner had no file writes at the first save, and so what
 * the history says of it. Defined with the links (PropertyLinks.cpp), where
 * the one rule for it is.
 */
AppExport std::string linkPathSavedIn(const std::string& file, const std::string& ownerFile,
                                      const std::string& mode = std::string());

/** The way `way` a link has to its file from the folder of `from`, said from the
 * folder of `to` in the path mode called `mode` (none: Dynamic): what a Save
 * As of the document from `from` to `to` makes of the link (register 1069).
 * Defined with the links (PropertyLinks.cpp), where the one rule for it is.
 */
AppExport std::string linkPathMoved(const std::string& way, const std::string& from,
                                    const std::string& to, const std::string& mode = std::string());

/** `path`, a file of a set of linked documents, as the document `file` of the
 * set says it when it is saved: by its place from the folder of `file`, where
 * it is in that folder or below, so that a set moved finds its files again;
 * whole where it is outside, as a link to it is saved; and its name alone if
 * it was in a folder that is not there. One that is no full path is as it is.
 */
AppExport std::string placeFrom(const std::string& path, const std::string& file);

/** What a row of the log or an entry of its meta table says, `text`, as the
 * saved copy of the document `file` says it: withoutFolders(), but for what is
 * read back as data. A branch keeps the name it has, whatever is in it, and
 * the files of a linked set imported (`our_file`, `write_to`, `changed`) say
 * their place (placeFrom()).
 */
AppExport std::string rowWithoutFolders(const std::string& text, const std::string& file);

}  // namespace App

#endif  // APP_NAMESONLY_H
