// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_INNERNAME_H
#define BASE_INNERNAME_H

#include <functional>
#include <map>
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
 * need not be there yet. Where the system cannot follow a path -- some network,
 * virtual and memory drives of Windows -- the two are compared as they are
 * written: refused is what is known to lead out.
 */
BaseExport bool liesInFolder(const std::string& folder, const std::string& path);

/** A folder many files are looked at in, for whether each lies in it as
 * liesInFolder() has it. Only an entry that is itself a link is followed, and a
 * subfolder is looked at once: a document's folder has thousands of files.
 */
class BaseExport InnerFolder
{
public:
    /// Where a path leads once its links are followed; false where the system
    /// cannot say
    using Follow = std::function<bool(const std::string& path, std::string& real)>;

    /// `follow` is the system's unless a test stands in for it
    explicit InnerFolder(std::string folder, Follow follow = {});

    /// Whether the file of this name in the folder lies in it. `name` is one
    /// that isInnerName() lets through.
    bool has(const std::string& name);

private:
    bool leadsOut(const std::string& link);

    std::string _folder;
    Follow _follow;
    /// The folder as the system has it, asked for at the first link
    std::string _real;
    bool _asked {false};
    /// The subfolders looked at, and whether each lies in the folder
    std::map<std::string, bool> _looked;
};

}  // namespace Base

#endif  // BASE_INNERNAME_H
