// SPDX-License-Identifier: LGPL-2.1-or-later

/***************************************************************************
 *   Copyright (c) 2026 Zheng Lei (realthunder) <realthunder.dev@gmail.com> *
 *                                                                         *
 *   This file is part of the FreeCAD CAx development system.              *
 *                                                                         *
 *   This library is free software; you can redistribute it and/or         *
 *   modify it under the terms of the GNU Library General Public           *
 *   License as published by the Free Software Foundation; either          *
 *   version 2 of the License, or (at your option) any later version.      *
 *                                                                         *
 *   This library  is distributed in the hope that it will be useful,      *
 *   but WITHOUT ANY WARRANTY; without even the implied warranty of        *
 *   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the         *
 *   GNU Library General Public License for more details.                  *
 *                                                                         *
 *   You should have received a copy of the GNU Library General Public     *
 *   License along with this library; see the file COPYING.LIB. If not,    *
 *   write to the Free Software Foundation, Inc., 59 Temple Place,         *
 *   Suite 330, Boston, MA  02111-1307, USA                                *
 *                                                                         *
 ***************************************************************************/

#ifndef GUI_VIEWANGLES_H
#define GUI_VIEWANGLES_H

#include <cmath>

#include <Base/Rotation.h>
#include <Base/Tools.h>
#include <Base/Vector3D.h>

namespace Gui
{

/** Where a 3D view looks from, in degrees (register 1497).
 *
 * The azimuth goes around the vertical axis: 0 is the front, 90 the right. The
 * elevation is above the level, or below it: 90 is the top. The roll turns the
 * picture on the screen. A camera's rotation has its z toward the viewer and
 * its y up.
 */
struct ViewAngles
{
    double azimuth = 0.0;
    double elevation = 0.0;
    double roll = 0.0;

    /// Within -180 (left out) and 180
    static double wrapped(double angle)
    {
        angle = std::remainder(angle, 360.0);
        return angle <= -180.0 ? 180.0 : angle;
    }

    Base::Rotation rotation() const
    {
        const Base::Vector3d x(1, 0, 0);
        const Base::Vector3d z(0, 0, 1);
        return Base::Rotation(z, Base::toRadians(azimuth))
            * Base::Rotation(x, Base::toRadians(90.0 - elevation))
            * Base::Rotation(z, Base::toRadians(roll));
    }

    /** The angles of a camera's rotation. Straight from above or below, where
     * the azimuth and the roll turn the same way about, it is all azimuth.
     */
    static ViewAngles of(const Base::Rotation& camera)
    {
        const Base::Vector3d x = camera.multVec(Base::Vector3d(1, 0, 0));
        const Base::Vector3d z = camera.multVec(Base::Vector3d(0, 0, 1));
        ViewAngles res;
        const double level = std::hypot(z.x, z.y);
        // Within what a camera's single precision can say
        if (level < 1e-5) {
            res.elevation = z.z > 0 ? 90.0 : -90.0;
            res.azimuth = tidy(Base::toDegrees(std::atan2(x.y, x.x)));
            return res;
        }
        const double a = std::atan2(z.x, -z.y);
        const Base::Vector3d right(std::cos(a), std::sin(a), 0.0);
        const Base::Vector3d up = z % right;
        res.azimuth = tidy(Base::toDegrees(a));
        res.elevation = tidy(Base::toDegrees(std::atan2(z.z, level)));
        res.roll = tidy(Base::toDegrees(std::atan2(x * up, x * right)));
        return res;
    }

    /** Looking at what faces \a toward, the picture upright. Straight from above
     * or below, turned about as it is in \a now.
     */
    static ViewAngles facing(const Base::Vector3d& toward, const ViewAngles& now)
    {
        ViewAngles res;
        const double level = std::hypot(toward.x, toward.y);
        if (level < 1e-7 * toward.Length()) {
            res.elevation = toward.z > 0 ? 90.0 : -90.0;
            res.azimuth = now.azimuth;
            return res;
        }
        res.azimuth = wrapped(Base::toDegrees(std::atan2(toward.x, -toward.y)));
        res.elevation = Base::toDegrees(std::atan2(toward.z, level));
        return res;
    }

    /// Whether a camera with \a camera's rotation looks along these angles, as
    /// far as its single precision can say
    bool describes(const Base::Rotation& camera) const
    {
        const Base::Rotation mine = rotation();
        for (const auto& axis : {Base::Vector3d(1, 0, 0), Base::Vector3d(0, 0, 1)}) {
            if ((mine.multVec(axis) - camera.multVec(axis)).Length() > 2e-6) {
                return false;
            }
        }
        return true;
    }

private:
    /// Without the noise of single precision, and with no minus before a nought
    static double tidy(double angle)
    {
        angle = wrapped(std::round(angle * 1e4) / 1e4);
        return angle == 0.0 ? 0.0 : angle;
    }
};

}  // namespace Gui

#endif  // GUI_VIEWANGLES_H
