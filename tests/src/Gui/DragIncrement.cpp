// SPDX-License-Identifier: LGPL-2.1-or-later

// Gui::nearestIncrementCount(): the one rule every dragger rounds a drag's
// travel to its increment by (src/Gui/Inventor/Draggers/DragIncrement.h).

#include <gtest/gtest.h>

#include "Gui/Inventor/Draggers/DragIncrement.h"

using Gui::nearestIncrementCount;

// A Pad's length of 5 dragged 9.99 mm down, an increment of 0.1: 100 down,
// so 5 - 10.0 = -5, the pad turned at 5.0. The fmod() rule truncated a
// negative travel toward zero and gave 99: 4.9 (dwin's pointer truth,
// Windows, 2026-11-28: "pad down -4.9, pointer -4.99").
TEST(DragIncrement, aDragDownLandsOnTheNearestIncrement)
{
    EXPECT_EQ(nearestIncrementCount(-9.99, 0.1), -100);
    EXPECT_EQ(5.0 + nearestIncrementCount(-9.99, 0.1) * 0.1, -5.0);
}

// The mirror: the same travel up lands on the same increment the other way
// -- as it did before, and now a drag down agrees with it
TEST(DragIncrement, aDragUpIsItsMirror)
{
    EXPECT_EQ(nearestIncrementCount(9.99, 0.1), 100);
    for (double travel : {0.06, 0.94, 1.05, 4.96, 9.94, 9.96, 12.349}) {
        EXPECT_EQ(nearestIncrementCount(-travel, 0.1), -nearestIncrementCount(travel, 0.1))
            << travel;
    }
}

// Nearest, not truncated: just past half an increment rounds away from
// zero, just short of it toward zero, either way
TEST(DragIncrement, halfAnIncrementIsTheTurn)
{
    EXPECT_EQ(nearestIncrementCount(-9.94, 0.1), -99);
    EXPECT_EQ(nearestIncrementCount(-9.96, 0.1), -100);
    EXPECT_EQ(nearestIncrementCount(0.06, 0.1), 1);
    EXPECT_EQ(nearestIncrementCount(-0.06, 0.1), -1);
}

// Within half an increment of the start, no increment: a press that moves
// a hair writes nothing
TEST(DragIncrement, withinHalfAnIncrementIsNone)
{
    EXPECT_EQ(nearestIncrementCount(0.0, 0.1), 0);
    EXPECT_EQ(nearestIncrementCount(0.04, 0.1), 0);
    EXPECT_EQ(nearestIncrementCount(-0.04, 0.1), 0);
    EXPECT_EQ(nearestIncrementCount(0.05, 0.1), 0);
    EXPECT_EQ(nearestIncrementCount(-0.05, 0.1), 0);
}

// An angle the same: a rotation dragged back 14.9 degrees in steps of 5 is
// three steps back, as forward
TEST(DragIncrement, anAngleRoundsTheSame)
{
    const double step = 5.0 * 3.14159265358979323846 / 180.0;
    const double travel = 14.9 * 3.14159265358979323846 / 180.0;
    EXPECT_EQ(nearestIncrementCount(-travel, step), -3);
    EXPECT_EQ(nearestIncrementCount(travel, step), 3);
}

// No increment, no count: a dragger whose increment is not set
TEST(DragIncrement, noIncrementNoCount)
{
    EXPECT_EQ(nearestIncrementCount(3.0, 0.0), 0);
    EXPECT_EQ(nearestIncrementCount(-3.0, -1.0), 0);
}
