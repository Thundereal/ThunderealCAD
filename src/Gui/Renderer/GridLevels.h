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

#ifndef RENDER_GRIDLEVELS_H
#define RENDER_GRIDLEVELS_H

// The levels of a construction grid drawn per view (docs/ShaderGrid.md sec
// 4.1): one function, used by the backend's per-frame generator, the Coin
// draw of SoFCGrid and the Sketcher's snapping, so a point snaps to the lines
// on the screen it was placed on. Free of App, Gui and Coin types.

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <limits>
#include <vector>

namespace Render
{

/// What a grid is, with nothing that depends on a camera: the fields of
/// SoFCGrid, and what the capture carries to the backend and the wire.
struct GridSpec
{
    /// The base (finest) step, model units.
    double spacing = 10.0;
    /// A major line every this many minor ones; 1 = no major lines. With the
    /// automatic steps of 1, 2 and 5 only that 1 has a say: the major lines
    /// stand on the next power of ten above the step (gridMajorEvery()).
    int majorEvery = 10;
    /// Pick the step from the camera (the Sketcher's GridAuto); off, one
    /// level at `spacing`.
    bool autoLevels = true;
    /// Step ratio between levels; 0 means the steps go by 1, 2 and 5 times
    /// the powers of ten (register 1374). A ratio of 1 cannot step, and 10
    /// is used.
    int levelFactor = 0;
    /// The finest step allowed on the screen, pixels (the Sketcher's
    /// GridSizePixelThreshold).
    double minPixelSpacing = 15.0;
    /// Bounds in u and v, model units; 0 = unbounded.
    double halfExtent = 0.0;
    /// RGBA, alpha = 1 - transparency.
    uint32_t minorColor = 0xb3b3b366;
    uint32_t majorColor = 0xb3b3b366;
    float minorWidth = 1.0f;
    float majorWidth = 2.0f;
    uint16_t minorPattern = 0x0f0f;
    uint16_t majorPattern = 0xffff;
    /// The u = 0 and v = 0 lines' colours; alpha 0 = no axis lines.
    uint32_t axisColorU = 0;
    uint32_t axisColorV = 0;
    /// Perspective distance and grazing-angle fades (the backend's).
    bool fade = true;
};

/// Whether the steps go by 1, 2 and 5: 10, 20, 50, 100 for a spacing of 10.
/// A step is then no multiple of the one before it (5 of 2): what is drawn
/// comes from one step alone, never from two.
inline bool gridByOneTwoFive(const GridSpec& spec)
{
    return spec.autoLevels && spec.levelFactor <= 0;
}

/// The step ratio between two levels, where it is one and the same.
inline int gridFactor(const GridSpec& spec)
{
    return spec.levelFactor <= 1 ? 10 : spec.levelFactor;
}

/// The level `n` of 1, 2 and 5 as a power of ten and which of the three it
/// is: 0 is 1, 1 is 2, 2 is 5, 3 is 10, and -1 is 0.5.
struct GridOneTwoFive
{
    int power;
    int which;

    explicit GridOneTwoFive(int n)
        : power(n >= 0 ? n / 3 : -((2 - n) / 3))
        , which(n - 3 * power)
    {}

    double times() const
    {
        constexpr double of[3] = {1.0, 2.0, 5.0};
        return of[which] * std::pow(10.0, power);
    }

    /// How many of its lines from one power of ten to the next
    int inTen() const
    {
        constexpr int of[3] = {10, 5, 2};
        return of[which];
    }
};

/// How many lines the view's larger side holds at the finest spacing
/// allowed: its pixels over `minPixelSpacing`, whole numbers both, as the
/// Sketcher has counted them.
inline int gridLineCount(const GridSpec& spec, double viewPixels)
{
    int px = static_cast<int>(viewPixels);
    int threshold = std::max(1, static_cast<int>(spec.minPixelSpacing));
    return std::max(1, px / threshold);
}

/// The finest step allowed in a view, over `spacing`: `viewSize` is the view
/// volume's larger side in model units at the grid (the Sketcher's
/// getMaxDimension()), `viewPixels` the viewport's larger side.
inline double gridFinest(const GridSpec& spec, double viewSize, double viewPixels)
{
    // the view size over the line count in float, then over the spacing in
    // double: the Sketcher's own arithmetic (a float view size divided by an
    // int), so a level boundary falls on the same side as it always has
    const float perLine = static_cast<float>(viewSize) / gridLineCount(spec, viewPixels);
    return perLine / spec.spacing;
}

/// The whole level by 1, 2 and 5 for a view: the smallest step no finer than
/// `finest` (gridFinest()). A step finer by one part in ten thousand will do:
/// a view of a round size is exactly at a change of step, and the two draws
/// and the snapping work that size out each in floats of its own. The change
/// is moved off the round numbers, so that they agree there and none of them
/// flickers between the two.
inline int gridOneTwoFive(double finest)
{
    // a size that is none, or beyond any, ends the search below all the same
    if (!(finest > 1e-30)) {
        finest = 1e-30;
    }
    finest = std::min(finest, 1e30) * (1.0 - 1e-4);
    int n = 3 * (static_cast<int>(std::floor(std::log10(finest))) - 1);
    while (GridOneTwoFive(n).times() < finest) {
        ++n;
    }
    return n;
}

/// The fractional level for a view. Its whole part is the level drawn
/// (gridLevelStep()); its fraction says how far the view is toward the next
/// level, for a fade.
inline double gridLevel(const GridSpec& spec, double viewSize, double viewPixels)
{
    if (!spec.autoLevels || spec.spacing <= 0.0 || viewSize <= 0.0 || viewPixels <= 0.0) {
        return 0.0;
    }
    const double finest = gridFinest(spec, viewSize, viewPixels);
    if (gridByOneTwoFive(spec)) {
        const int n = gridOneTwoFive(finest);
        const double before = GridOneTwoFive(n - 1).times();
        const double part = std::log(finest / before) / std::log(GridOneTwoFive(n).times() / before);
        // never the next whole number, which would be the next level
        return n + std::min(std::max(part, 0.0), 1.0 - 1e-6);
    }
    return 1.0 + std::log(finest) / std::log(static_cast<double>(gridFactor(spec)));
}

/// The step of level `n`: n steps of 1, 2 and 5 from the spacing, or that
/// power of the ratio.
inline double gridLevelStep(const GridSpec& spec, int n)
{
    // kept to a float, between the smallest and largest one, as the Sketcher
    // has kept its grid size: the step snapped to is the same number
    const double times = gridByOneTwoFive(spec)
        ? GridOneTwoFive(n).times()
        : std::pow(static_cast<double>(gridFactor(spec)), n);
    const float lo = std::numeric_limits<float>::min();
    const float hi = std::numeric_limits<float>::max();
    return std::min(std::max(static_cast<float>(spec.spacing * times), lo), hi);
}

/// A major line every how many of level `n`'s; 1 = none. By 1, 2 and 5 they
/// stand on the next power of ten above the step, and so stay where they are
/// while the step goes 1, 2, 5.
inline int gridMajorEvery(const GridSpec& spec, int n)
{
    if (spec.majorEvery <= 1) {
        return 1;
    }
    return gridByOneTwoFive(spec) ? GridOneTwoFive(n).inTen() : spec.majorEvery;
}

/// The step a view snaps to and draws its minor lines at: the whole level's
/// (the Sketcher's computeGridSize()); `spacing` when levels are off.
inline double gridStep(const GridSpec& spec, double viewSize, double viewPixels)
{
    if (!spec.autoLevels || viewSize <= 0.0 || viewPixels <= 0.0) {
        return gridLevelStep(spec, 0);
    }
    return gridLevelStep(spec, static_cast<int>(std::floor(gridLevel(spec, viewSize, viewPixels))));
}

/// The most lines one level draws across a view, each way: a level denser
/// than that is dropped (gridLevels()). Today's sketch grid drew at most
/// 2000 lines in all, 1000 each way.
constexpr int kGridMaxLinesPerLevel = 1000;

/// The levels a view draws, finest first. `extent` is the side of the window
/// of the grid the view shows, model units; `maxLines` the most lines one
/// level may draw across it (each way). A level past that is dropped, not
/// truncated, and the next coarser one carries the view; with levels off,
/// the minor lines go and the major ones stay, then those go too.
struct GridLevelSet
{
    /// The fractional level (0 with levels off).
    double level = 0.0;
    /// How many entries below are drawn (0..3).
    int count = 0;
    /// Each drawn level's step. By 1, 2 and 5 a step is no multiple of the
    /// one before it.
    double step[3] = {0.0, 0.0, 0.0};
    /// A major line every this many of the finest level's; 1 = none.
    int majorEvery = 1;
    /// Each drawn level's fade, 0..1: the finest fades out as the view
    /// nears the next level.
    float alpha[3] = {0.f, 0.f, 0.f};
};

inline GridLevelSet gridLevels(const GridSpec& spec,
                               double viewSize,
                               double viewPixels,
                               double extent,
                               int maxLines)
{
    GridLevelSet out;
    auto fits = [&](double step) {
        return step > 0.0 && extent / step <= static_cast<double>(maxLines);
    };
    if (!spec.autoLevels) {
        // one level, its own spacing; the majors carry it once the minor
        // lines are too many
        const double minor = gridLevelStep(spec, 0);
        const double major = minor * std::max(1, spec.majorEvery);
        if (fits(minor)) {
            out.step[out.count] = minor;
            out.alpha[out.count++] = 1.f;
            out.majorEvery = gridMajorEvery(spec, 0);
        }
        else if (spec.majorEvery > 1 && fits(major)) {
            out.step[out.count] = major;
            out.alpha[out.count++] = 1.f;
        }
        return out;
    }
    out.level = gridLevel(spec, viewSize, viewPixels);
    int n = static_cast<int>(std::floor(out.level));
    const float fraction = static_cast<float>(out.level - std::floor(out.level));
    while (!fits(gridLevelStep(spec, n)) && n < 64) {
        ++n;
    }
    out.majorEvery = gridMajorEvery(spec, n);
    for (int i = 0; i < 3; ++i) {
        out.step[out.count] = gridLevelStep(spec, n + i);
        out.alpha[out.count++] = i == 0 ? 1.f - fraction : 1.f;
    }
    return out;
}

/// The lines a view draws over the window [umin, umax] x [vmin, vmax] of
/// the grid's plane: the finest level drawn (`levels.step[0]`), each line
/// as u0, v0, u1, v1 into `minor` or `major` -- a major line every
/// `levels.majorEvery` of the level's (with levels off and only the majors
/// left, every line drawn is a major one). The line on an axis is left out: it
/// would be drawn into the axis line, whatever width and pattern that has
/// (upstream 90ca7a30d9). One list for the Coin draw and the backend, so
/// the two draw the same lattice.
inline void gridLines(const GridSpec& spec,
                      const GridLevelSet& levels,
                      double umin,
                      double umax,
                      double vmin,
                      double vmax,
                      std::vector<float>& minor,
                      std::vector<float>& major)
{
    minor.clear();
    major.clear();
    if (levels.count == 0 || levels.step[0] <= 0.0) {
        return;
    }
    const double step = levels.step[0];
    const int every = std::max(1, levels.majorEvery);
    const bool majorsOnly = !spec.autoLevels && step > gridLevelStep(spec, 0) * 1.5;
    auto family = [&](double lo, double hi, double across0, double across1, bool vertical) {
        const long long first = static_cast<long long>(std::ceil(lo / step));
        const long long last = static_cast<long long>(std::floor(hi / step));
        for (long long k = first; k <= last; ++k) {
            if (k == 0) {
                continue;
            }
            const float at = static_cast<float>(static_cast<double>(k) * step);
            const bool isMajor = majorsOnly || (every > 1 && k % every == 0);
            auto& out = isMajor ? major : minor;
            if (vertical) {
                out.insert(out.end(), {at, float(across0), at, float(across1)});
            }
            else {
                out.insert(out.end(), {float(across0), at, float(across1), at});
            }
        }
    };
    family(umin, umax, vmin, vmax, true);
    family(vmin, vmax, umin, umax, false);
}

}  // namespace Render

#endif  // RENDER_GRIDLEVELS_H
