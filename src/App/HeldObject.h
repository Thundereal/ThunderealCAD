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

#ifndef APP_HELDOBJECT_H
#define APP_HELDOBJECT_H

#include <vector>

#include <Base/Exception.h>

#include "DocumentObserver.h"

namespace App
{

/** An object kept past the call that was given it, by a task panel say.
 *
 * Reads as the pointer it stands for, but is held by name: null once the
 * object is deleted, and there again when an undo brings it back. Used
 * through -> with the object gone it throws, where a pointer kept would be
 * followed to freed memory.
 */
template<class T = DocumentObject>
class HeldObject
{
public:
    HeldObject() = default;
    explicit HeldObject(const T* obj)
        : held(obj)
    {}
    HeldObject& operator=(const T* obj)
    {
        held = obj;
        return *this;
    }

    T* get() const
    {
        return held.getObjectName().empty() ? nullptr : held.getObjectAs<T>();
    }
    operator T*() const  // NOLINT: reads as the pointer
    {
        return get();
    }
    T* operator->() const
    {
        T* obj = get();
        if (!obj) {
            THROWM(Base::RuntimeError, "The object is deleted: " + held.getObjectName())
        }
        return obj;
    }
    /// The name it is held by, also with the object gone; empty for none
    const DocumentObjectT& name() const
    {
        return held;
    }

private:
    DocumentObjectT held;
};

/// Those of \a held that are there
template<class T>
std::vector<T*> thoseThere(const std::vector<HeldObject<T>>& held)
{
    std::vector<T*> res;
    for (const auto& obj : held) {
        if (T* there = obj.get()) {
            res.push_back(there);
        }
    }
    return res;
}

/// \a objects to be held
template<class T>
std::vector<HeldObject<T>> toBeHeld(const std::vector<T*>& objects)
{
    return std::vector<HeldObject<T>>(objects.begin(), objects.end());
}

}  // namespace App

#endif  // APP_HELDOBJECT_H
