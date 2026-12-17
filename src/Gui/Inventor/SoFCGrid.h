/***************************************************************************
 *   Copyright (c) 2026 Zheng, Lei <realthunder.dev@gmail.com>             *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the GNU     *
 *   Library General Public License for more details.                      *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef GUI_INVENTOR_SOFCGRID_H
#define GUI_INVENTOR_SOFCGRID_H

#include <Inventor/fields/SoSFBool.h>
#include <Inventor/fields/SoSFFloat.h>
#include <Inventor/fields/SoSFInt32.h>
#include <Inventor/fields/SoSFUInt32.h>
#include <Inventor/fields/SoSFUShort.h>
#include <Inventor/nodes/SoShape.h>
#include <FCGlobal.h>

#include "../Renderer/GridLevels.h"

class SbViewVolume;
class SbViewportRegion;
class SoState;

namespace Gui
{

/// A construction grid drawn by whichever camera looks at it
/// (docs/ShaderGrid.md sec 4): it lies in the node's local XY plane at z = 0,
/// its fields hold nothing that depends on a camera, and each view works out
/// its own lattice from them and its camera (Render::GridLevels) as it draws.
/// Nothing in the scene changes when a camera moves. It is unpickable and
/// counts in no bounding box.
///
/// Python reaches it by type name:
///   grid = coin.SoType.fromName("SoFCGrid").createInstance()
class GuiExport SoFCGrid: public SoShape
{
    using inherited = SoShape;
    SO_NODE_HEADER(SoFCGrid);

public:
    static void initClass();
    SoFCGrid();

    /// Render::GridSpec's fields, one by one
    SoSFFloat spacing;
    SoSFInt32 majorEvery;
    SoSFBool autoLevels;
    SoSFInt32 levelFactor;
    SoSFFloat minPixelSpacing;
    SoSFFloat halfExtent;
    SoSFUInt32 minorColor;  ///< RGBA, alpha = 1 - transparency
    SoSFUInt32 majorColor;
    SoSFFloat minorWidth;
    SoSFFloat majorWidth;
    SoSFUShort minorPattern;
    SoSFUShort majorPattern;
    SoSFUInt32 axisColorU;  ///< alpha 0 = no axis line
    SoSFUInt32 axisColorV;
    SoSFBool fade;

    /// The fields as the camera-free spec the backend and the wire carry.
    Render::GridSpec spec() const;

    /// The view size the level rule takes for a view volume -- what
    /// ViewerContext::getMaxDimension() answers for the same camera: an
    /// orthographic volume's width, a perspective one's width at the focal
    /// distance.
    static double viewSize(const SbViewVolume& vv, float focalDistance);

    /// The most lines one level draws across the view, each way; a level
    /// denser than that is dropped (GridLevels).
    static constexpr int maxLinesPerLevel = Render::kGridMaxLinesPerLevel;

protected:
    ~SoFCGrid() override = default;
    void GLRender(SoGLRenderAction* action) override;
    void rayPick(SoRayPickAction* action) override;
    void computeBBox(SoAction* action, SbBox3f& box, SbVec3f& center) override;
    void generatePrimitives(SoAction* action) override;

private:
    void drawLines(SoState* state);
};

}  // namespace Gui

#endif  // GUI_INVENTOR_SOFCGRID_H
