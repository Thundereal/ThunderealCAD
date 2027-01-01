/****************************************************************************
 *   Copyright (c) 2021 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                          *
 *   This file is part of the FreeCAD CAx development system.               *
 *                                                                          *
 *   This library is free software; you can redistribute it and/or          *
 *   modify it under the terms of the GNU Library General Public            *
 *   License as published by the Free Software Foundation; either           *
 *   version 2 of the License, or (at your option) any later version.       *
 *                                                                          *
 *   This library  is distributed in the hope that it will be useful,       *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of         *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the          *
 *   GNU Library General Public License for more details.                   *
 *                                                                          *
 *   You should have received a copy of the GNU Library General Public      *
 *   License along with this library; see the file COPYING.LIB. If not,     *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,          *
 *   Suite 330, Boston, MA  02111-1307, USA                                 *
 *                                                                          *
 ****************************************************************************/

#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <thread>
#include <type_traits>
#if defined(__unix__) || defined(__APPLE__)
#include <unistd.h>  // close(), for descriptors the direct sharing does not import
#endif
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>  // CloseHandle, wglGetCurrentDC: Direct3D 11's direct sharing
#endif
#ifdef __APPLE__
// Metal's direct sharing (docs/DeviceAdoption.md sec 18): the ring's
// IOSurfaces opened as GL textures, and bgfx's shared events read and
// set through the Objective-C runtime.
#include <CoreFoundation/CoreFoundation.h>
#include <OpenGL/CGLIOSurface.h>
#include <OpenGL/OpenGL.h>
#include <objc/message.h>
#include <objc/runtime.h>
#endif

#include "BGFXRendererP.h"

namespace
{

// Every uniform and program init() builds is LifeProgram: only
// destroyPrograms() releases them, and a keepShared init deliberately
// does not run it -- so the resize path re-executes the whole of init()
// with that entire set still live. bgfx does dedupe a re-creation
// (createUniform by name, createProgram by its shader pair), but it
// dedupes by refcounting UP and hands back the same handle; the single
// destroy at teardown decrements once, so every resize permanently
// consumes nothing while the process runs and leaks one reference per
// handle at the end. A shutdown leak report reading "s_texVol (count
// 3)" is exactly a view that was resized twice.
//
// So creation goes through these two: they are the guard the five
// LifeProgram *texture* sites already carry, applied to the uniforms
// and programs beside them.

void ensureUniform(bgfx::UniformHandle &h, const char *name,
                   bgfx::UniformType::Enum type, uint16_t num = 1)
{
    if (!bgfx::isValid(h))
        h = bgfx::createUniform(name, type, num);
}

void ensureProgram(bgfx::ProgramHandle &h, const char *vsName,
                   const char *fsName)
{
    if (!bgfx::isValid(h))
        h = fcLoadProgram(vsName, fsName, _BGFXLib.shaderPath().c_str());
}

}  // namespace

BGFXView::~BGFXView()
{
    // Inactive sub-view banks hold sized targets of their own; sweep
    // each before the shared teardown (docs/SplitViews.md sec 9.2).
    // Their id blocks are the lib's to give back (releaseBlock).
    if (!subBanks.empty()) {
        stashSubView(subBanks[activeSub]);
        for (auto &v : subBanks) {
            loadSubView(v.second);
            destroyTargets();
        }
        subBanks.clear();
    }
    destroy();
#ifndef FC_RENDERER_STANDALONE
    // The readback composite's own pair: a bgfx staging texture and a
    // GL texture in the widget's context. Neither follows the viewport
    // (ensureReadbackTarget re-creates on a size change), so this is
    // the only place they go.
    freeReadbackTargets();
#endif
    for (auto &v : particles)
        v.second.destroy();
    particles.clear();
    // What destroy() leaves behind is the per-view-lifetime tail
    // of the registry: the view's end is the one place it goes.
    sweepHandles(LifeView);
}

void BGFXView::destroy()
{
    destroyTargets();
    destroySceneCaches();
    destroyPrograms();
}

/// The uploaded scene: mesh and shared-geometry buffers, their textures
/// and the white color stream.
///
/// Nothing here follows the viewport — a vertex buffer does not care how
/// big the framebuffer is — and the set manages its own residency anyway:
/// getMesh() uploads on demand and collectMeshes() retires whatever no
/// draw call has referenced for two frames. So a resize leaves it alone;
/// dropping it there only bought a full re-upload of the scene on the
/// next frame.
///
/// meshes and geometries must be cleared together: GpuMesh::geom is a raw
/// pointer into the geometries map.
void BGFXView::destroySceneCaches()
{
    for (auto &v : meshes)
        v.second.destroy();
    meshes.clear();
    for (auto &v : geometries)
        v.second.destroy();
    geometries.clear();
    // The white color stream and the count that gates its recreation go
    // together. whiteColors() only rebuilds the buffer when a request
    // exceeds the count, so a live count standing over a released handle
    // is handed straight to bgfx as an invalid vertex buffer.
    if (bgfx::isValid(whiteColorVb))
        bgfx::destroy(whiteColorVb);
    whiteColorVb = BGFX_INVALID_HANDLE;
    whiteColorCount = 0;
    for (auto &v : textures)
        v.second.destroy();
    textures.clear();
}

/// GPU resources whose extent follows the viewport (or the host widget's
/// framebuffer): the scene/OIT/AO/volumetric/medium targets. A plain
/// resize drops exactly this set and nothing else.
void BGFXView::destroyTargets()
{
    // Who gave the targets back, when the question is why they keep
    // going. FC_BGFX_TARGET_DEBUG=1, because a rebuild reported at the
    // top of the frame says only that they were gone by then, and the
    // destroy that made them gone can be anywhere between two frames.
    static const bool targetDebug =
        std::getenv("FC_BGFX_TARGET_DEBUG") != nullptr;
    if (targetDebug)
        std::printf("bgfx: destroyTargets view %p widget %p sub %d fbo %d %ux%u\n",
                    (void *)this, (void *)widget,
                    int(activeSub), int(bgfxFbo.idx),
                    unsigned(width), unsigned(height));
    // The recreated moments texture starts empty, so the cached-map
    // hash resets with it (same for the AO/prepass cache and the
    // bulb shadow tiles).
    shadowMapHash = 0;
    // The sweep below takes the shadow set with the rest of the sized
    // handles, so the size it was built at is gone with it.
    shadowSize = 0;
    aoMapHash = 0;
    reflSampleIndex = -1;
    mediumSampleIndex = -1;
    camFrameHash = 0;
    for (int t = 0; t < kBulbShadowTiles; ++t) {
        bulbShadowValid[t] = false;
        bulbShadowHash[t] = 0;
    }
    aoMipCount = 0;
    sweepHandles(LifeSized);
    // The sink framebuffer owned its attachments (created with
    // destroyTextures): the sweep released them with it.
    sinkColor = BGFX_INVALID_HANDLE;
    sinkDepth = BGFX_INVALID_HANDLE;
    // Every demand-allocated group just lost its framebuffer to the
    // sweep, so each is "not allocated" again and the next frame that
    // wants one rebuilds it at the new size. The failure latches clear
    // with them: a group that could not fit at the old size is owed a
    // fresh try at the new one, which is usually smaller.
    for (int g = 0; g < NumEffectGroups; ++g)
        effectFailed[g] = false;
    // The glass sighting speaks for targets that no longer exist, and
    // a resize is the one moment a document that has moved on from
    // glass can stop paying for it: the next frame that still has a
    // glass body sets it again.
    glassSeen = false;
#ifndef FC_RENDERER_STANDALONE
    dropBlitCache();
#endif
}

void BGFXView::dropBlitCache()
{
#ifndef FC_RENDERER_STANDALONE
    if (!hasFBO)
        return;
    _BGFXLib.freeFBO(fbo);
    if (fboDepth)
        _BGFXLib.freeFBO(fboDepth);
    fboDepth = 0;
    hasFBO = false;
#endif
}

// ---------------------------------------------------------------------
// Demand-allocated effect groups.
//
// A view's render targets used to be decided by what the GPU *can* do:
// m_shadow / m_oit / m_ssao / m_vol are capability tests, so a session
// with volumetrics, water, bloom and reflections all switched off still
// paid for every one of them. At 1080p that was ~352MB of a ~554MB
// per-view target footprint, on every open 3D view, for passes that
// never ran. (The shadow maps were the one set that at least waited
// for a first use -- and then kept their 117MB for the life of the
// view, however long ago the light was switched off.)
//
// Capability still gates absolutely -- a group whose m_* flag is false
// is never allocated whatever the configuration asks for. On top of it
// each group below is built by the first frame that wants it and
// released when the configuration that wanted it goes away.
//
// ! Release is driven by CONFIGURATION, never by scene content. The
// frame's *Active flags fold in things like "this frame's scene has a
// water body" or "the shadow pass ran"; releasing on those would free
// and rebuild across ordinary editing -- the same churn collectMeshes()
// had to be taught out of, where a two-frame TTL re-uploaded 198 draws
// every fourth frame. updateEffect() is therefore called with the
// config predicate alone, and the one scene-derived group (the bulb
// atlas) is only ever asked to allocate.

bool BGFXView::effectAllocated(EffectGroup g) const
{
    switch (g) {
    case EffectVolumetric: return bgfx::isValid(volFbo);
    case EffectBulbShadow: return bgfx::isValid(bulbShadowFbo);
    case EffectReflection: return bgfx::isValid(reflFbo);
    case EffectBloom:      return bgfx::isValid(bloomFbo);
    case EffectSSAO:       return bgfx::isValid(aoPrepassFbo);
    case EffectShadow:     return bgfx::isValid(shadowFbo);
    case EffectPresent:    return bgfx::isValid(presentFbo);
    case EffectAccum:      return bgfx::isValid(accumFbo);
    default:               return false;
    }
}

/// Build one group's sized targets. Returns false if any handle came
/// back invalid -- the pools are shared with every other view, so this
/// is an ordinary outcome, not an error.
bool BGFXView::allocEffect(EffectGroup g)
{
    switch (g) {
    case EffectPresent: {
        // One full-res 8-bit target: the encoded frame. Point-sampled
        // and clamped because the blit that reads it is 1:1 -- there is
        // no filtering to be had and a linear sampler would only invite
        // a half-texel error.
        presentTex = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA8,
            BGFX_TEXTURE_RT
            | BGFX_SAMPLER_MIN_POINT | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        if (!bgfx::isValid(presentTex))
            return false;
        presentFbo = bgfx::createFrameBuffer(1, &presentTex, false);
        return bgfx::isValid(presentFbo);
    }
    case EffectAccum: {
        // One full-res float target: the running average. Point-sampled
        // and clamped like the present target -- the blend that writes
        // it and the copy that reads it are both 1:1.
        //
        // Float even when the scene target is 8-bit: see accumTex for
        // why an 8-bit history stops converging after a few samples.
        accumTex = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA16F,
            BGFX_TEXTURE_RT
            | BGFX_SAMPLER_MIN_POINT | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        if (!bgfx::isValid(accumTex))
            return false;
        accumFbo = bgfx::createFrameBuffer(1, &accumTex, false);
        // Nothing in a fresh target is worth averaging into.
        accumFrames = 0;
        return bgfx::isValid(accumFbo);
    }
    case EffectVolumetric: {
        if (!m_vol)
            return false;
        const uint16_t hw = std::max<uint16_t>(1, width / 2);
        const uint16_t hh = std::max<uint16_t>(1, height / 2);
        // Half-res raymarch target + the front-of-water inscatter
        // segment (rgb) and its transmittance (a). The main apply does
        // its own bilateral upsample from point taps; the front apply
        // reads linearly, hence the two sampler flag sets.
        const uint64_t pointFlags = BGFX_TEXTURE_RT
            | BGFX_SAMPLER_MIN_POINT | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP;
        const uint64_t linearFlags = BGFX_TEXTURE_RT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP;
        volTex = bgfx::createTexture2D(hw, hh, false, 1,
            bgfx::TextureFormat::RGBA16F, pointFlags);
        volFrontTex = bgfx::createTexture2D(hw, hh, false, 1,
            bgfx::TextureFormat::RGBA16F, linearFlags);
        // History pair for the temporal accumulation; sampling flags
        // mirror the current-frame targets.
        volHistTex = bgfx::createTexture2D(hw, hh, false, 1,
            bgfx::TextureFormat::RGBA16F, pointFlags);
        volHistFrontTex = bgfx::createTexture2D(hw, hh, false, 1,
            bgfx::TextureFormat::RGBA16F, linearFlags);
        if (!bgfx::isValid(volTex) || !bgfx::isValid(volFrontTex)
                || !bgfx::isValid(volHistTex)
                || !bgfx::isValid(volHistFrontTex))
            return false;
        bgfx::TextureHandle volAtt[2] = {volTex, volFrontTex};
        volFbo = bgfx::createFrameBuffer(2, volAtt, false);
        bgfx::TextureHandle volHistAtt[2] = {volHistTex,
                                             volHistFrontTex};
        volHistFbo = bgfx::createFrameBuffer(2, volHistAtt, false);

        // The three medium interval pairs: full-res front/back depths
        // of water, cloud and fire body draws, written by the prepass
        // programs (only .z viewZ and .w validity are consumed). Each
        // medium kind gets its own pair -- the per-medium-kind slot
        // scheme -- so they stand or fall together with the raymarch.
        const uint64_t medFlags = pointFlags;
        struct MediumTargets {
            bgfx::TextureHandle *frontTex, *backTex;
            bgfx::TextureHandle *frontDepth, *backDepth;
            bgfx::FrameBufferHandle *frontFbo, *backFbo;
        } media[3] = {
            {&waterFrontTex, &waterBackTex, &waterFrontDepth,
             &waterBackDepth, &waterFrontFbo, &waterBackFbo},
            {&cloudFrontTex, &cloudBackTex, &cloudFrontDepth,
             &cloudBackDepth, &cloudFrontFbo, &cloudBackFbo},
            {&fireFrontTex, &fireBackTex, &fireFrontDepth,
             &fireBackDepth, &fireFrontFbo, &fireBackFbo},
        };
        for (auto &m : media) {
            *m.frontTex = bgfx::createTexture2D(width, height, false, 1,
                bgfx::TextureFormat::RGBA16F, medFlags);
            *m.backTex = bgfx::createTexture2D(width, height, false, 1,
                bgfx::TextureFormat::RGBA16F, medFlags);
            *m.frontDepth = bgfx::createTexture2D(width, height, false,
                1, bgfx::TextureFormat::D24S8,
                medFlags | BGFX_TEXTURE_RT_WRITE_ONLY);
            *m.backDepth = bgfx::createTexture2D(width, height, false,
                1, bgfx::TextureFormat::D24S8,
                medFlags | BGFX_TEXTURE_RT_WRITE_ONLY);
            if (!bgfx::isValid(*m.frontTex) || !bgfx::isValid(*m.backTex)
                    || !bgfx::isValid(*m.frontDepth)
                    || !bgfx::isValid(*m.backDepth))
                return false;
            bgfx::TextureHandle fatt[2] = {*m.frontTex, *m.frontDepth};
            *m.frontFbo = bgfx::createFrameBuffer(2, fatt, false);
            bgfx::TextureHandle batt[2] = {*m.backTex, *m.backDepth};
            *m.backFbo = bgfx::createFrameBuffer(2, batt, false);
            if (!bgfx::isValid(*m.frontFbo) || !bgfx::isValid(*m.backFbo))
                return false;
        }
        return bgfx::isValid(volFbo) && bgfx::isValid(volHistFbo);
    }
    case EffectBulbShadow: {
        if (!m_shadow)
            return false;
        // A fixed 2048x2048 atlas: it does not follow the viewport,
        // which is why the two textures are LifeProgram and survive
        // destroyTargets(). Both creations stay guarded -- unguarded,
        // every keepShared init (i.e. every resize) overwrote handles
        // whose textures were still live, orphaning RG32F+D24S8 at
        // 2048^2, 50MB a resize for the life of the process. After a
        // resize only bulbShadowFbo is gone and only it is rebuilt.
        const uint16_t side =
            uint16_t(kBulbShadowGrid * kBulbShadowTileSize);
        if (!bgfx::isValid(bulbShadowTex))
            bulbShadowTex = bgfx::createTexture2D(side, side, false, 1,
                shadowFormat,
                BGFX_TEXTURE_RT
                | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        if (!bgfx::isValid(bulbShadowDepth))
            bulbShadowDepth = bgfx::createTexture2D(side, side, false, 1,
                bgfx::TextureFormat::D24S8,
                BGFX_TEXTURE_RT | BGFX_TEXTURE_RT_WRITE_ONLY);
        if (!bgfx::isValid(bulbShadowTex)
                || !bgfx::isValid(bulbShadowDepth))
            return false;
        bgfx::TextureHandle bsAtt[2] = {bulbShadowTex, bulbShadowDepth};
        bulbShadowFbo = bgfx::createFrameBuffer(2, bsAtt, false);
        // The tint atlas over the moments' depth, and the near atlas
        // with its own: what translucent casters let through of a
        // bulb's light, and the nearest of them (the scene light's
        // pair, tile for tile). Without them the bulbs still cast,
        // a translucent part not at all.
        if (!bgfx::isValid(bulbTintTex))
            bulbTintTex = bgfx::createTexture2D(side, side, false, 1,
                bgfx::TextureFormat::RGBA8,
                BGFX_TEXTURE_RT
                | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        if (!bgfx::isValid(bulbNearTex))
            bulbNearTex = bgfx::createTexture2D(side, side, false, 1,
                shadowFormat,
                BGFX_TEXTURE_RT | BGFX_SAMPLER_POINT
                | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        if (!bgfx::isValid(bulbNearDepth))
            bulbNearDepth = bgfx::createTexture2D(side, side, false, 1,
                bgfx::TextureFormat::D24S8,
                BGFX_TEXTURE_RT | BGFX_TEXTURE_RT_WRITE_ONLY);
        if (bgfx::isValid(bulbTintTex) && bgfx::isValid(bulbNearTex)
                && bgfx::isValid(bulbNearDepth)) {
            bgfx::TextureHandle btAtt[2] = {bulbTintTex, bulbShadowDepth};
            bulbTintFbo = bgfx::createFrameBuffer(2, btAtt, false);
            bgfx::TextureHandle bnAtt[2] = {bulbNearTex, bulbNearDepth};
            bulbNearFbo = bgfx::createFrameBuffer(2, bnAtt, false);
        }
        return bgfx::isValid(bulbShadowFbo);
    }
    case EffectReflection: {
        // The mirrored-camera scene re-render target. This full opaque
        // re-render is the priciest effect on a large window, so it
        // scales to effW/effH (Render_EffectResolution); LINEAR
        // sampling upscales it smoothly onto the full-res consumers
        // (ground overlay, water surface), which read normalized UV.
        reflTex = bgfx::createTexture2D(effW, effH, false, 1,
            bgfx::TextureFormat::RGBA8,
            BGFX_TEXTURE_RT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        reflDepth = bgfx::createTexture2D(effW, effH, false, 1,
            bgfx::TextureFormat::D24S8,
            BGFX_TEXTURE_RT | BGFX_TEXTURE_RT_WRITE_ONLY
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
        if (!bgfx::isValid(reflTex) || !bgfx::isValid(reflDepth))
            return false;
        bgfx::TextureHandle ratt[2] = {reflTex, reflDepth};
        reflFbo = bgfx::createFrameBuffer(2, ratt, false);
        return bgfx::isValid(reflFbo);
    }
    case EffectSSAO: {
        if (!m_ssao)
            return false;
        const auto *caps = bgfx::getCaps();
        const uint64_t aoFlags = 0
            | BGFX_TEXTURE_RT
            | BGFX_SAMPLER_MIN_POINT
            | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT
            | BGFX_SAMPLER_U_CLAMP
            | BGFX_SAMPLER_V_CLAMP;
        // The geometry prepass (aoNormalZ/aoDepth) stays full-res and
        // POINT-sampled: refraction/glass reject, volumetric ray-ends and
        // water span all read its exact eye-space depth, which bilinear
        // upscaling would corrupt at silhouettes. The AO resolve targets
        // (aoTex raw, aoBlurTex blurred) scale to ssaoW/ssaoH -- their OWN
        // Render_SSAOResolution, independent of the reflection scale
        // (effW/effH) -- and sample LINEAR, so a reduced-res AO upsamples
        // smoothly. SSAO is resolution-sensitive (contact/crevice detail),
        // so it defaults to full-res rather than sharing effectResolution,
        // whose reduction produced visibly blocky occlusion.
        // Full-float normal+depth when available: fp16 viewZ (~10-bit
        // mantissa) quantizes zoomed-in depths so hard that the GTAO
        // horizon estimate bands along iso-depth contours (ripples on
        // curved faces, stair strips on oblique flat ones near
        // contacts). Point-sampled, so fp32 is safe on WebGL2/mobile
        // (their float32 restriction is LINEAR filtering).
        aoNormalZFp16 = !(caps->formats[bgfx::TextureFormat::RGBA32F]
                          & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER);
        aoNormalZ = bgfx::createTexture2D(width, height, false, 1,
            aoNormalZFp16 ? bgfx::TextureFormat::RGBA16F
                          : bgfx::TextureFormat::RGBA32F, aoFlags);
        aoDepth = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::D24S8,
            aoFlags | BGFX_TEXTURE_RT_WRITE_ONLY);
        const uint64_t aoResFlags = BGFX_TEXTURE_RT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP;  // linear
        aoTex = bgfx::createTexture2D(ssaoW, ssaoH, false, 1,
            bgfx::TextureFormat::R8, aoResFlags);
        aoBlurTex = bgfx::createTexture2D(ssaoW, ssaoH, false, 1,
            bgfx::TextureFormat::R8, aoResFlags);
        if (!bgfx::isValid(aoNormalZ) || !bgfx::isValid(aoDepth)
                || !bgfx::isValid(aoTex) || !bgfx::isValid(aoBlurTex))
            return false;
        bgfx::TextureHandle preatt[2] = {aoNormalZ, aoDepth};
        aoPrepassFbo = bgfx::createFrameBuffer(2, preatt, false);
        aoGenFbo = bgfx::createFrameBuffer(1, &aoTex, false);
        aoBlurFbo = bgfx::createFrameBuffer(1, &aoBlurTex, false);
        if (!bgfx::isValid(aoPrepassFbo) || !bgfx::isValid(aoGenFbo)
                || !bgfx::isValid(aoBlurFbo))
            return false;

        // 4x4 tiled random rotation vectors (xy packed *0.5+0.5),
        // fixed values so frames are deterministic. The .z channel packs a
        // 4x4 Bayer dither (0..255): the gen pass uses it to jitter the
        // per-pixel sample radius, so neighbouring pixels sample at
        // different distances and the 4x4 blur (one Bayer tile) averages
        // all 16 sub-radii -- decorrelating the RADIAL occlusion banding
        // that the azimuthal-only rotation leaves behind.
        static const uint8_t noise[64] = {
            0xa2, 0x05, 0x00, 0xff, 0x11, 0xc0, 0x88, 0xff,
            0xee, 0xc0, 0x22, 0xff, 0x25, 0xd9, 0xaa, 0xff,
            0x27, 0x23, 0xcc, 0xff, 0x63, 0x03, 0x44, 0xff,
            0x20, 0xd4, 0xee, 0xff, 0x2a, 0xde, 0x66, 0xff,
            0x90, 0xfe, 0x33, 0xff, 0x9b, 0xfc, 0xbb, 0xff,
            0xae, 0x09, 0x11, 0xff, 0xef, 0xbe, 0x99, 0xff,
            0xd8, 0x23, 0xff, 0xff, 0x3a, 0x15, 0x77, 0xff,
            0x00, 0x87, 0xdd, 0xff, 0xe8, 0xc9, 0x55, 0xff,
        };
        aoNoiseTex = bgfx::createTexture2D(4, 4, false, 1,
            bgfx::TextureFormat::RGBA8,
            BGFX_SAMPLER_MIN_POINT | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT,
            bgfx::copy(noise, sizeof(noise)));
        if (!bgfx::isValid(aoNoiseTex))
            return false;

        // GTAO depth pyramid: single-channel viewZ, POINT-sampled
        // (the gen pass picks a discrete level per tap). R32F when
        // renderable, else R16F -- coarse levels only serve FAR taps,
        // whose coplanarity guard already tolerates fp16 steps; the
        // near taps keep reading the full-precision prepass.
        //
        // The pyramid is the one part that degrades on its own: with no
        // levels the GTAO gen reads the prepass at every tap, so a
        // failure here costs quality, not the group.
        const bool mipR32 = 0 != (caps->formats[bgfx::TextureFormat::R32F]
                                  & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER);
        const bool mipR16 = 0 != (caps->formats[bgfx::TextureFormat::R16F]
                                  & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER);
        aoMipCount = (mipR32 || mipR16)
                && bgfx::isValid(m_progGtaoDepth) ? kAOMipLevels : 0;
        for (int m = 0; m < aoMipCount; ++m) {
            const uint16_t mw = uint16_t(std::max(1, width >> (m + 1)));
            const uint16_t mh = uint16_t(std::max(1, height >> (m + 1)));
            aoMipTex[m] = bgfx::createTexture2D(mw, mh, false, 1,
                mipR32 ? bgfx::TextureFormat::R32F
                       : bgfx::TextureFormat::R16F, aoFlags);
            if (bgfx::isValid(aoMipTex[m]))
                aoMipFbo[m] = bgfx::createFrameBuffer(1, &aoMipTex[m],
                                                      false);
            if (!bgfx::isValid(aoMipFbo[m])) {
                // Keep the levels that did land; the gen pass reads
                // aoMipCount, so the tail simply is not there.
                aoMipCount = m;
                break;
            }
        }

        // Glass body absorption interval: full-res front/back
        // depths of glass draws, written by the prepass programs
        // like the water medium interval (only .z viewZ and .w
        // validity are consumed). In this group because the depth
        // writer is the prepass shader family -- and because a glass
        // body is what asks for the prepass in the first place when
        // nothing else does.
        const uint64_t glassFlags = 0
            | BGFX_TEXTURE_RT
            | BGFX_SAMPLER_MIN_POINT | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP;
        glassFrontTex = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA16F, glassFlags);
        glassBackTex = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA16F, glassFlags);
        glassFrontDepth = bgfx::createTexture2D(width, height, false,
            1, bgfx::TextureFormat::D24S8,
            glassFlags | BGFX_TEXTURE_RT_WRITE_ONLY);
        glassBackDepth = bgfx::createTexture2D(width, height, false,
            1, bgfx::TextureFormat::D24S8,
            glassFlags | BGFX_TEXTURE_RT_WRITE_ONLY);
        if (!bgfx::isValid(glassFrontTex) || !bgfx::isValid(glassBackTex)
                || !bgfx::isValid(glassFrontDepth)
                || !bgfx::isValid(glassBackDepth))
            return false;
        // The line distance field the glass surface resamples. LINEAR,
        // unlike every other target here: the whole method rests on the
        // field interpolating smoothly between texels, and a point
        // sample would give it stair-stepped values to reconstruct
        // coverage from. The aux target rides along with the line's
        // perpendicular axis, view depth and half width
        // (fc_line_sdf_fs.sh has the layout).
        const uint64_t sdfFlags = BGFX_TEXTURE_RT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP;
        lineSdfTex = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA16F, sdfFlags);
        lineSdfAuxTex = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA16F, sdfFlags);
        lineSdfDepth = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::D24S8,
            sdfFlags | BGFX_TEXTURE_RT_WRITE_ONLY);
        if (!bgfx::isValid(lineSdfTex) || !bgfx::isValid(lineSdfAuxTex)
                || !bgfx::isValid(lineSdfDepth))
            return false;
        bgfx::TextureHandle sdfatt[3] = {lineSdfTex, lineSdfAuxTex,
                                         lineSdfDepth};
        lineSdfFbo = bgfx::createFrameBuffer(3, sdfatt, false);
        if (!bgfx::isValid(lineSdfFbo))
            return false;
        bgfx::TextureHandle gfatt[2] = {glassFrontTex, glassFrontDepth};
        glassFrontFbo = bgfx::createFrameBuffer(2, gfatt, false);
        bgfx::TextureHandle gbatt[2] = {glassBackTex, glassBackDepth};
        glassBackFbo = bgfx::createFrameBuffer(2, gbatt, false);
        return bgfx::isValid(glassFrontFbo) && bgfx::isValid(glassBackFbo);
    }
    case EffectBloom: {
        // Quarter-res RGBA16F halo source + blur ping target.
        const uint16_t qw = uint16_t(std::max(1, int(width) / 4));
        const uint16_t qh = uint16_t(std::max(1, int(height) / 4));
        const uint64_t bloomFlags = BGFX_TEXTURE_RT
            | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP;
        bloomTex = bgfx::createTexture2D(qw, qh, false, 1,
            bgfx::TextureFormat::RGBA16F, bloomFlags);
        bloomBlurTex = bgfx::createTexture2D(qw, qh, false, 1,
            bgfx::TextureFormat::RGBA16F, bloomFlags);
        if (!bgfx::isValid(bloomTex) || !bgfx::isValid(bloomBlurTex))
            return false;
        bloomFbo = bgfx::createFrameBuffer(1, &bloomTex, false);
        bloomBlurFbo = bgfx::createFrameBuffer(1, &bloomBlurTex, false);
        return bgfx::isValid(bloomFbo) && bgfx::isValid(bloomBlurFbo);
    }
    case EffectShadow: {
        if (!m_shadow)
            return false;
        // The one group sized by a setting, not by the viewport:
        // ensureShadowTargets() builds the whole set (moments + depth,
        // the blur ping and its write-back, the glass tint pair) at
        // the extent ShadowPrecision asked for, and is also what a
        // later precision change comes back through.
        ensureShadowTargets(shadowSizeWanted);
        return bgfx::isValid(shadowFbo);
    }
    default:
        return false;
    }
}

/// Release one group's handles. Framebuffers strictly before the
/// textures they reference, like forEachHandle's order.
void BGFXView::freeEffect(EffectGroup g)
{
    auto drop = [](auto &h) {
        if (bgfx::isValid(h)) {
            bgfx::destroy(h);
            h = BGFX_INVALID_HANDLE;
        }
    };
    switch (g) {
    case EffectVolumetric:
        for (auto *h : {&volFbo, &volHistFbo, &waterFrontFbo,
                        &waterBackFbo, &cloudFrontFbo, &cloudBackFbo,
                        &fireFrontFbo, &fireBackFbo})
            drop(*h);
        for (auto *h : {&volTex, &volFrontTex, &volHistTex,
                        &volHistFrontTex, &waterFrontTex, &waterBackTex,
                        &waterFrontDepth, &waterBackDepth,
                        &cloudFrontTex, &cloudBackTex, &cloudFrontDepth,
                        &cloudBackDepth, &fireFrontTex, &fireBackTex,
                        &fireFrontDepth, &fireBackDepth})
            drop(*h);
        break;
    case EffectBulbShadow:
        drop(bulbShadowFbo);
        drop(bulbTintFbo);
        drop(bulbNearFbo);
        drop(bulbShadowTex);
        drop(bulbShadowDepth);
        drop(bulbTintTex);
        drop(bulbNearTex);
        drop(bulbNearDepth);
        // The tiles cached in the released atlas are gone with it.
        for (int t = 0; t < kBulbShadowTiles; ++t) {
            bulbShadowValid[t] = false;
            bulbShadowHash[t] = 0;
        }
        break;
    case EffectReflection:
        drop(reflFbo);
        reflSampleIndex = -1;
        drop(reflTex);
        drop(reflDepth);
        break;
    case EffectPresent:
        drop(presentFbo);
        drop(presentTex);
#ifndef FC_RENDERER_STANDALONE
        // The desktop blit caches a GL framebuffer around whichever
        // texture it reads; that one is gone, so the cache has to be
        // rebuilt. (Standalone presents onto the default backbuffer and
        // has no such cache -- nor this group, which it never allocates.)
        hasFBO = false;
#endif
        break;
    case EffectAccum:
        drop(accumFbo);
        drop(accumTex);
        // The history is the target; without it there is nothing
        // accumulated, whatever the counter last said.
        accumFrames = 0;
        break;
    case EffectBloom:
        drop(bloomFbo);
        drop(bloomBlurFbo);
        drop(bloomTex);
        drop(bloomBlurTex);
        break;
    case EffectSSAO:
        drop(aoPrepassFbo);
        drop(aoGenFbo);
        drop(aoBlurFbo);
        for (auto &h : aoMipFbo)
            drop(h);
        drop(glassFrontFbo);
        drop(glassBackFbo);
        drop(lineSdfFbo);
        drop(aoNormalZ);
        drop(aoDepth);
        drop(aoTex);
        drop(aoBlurTex);
        drop(aoNoiseTex);
        for (auto &h : aoMipTex)
            drop(h);
        drop(glassFrontTex);
        drop(glassBackTex);
        drop(glassFrontDepth);
        drop(glassBackDepth);
        drop(lineSdfTex);
        drop(lineSdfAuxTex);
        drop(lineSdfDepth);
        // The pyramid is gone, and so is the cached prepass the AO
        // chain would otherwise be told to reuse.
        aoMipCount = 0;
        aoMapHash = 0;
        break;
    case EffectShadow:
        for (auto *h : {&shadowFbo, &shadowBlurFbo, &shadowBlurBackFbo,
                        &shadowTintFbo, &shadowTintBlurFbo,
                        &shadowTintBlurBackFbo, &shadowNearFbo})
            drop(*h);
        for (auto *h : {&shadowTex, &shadowDepth, &shadowBlurTex,
                        &shadowTintTex, &shadowTintBlurTex,
                        &shadowNearTex, &shadowNearDepth})
            drop(*h);
        // No map, no size and no cached moments: the next allocation
        // is a first build again, at whatever precision then asks for.
        shadowSize = 0;
        shadowMapHash = 0;
        break;
    default:
        break;
    }
}

/// Reconcile one group against this frame's demand. \a want must be a
/// pure configuration predicate -- see the note above.
void BGFXView::updateEffect(EffectGroup g, bool want)
{
    if (want) {
        // A group is normally either there or not, but the shadow set
        // also has an extent of its own (ShadowPrecision). Changing it
        // is a configuration change like switching the group off and on
        // again, so the old set goes back -- including its failure
        // latch, since a smaller map is a real chance to fit where the
        // previous one did not.
        if (g == EffectShadow && shadowSize != shadowSizeWanted
                && effectAllocated(g)) {
            freeEffect(g);
            effectFailed[g] = false;
        }
        if (effectAllocated(g) || effectFailed[g])
            return;
        if (!allocEffect(g)) {
            // ! Latch it. A failed allocation must not be retried every
            // frame: the retry is what turned a full pool into a spin
            // last time -- a bailed frame never reaches bgfx::frame(),
            // which is the only place bgfx reclaims, so the view sat
            // waiting on handles it was itself preventing from coming
            // back. The latch clears on a resize (destroyTargets) and
            // whenever the configuration turns the group off and on
            // again, both of which are real chances to succeed.
            effectFailed[g] = true;
            freeEffect(g);   // drop whatever part of the set did land
            static const char *const kNames[NumEffectGroups] = {
                "volumetric", "bulb shadow", "reflection", "bloom",
                "AO prepass", "shadow map", "output transform",
                "temporal accumulation"};
            // Said once per effect for the session: the latch above
            // clears on every resize, and the Report view is not a
            // per-view, per-resize trace.
            static bool told[NumEffectGroups] = {};
            if (!told[g]) {
                told[g] = true;
                FC_RENDER_WARN("bgfx: no render target handles for the %s "
                               "effect -- it stays off in this view\n",
                               kNames[g]);
            }
        }
    } else if (effectAllocated(g)) {
        freeEffect(g);
        effectFailed[g] = false;
    }
}

/// Shader programs, uniforms and the stand-in textures. Linking them is
/// the single most expensive thing this class does — Intel's GL driver
/// JITs this set for ~5 s — so a plain resize must never come through
/// here; only a shader-generation or MSAA change does, which is what
/// init(keepShared) selects. The environment and hatch textures live with
/// the programs, so their built-state flags reset with them.
void BGFXView::destroyPrograms()
{
    m_envBuilt = false;
    releaseEnvBackground();
    m_hatchVersion = 0;
    sweepHandles(LifeProgram);
}

void BGFXView::sweepHandles(HandleLife life)
{
    forEachHandle([life](auto &h, HandleLife l) {
        if (l == life)
            releaseHandle(h);
    });
}

bgfx::TextureHandle BGFXView::createTexture(bgfx::TextureFormat::Enum format, uint64_t flags,
                                  bool sampled)
{
    // A sampled attachment drops WRITE_ONLY: with MSAA bgfx then
    // backs it with a multisampled renderbuffer plus a resolve
    // texture (auto-resolved on framebuffer switch, the WBOIT
    // pattern), without MSAA it becomes a plain sampleable texture.
    const uint64_t tsFlags = 0
        | BGFX_SAMPLER_MIN_POINT
        | BGFX_SAMPLER_MAG_POINT
        | BGFX_SAMPLER_MIP_POINT
        | BGFX_SAMPLER_U_CLAMP
        | BGFX_SAMPLER_V_CLAMP
        | (sampled ? 0 : BGFX_TEXTURE_RT_WRITE_ONLY);
    return bgfx::createTexture2D(width, height, false, 1, format, tsFlags | flags);
}

/// Rebuild the view's GPU resources.
///
/// With \a keepShared everything that does not follow the viewport is left
/// in place — the shader programs, uniforms and stand-in textures, plus
/// the uploaded scene — and only the sized targets are recreated. That is
/// the resize path. Every creation below is guarded on the handle still
/// being invalid, so the kept handles are simply skipped, and the scene
/// caches repopulate through getMesh() as draws reference them.
///
/// Pass false whenever the programs themselves must change: a shader
/// generation bump, or an MSAA change (which re-decides m_oit and so which
/// program set exists at all).
void BGFXView::init(bool keepShared)
{
    if (keepShared)
        destroyTargets();
    else
        destroy();
#ifdef FC_RENDERER_STANDALONE
    // The sub-view rect while a renderSubViews submit is sizing us,
    // the canvas otherwise (docs/SplitViews.md sec 9.2).
    width = _BGFXLib.viewTargetWidth();
    height = _BGFXLib.viewTargetHeight();
    // The sampled scene color under MSAA becomes a multisampled
    // renderbuffer plus a resolve texture; the present pass samples
    // the resolve (WebGL2 backs both via renderbufferStorageMultisample
    // + blitFramebuffer).
    int samples = _BGFXLib.effectiveSamples(_BGFXLib.standaloneSamples);
    msaaSamples = samples;
#else
    width = uint16_t(_BGFXLib.viewWidth(widget));
    height = uint16_t(_BGFXLib.viewHeight(widget));

    // bgfx owns MSAA in its own offscreen target: prefer the preference
    // override (BGFXRenderer::setMSAASamples) over the host widget's GL
    // format, so an AntiAliasing change need not recreate the Qt view.
    int samples = _BGFXLib.effectiveSamples(
        _BGFXLib.desktopSamples >= 0 ? _BGFXLib.desktopSamples
                                     : widget->format().samples());
    msaaSamples = samples;
#endif
    // \a samples came through _BGFXLib.effectiveSamples above, which is
    // where a backend that has already failed to build multisampled
    // scene targets is held to one sample (docs/ThinClient.md sec
    // 8.10c). It is applied there, and not with a clamp here, so that
    // the frame path's "do the targets still match what was asked for"
    // test can ask the same question and get the same answer.
    FC_RENDER_LOG("bgfx: view init %ux%u msaa %d\n",
                  unsigned(width), unsigned(height), msaaSamples);
    shaderGen = _BGFXLib.shaderGeneration;
    // Re-judged at the bottom, against the pack this generation loads.
    shaderFailed = false;
    // Resolution of the scaled effect targets (reflection re-render, SSAO
    // resolve). effectScale clamps to [0.25, 1]; the targets and their
    // view rects use effW/effH while the main scene / geometry prepass use
    // width/height. The half-res volumetric follows the same pattern.
    effectScale = _BGFXLib.effectResolution;
    {
        float es = std::min(std::max(effectScale, 0.25f), 1.0f);
        effW = uint16_t(std::max(1, int(width * es + 0.5f)));
        effH = uint16_t(std::max(1, int(height * es + 0.5f)));
    }
    // SSAO resolve resolution is independent of effectScale (its own
    // Render_SSAOResolution): AO is resolution-sensitive, so it does not
    // share the reflection scale.
    ssaoScale = _BGFXLib.ssaoResolution;
    {
        float ss = std::min(std::max(ssaoScale, 0.25f), 1.0f);
        ssaoW = uint16_t(std::max(1, int(width * ss + 0.5f)));
        ssaoH = uint16_t(std::max(1, int(height * ss + 0.5f)));
    }
    uint64_t flags = 0;
    if (samples >= 8)
        flags = BGFX_TEXTURE_RT_MSAA_X8;
    else if (samples >= 4)
        flags = BGFX_TEXTURE_RT_MSAA_X4;
    else if (samples >= 2)
        flags = BGFX_TEXTURE_RT_MSAA_X2;
    else
        flags = BGFX_TEXTURE_RT;

    // The scene color stays sampleable for the water surface
    // refraction copy (and future screen-space effects).
    //
    // Floating point while colour managed: what this target holds is
    // then LINEAR light, and eight bits of linear light spend most of
    // their codes on highlights the eye cannot separate while banding
    // the darks it can. It also clips at one, which would throw away
    // exactly the headroom the exposure stage exists to recover. The
    // answer is resolved once, here, so every consumer sees one format
    // for the life of these targets.
    hdrScene = hdrSceneWanted();
    const bgfx::TextureFormat::Enum sceneFormat = hdrScene
        ? bgfx::TextureFormat::RGBA16F : bgfx::TextureFormat::RGBA8;
    bgfxColor = createTexture(sceneFormat, flags, true);
    //GL_DEPTH24_STENCIL8
    // NOTE: the MSAA levels are an enum in the RT flag nibble, not
    // orthogonal bits — masking BGFX_TEXTURE_RT out of them would
    // turn MSAA_X4 (0x3) into MSAA_X2 (0x2) and desync the depth
    // sample count from the color attachment's.
    // Sampleable, always: the ViewCaptureDepth encode reads this
    // attachment, and it must never be a REBUILD that makes it
    // readable. accumTex is life-sized, so a rebuild destroys the idle
    // temporal accumulation and zeroes accumFrames -- and latching the
    // demand on the first capture put that rebuild AFTER the run had
    // settled, where nothing waits for the average to re-converge:
    // frameComplete means every user shader compiled and every
    // deferred shape arrived, and says nothing about convergence.
    //
    // ! That is a real hazard and NOT a measured defect. It was
    // written to explain a 1-LSB drift on the raster/mode0 golden, and
    // that explanation was WRONG -- the image is byte-identical with
    // the latch, without it, and at the commit before the capture work
    // existed, and it is bit-stable across runs. The drift predates all
    // of this and is still unattributed. So do not reintroduce the
    // latch on the grounds that its cost was never observed; the reason
    // to build it up front is that a mid-run rebuild of the
    // accumulation is not something a capture should be able to cause,
    // whether or not a golden happens to show it.
    //
    // The cost is a write-only attachment becoming a plain sampleable
    // one, which is the same memory without MSAA -- and MSAA is off by
    // default (View3DInventorViewer::getNumSamples), analytic line
    // coverage having removed the reason it used to be mandatory. With
    // MSAA on it adds a resolve texture, which is the honest price of a
    // capture that works on every backend.
    //
    // ! Except that it does not exist: a MULTISAMPLED depth attachment
    // cannot be resolved, and bgfx refuses the framebuffer outright
    // unless such a texture is write-only or sampled per sample
    // ("Frame buffer depth MSAA texture cannot be resolved"). Built
    // sampleable always, every view asked for MSAA lost its
    // framebuffer, took the fallback below, and the session ran
    // without multisampling from then on -- on every backend, from
    // 2026-09-07 until somebody switched anti-aliasing on and looked.
    // So: sampleable without MSAA, which is the default and the case
    // the paragraph above is about, and write-only with it. A capture
    // of a multisampled view then has no depth to encode, and says so
    // (BGFXFrame, captureHasDepth) instead of reading one.
    depthSampleable = samples <= 1;
    bgfxDepth = createTexture(bgfx::TextureFormat::D24S8, flags,
                              depthSampleable);
    bgfx::Attachment attachment[2];
    // No mip chain on these render targets; the default resolve flag
    // (BGFX_RESOLVE_AUTO_GEN_MIPS) is also rejected for depth attachments.
    attachment[0].init(bgfxColor, bgfx::Access::Write, 0, 1, 0, BGFX_RESOLVE_NONE);
    attachment[1].init(bgfxDepth, bgfx::Access::Write, 0, 1, 0, BGFX_RESOLVE_NONE);
    // ! An exhausted handle pool must not be a crash. bgfx returns an
    // invalid handle from createTexture, and createFrameBuffer ASSERTS
    // on an invalid attachment ("Invalid texture attachment"), which in
    // a debug build is a SIGTRAP -- so running out of framebuffers took
    // the application down rather than costing a frame. Leaving the
    // scene framebuffer invalid is the outcome the frame path already
    // knows how to read: it bails to the host and Coin draws.
    if (bgfx::isValid(bgfxColor) && bgfx::isValid(bgfxDepth))
        bgfxFbo = bgfx::createFrameBuffer(2, attachment, true);
    else
        bgfxFbo = BGFX_INVALID_HANDLE;
    // Either pool can be the one that ran dry -- an invalid attachment
    // (textures) or an invalid framebuffer -- and both end here, so the
    // latch is read off the result rather than off which call failed.
    targetsFailed = !bgfx::isValid(bgfxFbo);
    // Before calling it a lost view: it may be the MULTISAMPLING that
    // could not be had rather than the memory (docs/ThinClient.md sec
    // 8.10c). On WebGL2 a multisampled RGBA16F attachment fails to
    // create while the capability bit says it would not, and every
    // browser viewer defaults to four samples -- so this branch was the
    // whole browser tier drawing nothing, once per frame, for ever,
    // while the log said only that a pool had run dry.
    //
    // Latched for the process and retried at once, because there is
    // nothing to be gained by discovering it again on the next view or
    // the next frame. The retry does NOT keep the shared resources: an
    // MSAA change re-decides m_oit and so which program set exists,
    // which is exactly what init(false) is for. Returning after it is
    // what makes this a retry rather than two half-built views.
    if (targetsFailed && msaaSamples > 1
            && !_BGFXLib.msaaTargetsUnavailable) {
        _BGFXLib.msaaTargetsUnavailable = true;
        // Which of the three was refused is the whole diagnosis, and
        // nothing else reports it: a release bgfx says nothing.
        FC_RENDER_WARN("bgfx: %dx MSAA scene targets could not be created on "
                       "this backend (colour %s, depth %s, framebuffer %s) -- "
                       "rebuilding without multisampling\n",
                       msaaSamples,
                       bgfx::isValid(bgfxColor) ? "made" : "REFUSED",
                       bgfx::isValid(bgfxDepth) ? "made" : "REFUSED",
                       bgfx::isValid(bgfxFbo) ? "made" : "REFUSED");
        init(false);
        return;
    }
    if (targetsFailed) {
        static bool warned = false;
        if (!warned) {
            warned = true;
            // The limits are compiled into bgfx (BGFX_CONFIG_MAX_*, set
            // in src/3rdParty/CMakeLists.txt) and a release bgfx says
            // nothing when a pool runs dry, so this line is the only
            // place a session with many 3D views learns which pool it
            // was and how big it is (register 709).
            const bgfx::Caps *caps = bgfx::getCaps();
            FC_RENDER_WARN("bgfx: out of render target handles (colour %s, depth %s, "
                           "framebuffer %s; the limits are %u framebuffers and %u "
                           "textures) -- this view falls back to Coin rendering. "
                           "Closing other 3D views frees them.\n",
                           bgfx::isValid(bgfxColor) ? "made" : "REFUSED",
                           bgfx::isValid(bgfxDepth) ? "made" : "REFUSED",
                           bgfx::isValid(bgfxFbo) ? "made" : "REFUSED",
                           unsigned(caps->limits.maxFrameBuffers),
                           unsigned(caps->limits.maxTextures));
        }
    }

    // The scene framebuffer is bound per view id per frame (the pass
    // map moves ids between passes from one frame to the next), so
    // there is deliberately no bind-the-whole-block loop here: it
    // would bind stale ids, and with a block narrower than NUM_VIEWS
    // it would reach into the next viewer's block.
    //
    // The discard target every unmarked pass maps to. 1x1 with its
    // own depth: a draw that lands here is clipped to a pixel of
    // scratch instead of the scene, so a mispredicted pass shows up
    // as missing pixels and a warning rather than corruption.
    sinkColor = bgfx::createTexture2D(1, 1, false, 1,
                                      bgfx::TextureFormat::RGBA8,
                                      BGFX_TEXTURE_RT);
    sinkDepth = bgfx::createTexture2D(1, 1, false, 1,
                                      bgfx::TextureFormat::D24S8,
                                      BGFX_TEXTURE_RT);
    {
        bgfx::TextureHandle sinkAtt[2] = {sinkColor, sinkDepth};
        sinkFbo = bgfx::createFrameBuffer(2, sinkAtt, true);
    }

    // Bloom (glow) chain. The quarter-res halo/blur pair is
    // demand-allocated by ensureEffect(EffectBloom); only the programs
    // and uniforms are built here, because bgfx shares those across
    // every view and relinking them is the expensive part.
    {
        ensureProgram(m_progBloomBright, "vs_fc_comp", "fs_fc_bloom_bright");
        ensureProgram(m_progBloomEmit, "vs_fc_mesh", "fs_fc_bloom_emit");
        ensureProgram(m_progBloomBlur, "vs_fc_comp", "fs_fc_bloom_blur");
        ensureProgram(m_progBloomApply, "vs_fc_comp", "fs_fc_bloom_apply");
        ensureUniform(s_texBloom, "s_texBloom", bgfx::UniformType::Sampler);
        ensureUniform(u_bloomParams, "u_bloomParams", bgfx::UniformType::Vec4);
        ensureUniform(u_bloomTexel, "u_bloomTexel", bgfx::UniformType::Vec4);
        ensureUniform(u_bloomBlur, "u_bloomBlur", bgfx::UniformType::Vec4);
    }

    // Visible sun disc along the directional scene light.
    ensureProgram(m_progSun, "vs_fc_comp", "fs_fc_sun");
    ensureUniform(u_sunParams, "u_sunParams", bgfx::UniformType::Vec4);

    // PBR environment drawn as the visible background.
    ensureProgram(m_progEnvBg, "vs_fc_comp", "fs_fc_env");

    // The present pass: the output colour transform, and standalone
    // also the only thing that puts the frame on the default backbuffer
    // (no Qt framebuffer to GL-blit into there).
    ensureProgram(m_progPresent, "vs_fc_comp", "fs_fc_present");
    ensureUniform(s_texScene, "s_texScene", bgfx::UniformType::Sampler);
    // The capture depth encode (readbackCapture). A program and a
    // sampler cost nothing until a capture asks for the pass, and
    // building them here keeps every program creation in one place.
    ensureProgram(m_progDepthEnc, "vs_fc_comp", "fs_fc_depthenc");
    ensureUniform(s_texSceneDepth, "s_texSceneDepth",
                  bgfx::UniformType::Sampler);
    ensureUniform(u_outputParams, "u_outputParams",
                  bgfx::UniformType::Vec4);
    // The other half of the same setting: the vertex stages decode
    // the authored 8-bit colour streams through it (fc_color.sh).
    ensureUniform(u_colorSpace, "u_colorSpace",
                  bgfx::UniformType::Vec4);

    ensureProgram(m_progMesh, "vs_fc_mesh", "fs_fc_mesh");
    ensureProgram(m_progFlat, "vs_fc_flat", "fs_fc_flat");
    ensureProgram(m_progMeshClip, "vs_fc_mesh_clip", "fs_fc_mesh_clip");
    ensureProgram(m_progFlatClip, "vs_fc_flat_clip", "fs_fc_flat_clip");
    ensureProgram(m_progMeshTex, "vs_fc_mesh_tex", "fs_fc_mesh_tex");
    ensureProgram(m_progMeshTexClip, "vs_fc_mesh_tex_clip",
                  "fs_fc_mesh_tex_clip");
    ensureUniform(s_texColor, "s_texColor", bgfx::UniformType::Sampler);
    ensureUniform(u_texMatrix, "u_texMatrix", bgfx::UniformType::Mat4);
    ensureUniform(u_texParams, "u_texParams", bgfx::UniformType::Vec4);
    ensureUniform(u_texBlendColor, "u_texBlendColor", bgfx::UniformType::Vec4);

    // Thick lines: instanced screen-space quad expansion (there is no
    // fixed-function line width in modern APIs). Without instancing
    // support every line falls back to 1px primitives.
    m_instancing =
        (bgfx::getCaps()->supported & BGFX_CAPS_INSTANCING) != 0;
    // Publish the capability so geometry producers (Part tessellation)
    // know whether shared-instance scene structure will actually batch.
    Render::Renderer::setInstancingHint(m_instancing);
    if (m_instancing) {
        // Cross-object instancing: identical placements of one shared
        // geometry cache (Link arrays) collapse into a single
        // instanced submit carrying {model matrix, diffuse} per
        // instance.
        ensureProgram(m_progMeshInst, "vs_fc_mesh_inst", "fs_fc_mesh");
        ensureProgram(m_progMeshInstTex, "vs_fc_mesh_tex_inst",
                      "fs_fc_mesh_tex");
        ensureUniform(u_instParams, "u_instParams", bgfx::UniformType::Vec4);
        ensureProgram(m_progLine, "vs_fc_line", "fs_fc_line");
        ensureProgram(m_progLineClip, "vs_fc_line_clip",
                      "fs_fc_line_clip");
        if (lineCoverageOff())
            ensureProgram(m_progLinePlain, "vs_fc_line", "fs_fc_flat");
        ensureProgram(m_progLinePat, "vs_fc_line_pat", "fs_fc_line_pat");
        ensureProgram(m_progLinePatClip, "vs_fc_line_pat_clip",
                      "fs_fc_line_pat_clip");
        ensureProgram(m_progLineSdf, "vs_fc_line_sdf", "fs_fc_line_sdf");
        ensureProgram(m_progLineSdfClip, "vs_fc_line_sdf_clip",
                      "fs_fc_line_sdf_clip");
        ensureProgram(m_progPointSdf, "vs_fc_point_sdf",
                      "fs_fc_point_sdf");
        ensureProgram(m_progPointSdfClip, "vs_fc_point_sdf_clip",
                      "fs_fc_point_sdf_clip");
        ensureProgram(m_progPoint, "vs_fc_point", "fs_fc_flat");
        ensureProgram(m_progPointClip, "vs_fc_point_clip", "fs_fc_flat_clip");
        ensureProgram(m_progMarker, "vs_fc_marker", "fs_fc_marker");
        ensureProgram(m_progMarkerClip, "vs_fc_marker_clip",
                      "fs_fc_marker_clip");
        ensureUniform(s_markerAtlas, "s_markerAtlas",
                      bgfx::UniformType::Sampler);
        LineQuadVertex::init();
        static const LineQuadVertex quad[4] = {
            {0.0f, -1.0f, 0.0f}, {0.0f, 1.0f, 0.0f},
            {1.0f, -1.0f, 0.0f}, {1.0f, 1.0f, 0.0f},
        };
        static const uint16_t quadIndices[6] = {0, 1, 2, 1, 3, 2};
        m_lineQuadVb = bgfx::createVertexBuffer(
            bgfx::makeRef(quad, sizeof(quad)),
            LineQuadVertex::ms_layout);
        m_lineQuadIb = bgfx::createIndexBuffer(
            bgfx::makeRef(quadIndices, sizeof(quadIndices)));
    }

    // Section caps: the cap quad fill with hatch texture modulation.
    // The stencil mark and cleanup passes reuse the flat programs.
    ensureProgram(m_progCap, "vs_fc_cap", "fs_fc_cap");
    ensureProgram(m_progCapClip, "vs_fc_cap_clip", "fs_fc_cap_clip");
    ensureUniform(s_texHatch, "s_texHatch", bgfx::UniformType::Sampler);
    // 1x1 white stand-in so the cap program samples neutrally when
    // hatching is disabled (and for the stencil cleanup pass).
    //
    // ! Guarded, like every LifeProgram creation on this path must be.
    // A keepShared init runs only destroyTargets(), which sweeps
    // LifeSized and leaves LifeProgram handles live -- so an
    // unguarded create here overwrites a handle that still owns its
    // texture, and the old one is orphaned for the life of the
    // process. Cheap at 1x1; the same omission cost 50MB a resize on
    // the bulb shadow atlas below.
    static const uint32_t white = 0xffffffff;
    if (!bgfx::isValid(m_whiteTex))
        m_whiteTex = bgfx::createTexture2D(1, 1, false, 1,
            bgfx::TextureFormat::RGBA8, 0,
            bgfx::copy(&white, sizeof(white)));
    // 1x1 fully transparent black: a stand-in whose *coverage* is
    // zero, for debug binds where the white texture would read as a
    // target full of opaque white (RenderDebug mode 9).
    static const uint32_t black = 0x00000000;
    if (!bgfx::isValid(m_blackTex))
        m_blackTex = bgfx::createTexture2D(1, 1, false, 1,
            bgfx::TextureFormat::RGBA8, 0,
            bgfx::copy(&black, sizeof(black)));
    CapVertex::init();

    // PBR: the mesh programs always carry the environment sampler
    // (the branch is uniform-selected); a 1x1 black cube stands in
    // while PBR is off or unavailable. The real environment is built
    // on demand (ensureEnvironment).
    ensureUniform(s_texEnv, "s_texEnv", bgfx::UniformType::Sampler);
    ensureUniform(u_pbrParams, "u_pbrParams", bgfx::UniformType::Vec4);
    ensureUniform(u_matcapParams, "u_matcapParams", bgfx::UniformType::Vec4);
    ensureUniform(u_matcapDir, "u_matcapDir", bgfx::UniformType::Vec4);
    ensureUniform(u_envSH, "u_envSH", bgfx::UniformType::Vec4, kEnvSH);
    // Bump mapping of the textured mesh programs (unit 2; the 1x1
    // white cap texture stands in when a draw has no bump map).
    ensureUniform(s_texBump, "s_texBump", bgfx::UniformType::Sampler);
    ensureUniform(u_bumpParams, "u_bumpParams", bgfx::UniformType::Vec4);
    // Machined surface finish of the mesh programs (all of them, not
    // just the textured ones: the pattern is procedural over object
    // space and needs no texture coordinates).
    // An array: entry 0 is the draw's own finish, and a per-face-finished
    // draw fills the rest with its palette (Render::MaxFinishPalette
    // must match the shader's FC_FINISH_PALETTE).
    ensureUniform(u_finishParams, "u_finishParams", bgfx::UniformType::Vec4,
                  Render::MaxFinishPalette);
    // Where each of those entries lies, when the face's frame cannot
    // say: a screw thread's axis and the band of it the thread covers.
    ensureUniform(u_finishExtent, "u_finishExtent", bgfx::UniformType::Vec4,
                  Render::MaxFinishPalette);
    // The projection frames that finish is laid out in: three vec4 per
    // frame, entry 0 the draw's own. Kind 0 is the unframed frame --
    // the triplanar projection that predates these -- so a zero upload
    // reads as the old behaviour. Render::MaxFramePalette must match
    // the shader's FC_FRAME_PALETTE.
    ensureUniform(u_frameParams, "u_frameParams", bgfx::UniformType::Vec4,
                  Render::MaxFramePalette * 3);
    // Emissive/occlusion material maps of the textured mesh programs
    // (units 4/5; u_texParams.zw flag their presence, the white
    // stand-in is never sampled).
    ensureUniform(s_texEmissive, "s_texEmissive", bgfx::UniformType::Sampler);
    ensureUniform(s_texOcclusion, "s_texOcclusion",
                  bgfx::UniformType::Sampler);
    // Metallic-roughness map at unit 6; u_pbrParams.x = 2 flags it.
    ensureUniform(s_texMetallicRoughness, "s_texMetallicRoughness",
                  bgfx::UniformType::Sampler);
    // Per-face texture palette at unit 10: an array texture whose
    // layers are the images the draw's faces carry. Bound on every mesh
    // draw, with the 1x1 white array below standing in for the draws
    // (almost all of them) whose faces carry none.
    ensureUniform(s_texFace, "s_texFace", bgfx::UniformType::Sampler);
    ensureUniform(u_faceTexParams, "u_faceTexParams",
                  bgfx::UniformType::Vec4);
    if (!bgfx::isValid(m_whiteTexArray)
            && (bgfx::getCaps()->supported & BGFX_CAPS_TEXTURE_2D_ARRAY)) {
        static const uint32_t whitelayers[2] = {0xffffffff, 0xffffffff};
        m_whiteTexArray = bgfx::createTexture2D(
            1, 1, false, 2, bgfx::TextureFormat::RGBA8, 0,
            bgfx::copy(whitelayers, sizeof(whitelayers)));
    }

    // Shadows: variance moments rendered from the scene light of the
    // Shadow draw style (unit 3 of the mesh programs; the white
    // stand-in reads as fully lit). Needs a renderable two-channel
    // float format.
    ensureUniform(s_texShadow, "s_texShadow", bgfx::UniformType::Sampler);
    // Screen-space AO at unit 9 of the mesh programs: the AO chain
    // result, multiplied into their ambient/headlight/IBL terms
    // only (the white stand-in reads as unoccluded).
    ensureUniform(s_texAOScreen, "s_texAOScreen", bgfx::UniformType::Sampler);
    ensureUniform(u_shadowParams, "u_shadowParams", bgfx::UniformType::Vec4);
    ensureUniform(u_lightDir, "u_lightDir", bgfx::UniformType::Vec4);
    ensureUniform(u_lightPos, "u_lightPos", bgfx::UniformType::Vec4);
    ensureUniform(u_lightColor, "u_lightColor", bgfx::UniformType::Vec4);
    ensureUniform(u_shadowMatrix, "u_shadowMatrix", bgfx::UniformType::Mat4);
    ensureUniform(u_evsm, "u_evsm", bgfx::UniformType::Vec4);
    ensureUniform(u_localLight, "u_localLight", bgfx::UniformType::Vec4,
                  kLocalLights);
    ensureUniform(u_localLightColor, "u_localLightColor",
                  bgfx::UniformType::Vec4, kLocalLights);
    ensureUniform(u_viewLight, "u_viewLight", bgfx::UniformType::Vec4,
                  kViewLights);
    ensureUniform(u_viewLightColor, "u_viewLightColor",
                  bgfx::UniformType::Vec4, kViewLights);
    ensureUniform(u_viewLightAtt, "u_viewLightAtt", bgfx::UniformType::Vec4,
                  kViewLights);
    // EVSM: the moments store an exponential warp of the light
    // window depth (exp(c z), exp(c z)^2), which curbs VSM's light
    // bleeding at overlapping occluders. RG32F carries the classic
    // c = 42 warp; the RG16F fallback must keep exp(2 c) inside
    // half-float range, so its warp is much weaker (c = 5 — better
    // than plain VSM, worse than fp32).
    auto shadowFormat = bgfx::TextureFormat::RG32F;
    shadowWarp = 42.0f;
    m_shadow = (bgfx::getCaps()->formats[shadowFormat]
                & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER) != 0;
    // Drop to RG16F both when RG32F is not framebuffer-capable AND when it
    // is renderable but not linearly filterable (WebGL without
    // OES_texture_float_linear -- common on mobile): under the VSM's
    // linear sampling an unfilterable float32 map reads back black (whole
    // scene shadowed), and point-sampling it instead speckles the
    // terminator. RG16F stays linearly filtered there (half-float linear
    // is widely supported), so the moments keep smoothing cleanly. Its
    // fp16 (z, z^2) lacks precision, so this path always runs the EVSM
    // warp (c = 5) rather than plain (z, z^2) moments.
    if (!m_shadow || shadowFloat32NotFilterable()) {
        shadowFormat = bgfx::TextureFormat::RG16F;
        shadowWarp = 5.0f;
        m_shadowForceWarp = true;
        m_shadow = (bgfx::getCaps()->formats[shadowFormat]
                    & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER) != 0;
    }
    if (m_shadow) {
        this->shadowFormat = shadowFormat;
        shadowSize = 0;  // targets created on first use
        ensureProgram(m_progShadow, "vs_fc_shadow", "fs_fc_shadow");
        ensureProgram(m_progShadowClip, "vs_fc_shadow_clip",
                      "fs_fc_shadow_clip");
        if (m_instancing)
            ensureProgram(m_progShadowInst, "vs_fc_shadow_inst",
                          "fs_fc_shadow");
        ensureProgram(m_progShadowBlur, "vs_fc_comp", "fs_fc_shadow_blur");
        ensureUniform(u_shadowBlur, "u_shadowBlur", bgfx::UniformType::Vec4);
        // Glass shadow tint: glass casters render their light
        // transmittance into a color map beside the moments
        // (multiplicative; receivers sample it at unit 7).
        // The tiles store PLAIN (z, z^2) moments, so they take the
        // directional map's resolved format: RG32F wherever it is
        // renderable and linearly filterable. fp16 moments made the
        // Chebyshev variance (mo.y - mo.x^2, a cancellation of two
        // nearly equal numbers) drown in quantization noise near
        // contacts — a resolution-independent speckle band hugging
        // every contact terminator. The RG16F fallback (mobile
        // WebGL without float32-linear) compensates with a raised
        // variance floor (bulbShadowConf.w).
        //
        // The atlas itself is demand-allocated by
        // ensureEffect(EffectBulbShadow) -- 50MB of a fixed 2048x2048
        // that a scene with no shadow-casting bulb never touches.
        ensureUniform(s_texBulbTint, "s_texBulbTint",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texBulbNear, "s_texBulbNear",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texBulbShadow, "s_texBulbShadow",
                      bgfx::UniformType::Sampler);
        ensureUniform(u_bulbShadowMtx, "u_bulbShadowMtx",
                      bgfx::UniformType::Mat4, kBulbShadowTiles);
        ensureUniform(u_bulbShadowConf, "u_bulbShadowConf",
                      bgfx::UniformType::Vec4, kLocalLights - kMediumSlots);
        ensureUniform(u_bulbShadowRot, "u_bulbShadowRot",
                      bgfx::UniformType::Mat4);
        ensureProgram(m_progShadowTint, "vs_fc_shadow", "fs_fc_shadow_tint");
        ensureProgram(m_progShadowTintClip, "vs_fc_shadow_clip",
                      "fs_fc_shadow_tint_clip");
        ensureUniform(s_texShadowTint, "s_texShadowTint",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texShadowNear, "s_texShadowNear",
                      bgfx::UniformType::Sampler);
    }
    static const uint32_t blackCube[6] = {0, 0, 0, 0, 0, 0};
    if (!bgfx::isValid(m_dummyEnvTex))
        m_dummyEnvTex = bgfx::createTextureCube(1, false, 1,
            bgfx::TextureFormat::RGBA8, 0,
            bgfx::copy(blackCube, sizeof(blackCube)));

    ensureUniform(u_matColor, "u_matColor", bgfx::UniformType::Vec4);
    ensureUniform(u_matEmissive, "u_matEmissive", bgfx::UniformType::Vec4);
    ensureUniform(u_matSpecular, "u_matSpecular", bgfx::UniformType::Vec4);
    ensureUniform(u_ambient, "u_ambient", bgfx::UniformType::Vec4);
    ensureUniform(u_envAmbient, "u_envAmbient", bgfx::UniformType::Vec4);
    ensureUniform(u_params, "u_params", bgfx::UniformType::Vec4);
    ensureUniform(u_polyOffset, "u_polyOffset", bgfx::UniformType::Vec4);
    ensureUniform(u_clipParams, "u_clipParams", bgfx::UniformType::Vec4);
    ensureUniform(u_clipPlanes, "u_clipPlanes", bgfx::UniformType::Vec4,
                  Render::Material::MaxClipPlanes);
    ensureUniform(u_linePattern, "u_linePattern", bgfx::UniformType::Vec4);

    // Weighted-blended OIT for the transparent bucket. Needs
    // independent per-target blending and half-float render targets
    // (the WebGL2-compatible set); with MSAA the formats must also
    // be multisample-framebuffer capable. Unavailable -> the
    // transparent view falls back to bbox-sorted alpha blending as
    // before.
    const auto *caps = bgfx::getCaps();
    const uint32_t oitFmtCaps = samples > 1
        ? BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER_MSAA
        : BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER;
    m_oit = (caps->supported & BGFX_CAPS_BLEND_INDEPENDENT)
        && (caps->formats[bgfx::TextureFormat::RGBA16F] & oitFmtCaps)
        && (caps->formats[bgfx::TextureFormat::R16F] & oitFmtCaps)
        && !getenv("FC_BGFX_DEBUG_NO_OIT");
    if (m_oit) {
        // With MSAA the accum/reveal targets carry the scene's
        // sample count (all attachments of the OIT framebuffer must
        // match the shared multisampled depth). Created *without*
        // BGFX_TEXTURE_RT_WRITE_ONLY they get both a multisampled
        // renderbuffer and a single-sample resolve texture; bgfx
        // resolves automatically when the transparent view's
        // framebuffer is switched away (before the composite view),
        // so the composite pass samples the resolved images.
        const uint64_t oitFlags = 0
            | flags
            | BGFX_SAMPLER_MIN_POINT
            | BGFX_SAMPLER_MAG_POINT
            | BGFX_SAMPLER_MIP_POINT
            | BGFX_SAMPLER_U_CLAMP
            | BGFX_SAMPLER_V_CLAMP;
        oitAccum = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::RGBA16F, oitFlags);
        oitReveal = bgfx::createTexture2D(width, height, false, 1,
            bgfx::TextureFormat::R16F, oitFlags);
        // Accumulation renders against the scene depth (test only,
        // no write), so the OIT framebuffer shares bgfxDepth.
        bgfx::Attachment att[3];
        att[0].init(oitAccum, bgfx::Access::Write, 0, 1, 0,
                    BGFX_RESOLVE_NONE);
        att[1].init(oitReveal, bgfx::Access::Write, 0, 1, 0,
                    BGFX_RESOLVE_NONE);
        att[2].init(bgfxDepth, bgfx::Access::Write, 0, 1, 0,
                    BGFX_RESOLVE_NONE);
        oitFbo = bgfx::createFrameBuffer(3, att, false);
        ensureProgram(m_progMeshOit, "vs_fc_mesh", "fs_fc_mesh_oit");
        ensureProgram(m_progMeshOitClip, "vs_fc_mesh_clip",
                      "fs_fc_mesh_oit_clip");
        ensureProgram(m_progMeshOitTex, "vs_fc_mesh_tex",
                      "fs_fc_mesh_oit_tex");
        ensureProgram(m_progMeshOitTexClip, "vs_fc_mesh_tex_clip",
                      "fs_fc_mesh_oit_tex_clip");
        if (m_instancing) {
            // WBOIT accumulation is order-independent, so transparent
            // instance groups are legal — but only while OIT runs
            // (the sorted fallback needs per-draw depth keys).
            ensureProgram(m_progMeshInstOit, "vs_fc_mesh_inst",
                          "fs_fc_mesh_oit");
            ensureProgram(m_progMeshInstOitTex, "vs_fc_mesh_tex_inst",
                          "fs_fc_mesh_oit_tex");
        }
        ensureProgram(m_progComp, "vs_fc_comp", "fs_fc_comp");
        ensureUniform(s_texAccum, "s_texAccum", bgfx::UniformType::Sampler);
        ensureUniform(s_texReveal, "s_texReveal", bgfx::UniformType::Sampler);
    }

    // Render debugging buffer visualization (docs/RenderDebug.md).
    ensureProgram(m_progDebug, "vs_fc_comp", "fs_fc_debug");
    ensureUniform(u_debugParams, "u_debugParams", bgfx::UniformType::Vec4);
    ensureProgram(m_progDebugScene, "vs_fc_debug_scene", "fs_fc_debug_scene");
    ensureProgram(m_progDebugSceneClip, "vs_fc_debug_scene_clip",
                  "fs_fc_debug_scene_clip");
    ensureUniform(s_texDebugScene, "s_texDebugScene",
                  bgfx::UniformType::Sampler);

    // SSAO: depth+normal prepass + AO generation/blur targets, all
    // non-MSAA at viewport size (the multiply pass samples at pixel
    // centers under MSAA). Needs renderable-and-samplable RGBA16F
    // (the WebGL2 float-buffer set, like OIT) and R8.
    m_ssao = (caps->formats[bgfx::TextureFormat::RGBA16F]
                  & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER)
        && (caps->formats[bgfx::TextureFormat::R8]
                & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER);
    if (m_ssao) {
        // The targets themselves -- the prepass pair, the AO chain, the
        // GTAO pyramid and the glass interval, ~98MB at 1080p -- are
        // demand-allocated by updateEffect(EffectSSAO). Only the
        // programs and uniforms are built here, as everywhere else.
        ensureProgram(m_progGtaoDepth, "vs_fc_comp", "fs_fc_gtao_depths");
        static const char *const mipSamplerNames[kAOMipLevels] = {
            "s_texAOMip1", "s_texAOMip2", "s_texAOMip3",
            "s_texAOMip4", "s_texAOMip5", "s_texAOMip6"};
        for (int m = 0; m < kAOMipLevels; ++m)
            ensureUniform(s_texAOMip[m], mipSamplerNames[m],
                          bgfx::UniformType::Sampler);

        ensureProgram(m_progPrepass, "vs_fc_prepass", "fs_fc_prepass");
        ensureProgram(m_progPrepassClip, "vs_fc_prepass_clip",
                      "fs_fc_prepass_clip");
        ensureProgram(m_progPrepassSolid, "vs_fc_prepass",
                      "fs_fc_prepass_solid");
        // Medium interval depth writers: prepass layout with the
        // body's appearance slot in .x.
        ensureProgram(m_progMedDepth, "vs_fc_prepass", "fs_fc_meddepth");
        ensureProgram(m_progMedDepthClip, "vs_fc_prepass_clip",
                      "fs_fc_meddepth_clip");
        ensureUniform(u_mediumSlot, "u_mediumSlot", bgfx::UniformType::Vec4);
        if (m_instancing) {
            ensureProgram(m_progPrepassInst, "vs_fc_prepass_inst",
                          "fs_fc_prepass");
            ensureProgram(m_progPrepassSolidInst, "vs_fc_prepass_inst",
                          "fs_fc_prepass_solid");
        }
        ensureProgram(m_progSsao, "vs_fc_comp", "fs_fc_ssao");
        ensureProgram(m_progGtao, "vs_fc_comp", "fs_fc_gtao");
        ensureProgram(m_progGtaoBlur, "vs_fc_comp", "fs_fc_gtao_blur");
        ensureProgram(m_progSsaoBlur, "vs_fc_comp", "fs_fc_ssao_blur");
        // Cavity shares the prepass resources, so it is built with them
        // (m_ssao gates the whole block); the pass itself is gated by
        // its own config in render().
        ensureProgram(m_progCavity, "vs_fc_comp", "fs_fc_cavity");
        ensureUniform(u_cavityParams, "u_cavityParams",
                      bgfx::UniformType::Vec4);
        ensureUniform(u_cavityParams2, "u_cavityParams2",
                      bgfx::UniformType::Vec4);
        ensureUniform(s_texNormalZ, "s_texNormalZ",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texAONoise, "s_texAONoise",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texAO, "s_texAO", bgfx::UniformType::Sampler);
        ensureUniform(u_aoParams, "u_aoParams", bgfx::UniformType::Vec4);
        ensureUniform(u_aoParams2, "u_aoParams2", bgfx::UniformType::Vec4);
        ensureUniform(u_aoKernel, "u_aoKernel", bgfx::UniformType::Vec4,
                      kAOSamples);
    }

    // Volumetric light shafts: the half-res raymarch reads the SSAO
    // prepass depth (ray end) and the shadow moments (light
    // visibility), so it needs both resource sets. Point-sampled —
    // the apply pass does its own bilateral 4-tap upsample.
    m_vol = m_ssao && m_shadow;
    if (m_vol) {
        // The raymarch pair, its history pair and the water/cloud/fire
        // interval targets are demand-allocated together by
        // ensureEffect(EffectVolumetric) -- they are the single
        // largest block a view owns (~166MB at 1080p) and none of it
        // is touched while Render_Volumetric is off. Programs and
        // uniforms are built here as usual.
        ensureProgram(m_progVol, "vs_fc_comp", "fs_fc_volume");
        ensureProgram(m_progVolAccum, "vs_fc_comp", "fs_fc_volume_accum");
        ensureUniform(s_texVolFront, "s_texVolFront",
                      bgfx::UniformType::Sampler);
        ensureProgram(m_progVolApply, "vs_fc_comp", "fs_fc_volume_apply");
        ensureUniform(s_texVol, "s_texVol", bgfx::UniformType::Sampler);
        ensureUniform(u_volParams, "u_volParams", bgfx::UniformType::Vec4);
        ensureUniform(u_volMedium, "u_volMedium", bgfx::UniformType::Vec4);
        ensureUniform(u_volTexel, "u_volTexel", bgfx::UniformType::Vec4);

        ensureProgram(m_progVolExt, "vs_fc_comp", "fs_fc_volume_ext");
        ensureUniform(s_texWaterFront, "s_texWaterFront",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texWaterBack, "s_texWaterBack",
                      bgfx::UniformType::Sampler);
        ensureUniform(u_waterSigma, "u_waterSigma", bgfx::UniformType::Vec4,
                      kMediumSlots);
        // Water caustics: a fullscreen light-space pattern splat
        // over the prepass surfaces inside the water interval.
        ensureProgram(m_progCaustics, "vs_fc_comp", "fs_fc_caustics");
        ensureUniform(u_causticParams, "u_causticParams",
                      bgfx::UniformType::Vec4, kMediumSlots);
        ensureUniform(s_texCloudFront, "s_texCloudFront",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texCloudBack, "s_texCloudBack",
                      bgfx::UniformType::Sampler);
        ensureUniform(u_cloudParams, "u_cloudParams", bgfx::UniformType::Vec4,
                      kMediumSlots);
        ensureUniform(s_texFireFront, "s_texFireFront",
                      bgfx::UniformType::Sampler);
        ensureUniform(s_texFireBack, "s_texFireBack",
                      bgfx::UniformType::Sampler);
        ensureUniform(u_fireParams, "u_fireParams", bgfx::UniformType::Vec4,
                      kMediumSlots);
        ensureUniform(u_fireParams2, "u_fireParams2", bgfx::UniformType::Vec4,
                      kMediumSlots);
        ensureUniform(u_fireFrame, "u_fireFrame", bgfx::UniformType::Mat4,
                      kMediumSlots);
        ensureUniform(u_fountainParams, "u_fountainParams",
                      bgfx::UniformType::Vec4, kMediumSlots);
        ensureUniform(u_fountainFrame, "u_fountainFrame",
                      bgfx::UniformType::Mat4, kMediumSlots);
    }

    // Water surface refraction: the scene color copies into a
    // linearly-sampled texture the surface shader offsets into.
    // Independent of the volumetric resource sets.
    // Matched to the scene colour it copies -- an 8-bit copy of a
    // floating point scene would clip the refraction back down.
    sceneCopyTex = bgfx::createTexture2D(width, height, false, 1,
        hdrScene ? bgfx::TextureFormat::RGBA16F
                 : bgfx::TextureFormat::RGBA8,
        BGFX_TEXTURE_RT
        | BGFX_SAMPLER_MIP_POINT
        | BGFX_SAMPLER_U_CLAMP | BGFX_SAMPLER_V_CLAMP);
    sceneCopyFbo = bgfx::createFrameBuffer(1, &sceneCopyTex, false);
    ensureProgram(m_progWaterCopy, "vs_fc_comp", "fs_fc_copy");
    ensureProgram(m_progWater, "vs_fc_mesh", "fs_fc_water");
    ensureUniform(s_texScene, "s_texScene", bgfx::UniformType::Sampler);
    ensureUniform(s_texRefl, "s_texRefl", bgfx::UniformType::Sampler);
    ensureUniform(u_waterSurf, "u_waterSurf", bgfx::UniformType::Vec4);
    ensureUniform(u_waterAbsorb, "u_waterAbsorb", bgfx::UniformType::Vec4);
    ensureUniform(u_waterRipple, "u_waterRipple", bgfx::UniformType::Vec4);
    ensureUniform(u_waterSplash, "u_waterSplash", bgfx::UniformType::Vec4,
                  kMediumSlots);
    // The surface shader's refraction depth reject samples the SSAO
    // prepass; without those resources the sampler uniform still
    // has to exist for the (disabled) stage binding.
    ensureUniform(s_texNormalZ, "s_texNormalZ", bgfx::UniformType::Sampler);

    // Glass surface: refraction from the same scene copy, plus the
    // absorption interval targets of the SSAO resource set (the
    // glass pass is gated on both).
    ensureProgram(m_progGlass, "vs_fc_mesh", "fs_fc_glass");
    ensureUniform(s_texGlassFront, "s_texGlassFront",
                  bgfx::UniformType::Sampler);
    ensureUniform(s_texGlassBack, "s_texGlassBack",
                  bgfx::UniformType::Sampler);
    ensureUniform(u_glassParams, "u_glassParams", bgfx::UniformType::Vec4);
    ensureUniform(u_glassTint, "u_glassTint", bgfx::UniformType::Vec4);
    ensureUniform(s_texLineSdf, "s_texLineSdf",
                  bgfx::UniformType::Sampler);
    ensureUniform(s_texLineSdfAux, "s_texLineSdfAux",
                  bgfx::UniformType::Sampler);

    // Ground/planar reflection. The mirrored-camera re-render target is
    // demand-allocated by ensureEffect(EffectReflection); the programs
    // and uniforms are built here.
    ensureProgram(m_progReflMedia, "vs_fc_comp", "fs_fc_refl_media");
    ensureProgram(m_progGroundRefl, "vs_fc_mesh", "fs_fc_groundrefl");
    // The shadow-only ground rides the same vertex program as both
    // of the above, for the same reason: one quad, one depth.
    ensureProgram(m_progGroundShadow, "vs_fc_mesh",
                  "fs_fc_groundshadow");
    // ... and the quad-less form of it, which needs the screen triangle
    // instead and the plane it is to find as a uniform.
    ensureProgram(m_progGroundShadowPlane, "vs_fc_comp",
                  "fs_fc_groundshadow_plane");
    ensureUniform(u_groundPlane, "u_groundPlane", bgfx::UniformType::Vec4);
    // The drawn ground's own mesh variants, which fade their rim out.
    ensureProgram(m_progGroundFade, "vs_fc_mesh", "fs_fc_mesh_ground");
    ensureProgram(m_progGroundFadeTex, "vs_fc_mesh_tex",
                  "fs_fc_mesh_ground_tex");
    ensureProgram(m_progGroundFadePrepass, "vs_fc_prepass",
                  "fs_fc_prepass_ground");
    ensureUniform(u_groundFadeU, "u_groundFadeU", bgfx::UniformType::Vec4);
    ensureUniform(u_groundFadeV, "u_groundFadeV", bgfx::UniformType::Vec4);
    ensureUniform(u_reflParams, "u_reflParams", bgfx::UniformType::Vec4);

    // Stateful particle resources (docs/RenderEngine.md §5.8).
    // Size-independent, so they are created once and kept across
    // the resize-driven rebuilds around them — hence the validity
    // guards rather than plain assignment.
    if (!bgfx::isValid(m_progPSimInit)) {
        ensureProgram(m_progPSimInit, "vs_fc_comp", "fs_fc_psim_init");
        ensureUniform(s_pstate0, "s_pstate0", bgfx::UniformType::Sampler);
        ensureUniform(s_pstate1, "s_pstate1", bgfx::UniformType::Sampler);
        ensureUniform(u_pgrid, "u_pgrid", bgfx::UniformType::Vec4);
        ensureUniform(u_pboxMin, "u_pboxMin", bgfx::UniformType::Vec4);
        ensureUniform(u_pboxMax, "u_pboxMax", bgfx::UniformType::Vec4);
        const uint16_t fmtCaps = bgfx::getCaps()->formats[
            bgfx::TextureFormat::RGBA32F];
        particleStateOk = bgfx::isValid(m_progPSimInit)
            && (fmtCaps & BGFX_CAPS_FORMAT_TEXTURE_FRAMEBUFFER) != 0;
        if (!particleStateOk)
            FC_RENDER_LOG("bgfx: no RGBA32F render target -- stateful "
                          "particle emitters fall back to stateless\n");
        ensureProgram(m_progPImpact, "vs_fc_pimpact", "fs_fc_pimpact");
        ensureUniform(s_pimpsrc, "s_pimpsrc", bgfx::UniformType::Sampler);
        ensureUniform(u_impactFrame, "u_impactFrame", bgfx::UniformType::Vec4);
        ensureUniform(u_impactNow, "u_impactNow", bgfx::UniformType::Vec4);
        ensureUniform(s_texImpact, "s_texImpact", bgfx::UniformType::Sampler);
        ensureUniform(u_waterImpact, "u_waterImpact", bgfx::UniformType::Vec4);
        ensureUniform(u_waterImpactCfg, "u_waterImpactCfg",
                      bgfx::UniformType::Vec4);
    }

    // The programs without which this view cannot draw the scene at
    // all. Every other program is a feature that degrades on its own
    // (an invalid handle makes bgfx drop the submit), but a missing
    // one of these means the stock shader pack is not the one this
    // build expects -- report it and tear the view back down, so the
    // frame path reports failure and the desktop composites through
    // Coin instead of showing an empty window.
    const struct { bgfx::ProgramHandle prog; const char *name; } core[] = {
        {m_progMesh, "fc_mesh"},
        {m_progFlat, "fc_flat"},
        {m_progMeshClip, "fc_mesh_clip"},
        {m_progFlatClip, "fc_flat_clip"},
        {m_progMeshTex, "fc_mesh_tex"},
        {m_progMeshTexClip, "fc_mesh_tex_clip"},
        {m_progCap, "fc_cap"},
        {m_progCapClip, "fc_cap_clip"},
#ifdef FC_RENDERER_STANDALONE
        // Nothing else copies the scene onto the backbuffer here. On
        // the desktop the GL blit does, so a missing present program
        // there costs the colour transform and nothing else.
        {m_progPresent, "fc_present"},
#endif
    };
    for (const auto &c : core) {
        if (bgfx::isValid(c.prog))
            continue;
        qCritical() << "bgfx: core program" << c.name
                    << "missing from the shader pack at"
                    << _BGFXLib.shaderPath().c_str()
                    << "- the renderer cannot draw";
        shaderFailed = true;
        shaderFailedDrain = true;
        destroy();
        return;
    }
}

bgfx::VertexBufferHandle BGFXView::whiteColors(int numVertices)
{
    if (numVertices > whiteColorCount) {
        if (bgfx::isValid(whiteColorVb))
            bgfx::destroy(whiteColorVb);
        whiteColorCount = std::max(numVertices, 4096);
        ColorVertex::init();
        const bgfx::Memory *mem =
            bgfx::alloc(uint32_t(whiteColorCount) * 4);
        memset(mem->data, 0xff, size_t(whiteColorCount) * 4);
        whiteColorVb = bgfx::createVertexBuffer(
            mem, ColorVertex::ms_layout);
    }
    return whiteColorVb;
}

/// Stream 2 (a_texcoord0) for a draw paired with a textured vertex
/// stage outside the texture path: the mesh's own coordinates when it
/// has any, under the identity texture matrix. A mesh with none leaves
/// the stream unbound, and only GL then reads the (0, 0) constant a
/// generated material saw before: on Vulkan an unbound attribute reads
/// the vertex position instead (see MatVertex in BGFXRendererP.h), so
/// treat what it carries as arbitrary rather than as zero.
void BGFXView::bindMeshTexCoord(GpuMesh *gpu, const Render::MeshData &mesh)
{
    gpu->geom->ensureTexCoord(mesh);
    if (bgfx::isValid(gpu->geom->texcoord))
        bgfx::setVertexBuffer(2, gpu->geom->texcoord);
    float texmat[16];
    bx::mtxIdentity(texmat);
    bgfx::setUniform(u_texMatrix, texmat);
}

void BGFXView::setMeshVertexBuffers(GpuMesh *gpu, const Render::MeshData &mesh)
{
    bgfx::setVertexBuffer(0, gpu->geom->vbh);
    bgfx::setVertexBuffer(1, bgfx::isValid(gpu->color)
                                 ? gpu->color
                                 : whiteColors(mesh.numVertices));
    // Per-face material stream, bound only when the mesh carries one:
    // draws without it leave a_color1/a_color2 unbound, and the shader
    // only reads them when u_matEmissive.w flags the stream in -- which
    // BGFXViewSubmit gates on this same handle being valid. It has to
    // stay that way: an unbound attribute is a constant on GL but the
    // vertex position on Vulkan, so the flag is the only thing keeping
    // geometry out of the material slots.
    if (bgfx::isValid(gpu->mats))
        bgfx::setVertexBuffer(3, gpu->mats);
}

void BGFXView::collectMeshes(const std::unordered_map<uint64_t, uint64_t> &kept,
                             const std::unordered_set<uint64_t> &gatedOnly)
{
    for (auto it = meshes.begin(); it != meshes.end();) {
        auto pub = kept.find(it->first);
        const bool stale =
            pub == kept.end() || gatedOnly.count(it->first)
            ? it->second.lastUsed + 2 < frame
            : (it->second.geom
               && it->second.generation != pub->second);
        if (stale) {
            it->second.destroy();
            it = meshes.erase(it);
        } else
            ++it;
    }
    // Geometries are shared behind the meshes, so their rule is
    // REFERENCE, not age: any geometry a surviving mesh points at
    // stays with it; the rest are orphans of swaps and publishes
    // and go after the same in-flight grace.
    std::unordered_set<const GpuGeometry *> referenced;
    referenced.reserve(meshes.size());
    for (const auto &m : meshes)
        if (m.second.geom)
            referenced.insert(m.second.geom);
    for (auto it = geometries.begin(); it != geometries.end();) {
        if (!referenced.count(&it->second)
                && it->second.lastUsed + 2 < frame) {
            it->second.destroy();
            it = geometries.erase(it);
        } else
            ++it;
    }
    for (auto it = textures.begin(); it != textures.end();) {
        if (it->second.lastUsed + 2 < frame) {
            it->second.destroy();
            it = textures.erase(it);
        } else
            ++it;
    }
    for (auto it = textureArrays.begin(); it != textureArrays.end();) {
        if (it->second.lastUsed + 2 < frame) {
            it->second.destroy();
            it = textureArrays.erase(it);
        } else
            ++it;
    }
}

void BGFXView::present()
{
    if (!bgfx::isValid(m_progPresent))
        return;
    // The transform this frame asked for, as the shader's own selector.
    // An out-of-range value passes the frame through in the shader, so
    // a snapshot written by a later build degrades rather than failing.
    float params[4] = {float(outputTransform),
                       std::max(outputExposure, 0.0f), 0.0f, 0.0f};
    bgfx::setUniform(u_outputParams, params);
    bgfx::setTexture(0, s_texScene, bgfxColor);
    fullscreen(ViewPresent, m_progPresent,
               BGFX_STATE_WRITE_RGB | BGFX_STATE_WRITE_A);
}

#ifndef FC_RENDERER_STANDALONE

bool BGFXView::writeDumpImage(const std::string &path,
                           const unsigned char *color,
                           int width, int height)
{
    auto ext = path.rfind('.');
    if (ext != std::string::npos
            && path.compare(ext, std::string::npos, ".ppm") == 0) {
        FILE *fp = fopen(path.c_str(), "wb");
        if (!fp)
            return false;
        fprintf(fp, "P6\n%d %d\n255\n", width, height);
        // Both are top-down: the caller has already applied whatever
        // flip its backend's origin called for.
        std::vector<unsigned char> row(size_t(width) * 3);
        for (int y = 0; y < height; ++y) {
            const unsigned char *src = color + size_t(y) * width * 4;
            for (int x = 0; x < width; ++x) {
                row[size_t(x)*3] = src[size_t(x)*4];
                row[size_t(x)*3 + 1] = src[size_t(x)*4 + 1];
                row[size_t(x)*3 + 2] = src[size_t(x)*4 + 2];
            }
            fwrite(row.data(), 1, row.size(), fp);
        }
        fclose(fp);
        return true;
    }
    QImage img(color, width, height, width * 4,
               QImage::Format_RGBA8888);
    return img.save(QString::fromStdString(path));
}

void BGFXView::blit(Render::RenderStats *stats,
          int dstX, int dstY, int dstH)
{
    (void)stats;
    // The composite is GL, all the way down: it wraps bgfx's colour and
    // depth attachments in a GL framebuffer and glBlitFramebuffers them
    // into the widget's. bgfx::getInternal only yields a GL texture
    // name while bgfx is running on GL -- on Metal it is an
    // id<MTLTexture>, which the FBO then reports as an incomplete
    // attachment. Nothing here can be salvaged for another backend, so
    // it stands aside and Coin draws the view instead.
    if (bgfx::getRendererType() != bgfx::RendererType::OpenGL
            && bgfx::getRendererType() != bgfx::RendererType::OpenGLES)
        return;
    // Only GL 1.1 is exported by Windows' opengl32, so the framebuffer entry
    // points below must be resolved against the current context rather than
    // called directly -- ELF systems get them from libGL and never noticed.
    // QOpenGLExtraFunctions (not the base QOpenGLFunctions set) is what
    // carries glBlitFramebuffer.
    auto *f = QOpenGLContext::currentContext()->extraFunctions();
    GLint prevFbo;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, (GLint *) &prevFbo);
    // With a colour transform selected, what belongs on screen is the
    // ENCODED frame the present pass wrote, not the linear scene colour.
    // Its handle is dropped whenever the group is released, which resets
    // the cache below (freeEffect), so the cached GL framebuffer can
    // never outlive the texture it wraps.
    const bool encoded = outputTransform != Render::OutputConfig::None
        && bgfx::isValid(presentTex);
    const bgfx::TextureHandle source = encoded ? presentTex : bgfxColor;
    if (hasFBO && blitSourceEncoded != encoded)
        hasFBO = false;
    if (!hasFBO) {
        hasFBO = true;
        blitSourceEncoded = encoded;
        GLuint colorBuffer = bgfx::getInternal(source);
        GLuint depthBuffer = bgfx::getInternal(bgfxDepth);
        blitColorId = colorBuffer;
        FC_RENDER_LOG("bgfx: blit cache create msaa %d color %u (isTex %d) "
                      "depth %u (isTex %d)\n", msaaSamples, colorBuffer,
                      int(glIsTexture(colorBuffer)), depthBuffer,
                      int(glIsTexture(depthBuffer)));
        // The sampleable scene color is a texture (with MSAA it is
        // bgfx's single-sample resolve texture, resolved by the
        // frame-end framebuffer restore), while the write-only depth
        // stays a renderbuffer — under MSAA their sample counts
        // differ, so the color and depth transfers use separate
        // read framebuffers.
        f->glGenFramebuffers(1, &fbo);
        f->glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        if (glIsTexture(colorBuffer))
            f->glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                                      GL_TEXTURE_2D, colorBuffer, 0);
        else
            f->glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                                         GL_RENDERBUFFER, colorBuffer);
        if (!checkFramebufferStatus()) {
            f->glBindFramebuffer(GL_FRAMEBUFFER, prevFbo);
            dropBlitCache();
            return;
        }
        f->glGenFramebuffers(1, &fboDepth);
        f->glBindFramebuffer(GL_FRAMEBUFFER, fboDepth);
        // The kind of attachment matters: `glFramebufferRenderbuffer`
        // handed a texture name attaches nothing, the framebuffer comes
        // out "incomplete, missing attachment" and every frame took the
        // failure path below -- measured on Windows/GL (RTX 2000 Ada,
        // 2026-09-09), ~430ms of a 450ms frame, and on a 17k-object
        // assembly the scene never survived to be drawn at all. That was
        // answered with glIsTexture(), which is no answer (below).
        // What bgfx made, from what this view asked of it: a sampleable
        // depth is a texture, a write-only one (MSAA, see the allocation)
        // has NO texture -- bgfx::getInternal hands out its renderbuffer.
        // glIsTexture() cannot tell: texture and renderbuffer names are
        // separate name spaces, and with MSAA the renderbuffer's number was
        // also some other texture's, so it was attached as that texture --
        // "incomplete attachment" (0x8cd6) on every frame, and the view
        // empty (bgfx GL, MSAA 4x, Windows, 2026-11-27). The other kind is
        // still tried if the driver refuses this one.
        auto attachDepth = [&](bool texture) {
            if (texture) {
                f->glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT,
                                          GL_TEXTURE_2D, depthBuffer, 0);
            }
            else {
                f->glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT,
                                             GL_RENDERBUFFER, depthBuffer);
                f->glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_STENCIL_ATTACHMENT,
                                             GL_RENDERBUFFER, depthBuffer);
            }
        };
        attachDepth(depthSampleable);
        // No color attachment: complete only with the draw/read
        // buffers off.
        glDrawBuffer(GL_NONE);
        glReadBuffer(GL_NONE);
        if (f->glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
            while (glGetError() != GL_NO_ERROR) {
            }
            // take the first attempt off before the second
            if (depthSampleable)
                f->glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_STENCIL_ATTACHMENT,
                                          GL_TEXTURE_2D, 0, 0);
            else {
                f->glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT,
                                             GL_RENDERBUFFER, 0);
                f->glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_STENCIL_ATTACHMENT,
                                             GL_RENDERBUFFER, 0);
            }
            attachDepth(!depthSampleable);
        }
        // A depth framebuffer the driver refuses costs the depth transfer,
        // not the frame. Dropping the whole cache here and returning left
        // the view EMPTY -- every frame, with MSAA on, where the depth is a
        // write-only multisampled target (bgfx GL, Windows, 2026-11-27).
        // Without depth the destination's depth is cleared in the view's
        // rect instead (below), as the readback composite does.
        const GLenum depthStatus = f->glCheckFramebufferStatus(GL_FRAMEBUFFER);
        if (depthStatus != GL_FRAMEBUFFER_COMPLETE) {
            static int logged = 0;
            if (logged++ < 2) {
                GLint rbSamples = -1, rbFormat = -1, rbW = -1, rbH = -1;
                const bool isRb = !depthSampleable && f->glIsRenderbuffer(depthBuffer);
                if (isRb) {
                    f->glBindRenderbuffer(GL_RENDERBUFFER, depthBuffer);
                    f->glGetRenderbufferParameteriv(GL_RENDERBUFFER,
                                                    GL_RENDERBUFFER_SAMPLES, &rbSamples);
                    f->glGetRenderbufferParameteriv(GL_RENDERBUFFER,
                                                    GL_RENDERBUFFER_INTERNAL_FORMAT, &rbFormat);
                    f->glGetRenderbufferParameteriv(GL_RENDERBUFFER,
                                                    GL_RENDERBUFFER_WIDTH, &rbW);
                    f->glGetRenderbufferParameteriv(GL_RENDERBUFFER,
                                                    GL_RENDERBUFFER_HEIGHT, &rbH);
                    f->glBindRenderbuffer(GL_RENDERBUFFER, 0);
                }
                FC_RENDER_WARN("bgfx: blit depth framebuffer status 0x%x, msaa %d, depth %u "
                               "(%s, samples %d, format 0x%x, %dx%d); "
                               "the frame is blitted without its depth\n",
                               depthStatus, msaaSamples, depthBuffer,
                               depthSampleable ? "a texture" : "a renderbuffer", rbSamples,
                               rbFormat, rbW, rbH);
            }
            while (glGetError() != GL_NO_ERROR) {
            }
            f->glBindFramebuffer(GL_FRAMEBUFFER, prevFbo);
            _BGFXLib.freeFBO(fboDepth);
            fboDepth = 0;
        }
    }

    // A sub-view lands at its rect of the destination surface; the
    // caller's y is top-left, GL's is bottom-left.
    const int dx0 = dstX;
    const int dy0 = dstH > 0 ? dstH - dstY - height : 0;
    f->glBindFramebuffer(GL_DRAW_FRAMEBUFFER, prevFbo);
    f->glBindFramebuffer(GL_READ_FRAMEBUFFER, fbo);
    f->glBlitFramebuffer(0, 0, width, height,
                         dx0, dy0, dx0 + width, dy0 + height,
                         GL_COLOR_BUFFER_BIT,
                         GL_NEAREST);
    if (glGetError() != GL_NO_ERROR) {
        static int logged = 0;
        if (logged++ < 4) {
            GLuint cb = bgfx::getInternal(bgfxColor);
            FC_RENDER_WARN("bgfx: blit color FAILED msaa %d readfbo %u "
                           "status 0x%x cached-color tex %u (isTex %d) "
                           "current-internal %u\n",
                           msaaSamples, fbo,
                           f->glCheckFramebufferStatus(GL_READ_FRAMEBUFFER),
                           blitColorId, int(glIsTexture(blitColorId)), cb);
        }
    }
    if (fboDepth) {
        f->glBindFramebuffer(GL_READ_FRAMEBUFFER, fboDepth);
        f->glBlitFramebuffer(0, 0, width, height,
                             dx0, dy0, dx0 + width, dy0 + height,
                             GL_DEPTH_BUFFER_BIT,
                             GL_NEAREST);
        checkGLError("blit depth");
    }
    else {
        // No depth to transfer: a CLEARED depth in the view's rect, so
        // Coin's chrome draws over the frame rather than testing against
        // what the last frame left (the readback composite's reasoning).
        // Scissored to the rect -- sub-views share the destination.
        f->glBindFramebuffer(GL_FRAMEBUFFER, prevFbo);
        GLboolean scissor = glIsEnabled(GL_SCISSOR_TEST);
        GLint box[4];
        glGetIntegerv(GL_SCISSOR_BOX, box);
        GLboolean depthMask = GL_TRUE;
        glGetBooleanv(GL_DEPTH_WRITEMASK, &depthMask);
        glEnable(GL_SCISSOR_TEST);
        glScissor(dx0, dy0, width, height);
        glDepthMask(GL_TRUE);
        glClear(GL_DEPTH_BUFFER_BIT);
        glDepthMask(depthMask);
        glScissor(box[0], box[1], box[2], box[3]);
        if (!scissor)
            glDisable(GL_SCISSOR_TEST);
        checkGLError("blit depth cleared");
    }

    f->glBindFramebuffer(GL_FRAMEBUFFER, prevFbo);
}
#endif // !FC_RENDERER_STANDALONE

// ---------------------------------------------------------------------
// The readback composite (docs/DeviceAdoption.md section 2)
//
// blit() above is the fast route and it is also the narrow one: it can
// only transfer a frame bgfx is holding as a GL texture, which is to
// say a frame bgfx drew on GL. Everything below is the wide route --
// read the finished frame back to the CPU, upload it into a GL texture,
// draw that. Slower by construction, and the only thing that works on a
// backend whose frame is an id<MTLTexture> or a VkImage.
//
// It is deliberately measurable step by step. Route D (Qt owns the
// device, bgfx adopts it) is the destination, and the case for paying
// its price -- a Qt private-API dependency -- rests on what this route
// costs. A number taken from a standalone probe is an argument; a
// number taken inside a real frame, on a real scene, is evidence.

#ifndef FC_RENDERER_STANDALONE

namespace
{

/// FC_BGFX_READBACK: 0 off, 1 (default) wherever the GL blit cannot
/// run, 2 always -- including on GL, which is the only way to compare
/// the two composites on one box, one scene and one camera.
int readbackMode()
{
    static const int mode = [] {
        const char *v = getenv("FC_BGFX_READBACK");
        return (v && *v) ? std::atoi(v) : 1;
    }();
    return mode;
}

/// A ceiling on the spin that waits for a copy (syncReadback). bgfx
/// normally fills a readback two frames out; if it has not by here,
/// something is wrong and a frame shown late beats an application that
/// stops.
const int kReadbackSyncMaxFrames = 8;

/// FC_BGFX_READBACK_VERIFY: how often to replace the frame with a
/// SYNTHETIC pattern and then go looking for that pattern in the
/// destination framebuffer. The value is a period in landed frames --
/// 1 probes every frame (the strongest form, and the screen shows
/// noise), 30 probes one frame in thirty. 0 or unset is off.
///
/// This exists because every instrument OUTSIDE the process is blind to
/// this composite. `QWidget::grab()` does not capture the 3D view's GL
/// content (a plain-Coin control grabs blank too);
/// `View3DInventorViewer::saveImage` is served by the backend's own
/// portable frame dump, so it produces the same picture whether the
/// composite runs or not; and a desktop screen capture needs a
/// permission the terminal may not hold. Two of those three answer with
/// a plausible PICTURE rather than with nothing, which is the more
/// dangerous failure. A timing column cannot tell a quad that drew the
/// scene from one that drew nothing either.
///
/// ! And the obvious in-process check cannot do it. Comparing the
/// destination against the buffer that was UPLOADED -- the first form
/// of this -- reported before and after both at 100.00% with a worst
/// channel delta of 0, unchanged at 34 degrees of camera rotation per
/// frame, which no real measurement of a framebuffer can do. Two
/// reasons, and the fix has to answer both. The two samples shared one
/// read path and one comparison source, so they could not disagree;
/// and an image compared against itself matches wherever both sides are
/// zero, which a failed glReadPixels guarantees, since it leaves the
/// destination buffer as the zeros it was allocated with.
///
/// So the pattern is DERIVED from a per-frame nonce at compare time,
/// never read back out of the buffer that was uploaded; nothing else in
/// the pipeline can produce it; and no channel of it is ever zero, so a
/// read that did not happen cannot match it.
int readbackVerifyPeriod()
{
    static const int period = [] {
        const char *v = getenv("FC_BGFX_READBACK_VERIFY");
        if (!v || !*v || *v == '0')
            return 0;
        const int n = std::atoi(v);
        return n > 0 ? n : 1;
    }();
    return period;
}

/// FC_BGFX_READBACK_DELAY: refuse to upload for the first N composite
/// frames, holding the view in the state it has before any copy has
/// landed. That state lasts about two frames in normal running, which
/// is too short to photograph from outside the process -- and it is
/// where a real defect lived: the composite returned without drawing
/// AND without clearing, so the viewport kept whatever uninitialized
/// content the widget's framebuffer happened to hold (black with a
/// stale block, on Windows) until the first copy arrived.
///
/// Every other instrument here looks past that window by construction:
/// the verify probes frames that LANDED, the timings average over a
/// second, and the picture legs take their shot after 40 warm-up
/// redraws. The defect was found by a person watching the window open.
/// This knob is what makes it reproducible without one.
int readbackDelayFrames()
{
    static const int n = [] {
        const char *v = getenv("FC_BGFX_READBACK_DELAY");
        return (v && *v) ? std::atoi(v) : 0;
    }();
    return n;
}

/// One texel of the probe pattern: a field keyed on (nonce, x, y), so
/// that finding it in the destination cannot be explained by anything
/// else having drawn there -- no scene, no clear, no stale frame.
///
/// Biased to 40..216 on every channel, which is not cosmetic. Black is
/// what a failed read leaves behind and what an untouched framebuffer
/// holds, and a pattern that is never black cannot be matched by
/// either.
inline void readbackProbeTexel(uint32_t nonce, int x, int y,
                               unsigned char *out)
{
    uint32_t h = nonce * 2654435761u
               ^ uint32_t(x) * 2246822519u
               ^ uint32_t(y) * 3266489917u;
    h ^= h >> 15;
    h *= 2246822519u;
    h ^= h >> 13;
    out[0] = (unsigned char)(40 + (h & 0xffu) * 176u / 255u);
    out[1] = (unsigned char)(40 + ((h >> 8) & 0xffu) * 176u / 255u);
    out[2] = (unsigned char)(40 + ((h >> 16) & 0xffu) * 176u / 255u);
    out[3] = 0xff;
}

/// FC_BGFX_READBACK_SLOTS: copies kept in flight. Three is the default
/// because bgfx fills a readback about two frames after the copy is
/// queued, so three keeps one landing every frame; one turns the ring
/// back into the single buffer this started as, which is the shape to
/// measure the latency penalty with.
int readbackSlotCount()
{
    static const int slots = [] {
        const char *v = getenv("FC_BGFX_READBACK_SLOTS");
        const int n = (v && *v) ? std::atoi(v) : 3;
        return n < 1 ? 1 : (n > 4 ? 4 : n);
    }();
    return slots;
}

}  // namespace

bool BGFXView::readbackCompositeActive() const
{
    const int mode = readbackMode();
    if (mode <= 0)
        return false;
    if (mode >= 2)
        return true;
    const bgfx::RendererType::Enum type = bgfx::getRendererType();
    return type != bgfx::RendererType::OpenGL
        && type != bgfx::RendererType::OpenGLES;
}

bool BGFXView::readbackInFlight() const
{
    for (const auto &slot : readbackSlots)
        if (slot.readyFrame || slot.ticket)
            return true;
    return false;
}

bool BGFXView::readbackFrameInFlight() const
{
    for (const auto &slot : readbackSlots)
        if (slot.readyFrame)
            return true;
    return false;
}

bool BGFXView::readbackPolledInFlight() const
{
    for (const auto &slot : readbackSlots)
        if (slot.ticket)
            return true;
    return false;
}

bool BGFXView::slotLanded(const ReadbackSlot &slot, uint32_t frameNum, bool poll)
{
    return slotState(slot, frameNum, poll) != 0;
}

int BGFXView::slotState(const ReadbackSlot &slot, uint32_t frameNum, bool poll)
{
    if (slot.ticket) {
        bool written = true;
        if (!bgfx::readbackLanded(slot.ticket, &written, poll))
            return 0;
        return written ? 1 : 2;
    }
    return slot.readyFrame && frameNum >= slot.readyFrame ? 1 : 0;
}

bool BGFXView::readbackPolledFailed() const
{
    const ReadbackSlot *newest = nullptr;
    for (const auto &slot : readbackSlots)
        if (slot.ticket && (!newest || slot.queuedFrame > newest->queuedFrame))
            newest = &slot;
    return newest && slotState(*newest, 0) == 2;
}

bool BGFXView::readbackPolledLanded(bool poll)
{
    // The newest copy on its way: an older one landing first shows the
    // screen nothing new to catch up to, and the newest is what a present
    // shows (blitReadback picks the newest landed).
    const ReadbackSlot *newest = nullptr;
    for (const auto &slot : readbackSlots)
        if (slot.ticket && (!newest || slot.queuedFrame > newest->queuedFrame))
            newest = &slot;
    if (!newest)
        return false;
    if (slotLanded(*newest, 0, poll))
        return true;
    if (readbackPolledSince) {
        const double ms = 1000.0 * double(bx::getHPCounter() - readbackPolledSince)
            / double(bx::getHPFrequency());
        static bool warned = false;
        if (ms > 2000.0 && !warned) {
            warned = true;
            RENDER_WARN("readback composite: the graphics card took more than 2 seconds"
                        " to copy a frame of the 3D view back; the view shows the"
                        " previous frame until it is done, and keeps responding");
        }
    }
    return false;
}

double BGFXView::readbackAwaitMs()
{
    static const double ms = [] {
        const char *v = getenv("FC_BGFX_READBACK_WAIT_MS");
        return v && *v ? std::max(0.0, atof(v)) : 10.0;
    }();
    return ms;
}

namespace {

/// Sleeps half a millisecond or little more. Sleep() and what stands on it go by the
/// system's timer, 15.6 ms where no program asked for a finer one.
void napHalfMs()
{
#ifdef _WIN32
#ifndef CREATE_WAITABLE_TIMER_HIGH_RESOLUTION
#define CREATE_WAITABLE_TIMER_HIGH_RESOLUTION 0x00000002
#endif
    // Windows 10 1803 and later; kept for the life of the program
    static HANDLE timer = CreateWaitableTimerExW(
        nullptr, nullptr, CREATE_WAITABLE_TIMER_HIGH_RESOLUTION, TIMER_ALL_ACCESS);
    LARGE_INTEGER due;
    due.QuadPart = -5000;  // from now, in 100 ns
    if (timer && SetWaitableTimer(timer, &due, 0, nullptr, nullptr, FALSE)) {
        WaitForSingleObject(timer, 5);
        return;
    }
    Sleep(1);
#else
    std::this_thread::sleep_for(std::chrono::microseconds(500));
#endif
}

}  // namespace

bool BGFXView::awaitReadback(double ms)
{
    const ReadbackSlot *own = nullptr;
    for (const auto &slot : readbackSlots)
        if (slot.ticket && (!own || slot.queuedFrame > own->queuedFrame))
            own = &slot;
    if (!own || !lastCopyQueued)
        return false;
    const int64_t t0 = bx::getHPCounter();
    const auto spent = [t0]() {
        return 1000.0 * double(bx::getHPCounter() - t0) / double(bx::getHPFrequency());
    };
    // Asking lands every copy that is done, and sends this one to the GPU
    bool here = slotLanded(*own, 0, true);
    if (ms <= 0.0)
        return here;
    if (!here)
        for (const auto &slot : readbackSlots)
            if (slot.ticket && &slot != own && !slotLanded(slot, 0)) {
                ++readbackStats.awaitBehind;
                return false;
            }
    while (!here && spent() < ms) {
        napHalfMs();
        here = slotLanded(*own, 0, true);
    }
    const double took = spent();
    readbackStats.waitMs += took;
    if (here) {
        ++readbackStats.awaitCame;
        readbackStats.awaitMostMs = std::max(readbackStats.awaitMostMs, took);
    }
    else
        ++readbackStats.awaitLate;
    return here;
}

bool BGFXView::ensureReadbackTarget()
{
    if (width == 0 || height == 0)
        return false;
    // Same choice, and the same reason, as ensureCaptureTargets: a bgfx
    // blit demands matching formats, so the staging textures take the
    // format of whatever the frame actually finished in -- the encoded
    // RGBA8 present output when a colour transform is on, the scene
    // colour otherwise, and that is RGBA16F while colour managed.
    const bool encoded = outputTransform != Render::OutputConfig::None
        && bgfx::isValid(presentTex);
    const bgfx::TextureFormat::Enum want = (!encoded && hdrScene)
        ? bgfx::TextureFormat::RGBA16F : bgfx::TextureFormat::RGBA8;
    const int slots = readbackSlotCount();
    // Direct sharing or the copy: decided once, with the widget's
    // context current (the caller's), and revisited only if an import
    // fails, which turns it off for good.
    if (readbackShare < 0)
        readbackShare = readbackShareUsable() ? 1 : 0;
    const bool shared = readbackShare == 1;
    if (int(readbackSlots.size()) == slots && readbackW == width
            && readbackH == height && readbackFormat == want
            && readbackRingShared == shared)
        return true;
    // A copy in flight owns its buffer: bgfx writes into it from the
    // render thread, at a frame that has not arrived. Resizing or
    // freeing it here would hand that thread a dangling pointer. The
    // frames that follow drain the ring and one of them rebuilds it --
    // or, for a frame that waits, drainReadback does it at once.
    // A copy left to land outside the paint has its buffer retired instead
    // (register 800): kept until its read lands, nothing waiting for it,
    // and the ring made again at once.
    if (readbackFrameInFlight()) {
        readbackDeferred = true;
        return false;
    }
    for (auto &slot : readbackSlots) {
        if (slot.ticket && !slotLanded(slot, 0))
            _BGFXLib.retireRead(slot.ticket, std::move(slot.pixels));
        slot.ticket = 0;
        interopDropGL(slot);
        if (bgfx::isValid(slot.tex))
            bgfx::destroy(slot.tex);
    }
    readbackPolledSince = 0;
    readbackSlots.clear();
    readbackSlots.resize(size_t(slots));
    readbackShown = -1;
    readbackRingShared = shared;
    const size_t texel = (want == bgfx::TextureFormat::RGBA16F) ? 8 : 4;
    for (auto &slot : readbackSlots) {
        // Shared: GL samples the texture itself, so there is no buffer
        // to read back into and nothing for the CPU to hold.
        slot.tex = bgfx::createTexture2D(width, height, false, 1, want,
                shared ? (BGFX_TEXTURE_BLIT_DST | BGFX_TEXTURE_EXTERNAL_SHARED)
                       : (BGFX_TEXTURE_BLIT_DST | BGFX_TEXTURE_READ_BACK));
        if (!bgfx::isValid(slot.tex)) {
            RENDER_ERR("could not create the readback composite's staging"
                       " texture; this backend cannot reach the screen");
            readbackSlots.clear();
            return false;
        }
        if (!shared)
            slot.pixels.assign(size_t(width) * height * texel, 0);
    }
    readbackNextSlot = 0;
    readbackShownQueued = 0;
    readbackW = width;
    readbackH = height;
    readbackFormat = want;
    // Not sized when it is not needed: with an RGBA8 readback the
    // upload reads the slot's buffer directly and this stays empty.
    if (texel == 4)
        readbackRGBA.clear();
    else
        readbackRGBA.assign(size_t(width) * height * 4, 0);
    return true;
}

void BGFXView::queueReadbackComposite(bool polled, bool must)
{
    const int64_t t0 = bx::getHPCounter();
    readbackDeferred = false;
    lastCopyQueued = false;
    if (!ensureReadbackTarget())
        return;
    // A free slot, or none -- the ring is sized so that the steady
    // state always has one, and a frame that finds it full simply does
    // not queue rather than stalling to make room.
    const int n = int(readbackSlots.size());
    int pick = -1;
    for (int i = 0; i < n; ++i) {
        const int idx = (readbackNextSlot + i) % n;
        const ReadbackSlot &s = readbackSlots[size_t(idx)];
        // A slot GL still shows is not free under direct sharing: it is
        // the picture on screen until a newer one replaces it.
        if (!s.readyFrame && !s.ticket && !s.held) {
            pick = idx;
            break;
        }
    }
    // A full ring of copies left to land outside the paint: those that have
    // landed, not shown yet, are older than this frame, whose copy shows
    // instead -- taken back, so that it can be queued (register 800). A frame
    // with its copy unqueued would leave the screen at an older one.
    if (pick < 0) {
        for (int i = 0; i < n; ++i) {
            ReadbackSlot &s = readbackSlots[size_t(i)];
            if (s.ticket && !s.held && slotLanded(s, 0)) {
                s.ticket = 0;
                s.queuedFrame = 0;
                if (pick < 0)
                    pick = i;
            }
        }
    }
    // None of them has, and the host needs this frame on the screen (\a must): without
    // its copy queued it would show an older picture and count as shown
    // (register 1638). The oldest is given up, never to be shown. The graphics
    // card may still be at it: its buffer goes to the library, which reads it no more
    // and frees it once bgfx has written it (retireRead), and the slot gets
    // another. The slot's texture can be copied into again at once: the read
    // has taken its own copy of it on the GPU (Direct3D 11, Vulkan), or reads
    // whatever it holds by then into the buffer nobody reads (Metal).
    if (pick < 0 && must && !polled && !readbackRingShared) {
        for (int i = 0; i < n; ++i) {
            const ReadbackSlot &s = readbackSlots[size_t(i)];
            if (s.ticket && !s.held
                    && (pick < 0
                        || s.queuedFrame < readbackSlots[size_t(pick)].queuedFrame))
                pick = i;
        }
        if (pick >= 0) {
            ReadbackSlot &s = readbackSlots[size_t(pick)];
            const size_t size = s.pixels.size();
            _BGFXLib.retireRead(s.ticket, std::move(s.pixels));
            s.ticket = 0;
            s.queuedFrame = 0;
            s.pixels.assign(size, 0);
        }
    }
    if (pick < 0)
        return;
    const bool encoded = outputTransform != Render::OutputConfig::None
        && bgfx::isValid(presentTex);
    const bgfx::TextureHandle source = encoded ? presentTex : bgfxColor;
    if (!bgfx::isValid(source))
        return;
    ReadbackSlot &slot = readbackSlots[size_t(pick)];
    // ViewCapture is the last view id, so this copies the finished
    // image -- present pass included -- and not a frame in progress.
    bgfx::blit(vid(ViewCapture), slot.tex, 0, 0, source);
    if (readbackRingShared) {
        // Nothing to read back: the copy is in GL's hands the moment the
        // frame that executes it has been submitted, GL waiting for it on
        // the GPU. noteReadbackFrame stamps that frame as the ready one;
        // until then any non-zero value says "in flight".
        slot.readyFrame = 1;
        // What `ready` reaches on Direct3D 11's fence route (interopWait).
        ++slot.writes;
    }
    else if (polled) {
        // Left to land outside the paint (register 800): no frame boundary
        // waits for it, and its own ticket says when it is here.
        slot.ticket = bgfx::readTexturePolled(slot.tex, slot.pixels.data());
        if (!slot.ticket)
            return;
        if (!readbackPolledSince)
            readbackPolledSince = bx::getHPCounter();
    }
    else {
        slot.readyFrame = bgfx::readTexture(slot.tex, slot.pixels.data());
    }
    if (!slot.readyFrame && !slot.ticket)
        return;
    lastCopyQueued = true;
    // Stamped by noteReadbackFrame once the boundary has run: the frame
    // this blit EXECUTES in is the one bgfx::frame() is about to
    // return, and that is what the latency is measured from.
    slot.queuedFrame = 0;
    readbackNextSlot = (pick + 1) % n;
    readbackStats.queueMs += 1000.0 * double(bx::getHPCounter() - t0)
        / double(bx::getHPFrequency());
}

void BGFXView::noteReadbackFrame(uint32_t frameNum)
{
    for (auto &slot : readbackSlots)
        if ((slot.readyFrame || slot.ticket) && !slot.queuedFrame) {
            slot.queuedFrame = frameNum;
            if (readbackRingShared)
                slot.readyFrame = frameNum;
        }
}

int BGFXView::readbackSyncForced()
{
    static const int forced = [] {
        const char *v = getenv("FC_BGFX_READBACK_SYNC");
        if (!v || !*v)
            return -1;
        return *v != '0' ? 1 : 0;
    }();
    return forced;
}

uint32_t BGFXView::syncReadback(uint32_t frameNum, bool wait,
                                const std::function<void()> &spun)
{
    // A capture cannot trail, and the caller always asks it to wait.
    // The screen redraws the previous image and catches up a frame
    // later; renderOffscreen() is read once, right after this frame, so
    // a pipelined capture IS the previous frame. On Direct3D 11 -- the
    // Windows default, where the composite is always the readback --
    // every material icon came out one request late, the first blank,
    // even through the grab's own second render.
    //
    // The screen trails the same way when nothing draws the frame that
    // would catch it up: a highlight that came with the mouse's last
    // move, a view that has just taken a new size. So an on-screen
    // frame waits too unless the host said it is one of a run
    // (Renderer::setFramePipelined).
    if (!wait)
        return frameNum;
    uint32_t want = 0;
    for (const auto &slot : readbackSlots)
        if (slot.readyFrame > want)
            want = slot.readyFrame;
    if (!want || frameNum >= want)
        return frameNum;
    const int64_t t0 = bx::getHPCounter();
    for (int i = 0; i < kReadbackSyncMaxFrames && frameNum < want; ++i) {
        frameNum = bgfx::frame();
        if (spun)
            spun();
    }
    readbackStats.waitMs += 1000.0 * double(bx::getHPCounter() - t0)
        / double(bx::getHPFrequency());
    return frameNum;
}

uint32_t BGFXView::drainReadback(uint32_t frameNum, bool report,
                                 const std::function<void()> &spun)
{
    // A view that changes size twice in a row -- a window manager that
    // clamps the window to the screen gives the view the size asked for
    // and then the one it gets, one frame apart -- meets the first
    // size's copy still in flight at the second, and the ring cannot be
    // rebuilt under it (ensureReadbackTarget). A pipelined frame shows
    // the previous image then, as it does anyway. But the frame that
    // waits -- the settling frame after a run, a still frame in modes 0
    // and 1 -- used to wait for that OLD copy, show it, and report the
    // screen caught up: a picture of the frame before, at the size
    // before, left standing until something drew again. Here the old
    // copies are waited out and dropped, and this frame's own image is
    // copied instead: the boundary has just drawn it, and nothing has
    // drawn over its targets since.
    if (!readbackDeferred)
        return frameNum;
    readbackDeferred = false;
    const unsigned fromW = readbackW;
    const unsigned fromH = readbackH;
    uint32_t want = 0;
    for (const auto &slot : readbackSlots)
        if (slot.readyFrame > want)
            want = slot.readyFrame;
    const uint32_t start = frameNum;
    const int64_t t0 = bx::getHPCounter();
    for (int i = 0; i < kReadbackSyncMaxFrames && frameNum < want; ++i) {
        frameNum = bgfx::frame();
        if (spun)
            spun();
    }
    const auto ms = [&] {
        return 1000.0 * double(bx::getHPCounter() - t0)
            / double(bx::getHPFrequency());
    };
    if (frameNum < want) {
        // A copy that has not landed in the ceiling's frames is a fault
        // somewhere else; the frame goes on as it did before this
        // existed (the previous image, nothing trailing), so nothing
        // here repeats.
        static bool warned = false;
        if (!warned) {
            warned = true;
            RENDER_WARN("readback composite: a copy at " << fromW << "x" << fromH
                        << " had not landed after " << kReadbackSyncMaxFrames
                        << " frames; this frame shows the previous image");
        }
        if (report)
            FC_RENDER_MSG("render readback drain: a copy at %ux%u for a view of %ux%u "
                          "had not landed after %u frames, %.2f ms -- given up\n",
                          fromW, fromH, unsigned(width), unsigned(height),
                          unsigned(frameNum - start), ms());
        readbackStats.waitMs += ms();
        return frameNum;
    }
    // Landed: bgfx writes to none of these buffers any more. Unread --
    // a picture at the old size is not what this frame shows. A copy left
    // to land outside the paint is left to it: the ring's rebuild retires
    // its buffer (ensureReadbackTarget).
    for (auto &slot : readbackSlots) {
        if (slot.ticket)
            continue;
        slot.readyFrame = 0;
        slot.queuedFrame = 0;
    }
    queueReadbackComposite();
    bool queued = false;
    for (const auto &slot : readbackSlots)
        if (slot.readyFrame)
            queued = true;
    if (queued) {
        frameNum = bgfx::frame();
        if (spun)
            spun();
        noteReadbackFrame(frameNum);
    }
    readbackStats.waitMs += ms();
    if (report)
        FC_RENDER_MSG("render readback drain: a copy at %ux%u for a view of %ux%u; "
                      "%u frames spun, %.2f ms, this frame's copy %s\n",
                      fromW, fromH, unsigned(width), unsigned(height),
                      unsigned(frameNum - start), ms(),
                      queued ? "queued" : "NOT queued");
    return frameNum;
}

#ifdef _WIN32
namespace
{
/// WGL_NV_DX_interop2's wglDXCloseDeviceNV (defined with the direct
/// sharing below).
void nvdxCloseDevice(void *device);
}  // namespace
#endif

void BGFXView::freeReadbackTargets()
{
    // A copy bgfx still owes a slot is written into the slot's buffer
    // from inside a later bgfx::frame(), and frames go on after this view
    // dies: the Direct3D 11 trim's own, right after a view is released
    // (BGFXRendererLibP::trimDriverMemory), and every other view's. A
    // view closed while it spun -- pipelined frames, whose copies nobody
    // waits for -- had its last copies land in its freed buffers, and
    // every such close on the copy route crashed (715). So they land
    // first: the frames that land them run here, as syncReadback runs
    // them for a frame that waits. Copies that still have not landed
    // after its ceiling (a fault elsewhere) keep their buffers, handed to
    // the library until bgfx is shut down. A shared ring has no buffer:
    // its readyFrame only marks the slot busy.
    // A copy left to land outside the paint is not waited for: its buffer
    // is retired, kept until the read lands (register 800).
    for (auto &slot : readbackSlots)
        if (slot.ticket) {
            if (!slotLanded(slot, 0))
                _BGFXLib.retireRead(slot.ticket, std::move(slot.pixels));
            slot.ticket = 0;
        }
    readbackPolledSince = 0;
    uint32_t want = 0;
    if (!readbackRingShared)
        for (const auto &slot : readbackSlots)
            want = std::max(want, slot.readyFrame);
    if (want && _BGFXLib.currentType != bgfx::RendererType::Noop) {
        const uint32_t frameNum = _BGFXLib.landReads(want, kReadbackSyncMaxFrames);
        if (frameNum < want) {
            RENDER_WARN("readback composite: a closed view's copy had not landed after "
                        << kReadbackSyncMaxFrames << " frames; its buffer is kept until"
                        " the backend shuts down");
            for (auto &slot : readbackSlots)
                if (slot.readyFrame > frameNum)
                    _BGFXLib.strandReadback(std::move(slot.pixels));
        }
    }
    for (auto &slot : readbackSlots) {
        interopDropGL(slot);
        if (bgfx::isValid(slot.tex))
            bgfx::destroy(slot.tex);
    }
    readbackSlots.clear();
    readbackShown = -1;
    readbackRingShared = false;
#ifdef _WIN32
    // Every registration is gone with the slots above.
    if (nvdxDevice) {
        const bool none = !QOpenGLContext::currentContext();
        if (none)
            _BGFXLib.makeCurrent();
        nvdxCloseDevice(nvdxDevice);
        if (none)
            _BGFXLib.doneCurrent();
        nvdxDevice = nullptr;
    }
#endif
#ifdef __APPLE__
    if (readbackBgraProg) {
        _BGFXLib.freeResource(readbackBgraProg, [](QOpenGLFunctions *f, GLuint id) {
            f->glDeleteProgram(id);
        });
        readbackBgraProg = 0;
    }
#endif
    readbackShareRoute = 0;
    readbackFormat = bgfx::TextureFormat::Count;
    readbackW = readbackH = 0;
    readbackNextSlot = 0;
    if (readbackGLTex) {
        _BGFXLib.freeTexture(readbackGLTex);
        readbackGLTex = 0;
    }
    readbackGLW = readbackGLH = 0;
    readbackGLFilled = false;
}

void BGFXView::readbackProbeSample(uint32_t nonce, bool flip,
                                   int dx0, int dy0,
                                   long long &hits, long long &flipHits,
                                   long long &nonZero, long long &samples)
{
    std::vector<unsigned char> got(size_t(readbackGLW) * readbackGLH * 4);
    glPixelStorei(GL_PACK_ALIGNMENT, 4);
    // Drain first, so the error this reads is this read's own.
    while (glGetError() != GL_NO_ERROR) { }
    glReadPixels(dx0, dy0, readbackGLW, readbackGLH,
                 GL_RGBA, GL_UNSIGNED_BYTE, got.data());
    const GLenum err = glGetError();
    if (err != GL_NO_ERROR) {
        // A read that failed is not a miss. Counting it as one would
        // report "the composite drew nothing" for a broken instrument,
        // which is the exact confusion this whole pass exists to end.
        readbackStats.verifyGLError = uint32_t(err);
        return;
    }
    unsigned char want[4], wantFlip[4];
    for (int y = 0; y < readbackGLH; y += 4) {
        // Row mapping, derived rather than guessed -- it was inverted
        // once already and the verify then compared the mirror of what
        // the quad drew, which reads exactly like "the composite drew
        // nothing".
        //
        // The upload puts source row 0 at v=0; the quad gives its
        // BOTTOM vertex v0; glReadPixels returns rows from the bottom
        // up. So under flip the destination row y holds source row
        // h-1-y, and without it, source row y.
        //
        // Both mappings are scored, because they cost one hash each and
        // they turn the single most likely defect in this composite --
        // an upside-down frame -- from an unexplained low score into a
        // named one.
        const int sy = flip ? (readbackGLH - 1 - y) : y;
        const int sf = flip ? y : (readbackGLH - 1 - y);
        const unsigned char *b = got.data() + size_t(y) * readbackGLW * 4;
        for (int x = 0; x < readbackGLW; x += 4) {
            readbackProbeTexel(nonce, x, sy, want);
            readbackProbeTexel(nonce, x, sf, wantFlip);
            int d = 0, df = 0;
            for (int c = 0; c < 3; ++c) {
                d = std::max(d, std::abs(int(b[x * 4 + c]) - int(want[c])));
                df = std::max(df,
                        std::abs(int(b[x * 4 + c]) - int(wantFlip[c])));
            }
            // 2, not 0: the destination may be a different bit depth or
            // carry a colour transform. A tolerance this tight still
            // cannot be met by an unrelated image.
            if (d <= 2)
                ++hits;
            if (df <= 2)
                ++flipHits;
            if (b[x * 4] || b[x * 4 + 1] || b[x * 4 + 2])
                ++nonZero;
            ++samples;
        }
    }
}

// ---- Direct sharing (docs/DeviceAdoption.md section 16) ----
//
// The copy above exists because the widget is GL and the frame is not.
// Where the backend can export the ring's textures (bgfx's
// BGFX_TEXTURE_EXTERNAL_SHARED, Vulkan's opaque descriptors) and the
// widget's GL can import them on the same GPU (GL_EXT_memory_object_fd,
// GL_EXT_semaphore_fd), the texture the quad samples IS the one bgfx
// blitted into: no read back, no upload, and the wait moves from the CPU
// to the GPU -- GL waits on the semaphore bgfx signals with the frame,
// bgfx waits on the one GL signals when it lets a slot go. The ring,
// the quad, the flip and the clear are the copy's own; only where the
// pixels come from changes.

namespace
{

#ifndef GL_TEXTURE_TILING_EXT
#define GL_TEXTURE_TILING_EXT 0x9580
#endif
#ifndef GL_DEDICATED_MEMORY_OBJECT_EXT
#define GL_DEDICATED_MEMORY_OBJECT_EXT 0x9581
#endif
#ifndef GL_OPTIMAL_TILING_EXT
#define GL_OPTIMAL_TILING_EXT 0x9584
#endif
#ifndef GL_HANDLE_TYPE_OPAQUE_FD_EXT
#define GL_HANDLE_TYPE_OPAQUE_FD_EXT 0x9586
#endif
#ifndef GL_LAYOUT_GENERAL_EXT
#define GL_LAYOUT_GENERAL_EXT 0x958D
#endif
#ifndef GL_NUM_DEVICE_UUIDS_EXT
#define GL_NUM_DEVICE_UUIDS_EXT 0x9596
#endif
#ifndef GL_DEVICE_UUID_EXT
#define GL_DEVICE_UUID_EXT 0x9597
#endif
#ifndef GL_RGBA16F
#define GL_RGBA16F 0x881A
#endif
// Direct3D 11 (GL_EXT_memory_object_win32, GL_EXT_semaphore_win32,
// WGL_NV_DX_interop2).
#ifndef GL_HANDLE_TYPE_D3D11_IMAGE_KMT_EXT
#define GL_HANDLE_TYPE_D3D11_IMAGE_KMT_EXT 0x958C
#endif
#ifndef GL_HANDLE_TYPE_D3D12_FENCE_EXT
#define GL_HANDLE_TYPE_D3D12_FENCE_EXT 0x9594
#endif
#ifndef GL_D3D12_FENCE_VALUE_EXT
#define GL_D3D12_FENCE_VALUE_EXT 0x9595
#endif
#ifndef GL_DEVICE_LUID_EXT
#define GL_DEVICE_LUID_EXT 0x9599
#endif
#ifndef WGL_ACCESS_READ_ONLY_NV
#define WGL_ACCESS_READ_ONLY_NV 0x0000
#endif
// Metal's route (CGLTexImageIOSurface2D), for headers without them.
#ifndef GL_TEXTURE_RECTANGLE_ARB
#define GL_TEXTURE_RECTANGLE_ARB 0x84F5
#endif
#ifndef GL_BGRA
#define GL_BGRA 0x80E1
#endif
#ifndef GL_UNSIGNED_INT_8_8_8_8_REV
#define GL_UNSIGNED_INT_8_8_8_8_REV 0x8367
#endif
#ifndef GL_RGBA16F_ARB
#define GL_RGBA16F_ARB 0x881A
#endif
#ifndef GL_HALF_FLOAT_ARB
#define GL_HALF_FLOAT_ARB 0x140B
#endif
#ifndef GL_CURRENT_PROGRAM
#define GL_CURRENT_PROGRAM 0x8B8D
#endif

/// The direct-sharing routes, BGFXView::readbackShareRoute.
enum ShareRoute {
    ShareNone = 0,
    /// Vulkan -> GL_EXT_memory_object_fd (section 16).
    ShareFd,
    /// Direct3D 11 -> WGL_NV_DX_interop2: GL opens bgfx's texture by
    /// pointer, and locking it is the hand-over (section 17).
    ShareNvDx,
    /// Direct3D 11 -> GL_EXT_memory_object_win32: the texture's KMT
    /// handle, and two shared fences as the semaphores (section 17).
    ShareMemObj,
    /// Metal -> CGLTexImageIOSurface2D: the texture's IOSurface as a
    /// rectangle texture, two shared events waited for and set on the
    /// CPU, and GL's reads fenced (section 18).
    ShareIOSurface,
};

/// The GL_EXT_memory_object(_fd) and GL_EXT_semaphore(_fd) entry points,
/// looked up once from the first context that has the extensions. They
/// are context-independent where these extensions exist (GLX and EGL).
struct InteropGL {
    void (QOPENGLF_APIENTRYP CreateMemoryObjectsEXT)(GLsizei, GLuint *) = nullptr;
    void (QOPENGLF_APIENTRYP DeleteMemoryObjectsEXT)(GLsizei, const GLuint *) = nullptr;
    void (QOPENGLF_APIENTRYP MemoryObjectParameterivEXT)(GLuint, GLenum, const GLint *) = nullptr;
    void (QOPENGLF_APIENTRYP ImportMemoryFdEXT)(GLuint, uint64_t, GLenum, GLint) = nullptr;
    void (QOPENGLF_APIENTRYP TexStorageMem2DEXT)(GLenum, GLsizei, GLenum, GLsizei, GLsizei,
                                                 GLuint, uint64_t) = nullptr;
    void (QOPENGLF_APIENTRYP GenSemaphoresEXT)(GLsizei, GLuint *) = nullptr;
    void (QOPENGLF_APIENTRYP DeleteSemaphoresEXT)(GLsizei, const GLuint *) = nullptr;
    void (QOPENGLF_APIENTRYP ImportSemaphoreFdEXT)(GLuint, GLenum, GLint) = nullptr;
    void (QOPENGLF_APIENTRYP WaitSemaphoreEXT)(GLuint, GLuint, const GLuint *, GLuint,
                                               const GLuint *, const GLenum *) = nullptr;
    void (QOPENGLF_APIENTRYP SignalSemaphoreEXT)(GLuint, GLuint, const GLuint *, GLuint,
                                                 const GLuint *, const GLenum *) = nullptr;
    void (QOPENGLF_APIENTRYP GetUnsignedBytei_vEXT)(GLenum, GLuint, GLubyte *) = nullptr;
    bool loaded = false;
    bool ok = false;
#ifdef _WIN32
    // Direct3D 11 (section 17). The memory-object route shares the
    // EXT_memory_object / EXT_semaphore entry points above.
    void (QOPENGLF_APIENTRYP ImportMemoryWin32HandleEXT)(GLuint, uint64_t, GLenum, void *) = nullptr;
    void (QOPENGLF_APIENTRYP ImportSemaphoreWin32HandleEXT)(GLuint, GLenum, void *) = nullptr;
    void (QOPENGLF_APIENTRYP SemaphoreParameterui64vEXT)(GLuint, GLenum, const uint64_t *) = nullptr;
    void (QOPENGLF_APIENTRYP GetUnsignedBytevEXT)(GLenum, GLubyte *) = nullptr;
    /// GL_EXT_memory_object_win32 + GL_EXT_semaphore_win32, all present.
    bool okWin32 = false;
    void *(WINAPI *DXOpenDeviceNV)(void *) = nullptr;
    BOOL (WINAPI *DXCloseDeviceNV)(void *) = nullptr;
    void *(WINAPI *DXRegisterObjectNV)(void *, void *, GLuint, GLenum, GLenum) = nullptr;
    BOOL (WINAPI *DXUnregisterObjectNV)(void *, void *) = nullptr;
    BOOL (WINAPI *DXLockObjectsNV)(void *, GLint, void **) = nullptr;
    BOOL (WINAPI *DXUnlockObjectsNV)(void *, GLint, void **) = nullptr;
    /// WGL_NV_DX_interop2 listed by WGL, and its entry points present.
    bool okNvDx = false;
#endif
#ifdef __APPLE__
    // Metal (section 18): GL's reads of a slot are fenced before Metal
    // may write it again.
    void (QOPENGLF_APIENTRYP GenFencesAPPLE)(GLsizei, GLuint *) = nullptr;
    void (QOPENGLF_APIENTRYP DeleteFencesAPPLE)(GLsizei, const GLuint *) = nullptr;
    void (QOPENGLF_APIENTRYP SetFenceAPPLE)(GLuint) = nullptr;
    void (QOPENGLF_APIENTRYP FinishFenceAPPLE)(GLuint) = nullptr;
    /// GL_ARB_texture_rectangle and GL_APPLE_fence, its entry points present.
    bool okApple = false;
#endif
};

InteropGL &interopGL()
{
    static InteropGL gl;
    return gl;
}

const InteropGL &loadInteropGL(QOpenGLContext *ctx)
{
    InteropGL &gl = interopGL();
    if (gl.loaded)
        return gl;
    gl.loaded = true;
    const auto get = [ctx](auto &fn, const char *name) {
        fn = reinterpret_cast<std::remove_reference_t<decltype(fn)>>(ctx->getProcAddress(name));
        return fn != nullptr;
    };
    gl.ok = get(gl.CreateMemoryObjectsEXT, "glCreateMemoryObjectsEXT")
        && get(gl.DeleteMemoryObjectsEXT, "glDeleteMemoryObjectsEXT")
        && get(gl.MemoryObjectParameterivEXT, "glMemoryObjectParameterivEXT")
        && get(gl.ImportMemoryFdEXT, "glImportMemoryFdEXT")
        && get(gl.TexStorageMem2DEXT, "glTexStorageMem2DEXT")
        && get(gl.GenSemaphoresEXT, "glGenSemaphoresEXT")
        && get(gl.DeleteSemaphoresEXT, "glDeleteSemaphoresEXT")
        && get(gl.ImportSemaphoreFdEXT, "glImportSemaphoreFdEXT")
        && get(gl.WaitSemaphoreEXT, "glWaitSemaphoreEXT")
        && get(gl.SignalSemaphoreEXT, "glSignalSemaphoreEXT")
        && get(gl.GetUnsignedBytei_vEXT, "glGetUnsignedBytei_vEXT");
#ifdef _WIN32
    // Each entry point on its own: the set above stops at the first
    // missing one, and on Windows that is glImportMemoryFdEXT.
    const bool memory = get(gl.CreateMemoryObjectsEXT, "glCreateMemoryObjectsEXT")
        & get(gl.DeleteMemoryObjectsEXT, "glDeleteMemoryObjectsEXT")
        & get(gl.MemoryObjectParameterivEXT, "glMemoryObjectParameterivEXT")
        & get(gl.TexStorageMem2DEXT, "glTexStorageMem2DEXT")
        & get(gl.GenSemaphoresEXT, "glGenSemaphoresEXT")
        & get(gl.DeleteSemaphoresEXT, "glDeleteSemaphoresEXT")
        & get(gl.WaitSemaphoreEXT, "glWaitSemaphoreEXT")
        & get(gl.SignalSemaphoreEXT, "glSignalSemaphoreEXT")
        & get(gl.ImportMemoryWin32HandleEXT, "glImportMemoryWin32HandleEXT")
        & get(gl.ImportSemaphoreWin32HandleEXT, "glImportSemaphoreWin32HandleEXT")
        & get(gl.SemaphoreParameterui64vEXT, "glSemaphoreParameterui64vEXT")
        & get(gl.GetUnsignedBytevEXT, "glGetUnsignedBytevEXT");
    gl.okWin32 = memory && ctx->hasExtension("GL_EXT_memory_object_win32")
        && ctx->hasExtension("GL_EXT_semaphore_win32");
    // WGL's own extensions are not GL's: wglGetExtensionsStringARB lists
    // them, for the device context the current GL context draws on.
    const char *(WINAPI *wglExtensions)(HDC) = nullptr;
    bool listed = false;
    if (get(wglExtensions, "wglGetExtensionsStringARB")) {
        const char *list = wglExtensions(wglGetCurrentDC());
        listed = list && std::strstr(list, "WGL_NV_DX_interop2");
    }
    gl.okNvDx = listed
        && get(gl.DXOpenDeviceNV, "wglDXOpenDeviceNV")
        && get(gl.DXCloseDeviceNV, "wglDXCloseDeviceNV")
        && get(gl.DXRegisterObjectNV, "wglDXRegisterObjectNV")
        && get(gl.DXUnregisterObjectNV, "wglDXUnregisterObjectNV")
        && get(gl.DXLockObjectsNV, "wglDXLockObjectsNV")
        && get(gl.DXUnlockObjectsNV, "wglDXUnlockObjectsNV");
#endif
#ifdef __APPLE__
    gl.okApple = (ctx->hasExtension("GL_ARB_texture_rectangle")
                  || ctx->hasExtension("GL_EXT_texture_rectangle"))
        && ctx->hasExtension("GL_APPLE_fence")
        && get(gl.GenFencesAPPLE, "glGenFencesAPPLE")
        && get(gl.DeleteFencesAPPLE, "glDeleteFencesAPPLE")
        && get(gl.SetFenceAPPLE, "glSetFenceAPPLE")
        && get(gl.FinishFenceAPPLE, "glFinishFenceAPPLE");
#endif
    return gl;
}

void freeGLMemoryObject(QOpenGLFunctions *, GLuint id)
{
    if (interopGL().DeleteMemoryObjectsEXT)
        interopGL().DeleteMemoryObjectsEXT(1, &id);
}

#ifdef _WIN32
void nvdxCloseDevice(void *device)
{
    if (interopGL().DXCloseDeviceNV)
        interopGL().DXCloseDeviceNV(device);
}
#endif

void freeGLSemaphore(QOpenGLFunctions *, GLuint id)
{
    if (interopGL().DeleteSemaphoresEXT)
        interopGL().DeleteSemaphoresEXT(1, &id);
}

#ifdef __APPLE__
void freeAppleFence(QOpenGLFunctions *, GLuint id)
{
    if (interopGL().DeleteFencesAPPLE)
        interopGL().DeleteFencesAPPLE(1, &id);
}

/// A reference bgfx handed over with a Metal export (an IOSurfaceRef, an
/// id<MTLSharedEvent>): CFRelease takes either.
void cfRelease(void *ref)
{
    if (ref)
        CFRelease(ref);
}

/// An id<MTLSharedEvent>'s signaledValue, and setting it: GL cannot wait
/// on or signal a Metal event, so the CPU does both (section 18).
uint64_t mtlEventValue(void *event)
{
    return reinterpret_cast<uint64_t (*)(void *, SEL)>(objc_msgSend)(
        event, sel_registerName("signaledValue"));
}

void mtlEventSet(void *event, uint64_t value)
{
    reinterpret_cast<void (*)(void *, SEL, uint64_t)>(objc_msgSend)(
        event, sel_registerName("setSignaledValue:"), value);
}

/// The registry id of the GPU the current CGL context's renderer drives,
/// against which Metal's MTLDevice.registryID is compared; 0 when CGL
/// cannot say.
uint64_t glRegistryId()
{
    CGLContextObj ctx = CGLGetCurrentContext();
    GLint current = 0;
    if (!ctx || CGLGetParameter(ctx, kCGLCPCurrentRendererID, &current) != kCGLNoError)
        return 0;
    CGLRendererInfoObj info = nullptr;
    GLint n = 0;
    if (CGLQueryRendererInfo(0xffffffff, &info, &n) != kCGLNoError)
        return 0;
    uint64_t id = 0;
    for (GLint i = 0; i < n; ++i) {
        GLint renderer = 0, lo = 0, hi = 0;
        CGLDescribeRenderer(info, i, kCGLRPRendererID, &renderer);
        if ((renderer & kCGLRendererIDMatchingMask) != (current & kCGLRendererIDMatchingMask))
            continue;
        if (CGLDescribeRenderer(info, i, kCGLRPRegistryIDLow, &lo) == kCGLNoError
                && CGLDescribeRenderer(info, i, kCGLRPRegistryIDHigh, &hi) == kCGLNoError) {
            id = (uint64_t(uint32_t(hi)) << 32) | uint32_t(lo);
            break;
        }
    }
    CGLDestroyRendererInfo(info);
    return id;
}

/// Why this GL and Metal are not the pair direct sharing on Metal was
/// proved on, or null. Apple's GL on Apple silicon only (an M2,
/// 2026-12-20): the 714 lesson, that a driver nobody has proved is not
/// asked, holds here too -- an Intel or AMD Mac takes the copy.
const char *metalPairRefusal(QOpenGLContext *ctx)
{
    const auto *vendor = reinterpret_cast<const char *>(
        ctx->functions()->glGetString(GL_VENDOR));
    const auto *renderer = reinterpret_cast<const char *>(
        ctx->functions()->glGetString(GL_RENDERER));
    if (vendor && std::strcmp(vendor, "Apple") == 0 && renderer
            && std::strncmp(renderer, "Apple M", 7) == 0)
        return nullptr;
    static std::string why;
    why = std::string("GL '") + (vendor ? vendor : "?") + "' / '" + (renderer ? renderer : "?")
        + "' is not the pair direct sharing on Metal was proved on (Apple's GL on Apple silicon)";
    return why.c_str();
}
#endif

/// Descriptors bgfx exported and GL did not take: they are ours to close.
void closeDescriptor(uint64_t fd)
{
#if defined(__unix__) || defined(__APPLE__)
    if (int(fd) >= 0)
        ::close(int(fd));
#else
    (void)fd;
#endif
}

/// FC_BGFX_READBACK_SHARE: 0 keeps the copy even where direct sharing
/// would work -- the A/B against it, and the way out if a driver
/// misbehaves. Unset or 1: share wherever it can. On Direct3D 11 a route
/// can be named, to prove each one (section 17): "nvdx" for
/// WGL_NV_DX_interop2 only, "memobj" for GL_EXT_memory_object_win32 only;
/// where the named one cannot share, the composite copies. On Vulkan
/// "memobj" is its one route and "nvdx" is none.
///
/// Measuring the memory of a sharing session: Windows' per-process
/// "GPU Process Memory" counter (Task Manager's "Dedicated GPU memory")
/// adds every GL open of a Direct3D 11 texture and never subtracts it, so
/// it climbs with each ring imported while the card's use does not
/// (section 17). The whole adapter's counter, DXGI's QueryVideoMemoryInfo
/// or nvidia-smi say what is really taken.
enum class ShareMode { Any, Copy, NvDx, MemObj };

ShareMode readbackShareMode()
{
    static const ShareMode mode = [] {
        const char *v = getenv("FC_BGFX_READBACK_SHARE");
        if (!v || !*v)
            return ShareMode::Any;
        if (*v == '0')
            return ShareMode::Copy;
        if (std::strcmp(v, "nvdx") == 0)
            return ShareMode::NvDx;
        if (std::strcmp(v, "memobj") == 0)
            return ShareMode::MemObj;
        return ShareMode::Any;
    }();
    return mode;
}

bool readbackShareAllowed()
{
    return readbackShareMode() != ShareMode::Copy;
}

/// Says once per process which route the composite took and why: in the log
/// only, it is nobody's news in the report view (register 1153).
void noteReadbackRoute(const char *why)
{
    static bool said = false;
    if (said)
        return;
    said = true;
#ifdef FC_RENDERER_STANDALONE
    FC_RENDER_MSG("render readback composite: %s\n", why);
#else
    Base::Console().Log("render readback composite: %s\n", why);
#endif
}

/// Why the running device and \a ctx cannot share a texture, or null
/// when they can as far as their capabilities say. The knob first: it
/// is a refusal too.
const char *shareRefusal(QOpenGLContext *ctx)
{
    if (!readbackShareAllowed())
        return "FC_BGFX_READBACK_SHARE=0";
    if (!(bgfx::getCaps()->supported & BGFX_CAPS_TEXTURE_EXTERNAL_SHARED))
        return "this backend cannot export a texture";
#ifdef _WIN32
    if (bgfx::getRendererType() == bgfx::RendererType::Direct3D11) {
        // Either route will do unless one is named; which one is taken
        // is the first import's to find out (interopImportD3D11).
        if (!ctx)
            return "no GL context";
        const InteropGL &gl = loadInteropGL(ctx);
        const ShareMode mode = readbackShareMode();
        if (mode == ShareMode::NvDx && !gl.okNvDx)
            return "FC_BGFX_READBACK_SHARE=nvdx, and WGL has no WGL_NV_DX_interop2";
        if (mode == ShareMode::MemObj && !gl.okWin32)
            return "FC_BGFX_READBACK_SHARE=memobj, and GL has no"
                   " GL_EXT_memory_object_win32 / GL_EXT_semaphore_win32";
        if (!gl.okNvDx && !gl.okWin32)
            return "GL has neither WGL_NV_DX_interop2 nor"
                   " GL_EXT_memory_object_win32 / GL_EXT_semaphore_win32";
        return nullptr;
    }
#endif
#ifdef __APPLE__
    if (bgfx::getRendererType() == bgfx::RendererType::Metal) {
        if (!ctx)
            return "no GL context";
        if (readbackShareMode() == ShareMode::NvDx || readbackShareMode() == ShareMode::MemObj)
            return "FC_BGFX_READBACK_SHARE names a route Metal does not have";
        if (const char *no = metalPairRefusal(ctx))
            return no;
        if (!loadInteropGL(ctx).okApple)
            return "GL has no GL_ARB_texture_rectangle / GL_APPLE_fence";
        return nullptr;
    }
#endif
    if (readbackShareMode() == ShareMode::NvDx)
        return "FC_BGFX_READBACK_SHARE=nvdx, a Direct3D 11 route";
    if (!ctx || !ctx->hasExtension("GL_EXT_memory_object_fd")
            || !ctx->hasExtension("GL_EXT_semaphore_fd"))
        return "GL has no GL_EXT_memory_object_fd / GL_EXT_semaphore_fd";
    if (!loadInteropGL(ctx).ok)
        return "GL lists the interop extensions but not their functions";
    return nullptr;
}

/// Whether GL, current, drives the GPU whose UUID bgfx reported.
bool glDrivesDevice(const uint8_t (&deviceUuid)[16], GLint &devices)
{
    devices = 0;
    glGetIntegerv(GL_NUM_DEVICE_UUIDS_EXT, &devices);
    for (GLint i = 0; i < devices; ++i) {
        GLubyte uuid[16] = {};
        interopGL().GetUnsignedBytei_vEXT(GL_DEVICE_UUID_EXT, GLuint(i), uuid);
        if (std::memcmp(uuid, deviceUuid, sizeof(uuid)) == 0)
            return true;
    }
    return false;
}

}  // namespace

bool BGFXView::readbackShareUsable()
{
    // The instruments live on the copy: the verify uploads a pattern in
    // place of the frame, and the delay holds the upload back.
    if (readbackShareAllowed()
            && (readbackVerifyPeriod() > 0 || readbackDelayFrames() > 0)) {
        noteReadbackRoute("the copy (FC_BGFX_READBACK_VERIFY/_DELAY need it)");
        return false;
    }
    if (const char *no = shareRefusal(QOpenGLContext::currentContext())) {
        noteReadbackRoute((std::string("the copy (") + no + ")").c_str());
        return false;
    }
    // Direct3D 11 says its route at the first import, which decides it.
    if (bgfx::getRendererType() == bgfx::RendererType::Metal)
        noteReadbackRoute("direct sharing (IOSurface), no copy");
    else if (bgfx::getRendererType() != bgfx::RendererType::Direct3D11)
        noteReadbackRoute("direct sharing (GL_EXT_memory_object_fd), no copy");
    return true;
}

bool BGFXRendererLibP::probeReadbackShare(std::string &why)
{
    // This library's context, which shares with every widget's and so
    // is on their GPU; whatever was current is current again after.
    struct Restore {
        QOpenGLContext *ctx = QOpenGLContext::currentContext();
        QSurface *surface = ctx ? ctx->surface() : nullptr;
        ~Restore()
        {
            if (ctx && surface)
                ctx->makeCurrent(surface);
            else if (auto *cur = QOpenGLContext::currentContext())
                cur->doneCurrent();
        }
    } restore;
    makeCurrent();
    const auto refuse = [&why](const std::string &reason) {
        why = "cannot share its frame with the view's GL (" + reason + ")";
        return false;
    };
    if (const char *no = shareRefusal(context.get()))
        return refuse(no);

    // The ring's own flags, so the export is the one a view would get.
    bgfx::TextureHandle tex = bgfx::createTexture2D(
            4, 4, false, 1, bgfx::TextureFormat::RGBA8,
            BGFX_TEXTURE_BLIT_DST | BGFX_TEXTURE_EXTERNAL_SHARED);
    // Single-threaded bgfx creates the texture at the frame.
    bgfx::frame();
    bgfx::ExternalTexture ext;
    const bool exported = bgfx::isValid(tex) && bgfx::getExternalTexture(tex, ext);
    // Exporting does not hand the image over, so there is nothing to
    // take back: the texture goes with the next frame.
    if (bgfx::isValid(tex))
        bgfx::destroy(tex);
    if (!exported)
        return refuse("bgfx did not export a shared texture");
#ifdef __APPLE__
    if (ext.type == bgfx::ExternalTexture::Handle::IOSurface) {
        // The import a view makes (interopImportMetal), on a 4x4.
        uint64_t metalId = 0;
        std::memcpy(&metalId, ext.deviceLuid, sizeof(metalId));
        const uint64_t glId = glRegistryId();
        std::string no;
        if (glId == 0 || glId != metalId) {
            no = "GL runs on another GPU than Metal (their registry ids differ)";
        }
        else {
            GLuint texture = 0;
            glGenTextures(1, &texture);
            glBindTexture(GL_TEXTURE_RECTANGLE_ARB, texture);
            const CGLError err = CGLTexImageIOSurface2D(
                CGLGetCurrentContext(), GL_TEXTURE_RECTANGLE_ARB, GL_RGBA, 4, 4, GL_BGRA,
                GL_UNSIGNED_INT_8_8_8_8_REV,
                static_cast<IOSurfaceRef>(reinterpret_cast<void *>(uintptr_t(ext.memory))), 0);
            glBindTexture(GL_TEXTURE_RECTANGLE_ARB, 0);
            glDeleteTextures(1, &texture);
            if (err != kCGLNoError)
                no = std::string("GL could not open the IOSurface: ") + CGLErrorString(err);
        }
        cfRelease(reinterpret_cast<void *>(uintptr_t(ext.memory)));
        cfRelease(reinterpret_cast<void *>(uintptr_t(ext.ready)));
        cfRelease(reinterpret_cast<void *>(uintptr_t(ext.released)));
        if (!no.empty())
            return refuse(no);
        return true;
    }
#endif
    std::vector<uint64_t> open = {ext.memory, ext.ready, ext.released};
    const auto closeOpen = [&open] {
        for (uint64_t fd : open)
            closeDescriptor(fd);
        open.clear();
    };
    if (ext.type != bgfx::ExternalTexture::Handle::OpaqueFd) {
        closeOpen();
        return refuse("the export is not a descriptor GL can import");
    }
    GLint devices = 0;
    if (!glDrivesDevice(ext.deviceUuid, devices)) {
        closeOpen();
        return refuse("GL runs on another GPU, " + std::to_string(devices)
                      + " GL device(s) and none is Vulkan's");
    }

    // The import a view makes, then everything given back: GL owns each
    // descriptor it imported, and the rest are closed here.
    const InteropGL &gl = interopGL();
    while (glGetError() != GL_NO_ERROR) { }
    GLuint memory = 0, texture = 0, sems[2] = {0, 0};
    gl.CreateMemoryObjectsEXT(1, &memory);
    const GLint yes = GL_TRUE;
    if (ext.dedicated)
        gl.MemoryObjectParameterivEXT(memory, GL_DEDICATED_MEMORY_OBJECT_EXT, &yes);
    gl.ImportMemoryFdEXT(memory, ext.size, GL_HANDLE_TYPE_OPAQUE_FD_EXT, GLint(ext.memory));
    GLenum err = glGetError();
    if (err == GL_NO_ERROR) {
        open.erase(open.begin());
        glGenTextures(1, &texture);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_TILING_EXT, GL_OPTIMAL_TILING_EXT);
        gl.TexStorageMem2DEXT(GL_TEXTURE_2D, 1, GL_RGBA8, 4, 4, memory, 0);
        glBindTexture(GL_TEXTURE_2D, 0);
        gl.GenSemaphoresEXT(2, sems);
        gl.ImportSemaphoreFdEXT(sems[0], GL_HANDLE_TYPE_OPAQUE_FD_EXT, GLint(ext.ready));
        gl.ImportSemaphoreFdEXT(sems[1], GL_HANDLE_TYPE_OPAQUE_FD_EXT, GLint(ext.released));
        err = glGetError();
        open.clear();
    }
    if (texture)
        glDeleteTextures(1, &texture);
    if (sems[0])
        gl.DeleteSemaphoresEXT(2, sems);
    gl.DeleteMemoryObjectsEXT(1, &memory);
    closeOpen();
    if (err != GL_NO_ERROR)
        return refuse(std::string("GL could not import the texture: ")
                      + Render::glErrorName(err));
    return true;
}

bool BGFXView::interopImport(ReadbackSlot &slot)
{
    const InteropGL &gl = interopGL();
    bgfx::ExternalTexture ext;
    if (!bgfx::getExternalTexture(slot.tex, ext)) {
        RENDER_WARN("direct sharing: bgfx did not export the ring's texture;"
                    " the composite copies instead");
        return false;
    }
#ifdef _WIN32
    if (ext.type == bgfx::ExternalTexture::Handle::D3D11Kmt)
        return interopImportD3D11(slot, ext);
#endif
#ifdef __APPLE__
    if (ext.type == bgfx::ExternalTexture::Handle::IOSurface)
        return interopImportMetal(slot, ext);
#endif
    const auto closeAll = [&] {
        closeDescriptor(ext.memory);
        closeDescriptor(ext.ready);
        closeDescriptor(ext.released);
    };
    if (ext.type != bgfx::ExternalTexture::Handle::OpaqueFd) {
        closeAll();
        RENDER_WARN("direct sharing: the export is not a descriptor GL can"
                    " import; the composite copies instead");
        return false;
    }
    // The same GPU, or the import means nothing: GL lists the devices it
    // drives and one of them has to be the one bgfx rendered on.
    GLint devices = 0;
    glGetIntegerv(GL_NUM_DEVICE_UUIDS_EXT, &devices);
    bool same = false;
    for (GLint i = 0; i < devices && !same; ++i) {
        GLubyte uuid[16] = {};
        gl.GetUnsignedBytei_vEXT(GL_DEVICE_UUID_EXT, GLuint(i), uuid);
        same = std::memcmp(uuid, ext.deviceUuid, sizeof(uuid)) == 0;
    }
    if (!same) {
        closeAll();
        RENDER_WARN("direct sharing: GL runs on another GPU than bgfx ("
                    << devices << " GL device(s), none matches); the"
                    " composite copies instead");
        return false;
    }

    while (glGetError() != GL_NO_ERROR) { }
    gl.CreateMemoryObjectsEXT(1, &slot.glMemory);
    if (ext.dedicated) {
        const GLint yes = GL_TRUE;
        gl.MemoryObjectParameterivEXT(slot.glMemory, GL_DEDICATED_MEMORY_OBJECT_EXT, &yes);
    }
    // GL takes the descriptor on success, so from here on only the ones
    // not yet imported are ours to close.
    gl.ImportMemoryFdEXT(slot.glMemory, ext.size, GL_HANDLE_TYPE_OPAQUE_FD_EXT,
                         GLint(ext.memory));
    if (glGetError() != GL_NO_ERROR) {
        closeDescriptor(ext.ready);
        closeDescriptor(ext.released);
        interopDropGL(slot);
        RENDER_WARN("direct sharing: GL could not import the texture's"
                    " memory; the composite copies instead");
        return false;
    }
    glGenTextures(1, &slot.glTex);
    glBindTexture(GL_TEXTURE_2D, slot.glTex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_TILING_EXT, GL_OPTIMAL_TILING_EXT);
    gl.TexStorageMem2DEXT(GL_TEXTURE_2D, 1,
                          readbackFormat == bgfx::TextureFormat::RGBA16F ? GL_RGBA16F
                                                                        : GL_RGBA8,
                          readbackW, readbackH, slot.glMemory, 0);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glBindTexture(GL_TEXTURE_2D, 0);
    gl.GenSemaphoresEXT(1, &slot.glReady);
    gl.ImportSemaphoreFdEXT(slot.glReady, GL_HANDLE_TYPE_OPAQUE_FD_EXT, GLint(ext.ready));
    gl.GenSemaphoresEXT(1, &slot.glReleased);
    gl.ImportSemaphoreFdEXT(slot.glReleased, GL_HANDLE_TYPE_OPAQUE_FD_EXT,
                            GLint(ext.released));
    const GLenum err = glGetError();
    if (err != GL_NO_ERROR) {
        interopDropGL(slot);
        RENDER_WARN("direct sharing: GL could not open the shared texture ("
                    << Render::glErrorName(err) << "); the composite copies"
                    " instead");
        return false;
    }
    readbackShareRoute = ShareFd;
    return true;
}

bool BGFXView::interopImportD3D11(ReadbackSlot &slot, const bgfx::ExternalTexture &ext)
{
#ifdef _WIN32
    // Direct3D 11 (section 17). The KMT handle is the resource's own
    // and never closed; the fences' NT handles are ours, and GL does not
    // take a Win32 handle over when it imports one (EXT_external_objects_win32),
    // so they are closed here whatever happens.
    struct Fences {
        const bgfx::ExternalTexture &ext;
        ~Fences()
        {
            if (ext.ready)
                CloseHandle(HANDLE(uintptr_t(ext.ready)));
            if (ext.released)
                CloseHandle(HANDLE(uintptr_t(ext.released)));
        }
    } fences{ext};
    const InteropGL &gl = interopGL();
    const ShareMode mode = readbackShareMode();
    const auto copyInstead = [](const std::string &why) {
        RENDER_WARN("direct sharing: " << why.c_str() << "; the composite copies instead");
        return false;
    };

    // The same GPU, or the import means nothing. GL says which adapter it
    // drives where it has GL_EXT_memory_object_win32; without it, opening
    // the device below is the test (WGL_NV_DX_interop2 refuses another
    // adapter's).
    if (gl.okWin32) {
        while (glGetError() != GL_NO_ERROR) { }
        GLubyte luid[8] = {};
        gl.GetUnsignedBytevEXT(GL_DEVICE_LUID_EXT, luid);
        if (glGetError() == GL_NO_ERROR
                && std::memcmp(luid, ext.deviceLuid, sizeof(luid)) != 0)
            return copyInstead("GL runs on another GPU than Direct3D 11"
                               " (their adapter LUIDs differ)");
    }

    // WGL_NV_DX_interop2 only where it has been proved (714): GL and
    // Direct3D 11 both on NVIDIA. Intel's GL (UHD 770, both APIs on that
    // one adapter) did not refuse Direct3D 11's device as the extension
    // says a driver does: wglDXOpenDeviceNV faulted inside the driver at
    // the first import, every time. So no driver that has not been proved
    // is asked, and anything else copies -- unless the memory-object route
    // is named, which says so itself where it cannot share.
    if (mode != ShareMode::MemObj) {
        const char *glVendor = reinterpret_cast<const char *>(glGetString(GL_VENDOR));
        const uint16_t d3dVendor = bgfx::getCaps()->vendorId;
        if (!glVendor || !std::strstr(glVendor, "NVIDIA") || d3dVendor != BGFX_PCI_ID_NVIDIA) {
            char why[256];
            std::snprintf(why, sizeof(why),
                          "WGL_NV_DX_interop2 is taken only with GL and Direct3D 11 both"
                          " on NVIDIA, and here GL is \"%s\" and Direct3D 11's adapter"
                          " vendor 0x%04x",
                          glVendor ? glVendor : "unknown", unsigned(d3dVendor));
            // Which way was taken, and no fault: nothing was tried, so it
            // is no line for the user
            FC_RENDER_LOG("direct sharing: %s; the composite copies instead\n", why);
            return false;
        }
    }

    // Every slot takes the route the first import took.
    std::string whyNot;
    const int route = readbackShareRoute;
    const GLenum format =
        readbackFormat == bgfx::TextureFormat::RGBA16F ? GL_RGBA16F : GL_RGBA8;
    const auto nearest = [] {
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    };

    // ---- WGL_NV_DX_interop2: GL opens bgfx's texture by pointer ----
    if ((route == ShareNone || route == ShareNvDx) && mode != ShareMode::MemObj
            && gl.okNvDx && ext.native) {
        if (!nvdxDevice) {
            nvdxDevice = gl.DXOpenDeviceNV(bgfx::getInternalData()->context);
            if (!nvdxDevice)
                whyNot = "WGL_NV_DX_interop2 could not open Direct3D 11's"
                         " device (error " + std::to_string(GetLastError()) + ")";
        }
        if (nvdxDevice) {
            glGenTextures(1, &slot.glTex);
            slot.nvdxObject = gl.DXRegisterObjectNV(
                    nvdxDevice, reinterpret_cast<void *>(uintptr_t(ext.native)),
                    slot.glTex, GL_TEXTURE_2D, WGL_ACCESS_READ_ONLY_NV);
            if (slot.nvdxObject && gl.DXLockObjectsNV(nvdxDevice, 1, &slot.nvdxObject)) {
                glBindTexture(GL_TEXTURE_2D, slot.glTex);
                nearest();
                glBindTexture(GL_TEXTURE_2D, 0);
                gl.DXUnlockObjectsNV(nvdxDevice, 1, &slot.nvdxObject);
                readbackShareRoute = ShareNvDx;
                noteReadbackRoute("direct sharing (WGL_NV_DX_interop2), no copy");
                return true;
            }
            whyNot = "WGL_NV_DX_interop2 could not register the texture"
                     " (error " + std::to_string(GetLastError()) + ")";
            interopDropGL(slot);
        }
        if (route == ShareNvDx || mode == ShareMode::NvDx)
            return copyInstead(whyNot);
    }
    else if (mode == ShareMode::NvDx) {
        return copyInstead("FC_BGFX_READBACK_SHARE=nvdx, and WGL has no WGL_NV_DX_interop2");
    }

    // ---- GL_EXT_memory_object_win32: the KMT handle, fences as semaphores ----
    if (!gl.okWin32)
        return copyInstead(whyNot.empty() ? std::string("GL has no GL_EXT_memory_object_win32")
                                          : whyNot);
    if (!ext.ready || !ext.released)
        return copyInstead((whyNot.empty() ? std::string() : whyNot + "; ")
                           + "Direct3D 11 has no shared fences (11.4) to order"
                             " GL_EXT_memory_object_win32");
    while (glGetError() != GL_NO_ERROR) { }
    gl.CreateMemoryObjectsEXT(1, &slot.glMemory);
    const GLint yes = GL_TRUE;
    gl.MemoryObjectParameterivEXT(slot.glMemory, GL_DEDICATED_MEMORY_OBJECT_EXT, &yes);
    // ext.size is 0 on Direct3D 11, which cannot say how big its padded
    // allocation is: GL then takes the image's own size. Width x height x
    // texel is too small for the texture over it (GL_INVALID_VALUE, measured
    // 400x300 RGBA8 on NVIDIA 596.71, which took 0 or >= 589824 bytes).
    gl.ImportMemoryWin32HandleEXT(slot.glMemory, ext.size, GL_HANDLE_TYPE_D3D11_IMAGE_KMT_EXT,
                                  reinterpret_cast<void *>(uintptr_t(ext.memory)));
    // Each step says its own error: which one refused is the diagnosis.
    const char *step = "the memory";
    GLenum err = glGetError();
    if (err == GL_NO_ERROR) {
        step = "the texture over it";
        glGenTextures(1, &slot.glTex);
        glBindTexture(GL_TEXTURE_2D, slot.glTex);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_TILING_EXT, GL_OPTIMAL_TILING_EXT);
        gl.TexStorageMem2DEXT(GL_TEXTURE_2D, 1, format, readbackW, readbackH,
                              slot.glMemory, 0);
        nearest();
        glBindTexture(GL_TEXTURE_2D, 0);
        err = glGetError();
    }
    if (err == GL_NO_ERROR) {
        step = "the fences";
        gl.GenSemaphoresEXT(1, &slot.glReady);
        gl.ImportSemaphoreWin32HandleEXT(slot.glReady, GL_HANDLE_TYPE_D3D12_FENCE_EXT,
                                         reinterpret_cast<void *>(uintptr_t(ext.ready)));
        gl.GenSemaphoresEXT(1, &slot.glReleased);
        gl.ImportSemaphoreWin32HandleEXT(slot.glReleased, GL_HANDLE_TYPE_D3D12_FENCE_EXT,
                                         reinterpret_cast<void *>(uintptr_t(ext.released)));
        err = glGetError();
    }
    if (err != GL_NO_ERROR) {
        interopDropGL(slot);
        return copyInstead((whyNot.empty() ? std::string() : whyNot + "; ")
                           + "GL could not open the shared texture"
                             " (GL_EXT_memory_object_win32, " + step + ": "
                           + Render::glErrorName(err) + ")");
    }
    readbackShareRoute = ShareMemObj;
    noteReadbackRoute(whyNot.empty()
            ? "direct sharing (GL_EXT_memory_object_win32), no copy"
            : ("direct sharing (GL_EXT_memory_object_win32; " + whyNot + "), no copy").c_str());
    return true;
#else
    (void)slot;
    (void)ext;
    return false;
#endif
}

bool BGFXView::interopImportMetal(ReadbackSlot &slot, const bgfx::ExternalTexture &ext)
{
#ifdef __APPLE__
    // Metal (section 18). The IOSurface and the two events are new
    // references, ours: kept in the slot on success, released here
    // otherwise.
    void *surface = reinterpret_cast<void *>(uintptr_t(ext.memory));
    void *ready = reinterpret_cast<void *>(uintptr_t(ext.ready));
    void *released = reinterpret_cast<void *>(uintptr_t(ext.released));
    const auto releaseAll = [&] {
        cfRelease(surface);
        cfRelease(ready);
        cfRelease(released);
    };
    if (!ready || !released) {
        releaseAll();
        RENDER_WARN("direct sharing: Metal exported the texture without its events;"
                    " the composite copies instead");
        return false;
    }
    // The same GPU, or the IOSurface is a copy away: CGL names the GPU
    // its renderer drives by the registry id Metal reports.
    uint64_t metalId = 0;
    std::memcpy(&metalId, ext.deviceLuid, sizeof(metalId));
    const uint64_t glId = glRegistryId();
    if (glId == 0 || glId != metalId) {
        releaseAll();
        char ids[64];
        std::snprintf(ids, sizeof(ids), "0x%llx against 0x%llx", (unsigned long long)glId,
                      (unsigned long long)metalId);
        RENDER_WARN("direct sharing: GL runs on another GPU than Metal (registry id "
                    << ids << "); the composite copies instead");
        return false;
    }

    // GL takes an 8-bit IOSurface only as BGRA (RGBA / UNSIGNED_BYTE is
    // kCGLBadValue), and the bytes are bgfx's RGBA: red and blue arrive
    // swapped, and the quad swaps them back (readbackBgraProg). The
    // half-float one is taken as it is.
    const bool half = readbackFormat == bgfx::TextureFormat::RGBA16F;
    while (glGetError() != GL_NO_ERROR) { }
    glGenTextures(1, &slot.glTex);
    glBindTexture(GL_TEXTURE_RECTANGLE_ARB, slot.glTex);
    const CGLError err = CGLTexImageIOSurface2D(
        CGLGetCurrentContext(), GL_TEXTURE_RECTANGLE_ARB, half ? GL_RGBA16F_ARB : GL_RGBA,
        readbackW, readbackH, half ? GL_RGBA : GL_BGRA,
        half ? GL_HALF_FLOAT_ARB : GL_UNSIGNED_INT_8_8_8_8_REV, static_cast<IOSurfaceRef>(surface),
        0);
    glTexParameteri(GL_TEXTURE_RECTANGLE_ARB, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_RECTANGLE_ARB, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
    glTexParameteri(GL_TEXTURE_RECTANGLE_ARB, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_RECTANGLE_ARB, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glBindTexture(GL_TEXTURE_RECTANGLE_ARB, 0);
    if (err != kCGLNoError) {
        interopDropGL(slot);
        releaseAll();
        RENDER_WARN("direct sharing: GL could not open the IOSurface ("
                    << CGLErrorString(err) << "); the composite copies instead");
        return false;
    }

    // The legacy profile has no texture swizzle (GL_ARB_texture_swizzle
    // is not listed, and the parameter is GL_INVALID_ENUM): a
    // fragment-only GLSL 1.20 program samples .bgra, the vertex stage
    // staying fixed-function like the rest of the quad.
    if (!half && !readbackBgraProg) {
        QOpenGLFunctions *f = QOpenGLContext::currentContext()->functions();
        static const char *src = "#version 120\n"
                                 "#extension GL_ARB_texture_rectangle : enable\n"
                                 "uniform sampler2DRect frame;\n"
                                 "void main()\n"
                                 "{\n"
                                 "    gl_FragColor = texture2DRect(frame, gl_TexCoord[0].st).bgra;\n"
                                 "}\n";
        const GLuint shader = f->glCreateShader(GL_FRAGMENT_SHADER);
        f->glShaderSource(shader, 1, &src, nullptr);
        f->glCompileShader(shader);
        GLint compiled = 0, linked = 0;
        f->glGetShaderiv(shader, GL_COMPILE_STATUS, &compiled);
        const GLuint prog = f->glCreateProgram();
        f->glAttachShader(prog, shader);
        f->glLinkProgram(prog);
        f->glGetProgramiv(prog, GL_LINK_STATUS, &linked);
        f->glDeleteShader(shader);
        if (!compiled || !linked) {
            f->glDeleteProgram(prog);
            interopDropGL(slot);
            releaseAll();
            RENDER_WARN("direct sharing: GL did not build the program that reads an 8-bit"
                        " IOSurface; the composite copies instead");
            return false;
        }
        readbackBgraProg = prog;
    }

    slot.mtlSurface = surface;
    slot.mtlReady = ready;
    slot.mtlReleased = released;
    interopGL().GenFencesAPPLE(1, &slot.glFence);
    readbackShareRoute = ShareIOSurface;
    return true;
#else
    (void)slot;
    (void)ext;
    return false;
#endif
}

void BGFXView::interopWait(ReadbackSlot &slot)
{
    const InteropGL &gl = interopGL();
#ifdef __APPLE__
    if (readbackShareRoute == ShareIOSurface) {
        // GL cannot wait on a Metal event, so the CPU does: `ready`
        // reaches the slot's write count when the GPU has run the frame
        // that wrote it -- the frame just submitted, for the newest.
        const uint64_t want = slot.writes;
        if (mtlEventValue(slot.mtlReady) >= want)
            return;
        const int64_t freq = bx::getHPFrequency();
        const int64_t t0 = bx::getHPCounter();
        while (mtlEventValue(slot.mtlReady) < want) {
            if (bx::getHPCounter() - t0 > 2 * freq) {
                RENDER_WARN("direct sharing: Metal had not finished a write after 2 s;"
                            " the frame shows what the slot holds");
                break;
            }
            std::this_thread::yield();
        }
        return;
    }
#endif
#ifdef _WIN32
    if (readbackShareRoute == ShareNvDx) {
        // The lock is the hand-over: the driver orders it after
        // Direct3D's write, and Direct3D may not touch the texture again
        // until it is unlocked (interopRelease).
        gl.DXLockObjectsNV(nvdxDevice, 1, &slot.nvdxObject);
        return;
    }
    if (readbackShareRoute == ShareMemObj) {
        // A fence counts: `ready` reaches the slot's write count with the
        // submission that made the last write. No layouts: a Direct3D
        // image has none for GL to transition.
        const uint64_t value = slot.writes;
        gl.SemaphoreParameterui64vEXT(slot.glReady, GL_D3D12_FENCE_VALUE_EXT, &value);
        gl.WaitSemaphoreEXT(slot.glReady, 0, nullptr, 0, nullptr, nullptr);
        return;
    }
#endif
    const GLenum layout = GL_LAYOUT_GENERAL_EXT;
    gl.WaitSemaphoreEXT(slot.glReady, 0, nullptr, 1, &slot.glTex, &layout);
}

void BGFXView::interopRelease(ReadbackSlot &slot)
{
    if (!slot.held)
        return;
    slot.held = false;
#ifdef __APPLE__
    if (readbackShareRoute == ShareIOSurface) {
        // GL's reads of the slot first: the fence set after the quad that
        // last drew it, which a frame later has long passed. Then the Mth
        // release sets M, which bgfx's next write of the texture waits
        // for on the GPU (releaseExternalTexture counts them) -- set
        // before bgfx counts it, so that wait never outlasts this call.
        if (slot.fenced) {
            interopGL().FinishFenceAPPLE(slot.glFence);
            slot.fenced = false;
        }
        const uint64_t value = ++slot.releases;
        mtlEventSet(slot.mtlReleased, value);
        bgfx::releaseExternalTexture(slot.tex);
        return;
    }
#endif
#ifdef _WIN32
    if (readbackShareRoute == ShareNvDx) {
        // bgfx's fences are not used on this route, so bgfx is not told.
        interopGL().DXUnlockObjectsNV(nvdxDevice, 1, &slot.nvdxObject);
        return;
    }
    if (readbackShareRoute == ShareMemObj) {
        // The Mth release signals M, which bgfx's next write of the
        // texture waits for (releaseExternalTexture counts them).
        const uint64_t value = ++slot.releases;
        interopGL().SemaphoreParameterui64vEXT(slot.glReleased, GL_D3D12_FENCE_VALUE_EXT,
                                               &value);
        interopGL().SignalSemaphoreEXT(slot.glReleased, 0, nullptr, 0, nullptr, nullptr);
        glFlush();
        bgfx::releaseExternalTexture(slot.tex);
        return;
    }
#endif
    const GLenum layout = GL_LAYOUT_GENERAL_EXT;
    interopGL().SignalSemaphoreEXT(slot.glReleased, 0, nullptr, 1, &slot.glTex, &layout);
    // Submitted now: Vulkan may not wait on a binary semaphore whose
    // signal has not been submitted yet, and the frame that reuses this
    // slot can come before the widget's swap would have flushed it.
    glFlush();
    bgfx::releaseExternalTexture(slot.tex);
}

void BGFXView::interopDropGL(ReadbackSlot &slot)
{
#ifdef _WIN32
    if (slot.nvdxObject) {
        // Unregistered now, before the texture's deferred delete, and with
        // a GL context current as WGL asks.
        const bool none = !QOpenGLContext::currentContext();
        if (none)
            _BGFXLib.makeCurrent();
        if (slot.held)
            interopGL().DXUnlockObjectsNV(nvdxDevice, 1, &slot.nvdxObject);
        interopGL().DXUnregisterObjectNV(nvdxDevice, slot.nvdxObject);
        if (none)
            _BGFXLib.doneCurrent();
        slot.nvdxObject = nullptr;
    }
    slot.writes = slot.releases = 0;
#endif
#ifdef __APPLE__
    if (slot.glFence)
        _BGFXLib.freeResource(slot.glFence, freeAppleFence);
    cfRelease(slot.mtlSurface);
    cfRelease(slot.mtlReady);
    cfRelease(slot.mtlReleased);
    slot.mtlSurface = slot.mtlReady = slot.mtlReleased = nullptr;
    slot.glFence = 0;
    slot.fenced = false;
    slot.writes = slot.releases = 0;
#endif
    if (slot.glTex)
        _BGFXLib.freeTexture(slot.glTex);
    if (slot.glMemory)
        _BGFXLib.freeResource(slot.glMemory, freeGLMemoryObject);
    if (slot.glReady)
        _BGFXLib.freeResource(slot.glReady, freeGLSemaphore);
    if (slot.glReleased)
        _BGFXLib.freeResource(slot.glReleased, freeGLSemaphore);
    slot.glTex = slot.glMemory = slot.glReady = slot.glReleased = 0;
    slot.held = false;
}

GLuint BGFXView::interopLand(uint32_t frameNum)
{
    // Counted as shared only where it was: a frame whose import fails
    // shows nothing shared, and the report would say "mixed" for a view
    // that never shared a frame.
    // Same choice as the copy: the newest that has landed is shown, and
    // every other landed one goes straight back. Landed here means the
    // frame that wrote it has been submitted -- the frame just returned
    // -- so a copy queued this frame is shown this frame.
    int fresh = -1;
    for (int i = 0; i < int(readbackSlots.size()); ++i) {
        const ReadbackSlot &slot = readbackSlots[size_t(i)];
        if (!slot.readyFrame || frameNum < slot.readyFrame)
            continue;
        if (fresh < 0 || slot.readyFrame > readbackSlots[size_t(fresh)].readyFrame)
            fresh = i;
    }
    if (fresh < 0) {
        ++readbackStats.shared;
        ++readbackStats.stale;
        return readbackShown >= 0 ? readbackSlots[size_t(readbackShown)].glTex : 0;
    }
    for (int i = 0; i < int(readbackSlots.size()); ++i) {
        ReadbackSlot &slot = readbackSlots[size_t(i)];
        if (!slot.readyFrame || frameNum < slot.readyFrame)
            continue;
        if (!slot.glTex && !interopImport(slot)) {
            // For good: the ring is rebuilt for the copy by the next
            // frame's queue (ensureReadbackTarget sees the route change).
            readbackShare = 0;
            for (auto &s : readbackSlots) {
                interopDropGL(s);
                s.readyFrame = 0;
                s.queuedFrame = 0;
            }
            readbackShown = -1;
            return 0;
        }
        // Every write bgfx signalled is waited for exactly once, the
        // skipped ones too: a binary semaphore left signalled could not
        // be signalled again.
        interopWait(slot);
        if (i == fresh) {
            ++readbackStats.landed;
            if (slot.queuedFrame)
                readbackStats.latencySum += uint32_t(slot.readyFrame - slot.queuedFrame);
        }
        slot.readyFrame = 0;
        slot.queuedFrame = 0;
        slot.held = true;
        if (i != fresh)
            interopRelease(slot);
    }
    if (readbackShown >= 0 && readbackShown != fresh)
        interopRelease(readbackSlots[size_t(readbackShown)]);
    readbackShown = fresh;
    ++readbackStats.shared;
    return readbackSlots[size_t(fresh)].glTex;
}

void BGFXView::blitReadback(uint32_t frameNum, int dstX, int dstY,
                            int dstH)
{
    ++readbackStats.frames;
    // Cleared for the whole frame, not just where it is set. A STALE
    // frame redraws the previous image -- which on the frame after a
    // probe is the previous PATTERN -- and a nonce left standing from
    // that probe would then be found by the `before` sample, since the
    // previous frame's quad really did draw it. That reads as
    // INSTRUMENT BLIND, condemning a composite that is working. A probe
    // is only ever the frame that uploaded one.
    readbackProbeNonce = 0;

    // Direct sharing: the slot's texture is itself the GL texture, so
    // there is nothing to upload -- GL waits on the GPU for whatever has
    // landed and the quad samples the newest (interopLand).
    GLuint drawTex = 0;
    bool haveImage = false;
    if (readbackRingShared) {
        drawTex = interopLand(frameNum);
        haveImage = drawTex != 0;
        if (haveImage) {
            readbackGLW = readbackW;
            readbackGLH = readbackH;
        }
    }
    else {
        // ---- has anything landed? ----
        //
        // bgfx says which frame will have filled each buffer, and until
        // then it is being written from the render thread. Show the NEWEST
        // that has landed and free every other landed one unread: an older
        // copy is a picture of a camera the user has already turned past,
        // and uploading it would put the frame backwards.
        //
        // A frame that finds nothing landed redraws the previous image
        // rather than waiting. That is the pipelined form: what is on
        // screen trails the scene by a frame or two, and that lag is as
        // much its cost as the milliseconds are. A frame that waited
        // (syncReadback) finds its own copy here and trails nothing.
        // Landed once, here, for the whole frame: a polled copy landing
        // between two looks would be handed back to the ring unshown.
        // A copy that landed failed (the device lost) holds nothing of its
        // frame: it goes back to the ring unshown, as a landed one does.
        std::vector<char> landed(readbackSlots.size(), 0);
        for (size_t i = 0; i < readbackSlots.size(); ++i)
            landed[i] = char(slotState(readbackSlots[i], frameNum));
        int fresh = -1;
        for (int i = 0; i < int(readbackSlots.size()); ++i) {
            ReadbackSlot &slot = readbackSlots[size_t(i)];
            if (landed[size_t(i)] != 1)
                continue;
            if (fresh < 0
                    || slot.queuedFrame > readbackSlots[size_t(fresh)].queuedFrame)
                fresh = i;
        }
        // The hold (FC_BGFX_READBACK_DELAY) pretends nothing has landed, so
        // the not-yet-filled path below runs for as long as asked.
        if (fresh >= 0 && readbackDelayFrames() > 0
                && int(readbackStats.frames) <= readbackDelayFrames())
            fresh = -1;
        // Older than what the screen shows already: not shown (it is freed
        // with the other landed ones below)
        if (fresh >= 0 && readbackShownQueued
                && readbackSlots[size_t(fresh)].queuedFrame
                && readbackSlots[size_t(fresh)].queuedFrame <= readbackShownQueued)
            fresh = -1;
        if (fresh >= 0) {
            if (readbackSlots[size_t(fresh)].queuedFrame)
                readbackShownQueued = readbackSlots[size_t(fresh)].queuedFrame;
            ++readbackStats.landed;
            ReadbackSlot &slot = readbackSlots[size_t(fresh)];
            if (slot.queuedFrame)
                readbackStats.latencySum += uint32_t(
                    (slot.ticket ? frameNum : slot.readyFrame) - slot.queuedFrame);

            const unsigned char *rgba = slot.pixels.data();
            if (readbackFormat == bgfx::TextureFormat::RGBA16F) {
                // The colour-managed case: the scene colour is linear
                // half-float and no GL upload takes that. Decoding it here
                // is the honest cost of running the composite without an
                // output transform to do it on the GPU, and it is why the
                // report prints convert separately -- it is not the route's
                // cost, it is the configuration's.
                const int64_t t0 = bx::getHPCounter();
                const size_t n = size_t(readbackW) * readbackH * 4;
                const uint16_t *src =
                    reinterpret_cast<const uint16_t *>(slot.pixels.data());
                for (size_t i = 0; i < n; ++i) {
                    const float v = bx::halfToFloat(src[i]);
                    // NaN walks through min/max untouched and lround(NaN)
                    // is undefined -- the same trap the capture decode
                    // already paid for.
                    const float f = (v == v && v - v == 0.0f)
                        ? std::min(std::max(v, 0.0f), 1.0f) : 0.0f;
                    readbackRGBA[i] = (unsigned char) std::lround(f * 255.0f);
                }
                rgba = readbackRGBA.data();
                readbackStats.convertMs +=
                    1000.0 * double(bx::getHPCounter() - t0)
                    / double(bx::getHPFrequency());
            }

            // ---- the copy ----
            //
            // RGBA8 / UNSIGNED_BYTE deliberately, not BGRA: section 2
            // measured RGBA 2.9x faster here and 3.5x on the discrete box,
            // because BGRA falls off the driver's fast DMA route rather
            // than merely costing a swizzle. bgfx hands back RGBA already,
            // so there is nothing to trade away for it.
            // ---- probe frames (FC_BGFX_READBACK_VERIFY) ----
            //
            // Every Nth landed frame uploads a synthetic pattern INSTEAD of
            // the scene, and the verify below then asks whether that exact
            // pattern reached the destination framebuffer. Replacing the
            // real frame is the point: the pattern travels the whole path
            // the frame travels -- this texture, this upload, this quad --
            // so a pass means that path works, and nothing but this quad
            // could have put those texels there.
            //
            // Generated before the upload timer starts: the hashing is the
            // instrument's cost, not the composite's.
            const int verifyPeriod = readbackVerifyPeriod();
            if (verifyPeriod > 0
                    && (readbackStats.landed % uint32_t(verifyPeriod)) == 0) {
                // Never 0 -- that is the "not a probe frame" value.
                readbackProbeNonce = (readbackStats.landed << 1) | 1u;
                readbackProbePixels.resize(size_t(readbackW) * readbackH * 4);
                for (int y = 0; y < int(readbackH); ++y) {
                    unsigned char *row = readbackProbePixels.data()
                        + size_t(y) * readbackW * 4;
                    for (int x = 0; x < int(readbackW); ++x)
                        readbackProbeTexel(readbackProbeNonce, x, y, row + x * 4);
                }
                rgba = readbackProbePixels.data();
            }

            const int64_t t0 = bx::getHPCounter();
            if (!readbackGLTex) {
                glGenTextures(1, &readbackGLTex);
                readbackGLW = readbackGLH = 0;
                readbackGLFilled = false;
            }
            glBindTexture(GL_TEXTURE_2D, readbackGLTex);
            if (readbackGLW != readbackW || readbackGLH != readbackH) {
                // Re-specify only on a resize; the steady state below is a
                // single glTexSubImage2D into storage that already exists.
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
                glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
                glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, readbackW, readbackH, 0,
                             GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
                readbackGLW = readbackW;
                readbackGLH = readbackH;
            }
            glPixelStorei(GL_UNPACK_ALIGNMENT, 4);
            glTexSubImage2D(GL_TEXTURE_2D, 0, 0, 0, readbackW, readbackH,
                            GL_RGBA, GL_UNSIGNED_BYTE, rgba);
            readbackGLFilled = true;
            readbackStats.uploadMs += 1000.0 * double(bx::getHPCounter() - t0)
                / double(bx::getHPFrequency());
        }
        else {
            ++readbackStats.stale;
        }
        // Every landed slot goes back to the ring, read or skipped.
        for (size_t i = 0; i < readbackSlots.size(); ++i) {
            if (landed[i]) {
                ReadbackSlot &slot = readbackSlots[i];
                slot.readyFrame = 0;
                slot.queuedFrame = 0;
                slot.ticket = 0;
            }
        }
        if (!readbackPolledInFlight())
            readbackPolledSince = 0;
        drawTex = readbackGLTex;
        haveImage = readbackGLFilled;
    }

    if (!haveImage) {
        // Nothing has landed YET -- the first frames of a pipelined
        // route legitimately have no image to show. Returning here is
        // what left the viewport holding uninitialized garbage until
        // the first copy arrived: black with a stale block of whatever
        // the framebuffer last contained, seen on Windows as a pink
        // rectangle, and persisting until the user did something that
        // forced a redraw.
        //
        // Nothing else was going to paint it. The viewer keys its own
        // clear on whether the backend rendered
        // (View3DInventorViewer::renderScene, `externalRendered`), and
        // the backend DID render -- the frame simply has not reached
        // the widget yet -- so the viewer skipped its clear; and at
        // render cache mode 3 Coin emits no per-frame geometry to
        // cover it either.
        //
        // So this route clears when it cannot draw. Exactly the
        // argument the mandatory depth clear below already makes: this
        // composite suppresses the viewer's clear, so this composite
        // owns it. That reasoning covers colour just as much as depth,
        // and the first version applied it to depth alone.
        //
        // Scissored to the destination rect, or a sub-view would clear
        // its neighbours (docs/SplitViews.md) -- the same care the
        // viewer's own canvas-residue fallback takes.
        const int cx0 = dstX;
        const int cy0 = dstH > 0 ? dstH - dstY - height : 0;
        GLboolean hadScissor = glIsEnabled(GL_SCISSOR_TEST);
        GLint oldBox[4];
        glGetIntegerv(GL_SCISSOR_BOX, oldBox);
        glEnable(GL_SCISSOR_TEST);
        glScissor(cx0, cy0, width, height);
        // The frame's own background colour, so the view comes up in
        // the colour it is about to be drawn in rather than flashing
        // black. Alpha 0 matches the clear the viewer would have done
        // itself had it not been told to stand aside.
        const uint32_t c = bgFillColor;
        glClearColor(float((c >> 24) & 0xff) / 255.0f,
                     float((c >> 16) & 0xff) / 255.0f,
                     float((c >> 8) & 0xff) / 255.0f,
                     0.0f);
        glDepthMask(GL_TRUE);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        glScissor(oldBox[0], oldBox[1], oldBox[2], oldBox[3]);
        if (!hadScissor)
            glDisable(GL_SCISSOR_TEST);
        checkGLError("readback composite first-frame clear");
        return;
    }

    // ---- the quad ----
    //
    // Fixed function on purpose. The destination is the QOpenGLWidget's
    // framebuffer, and that context is a COMPATIBILITY one in every
    // build of this application -- Coin's drawing needs it, which on
    // macOS is also what caps it at GL 2.1. So the one thing guaranteed
    // to be there is GL 1.1, and a shader pipeline would have to be
    // written twice to cover the same ground. glPushAttrib carries the
    // whole state block back for Coin, which traverses next.
    const int64_t t0 = bx::getHPCounter();
    glPushAttrib(GL_ALL_ATTRIB_BITS);
    glMatrixMode(GL_PROJECTION);
    glPushMatrix();
    glLoadIdentity();
    glMatrixMode(GL_MODELVIEW);
    glPushMatrix();
    glLoadIdentity();

    // A sub-view lands at its rect of the destination surface; the
    // caller's y is top-left, GL's is bottom-left. Same arithmetic as
    // blit(), so the two composites place a sub-view identically.
    const int dx0 = dstX;
    const int dy0 = dstH > 0 ? dstH - dstY - height : 0;
    glViewport(dx0, dy0, readbackGLW, readbackGLH);

    glDisable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    glDisable(GL_CULL_FACE);
    glDisable(GL_LIGHTING);
    glDisable(GL_SCISSOR_TEST);
    // The GL blit transfers depth as well as colour, so Coin's chrome
    // depth-tests against the frame it draws over. This route cannot:
    // reading depth back would double its cost and there is no portable
    // upload for it. A CLEARED depth buffer is the honest substitute --
    // chrome then draws over the frame unconditionally, which is what
    // the overlay feeds want anyway. It is not optional: nothing else
    // clears it, because a backend-rendered frame suppresses the
    // viewer's own clear (View3DInventorViewer::renderScene), so
    // without this Coin would test against whatever the last frame
    // left. Scissor is already off above, or the clear would be
    // clipped.
    glDepthMask(GL_TRUE);
    glClear(GL_DEPTH_BUFFER_BIT);
    glDepthMask(GL_FALSE);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    // Metal's shared ring is IOSurfaces, which GL opens as rectangle
    // textures: sampled in texels, and an 8-bit one through the program
    // that swaps red and blue back (section 18).
    const bool rect = readbackRingShared && readbackShareRoute == ShareIOSurface;
    const GLenum target = rect ? GLenum(GL_TEXTURE_RECTANGLE_ARB) : GLenum(GL_TEXTURE_2D);
    const float su = rect ? float(readbackGLW) : 1.0f;
    const float sv = rect ? float(readbackGLH) : 1.0f;
    const bool bgra = rect && readbackFormat != bgfx::TextureFormat::RGBA16F && readbackBgraProg;
    GLint prevProg = 0;
    if (bgra) {
        glGetIntegerv(GL_CURRENT_PROGRAM, &prevProg);
        QOpenGLContext::currentContext()->functions()->glUseProgram(readbackBgraProg);
    }
    glEnable(target);
    glBindTexture(target, drawTex);
    // REPLACE, not the default MODULATE: whatever colour the previous
    // traversal left current would otherwise tint the frame.
    glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);

    // Declared here rather than at the draw below because the verify
    // pass needs it too: it decides which destination row a source row
    // should have landed on.
    const bool flip = !bgfx::getCaps()->originBottomLeft;

    // The flip lives in the texture coordinates rather than in the CPU
    // buffer, where it would be a full image copy per frame. GL samples
    // bottom-up; a backend whose own origin is top-left (Metal, D3D)
    // read back its rows in that order and needs v inverted.
    const float v0 = flip ? 1.0f : 0.0f;
    const float v1 = flip ? 0.0f : 1.0f;
    // The other half of the A/B (see the verify block below the quad):
    // what the destination held BEFORE this quad drew.
    if (readbackProbeNonce && readbackGLW > 0 && readbackGLH > 0) {
        long long ignoredFlip = 0, ignoredNonZero = 0, ignoredSamples = 0;
        readbackProbeSample(readbackProbeNonce, flip, dx0, dy0,
                            readbackStats.verifyBeforeHits, ignoredFlip,
                            ignoredNonZero, ignoredSamples);
    }

    glBegin(GL_TRIANGLE_STRIP);
    glTexCoord2f(0.0f, v0 * sv); glVertex2f(-1.0f, -1.0f);
    glTexCoord2f(su,   v0 * sv); glVertex2f( 1.0f, -1.0f);
    glTexCoord2f(0.0f, v1 * sv); glVertex2f(-1.0f,  1.0f);
    glTexCoord2f(su,   v1 * sv); glVertex2f( 1.0f,  1.0f);
    glEnd();

    glBindTexture(target, 0);
    if (bgra)
        QOpenGLContext::currentContext()->functions()->glUseProgram(GLuint(prevProg));
#ifdef __APPLE__
    // GL's read of the shown slot ends at this fence; Metal may not write
    // the slot again until it has passed (interopRelease).
    if (rect && readbackShown >= 0) {
        ReadbackSlot &shown = readbackSlots[size_t(readbackShown)];
        if (shown.glFence) {
            interopGL().SetFenceAPPLE(shown.glFence);
            shown.fenced = true;
        }
    }
#endif

    // Did those pixels actually land? Read the destination back and
    // compare it with what was uploaded. Nothing outside the process
    // can answer this on macOS (see readbackVerify), and "the composite
    // cost 0.35 ms" is true of a quad that drew nothing at all.
    //
    // ! Measured BEFORE the quad as well as after, and that is the
    // point rather than a refinement. A check that only reads the
    // destination afterwards can agree with itself: if anything else
    // had already put that image there, the comparison passes and
    // proves nothing about this quad. Three separate instruments in
    // this session returned a correct-looking answer for exactly that
    // reason. `before` low and `after` high is the only pair that says
    // the quad is what drew it -- and a `before` that is ALSO high is
    // the instrument telling you it cannot see anything, which is rarer
    // than it sounds: most instruments fail by returning a number, not
    // by reporting that the number is meaningless.
    //
    // ! Do NOT delete the `before` sample once it has read low a
    // hundred runs in a row. It will look redundant and it is the
    // entire warrant for the other number.
    if (readbackProbeNonce && readbackGLW > 0 && readbackGLH > 0) {
        ++readbackStats.verifyProbes;
        readbackProbeSample(readbackProbeNonce, flip, dx0, dy0,
                            readbackStats.verifyAfterHits,
                            readbackStats.verifyFlipHits,
                            readbackStats.verifyAfterNonZero,
                            readbackStats.verifySamples);
    }

    glMatrixMode(GL_MODELVIEW);
    glPopMatrix();
    glMatrixMode(GL_PROJECTION);
    glPopMatrix();
    glPopAttrib();
    checkGLError("readback composite");
    readbackStats.drawMs += 1000.0 * double(bx::getHPCounter() - t0)
        / double(bx::getHPFrequency());
}

#endif // !FC_RENDERER_STANDALONE
