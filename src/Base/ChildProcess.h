/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei <realthunder.dev@gmail.com>             *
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

#ifndef BASE_CHILDPROCESS_H
#define BASE_CHILDPROCESS_H

#include <FCGlobal.h>

class QProcess;

namespace Base
{

/** Have \a process give the child it starts its own pipes and nothing else
 * of this process's (register 547).
 *
 * A child inherits what its parent has open at the moment it starts, unless
 * told otherwise. On Windows QProcess starts one with handle inheritance on
 * -- its pipes need it -- and the C runtime opens files inheritable, so a
 * child started while a save had its temporary file open took a handle to
 * it and held it while it lived: the save's rename onto the project file was
 * refused for as long, every time the level ladder's meshing started a
 * helper during a save. There it is given a list of the handles to inherit,
 * its standard ones (PROC_THREAD_ATTRIBUTE_HANDLE_LIST). Elsewhere a child
 * keeps every descriptor not marked close-on-exec: a rename goes through
 * regardless, but a deleted file stays allocated and a lock stays held while
 * it lives, so the descriptors past its standard three are closed
 * (QProcess::UnixProcessFlag::CloseFileDescriptors).
 *
 * Call it before start() on every QProcess that starts a child, ours or a
 * tool's. It replaces a creation-arguments modifier set before it on Windows;
 * one set after it replaces this.
 */
BaseExport void inheritOnlyOwnHandles(QProcess& process);

/** Have the child \a process has started end with this program, whatever way
 * this one goes (register 1197): for a helper that is of no use without it.
 *
 * A helper reads that its program is gone from the pipe between them, and one
 * in a recompute of minutes reads it only when that is done. On Windows such
 * children are put into a job object that ends what is in it when its last
 * handle is closed, and this program holds the only one, so a crash closes it
 * too. What a helper starts itself is in it as well. Started inside another
 * job, by a service or a build server, this one's is nested in that.
 *
 * Call it once the child runs (QProcess::waitForStarted()). Where it is refused
 * the child stays as it was. Elsewhere than on Windows it does nothing.
 */
BaseExport void endWithThisProgram(const QProcess& process);

}  // namespace Base

#endif  // BASE_CHILDPROCESS_H
