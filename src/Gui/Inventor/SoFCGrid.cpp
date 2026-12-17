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

#include "PreCompiled.h"

#ifndef _PreComp_
# include <algorithm>
# include <cmath>
# include <vector>
# include <Inventor/SbLine.h>
# include <Inventor/SbViewVolume.h>
# include <Inventor/SbViewportRegion.h>
# include <Inventor/actions/SoGLRenderAction.h>
# include <Inventor/actions/SoRayPickAction.h>
# include <Inventor/elements/SoDrawStyleElement.h>
# include <Inventor/elements/SoFocalDistanceElement.h>
# include <Inventor/elements/SoLazyElement.h>
# include <Inventor/elements/SoModelMatrixElement.h>
# include <Inventor/elements/SoViewVolumeElement.h>
# include <Inventor/elements/SoViewportRegionElement.h>
# include <Inventor/misc/SoState.h>
#endif

#ifdef FC_OS_MACOSX
# include <OpenGL/gl.h>
#else
# include <GL/gl.h>
#endif

#include "SoFCGrid.h"

using namespace Gui;

SO_NODE_SOURCE(SoFCGrid)

void SoFCGrid::initClass()
{
    SO_NODE_INIT_CLASS(SoFCGrid, SoShape, "Shape");
}

SoFCGrid::SoFCGrid()
{
    SO_NODE_CONSTRUCTOR(SoFCGrid);
    const Render::GridSpec d;
    SO_NODE_ADD_FIELD(spacing, (static_cast<float>(d.spacing)));
    SO_NODE_ADD_FIELD(majorEvery, (d.majorEvery));
    SO_NODE_ADD_FIELD(autoLevels, (d.autoLevels));
    SO_NODE_ADD_FIELD(levelFactor, (d.levelFactor));
    SO_NODE_ADD_FIELD(minPixelSpacing, (static_cast<float>(d.minPixelSpacing)));
    SO_NODE_ADD_FIELD(halfExtent, (static_cast<float>(d.halfExtent)));
    SO_NODE_ADD_FIELD(minorColor, (d.minorColor));
    SO_NODE_ADD_FIELD(majorColor, (d.majorColor));
    SO_NODE_ADD_FIELD(minorWidth, (d.minorWidth));
    SO_NODE_ADD_FIELD(majorWidth, (d.majorWidth));
    SO_NODE_ADD_FIELD(minorPattern, (d.minorPattern));
    SO_NODE_ADD_FIELD(majorPattern, (d.majorPattern));
    SO_NODE_ADD_FIELD(axisColorU, (d.axisColorU));
    SO_NODE_ADD_FIELD(axisColorV, (d.axisColorV));
    SO_NODE_ADD_FIELD(fade, (d.fade));
}

Render::GridSpec SoFCGrid::spec() const
{
    Render::GridSpec s;
    s.spacing = spacing.getValue();
    s.majorEvery = majorEvery.getValue();
    s.autoLevels = autoLevels.getValue();
    s.levelFactor = levelFactor.getValue();
    s.minPixelSpacing = minPixelSpacing.getValue();
    s.halfExtent = halfExtent.getValue();
    s.minorColor = minorColor.getValue();
    s.majorColor = majorColor.getValue();
    s.minorWidth = minorWidth.getValue();
    s.majorWidth = majorWidth.getValue();
    s.minorPattern = minorPattern.getValue();
    s.majorPattern = majorPattern.getValue();
    s.axisColorU = axisColorU.getValue();
    s.axisColorV = axisColorV.getValue();
    s.fade = fade.getValue();
    return s;
}

double SoFCGrid::viewSize(const SbViewVolume& vv, float focalDistance)
{
    // Coin keeps the near plane's corners: an orthographic volume is that
    // wide at any depth; a perspective one widens with the distance from the
    // eye, and the camera's focal distance is where ViewerContext measures
    // it. With ADJUST_CAMERA the volume's width is the larger side in a
    // wide view and the camera's own size in a tall one -- in both,
    // getMaxDimension()'s answer.
    double width = vv.getWidth();
    if (vv.getProjectionType() == SbViewVolume::PERSPECTIVE && vv.getNearDist() > 0.f) {
        width *= focalDistance / vv.getNearDist();
    }
    return width;
}

void SoFCGrid::computeBBox(SoAction*, SbBox3f&, SbVec3f&)
{
    // in no bounding box: a grid never moves a fit, the near and far planes
    // or anyone's bounds (docs/ShaderGrid.md sec 10, decision 7)
}

void SoFCGrid::rayPick(SoRayPickAction*)
{
    // unpickable
}

void SoFCGrid::generatePrimitives(SoAction*)
{
    // nothing camera-free to emit: each view draws its own lattice
}

namespace
{

void setColor(uint32_t rgba)
{
    glColor4ub(static_cast<GLubyte>(rgba >> 24),
               static_cast<GLubyte>(rgba >> 16),
               static_cast<GLubyte>(rgba >> 8),
               static_cast<GLubyte>(rgba));
}

}  // namespace

void SoFCGrid::GLRender(SoGLRenderAction* action)
{
    // not shouldGLRender(): it culls a shape by its bounding box, and this
    // one has none on purpose
    if (SoDrawStyleElement::get(action->getState()) == SoDrawStyleElement::INVISIBLE) {
        return;
    }
    const auto s = spec();
    const bool see_through = (s.minorColor & 0xff) != 0xff || (s.majorColor & 0xff) != 0xff;
    // a see-through grid is drawn with the delayed paths, after what is
    // solid, as the Sketcher's DELAYED_BLEND grid was
    if (see_through && !action->isRenderingDelayedPaths()) {
        action->addDelayedPath(action->getCurPath()->copy());
        return;
    }
    SoState* state = action->getState();
    state->push();
    SoLazyElement::setLightModel(state, SoLazyElement::BASE_COLOR);
    drawLines(state);
    state->pop();
}

void SoFCGrid::drawLines(SoState* state)
{
    const auto s = spec();
    const SbViewVolume& vv = SoViewVolumeElement::get(state);
    const SbViewportRegion& vp = SoViewportRegionElement::get(state);
    const SbMatrix& model = SoModelMatrixElement::get(state);
    const SbMatrix toLocal = model.inverse();
    const SbVec2s pixels = vp.getViewportSizePixels();

    // where the view's corners meet the grid's plane, in its own u, v
    float umin = 0, umax = 0, vmin = 0, vmax = 0;
    int hits = 0;
    for (float nx : {0.f, 1.f}) {
        for (float ny : {0.f, 1.f}) {
            SbLine world;
            vv.projectPointToLine(SbVec2f(nx, ny), world);
            SbVec3f p0, p1;
            toLocal.multVecMatrix(world.getPosition(), p0);
            toLocal.multVecMatrix(world.getPosition() + world.getDirection(), p1);
            const SbVec3f d = p1 - p0;
            if (std::fabs(d[2]) < 1e-9f) {
                continue;
            }
            const float t = -p0[2] / d[2];
            const SbVec3f hit = p0 + d * t;
            if (hits++ == 0) {
                umin = umax = hit[0];
                vmin = vmax = hit[1];
            }
            else {
                umin = std::min(umin, hit[0]);
                umax = std::max(umax, hit[0]);
                vmin = std::min(vmin, hit[1]);
                vmax = std::max(vmax, hit[1]);
            }
        }
    }
    const double size = viewSize(vv, SoFocalDistanceElement::get(state));
    if (hits < 2 || size <= 0.0) {
        return;
    }
    if (hits < 4) {
        // a corner looks past the horizon: a window of the view's size
        // about what was hit
        const float cu = (umin + umax) / 2, cv = (vmin + vmax) / 2;
        const float half = static_cast<float>(size);
        umin = std::min(umin, cu - half);
        umax = std::max(umax, cu + half);
        vmin = std::min(vmin, cv - half);
        vmax = std::max(vmax, cv + half);
    }
    if (s.halfExtent > 0) {
        const float h = static_cast<float>(s.halfExtent);
        umin = std::max(umin, -h);
        umax = std::min(umax, h);
        vmin = std::max(vmin, -h);
        vmax = std::min(vmax, h);
        if (umin >= umax || vmin >= vmax) {
            return;
        }
    }
    const double extent = std::max(umax - umin, vmax - vmin);
    const auto levels = Render::gridLevels(s,
                                           size,
                                           std::max(pixels[0], pixels[1]),
                                           extent,
                                           maxLinesPerLevel);
    if (levels.count == 0) {
        return;
    }
    // Coin draws one level, as the Sketcher always has: its minor lines,
    // and a major one every majorEvery of them -- the backend fades between
    // levels (docs/ShaderGrid.md sec 6)
    const double step = levels.step[0];
    const int every = std::max(1, s.majorEvery);
    const bool fixedMajorsOnly = !s.autoLevels && step > Render::gridLevelStep(s, 0) * 1.5;

    std::vector<SbVec3f> minor, major;
    auto collect = [&](float lo, float hi, float across0, float across1, bool vertical) {
        const long first = static_cast<long>(std::ceil(lo / step));
        const long last = static_cast<long>(std::floor(hi / step));
        for (long k = first; k <= last; ++k) {
            if (k == 0) {
                continue;  // no grid line on an axis (upstream 90ca7a30d9)
            }
            const float at = static_cast<float>(k * step);
            const bool isMajor = fixedMajorsOnly || (every > 1 && k % every == 0);
            auto& out = isMajor ? major : minor;
            if (vertical) {
                out.emplace_back(at, across0, 0.f);
                out.emplace_back(at, across1, 0.f);
            }
            else {
                out.emplace_back(across0, at, 0.f);
                out.emplace_back(across1, at, 0.f);
            }
        }
    };
    collect(umin, umax, vmin, vmax, true);
    collect(vmin, vmax, umin, umax, false);

    glPushAttrib(GL_ENABLE_BIT | GL_LINE_BIT | GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT
                 | GL_CURRENT_BIT);
    glDisable(GL_LIGHTING);
    glDisable(GL_TEXTURE_2D);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA);
    auto draw = [](const std::vector<SbVec3f>& lines, uint32_t color, float width,
                   uint16_t pattern) {
        if (lines.empty()) {
            return;
        }
        if ((color & 0xff) != 0xff) {
            glDepthMask(GL_FALSE);
        }
        else {
            glDepthMask(GL_TRUE);
        }
        glLineWidth(std::max(1.f, width));
        if (pattern != 0xffff) {
            glEnable(GL_LINE_STIPPLE);
            glLineStipple(1, pattern);
        }
        else {
            glDisable(GL_LINE_STIPPLE);
        }
        setColor(color);
        glBegin(GL_LINES);
        for (const auto& p : lines) {
            glVertex3fv(p.getValue());
        }
        glEnd();
    };
    draw(minor, s.minorColor, s.minorWidth, s.minorPattern);
    draw(major, s.majorColor, s.majorWidth, s.majorPattern);
    glPopAttrib();
}
