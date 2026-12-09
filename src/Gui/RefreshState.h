/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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

#ifndef GUI_REFRESHSTATE_H
#define GUI_REFRESHSTATE_H

#include <string>

#include <QString>

#include <FCGlobal.h>

namespace App
{
class Document;
}

namespace Gui
{
class Command;
}

namespace Gui
{

/** Why Std_Refresh cannot recompute `doc` now (docs/WorkerProcess.md
 * sec 103). The one question both the button's state (its isActive()) and
 * the refusal in Command::invoke ask, so that the two cannot disagree: the
 * button is grey exactly when a press would be refused. The document is
 * the Gui active one's, which is what the command recomputes. Not a
 * reason: nothing touched (the button is grey, a press does nothing and
 * says nothing, as before); a recompute running in a worker (a press here
 * waits for it and takes its result, so it can recompute).
 */
enum class RefreshBlock
{
    None,
    /// No active document
    NoDocument,
    /// Restoring, or its view providers or visuals still being made: the
    /// document carries LiveImport for the load (Application::refreshLiveLoad)
    Loading,
    /// LiveImport set by an import writing into it (Gui.setLiveImport)
    Importing,
    /// A recompute of it is running here and pumps events: a second one
    /// would be "Recursive calling of recompute" and do nothing
    Recomputing,
    /// Undo, redo or a replay running: Document::recompute() returns at once
    Transaction,
    /// A partial document: recompute() asks for it to be reloaded
    Partial,
    /// A pinned version, kept as it was saved: recompute() leaves it
    Pinned,
};

/// What blocks a recompute of `doc` by Std_Refresh now; cheap, no walk
GuiExport RefreshBlock refreshBlock(const App::Document* doc);
/// Whether Std_Refresh would recompute `doc` now: nothing blocks it and
/// something in it must be recomputed
GuiExport bool refreshAble(const App::Document* doc);
/// The block said in the status bar, translated
GuiExport QString refreshBlockText(RefreshBlock block, const App::Document* doc);
/// The block said in the report view
GuiExport std::string refreshBlockReason(RefreshBlock block, const App::Document* doc);
/** `cmd`'s tool tip and status tip: why it is grey while `block` keeps it
 * so -- a grey action takes no click and no shortcut, so this is all the
 * user is told (report 287: grey 14-22 s after a revert, nothing said) --
 * its own otherwise. Changed only when what it says changes.
 */
GuiExport void showRefreshBlock(Command* cmd, RefreshBlock block, const App::Document* doc);

/** Std_Refresh's action tested again at once, not on the main window's
 * timer: called on each transition of refreshBlock()/refreshAble() -- a
 * load's start and end, a recompute's start and end, undo and redo, the
 * active document changing, an object touched or untouched. On the GUI
 * thread; from another it is queued there.
 */
GuiExport void syncRefresh();

/// Connects syncRefresh() to the transitions; once, at start
GuiExport void watchRefresh();

}  // namespace Gui

#endif  // GUI_REFRESHSTATE_H
