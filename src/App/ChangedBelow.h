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

#ifndef APP_CHANGED_BELOW_H
#define APP_CHANGED_BELOW_H

#include <fastsignals/signal.h>

#include <FCGlobal.h>

namespace App
{

class DocumentObject;
class Property;

/** A property of any document object was written -- told before the object
 * itself, its document or anybody else acts on the write, on the thread that
 * wrote.
 *
 * For what is kept ABOVE an object and made from it: a container (a link, a
 * group) that keeps the shape of what is below it has to let go of it when
 * anything below is written, by whatever wrote it -- an edit, a recompute,
 * an undo or a redo, a version restored, a worker's values put in -- and
 * before anything that acts on the write can ask the container (register
 * 1079). DocumentObject::signalEarlyChanged says the same of one object to
 * those who know it; this says it of every object to those who do not.
 *
 * A slot is called for every write of every property: it must cost next to
 * nothing for a write it has no use for, write nothing and signal nothing.
 */
AppExport fastsignals::signal<void(const DocumentObject&, const Property&)>&
signalEarlyChangedObject();

}  // namespace App

#endif  // APP_CHANGED_BELOW_H
