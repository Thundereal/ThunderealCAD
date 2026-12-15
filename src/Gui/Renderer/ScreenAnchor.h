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

#ifndef RENDER_SCREENANCHOR_H
#define RENDER_SCREENANCHOR_H

#include <algorithm>
#include <cmath>

#include "Renderer.h"

namespace Render
{

/// The model matrix of a screen-anchored autozoom entry in the view V, P of
/// height H (device pixels) and focal distance `focal` (the entry's
/// anchorDepth where 0): facing the viewer, scale 1, at the anchor --
/// a pixel at the focal distance, or a world point as the view shows it
/// moved by a pixel offset at its own depth. The arithmetic of
/// Gui::SoAutoZoomTranslation::anchorWorldPoint, which Coin and a pick use,
/// in the fed matrices' layout (p_view = p_world * V, clip = p_view * P).
inline void anchorMatrix(const Material::AutoZoomEntry &entry, const float *V,
                         const float *P, float H, float focal, float m[16])
{
    const float right[3] = {V[0], V[4], V[8]};
    const float up[3] = {V[1], V[5], V[9]};
    const float back[3] = {V[2], V[6], V[10]};
    float eye[3];
    for (int c = 0; c < 3; ++c)
        eye[c] = -(V[4 * c] * V[12] + V[4 * c + 1] * V[13] + V[4 * c + 2] * V[14]);
    const float p0 = std::abs(P[0]) > 1e-12f ? P[0] : 1.0f;
    const float p5 = std::abs(P[5]) > 1e-12f ? P[5] : 1.0f;
    const float W = std::max(1.0f, std::round(H * std::abs(P[5] / p0)));
    float ndcx, ndcy, depth;
    if (entry.anchor == 2) {
        const float *a = entry.anchorPoint;
        const float vx = a[0]*V[0] + a[1]*V[4] + a[2]*V[8] + V[12];
        const float vy = a[0]*V[1] + a[1]*V[5] + a[2]*V[9] + V[13];
        const float vz = a[0]*V[2] + a[1]*V[6] + a[2]*V[10] + V[14];
        const float cx = vx*P[0] + vy*P[4] + vz*P[8] + P[12];
        const float cy = vx*P[1] + vy*P[5] + vz*P[9] + P[13];
        float cw = vx*P[3] + vy*P[7] + vz*P[11] + P[15];
        if (std::abs(cw) < 1e-12f)
            cw = 1e-12f;
        ndcx = cx / cw + entry.anchorOffset[0] * 2.0f / W;
        ndcy = cy / cw + entry.anchorOffset[1] * 2.0f / H;
        depth = -vz;
    }
    else {
        ndcx = (entry.anchorPixel[0] + 0.5f) / W * 2.0f - 1.0f;
        ndcy = 1.0f - (entry.anchorPixel[1] + 0.5f) / H * 2.0f;
        depth = focal > 0.0f ? focal : entry.anchorDepth;
    }
    // back to the view at that depth: cw = vz*P[11] + P[15], 1 in
    // orthographic and the depth in perspective
    const float vz = -depth;
    const float cw = vz * P[11] + P[15];
    const float vx = (ndcx * cw - vz * P[8] - P[12]) / p0;
    const float vy = (ndcy * cw - vz * P[9] - P[13]) / p5;
    for (int k = 0; k < 3; ++k) {
        m[k] = right[k];
        m[4 + k] = up[k];
        m[8 + k] = back[k];
        m[12 + k] = eye[k] + right[k] * vx + up[k] * vy + back[k] * vz;
    }
    m[3] = m[7] = m[11] = 0.0f;
    m[15] = 1.0f;
}

}  // namespace Render

#endif  // RENDER_SCREENANCHOR_H
