// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <Gui/Renderer/AdapterName.h>

using Render::adapterNameFromGL;

// What OpenGL drivers call themselves, and the part a user knows (838)
TEST(AdapterName, theBusIsLeftOut)
{
    EXPECT_EQ(adapterNameFromGL("NVIDIA RTX 2000 Ada Generation Laptop GPU/PCIe/SSE2"),
              "NVIDIA RTX 2000 Ada Generation Laptop GPU");
    EXPECT_EQ(adapterNameFromGL("NVIDIA GeForce RTX 3060/PCIe"), "NVIDIA GeForce RTX 3060");
    EXPECT_EQ(adapterNameFromGL("NVIDIA Tegra X1 (nvgpu)/integrated"), "NVIDIA Tegra X1 (nvgpu)");
}

TEST(AdapterName, theDriverIsLeftOut)
{
    EXPECT_EQ(adapterNameFromGL(
                  "AMD Radeon RX 6800 (radeonsi, navi21, LLVM 17.0.6, DRM 3.54, 6.5.0-14-generic)"),
              "AMD Radeon RX 6800");
    EXPECT_EQ(adapterNameFromGL("llvmpipe (LLVM 15.0.7, 256 bits)"), "llvmpipe");
}

TEST(AdapterName, theAdaptersOwnParenthesisStays)
{
    EXPECT_EQ(adapterNameFromGL("Mesa Intel(R) UHD Graphics 770 (ADL-S GT1)"),
              "Mesa Intel(R) UHD Graphics 770 (ADL-S GT1)");
    EXPECT_EQ(adapterNameFromGL("D3D12 (NVIDIA GeForce RTX 4070)"),
              "D3D12 (NVIDIA GeForce RTX 4070)");
    EXPECT_EQ(adapterNameFromGL("Apple M2"), "Apple M2");
    EXPECT_EQ(adapterNameFromGL(""), "");
}
