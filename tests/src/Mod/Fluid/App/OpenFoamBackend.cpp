// SPDX-License-Identifier: LGPL-2.1-or-later

#include <gtest/gtest.h>

#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

#include <Mod/Fluid/App/Solver/OpenFoamBackend.h>

namespace fs = std::filesystem;
using Fluid::Solver::OpenFoamBackend;

namespace
{

// A folder laid out as ESI's Windows installer leaves one, names only.
void installed(const fs::path& at)
{
    fs::create_directories(at / "msys64" / "home" / "ofuser" / "OpenFOAM");
}

}  // namespace

// ESI's v2606 installer puts OpenFOAM by default in
// %APPDATA%\Keysight\OpenFOAM\v2606 (measured on g1pro, 2026-12-07); its
// shortcut script names Keysight-OpenCFD\OpenFOAM. Both are looked in, under
// each root given (%APPDATA% and Program Files on Windows), the newest
// version first (docs/FluidSimulation.md sec 14.57).
TEST(OpenFoamBackend, esiPlacesFindsBothLayoutsNewestFirst)
{
    const fs::path base = fs::temp_directory_path() / "fluid-esi-places";
    fs::remove_all(base);
    const fs::path appdata = base / "AppData" / "Roaming";
    const fs::path program = base / "Program Files";
    installed(appdata / "Keysight" / "OpenFOAM" / "v2606");
    installed(appdata / "Keysight" / "OpenFOAM" / "v2512");
    installed(appdata / "Keysight-OpenCFD" / "OpenFOAM" / "v2412");
    installed(program / "Keysight" / "OpenFOAM" / "v2606");
    // not an install's folder: not offered
    fs::create_directories(appdata / "Keysight" / "OpenFOAM" / "notes");

    const std::vector<std::string> found =
        OpenFoamBackend::esiPlaces({appdata.string(), program.string()});
    const std::vector<std::string> expected {
        (appdata / "Keysight" / "OpenFOAM" / "v2606").string(),
        (appdata / "Keysight" / "OpenFOAM" / "v2512").string(),
        (appdata / "Keysight-OpenCFD" / "OpenFOAM" / "v2412").string(),
        (program / "Keysight" / "OpenFOAM" / "v2606").string(),
    };
    EXPECT_EQ(found, expected);

    // no root, or a root with nothing in it: nothing
    EXPECT_TRUE(OpenFoamBackend::esiPlaces({}).empty());
    EXPECT_TRUE(OpenFoamBackend::esiPlaces({(base / "none").string(), ""}).empty());
    fs::remove_all(base);
}
