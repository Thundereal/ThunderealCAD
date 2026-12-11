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

#ifndef APP_PROPERTY_RESTORE_MARK_H
#define APP_PROPERTY_RESTORE_MARK_H

namespace App
{

class Property;

/** A property's value restored from a log fragment, told once (register 412).
 *
 * restoreValue() brackets a Restore() with aboutToSetValue() and
 * hasSetValue(): a Restore() that writes its member says nothing of it, and
 * the bracket says it. Most Restore()s call setValue() and say it too, so
 * the owner was told twice. While a mark stands for a property, its own
 * Property::aboutToSetValue() and Property::hasSetValue() do nothing: the
 * bracket's pair, outside the mark, is the one told. A mark is a property's,
 * not the thread's: another property a Restore() writes is told as ever,
 * and a restore inside a restore stacks.
 */
class PropertyRestoreMark
{
public:
    explicit PropertyRestoreMark(const Property& prop);
    ~PropertyRestoreMark();

    PropertyRestoreMark(const PropertyRestoreMark&) = delete;
    PropertyRestoreMark& operator=(const PropertyRestoreMark&) = delete;

    /// Whether a mark stands for the property: one test of a thread-local
    /// count when none does
    static bool isMarked(const Property& prop);
};

}  // namespace App

#endif  // APP_PROPERTY_RESTORE_MARK_H
