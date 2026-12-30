/***************************************************************************
 *   Copyright (c) 2005 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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


#ifndef TECHDRAW_WORKBENCH_H
#define TECHDRAW_WORKBENCH_H

#include <Mod/TechDraw/TechDrawGlobal.h>

#include <Gui/Workbench.h>

namespace Gui {
class MDIView;
}

namespace TechDrawGui {

/**
 * @author Werner Mayer
 */
class TechDrawGuiExport Workbench : public Gui::StdWorkbench
{
    TYPESYSTEM_HEADER_WITH_OVERRIDE();

public:
    Workbench();
    ~Workbench() override;

    /// The tools of a page that work on the model, for the 3D view beside it
    static void addToolsBesidePage(Gui::ToolBarItem& bar);
    /// Whether \a view is a 3D view with a page on show in the same tab, and nothing in edit
    static bool isBesidePage(Gui::MDIView* view);

protected:
    Gui::MenuItem* setupMenuBar() const override;
    Gui::ToolBarItem* setupToolBars() const override;
    Gui::ToolBarItem* setupCommandBars() const override;
};

} // namespace TechDrawGui


#endif // TECHDRAW_WORKBENCH_H
