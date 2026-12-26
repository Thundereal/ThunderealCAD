// SPDX-License-Identifier: LGPL-2.1-or-later

#include "PreCompiled.h"

#include "Interpreter.h"
#include "PyObjectBase.h"
#include "PythonTwin.h"
#include "SmartPtrPy.h"

namespace
{

template<class Holder>
void release(Holder& twin, const void* self)
{
    if (twin.ptr() == nullptr || twin.is(Py::_None())) {
        return;
    }
    Base::PyGILStateLocker lock;
    auto* obj = static_cast<Base::PyObjectBase*>(twin.ptr());
    if (obj->getTwinPointer() == self) {
        obj->setInvalid();
    }
    twin = Py::None();
}

}  // namespace

void Base::releasePythonTwin(Py::Object& twin, const void* self)
{
    release(twin, self);
}

void Base::releasePythonTwin(Py::SmartPtr& twin, const void* self)
{
    release(twin, self);
}
