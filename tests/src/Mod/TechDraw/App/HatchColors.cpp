// SPDX-License-Identifier: LGPL-2.1-or-later

// Register 564: hatches are black by default. Colors/Hatch and
// Colors/GeomHatch defaulted to pure green, inherited from FreeCAD, whose
// code reads green while its Colors preference page shows black (a FreeCAD
// user who ever presses OK on that page stores black). Since 2026-10-08 the
// page here showed the green and stored it on any OK, so a stored pure green
// was almost never chosen: it is made black once per profile
// (Preferences::migrateHatchColors()), and any other stored colour is kept.

#include "gtest/gtest.h"

#include <App/Application.h>
#include <Base/Color.h>
#include <Base/Parameter.h>
#include <Mod/TechDraw/App/DrawGeomHatch.h>
#include <Mod/TechDraw/App/DrawHatch.h>
#include <Mod/TechDraw/App/Preferences.h>
#include <src/App/InitApplication.h>

namespace
{

constexpr unsigned long Black = 0x000000FF;
constexpr unsigned long OldGreen = 0x00FF00FF;         // the default until 564
constexpr unsigned long OldGreenNoAlpha = 0x00FF0000;  // FreeCAD's, before 1784e6e57f
constexpr unsigned long Red = 0xFF0000FF;

class HatchColors: public ::testing::Test
{
protected:
    static void SetUpTestSuite()
    {
        tests::initApplication();
    }

    void SetUp() override
    {
        colors()->RemoveUnsigned("Hatch");
        colors()->RemoveUnsigned("GeomHatch");
        colors()->RemoveInt("HatchColorsMigrated");
    }

    void TearDown() override
    {
        SetUp();
    }

    static Base::Reference<ParameterGrp> colors()
    {
        return TechDraw::Preferences::getPreferenceGroup("Colors");
    }

    static bool stored(const char* key)
    {
        for (const auto& kv : colors()->GetUnsignedMap(key)) {
            if (kv.first == key) {
                return true;
            }
        }
        return false;
    }
};

TEST_F(HatchColors, aFreshProfileHatchesBlack)
{
    EXPECT_EQ(TechDraw::DrawHatch::prefSvgHatchColor().getPackedValue(), Black);
    EXPECT_EQ(TechDraw::DrawGeomHatch::prefGeomHatchColor().getPackedValue(), Black);
}

TEST_F(HatchColors, aStoredOldGreenBecomesBlackOnce)
{
    colors()->SetUnsigned("Hatch", OldGreen);
    colors()->SetUnsigned("GeomHatch", OldGreenNoAlpha);
    TechDraw::Preferences::migrateHatchColors();
    EXPECT_EQ(colors()->GetUnsigned("Hatch", 0), Black);
    EXPECT_EQ(colors()->GetUnsigned("GeomHatch", 0), Black);
    EXPECT_EQ(TechDraw::DrawHatch::prefSvgHatchColor().getPackedValue(), Black);

    // a green chosen afterwards is the user's: the migration does not run again
    colors()->SetUnsigned("Hatch", OldGreen);
    TechDraw::Preferences::migrateHatchColors();
    EXPECT_EQ(colors()->GetUnsigned("Hatch", 0), OldGreen);
}

TEST_F(HatchColors, anyOtherStoredColourIsKept)
{
    colors()->SetUnsigned("Hatch", Red);
    TechDraw::Preferences::migrateHatchColors();
    EXPECT_EQ(colors()->GetUnsigned("Hatch", 0), Red);
    EXPECT_FALSE(stored("GeomHatch"));  // nothing stored, nothing written
    EXPECT_EQ(TechDraw::DrawGeomHatch::prefGeomHatchColor().getPackedValue(), Black);
}

}  // namespace
