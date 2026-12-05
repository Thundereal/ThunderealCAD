/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei <realthunder.dev@gmail.com>              *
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

#ifndef RENDER_BGFXCALLBACK_H
#define RENDER_BGFXCALLBACK_H

#include <bgfx/bgfx.h>

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace Render {

/// The callback every bgfx::init of FreeCAD's is given. It does what
/// bgfx's own default (CallbackStub) does -- a fatal error aborts -- with
/// one exception: a USER shader the driver refuses to compile.
///
/// A user shader is compiled by shaderc ahead of time; on Direct3D that
/// compile is the real one, and its failure is reported and the stock
/// surface stands in. On OpenGL shaderc's output is checked by no driver,
/// and the real compile happens inside bgfx at the first frame that uses
/// the shader, where a failure is Fatal::InvalidShader -- which ended the
/// session (a MaterialX hextiledimage surface, 2026-12-05). bgfx names the
/// shader's hash in that message (a patch of the fork's); a hash
/// registered with noteUserShader() is recorded with the driver's log and
/// the session goes on, the renderer dropping the program at its next
/// lookup (takeFailures()). A stock shader, any other fatal, or a message
/// with no hash still aborts.
class BGFXCallback : public bgfx::CallbackI
{
public:
    static BGFXCallback& instance();

    /// A user shader's hash: Murmur2A over the bytes handed to
    /// bgfx::createShader, as bgfx computes it (userShaderHash()).
    static uint32_t userShaderHash(const void* data, uint32_t size);
    void noteUserShader(uint32_t hash);
    void forgetUserShader(uint32_t hash);
    /// The user shaders refused since the last call: hash, bgfx's message
    std::vector<std::pair<uint32_t, std::string>> takeFailures();
    bool hasFailures() const;

    void fatal(const char* filePath, uint16_t line, bgfx::Fatal::Enum code,
               const char* str) override;
    void traceVargs(const char* filePath, uint16_t line, const char* format,
                    va_list argList) override;
    void profilerBegin(const char* name, uint32_t abgr, const char* filePath,
                       uint16_t line) override;
    void profilerBeginLiteral(const char* name, uint32_t abgr, const char* filePath,
                              uint16_t line) override;
    void profilerEnd() override;
    uint32_t cacheReadSize(uint64_t id) override;
    bool cacheRead(uint64_t id, void* data, uint32_t size) override;
    void cacheWrite(uint64_t id, const void* data, uint32_t size) override;
    void screenShot(const char* filePath, uint32_t width, uint32_t height, uint32_t pitch,
                    bgfx::TextureFormat::Enum format, const void* data, uint32_t size,
                    bool yflip) override;
    void captureBegin(uint32_t width, uint32_t height, uint32_t pitch,
                      bgfx::TextureFormat::Enum format, bool yflip) override;
    void captureEnd() override;
    void captureFrame(const void* data, uint32_t size) override;
};

}  // namespace Render

#endif  // RENDER_BGFXCALLBACK_H
