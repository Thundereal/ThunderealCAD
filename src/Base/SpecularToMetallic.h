// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef BASE_SPECULARTOMETALLIC_H
#define BASE_SPECULARTOMETALLIC_H

#include <algorithm>
#include <array>
#include <cmath>

namespace Base
{

/** What a Phong diffuse and specular color say as base color and metalness
 *
 * Khronos' specular-glossiness to metallic-roughness solve: the metalness for
 * which a dielectric f0 of 0.04 and a base color reproduce the pair, then the
 * base recombined from both readings, trusting the specular one as the surface
 * turns metallic. All colors are LINEAR.
 *
 * The one C++ form of the rule, for the appearance's conversion and for the
 * renderers; its twin on the GPU is fcBaseFromSpecular in fc_mesh_lighting.sh,
 * and the two have to stay the same.
 */
struct MetallicReading
{
    std::array<float, 3> base;
    float metallic;
};

inline MetallicReading specularToMetallic(const float diffuse[3], const float specular[3])
{
    constexpr float dielectric = 0.04F;
    auto brightness = [](const float c[3]) {
        return std::sqrt(0.299F * c[0] * c[0] + 0.587F * c[1] * c[1] + 0.114F * c[2] * c[2]);
    };
    const float rest = 1.0F - std::max({specular[0], specular[1], specular[2]});
    const float ss = brightness(specular);
    const float b = brightness(diffuse) * rest / (1.0F - dielectric) + ss - 2.0F * dielectric;
    const float c = dielectric - ss;
    const float disc = std::max(b * b - 4.0F * dielectric * c, 0.0F);

    MetallicReading res {};
    res.metallic = ss < dielectric
        ? 0.0F
        : std::clamp((-b + std::sqrt(disc)) / (2.0F * dielectric), 0.0F, 1.0F);
    const float wd = rest / (1.0F - dielectric) / std::max(1.0F - res.metallic, 1.0e-4F);
    const float m2 = res.metallic * res.metallic;
    for (int i = 0; i < 3; ++i) {
        const float fromDiffuse = diffuse[i] * wd;
        const float fromSpecular = (specular[i] - dielectric * (1.0F - res.metallic))
            / std::max(res.metallic, 1.0e-4F);
        res.base[i] = std::clamp(fromDiffuse + (fromSpecular - fromDiffuse) * m2, 0.0F, 1.0F);
    }
    return res;
}

}  // namespace Base

#endif  // BASE_SPECULARTOMETALLIC_H
