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
#include <QString>

#include <FCGlobal.h>

namespace Gui
{

class MDIView;
class View3DInventorViewer;

/** What a plain Escape in an edit says when it cancels nothing.
 *
 * Escape stopped ending edits (Std_ResetEdit and Std_CancelEdit end them,
 * Gui::EditEnd; docs/HandsOnQueue.md entry 203). A plain Escape in an edit that nothing
 * took -- no tool, drag, box selection, popup or editor -- says so in the
 * status bar, every time (338; the user: "show it whenever the user press
 * ESC with nothing to cancel while edit task is open"): the keys that end
 * it, read live from the two commands, and the preference that gives the old
 * Escape back. Never with that preference on (the edit ends instead).
 *
 * The status bar's action message, as every command hint: the same text
 * again only restarts its timer, and nothing goes to the report view.
 *
 * It replaces an in-view notice that showed once per edit and three times
 * in all; its count (View/EscapeEndsEditNoticeShown) is gone, and a stored
 * value is left alone and ignored.
 */
class GuiExport EscapeEndsEditNotice
{
    Q_DECLARE_TR_FUNCTIONS(Gui::EscapeEndsEditNotice)

public:
    /// Escape ended no edit in `viewer`'s and cancelled nothing: say so
    static void offer(View3DInventorViewer* viewer);
    /// Escape ended no edit running in `view` -- a 3D view, or a view an
    /// edit runs in of its own, a TechDraw page -- and cancelled nothing; or
    /// `editLike` (TaskView::TaskDialog::setEditLike), a panel working as
    /// an edit there: say so
    static void offerIn(MDIView* view, bool editLike = false);
    /// Escape came through the task panel of an edit of `docName`: the
    /// active view, if it is that document's and in edit; with `editLike`,
    /// the panel works as an edit, and is said of in any view.
    static void offerInActiveView(const char* docName, bool editLike = false);

    /// The message. Every name in it is the one the user sees, through the
    /// same translation as where it is shown: the checkbox's text and its
    /// page's and group's titles in the preferences dialog, the Edit menu,
    /// End edit and its key.
    static QString text();
};

}  // namespace Gui
