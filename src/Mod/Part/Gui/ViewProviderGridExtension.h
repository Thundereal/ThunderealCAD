/***************************************************************************
 *   Copyright (c) 2023 Abdullah Tahiri <abdullah.tahiri.yo@gmail.com>     *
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


#ifndef PARTGUI_VIEWPROVIDERGRIDEXTENSION_H
#define PARTGUI_VIEWPROVIDERGRIDEXTENSION_H

#include <Base/Vector3D.h>
#include <Base/Rotation.h>
#include <App/MaterialAppearance.h>
#include <fastsignals/signal.h>

#include <App/PropertyStandard.h>
#include <App/PropertyUnits.h>
#include <Gui/ViewProviderExtensionPython.h>

#include <Mod/Part/PartGlobal.h>

namespace PartGui {

class GridExtensionP;

class PartGuiExport ViewProviderGridExtension : public Gui::ViewProviderExtension
{
    EXTENSION_PROPERTY_HEADER_WITH_OVERRIDE(PartGui::ViewProviderGridExtension);

public:
    App::PropertyBool ShowGrid;
    App::PropertyLength GridSize;
    App::PropertyBool GridAuto;

    /// constructor
    ViewProviderGridExtension();
    ~ViewProviderGridExtension() override;

    void setGridEnabled(bool enable);

    void drawGrid(bool cameraUpdate);

    void extensionUpdateData(const App::Property*) override;

    SoSeparator* getGridNode();

    void setGridOrientation(Base::Vector3d origin, Base::Rotation rotation);

    /** Return the distance to the closest point in the grid.
    *   The point closer to the grid is returned by reference
    */
    void getClosestGridPoint(double &x, double &y) const;
    double getGridSize() const;

    void attachViewer(Gui::ViewerContext *viewer);
    void detachViewer();
    /// The view the pointer event being handled came through: what
    /// getGridSize() and getClosestGridPoint() measure the grid for, so a
    /// point snaps to the grid on the screen it is placed on. Null between
    /// events (the edit's view, or a served client's mirror, then).
    void setGridSnapViewer(const Gui::ViewerContext *viewer);
    /// Whether the views of the edit draw the grid: ShowGrid, or what
    /// setGridShown() said in its place, while the grid is enabled. A point snaps to a grid that is drawn (register 1631).
    bool isGridDrawn() const;
    /// Said when a grid, anyone's, has come to be drawn or has ceased to be:
    /// what a button greyed by isGridDrawn() listens to
    static fastsignals::signal<void()>& signalGridDrawn();

protected:
    void extensionOnChanged(const App::Property*) override;

    // configuration parameters
    void setGridSizePixelThreshold(int value);
    void setGridNumberSubdivision(int value);
    void setGridLinePattern(int pattern);
    void setGridDivLinePattern(int pattern);
    void setGridLineWidth(int width);
    void setGridDivLineWidth(int width);
    void setGridLineColor(const App::Color & color);
    void setGridDivLineColor(const App::Color & color);
    void setGridTransparency(float transparency);
    /// For an object whose grid is switched for the whole application: from
    /// the first call on these count, and ShowGrid and GridAuto no longer do
    void setGridShown(bool shown);
    void setGridAutoSpacing(bool on);

    bool extensionHandleChangedPropertyType(Base::XMLReader &reader, const char * TypeName, App::Property * prop) override;


private:
    static const char* GridStyleEnums[];
    static App::PropertyQuantityConstraint::Constraints GridSizeRange;

    friend class GridExtensionP;
    std::unique_ptr<GridExtensionP> pImpl;


};

using ViewProviderGridExtensionPython = Gui::ViewProviderExtensionPythonT<PartGui::ViewProviderGridExtension>;


} // namespace PartGui


#endif // PARTGUI_VIEWPROVIDERGRIDEXTENSION_H

