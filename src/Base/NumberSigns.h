// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2027 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 ***************************************************************************/

#ifndef BASE_NUMBERSIGNS_H
#define BASE_NUMBERSIGNS_H

#include <optional>
#include <string>

#include <FCGlobal.h>

namespace Base
{

/** How the text of a quantity (UnitsSchema) writes numbers: the signs, and
 * the language, as a BCP 47 tag, whose way of grouping digits is taken.
 *
 * Whoever reads what the user types has to have the same: a length shown as
 * 2,25 and read with the comma as a thousands sign is a hundred times as long.
 * The digits are 0 to 9 and the minus is the keyboard's in every language, as
 * no others are read.
 */
struct NumberSigns
{
    std::string language;
    std::string decimal;
    std::string group;
};

/// The signs written from now on. Without a call they are those of the
/// operating system's language. Any thread.
BaseExport void setNumberSigns(const NumberSigns& signs);
/// What was told, nothing where nothing was. For a process that has to write
/// as this one does.
BaseExport std::optional<NumberSigns> toldNumberSigns();
/// Back to those of the operating system's language
BaseExport void resetNumberSigns();

}  // namespace Base

#endif  // BASE_NUMBERSIGNS_H
