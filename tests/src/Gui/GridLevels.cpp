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
 * snapping. With no step ratio given, automatic spacing goes by 1, 2 and 5
 * (register 1374). With a ratio, and with levels off, its whole level is the
 * step the Sketcher had used before (PartGui's computeGridSize(), copied
 * below as it stands on main 6f7a695904); its fraction is new and only
 * drives the fade. And a level too dense for the view is dropped -- the next
 * coarser one carries the view -- where the old code drew the first 2000
 * lines from one edge.
 */

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <limits>
#include <set>
#include <vector>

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
        * pow(safe, 1 + floor(log(camMaxDimension / numberOfLines / gridSize) / log(safe)));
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

// With a step ratio given, or with levels off, the whole level is the step
// the Sketcher had before 1374, for a table of cameras and settings: zooms from a micron to a kilometre, viewports from a phone's to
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
                            auto s = spec(size, autoLevels, sub, threshold);
                            s.levelFactor = sub <= 1 ? 10 : sub;
                            double got = Render::gridStep(s, dim, std::max(vp[0], vp[1]));
                            ASSERT_NEAR(got, want, 1e-9 * want)
                                << "size " << size << " sub " << sub << " threshold " << threshold
                                << " viewport " << vp[0] << "x" << vp[1] << " view " << dim
                                << " auto " << autoLevels;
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
    s.levelFactor = 10;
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
    s.levelFactor = 10;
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

// ---------------------------------------------------------------------------
// Automatic spacing by 1, 2 and 5 (register 1374)

namespace
{

/// `value` as m x 10^e with 1 <= m < 10, a rounded 9.9999999 taken for 1
double mantissa(double value)
{
    double m = value / std::pow(10.0, std::floor(std::log10(value)));
    return m > 9.9999 ? m / 10.0 : m;
}

bool nearly(double a, double b, double part = 1e-5)
{
    return std::fabs(a - b) <= part * std::fabs(b);
}

/// The places of the lines a view draws across u, thin and thick
struct Lines
{
    std::set<float> thin;
    std::set<float> thick;
    double step = 0.0;
};

Lines drawn(const Render::GridSpec& s, double size, double pixels,
            int maxLines = Render::kGridMaxLinesPerLevel)
{
    const auto levels = Render::gridLevels(s, size, pixels, size, maxLines);
    std::vector<float> minor, major;
    Render::gridLines(s, levels, -size / 2, size / 2, -size / 2, size / 2, minor, major);
    Lines out;
    out.step = levels.step[0];
    // each line is u0, v0, u1, v1: one across u stands at u0 == u1
    for (size_t i = 0; i < minor.size(); i += 4) {
        if (minor[i] == minor[i + 2]) {
            out.thin.insert(minor[i]);
        }
    }
    for (size_t i = 0; i < major.size(); i += 4) {
        if (major[i] == major[i + 2]) {
            out.thick.insert(major[i]);
        }
    }
    return out;
}

const double kSizes[] = {0.1, 1.0, 2.5, 10.0, 25.4};

}  // namespace

// Over a zoom from 0.001 to 100000 in moves of one part in a hundred: each
// step is the base spacing times 1, 2 or 5 and a power of ten, it is the
// smallest of those no finer on the screen than the threshold, and it grows
// by 2.5 times at the most.
TEST(GridLevels, automaticStepsGoByOneTwoFive)
{
    const double smaller[] = {0.0, 0.5, 0.5, 0.0, 0.0, 0.4};  // the one before 1, 2, 5
    for (double size : kSizes) {
        for (int threshold : {3, 15, 40}) {
            for (double pixels : {480.0, 1501.0, 3840.0}) {
                const auto s = spec(size, true, 10, threshold);
                double before = 0.0;
                int changes = 0;
                for (double view = 1e-3; view < 1e5; view *= 1.01) {
                    const double step = Render::gridStep(s, view, pixels);
                    const double m = mantissa(step / size);
                    const int whole = static_cast<int>(std::lround(m));
                    ASSERT_TRUE(nearly(m, whole) && (whole == 1 || whole == 2 || whole == 5))
                        << "step " << step << " of " << size << " in a view of " << view;
                    const double perUnit = pixels / view;
                    ASSERT_GE(step * perUnit, threshold * 0.999) << "view " << view;
                    // the view holds a whole number of the finest lines
                    // allowed, so the finest step is a little over the threshold
                    const double finest = pixels / std::floor(pixels / threshold);
                    ASSERT_LT(step * smaller[whole] * perUnit, finest) << "view " << view;
                    if (before > 0.0 && step != before) {
                        ++changes;
                        ASSERT_GT(step, before) << "view " << view;
                        ASSERT_LE(step / before, 2.5 * 1.00001) << "view " << view;
                    }
                    before = step;
                }
                EXPECT_GE(changes, 23) << "8 powers of ten, three steps in each";
            }
        }
    }
}

// The thick lines stand on the next power of ten above the step: they stay
// where they are while the step goes 1, 2, 5, whatever interval is asked for.
// An interval of 1 is none of them.
TEST(GridLevels, automaticThickLinesStandOnThePowersOfTen)
{
    for (double size : kSizes) {
        for (double view = 1e-3; view < 1e5; view *= 1.13) {
            const auto ten = drawn(spec(size, true, 10, 15), view, 1500.0);
            const double power = std::pow(10.0, std::floor(std::log10(ten.step / size) + 1e-6) + 1);
            const double thick = size * power;
            int expected = 0;
            for (int k = 1; k * thick <= view / 2; ++k) {
                ++expected;
                const auto at = ten.thick.lower_bound(static_cast<float>(k * thick * 0.99999));
                ASSERT_TRUE(at != ten.thick.end() && nearly(*at, k * thick))
                    << "no thick line at " << k * thick << ", step " << ten.step;
            }
            ASSERT_NEAR(ten.thick.size(), 2 * expected, 2) << "step " << ten.step;
            for (float at : ten.thin) {
                const double k = at / thick;
                ASSERT_GT(std::fabs(k - std::round(k)), 1e-3) << "a thin line on a thick one's";
            }
            for (int interval : {2, 4, 7, 100}) {
                const auto other = drawn(spec(size, true, interval, 15), view, 1500.0);
                ASSERT_EQ(other.step, ten.step) << "interval " << interval;
                ASSERT_EQ(other.thick, ten.thick) << "interval " << interval;
                ASSERT_EQ(other.thin, ten.thin) << "interval " << interval;
            }
            const auto none = drawn(spec(size, true, 1, 15), view, 1500.0);
            ASSERT_EQ(none.step, ten.step);
            ASSERT_TRUE(none.thick.empty());
            ASSERT_EQ(none.thin.size(), ten.thin.size() + ten.thick.size());
        }
    }
}

// What a point snaps to is a line that is drawn, in every step.
TEST(GridLevels, automaticStepSnapsToALineDrawn)
{
    for (double size : kSizes) {
        const auto s = spec(size, true, 10, 15);
        for (double view = 1e-3; view < 1e5; view *= 1.07) {
            const double step = Render::gridStep(s, view, 1500.0);
            auto lines = drawn(s, view, 1500.0);
            ASSERT_EQ(lines.step, step) << "view " << view;
            std::set<float> all(lines.thin);
            all.insert(lines.thick.begin(), lines.thick.end());
            all.insert(0.f);  // the axis' own line
            for (double part : {-0.43, -0.21, -0.004, 0.013, 0.17, 0.39}) {
                const auto snapped = static_cast<float>(std::round(part * view / step) * step);
                ASSERT_TRUE(all.count(snapped)) << snapped << " in a view of " << view;
            }
        }
    }
}

// A view that is exactly at a change of step -- round numbers are -- stays in
// one of the two, however its size is rounded: Coin's draw, the render engine
// and the snapping each work it out in floats of their own.
TEST(GridLevels, automaticStepHoldsAtABoundary)
{
    const auto s = spec(10.0, true, 10, 15);
    // 1500 px hold 100 lines of 15: views of 100 of each step
    for (double step : {0.01, 0.02, 0.05, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 1e4, 2e4, 5e4}) {
        for (double off : {-3e-6, -1e-6, -1e-7, 0.0, 1e-7, 1e-6, 3e-6}) {
            EXPECT_FLOAT_EQ(Render::gridStep(s, 100.0 * step * (1.0 + off), 1500.0), step)
                << "off by " << off;
        }
    }
}

// Where the lines of the step are too many for the view it goes on to the
// next one, 2 to 5 and 5 to 10 as well, and the thick lines go by that one.
TEST(GridLevels, automaticStepTooDenseGoesToTheNext)
{
    const auto s = spec(1.0, true, 10, 15);
    // a view of 200 in 1500 px: step 2, a hundred lines of it
    EXPECT_FLOAT_EQ(drawn(s, 200.0, 1500.0).step, 2.0);
    const auto five = drawn(s, 200.0, 1500.0, 50);
    EXPECT_FLOAT_EQ(five.step, 5.0);
    EXPECT_TRUE(five.thick.count(10.f) && five.thick.count(-90.f));
    EXPECT_TRUE(five.thin.count(5.f) && five.thin.count(-95.f));
    const auto ten = drawn(s, 200.0, 1500.0, 30);
    EXPECT_FLOAT_EQ(ten.step, 10.0);
    EXPECT_TRUE(ten.thick.empty() || (ten.thick.size() == 2 && ten.thick.count(100.f)));
}

// With automatic spacing off, everything is as it was: one step, a thick line
// at every interval asked for, at any zoom.
TEST(GridLevels, fixedSpacingKeepsItsInterval)
{
    for (int interval : {1, 4, 10}) {
        const auto s = spec(2.5, false, interval, 15);
        for (double view : {10.0, 100.0, 1000.0}) {
            const auto lines = drawn(s, view, 1500.0);
            EXPECT_DOUBLE_EQ(lines.step, 2.5);
            for (int k = 1; k * 2.5 <= view / 2; ++k) {
                const bool thick = interval > 1 && k % interval == 0;
                EXPECT_EQ(lines.thick.count(static_cast<float>(k * 2.5)), thick ? 1U : 0U);
                EXPECT_EQ(lines.thin.count(static_cast<float>(k * 2.5)), thick ? 0U : 1U);
            }
        }
    }
}
