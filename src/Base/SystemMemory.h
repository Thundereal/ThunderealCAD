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

#ifndef BASE_SYSTEMMEMORY_H
#define BASE_SYSTEMMEMORY_H

#include <cstddef>
#include <string>

#include <FCGlobal.h>

namespace Base
{

/// The machine's physical memory in bytes, or 0 when not known; on Linux what
/// the control groups this process is in allow, where that is less
BaseExport std::size_t totalMemory();

/** What can be had without the machine swapping, in bytes, or 0 when not
 * known: the system's own estimate where it has one (Linux MemAvailable,
 * Windows available physical memory); on macOS what is free, inactive or
 * purgeable, which the kernel gives up first. On Linux no more than the
 * control groups this process is in leave it (GroupMemory). May be asked from
 * any thread, and often: it costs microseconds.
 */
BaseExport std::size_t availableMemory();

/** What Linux's control groups (version 2) allow a process: a container, a
 * systemd scope or slice, each with a bound of its own (memory.max,
 * memory.high) for all processes in it.
 */
struct GroupMemory
{
    bool bounded = false;       ///< one of the groups has a bound
    std::size_t limit = 0;      ///< the least bound
    std::size_t available = 0;  ///< the least that is left under one
};
/** Read under `root` (/sys/fs/cgroup) for the group `group`, a path from it
 * as /proc/self/cgroup gives it, and every group above. What a group holds of
 * files' pages it does not use counts as left: the kernel gives them up first.
 */
BaseExport GroupMemory groupMemory(const std::string& root, const std::string& group);

/// What the process `pid` of this user holds of memory that is its own,
/// swapped out or not, in bytes: 0 when not known
BaseExport std::size_t processMemory(long pid);

/** The system's own word on its memory: 0 none, 1 low, 2 critically low.
 * macOS: the kernel's pressure level (warn, critical). Linux: the pressure
 * stall information, 10 % or more of the last 10 s stalled on memory by
 * some task (low) or by all (critical). Windows: the low-memory resource
 * notification (critical); it has no warning before that
 */
BaseExport int memoryPressure();

}  // namespace Base

#endif  // BASE_SYSTEMMEMORY_H
