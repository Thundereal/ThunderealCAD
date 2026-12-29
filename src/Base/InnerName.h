// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_INNERNAME_H
#define BASE_INNERNAME_H

#include <string>

#include <FCGlobal.h>

namespace Base
{

/** Whether `name`, the name a document's file gives to one of its own, leads out
 * of the folder it is put into or read from: "..", an absolute path, a drive's.
 * Both separators count on every platform, as the document may be opened on
 * another one than it was written on.
 */
BaseExport bool leavesItsFolder(const std::string& name);

/** Whether `name` is one of a file in the folder, "blobs/a.brp", on this system:
 * it does not lead out of it, and on Windows has nothing that means something
 * else there than a letter of the name (a colon). For names that are read.
 */
BaseExport bool isInnerName(const std::string& name);

/** As isInnerName(), by the rules of every system at once: no colon and no
 * control character, no device's name (CON), no part ending in a dot or a
 * blank. For a name a file is written by, where another would do as well.
 */
BaseExport bool isInnerNameEverywhere(const std::string& name);

/** `name` as isInnerNameEverywhere() has it: the parts that are not are put in
 * other letters, the others stay. `name` must not lead out of its folder.
 */
BaseExport std::string innerNameEverywhere(const std::string& name);

/** Whether `path` lies in `folder` once the links on the disk are followed. It
 * need not be there yet.
 */
BaseExport bool liesInFolder(const std::string& folder, const std::string& path);

}  // namespace Base

#endif  // BASE_INNERNAME_H
