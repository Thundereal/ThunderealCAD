// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <map>
#include <utility>

#include <Mod/Fluid/App/Section.h>

namespace
{
// A box of fluid 10 x 4 x 4 mm, its faces as a frame's, and inside it cells
// of 1 mm: the flow along x, twice as fast (m/s) as it is high in y (mm),
// its pressure 100 Pa at x = 0 and 10 less each mm.
Fluid::ArchivedFrame boxOfFlow()
{
    Fluid::ArchivedFrame frame;
    const float size[3] = {10.0F, 4.0F, 4.0F};
    for (int k = 0; k < 8; ++k) {
        frame.points.push_back((k & 1) ? size[0] : 0.0F);
        frame.points.push_back((k & 2) ? size[1] : 0.0F);
        frame.points.push_back((k & 4) ? size[2] : 0.0F);
    }
    frame.triangles = {0, 1, 3, 0, 3, 2, 4, 5, 7, 4, 7, 6, 0, 1, 5, 0, 5, 4,
                       2, 3, 7, 2, 7, 6, 0, 2, 6, 0, 6, 4, 1, 3, 7, 1, 7, 5};
    for (int i = 0; i < 10; ++i) {
        for (int j = 0; j < 4; ++j) {
            for (int k = 0; k < 4; ++k) {
                const float x = 0.5F + static_cast<float>(i);
                const float y = 0.5F + static_cast<float>(j);
                const float z = 0.5F + static_cast<float>(k);
                frame.inside.insert(frame.inside.end(),
                                    {x, y, z, 2.0F * y, 0.0F, 0.0F, 100.0F - 10.0F * x});
            }
        }
    }
    return frame;
}
}  // namespace

TEST(FluidSection, aCutAcrossABox)
{
    const auto frame = boxOfFlow();
    const auto section = Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 1.0);
    const std::size_t count = section.pressures.size();
    ASSERT_EQ(section.points.size(), count * 3);
    ASSERT_EQ(section.velocities.size(), count * 3);
    ASSERT_EQ(section.grid.size(), count * 2);
    // a grid half a mm apart over 10 x 4 mm, give or take its rim
    EXPECT_GE(count, 20U * 8U);
    EXPECT_LE(count, 21U * 9U);
    EXPECT_GE(section.triangles.size(), 19U * 7U * 6U);
    for (std::int32_t at : section.triangles) {
        ASSERT_GE(at, 0);
        ASSERT_LT(static_cast<std::size_t>(at), count);
    }
    bool middle = false;
    for (std::size_t p = 0; p < count; ++p) {
        const float* at = section.points.data() + p * 3;
        EXPECT_GE(at[0], -1e-4F);
        EXPECT_LE(at[0], 10.0001F);
        EXPECT_GE(at[1], -1e-4F);
        EXPECT_LE(at[1], 4.0001F);
        EXPECT_NEAR(at[2], 2.0F, 1e-5F);
        // nowhere past what the cells have
        EXPECT_GE(section.velocities[p * 3], 1.0F - 1e-4F);
        EXPECT_LE(section.velocities[p * 3], 7.0F + 1e-4F);
        EXPECT_NEAR(section.velocities[p * 3 + 1], 0.0F, 1e-6F);
        if (std::abs(at[0] - 5.0F) < 1e-4F && std::abs(at[1] - 2.0F) < 1e-4F) {
            // between cells that are alike about it: their mean
            middle = true;
            EXPECT_NEAR(section.velocities[p * 3], 4.0F, 1e-4F);
            EXPECT_NEAR(section.pressures[p], 50.0F, 1e-3F);
        }
        if (std::abs(at[0] - 2.5F) < 1e-4F && std::abs(at[1] - 1.5F) < 1e-4F) {
            // level with a row of cells: theirs
            EXPECT_NEAR(section.velocities[p * 3], 3.0F, 1e-4F);
            EXPECT_NEAR(section.pressures[p], 75.0F, 1e-3F);
        }
    }
    EXPECT_TRUE(middle);
    // where the plane cuts the faces: the box's four sides, all at z = 2
    ASSERT_GE(section.outline.size(), 4U * 6U);
    for (std::size_t k = 2; k < section.outline.size(); k += 3) {
        EXPECT_NEAR(section.outline[k], 2.0F, 1e-5F);
    }
}

TEST(FluidSection, aCutHasTheTemperature)
{
    // of a frame that has it inside: 300 K at x = 0 and 2 more each mm
    auto frame = boxOfFlow();
    EXPECT_TRUE(Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 1.0).temperatures.empty());
    for (std::size_t c = 0; c < frame.inside.size() / 7; ++c) {
        frame.insideTemperatures.push_back(300.0F + 2.0F * frame.inside[c * 7]);
    }
    const auto section = Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 1.0);
    const std::size_t count = section.pressures.size();
    ASSERT_GT(count, 0U);
    ASSERT_EQ(section.temperatures.size(), count);
    bool middle = false;
    for (std::size_t p = 0; p < count; ++p) {
        const float x = section.points[p * 3];
        // as the pressure is had: 100 Pa less 10 a mm
        EXPECT_NEAR(section.temperatures[p], 300.0F + 0.2F * (100.0F - section.pressures[p]), 1e-2F);
        if (x > 2.0F && x < 8.0F) {
            EXPECT_NEAR(section.temperatures[p], 300.0F + 2.0F * x, 0.2F);
            middle = true;
        }
    }
    EXPECT_TRUE(middle);
}

TEST(FluidSection, aSlantedCutAndOnesThatFindNothing)
{
    const auto frame = boxOfFlow();
    const double s = std::sqrt(0.5);
    const auto section = Fluid::cut(frame, {5.0, 2.0, 2.0}, {1.0, 1.0, 0.0}, 0.5, 1.0);
    ASSERT_GT(section.pressures.size(), 20U);
    EXPECT_FALSE(section.triangles.empty());
    for (std::size_t p = 0; p < section.pressures.size(); ++p) {
        const float* at = section.points.data() + p * 3;
        EXPECT_NEAR((at[0] - 5.0) * s + (at[1] - 2.0) * s, 0.0, 1e-4);
        EXPECT_GE(at[1], -1e-4F);
        EXPECT_LE(at[1], 4.0001F);
        EXPECT_GE(at[2], -1e-4F);
        EXPECT_LE(at[2], 4.0001F);
    }
    // a plane that misses the fluid, a normal of no length, no step
    EXPECT_TRUE(Fluid::cut(frame, {0.0, 0.0, 9.0}, {0.0, 0.0, 1.0}, 0.5, 1.0).points.empty());
    EXPECT_TRUE(Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 0.0}, 0.5, 1.0).points.empty());
    EXPECT_TRUE(Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.0, 1.0).points.empty());
    // a frame with no fluid inside kept
    auto bare = frame;
    bare.inside.clear();
    EXPECT_TRUE(Fluid::cut(bare, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 1.0).points.empty());
}

TEST(FluidSection, throughCellsCoarserThanTheReach)
{
    // the box's 1 mm cells asked within a quarter of a mm: few grid points
    // have a centre that near, and the cut has holes; asked again within
    // the far cells' reach where they have none, it is whole, as a free
    // stream's far cells are (docs/FluidSimulation.md sec 14.20)
    const auto frame = boxOfFlow();
    const auto whole = Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 1.0);
    const auto blind = Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 0.25);
    EXPECT_LT(blind.pressures.size(), whole.pressures.size() / 2);
    const auto seen = Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 0.25, 1.0);
    EXPECT_EQ(seen.pressures.size(), whole.pressures.size());
}

namespace
{
// A box of fluid 16 x 8 x 8 mm: cells of half a mm in its first 4 mm
// along x, of 2 mm in the rest; the flow as boxOfFlow()'s.
Fluid::ArchivedFrame boxOfTwoSizes()
{
    Fluid::ArchivedFrame frame;
    const float size[3] = {16.0F, 8.0F, 8.0F};
    for (int k = 0; k < 8; ++k) {
        frame.points.push_back((k & 1) ? size[0] : 0.0F);
        frame.points.push_back((k & 2) ? size[1] : 0.0F);
        frame.points.push_back((k & 4) ? size[2] : 0.0F);
    }
    frame.triangles = {0, 1, 3, 0, 3, 2, 4, 5, 7, 4, 7, 6, 0, 1, 5, 0, 5, 4,
                       2, 3, 7, 2, 7, 6, 0, 2, 6, 0, 6, 4, 1, 3, 7, 1, 7, 5};
    const auto fill = [&](float from, int along, int across, float side) {
        for (int i = 0; i < along; ++i) {
            for (int j = 0; j < across; ++j) {
                for (int k = 0; k < across; ++k) {
                    const float x = from + side * (0.5F + static_cast<float>(i));
                    const float y = side * (0.5F + static_cast<float>(j));
                    const float z = side * (0.5F + static_cast<float>(k));
                    frame.inside.insert(frame.inside.end(),
                                        {x, y, z, 2.0F * y, 0.0F, 0.0F, 100.0F - 10.0F * x});
                }
            }
        }
    };
    fill(0.0F, 8, 16, 0.5F);
    fill(4.0F, 6, 4, 2.0F);
    return frame;
}
}  // namespace

TEST(FluidSection, squaresAsLargeAsTheCellsUnderThem)
{
    // a quarter of a mm apart where the cells are half a mm; where they
    // are 2 mm, a mm apart: half a cell both times
    const auto frame = boxOfTwoSizes();
    const auto section = Fluid::cut(frame, {0.0, 0.0, 4.0}, {0.0, 0.0, 1.0}, 0.25, 0.5, 2.0);
    const std::size_t count = section.pressures.size();
    EXPECT_EQ(section.coarsest, 4);
    // all of an even grid is 64 x 33 = 2112: the row on the plane's last
    // side is the next piece's, as ever
    EXPECT_GT(count, 600U);
    EXPECT_LT(count, 1000U);
    ASSERT_EQ(section.points.size(), count * 3);
    ASSERT_EQ(section.velocities.size(), count * 3);
    ASSERT_EQ(section.grid.size(), count * 2);
    std::size_t fine = 0;
    std::size_t coarse = 0;
    for (std::size_t p = 0; p < count; ++p) {
        const float x = section.points[p * 3];
        const float y = section.points[p * 3 + 1];
        // on the grid, a quarter of a mm apart
        EXPECT_NEAR(x * 4.0F, std::round(x * 4.0F), 1e-3F);
        EXPECT_NEAR(y * 4.0F, std::round(y * 4.0F), 1e-3F);
        if (x < 3.9F) {
            ++fine;
        }
        // (the large cells beside the small count as smaller: their nearest
        // neighbour is a small one)
        if (x > 8.1F) {
            ++coarse;
            EXPECT_EQ(section.grid[p * 2] % 4, 0);
            EXPECT_EQ(section.grid[p * 2 + 1] % 4, 0);
        }
        if (x > 1.0F && x < 14.0F && y > 1.0F && y < 7.0F && !(x > 3.7F && x < 5.1F)) {
            // a flow that changes evenly is had exactly, whatever the cells
            // (but where the small cells end: held there within what they
            // have, as on any grid)
            EXPECT_NEAR(section.pressures[p], 100.0F - 10.0F * x, 2e-2F);
            EXPECT_NEAR(section.velocities[p * 3], 2.0F * y, 1e-2F);
        }
    }
    // every point of the grid over the small cells, every fourth over the large
    EXPECT_EQ(fine, 15U * 33U);
    EXPECT_EQ(coarse, 8U * 9U);

    // The triangles cover the box once, and where small squares meet a
    // large one its side is cut at their corners: no edge is had by one
    // triangle alone but on the rim
    ASSERT_EQ(section.triangles.size() % 3, 0U);
    double area = 0.0;
    std::map<std::pair<std::int32_t, std::int32_t>, int> edges;
    const auto at = [&](std::int32_t p, std::size_t k) {
        return static_cast<double>(section.points[static_cast<std::size_t>(p) * 3 + k]);
    };
    for (std::size_t t = 0; t < section.triangles.size(); t += 3) {
        const std::int32_t* c = section.triangles.data() + t;
        for (std::size_t k = 0; k < 3; ++k) {
            ASSERT_GE(c[k], 0);
            ASSERT_LT(static_cast<std::size_t>(c[k]), count);
            const std::int32_t from = c[k];
            const std::int32_t to = c[(k + 1) % 3];
            ++edges[{std::min(from, to), std::max(from, to)}];
        }
        const double twice = (at(c[1], 0) - at(c[0], 0)) * (at(c[2], 1) - at(c[0], 1))
            - (at(c[2], 0) - at(c[0], 0)) * (at(c[1], 1) - at(c[0], 1));
        EXPECT_GT(std::abs(twice), 1e-6);
        area += 0.5 * std::abs(twice);
    }
    EXPECT_NEAR(area, 15.75 * 8.0, 1e-3);
    double rim = 0.0;
    for (const auto& [edge, times] : edges) {
        EXPECT_LE(times, 2);
        if (times == 1) {
            rim += std::hypot(at(edge.first, 0) - at(edge.second, 0),
                              at(edge.first, 1) - at(edge.second, 1));
        }
    }
    EXPECT_NEAR(rim, 2.0 * (15.75 + 8.0), 1e-3);
}

TEST(FluidSection, evenCellsKeepTheWholeGrid)
{
    // no far cells: each point of the grid as before, the squares one step
    const auto frame = boxOfFlow();
    const auto section = Fluid::cut(frame, {0.0, 0.0, 2.0}, {0.0, 0.0, 1.0}, 0.5, 1.0);
    EXPECT_EQ(section.coarsest, 1);
    EXPECT_EQ(section.pressures.size(), 20U * 9U);
    EXPECT_EQ(section.triangles.size(), 19U * 8U * 6U);
}
