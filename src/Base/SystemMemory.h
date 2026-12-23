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

#include <FCGlobal.h>

namespace Base
{

/// The machine's physical memory in bytes, or 0 when not known
BaseExport std::size_t totalMemory();

/** What can be had without the machine swapping, in bytes, or 0 when not
 * known: the system's own estimate where it has one (Linux MemAvailable,
 * Windows available physical memory); on macOS what is free, inactive or
 * purgeable, which the kernel gives up first. May be asked from any thread,
 * and often: it costs microseconds.
 */
BaseExport std::size_t availableMemory();

}  // namespace Base

#endif  // BASE_SYSTEMMEMORY_H
