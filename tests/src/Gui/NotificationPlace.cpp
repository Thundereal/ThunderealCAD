// SPDX-License-Identifier: LGPL-2.1-or-later

// Where a notice goes (register 1313, src/Gui/NotificationPlace.h): wholly on
// one screen, within what the main window has there where that is room enough.

#include <gtest/gtest.h>

#include "Gui/NotificationPlace.h"

namespace
{

using Gui::NotificationScreen;

// A bar of 25 at the top of each
const NotificationScreen left {QRect(0, 0, 1920, 1080), QRect(0, 25, 1920, 1055)};
const NotificationScreen right {QRect(1920, 0, 1920, 1080), QRect(1920, 25, 1920, 1055)};
const QSize notice(800, 68);

// The bell of a window: near its lower right corner
QPoint bell(const QRect& window)
{
    return {window.x() + window.width() - 25, window.y() + window.height() - 30};
}

QRect placed(const QRect& window, const QVector<NotificationScreen>& screens)
{
    return {Gui::notificationPlace(bell(window), notice, window, screens), notice};
}

}  // namespace

TEST(NotificationPlace, withinTheWindowWhollyOnTheScreen)
{
    const QRect window(200, 100, 1200, 700);
    const QRect at = placed(window, {left});
    EXPECT_TRUE(window.contains(at));
    // Above the bell, and its right end by it
    EXPECT_LT(at.bottom(), bell(window).y());
    EXPECT_NEAR(at.right(), bell(window).x(), 5);
}

TEST(NotificationPlace, theBellOffTheLowerRight)
{
    const QRect window(640, 237, 1483, 900);
    const QRect at = placed(window, {left});
    EXPECT_TRUE(left.free.contains(at));
    EXPECT_TRUE(window.contains(at));
}

TEST(NotificationPlace, aSliverLeftOfTheWindow)
{
    EXPECT_TRUE(left.free.contains(placed(QRect(1860, 1020, 1200, 700), {left})));
    // With the bell in it
    EXPECT_TRUE(left.free.contains(placed(QRect(-1000, 100, 1200, 700), {left})));
    // Wide enough, and not high enough
    EXPECT_TRUE(left.free.contains(placed(QRect(200, 1040, 1200, 700), {left})));
}

TEST(NotificationPlace, theWindowOnNoScreen)
{
    EXPECT_TRUE(left.free.contains(placed(QRect(5000, 5000, 1200, 700), {left, right})));
}

TEST(NotificationPlace, theWindowAcrossTwoScreens)
{
    // The bell on the right one, with room in the window's part there and without
    for (int x : {1000, 1700, 1840}) {
        const QRect window(x, 100, 1200, 700);
        const QRect at = placed(window, {left, right});
        EXPECT_TRUE(right.free.contains(at)) << "window at " << x << ", notice at " << at.x();
    }
    const QRect at = placed(QRect(1840, 100, 1200, 700), {left, right});
    EXPECT_TRUE(QRect(1840, 100, 1200, 700).contains(at));
    // The other way about: which is the primary one does not matter
    EXPECT_TRUE(right.free.contains(placed(QRect(1000, 100, 1200, 700), {right, left})));
}

TEST(NotificationPlace, theBellBelowTwoScreens)
{
    // On the one with the most of the window
    EXPECT_TRUE(left.free.contains(placed(QRect(1200, 600, 1200, 700), {left, right})));
    EXPECT_TRUE(right.free.contains(placed(QRect(1500, 600, 1200, 700), {left, right})));
}

TEST(NotificationPlace, noWindowToKeepTo)
{
    const QRect at(Gui::notificationPlace(QPoint(1900, 1070), notice, QRect(), {left}), notice);
    EXPECT_TRUE(left.free.contains(at));
}

TEST(NotificationPlace, largerThanTheScreen)
{
    const QSize large(2500, 1500);
    EXPECT_EQ(Gui::notificationPlace(QPoint(1900, 1070), large, QRect(), {left}),
              left.free.topLeft());
}

TEST(NotificationPlace, noScreenAtAll)
{
    EXPECT_EQ(Gui::notificationPlace(QPoint(10, 20), notice, QRect(), {}), QPoint(12, 36));
}
