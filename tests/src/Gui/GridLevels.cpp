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

/** \file
 * The levels of the grid drawn per view (src/Gui/Renderer/GridLevels.h,
 * docs/ShaderGrid.md sec 4.1, register 474).
 *
 * One function answers for the backend, the Coin draw and the Sketcher's
 * snapping. Its whole level must be the step the Sketcher has always used
 * (PartGui's computeGridSize(), copied below as it stands on main
 * 6f7a695904), or a sketch would snap and draw differently after the move;
 * its fraction is new and only drives the fade. And a level too dense for
 * the view is dropped -- the next coarser one carries the view -- where the
 * old code drew the first 2000 lines from one edge.
 */

#include <gtest/gtest.h>

#include <cmath>
#include <limits>

#include <Gui/Renderer/GridLevels.h>

namespace
{

// PartGui::GridExtensionP::computeGridSize() as on main 6f7a695904, its
// members turned into arguments
double sketcherStep(double gridSize,
                    bool gridAuto,
                    int subdivisions,
                    int pixelThreshold,
                    short pixelWidth,
                    short pixelHeight,
                    float camMaxDimension)
{
    auto cap = [](double& value) {
        value = std::max(static_cast<float>(value), std::numeric_limits<float>::min());
        value = std::min(static_cast<float>(value), std::numeric_limits<float>::max());
    };
    double computed = gridSize;
    if (!gridAuto) {
        cap(computed);
        return computed;
    }
    int numberOfLines = static_cast<int>(std::max(pixelWidth, pixelHeight)) / pixelThreshold;
    auto safe = subdivisions <= 1 ? 10 : subdivisions;
    computed = gridSize
        * pow(safe,
              1 + floor(log(camMaxDimension / numberOfLines / gridSize) / log(safe)));
    cap(computed);
    return computed;
}

Render::GridSpec spec(double size, bool autoLevels, int subdivisions, int threshold)
{
    Render::GridSpec s;
    s.spacing = size;
    s.autoLevels = autoLevels;
    s.majorEvery = subdivisions;
    s.minPixelSpacing = threshold;
    return s;
}

}  // namespace

// The whole level is the Sketcher's step, for a table of cameras and
// settings: zooms from a micron to a kilometre, viewports from a phone's to
// a wide desktop's, the grid sizes and subdivisions a user picks (1 and 0
// subdivisions step by 10, as the Sketcher does), with levels on and off.
TEST(GridLevels, wholeLevelIsTheSketchersStep)
{
    const double sizes[] = {0.1, 1.0, 2.5, 10.0, 25.4};
    const int subdivisions[] = {0, 1, 2, 5, 10};
    const int thresholds[] = {8, 15, 40};
    const short viewports[][2] = {{320, 480}, {800, 600}, {1920, 1080}, {3840, 2160}};
    int compared = 0;
    for (double size : sizes) {
        for (int sub : subdivisions) {
            for (int threshold : thresholds) {
                for (auto& vp : viewports) {
                    for (double zoom = 1e-3; zoom < 1e6; zoom *= 1.37) {
                        for (bool autoLevels : {true, false}) {
                            float dim = static_cast<float>(zoom);
                            double want =
                                sketcherStep(size, autoLevels, sub, threshold, vp[0], vp[1], dim);
                            double got = Render::gridStep(spec(size, autoLevels, sub, threshold),
                                                          dim,
                                                          std::max(vp[0], vp[1]));
                            ASSERT_NEAR(got, want, 1e-9 * want)
                                << "size " << size << " sub " << sub << " threshold "
                                << threshold << " viewport " << vp[0] << "x" << vp[1]
                                << " view " << dim << " auto " << autoLevels;
                            ++compared;
                        }
                    }
                }
            }
        }
    }
    EXPECT_GT(compared, 10000);
}

// The fraction runs from 0 at a level's start toward 1 at the next, and the
// finest level drawn fades out across it.
TEST(GridLevels, fractionFadesTheFinestLevel)
{
    auto s = spec(10.0, true, 10, 15);
    // 1500 px / 15 = 100 lines; a 1000-unit view is level 1 exactly (step 10 x 10^1
    // = 100 ... at the level's start)
    auto start = Render::gridLevels(s, 1000.0 * 1.0001, 1500.0, 1000.0, 1000);
    EXPECT_NEAR(start.level, 1.0, 1e-3);
    ASSERT_EQ(start.count, 3);
    EXPECT_NEAR(start.step[0], 100.0, 1e-9);
    EXPECT_NEAR(start.step[1], 1000.0, 1e-9);
    EXPECT_NEAR(start.step[2], 10000.0, 1e-9);
    EXPECT_NEAR(start.alpha[0], 1.0f, 1e-3);
    auto late = Render::gridLevels(s, 1000.0 * 9.0, 1500.0, 9000.0, 1000);
    EXPECT_NEAR(late.step[0], 100.0, 1e-9);
    EXPECT_LT(late.alpha[0], 0.1f);
    EXPECT_FLOAT_EQ(late.alpha[1], 1.0f);
}

// A level whose lines across the window would pass the cap is dropped, not
// truncated: the next coarser level carries the view.
TEST(GridLevels, tooDenseLevelIsDroppedNotTruncated)
{
    auto s = spec(10.0, true, 10, 15);
    // level 1 (step 100) across a 5000-unit window is 50 lines: fits a cap of 40?
    // no -- so the first level drawn is 1000
    auto set = Render::gridLevels(s, 1000.0 * 1.0001, 1500.0, 5000.0, 40);
    ASSERT_GE(set.count, 1);
    EXPECT_NEAR(set.step[0], 1000.0, 1e-9);
    // a fixed grid: its minor lines go, its majors carry the view, then those go
    auto fixed = spec(1.0, false, 10, 15);
    auto both = Render::gridLevels(fixed, 0, 0, 100.0, 2000);
    ASSERT_EQ(both.count, 1);
    EXPECT_NEAR(both.step[0], 1.0, 1e-12);
    auto majors = Render::gridLevels(fixed, 0, 0, 10000.0, 2000);
    ASSERT_EQ(majors.count, 1);
    EXPECT_NEAR(majors.step[0], 10.0, 1e-12);
    auto none = Render::gridLevels(fixed, 0, 0, 1e6, 2000);
    EXPECT_EQ(none.count, 0);
}
