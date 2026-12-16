/***************************************************************************
 *   Copyright (c) 2011 Luke Parry                                         *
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

#include <cmath>

#ifndef _PreComp_
# include <Inventor/actions/SoGetMatrixAction.h>
# include <Inventor/actions/SoGLRenderAction.h>
# include <Inventor/actions/SoCallbackAction.h>
# include <Inventor/actions/SoPickAction.h>
# include <Inventor/actions/SoGetBoundingBoxAction.h>
# include <Inventor/actions/SoGetPrimitiveCountAction.h>
# include <Inventor/elements/SoFocalDistanceElement.h>
# include <Inventor/elements/SoModelMatrixElement.h>
# include <Inventor/elements/SoViewingMatrixElement.h>
# include <Inventor/elements/SoViewportRegionElement.h>
# include <Inventor/elements/SoViewVolumeElement.h>
# include <Inventor/nodes/SoCamera.h>
#endif

#include "SoAutoZoomTranslation.h"


using namespace Gui;

// ------------------------------------------------------

SO_NODE_SOURCE(SoAutoZoomTranslation)

void SoAutoZoomTranslation::initClass()
{
    SO_NODE_INIT_CLASS(SoAutoZoomTranslation, SoTransformation, "AutoZoom");

    // Enable elements for SoGetMatrixAction (#0002268)
    // SoCamera::initClass() enables the SoViewVolumeElement for
    // * SoGLRenderAction
    // * SoGetBoundingBoxAction
    // * SoRayPickAction
    // * SoCallbackAction
    // * SoGetPrimitiveCountAction
    // The element SoViewportRegionElement is enabled by the
    // above listed actions.
    // Additionally, SoViewVolumeElement is enabled for
    // * SoAudioRenderAction
    // * SoHandleEventAction
    // And SoViewportRegionElement is enabled for
    // * SoHandleEventAction
    // * SoGetMatrixAction
    SO_ENABLE(SoGetMatrixAction, SoViewVolumeElement);
}

float SoAutoZoomTranslation::getScaleFactor(SoAction* action, const SbVec3f& origin) const
{
    float scale = scaleFactor.getValue();
    if (!scale) {
        // A share of the view's smaller side at its own place (register
        // 470, phase 2), where the action has a view: one that has none (a
        // search, a selection action) takes scale 1, as it always did.
        // Coin's measure goes across the view; a tall view's width is its
        // smaller side, a wide one's height.
        SoState* state = action->getState();
        if (viewShare.getValue() > 0.f && !billboard.getValue()
            && state->isElementEnabled(SoViewVolumeElement::getClassStackIndex())) {
            const SbViewVolume& vv = SoViewVolumeElement::get(state);
            float across = vv.getWorldToScreenScale(origin, viewShare.getValue());
            if (vv.getWidth() > vv.getHeight() && vv.getWidth() > 0.f) {
                across *= vv.getHeight() / vv.getWidth();
            }
            return across;
        }
        return 1.0;
    }
    // Dividing by 5 seems to work well
    SbViewVolume vv = SoViewVolumeElement::get(action->getState());
    float aspectRatio = SoViewportRegionElement::get(action->getState()).getViewportAspectRatio();
    scale *= vv.getWorldToScreenScale(SbVec3f(0.f, 0.f, 0.f), 0.1f) / (5*aspectRatio);
    return scale;
}

SoAutoZoomTranslation::SoAutoZoomTranslation()
{
    SO_NODE_CONSTRUCTOR(SoAutoZoomTranslation);
    SO_NODE_ADD_FIELD(scaleFactor, (1.0f));
    SO_NODE_ADD_FIELD(billboard, (FALSE));
    SO_NODE_ADD_FIELD(pixelScale, (0.0f));
    SO_NODE_ADD_FIELD(viewShare, (0.0f));
    SO_NODE_ADD_FIELD(datumFlip, (FALSE));
    SO_NODE_ADD_FIELD(flipNormal, (SbVec3f(0.f, 0.f, 1.f)));
    SO_NODE_ADD_FIELD(anchor, (NONE));
    SO_NODE_DEFINE_ENUM_VALUE(Anchor, NONE);
    SO_NODE_DEFINE_ENUM_VALUE(Anchor, PIXEL);
    SO_NODE_DEFINE_ENUM_VALUE(Anchor, POINT);
    SO_NODE_SET_SF_ENUM_TYPE(anchor, Anchor);
    SO_NODE_ADD_FIELD(anchorPixel, (SbVec2f(0.f, 0.f)));
    SO_NODE_ADD_FIELD(anchorPoint, (SbVec3f(0.f, 0.f, 0.f)));
    SO_NODE_ADD_FIELD(anchorOffset, (SbVec2f(0.f, 0.f)));
    SO_NODE_ADD_FIELD(anchorDepth, (1.0f));
    //SO_NODE_ADD_FIELD(abPos, (SbVec3f(0.f,0.f,0.f)));
}

void SoAutoZoomTranslation::GLRender(SoGLRenderAction * action)
{
    SoAutoZoomTranslation::doAction(static_cast<SoAction *>(action));
    inherited::GLRender(action);
}

SbVec3f SoAutoZoomTranslation::anchorWorldPoint(const SbViewVolume& vv, float width,
                                                float height, float focal, int kind,
                                                const SbVec2f& pixel, const SbVec3f& point,
                                                const SbVec2f& offset)
{
    const SbVec3f dir = vv.getProjectionDirection();
    if (width <= 0.f || height <= 0.f)
        return kind == POINT ? point : vv.getProjectionPoint() + dir * focal;
    SbVec2f norm;
    float depth = focal;
    if (kind == POINT) {
        // where the view shows the point, moved by the offset, at its depth
        SbVec3f screen;
        vv.projectToScreen(point, screen);
        norm.setValue(screen[0] + offset[0] / width, screen[1] + offset[1] / height);
        depth = (point - vv.getProjectionPoint()).dot(dir);
    }
    else {
        // device pixels from the top left; the pixel's centre
        norm.setValue((pixel[0] + 0.5f) / width, 1.f - (pixel[1] + 0.5f) / height);
    }
    return vv.getPlanePoint(depth, norm);
}

SbMatrix SoAutoZoomTranslation::anchorMatrix(const SbViewVolume& vv, const SbVec3f& at)
{
    // Facing the viewer: local X the screen's right, Y its up, Z toward the
    // viewer -- the rows of a row-vector matrix
    SbVec3f back = -vv.getProjectionDirection();
    SbVec3f up = vv.getViewUp();
    SbVec3f right = up.cross(back);
    right.normalize();
    up = back.cross(right);
    up.normalize();
    back.normalize();
    return SbMatrix(right[0], right[1], right[2], 0.f,
                    up[0], up[1], up[2], 0.f,
                    back[0], back[1], back[2], 0.f,
                    at[0], at[1], at[2], 1.f);
}

bool SoAutoZoomTranslation::anchoredMatrix(SoAction* action, SbMatrix& matrix) const
{
    const int kind = anchor.getValue();
    if (kind == NONE)
        return false;
    SoState* state = action->getState();
    if (!state->isElementEnabled(SoViewVolumeElement::getClassStackIndex())
        || !state->isElementEnabled(SoViewportRegionElement::getClassStackIndex()))
        return false;
    const SbViewVolume& vv = SoViewVolumeElement::get(state);
    const SbVec2s size = SoViewportRegionElement::get(state).getViewportSizePixels();
    // The camera's own focal distance where the action carries it; the one
    // laid out with where it does not (a matrix action)
    const float focal =
        state->isElementEnabled(SoFocalDistanceElement::getClassStackIndex())
            ? SoFocalDistanceElement::get(state)
            : anchorDepth.getValue();
    const SbVec3f at = anchorWorldPoint(vv, size[0], size[1], focal, kind,
                                        anchorPixel.getValue(), anchorPoint.getValue(),
                                        anchorOffset.getValue());
    matrix = anchorMatrix(vv, at);
    return true;
}

// Doc in superclass.
void SoAutoZoomTranslation::doAction(SoAction * action)
{
    auto state = action->getState();
    SbMatrix anchored;
    if (anchoredMatrix(action, anchored)) {
        SoModelMatrixElement::set(state, this, anchored);
        return;
    }
    SbRotation r,so;
    SbVec3f s,t;
    SbMatrix matrix = SoModelMatrixElement::get(action->getState()); // clazy:exclude=rule-of-two-soft
    matrix.getTransform(t,r,s,so);
    matrix.multVecMatrix(SbVec3f(0,0,0),t);
    float sf = this->getScaleFactor(action, t);
    // reset current model scale factor
    matrix.setTransform(t,r,SbVec3f(sf,sf,sf));
    if (datumFlip.getValue()
        && state->isElementEnabled(SoViewingMatrixElement::getClassStackIndex())) {
        flip(matrix, SoViewingMatrixElement::get(state));
    }
    SoModelMatrixElement::set(state,this,matrix);
}

void SoAutoZoomTranslation::flip(SbMatrix& m, const SbMatrix& v) const
{
    // What the screen shows decides, as the backend does (BGFXRendererP.h,
    // datumFlip), so Coin, the GL render cache that replays this node and a
    // pick all agree. Rows 0 and 1 of m are the local X and Y (row vectors);
    // their screen directions are their products with the view's columns.
    float x[2], y[2];
    for (int c = 0; c < 2; ++c) {
        x[c] = m[0][0]*v[0][c] + m[0][1]*v[1][c] + m[0][2]*v[2][c];
        y[c] = m[1][0]*v[0][c] + m[1][1]*v[1][c] + m[1][2]*v[2][c];
    }
    const SbVec3f lx(m[0][0], m[0][1], m[0][2]);
    const SbVec3f ly(m[1][0], m[1][1], m[1][2]);
    bool flipX = false, flipY = false;
    datumFlips(x, y, lx.length(), ly.length(), flipX, flipY);
    for (int k = 0; k < 3; ++k) {
        if (flipX)
            m[0][k] = -m[0][k];
        if (flipY)
            m[1][k] = -m[1][k];
    }
}

void SoAutoZoomTranslation::datumFlips(const float x[2], const float y[2], float lx, float ly,
                                       bool& flipX, bool& flipY)
{
    // Text reads along X: to the right, or upwards when it stands on end --
    // X anywhere from 80 deg below the screen's x to 100 deg above it. The
    // cut lies off the vertical, where views and the text often sit exactly
    flipX = x[0]*0.98480775f + x[1]*0.17364818f < 0.f;
    const float sx0 = flipX ? -x[0] : x[0];
    const float sx1 = flipX ? -x[1] : x[1];
    // and is not mirrored: Y to the left of X on the screen. Seen edge on X
    // and Y lie on one line and Y just points up (or left when level)
    const float cross = sx0*y[1] - sx1*y[0];
    const float ey = 1e-3f*ly;
    if (std::fabs(cross) > 1e-3f*lx*ly)
        flipY = cross < 0.f;
    else
        flipY = y[1] < -ey || (y[1] <= ey && y[0] > ey);
}

// set the auto scale factor.
//void SoAutoZoomTranslation::setAutoScale(void)
//{
//    float sf = this->getScaleFactor();
//    //this->enableNotify	(	false );
//    scaleFactor.setValue(SbVec3f(sf,sf,sf));
//    //this->enableNotify	(	true );
//    //scaleFactor.setDirty (true);
//
//}

void SoAutoZoomTranslation::getMatrix(SoGetMatrixAction * action)
{
    SbMatrix &m = action->getMatrix();
    SbMatrix anchored;
    if (anchoredMatrix(action, anchored)) {
        m = anchored;
        action->getInverse() = m.inverse();
        return;
    }
    SbRotation r,so;
    SbVec3f s,t;
    m.getTransform(t,r,s,so);
    m.multVecMatrix(SbVec3f(0,0,0),t);
    float sf = this->getScaleFactor(action, t);
    m.setTransform(t,r,SbVec3f(sf,sf,sf));

    action->getInverse() = m.inverse();
}

void SoAutoZoomTranslation::callback(SoCallbackAction * action)
{
    SoAutoZoomTranslation::doAction(static_cast<SoAction*>(action));
}

void SoAutoZoomTranslation::getBoundingBox(SoGetBoundingBoxAction * action)
{
    SoAutoZoomTranslation::doAction(static_cast<SoAction*>(action));
}

void SoAutoZoomTranslation::pick(SoPickAction * action)
{
    SoAutoZoomTranslation::doAction(static_cast<SoAction*>(action));
}

// Doc in superclass.
void SoAutoZoomTranslation::getPrimitiveCount(SoGetPrimitiveCountAction * action)
{
    SoAutoZoomTranslation::doAction(static_cast<SoAction*>(action));
}
