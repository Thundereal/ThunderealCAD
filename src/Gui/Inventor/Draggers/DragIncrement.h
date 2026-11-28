// SPDX-License-Identifier: LGPL-2.1-or-later

#ifndef GUI_DRAGINCREMENT_H
#define GUI_DRAGINCREMENT_H

#include <cmath>

namespace Gui
{

/** How many increments a drag's travel of \a value is: the count nearest it,
 * whichever way it goes, and none within half an increment of the start.
 *
 * The one rule of every dragger's rounding -- SoLinearDragger's and
 * SoPlanarDragger's translations, SoRotationDragger's angle, and the gizmos'
 * own measure of the pointer (LinearGizmo, RotationGizmo), which must agree
 * with them so that a drag whose writes all agree with the pointer ends where
 * it did. Each used to take the quotient and add one when fmod()'s remainder
 * was at least half an increment: for a negative travel that remainder is
 * negative and never added it, so a drag toward smaller values truncated
 * toward zero -- a Pad's length dragged down 9.99 mm from 5 wrote 4.9
 * reversed, the same drag up the nearest (upstream's SoTransformDragger port;
 * found 2026-11-29 by dwin's pointer truth on Windows).
 */
inline int nearestIncrementCount(double value, double increment)
{
    if (!(increment > 0.0) || std::fabs(value) <= increment / 2.0) {
        return 0;
    }
    return static_cast<int>(std::lround(value / increment));
}

}  // namespace Gui

#endif  // GUI_DRAGINCREMENT_H
