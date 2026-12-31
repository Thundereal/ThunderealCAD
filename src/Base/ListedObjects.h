// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <cstddef>
#include <memory>
#include <string>
#include <utility>
#include <vector>

#include "Exception.h"
#include "Type.h"

namespace Base
{

/** An object of the type that a file names, for a list of `T`: a geometry, a cosmetic
 * line. A list takes nothing but its own kind: throws Base::TypeError for a type that
 * there is none of, as a newer program's, or that is no `T`.
 */
template<class T>
std::unique_ptr<T> createListed(const char* typeName)
{
    Type type = Type::fromName(typeName);
    std::unique_ptr<T> made;
    if (type.isDerivedFrom(T::getClassTypeId())) {
        made.reset(static_cast<T*>(type.createInstance()));
    }
    if (!made) {
        const std::string what = std::string("'") + typeName + "' is no type of this list";
        THROWM(Base::TypeError, what)
    }
    return made;
}

/// The objects a list has read so far: deleted, unless the list takes them in the end
template<class T>
class ListedObjects
{
public:
    explicit ListedObjects(std::size_t room)
    {
        _objects.reserve(room);
    }
    ~ListedObjects()
    {
        for (auto each : _objects) {
            delete each;
        }
    }
    ListedObjects(const ListedObjects&) = delete;
    ListedObjects& operator=(const ListedObjects&) = delete;

    template<class U>
    void add(std::unique_ptr<U> object)
    {
        _objects.push_back(object.get());
        object.release();
    }
    const std::vector<T*>& get() const
    {
        return _objects;
    }
    std::vector<T*> take()
    {
        return std::exchange(_objects, {});
    }

private:
    std::vector<T*> _objects;
};

}  // namespace Base
