// The surroundings out of focus, as the background of a Realistic view shows
// them (Render::EnvBackdrop): no graphics card in here, read() is the shader's
// arithmetic in C++.

#include <gtest/gtest.h>

#include <algorithm>
#include <array>
#include <cmath>
#include <memory>
#include <vector>

#include "Gui/Renderer/Environment.h"

using Render::EnvBackdrop;

namespace
{

constexpr float Pi = 3.14159265358979F;
constexpr float Surround = 0.15F;
constexpr float Light = 26.0F;  // a studio's softbox

struct Direction
{
    float at[3];
};

/// A direction \a angle away from \a axis, \a turn round it.
Direction aside(const Direction& axis, float angle, float turn)
{
    const float* d = axis.at;
    const bool upright = std::fabs(d[2]) > 0.9F;
    const float seed[3] = {upright ? 1.0F : 0.0F, 0.0F, upright ? 0.0F : 1.0F};
    float x[3] = {seed[1] * d[2] - seed[2] * d[1],
                  seed[2] * d[0] - seed[0] * d[2],
                  seed[0] * d[1] - seed[1] * d[0]};
    const float length = std::sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2]);
    for (float& v : x) {
        v /= length;
    }
    const float y[3] = {d[1] * x[2] - d[2] * x[1],
                        d[2] * x[0] - d[0] * x[2],
                        d[0] * x[1] - d[1] * x[0]};
    Direction result {};
    for (int i = 0; i < 3; ++i) {
        result.at[i] = d[i] * std::cos(angle)
            + (x[i] * std::cos(turn) + y[i] * std::sin(turn)) * std::sin(angle);
    }
    return result;
}

Direction normal(float x, float y, float z)
{
    const float length = std::sqrt(x * x + y * y + z * z);
    return {{x / length, y / length, z / length}};
}

float shown(const EnvBackdrop::Cube& cube, const Direction& d)
{
    float out[3];
    EnvBackdrop::read(cube, d.at, out);
    return out[1];
}

/// A round light \a radius wide round \a axis, in grey surroundings.
EnvBackdrop::Radiance roundLight(const Direction& axis, float radius)
{
    return [axis, radius](const float d[3], float out[3]) {
        const float c = d[0] * axis.at[0] + d[1] * axis.at[1] + d[2] * axis.at[2];
        out[0] = out[1] = out[2] = c > std::cos(radius) ? Light : Surround;
    };
}

const EnvBackdrop::Cube& blurred(EnvBackdrop& backdrop, float sigma)
{
    backdrop.ask(sigma);
    EXPECT_TRUE(backdrop.finish());
    return backdrop.cube();
}

}  // namespace

TEST(EnvBackdrop, isNeverSharperThanItsTexels)
{
    EXPECT_GT(EnvBackdrop::width(0.0F), 0.5F * 0.5F * Pi / EnvBackdrop::Finest);
    for (float blur = 0.0F; blur < 1.0F; blur += 0.05F) {
        EXPECT_LT(EnvBackdrop::width(blur), EnvBackdrop::width(blur + 0.05F)) << blur;
    }
}

TEST(EnvBackdrop, anEvenSkyStaysAsItIs)
{
    EnvBackdrop backdrop([](const float*, float out[3]) {
        out[0] = 0.25F;
        out[1] = 0.5F;
        out[2] = 2.0F;
    });
    for (float blur : {0.0F, 0.3F, 0.6F, 1.0F}) {
        const auto& cube = blurred(backdrop, EnvBackdrop::width(blur));
        for (int face = 0; face < 6; ++face) {
            for (float u : {-0.999F, -0.3F, 0.5F, 0.98F}) {
                float d[3], out[3];
                EnvBackdrop::cubeDir(face, u, -0.7F * u, d);
                EnvBackdrop::read(cube, d, out);
                EXPECT_NEAR(out[0], 0.25F, 1e-3F);
                EXPECT_NEAR(out[1], 0.5F, 1e-3F);
                EXPECT_NEAR(out[2], 2.0F, 4e-3F);
            }
        }
    }
}

// Right round a round light the fading edge is the same: in the middle of a
// face of the cube, over an edge of it and over a corner. Single samples of a
// blur, and texels read bilinearly, are streaks and teeth there.
TEST(EnvBackdrop, aBrightLightFadesEvenlyAllRound)
{
    const Direction places[] = {
        normal(0.0F, 0.0F, 1.0F), normal(0.3F, 0.5F, 1.0F), normal(1.0F, 0.1F, 1.0F),
        normal(1.0F, 1.0F, 1.0F)};
    constexpr float radius = 0.35F;
    for (const Direction& place : places) {
        EnvBackdrop backdrop(roundLight(place, radius));
        for (float blur : {0.0F, 0.25F, 0.4F, 0.6F, 0.75F}) {
            const float sigma = EnvBackdrop::width(blur);
            const auto& cube = blurred(backdrop, sigma);
            for (float away : {-1.0F, 0.0F, 1.0F, 2.0F}) {
                float least = Light, most = 0.0F;
                for (int i = 0; i < 360; ++i) {
                    const float v = shown(
                        cube, aside(place, radius + away * sigma, float(i) * Pi / 180.0F));
                    least = std::min(least, v);
                    most = std::max(most, v);
                }
                // In parts of the light. With little or no blur asked for the
                // texels are about as wide as the edge, and smaller in the
                // cube's corners. By 32 samples it was up to 0.31, 0.20, 0.10,
                // 0.07 and 0.07.
                const float limit = blur < 0.1F ? 0.12F : blur < 0.3F ? 0.06F : 0.03F;
                EXPECT_LT((most - least) / Light, limit)
                    << "blur " << blur << ", " << away << " sigma from the edge, round "
                    << place.at[0] << " " << place.at[1] << " " << place.at[2];
            }
        }
    }
}

// Two faces of the cube meet without a step, and three of them in a corner.
// The texels are askew at an edge, one way in the one face and the other way
// in the next: where the spline read from both, and the cube was made as if
// the spline softened evenly all round, it was up to 0.21, 0.10 and 0.06 of
// the value with this light.
TEST(EnvBackdrop, twoFacesMeetWithoutAStep)
{
    EnvBackdrop backdrop(roundLight(normal(1.0F, 0.4F, 1.0F), 0.35F));
    constexpr float aside = 1e-5F;
    constexpr int places = 2000;
    for (float blur : {0.0F, 0.25F, 0.6F}) {
        const auto& cube = blurred(backdrop, EnvBackdrop::width(blur));
        float most = 0.0F;
        for (int edge = 0; edge < 24; ++edge) {
            const float sign = edge % 2 == 0 ? 1.0F : -1.0F;
            for (int i = 0; i < places; ++i) {
                const float along = 2.0F * (float(i) + 0.5F) / float(places) - 1.0F;
                float value[2];
                for (int side = 0; side < 2; ++side) {
                    const float across = sign * (side == 0 ? 1.0F - aside : 1.0F + aside);
                    Direction d {};
                    EnvBackdrop::cubeDir(edge / 4, edge % 4 < 2 ? across : along,
                                         edge % 4 < 2 ? along : across, d.at);
                    value[side] = shown(cube, d);
                }
                most = std::max(most, std::fabs(value[0] - value[1])
                                          / std::max(value[0], value[1]));
            }
        }
        // With no blur the texels are as wide as the edge of the light.
        EXPECT_LT(most, blur < 0.1F ? 0.05F : 0.02F) << "blur " << blur;
    }
}

// The edge of a half sky fades as the Gaussian that was asked for.
TEST(EnvBackdrop, isAsWideAsAskedFor)
{
    // (none of the source's directions lies right on the edge)
    const Direction up = normal(0.2137F, 0.1091F, 1.0F);
    EnvBackdrop backdrop(roundLight(up, 0.5F * Pi));
    for (float blur : {0.0F, 0.25F, 0.4F, 0.6F}) {
        const float sigma = EnvBackdrop::width(blur);
        const auto& cube = blurred(backdrop, sigma);
        for (float away : {-2.0F, -1.0F, -0.5F, 0.0F, 0.5F, 1.0F, 2.0F}) {
            const float expected = 0.5F * std::erfc(away / std::sqrt(2.0F));
            float mean = 0.0F;
            for (int i = 0; i < 72; ++i) {
                mean += shown(cube, aside(up, 0.5F * Pi + away * sigma, float(i) * Pi / 36.0F))
                    / 72.0F;
            }
            EXPECT_NEAR((mean - Surround) / (Light - Surround), expected, 0.012F)
                << "blur " << blur << ", " << away << " sigma from the edge";
        }
    }
}

// In slices between the frames, on several threads, and begun again after
// another width or a stop: the same cube to the last bit.
TEST(EnvBackdrop, isTheSameHoweverItIsMade)
{
    const auto light = roundLight(normal(0.3F, 0.5F, 1.0F), 0.35F);
    auto same = [](const EnvBackdrop::Cube& a, const EnvBackdrop::Cube& b) {
        return a.size == b.size
            && std::equal(a.texels.begin(), a.texels.end(), b.texels.begin(), b.texels.end(),
                          [](const auto& x, const auto& y) {
                              return std::equal(x.c, x.c + 4, y.c);
                          });
    };
    const float sigma = EnvBackdrop::width(0.25F);
    EnvBackdrop whole(light);
    blurred(whole, sigma);

    EnvBackdrop slices(light);
    slices.ask(EnvBackdrop::width(0.6F));
    for (int i = 0; i < 100; ++i) {
        EXPECT_FALSE(slices.step(0.0));
    }
    slices.ask(sigma);
    int count = 0;
    while (!slices.step(0.001)) {
        ++count;
    }
    EXPECT_GT(count, 1);
    EXPECT_TRUE(same(whole.cube(), slices.cube()));

    EnvBackdrop halted(light);
    halted.ask(sigma);
    halted.stop();
    EXPECT_FALSE(halted.finish());
    EXPECT_TRUE(same(whole.cube(), blurred(halted, sigma)));
    blurred(halted, EnvBackdrop::width(0.6F));
    EXPECT_TRUE(same(whole.cube(), blurred(halted, sigma)));
}

// The rooms themselves: what the parts mirror and are lit by, and what is seen
// behind them.

namespace
{

/// The Studio and the earlier rooms, which files have by their numbers: none of
/// them may change
constexpr int Presets = 6;

/// Directions all round, evenly enough
template<typename Func>
void allRound(Func&& func)
{
    constexpr int count = 20000;
    for (int i = 0; i < count; ++i) {
        const float z = 1.0F - 2.0F * (float(i) + 0.5F) / float(count);
        const float r = std::sqrt(1.0F - z * z), turn = 2.39996323F * float(i);
        const float d[3] = {r * std::cos(turn), r * std::sin(turn), z};
        func(d);
    }
}

Direction towards(float azimuth, float elevation)
{
    const float a = azimuth * Pi / 180.0F, e = elevation * Pi / 180.0F;
    return {{std::cos(e) * std::cos(a), std::cos(e) * std::sin(a), std::sin(e)}};
}

bool same(const float a[3], const float b[3])
{
    return a[0] == b[0] && a[1] == b[1] && a[2] == b[2];
}

float luminance(const float c[3])
{
    return 0.2126F * c[0] + 0.7152F * c[1] + 0.0722F * c[2];
}

// As they were before the Studio had its panels (1714), in six directions:
// azimuth and elevation in degrees
const float places[6][2] = {
    {40.0F, 42.0F}, {200.0F, 35.0F}, {10.0F, 8.0F}, {310.0F, -25.0F}, {130.0F, -60.0F}, {75.0F, 0.5F}};
const float rooms[Presets][6][3] = {
    {{27.88035F, 27.33444F, 26.25043F},
      {0.1887133F, 0.196108F, 0.2182922F},
      {0.1663517F, 0.1721491F, 0.1895415F},
      {0.155585F, 0.155585F, 0.1609091F},
      {0.1348797F, 0.1348797F, 0.1402039F},
      {0.07206304F, 0.07447224F, 0.08169984F}},
    {{0.573274F, 0.6241933F, 0.7096781F},
      {1.158991F, 1.246551F, 1.406523F},
      {0.5059589F, 0.5346118F, 0.5844566F},
      {0.3524864F, 0.3559855F, 0.3759854F},
      {0.3104093F, 0.3111032F, 0.3311032F},
      {0.94137F, 0.9719527F, 1.036554F}},
    {{1.172675F, 1.207856F, 1.289943F},
      {0.9280497F, 0.9558912F, 1.020855F},
      {0.3472161F, 0.3576325F, 0.3819377F},
      {0.1886565F, 0.1886565F, 0.1929749F},
      {0.150489F, 0.150489F, 0.1548074F},
      {0.1384447F, 0.1425981F, 0.1522892F}},
    {{0.7018251F, 0.4270052F, 0.4196176F},
      {0.7880141F, 0.4666522F, 0.41617F},
      {2.782675F, 1.533796F, 0.8682932F},
      {0.2548734F, 0.1846908F, 0.1686843F},
      {0.1773032F, 0.1329774F, 0.1255898F},
      {1.212803F, 0.6620551F, 0.3991784F}},
    {{0.1435412F, 0.1357765F, 0.124864F},
      {0.1624931F, 0.1538025F, 0.1414741F},
      {0.1601053F, 0.1519614F, 0.1399188F},
      {0.07939535F, 0.07082624F, 0.0591093F},
      {0.06715377F, 0.05980883F, 0.04931605F},
      {0.07575724F, 0.07196517F, 0.06628232F}},
    {{0.8258173F, 0.8304476F, 0.839708F},
      {0.5070046F, 0.5097976F, 0.5153837F},
      {0.1482474F, 0.150502F, 0.155011F},
      {0.3950704F, 0.3950704F, 0.4007776F},
      {0.3728754F, 0.3728754F, 0.3785827F},
      {0.4878535F, 0.495708F, 0.511417F}},
};

}  // namespace

TEST(EnvRooms, behindTheModelTheyAreWhatTheyWere)
{
    for (int preset = 0; preset < Presets; ++preset) {
        for (int i = 0; i < 6; ++i) {
            const Direction d = towards(places[i][0], places[i][1]);
            float out[3];
            Render::envBackdropProcedural(preset, d.at, out);
            for (int c = 0; c < 3; ++c) {
                const float was = rooms[preset][i][c];
                EXPECT_NEAR(out[c], was, 2e-4F * was) << preset << ", place " << i;
            }
        }
    }
}

TEST(EnvRooms, onlyTheStudioIsMirroredAsAnotherThanIsSeen)
{
    for (int preset = 0; preset < Presets; ++preset) {
        int apart = 0;
        allRound([&](const float d[3]) {
            float mirrored[3], seen[3];
            Render::envRadianceProcedural(preset, d, mirrored);
            Render::envBackdropProcedural(preset, d, seen);
            apart += same(mirrored, seen) ? 0 : 1;
        });
        EXPECT_EQ(apart > 0, preset == 0) << preset;
        EXPECT_EQ(Render::envBackdropDiffers(preset), preset == 0) << preset;
    }
}

// A picture is mirrored as it is seen, whatever preset stands beside it.
TEST(EnvRooms, aPictureIsOneRoom)
{
    auto image = std::make_shared<Render::TextureImage>();
    image->width = 16;
    image->height = 8;
    image->numComponents = 3;
    std::vector<uint8_t> pixels;
    for (int i = 0; i < 16 * 8 * 3; ++i) {
        pixels.push_back(static_cast<uint8_t>(i * 37 % 251));
    }
    image->pixels = pixels;
    Render::PBRConfig config;
    config.envImage = image;
    for (int preset = 0; preset < Presets; ++preset) {
        config.envPreset = preset;
        allRound([&](const float d[3]) {
            float mirrored[3], seen[3], picture[3];
            Render::envRadiance(config, d, mirrored, true);
            Render::envBackdropRadiance(config, d, seen, true);
            Render::sampleEnvImage(*image, d, picture, true);
            EXPECT_TRUE(same(mirrored, picture) && same(seen, picture));
        });
    }
}

// An upright part's sides mirror what stands a little below the horizon. With
// one grey there, steel is a flat dark grey; a studio has light panels about.
TEST(EnvRooms, theStudioHasLightAndShadeToTheSides)
{
    for (float elevation : {-10.0F, -25.0F, -45.0F}) {
        // how much lighter than behind the model
        const auto lighter = [elevation](float azimuth) {
            float out[3], seen[3];
            const Direction d = towards(azimuth, elevation);
            Render::envRadianceProcedural(0, d.at, out);
            Render::envBackdropProcedural(0, d.at, seen);
            return luminance(out) / luminance(seen);
        };
        EXPECT_GT(lighter(300.0F), 4.0F) << "the strong panel, at " << elevation;
        EXPECT_LT(lighter(55.0F), 0.5F) << "the dark, at " << elevation;
        EXPECT_NEAR(lighter(165.0F), 2.25F, 0.2F) << "the weak panel, at " << elevation;
        // The two sides of a box seen from a corner mirror places across from
        // each other: light and dark there, or both look like the background.
        EXPECT_GT(lighter(225.0F), 4.0F * lighter(45.0F)) << elevation;
        EXPECT_GT(lighter(315.0F), 2.0F * lighter(135.0F)) << elevation;
    }
}

// A flat face of metal that mirrors the key light is a white sheet. Mirrored,
// the light is wider and weaker, and as much in all (1721).
TEST(EnvRooms, theStudioMirrorsAWiderKeyLight)
{
    const auto at = [](bool mirrored, float azimuth, float elevation) {
        float out[3];
        const Direction d = towards(azimuth, elevation);
        (mirrored ? Render::envRadianceProcedural : Render::envBackdropProcedural)(0, d.at, out);
        return luminance(out);
    };
    EXPECT_GT(at(false, 40.0F, 42.0F), 20.0F) << "as it is seen";
    EXPECT_LT(at(true, 40.0F, 42.0F), 4.0F) << "as it is mirrored";
    EXPECT_GT(at(true, 15.0F, 42.0F), 5.0F * at(false, 15.0F, 42.0F)) << "wider to the side";
    EXPECT_GT(at(true, 40.0F, 60.0F), 4.0F * at(false, 40.0F, 60.0F)) << "and upwards";
    double mirrored = 0.0, seen = 0.0;
    allRound([&](const float d[3]) {
        float out[3];
        if (d[2] <= 0.0F) {
            return;
        }
        Render::envRadianceProcedural(0, d, out);
        mirrored += luminance(out);
        Render::envBackdropProcedural(0, d, out);
        seen += luminance(out);
    });
    EXPECT_NEAR(mirrored / seen, 1.0, 0.01) << "as much light from above in all";
}

// Choosing another room changes the contrast and not the exposure. The
// Studio's panels are light added to it, a fifth.
TEST(EnvRooms, areAsBrightAsEachOther)
{
    for (int preset = 0; preset < Presets; ++preset) {
        double mirrored = 0.0, seen = 0.0;
        int count = 0;
        allRound([&](const float d[3]) {
            float out[3];
            Render::envRadianceProcedural(preset, d, out);
            mirrored += luminance(out);
            Render::envBackdropProcedural(preset, d, out);
            seen += luminance(out);
            ++count;
        });
        EXPECT_NEAR(seen / count, 0.565, 0.01) << preset;
        EXPECT_NEAR(mirrored / count, preset == 0 ? 0.670 : 0.565, 0.01) << preset;
    }
}

// The rooms Realistic offers beside the Studio (1720). By their numbers here,
// as a file has them.
namespace
{

constexpr int PhotoStudio = 6, LightTent = 7, Overcast = 8, Interior = 9, Sunset = 10;

float encoded(float c)
{
    return c <= 0.0031308F ? 12.92F * c : 1.055F * std::pow(c, 1.0F / 2.4F) - 0.055F;
}

/// The sRGB level a place of the room has behind the model, as the look draws
/// it: at the room's own intensity
std::array<int, 3> levelSeen(int preset, float strength, float azimuth, float elevation)
{
    float out[3];
    Render::envBackdropProcedural(preset, towards(azimuth, elevation).at, out);
    std::array<int, 3> level {};
    for (int c = 0; c < 3; ++c) {
        level[c] = static_cast<int>(std::lround(255.0F * encoded(out[c] * strength)));
    }
    return level;
}

}  // namespace

TEST(EnvRooms, theNewOnesAreAsBrightAsTheStudio)
{
    for (int preset = PhotoStudio; preset <= Sunset; ++preset) {
        double mirrored = 0.0;
        int count = 0;
        allRound([&](const float d[3]) {
            float out[3];
            Render::envRadianceProcedural(preset, d, out);
            mirrored += luminance(out);
            ++count;
        });
        EXPECT_NEAR(mirrored / count, 0.670, 0.01) << preset;
        EXPECT_TRUE(Render::envBackdropDiffers(preset)) << preset;
    }
}

// The ground is one light grey whichever way the camera looks down on it
TEST(EnvRooms, thePhotoStudioHasLightGroundAllRound)
{
    const std::array<int, 3> ground {196, 198, 206};
    for (float azimuth = 0.0F; azimuth < 360.0F; azimuth += 15.0F) {
        for (float elevation : {-85.0F, -60.0F, -35.0F, -25.0F}) {
            EXPECT_EQ(levelSeen(PhotoStudio, 1.11F, azimuth, elevation), ground)
                << azimuth << ", " << elevation;
        }
    }
}

// The ground straight below, as on the sheet the user chose from
TEST(EnvRooms, theNewOnesHaveTheGroundOfTheSheet)
{
    EXPECT_EQ(levelSeen(LightTent, 0.77F, 0.0F, -60.0F), (std::array<int, 3> {196, 196, 197}));
    EXPECT_EQ(levelSeen(Overcast, 0.78F, 0.0F, -60.0F), (std::array<int, 3> {146, 148, 150}));
    EXPECT_EQ(levelSeen(Interior, 0.57F, 0.0F, -60.0F), (std::array<int, 3> {170, 162, 152}));
    EXPECT_EQ(levelSeen(Sunset, 0.6F, 0.0F, -60.0F), (std::array<int, 3> {164, 151, 146}));
}

// Metal needs a light and a dark side to be told from grey paint
TEST(EnvRooms, thePhotoStudioHasALightAndADarkSide)
{
    const auto at = [](float azimuth, float elevation) {
        float out[3];
        Render::envRadianceProcedural(PhotoStudio, towards(azimuth, elevation).at, out);
        return luminance(out);
    };
    EXPECT_GT(at(97.0F, 0.0F), 10.0F * at(-95.0F, 0.0F)) << "white wall and dark wall";
    EXPECT_GT(at(97.0F, 0.0F), 10.0F * at(97.0F, 60.0F)) << "the ceiling is dark";
    EXPECT_GT(at(-54.0F, 18.0F), 20.0F * at(97.0F, 0.0F)) << "a lamp";
}

// A page of another version than the program may meet a number it does not know
TEST(EnvRooms, aNumberThatNamesNoneIsTheStudio)
{
    for (int preset : {-1, Sunset + 1, 1000}) {
        allRound([&](const float d[3]) {
            float out[3], studio[3];
            Render::envRadianceProcedural(preset, d, out);
            Render::envRadianceProcedural(0, d, studio);
            EXPECT_TRUE(same(out, studio)) << preset;
            Render::envBackdropProcedural(preset, d, out);
            Render::envBackdropProcedural(0, d, studio);
            EXPECT_TRUE(same(out, studio)) << preset;
        });
        EXPECT_TRUE(Render::envBackdropDiffers(preset)) << preset;
    }
}
