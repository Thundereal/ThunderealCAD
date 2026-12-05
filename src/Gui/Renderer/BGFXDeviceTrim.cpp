/****************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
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

// The DXGI half of BGFXRendererLibP::trimDriverMemory(), in a unit of its
// own: the Windows SDK's COM headers do not survive the rest of the
// renderer's includes (Coin, Qt and X11 leave macros behind that ole2.h
// trips over), and this needs nothing from them.

#ifdef _WIN32
#  ifndef NOMINMAX
#    define NOMINMAX
#  endif
#  ifndef WIN32_LEAN_AND_MEAN
#    define WIN32_LEAN_AND_MEAN
#  endif
#  include <dxgi1_3.h>
#endif

namespace Render
{

/// Hand back what the driver keeps of the memory this D3D11 device has
/// freed. \a device is the ID3D11Device bgfx created. False when the
/// device has no IDXGIDevice3 (before Windows 8.1) -- nothing is done
/// then -- and everywhere that is not Windows.
bool bgfxTrimDxgiDevice(void *device)
{
#ifdef _WIN32
    if (!device)
        return false;
    IDXGIDevice3 *dxgi = nullptr;
    if (FAILED(static_cast<IUnknown *>(device)->QueryInterface(
            __uuidof(IDXGIDevice3), reinterpret_cast<void **>(&dxgi)))
            || !dxgi)
        return false;
    dxgi->Trim();
    dxgi->Release();
    return true;
#else
    (void)device;
    return false;
#endif
}

}  // namespace Render
