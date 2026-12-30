// SPDX-License-Identifier: LGPL-2.1-or-later
/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei (realthunder) <realthunder.dev@gmail.com>*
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
#ifndef GUI_MODELPICK_H
#define GUI_MODELPICK_H

#include <functional>
#include <vector>

#include <QCursor>
#include <QString>

#include <FCGlobal.h>

namespace App
{
class DocumentObject;
}

namespace Gui
{
class Command;

/** A pick in the model for a command that was clicked with nothing selected it can work on
 * (docs/ViewPlacement.md, "Picking for a command").
 *
 * In place of a message box the command says what it needs, start(), and returns. The 3D
 * views show the command's icon at the cross, its button stays pressed, only what it takes
 * is highlighted and picked, and the status bar says what to pick. A click on an object, in
 * a view or in the tree, is the pick; with Ctrl it adds one, and Enter ends them. After the
 * last step the command is run again with what was selected before it and what was picked,
 * and without a trigger, as from a script: it does not ask twice.
 *
 * Esc, the button once more, another command that works on the document, an edit that starts
 * or a document closed end it with nothing done. Moving the view does not, nor a click beside
 * everything. The workbench stays meanwhile (ViewWorkbench::Hold), so the pick can be made
 * in the view of another tab.
 */
class GuiExport ModelPick
{
public:
    struct Step
    {
        /// What to do, the middle of a sentence: "click the object to draw"
        QString what;
        /// Whether the command can work with the object
        std::function<bool(App::DocumentObject*)> takes;
        /// Whether it can work with more than one
        bool several {true};
        /// Whether it can work with what is in another document than the active one
        bool external {false};
    };

    /** Ask for the \a steps, one after the other, for \a cmd; false if it is not to be
     * asked for: a command run by a script, which has its message then, or from a browser.
     * What is selected by now is kept for the command, \a with added to it.
     */
    static bool start(Command* cmd, std::vector<Step> steps,
                      const std::vector<App::DocumentObject*>& with = {});
    static void stop();
    static bool isRunning();
    /// \a cmd runs with what was picked for it, which may be of several documents:
    /// Selection().getSelectionEx("*"), where one selected before is asked for by document
    static bool isAnswering(const Command* cmd);

    /// A command is triggered by the user, Command::invoke(): true if this was all it was
    /// to do, the running one's own button
    static bool onTriggered(const Command& cmd);
};

}  // namespace Gui

#endif  // GUI_MODELPICK_H
