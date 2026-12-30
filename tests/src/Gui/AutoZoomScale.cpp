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

// The scale of what has a constant size on the screen, from a view's
// matrices, against the one Coin gives for the view volume they are of
// (register 1474): SoAutoZoomTranslation::getScaleFactor()'s for a node of
// scaleFactor 1.

#include <cmath>
#include <gtest/gtest.h>

#include <Inventor/SbMatrix.h>
#include <Inventor/SbRotation.h>
#include <Inventor/SbVec3f.h>
#include <Inventor/SbViewVolume.h>

#include <Gui/Renderer/AutoZoomScale.h>
#include <Gui/Renderer/ClipConvention.h>

namespace
{

float byCoin(const SbViewVolume& vv, float aspect)
{
    return vv.getWorldToScreenScale(SbVec3f(0.f, 0.f, 0.f), 0.1f) / (5.f * aspect);
}

void expectAsCoin(const SbViewVolume& vv, float aspect, const char* what)
{
    SbMatrix view;
    SbMatrix proj;
    vv.getMatrices(view, proj);
    const float want = byCoin(vv, aspect);
    const float* V = view[0];
    const float* P = proj[0];
    EXPECT_NEAR(Render::autoZoomScaleOf(V, P) / want, 1.0, 2e-4) << what;
    float other[16];
    Render::projToZeroToOneDepth(P, other);
    EXPECT_NEAR(Render::autoZoomScaleOf(V, other) / want, 1.0, 2e-4) << what << ", depth 0 to 1";
}

const SbRotation turns[] = {
    SbRotation::identity(),
    SbRotation(SbVec3f(1.f, 0.f, 0.f), 1.1f),
    SbRotation(SbVec3f(0.3f, 1.f, -0.4f), 2.3f),
};

}  // namespace

TEST(AutoZoomScale, OrthographicIsAFiftiethOfTheHeight)
{
    for (const auto& turn : turns) {
        for (float height : {0.01f, 3.f, 100.f, 2.5e5f}) {
            for (float aspect : {0.6f, 1.f, 1.78f}) {
                SbViewVolume vv;
                vv.ortho(-height * aspect / 2, height * aspect / 2, -height / 2, height / 2,
                         0.1f * height, 10.f * height);
                vv.rotateCamera(turn);
                vv.translateCamera(SbVec3f(0.2f * height, -0.4f * height, 3.f * height));
                expectAsCoin(vv, aspect, "orthographic");
                SbMatrix view;
                SbMatrix proj;
                vv.getMatrices(view, proj);
                EXPECT_NEAR(Render::autoZoomScaleOf(view[0], proj[0]) / (height / 50.f), 1.0, 1e-4);
            }
        }
    }
}

TEST(AutoZoomScale, PerspectiveIsCoins)
{
    for (const auto& turn : turns) {
        for (float dist : {0.5f, 40.f, 9.e4f}) {
            for (float aspect : {0.6f, 1.f, 1.78f}) {
                // the origin in the middle of the view, and well off it
                for (float side : {0.f, 0.15f, -0.3f}) {
                    SbViewVolume vv;
                    vv.perspective(0.785f, aspect, 0.01f * dist, 10.f * dist);
                    vv.rotateCamera(turn);
                    SbVec3f back;
                    turn.multVec(SbVec3f(side * dist, 0.1f * dist, dist), back);
                    vv.translateCamera(back);
                    expectAsCoin(vv, aspect, "perspective");
                }
            }
        }
    }
}

TEST(AutoZoomScale, NoViewIsNoScale)
{
    const float none[16] = {};
    EXPECT_EQ(Render::autoZoomScaleOf(nullptr, none), 1.f);
    EXPECT_EQ(Render::autoZoomScaleOf(none, nullptr), 1.f);
    EXPECT_EQ(Render::autoZoomScaleOf(none, none), 1.f);
}
