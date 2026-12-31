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
#ifndef GUI_VIEWWORKBENCH_H
#define GUI_VIEWWORKBENCH_H

#include <vector>

#include <FCGlobal.h>

namespace Gui
{
class MDIView;

/** The workbench goes with the active view (docs/ViewPlacement.md, "The workbench of a
 * view"): one that names a workbench of its own (MDIView::ownWorkbench(), a drawing
 * page's) activates it, and any other view brings back the one last used outside such a
 * view. By the view, not by the tab: a page opens beside the model in one tab.
 *
 * Nothing is changed while something is in edit, a task panel or a menu is open, a mouse
 * button is down or a tool runs (Hold). Once that is over it goes by the view that is
 * active then, one change at most. Nor for a view that Qt gave the focus back to as a
 * window came forward: that is no choice of the user's.
 */
class GuiExport ViewWorkbench
{
public:
    /// Follows the active view from here on; by the main window, once
    static void start();
    /// Looked at again on the next turn of the event loop: what is shown has changed
    static void later();
    /** What an edit that ends is to give back, where the workbench from before it was
     * \a before: the one the active view is to have, so that it comes in one change.
     * Else \a before.
     */
    static QString afterEdit(const QString& before);

    /// While one is there the workbench stays: a tool that runs, whatever views the user
    /// goes through with it
    class GuiExport Hold
    {
    public:
        Hold();
        ~Hold();
        Hold(const Hold&) = delete;
        Hold& operator=(const Hold&) = delete;
    };

    /// The views on show in the same tab as \a view, in the other cells of its split view
    static std::vector<MDIView*> shownBeside(MDIView* view);
};

}  // namespace Gui

#endif  // GUI_VIEWWORKBENCH_H
