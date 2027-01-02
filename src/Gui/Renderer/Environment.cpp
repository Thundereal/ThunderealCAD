/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com>*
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

#include <algorithm>
#include <chrono>
#include <cmath>
#include <functional>
#include <memory>
#include <system_error>
#include <thread>
#include <utility>
#include <vector>

#include "Environment.h"
#include "Simd4.h"

namespace Render {

namespace {
constexpr float kPi = 3.14159265358979323846f;
}

float srgbToLinear(float c)
{
    return c <= 0.04045f ? c / 12.92f
                         : std::pow((c + 0.055f) / 1.055f, 2.4f);
}

void sampleEnvImage(const TextureImage &img, const float d[3], float out[3], bool managed)
{
    float u, v;
    if (img.width >= img.height * 3 / 2) {
        // Equirectangular: azimuth around Z, elevation from Z.
        //
        // MINUS the azimuth, which is the convention every other tool
        // that reads one of these files uses -- Cycles' kernel spells
        // it direction_to_equirectangular, u = 0.5 - atan2(y, x)/2pi,
        // and bakeEnvironment in CyclesScene.cpp already documents
        // that layout because it writes one. A plus here reads the
        // picture MIRRORED: the background faces the wrong way and so
        // does every reflection in it. It went unseen because this is
        // the single sampler behind BOTH engines -- the raster builds
        // its cubemap through it and the path tracer bakes its equirect
        // through it -- so the two agreed with each other while both
        // disagreed with the world. Measured against Blender on the
        // chess set: mean absolute error 45.9 bytes as it was, 4.4 with
        // the environment mirrored back (fcad-probes/blender_chess.py).
        u = 0.5f - std::atan2(d[1], d[0]) / (2.0f * kPi);
        v = std::acos(std::clamp(d[2], -1.0f, 1.0f)) / kPi;
    }
    else {
        // Sphere map: the classic m = 2*sqrt(dx^2+dy^2+(dz+1)^2)
        // parametrization with the view axis along -Y (the front
        // view), so the image center faces the default camera.
        float rx = d[0], ry = d[2], rz = -d[1];
        float m = 2.0f * std::sqrt(rx*rx + ry*ry + (rz + 1.0f)
                                   * (rz + 1.0f));
        if (m < 1e-6f)
            m = 1e-6f;
        u = rx / m + 0.5f;
        v = 1.0f - (ry / m + 0.5f);
    }
    // Wrap horizontally (a panorama seam is continuous), clamp
    // vertically (poles).
    u -= std::floor(u);
    v = std::clamp(v, 0.0f, 1.0f);
    // Rows are bottom-up like GL, v runs top-down.
    float fx = u * img.width - 0.5f;
    float fy = (1.0f - v) * img.height - 0.5f;
    int x0 = int(std::floor(fx)), y0 = int(std::floor(fy));
    float tx = fx - x0, ty = fy - y0;
    const int nc = img.numComponents;
    // An HDR picture is already linear radiance, and may be far
    // brighter than one -- a sun is thousands. It is neither decoded
    // below nor clamped here; that headroom is the entire reason to
    // load one.
    const bool hdr = img.sample == Render::TextureImage::F32;
    auto texel = [&](int x, int y, float c[3]) {
        x = ((x % img.width) + img.width) % img.width;
        y = std::clamp(y, 0, img.height - 1);
        const size_t base = (size_t(y) * img.width + x) * nc;
        if (nc >= 3) {
            c[0] = img.component(base);
            c[1] = img.component(base + 1);
            c[2] = img.component(base + 2);
        }
        else {
            c[0] = c[1] = c[2] = img.component(base);
        }
    };
    float c00[3], c10[3], c01[3], c11[3];
    texel(x0, y0, c00);
    texel(x0 + 1, y0, c10);
    texel(x0, y0 + 1, c01);
    texel(x0 + 1, y0 + 1, c11);
    for (int i = 0; i < 3; ++i) {
        float a = c00[i] + (c10[i] - c00[i]) * tx;
        float b = c01[i] + (c11[i] - c01[i]) * tx;
        // The shading math is linear and an 8-bit photo is gamma
        // encoded, so the photo is decoded here either way. WHICH
        // decode follows the pipeline: a colour-managed frame owes the
        // exact inverse of what it encodes on the way out, so that an
        // environment drawn as the visible background comes back out of
        // the round trip as the photo it was. Unmanaged, the squaring
        // this always used stays -- it is what those frames were drawn
        // with, and nothing re-encodes them.
        float lin = a + (b - a) * ty;
        out[i] = hdr ? lin
                     : (managed ? srgbToLinear(lin) : lin * lin);
    }
}

namespace {

/// A rectangular source in (azimuth, elevation), with a soft edge.
///
/// Rectangular and not a cosine lobe on purpose: the lobes this file
/// used to be built from have no edges anywhere, and an edge is the
/// whole difference between a reflection that reads as a light and one
/// that reads as a gradient. `soft` is the fraction of the half-width
/// spent on the falloff, so the rest is a flat core the way a real
/// diffuser is.
float envBox(float az, float el, float azDeg, float elDeg,
             float halfAzDeg, float halfElDeg, float soft)
{
    const float kDeg = 3.14159265358979323846f / 180.0f;
    float da = az - azDeg * kDeg;
    while (da > 3.14159265358979323846f) da -= 2.0f * 3.14159265358979323846f;
    while (da < -3.14159265358979323846f) da += 2.0f * 3.14159265358979323846f;
    float u = std::fabs(da) / (halfAzDeg * kDeg);
    float v = std::fabs(el - elDeg * kDeg) / (halfElDeg * kDeg);
    float m = std::max(u, v);
    if (m >= 1.0f)
        return 0.0f;
    return std::min(1.0f, (1.0f - m) / soft);
}

struct EnvBox {
    float az, el, halfAz, halfEl, radiance, soft, color[3];
};

void envAddBoxes(float az, float el, const EnvBox *boxes, int count,
                 float out[3])
{
    for (int b = 0; b < count; ++b) {
        const EnvBox &s = boxes[b];
        float w = envBox(az, el, s.az, s.el, s.halfAz, s.halfEl, s.soft)
            * s.radiance;
        if (w <= 0.0f)
            continue;
        for (int i = 0; i < 3; ++i)
            out[i] += s.color[i] * w;
    }
}

/// Darken a thin band at the horizon. A horizon LINE is the cheapest
/// cue there is that a reflection is of a place rather than of a ramp.
void envHorizon(float el, float halfDeg, float amount, float out[3])
{
    const float kDeg = 3.14159265358979323846f / 180.0f;
    if (std::fabs(el) >= halfDeg * kDeg)
        return;
    for (int i = 0; i < 3; ++i)
        out[i] *= amount;
}

/// A step from 0 at \a from to 1 at \a to without a corner at either end
float envStep(float from, float to, float x)
{
    const float t = std::clamp((x - from) / (to - from), 0.0f, 1.0f);
    return t * t * (3.0f - 2.0f * t);
}

/// Degrees from one azimuth to another the short way round, 0..180
float envApart(float a, float b)
{
    const float d = std::fabs(std::fmod(a - b, 360.0f));
    return d > 180.0f ? 360.0f - d : d;
}

/// What stands behind the model is painted: \a level is the sRGB level
/// (0..255) the eye gets at the room's own \a strength, the intensity
/// Realistic draws it with. Laid over \a out by \a cover.
void envPaint(const float (&level)[3], float strength, float cover, float out[3])
{
    for (int i = 0; i < 3; ++i)
        out[i] += (srgbToLinear(level[i] / 255.0f) / strength - out[i]) * cover;
}

/// Light and dark panels to the sides below the horizon, as the Studio has
/// them for upright parts to mirror; \a amount 1 would be as strong as there
float envPanels(float az, float amount)
{
    return 1.0f + amount * (1.4f - 1.7f * std::sin(az) + 0.9f * std::cos(2.0f * (az - 2.27f)));
}

void envScale(float factor, float out[3])
{
    for (int i = 0; i < 3; ++i)
        out[i] *= factor;
}

void envSet(float r, float g, float b, float out[3])
{
    out[0] = r;
    out[1] = g;
    out[2] = b;
}

/// The rooms Realistic offers beside the Studio (1720), as the parts mirror
/// them. Each integrates to the 0.670 the Studio does. False for another.
bool envRoomMirrored(int preset, float az, float el, float out[3])
{
    const float kDeg = 3.14159265358979323846f / 180.0f;
    const float a = az / kDeg, e = el / kDeg, t = e / 90.0f;
    switch (preset) {
    case EnvPhotoStudio: {
        // In the manner of a photographer's: a white curved wall runs into a
        // white floor on one side, the other has dark walls, the ceiling is
        // dark, and two round lamps and two slanted boxes stand about. Metal
        // has a light and a dark side in it and small bright lamps.
        const float off = envApart(a, 97.0f);
        float k = 0.84f - 0.795f * envStep(58.0f, 78.0f, off);
        k = std::max(k, 0.34f * (1.0f - envStep(10.0f, 24.0f, envApart(a, -168.0f))));
        float floor = 0.84f - 0.70f * envStep(50.0f, 110.0f, off);
        floor += (0.70f - floor) * envStep(28.0f, 78.0f, -e);
        k += (floor - k) * envStep(14.0f, 26.0f, -e);
        k += (0.05f - k) * envStep(28.0f, 38.0f, e);
        envSet(0.975f * k, k, 1.09f * k, out);
        static const EnvBox lamps[4] = {
            {-131.0f, 16.0f, 16.0f, 15.0f, 11.4f, 0.12f, {0.94f, 1.00f, 1.06f}},
            {-54.0f, 18.0f, 9.5f, 9.0f, 36.0f, 0.12f, {0.96f, 0.95f, 1.09f}},
            {10.0f, 17.0f, 6.0f, 14.0f, 7.6f, 0.12f, {0.96f, 0.98f, 1.06f}},
            {180.0f, 13.0f, 7.0f, 12.0f, 9.4f, 0.12f, {0.90f, 0.95f, 1.14f}},
        };
        envAddBoxes(az, el, lamps, 4, out);
        envScale(0.72072f, out);
        return true;
    }
    case EnvLightTent: {
        // White cloth all round, a little lighter and darker by turns or an
        // upright part would have no sides, and light through the top.
        const float cloth = 0.696f - 0.304f * std::cos((2.0f * a - 50.0f) * kDeg)
            + 0.22f * std::cos((a + 110.0f) * kDeg);
        envSet(0.86f, 0.86f, 0.866f, out);
        if (e >= 0.0f) {
            for (int i = 0; i < 3; ++i)
                out[i] += 0.18f * t;
            envScale(cloth + (1.0f - cloth) * envStep(0.25f, 0.7f, t), out);
            const float up = std::sin(el);
            for (int i = 0; i < 3; ++i)
                out[i] += 1.5f * up * up * up;
        }
        else {
            envScale(cloth, out);
        }
        envScale(0.77922f, out);
        return true;
    }
    case EnvOvercast: {
        if (e >= 0.0f) {
            const float k = 0.42f + 2.1f * std::pow(std::sin(el), 1.5f);
            envSet(k, 1.02f * k, 1.07f * k, out);
        }
        else {
            envSet(0.27f, 0.276f, 0.284f, out);
            envScale(envPanels(az, 0.45f), out);
        }
        envScale(0.76923f, out);
        return true;
    }
    case EnvInterior: {
        // Two windows across from each other, a lamp and a light ceiling
        if (e >= 0.0f) {
            const float ceiling = envStep(40.0f, 55.0f, e);
            envSet(0.34f + 0.28f * ceiling, 0.305f + 0.25f * ceiling, 0.265f + 0.20f * ceiling, out);
        }
        else {
            envSet(0.215f, 0.185f, 0.16f, out);
            envScale(envPanels(az, 0.6f), out);
        }
        static const EnvBox lights[3] = {
            {-105.0f, 26.0f, 20.0f, 20.0f, 8.0f, 0.20f, {0.90f, 0.95f, 1.00f}},
            {62.0f, 22.0f, 12.0f, 18.0f, 4.0f, 0.20f, {0.90f, 0.95f, 1.00f}},
            {131.0f, 24.0f, 6.0f, 6.0f, 8.0f, 0.90f, {1.00f, 0.82f, 0.58f}},
        };
        envAddBoxes(az, el, lights, 3, out);
        envScale(1.05263f, out);
        return true;
    }
    case EnvSunset: {
        float toSun = 0.5f * (1.0f + std::cos((a - 25.0f) * kDeg));
        toSun *= toSun;
        if (e >= 0.0f) {
            const float glow = toSun * (1.0f - t) * (1.0f - t);
            envSet(0.62f - 0.12f * t + 1.00f * glow,
                   0.56f - 0.02f * t + 0.62f * glow,
                   0.58f + 0.08f * t + 0.32f * glow, out);
        }
        else {
            envSet(0.27f + 0.70f * toSun,
                   0.30f + 0.40f * toSun,
                   0.345f + 0.17f * toSun, out);
        }
        static const EnvBox sun =
            {25.0f, 14.0f, 7.0f, 6.0f, 60.0f, 0.5f, {1.00f, 0.66f, 0.36f}};
        envAddBoxes(az, el, &sun, 1, out);
        return true;
    }
    default:
        return false;
    }
}

/// The same rooms as they stand behind the model: even ground and calm walls,
/// clear of a grey part, and none of the lamps. False for another.
bool envRoomSeen(int preset, float az, float el, float out[3])
{
    const float kDeg = 3.14159265358979323846f / 180.0f;
    const float a = az / kDeg, e = el / kDeg;
    envSet(0.0f, 0.0f, 0.0f, out);
    switch (preset) {
    case EnvPhotoStudio:
        envPaint({196, 198, 206}, 1.11f, 1.0f, out);
        envPaint({209, 211, 219}, 1.11f, envStep(-22.0f, 12.0f, e), out);
        envPaint({176, 178, 187}, 1.11f, envStep(28.0f, 75.0f, e), out);
        return true;
    case EnvLightTent:
        envPaint({196, 196, 197}, 0.77f, 1.0f, out);
        envPaint({204, 204, 205}, 0.77f, envStep(-20.0f, 10.0f, e), out);
        envPaint({222, 222, 223}, 0.77f, envStep(10.0f, 60.0f, e), out);
        return true;
    case EnvOvercast:
        envPaint({146, 148, 150}, 0.78f, 1.0f, out);
        envPaint({176, 179, 183}, 0.78f, envStep(-14.0f, 4.0f, e), out);
        envPaint({200, 204, 210}, 0.78f, envStep(4.0f, 45.0f, e), out);
        return true;
    case EnvInterior:
        envPaint({170, 162, 152}, 0.57f, 1.0f, out);
        envPaint({198, 190, 179}, 0.57f, envStep(-4.0f, 2.0f, e), out);
        // a cupboard and a picture on the wall, the lamp and the windows
        envPaint({150, 139, 127}, 0.57f, envBox(az, el, 108.0f, 10.0f, 11.0f, 17.0f, 0.25f), out);
        envPaint({150, 139, 127}, 0.57f, 0.8f * envBox(az, el, 150.0f, 6.0f, 20.0f, 9.0f, 0.25f), out);
        envPaint({236, 214, 180}, 0.57f, envBox(az, el, 131.0f, 24.0f, 6.0f, 6.0f, 0.9f), out);
        envPaint({226, 234, 242}, 0.57f, envBox(az, el, -105.0f, 24.0f, 20.0f, 20.0f, 0.2f), out);
        envPaint({226, 234, 242}, 0.57f, envBox(az, el, 62.0f, 22.0f, 12.0f, 18.0f, 0.2f), out);
        envPaint({206, 199, 187}, 0.57f, envStep(42.0f, 52.0f, e), out);
        return true;
    case EnvSunset: {
        const float toSun = 0.5f * (1.0f + std::cos((a - 25.0f) * kDeg));
        const float sky = envStep(-5.0f, 3.0f, e);
        envPaint({164, 151, 146}, 0.6f, 1.0f, out);
        envPaint({178, 156, 160}, 0.6f, sky, out);
        envPaint({248, 196, 142}, 0.6f, sky * toSun * toSun, out);
        envPaint({140, 146, 170}, 0.6f, envStep(6.0f, 32.0f, e), out);
        envPaint({92, 110, 146}, 0.6f, envStep(30.0f, 75.0f, e), out);
        return true;
    }
    default:
        return false;
    }
}

} // namespace

/// The preset, and the Studio with the light panels that stand about it and a
/// wider key light, only for the parts to mirror, when \a mirrored
static void procedural(int preset, const float d[3], float out[3], bool mirrored)
{
    // Every preset below is scaled so the sphere integrates to the same
    // mean radiance as Gradient, 0.565 in luminance. (The Studio's panels are
    // light added to that, 0.670 with them: scaled back, its soft boxes and
    // with them every highlight would be a fifth darker.) That is deliberate
    // and load bearing: it means choosing a preset changes contrast and
    // structure WITHOUT changing how bright the scene comes out, so the
    // exposure that suited one suits all five. The constants were
    // measured by integrating each shape over a uniform sphere; edit a
    // shape and its constant is stale.
    float z = std::clamp(d[2], -1.0f, 1.0f);
    float el = std::asin(z);
    float az = std::atan2(d[1], d[0]);
    float t = el / (3.14159265358979323846f * 0.5f);   // -1 nadir .. 1 zenith

    if (mirrored ? envRoomMirrored(preset, az, el, out) : envRoomSeen(preset, az, el, out))
        return;
    switch (preset) {
    case 1: {   // Gradient -- what this engine had before the others.
        // The ground stays fairly bright: metals reflect the lower
        // hemisphere over most of a model's side faces, and a dark
        // floor reads as black plastic in a CAD view.
        static const float ground[3] = {0.30f, 0.30f, 0.32f};
        static const float horizon[3] = {0.45f, 0.46f, 0.48f};
        static const float sky[3] = {0.60f, 0.66f, 0.76f};
        float g = std::sqrt(std::fabs(z));
        for (int i = 0; i < 3; ++i)
            out[i] = z < 0.0f ? horizon[i] + (ground[i] - horizon[i]) * g
                              : horizon[i] + (sky[i] - horizon[i]) * g;

        struct Lobe {
            float dir[3];       // not normalized
            float power;
            float intensity;
            float color[3];
        };
        static const Lobe lobes[3] = {
            {{0.45f, -0.35f, 0.82f}, 40.0f, 3.0f, {1.0f, 0.98f, 0.92f}},
            {{-0.75f, -0.25f, 0.35f}, 12.0f, 1.0f, {0.75f, 0.8f, 0.9f}},
            {{0.15f, 0.85f, 0.25f}, 25.0f, 1.5f, {0.9f, 0.93f, 1.0f}},
        };
        for (const auto &lobe : lobes) {
            float len = std::sqrt(lobe.dir[0]*lobe.dir[0]
                                  + lobe.dir[1]*lobe.dir[1]
                                  + lobe.dir[2]*lobe.dir[2]);
            float dot = (d[0]*lobe.dir[0] + d[1]*lobe.dir[1]
                         + d[2]*lobe.dir[2]) / len;
            if (dot <= 0.0f)
                continue;
            float s = std::pow(dot, lobe.power) * lobe.intensity;
            for (int i = 0; i < 3; ++i)
                out[i] += lobe.color[i] * s;
        }
        return;
    }
    case 2: {   // Overcast -- a bright dome, weighted to the zenith.
        if (t >= 0.0f) {
            // The sky is concentrated ABOVE rather than spread evenly,
            // and the reason is where the camera looks. Every preset
            // here carries the same mean radiance, so an even sky has
            // to be bright everywhere to reach it -- including the band
            // just over the horizon, which is exactly what fills the
            // frame behind a model. Plaster and the other near-white
            // appearances then have nothing to stand out against.
            //
            // CIE's standard overcast distribution puts the zenith at
            // three times the horizon; this goes further (about eight),
            // which is a stylised sky but a usable backdrop: the same
            // light arrives, from higher up.
            float k = 0.12f + 0.88f * std::pow(std::sin(el), 1.5f);
            // Enough cloud to break the field up. A flat backdrop reads
            // as a missing background, not as weather.
            k *= 1.0f + 0.10f * std::sin(3.0f * az + 2.0f * el)
                              * std::cos(2.0f * az);
            out[0] = 1.00f * k;
            out[1] = 1.03f * k;
            out[2] = 1.10f * k;
        }
        else {
            float g = -t;
            out[0] = out[1] = 0.11f - 0.05f * g;
            out[2] = 0.1122f - 0.05f * g;
        }
        envHorizon(el, 1.0f, 0.55f, out);
        for (int i = 0; i < 3; ++i)
            out[i] *= 1.96290f;
        return;
    }
    case 3: {   // Sunset -- a low warm sun, deep sky, the widest hue span.
        if (t >= 0.0f) {
            out[0] = 0.55f * (1.0f - t) + 0.05f * t;
            out[1] = 0.30f * (1.0f - t) + 0.07f * t;
            out[2] = 0.18f * (1.0f - t) + 0.20f * t;
        }
        else {
            float g = -t;
            out[0] = 0.14f - 0.09f * g;
            out[1] = 0.10f - 0.06f * g;
            out[2] = 0.09f - 0.05f * g;
        }
        static const EnvBox boxes[2] = {
            // The sun itself: small, hard edged and very bright, which
            // is what puts a specular on a curved surface.
            {25.0f, 4.0f, 5.0f, 4.0f, 90.0f, 0.5f, {1.00f, 0.62f, 0.30f}},
            // Its glow, wide and soft, doing the colour work.
            {25.0f, 10.0f, 40.0f, 22.0f, 1.2f, 1.0f, {1.00f, 0.55f, 0.28f}},
        };
        envAddBoxes(az, el, boxes, 2, out);
        for (int i = 0; i < 3; ++i)
            out[i] *= 2.21629f;
        return;
    }
    case 4: {   // Interior -- one window, a ceiling panel, close walls.
        if (t >= 0.0f) {
            out[0] = 0.20f + 0.06f * t;
            out[1] = 0.19f + 0.055f * t;
            out[2] = 0.175f + 0.05f * t;
        }
        else {
            float g = -t;
            out[0] = 0.14f - 0.05f * g;
            out[1] = 0.125f - 0.045f * g;
            out[2] = 0.105f - 0.04f * g;
        }
        envHorizon(el, 1.2f, 0.5f, out);
        // Piers: something with vertical structure for a mirror to show.
        float pier = 0.5f + 0.5f * std::cos(4.0f * az);
        for (int i = 0; i < 3; ++i)
            out[i] *= 0.78f + 0.22f * pier;
        static const EnvBox boxes[2] = {
            {-50.0f, 18.0f, 17.0f, 24.0f, 20.0f, 0.22f, {0.86f, 0.92f, 1.00f}},
            {120.0f, 62.0f, 22.0f, 8.0f, 6.0f, 0.40f, {1.00f, 0.96f, 0.88f}},
        };
        envAddBoxes(az, el, boxes, 2, out);
        for (int i = 0; i < 3; ++i)
            out[i] *= 0.80033f;
        return;
    }
    case 5: {   // Light tent -- a box of white panels, seams and all.
        // Bright in BOTH hemispheres, which is the point and what
        // separates it from every other preset here. A standing
        // cylinder's wall reflects the half of the sphere BELOW the
        // horizon, and in a studio or a room that half is floor and
        // therefore dark, so the wall of a machined billet goes dead
        // however the rest is lit.
        if (t >= 0.0f) {
            out[0] = 0.62f + 0.20f * t;
            out[1] = 0.63f + 0.20f * t;
            out[2] = 0.65f + 0.20f * t;
        }
        else {
            float g = -t;
            out[0] = out[1] = 0.72f - 0.10f * g;
            out[2] = 0.73f - 0.10f * g;
        }
        // Two lit panels and two dark ones, all the way round and at
        // every elevation. Brightness alone is not enough: a groove
        // tilts its normal, and a tilt that only swings the reflection
        // in AZIMUTH shows nothing unless there is something to swing
        // across. Below the horizon most of all -- that is where a
        // vertical groove on a vertical wall looks.
        //
        // TWO cycles, and a plain cosine rather than a narrow seam,
        // because of what the surface does to it. These are rough
        // metals: a roughness of 0.39 integrates a lobe tens of degrees
        // wide, and that lobe is a low-pass filter on the environment.
        // Narrow seams six to a turn measured a 1.43x swing in the
        // environment and 1.01x after the lobe -- gone. Two broad ones
        // survive at 1.90x, which is the whole difference between a
        // brushed wall that reads and one that does not.
        const float panel = 0.5f * (1.0f + std::cos(2.0f * az));
        for (int i = 0; i < 3; ++i)
            out[i] *= 1.0f - 0.75f * panel;
        // The top light, as a smooth power rather than a panel with an
        // edge: a tent diffuses its source, and nothing in here should
        // be sharp enough for a polished surface to clip on.
        const float up = std::max(0.0f, std::sin(el));
        const float lid = 2.0f * up * up * up;
        for (int i = 0; i < 3; ++i)
            out[i] += lid;
        for (int i = 0; i < 3; ++i)
            out[i] *= 0.82700f;
        return;
    }
    default: {  // 0 Studio -- softboxes on a dark surround.
        if (t >= 0.0f) {
            out[0] = 0.15f + 0.07f * t;
            out[1] = 0.155f + 0.075f * t;
            out[2] = 0.17f + 0.09f * t;
        }
        else {
            float g = 1.0f + t;
            out[0] = out[1] = 0.11f + 0.05f * g;
            out[2] = 0.115f + 0.05f * g;
            // An upright part's sides mirror what stands a little below the
            // horizon. With one dark grey all round there, metal is that grey
            // and nothing says it is metal: a photographer puts up panels, a
            // strong one and a weaker one to the side, and the dark between
            // them. Unequal, because the two sides of a box seen from a corner
            // mirror places across from each other: with equal panels both are
            // as light, and as light as the background is. In the first
            // isometric view the front has the strong one and the right side
            // the dark. Behind the model they would be bright patches, and are
            // not shown.
            if (mirrored) {
                const float panels = 2.4f - 1.7f * std::sin(az)
                    + 0.9f * std::cos(2.0f * (az - 2.27f));
                for (int i = 0; i < 3; ++i)
                    out[i] *= panels;
            }
        }
        envHorizon(el, 1.2f, 0.45f, out);
        // Key, fill, rim, and a wide strip overhead -- the rig a
        // product photograph is actually lit with.
        static const EnvBox key =
            {40.0f, 42.0f, 15.0f, 11.0f, 26.0f, 0.30f, {1.00f, 0.98f, 0.94f}};
        // The same light from farther round, for the parts to mirror: a flat
        // face of metal that looks into the key is a white sheet, whatever its
        // own brightness. Two thirds of the light from a box seven times the
        // size, and the third (0.5983 sin^3, over the sphere) from above.
        static const EnvBox wideKey =
            {40.0f, 42.0f, 40.0f, 26.0f, 2.807f, 0.30f, {1.00f, 0.98f, 0.94f}};
        static const EnvBox boxes[3] = {
            {-68.0f, 12.0f, 13.0f, 15.0f, 7.0f, 0.30f, {0.80f, 0.86f, 1.00f}},
            {150.0f, 28.0f, 8.0f, 7.0f, 15.0f, 0.30f, {1.00f, 0.96f, 0.90f}},
            {0.0f, 78.0f, 30.0f, 9.0f, 5.0f, 0.30f, {0.95f, 0.97f, 1.00f}},
        };
        envAddBoxes(az, el, mirrored ? &wideKey : &key, 1, out);
        envAddBoxes(az, el, boxes, 3, out);
        if (mirrored && z > 0.0f) {
            for (int i = 0; i < 3; ++i)
                out[i] += 0.5983f * z * z * z * wideKey.color[i];
        }
        for (int i = 0; i < 3; ++i)
            out[i] *= 1.06484f;
        return;
    }
    }
}

void envRadianceProcedural(int preset, const float d[3], float out[3])
{
    procedural(preset, d, out, true);
}

void envBackdropProcedural(int preset, const float d[3], float out[3])
{
    procedural(preset, d, out, false);
}

bool envBackdropDiffers(int preset)
{
    // the Studio, what is drawn as it for a number that names none, and the
    // rooms made with it in mind
    return preset < EnvGradient || preset > EnvLightTentEarlier;
}

void envBackdropRadiance(const PBRConfig &pbr, const float d[3], float out[3], bool managed)
{
    if (pbr.envImage && pbr.envImage->hasPixels())
        sampleEnvImage(*pbr.envImage, d, out, managed);
    else
        envBackdropProcedural(pbr.envPreset, d, out);
}

void envRadiance(const PBRConfig &pbr, const float d[3], float out[3], bool managed)
{
    // hasPixels, not the dimensions: a streamed image is named before
    // it is fetched, and the built-in preset is what stands in until it
    // lands (and after, if it never does).
    if (pbr.envImage && pbr.envImage->hasPixels()) {
        sampleEnvImage(*pbr.envImage, d, out, managed);
        return;
    }
    envRadianceProcedural(pbr.envPreset, d, out);
}

float envBlurAngle(float blur)
{
    blur = std::clamp(blur, 0.0f, 1.0f);
    if (blur <= 0.0f)
        return 0.0f;
    // 45 degrees at one, halved for every eighth of the slider below
    // it. Written from the wide end so the top of the range is the
    // stated number rather than whatever 256 doublings of a texel
    // happen to land on.
    return 0.25f * kPi * std::pow(2.0f, 8.0f * (blur - 1.0f));
}

namespace {

/// The face a direction lands on, and where on it.
int cubeFace(const float d[3], float &u, float &v)
{
    const float ax = std::fabs(d[0]), ay = std::fabs(d[1]), az = std::fabs(d[2]);
    if (ax >= ay && ax >= az) {
        u = (d[0] > 0.0f ? -d[2] : d[2]) / ax;
        v = -d[1] / ax;
        return d[0] > 0.0f ? 0 : 1;
    }
    if (ay >= az) {
        u = d[0] / ay;
        v = (d[1] > 0.0f ? d[2] : -d[2]) / ay;
        return d[1] > 0.0f ? 2 : 3;
    }
    u = (d[2] > 0.0f ? d[0] : -d[0]) / az;
    v = -d[1] / az;
    return d[2] > 0.0f ? 4 : 5;
}

/// The axes of a face: its middle, and the ways u and v grow.
struct CubeAxes
{
    float middle[3], u[3], v[3];
};

constexpr CubeAxes cubeAxes[6] = {
    {{1, 0, 0}, {0, 0, -1}, {0, -1, 0}},
    {{-1, 0, 0}, {0, 0, 1}, {0, -1, 0}},
    {{0, 1, 0}, {1, 0, 0}, {0, 0, 1}},
    {{0, -1, 0}, {1, 0, 0}, {0, 0, -1}},
    {{0, 0, 1}, {1, 0, 0}, {0, -1, 0}},
    {{0, 0, -1}, {-1, 0, 0}, {0, -1, 0}},
};

float dot3(const float a[3], const float b[3])
{
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
}

/// The texels of a row (or column) of \a size that a cone touches: \a along
/// and \a ahead are its axis against the row's way and the face's middle.
bool coneRange(float along, float ahead, float sinReach, int size, int &first, int &last)
{
    first = 0;
    last = size - 1;
    const float rest = along * along + ahead * ahead - sinReach * sinReach;
    if (rest <= 0.0f)
        return true;
    // Before the face and not reaching past its horizon, as nearly always:
    // the tangents of the two ends without an angle.
    const float side = std::sqrt(rest);
    const float lowAhead = ahead * side + along * sinReach;
    const float highAhead = ahead * side - along * sinReach;
    if (ahead > 0.0f && lowAhead > 0.0f && highAhead > 0.0f) {
        const float low = (along * side - ahead * sinReach) / lowAhead;
        const float high = (along * side + ahead * sinReach) / highAhead;
        if (low >= 1.0f || high <= -1.0f)
            return false;
        first = std::max(0, int((std::max(low, -1.0f) * 0.5f + 0.5f) * float(size)));
        last = std::min(size - 1, int((std::min(high, 1.0f) * 0.5f + 0.5f) * float(size)));
        return true;
    }
    const float length = std::sqrt(along * along + ahead * ahead);
    const float middle = std::atan2(along, ahead);
    const float half = std::asin(sinReach / length);
    const float low = std::max(middle - half, -0.25f * kPi);
    const float high = std::min(middle + half, 0.25f * kPi);
    if (low >= high)
        return false;
    first = std::max(0, int((std::tan(low) * 0.5f + 0.5f) * size));
    last = std::min(size - 1, int((std::tan(high) * 0.5f + 0.5f) * size));
    return true;
}

/// How many of its own texels the Gaussian of a finished cube is wide, at
/// least: what a B-spline shows without the texels showing too.
constexpr float leastTexels = 1.8f;
/// The same for a cube that only feeds the next one.
constexpr float levelTexels = 0.7f;
/// The sharpest Gaussian there is, in the finest cube's texels: read
/// through a spline that is as sharp as they can be shown.
constexpr float sharpestTexels = 0.9f;
/// What a cubic B-spline softens by itself, in texels.
constexpr float splineTexels = 0.57735f;
/// What the mean over a texel is as a Gaussian, in texels.
constexpr float boxTexels = 0.28868f;

/// The mean angle from a texel to the next, in radians.
float texelAngle(int size)
{
    return 0.5f * kPi / float(size);
}

}  // namespace

void EnvBackdrop::cubeDir(int face, float u, float v, float d[3])
{
    const CubeAxes &axes = cubeAxes[face];
    const float scale = 1.0f / std::sqrt(1.0f + u * u + v * v);
    for (int i = 0; i < 3; ++i)
        d[i] = (axes.middle[i] + u * axes.u[i] + v * axes.v[i]) * scale;
}

float EnvBackdrop::width(float blur)
{
    const float aperture = 0.5f * envBlurAngle(blur);
    const float least = sharpestTexels * texelAngle(Finest);
    return std::sqrt(aperture * aperture + least * least);
}

EnvBackdrop::EnvBackdrop(Radiance radianceOf, int finestSize)
    : radiance(std::move(radianceOf))
    , finest(finestSize)
{
    // The source is a good deal finer than the sharpest cube made of it, which
    // then is a mean of several texels wherever it stands between them.
    levels.resize(1);
    levels.front().cube.size = 2 * finest;
    levels.front().sigma = boxTexels * texelAngle(2 * finest);
    for (int size : {256, 192, 128, 96, 64, 48, 32, 24, 16, 12, 8}) {
        if (size > finest)
            continue;
        levels.emplace_back();
        levels.back().cube.size = size;
        levels.back().sigma = levelTexels * texelAngle(size);
    }
}

void EnvBackdrop::addSource()
{
    Level &source = levels.front();
    source.cube.resize(2 * finest);
    centres.resize(finest);

    // First one direction in each four texels.
    stages.push_back({6 * finest, [this](int line) {
        const int face = line / finest, y = line % finest;
        for (int x = 0; x < finest; ++x) {
            float d[3];
            cubeDir(face, 2.0f * (float(x) + 0.5f) / float(finest) - 1.0f,
                    2.0f * (float(y) + 0.5f) / float(finest) - 1.0f, d);
            Texel &t = centres.at(face, x, y);
            radiance(d, t.c);
            t.c[3] = 1.0f;
        }
    }, {}});

    // Then the texels: between those where they change slowly; each by itself
    // where they do not; and as the mean of many directions where there is an
    // edge among them, so that the edge of a light is where it is, and not in
    // steps of a texel.
    stages.push_back({6 * finest, [this, &source](int line) {
        const int face = line / finest, y = line % finest;
        auto centre = [&](int x, int dy) -> const Texel & {
            return centres.at(face, std::clamp(x, 0, finest - 1), std::clamp(dy, 0, finest - 1));
        };
        for (int x = 0; x < finest; ++x) {
            float least = 0.0f, most = 0.0f;
            for (int k = 0; k < 9; ++k) {
                const float *c = centre(x + k % 3 - 1, y + k / 3 - 1).c;
                const float sum = c[0] + c[1] + c[2];
                least = k ? std::min(least, sum) : sum;
                most = k ? std::max(most, sum) : sum;
            }
            const int raster = most > 1.25f * least ? 5 : most > 1.05f * least ? 1 : 0;
            for (int part = 0; part < 4; ++part) {
                const int px = 2 * x + (part & 1), py = 2 * y + (part >> 1);
                Texel &t = source.cube.at(face, px, py);
                t = {{0.0f, 0.0f, 0.0f, 1.0f}};
                if (!raster) {
                    const int sx = part & 1 ? 1 : -1, sy = part >> 1 ? 1 : -1;
                    const float *a = centre(x, y).c, *b = centre(x + sx, y).c;
                    const float *c = centre(x, y + sy).c, *e = centre(x + sx, y + sy).c;
                    for (int i = 0; i < 3; ++i)
                        t.c[i] = (9.0f * a[i] + 3.0f * (b[i] + c[i]) + e[i]) / 16.0f;
                    continue;
                }
                for (int k = 0; k < raster * raster; ++k) {
                    const float ix = (float(k % raster) + 0.5f) / float(raster);
                    const float iy = (float(k / raster) + 0.5f) / float(raster);
                    float d[3], c[3];
                    cubeDir(face, (float(px) + ix) / float(finest) - 1.0f,
                            (float(py) + iy) / float(finest) - 1.0f, d);
                    radiance(d, c);
                    for (int i = 0; i < 3; ++i)
                        t.c[i] += c[i] / float(raster * raster);
                }
            }
        }
    }, [this, &source] {
        source.made = true;
        centres = {};
    }});
}

/// Of a Gaussian of the variance \a rest round \a d, leave out what the spline
/// over the texels of \a face softens by itself, \a texel for one that is
/// looked at square on from there. What is left is wider one way than the
/// other: \a rest is then its variance the wider way, \a across the narrower
/// way, and \a narrower what that takes off the sum's weights.
static void leaveToSpline(int face, const float d[3], float texel, float least, float &rest,
                          float across[3], float &narrower)
{
    // Along the texel's two sides, as seen from the middle.
    const CubeAxes &axes = cubeAxes[face];
    const float du = dot3(d, axes.u), dv = dot3(d, axes.v);
    float a[3], b[3];
    for (int i = 0; i < 3; ++i) {
        a[i] = texel * (axes.u[i] - du * d[i]);
        b[i] = texel * (axes.v[i] - dv * d[i]);
    }
    const float aa = dot3(a, a), ab = dot3(a, b), bb = dot3(b, b);
    const float mean = 0.5f * (aa + bb), half = 0.5f * (aa - bb);
    const float apart = std::sqrt(half * half + ab * ab);
    const float wide = std::max(rest - (mean - apart), least);
    const float narrow = std::max(rest - (mean + apart), least);
    rest = wide;
    // The long way of the two: the larger one of two equal ways to write it.
    const float x = half >= 0.0f ? half + apart : ab;
    const float y = half >= 0.0f ? ab : apart - half;
    for (int i = 0; i < 3; ++i)
        across[i] = x * a[i] + y * b[i];
    const float length = std::sqrt(dot3(across, across));
    if (!(length > 1.0e-6f * texel * texel * texel)) {
        across[0] = across[1] = across[2] = 0.0f;
        return;
    }
    for (int i = 0; i < 3; ++i)
        across[i] /= length;
    narrower = 1.0f / std::min(20.0f * narrow, 1.9f) - 1.0f / std::min(20.0f * wide, 1.9f);
}

void EnvBackdrop::addSoften(const Level &from, Cube &to, float width, bool forRead,
                            std::function<void()> after)
{
    // One over the distance of each texel of a face: every face has the same.
    const int fromSize = from.cube.size;
    struct Places
    {
        std::vector<float> place, nearness;
    };
    auto places = std::make_shared<Places>();
    places->place.resize(fromSize);
    places->nearness.resize(size_t(fromSize) * fromSize);
    for (int x = 0; x < fromSize; ++x)
        places->place[x] = 2.0f * (float(x) + 0.5f) / float(fromSize) - 1.0f;
    for (int y = 0; y < fromSize; ++y) {
        for (int x = 0; x < fromSize; ++x)
            places->nearness[size_t(y) * fromSize + x] = 1.0f
                / std::sqrt(1.0f + places->place[x] * places->place[x]
                            + places->place[y] * places->place[y]);
    }

    stages.push_back({6 * to.size, [&from, &to, fromSize, width, forRead, places](int line) {
        // The cube that is read goes on past the edges of its faces.
        const int margin = forRead ? Margin : 0;
        const int size = to.size - 2 * margin;
        const int face = line / to.size, y = line % to.size;
        const float v = 2.0f * (float(y - margin) + 0.5f) / float(size) - 1.0f;
        for (int x = 0; x < to.size; ++x) {
            const float u = 2.0f * (float(x - margin) + 0.5f) / float(size) - 1.0f;
            float d[3];
            cubeDir(face, u, v, d);
            // What is softened already need not be done here.
            const float least = 0.5f * texelAngle(fromSize);
            float rest = std::max(width * width - from.sigma * from.sigma, least * least);
            // Nor what the reading will do: more along the texels' longer
            // diagonal than across it. Away from a face's middle they are
            // smaller and askew, the other way round in the next face, and a
            // light's edge would have a step where the two meet.
            float across[3] = {0.0f, 0.0f, 0.0f};
            float narrower = 0.0f;
            if (forRead)
                leaveToSpline(face, d,
                              splineTexels * 2.0f / float(size) * dot3(d, cubeAxes[face].middle),
                              least * least, rest, across, narrower);
            // (1 - r^2 / 20 s^2)^8 is a Gaussian but for its far end, and that
            // it reaches: cut off, a Gaussian leaves a step, which a light of
            // any brightness shows.
            const float reach = std::min(20.0f * rest, 1.9f);
            const float cosReach = 1.0f - 0.5f * reach;
            const float sinReach = std::sqrt(std::max(0.0f, 1.0f - cosReach * cosReach));
            const float scale = 2.0f / reach;
            F4 sum(0.0f);
            // Mostly all of it is in the texel's own face.
            const bool inside = dot3(d, cubeAxes[face].middle)
                    * (1.0f - std::max(std::fabs(u), std::fabs(v)))
                >= 1.41422f * sinReach;
            for (int f = inside ? face : 0, end = inside ? face + 1 : 6; f < end; ++f) {
                const CubeAxes &axes = cubeAxes[f];
                const float ahead = dot3(d, axes.middle);
                const float du = dot3(d, axes.u);
                const float dv = dot3(d, axes.v);
                const float aheadA = dot3(across, axes.middle);
                const float duA = dot3(across, axes.u);
                const float dvA = dot3(across, axes.v);
                // All on the far side of one of the face's edges.
                if (ahead - std::max(std::fabs(du), std::fabs(dv)) < -1.41422f * sinReach)
                    continue;
                int x0, x1, y0, y1;
                if (!coneRange(du, ahead, sinReach, fromSize, x0, x1)
                    || !coneRange(dv, ahead, sinReach, fromSize, y0, y1))
                    continue;
                for (int j = y0; j <= y1; ++j) {
                    const float ahead1 = ahead + dv * places->place[j];
                    const float aheadA1 = aheadA + dvA * places->place[j];
                    const Texel *t = &from.cube.at(f, x0, j);
                    const float *n = &places->nearness[size_t(j) * fromSize + x0];
                    const float *p = &places->place[x0];
                    for (int i = x0; i <= x1; ++i, ++t, ++n, ++p) {
                        const float a = (aheadA1 + duA * *p) * *n;
                        float w = 1.0f - (1.0f - (ahead1 + du * *p) * *n) * scale
                            - a * a * narrower;
                        w = std::max(w, 0.0f);
                        w *= w;
                        w *= w;
                        w *= w;
                        // times the solid angle of the texel
                        w *= *n * *n * *n;
                        sum = sum + F4(w) * F4::load(t->c);
                    }
                }
            }
            Texel &t = to.at(face, x, y);
            (sum / F4(std::max(sum.lane(3), 1.0e-30f))).store(t.c);
        }
    }, std::move(after)});
}

void EnvBackdrop::ask(float width)
{
    stopped = false;
    sigma = width;
    stages.clear();
    stage = 0;
    row = 0;

    // No more texels than it takes to show that width, and no sharper than
    // the finest cube can show.
    width = std::max(width, sharpestTexels * texelAngle(finest));
    const int size = std::clamp(int(std::ceil(leastTexels * 0.5f * kPi / width)), 16, finest);
    result.resize(size + 2 * Margin);
    // From the coarsest level that leaves a Gaussian to do as wide as its
    // texels: the fewest texels to add up for the same answer.
    size_t last = 0;
    for (size_t i = 1; i < levels.size(); ++i) {
        const float spline = splineTexels * texelAngle(size);
        const float rest = width * width - levels[i].sigma * levels[i].sigma - spline * spline;
        const float least = levelTexels * texelAngle(levels[i].cube.size);
        if (rest >= least * least)
            last = i;
    }
    if (!levels.front().made)
        addSource();
    for (size_t i = 1; i <= last; ++i) {
        Level &level = levels[i];
        if (level.made)
            continue;
        level.cube.resize(level.cube.size);
        addSoften(levels[i - 1], level.cube, level.sigma, false, [&level] { level.made = true; });
    }
    addSoften(levels[last], result, width, true, {});
}

bool EnvBackdrop::step(double seconds)
{
    const auto start = std::chrono::steady_clock::now();
    while (stage < stages.size()) {
        Stage &now = stages[stage];
        now.make(row++);
        if (row >= now.rows) {
            if (now.after)
                now.after();
            ++stage;
            row = 0;
        }
        if (std::chrono::duration<double>(std::chrono::steady_clock::now() - start).count()
            >= seconds)
            break;
    }
    return ready();
}

bool EnvBackdrop::finish()
{
#ifndef __EMSCRIPTEN__
    const unsigned threads = std::clamp(std::thread::hardware_concurrency() / 2, 1u, 6u);
    while (stage < stages.size() && !stopped) {
        Stage &now = stages[stage];
        auto work = [&] {
            for (int line = row++; line < now.rows && !stopped; line = row++)
                now.make(line);
        };
        // With the threads there are to be had, if only this one. A row
        // allocates nothing and throws nothing, which would end the program.
        std::vector<std::thread> pool;
        pool.reserve(threads);
        try {
            while (pool.size() + 1 < threads)
                pool.emplace_back(work);
        }
        catch (const std::system_error &) {
        }
        work();
        for (std::thread &thread : pool)
            thread.join();
        // Rows that were begun are done, rows that were not are lost count of:
        // ask() begins the stage anew.
        if (stopped)
            break;
        if (now.after)
            now.after();
        ++stage;
        row = 0;
    }
#else
    while (!step(1.0)) {
    }
#endif
    return ready();
}

void EnvBackdrop::read(const Cube &cube, const float d[3], float out[3])
{
    const int size = cube.size;
    // The four texels round a place of a face, as the graphics card filters
    // them. With the margin all of them are in that face.
    auto filtered = [&](int face, float x, float y, float weight) {
        const int x0 = int(x), y0 = int(y);
        const float fx = x - float(x0), fy = y - float(y0);
        const float *a = cube.at(face, x0, y0).c, *b = cube.at(face, x0 + 1, y0).c;
        const float *c = cube.at(face, x0, y0 + 1).c, *d = cube.at(face, x0 + 1, y0 + 1).c;
        for (int i = 0; i < 3; ++i)
            out[i] += weight
                * ((a[i] * (1.0f - fx) + b[i] * fx) * (1.0f - fy)
                   + (c[i] * (1.0f - fx) + d[i] * fx) * fy);
    };
    // A B-spline over four by four texels is four filtered reads.
    auto split = [size](float place, float at[2], float weight[2]) {
        const float x = (place * 0.5f + 0.5f) * float(size - 2 * Margin) + float(Margin) - 0.5f;
        const float cell = std::floor(x), f = x - cell, g = 1.0f - f;
        const float w0 = g * g * g / 6.0f, w3 = f * f * f / 6.0f;
        const float w1 = (4.0f - 6.0f * f * f + 3.0f * f * f * f) / 6.0f;
        weight[0] = w0 + w1;
        weight[1] = 1.0f - weight[0];
        at[0] = cell - 1.0f + w1 / weight[0];
        at[1] = cell + 1.0f + w3 / weight[1];
    };
    float u, v, us[2], vs[2], uw[2], vw[2];
    const int face = cubeFace(d, u, v);
    split(u, us, uw);
    split(v, vs, vw);
    out[0] = out[1] = out[2] = 0.0f;
    for (int j = 0; j < 2; ++j) {
        for (int i = 0; i < 2; ++i)
            filtered(face, us[i], vs[j], uw[i] * vw[j]);
    }
}

}  // namespace Render
