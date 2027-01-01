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

#include "PreCompiled.h"
#include <algorithm>
#include <optional>

#ifndef _PreComp_
# include <cfloat>

# include <cmath>
# include <Inventor/nodes/SoSeparator.h>

# include <QApplication>
#endif

#include <Base/Console.h>
#include <Base/Parameter.h>
#include <App/Application.h>
#include <Mod/Part/App/PropertyTopoShape.h>

#include <Gui/Application.h>
#include <Gui/Document.h>
#include <Gui/MDIView.h>
#include <Gui/View3DInventor.h>
#include <Gui/View3DInventorViewer.h>
#include <Gui/ViewProvider.h>
#include <Gui/ViewProviderDocumentObject.h>

#include <Gui/Inventor/SoFCGrid.h>
#include <Gui/ViewerContext.h>

#include "ViewProviderGridExtension.h"


using namespace PartGui;
using namespace std;

EXTENSION_PROPERTY_SOURCE(PartGui::ViewProviderGridExtension, Gui::ViewProviderExtension)

App::PropertyQuantityConstraint::Constraints ViewProviderGridExtension::GridSizeRange = { 0.001,DBL_MAX,1.0 };

namespace PartGui {

// The sketch grid is one Gui::SoFCGrid (docs/ShaderGrid.md sec 8): its
// fields are this extension's properties and preferences, and each view
// that shows the edit draws the lattice its own camera gives, Coin or the
// render engine alike. Nothing here follows a camera any more: no sensor,
// no rebuild on a zoom, a pan or a recompute, no lag of a frame, and no
// grid geometry in anyone's bounding box.
class GridExtensionP {
public:
    explicit GridExtensionP(ViewProviderGridExtension *);
    ~GridExtensionP();

    void drawGrid();
    /// The grid is in the scene, which drawGrid() decides and nothing else
    bool isDrawn() const;

    void setEnabled(bool enable);
    bool getEnabled() const;

    SoSeparator * getGridRoot();

    void getClosestGridPoint(double &x, double &y) const;
    double getGridSize() const;

    // Configurable parameters (to be configured by specific VP)
    int GridSizePixelThreshold = 15;
    int GridNumberSubdivision = 10;
    int GridLinePattern = 0x0f0f;
    int GridDivLinePattern = 0xffff;
    int GridLineWidth = 1;
    int GridDivLineWidth = 2;
    unsigned int GridLineColor;
    unsigned int GridDivLineColor;
    float GridTransparency = 0.6f;
    /// what counts in place of ShowGrid and GridAuto, once it was said
    std::optional<bool> Shown;
    std::optional<bool> AutoSpacing;

    /// the view the pointer event being handled came through, which the
    /// grid snapped to is measured for (ShaderGrid.md decision 2)
    const Gui::ViewerContext *snapViewer = nullptr;

private:
    void updateFields();
    const Gui::ViewerContext *gridViewer() const;

    ViewProviderGridExtension * vp;
    bool enabled = false;

    // scenograph
    SoSeparator * GridRoot;
    Gui::SoFCGrid * Grid;
};

} // namespace PartGui


GridExtensionP::GridExtensionP(ViewProviderGridExtension * vp):
    vp(vp)
{
    SbColor lineCol(0.7f, 0.7f, 0.7f);
    GridLineColor = lineCol.getPackedValue();
    GridDivLineColor = GridLineColor;

    GridRoot = new SoSeparator();
    GridRoot->ref();
    GridRoot->setName("GridRoot");
    Grid = new Gui::SoFCGrid;
    Grid->ref();
}

GridExtensionP::~GridExtensionP()
{
    Gui::coinRemoveAllChildren(GridRoot);
    GridRoot->unref();
    Grid->unref();
}

void GridExtensionP::updateFields()
{
    // a packed colour's RGB with the grid's transparency as its alpha
    auto rgba = [this](unsigned int packed) {
        const auto alpha = static_cast<uint32_t>(
            std::lround(std::clamp(1.0f - GridTransparency, 0.0f, 1.0f) * 255.0f));
        return (static_cast<uint32_t>(packed) & 0xffffff00u) | alpha;
    };
    Grid->spacing = static_cast<float>(vp->GridSize.getValue());
    Grid->majorEvery = GridNumberSubdivision;
    Grid->autoLevels = AutoSpacing.value_or(vp->GridAuto.getValue());
    Grid->minPixelSpacing = static_cast<float>(GridSizePixelThreshold);
    Grid->minorColor = rgba(GridLineColor);
    Grid->majorColor = rgba(GridDivLineColor);
    Grid->minorWidth = static_cast<float>(GridLineWidth);
    Grid->majorWidth = static_cast<float>(GridDivLineWidth);
    Grid->minorPattern = static_cast<unsigned short>(GridLinePattern);
    Grid->majorPattern = static_cast<unsigned short>(GridDivLinePattern);
}

const Gui::ViewerContext * GridExtensionP::gridViewer() const
{
    // the event's view; a served client's replayed event names its mirror;
    // otherwise the view the edit is in
    if (snapViewer)
        return snapViewer;
    if (auto current = Gui::ViewerContext::current())
        return current;
    auto view = Base::freecad_dynamic_cast<Gui::View3DInventor>(
            Gui::Application::Instance->editViewOfNode(vp->getExtendedViewProvider()->getRoot()));
    if (!view) {
        auto editDoc = Gui::Application::Instance->editDocumentOf(
                vp->getExtendedViewProvider()->getObject());
        if (editDoc)
            view = Base::freecad_dynamic_cast<Gui::View3DInventor>(editDoc->getActiveView());
    }
    return view ? view->getViewer() : nullptr;
}

double GridExtensionP::getGridSize() const
{
    // the step that view draws (Render::GridLevels, the rule SoFCGrid and
    // the backend draw by): the grid snapped to is the grid on the screen
    // the pointer is on
    const Render::GridSpec spec = Grid->spec();
    const Gui::ViewerContext *viewer = gridViewer();
    if (!viewer)
        return Render::gridLevelStep(spec, 0);
    const SbVec2s pixels = viewer->getViewportRegion().getViewportSizePixels();
    if (pixels[0] <= 0 || pixels[1] <= 0)
        return Render::gridLevelStep(spec, 0);
    return Render::gridStep(spec, viewer->getMaxDimension(),
                            std::max(pixels[0], pixels[1]));
}

void GridExtensionP::getClosestGridPoint(double &x, double &y) const
{
    const double gridValue = getGridSize();
    auto closestdim = [](double &dim, double gridValue) {
        dim = dim / gridValue;
        dim = dim < 0.0 ? ceil(dim - 0.5) : floor(dim + 0.5);
        dim *= gridValue;
    };

    closestdim(x, gridValue);
    closestdim(y, gridValue);
}

void GridExtensionP::setEnabled(bool enable)
{
    enabled = enable;
    drawGrid();
}

bool GridExtensionP::getEnabled() const
{
    return enabled;
}

SoSeparator * GridExtensionP::getGridRoot()
{
    return GridRoot;
}

void GridExtensionP::drawGrid()
{
    const bool before = isDrawn();
    if (Shown.value_or(vp->ShowGrid.getValue()) && enabled) {
        updateFields();
        if (GridRoot->findChild(Grid) < 0)
            GridRoot->addChild(Grid);
    }
    else {
        Gui::coinRemoveAllChildren(GridRoot);
    }
    if (isDrawn() != before) {
        ViewProviderGridExtension::signalGridDrawn()();
    }
}

bool GridExtensionP::isDrawn() const
{
    return GridRoot->findChild(Grid) >= 0;
}

void ViewProviderGridExtension::attachViewer(Gui::ViewerContext *)
{
    // nothing follows a camera any more: each view draws its own grid
}

void ViewProviderGridExtension::detachViewer()
{
    pImpl->snapViewer = nullptr;
}

void ViewProviderGridExtension::setGridSnapViewer(const Gui::ViewerContext *viewer)
{
    pImpl->snapViewer = viewer;
}

bool ViewProviderGridExtension::isGridDrawn() const
{
    return pImpl->isDrawn();
}

fastsignals::signal<void()>& ViewProviderGridExtension::signalGridDrawn()
{
    static fastsignals::signal<void()> signal;
    return signal;
}

ViewProviderGridExtension::ViewProviderGridExtension()
{

    EXTENSION_ADD_PROPERTY_TYPE(ShowGrid, (false), "Grid", (App::PropertyType)(App::Prop_None), "Switch the grid on/off");
    EXTENSION_ADD_PROPERTY_TYPE(GridSize, (10.0), "Grid", (App::PropertyType)(App::Prop_None), "Gap size of the grid");
    EXTENSION_ADD_PROPERTY_TYPE(GridAuto, (true), "Grid", (App::PropertyType)(App::Prop_None), "Change size of grid based on view area.");

    initExtensionType(ViewProviderGridExtension::getExtensionClassTypeId());

    GridSize.setConstraints(&GridSizeRange);

    pImpl = std::make_unique<GridExtensionP>(this);


}

ViewProviderGridExtension::~ViewProviderGridExtension() = default;

void ViewProviderGridExtension::setGridEnabled(bool enable)
{
    pImpl->setEnabled(enable);
}

void ViewProviderGridExtension::drawGrid(bool)
{
    pImpl->drawGrid();
}

void ViewProviderGridExtension::setGridOrientation(Base::Vector3d, Base::Rotation)
{
    // the grid lies in the edit's own coordinates (GridRoot sits in the
    // sketch's edit content): nothing to place
}

SoSeparator* ViewProviderGridExtension::getGridNode()
{
    return pImpl->getGridRoot();
}

double ViewProviderGridExtension::getGridSize() const
{
    return pImpl->getGridSize();
}

void ViewProviderGridExtension::getClosestGridPoint(double &x, double &y) const
{
    return pImpl->getClosestGridPoint(x, y);
}

void ViewProviderGridExtension::extensionUpdateData(const App::Property*)
{
    // a recompute changes nothing about the grid
}

void ViewProviderGridExtension::extensionOnChanged(const App::Property* prop)
{
    if(pImpl->getEnabled()) {
        if (prop == &ShowGrid ||
            prop == &GridAuto ||
            prop == &GridSize ) {
                pImpl->drawGrid();
        }
    }
}

void ViewProviderGridExtension::setGridSizePixelThreshold(int value)
{
    pImpl->GridSizePixelThreshold = value;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridNumberSubdivision(int value)
{
    pImpl->GridNumberSubdivision = value;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridLinePattern(int pattern)
{
    pImpl->GridLinePattern = pattern;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridDivLinePattern(int pattern)
{
    pImpl->GridDivLinePattern = pattern;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridLineWidth(int width)
{
    pImpl->GridLineWidth = width;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridDivLineWidth(int width)
{
    pImpl->GridDivLineWidth = width;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridLineColor(const App::Color & color)
{
    pImpl->GridLineColor = color.getPackedValue();
    drawGrid(false);
}

void ViewProviderGridExtension::setGridDivLineColor(const App::Color & color)
{
    pImpl->GridDivLineColor = color.getPackedValue();
    drawGrid(false);
}

void ViewProviderGridExtension::setGridTransparency(float transparency)
{
    pImpl->GridTransparency = transparency;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridShown(bool shown)
{
    pImpl->Shown = shown;
    drawGrid(false);
}

void ViewProviderGridExtension::setGridAutoSpacing(bool on)
{
    pImpl->AutoSpacing = on;
    drawGrid(false);
}

bool ViewProviderGridExtension::extensionHandleChangedPropertyType(Base::XMLReader& reader,
    const char* TypeName,
    App::Property* prop)
{
    Base::Type inputType = Base::Type::fromName(TypeName);

    if (prop->isDerivedFrom<App::PropertyFloat>() &&
        inputType.isDerivedFrom(App::PropertyFloat::getClassTypeId())) {
        // Do not directly call the property's Restore method in case the implementation
        // has changed. So, create a temporary PropertyFloat object and assign the value.
        App::PropertyFloat floatProp;
        floatProp.Restore(reader);
        static_cast<App::PropertyFloat*>(prop)->setValue(floatProp.getValue());
        return true;
    }

    return false;
}

namespace Gui {
    EXTENSION_PROPERTY_SOURCE_TEMPLATE(PartGui::ViewProviderGridExtensionPython, PartGui::ViewProviderGridExtension)

// explicit template instantiation
    template class PartGuiExport ViewProviderExtensionPythonT<PartGui::ViewProviderGridExtension>;
}
