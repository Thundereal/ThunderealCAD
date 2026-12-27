// SPDX-License-Identifier: LGPL-2.1-or-later

/****************************************************************************
 *   This file is part of FreeCAD.                                          *
 *                                                                          *
 *   FreeCAD is free software: you can redistribute it and/or modify it     *
 *   under the terms of the GNU Lesser General Public License as            *
 *   published by the Free Software Foundation, either version 2.1 of the   *
 *   License, or (at your option) any later version.                        *
 *                                                                          *
 *   FreeCAD is distributed in the hope that it will be useful, but         *
 *   WITHOUT ANY WARRANTY; without even the implied warranty of             *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the GNU       *
 *   Lesser General Public License for more details.                        *
 *                                                                          *
 *   You should have received a copy of the GNU Lesser General Public       *
 *   License along with FreeCAD. If not, see                                *
 *   <https://www.gnu.org/licenses/>.                                       *
 ***************************************************************************/

#pragma once

#include <QCoreApplication>
#include <list>

#include <FCGlobal.h>

namespace Gui
{

struct InputHint;
class TaskOwner;

/** Ending an edit by a key: kept, or taken back (register 1190).
 *
 * Std_ResetEdit (Shift+Esc) keeps the changes and Std_CancelEdit
 * (Ctrl+Shift+X) takes them back, each by pressing the button the edit's panel
 * has for it, so that a key does what the button does: an OK the panel
 * refuses leaves the edit on and says why. Where there is nothing to press
 * -- an edit with no panel, or a panel that only closes -- both end the
 * edit and keep the changes.
 *
 * One level at a time: a sketch edited from inside an assembly's edit goes
 * back to the assembly.
 */
class GuiExport EditEnd
{
    Q_DECLARE_TR_FUNCTIONS(Gui::EditEnd)

public:
    enum class How
    {
        Keep,
        Cancel
    };

    /// Whether the main window's active view has an edit, or a panel working
    /// as one, to end
    static bool possible();
    /// End it
    static void run(How how);
    /** The same for the panel of \a owner, a served client's view: whether
     * it has one with a button for it. Nothing is done where it has none.
     */
    static bool pressIn(const TaskOwner& owner, How how);
    /** What the status bar says of the two keys while run() has something to
     * end: the panel's buttons by their names, each with its command's key
     * as the user has it now. One hint where both keep. A command with no
     * key has none.
     */
    static std::list<InputHint> hints();
};

}  // namespace Gui
