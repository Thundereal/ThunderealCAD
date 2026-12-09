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

#include <QFrame>
#include <QPointer>
#include <QTimer>

#include <FCGlobal.h>

class QLabel;

namespace Gui
{

class View3DInventorViewer;

/** The one-line notice a plain Escape gets in an edit it no longer ends.
 *
 * Escape stopped ending edits (Std_ResetEdit, Shift+Esc, ends them;
 * docs/HandsOnQueue.md entry 203), and a user used to the old key presses
 * it and sees nothing happen. This says so, in the edit's own 3D view,
 * bottom-centre: what the key is now, read live from Std_ResetEdit, and
 * two buttons -- "Let Esc end edits again" turns View/EscapeEndsEdit on,
 * "Do not show again" stops it.
 *
 * Shown at most once per edit session and three times in all
 * (View/EscapeEndsEditNoticeShown); never while Escape cancelled something
 * inside the edit -- a tool, a drag, a selection rectangle -- because those
 * take the key before it gets here. Hidden after ten seconds, or when the
 * edit ends.
 *
 * A child widget of the desktop viewer that takes no focus: the focus stays
 * where it was, a render dump (which reads the GL frame) does not see it,
 * and a served view, having no desktop viewer, gets none.
 */
class GuiExport EscapeEndsEditNotice: public QFrame
{
    Q_OBJECT

public:
    /// Escape ended no edit in `viewer`'s; shows the notice there if due.
    static void offer(View3DInventorViewer* viewer);
    /// Escape came through the task panel of an edit of `docName`: the
    /// active view, if it is that document's and in edit.
    static void offerInActiveView(const char* docName);

    /// How many times the notice may show in all
    static constexpr long MaxShows = 3;

protected:
    bool eventFilter(QObject* obj, QEvent* ev) override;

private:
    explicit EscapeEndsEditNotice(View3DInventorViewer* viewer);
    void place();
    static void watchEdits();

    QPointer<View3DInventorViewer> viewer;
    QLabel* label = nullptr;
    QTimer timer;
};

}  // namespace Gui
