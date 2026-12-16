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

#ifndef GUI_SOAUTOZOOMTRANSLATION_H
#define GUI_SOAUTOZOOMTRANSLATION_H

#include <Inventor/SbMatrix.h>
#include <Inventor/SbViewVolume.h>
#include <Inventor/fields/SoSFBool.h>
#include <Inventor/fields/SoSFEnum.h>
#include <Inventor/fields/SoSFFloat.h>
#include <Inventor/fields/SoSFVec2f.h>
#include <Inventor/fields/SoSFVec3f.h>
#include <Inventor/nodes/SoTransformation.h>
#include <FCGlobal.h>



namespace Gui {

class GuiExport SoAutoZoomTranslation : public SoTransformation  {
    using inherited = SoTransformation;

    SO_NODE_HEADER(SoAutoZoomTranslation);

public:
    static void initClass();
    SoAutoZoomTranslation();

    SoSFFloat scaleFactor;
    /// Screen-align the geometry under this node (billboard): the render-cache
    /// backend replaces the model rotation with the camera basis so the draw
    /// always faces the viewer, matching SoText2's screen-space text. Default
    /// FALSE (plain screen-constant scaling, model rotation kept).
    SoSFBool billboard;
    /// Billboard draws only: on-screen pixels per emitted geometry unit. 0
    /// (the default) keeps the text factor below, tuned for glyph
    /// legibility; screen-space image quads emitted in native pixels
    /// (SoImage capture companions) set 1 to match the raw-GL pixel size.
    SoSFFloat pixelScale;
    /// With scaleFactor 0 and not a billboard: the share of the view's
    /// smaller side a unit is drawn at, at the node's own place, resolved
    /// against the view that draws it -- by Coin as by the render backend,
    /// every frame. An on-view edit's handle keeps its size on the screen
    /// so (register 470, phase 2). The smaller side is what the camera's
    /// own view volume (aspect 1) measured, which sized the handles before.
    /// 0, the default, keeps scale 1.
    SoSFFloat viewShare;

    /// What an unset pixelScale means: the glyph-legibility factor the
    /// external backend applies (BGFXRendererP.h, kBillboard).
    static constexpr float DefaultPixelScale = 1.35f;
    /// Datum-label auto-flip: keep the glyph in its plane but mirror its local
    /// X/Y per frame so the text always reads upright from the current view
    /// (SoDatumLabel GLRender behaviour): X reads to the right, or upwards
    /// on end, and the glyph is never mirrored. flipNormal is kept for files
    /// and the backends that carry it; the decision is made from the screen
    /// alone (datumFlips). Default FALSE.
    SoSFBool datumFlip;
    SoSFVec3f flipNormal;

    /** A screen anchor (register 470): where the geometry below stands is
     * resolved against the view it is drawn in, on every traversal and in
     * the render backend's every frame, instead of being a world point made
     * through the camera of an earlier frame. With an anchor the node places
     * the geometry facing the viewer at scale 1 -- the model matrix replaced
     * whole -- and the scale fields above do not apply.
     *
     * PIXEL: at anchorPixel, device pixels from the viewport's top left, at
     * the camera's focal distance (anchorDepth where an action has none).
     * POINT: at the world point anchorPoint as the view shows it, moved by
     * anchorOffset device pixels (x right, y up), at that point's depth.
     */
    enum Anchor { NONE, PIXEL, POINT };
    SoSFEnum anchor;
    SoSFVec2f anchorPixel;
    SoSFVec3f anchorPoint;
    SoSFVec2f anchorOffset;
    SoSFFloat anchorDepth;

    /** The world point an anchor stands at in the view \a vv, a viewport
     * of \a width x \a height device pixels, the camera's focal distance
     * \a focal (an anchor's anchorDepth where unknown). The one resolution
     * every user of an anchor shares: this node, the render backend
     * (BGFXRendererP.h, setDrawTransform) and the browser viewer keep the
     * same arithmetic. */
    static SbVec3f anchorWorldPoint(const SbViewVolume& vv, float width, float height,
                                    float focal, int kind, const SbVec2f& pixel,
                                    const SbVec3f& point, const SbVec2f& offset);
    /// The model matrix of an anchored node in \a vv: facing the viewer,
    /// scale 1, its origin at \a at
    static SbMatrix anchorMatrix(const SbViewVolume& vv, const SbVec3f& at);

protected:
    ~SoAutoZoomTranslation() override = default;
    void doAction(SoAction * action) override;
    void getPrimitiveCount(SoGetPrimitiveCountAction * action) override;
    void getMatrix(SoGetMatrixAction * action) override;
    void GLRender(SoGLRenderAction *action) override;
    void getBoundingBox(SoGetBoundingBoxAction * action) override;
    void callback(SoCallbackAction * action) override;
    void pick(SoPickAction * action) override;
    /// The scale substituted at \a origin, the node's place in the world
    float getScaleFactor(SoAction*, const SbVec3f& origin) const;
    /// The anchored model matrix for the action's view, or false for none
    bool anchoredMatrix(SoAction* action, SbMatrix& matrix) const;
    /// Mirror \a m's local X and Y to read upright in the view \a v
    void flip(SbMatrix& m, const SbMatrix& v) const;

public:
    /// The decision itself, from the local X and Y's screen directions \a x,
    /// \a y (view x, y) and their lengths: which of the two to mirror. The
    /// bgfx backend keeps a copy (BGFXRendererP.h); the two must agree.
    static void datumFlips(const float x[2], const float y[2], float lx, float ly,
                           bool& flipX, bool& flipY);

private:

};

}
#endif // GUI_SOAUTOZOOMTRANSLATION_H
