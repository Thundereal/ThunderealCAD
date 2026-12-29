// SPDX-License-Identifier: LGPL-2.1-or-later

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <limits>
#include <map>
#include <numbers>

#include "Model.h"

using namespace Fluid::Solver;

namespace
{
// FNV-1a, 64 bit.
struct Hash
{
    std::uint64_t value = 14695981039346656037ULL;
    // points and directions to a nanometre
    bool grained = true;

    void bytes(const void* data, std::size_t size)
    {
        const auto* p = static_cast<const unsigned char*>(data);
        for (std::size_t i = 0; i < size; ++i) {
            value = (value ^ p[i]) * 1099511628211ULL;
        }
    }
    void number(double v)
    {
        // -0.0 and 0.0 are the same model
        if (v == 0.0) {
            v = 0.0;
        }
        bytes(&v, sizeof(v));
    }
    void integer(std::int64_t v)
    {
        bytes(&v, sizeof(v));
    }
    void text(const std::string& v)
    {
        integer(static_cast<std::int64_t>(v.size()));
        bytes(v.data(), v.size());
    }
    void vec(const Vec3& v)
    {
        for (double c : v) {
            // beyond the range it is a number as any other
            if (grained && std::fabs(c) < 1.0e9) {
                // off by an odd part of one: no round size lies where a
                // rounding apart would be the next number
                integer(std::llround(c * 1.0e9 + 0.137));
            }
            else {
                number(c);
            }
        }
    }
    void surface(const Surface& s)
    {
        integer(static_cast<std::int64_t>(s.points.size()));
        for (const auto& p : s.points) {
            vec(p);
        }
        integer(static_cast<std::int64_t>(s.triangles.size()));
        for (const auto& t : s.triangles) {
            integer(t[0]);
            integer(t[1]);
            integer(t[2]);
        }
        for (int patch : s.patches) {
            integer(patch);
        }
    }
};

// Where the line through (x, y) along z crosses the surface, sorted. The
// line is taken a hair off (x, y): a grid's lines pass exactly through the
// diagonals a box's faces are split by, and a crossing on an edge would
// count for both triangles or neither.
std::vector<double> crossings(const Surface& surface, double x, double y, double hair)
{
    x += 0.381966011 * hair;
    y += 0.618033989 * hair;
    std::vector<double> at;
    for (const auto& t : surface.triangles) {
        const Vec3& a = surface.points[static_cast<std::size_t>(t[0])];
        const Vec3& b = surface.points[static_cast<std::size_t>(t[1])];
        const Vec3& c = surface.points[static_cast<std::size_t>(t[2])];
        const double d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1]);
        if (d == 0.0) {
            continue;  // seen edge on
        }
        const double u = ((b[1] - c[1]) * (x - c[0]) + (c[0] - b[0]) * (y - c[1])) / d;
        const double v = ((c[1] - a[1]) * (x - c[0]) + (a[0] - c[0]) * (y - c[1])) / d;
        const double w = 1.0 - u - v;
        if (u < 0.0 || v < 0.0 || w < 0.0) {
            continue;
        }
        at.push_back(u * a[2] + v * b[2] + w * c[2]);
    }
    std::ranges::sort(at);
    return at;
}

double hairOf(const Vec3& min, const Vec3& max)
{
    return 1.0e-7 * std::max({max[0] - min[0], max[1] - min[1], max[2] - min[2], 1.0e-9});
}
}  // namespace

std::uint64_t Fluid::Solver::signature(const Model& model, bool exact)
{
    Hash hash;
    hash.grained = !exact;
    hash.integer(model.version);
    hash.integer(static_cast<std::int64_t>(model.walls.size()));
    for (const auto& wall : model.walls) {
        hash.text(wall.source);
        hash.surface(wall.surface);
        hash.integer(static_cast<int>(wall.motion));
        if (wall.motion == WallMotion::Free || wall.motion == WallMotion::Driven) {
            // To nine digits, the centre to a nanometre: they are worked
            // out from the shape, and a shape read back from its file
            // gives them a rounding apart from the one it was made as.
            const auto grained = [](double value, double grain) {
                return grain > 0.0 ? static_cast<std::int64_t>(std::llround(value / grain))
                                   : std::int64_t {0};
            };
            const MassProps& mass = wall.mass;
            const double digits = std::fabs(mass.mass) > 0.0
                ? std::pow(10.0, std::floor(std::log10(std::fabs(mass.mass))) - 8.0)
                : 0.0;
            hash.integer(grained(mass.mass, digits));
            hash.number(digits);
            for (double v : mass.centre) {
                hash.integer(grained(v, 1e-9));
            }
            const double most = std::max({std::fabs(mass.inertia[0]),
                                          std::fabs(mass.inertia[1]),
                                          std::fabs(mass.inertia[2])});
            for (double v : mass.inertia) {
                hash.integer(grained(v, 1e-9 * most));
            }
        }
    }
    hash.integer(static_cast<std::int64_t>(model.fluids.size()));
    for (const auto& fluid : model.fluids) {
        hash.text(fluid.source);
        hash.surface(fluid.surface);
        hash.number(fluid.material.density);
        hash.number(fluid.material.viscosity);
    }
    // only a model that has any: the kept results of the ones without
    // stay theirs
    if (!model.inlets.empty()) {
        hash.integer(static_cast<std::int64_t>(model.inlets.size()));
        for (const auto& inlet : model.inlets) {
            hash.text(inlet.source);
            hash.surface(inlet.surface);
            hash.vec(inlet.direction);
            hash.number(inlet.speed);
            hash.number(inlet.material.density);
            hash.number(inlet.material.viscosity);
            hash.number(inlet.start);
            hash.number(inlet.end);
            // one given by its speed is numbered as before there was a choice
            if (inlet.by != InletBy::Speed) {
                hash.integer(static_cast<int>(inlet.by));
                hash.number(inlet.flowRate);
                hash.number(inlet.pressure);
            }
            if (inlet.length > 0.0) {
                hash.number(inlet.length);
            }
        }
    }
    // likewise: only a steady flow's
    if (model.analysis != Analysis::FreeSurface) {
        hash.integer(static_cast<int>(model.analysis));
        hash.integer(static_cast<std::int64_t>(model.outlets.size()));
        for (const auto& outlet : model.outlets) {
            hash.text(outlet.source);
            hash.surface(outlet.surface);
            hash.number(outlet.pressure);
        }
        hash.surface(model.domain);
        hash.integer(model.iterations);
        // a model with none is numbered as before there were any
        for (const auto& wall : model.movingWalls) {
            hash.text(wall.source);
            hash.surface(wall.surface);
            hash.vec(wall.velocity);
            // one that does not turn is numbered as before any did
            if (wall.turns) {
                hash.vec(wall.axis);
                hash.vec(wall.centre);
                hash.number(wall.turning);
            }
            hash.number(wall.material.density);
            hash.number(wall.material.viscosity);
            // one that is no heated wall's is numbered as before any was
            if (wall.heated >= 0) {
                hash.text("heated too");
                hash.integer(wall.heated);
            }
        }
        // a model with none is numbered as before there were any
        for (const auto& region : model.turningRegions) {
            hash.text("turning region");
            hash.text(region.source);
            hash.vec(region.from);
            hash.vec(region.to);
            hash.number(region.radius);
            hash.number(region.turning);
            hash.number(region.material.density);
            hash.number(region.material.viscosity);
        }
        // a model whose heat is not followed is numbered as before
        if (model.heat) {
            hash.integer(1);
            hash.number(model.temperature);
            Material liquid;
            if (liquidOf(model, liquid)) {
                hash.number(liquid.conductivity);
                hash.number(liquid.specificHeat);
            }
            for (const auto& inlet : model.inlets) {
                hash.number(inlet.temperature);
            }
            for (const auto& wall : model.heatedWalls) {
                hash.text(wall.source);
                hash.surface(wall.surface);
                hash.integer(static_cast<int>(wall.by));
                hash.number(wall.temperature);
                hash.number(wall.flux);
                // one of no wall a force is asked of is numbered as before
                // such a wall could be heated
                if (std::ranges::count(forcedWalls(model), wall.wall) > 0) {
                    hash.text("forced too");
                    hash.integer(wall.wall);
                }
            }
            // a model with no solid part is numbered as before there were any
            for (const auto& solid : model.solids) {
                hash.text("solid part");
                hash.text(solid.source);
                hash.surface(solid.surface);
                for (int patch : solid.surface.patches) {
                    hash.integer(patch);
                }
                hash.number(solid.conductivity);
            }
            for (const auto& wall : model.heatedWalls) {
                if (wall.solid >= 0) {
                    hash.text("of a solid part");
                    hash.text(wall.source);
                    hash.integer(wall.solid);
                }
            }
            // and one whose warmth leaves its weight alone as before that
            if (model.buoyancy) {
                hash.integer(2);
                if (liquidOf(model, liquid)) {
                    hash.number(liquid.expansion);
                    hash.number(liquid.density);
                    hash.number(liquid.viscosity);
                }
                hash.vec(model.gravity);
            }
        }
        // a laminar flow's number is what it was before there was a choice
        if (model.turbulence != Turbulence::Laminar) {
            hash.integer(static_cast<int>(model.turbulence));
            // and a turbulent one's with no layers at its walls
            if (model.wallLayers) {
                hash.integer(1);
            }
        }
        // a model of cells all of one size is numbered as before
        if (model.farResolution > model.resolution) {
            hash.number(model.farResolution);
            for (const auto& box : model.finer) {
                hash.vec(box.min);
                hash.vec(box.max);
                hash.number(box.resolution);
            }
        }
    }
    hash.vec(model.space.min);
    hash.vec(model.space.max);
    for (bool open : model.space.open) {
        hash.integer(open ? 1 : 0);
    }
    hash.vec(model.gravity);
    hash.number(model.timeEnd);
    // a run that ends at its end is numbered as before
    if (model.timeMost > model.timeEnd) {
        hash.number(model.timeMost);
    }
    hash.number(model.outputInterval);
    hash.number(model.resolution);
    hash.integer(static_cast<std::int64_t>(model.monitors.size()));
    for (const auto& monitor : model.monitors) {
        hash.text(monitor.source);
        hash.integer(static_cast<int>(monitor.kind));
        hash.vec(monitor.point);
        if (ofAWall(monitor.kind)) {
            hash.integer(monitor.wall);
            hash.vec(monitor.direction);
        }
    }
    return hash.value;
}

bool Fluid::Solver::fillsItsSpace(const Model& model)
{
    return model.analysis != Analysis::FreeSurface;
}

int Fluid::Solver::slidePatch(const Model& model)
{
    return static_cast<int>(model.inlets.size() + model.outlets.size()) + 1;
}

bool Fluid::Solver::anySlide(const Model& model)
{
    return std::ranges::find(model.domain.patches, slidePatch(model))
        != model.domain.patches.end();
}

std::vector<int> Fluid::Solver::forcedWalls(const Model& model)
{
    std::vector<int> walls;
    for (const auto& monitor : model.monitors) {
        if (ofAWall(monitor.kind) && std::ranges::find(walls, monitor.wall) == walls.end()) {
            walls.push_back(monitor.wall);
        }
    }
    return walls;
}

int Fluid::Solver::forcedPatch(const Model& model, std::size_t which)
{
    return slidePatch(model) + 1 + static_cast<int>(which);
}

int Fluid::Solver::movingPatch(const Model& model, std::size_t which)
{
    return forcedPatch(model, forcedWalls(model).size()) + static_cast<int>(which);
}

int Fluid::Solver::heatedPatch(const Model& model, std::size_t which)
{
    return movingPatch(model, model.movingWalls.size()) + static_cast<int>(which);
}

int Fluid::Solver::solidPatch(const Model& model, std::size_t which)
{
    return heatedPatch(model, model.heatedWalls.size()) + static_cast<int>(which);
}

double Fluid::Solver::diffusivityOf(const Material& material)
{
    const double held = material.density * material.specificHeat;
    return held > 0.0 ? material.conductivity / held : 0.0;
}

double Fluid::Solver::widthOf(const Model& model, std::size_t inlet)
{
    if (inlet >= model.inlets.size()) {
        return 0.0;
    }
    if (model.inlets[inlet].length > 0.0) {
        return model.inlets[inlet].length;
    }
    double area = 0.0;
    if (fillsItsSpace(model) && !model.domain.triangles.empty()) {
        area = patchAreas(model.domain, inlet + 2)[inlet + 1];
    }
    else {
        double slant = 0.0;
        Vec3 middle {};
        if (!faceOf(model.inlets[inlet], area, middle, slant)) {
            return 0.0;
        }
    }
    return std::sqrt(4.0 * std::max(area, 0.0) / std::numbers::pi);
}

double Fluid::Solver::reynolds(const Model& model, std::size_t inlet)
{
    if (inlet >= model.inlets.size() || !(model.inlets[inlet].material.viscosity > 0.0)) {
        return 0.0;
    }
    const Inlet& from = model.inlets[inlet];
    return from.material.density * from.speed * widthOf(model, inlet) / from.material.viscosity;
}

double Fluid::Solver::shadowArea(const Surface& surface, const Vec3& along)
{
    const double length =
        std::sqrt(along[0] * along[0] + along[1] * along[1] + along[2] * along[2]);
    if (!(length > 0.0) || surface.triangles.empty()) {
        return 0.0;
    }
    const Vec3 w {along[0] / length, along[1] / length, along[2] / length};
    // two axes square to it and to each other
    const Vec3 other = std::abs(w[0]) < 0.9 ? Vec3 {1.0, 0.0, 0.0} : Vec3 {0.0, 1.0, 0.0};
    Vec3 u {w[1] * other[2] - w[2] * other[1],
            w[2] * other[0] - w[0] * other[2],
            w[0] * other[1] - w[1] * other[0]};
    const double ul = std::sqrt(u[0] * u[0] + u[1] * u[1] + u[2] * u[2]);
    u = {u[0] / ul, u[1] / ul, u[2] / ul};
    const Vec3 v {w[1] * u[2] - w[2] * u[1], w[2] * u[0] - w[0] * u[2], w[0] * u[1] - w[1] * u[0]};
    std::vector<std::array<double, 2>> flat;
    flat.reserve(surface.points.size());
    double lo[2] = {std::numeric_limits<double>::max(), std::numeric_limits<double>::max()};
    double hi[2] = {std::numeric_limits<double>::lowest(), std::numeric_limits<double>::lowest()};
    for (const Vec3& p : surface.points) {
        flat.push_back({p[0] * u[0] + p[1] * u[1] + p[2] * u[2],
                        p[0] * v[0] + p[1] * v[1] + p[2] * v[2]});
        for (int k = 0; k < 2; ++k) {
            lo[k] = std::min(lo[k], flat.back()[static_cast<std::size_t>(k)]);
            hi[k] = std::max(hi[k], flat.back()[static_cast<std::size_t>(k)]);
        }
    }
    const double longer = std::max(hi[0] - lo[0], hi[1] - lo[1]);
    if (!(longer > 0.0)) {
        return 0.0;
    }
    const double step = longer / 2048.0;
    const auto cells = [step](double from, double to) {
        return static_cast<long>(std::ceil((to - from) / step - 1.0e-9));
    };
    const long nx = std::max(cells(lo[0], hi[0]), 1L);
    const long ny = std::max(cells(lo[1], hi[1]), 1L);
    std::vector<char> shaded(static_cast<std::size_t>(nx * ny), 0);
    for (const auto& t : surface.triangles) {
        const auto& a = flat[static_cast<std::size_t>(t[0])];
        const auto& b = flat[static_cast<std::size_t>(t[1])];
        const auto& c = flat[static_cast<std::size_t>(t[2])];
        const double twice = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]);
        if (twice == 0.0) {
            continue;  // seen edge on
        }
        const double turn = twice > 0.0 ? 1.0 : -1.0;
        // the points of the grid, the middles of its squares, the triangle
        // holds: those on its edge too, so that two that share one leave none out
        const auto first = [step](double at, double from) {
            return static_cast<long>(std::ceil((at - from) / step - 0.5 - 1.0e-9));
        };
        const auto last = [step](double at, double from) {
            return static_cast<long>(std::floor((at - from) / step - 0.5 + 1.0e-9));
        };
        const long i0 = std::max(first(std::min({a[0], b[0], c[0]}), lo[0]), 0L);
        const long i1 = std::min(last(std::max({a[0], b[0], c[0]}), lo[0]), nx - 1);
        const long j0 = std::max(first(std::min({a[1], b[1], c[1]}), lo[1]), 0L);
        const long j1 = std::min(last(std::max({a[1], b[1], c[1]}), lo[1]), ny - 1);
        const double slack = 1.0e-9 * step * step;
        for (long j = j0; j <= j1; ++j) {
            const double y = lo[1] + (static_cast<double>(j) + 0.5) * step;
            for (long i = i0; i <= i1; ++i) {
                const double x = lo[0] + (static_cast<double>(i) + 0.5) * step;
                const auto side = [x, y, turn](const std::array<double, 2>& p,
                                               const std::array<double, 2>& q) {
                    return turn * ((q[0] - p[0]) * (y - p[1]) - (q[1] - p[1]) * (x - p[0]));
                };
                if (side(a, b) >= -slack && side(b, c) >= -slack && side(c, a) >= -slack) {
                    shaded[static_cast<std::size_t>(j * nx + i)] = 1;
                }
            }
        }
    }
    const auto count = std::count(shaded.begin(), shaded.end(), 1);
    return static_cast<double>(count) * step * step;
}

double Fluid::Solver::volumeOf(const Surface& surface)
{
    // a sixth of each triangle's box product with the origin, summed
    double six = 0.0;
    for (const auto& t : surface.triangles) {
        const Vec3& a = surface.points[static_cast<std::size_t>(t[0])];
        const Vec3& b = surface.points[static_cast<std::size_t>(t[1])];
        const Vec3& c = surface.points[static_cast<std::size_t>(t[2])];
        six += a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0]);
    }
    return six / 6.0;
}

std::vector<double> Fluid::Solver::patchAreas(const Surface& surface, std::size_t count)
{
    std::vector<double> areas(count, 0.0);
    for (std::size_t i = 0; i < surface.triangles.size(); ++i) {
        const std::size_t patch =
            i < surface.patches.size() ? static_cast<std::size_t>(surface.patches[i]) : 0;
        if (patch >= count) {
            continue;
        }
        const auto& t = surface.triangles[i];
        const Vec3& a = surface.points[static_cast<std::size_t>(t[0])];
        const Vec3& b = surface.points[static_cast<std::size_t>(t[1])];
        const Vec3& c = surface.points[static_cast<std::size_t>(t[2])];
        const Vec3 u {b[0] - a[0], b[1] - a[1], b[2] - a[2]};
        const Vec3 v {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
        const Vec3 n {u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]};
        areas[patch] += 0.5 * std::sqrt(n[0] * n[0] + n[1] * n[1] + n[2] * n[2]);
    }
    return areas;
}

bool Fluid::Solver::anyDriven(const Model& model)
{
    return std::ranges::any_of(model.walls, [](const Wall& wall) {
        return wall.motion == WallMotion::Driven;
    });
}

std::vector<std::size_t> Fluid::Solver::freeWalls(const Model& model)
{
    std::vector<std::size_t> found;
    for (std::size_t i = 0; i < model.walls.size(); ++i) {
        if (model.walls[i].motion == WallMotion::Free
            || model.walls[i].motion == WallMotion::Driven) {
            found.push_back(i);
        }
    }
    return found;
}

bool Fluid::Solver::liquidOf(const Model& model, Material& liquid)
{
    if (!model.fluids.empty()) {
        liquid = model.fluids.front().material;
        return true;
    }
    if (!model.inlets.empty()) {
        liquid = model.inlets.front().material;
        return true;
    }
    if (!model.movingWalls.empty()) {
        liquid = model.movingWalls.front().material;
        return true;
    }
    if (!model.turningRegions.empty()) {
        liquid = model.turningRegions.front().material;
        return true;
    }
    if (model.buoyancy) {
        liquid = model.filling;
        return true;
    }
    return false;
}

bool Fluid::Solver::inRegion(const TurningRegion& region, const Vec3& point)
{
    const Vec3 along {region.to[0] - region.from[0],
                      region.to[1] - region.from[1],
                      region.to[2] - region.from[2]};
    const Vec3 out {point[0] - region.from[0], point[1] - region.from[1], point[2] - region.from[2]};
    const double length2 = along[0] * along[0] + along[1] * along[1] + along[2] * along[2];
    if (!(length2 > 0.0)) {
        return false;
    }
    const double share = (out[0] * along[0] + out[1] * along[1] + out[2] * along[2]) / length2;
    if (share < 0.0 || share > 1.0) {
        return false;
    }
    double off2 = 0.0;
    for (int i = 0; i < 3; ++i) {
        const double d = out[i] - share * along[i];
        off2 += d * d;
    }
    return off2 <= region.radius * region.radius;
}

bool Fluid::Solver::faceOf(const Inlet& inlet, double& area, Vec3& middle, double& slant)
{
    area = 0.0;
    slant = 0.0;
    middle = {0.0, 0.0, 0.0};
    const Vec3& n = inlet.direction;
    for (const auto& t : inlet.surface.triangles) {
        const Vec3& a = inlet.surface.points[static_cast<std::size_t>(t[0])];
        const Vec3& b = inlet.surface.points[static_cast<std::size_t>(t[1])];
        const Vec3& c = inlet.surface.points[static_cast<std::size_t>(t[2])];
        const Vec3 ab {b[0] - a[0], b[1] - a[1], b[2] - a[2]};
        const Vec3 ac {c[0] - a[0], c[1] - a[1], c[2] - a[2]};
        const Vec3 twice {ab[1] * ac[2] - ab[2] * ac[1],
                          ab[2] * ac[0] - ab[0] * ac[2],
                          ab[0] * ac[1] - ab[1] * ac[0]};
        const double size = std::sqrt(twice[0] * twice[0] + twice[1] * twice[1]
                                      + twice[2] * twice[2]);
        if (!(size > 0.0)) {
            continue;
        }
        const double along = (twice[0] * n[0] + twice[1] * n[1] + twice[2] * n[2]) / size;
        slant = std::max(slant, std::sqrt(std::max(0.0, 1.0 - along * along)));
        for (std::size_t k = 0; k < 3; ++k) {
            middle[k] += 0.5 * size * (a[k] + b[k] + c[k]) / 3.0;
        }
        area += 0.5 * size;
    }
    if (!(area > 0.0)) {
        return false;
    }
    for (double& v : middle) {
        v /= area;
    }
    return true;
}

bool Fluid::Solver::boxOf(const Surface& surface, Vec3& min, Vec3& max)
{
    if (surface.points.empty()) {
        return false;
    }
    min = max = surface.points.front();
    for (const auto& p : surface.points) {
        for (std::size_t i = 0; i < 3; ++i) {
            min[i] = std::min(min[i], p[i]);
            max[i] = std::max(max[i], p[i]);
        }
    }
    return true;
}

bool Fluid::Solver::inside(const Surface& surface, const Vec3& point)
{
    Vec3 min;
    Vec3 max;
    if (!boxOf(surface, min, max)) {
        return false;
    }
    const auto at = crossings(surface, point[0], point[1], hairOf(min, max));
    const auto above = std::ranges::count_if(at, [&](double z) {
        return z > point[2];
    });
    return above % 2 == 1;
}

std::vector<Vec3> Fluid::Solver::sampled(const Surface& surface, double spacing)
{
    std::vector<Vec3> points;
    Vec3 min;
    Vec3 max;
    if (spacing <= 0.0 || !boxOf(surface, min, max)) {
        return points;
    }
    const double hair = hairOf(min, max);
    auto count = [&](std::size_t i) {
        return static_cast<long>(std::floor((max[i] - min[i]) / spacing + 0.5 + 1.0e-9));
    };
    const long nx = count(0);
    const long ny = count(1);
    for (long ix = 0; ix < nx; ++ix) {
        const double x = min[0] + (static_cast<double>(ix) + 0.5) * spacing;
        for (long iy = 0; iy < ny; ++iy) {
            const double y = min[1] + (static_cast<double>(iy) + 0.5) * spacing;
            const auto at = crossings(surface, x, y, hair);
            // inside between each pair of crossings, going up
            for (std::size_t k = 0; k + 1 < at.size(); k += 2) {
                const long from = static_cast<long>(
                    std::ceil((at[k] - min[2]) / spacing - 0.5 - 1.0e-9));
                const long to = static_cast<long>(
                    std::floor((at[k + 1] - min[2]) / spacing - 0.5 + 1.0e-9));
                for (long iz = std::max(from, 0L); iz <= to; ++iz) {
                    const double z = min[2] + (static_cast<double>(iz) + 0.5) * spacing;
                    if (z > at[k] && z < at[k + 1]) {
                        points.push_back({x, y, z});
                    }
                }
            }
        }
    }
    return points;
}

double Fluid::Solver::cycleChange(const std::vector<double>& values, double scale)
{
    const std::size_t count = values.size();
    if (count < cycleSamples || !(scale > 0.0)) {
        return -1.0;
    }
    const auto eighth = static_cast<std::ptrdiff_t>(count / 8);
    const auto last = std::minmax_element(values.end() - eighth, values.end());
    const auto before = std::minmax_element(values.end() - 2 * eighth, values.end() - eighth);
    return std::max(std::abs(*last.second - *before.second),
                    std::abs(*last.first - *before.first))
        / scale;
}

std::vector<double> Fluid::Solver::cycleChanges(const std::vector<std::vector<double>>& series,
                                                const std::vector<int>& kinds)
{
    std::map<int, double> scales;
    for (std::size_t j = 0; j < series.size(); ++j) {
        double& scale = scales[j < kinds.size() ? kinds[j] : 0];
        for (std::size_t i = series[j].size() / 2; i < series[j].size(); ++i) {
            scale = std::max(scale, std::abs(series[j][i]));
        }
    }
    std::vector<double> changes;
    for (std::size_t j = 0; j < series.size(); ++j) {
        changes.push_back(cycleChange(series[j], scales[j < kinds.size() ? kinds[j] : 0]));
    }
    return changes;
}
