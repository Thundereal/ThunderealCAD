// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef APP_NAMESONLY_H
#define APP_NAMESONLY_H

#include <string>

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
 */
AppExport std::string xmlWithoutFolders(const std::string& xml, bool sameLength = false);

}  // namespace App

#endif  // APP_NAMESONLY_H
