// Metal -> GL through an IOSurface, outside FreeCAD (docs/DeviceAdoption.md,
// the Metal port of direct sharing).
//
// Asks the questions the port rests on, on this Mac, with no window:
//   - does GL open a Metal-written IOSurface as a rectangle texture
//     (CGLTexImageIOSurface2D), for RGBA8 and RGBA16F, and which
//     internal format / format / type does it take;
//   - does a GL draw that samples it show exactly what Metal wrote, round
//     after round with a new picture each time (no stale texels);
//   - a counted MTLSharedEvent as `ready` (Metal signals N with its Nth
//     write; the CPU reads signaledValue) and as `released` (the CPU sets M
//     once a GL fence says GL has finished reading; Metal's next write
//     waits on the GPU for it);
//   - is GL on the GPU Metal runs on (the renderer's registry id against
//     MTLDevice.registryID).
//
// Build and run (prints one line per question and a verdict):
//   clang++ -std=c++17 -fobjc-arc -O1 scripts/metal-gl-iosurface-probe.mm \
//       -framework Metal -framework OpenGL -framework IOSurface \
//       -framework Foundation -framework CoreFoundation -o /tmp/mgl-probe
//   /tmp/mgl-probe [rounds]
#define GL_SILENCE_DEPRECATION 1
#import <Foundation/Foundation.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#include <OpenGL/OpenGL.h>
#include <OpenGL/CGLIOSurface.h>
#include <OpenGL/gl.h>
#include <OpenGL/glext.h>
#include <mach/mach_time.h>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

static double nowMs()
{
    static mach_timebase_info_data_t tb;
    if (!tb.denom)
        mach_timebase_info(&tb);
    return double(mach_absolute_time()) * tb.numer / tb.denom / 1e6;
}

static uint16_t toHalf(float f)
{
    __fp16 h = (__fp16)f;
    uint16_t u;
    std::memcpy(&u, &h, 2);
    return u;
}

// Texel (x, y) of round r: no channel ever 0, different every round.
static void texel(int r, int x, int y, uint8_t out[4])
{
    uint32_t h = uint32_t(x) * 73856093u ^ uint32_t(y) * 19349663u ^ uint32_t(r + 1) * 83492791u;
    h ^= h >> 13;
    h *= 0x5bd1e995u;
    h ^= h >> 15;
    out[0] = uint8_t(1 + (h & 0xff) % 254);
    out[1] = uint8_t(1 + ((h >> 8) & 0xff) % 254);
    out[2] = uint8_t(1 + ((h >> 16) & 0xff) % 254);
    out[3] = 255;
}

struct Fmt {
    const char *name;
    MTLPixelFormat mtl;
    OSType ios;
    int bpe;
    GLenum internal, format, type;
    bool swapRB;   // GL reads the bytes as BGRA: sample .bgra
    bool refused;  // the answer is that GL refuses it
};

int main(int argc, char **argv)
{
    @autoreleasepool {
        const int rounds = argc > 1 ? std::atoi(argv[1]) : 24;
        const int W = 401, H = 301;  // odd on purpose: row padding shows
        id<MTLDevice> dev = MTLCreateSystemDefaultDevice();
        if (!dev) {
            std::printf("FAIL no Metal device\n");
            return 1;
        }
        std::printf("INFO Metal device '%s' registryID 0x%llx\n", dev.name.UTF8String,
                    (unsigned long long)dev.registryID);
        id<MTLCommandQueue> queue = [dev newCommandQueue];

        // A legacy profile, as the widget's context is (Coin needs it).
        CGLPixelFormatAttribute attrs[] = {kCGLPFAAccelerated, kCGLPFAAllowOfflineRenderers,
                                           kCGLPFAColorSize, (CGLPixelFormatAttribute)24,
                                           (CGLPixelFormatAttribute)0};
        CGLPixelFormatObj pf = nullptr;
        GLint npf = 0;
        if (CGLChoosePixelFormat(attrs, &pf, &npf) != kCGLNoError || !pf) {
            std::printf("FAIL CGLChoosePixelFormat\n");
            return 1;
        }
        CGLContextObj ctx = nullptr;
        CGLCreateContext(pf, nullptr, &ctx);
        CGLSetCurrentContext(ctx);
        std::printf("INFO GL '%s' / '%s' / '%s'\n", (const char *)glGetString(GL_VENDOR),
                    (const char *)glGetString(GL_RENDERER), (const char *)glGetString(GL_VERSION));
        const std::string ext = (const char *)glGetString(GL_EXTENSIONS);
        const bool appleFence = ext.find("GL_APPLE_fence") != std::string::npos;
        const bool arbSync = ext.find("GL_ARB_sync") != std::string::npos;
        const bool rect = ext.find("GL_ARB_texture_rectangle") != std::string::npos
            || ext.find("GL_EXT_texture_rectangle") != std::string::npos;
        const bool swizzle = ext.find("GL_ARB_texture_swizzle") != std::string::npos
            || ext.find("GL_EXT_texture_swizzle") != std::string::npos;
        std::printf("INFO GL_APPLE_fence %d, GL_ARB_sync %d, texture_rectangle %d, texture_swizzle %d\n",
                    appleFence, arbSync, rect, swizzle);

        // GL's renderer registry id, against Metal's.
        {
            GLint vs = 0, rid = 0;
            CGLGetVirtualScreen(ctx, &vs);
            CGLGetParameter(ctx, kCGLCPCurrentRendererID, &rid);
            CGLRendererInfoObj info = nullptr;
            GLint n = 0;
            uint64_t reg = 0;
            bool found = false;
            if (CGLQueryRendererInfo(0xffffffff, &info, &n) == kCGLNoError) {
                for (GLint i = 0; i < n; ++i) {
                    GLint id = 0, lo = 0, hi = 0;
                    CGLDescribeRenderer(info, i, kCGLRPRendererID, &id);
                    if ((id & kCGLRendererIDMatchingMask) != (rid & kCGLRendererIDMatchingMask))
                        continue;
                    if (CGLDescribeRenderer(info, i, kCGLRPRegistryIDLow, &lo) == kCGLNoError
                        && CGLDescribeRenderer(info, i, kCGLRPRegistryIDHigh, &hi) == kCGLNoError) {
                        reg = (uint64_t(uint32_t(hi)) << 32) | uint32_t(lo);
                        found = true;
                        break;
                    }
                }
                CGLDestroyRendererInfo(info);
            }
            std::printf("%s GL renderer 0x%x registry id %s0x%llx, Metal's 0x%llx\n",
                        found && reg == dev.registryID ? "PASS" : "FAIL", rid,
                        found ? "" : "(not found) ", (unsigned long long)reg,
                        (unsigned long long)dev.registryID);
        }

        const Fmt fmts[] = {
            {"RGBA8 (RGBA/UNSIGNED_BYTE)", MTLPixelFormatRGBA8Unorm, 'RGBA', 4, GL_RGBA8, GL_RGBA,
             GL_UNSIGNED_BYTE, false, true},
            {"RGBA8 (BGRA/8888_REV, sampled .bgra)", MTLPixelFormatRGBA8Unorm, 'RGBA',
             4, GL_RGBA, GL_BGRA, GL_UNSIGNED_INT_8_8_8_8_REV, true, false},
            {"RGBA16F (RGBA/HALF_FLOAT)", MTLPixelFormatRGBA16Float, 'RGhA', 8, GL_RGBA16F_ARB,
             GL_RGBA, GL_HALF_FLOAT_ARB, false, false},
        };

        int verdictFail = 0;
        for (const Fmt &f : fmts) {
            NSDictionary *props = @{
                (id)kIOSurfaceWidth: @(W),
                (id)kIOSurfaceHeight: @(H),
                (id)kIOSurfaceBytesPerElement: @(f.bpe),
                (id)kIOSurfacePixelFormat: @(f.ios),
            };
            IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)props);
            if (!surf) {
                std::printf("FAIL %s: IOSurfaceCreate\n", f.name);
                ++verdictFail;
                continue;
            }
            const size_t stride = IOSurfaceGetBytesPerRow(surf);
            MTLTextureDescriptor *d =
                [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:f.mtl
                                                                   width:W
                                                                  height:H
                                                               mipmapped:NO];
            d.usage = MTLTextureUsageShaderRead | MTLTextureUsageRenderTarget;
            d.storageMode = MTLStorageModeShared;
            id<MTLTexture> mt = [dev newTextureWithDescriptor:d iosurface:surf plane:0];
            if (!mt) {
                // Managed, which an Intel Mac may want.
                d.storageMode = MTLStorageModeManaged;
                mt = [dev newTextureWithDescriptor:d iosurface:surf plane:0];
            }
            id<MTLSharedEvent> ready = [dev newSharedEvent];
            id<MTLSharedEvent> released = [dev newSharedEvent];

            GLuint tex = 0;
            glGenTextures(1, &tex);
            glBindTexture(GL_TEXTURE_RECTANGLE_ARB, tex);
            const CGLError ce = CGLTexImageIOSurface2D(ctx, GL_TEXTURE_RECTANGLE_ARB, f.internal,
                                                       W, H, f.format, f.type, surf, 0);
            glTexParameteri(GL_TEXTURE_RECTANGLE_ARB, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
            glTexParameteri(GL_TEXTURE_RECTANGLE_ARB, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
            // No texture swizzle in the legacy profile (ARB_texture_swizzle
            // is not listed and the parameter is GL_INVALID_ENUM): a
            // fragment-only GLSL 1.20 program samples .bgra instead, the
            // vertex stage staying fixed-function.
            GLuint prog = 0;
            if (f.swapRB) {
                const char *src = "#version 120\n"
                                  "#extension GL_ARB_texture_rectangle : enable\n"
                                  "uniform sampler2DRect t;\n"
                                  "void main() { gl_FragColor = texture2DRect(t, gl_TexCoord[0].st).bgra; }\n";
                GLuint fsh = glCreateShader(GL_FRAGMENT_SHADER);
                glShaderSource(fsh, 1, &src, nullptr);
                glCompileShader(fsh);
                GLint okc = 0;
                glGetShaderiv(fsh, GL_COMPILE_STATUS, &okc);
                prog = glCreateProgram();
                glAttachShader(prog, fsh);
                glLinkProgram(prog);
                GLint okl = 0;
                glGetProgramiv(prog, GL_LINK_STATUS, &okl);
                glDeleteShader(fsh);
                std::printf("INFO %s: swizzle program compile %d link %d\n", f.name, okc, okl);
                glUseProgram(prog);
                glUniform1i(glGetUniformLocation(prog, "t"), 0);
                glUseProgram(0);
            }
            const GLenum perr = glGetError();
            glBindTexture(GL_TEXTURE_RECTANGLE_ARB, 0);
            if (perr != GL_NO_ERROR)
                std::printf("INFO %s: texture parameters GL error 0x%x\n", f.name, perr);
            std::printf("%s %s: Metal texture %s (stride %zu), CGLTexImageIOSurface2D %d (%s)%s\n",
                        f.refused ? (mt && ce != kCGLNoError ? "PASS" : "FAIL")
                                  : (mt && ce == kCGLNoError ? "PASS" : "FAIL"),
                        f.name,
                        mt ? "made" : "REFUSED", stride, int(ce), CGLErrorString(ce),
                        f.refused ? ", refused as expected" : "");
            if (f.refused && mt && ce != kCGLNoError) {
                // Known: GL takes an 8-bit IOSurface only as BGRA.
                glDeleteTextures(1, &tex);
                CFRelease(surf);
                continue;
            }
            if (!mt || ce != kCGLNoError) {
                ++verdictFail;
                glDeleteTextures(1, &tex);
                CFRelease(surf);
                continue;
            }

            // GL's destination: an ordinary RGBA8 texture behind an FBO.
            GLuint dst = 0, fbo = 0;
            glGenTextures(1, &dst);
            glBindTexture(GL_TEXTURE_2D, dst);
            glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, W, H, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
            glBindTexture(GL_TEXTURE_2D, 0);
            glGenFramebuffersEXT(1, &fbo);
            glBindFramebufferEXT(GL_FRAMEBUFFER_EXT, fbo);
            glFramebufferTexture2DEXT(GL_FRAMEBUFFER_EXT, GL_COLOR_ATTACHMENT0_EXT, GL_TEXTURE_2D,
                                      dst, 0);
            const GLenum fs = glCheckFramebufferStatusEXT(GL_FRAMEBUFFER_EXT);
            if (fs != GL_FRAMEBUFFER_COMPLETE_EXT) {
                std::printf("FAIL FBO incomplete 0x%x\n", fs);
                return 1;
            }

            id<MTLBuffer> staging = [dev newBufferWithLength:size_t(W) * H * f.bpe
                                                     options:MTLResourceStorageModeShared];
            std::vector<uint8_t> want(size_t(W) * H * 4), got(size_t(W) * H * 4);
            int bad = 0, worstRound = -1;
            size_t worstPx = 0;
            double waitMs = 0, drawMs = 0, fenceMs = 0;
            GLuint fence = 0;
            if (appleFence)
                glGenFencesAPPLE(1, &fence);
            for (int r = 0; r < rounds; ++r) {
                // Metal: the round's picture into the IOSurface, by a blit
                // (bgfx's composite writes the ring with a blit too).
                for (int y = 0; y < H; ++y)
                    for (int x = 0; x < W; ++x) {
                        uint8_t t[4];
                        texel(r, x, y, t);
                        std::memcpy(&want[(size_t(y) * W + x) * 4], t, 4);
                        if (f.bpe == 4) {
                            std::memcpy((uint8_t *)staging.contents + (size_t(y) * W + x) * 4, t,
                                        4);
                        }
                        else {
                            uint16_t *p = (uint16_t *)staging.contents + (size_t(y) * W + x) * 4;
                            for (int c = 0; c < 4; ++c)
                                p[c] = toHalf(t[c] / 255.0f);
                        }
                    }
                id<MTLCommandBuffer> cb = [queue commandBuffer];
                // The write waits for GL's previous release (M = r).
                [cb encodeWaitForEvent:released value:uint64_t(r)];
                id<MTLBlitCommandEncoder> be = [cb blitCommandEncoder];
                [be copyFromBuffer:staging
                           sourceOffset:0
                      sourceBytesPerRow:size_t(W) * f.bpe
                    sourceBytesPerImage:size_t(W) * H * f.bpe
                             sourceSize:MTLSizeMake(W, H, 1)
                              toTexture:mt
                       destinationSlice:0
                       destinationLevel:0
                      destinationOrigin:MTLOriginMake(0, 0, 0)];
                [be endEncoding];
                [cb encodeSignalEvent:ready value:uint64_t(r + 1)];
                [cb commit];

                // GL: wait on the CPU for `ready` to reach this write.
                double t0 = nowMs();
                while (ready.signaledValue < uint64_t(r + 1)) {
                    if (nowMs() - t0 > 2000) {
                        std::printf("FAIL %s round %d: ready never reached %d\n", f.name, r, r + 1);
                        return 1;
                    }
                }
                waitMs += nowMs() - t0;

                // GL draws a quad sampling the rectangle texture.
                t0 = nowMs();
                glBindFramebufferEXT(GL_FRAMEBUFFER_EXT, fbo);
                glViewport(0, 0, W, H);
                glMatrixMode(GL_PROJECTION);
                glLoadIdentity();
                glOrtho(0, W, 0, H, -1, 1);
                glMatrixMode(GL_MODELVIEW);
                glLoadIdentity();
                glEnable(GL_TEXTURE_RECTANGLE_ARB);
                glBindTexture(GL_TEXTURE_RECTANGLE_ARB, tex);
                glTexEnvi(GL_TEXTURE_ENV, GL_TEXTURE_ENV_MODE, GL_REPLACE);
                if (prog)
                    glUseProgram(prog);
                glBegin(GL_QUADS);
                glTexCoord2f(0, 0);
                glVertex2f(0, 0);
                glTexCoord2f(W, 0);
                glVertex2f(W, 0);
                glTexCoord2f(W, H);
                glVertex2f(W, H);
                glTexCoord2f(0, H);
                glVertex2f(0, H);
                glEnd();
                if (prog)
                    glUseProgram(0);
                glBindTexture(GL_TEXTURE_RECTANGLE_ARB, 0);
                glDisable(GL_TEXTURE_RECTANGLE_ARB);
                // Released once GL has finished reading: a fence, then
                // the count the next Metal write waits for.
                double t1 = nowMs();
                if (appleFence) {
                    glSetFenceAPPLE(fence);
                    glFlush();
                    while (!glTestFenceAPPLE(fence)) { }
                }
                else {
                    glFinish();
                }
                fenceMs += nowMs() - t1;
                released.signaledValue = uint64_t(r + 1);
                drawMs += t1 - t0;

                glReadPixels(0, 0, W, H, GL_RGBA, GL_UNSIGNED_BYTE, got.data());
                const GLenum err = glGetError();
                if (err != GL_NO_ERROR) {
                    std::printf("FAIL %s round %d: GL error 0x%x\n", f.name, r, err);
                    return 1;
                }
                size_t diff = 0;
                for (size_t i = 0; i < got.size(); ++i)
                    if (got[i] != want[i])
                        ++diff;
                if (diff) {
                    ++bad;
                    if (diff > worstPx) {
                        worstPx = diff;
                        worstRound = r;
                    }
                }
            }
            std::printf("%s %s: %d of %d rounds byte-exact through a GL draw%s; worst round %d "
                        "(%zu channels differ); a round: ready wait %.3f ms, draw %.3f ms, "
                        "fence %.3f ms\n",
                        bad ? "FAIL" : "PASS", f.name, rounds - bad, rounds,
                        appleFence ? "" : " (glFinish, no APPLE_fence)", worstRound, worstPx,
                        waitMs / rounds, drawMs / rounds, fenceMs / rounds);
            if (bad)
                ++verdictFail;
            // A first-texel sample, to read a swizzle at a glance.
            std::printf("INFO %s: texel(0,0) want %u %u %u %u got %u %u %u %u\n", f.name, want[0],
                        want[1], want[2], want[3], got[0], got[1], got[2], got[3]);
            if (fence)
                glDeleteFencesAPPLE(1, &fence);
            if (prog)
                glDeleteProgram(prog);
            glBindFramebufferEXT(GL_FRAMEBUFFER_EXT, 0);
            glDeleteFramebuffersEXT(1, &fbo);
            glDeleteTextures(1, &dst);
            glDeleteTextures(1, &tex);
            CFRelease(surf);
        }
        CGLSetCurrentContext(nullptr);
        CGLDestroyContext(ctx);
        CGLDestroyPixelFormat(pf);
        std::printf("%s\n", verdictFail ? "VERDICT some failed" : "VERDICT all passed");
        return verdictFail ? 2 : 0;
    }
}
