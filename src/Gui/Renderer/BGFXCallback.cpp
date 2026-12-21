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
#include "Renderer.h"

#include <bx/debug.h>
#include <bx/hash.h>

#include <algorithm>
#include <chrono>
#include <cinttypes>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <functional>
#include <mutex>
#include <thread>
#include <unordered_map>
#include <unordered_set>

namespace Render {

namespace {
std::mutex _mutex;
std::unordered_set<uint32_t> _userShaders;
std::vector<std::pair<uint32_t, std::string>> _failures;

// --- The shader cache (register 847) ---------------------------------
//
// bgfx hands a backend's compiled shaders and pipelines to the callback to
// keep between sessions: Vulkan pipeline caches, OpenGL program binaries,
// Direct3D 12 pipeline blobs, each under a 64-bit id. A driver with no disk
// cache of its own -- and every driver whose cache is cold -- otherwise
// compiles them again each start: the first selection's highlight cost
// 0.4-0.6 s on NVIDIA with its cache cold. One file an entry, in the
// folder the application names (Render::shaderCacheDirectory()), each in
// an envelope of our own: an entry that is short, damaged or of another
// format is never handed to bgfx, which then compiles as it always did.
// What is handed on is the driver's to judge: a Vulkan cache of another
// device or driver is ignored by the driver (its header carries both), an
// OpenGL binary is keyed by bgfx with the driver's own strings.

struct CacheHeader
{
    uint32_t magic;     // "FCSC"
    uint32_t version;
    uint32_t size;      // of the payload that follows
    uint32_t reserved;
    uint64_t check;     // FNV-1a of the payload
};
static_assert(sizeof(CacheHeader) == 24, "the cache header is 24 bytes");

constexpr uint32_t CacheMagic = 0x43534346u;  // "FCSC", little endian
constexpr uint32_t CacheVersion = 1;
// The folder is kept under this, the least recently used entries dropped
constexpr uintmax_t CacheCap = uintmax_t(64) << 20;
constexpr uintmax_t CacheKeep = CacheCap / 4 * 3;
// An entry larger than this is not kept
constexpr uintmax_t CacheEntryMax = CacheCap / 4;

std::mutex _cacheMutex;
// verified payloads, from cacheReadSize() for the cacheRead() that follows
std::unordered_map<uint64_t, std::vector<uint8_t>> _cacheLoaded;

uint64_t fnv1a(const void* data, size_t size)
{
    uint64_t h = 0xcbf29ce484222325ull;
    const auto* p = static_cast<const uint8_t*>(data);
    for (size_t i = 0; i < size; ++i) {
        h ^= p[i];
        h *= 0x100000001b3ull;
    }
    return h;
}

/// A UTF-8 path, as the application gives it, as the file system takes it
std::filesystem::path fsPath(const std::string& utf8)
{
    return std::filesystem::path(
        std::u8string(reinterpret_cast<const char8_t*>(utf8.data()), utf8.size()));
}

/// The entry's file: the backend and bgfx's id, so a Vulkan entry and an
/// OpenGL one never share a name
std::filesystem::path entryPath(const std::filesystem::path& dir, uint64_t id)
{
    char name[48];
    std::snprintf(name, sizeof(name), "%02d-%016" PRIx64 ".bin",
                  int(bgfx::getRendererType()), id);
    return dir / name;
}

/// The entry at \a path, its envelope checked; false, and the file
/// removed, for one that is short, damaged or of another format
bool readEntry(const std::filesystem::path& path, std::vector<uint8_t>& payload)
{
    std::error_code ec;
    const uintmax_t fileSize = std::filesystem::file_size(path, ec);
    if (ec)
        return false;
    bool good = false;
    if (fileSize >= sizeof(CacheHeader) && fileSize <= CacheEntryMax + sizeof(CacheHeader)) {
        std::ifstream in(path, std::ios::binary);
        CacheHeader header {};
        if (in.read(reinterpret_cast<char*>(&header), sizeof(header))
            && header.magic == CacheMagic && header.version == CacheVersion
            && uintmax_t(header.size) + sizeof(CacheHeader) == fileSize) {
            payload.resize(header.size);
            good = header.size > 0
                && in.read(reinterpret_cast<char*>(payload.data()), std::streamsize(header.size))
                && fnv1a(payload.data(), payload.size()) == header.check;
        }
    }
    if (!good) {
        payload.clear();
        std::filesystem::remove(path, ec);
    }
    return good;
}

/// Whether the entry at \a path already holds exactly this payload: a
/// Vulkan pipeline is offered back on every start, cached or not
bool sameEntry(const std::filesystem::path& path, uint32_t size, uint64_t check)
{
    std::ifstream in(path, std::ios::binary);
    CacheHeader header {};
    return in.read(reinterpret_cast<char*>(&header), sizeof(header))
        && header.magic == CacheMagic && header.version == CacheVersion
        && header.size == size && header.check == check;
}

/// The folder kept under CacheCap: the entries least recently used (by
/// the time a write or a read last touched them) dropped down to CacheKeep;
/// a temporary file an interrupted write left, an hour old, dropped too
void trimCache(const std::filesystem::path& dir)
{
    struct Entry
    {
        std::filesystem::path path;
        uintmax_t size;
        std::filesystem::file_time_type time;
    };
    std::vector<Entry> entries;
    uintmax_t total = 0;
    std::error_code ec;
    const auto stale = std::filesystem::file_time_type::clock::now() - std::chrono::hours(1);
    for (std::filesystem::directory_iterator it(dir, ec), end; !ec && it != end; it.increment(ec)) {
        std::error_code fec;
        if (!it->is_regular_file(fec))
            continue;
        const auto& path = it->path();
        const auto time = std::filesystem::last_write_time(path, fec);
        if (fec)
            continue;
        if (path.extension() == ".tmp") {
            if (time < stale)
                std::filesystem::remove(path, fec);
            continue;
        }
        if (path.extension() != ".bin")
            continue;
        const uintmax_t size = std::filesystem::file_size(path, fec);
        if (fec)
            continue;
        entries.push_back({path, size, time});
        total += size;
    }
    if (total <= CacheCap)
        return;
    std::sort(entries.begin(), entries.end(),
              [](const Entry& a, const Entry& b) { return a.time < b.time; });
    for (const Entry& e : entries) {
        if (total <= CacheKeep)
            break;
        std::error_code rec;
        if (std::filesystem::remove(e.path, rec))
            total -= e.size;
    }
}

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

// The shader cache (register 847; see above). bgfx asks the size first and
// reads after, and its OpenGL backend takes a size for a hit whatever the
// read then says -- so the whole entry is read and checked here, and the
// read that follows only hands over what was checked.
uint32_t BGFXCallback::cacheReadSize(uint64_t id)
{
    const std::string dir = shaderCacheDirectory();
    if (dir.empty())
        return 0;
    const std::filesystem::path path = entryPath(fsPath(dir), id);
    std::vector<uint8_t> payload;
    if (!readEntry(path, payload))
        return 0;
    std::error_code ec;
    std::filesystem::last_write_time(path, std::filesystem::file_time_type::clock::now(), ec);
    const auto size = uint32_t(payload.size());
    std::lock_guard<std::mutex> lock(_cacheMutex);
    _cacheLoaded[id] = std::move(payload);
    return size;
}

bool BGFXCallback::cacheRead(uint64_t id, void* data, uint32_t size)
{
    std::lock_guard<std::mutex> lock(_cacheMutex);
    auto it = _cacheLoaded.find(id);
    if (it == _cacheLoaded.end())
        return false;
    const bool ok = data && it->second.size() == size;
    if (ok)
        std::memcpy(data, it->second.data(), size);
    _cacheLoaded.erase(it);
    return ok;
}

// Written whole to a file of its own and renamed into place, so a reader --
// another FreeCAD running, or this one after a crash -- sees the old entry
// or the new one, never a part
void BGFXCallback::cacheWrite(uint64_t id, const void* data, uint32_t size)
{
    const std::string dirName = shaderCacheDirectory();
    if (dirName.empty() || !data || size == 0 || size > CacheEntryMax)
        return;
    const std::filesystem::path dir = fsPath(dirName);
    const std::filesystem::path path = entryPath(dir, id);
    const uint64_t check = fnv1a(data, size);
    if (sameEntry(path, size, check))
        return;
    std::error_code ec;
    std::filesystem::create_directories(dir, ec);
    if (ec)
        return;
    char unique[64];
    std::snprintf(unique, sizeof(unique), ".%016zx-%016" PRIx64 ".tmp",
                  std::hash<std::thread::id>()(std::this_thread::get_id()),
                  uint64_t(std::chrono::steady_clock::now().time_since_epoch().count()));
    std::filesystem::path temp = path;
    temp += unique;
    {
        std::ofstream out(temp, std::ios::binary | std::ios::trunc);
        const CacheHeader header {CacheMagic, CacheVersion, size, 0, check};
        if (!out.write(reinterpret_cast<const char*>(&header), sizeof(header))
            || !out.write(static_cast<const char*>(data), std::streamsize(size))) {
            out.close();
            std::filesystem::remove(temp, ec);
            return;
        }
    }
    std::filesystem::rename(temp, path, ec);
    if (ec) {
        std::filesystem::remove(temp, ec);
        return;
    }
    trimCache(dir);
}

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
