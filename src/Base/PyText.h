// SPDX-License-Identifier: LGPL-2.1-or-later

#pragma once

#include <FCGlobal.h>

// forward declaration, as in PyObjectBase.h
struct _object;
using PyObject = _object;

namespace Base
{

/** The text of a Python string as UTF-8, never null.
 *
 * As PyUnicode_AsUTF8(), which has no answer for a string that UTF-8 cannot have, with
 * half a pair of UTF-16 in it: U+FFFD stands for that here. Empty for what is no string.
 * It is good until the string goes, or, where it had to be changed, for the next some
 * dozen calls on this thread: to be used at once or copied. With the GIL held.
 */
BaseExport const char* pyUtf8(PyObject* text);

/** The same for the name of a file. Where a system's names are bytes, Python has halves
 * for those that are no UTF-8 (os.listdir()): the bytes are given back.
 */
BaseExport const char* pyFileName(PyObject* name);

}  // namespace Base
