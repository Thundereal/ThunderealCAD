// The surroundings out of focus, as the background of a Realistic view shows
// them (Render::EnvBackdrop): no graphics card in here, read() is the shader's
// arithmetic in C++.

#include <gtest/gtest.h>

#include <algorithm>
#include <cmath>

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
