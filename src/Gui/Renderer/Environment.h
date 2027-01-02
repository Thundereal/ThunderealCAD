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

#ifndef RENDER_ENVIRONMENT_H
#define RENDER_ENVIRONMENT_H

#include <atomic>
#include <cstddef>
#include <functional>
#include <vector>

#include "RenderConfig.h"

/// The environment every backend lights with, as a function of
/// direction -- backend-neutral, so the bgfx cube map and the Cycles
/// world texture are baked from the SAME radiance and a model looks
/// lit by the same room in both (docs/CyclesIntegration.md sec 6).
namespace Render {

/// sRGB-encoded to linear (IEC 61966-2-1): the inverse of the output
/// transform, and what an authored (display) colour goes through on
/// its way into the linear shading math.
RendererExport float srgbToLinear(float c);

/// The built-in environments, by the number files and preferences keep
/// (PBRConfig::envPreset). A number never changes its picture: a room that is
/// drawn anew gets a new one, and the earlier is offered only where a view
/// has it (RealisticLook::offeredRooms()). One that names none is the Studio.
enum EnvPreset : int {
    EnvStudio = 0,
    EnvGradient = 1,
    EnvOvercastEarlier = 2,
    EnvSunsetEarlier = 3,
    EnvInteriorEarlier = 4,
    EnvLightTentEarlier = 5,
    EnvPhotoStudio = 6,
    EnvLightTent = 7,
    EnvOvercast = 8,
    EnvInterior = 9,
    EnvSunset = 10,
    EnvPresetCount
};

/// Radiance of the built-in procedural environment \a preset
/// (PBRConfig::envPreset) in world direction \a d (unit length, +Z up).
/// The earlier ones all integrate to the same mean radiance, so swapping one
/// for another changes contrast, never exposure; the Studio, with its panels,
/// and the ones from EnvPhotoStudio on to a fifth more.
RendererExport void envRadianceProcedural(int preset, const float d[3], float out[3]);

/// The same environment as it is seen behind the model: what a room has only
/// for parts to mirror is not in it.
RendererExport void envBackdropProcedural(int preset, const float d[3], float out[3]);

/// Whether the two differ for \a preset.
RendererExport bool envBackdropDiffers(int preset);

/// Radiance of a user environment picture (PBRConfig::envImage) in
/// direction \a d: equirectangular when the picture is 2:1 or wider,
/// otherwise a GL sphere map facing the front view. An 8-bit picture
/// is decoded to linear -- exactly (\a managed) or by the legacy
/// squaring; an F32 picture is HDR radiance and is taken as is.
RendererExport void sampleEnvImage(const TextureImage &img,
                                   const float d[3],
                                   float out[3],
                                   bool managed);

/// The environment a PBRConfig describes: the picture where one is
/// set, else the procedural preset.
RendererExport void envRadiance(const PBRConfig &pbr, const float d[3], float out[3], bool managed);

/// That environment as it is seen behind the model; of a picture, the picture.
RendererExport void envBackdropRadiance(const PBRConfig &pbr, const float d[3], float out[3], bool managed);

/// Half-angle, in radians, of the aperture the background is drawn
/// through for softening  blur (PBRConfig::envBlur, 0..1).
///
/// The backdrop is defocused, and how far is a LENS's answer: the disc
/// of directions an aperture subtends. This is the one shared number
/// behind that, so one slider position is one softness in both backends
/// and neither is free to invent its own law. The path tracer bakes its
/// camera-ray copy convolved with the disc itself, uniformly over solid
/// angle; the raster backend with a Gaussian of the same spread
/// (EnvBackdrop).
///
/// Zero is sharp; one opens to 45 degrees, as wide as a defocus can
/// go before the backdrop stops reading as a place. In between it
/// doubles every eighth of the slider -- the same eight halvings the
/// raster cube map's mip chain used to be walked along, now read as
/// an angle instead of a mip level.
RendererExport float envBlurAngle(float blur);

/// The surroundings out of focus, made once and then read by every pixel
/// of a background.
///
/// Blurring in the shader costs each pixel a sample set each frame, and
/// few enough to afford are few enough to be seen: against a studio light
/// 26 times the display's white, 32 of them left a streak each on the
/// light's edge, and cost a processor's own graphics 14 ms a frame. Here
/// every texel of the source counts, and a cube no finer than the blur
/// needs holds the answer (docs/RenderEngine.md).
///
/// The work is cut into rows, so that it can go on between the frames where
/// there is one thread, and on several where there are more. One caller at a
/// time; stop() alone may come from another thread.
///
/// No graphics interface in here: the caller uploads the cube.
class RendererExport EnvBackdrop
{
public:
    /// The light from a direction. Called from several threads at once.
    using Radiance = std::function<void(const float d[3], float out[3])>;

    /// Linear radiance, and a one.
    struct alignas(16) Texel
    {
        float c[4];
    };
    /// Six faces of size x size texels, face by face and row by row.
    struct Cube
    {
        int size = 0;
        std::vector<Texel> texels;

        void resize(int texelsAlong)
        {
            size = texelsAlong;
            texels.resize(size_t(size) * size * 6);
        }
        const Texel &at(int face, int x, int y) const
        {
            return texels[(size_t(face) * size + y) * size + x];
        }
        Texel &at(int face, int x, int y)
        {
            return texels[(size_t(face) * size + y) * size + x];
        }
    };

    /// Texels along a face of the sharpest cube, and of one that is made in a
    /// tenth of the time and hardly softer, to show until the other is there.
    static constexpr int Finest = 256;
    static constexpr int Quick = 96;

    /// The cube goes on for so many texels past each edge of a face, in the
    /// face's own rows. What is read at the edge is then read in one face: the
    /// next one's texels lie askew to these, and mixed they are a faint streak.
    static constexpr int Margin = 2;

    explicit EnvBackdrop(Radiance radiance, int finest = Finest);

    /// The width, in radians, of the Gaussian that softening \a blur
    /// (PBRConfig::envBlur) asks for: the spread of a lens with the
    /// aperture envBlurAngle, and never narrower than the finest cube's
    /// texels, which would be seen as teeth on a light's edge.
    static float width(float blur);

    /// Begin the surroundings seen through a Gaussian of \a sigma radians.
    /// What was made of them for another width and serves this one too is
    /// kept.
    void ask(float sigma);
    /// The width last asked for.
    float asked() const
    {
        return sigma;
    }
    /// Go on for \a seconds, but for one row at least. True once the cube is
    /// there.
    bool step(double seconds);
    /// Do all that is left, on several threads where there are any. False if
    /// stop() came between.
    bool finish();
    /// Have finish() return as soon as it can. The next ask() goes on.
    void stop()
    {
        stopped = true;
    }

    bool ready() const
    {
        return sigma > 0.0f && stage >= stages.size();
    }
    /// What was asked for, once it is ready, for read() to show (Margin).
    const Cube &cube() const
    {
        return result;
    }

    /// What the shader fs_fc_env.sc shows in a direction: the cube read
    /// through a cubic B-spline, whose own softness the cube allows for.
    static void read(const Cube &cube, const float d[3], float out[3]);

    /// The direction of a point of a face, u and v from -1 to 1.
    static void cubeDir(int face, float u, float v, float d[3]);

private:
    struct Level
    {
        Cube cube;
        float sigma = 0.0f;  ///< how soft it is itself, in radians
        bool made = false;
    };
    /// A piece of the work: rows that can be done in any order, and together.
    struct Stage
    {
        int rows = 0;
        std::function<void(int row)> make;
        std::function<void()> after;
    };
    void addSource();
    void addSoften(const Level &from, Cube &to, float sigma, bool forRead, std::function<void()> after);

    Radiance radiance;
    int finest;
    float sigma = 0.0f;
    /// The source, and ever coarser and softer ones, each from the one before.
    std::vector<Level> levels;
    Cube centres;  ///< of the source while it is made
    Cube result;
    std::vector<Stage> stages;
    size_t stage = 0;
    std::atomic<int> row {0};
    std::atomic<bool> stopped {false};
};

}  // namespace Render

#endif  // RENDER_ENVIRONMENT_H
