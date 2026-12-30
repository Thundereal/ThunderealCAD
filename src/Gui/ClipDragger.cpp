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


#include "PreCompiled.h"
#ifndef _PreComp_
# include <Inventor/nodes/SoBaseColor.h>
# include <Inventor/nodes/SoClipPlane.h>
# include <Inventor/nodes/SoCoordinate3.h>
# include <Inventor/nodes/SoDrawStyle.h>
# include <Inventor/nodes/SoIndexedLineSet.h>
# include <Inventor/nodes/SoPickStyle.h>
# include <Inventor/nodes/SoSeparator.h>
# include <QColor>
#endif

#include <Base/Tools.h>
#include "ClipDragger.h"
#include "SoFCUnifiedSelection.h"
#include "View3DInventorViewer.h"
#include "ViewParams.h"

using namespace Gui;

SO_NODE_SOURCE(ClipDragger);

ClipDragger::ClipDragger(SoClipPlane *clip, bool custom)
{
    SO_NODE_CONSTRUCTOR(ClipDragger);
    SO_NODE_ADD_FIELD(plane, (SbPlane(SbVec3f(0,0,1), 0)));
    SO_NODE_ADD_FIELD(planeSize, (ViewParams::getClipPlaneSize()));
    SO_NODE_ADD_FIELD(lineWidth, (ViewParams::getClipPlaneLineWidth()));
    QColor c(ViewParams::getClipPlaneColor().c_str());
    if (!c.isValid())
        c = QColor(ViewParams::defaultClipPlaneColor().c_str());
    SO_NODE_ADD_FIELD(planeColor, (c.redF(),c.greenF(),c.blueF()));

    init(clip, custom);
}

ClipDragger::~ClipDragger()
{
}
    
void ClipDragger::init(SoClipPlane *clip, bool custom)
{
    if (this->clip || !clip)
        return;

    this->clip = clip;
    // hideTranslationX();
    // hideTranslationY();
    hideRotationZ();
    if (!custom) {
        hideRotationX();
        hideRotationY();
    }

    SoSeparator *sep = new SoSeparator;
    auto pickStyle = new SoPickStyle;
    pickStyle->style.setValue(SoPickStyle::UNPICKABLE);
    sep->addChild(pickStyle);

    this->color = new SoBaseColor;
    this->color->rgb.setValue(this->planeColor.getValue());
    sep->addChild(this->color);

    this->drawStyle = new SoDrawStyle;
    this->drawStyle->lineWidth.setValue(this->lineWidth.getValue());
    sep->addChild(this->drawStyle);

    sep->renderCaching = SoSeparator::OFF;
    coords = new SoCoordinate3;
    updateSize();
    sep->addChild(coords);

    static const int32_t lines[6] = { 0, 1, 2, 3, 0, -1 };
    auto lineset = new SoIndexedLineSet;
    lineset->coordIndex.setNum(6);
    lineset->coordIndex.setValues(0, 6, lines);
    sep->addChild (lineset);

    auto root = SO_GET_ANY_PART(this, "annotation", SoFCPathAnnotation);
    root->addChild(sep);

    addStartCallback([](void *ctx, SoDragger*){reinterpret_cast<ClipDragger*>(ctx)->onDragStart();}, this);
    addFinishCallback([](void *ctx, SoDragger*){reinterpret_cast<ClipDragger*>(ctx)->onDragFinish();}, this);
    addMotionCallback([](void *ctx, SoDragger*){reinterpret_cast<ClipDragger*>(ctx)->onDragMotion();}, this);

    this->plane.setValue(clip->plane.getValue());
    this->plane.connectFrom(&clip->plane);
}

void ClipDragger::onDragStart()
{
}

void ClipDragger::onDragFinish()
{
    onDragMotion();
    if (dragDone)
        dragDone(this);
}

void ClipDragger::onDragMotion()
{
    Base::StateLocker lock(busy);
    SbVec3f n, t;
    auto r = this->rotation.getValue();
    r.multVec(SbVec3f(0, 0, 1), n);
    r.inverse().multVec(this->translation.getValue(), t);
    clip->plane.setValue(SbPlane(n, t[2]));
}

void ClipDragger::updateSize()
{
    float size = planeSize.getValue() * 0.5f;
    SbVec3f verts[4] = {
        SbVec3f(size,size,0),   SbVec3f(size,-size,0),
        SbVec3f(-size,-size,0), SbVec3f(-size,size,0),
    };
    coords->point.setNum(4);
    coords->point.setValues(0, 4, verts);
}

void ClipDragger::notify(SoNotList * l)
{
    SoField * f = l->getLastField();
    if (f == &this->planeSize)
        updateSize();
    else if (f == &this->plane) {
        if (busy) return;
        Base::StateLocker lock(busy);
        SbVec3f t;
        this->rotation.getValue().inverse().multVec(this->translation.getValue(), t);

        SbRotation rot(SbVec3f(0,0,1), plane.getValue().getNormal());
        this->rotation.setValue(rot);

        t[2] = plane.getValue().getDistanceFromOrigin();
        rot.multVec(t, t);
        this->translation.setValue(t);
    }
    else if (f == &this->planeColor)
        this->color->rgb.setValue(this->planeColor.getValue());
    else if (f == &this->lineWidth)
        this->drawStyle->lineWidth.setValue(this->lineWidth.getValue());
    else
        inherited::notify(l);
}

void ClipDragger::initClass(void)
{
    SO_NODE_INIT_CLASS(ClipDragger,SoFCCSysDragger,"ClipDragger");
}

HandlesOnlyPicked::HandlesOnlyPicked(View3DInventorViewer* viewer)
    : scene(static_cast<SoGroup*>(viewer->getSceneGraph()))
    , style(new SoPickStyle)
{
    style->style.setValue(SoPickStyle::UNPICKABLE);
    // An object's own pick style does not bring it back
    style->setOverride(TRUE);
}

HandlesOnlyPicked::~HandlesOnlyPicked()
{
    set(false);
}

void HandlesOnlyPicked::set(bool on)
{
    const int at = scene->findChild(style);
    if (on && at < 0) {
        scene->insertChild(style, 0);
    }
    else if (!on && at >= 0) {
        scene->removeChild(at);
    }
}
