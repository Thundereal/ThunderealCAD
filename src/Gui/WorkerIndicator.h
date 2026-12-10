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

#ifndef GUI_WORKER_INDICATOR_H
#define GUI_WORKER_INDICATOR_H

#include <memory>

#include <QToolButton>

#include <FCGlobal.h>

namespace Gui
{

/** The status bar's worker button: shows and flips the master switch of
 * the worker processes, Enabled of Preferences/Workers (the first checkbox
 * of the Workers group on Preferences > General > Document). Lit, work may
 * be handed to a worker process, each kind by its own switch; off, none is,
 * and the pool lets its standing workers and their copies go
 * (docs/WorkerProcess.md sec 106). The program's setting, not a view's.
 */
class GuiExport WorkerIndicator: public QToolButton
{
    Q_OBJECT

public:
    explicit WorkerIndicator(QWidget* parent = nullptr);
    ~WorkerIndicator() override;

    /// The parameter's value shown: the icon, the check and the tooltip
    void updateState();
    /// The last recompute made in this process although workers are on, and
    /// why (report 294): on the tooltip of every worker button
    static void noteMadeHere(const QString& text);

private:
    void toggle();

    class ParamObserver;
    std::unique_ptr<ParamObserver> observer;
};

}  // namespace Gui

#endif  // GUI_WORKER_INDICATOR_H
