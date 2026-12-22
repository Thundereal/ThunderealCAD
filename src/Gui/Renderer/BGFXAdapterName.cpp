// SPDX-License-Identifier: LGPL-2.1-or-later

// The graphics adapter's name as the system has it, for the backends whose
// device does not say it through bgfx (register 838). In a unit of its own
// for the reason BGFXDeviceTrim.cpp is: the Windows SDK's COM headers do
// not survive the renderer's other includes. Not in the standalone build.

#ifdef _WIN32
#  ifndef NOMINMAX
#    define NOMINMAX
#  endif
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  include <d3d12.h>
#  include <dxgi1_4.h>
#endif
#ifdef __APPLE__
#  include <objc/message.h>
#  include <objc/runtime.h>
#endif

#include <vector>

#include <QLibrary>
#include <QString>

// bgfx's own copy; no entry point of it is linked, they come from the
// loader at run time
#define VK_NO_PROTOTYPES
#include <vulkan-local/vulkan_core.h>

#include "AdapterName.h"

namespace Render
{

#ifdef _WIN32
static std::string describe(IDXGIAdapter *adapter)
{
    DXGI_ADAPTER_DESC desc {};
    if (!adapter || FAILED(adapter->GetDesc(&desc)))
        return {};
    return QString::fromWCharArray(desc.Description).trimmed().toStdString();
}

std::string adapterNameFromD3D(void *device, bool d3d12)
{
    if (!device)
        return {};
    std::string name;
    if (!d3d12) {
        IDXGIDevice *dxgi = nullptr;
        if (FAILED(static_cast<IUnknown *>(device)->QueryInterface(
                __uuidof(IDXGIDevice), reinterpret_cast<void **>(&dxgi))))
            return {};
        IDXGIAdapter *adapter = nullptr;
        if (SUCCEEDED(dxgi->GetAdapter(&adapter))) {
            name = describe(adapter);
            adapter->Release();
        }
        dxgi->Release();
        return name;
    }
    // A D3D12 device knows its adapter by its LUID only. bgfx loaded
    // dxgi.dll for the device; this library does not link it.
    using CreateFactory = HRESULT(WINAPI *)(REFIID, void **);
    HMODULE lib = GetModuleHandleW(L"dxgi.dll");
    auto create = lib ? reinterpret_cast<CreateFactory>(
                            reinterpret_cast<void *>(GetProcAddress(lib, "CreateDXGIFactory1")))
                      : nullptr;
    IDXGIFactory4 *factory = nullptr;
    if (!create
            || FAILED(create(__uuidof(IDXGIFactory4), reinterpret_cast<void **>(&factory))))
        return {};
    IDXGIAdapter *adapter = nullptr;
    const LUID luid = static_cast<ID3D12Device *>(device)->GetAdapterLuid();
    if (SUCCEEDED(factory->EnumAdapterByLuid(luid, __uuidof(IDXGIAdapter),
                                             reinterpret_cast<void **>(&adapter)))) {
        name = describe(adapter);
        adapter->Release();
    }
    factory->Release();
    return name;
}
#else
std::string adapterNameFromD3D(void *, bool)
{
    return {};
}
#endif

std::string adapterNameFromVulkan(uint16_t vendorId, uint16_t deviceId)
{
#ifdef _WIN32
    QLibrary lib(QStringLiteral("vulkan-1"));
#else
    QLibrary lib(QStringLiteral("vulkan"), 1);
#endif
    auto getProc = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
        lib.resolve("vkGetInstanceProcAddr"));
    if (!getProc)
        return {};
    auto createInstance = reinterpret_cast<PFN_vkCreateInstance>(
        getProc(nullptr, "vkCreateInstance"));
    VkInstanceCreateInfo info {};
    info.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO;
    VkInstance instance = nullptr;
    if (!createInstance || createInstance(&info, nullptr, &instance) != VK_SUCCESS)
        return {};
    auto enumerate = reinterpret_cast<PFN_vkEnumeratePhysicalDevices>(
        getProc(instance, "vkEnumeratePhysicalDevices"));
    auto properties = reinterpret_cast<PFN_vkGetPhysicalDeviceProperties>(
        getProc(instance, "vkGetPhysicalDeviceProperties"));
    auto destroy = reinterpret_cast<PFN_vkDestroyInstance>(
        getProc(instance, "vkDestroyInstance"));
    std::string name;
    uint32_t count = 0;
    if (enumerate && properties && enumerate(instance, &count, nullptr) == VK_SUCCESS && count) {
        std::vector<VkPhysicalDevice> devices(count);
        enumerate(instance, &count, devices.data());
        devices.resize(count);
        for (VkPhysicalDevice device : devices) {
            VkPhysicalDeviceProperties p {};
            properties(device, &p);
            if (uint16_t(p.vendorID) == vendorId && uint16_t(p.deviceID) == deviceId) {
                name = p.deviceName;
                break;
            }
        }
    }
    if (destroy)
        destroy(instance, nullptr);
    return adapterNameFromGL(name);
}

#ifdef __APPLE__
std::string adapterNameFromMetal(void *device)
{
    if (!device)
        return {};
    void *text = reinterpret_cast<void *(*)(void *, SEL)>(objc_msgSend)(
        device, sel_registerName("name"));
    const char *utf8 = text ? reinterpret_cast<const char *(*)(void *, SEL)>(objc_msgSend)(
                                  text, sel_registerName("UTF8String"))
                            : nullptr;
    return utf8 ? utf8 : "";
}
#else
std::string adapterNameFromMetal(void *)
{
    return {};
}
#endif

}  // namespace Render
