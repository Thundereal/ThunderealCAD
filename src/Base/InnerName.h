// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_INNERNAME_H
#define BASE_INNERNAME_H

#include <string>

#include <FCGlobal.h>

namespace Base
{

/** Whether `name`, the name a document's file gives to one of its own, stays in
 * the folder it is put into or read from: a relative path, "blobs/a.brp", that
 * does not lead out of it. Both separators count on every platform, as the
 * document may be opened on another one than it was written on.
 */
BaseExport bool isInnerName(const std::string& name);

}  // namespace Base

#endif  // BASE_INNERNAME_H
