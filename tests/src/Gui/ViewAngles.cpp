// SPDX-License-Identifier: LGPL-2.1-or-later

// Gui::ViewAngles: where a 3D view looks from as azimuth, elevation and roll,
// and back (src/Gui/ViewAngles.h, register 1497).

#include <gtest/gtest.h>

#include "Gui/ViewAngles.h"

using Base::Rotation;
using Base::Vector3d;
using Gui::ViewAngles;

namespace
{

/// As a camera keeps it: in single precision
Rotation camera(const Rotation& r)
{
    double q0, q1, q2, q3;
    r.getValue(q0, q1, q2, q3);
    return {double(float(q0)), double(float(q1)), double(float(q2)), double(float(q3))};
}

void expectAxis(const Vector3d& is, const Vector3d& wanted, const char* what)
{
    EXPECT_LT((is - wanted).Length(), 1e-12) << what << ": " << is.x << " " << is.y << " " << is.z;
}

}  // namespace

// The names the panel gives them: 0 and 0 the front, 90 the right, 90 above
TEST(ViewAngles, frontRightAndTop)
{
    const Vector3d x(1, 0, 0), y(0, 1, 0), z(0, 0, 1);
    const Rotation front = ViewAngles {0, 0, 0}.rotation();
    expectAxis(front.multVec(z), -y, "the front, toward the viewer");
    expectAxis(front.multVec(x), x, "the front, to the right");
    expectAxis(front.multVec(y), z, "the front, up");
    const Rotation right = ViewAngles {90, 0, 0}.rotation();
    expectAxis(right.multVec(z), x, "the right, toward the viewer");
    expectAxis(right.multVec(y), z, "the right, up");
    const Rotation top = ViewAngles {0, 90, 0}.rotation();
    expectAxis(top.multVec(z), z, "the top, toward the viewer");
    expectAxis(top.multVec(y), y, "the top, up");
}

// Angles to a camera and back, in all quadrants, to what a field shows
TEST(ViewAngles, thereAndBack)
{
    for (double azimuth = -172.5; azimuth <= 180.0; azimuth += 7.5) {
        for (double elevation : {-89.0, -60.0, -7.5, 0.0, 12.34, 45.0, 89.0}) {
            for (double roll : {-172.5, -90.0, 0.0, 33.3, 180.0}) {
                const ViewAngles there {azimuth, elevation, roll};
                const Rotation cam = camera(there.rotation());
                EXPECT_TRUE(there.describes(cam)) << azimuth << " " << elevation << " " << roll;
                const ViewAngles back = ViewAngles::of(cam);
                EXPECT_LT(std::fabs(ViewAngles::wrapped(back.azimuth - azimuth)), 2e-3)
                    << azimuth << " " << elevation << " " << roll;
                EXPECT_NEAR(back.elevation, elevation, 2e-4);
                EXPECT_LT(std::fabs(ViewAngles::wrapped(back.roll - roll)), 2e-3)
                    << azimuth << " " << elevation << " " << roll;
            }
        }
    }
}

// Straight from above and below: the azimuth turns the view about, and what
// comes back is the same view, all of it azimuth
TEST(ViewAngles, straightDownAndUp)
{
    for (double elevation : {90.0, -90.0}) {
        for (double azimuth = -170.0; azimuth <= 180.0; azimuth += 10.0) {
            for (double roll : {0.0, 25.0}) {
                const Rotation cam = camera(ViewAngles {azimuth, elevation, roll}.rotation());
                const ViewAngles back = ViewAngles::of(cam);
                EXPECT_EQ(back.elevation, elevation);
                EXPECT_EQ(back.roll, 0.0);
                if (roll == 0.0) {
                    EXPECT_LT(std::fabs(ViewAngles::wrapped(back.azimuth - azimuth)), 2e-4);
                }
                EXPECT_TRUE(back.describes(cam)) << azimuth << " " << elevation << " " << roll;
            }
        }
    }
}

// Past half a turn from the other side; the half turn itself is 180
TEST(ViewAngles, wrapped)
{
    EXPECT_EQ(ViewAngles::wrapped(187.5), -172.5);
    EXPECT_EQ(ViewAngles::wrapped(-187.5), 172.5);
    EXPECT_EQ(ViewAngles::wrapped(180.0), 180.0);
    EXPECT_EQ(ViewAngles::wrapped(-180.0), 180.0);
    EXPECT_EQ(ViewAngles::wrapped(720.0), 0.0);
}

// Looking square at a plane, upright; at one that lies flat, turned about as now
TEST(ViewAngles, facing)
{
    const ViewAngles now {40, 10, 5};
    for (const Vector3d& toward : {Vector3d(1, -2, 0.5), Vector3d(-3, 1, -2), Vector3d(0, 1, 0)}) {
        const ViewAngles to = ViewAngles::facing(toward, now);
        const Vector3d z = to.rotation().multVec(Vector3d(0, 0, 1));
        EXPECT_LT((z - toward / toward.Length()).Length(), 1e-12);
        EXPECT_EQ(to.roll, 0.0);
    }
    const ViewAngles top = ViewAngles::facing(Vector3d(0, 0, 3), now);
    EXPECT_EQ(top.elevation, 90.0);
    EXPECT_EQ(top.azimuth, 40.0);
    EXPECT_EQ(top.roll, 0.0);
}
