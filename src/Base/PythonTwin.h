// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_PYTHONTWIN_H
#define BASE_PYTHONTWIN_H

#include <FCGlobal.h>

namespace Py
{
class Object;
class SmartPtr;
}  // namespace Py

namespace Base
{

/** Let go of the Python object a C++ object made of itself, as that goes.
 *
 * A PyObjectBase holds a raw pointer to its C++ object, its twin. For a
 * destructor whose class keeps the Python object as a member: \a twin is made
 * invalid, so that a script that kept it gets ReferenceError instead of reading
 * freed memory, and is let go of here, under the interpreter's lock, which a
 * destructor may run without (an undo step dropped, an event from the queue) --
 * a member goes after the body, where a lock taken in it is gone again.
 *
 * Only if it is \a self's own: a copy of an object by value may hold the same
 * Python object, and its end must leave that of the first alone.
 *
 * What takes the C++ object out of the Python one past the generated attributes
 * and methods -- a mapping function set by hand -- has to ask isValid() itself.
 */
BaseExport void releasePythonTwin(Py::Object& twin, const void* self);
BaseExport void releasePythonTwin(Py::SmartPtr& twin, const void* self);

}  // namespace Base

#endif  // BASE_PYTHONTWIN_H
