// d3d11-gl-interop-leak.cpp -- does a GL import of a Direct3D 11 texture
// give its GPU memory back when everything is released, and which measure
// can tell?
//
// docs/DeviceAdoption.md section 17 (706): FreeCAD's readback composite on
// Direct3D 11 opens the frame's textures in the Qt widget's GL, by
// WGL_NV_DX_interop2 or by GL_EXT_memory_object_win32, instead of copying
// them. GuiD3D11TrimAfterViewRelease then saw every 3D view opened and closed
// leave its ring's worth of dedicated GPU memory behind. It reads Windows'
// per-process counter, "GPU Process Memory(pid_*)\Dedicated Usage" -- the
// figure Task Manager shows as a process's "Dedicated GPU memory".
//
// This program does the ring slot's life outside FreeCAD, one texture a
// round, in each release order worth trying, and reads three measures after
// a flush, a glFinish and a Trim: DXGI's figure for this process
// (IDXGIAdapter3::QueryVideoMemoryInfo, local segment), that per-process
// counter, and the whole adapter's ("GPU Adapter Memory\Dedicated Usage").
//
// Found with it (596.71, RTX 2000 Ada laptop): the per-process counter adds
// every GL open of a Direct3D 11 allocation and never subtracts it -- about
// one texture a round on WGL_NV_DX_interop2, two on the memory object --
// while DXGI and the whole adapter stay flat. --long 6000 nvdx took the
// counter to 11676 MiB on an 8188 MiB card, with the whole adapter at
// 1780.5 MiB throughout and nvidia-smi at 1760 -> 1778. An artifact of the
// counter, not a leak. The one variant that keeps memory on every measure is
// nvdx-no-context: unregistering and closing the interop device with no GL
// context current.
//
// Build (an x64 MSVC prompt):
//   cl /nologo /EHsc /O2 /W3 d3d11-gl-interop-leak.cpp
// Run:
//   d3d11-gl-interop-leak [rounds] [--bgfx-flags] [variant ...]
//   d3d11-gl-interop-leak --long N variant
// With no variant named, all of them run. Each prints its growth in MiB a
// round on DXGI and on the per-process counter, taken from round 3 to the
// last (past the driver's warm-up). --bgfx-flags creates the device as bgfx
// does (single-threaded, BGRA). --long runs one variant N rounds and prints
// all three measures every N/20 rounds; it stops if the whole adapter passes
// 6 GiB.
//
// The window is never shown. The program asks for the high-performance GPU
// (NvOptimusEnablement / AmdPowerXpressRequestHighPerformance) and puts
// Direct3D 11 on the adapter GL reports through GL_DEVICE_LUID_EXT, so the
// two share an adapter, as they must for either route.

#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <d3d11.h>
#include <dxgi1_4.h>
#include <pdh.h>
#include <GL/gl.h>

#include <cstdint>
#include <cstdlib>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#pragma comment(lib, "d3d11.lib")
#pragma comment(lib, "dxgi.lib")
#pragma comment(lib, "opengl32.lib")
#pragma comment(lib, "user32.lib")
#pragma comment(lib, "gdi32.lib")
#pragma comment(lib, "pdh.lib")

extern "C" {
__declspec(dllexport) DWORD NvOptimusEnablement = 1;
__declspec(dllexport) int AmdPowerXpressRequestHighPerformance = 1;
}

namespace
{

// ---- GL entry points (GL_EXT_memory_object(_win32), WGL_NV_DX_interop2) ----

#define GL_TEXTURE_TILING_EXT 0x9580
#define GL_DEDICATED_MEMORY_OBJECT_EXT 0x9581
#define GL_OPTIMAL_TILING_EXT 0x9584
#define GL_HANDLE_TYPE_D3D11_IMAGE_EXT 0x958B
#define GL_HANDLE_TYPE_D3D11_IMAGE_KMT_EXT 0x958C
#define GL_DEVICE_LUID_EXT 0x9599
#define GL_RGBA8_ 0x8058
#define WGL_ACCESS_READ_ONLY_NV 0x0000

struct GLX {
    void(APIENTRY *CreateMemoryObjectsEXT)(GLsizei, GLuint *) = nullptr;
    void(APIENTRY *DeleteMemoryObjectsEXT)(GLsizei, const GLuint *) = nullptr;
    void(APIENTRY *MemoryObjectParameterivEXT)(GLuint, GLenum, const GLint *) = nullptr;
    void(APIENTRY *ImportMemoryWin32HandleEXT)(GLuint, uint64_t, GLenum, void *) = nullptr;
    void(APIENTRY *TexStorageMem2DEXT)(GLenum, GLsizei, GLenum, GLsizei, GLsizei, GLuint,
                                       uint64_t) = nullptr;
    void(APIENTRY *GetUnsignedBytevEXT)(GLenum, GLubyte *) = nullptr;
    HANDLE(WINAPI *DXOpenDeviceNV)(void *) = nullptr;
    BOOL(WINAPI *DXCloseDeviceNV)(HANDLE) = nullptr;
    HANDLE(WINAPI *DXRegisterObjectNV)(HANDLE, void *, GLuint, GLenum, GLenum) = nullptr;
    BOOL(WINAPI *DXUnregisterObjectNV)(HANDLE, HANDLE) = nullptr;
    BOOL(WINAPI *DXLockObjectsNV)(HANDLE, GLint, HANDLE *) = nullptr;
    BOOL(WINAPI *DXUnlockObjectsNV)(HANDLE, GLint, HANDLE *) = nullptr;
    bool memobj = false;
    bool nvdx = false;
} gl;

template<class F>
bool load(F &fn, const char *name)
{
    fn = reinterpret_cast<F>(wglGetProcAddress(name));
    return fn != nullptr;
}

// ---- the two devices ----

HWND window = nullptr;
HDC dc = nullptr;
HGLRC context = nullptr;
ID3D11Device *device = nullptr;
ID3D11DeviceContext *immediate = nullptr;
IDXGIAdapter3 *adapter = nullptr;
IDXGIDevice3 *dxgiDevice = nullptr;
int width = 860;
int height = 594;
/// --bgfx-flags: the device as bgfx creates it (single-threaded, BGRA).
UINT deviceFlags = 0;

bool fail(const char *what)
{
    std::fprintf(stderr, "error: %s (last error %lu)\n", what, GetLastError());
    return false;
}

bool makeGL()
{
    WNDCLASSA wc = {};
    wc.lpfnWndProc = DefWindowProcA;
    wc.hInstance = GetModuleHandleA(nullptr);
    wc.lpszClassName = "d3d11-gl-interop-leak";
    RegisterClassA(&wc);
    window = CreateWindowA(wc.lpszClassName, "d3d11-gl-interop-leak", WS_OVERLAPPEDWINDOW, 0, 0,
                           64, 64, nullptr, nullptr, wc.hInstance, nullptr);
    if (!window)
        return fail("CreateWindow");
    dc = GetDC(window);
    PIXELFORMATDESCRIPTOR pfd = {};
    pfd.nSize = sizeof(pfd);
    pfd.nVersion = 1;
    pfd.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL | PFD_DOUBLEBUFFER;
    pfd.iPixelType = PFD_TYPE_RGBA;
    pfd.cColorBits = 32;
    const int format = ChoosePixelFormat(dc, &pfd);
    if (!format || !SetPixelFormat(dc, format, &pfd))
        return fail("pixel format");
    context = wglCreateContext(dc);
    if (!context || !wglMakeCurrent(dc, context))
        return fail("wglCreateContext");
    std::printf("GL: %s / %s\n", reinterpret_cast<const char *>(glGetString(GL_RENDERER)),
                reinterpret_cast<const char *>(glGetString(GL_VERSION)));

    const char *ext = reinterpret_cast<const char *>(glGetString(GL_EXTENSIONS));
    const auto has = [ext](const char *name) { return ext && std::strstr(ext, name); };
    gl.memobj = has("GL_EXT_memory_object_win32")
        && load(gl.CreateMemoryObjectsEXT, "glCreateMemoryObjectsEXT")
        && load(gl.DeleteMemoryObjectsEXT, "glDeleteMemoryObjectsEXT")
        && load(gl.MemoryObjectParameterivEXT, "glMemoryObjectParameterivEXT")
        && load(gl.ImportMemoryWin32HandleEXT, "glImportMemoryWin32HandleEXT")
        && load(gl.TexStorageMem2DEXT, "glTexStorageMem2DEXT")
        && load(gl.GetUnsignedBytevEXT, "glGetUnsignedBytevEXT");
    const char *(WINAPI *wglExtensions)(HDC) = nullptr;
    const char *wext = load(wglExtensions, "wglGetExtensionsStringARB") ? wglExtensions(dc)
                                                                         : nullptr;
    gl.nvdx = wext && std::strstr(wext, "WGL_NV_DX_interop2")
        && load(gl.DXOpenDeviceNV, "wglDXOpenDeviceNV")
        && load(gl.DXCloseDeviceNV, "wglDXCloseDeviceNV")
        && load(gl.DXRegisterObjectNV, "wglDXRegisterObjectNV")
        && load(gl.DXUnregisterObjectNV, "wglDXUnregisterObjectNV")
        && load(gl.DXLockObjectsNV, "wglDXLockObjectsNV")
        && load(gl.DXUnlockObjectsNV, "wglDXUnlockObjectsNV");
    std::printf("GL_EXT_memory_object_win32: %s, WGL_NV_DX_interop2: %s\n",
                gl.memobj ? "yes" : "no", gl.nvdx ? "yes" : "no");
    return true;
}

bool makeD3D()
{
    // GL's adapter, where GL says which; otherwise the first hardware one.
    GLubyte luid[8] = {};
    bool known = false;
    if (gl.GetUnsignedBytevEXT) {
        while (glGetError() != GL_NO_ERROR) { }
        gl.GetUnsignedBytevEXT(GL_DEVICE_LUID_EXT, luid);
        known = glGetError() == GL_NO_ERROR;
    }
    IDXGIFactory1 *factory = nullptr;
    if (FAILED(CreateDXGIFactory1(__uuidof(IDXGIFactory1), reinterpret_cast<void **>(&factory))))
        return fail("CreateDXGIFactory1");
    IDXGIAdapter1 *pick = nullptr;
    for (UINT i = 0;; ++i) {
        IDXGIAdapter1 *a = nullptr;
        if (factory->EnumAdapters1(i, &a) == DXGI_ERROR_NOT_FOUND)
            break;
        DXGI_ADAPTER_DESC1 desc;
        a->GetDesc1(&desc);
        const bool software = (desc.Flags & DXGI_ADAPTER_FLAG_SOFTWARE) != 0;
        const bool match = known && std::memcmp(&desc.AdapterLuid, luid, sizeof(luid)) == 0;
        if (!pick && !software && (match || !known)) {
            pick = a;
            std::printf("Direct3D 11 adapter: vendor 0x%04x device 0x%04x%s\n",
                        unsigned(desc.VendorId), unsigned(desc.DeviceId),
                        match ? " (GL's, by LUID)" : "");
        }
        else {
            a->Release();
        }
    }
    factory->Release();
    if (!pick)
        return fail("no adapter (GL's LUID matched none)");
    const HRESULT hr = D3D11CreateDevice(pick, D3D_DRIVER_TYPE_UNKNOWN, nullptr, deviceFlags, nullptr, 0,
                                         D3D11_SDK_VERSION, &device, nullptr, &immediate);
    const bool ok = SUCCEEDED(hr)
        && SUCCEEDED(pick->QueryInterface(__uuidof(IDXGIAdapter3),
                                          reinterpret_cast<void **>(&adapter)))
        && SUCCEEDED(device->QueryInterface(__uuidof(IDXGIDevice3),
                                            reinterpret_cast<void **>(&dxgiDevice)));
    pick->Release();
    return ok || fail("D3D11CreateDevice / IDXGIAdapter3 / IDXGIDevice3");
}

/// MiB of the adapter's local memory this process uses, everything
/// released so far given back as far as the APIs can be asked to.
/// The other measure: Windows' "GPU Process Memory" counter, this process's
/// Dedicated Usage summed over its adapters -- what FreeCAD's
/// GuiD3D11TrimAfterViewRelease reads. -1 where there is no such counter.
double pdhSum(PDH_HQUERY &query, PDH_HCOUNTER &counter, const wchar_t *path)
{
    if (!query) {
        if (PdhOpenQueryW(nullptr, 0, &query) != ERROR_SUCCESS
            || PdhAddEnglishCounterW(query, path, 0, &counter) != ERROR_SUCCESS)
            return -1.0;
    }
    if (PdhCollectQueryData(query) != ERROR_SUCCESS)
        return -1.0;
    DWORD bytes = 0, count = 0;
    PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, &bytes, &count, nullptr);
    std::vector<unsigned char> buf(bytes);
    auto *items = reinterpret_cast<PDH_FMT_COUNTERVALUE_ITEM_W *>(buf.data());
    if (PdhGetFormattedCounterArrayW(counter, PDH_FMT_DOUBLE, &bytes, &count, items)
        != ERROR_SUCCESS)
        return -1.0;
    double sum = 0;
    for (DWORD i = 0; i < count; ++i)
        sum += items[i].FmtValue.doubleValue;
    return sum / (1024.0 * 1024.0);
}

double pdhMiB()
{
    static PDH_HQUERY query = nullptr;
    static PDH_HCOUNTER counter = nullptr;
    wchar_t path[128];
    swprintf(path, 128, L"\\GPU Process Memory(pid_%lu_*)\\Dedicated Usage",
             GetCurrentProcessId());
    return pdhSum(query, counter, path);
}

/// The whole adapter's dedicated use, every process: what is really taken.
double adapterMiB()
{
    static PDH_HQUERY query = nullptr;
    static PDH_HCOUNTER counter = nullptr;
    return pdhSum(query, counter, L"\\GPU Adapter Memory(*)\\Dedicated Usage");
}

double lastPdh = -1.0;
double lastAdapter = -1.0;

double usedMiB()
{
    glFinish();
    immediate->ClearState();
    immediate->Flush();
    dxgiDevice->Trim();
    Sleep(150);
    DXGI_QUERY_VIDEO_MEMORY_INFO info = {};
    adapter->QueryVideoMemoryInfo(0, DXGI_MEMORY_SEGMENT_GROUP_LOCAL, &info);
    lastPdh = pdhMiB();
    lastAdapter = adapterMiB();
    return double(info.CurrentUsage) / (1024.0 * 1024.0);
}

/// A new Direct3D 11 device on the same adapter, the old one released
/// (FreeCAD brings bgfx down with its last view and up with the next).
bool recreateDevice()
{
    immediate->ClearState();
    immediate->Flush();
    dxgiDevice->Release();
    immediate->Release();
    device->Release();
    dxgiDevice = nullptr;
    immediate = nullptr;
    device = nullptr;
    const HRESULT hr = D3D11CreateDevice(adapter, D3D_DRIVER_TYPE_UNKNOWN, nullptr, deviceFlags, nullptr, 0,
                                         D3D11_SDK_VERSION, &device, nullptr, &immediate);
    return (SUCCEEDED(hr)
            && SUCCEEDED(device->QueryInterface(__uuidof(IDXGIDevice3),
                                                reinterpret_cast<void **>(&dxgiDevice))))
        || fail("D3D11CreateDevice (again)");
}

/// How a round lives, beside the release order: FreeCAD imports in each
/// view's own GL context (a QOpenGLWidget's, shared with a long-lived one)
/// and that context goes with the view, while the deferred GL deletes run in
/// the long-lived one.
struct Life {
    bool freshContext = false;     ///< import in a new context sharing with `context`
    bool contextGoneFirst = false; ///< that context deleted before the GL deletes
    bool deleteInMain = false;     ///< the GL deletes in `context`, then the new one deleted
    bool freshDevice = false;      ///< a new Direct3D 11 device every round
    int frames = 0;                ///< frames a round: a blit into it, then GL reads it
    bool keepContext = false;      ///< the round's context is never deleted (releases in `context`)
} life;
HGLRC roundContext = nullptr;
std::vector<HGLRC> keptContexts;

bool beginRound();
void beforeTeardown();
void endRound();


/// One frame: Direct3D writes the texture (a blit, as bgfx's ring is
/// written), flushes, and GL reads it -- under a lock on WGL_NV_DX_interop2.
void frame(ID3D11Texture2D *tex, GLuint name, HANDLE nvdx, HANDLE object);

/// What bgfx blits into the ring slot every frame (the finished frame).
ID3D11Texture2D *source = nullptr;
ID3D11Device *sourceDevice = nullptr;

/// bgfx's ring slot is a shader resource only (BGFX_TEXTURE_BLIT_DST), not
/// a render target: the srvonly variants make it so, written by a blit.
bool srvOnly = false;

/// One frame's texture: what bgfx's ring slot is, written once.
ID3D11Texture2D *makeTexture(UINT misc)
{
    D3D11_TEXTURE2D_DESC desc = {};
    desc.Width = UINT(width);
    desc.Height = UINT(height);
    desc.MipLevels = 1;
    desc.ArraySize = 1;
    desc.Format = DXGI_FORMAT_R8G8B8A8_UNORM;
    desc.SampleDesc.Count = 1;
    desc.Usage = D3D11_USAGE_DEFAULT;
    desc.BindFlags = D3D11_BIND_SHADER_RESOURCE | (srvOnly ? 0 : D3D11_BIND_RENDER_TARGET);
    desc.MiscFlags = misc;
    ID3D11Texture2D *tex = nullptr;
    if (FAILED(device->CreateTexture2D(&desc, nullptr, &tex)))
        return nullptr;
    if (srvOnly) {
        // Written as bgfx writes it: a copy of a finished frame.
        srvOnly = false;
        if (!source || sourceDevice != device) {
            if (source)
                source->Release();
            source = makeTexture(0);
            sourceDevice = device;
        }
        srvOnly = true;
        immediate->CopySubresourceRegion(tex, 0, 0, 0, 0, source, 0, nullptr);
        immediate->Flush();
        return tex;
    }
    ID3D11RenderTargetView *rtv = nullptr;
    if (SUCCEEDED(device->CreateRenderTargetView(tex, nullptr, &rtv))) {
        const float colour[4] = {0.2f, 0.4f, 0.6f, 1.0f};
        immediate->ClearRenderTargetView(rtv, colour);
        rtv->Release();
    }
    immediate->Flush();
    return tex;
}

void sampleOnce(GLuint tex)
{
    // A draw that reads the texture, the composite's quad in miniature.
    glEnable(GL_TEXTURE_2D);
    glBindTexture(GL_TEXTURE_2D, tex);
    glBegin(GL_TRIANGLES);
    glTexCoord2f(0, 0);
    glVertex2f(-1, -1);
    glTexCoord2f(1, 0);
    glVertex2f(1, -1);
    glTexCoord2f(0, 1);
    glVertex2f(-1, 1);
    glEnd();
    glBindTexture(GL_TEXTURE_2D, 0);
    glDisable(GL_TEXTURE_2D);
    glFlush();
}

void frame(ID3D11Texture2D *tex, GLuint name, HANDLE nvdx, HANDLE object)
{
    if (!source || sourceDevice != device) {
        if (source)
            source->Release();
        source = makeTexture(0);
        sourceDevice = device;
    }
    immediate->CopySubresourceRegion(tex, 0, 0, 0, 0, source, 0, nullptr);
    immediate->Flush();
    if (object)
        gl.DXLockObjectsNV(nvdx, 1, &object);
    sampleOnce(name);
    if (object)
        gl.DXUnlockObjectsNV(nvdx, 1, &object);
}

// ---- the variants: one round each ----

HANDLE nvdxDevice = nullptr;

bool beginRound()
{
    if (life.freshDevice) {
        if (nvdxDevice) {
            gl.DXCloseDeviceNV(nvdxDevice);
            nvdxDevice = nullptr;
        }
        if (!recreateDevice())
            return false;
    }
    if (life.freshContext) {
        roundContext = wglCreateContext(dc);
        if (!roundContext || !wglShareLists(context, roundContext)
            || !wglMakeCurrent(dc, roundContext))
            return fail("a round's GL context");
    }
    return true;
}

void beforeTeardown()
{
    if (!roundContext)
        return;
    if (life.keepContext) {
        wglMakeCurrent(dc, context);
        keptContexts.push_back(roundContext);
        roundContext = nullptr;
        return;
    }
    if (life.contextGoneFirst) {
        wglMakeCurrent(dc, context);
        wglDeleteContext(roundContext);
        roundContext = nullptr;
    }
    else if (life.deleteInMain) {
        wglMakeCurrent(dc, context);
    }
}

void endRound()
{
    if (roundContext) {
        wglMakeCurrent(dc, context);
        wglDeleteContext(roundContext);
        roundContext = nullptr;
    }
}

bool roundControl()
{
    ID3D11Texture2D *tex = makeTexture(0);
    if (!tex)
        return false;
    tex->Release();
    return true;
}

bool roundGLTexture()
{
    GLuint tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8_, width, height, 0, GL_RGBA, GL_UNSIGNED_BYTE,
                 nullptr);
    glBindTexture(GL_TEXTURE_2D, 0);
    sampleOnce(tex);
    glDeleteTextures(1, &tex);
    return true;
}

enum class NvOrder {
    Standard,       ///< FreeCAD's: unregister, delete, release D3D
    ReleaseFirst,   ///< release D3D, then unregister and delete
    DeleteFirst,    ///< delete the GL texture, then unregister
    DevicePerRound, ///< Standard, the device opened and closed each round
    NoContext,      ///< Standard, unregister and close with no context current
};

bool roundNvDx(NvOrder order, UINT misc)
{
    if (!beginRound())
        return false;
    if (!nvdxDevice || order == NvOrder::DevicePerRound) {
        nvdxDevice = gl.DXOpenDeviceNV(device);
        if (!nvdxDevice)
            return fail("wglDXOpenDeviceNV");
    }
    ID3D11Texture2D *tex = makeTexture(misc);
    if (!tex)
        return fail("CreateTexture2D");
    GLuint name = 0;
    glGenTextures(1, &name);
    HANDLE object = gl.DXRegisterObjectNV(nvdxDevice, tex, name, GL_TEXTURE_2D,
                                          WGL_ACCESS_READ_ONLY_NV);
    if (!object)
        return fail("wglDXRegisterObjectNV");
    if (!gl.DXLockObjectsNV(nvdxDevice, 1, &object))
        return fail("wglDXLockObjectsNV");
    sampleOnce(name);
    gl.DXUnlockObjectsNV(nvdxDevice, 1, &object);
    for (int f = 0; f < life.frames; ++f)
        frame(tex, name, nvdxDevice, object);
    beforeTeardown();

    switch (order) {
    case NvOrder::ReleaseFirst:
        tex->Release();
        gl.DXUnregisterObjectNV(nvdxDevice, object);
        glDeleteTextures(1, &name);
        break;
    case NvOrder::DeleteFirst:
        glDeleteTextures(1, &name);
        gl.DXUnregisterObjectNV(nvdxDevice, object);
        tex->Release();
        break;
    case NvOrder::NoContext:
        wglMakeCurrent(nullptr, nullptr);
        gl.DXUnregisterObjectNV(nvdxDevice, object);
        wglMakeCurrent(dc, context);
        glDeleteTextures(1, &name);
        tex->Release();
        break;
    default:
        gl.DXUnregisterObjectNV(nvdxDevice, object);
        glDeleteTextures(1, &name);
        tex->Release();
        break;
    }
    if (order == NvOrder::DevicePerRound || order == NvOrder::NoContext) {
        if (order == NvOrder::NoContext)
            wglMakeCurrent(nullptr, nullptr);
        gl.DXCloseDeviceNV(nvdxDevice);
        nvdxDevice = nullptr;
        if (order == NvOrder::NoContext)
            wglMakeCurrent(dc, context);
    }
    endRound();
    return true;
}

enum class MemOrder {
    Kmt,             ///< FreeCAD's: KMT handle; delete texture, memory, release D3D
    KmtReleaseFirst, ///< KMT; release D3D before the GL deletes
    Nt,              ///< NT handle, closed after the import
    NtCloseLate,     ///< NT handle, closed after the GL deletes
};

bool roundMemObj(MemOrder order)
{
    if (!beginRound())
        return false;
    const bool nt = order == MemOrder::Nt || order == MemOrder::NtCloseLate;
    ID3D11Texture2D *tex = makeTexture(
        nt ? (D3D11_RESOURCE_MISC_SHARED | D3D11_RESOURCE_MISC_SHARED_NTHANDLE)
           : D3D11_RESOURCE_MISC_SHARED);
    if (!tex)
        return fail("CreateTexture2D (shared)");
    HANDLE handle = nullptr;
    if (nt) {
        IDXGIResource1 *res = nullptr;
        if (FAILED(tex->QueryInterface(__uuidof(IDXGIResource1), reinterpret_cast<void **>(&res)))
            || FAILED(res->CreateSharedHandle(nullptr, DXGI_SHARED_RESOURCE_READ, nullptr,
                                              &handle)))
            return fail("CreateSharedHandle");
        res->Release();
    }
    else {
        IDXGIResource *res = nullptr;
        if (FAILED(tex->QueryInterface(__uuidof(IDXGIResource), reinterpret_cast<void **>(&res)))
            || FAILED(res->GetSharedHandle(&handle)))
            return fail("GetSharedHandle");
        res->Release();
    }
    while (glGetError() != GL_NO_ERROR) { }
    GLuint memory = 0, name = 0;
    gl.CreateMemoryObjectsEXT(1, &memory);
    const GLint yes = GL_TRUE;
    gl.MemoryObjectParameterivEXT(memory, GL_DEDICATED_MEMORY_OBJECT_EXT, &yes);
    // Size 0: a Direct3D image's handle carries its own (the padded
    // allocation; width x height x 4 is refused by the texture below).
    gl.ImportMemoryWin32HandleEXT(memory, 0,
                                  nt ? GL_HANDLE_TYPE_D3D11_IMAGE_EXT
                                     : GL_HANDLE_TYPE_D3D11_IMAGE_KMT_EXT,
                                  handle);
    if (order == MemOrder::Nt)
        CloseHandle(handle);
    glGenTextures(1, &name);
    glBindTexture(GL_TEXTURE_2D, name);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_TILING_EXT, GL_OPTIMAL_TILING_EXT);
    gl.TexStorageMem2DEXT(GL_TEXTURE_2D, 1, GL_RGBA8_, width, height, memory, 0);
    glBindTexture(GL_TEXTURE_2D, 0);
    const GLenum err = glGetError();
    if (err != GL_NO_ERROR) {
        std::fprintf(stderr, "error: GL import 0x%x\n", err);
        return false;
    }
    sampleOnce(name);
    for (int f = 0; f < life.frames; ++f)
        frame(tex, name, nullptr, nullptr);
    beforeTeardown();
    if (order == MemOrder::KmtReleaseFirst)
        tex->Release();
    glDeleteTextures(1, &name);
    gl.DeleteMemoryObjectsEXT(1, &memory);
    if (order == MemOrder::NtCloseLate)
        CloseHandle(handle);
    if (order != MemOrder::KmtReleaseFirst)
        tex->Release();
    endRound();
    return true;
}

struct Variant {
    const char *name;
    const char *what;
    bool (*round)();
    bool needsNvDx;
    bool needsMemObj;
    Life life = {};
};

Life freshContext(bool goneFirst, bool inMain, bool device = false)
{
    Life l;
    l.freshContext = true;
    l.contextGoneFirst = goneFirst;
    l.deleteInMain = inMain;
    l.freshDevice = device;
    return l;
}

Life freshDevice()
{
    Life l;
    l.freshDevice = true;
    return l;
}

Life keptContext()
{
    Life l;
    l.freshContext = true;
    l.keepContext = true;
    return l;
}

/// A round that only makes a context, current once, and keeps it.
bool roundContextOnly()
{
    if (!beginRound())
        return false;
    glClear(GL_COLOR_BUFFER_BIT);
    glFlush();
    beforeTeardown();
    endRound();
    return true;
}

Life frames(int n, bool context = false)
{
    Life l;
    l.frames = n;
    l.freshContext = context;
    l.contextGoneFirst = context;
    return l;
}

const Variant variants[] = {
    {"control", "a Direct3D 11 texture made and released, no GL", roundControl, false, false},
    {"gltex", "a GL texture of the same size made and deleted, no Direct3D", roundGLTexture,
     false, false},
    {"nvdx", "WGL_NV_DX_interop2: register, lock, sample, unlock, unregister, delete, release",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false},
    {"nvdx-shared", "nvdx on a D3D11_RESOURCE_MISC_SHARED texture (bgfx's)",
     [] { return roundNvDx(NvOrder::Standard, D3D11_RESOURCE_MISC_SHARED); }, true, false},
    {"nvdx-srvonly", "nvdx on a shared, shader-resource-only texture written by a blit (bgfx's)",
     [] { srvOnly = true; const bool ok = roundNvDx(NvOrder::Standard, D3D11_RESOURCE_MISC_SHARED);
          srvOnly = false; return ok; }, true, false},
    {"memobj-srvonly", "memobj KMT on a shader-resource-only texture written by a blit (bgfx's)",
     [] { srvOnly = true; const bool ok = roundMemObj(MemOrder::Kmt); srvOnly = false; return ok; },
     false, true},
    {"nvdx-release-first", "nvdx, the Direct3D texture released before the unregister",
     [] { return roundNvDx(NvOrder::ReleaseFirst, 0); }, true, false},
    {"nvdx-delete-first", "nvdx, the GL texture deleted before the unregister",
     [] { return roundNvDx(NvOrder::DeleteFirst, 0); }, true, false},
    {"nvdx-device-per-round", "nvdx, wglDXOpenDeviceNV / wglDXCloseDeviceNV every round",
     [] { return roundNvDx(NvOrder::DevicePerRound, 0); }, true, false},
    {"nvdx-no-context", "nvdx, unregister and close device with no GL context current",
     [] { return roundNvDx(NvOrder::NoContext, 0); }, true, false},
    {"memobj-kmt", "GL_EXT_memory_object_win32, KMT handle: delete texture and memory, release",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true},
    {"memobj-kmt-release-first", "memobj KMT, the Direct3D texture released before GL deletes",
     [] { return roundMemObj(MemOrder::KmtReleaseFirst); }, false, true},
    {"memobj-nt", "memobj, NT handle closed after the import",
     [] { return roundMemObj(MemOrder::Nt); }, false, true},
    {"memobj-nt-close-late", "memobj, NT handle closed after the GL deletes",
     [] { return roundMemObj(MemOrder::NtCloseLate); }, false, true},
    // FreeCAD's lifecycle: each view's own GL context, a device per view.
    {"nvdx-ctx", "nvdx in a new shared GL context a round, released there",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, freshContext(false, false)},
    {"nvdx-ctx-gone-first", "nvdx in a new context, deleted before the releases (in the main one)",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, freshContext(true, false)},
    {"nvdx-ctx-release-in-main", "nvdx in a new context, released in the main one, then deleted",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, freshContext(false, true)},
    {"nvdx-d3d-device", "nvdx, a new Direct3D 11 device a round",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, freshDevice()},
    {"nvdx-ctx-gone-first-device", "nvdx-ctx-gone-first and a new device a round",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, freshContext(true, false, true)},
    {"memobj-ctx", "memobj KMT in a new shared GL context a round, released there",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, freshContext(false, false)},
    {"memobj-ctx-gone-first", "memobj KMT in a new context, deleted before the releases",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, freshContext(true, false)},
    {"memobj-ctx-release-in-main", "memobj KMT in a new context, released in the main one",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, freshContext(false, true)},
    {"memobj-d3d-device", "memobj KMT, a new Direct3D 11 device a round",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, freshDevice()},
    // The import's context outlives the release (kept, never deleted).
    {"ctx-kept", "a new GL context a round, made current once and kept, no import",
     roundContextOnly, false, false, keptContext()},
    {"nvdx-ctx-kept", "nvdx in a new context a round that is kept, released in the main one",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, keptContext()},
    {"memobj-ctx-kept", "memobj KMT in a new context a round that is kept, released in the main one",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, keptContext()},
    // A view's life: frames written by Direct3D and read by GL before it goes.
    {"nvdx-frames", "nvdx, 40 frames a round (blit, flush, lock, sample, unlock)",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, frames(40)},
    {"nvdx-frames-ctx", "nvdx-frames in a new context a round, deleted first",
     [] { return roundNvDx(NvOrder::Standard, 0); }, true, false, frames(40, true)},
    {"memobj-frames", "memobj KMT, 40 frames a round (blit, flush, sample)",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, frames(40)},
    {"memobj-frames-ctx", "memobj-frames in a new context a round, deleted first",
     [] { return roundMemObj(MemOrder::Kmt); }, false, true, frames(40, true)},
};

}  // namespace

int main(int argc, char **argv)
{
    int rounds = 20;
    std::vector<std::string> wanted;
    for (int i = 1; i < argc; ++i) {
        if (std::strcmp(argv[i], "--bgfx-flags") == 0)
            deviceFlags = D3D11_CREATE_DEVICE_SINGLETHREADED | D3D11_CREATE_DEVICE_BGRA_SUPPORT;
        else if (i == 1 && std::atoi(argv[i]) > 0)
            rounds = std::atoi(argv[i]);
        else
            wanted.emplace_back(argv[i]);
    }
    if (rounds < 5)
        rounds = 5;
    // --long N variant: N rounds of one variant, a line every N/20 rounds with
    // all three measures -- does the counter outgrow the card?
    for (int i = 1; i + 2 < argc; ++i) {
        if (std::strcmp(argv[i], "--long") != 0)
            continue;
        const int n = std::atoi(argv[i + 1]);
        const std::string name = argv[i + 2];
        if (!makeGL() || !makeD3D())
            return 2;
        for (const Variant &v : variants) {
            if (name != v.name)
                continue;
            life = v.life;
            const int every = n / 20 > 0 ? n / 20 : 1;
            for (int r = 1; r <= n; ++r) {
                if (!v.round()) {
                    std::printf("%s FAILED in round %d\n", v.name, r);
                    return 1;
                }
                if (r % every == 0 || r == 1) {
                    const double used = usedMiB();
                    std::printf("%s round %5d: dxgi %8.1f | process counter %9.1f | adapter "
                                "counter %9.1f MiB\n",
                                v.name, r, used, lastPdh, lastAdapter);
                    std::fflush(stdout);
                    // Never crowd the card: other programs use it too.
                    if (lastAdapter > 6144.0) {
                        std::printf("stopped: the adapter's dedicated use passed 6 GiB\n");
                        return 0;
                    }
                }
            }
        }
        return 0;
    }
    if (!makeGL() || !makeD3D())
        return 2;
    std::printf("texture %dx%d RGBA8 (%.2f MiB), %d rounds a variant, device flags 0x%x\n\n",
                width, height, double(width) * height * 4 / (1024.0 * 1024.0), rounds,
                unsigned(deviceFlags));

    for (const Variant &v : variants) {
        if (!wanted.empty()) {
            bool named = false;
            for (const std::string &w : wanted)
                named = named || w == v.name;
            if (!named)
                continue;
        }
        if ((v.needsNvDx && !gl.nvdx) || (v.needsMemObj && !gl.memobj)) {
            std::printf("%-26s SKIP (no %s)\n", v.name,
                        v.needsNvDx ? "WGL_NV_DX_interop2" : "GL_EXT_memory_object_win32");
            continue;
        }
        life = v.life;
        std::vector<double> used, pdh;
        bool ok = true;
        for (int r = 0; r < rounds && ok; ++r) {
            ok = v.round();
            used.push_back(usedMiB());
            pdh.push_back(lastPdh);
        }
        if (nvdxDevice) {
            gl.DXCloseDeviceNV(nvdxDevice);
            nvdxDevice = nullptr;
        }
        if (!ok) {
            std::printf("%-26s FAILED in round %zu\n", v.name, used.size());
            continue;
        }
        const double slope = (used.back() - used[2]) / double(rounds - 3);
        const double pdhSlope = (pdh.back() - pdh[2]) / double(rounds - 3);
        std::printf("%-26s %+7.2f MiB a round (%.1f -> %.1f MiB; counter %+.2f, %.1f -> %.1f)  %s\n",
                    v.name, slope, used[2], used.back(), pdhSlope, pdh[2], pdh.back(), v.what);
        std::fflush(stdout);
    }
    return 0;
}
