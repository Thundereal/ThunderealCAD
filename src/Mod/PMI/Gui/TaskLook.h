// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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
#ifndef PMIGUI_TASKLOOK_H
#define PMIGUI_TASKLOOK_H

#include <App/DocumentObserver.h>
#include <Gui/TaskViewDirection.h>

class QPushButton;

namespace Gui
{
class ViewerContext;
}

namespace PMI
{
class View;
}

namespace PMIGui
{

class ViewProviderView;

/** The View Direction panel for a PMI view (register 1497): the PMI view is made
 * active and looked at from another side, by angles or in line with its cut. OK
 * writes where the 3D view looks from then into it, one undo step; Cancel puts
 * the 3D view back, and what was active in it.
 */
class TaskDlgLook: public Gui::TaskDlgViewDirection
{
    Q_OBJECT

public:
    TaskDlgLook(PMI::View* view, Gui::View3DInventor* mdi);
    ~TaskDlgLook() override;

    /// The panel for \a vp's PMI view in the 3D view in front, raised where it
    /// is up already
    static void show(ViewProviderView* vp);
    /// The clip of \a view changed
    static void changed(const PMI::View* view);
    /// Another PMI view, or none, is active in \a viewer: the panel of the one
    /// that was goes, and writes nothing
    static void left(const Gui::ViewerContext* viewer);

    bool accept() override;
    bool reject() override;
    void closed() override;
    QDialogButtonBox::StandardButtons getStandardButtons() const override
    {
        return QDialogButtonBox::Ok | QDialogButtonBox::Cancel;
    }

private:
    PMI::View* view() const;
    void showCut();
    /// Whether the 3D view looks from elsewhere than the PMI view did
    bool moved() const;

    App::DocumentObjectT _obj;
    /// The one that was active before
    App::DocumentObjectT _before;
    /// The camera as the PMI view sets it
    Gui::CoinPtr<SoCamera> _set;
    QPushButton* _cut;
    bool _ended = false;
};

}  // namespace PMIGui

#endif  // PMIGUI_TASKLOOK_H
