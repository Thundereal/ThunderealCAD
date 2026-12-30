/***************************************************************************
 *   Copyright (c) 2013 Werner Mayer <wmayer[at]users.sourceforge.net>     *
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

#ifndef GUI_CLIPDRAGGER_H
#define GUI_CLIPDRAGGER_H

#include <functional>

#include <FCGlobal.h>
#include <Inventor/fields/SoSFColor.h>
#include <Inventor/fields/SoSFFloat.h>
#include <Inventor/fields/SoSFPlane.h>
#include "InventorBase.h"
#include "SoFCCSysDragger.h"

class SoDrawStyle;
class SoClipPlane;
class SoBaseColor;
class SoCoordinate3;
class SoGroup;
class SoPickStyle;

/** The handle of a clipping plane in the 3D view: arrows and rings, and the
 * plane's frame. It moves the SoClipPlane it is given and follows it. Of
 * View > Clipping Plane, and of a PMI view's clipping.
 */
class GuiExport ClipDragger : public Gui::SoFCCSysDragger {
    typedef SoFCCSysDragger inherited;

    SO_NODE_HEADER(ClipDragger);

public:
    SoSFFloat planeSize;
    SoSFFloat lineWidth;
    SoSFColor planeColor;
    SoSFPlane plane;
    std::function<void(ClipDragger*)> dragDone;

    static void initClass(void);

    ClipDragger(SoClipPlane *clip = nullptr, bool custom = false);
    ~ClipDragger();

    virtual void notify(SoNotList * l) override;

    void init(SoClipPlane *clip, bool custom = false);

    SoClipPlane *getClipPlane() const {return clip;}

    void onDragStart();
    void onDragFinish();
    void onDragMotion();
    void updateSize();

private:
    Gui::CoinPtr<SoCoordinate3> coords;
    Gui::CoinPtr<SoClipPlane> clip;
    Gui::CoinPtr<SoBaseColor> color;
    Gui::CoinPtr<SoDrawStyle> drawStyle;
    bool busy = false;
};

namespace Gui
{
class View3DInventorViewer;

/** While it is on, nothing of a 3D view's scene is picked: a press is a
 * handle's, which stands beside the scene (getAuxSceneGraph()), or nothing's.
 * That view's alone. Let go of on every way out by its end, the 3D view there
 * still or not. Of View > Clipping Plane, and of a PMI view's clipping.
 */
class GuiExport HandlesOnlyPicked
{
public:
    explicit HandlesOnlyPicked(View3DInventorViewer* viewer);
    ~HandlesOnlyPicked();
    HandlesOnlyPicked(const HandlesOnlyPicked&) = delete;
    HandlesOnlyPicked& operator=(const HandlesOnlyPicked&) = delete;

    void set(bool on);

private:
    CoinPtr<SoGroup> scene;
    CoinPtr<SoPickStyle> style;
};
}  // namespace Gui

#endif // GUI_CLIPDRAGGER_H
