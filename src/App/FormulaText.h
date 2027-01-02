// SPDX-License-Identifier: LGPL-2.1-or-later
/****************************************************************************
 *                                                                          *
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU      *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 *                                                                          *
 ***************************************************************************/

#ifndef APP_FORMULATEXT_H
#define APP_FORMULATEXT_H

#include <cstddef>
#include <string>

#include <FCGlobal.h>

namespace App
{

/** A formula as a person types and reads it, and as it is stored.
 *
 * Stored, in files and for scripts, a formula has a point for decimals and a
 * comma and a space between values. A person has the decimal sign of the number
 * setting. Where that is the comma, a semicolon stands between values:
 * min(1,5; 2) for min(1.5, 2). Only the signs of numbers and those between the
 * values in brackets differ; texts, names and comments are left alone, and so is
 * what stands outside of brackets, where a semicolon parts statements.
 *
 * The parser reads the stored form, and is not asked here: a text being typed is
 * no formula yet.
 */
struct AppExport FormulaText
{
    /// What is stored, for the parser
    std::string stored;

    enum Refusal
    {
        None,
        /// The decimal sign that is not set: \a example has the other one
        Sign,
        /// With the comma set, a comma right behind a number that has one:
        /// \a example has a semicolon there
        Separator
    };
    Refusal refusal = None;
    /// What to write instead
    std::string example;
    /// Where in the typed text it stands
    std::size_t at = 0;

    /** What is stored for a text typed by a person.
     * \param typed the formula, without its equals sign
     * \param decimal the decimal sign set, '.' or ','
     * \param position a place in \a typed, turned into the one in the stored text
     */
    static FormulaText fromTyped(const std::string& typed,
                                 char decimal,
                                 std::size_t* position = nullptr);

    /// A stored formula as the person reads it, and \a position along with it
    static std::string toShown(const std::string& stored,
                               char decimal,
                               std::size_t* position = nullptr);
};

} // namespace App

#endif // APP_FORMULATEXT_H
