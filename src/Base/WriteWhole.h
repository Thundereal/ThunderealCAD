/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/


#ifndef BASE_WRITEWHOLE_H
#define BASE_WRITEWHOLE_H

#include <functional>
#include <string>

#include "FileInfo.h"

namespace Base
{

/** Write \a file whole or not at all (register 900), for an export.
 *
 *     Base::writeWhole(file, [&](const std::string& path) {
 *         if (!writer.Write(path.c_str())) {
 *             THROWM(Base::FileException, "Cannot write: ", file);
 *         }
 *     });
 *
 * \a write is given a name beside the file (UTF-8, of no extension of its
 * own: tell the writer the format) and throws when it cannot write it. Only
 * what it finished takes the file's place; what it left half way is removed,
 * and its exception goes on to the caller. A writer that opens its file first
 * and fails after left half of one where a good one was.
 *
 * Where another program holds the file, or it is someone else's, it cannot be
 * replaced and is written over. Should that fail half way -- the disk full, a
 * network folder gone -- what was finished is kept, and the exception names it.
 *
 * The file keeps its rights and its owner. A link is followed, a file that
 * cannot be written refused before \a write is asked. Where the folder takes no
 * new file the file itself is written.
 */
BaseExport void writeWhole(const FileInfo& file,
                           const std::function<void(const std::string& path)>& write);

/** The same for a writer that makes other files beside its own and names them
 * after it, as glTF its .bin: it is given the file's own name in a new folder,
 * and all that is in there after is put in place, the file itself last.
 */
BaseExport void writeWholeWithOthers(const FileInfo& file,
                                     const std::function<void(const std::string& path)>& write);

}  // namespace Base

#endif  // BASE_WRITEWHOLE_H
