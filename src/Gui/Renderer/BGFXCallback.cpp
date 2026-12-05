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

#include "BGFXCallback.h"

#include <bx/debug.h>
#include <bx/hash.h>

#include <cinttypes>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <unordered_set>

namespace Render {

namespace {
std::mutex _mutex;
std::unordered_set<uint32_t> _userShaders;
std::vector<std::pair<uint32_t, std::string>> _failures;

/// The hash bgfx's GL backend puts in a shader's compile failure
/// ("Failed to compile shader 0x%08x. ..."); false when it names none
bool hashOf(const char* str, uint32_t& hash)
{
    static const char prefix[] = "Failed to compile shader 0x";
    const char* at = str ? std::strstr(str, prefix) : nullptr;
    if (!at)
        return false;
    return std::sscanf(at + sizeof(prefix) - 1, "%8" SCNx32, &hash) == 1;
}
}  // namespace

BGFXCallback& BGFXCallback::instance()
{
    static BGFXCallback callback;
    return callback;
}

uint32_t BGFXCallback::userShaderHash(const void* data, uint32_t size)
{
    return bx::hash<bx::HashMurmur2A>(data, size);
}

void BGFXCallback::noteUserShader(uint32_t hash)
{
    std::lock_guard<std::mutex> lock(_mutex);
    _userShaders.insert(hash);
}

void BGFXCallback::forgetUserShader(uint32_t hash)
{
    std::lock_guard<std::mutex> lock(_mutex);
    _userShaders.erase(hash);
}

std::vector<std::pair<uint32_t, std::string>> BGFXCallback::takeFailures()
{
    std::lock_guard<std::mutex> lock(_mutex);
    std::vector<std::pair<uint32_t, std::string>> taken;
    taken.swap(_failures);
    return taken;
}

bool BGFXCallback::hasFailures() const
{
    std::lock_guard<std::mutex> lock(_mutex);
    return !_failures.empty();
}

void BGFXCallback::fatal(const char* filePath, uint16_t line, bgfx::Fatal::Enum code,
                         const char* str)
{
    uint32_t hash = 0;
    if (code == bgfx::Fatal::InvalidShader && hashOf(str, hash)) {
        std::lock_guard<std::mutex> lock(_mutex);
        if (_userShaders.count(hash)) {
            // bgfx deleted the shader and left its id 0; a program linked
            // with it is not linked (not fatal). The renderer drops it.
            _failures.emplace_back(hash, str ? str : "");
            return;
        }
    }
    // As bgfx's CallbackStub: the message traced, then a stop
    std::fprintf(stderr, "%s (%d): BGFX FATAL 0x%08x: %s\n", filePath, int(line),
                 unsigned(code), str ? str : "");
    std::fflush(stderr);
    if (code == bgfx::Fatal::DebugCheck)
        bx::debugBreak();
    else
        std::abort();
}

void BGFXCallback::traceVargs(const char* filePath, uint16_t line, const char* format,
                              va_list argList)
{
    // As bgfx's CallbackStub
    char temp[2048];
    int len = std::snprintf(temp, sizeof(temp), "%s (%d): ", filePath, int(line));
    if (len < 0 || len >= int(sizeof(temp)))
        len = 0;
    va_list copy;
    va_copy(copy, argList);
    std::vsnprintf(temp + len, sizeof(temp) - size_t(len), format, copy);
    va_end(copy);
    bx::debugOutput(temp);
}

// bgfx's CallbackStub feeds these to Superluminal, a Windows profiler,
// when its library is installed; FreeCAD profiles otherwise.
void BGFXCallback::profilerBegin(const char*, uint32_t, const char*, uint16_t) {}
void BGFXCallback::profilerBeginLiteral(const char*, uint32_t, const char*, uint16_t) {}
void BGFXCallback::profilerEnd() {}

// As bgfx's CallbackStub: no shader cache
uint32_t BGFXCallback::cacheReadSize(uint64_t)
{
    return 0;
}
bool BGFXCallback::cacheRead(uint64_t, void*, uint32_t)
{
    return false;
}
void BGFXCallback::cacheWrite(uint64_t, const void*, uint32_t) {}

// FreeCAD never asks bgfx for a screen shot (bgfx::requestScreenShot);
// the stub would have written a .tga.
void BGFXCallback::screenShot(const char*, uint32_t, uint32_t, uint32_t,
                              bgfx::TextureFormat::Enum, const void*, uint32_t, bool)
{}

// As bgfx's CallbackStub: no capture
void BGFXCallback::captureBegin(uint32_t, uint32_t, uint32_t, bgfx::TextureFormat::Enum, bool) {}
void BGFXCallback::captureEnd() {}
void BGFXCallback::captureFrame(const void*, uint32_t) {}

}  // namespace Render
