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

#ifndef GUI_RENDERER_AUTOZOOMSCALE_H
#define GUI_RENDERER_AUTOZOOMSCALE_H

/** \file
 * The scale of what is drawn at a constant size on the screen
 * (Material::AutoZoomEntry), from the matrices of the view that draws it.
 *
 * It was told by the Coin traversal, which runs after the frame: every
 * frame had its own camera and the scale of the frame before, and on a
 * zoom such features jumped (register 1474); the cells of a split view
 * all had that of one. A pure function in a header of its own, so that it
 * can be held against Coin's without a GPU, as ClipConvention.h is.
 */

#include <cmath>

namespace Render
{

/** SoAutoZoomTranslation::getScaleFactor() for a node of scaleFactor 1:
 * SbViewVolume::getWorldToScreenScale((0, 0, 0), 0.1) / (5 * aspect).
 *
 * \a V and \a P are the view and projection matrices as Renderer::render()
 * takes them, in either clip depth convention: the z row is not read. 1
 * where there is no such scale, as Coin's has it for an empty view.
 */
inline float autoZoomScaleOf(const float* V, const float* P)
{
    if (!V || !P || P[0] == 0.0f || P[5] == 0.0f) {
        return 1.0f;
    }
    const double px = std::fabs(P[0]);
    const double py = std::fabs(P[5]);
    // orthographic: a fiftieth of the view's height
    if (std::fabs(P[15]) > 1e-6f) {
        return float(2.0 / py / 50.0);
    }
    // Perspective, Coin's way: the world's origin C seen from the eye, the
    // line of sight a tenth of the view's width beside it, and where that
    // meets the plane through C square to the line to C
    const double c[3] = {V[12], V[13], V[14]};
    const double depth = -c[2];
    if (std::fabs(depth) < 1e-12) {
        return 1.0f;
    }
    const double u[3] = {c[0] / depth + 0.1 * 2.0 / px, c[1] / depth, -1.0};
    const double uc = u[0] * c[0] + u[1] * c[1] + u[2] * c[2];
    if (std::fabs(uc) < 1e-12) {
        return 1.0f;
    }
    const double t = (c[0] * c[0] + c[1] * c[1] + c[2] * c[2]) / uc;
    const double d[3] = {t * u[0] - c[0], t * u[1] - c[1], t * u[2] - c[2]};
    const double r = std::sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2]);
    return float(r / (5.0 * (py / px)));
}

}  // namespace Render

#endif  // GUI_RENDERER_AUTOZOOMSCALE_H
