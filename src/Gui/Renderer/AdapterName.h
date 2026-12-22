// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef RENDERER_ADAPTER_NAME_H
#define RENDERER_ADAPTER_NAME_H

#include <cstdint>
#include <string>

namespace Render
{

/// The adapter in OpenGL's renderer string, without what the driver puts
/// after it: "NVIDIA RTX A2000/PCIe/SSE2", "AMD Radeon RX 6800 (radeonsi,
/// navi21, LLVM 17.0.6, DRM 3.54, 6.5.0)", "llvmpipe (LLVM 15.0.7, 256
/// bits)". A parenthesis that names no driver is the adapter's: "Mesa
/// Intel(R) UHD Graphics 770 (ADL-S GT1)".
inline std::string adapterNameFromGL(const std::string &renderer)
{
    std::string name = renderer;
    for (const char *bus : {"/PCIe", "/PCI", "/AGP", "/integrated", "/SSE"}) {
        const auto pos = name.find(bus);
        if (pos != std::string::npos)
            name.erase(pos);
    }
    const auto open = name.rfind(" (");
    if (open != std::string::npos && !name.empty() && name.back() == ')'
            && (name.find("LLVM", open) != std::string::npos
                || name.find("DRM", open) != std::string::npos))
        name.erase(open);
    while (!name.empty() && name.back() == ' ')
        name.pop_back();
    return name;
}

/// The adapter a Direct3D device runs on, as Windows names it; empty where
/// it cannot say. \a device is an ID3D12Device with \a d3d12, an
/// ID3D11Device without. BGFXAdapterName.cpp, as the two below.
std::string adapterNameFromD3D(void *device, bool d3d12);
/// The Vulkan adapter with these ids. bgfx hands out a VkDevice, which
/// does not name its adapter, and the ids it reports are cut to 16 bits:
/// two adapters with the same are the same model.
std::string adapterNameFromVulkan(uint16_t vendorId, uint16_t deviceId);
/// The name of an MTLDevice
std::string adapterNameFromMetal(void *device);

}  // namespace Render

#endif // RENDERER_ADAPTER_NAME_H
