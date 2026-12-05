// SPDX-License-Identifier: LGPL-2.1-or-later

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <limits>
#include <unordered_map>

#include "InsideCells.h"
#include "Section.h"

using namespace Fluid;

namespace
{
using Fluid::detail::CellLookup;
using Fluid::detail::Cubes;
using Fluid::detail::V3;

double dot(const V3& a, const V3& b)
{
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

V3 cross(const V3& a, const V3& b)
{
    return {a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]};
}

V3 scaled(const V3& a, double by)
{
    return {a[0] * by, a[1] * by, a[2] * by};
}

V3 added(const V3& a, const V3& b)
{
    return {a[0] + b[0], a[1] + b[1], a[2] + b[2]};
}

}  // namespace

Section Fluid::cut(const ArchivedFrame& frame,
                   const std::array<double, 3>& base,
                   const std::array<double, 3>& normal,
                   double step,
                   double reach,
                   double farReach)
{
    Section section;
    section.step = step;
    const double length = std::sqrt(dot(normal, normal));
    if (frame.inside.size() < 7 || !(length > 0.0) || !(step > 0.0) || !(reach > 0.0)) {
        return section;
    }
    const V3 n = scaled(normal, 1.0 / length);
    // two axes of the plane: the first across the model's axis the normal
    // is least along
    std::size_t least = 0;
    for (std::size_t i = 1; i < 3; ++i) {
        if (std::abs(n[i]) < std::abs(n[least])) {
            least = i;
        }
    }
    V3 axis {0.0, 0.0, 0.0};
    axis[least] = 1.0;
    V3 u = cross(n, axis);
    u = scaled(u, 1.0 / std::sqrt(dot(u, u)));
    const V3 v = cross(n, u);

    // Where the plane cuts the faces: a piece a triangle it passes through,
    // in the plane's two axes
    struct Piece
    {
        std::array<double, 2> from;
        std::array<double, 2> to;
    };
    std::vector<Piece> pieces;
    const auto corner = [&](std::int32_t at) {
        const auto i = static_cast<std::size_t>(at) * 3;
        return V3 {frame.points[i] - base[0],
                   frame.points[i + 1] - base[1],
                   frame.points[i + 2] - base[2]};
    };
    const std::size_t points = frame.points.size() / 3;
    for (std::size_t t = 0; t + 2 < frame.triangles.size(); t += 3) {
        std::array<V3, 3> p;
        std::array<double, 3> off {};
        bool whole = true;
        for (std::size_t k = 0; k < 3; ++k) {
            const std::int32_t at = frame.triangles[t + k];
            whole = whole && at >= 0 && static_cast<std::size_t>(at) < points;
            if (whole) {
                p[k] = corner(at);
                off[k] = dot(p[k], n);
            }
        }
        if (!whole) {
            continue;
        }
        // a corner on the plane counts as above it, so a face is cut once
        std::vector<std::array<double, 2>> ends;
        for (std::size_t k = 0; k < 3; ++k) {
            const std::size_t next = (k + 1) % 3;
            if ((off[k] >= 0.0) != (off[next] >= 0.0)) {
                const double along = off[k] / (off[k] - off[next]);
                const V3 where = added(p[k], scaled(added(p[next], scaled(p[k], -1.0)), along));
                ends.push_back({dot(where, u), dot(where, v)});
            }
        }
        if (ends.size() == 2) {
            pieces.push_back({ends[0], ends[1]});
        }
    }
    if (pieces.empty()) {
        return section;
    }
    std::array<double, 2> low {std::numeric_limits<double>::max(),
                               std::numeric_limits<double>::max()};
    std::array<double, 2> high {std::numeric_limits<double>::lowest(),
                                std::numeric_limits<double>::lowest()};
    for (const auto& piece : pieces) {
        for (const auto& end : {piece.from, piece.to}) {
            for (std::size_t k = 0; k < 2; ++k) {
                low[k] = std::min(low[k], end[k]);
                high[k] = std::max(high[k], end[k]);
            }
        }
        for (const auto& end : {piece.from, piece.to}) {
            const V3 where = added(V3 {base[0], base[1], base[2]},
                                   added(scaled(u, end[0]), scaled(v, end[1])));
            for (double w : where) {
                section.outline.push_back(static_cast<float>(w));
            }
        }
    }
    // The largest squares: where a free stream's far cells are coarser
    // than the walls', as many steps a side as keep the grid half a far
    // cell apart there
    long coarsest = 1;
    if (farReach > reach) {
        while (coarsest < 16 && 4.0 * static_cast<double>(coarsest) * step <= 1.05 * farReach) {
            coarsest *= 2;
        }
    }
    section.coarsest = static_cast<int>(coarsest);
    // The grid: its points on whole steps from the base, so that a cut moved
    // along itself keeps them; and from one of the largest squares' corners
    // to another
    const auto under = [&](double at) {
        const long whole = std::lround(std::floor(at / step));
        return whole - ((whole % coarsest) + coarsest) % coarsest;
    };
    const auto over = [&](double at) {
        const long whole = std::lround(std::ceil(at / step)) + coarsest - 1;
        return whole - ((whole % coarsest) + coarsest) % coarsest;
    };
    const long firstA = under(low[0]);
    const long firstB = under(low[1]);
    const auto countA = static_cast<std::size_t>(over(high[0]) - firstA + 1);
    const auto countB = static_cast<std::size_t>(over(high[1]) - firstB + 1);
    if (countA * countB > 16000000) {
        return section;  // a step far too fine for the fluid's size
    }
    // What is inside: along each row of the grid, between an odd crossing
    // of the outline and the next
    std::vector<std::vector<double>> crossings(countB);
    for (const auto& piece : pieces) {
        const double b0 = std::min(piece.from[1], piece.to[1]);
        const double b1 = std::max(piece.from[1], piece.to[1]);
        if (!(b1 > b0)) {
            continue;
        }
        const long from = std::lround(std::ceil(b0 / step));
        const long to = std::lround(std::ceil(b1 / step));  // the row at b1 is the next piece's
        for (long row = std::max(from, firstB); row < to; ++row) {
            const auto at = static_cast<std::size_t>(row - firstB);
            if (at >= countB) {
                break;
            }
            const double b = static_cast<double>(row) * step;
            const double along = (b - piece.from[1]) / (piece.to[1] - piece.from[1]);
            crossings[at].push_back(piece.from[0] + along * (piece.to[0] - piece.from[0]));
        }
    }
    // the temperature by the same cells, of a frame that has it
    const bool heated = frame.insideTemperatures.size() * 7 == frame.inside.size();
    const CellLookup cubes(frame.inside,
                           reach,
                           farReach,
                           heated ? &frame.insideTemperatures : nullptr);
    // Where on the grid a point has been asked: not yet, with nothing
    // found (outside the faces, or no cell near), or its place in the points
    const std::int32_t unasked = -1;
    const std::int32_t nothing = -2;
    std::vector<std::int32_t> placed(countA * countB, unasked);
    // each row's stretches inside the faces, in the grid's steps
    std::vector<std::vector<std::array<long, 2>>> stretches(countB);
    for (std::size_t j = 0; j < countB; ++j) {
        auto& row = crossings[j];
        std::ranges::sort(row);
        for (std::size_t k = 0; k + 1 < row.size(); k += 2) {
            stretches[j].push_back({std::max(std::lround(std::ceil(row[k] / step)), firstA),
                                    std::lround(std::floor(row[k + 1] / step))});
        }
    }
    const auto place = [&](std::size_t a, std::size_t b) {
        std::int32_t& at = placed[b * countA + a];
        if (at != unasked) {
            return at;
        }
        at = nothing;
        const long i = firstA + static_cast<long>(a);
        const long j = firstB + static_cast<long>(b);
        const bool within = std::ranges::any_of(stretches[b], [&](const std::array<long, 2>& s) {
            return i >= s[0] && i <= s[1];
        });
        if (!within) {
            return at;
        }
        const V3 where = added(V3 {base[0], base[1], base[2]},
                               added(scaled(u, static_cast<double>(i) * step),
                                     scaled(v, static_cast<double>(j) * step)));
        std::array<double, 4> value {};
        double warmth = 0.0;
        if (!cubes.valueAt(where, value, heated ? &warmth : nullptr)) {
            return at;  // no cell near: the faces close in more than the cells fill
        }
        at = static_cast<std::int32_t>(section.pressures.size());
        for (double w : where) {
            section.points.push_back(static_cast<float>(w));
        }
        for (std::size_t k = 0; k < 3; ++k) {
            section.velocities.push_back(static_cast<float>(value[k]));
        }
        section.pressures.push_back(static_cast<float>(value[3]));
        if (heated) {
            section.temperatures.push_back(static_cast<float>(warmth));
        }
        section.grid.push_back(static_cast<std::int32_t>(i));
        section.grid.push_back(static_cast<std::int32_t>(j));
        return at;
    };
    if (coarsest == 1) {
        // cells of one size: every point of the grid, a square a step
        for (std::size_t j = 0; j < countB; ++j) {
            for (std::size_t i = 0; i < countA; ++i) {
                place(i, j);
            }
        }
        for (std::size_t j = 0; j + 1 < countB; ++j) {
            for (std::size_t i = 0; i + 1 < countA; ++i) {
                const std::int32_t a = placed[j * countA + i];
                const std::int32_t b = placed[j * countA + i + 1];
                const std::int32_t c = placed[(j + 1) * countA + i + 1];
                const std::int32_t d = placed[(j + 1) * countA + i];
                if (a >= 0 && b >= 0 && c >= 0 && d >= 0) {
                    section.triangles.insert(section.triangles.end(), {a, b, c, a, c, d});
                }
            }
        }
        return section;
    }

    // Cells of more sizes. How large the cells are over each square of a
    // step: the smallest of those the plane passes within their own size
    // of, each counted that far about its centre.
    std::vector<float> sizes((countA - 1) * (countB - 1), std::numeric_limits<float>::max());
    for (std::size_t c = 0; c < frame.inside.size() / 7; ++c) {
        const V3 centre = cubes.at(c);
        const V3 from {centre[0] - base[0], centre[1] - base[1], centre[2] - base[2]};
        const double off = std::abs(dot(from, n));
        if (off > farReach) {
            continue;
        }
        const double size = cubes.sizeAt(c);
        if (off > size) {
            continue;
        }
        const double a = dot(from, u) / step - static_cast<double>(firstA);
        const double b = dot(from, v) / step - static_cast<double>(firstB);
        const double about = size / step;
        const long a0 = std::max(std::lround(std::floor(a - about)), 0L);
        const long a1 = std::min(std::lround(std::floor(a + about)), static_cast<long>(countA) - 2);
        const long b0 = std::max(std::lround(std::floor(b - about)), 0L);
        const long b1 = std::min(std::lround(std::floor(b + about)), static_cast<long>(countB) - 2);
        for (long j = b0; j <= b1; ++j) {
            for (long i = a0; i <= a1; ++i) {
                float& least = sizes[static_cast<std::size_t>(j) * (countA - 1)
                                     + static_cast<std::size_t>(i)];
                least = std::min(least, static_cast<float>(size));
            }
        }
    }
    // The squares: one of the largest stays whole where its corners are
    // all in the fluid and the cells under it are twice its side or more
    // (the grid half a cell apart, as at the walls); else its four quarters
    // are asked the same, down to a step
    struct Square
    {
        std::size_t a;
        std::size_t b;
        std::size_t side;
    };
    std::vector<Square> whole;
    std::vector<Square> open;
    const auto top = static_cast<std::size_t>(coarsest);
    for (std::size_t b = 0; b + top < countB; b += top) {
        for (std::size_t a = 0; a + top < countA; a += top) {
            open.push_back({a, b, top});
        }
    }
    while (!open.empty()) {
        const Square square = open.back();
        open.pop_back();
        const std::size_t side = square.side;
        const std::array<std::int32_t, 4> corners {place(square.a, square.b),
                                                   place(square.a + side, square.b),
                                                   place(square.a + side, square.b + side),
                                                   place(square.a, square.b + side)};
        bool stays = std::ranges::all_of(corners, [](std::int32_t at) { return at >= 0; });
        if (stays && side > 1) {
            const double needed = 2.0 * static_cast<double>(side) * step;
            for (std::size_t j = square.b; stays && j < square.b + side; ++j) {
                for (std::size_t i = square.a; i < square.a + side; ++i) {
                    if (1.05 * static_cast<double>(sizes[j * (countA - 1) + i]) < needed) {
                        stays = false;
                        break;
                    }
                }
            }
        }
        if (stays) {
            whole.push_back(square);
        }
        else if (side > 1) {
            const std::size_t half = side / 2;
            open.push_back({square.a, square.b, half});
            open.push_back({square.a + half, square.b, half});
            open.push_back({square.a, square.b + half, half});
            open.push_back({square.a + half, square.b + half, half});
        }
    }
    // Their triangles. A square beside smaller ones has their corners on
    // its sides: it is cut from its middle to each point about it, so that
    // no triangle's side passes a point of another's.
    std::vector<std::int32_t> about;
    for (const Square& square : whole) {
        const std::size_t side = square.side;
        about.clear();
        const auto take = [&](std::size_t a, std::size_t b) {
            const std::int32_t at = placed[b * countA + a];
            if (at >= 0) {
                about.push_back(at);
            }
        };
        for (std::size_t k = 0; k < side; ++k) {
            take(square.a + k, square.b);
        }
        for (std::size_t k = 0; k < side; ++k) {
            take(square.a + side, square.b + k);
        }
        for (std::size_t k = 0; k < side; ++k) {
            take(square.a + side - k, square.b + side);
        }
        for (std::size_t k = 0; k < side; ++k) {
            take(square.a, square.b + side - k);
        }
        const std::int32_t middle =
            about.size() > 4 ? place(square.a + side / 2, square.b + side / 2) : nothing;
        if (middle >= 0) {
            for (std::size_t k = 0; k < about.size(); ++k) {
                section.triangles.insert(section.triangles.end(),
                                         {middle, about[k], about[(k + 1) % about.size()]});
            }
        }
        else {
            // no smaller square beside it; or, the middle having no cell
            // near, from its first corner
            for (std::size_t k = 1; k + 1 < about.size(); ++k) {
                section.triangles.insert(section.triangles.end(),
                                         {about[0], about[k], about[k + 1]});
            }
        }
    }
    return section;
}
