// SPDX-License-Identifier: LGPL-2.1-or-later

/** \file ParameterSessionOnly.h
 * Parameters that hold for the running session only.
 *
 * A session-only parameter is set and read through its group as any other
 * (ParameterGrp::SetInt() and the rest, and FreeCAD.ParamGet() in Python),
 * and its observers are told of a change as usual. What differs is that it
 * never reaches a parameter file:
 *
 *  - a file that holds it, written by an older version, loads without it,
 *    so a value stored once does not come back at the next start;
 *  - every save of a parameter file leaves it out, while the value stays in
 *    the running session.
 *
 * It is for settings a user must not be left stuck with, such as a switch
 * kept for developers and tests. Registered by the generated parameter
 * classes (src/Tools/params_utils.py, session_only=True), at static
 * initialization; a registration made after a file was loaded removes the
 * parameter from every manager then alive.
 */

#ifndef BASE_PARAMETER_SESSION_ONLY_H
#define BASE_PARAMETER_SESSION_ONLY_H

#include <FCGlobal.h>

namespace Base
{

/** Make a parameter session-only.
 *
 * \param path: the group path below the root of a parameter file, as
 *     "BaseApp/Preferences/View"; a leading "User parameter:" or any other
 *     manager name up to the colon is dropped.
 * \param type: the element type, one of "FCBool", "FCInt", "FCUInt",
 *     "FCFloat" and "FCText".
 * \param name: the parameter's name.
 */
BaseExport void registerSessionOnlyParameter(const char* path, const char* type, const char* name);

/// Whether a parameter was made session-only, with the arguments as above.
BaseExport bool isSessionOnlyParameter(const char* path, const char* type, const char* name);

/// Registers a session-only parameter at static initialization.
struct SessionOnlyParameter
{
    SessionOnlyParameter(const char* path, const char* type, const char* name)
    {
        registerSessionOnlyParameter(path, type, name);
    }
};

}  // namespace Base

#endif  // BASE_PARAMETER_SESSION_ONLY_H
